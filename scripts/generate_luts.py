"""Generate JIANXIA's own compact 17³ colour-grading LUTs (.cube).

These are original procedural looks authored for this project; they are not copied
from any third-party LUT pack. FFmpeg applies them with the lut3d filter.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "resources" / "luts"
SIZE = 17


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def luma(r: float, g: float, b: float) -> float:
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(x: float, amount: float) -> float:
    return clamp((x - 0.5) * amount + 0.5)


def grade(name: str, r: float, g: float, b: float) -> tuple[float, float, float]:
    l = luma(r, g, b)
    if name == "cinema":
        # Teal shadows, amber highlights, gentle filmic S-curve.
        shadows = (1.0 - l) ** 2
        highs = l ** 2
        r, g, b = contrast(r, 1.075), contrast(g, 1.055), contrast(b, 1.045)
        r += 0.075 * highs - 0.035 * shadows
        g += 0.02 * highs + 0.03 * shadows
        b += 0.075 * shadows - 0.065 * highs
    elif name == "warm":
        # Golden-hour film stock with lifted warm shadows.
        sr = 0.393 * r + 0.769 * g + 0.189 * b
        sg = 0.349 * r + 0.686 * g + 0.168 * b
        sb = 0.272 * r + 0.534 * g + 0.131 * b
        r, g, b = (0.64 * r + 0.36 * sr, 0.64 * g + 0.36 * sg, 0.64 * b + 0.36 * sb)
        r, g, b = contrast(r, 1.04) + 0.025, contrast(g, 1.04) + 0.012, contrast(b, 1.04) - 0.016
    elif name == "neon":
        # High-chroma night look: violet shadows, hot pink highlights.
        sat = 1.34
        r, g, b = l + (r - l) * sat, l + (g - l) * sat, l + (b - l) * sat
        r, g, b = contrast(r, 1.09), contrast(g, 1.07), contrast(b, 1.11)
        shadows = (1.0 - l) ** 2
        highs = l ** 2
        r += 0.085 * highs + 0.065 * shadows
        g -= 0.03 * highs + 0.015 * shadows
        b += 0.12 * shadows + 0.045 * highs
    elif name == "forest":
        # Clean airy greens with a soft warm highlight roll-off.
        sat = 1.1
        r, g, b = l + (r - l) * sat, l + (g - l) * sat, l + (b - l) * sat
        r, g, b = r * 0.985 + 0.008, g * 1.035 + 0.014, b * 1.005 + 0.012
        shadows = (1.0 - l) ** 2
        g += 0.035 * shadows
        b += 0.02 * shadows
        r -= 0.012 * shadows
    elif name == "ice":
        # Icy cyan highs with navy shadows and restrained midtone saturation.
        shadows, highs = (1.0 - l) ** 2, l ** 2
        sat = 1.09
        r, g, b = l + (r - l) * sat, l + (g - l) * sat, l + (b - l) * sat
        r, g, b = contrast(r, 1.085), contrast(g, 1.06), contrast(b, 1.075)
        r += -0.058 * highs - 0.024 * shadows
        g += 0.012 * highs + 0.012 * shadows
        b += 0.095 * highs + 0.072 * shadows
    elif name == "blackgold":
        # Stage-ready deep shadows and amber/gold highlights with extra punch.
        shadows, highs = (1.0 - l) ** 2, l ** 2
        sat = 1.12
        r, g, b = l + (r - l) * sat, l + (g - l) * sat, l + (b - l) * sat
        # Expand contrast without clamping highlights early: this keeps blue
        # monotonically rolling toward warm gold instead of dipping at white.
        r, g, b = (r - 0.5) * 1.10 + 0.5, (g - 0.5) * 1.06 + 0.5, (b - 0.5) * 1.03 + 0.5
        r += 0.095 * highs - 0.022 * shadows
        g += 0.048 * highs - 0.012 * shadows
        b += -0.095 * highs - 0.012 * shadows
        # A little gamma depth keeps the darkest quarter from looking grey.
        r, g, b = clamp(r) ** 1.035, clamp(g) ** 1.035, clamp(b) ** 1.035
    elif name == "sakura":
        # Pastel rose highlights, gentle contrast and lifted milky shadows.
        shadows, highs = (1.0 - l) ** 2, l ** 2
        sat = 0.94
        r, g, b = l + (r - l) * sat, l + (g - l) * 0.88, l + (b - l) * 0.96
        r, g, b = contrast(r, 0.92), contrast(g, 0.9), contrast(b, 0.92)
        r += 0.048 + 0.032 * highs + 0.018 * shadows
        g += 0.032 + 0.008 * highs + 0.012 * shadows
        b += 0.042 + 0.018 * highs + 0.025 * shadows
    elif name == "sunset":
        # Coral-orange highlights melting into plum/violet shadows.
        shadows, highs = (1.0 - l) ** 2, l ** 2
        sat = 1.15
        r, g, b = l + (r - l) * sat, l + (g - l) * sat, l + (b - l) * sat
        r, g, b = contrast(r, 1.07), contrast(g, 1.035), contrast(b, 1.06)
        r += 0.102 * highs + 0.028 * shadows
        g += 0.025 * highs - 0.01 * shadows
        b += -0.055 * highs + 0.052 * shadows
    elif name == "midnight":
        # Low-key blue hour: desaturated midtones, cool highlights, deep navy blacks.
        shadows, highs = (1.0 - l) ** 2, l ** 2
        sat = 0.84
        r, g, b = l + (r - l) * sat, l + (g - l) * sat, l + (b - l) * sat
        r, g, b = contrast(r, 1.09), contrast(g, 1.07), contrast(b, 1.05)
        r += -0.07 * highs - 0.018 * shadows - 0.012
        g += -0.018 * highs + 0.003 * shadows
        b += 0.085 * highs + 0.068 * shadows + 0.034
    elif name == "lime":
        # Bright lime-green oxygen with sunny highlights for outdoor footage.
        shadows, highs = (1.0 - l) ** 2, l ** 2
        sat = 1.12
        r, g, b = l + (r - l) * sat, l + (g - l) * sat, l + (b - l) * sat
        r, g, b = contrast(r, 1.025), contrast(g, 1.05), contrast(b, 1.02)
        r += 0.018 + 0.025 * highs + 0.012 * shadows
        g += 0.034 + 0.05 * highs + 0.036 * shadows
        b += -0.012 + 0.002 * highs + 0.02 * shadows
    elif name == "vintage":
        # Faded matte stock: lifted warm blacks, muted colour and gentle sepia.
        sat = 0.82
        r, g, b = l + (r - l) * sat, l + (g - l) * sat, l + (b - l) * sat
        sr = 0.393 * r + 0.769 * g + 0.189 * b
        sg = 0.349 * r + 0.686 * g + 0.168 * b
        sb = 0.272 * r + 0.534 * g + 0.131 * b
        r, g, b = 0.84 * r + 0.16 * sr, 0.84 * g + 0.16 * sg, 0.84 * b + 0.16 * sb
        r, g, b = contrast(r, 0.9), contrast(g, 0.9), contrast(b, 0.9)
        r, g, b = r * 0.945 + 0.052, g * 0.945 + 0.043, b * 0.945 + 0.038
        highs = l ** 2
        r += 0.012 * highs
        b -= 0.018 * highs
    elif name == "mono":
        # Contrasty silver-gelatin black & white with neutral whites and true blacks.
        m = clamp((l - 0.5) * 1.2 + 0.5)
        m = m ** 1.04
        r, g, b = m, m, m
    return clamp(r), clamp(g), clamp(b)


def write_cube(name: str, title: str) -> None:
    lines = ["# JIANXIA AI Beat Studio - original procedural LUT", f"TITLE \"{title}\"", f"LUT_3D_SIZE {SIZE}", "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0"]
    for bi in range(SIZE):
        b = bi / (SIZE - 1)
        for gi in range(SIZE):
            g = gi / (SIZE - 1)
            for ri in range(SIZE):
                r = ri / (SIZE - 1)
                rr, gg, bb = grade(name, r, g, b)
                lines.append(f"{rr:.6f} {gg:.6f} {bb:.6f}")
    target = OUT / f"jx_{name}.cube"
    target.write_text("\n".join(lines) + "\n", encoding="ascii")
    print(f"{target.name}: {len(lines)} lines, {target.stat().st_size} bytes")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for key, label in {
        "cinema": "JX Cinema Teal & Amber",
        "warm": "JX Golden Film",
        "neon": "JX Neon Night",
        "forest": "JX Forest Air",
        "ice": "JX Ice Pulse",
        "blackgold": "JX Black Gold Stage",
        "sakura": "JX Sakura Soft Light",
        "sunset": "JX Sunset Coral",
        "midnight": "JX Midnight Blue",
        "lime": "JX Lime Oxygen",
        "vintage": "JX Vintage Fade",
        "mono": "JX Silver Mono Film",
    }.items():
        write_cube(key, label)
