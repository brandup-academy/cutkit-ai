"""Animated text cards, rendered frame by frame with Pillow into transparent PNGs (no extra dependencies).

Animations
  typewriter  characters appear one by one, as if typed
  words       words pop in one after another
  highlight   the whole line is visible; words turn the accent colour in order
  karaoke     like highlight, with a thick outline; the word being spoken pops slightly and lit words stay lit
  cinematic   the whole phrase comes into focus as its letter spacing opens, with a soft glow
  pop         the whole card bounces in
  blocks      each line sits in its own solid box with a slanted edge (line 1 dark, the rest in the accent colour);
              the boxes wipe in from the left and the words slide up inside them
Any animation can take an outline (`stroke`, pixels) instead of the drop shadow.
The reveal always finishes before the card ends, so text is never cut off mid-way.
"""
import math, os
from itertools import groupby
import common  # noqa: F401  (loads CutKit's own environment first, if it has one)
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter
from make_card import _load, layout

ANIMS = ["typewriter", "words", "highlight", "karaoke", "pop", "blocks", "cinematic"]
_fonts = {}

def _font(path, sz, idx):
    key = (path, int(sz), idx)
    if key not in _fonts:
        _fonts[key] = _load(path, int(sz), idx)
    return _fonts[key]

def _rgba(c, a=1.0):
    r, g, b = ImageColor.getrgb(c)[:3]
    return (r, g, b, int(255 * max(0.0, min(1.0, a))))

def _put(d, it, a=1.0, scale=1.0, cx=None, cy=None, fill=None, stroke=0, dy=0.0, dx=0.0):
    """Draw one character, optionally scaled around (cx, cy), with a drop shadow or an outline."""
    sz = it["sz"] * scale
    f = _font(it["path"], sz, it["idx"])
    x, y = it["x"] + dx, it["y"] + dy
    if scale != 1.0:
        x = cx + (x - cx) * scale
        y = cy + (y - cy) * scale
    if stroke:
        d.text((x, y), it["ch"], font=f, fill=_rgba(fill or it["fill"], a), stroke_width=int(stroke), stroke_fill=(0, 0, 0, int(235 * a)))
    else:
        d.text((x + 2, y + 3), it["ch"], font=f, fill=(0, 0, 0, int(170 * a)))
        d.text((x, y), it["ch"], font=f, fill=_rgba(fill or it["fill"], a))

def reveal_time(anim, dur, n_chars, n_words, reveal=None):
    """Seconds the reveal takes; always leaves time to read the finished text."""
    natural = {"typewriter": 0.07 * n_chars, "words": 0.22 * n_words, "highlight": 0.30 * n_words, "karaoke": 0.30 * n_words,
               "pop": 0.3, "blocks": 0.6, "cinematic": 0.85}[anim]
    r = natural if reveal is None else float(reveal)
    return max(0.2, min(r, dur - 0.7 if dur > 1.4 else dur * 0.5))

def _ease(p):
    p = max(0.0, min(1.0, p)); return 1 - (1 - p) ** 3

def _blocks_frame(size, lines_items, t, accent, dark="#100E0C", dark_alpha=0.88, ink_on_accent="#141210", stagger=0.16):
    """One frame of the `blocks` style. lines_items: per line, its character items (already positioned)."""
    from PIL import ImageDraw as _D
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    for li, its in enumerate(lines_items):
        if not its:
            continue
        sz = its[0]["sz"]; padx, pady = 0.32 * sz, 0.16 * sz; slant = 0.28 * sz
        x0 = min(it["x"] for it in its) - padx; x1 = max(it["x"] + it["w"] for it in its) + padx + slant
        y0 = its[0]["y"] - pady * 0.6; y1 = its[0]["y"] + sz * 1.08 + pady
        t0 = li * stagger; pb = _ease((t - t0) / 0.26); pt = _ease((t - t0 - 0.08) / 0.32)
        if pb <= 0:
            continue
        xr = x0 + (x1 - x0) * pb
        box = [(x0, y0), (xr, y0), (max(x0, xr - slant), y1), (x0, y1)]
        mask = Image.new("L", size, 0); _D.Draw(mask).polygon(box, fill=255)
        fill = _rgba(dark, dark_alpha) if li == 0 else _rgba(accent)
        layer = Image.new("RGBA", size, fill); im.paste(layer, (0, 0), mask)
        if pt > 0:
            tl = Image.new("RGBA", size, (0, 0, 0, 0)); d = _D.Draw(tl)
            for it in its:
                col = it["fill"] if li == 0 else ink_on_accent
                d.text((it["x"], it["y"] + (1 - pt) * (y1 - y0)), it["ch"], font=_font(it["path"], it["sz"], it["idx"]), fill=_rgba(col))
            im.alpha_composite(Image.composite(tl, Image.new("RGBA", size, (0, 0, 0, 0)), mask))
    return im

def _cinematic_frame(size, rows, progress, accent, stroke, align, margin):
    """Open the fitted letter spacing, keeping the line's anchor and each glyph's shape."""
    ink = Image.new("RGBA", size)
    draw = ImageDraw.Draw(ink)
    width, height = size
    anchor = {"left": 0, "center": 0.5, "right": 1}[align]
    for row in rows:
        left = row[0]["x"]
        right = row[-1]["x"] + row[-1]["w"]
        shift = {"left": margin - left, "center": 0, "right": width - margin - right}[align]
        gap = row[1]["x"] - left - row[0]["w"] if len(row) > 1 else 0
        closing = max(0, gap) * (1 - progress) ** 2
        for i, item in enumerate(row):
            if item["ch"].isspace():
                continue
            dx = shift + (anchor * (len(row) - 1) - i) * closing
            _put(draw, item, dx=dx, stroke=stroke)

    bounds = ink.getbbox()
    if not bounds:
        return ink
    radius = max(1, rows[0][0]["sz"] * 0.07)
    pad = math.ceil(4 * radius)
    x0, y0, x1, y1 = bounds
    box = (max(0, x0 - pad), max(0, y0 - pad), min(width, x1 + pad), min(height, y1 + pad))
    text = ink.crop(box)
    glow = Image.new("RGBA", text.size, accent)
    glow.putalpha(text.getchannel("A").filter(ImageFilter.GaussianBlur(radius)).point(lambda a: a * 0.42))
    if progress < 1:
        # Blur premultiplied colour to keep transparent pixels from producing a dark fringe.
        text = text.convert("RGBa").filter(ImageFilter.GaussianBlur(radius * (1 - progress) ** 2)).convert("RGBA")
    glow.alpha_composite(text)
    ink.paste(glow, box)
    return ink


def _render_cinematic(outdir, items, size, dur, fps, reveal, accent, stroke, align, margin):
    rows = [list(row) for _, row in groupby(items, key=lambda it: it["line"])]
    n = max(1, round(dur * fps))
    seconds = reveal_time("cinematic", dur, 0, 0, reveal)
    reveal_frame = min(max(0, n - 2), max(1, round(seconds * fps)))
    fade = min(0.25, dur * 0.2)
    settled = _cinematic_frame(size, rows, 1.0, accent, stroke, align, margin)
    for f in range(n):
        frame = settled
        if f < reveal_frame:
            frame = _cinematic_frame(size, rows, f / reveal_frame, accent, stroke, align, margin)
        remaining = dur - f / fps
        if 0 <= remaining < fade:
            frame = frame.copy()
            frame.putalpha(frame.getchannel("A").point(lambda a: a * remaining / fade))
        frame.save(os.path.join(outdir, f"{f:05d}.png"), compress_level=1)
    return n


def render(outdir, lines, dur, fps=30, anim="typewriter", size=(1080, 1920), reveal=None, accent="#B0F03E", char_times=None,
           stroke=0, align="center", **layout_kw):
    """Write frames %05d.png for a card lasting `dur` seconds. Returns the number of frames.
    char_times: optional start time (seconds from the card start) for every non-space character, e.g. from speech
    recognition; words then appear or light up exactly when they are spoken."""
    if anim not in ANIMS:
        raise ValueError(f"unknown text animation '{anim}'. Use one of {ANIMS}")
    os.makedirs(outdir, exist_ok=True)
    items = layout(lines, size, accent=accent, **layout_kw)
    if anim == "cinematic":
        margin = layout_kw.get("margin")
        margin = round(size[0] * 90 / 1080) if margin is None else margin
        return _render_cinematic(outdir, items, size, dur, fps, reveal, accent, stroke, align, margin)
    if anim == "blocks" and align == "left":                  # blocks read best flush left, at the safe margin
        m = layout_kw.get("margin") or round(size[0] * 90 / 1080)
        for li in set(it["line"] for it in items):
            row = [it for it in items if it["line"] == li]; dx = m - min(it["x"] for it in row)
            for it in row:
                it["x"] += dx
    if anim == "karaoke" and not stroke:
        stroke = max(3, round(max((it["sz"] for it in items), default=72) * 0.09))
    shown = [it for it in items if it["word"] >= 0]
    n_words = max([it["word"] for it in shown], default=-1) + 1
    R = reveal_time(anim, dur, len(shown), n_words, reveal)
    words = {}
    for it in shown:
        words.setdefault(it["word"], []).append(it)
    wt = None
    if char_times is not None:
        if len(char_times) != len(shown):
            raise ValueError(f"char_times has {len(char_times)} entries but the text has {len(shown)} non-space characters")
        wt = {}
        for it, ct in zip(shown, char_times):
            wt[it["word"]] = min(wt.get(it["word"], ct), ct)
        for it, ct in zip(shown, char_times):
            it["t"] = ct
    start_of = (lambda k: wt[k]) if wt else (lambda k: R * k / max(1, n_words))
    centre = {k: ((v[0]["x"] + v[-1]["x"] + v[-1]["w"]) / 2, v[0]["y"] + v[0]["sz"] * 0.55) for k, v in words.items()}
    bx = (min(it["x"] for it in shown) + max(it["x"] + it["w"] for it in shown)) / 2 if shown else size[0] / 2
    by = (min(it["y"] for it in shown) + max(it["y"] + it["sz"] for it in shown)) / 2 if shown else size[1] / 2
    n = max(1, int(round(dur * fps)))
    for f in range(n):
        t = f / fps
        im = Image.new("RGBA", size, (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        if anim == "blocks":
            rows = [[it for it in items if it["line"] == li and it["ch"].strip()] for li in range(max((it["line"] for it in items), default=-1) + 1)]
            im = _blocks_frame(size, rows, t, accent); d = ImageDraw.Draw(im)
        elif anim == "typewriter":
            if wt:
                for it in shown:
                    if t >= it["t"]:
                        _put(d, it, stroke=stroke)
            else:
                count = min(len(shown), math.ceil(min(1.0, t / R) * len(shown)))
                for it in shown[:count]:
                    _put(d, it, stroke=stroke)
        elif anim == "words":
            for k, chars in words.items():
                t0 = start_of(k)
                if t < t0:
                    continue
                p = min(1.0, (t - t0) / 0.14)
                for it in chars:
                    _put(d, it, a=min(1.0, p * 1.6), scale=1 + 0.3 * (1 - p), cx=centre[k][0], cy=centre[k][1], stroke=stroke)
        elif anim == "highlight":
            a = min(1.0, t / 0.2)
            for k, chars in words.items():
                lit = t >= start_of(k)
                for it in chars:
                    _put(d, it, a=a, fill=accent if lit else "#FFFFFF", stroke=stroke)
        elif anim == "karaoke":
            a = min(1.0, t / 0.15)
            for k, chars in words.items():
                t0 = start_of(k); nxt = start_of(k + 1) if (k + 1) in words else t0 + 0.35
                lit = t >= t0; now = t0 <= t < max(nxt, t0 + 0.12)
                p = min(1.0, (t - t0) / 0.08) if now else 0.0
                for it in chars:
                    _put(d, it, a=a, fill=accent if lit else "#FFFFFF", stroke=stroke,
                         scale=1 + 0.08 * p, cx=centre[k][0], cy=centre[k][1])
        else:  # pop
            s = 0.6 + 0.5 * (t / 0.18) if t < 0.18 else (1.1 - 0.1 * ((t - 0.18) / 0.12) if t < 0.30 else 1.0)
            for it in shown:
                _put(d, it, a=min(1.0, t / 0.12), scale=s, cx=bx, cy=by, stroke=stroke)
        out_a = min(1.0, (dur - t) / 0.25)                       # fade the whole card out at the end
        if out_a < 1.0:
            im.putalpha(ImageChops.multiply(im.getchannel("A"), Image.new("L", size, int(255 * max(0.0, out_a)))))
        im.save(os.path.join(outdir, f"{f:05d}.png"), compress_level=1)
    return n

def render_box(outdir, box, dur, fps=30, size=(1080, 1920), color="#FFC83D", label=None, font=None, width=None):
    """A highlight box for screen recordings: a rounded outline that lands with a small pulse, then breathes gently,
    with an optional label above it. box = [x, y, w, h] in output pixels."""
    os.makedirs(outdir, exist_ok=True)
    from common import find_font
    x, y, w, h = [float(v) for v in box]; W = size[0]; lw = int(width or max(3, round(W * 0.006))); pad = lw * 1.5
    lf = _font(font or find_font(), max(16, round(W * 0.03)), 0) if label else None
    n = max(1, int(round(dur * fps)))
    for f in range(n):
        t = f / fps; im = Image.new("RGBA", size, (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        a = min(1.0, t / 0.15) * min(1.0, (dur - t) / 0.2)
        s = 1 + 0.08 * max(0.0, 1 - t / 0.25) + 0.015 * math.sin(max(0.0, t - 0.25) * 6)
        cx, cy = x + w / 2, y + h / 2; hw, hh = (w / 2 + pad) * s, (h / 2 + pad) * s
        d.rounded_rectangle((cx - hw, cy - hh, cx + hw, cy + hh), radius=int(min(hw, hh) * 0.25), outline=_rgba(color, a), width=lw)
        if lf:
            tw = lf.getlength(label); ty = cy - hh - lf.size * 1.6
            ty = ty if ty > 0 else cy + hh + lf.size * 0.4
            d.rounded_rectangle((cx - tw / 2 - 12, ty - 6, cx + tw / 2 + 12, ty + lf.size + 10), radius=8, fill=_rgba(color, 0.95 * a))
            d.text((cx - tw / 2, ty), label, font=lf, fill=_rgba("#141210", a))
        im.save(os.path.join(outdir, f"{f:05d}.png"), compress_level=1)
    return n
