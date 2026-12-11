"""Evaluate ActionLoop's extraction against hand-written answer keys.

One command (n8n and media-prep running, sample audio generated):
    python eval/score.py              # run every sample through the pipeline, then score
    python eval/score.py --no-run     # re-score the saved outputs in eval/outputs/
    python eval/score.py --only 03_outage_escalation

Each sample is POSTed to the "98 Eval Runner" webhook, which runs 02_transcribe_extract in eval mode
(no Drive uploads, no Telegram approval). Outputs are saved to eval/outputs/, results to eval/results.md,
and the summary table is written into README.md between the EVAL markers.

Metrics
- Action items: predicted items are matched one-to-one to expected items by task similarity (>= 0.5).
  Items marked "optional" in a key are neither required (no recall penalty) nor counted as false positives.
  Precision = matched / (predicted - matched to optional); recall = matched required / required.
- Owner accuracy and due-date accuracy: over matched required items (null must match null).
  Whisper has no speaker labels, so an owner who only says "I'll do it" cannot be known from the words.
  Each key marks `owner_named_nearby` (the owner's name is said in that line or the two before it);
  "Owner acc. (name said nearby)" is measured on those items only.
- Decisions recall: expected decisions found among the predicted ones (similarity >= 0.4).
- Follow-up: correct when "needed" matches and, if needed, the date and time match exactly.
"""
import argparse
import json
import re
import sys
import time
import urllib.request
import uuid
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"
SAMPLES = ROOT / "samples"
MATCH_THRESHOLD = 0.5
DECISION_THRESHOLD = 0.4
STOP = set("a an the to for of on in with and or by from at is are be will this that it its our their his her as after before".split())


# ---------------------------------------------------------------- helpers
def env():
    vals = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip()
    return vals


def script_meta(name):
    meta = {}
    for line in (SAMPLES / "scripts" / f"{name}.txt").read_text(encoding="utf-8").splitlines():
        if m := re.match(r"#\s*(\w+):\s*(.+)", line):
            meta[m[1]] = m[2].strip()
    return meta


def post_audio(url, token, path, query):
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: audio/mpeg\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    qs = "&".join(f"{k}={urllib.request.quote(str(v))}" for k, v in query.items())
    req = urllib.request.Request(f"{url}?{qs}", data=body, method="POST", headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}", "x-actionloop-eval-token": token})
    with urllib.request.urlopen(req, timeout=1200) as r:
        return json.loads(r.read().decode("utf-8"))


def norm_words(s):
    words = re.findall(r"[a-z0-9]+", str(s or "").lower())
    out = []
    for w in words:
        if w in STOP:
            continue
        for suf in ("ing", "ed", "es", "s"):
            if len(w) > 4 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        out.append(w)
    return out


def similarity(a, b):
    wa, wb = norm_words(a), norm_words(b)
    if not wa or not wb:
        return 0.0
    sa, sb = set(wa), set(wb)
    inter = len(sa & sb)
    f1 = 2 * inter / (len(sa) + len(sb))
    seq = SequenceMatcher(None, " ".join(wa), " ".join(wb)).ratio()
    return round(max(f1, (f1 + seq) / 2), 3)


def same_owner(pred, exp):
    p, e = (pred or "").strip().lower(), (exp or "").strip().lower()
    if not p or not e:
        return not p and not e
    return p == e or p.split()[0] == e.split()[0] or SequenceMatcher(None, p, e).ratio() >= 0.8  # "Ishan" ~ "Ishaan"


def same_due(pred, exp_item):
    allowed = {exp_item.get("due_date")} | set(exp_item.get("due_alternatives", []))
    return pred in allowed


def same_time(pred, exp):
    if not pred or not exp:
        return not pred and not exp
    try:
        return datetime.fromisoformat(pred.replace("Z", "+00:00")) == datetime.fromisoformat(exp)
    except ValueError:
        return False


def match(pred_items, exp_items):
    pairs = sorted(((similarity(p["task"], e["task"]), i, j) for i, p in enumerate(pred_items) for j, e in enumerate(exp_items)), reverse=True)
    used_p, used_e, out = set(), set(), []
    for s, i, j in pairs:
        if s < MATCH_THRESHOLD:
            break
        if i in used_p or j in used_e:
            continue
        used_p.add(i); used_e.add(j); out.append((i, j, s))
    return out


# ---------------------------------------------------------------- scoring
def score_sample(key, output):
    x = output["extraction"]
    pred, exp = x["action_items"], key["action_items"]
    pairs = match(pred, exp)
    matched_req = [(i, j, s) for i, j, s in pairs if not exp[j].get("optional")]
    matched_opt = [(i, j, s) for i, j, s in pairs if exp[j].get("optional")]
    required = [e for e in exp if not e.get("optional")]
    counted_pred = len(pred) - len(matched_opt)
    owner_ok = [same_owner(pred[i]["owner"], exp[j]["owner"]) for i, j, _ in matched_req]
    named = [exp[j].get("owner_named_nearby", True) for _, j, _ in matched_req]
    due_ok = [same_due(pred[i]["due_date"], exp[j]) for i, j, _ in matched_req]

    dec_pred = [d["decision"] for d in x["decisions"]]
    dec_found = [any(similarity(d, p) >= DECISION_THRESHOLD for p in dec_pred) for d in key["decisions"]]

    fu_p, fu_e = x.get("follow_up_meeting") or {}, key["follow_up"]
    fu_ok = bool(fu_p.get("needed")) == fu_e["needed"] and (not fu_e["needed"] or same_time(fu_p.get("proposed_datetime"), fu_e["datetime"]))

    matched_i = {i for i, _, _ in pairs}
    matched_j = {j for _, j, _ in pairs}
    notes = []
    for j, e in enumerate(exp):
        if j not in matched_j and not e.get("optional"):
            notes.append(f"missed: {e['task']} ({e['owner'] or 'no owner'}, {e['due_date'] or 'no date'})")
    for i, p in enumerate(pred):
        if i not in matched_i:
            notes.append(f"extra: {p['task']} ({p['owner'] or 'no owner'}, {p['due_date'] or 'no date'})")
    for (i, j, _), o, d in zip(matched_req, owner_ok, due_ok):
        if not o:
            notes.append(f"owner: \"{exp[j]['task']}\" expected {exp[j]['owner']}, got {pred[i]['owner']}")
        if not d:
            notes.append(f"due: \"{exp[j]['task']}\" expected {exp[j]['due_date']}, got {pred[i]['due_date']}")
    for d, found in zip(key["decisions"], dec_found):
        if not found:
            notes.append(f"decision missed: {d}")
    if not fu_ok:
        notes.append(f"follow-up: expected {fu_e}, got {{'needed': {fu_p.get('needed')}, 'datetime': {fu_p.get('proposed_datetime')!r}}}")

    items = pred + x["decisions"]
    return {
        "sample": key["sample"],
        "audio_min": output.get("meta", {}).get("audio_minutes"),
        "seconds": output.get("meta", {}).get("seconds_so_far"),
        "predicted": len(pred), "counted_pred": counted_pred, "required": len(required), "tp": len(matched_req),
        "owner_ok": sum(owner_ok), "named_ok": sum(o for o, n in zip(owner_ok, named) if n), "named": sum(named), "due_ok": sum(due_ok), "matched": len(matched_req),
        "dec_found": sum(dec_found), "dec_total": len(dec_found), "followup_ok": fu_ok,
        "verified": sum(1 for it in items if it.get("verified")), "quotes": len(items),
        "notes": notes,
    }


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


def table(rows):
    lines = ["| Meeting | Audio | Time | Items (pred / expected) | Precision | Recall | Owner acc. (all) | Owner acc. (name said nearby) | Due-date acc. | Decisions | Follow-up | Quotes verified |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['sample']} | {r['audio_min']} min | {r['seconds']} s | {r['predicted']} / {r['required']} | {pct(r['tp'], r['counted_pred'])} | "
                     f"{pct(r['tp'], r['required'])} | {pct(r['owner_ok'], r['matched'])} | {pct(r['named_ok'], r['named'])} | {pct(r['due_ok'], r['matched'])} | "
                     f"{r['dec_found']}/{r['dec_total']} | {'✅' if r['followup_ok'] else '❌'} | {pct(r['verified'], r['quotes'])} |")
    t = {k: sum(r[k] for r in rows) for k in ("tp", "counted_pred", "required", "owner_ok", "named_ok", "named", "due_ok", "matched", "dec_found", "dec_total", "verified", "quotes", "predicted")}
    fu = sum(r["followup_ok"] for r in rows)
    p, rc = (t["tp"] / t["counted_pred"] if t["counted_pred"] else 0), (t["tp"] / t["required"] if t["required"] else 0)
    f1 = 2 * p * rc / (p + rc) if p + rc else 0
    lines.append(f"| **All ({len(rows)})** | {sum(r['audio_min'] or 0 for r in rows):.1f} min | | {t['predicted']} / {t['required']} | **{pct(t['tp'], t['counted_pred'])}** | "
                 f"**{pct(t['tp'], t['required'])}** | **{pct(t['owner_ok'], t['matched'])}** | **{pct(t['named_ok'], t['named'])}** | **{pct(t['due_ok'], t['matched'])}** | "
                 f"{t['dec_found']}/{t['dec_total']} | {fu}/{len(rows)} | {pct(t['verified'], t['quotes'])} |")
    return "\n".join(lines), f1


# ---------------------------------------------------------------- main
def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-run", action="store_true", help="score saved outputs only")
    ap.add_argument("--only", help="one sample name, e.g. 03_outage_escalation")
    ap.add_argument("--url", default="http://localhost:5678/webhook/actionloop-eval")
    ap.add_argument("--pause", type=int, default=65, help="seconds between samples (Groq free tier allows 8k LLM tokens per minute)")
    args = ap.parse_args()

    keys = sorted((EVAL / "expected").glob("*.json"))
    if args.only:
        keys = [k for k in keys if k.stem == args.only]
    out_dir = EVAL / "outputs"
    out_dir.mkdir(exist_ok=True)

    if not args.no_run:
        token = env().get("EVAL_TOKEN")
        if not token:
            sys.exit("Set EVAL_TOKEN in .env (and restart n8n) first.")
        for n, k in enumerate(keys):
            audio = SAMPLES / f"{k.stem}.mp3"
            if not audio.exists():
                sys.exit(f"{audio} is missing: run  python samples/generate_audio.py --all")
            meta = script_meta(k.stem)
            print(f"running {k.stem} ...", flush=True)
            t0 = time.time()
            result = post_audio(args.url, token, audio, {"title": meta.get("title", k.stem), "date": meta["date"]})
            if "extraction" not in result:
                sys.exit(f"{k.stem}: unexpected response {str(result)[:300]}")
            transcript = result.pop("transcript_plain", "")
            (out_dir / f"{k.stem}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
            (out_dir / f"{k.stem}.transcript.txt").write_text(transcript, encoding="utf-8")
            print(f"  done in {time.time() - t0:.0f}s: {len(result['extraction']['action_items'])} action items", flush=True)
            if n < len(keys) - 1:
                time.sleep(args.pause)

    rows = []
    for k in keys:
        out = out_dir / f"{k.stem}.json"
        if not out.exists():
            sys.exit(f"no saved output for {k.stem}; run without --no-run")
        rows.append(score_sample(json.loads(k.read_text(encoding="utf-8")), json.loads(out.read_text(encoding="utf-8"))))

    tbl, f1 = table(rows)
    model = json.loads((out_dir / f"{keys[0].stem}.json").read_text(encoding="utf-8")).get("meta", {})
    header = (f"Models: `{model.get('whisper_model')}` + `{model.get('llm_model')}`. Scored {datetime.now():%Y-%m-%d %H:%M} IST. "
              f"Action-item F1: **{f1:.2f}**.")
    details = "\n".join(f"\n### {r['sample']}\n" + ("\n".join(f"- {n}" for n in r["notes"]) or "- no errors") for r in rows)
    (EVAL / "results.md").write_text(
        "# Evaluation results\n\n" + header + "\n\n" + tbl + "\n\nHow it is scored: see the docstring of `eval/score.py`.\n\n"
        "## Errors per meeting\n" + details + "\n", encoding="utf-8")

    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    block = f"<!-- EVAL:START -->\n{header}\n\n{tbl}\n<!-- EVAL:END -->"
    if "<!-- EVAL:START -->" in text:
        text = re.sub(r"<!-- EVAL:START -->.*?<!-- EVAL:END -->", lambda _: block, text, flags=re.S)
        readme.write_text(text, encoding="utf-8")
    print("\n" + header + "\n\n" + tbl + "\n\nDetails in eval/results.md")


if __name__ == "__main__":
    main()
