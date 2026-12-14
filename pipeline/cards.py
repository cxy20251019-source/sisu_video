"""Pillow title frames and count-up data cards. No network or font installation."""

import math
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from common import ROOT, W, H, digest, load

PALETTE = load(ROOT / "docs/visual_bible.json")["palette"]
BLUE, GOLD, PAPER, INK = (tuple(PALETTE[k]["rgb"]) for k in
                          ("sisuBlue", "archivalGold", "paperIvory", "deepIndigo"))


def discover(role):
    override = os.getenv("SISU_" + role.upper())
    dirs = [ROOT / "assets/fonts", Path(os.getenv("WINDIR", "/usr/share")) / "Fonts",
            Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "Microsoft/Windows/Fonts"]
    names = (["SourceHanSerifSC-Regular.otf", "NotoSerifSC-VF.ttf", "simsun.ttc"]
             if role == "serif" else
             ["NotoSansSC-Regular.ttf", "SourceHanSansSC-Regular.otf", "NotoSansSC-VF.ttf", "msyh.ttc", "simhei.ttf"])
    candidates = [Path(override)] if override else [d / name for name in names for d in dirs]
    for path in candidates:
        if path.is_file():
            face = ImageFont.truetype(str(path), 44)
            if len({bytes(face.getmask(x)) for x in "上外学"}) == 3:
                return dict(path=str(path.resolve()), family=face.getname()[0], sha256=digest(path))
    raise FileNotFoundError(f"No Chinese {role} font. Set SISU_{role.upper()} to an installed font file.")


@lru_cache
def font_report():
    return dict(serif=discover("serif"), sans=discover("sans"),
                notice="Noto SC · SIL Open Font License 1.1 · assets/fonts/OFL.txt")


@lru_cache(maxsize=50)
def face(role, size, weight):
    f = ImageFont.truetype(font_report()[role]["path"], size)
    try:
        axes = f.get_variation_axes()
    except OSError:
        return f
    if len(axes) == 1 and axes[0]["name"] == b"Weight":
        f.set_variation_by_axes([weight])
    return f


def label(draw, pos, text, size, color, role="sans", weight=500, width=1540):
    if not text:
        return
    font = face(role, size, weight)
    if font.getlength(text) > width:
        size = int(size * width / font.getlength(text))
        if size < 28:
            raise ValueError(f"Card text too long: {text}")
        font = face(role, size, weight)
    draw.text(pos, text, fill=color, font=font, anchor="mm")


def mix(a, b, t):
    return tuple(round(i + (j-i)*t) for i, j in zip(a, b))


@lru_cache
def backdrop():
    image = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(image)
    for y in range(H):
        d.line((0, y, W, y), fill=mix(INK, BLUE, 0.24*(y/H)**2))
    for i in range(34):
        points = []
        for x in range(-4, W+6, 4):
            t = x/W
            y = 830 + 68*math.sin(6.6*t-0.055*i) + 3*i - 114*t
            points.append((x, round(y)))
        d.line(points, fill=mix(INK, BLUE, 0.24 + 0.65*(1-i/34)), width=2)
    d.line((829, 306, 945, 306), fill=GOLD, width=2)
    d.line((975, 306, 1091, 306), fill=GOLD, width=2)
    d.polygon([(960,300), (966,306), (960,312), (954,306)], fill=GOLD)
    return image


def render_card(asset, progress=1.0):
    image = backdrop().copy()
    d = ImageDraw.Draw(image)
    if asset["type"] == "data":
        metrics = asset["metrics"]
        if not 1 <= len(metrics) <= 4:
            raise ValueError("Data cards require 1–4 metrics")
        t = 1-(1-min(1, max(0, progress)*1.65))**3
        label(d, (960, 219), asset["title"], 64, PAPER, "serif", 600)
        cell = 1512 / len(metrics)
        for i, metric in enumerate(metrics):
            x = round(204+(i+0.5)*cell)
            v = round(metric.get("from", 0)*(1-t)+metric["value"]*t)
            label(d, (x, 458), str(v), 150, GOLD, "serif", 600, cell-32)
            label(d, (x, 622), metric["label"], 46, PAPER, width=cell-32)
            if i:
                d.line((x-cell/2,415,x-cell/2,636), fill=BLUE, width=2)
    else:
        label(d, (960, 224), asset.get("eyebrow"), 39, GOLD)
        label(d, (960, 450), asset["title"], 122, PAPER, "serif", 600)
        label(d, (960, 619), asset.get("subtitle"), 49, GOLD, weight=400)
    return image
