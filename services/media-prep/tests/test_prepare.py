import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDIA_DATA_DIR", str(tmp_path / "data"))
    import importlib
    import app.main as main
    importlib.reload(main)
    return TestClient(main.app)


def make_media(path: Path, seconds: int, video: bool = False) -> Path:
    cmd = ["ffmpeg", "-loglevel", "error", "-y",
           "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    if video:
        cmd += ["-f", "lavfi", "-i", f"color=c=blue:s=160x120:d={seconds}",
                "-c:v", "libx264", "-preset", "ultrafast", "-shortest"]
    cmd.append(str(path))
    subprocess.run(cmd, check=True)
    return path


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_short_audio_single_chunk(client, tmp_path):
    src = make_media(tmp_path / "short.wav", 30)
    r = client.post("/prepare", files={"file": ("short.wav", src.open("rb"), "audio/wav")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["chunk_count"] == 1
    assert body["chunks"][0]["start_offset_sec"] == 0
    assert abs(body["total_duration_sec"] - 30) < 1


def test_long_audio_offsets(client, tmp_path):
    # 45 minutes -> 5 chunks of 10 min (last one 5 min)
    src = make_media(tmp_path / "long.mp3", 45 * 60)
    r = client.post("/prepare", files={"file": ("long.mp3", src.open("rb"), "audio/mpeg")})
    assert r.status_code == 200, r.text
    chunks = r.json()["chunks"]
    assert len(chunks) == 5
    for i, c in enumerate(chunks):
        assert abs(c["start_offset_sec"] - i * 600) < 2
        assert c["size_bytes"] < 20 * 1024 * 1024
    # chunk can be downloaded
    dl = client.get(chunks[0]["download_path"])
    assert dl.status_code == 200 and dl.headers["content-type"] == "audio/mpeg"


def test_video_input(client, tmp_path):
    src = make_media(tmp_path / "meeting.mp4", 20, video=True)
    r = client.post("/prepare", files={"file": ("meeting.mp4", src.open("rb"), "video/mp4")})
    assert r.status_code == 200, r.text
    assert r.json()["chunk_count"] == 1


def test_no_audio_rejected(client, tmp_path):
    src = tmp_path / "silent.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=red:s=160x120:d=3", "-c:v", "libx264", "-preset", "ultrafast",
                    str(src)], check=True)
    r = client.post("/prepare", files={"file": ("silent.mp4", src.open("rb"), "video/mp4")})
    assert r.status_code == 422


def test_requires_file_or_url(client):
    assert client.post("/prepare").status_code == 400
