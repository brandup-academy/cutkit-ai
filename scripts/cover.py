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
--look      bold (default): centred bold title with an outline on a dark band.
            editorial: left-aligned title in the accent colour with a soft shadow, an optional --kicker above and --sub
            below, a gentle dark fade over the bottom of the picture, all inside the 3:4 grid crop. A serif font suits
            it (--font, e.g. Songti for Chinese on a Mac).
--sub TEXT  editorial look: a smaller line under the title.
--size      cover size (default: the video's own size). Wider or taller sources are centre-cropped.
--into VIDEO  also write VIDEO_cover.mp4: the video with the cover as its first frame (`--hold`, default one frame).
            Link previews in WhatsApp, Facebook and Telegram and some upload screens use the first frame, which is black
            when the video fades in. Picture and sound stay in sync. Pick the in-app cover as well where the app offers it.
Needs Pillow and numpy. Writes a JPG (quality 92).

  python3 scripts/cover.py out.mp4 --title "..." --into out.mp4            cover.jpg + out_cover.mp4
  python3 scripts/cover.py out.mp4 --use cover.jpg --into out.mp4          put an existing cover image first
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

def _soft_text(im, xy, text, font, fill, blur, alpha=170, off=(0, 4)):
    from PIL import ImageFilter
    sh = Image.new("L", im.size, 0)
    ImageDraw.Draw(sh).text((xy[0] + off[0], xy[1] + off[1]), text, font=font, fill=alpha)
    im.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(im).text(xy, text, font=font, fill=fill)

def editorial(im, lines, kicker, sub, accent, font, fs, safe_top, safe_bot, logo):
    """Left-aligned editorial cover: kicker, accent title, sub line, soft shadows, bottom fade, logo top-right."""
    import re
    from make_card import _load
    from common import find_font
    from PIL import ImageColor, ImageFilter
    W, H = im.size; M = round(W * 72 / 1080)
    cjk = bool(re.search(r"[\u3000-\u9fff]", " ".join(lines + [kicker or "", sub or ""])))
    path = font or find_font(cjk=cjk) or find_font()
    lines = [re.sub(r"\[\[|\]\]", "", ln) for ln in lines]
    d = ImageDraw.Draw(im)
    size = fs
    while size > 24 and max(d.textlength(ln, font=_load(path, size)) for ln in lines) > W - 2 * M:
        size -= 4
    ft, fk = _load(path, size), _load(path, round(size * 0.37))
    g = Image.new("L", (1, H), 0)                                  # dark fade over the bottom of the picture
    for y in range(H):
        u = (y - 0.47 * H) / (0.86 * H - 0.47 * H)
        g.putpixel((0, y), int(max(0.0, min(1.0, u)) ** 1.4 * 165))
    rgb = im.convert("RGB"); rgb.paste((10, 8, 12), (0, 0), g.resize((W, H))); im = rgb.convert("RGBA")
    kh = round(size * 0.37 * 1.5) if kicker else 0; th = round(size * 1.2) * len(lines); sh = round(size * 0.33 * 1.6) if sub else 0
    y = round(safe_bot - H * 0.12 - (kh + th + sh)); top = y
    acc = ImageColor.getrgb(accent)
    if kicker:
        _soft_text(im, (M, y), kicker, fk, (255, 255, 255), 10); y += kh
    for ln in lines:
        _soft_text(im, (M, y), ln, ft, acc, 14, 190, (0, 6)); y += round(size * 1.2)
    if sub:
        _soft_text(im, (M, y + round(size * 0.05)), sub, _load(path, round(size * 0.33)), (255, 255, 255), 10)
    if logo:
        lg = Image.open(logo).convert("RGBA"); lw = round(W * 0.22)
        lg = lg.resize((lw, round(lg.height * lw / lg.width)), Image.LANCZOS)
        lx, ly = W - lw - M, round(safe_top + H * 0.012)
        halo = Image.new("L", im.size, 0); halo.paste(lg.getchannel("A"), (lx, ly))
        im.paste((0, 0, 0), (0, 0), halo.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.7)))
        im.alpha_composite(lg, (lx, ly))
    return im, top, y + sh, size

def make_cover(video, title, out, at=None, kicker=None, size=None, place="middle", logo=None,
               accent="#B0F03E", font=None, font_size=None, candidates=None, project=None, look="bold", sub=None):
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
    if look == "editorial":
        im, top, bottom, used = editorial(im, lines, kicker, sub, accent, font, font_size or round(W * 0.14), safe_top, safe_bot, logo)
        im.convert("RGB").save(out, quality=92)
        notes = []
        if safe_top and (top < safe_top or bottom > safe_bot):
            notes.append("WARN part of the title is outside the middle 3:4: it will be cut off in the Instagram profile grid")
        if used < (font_size or round(W * 0.14)) * 0.6:
            notes.append(f"WARN the title was shrunk to {used}px to fit: shorten it or split it over more lines")
        return at, notes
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

def put_first(video, cover, out=None, hold=None):
    """Write a copy of `video` whose first frame(s) show `cover`. hold = seconds (default: one frame)."""
    vi = info(video)
    W, H, fps = vi["width"], vi["height"], vi["fps"] or 30
    hold = max(float(hold) if hold else 1.0 / fps, 1.0 / fps)
    out = out or os.path.splitext(video)[0] + "_cover.mp4"
    ms = int(round(hold * 1000))
    fc = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps},format=yuv420p,trim=duration={hold:.4f}[c];"
          f"[1:v]setsar=1,fps={fps},format=yuv420p[v];[c][v]concat=n=2:v=1:a=0[vv]")
    args = ["-loop", "1", "-t", f"{hold + 1:.3f}", "-i", cover, "-i", video, "-filter_complex"]
    maps = ["-map", "[vv]"]
    if vi["has_audio"]:
        fc += f";[1:a]adelay={ms}:all=1[aa]"; maps += ["-map", "[aa]", "-c:a", "aac", "-b:a", "192k"]
    run(args + [fc] + maps + ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", f"{fps:g}", "-movflags", "+faststart", out])
    return out, hold

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--title"); p.add_argument("--kicker")
    p.add_argument("--use", help="an existing cover image: skip making one")
    p.add_argument("--into", help="write VIDEO_cover.mp4 with the cover as the first frame")
    p.add_argument("--hold", type=float, help="with --into: seconds the cover shows (default one frame)")
    p.add_argument("--at", type=float); p.add_argument("--out", default="cover.jpg"); p.add_argument("--size")
    p.add_argument("--place", choices=["top", "middle", "bottom"], default="middle"); p.add_argument("--logo")
    p.add_argument("--accent", default="#B0F03E"); p.add_argument("--font"); p.add_argument("--font-size", type=int)
    p.add_argument("--candidates", help="also write the six best frames, labelled with their times")
    p.add_argument("--project", help="project file: skip frames where a caption card is on screen")
    p.add_argument("--look", choices=["bold", "editorial"], default="bold"); p.add_argument("--sub")
    a = p.parse_args()
    if a.use:
        if not a.into:
            sys.exit("--use needs --into VIDEO")
        o, h = put_first(a.into, a.use, hold=a.hold)
        print(f"video with the cover first: {o} (cover shows {h:.3f}s)")
        return
    if not a.title:
        sys.exit("--title is required (or use --use cover.jpg --into VIDEO)")
    size = None
    if a.size:
        try:
            size = tuple(int(v) for v in a.size.lower().split("x"))
        except ValueError:
            sys.exit("--size must look like 1080x1920")
    at, notes = make_cover(a.video, a.title, a.out, a.at, a.kicker, size, a.place, a.logo, a.accent, a.font, a.font_size, a.candidates, a.project, a.look, a.sub)
    print(f"cover: {a.out} (frame at {at:.2f}s)")
    if a.candidates:
        print(f"candidates: {a.candidates}")
    for n in notes:
        print("  " + n)
    print("Look at the cover before using it: the frame was chosen by measurement, not by eye.")
    if a.into:
        o, h = put_first(a.into, a.out, hold=a.hold)
        print(f"video with the cover first: {o} (cover shows {h:.3f}s)")

if __name__ == "__main__":
    main()
