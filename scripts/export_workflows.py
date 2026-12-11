"""Export the ActionLoop workflows from the local n8n into workflows/ for git.

Strips owner details (name/email), version bookkeeping and timestamps so the
files only change when the workflow itself changes, and fails if anything that
looks like a secret slipped in.

Usage (repo root, with n8n's Node on PATH and .env loaded, e.g. via start-local.ps1):
    python scripts/export_workflows.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "workflows"

# n8n workflow id -> file name in workflows/
WORKFLOWS = {
    "ActionLoop01Intk": "01_intake.json",
    "ActionLoop02Trsc": "02_transcribe_extract.json",
    "ActionLoop03Aprv": "03_approval_actions.json",
    "ActionLoop04Dgst": "04_daily_digest.json",
    "ActionLoop98Eval": "98_eval_runner.json",
    "ActionLoop99Errh": "99_error_handler.json",
}

KEEP = ["id", "name", "nodes", "connections", "settings", "pinData", "tags"]
SECRET_PATTERNS = [
    r"gsk_[A-Za-z0-9]{20,}",                 # Groq key
    r"\b\d{8,12}:[A-Za-z0-9_-]{30,}\b",      # Telegram bot token
    r"secret_[A-Za-z0-9]{30,}|ntn_[A-Za-z0-9]{30,}",  # Notion
    r"ya29\.[A-Za-z0-9_-]+",                 # Google access token
    r"[A-Za-z0-9._%+-]+@gmail\.com",         # owner's personal email
]


def load_env():
    env = dict(os.environ)
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    node24 = Path(os.environ.get("N8N_NODE_DIR", Path.home() / "tools" / "node24"))
    if (node24 / "node.exe").exists():
        env["PATH"] = f"{node24}{os.pathsep}{env.get('PATH', '')}"
    return env


def clean(wf):
    wf = {k: wf[k] for k in KEEP if k in wf}
    wf["active"] = False
    wf["tags"] = [t["name"] if isinstance(t, dict) else t for t in wf.get("tags", [])]
    for node in wf["nodes"]:
        for cred in (node.get("credentials") or {}).values():
            cred["name"] = cred["name"].rstrip(". ")
    return wf


def main():
    env = load_env()
    n8n = shutil.which("n8n", path=env["PATH"])
    if not n8n:
        sys.exit("n8n not found on PATH")
    with tempfile.TemporaryDirectory() as tmp:
        for wf_id, file_name in WORKFLOWS.items():
            raw_path = Path(tmp) / file_name
            subprocess.run([n8n, "export:workflow", f"--id={wf_id}", f"--output={raw_path}"],
                           env=env, check=True, capture_output=True)
            data = json.loads(raw_path.read_text(encoding="utf-8"))
            wf = clean(data[0] if isinstance(data, list) else data)
            text = json.dumps(wf, indent=2, ensure_ascii=False) + "\n"
            hits = [m for p in SECRET_PATTERNS for m in re.findall(p, text)]
            if hits:
                sys.exit(f"{file_name}: refusing to write, found possible secrets/personal data: {hits}")
            (OUT / file_name).write_text(text, encoding="utf-8")
            print(f"exported {wf_id} -> workflows/{file_name} ({len(wf['nodes'])} nodes)")


if __name__ == "__main__":
    main()
