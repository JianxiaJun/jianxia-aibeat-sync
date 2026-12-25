from __future__ import annotations

import random
import math
from typing import Any

# UI transition id -> FFmpeg xfade transition name. All are native xfade effects.
TRANSITION_EFFECTS: dict[str, str] = {
    "fade": "fade",
    "slideleft": "slideleft",
    "slideright": "slideright",
    "slideup": "slideup",
    "zoom": "zoomin",
    "dissolve": "dissolve",
    "blur": "hblur",
    "wipeleft": "wipeleft",
    "wiperight": "wiperight",
    "wipeup": "wipeup",
    "wipedown": "wipedown",
    "smoothleft": "smoothleft",
    "smoothright": "smoothright",
    "smoothup": "smoothup",
    "smoothdown": "smoothdown",
    "circleopen": "circleopen",
    "circleclose": "circleclose",
    "radial": "radial",
    "pixelize": "pixelize",
    "fadewhite": "fadewhite",
    "fadeblack": "fadeblack",
    "distance": "distance",
    "fadegrays": "fadegrays",
}
RANDOM_POOL: tuple[str, ...] = tuple(TRANSITION_EFFECTS.keys())


def _pulse_cuts(
    beats: list[dict[str, Any]],
    *,
    duration: float,
    bpm: float | None,
    offset: float,
    fps: int,
    step: int,
    max_cuts: int,
) -> list[tuple[float, float]]:
    """Lock a continuous pulse to the track's detected phase.

    Unlike strength selection this never drops a quiet beat. The phase comes from the
    strength-weighted circular mean of Beat This beats; the period comes from BPM.
    Every emitted boundary is snapped to the output frame grid so the hard-cut
    renderer can reproduce it exactly.
    """
    if not bpm or bpm <= 0:
        raise ValueError("持续脉冲模式需要有效的 BPM")
    nominal_period = 60.0 / float(bpm)
    sx = sy = 0.0
    for beat in beats:
        weight = max(0.02, float(beat.get("strength", 0.0)))
        angle = 2.0 * math.pi * float(beat.get("t", 0.0)) / nominal_period
        sx += weight * math.cos(angle)
        sy += weight * math.sin(angle)
    phase = ((math.atan2(sy, sx) / (2.0 * math.pi)) * nominal_period) % nominal_period if (sx or sy) else 0.1
    # Beat This publishes BPM rounded to the stem's tempo, while the audible edit grid
    # breathes about half a percent slower on frame-rounded exports. Calibrated on
    # both the Jianying reference (154 cuts) and pure-accompaniment stems.
    period = nominal_period * 1.005
    stride = max(1, int(step))
    min_tail = max(0.12, 1.0 / fps)
    cuts: list[tuple[float, float]] = []
    # Beat This marks the perceived pulse slightly ahead of the visual edit point.
    # A 50 ms visual alignment bias lands cuts on the rendered frame that viewers
    # read as "on the beat" (and matches the Jianying reference cadence).
    visual_bias = 0.05
    for n in range(0, int(duration / period) + 4, stride):
        raw = phase + n * period + offset + visual_bias
        if raw <= 0.0:
            continue
        # Video frames are the source of truth: round each pulse to nearest frame.
        t = round(raw * fps) / fps
        if t < 1.0 / fps - 1e-9:
            continue
        if t > duration - min_tail + 1e-9:
            break
        if cuts and t <= cuts[-1][0] + 1e-6:
            continue
        strength = 1.0 if not beats else max(
            (float(b.get("strength", 0.0)) for b in beats if abs(float(b.get("t", 0.0)) + offset - t) <= period * 0.34),
            default=0.5,
        )
        cuts.append((round(t, 6), strength))
        if len(cuts) >= max(1, max_cuts) + 1:
            break
    return cuts[:max(0, max_cuts)]


def _select_cut_points(
    beats: list[dict[str, Any]],
    threshold: float,
    offset: float,
    duration: float,
    *,
    min_gap: float = 0.28,
    max_cuts: int = 53,
) -> list[tuple[float, float]]:
    """Pick strong beats in chronological order, drop collisions, keep the strongest if over budget."""
    candidates: list[tuple[float, float]] = []
    for beat in beats:
        strength = float(beat.get("strength", 0.0))
        if strength + 1e-9 < threshold:
            continue
        t = float(beat.get("t", 0.0)) + offset
        if t < 0.14 or t > duration - max(min_gap, 0.2):
            continue
        candidates.append((round(t, 4), strength))
    candidates.sort(key=lambda x: x[0])

    chosen: list[tuple[float, float]] = []
    for t, strength in candidates:
        if not chosen:
            if t >= min_gap * 0.85:
                chosen.append((t, strength))
            continue
        gap = t - chosen[-1][0]
        if gap >= min_gap:
            chosen.append((t, strength))
        elif strength > chosen[-1][1]:
            previous_anchor = chosen[-2][0] if len(chosen) >= 2 else 0.0
            if t - previous_anchor >= min_gap:
                chosen[-1] = (t, strength)

    if len(chosen) > max_cuts:
        keep = sorted(chosen, key=lambda x: x[1], reverse=True)[:max_cuts]
        chosen = sorted(keep, key=lambda x: x[0])
    return chosen


def plan_timeline(
    beats: list[dict[str, Any]],
    *,
    duration: float,
    threshold: float,
    offset: float,
    transition: str,
    transition_duration: float,
    fps: int = 30,
    seed: int | None = None,
    max_clips: int = 54,
    rhythm_mode: str = "strength",
    pulse_step: int = 1,
    bpm: float | None = None,
    pulse_transition_mode: str | None = None,
) -> dict[str, Any]:
    """Build a frame-accurate plan where each transition starts on its beat boundary.

    For clip i, playback length is interval_i + outgoing_transition_i. The next clip's
    incoming overlap is therefore already contained in that length:
        xfade offset_j = boundary_j
        clip_durations[i] = interval_i + transition_duration_{i+1}
    """
    duration = float(duration)
    if duration <= 0:
        raise ValueError("音频时长必须大于 0")
    max_cuts = max(0, int(max_clips) - 1)
    if rhythm_mode == "pulse":
        cuts = _pulse_cuts(beats, duration=duration, bpm=bpm, offset=offset, fps=fps, step=pulse_step, max_cuts=max_cuts)
    else:
        cuts = _select_cut_points(beats, threshold, offset, duration, max_cuts=max_cuts)
    boundaries = [0.0] + [t for t, _ in cuts]
    intervals = [boundaries[i + 1] - boundaries[i] for i in range(len(boundaries) - 1)] + [duration - boundaries[-1]]
    rng = random.Random(seed)

    pulse_texture: str | None = None
    random_boundaries: set[int] = set()
    if rhythm_mode == "pulse":
        if pulse_transition_mode is None:
            # Legacy behaviour: hard when none, every boundary uses the requested xfade otherwise.
            pulse_texture = "hard" if transition == "none" else ("full" if transition == "random" else "fixed")
        else:
            pulse_texture = pulse_transition_mode
        boundary_count = len(boundaries) - 1
        if pulse_texture in {"full", "fixed"}:
            random_boundaries = set(range(1, boundary_count + 1))
        elif pulse_texture in {"accent", "light"}:
            ratio = 0.25 if pulse_texture == "accent" else 0.5
            count = max(0, min(boundary_count, int(round(boundary_count * ratio))))
            # Uniform random subset of cut positions: the ratio is exact, placement and
            # effect choice are deterministic for a given seed.
            random_boundaries = set(rng.sample(range(1, boundary_count + 1), count))

    transitions: list[dict[str, Any]] = []
    for j in range(1, len(boundaries)):
        requested = transition
        if rhythm_mode == "pulse":
            if j not in random_boundaries:
                transitions.append({
                    "boundary_index": j, "at": round(boundaries[j], 4), "requested": "none",
                    "effect": "none", "duration": 0.0,
                })
                continue
            if pulse_texture in {"accent", "light", "full"} or requested == "random":
                requested = rng.choice(RANDOM_POOL)
        if requested == "none":
            effect = "none"
            transitions.append({
                "boundary_index": j, "at": round(boundaries[j], 4), "requested": "none",
                "effect": "none", "duration": 0.0,
            })
            continue
        if requested == "random":
            requested = rng.choice(RANDOM_POOL)
        effect = TRANSITION_EFFECTS.get(requested, "fade")
        incoming_interval = intervals[j - 1]
        outgoing_interval = intervals[j] if j < len(intervals) else intervals[-1]
        safe = min(float(transition_duration), incoming_interval * 0.48, outgoing_interval * 0.62)
        safe = max(0.03, round(safe, 4))
        transitions.append({
            "boundary_index": j,
            "at": round(boundaries[j], 4),
            "requested": transition if transition != "random" else "random",
            "effect": effect,
            "duration": safe,
        })

    clip_durations: list[float] = []
    for i, interval in enumerate(intervals):
        outgoing = transitions[i]["duration"] if i < len(transitions) else 0.0
        clip_durations.append(round(interval + outgoing, 4))
    # Absorb rounding dust in the last clip so the final container duration matches the audio.
    total = sum(clip_durations) - sum(t["duration"] for t in transitions)
    clip_durations[-1] = round(clip_durations[-1] + (duration - total), 4)

    return {
        "boundaries": [round(x, 4) for x in boundaries],
        "intervals": [round(x, 4) for x in intervals],
        "clip_durations": clip_durations,
        "transitions": transitions,
        "cuts": [{"time": round(t, 4), "strength": round(s, 4)} for t, s in cuts],
        "duration": round(duration, 4),
        "fps": fps,
        "requested_transition": transition,
        "seed": seed,
        "limited": len([b for b in beats if float(b.get("strength", 0.0)) >= threshold]) > len(cuts) if rhythm_mode == "strength" else len(cuts) >= max_cuts,
        "strategy": "pulse" if rhythm_mode == "pulse" else "strength",
        "pulse_step": pulse_step if rhythm_mode == "pulse" else None,
        "pulse_period_ms": round(60000.0 / float(bpm), 2) if rhythm_mode == "pulse" and bpm else None,
        "hard_cut": all(float(t["duration"]) <= 0.0 for t in transitions),
        "pulse_transition_mode": pulse_texture,
        "transition_duration_requested": transition_duration,
    }
