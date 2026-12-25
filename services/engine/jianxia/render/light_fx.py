"""Real, rendered video light effects layered after LUT grading.

The static LUTs remain untouched. This module prepares compact procedural RGBA
assets (edge ambient light, directional sweeping light, rounded border mask) that
FFmpeg overlays onto the final picture before the delivery encode. All effects are
burned into the exported MP4; none of this is a UI/CSS decoration.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np

FX_MODES = ("off", "breath", "ambient", "sweep", "border", "full")
FX_DIRECTIONS = ("auto", "down", "up", "right", "left")
FX_MODE_LABELS = {
    "off": "关闭", "breath": "轻呼吸柔光", "ambient": "四向氛围光",
    "sweep": "方向扫光", "border": "绕边追光", "full": "舞台全套",
}
FX_DIRECTION_LABELS = {"auto": "自动轮换", "down": "自上而下", "up": "自下而上", "right": "从左到右", "left": "从右到左"}

# RGB light colours sampled from each static LUT's personality.
PALETTES: dict[str, tuple[tuple[int, int, int], ...]] = {
    "none": ((255, 238, 211), (197, 219, 255), (255, 250, 238)),
    "cinema": ((255, 174, 96), (74, 202, 207), (255, 221, 167)),
    "warm": ((255, 207, 132), (255, 154, 115), (255, 232, 185)),
    "neon": ((255, 86, 207), (111, 100, 255), (82, 218, 255)),
    "forest": ((135, 235, 178), (82, 192, 192), (211, 250, 214)),
    "ice": ((157, 231, 255), (70, 151, 255), (221, 246, 255)),
    "blackgold": ((255, 203, 112), (176, 124, 62), (255, 235, 175)),
    "sakura": ((255, 178, 210), (255, 222, 234), (203, 180, 255)),
    "sunset": ((255, 148, 109), (255, 187, 106), (225, 112, 180)),
    "midnight": ((119, 177, 255), (91, 114, 196), (190, 224, 255)),
    "lime": ((194, 246, 115), (86, 221, 190), (239, 255, 194)),
    "vintage": ((240, 204, 143), (194, 160, 132), (255, 229, 188)),
    "mono": ((241, 244, 250), (165, 176, 190), (255, 255, 255)),
    "random": ((255, 116, 194), (99, 193, 255), (186, 150, 255)),
}
PALETTE_LABELS = {
    "none": "珠光暖白 / 冷银", "cinema": "琥珀金 / 青绿", "warm": "暖金 / 蜜桃",
    "neon": "粉紫 / 电蓝", "forest": "薄荷绿 / 青绿", "ice": "冰白 / 电蓝",
    "blackgold": "香槟金 / 古铜", "sakura": "樱粉 / 珠光白", "sunset": "珊瑚橙 / 玫瑰粉",
    "midnight": "月白 / 冷蓝", "lime": "黄绿 / 薄荷青", "vintage": "泛黄暖光 / 奶油",
    "mono": "银白 / 冷灰", "random": "多彩动态光",
}


def _palette(lut: str) -> tuple[tuple[int, int, int], ...]:
    return PALETTES.get(lut, PALETTES["none"])


def _hex(rgb: tuple[int, int, int]) -> str:
    return "0x%02X%02X%02X" % rgb


def breath_period(bpm: float | None) -> float:
    """Four beats per calm breath, clamped to a gentle one-bar-like cycle."""
    if not bpm or bpm <= 0:
        return 2.8
    return max(1.6, min(3.4, 240.0 / float(bpm)))


def _low_size(width: int, height: int) -> tuple[int, int]:
    if width > height:
        return 320, 180
    if height > width:
        return 180, 320
    return 220, 220


def _write_png(path: Path, image: np.ndarray) -> None:
    """Write a PNG through Python file I/O. OpenCV imwrite drops files on Windows Unicode paths."""
    ok, encoded = cv2.imencode(".png", image)
    if not ok or encoded is None:
        raise RuntimeError(f"无法编码动态光效图片：{path.name}")
    path.write_bytes(encoded.tobytes())
    if not path.is_file() or path.stat().st_size < 32:
        raise RuntimeError(f"无法写入动态光效图片：{path}")


def _ambient_png(path: Path, width: int, height: int, palette: tuple[tuple[int, int, int], ...], opacity: float) -> None:
    lw, lh = _low_size(width, height)
    x = np.linspace(-1.0, 1.0, lw, dtype=np.float32)[None, :]
    y = np.linspace(-1.0, 1.0, lh, dtype=np.float32)[:, None]
    # Four-sided backlight: strongest at the frame edges, transparent in the centre.
    ax, ay = np.abs(x), np.abs(y)
    edge = np.maximum(np.power(ax, 2.35), np.power(ay, 2.35))
    mix = np.clip(0.5 + 0.34 * x + 0.18 * y, 0.0, 1.0)
    a, b = palette[0], palette[1]
    rgb = np.empty((lh, lw, 4), dtype=np.float32)
    for channel in range(3):
        rgb[:, :, channel] = a[channel] + (b[channel] - a[channel]) * mix
    rgb[:, :, 3] = np.clip(opacity * edge, 0.0, 0.60) * 255.0
    rgba = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba = cv2.resize(rgba, (width, height), interpolation=cv2.INTER_CUBIC)
    _write_png(path, rgba[:, :, [2, 1, 0, 3]])  # OpenCV encodes BGRA and writes PNG RGBA.


def _sweep_raw(path: Path, width: int, height: int, fps: int, palette: tuple[tuple[int, int, int], ...], opacity: float, direction: str) -> tuple[int, int, int, float]:
    """Write a compact low-resolution RGBA light sweep loop as raw frames."""
    lw, lh = _low_size(width, height)
    x = np.linspace(-1.0, 1.0, lw, dtype=np.float32)[None, :]
    y = np.linspace(-1.0, 1.0, lh, dtype=np.float32)[:, None]
    directions = ["down", "right", "up", "left"] if direction == "auto" else [direction]
    segment_frames = max(18, int(round(fps * (0.9 if direction == "auto" else 1.45))))
    total_frames = segment_frames * len(directions)
    sigma = 0.135
    a, b = palette[0], palette[1]
    with path.open("wb") as handle:
        for frame in range(total_frames):
            seg = frame // segment_frames
            local = (frame % segment_frames) / float(segment_frames)
            mode = directions[seg]
            forward = 1.25 - 1.5 * local  # right->left / bottom->top
            backward = -0.25 + 1.5 * local  # left->right / top->bottom
            if mode == "right":
                axis, lateral, center = x, y, backward
            elif mode == "left":
                axis, lateral, center = x, y, forward
            elif mode == "down":
                axis, lateral, center = y, x, backward
            else:
                axis, lateral, center = y, x, forward
            band = np.exp(-0.5 * np.square((axis - center) / sigma))
            envelope = max(0.0, math.sin(math.pi * local)) ** 0.8
            mix = np.clip(0.5 + 0.42 * lateral, 0.0, 1.0)
            rgba = np.empty((lh, lw, 4), dtype=np.uint8)
            alpha = np.clip(opacity * envelope * band, 0.0, 0.65)[..., None]
            for channel, key in enumerate((2, 1, 0)):  # rawvideo RGBA
                rgba[:, :, key] = np.clip((a[channel] + (b[channel] - a[channel]) * mix) * np.ones((lh, lw), dtype=np.float32), 0, 255).astype(np.uint8)
            rgba[:, :, 3] = np.clip(alpha[..., 0] * 255.0, 0, 255).astype(np.uint8)
            handle.write(rgba.tobytes())
    return lw, lh, total_frames, total_frames / float(fps)


def _border_mask(path: Path, width: int, height: int, opacity: float) -> None:
    """Antialiased rounded-rectangle light guide; this is only an alpha mask."""
    inset = max(6.0, min(width, height) * 0.009)
    radius = max(18.0, min(width, height) * 0.043)
    cx, cy = (width - 1) * 0.5, (height - 1) * 0.5
    hx, hy = width * 0.5 - inset, height * 0.5 - inset
    xs = np.arange(width, dtype=np.float32)[None, :] - cx
    ys = np.arange(height, dtype=np.float32)[:, None] - cy
    qx, qy = np.abs(xs) - (hx - radius), np.abs(ys) - (hy - radius)
    distance = np.sqrt(np.square(np.maximum(qx, 0.0)) + np.square(np.maximum(qy, 0.0))) + np.minimum(np.maximum(qx, qy), 0.0) - radius
    sigma = max(1.7, min(width, height) * 0.0019)
    ring = np.exp(-0.5 * np.square(distance / sigma))
    mask = np.clip(ring * opacity * 255.0, 0, 255).astype(np.uint8)
    _write_png(path, mask)


def prepare_assets(*, work_dir: Path, width: int, height: int, fps: int, mode: str, intensity: int, direction: str, lut: str) -> dict[str, Any]:
    """Generate only the tiny procedural assets required by the selected mode."""
    palette = _palette(lut)
    level = max(0.0, min(2.85, float(intensity) / 35.0))
    assets: dict[str, Any] = {
        "mode": mode, "direction": direction, "level": level, "period": breath_period(None),
        "palette": palette, "ambient": None, "sweep": None, "ring_mask": None,
    }
    wants_bloom = mode in {"breath", "full"}
    wants_ambient = mode in {"ambient", "full"}
    wants_sweep = mode in {"sweep", "full"}
    wants_border = mode in {"border", "full"}
    assets["bloom"] = wants_bloom
    assets["ambient_on"] = wants_ambient or wants_bloom
    assets["sweep_on"] = wants_sweep
    assets["border_on"] = wants_border
    if wants_ambient:
        ambient = work_dir / "fx_ambient.png"
        _ambient_png(ambient, width, height, palette, opacity=0.145 * level)
        assets["ambient"] = ambient
    if wants_sweep:
        sweep = work_dir / "fx_sweep.rgba"
        sw, sh, frames, cycle = _sweep_raw(sweep, width, height, fps, palette, opacity=0.155 * level, direction=direction)
        assets["sweep"] = {"path": sweep, "width": sw, "height": sh, "frames": frames, "cycle_seconds": cycle}
    if wants_border:
        mask = work_dir / "fx_border_mask.png"
        _border_mask(mask, width, height, opacity=min(0.95, 0.80 * level))
        assets["ring_mask"] = mask
    return assets


def gradient_colors(palette: tuple[tuple[int, int, int], ...]) -> tuple[str, str, str]:
    p = list(palette) + [palette[0]]
    return _hex(p[0]), _hex(p[1]), _hex(p[2])
