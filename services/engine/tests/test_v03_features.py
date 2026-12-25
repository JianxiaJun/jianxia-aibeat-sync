from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jianxia.main import app

HEAVY = os.environ.get("JX_RUN_FEATURE_TESTS") == "1"
FIXTURES = app.state.settings.data_dir / "test-fixtures"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def wait_job(client, response, timeout=180):
    assert response.status_code == 200, response.text
    job_id = response.json()["id"]
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in {"succeeded", "failed", "cancelled"}:
            return job
        time.sleep(0.25)
    raise AssertionError("job timeout")


@pytest.mark.skipif(not HEAVY, reason="set JX_RUN_FEATURE_TESTS=1 for Demucs CPU inference")
def test_demucs_vocal_separation_and_segments(client):
    response = client.post("/api/v1/vocal/separate", json={"audio_id": "demo_luori_track", "split_seconds": 6})
    job = wait_job(client, response, 180)
    assert job["status"] == "succeeded", job.get("error")
    res = job["result"]
    assert res["engine"] == "demucs-htdemucs" and abs(res["duration"] - 24.0) < 0.1
    assert res.get("device_used") in {"cuda", "cpu"} and res.get("device_name")
    assert res.get("inference_ms") is not None and res["inference_ms"] > 0
    assert res["vocals"]["size"] > 1_000_000 and res["accompaniment"]["size"] > 1_000_000
    assert res["vocals"]["url"].startswith("/outputs/vocal/")
    assert len(res["segments"]) == 4
    assert res["segments"][0]["start"] == 0.0 and res["segments"][-1]["end"] == 24.0
    assert all(seg["vocals"]["size"] > 100_000 and seg["accompaniment"]["size"] > 100_000 for seg in res["segments"])
    # Served stems are real WAV audio.
    head = client.get(res["vocals"]["url"]).content[:12]
    assert head[:4] == b"RIFF" and head[8:12] == b"WAVE"


@pytest.mark.skipif(not HEAVY, reason="set JX_RUN_FEATURE_TESTS=1 for full audio toolbox checks")
def test_audio_toolbox_all_nine_modes(client):
    base = {"audio_id": "demo_luori_track", "output_format": "mp3", "mp3_bitrate": "192k"}
    cases = [
        ("composite", {"start_time": 1.5, "end_time": 8.5, "volume_db": 3, "normalize": True, "fade_in": 0.5, "fade_out": 1.0, "output_format": "wav"}),
        ("trim", {"start_time": 2, "end_time": 6, "output_format": "ogg"}),
        ("volume", {"volume_db": -6, "normalize": True, "output_format": "flac"}),
        ("fade", {"fade_in": 2, "fade_out": 2, "output_format": "wav"}),
        ("silence_remove", {"silence_db": -38, "output_format": "wav"}),
        ("pitch_tempo", {"pitch_semitones": 3, "tempo": 1.15, "output_format": "wav"}),
        ("effects", {"effect": "reverb", "output_format": "mp3"}),
        ("denoise", {"denoise_strength": 18, "output_format": "wav"}),
        ("smart_split", {"split_top_db": 35, "min_segment_seconds": 0.8, "output_format": "mp3"}),
    ]
    for mode, extra in cases:
        job = wait_job(client, client.post("/api/v1/audio/process", json={**base, **extra, "mode": mode}), 60)
        assert job["status"] == "succeeded", f"{mode}: {job.get('error')}"
        res = job["result"]
        assert res["mode"] == mode and res["outputs"]
        assert all(o["size"] > 1000 and o["duration"] > 0.2 for o in res["outputs"])
        assert res["applied_filters"]
        assert res["log"]
    composite = res  # last is smart_split; verify specific behaviors separately below


@pytest.mark.skipif(not HEAVY, reason="set JX_RUN_FEATURE_TESTS=1 for pause analysis checks")
def test_pause_removal_and_smart_split_on_paused_fixture(client):
    import numpy as np
    import soundfile as sf
    FIXTURES.mkdir(parents=True, exist_ok=True)
    wav = FIXTURES / "pauses-demo.wav"
    sr = 44100
    t = np.arange(int(1.4 * sr)) / sr
    tone = (0.35 * np.sin(2 * np.pi * 330 * t) * np.exp(-t / 1.2)).astype("float32")
    y = np.concatenate([np.zeros(int(.5 * sr), dtype="float32"), tone, np.zeros(int(.75 * sr), dtype="float32"), tone * .85, np.zeros(int(.6 * sr), dtype="float32"), tone * .9, np.zeros(int(.4 * sr), dtype="float32")])
    sf.write(str(wav), y, sr, subtype="PCM_16")
    asset = client.post("/api/v1/assets/audio", files={"file": ("pauses-demo.wav", wav.read_bytes(), "audio/wav")}).json()
    try:
        removed = wait_job(client, client.post("/api/v1/audio/process", json={"audio_id": asset["id"], "mode": "silence_remove", "silence_db": -32, "output_format": "wav"}), 30)["result"]
        assert removed["removed_silence_seconds"] > 1.0
        assert removed["output_duration"] < removed["input_duration"] - 1.0
        split = wait_job(client, client.post("/api/v1/audio/process", json={"audio_id": asset["id"], "mode": "smart_split", "split_top_db": 30, "min_segment_seconds": 0.3, "output_format": "wav"}), 60)["result"]
        assert len(split["outputs"]) == 3
        assert all(1.0 < o["duration"] < 2.0 for o in split["outputs"])
        assert all(o["url"].endswith(".wav") for o in split["outputs"])
    finally:
        app.state.store.remove(asset["id"])


def ensure_scene_fixture() -> Path:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    target = FIXTURES / "multiscene-demo.mp4"
    if target.exists():
        return target
    ffmpeg = shutil.which(app.state.settings.ffmpeg_bin) or app.state.settings.ffmpeg_bin
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=duration=2.2:size=640x360:rate=30",
           "-f", "lavfi", "-i", "smptebars=duration=2.0:size=640x360:rate=30", "-f", "lavfi", "-i", "rgbtestsrc=duration=2.2:size=640x360:rate=30",
           "-f", "lavfi", "-i", "sine=frequency=440:duration=6.4", "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
           "-map", "[v]", "-map", "3:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(target)]
    subprocess.run(cmd, check=True, timeout=60)
    return target


@pytest.mark.skipif(not HEAVY, reason="set JX_RUN_FEATURE_TESTS=1 for PySceneDetect and FFmpeg scene re-encode")
def test_scene_split_produces_three_real_mp4_clips(client):
    video = ensure_scene_fixture()
    rec = app.state.store.register_local_media(video, "video")
    try:
        job = wait_job(client, client.post("/api/v1/video/scene-split", json={"video_ids": [rec["id"]], "threshold": 27, "min_scene_frames": 15, "reencode": True}), 60)
        assert job["status"] == "succeeded", job.get("error")
        res = job["result"]
        assert res["detector"] == "PySceneDetect ContentDetector" and res["total_clips"] == 3
        scenes = res["inputs"][0]["scenes"]
        assert [s["index"] for s in scenes] == [1, 2, 3]
        assert abs(scenes[0]["start"]) < 0.01 and abs(scenes[-1]["end"] - 6.4) < 0.12
        assert all(s["size"] > 8000 and s["duration"] > 1.5 for s in scenes)
        first = client.get(scenes[0]["url"]).content[:16]
        assert first[4:8] == b"ftyp"
    finally:
        app.state.store.remove(rec["id"])


def test_v03_feature_endpoints_validate_missing_assets(client):
    assert client.post("/api/v1/vocal/separate", json={"audio_id": "missing", "split_seconds": 0}).status_code == 404
    assert client.post("/api/v1/audio/process", json={"audio_id": "missing", "mode": "trim"}).status_code == 404
    assert client.post("/api/v1/video/scene-split", json={"video_ids": ["missing"], "threshold": 27, "min_scene_frames": 15}).status_code == 404
    health = client.get("/api/v1/health").json()
    assert {"vocal_separation", "audio_toolbox", "scene_split"} <= set(health["features"])
