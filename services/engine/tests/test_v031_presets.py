from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from jianxia.main import app
from jianxia.render.timeline import plan_timeline
from jianxia.schemas.api import RenderRequest

HEAVY = os.environ.get("JX_RUN_FEATURE_TESTS") == "1"


def reference_analysis() -> dict:
    path = app.state.settings.cache_dir / "analysis_jianying_reference_20261221_strong.json"
    if not path.exists():
        pytest.skip("reference analysis cache not present")
    return json.loads(path.read_text(encoding="utf-8"))


def test_pulse_grid_reproduces_reference_cadence_and_hard_cuts():
    analysis = reference_analysis()
    plan = plan_timeline(
        analysis["beats"], duration=65.178, threshold=0.5, offset=0, transition="none",
        transition_duration=0.09, fps=30, seed=1, max_clips=720, rhythm_mode="pulse",
        pulse_step=1, bpm=analysis["bpm"],
    )
    # Jianying reference: 154 cuts / 155 shots, ~0.42s cadence.
    assert len(plan["cuts"]) == 154
    assert len(plan["boundaries"]) == 155
    assert plan["hard_cut"] is True and plan["strategy"] == "pulse" and plan["limited"] is False
    assert plan["boundaries"][:6] == [0.0, 0.1, 0.5333, 0.9333, 1.3667, 1.8]
    assert plan["transitions"] and all(t["effect"] == "none" and t["duration"] == 0.0 for t in plan["transitions"])
    # Every boundary is an exact 30-fps frame and the cadence never drops weak beats.
    # Boundaries are serialized to 4 decimals; allow that rounding, not frame drift.
    assert all(abs(t * 30 - round(t * 30)) < 0.006 for t in plan["boundaries"])
    interior = plan["intervals"][1:-1]  # exclude opening 0.1s and final audio tail
    assert min(interior) >= 0.4 and max(interior) <= 0.4668
    assert 0.43 <= sorted(interior)[len(interior) // 2] <= 0.434
    # Hard cuts never overlap; only the final clip absorbs sub-millisecond rounding dust.
    assert all(abs(c - d) < 0.001 for c, d in zip(plan["clip_durations"][:-1], plan["intervals"][:-1]))


def test_soft_pulse_is_two_beats_and_keeps_dissolve():
    analysis = reference_analysis()
    fast = plan_timeline(analysis["beats"], duration=65.178, threshold=.5, offset=0, transition="none", transition_duration=.09, fps=30, seed=1, max_clips=54, rhythm_mode="pulse", pulse_step=1, bpm=analysis["bpm"])
    soft = plan_timeline(analysis["beats"], duration=65.178, threshold=.5, offset=0, transition="dissolve", transition_duration=.18, fps=30, seed=1, max_clips=54, rhythm_mode="pulse", pulse_step=2, bpm=analysis["bpm"])
    assert soft["limited"] is True
    # xfade mode remains on the safe 54-shot budget; pulse every second fundamental beat.
    assert len(soft["cuts"]) == 53 and len(fast["cuts"]) == 53
    assert soft["limited"] is True and fast["limited"] is True
    assert soft["transitions"][0]["effect"] == "dissolve" and soft["transitions"][0]["duration"] > 0
    assert soft["hard_cut"] is False
    first_gaps = [soft["boundaries"][i + 1] - soft["boundaries"][i] for i in range(1, 5)]
    assert all(0.8 <= g <= 0.88 for g in first_gaps)


def test_preset_request_validation_and_backward_compatible_defaults():
    base = dict(audio_id="a", media_ids=["m"], mode="image", aspect="portrait", fps=30, transition="none", transition_duration=.09, threshold=.5, beat_offset=0, lut="none", sort="name", detect_mode="strong")
    req = RenderRequest(**base, beat_preset="pulse", rhythm_mode="pulse", pulse_step=1)
    assert req.transition == "none" and req.rhythm_mode == "pulse" and req.beat_preset == "pulse"
    legacy = RenderRequest(**{**base, "transition": "random"})
    assert legacy.rhythm_mode == "strength" and legacy.beat_preset == "custom" and legacy.pulse_step == 1
    with pytest.raises(ValidationError):
        RenderRequest(**base, rhythm_mode="pulse", pulse_step=0)


@pytest.mark.skipif(not HEAVY, reason="set JX_RUN_FEATURE_TESTS=1 for a real 155-shot chunked render")
def test_dense_hard_cut_renderer_breaks_54_shot_limit():
    store = app.state.store
    audio = store.get("aud_user_ref65_mix")
    media = [m for m in store.list("image") if m.get("source") == "demo" and Path(m["path"]).exists()]
    if not audio or not Path(audio["path"]).exists() or not media:
        pytest.skip("reference audio asset or demo images unavailable")
    payload = {
        "audio_id": audio["id"], "media_ids": [m["id"] for m in media[:6]], "mode": "image", "aspect": "portrait",
        "fps": 30, "transition": "none", "transition_duration": 0.09, "threshold": 0.5, "beat_offset": 0.0,
        "lut": "none", "sort": "name", "detect_mode": "strong", "seed": 7,
        "beat_preset": "pulse", "rhythm_mode": "pulse", "pulse_step": 1,
    }
    with TestClient(app) as client:
        response = client.post("/api/v1/render", json=payload)
        assert response.status_code == 200, response.text
        job_id = response.json()["id"]
        import time
        deadline = time.time() + 240
        while time.time() < deadline:
            job = client.get(f"/api/v1/jobs/{job_id}").json()
            if job["status"] in {"succeeded", "failed", "cancelled"}:
                break
            time.sleep(0.3)
        assert job["status"] == "succeeded", job.get("error")
        result = job["result"]
        assert result["segments"] == 155 and result["cuts_used"] == 154
        assert result["segments"] > app.state.settings.max_render_cost
        assert result["rhythm_mode"] == "pulse" and result["beat_preset"] == "pulse" and result["hard_cut"] is True
        assert result["render_strategy"] == "hard_cut_chunked" and result["chunks_rendered"] == 9
        assert result["transition_requested"] == "none" and result["limited"] is False
        assert result["width"] == 1080 and result["height"] == 1920 and result["fps"] == 30
        assert abs(result["duration"] - 65.178) < 0.08
        assert result["audio_duration"] == 65.178
        assert len(result["timeline"]["boundaries"]) == 155
        assert all(t["effect"] == "none" and t["duration"] == 0.0 for t in result["timeline"]["transitions"])
        assert Path(app.state.settings.outputs_dir / result["filename"]).exists()
