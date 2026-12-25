from __future__ import annotations

import os
import time

import pytest
from fastapi.testclient import TestClient

from jianxia import __version__
from jianxia.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_reports_real_runtime(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    data = r.json()
    assert data["brand"] == "剑侠AI卡点工具"
    assert data["version"] == __version__ == "0.3.0"
    assert data["ffmpeg"]["available"] is True
    assert "ffmpeg_render" in data["features"]


def test_demo_session_contains_original_generated_audio_and_media(client):
    r = client.get("/api/v1/demo/session")
    assert r.status_code == 200
    data = r.json()
    assert data["audio"]["filename"].startswith("落日之后")
    kinds = [m["kind"] for m in data["media"]]
    assert kinds.count("image") == 6
    assert kinds.count("video") == 2


def test_demo_audio_runs_real_beat_analysis(client):
    session = client.get("/api/v1/demo/session").json()
    audio = session["audio"]
    r = client.post("/api/v1/analyze", json={"audio_id": audio["id"], "mode": "beat"})
    assert r.status_code == 200, r.text
    analysis = r.json()
    assert analysis["engine"] in {"beat_this-final0", "librosa-dynamic"}
    assert analysis["beat_count"] >= 20
    assert 70 <= analysis["bpm"] <= 180
    assert len(analysis["peaks"]) == 720
    assert all(0.0 <= p <= 1.0 for p in analysis["peaks"])
    assert any(b["strength"] >= analysis["suggested_threshold"] for b in analysis["beats"])
    assert analysis["mode"] == "beat"


def test_audio_upload_validation_and_analysis_error(client):
    bad = client.post("/api/v1/assets/audio", files={"file": ("not-audio.exe", b"MZ-test", "application/octet-stream")})
    assert bad.status_code == 415
    fake = client.post("/api/v1/assets/audio", files={"file": ("broken.mp3", b"this is not an mp3 file", "audio/mpeg")})
    assert fake.status_code == 200
    asset_id = fake.json()["id"]
    try:
        res = client.post("/api/v1/analyze", json={"audio_id": asset_id, "mode": "beat"})
        assert res.status_code == 422
        assert "解码" in res.json()["detail"] or "音轨" in res.json()["detail"]
    finally:
        app.state.store.remove(asset_id)


def test_render_request_validation(client):
    assert client.post("/api/v1/render", json={"audio_id": "missing", "media_ids": []}).status_code == 404
    assert client.get("/api/v1/jobs/job_missing").status_code == 404


@pytest.mark.skipif(os.environ.get("JX_RUN_RENDER_TESTS") != "1", reason="set JX_RUN_RENDER_TESTS=1 for full CPU FFmpeg render")
def test_full_image_beat_sync_render_with_lut_and_xfade(client):
    session = client.get("/api/v1/demo/session").json()
    payload = {
        "audio_id": session["audio"]["id"],
        "media_ids": [m["id"] for m in session["media"] if m["kind"] == "image"],
        "mode": "image", "aspect": "portrait", "fps": 30, "transition": "random",
        "transition_duration": 0.09, "threshold": 0.55, "lut": "cinema",
        "sort": "random", "detect_mode": "beat", "seed": 20260929,
    }
    created = client.post("/api/v1/render", json=payload)
    assert created.status_code == 200, created.text
    job_id = created.json()["id"]
    deadline = time.time() + 120
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.5)
    assert job["status"] == "succeeded", job.get("error") or job
    result = job["result"]
    assert result["width"] == 1080 and result["height"] == 1920
    assert result["video_codec"] == "h264" and result["audio_codec"] == "aac"
    assert result["segments"] >= 5
    assert result["size_bytes"] > 100_000
    assert abs(result["duration"] - 24.0) < 0.25
    assert result["cuts_used"] == len(result["timeline"]["boundaries"]) - 1
    assert all(t["effect"] in {"fade", "slideleft", "slideright", "slideup", "zoomin", "dissolve", "hblur"} for t in result["timeline"]["transitions"])


@pytest.mark.skipif(os.environ.get("JX_RUN_RENDER_TESTS") != "1", reason="set JX_RUN_RENDER_TESTS=1 for full CPU FFmpeg render")
def test_cancel_running_render_stops_ffmpeg_and_cleans_partial_output(client):
    session = client.get("/api/v1/demo/session").json()
    payload = {
        "audio_id": session["audio"]["id"],
        "media_ids": [m["id"] for m in session["media"] if m["kind"] == "image"],
        "mode": "image", "aspect": "portrait", "fps": 30, "transition": "random",
        "transition_duration": 0.09, "threshold": 0.36, "lut": "cinema",
        "sort": "random", "detect_mode": "beat", "seed": 7,
    }
    before = {p.name for p in app.state.settings.outputs_dir.glob("*.mp4")}
    created = client.post("/api/v1/render", json=payload)
    assert created.status_code == 200, created.text
    job_id = created.json()["id"]
    deadline = time.time() + 30
    progress = 0
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        progress = job["progress"]
        if job["status"] == "running" and progress >= 15:
            break
        if job["status"] in {"succeeded", "failed", "cancelled"}:
            break
        time.sleep(0.12)
    assert job["status"] == "running" and progress >= 15, job
    cancelled = client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "running"  # cooperative cancellation requested
    deadline = time.time() + 15
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] not in {"queued", "running"}:
            break
        time.sleep(0.15)
    assert job["status"] == "cancelled", job
    assert job["result"] is None and job["error"] is None
    assert "取消" in job["message"]
    # Partial .mp4 and its job workspace must be gone; completed outputs stay untouched.
    after = {p.name for p in app.state.settings.outputs_dir.glob("*.mp4")}
    assert after == before
    assert not (app.state.settings.jobs_dir / job_id).exists()
    assert client.post(f"/api/v1/jobs/{job_id}/cancel").status_code == 409
