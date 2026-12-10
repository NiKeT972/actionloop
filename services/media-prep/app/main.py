"""media-prep: turns any audio/video file into small mono 16 kHz MP3 chunks
that fit under Groq Whisper's upload limit, with start offsets so the
transcripts can be stitched back together with correct timestamps."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

DATA_DIR = Path(os.getenv("MEDIA_DATA_DIR", "/data"))
CHUNK_SECONDS = int(os.getenv("CHUNK_SECONDS", "600"))  # 10 minutes
BITRATE = os.getenv("CHUNK_BITRATE", "32k")  # 32 kbps * 600 s ~= 2.4 MB per chunk
MAX_CHUNK_BYTES = 20 * 1024 * 1024
MAX_INPUT_BYTES = int(os.getenv("MAX_INPUT_BYTES", str(1024 * 1024 * 1024)))  # 1 GB

app = FastAPI(title="ActionLoop media-prep", version="1.0.0")


def _run(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise HTTPException(status_code=422, detail=f"ffmpeg failed: {proc.stderr[-500:]}")
    return proc.stdout


def probe_duration(path: Path) -> float:
    out = _run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(path),
    ])
    try:
        return float(json.loads(out)["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=422, detail="Could not read media duration")


def has_audio(path: Path) -> bool:
    out = _run([
        "ffprobe", "-v", "error", "-select_streams", "a",
        "-show_entries", "stream=index", "-of", "json", str(path),
    ])
    return bool(json.loads(out).get("streams"))


def split_to_chunks(src: Path, out_dir: Path) -> list[dict]:
    """Convert to mono 16 kHz MP3 and split into CHUNK_SECONDS segments."""
    out_dir.mkdir(parents=True, exist_ok=True)
    _run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", BITRATE,
        "-f", "segment", "-segment_time", str(CHUNK_SECONDS), "-reset_timestamps", "1",
        str(out_dir / "chunk_%03d.mp3"),
    ])
    chunks = []
    offset = 0.0
    for i, path in enumerate(sorted(out_dir.glob("chunk_*.mp3"))):
        dur = probe_duration(path)
        size = path.stat().st_size
        if size > MAX_CHUNK_BYTES:
            raise HTTPException(status_code=500, detail=f"{path.name} is {size} bytes, over the limit")
        chunks.append({
            "index": i,
            "file": path.name,
            "start_offset_sec": round(offset, 3),
            "duration_sec": round(dur, 3),
            "size_bytes": size,
        })
        offset += dur
    if not chunks:
        raise HTTPException(status_code=422, detail="No audio chunks produced")
    return chunks


async def _save_upload(upload: UploadFile, dest: Path) -> None:
    written = 0
    with dest.open("wb") as f:
        while block := await upload.read(1024 * 1024):
            written += len(block)
            if written > MAX_INPUT_BYTES:
                raise HTTPException(status_code=413, detail="File too large")
            f.write(block)


async def _download(url: str, dest: Path) -> None:
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="url must be http(s)")
    written = 0
    async with httpx.AsyncClient(follow_redirects=True, timeout=120) as client:
        async with client.stream("GET", url) as resp:
            if resp.status_code != 200:
                raise HTTPException(status_code=400, detail=f"Download failed: HTTP {resp.status_code}")
            with dest.open("wb") as f:
                async for block in resp.aiter_bytes(1024 * 1024):
                    written += len(block)
                    if written > MAX_INPUT_BYTES:
                        raise HTTPException(status_code=413, detail="File too large")
                    f.write(block)


@app.get("/health")
def health() -> dict:
    ffmpeg_ok = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
    return {"status": "ok" if ffmpeg_ok else "ffmpeg_missing", "chunk_seconds": CHUNK_SECONDS}


@app.post("/prepare")
async def prepare(file: UploadFile | None = File(default=None), url: str | None = Form(default=None)) -> dict:
    """Send either a multipart `file` or a form field `url`."""
    if (file is None) == (url is None):
        raise HTTPException(status_code=400, detail="Send exactly one of: file, url")

    job_id = uuid.uuid4().hex[:12]
    job_dir = DATA_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    src = job_dir / "source"
    try:
        if file is not None:
            await _save_upload(file, src)
            original_name = file.filename
        else:
            await _download(url, src)
            original_name = url.rsplit("/", 1)[-1]

        if not has_audio(src):
            raise HTTPException(status_code=422, detail="Input has no audio track")
        total = probe_duration(src)
        chunks = split_to_chunks(src, job_dir / "chunks")
    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    finally:
        src.unlink(missing_ok=True)

    for c in chunks:
        c["download_path"] = f"/jobs/{job_id}/chunks/{c['file']}"
    return {
        "job_id": job_id,
        "original_name": original_name,
        "total_duration_sec": round(total, 3),
        "total_minutes": round(total / 60, 2),
        "chunk_count": len(chunks),
        "chunks": chunks,
    }


@app.get("/jobs/{job_id}/chunks/{name}")
def get_chunk(job_id: str, name: str) -> FileResponse:
    if not job_id.isalnum() or not name.startswith("chunk_") or "/" in name or ".." in name:
        raise HTTPException(status_code=400, detail="Bad path")
    path = DATA_DIR / job_id / "chunks" / name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="audio/mpeg", filename=name)


@app.delete("/jobs/{job_id}")
def delete_job(job_id: str) -> dict:
    if not job_id.isalnum():
        raise HTTPException(status_code=400, detail="Bad job id")
    shutil.rmtree(DATA_DIR / job_id, ignore_errors=True)
    return {"deleted": job_id}
