from __future__ import annotations

import pytest

from jianxia.render.timeline import TRANSITION_EFFECTS, plan_timeline


def beats(period: float = 0.5, count: int = 20, strength: float = 0.8):
    return [{"t": round(i * period + 0.2, 4), "strength": strength if i % 2 == 0 else 0.3} for i in range(count)]


def test_no_selected_beats_still_produces_one_full_clip():
    plan = plan_timeline(beats(), duration=10.0, threshold=0.99, offset=0.0, transition="random", transition_duration=0.09)
    assert plan["boundaries"] == [0.0]
    assert plan["clip_durations"] == [10.0]
    assert plan["transitions"] == []


def test_boundaries_follow_threshold_and_beat_offset():
    result = beats()
    base = plan_timeline(result, duration=10.0, threshold=0.7, offset=0.0, transition="fade", transition_duration=0.09)
    shifted = plan_timeline(result, duration=10.0, threshold=0.7, offset=0.12, transition="fade", transition_duration=0.09)
    # The very first accent is 0.2 s from the start, closer than the minimum shot gap, so it is skipped.
    assert len(base["cuts"]) == 9
    assert base["cuts"][0]["time"] == pytest.approx(1.2)
    # Shifting +0.12 s opens up room for the opening accent; all ten accents now survive.
    assert shifted["cuts"][0]["time"] == pytest.approx(0.32)
    assert len(shifted["cuts"]) == 10


def test_xfade_clip_durations_preserve_exact_audio_duration():
    for style in (*TRANSITION_EFFECTS.keys(), "random"):
        plan = plan_timeline(beats(period=0.469, count=52, strength=0.9), duration=24.0, threshold=0.52, offset=0.0, transition=style, transition_duration=0.09, seed=42, fps=30)
        total = sum(plan["clip_durations"]) - sum(t["duration"] for t in plan["transitions"])
        assert total == pytest.approx(24.0, abs=0.002)
        assert all(t["duration"] >= 0.03 for t in plan["transitions"])
        assert len(plan["clip_durations"]) == len(plan["boundaries"]) == len(plan["intervals"])
        for i in range(len(plan["transitions"])):
            assert plan["transitions"][i]["at"] == pytest.approx(plan["boundaries"][i + 1])
            # Previous clip is long enough for xfade to finish exactly on the cumulative boundary.
            assert plan["clip_durations"][i] >= plan["transitions"][i]["duration"]


def test_transition_mapping_is_native_xfade_names():
    assert TRANSITION_EFFECTS["zoom"] == "zoomin"
    assert TRANSITION_EFFECTS["blur"] == "hblur"
    plan = plan_timeline(beats(), duration=10.0, threshold=0.7, offset=0.0, transition="zoom", transition_duration=0.1)
    assert {t["effect"] for t in plan["transitions"]} == {"zoomin"}


def test_random_transitions_are_seeded_and_reproducible():
    a = plan_timeline(beats(), duration=10.0, threshold=0.7, offset=0.0, transition="random", transition_duration=0.09, seed=20260929)
    b = plan_timeline(beats(), duration=10.0, threshold=0.7, offset=0.0, transition="random", transition_duration=0.09, seed=20260929)
    c = plan_timeline(beats(), duration=10.0, threshold=0.7, offset=0.0, transition="random", transition_duration=0.09, seed=7)
    assert [t["effect"] for t in a["transitions"]] == [t["effect"] for t in b["transitions"]]
    assert [t["effect"] for t in a["transitions"]] != [t["effect"] for t in c["transitions"]]


def test_short_intervals_automatically_shrink_transition_duration():
    fast = [{"t": 0.2 + i * 0.16, "strength": 0.9} for i in range(12)]
    plan = plan_timeline(fast, duration=2.5, threshold=0.5, offset=0.0, transition="fade", transition_duration=0.25, max_clips=30)
    assert all(t["duration"] < 0.25 for t in plan["transitions"])
    assert all(t["duration"] >= 0.03 for t in plan["transitions"])


def test_clip_budget_keeps_the_strongest_accents():
    many = [{"t": 0.4 + i * 0.32, "strength": 0.55 + 0.004 * i} for i in range(60)]
    plan = plan_timeline(many, duration=24.0, threshold=0.5, offset=0.0, transition="fade", transition_duration=0.09, max_clips=12)
    assert len(plan["boundaries"]) <= 12
    assert plan["limited"] is True
    assert min(c["strength"] for c in plan["cuts"]) >= 0.55 + 0.004 * (60 - 11)
