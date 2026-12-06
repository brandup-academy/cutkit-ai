#!/usr/bin/env python3
"""Delivery spec checks for a finished video, used by `check.py --spec ig` (or run directly).

  python3 scripts/spec.py out.mp4 [--spec ig] [--project project.json]

ig (Instagram Reels / TikTok / Shorts, vertical):
  file      1080x1920, 30 fps, H.264 video + AAC sound, sound and picture the same length (within 2 frames)
  loudness  -14 LUFS (+-1), true peak at or below -1.5 dBTP
  picture   no black stretch of 0.1 s or more except the fade at the very start or end
  text      with --project: every card inside 120 px side margins and above the bottom 340 px (the app's caption and
            buttons), and not over a face (needs OpenCV; says "not checked" without it); captions are not shown before
            the voice is heard (only checked when the project has no music, which would hide the voice onset)
Returns a list of (level, message) with level FAIL or WARN; the caller prints them.
"""
import argparse, os, re, subprocess, sys
from common import ffmpeg, info

SPECS = {"ig": {"size": (1080, 1920), "fps": 30, "lufs": -14.0, "tp": -1.5, "side": 120, "bottom": 340}}

def _streams(path):
    err = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-i", path], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    v = re.search(r"Video: (\w+)", err); a = re.search(r"Audio: (\w+)", err)
    return (v[1] if v else None), (a[1] if a else None)

def _stream_len(path, kind):
    """Decoded length of the first video ("v") or audio ("a") stream, in seconds."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-i", path, "-map", f"0:{kind}:0", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    t = re.findall(r"time=(\d+):(\d+):([\d.]+)", r.stderr)
    return int(t[-1][0]) * 3600 + int(t[-1][1]) * 60 + float(t[-1][2]) if t else None

def blacks(path, min_len=0.1):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-i", path, "-an", "-vf", f"blackdetect=d={min_len}:pic_th=0.98",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)]

def card_boxes(project_path, W, H):
    """(index, lines, from, to, box) for every text card and caption in the project, laid out as build.py does."""
    from build import load
    from make_card import layout
    import json
    pj = load(project_path); base = os.path.dirname(os.path.abspath(project_path))
    P = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    cards = [dict(c) for c in pj.get("cards", []) if "lines" in c]
    cap = pj.get("captions")
    if cap and os.path.exists(P(cap["file"])):
        off = float(cap.get("offset", 0))
        for c in json.load(open(P(cap["file"]), encoding="utf-8")):
            cards.append(dict({k: cap[k] for k in ("font_size", "y", "font", "cjk_font", "line_gap") if k in cap},
                              lines=c["lines"], **{"from": c["from"] + off, "to": c["to"] + off, "caption": True}))
    out = []
    for k, c in enumerate(cards):
        font = c.get("font", pj.get("font")); cjk = c.get("cjk_font", pj.get("cjk_font"))
        its = layout(c["lines"], (W, H), P(font) if font else None, P(cjk) if cjk else None, c.get("font_index", pj.get("font_index", 0)),
                     c.get("font_size", round(72 * W / 1080)), c.get("y"), margin=pj.get("margin"),
                     line_gap=float(c.get("line_gap", pj.get("line_gap", 0.42))))
        if its:
            box = (min(i["x"] for i in its), min(i["y"] for i in its), max(i["x"] + i["w"] for i in its), max(i["y"] + i["sz"] * 1.25 for i in its))
            out.append((k, c["lines"], float(c["from"]), float(c["to"]), box, bool(c.get("caption"))))
    return out, pj

def faces_at(path, t, W, H):
    """Face boxes in the frame at t (output pixels), or None when OpenCV is not installed."""
    try:
        import cv2
        cascade = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        det = cv2.CascadeClassifier(cascade)
        if det.empty():
            return None
    except (ImportError, AttributeError):            # not installed, or a build without the classic face detector
        return None
    import tempfile
    from common import run
    fd, png = tempfile.mkstemp(suffix=".png"); os.close(fd)
    try:
        run(["-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf", "scale=540:-2", png])
        g = cv2.cvtColor(cv2.imread(png), cv2.COLOR_BGR2GRAY)
        s = W / g.shape[1]
        return [(x * s, y * s, (x + w) * s, (y + h) * s) for x, y, w, h in det.detectMultiScale(g, 1.15, 6, minSize=(40, 40))]
    finally:
        os.remove(png)

def voice_onset(levels, t, step=0.05, window=0.6):
    """First time at or after t-0.3 s where the level jumps 6 dB above the quietest of the 0.2 s before it."""
    k0 = max(4, int((t - 0.3) / step))
    for k in range(k0, min(len(levels), int((t + window) / step))):
        if levels[k] > min(levels[k - 4:k]) + 6 and levels[k] > -40:
            return k * step
    return None

def check_spec(path, spec="ig", project=None):
    from check import lufs, loudness
    S = SPECS[spec]; res = []
    vi = info(path); W, H = vi["width"], vi["height"]
    if (W, H) != S["size"]:
        res.append(("FAIL", f"size is {W}x{H}; the {spec} spec is {S['size'][0]}x{S['size'][1]}"))
    if abs(vi["fps"] - S["fps"]) > 0.05:
        res.append(("FAIL", f"{vi['fps']:g} fps; the {spec} spec is {S['fps']} fps"))
    vc, ac = _streams(path)
    if vc != "h264":
        res.append(("FAIL", f"video codec is {vc}; deliver H.264"))
    if ac != "aac":
        res.append(("FAIL", f"audio codec is {ac}; deliver AAC"))
    if ac:
        lv, la = _stream_len(path, "v"), _stream_len(path, "a")
        if lv and la and abs(lv - la) > 2 / S["fps"]:
            res.append(("WARN", f"sound is {la:.2f}s and picture {lv:.2f}s: they should end together"))
        lu = lufs(path)
        if lu:
            if abs(lu[0] - S["lufs"]) > 1:
                res.append(("WARN", f"loudness {lu[0]:.1f} LUFS; the spec is {S['lufs']:g} (+-1)"))
            if lu[1] > S["tp"] + 0.05:
                res.append(("WARN", f"true peak {lu[1]:.1f} dBTP; keep it at or below {S['tp']:g}"))
    for a, b in blacks(path):
        if (a < 0.05 or b > vi["duration"] - 0.05) and b - a <= 0.6:
            continue                                   # the fade in or out
        res.append(("WARN", f"black picture {a:.2f}-{b:.2f}s"))
    if not project:
        res.append(("NOTE", "text safe zone, faces and caption timing not checked: add --project project.json"))
        return res
    boxes, pj = card_boxes(project, W, H)
    side, bottom = S["side"] * W / 1080, S["bottom"] * H / 1920
    face_note = False
    for k, lines, a, b, (x0, y0, x1, y1), is_cap in boxes:
        name = f"{'caption' if is_cap else 'card'} \"{' / '.join(lines)[:40]}\" ({a:.1f}s)"
        if x0 < side - 1 or x1 > W - side + 1:
            res.append(("WARN", f"{name} is closer than {S['side']} px to the side: the app's buttons cover the right edge"))
        if y1 > H - bottom:
            res.append(("WARN", f"{name} reaches into the bottom {S['bottom']} px, where the app draws its caption and buttons"))
        fs = faces_at(path, (a + b) / 2, W, H)
        if fs is None:
            face_note = True
        elif any(min(x1, f[2]) > max(x0, f[0]) and min(y1, f[3]) > max(y0, f[1]) for f in fs):
            res.append(("WARN", f"{name} covers a face: move it with y"))
    if face_note:
        res.append(("NOTE", "captions over faces not checked: OpenCV with its face detector is not installed (pip install opencv-python-headless)"))
    caps = [x for x in boxes if x[5]]
    if caps and pj.get("music"):
        res.append(("NOTE", "caption timing against the voice not checked: the music hides where the voice starts"))
    elif caps:
        lv = loudness(path, 0.05); early = 0
        for k, lines, a, b, box, _ in caps:
            on = voice_onset(lv, a)
            if on is not None and a < on - 0.04:
                early += 1
                if early <= 3:
                    res.append(("WARN", f"caption \"{' / '.join(lines)[:40]}\" shows at {a:.2f}s, before the voice at {on:.2f}s: "
                                        f"start captions 1-2 frames after the voice (captions.offset)"))
        if early > 3:
            res.append(("WARN", f"{early - 3} more captions show before the voice"))
    return res

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--spec", default="ig", choices=list(SPECS)); p.add_argument("--project")
    a = p.parse_args()
    res = check_spec(a.video, a.spec, a.project)
    for lvl, msg in res:
        print(f"  {lvl} {msg}")
    print(f"  spec {a.spec}: {'FAILED' if any(l == 'FAIL' for l, _ in res) else 'OK'}")
    sys.exit(1 if any(l == "FAIL" for l, _ in res) else 0)

if __name__ == "__main__":
    main()
