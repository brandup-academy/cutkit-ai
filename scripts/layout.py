#!/usr/bin/env python3
"""Keyword-title layout: a big title at the top, an optional cut-out person or character, and screenshot cards that float in.

  python3 scripts/layout.py layout.json [--out layout.mp4]

Renders a silent video (feed it to build.py as a shot to add voice, captions and music; explainer.py does that for you).
layout.json:
  {"size": [1080, 1920], "fps": 30, "dur": 12,
   "background": "desk.jpg" | "bg.mp4" | "#101418",       image, video (looped) or a colour
   "push": 1.06,                                          slow zoom on an image background (1 = still)
   "titles": [{"lines": ["3 [[AI]] tools", "for your ads"], "from": 0, "to": 4, "y": 230, "font_size": 120,
               "accent": "#FFD400", "stroke": 6}],        [[double brackets]] colour the keyword; "title": {...} for one
   "person": {"file": "me.png" | "me.mov" | "green.mp4", "key": "green", "height": 0.55, "x": 0.5, "bottom": 0},
   "cards":  [{"file": "shot1.png", "from": 1, "to": 5, "x": 0.68, "y": 0.42, "width": 0.46, "tilt": -4,
               "enter": "slide" | "rise" | "fade", "float": true, "behind": false, "max_height": 0.45}]}
Person: a PNG with a transparent background, a video with an alpha channel (.mov ProRes 4444 or .webm), or footage shot on
a green screen ("key": "green", or any colour "#00FF00"). Cutting a person out of ordinary footage needs a segmentation
model, which CutKit does not include: cut them out first in any editor that removes backgrounds, then use the PNG or video.
Cards get rounded corners, a soft shadow and the tilt; x and y place the card's centre as a share of the frame. "behind"
puts a card behind the person. Text and cards are checked against the vertical-app safe zone (120 px sides, bottom 340 px).
"""
import argparse, json, os, shutil, sys, tempfile
from common import info, run

SIDE, BOTTOM = 120, 340

def _hex(c, default=(16, 20, 24)):
    c = (c or "").lstrip("#")
    if len(c) not in (6, 8):
        return default
    return tuple(int(c[i:i + 2], 16) for i in range(0, len(c), 2))

def card_png(src, out, width_px, tilt=0.0, radius=0.035, border=0, shadow=True):
    """Rounded, shadowed, tilted card. Returns (png, w, h) of the written image."""
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.open(src).convert("RGBA")
    w = int(width_px); h = round(im.height * w / im.width)
    im = im.resize((w, h), Image.LANCZOS)
    r = max(4, round(w * radius))
    mask = Image.new("L", (w, h), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    if border:
        frame = Image.new("RGBA", (w + 2 * border, h + 2 * border), (255, 255, 255, 0))
        fm = Image.new("L", frame.size, 0); ImageDraw.Draw(fm).rounded_rectangle((0, 0, frame.width - 1, frame.height - 1), r + border, fill=255)
        frame.paste((255, 255, 255, 255), (0, 0), fm)
        frame.paste(im, (border, border), mask); im = frame
        mask = fm; w, h = frame.size
    else:
        im.putalpha(Image.composite(im.getchannel("A"), Image.new("L", (w, h), 0), mask))
    pad = round(w * 0.08)
    canvas = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        sm = Image.new("L", canvas.size, 0); sm.paste(mask, (pad, pad + round(pad * 0.35)))
        sh.putalpha(sm.point(lambda v: int(v * 0.55)))
        canvas = Image.alpha_composite(canvas, sh.filter(ImageFilter.GaussianBlur(pad * 0.45)))
    canvas.alpha_composite(im, (pad, pad))
    if tilt:
        canvas = canvas.rotate(-float(tilt), resample=Image.BICUBIC, expand=True)
    canvas.save(out)
    return out, canvas.width, canvas.height, pad

def _title_png(t, out, W, H, P):
    from make_card import draw_card, layout
    font = t.get("font"); cjk = t.get("cjk_font")
    kw = dict(font=P(font) if font else None, cjk_font=P(cjk) if cjk else None, font_index=t.get("font_index", 0),
              font_size=t.get("font_size", round(120 * W / 1080)), y=t.get("y", round(H * 0.12)), accent=t.get("accent", "#FFD400"),
              color=t.get("color", "#FFFFFF"), margin=round(t.get("margin", SIDE + 10) * W / 1080), line_gap=float(t.get("line_gap", 0.25)))
    draw_card(out, t["lines"], (W, H), stroke=t.get("stroke", 6), **kw)
    its = layout(t["lines"], (W, H), **{k: v for k, v in kw.items()})
    return (min(i["x"] for i in its), min(i["y"] for i in its), max(i["x"] + i["w"] for i in its), max(i["y"] + i["sz"] * 1.25 for i in its)) if its else None

def build(pj, base, out):
    P = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    W, H = pj.get("size", [1080, 1920]); fps = pj.get("fps", 30); dur = float(pj["dur"])
    warns, tmp = [], tempfile.mkdtemp(prefix="layout_")
    sx, sb = SIDE * W / 1080, BOTTOM * H / 1920
    try:
        ins, fc = [], []
        bg = pj.get("background", "#101418")
        if bg.startswith("#") or not os.path.exists(P(bg)):
            if not bg.startswith("#"):
                warns.append(f"background {bg} not found: using a dark colour")
                bg = "#101418"
            ins += ["-f", "lavfi", "-i", f"color=c=0x{bg.lstrip('#')[:6]}:s={W}x{H}:r={fps}:d={dur:.3f}"]
            fc.append("[0:v]format=rgba[bg]")
        else:
            vi = info(P(bg)); is_img = vi["duration"] <= 0.05 or P(bg).lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
            push = float(pj.get("push", 1.06 if is_img else 1.0))
            ins += (["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", P(bg)] if is_img else
                    ["-stream_loop", "-1", "-t", f"{dur:.3f}", "-i", P(bg)])
            cover = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps}"
            if push > 1.001:
                cover += (f",scale=w='trunc({W}*(1+{push - 1:.4f}*t/{dur:.3f})/2)*2':h='trunc({H}*(1+{push - 1:.4f}*t/{dur:.3f})/2)*2'"
                          f":eval=frame:flags=bicubic,crop={W}:{H}")
            fc.append(f"[0:v]{cover},format=rgba[bg]")
        cur, n = "bg", 1
        def overlay(label, x, y, a, b, extra=""):
            nonlocal cur
            fc.append(f"[{cur}][{label}]overlay=x='{x}':y='{y}':enable='between(t,{a:.3f},{b:.3f})'{extra}[o{label}]"); cur = f"o{label}"

        def add_cards(front):
            nonlocal n
            for k, c in enumerate(pj.get("cards", [])):
                if bool(c.get("behind", False)) == front:
                    continue
                if not os.path.exists(P(c["file"])):
                    warns.append(f"card {k + 1}: {c['file']} not found"); continue
                a, b = float(c.get("from", 0)), float(c.get("to", dur))
                from PIL import Image
                with Image.open(P(c["file"])) as im_:
                    aspect = im_.height / im_.width
                wpx = min(float(c.get("width", 0.46)) * W, float(c.get("max_height", 0.45)) * H / aspect)
                png, cw, ch, pad = card_png(P(c["file"]), os.path.join(tmp, f"card{k}.png"), wpx,
                                            c.get("tilt", 0), border=int(c.get("border", 0)), shadow=c.get("shadow", True))
                cx, cy = float(c.get("x", 0.5)) * W, float(c.get("y", 0.42)) * H
                x0, y0 = cx - cw / 2, cy - ch / 2
                if x0 + pad < sx - 1 or x0 + cw - pad > W - sx + 1:
                    warns.append(f"card {k + 1} ({c['file']}) comes closer than {SIDE} px to the side: the app's buttons cover the right edge")
                if y0 + ch - pad > H - sb:
                    warns.append(f"card {k + 1} ({c['file']}) reaches into the bottom {BOTTOM} px, where the app draws its caption")
                ins.extend(["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", png])
                L = f"c{k}"; T = 0.35
                fc.append(f"[{n}:v]format=rgba,fade=t=in:st={a:.3f}:d=0.25:alpha=1,fade=t=out:st={max(a, b - 0.2):.3f}:d=0.2:alpha=1[{L}]"); n += 1
                ease = f"pow(1-min(1,max(0,(t-{a:.3f})/{T})),3)"
                enter = c.get("enter", "slide")
                X, Y = f"{x0:.1f}", f"{y0:.1f}"
                if enter == "slide":
                    off = (W - x0 + 40) if cx >= W / 2 else -(x0 + cw + 40)
                    X = f"{x0:.1f}+({off:.1f})*{ease}"
                elif enter == "rise":
                    Y = f"{y0:.1f}+{0.08 * H:.1f}*{ease}"
                if c.get("float", True):
                    Y += f"+{0.006 * H:.1f}*sin(2*PI*(t-{a:.3f})/3.2+{k})"
                overlay(L, X, Y, a, b)

        add_cards(front=False)
        p = pj.get("person")
        if p:
            f = P(p["file"])
            if not os.path.exists(f):
                warns.append(f"person {p['file']} not found")
            else:
                vi = info(f); still = vi["duration"] <= 0.05 or f.lower().endswith(".png")
                pre = ["-c:v", "libvpx-vp9"] if f.lower().endswith(".webm") else []
                ins += (["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", f] if still else
                        pre + ["-stream_loop", "-1", "-t", f"{dur:.3f}", "-i", f])
                ph = round(float(p.get("height", 0.55)) * H / 2) * 2
                key = p.get("key")
                k_ = ""
                if key:
                    col = "0x00FF00" if key == "green" else ("0x0000FF" if key == "blue" else "0x" + key.lstrip("#")[:6])
                    k_ = f"chromakey={col}:{p.get('similarity', 0.16)}:{p.get('blend', 0.06)},despill=type={'blue' if key == 'blue' else 'green'},"
                fc.append(f"[{n}:v]fps={fps},format=rgba,{k_}scale=-2:{ph}:flags=lanczos[pp]"); n += 1
                px = float(p.get("x", 0.5)) * W; bottom = float(p.get("bottom", 0)) * H
                overlay("pp", f"{px:.1f}-overlay_w/2", f"{H - bottom:.1f}-overlay_h", float(p.get("from", 0)), float(p.get("to", dur)))
        add_cards(front=True)
        titles = pj.get("titles") or ([pj["title"]] if pj.get("title") else [])
        for k, t in enumerate(titles):
            png = os.path.join(tmp, f"title{k}.png")
            box = _title_png(t, png, W, H, P)
            if box and box[3] > H - sb:
                warns.append(f"title \"{' / '.join(t['lines'])[:40]}\" reaches into the bottom {BOTTOM} px")
            a, b = float(t.get("from", 0)), float(t.get("to", dur))
            ins += ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", png]
            L = f"t{k}"
            fin = "" if a < 0.05 else f"fade=t=in:st={a:.3f}:d=0.2:alpha=1,"   # no fade on the first frame: it is the thumbnail
            fc.append(f"[{n}:v]format=rgba,{fin}fade=t=out:st={max(a, b - 0.15):.3f}:d=0.15:alpha=1[{L}]"); n += 1
            Y = f"{0.025 * H:.1f}*pow(1-min(1,max(0,(t-{a:.3f})/0.3)),3)" if a >= 0.05 else "0"
            overlay(L, "0", Y, a, b)
        fc.append(f"[{cur}]format=yuv420p[v]")
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        run(ins + ["-filter_complex", ";".join(fc), "-map", "[v]", "-t", f"{dur:.3f}", "-r", str(fps), "-an",
                   "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return warns

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layout"); ap.add_argument("--out")
    a = ap.parse_args()
    pj = json.load(open(a.layout, encoding="utf-8")); base = os.path.dirname(os.path.abspath(a.layout))
    out = a.out or os.path.join(base, pj.get("out", "layout.mp4"))
    warns = build(pj, base, out)
    for w in warns:
        print("  WARN", w)
    print(f"wrote {out}  ({info(out)['duration']:.2f}s, no sound; add voice, captions and music with build.py)")
    print("Look at it: check that no card covers the title or the person's face.")

if __name__ == "__main__":
    main()
