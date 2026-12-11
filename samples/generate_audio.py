"""Turn a scripted meeting (samples/scripts/*.txt) into an MP3 with one TTS voice per speaker.

Script format:
    # title: ...
    # date: YYYY-MM-DD
    # voices: Name=edge-tts-voice, Name2=voice2
    Name: line of dialogue

Usage:
    pip install edge-tts truststore
    python samples/generate_audio.py samples/scripts/01_sprint_sync.txt   # -> samples/01_sprint_sync.mp3
    python samples/generate_audio.py --all
"""
import asyncio
import re
import subprocess
import sys
import tempfile
from pathlib import Path

try:  # use the Windows/macOS certificate store (antivirus HTTPS scanning breaks Python's own CA list)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

import edge_tts

HERE = Path(__file__).resolve().parent
PAUSE_MS = 650
RATE = "-10%"  # a little slower than the default; sounds closer to a real meeting


def parse(path):
    meta, lines = {}, []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if m := re.match(r"#\s*(\w+):\s*(.+)", raw):
            meta[m[1]] = m[2].strip()
        elif m := re.match(r"([^:#]+):\s*(.+)", raw):
            lines.append((m[1].strip(), m[2].strip()))
    voices = dict(v.strip().split("=") for v in meta.get("voices", "").split(","))
    missing = {s for s, _ in lines} - voices.keys()
    if missing:
        sys.exit(f"{path.name}: no voice for {missing}")
    return meta, lines, voices


async def speak(text, voice, clip, tries=5):
    """The free service drops connections now and then; retry with backoff."""
    for attempt in range(1, tries + 1):
        try:
            await edge_tts.Communicate(text, voice, rate=RATE).save(str(clip))
            if clip.stat().st_size > 0:
                return
        except Exception as err:  # noqa: BLE001 - any network/service error is retried
            if attempt == tries:
                raise
            print(f"  retry {attempt} for {voice}: {type(err).__name__}")
        await asyncio.sleep(2 * attempt)


async def build(path):
    meta, lines, voices = parse(path)
    out = HERE / f"{path.stem}.mp3"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        silence = tmp / "silence.mp3"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                        "-t", str(PAUSE_MS / 1000), "-q:a", "9", str(silence)], check=True)
        parts = []
        for i, (speaker, text) in enumerate(lines):
            clip = tmp / f"{i:03d}.mp3"
            await speak(text, voices[speaker], clip)
            parts += [clip, silence]
        listing = tmp / "list.txt"
        listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                        "-ac", "1", "-ar", "24000", "-b:a", "48k", str(out)], check=True)
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                         capture_output=True, text=True).stdout.strip()
    print(f"{out.name}: {len(lines)} lines, {float(dur):.0f}s, title={meta.get('title')!r}, date={meta.get('date')}")


def main():
    paths = sorted((HERE / "scripts").glob("*.txt")) if sys.argv[1:] == ["--all"] else [Path(p) for p in sys.argv[1:]]
    if not paths:
        sys.exit(__doc__)
    for p in paths:
        asyncio.run(build(p))


if __name__ == "__main__":
    main()
