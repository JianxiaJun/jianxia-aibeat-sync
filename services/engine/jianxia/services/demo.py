"""First-run demo kit: an original synthesized 128 BPM track and original artwork.

Everything here is generated locally from code. The demo lets a new user press
"生成卡点成片" immediately and watch the real neural beat tracker and FFmpeg renderer work.
"""
from __future__ import annotations

import math
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np

from ..assets import AssetStore
from ..core.config import Settings

BPM = 128.0
DURATION = 24.0
SAMPLE_RATE = 44100
DEMO_AUDIO_ID = "demo_luori_track"


def ensure_demo(settings: Settings, store: AssetStore) -> dict[str, Any]:
    demo_dir = settings.data_dir / "demo"
    image_dir = demo_dir / "images"
    image_dir.mkdir(parents=True, exist_ok=True)
    audio_path = demo_dir / "落日之后-示例音轨.wav"
    if not audio_path.exists():
        _synthesize_audio(audio_path)
    images = [
        ("01-落日海岸.png", "sunset"), ("02-霓虹雨夜.png", "neon"), ("03-山野晨雾.png", "alpine"),
        ("04-流金沙漠.png", "dunes"), ("05-月下潮汐.png", "tide"), ("06-青岚草甸.png", "meadow"),
    ]
    for name, theme in images:
        path = image_dir / name
        if not path.exists():
            _paint_art(path, theme)

    audio_record = {
        "id": DEMO_AUDIO_ID, "kind": "audio", "filename": "落日之后（示例音轨）.wav",
        "path": str(audio_path), "size": audio_path.stat().st_size, "duration": DURATION,
        "source": "demo", "created_at": time.time(),
    }
    store.add_record(audio_record)
    media_records = []
    for name, _ in images:
        rec = store.register_local_media(image_dir / name, "image", source="demo")
        rec["source"] = "demo"
        media_records.append(rec)
    # Two short moving clips let the video beat-sync mode work out of the box too.
    video_dir = demo_dir / "videos"
    video_dir.mkdir(parents=True, exist_ok=True)
    video_specs = [("07-潮汐漫游.mp4", "05-月下潮汐.png", False), ("08-霓虹漫游.mp4", "02-霓虹雨夜.png", True)]
    for name, base_image, zoom_out in video_specs:
        clip = video_dir / name
        if not clip.exists():
            try:
                _build_demo_video(settings, image_dir / base_image, clip, zoom_out)
            except Exception:
                continue
        if clip.exists():
            rec = store.register_local_media(clip, "video", source="demo")
            rec["source"] = "demo"
            media_records.append(rec)
    return {"audio": audio_record, "media": media_records}


def _build_demo_video(settings: Settings, image: Path, target: Path, zoom_out: bool = False) -> None:
    ffmpeg = shutil.which(settings.ffmpeg_bin) or settings.ffmpeg_bin
    zoom = "if(eq(on,1),1.14,max(zoom-0.0009,1.0))" if zoom_out else "min(zoom+0.0009,1.14)"
    vf = (
        f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30,"
        "format=yuv420p"
    )
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-loop", "1", "-framerate", "30", "-t", "8",
           "-i", str(image), "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
           "-movflags", "+faststart", str(target)]
    subprocess.run(cmd, check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _synthesize_audio(path: Path) -> None:
    import soundfile as sf

    sr = SAMPLE_RATE
    n = int(DURATION * sr)
    t = np.arange(n, dtype=np.float64) / sr
    mix = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(20260929)
    beat = 60.0 / BPM
    bar = beat * 4.0
    chords = [
        (110.00, [220.00, 261.63, 329.63]),   # Am
        (87.31, [174.61, 220.00, 261.63]),    # F
        (130.81, [261.63, 329.63, 392.00]),   # C
        (98.00, [196.00, 246.94, 293.66]),    # G
    ]

    def add(signal: np.ndarray, at: float) -> None:
        start = int(round(at * sr))
        if start >= n:
            return
        end = min(n, start + len(signal))
        mix[start:end] += signal[: end - start]

    # Warm detuned pad, two bars per chord.
    for segment in range(int(DURATION / (bar * 2)) + 1):
        start = segment * bar * 2
        length = min(bar * 2 + 0.25, DURATION - start)
        if length <= 0:
            break
        tt = np.arange(int(length * sr)) / sr
        _, notes = chords[segment % len(chords)]
        env = np.minimum(tt / 0.22, 1.0) * np.minimum((length - tt) / 0.32, 1.0)
        pad = np.zeros_like(tt)
        for freq in notes:
            pad += np.sin(2 * np.pi * freq * tt + 0.015 * np.sin(2 * np.pi * 0.3 * tt))
            pad += 0.55 * np.sin(2 * np.pi * (freq * 1.004) * tt + 0.6)
            pad += 0.2 * np.sin(2 * np.pi * (freq * 0.5) * tt)
        add(pad * env * 0.06, start)

    # Drums and bass: four-on-the-floor kick, snare on 2/4, hats on eighths.
    beat_count = int(DURATION / beat)
    for i in range(beat_count):
        at = i * beat
        accent = i % 4 == 0
        # Kick with a short pitch drop.
        kt = np.arange(int(0.26 * sr)) / sr
        freq = 46 + 96 * np.exp(-kt / 0.032)
        phase = 2 * np.pi * np.cumsum(freq) / sr
        kick = np.sin(phase) * np.exp(-kt / 0.105) * (0.94 if accent else 0.76)
        kick += 0.16 * np.sin(2 * np.pi * 190 * kt) * np.exp(-kt / 0.018)
        kick[: max(1, int(0.004 * sr))] *= np.linspace(0, 1, max(1, int(0.004 * sr)))
        add(kick * 0.64, at)
        if i % 4 in (1, 3):
            st = np.arange(int(0.22 * sr)) / sr
            noise = rng.normal(0, 1, len(st))
            noise = np.concatenate([[0], np.diff(noise)]) * np.exp(-st / 0.065)
            snare = 0.23 * noise + 0.22 * np.sin(2 * np.pi * 185 * st) * np.exp(-st / 0.055)
            add(snare * 0.52, at)
        # Bass eighth-note pulse.
        root = chords[int(at / (bar * 2)) % len(chords)][0]
        for half in range(2):
            bt = np.arange(int(0.235 * sr)) / sr
            f = root if half == 0 else root * (1.5 if i % 4 == 3 else 1.0)
            bass = (np.sin(2 * np.pi * f * bt) + 0.28 * np.sin(2 * np.pi * f * 2 * bt) + 0.1 * np.sin(2 * np.pi * f * 3 * bt))
            bass *= np.exp(-bt / 0.12) * np.minimum(bt / 0.007, 1.0)
            add(bass * 0.2, at + half * beat / 2)
        # Closed hi-hat on every eighth note, open accent at the bar end.
        for half in range(2):
            ht = np.arange(int((0.085 if half else 0.045) * sr)) / sr
            hat = rng.normal(0, 1, len(ht))
            hat = np.concatenate([[0], np.diff(hat)]) * np.exp(-ht / (0.024 if half else 0.013))
            add(hat * (0.055 if half else 0.043), at + half * beat / 2)

    # A small sparkling pentatonic arpeggio for melodic interest.
    scale = [440.0, 523.25, 587.33, 659.25, 783.99, 880.0, 1046.5]
    pattern = [0, 2, 1, 3, 4, 2, 3, 5, 4, 3, 2, 1, 3, 2, 4, 6]
    for k in range(int(DURATION / (beat / 2))):
        at = k * beat / 2
        if at < 1.2 or (k % 16) in (0, 1, 8):
            continue
        ft = np.arange(int(0.32 * sr)) / sr
        freq = scale[pattern[k % len(pattern)]]
        pluck = (np.sin(2 * np.pi * freq * ft) + 0.32 * np.sin(2 * np.pi * freq * 2 * ft) + 0.1 * np.sin(2 * np.pi * freq * 3 * ft))
        pluck *= np.exp(-ft / 0.105) * np.minimum(ft / 0.006, 1.0)
        add(pluck * 0.085, at)

    # Gentle master fades and safety limiter.
    fade = int(0.06 * sr)
    mix[:fade] *= np.linspace(0, 1, fade)
    mix[-int(0.45 * sr):] *= np.linspace(1, 0, int(0.45 * sr))
    mix = np.tanh(mix * 1.08) / np.tanh(1.08)
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * 0.9
    sf.write(str(path), mix.astype(np.float32), sr, subtype="PCM_16")


def _vertical_gradient(w: int, h: int, stops: list[tuple[float, tuple[int, int, int]]]) -> np.ndarray:
    ys = np.linspace(0.0, 1.0, h)
    positions = [p for p, _ in stops]
    cols = np.stack([np.interp(ys, positions, [c[k] for _, c in stops]) for k in range(3)], axis=-1)
    return np.repeat(cols[:, None, :], w, axis=1).astype(np.float32)


def _new_canvas(w: int, h: int, stops: list[tuple[float, tuple[int, int, int]]]) -> Any:
    from PIL import Image
    return Image.fromarray(np.clip(_vertical_gradient(w, h, stops), 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def _layer(size: tuple[int, int], draw_fn) -> Any:
    from PIL import Image, ImageFilter
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    from PIL import ImageDraw
    draw_fn(ImageDraw.Draw(layer, "RGBA"))
    return layer.filter(ImageFilter.GaussianBlur(0.6))


def _paint_art(path: Path, theme: str) -> None:
    from PIL import Image, ImageDraw, ImageFilter

    w, h = 1080, 1920
    palettes: dict[str, list[tuple[float, tuple[int, int, int]]]] = {
        "sunset": [(0, (16, 18, 66)), (.28, (82, 42, 128)), (.55, (218, 76, 122)), (.76, (255, 146, 98)), (1, (255, 214, 140))],
        "neon": [(0, (5, 9, 35)), (.38, (28, 19, 86)), (.68, (86, 29, 128)), (.88, (224, 62, 148)), (1, (67, 172, 210))],
        "alpine": [(0, (208, 252, 246)), (.36, (142, 226, 215)), (.68, (91, 182, 186)), (1, (27, 98, 118))],
        "dunes": [(0, (34, 22, 82)), (.27, (91, 38, 112)), (.54, (188, 65, 113)), (.76, (247, 126, 111)), (1, (255, 203, 132))],
        "tide": [(0, (7, 18, 56)), (.38, (20, 53, 116)), (.70, (43, 112, 168)), (1, (113, 196, 204))],
        "meadow": [(0, (120, 214, 220)), (.38, (178, 238, 220)), (.68, (236, 238, 188)), (1, (87, 164, 127))],
    }
    canvas = _new_canvas(w, h, palettes[theme])
    rng = np.random.default_rng(sum((i + 1) * ord(ch) for i, ch in enumerate(theme)))
    # Subtle film grain helps gradients avoid banding.
    arr = np.array(canvas.convert("RGB")).astype(np.int16)
    arr += rng.integers(-2, 3, arr.shape, dtype=np.int16)
    canvas = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    d = ImageDraw.Draw(canvas, "RGBA")

    def glow(cx: int, cy: int, radius: int, color: tuple[int, int, int], opacity: int, blur: int = 80) -> None:
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(*color, opacity))
        canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))

    if theme == "sunset":
        for _ in range(140):
            x, y = int(rng.integers(0, w)), int(rng.integers(0, int(h * .42)))
            r = int(rng.choice([1, 2, 2, 3]))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 238, 212, int(rng.integers(90, 220))))
        glow(670, 830, 420, (255, 173, 110), 120, 110)
        glow(670, 830, 265, (255, 215, 126), 190, 28)
        d.ellipse((486, 646, 854, 1014), fill=(255, 232, 166, 255))
        for i, (y, rx, ry, col) in enumerate([(765, 160, 32, (255, 188, 168, 75)), (850, 250, 27, (255, 207, 185, 85)), (935, 190, 42, (255, 184, 168, 68))]):
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0)); ImageDraw.Draw(layer).ellipse((650 - rx, y - ry, 650 + rx, y + ry), fill=col); canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(10)))
        # Layered coastal cliffs and an ocean reflection.
        d.polygon([(0, 1090), (180, 1020), (360, 1070), (560, 950), (790, 1080), (970, 1010), (1080, 1070), (1080, 1920), (0, 1920)], fill=(70, 42, 112, 255))
        for i in range(22):
            yy = 1140 + i * 36
            width = 50 + i * 19
            alpha = max(20, 150 - i * 6)
            d.rounded_rectangle((650 - width + int(rng.integers(-12, 13)), yy, 650 + width + int(rng.integers(-12, 13)), yy + 9 + i // 8), radius=6, fill=(255, 205, 139, alpha))
        d.polygon([(0, 1920), (0, 650), (110, 730), (220, 840), (390, 930), (580, 1060), (770, 1280), (900, 1590), (980, 1920)], fill=(20, 16, 52, 255))
        d.line([(0, 650), (110, 730), (220, 840), (390, 930), (580, 1060), (770, 1280)], fill=(255, 177, 117, 75), width=8)
        for i in range(7):
            base = 1180 + i * 100
            d.line([(0, base), (100 + i * 22, base - 100 - i * 22)], fill=(12, 10, 38, 220), width=10)
    elif theme == "neon":
        for _ in range(80):
            x, y = int(rng.integers(0, w)), int(rng.integers(0, int(h * .36)))
            r = int(rng.choice([1, 2, 2, 3])); d.ellipse((x - r, y - r, x + r, y + r), fill=(214, 233, 255, int(rng.integers(90, 220))))
        glow(745, 545, 330, (255, 77, 192), 140, 100)
        d.ellipse((555, 355, 925, 725), fill=(255, 153, 133, 255))
        for i, (yy, dx) in enumerate([(570, 40), (616, 25), (665, 0), (715, -15)]):
            d.rounded_rectangle((560 + max(dx, 0), yy, 920 - max(-dx, 0), yy + 15), radius=8, fill=(83, 30, 125, 240))
        building_cols = [(36, 180, 235), (255, 88, 194), (167, 109, 255)]
        for bi, (x, top) in enumerate([(0, 910), (120, 820), (250, 990), (390, 760), (530, 930), (655, 840), (780, 1000), (900, 790), (1000, 900)]):
            bw = int(rng.integers(96, 158)); bottom = 1330
            col = (13 + bi * 2, 12 + (bi % 3) * 3, 44 + (bi % 4) * 4, 255)
            d.rectangle((x, top, x + bw, bottom), fill=col)
            for yy in range(top + 34, bottom - 25, 46):
                for xx in range(x + 16, x + bw - 14, 30):
                    if rng.random() < .45:
                        c = building_cols[int(rng.integers(0, 3))]; a = int(rng.integers(90, 220))
                        d.rectangle((xx, yy, xx + 12, yy + 19), fill=(*c, a))
        glow(185, 980, 90, (255, 73, 198), 190, 30); d.rounded_rectangle((164, 945, 191, 1110), radius=13, fill=(255, 164, 228, 255))
        glow(860, 940, 105, (62, 224, 247), 160, 28); d.ellipse((811, 891, 909, 989), outline=(160, 246, 255, 255), width=15)
        # Wet street with reflected neon.
        d.polygon([(0, 1330), (1080, 1330), (1080, 1920), (0, 1920)], fill=(9, 10, 32, 255))
        d.polygon([(380, 1330), (700, 1330), (1010, 1920), (70, 1920)], fill=(21, 19, 65, 255))
        for colx, colw, c in [(190, 80, (255, 73, 198)), (860, 95, (53, 219, 246)), (520, 56, (255, 135, 179))]:
            for k in range(8):
                yy = 1380 + k * 65; spread = k * 9
                d.rounded_rectangle((colx - colw // 2 - spread, yy, colx + colw // 2 + spread, yy + 15 + k * 2), radius=8, fill=(*c, max(25, 110 - k * 10)))
        for _ in range(55):
            x = int(rng.integers(0, w)); y = int(rng.integers(80, 1700)); ln = int(rng.integers(28, 80))
            d.line([(x, y), (x - ln // 3, y + ln)], fill=(186, 224, 255, int(rng.integers(20, 58))), width=2)
    elif theme == "alpine":
        glow(775, 390, 240, (255, 250, 206), 200, 55); d.ellipse((700, 315, 850, 465), fill=(255, 253, 231, 240))
        for pts, col in [([(0, 1020), (190, 760), (350, 900), (520, 630), (710, 890), (870, 720), (1080, 880), (1080, 1400), (0, 1400)], (112, 196, 192, 210)), ([(0, 1120), (210, 840), (365, 1010), (500, 780), (670, 960), (820, 840), (1080, 1080), (1080, 1500), (0, 1500)], (57, 145, 155, 240)), ([(0, 1920), (0, 1260), (200, 1120), (450, 1220), (700, 1150), (890, 1280), (1080, 1180), (1080, 1920)], (25, 91, 111, 255))]:
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0)); ImageDraw.Draw(layer).polygon(pts, fill=col); canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.2)))
        for yy, alpha in [(1015, 130), (1110, 145), (1215, 110)]:
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0)); ImageDraw.Draw(layer).ellipse((-150, yy - 42, w + 150, yy + 42), fill=(255, 255, 255, alpha)); canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(28)))
        d = ImageDraw.Draw(canvas, "RGBA")
        for x, base, height in [(110, 1530, 390), (260, 1500, 480), (430, 1600, 350), (900, 1550, 410), (990, 1640, 300)]:
            for k in range(5):
                half = int(height * (.16 + k * .07)); top = base - height + k * int(height * .17)
                d.polygon([(x, top), (x - half, base - height + k * int(height * .17) + int(height * .32)), (x + half, base - height + k * int(height * .17) + int(height * .32))], fill=(8, 46, 62, 245))
            d.rectangle((x - 6, base - 8, x + 6, base + 70), fill=(8, 38, 52, 255))
        d.polygon([(0, 1920), (0, 1570), (220, 1500), (490, 1560), (780, 1490), (1080, 1560), (1080, 1920)], fill=(15, 64, 83, 255))
        for _ in range(22):
            x = int(rng.integers(150, 950)); yy = int(rng.integers(1600, 1900)); ww = int(rng.integers(50, 220))
            d.rounded_rectangle((x, yy, x + ww, yy + 8), radius=4, fill=(195, 245, 231, int(rng.integers(18, 48))))
    elif theme == "dunes":
        for _ in range(130):
            x, y = int(rng.integers(0, w)), int(rng.integers(0, int(h * .45))); r = int(rng.choice([1, 2, 2, 3])); d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 238, 212, int(rng.integers(80, 220))))
        glow(630, 790, 430, (255, 190, 123), 135, 100); d.ellipse((462, 622, 798, 958), fill=(255, 228, 161, 255))
        for i, (base, ampl, col, thick) in enumerate([(1190, 95, (215, 91, 112, 255), 7), (1375, 115, (158, 60, 106, 255), 5), (1590, 128, (91, 39, 102, 255), 4), (1780, 92, (39, 22, 68, 255), 0)]):
            pts = [(0, base)] + [(x, int(base + ampl * math.sin(x / w * math.pi * (1.25 + i * .24) + i * .9) - i * 32)) for x in range(0, w + 1, 20)] + [(w, h), (0, h)]
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0)); ld = ImageDraw.Draw(layer); ld.polygon(pts, fill=col); canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(.8)))
            if thick:
                d.line(pts[1:-2], fill=(255, 196, 134, 85), width=thick)
    elif theme == "tide":
        for _ in range(150):
            x, y = int(rng.integers(0, w)), int(rng.integers(0, int(h * .55))); r = int(rng.choice([1, 2, 2, 3])); d.ellipse((x - r, y - r, x + r, y + r), fill=(220, 240, 255, int(rng.integers(70, 220))))
        glow(750, 470, 270, (188, 235, 255), 160, 80); d.ellipse((645, 365, 855, 575), fill=(226, 246, 255, 250))
        d.ellipse((690, 410, 810, 530), fill=(87, 158, 198, 110))
        d.polygon([(0, 1080), (0, 860), (170, 900), (290, 1030), (0, 1080)], fill=(12, 35, 84, 255))
        d.rectangle((0, 1080, w, h), fill=(19, 71, 132, 255))
        for i in range(36):
            yy = 1110 + i * 22; rx = int(rng.integers(90, 430)); cx = 720 + int(rng.integers(-50, 51) + i * 1.2); alpha = max(16, 165 - i * 4)
            d.rounded_rectangle((cx - rx, yy, cx + rx, yy + 9), radius=5, fill=(181, 231, 245, alpha))
        for k in range(8):
            y0 = 1320 + k * 70; pts = [(x, int(y0 + 28 * math.sin(x / 140 + k * .9))) for x in range(-20, w + 40, 24)]
            d.line(pts, fill=(180, 231, 241, max(28, 95 - k * 8)), width=6 + k)
        d.polygon([(0, 1920), (0, 1540), (220, 1470), (400, 1600), (520, 1770), (640, 1920)], fill=(10, 25, 60, 255))
        d.line([(0, 1540), (220, 1470), (400, 1600), (520, 1770), (640, 1920)], fill=(170, 225, 240, 85), width=7)
    elif theme == "meadow":
        glow(760, 390, 320, (255, 247, 192), 200, 85); d.ellipse((650, 280, 870, 500), fill=(255, 249, 212, 250))
        for i in range(9):
            cx = int(rng.integers(60, w - 60)); cy = int(rng.integers(180, 690)); rr = int(rng.integers(75, 170))
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
            for _ in range(7):
                ox, oy, r2 = int(rng.integers(-rr, rr + 1)), int(rng.integers(-rr // 3, rr // 3 + 1)), int(rng.integers(rr // 2, rr))
                ld.ellipse((cx + ox - r2, cy + oy - r2 // 2, cx + ox + r2, cy + oy + r2 // 2), fill=(255, 255, 247, int(rng.integers(70, 145))))
            canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(16)))
        d = ImageDraw.Draw(canvas, "RGBA")
        for pts, col in [([(0, 1050), (230, 940), (480, 1010), (730, 900), (980, 980), (1080, 940), (1080, 1920), (0, 1920)], (120, 190, 166, 255)), ([(0, 1220), (240, 1120), (490, 1210), (790, 1080), (1080, 1180), (1080, 1920), (0, 1920)], (80, 167, 139, 255)), ([(0, 1920), (0, 1460), (230, 1330), (520, 1420), (800, 1280), (1080, 1370), (1080, 1920)], (34, 111, 102, 255))]:
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0)); ImageDraw.Draw(layer).polygon(pts, fill=col); canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.1)))
        d = ImageDraw.Draw(canvas, "RGBA")
        for _ in range(170):
            x = int(rng.integers(0, w)); y = int(rng.integers(1380, 1880)); ln = int(rng.integers(15, 50)); lean = int(rng.integers(-14, 15)); c = [(255, 232, 143), (255, 169, 186), (232, 247, 188), (204, 189, 255)][int(rng.integers(0, 4))]
            d.line([(x, y), (x + lean, y - ln)], fill=(23, 91, 84, 180), width=3); d.ellipse((x + lean - 6, y - ln - 6, x + lean + 6, y - ln + 6), fill=(*c, 235))
    # Soft cinematic vignette and final save.
    canvas = canvas.convert("RGB")
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dist = np.sqrt(((xx - w / 2) / (w * .72)) ** 2 + ((yy - h / 2) / (h * .72)) ** 2)
    vignette = np.clip(1.0 - np.clip(dist - .45, 0, 1) ** 1.6 * .58, .4, 1.0)
    final = np.array(canvas).astype(np.float32) * vignette[..., None]
    Image.fromarray(np.clip(final, 0, 255).astype(np.uint8), "RGB").save(path, format="PNG", optimize=True)
