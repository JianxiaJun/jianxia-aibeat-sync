from __future__ import annotations

import json
import os
import time

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from jianxia.main import app
from jianxia.render.timeline import RANDOM_POOL, TRANSITION_EFFECTS, plan_timeline
from jianxia.schemas.api import RenderRequest

HEAVY = os.environ.get("JX_RUN_FEATURE_TESTS") == "1"


def ref_beats():
    path = app.state.settings.cache_dir / "analysis_jianying_reference_20261221_strong.json"
    if not path.exists():
        pytest.skip("reference analysis cache unavailable")
    return json.loads(path.read_text(encoding="utf-8"))


def pulse_plan(analysis, texture, transition="random", duration=0.07, seed=20261221):
    return plan_timeline(
        analysis["beats"], duration=65.178, threshold=0.5, offset=0, transition=transition,
        transition_duration=duration, fps=30, seed=seed, max_clips=720, rhythm_mode="pulse",
        pulse_step=1, bpm=analysis["bpm"], pulse_transition_mode=texture,
    )


def test_pulse_texture_ratios_effects_and_overlap_accounting():
    analysis = ref_beats()
    expected = {"hard": 0, "accent": 38, "light": 77, "full": 154, "fixed": 154}
    for texture, count in expected.items():
        transition = "dissolve" if texture == "fixed" else ("none" if texture == "hard" else "random")
        plan = pulse_plan(analysis, texture, transition)
        used = [t for t in plan["transitions"] if t["duration"] > 0]
        assert len(plan["cuts"]) == 154 and len(plan["boundaries"]) == 155
        assert len(used) == count, texture
        assert plan["pulse_transition_mode"] == texture
        assert plan["hard_cut"] is (texture == "hard")
        assert plan["limited"] is False
        # Hard boundaries have zero overlap; xfade boundaries extend previous shot by exact duration.
        for j, tr in enumerate(plan["transitions"], start=1):
            if tr["duration"] > 0:
                assert tr["effect"] in set(TRANSITION_EFFECTS.values()) and 0.03 <= tr["duration"] <= 0.07
                assert abs(plan["clip_durations"][j - 1] - (plan["intervals"][j - 1] + tr["duration"])) < 0.001
            else:
                assert tr["effect"] == "none" and tr["duration"] == 0
                assert abs(plan["clip_durations"][j - 1] - plan["intervals"][j - 1]) < 0.001
        if texture == "fixed":
            assert all(t["effect"] == "dissolve" for t in used)
        if texture in {"accent", "light", "full"}:
            assert {t["effect"] for t in used} <= set(TRANSITION_EFFECTS.values())
            assert all(t["requested"] == "random" for t in used)
        # Cut timing is never changed by the texture choice.
        assert plan["boundaries"] == pulse_plan(analysis, "hard", "none")["boundaries"]


def test_pulse_texture_is_seeded_and_duration_is_safe():
    analysis = ref_beats()
    a = pulse_plan(analysis, "accent", seed=7)
    b = pulse_plan(analysis, "accent", seed=7)
    c = pulse_plan(analysis, "accent", seed=8)
    assert [(t["boundary_index"], t["effect"]) for t in a["transitions"]] == [(t["boundary_index"], t["effect"]) for t in b["transitions"]]
    assert [(t["boundary_index"], t["effect"]) for t in a["transitions"]] != [(t["boundary_index"], t["effect"]) for t in c["transitions"]]
    slow = pulse_plan(analysis, "light", duration=0.09)
    used = [t for t in slow["transitions"] if t["duration"] > 0]
    assert used and max(t["duration"] for t in used) <= 0.09
    # No transition may exceed the safe incoming/outgoing limits.
    for j, tr in enumerate(slow["transitions"], start=1):
        if tr["duration"] > 0:
            assert tr["duration"] <= slow["intervals"][j - 1] * 0.48 + 0.00011


def test_request_accepts_texture_and_rejects_unknown_value():
    base = dict(audio_id="a", media_ids=["m"], mode="image", aspect="portrait", fps=30, transition="random", transition_duration=.07, threshold=.5, beat_offset=0, lut="none", sort="name", detect_mode="strong", rhythm_mode="pulse", beat_preset="pulse")
    for texture in ["hard", "accent", "light", "full", "fixed"]:
        assert RenderRequest(**base, pulse_transition_mode=texture).pulse_transition_mode == texture
    with pytest.raises(ValidationError):
        RenderRequest(**base, pulse_transition_mode="sometimes")


@pytest.mark.skipif(not HEAVY, reason="set JX_RUN_FEATURE_TESTS=1 for a real mixed transition render")
def test_full_random_pulse_real_render_keeps_timing():
    store = app.state.store
    audio = store.get("demo_luori_track")
    media = [m for m in store.list("image") if m.get("source") == "demo"]
    if not audio or not media:
        pytest.skip("demo assets unavailable")
    payload = {
        "audio_id": audio["id"], "media_ids": [m["id"] for m in media[:6]], "mode": "image", "aspect": "portrait",
        "fps": 30, "transition": "random", "transition_duration": 0.07, "threshold": 0.5, "beat_offset": 0.0,
        "lut": "none", "sort": "name", "detect_mode": "beat", "seed": 42, "beat_preset": "pulse",
        "rhythm_mode": "pulse", "pulse_step": 1, "pulse_transition_mode": "full",
    }
    with TestClient(app) as client:
        r = client.post("/api/v1/render", json=payload)
        assert r.status_code == 200, r.text
        job_id = r.json()["id"]
        deadline = time.time() + 180
        while time.time() < deadline:
            job = client.get(f"/api/v1/jobs/{job_id}").json()
            if job["status"] in {"succeeded", "failed", "cancelled"}:
                break
            time.sleep(0.3)
        assert job["status"] == "succeeded", job.get("error")
        result = job["result"]
        assert result["render_strategy"] == "pulse_mixed_chunked" and result["pulse_transition_mode"] == "full"
        assert result["hard_cut"] is False and result["xfade_count"] == result["cuts_used"]
        assert result["segments"] == 53 and result["duration"] == 24.0 and result["fps"] == 30
        assert result["chunks_rendered"] == 3
        used = [t for t in result["timeline"]["transitions"] if t["duration"] > 0]
        assert len(used) == 52 and all(t["effect"] in set(TRANSITION_EFFECTS.values()) and t["duration"] == 0.07 for t in used)
        assert len({t["effect"] for t in used}) >= 4
        assert (app.state.settings.outputs_dir / result["filename"]).exists()
