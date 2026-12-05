#!/usr/bin/env python3
"""Make a cover (thumbnail) image for a finished video: pick a sharp, well-lit frame and put the title on it.

  python3 scripts/cover.py out.mp4 --title "COLD BREW|[[RM9]] TODAY" [--kicker "NEW"] [--at 4.2]
                           [--out cover.jpg] [--size 1080x1920] [--place middle] [--logo logo.png] [--candidates picks.jpg]

--title     the words on the cover; "|" starts a new line, [[double brackets]] colour a phrase with --accent.
            Only use words the user supplied.
--at T      use the frame at T seconds. Without it, frames across the video are scored (sharpness, light,
            contrast; the first and last 8% are skipped) and the best one is used.
--project FILE  the video's project file: frames where a caption card is on screen are skipped, so the
            cover title does not sit on top of other text.
--candidates FILE  also write the six best frames side by side, labelled with their times, to choose --at from.
--place     top | middle | bottom (default middle). Instagram's profile grid shows the middle 3:4 of a 9:16
            cover, so the title is kept inside that area; the result says if anything falls outside it.
--size      cover size (default: the video's own size). Wider or taller sources are centre-cropped.
Needs Pillow and numpy. Writes a JPG (quality 92).
"""
import argparse, os, shutil, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw
from common import info, run
from make_card import draw_card, layout

def frames(video, times, width=360):
    """Small frames at the given times, as numpy grey arrays plus the PIL images."""
    td = tempfile.mkdtemp()
    out = []
    try:
        for k, t in enumerate(times):
            p = os.path.join(td, f"f{k}.png")
            run(["-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", "-vf", f"scale={width}:-2", p])
            if os.path.exists(p):
                im = Image.open(p).convert("RGB"); im.load()
                out.append((t, im))
    finally:
        shutil.rmtree(td, ignore_errors=True)
    return out

def score(im):
    """Higher is better: sharp edges, mid brightness, good contrast. Near-black or blown-out frames score 0."""
    g = np.asarray(im.convert("L"), dtype=np.float32) / 255.0
    mean, std = float(g.mean()), float(g.std())
    if mean < 0.08 or mean > 0.94 or std < 0.04:
        return 0.0
    lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    sharp = float(lap.var()) ** 0.5
    light = 1.0 - abs(mean - 0.5) * 1.4
    return sharp * max(light, 0.05) * min(std / 0.22, 1.0)

def card_spans(project):
    from build import load
    return [(float(c.get("from", 0)), float(c.get("to", 0))) for c in load(project).get("cards", [])]

def best_frames(video, n=24, project=None):
    d = info(video)["duration"]
    if d <= 0:
        sys.exit("could not read the video's length")
    times = [d * (0.08 + 0.84 * k / max(n - 1, 1)) for k in range(n)]
    if project:
        spans = card_spans(project)
        free = [t for t in times if not any(a - 0.2 <= t <= b + 0.2 for a, b in spans)]
        times = free or times
    scored = [(score(im), t, im) for t, im in frames(video, times)]
    return sorted(scored, key=lambda x: -x[0])

def candidates_sheet(picks, out):
    picks = picks[:6]
    w, h = picks[0][2].size
    sheet = Image.new("RGB", (w * len(picks), h + 40), "black")
    d = ImageDraw.Draw(sheet)
    for k, (_, t, im) in enumerate(picks):
        sheet.paste(im, (k * w, 0))
        d.text((k * w + 8, h + 10), f"--at {t:.2f}", fill="white")
    sheet.save(out)

def fit_crop(im, W, H):
    """Scale to cover W x H and centre-crop."""
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))

def make_cover(video, title, out, at=None, kicker=None, size=None, place="middle", logo=None,
               accent="#B0F03E", font=None, font_size=None, candidates=None, project=None):
    picks = None
    if at is None or candidates:
        picks = best_frames(video, project=project)
        if not picks or picks[0][0] <= 0:
            sys.exit("no usable frame found (all too dark, too bright or flat): choose one with --at")
        if candidates:
            candidates_sheet(picks, candidates)
    if at is None:
        at = picks[0][1]
    vi = info(video)
    W, H = size or (vi["width"], vi["height"])
    full = frames(video, [at], width=max(W, 2))
    if not full:
        sys.exit(f"could not read a frame at {at:.2f}s")
    im = fit_crop(full[0][1], W, H).convert("RGBA")

    lines = [ln.strip() for ln in title.split("|") if ln.strip()]
    if not lines:
        sys.exit("--title is empty")
    fs = font_size or round(W * 0.105)
    safe_top, safe_bot = (H - W * 4 / 3) / 2 if H > W * 4 / 3 else 0, None
    safe_bot = H - safe_top
    block = len(lines) * fs * 1.42 + (fs * 0.9 if kicker else 0)
    y0 = {"top": safe_top + H * 0.06, "bottom": safe_bot - block - H * 0.06}.get(place, (H - block) / 2 - H * 0.04)

    # darken behind the text so it reads on any frame
    shade = Image.new("L", (W, H), 0)
    sd = ImageDraw.Draw(shade)
    pad = fs * 1.2
    for y in range(int(max(0, y0 - pad)), int(min(H, y0 + block + pad))):
        edge = min(y - (y0 - pad), (y0 + block + pad) - y) / pad
        sd.line([(0, y), (W, y)], fill=int(150 * max(0.0, min(1.0, edge))))
    im = Image.composite(Image.new("RGBA", (W, H), (0, 0, 0, 255)), im, shade)

    td = tempfile.mkdtemp()
    try:
        y = y0
        if kicker:
            kp = os.path.join(td, "k.png")
            draw_card(kp, [f"[[{kicker}]]"], (W, H), font=font, font_size=round(fs * 0.5), y=round(y), accent=accent, stroke=3)
            im.alpha_composite(Image.open(kp)); y += fs * 0.9
        tp = os.path.join(td, "t.png")
        draw_card(tp, lines, (W, H), font=font, font_size=fs, y=round(y), accent=accent, stroke=max(3, fs // 18))
        im.alpha_composite(Image.open(tp))
        items = layout(lines, (W, H), font=font, font_size=fs, y=round(y))
    finally:
        shutil.rmtree(td, ignore_errors=True)
    if logo:
        lg = Image.open(logo).convert("RGBA")
        lw = round(W * 0.18); lg = lg.resize((lw, round(lg.height * lw / lg.width)), Image.LANCZOS)
        im.alpha_composite(lg, (round(W * 0.06), round(safe_top + H * 0.03)))
    im.convert("RGB").save(out, quality=92)

    bottom = max(it["y"] + it["sz"] for it in items)
    smallest = min(it["sz"] for it in items)
    notes = []
    if safe_top and (y0 < safe_top or bottom > safe_bot):
        notes.append("WARN part of the title is outside the middle 3:4: it will be cut off in the Instagram profile grid")
    if smallest < fs * 0.6:
        notes.append(f"WARN the title was shrunk to {smallest}px to fit: shorten it or split it over more lines")
    return at, notes

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--title", required=True); p.add_argument("--kicker")
    p.add_argument("--at", type=float); p.add_argument("--out", default="cover.jpg"); p.add_argument("--size")
    p.add_argument("--place", choices=["top", "middle", "bottom"], default="middle"); p.add_argument("--logo")
    p.add_argument("--accent", default="#B0F03E"); p.add_argument("--font"); p.add_argument("--font-size", type=int)
    p.add_argument("--candidates", help="also write the six best frames, labelled with their times")
    p.add_argument("--project", help="project file: skip frames where a caption card is on screen")
    a = p.parse_args()
    size = None
    if a.size:
        try:
            size = tuple(int(v) for v in a.size.lower().split("x"))
        except ValueError:
            sys.exit("--size must look like 1080x1920")
    at, notes = make_cover(a.video, a.title, a.out, a.at, a.kicker, size, a.place, a.logo, a.accent, a.font, a.font_size, a.candidates, a.project)
    print(f"cover: {a.out} (frame at {at:.2f}s)")
    if a.candidates:
        print(f"candidates: {a.candidates}")
    for n in notes:
        print("  " + n)
    print("Look at the cover before using it: the frame was chosen by measurement, not by eye.")

if __name__ == "__main__":
    main()
