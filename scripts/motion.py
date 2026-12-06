#!/usr/bin/env python3
"""Animated brand title / end card: kicker, title letters popping in one by one, an accent bar and a subtitle.

  python3 scripts/motion.py out.mp4 --title "BrandUp Academy" [--kicker "AI VIDEO LAB"] [--subtitle "Learn AI. Create better content."]
                            [--size 9:16] [--dur 3] [--accent "#B0F03E"] [--bg "#0A0B0D"] [--font FONT] [--engine python|hyperframes]

The result is an ordinary MP4: use it as a shot in a project file ({"src": "intro.mp4", "dur": 3}), or put
{"motion": {...}, "dur": 3} straight into a shot.
engine "python" (default) draws it with Pillow: no extra installs. --font is a font file path (a system font is used if omitted).
engine "hyperframes" renders an HTML template with HyperFrames (Apache-2.0) via `npx hyperframes@<pinned version>`:
it needs Node.js 22+, Chrome (downloaded on first run), ffprobe and internet; --font is then a CSS font list. Telemetry: run
`npx hyperframes telemetry disable` once if you do not want usage statistics sent to HeyGen.
"""
import argparse, html, json, os, re, shutil, subprocess, sys, tempfile
from common import ffmpeg, find_font

HF_VERSION = "0.9.56"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = {"9:16": (1080, 1920, "portrait"), "16:9": (1920, 1080, "landscape"), "1:1": (1080, 1080, "square")}

def _expose(src, bin_dir, name):
    """Make `src` callable as `name` from bin_dir: a symlink where allowed, a copy otherwise (Windows needs .exe)."""
    dst = os.path.join(bin_dir, name + (".exe" if os.name == "nt" else ""))
    try:
        if os.name == "nt":
            raise OSError("copy on Windows")
        os.symlink(src, dst)
    except OSError:
        shutil.copy2(src, dst)

_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]")

def render_title(out, title, kicker="", subtitle="", size="9:16", dur=3.0, accent="#B0F03E", bg="#0A0B0D", ink="#FFFFFF",
                 font=None, template="brand_title", engine="python", fps=30):
    if engine == "hyperframes":
        return render_title_hyperframes(out, title, kicker, subtitle, size if isinstance(size, str) else "9:16", dur, accent, bg, ink,
                                        font or "Inter, 'Helvetica Neue', Arial, 'PingFang SC', 'Microsoft YaHei', sans-serif", template)
    if engine != "python":
        sys.exit("motion engine must be 'python' or 'hyperframes'")
    return render_title_python(out, title, kicker, subtitle, size, dur, accent, bg, ink, font, fps)

def render_title_python(out, title, kicker="", subtitle="", size="9:16", dur=3.0, accent="#B0F03E", bg="#0A0B0D", ink="#FFFFFF",
                        font=None, fps=30):
    """Pillow version of the brand title: same timing and layout as the HyperFrames template, no Node.js or Chrome."""
    from PIL import Image, ImageColor, ImageDraw, ImageFilter
    from make_card import _load
    W, H = SIZES[size][:2] if isinstance(size, str) else size
    if dur < 1.5:
        sys.exit("--dur must be at least 1.5 seconds so the title can finish animating")
    path = font if font and os.path.exists(str(font)) else find_font(cjk=bool(_CJK.search(title + kicker + subtitle))) or find_font()
    rgb = lambda c, a=255: ImageColor.getrgb(c)[:3] + (int(a),)
    margin = round(W * 0.12); maxw = W - 2 * margin
    # title: as big as possible (<= 13% of the width) with no word broken across lines
    ts = int(min(W * 0.13, H * 0.12)); words = title.split() if not _CJK.search(title) else list(title)
    while ts > 24 and max(_load(path, ts).getlength(w) for w in words) > maxw:
        ts -= 2
    tf = _load(path, ts); sep = "" if _CJK.search(title) else " "; lines, cur = [], ""
    for w in words:
        t = (cur + sep + w) if cur else w
        if tf.getlength(t) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    lines.append(cur)
    ks, ss = max(14, int(W * 0.03)), max(16, int(W * 0.04))
    kf, sf = _load(path, ks), _load(path, ss)
    kspace = ks * 0.3; kw = sum(kf.getlength(c) + kspace for c in kicker) - kspace if kicker else 0
    line_h = ts * 1.12; bar_h = max(4, int(W * 0.008)); bar_w = int(W * 0.18)
    block = (ks * 2.2 if kicker else 0) + len(lines) * line_h + ts * 0.35 + bar_h + (ss * 2.0 if subtitle else 0)
    y = (H - block) / 2; ky = y; y += ks * 2.2 if kicker else 0
    chars = []                                            # (char, x, y, width) for every title letter
    for ln in lines:
        x = (W - tf.getlength(ln)) / 2
        for c in ln:
            cw = tf.getlength(c); chars.append((c, x, y, cw)); x += cw
        y += line_h
    by = y + ts * 0.25; sy = by + bar_h + ss * 0.9
    base = Image.new("RGB", (W, H), rgb(bg)[:3])
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gr = int(W * 0.45); cy = H / 2
    ImageDraw.Draw(glow).ellipse((W / 2 - gr, cy - gr * 0.8, W / 2 + gr, cy + gr * 0.8), fill=rgb(accent, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(int(W * 0.12)))
    shown = [c for c in chars if c[0].strip()]; stagger = min(0.05, 0.9 / max(1, len(shown)))
    ease = lambda p: 1 - (1 - max(0.0, min(1.0, p))) ** 3
    cache = {}
    def font_at(px):
        px = max(6, int(px))
        if px not in cache:
            cache[px] = _load(path, px)
        return cache[px]
    proc = subprocess.Popen([ffmpeg(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
                             "-i", "-", "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    n = int(round(dur * fps))
    for f in range(n):
        t = f / fps; im = base.copy().convert("RGBA")
        g = glow.copy(); g.putalpha(g.getchannel("A").point(lambda v: int(v * ease(t / 0.8)))); im.alpha_composite(g)
        d = ImageDraw.Draw(im)
        if kicker:
            a = ease(t / 0.35); x = (W - kw) / 2
            for c in kicker:
                d.text((x, ky + (1 - a) * ks * 0.6), c, font=kf, fill=rgb(accent, 255 * a)); x += kf.getlength(c) + kspace
        k = 0
        for c, x, cy0, cw in chars:
            if not c.strip():
                continue
            p = ease((t - 0.15 - k * stagger) / 0.28); k += 1
            if p <= 0:
                continue
            sc = 0.6 + 0.4 * p; fnt = font_at(ts * sc)
            d.text((x + cw * (1 - sc) / 2, cy0 + ts * (1 - sc) * 0.6 + (1 - p) * ts * 0.4), c, font=fnt, fill=rgb(ink, 255 * min(1.0, p * 1.4)))
        pb = ease((t - 0.6) / 0.5)
        if pb > 0:
            half = bar_w * pb / 2; d.rectangle((W / 2 - half, by, W / 2 + half, by + bar_h), fill=rgb(accent))
        if subtitle:
            ps = ease((t - 0.9) / 0.5)
            if ps > 0:
                d.text(((W - sf.getlength(subtitle)) / 2, sy + (1 - ps) * ss * 0.8), subtitle, font=sf, fill=rgb(ink, 230 * ps))
        proc.stdin.write(im.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg failed while encoding the title")
    return os.path.abspath(out)

def render_title_hyperframes(out, title, kicker="", subtitle="", size="9:16", dur=3.0, accent="#B0F03E", bg="#0A0B0D", ink="#FFFFFF",
                             font="Inter, 'Helvetica Neue', Arial, 'PingFang SC', 'Microsoft YaHei', sans-serif", template="brand_title"):
    from common import find_npx, find_ffprobe
    npx, node_dir = find_npx()                                         # npx.cmd on Windows; or CutKit's own Node.js
    if not npx:
        sys.exit("motion titles need Node.js 22+ for HyperFrames. Run:  python3 scripts/setup_video.py --install")
    if size not in SIZES:
        sys.exit(f"--size must be one of {list(SIZES)}")
    W, H, res = SIZES[size]
    if dur < 1.5:
        sys.exit("--dur must be at least 1.5 seconds so the title can finish animating")
    src = os.path.join(ROOT, "motion", template, "index.html")
    with open(src, encoding="utf-8") as fh:
        page = fh.read()
    margin = round(W * 180 / 1080)
    longest = max((len(w) for w in title.split()), default=1)        # size so the longest word fits on one line
    title_size = int(min(W * 0.13, H * 0.12, (W - 2 * margin) / (longest * 0.62)))
    # letters animate one by one, but a word never breaks across lines
    spans = " ".join('<span class="w">' + "".join(f'<span class="c">{html.escape(c)}</span>' for c in word) + "</span>" for word in title.split())
    vals = {"W": W, "H": H, "RESOLUTION": res, "DUR": dur, "BG": bg, "INK": ink, "ACCENT": accent, "FONT": font, "MARGIN": margin,
            "GLOW": int(W * 0.9), "GLOW_HALF": int(W * 0.45), "KICK_SIZE": int(W * 0.03), "TITLE_SIZE": title_size,
            "SUB_SIZE": int(W * 0.04), "BAR_W": int(W * 0.18), "KICKER": html.escape(kicker), "TITLE_SPANS": spans,
            "SUBTITLE": html.escape(subtitle)}
    for k, v in vals.items():
        page = page.replace("{{" + k + "}}", str(v))
    tmp = tempfile.mkdtemp(prefix="motion_")
    try:
        with open(os.path.join(tmp, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page)
        with open(os.path.join(tmp, "hyperframes.json"), "w") as fh:
            json.dump({"media": {"autoProxy": True}}, fh)
        env = dict(os.environ)
        ff = ffmpeg()
        bin_dir = tempfile.mkdtemp(prefix="motion_bin_")                 # outside the project folder
        _expose(ff, bin_dir, "ffmpeg")                                  # HyperFrames looks for ffmpeg and ffprobe on PATH
        probe = find_ffprobe()
        if not probe:
            sys.exit("motion titles need ffprobe (part of a full FFmpeg install). Run:  python3 scripts/setup_video.py --install")
        _expose(probe, bin_dir, "ffprobe")
        env["PATH"] = os.pathsep.join([bin_dir] + ([node_dir] if node_dir else []) + [env.get("PATH", "")])
        out_abs = os.path.abspath(out)
        r = subprocess.run([npx, "--yes", f"hyperframes@{HF_VERSION}", "render", "-o", out_abs, "--fps", "30", "--quality", "high", "--quiet"],
                           cwd=tmp, env=env, capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(out_abs):
            sys.exit("HyperFrames render failed:\n" + (r.stderr or r.stdout)[-2500:])
        return out_abs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if 'bin_dir' in locals():
            shutil.rmtree(bin_dir, ignore_errors=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out"); p.add_argument("--title", required=True); p.add_argument("--kicker", default=""); p.add_argument("--subtitle", default="")
    p.add_argument("--size", default="9:16"); p.add_argument("--dur", type=float, default=3.0)
    p.add_argument("--accent", default="#B0F03E"); p.add_argument("--bg", default="#0A0B0D"); p.add_argument("--ink", default="#FFFFFF")
    p.add_argument("--font", help="python engine: a font file; hyperframes engine: a CSS font list")
    p.add_argument("--engine", default="python", choices=["python", "hyperframes"])
    a = p.parse_args()
    print("wrote", render_title(a.out, a.title, a.kicker, a.subtitle, a.size, a.dur, a.accent, a.bg, a.ink, a.font, engine=a.engine))
