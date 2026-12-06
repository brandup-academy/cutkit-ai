#!/usr/bin/env python3
"""Faceless animated explainer: a script in, a captioned vertical video out. No presenter, no shoot.

  python3 scripts/explainer.py script.json [--dir out/] [--no-build]

script.json:
  {"background": "desk.jpg" | "bg.mp4" | "#101418",  "push": 1.06,
   "character": {"file": "mascot.png", "height": 0.26, "x": 0.17, "bottom": 0.36},   optional (PNG, alpha video or green screen)
   "title": ["3 [[AI]] tools", "for your ads"],                 big title card over the first line (replaces its title and card)
   "voice": {"engine": "say", "name": "Samantha", "rate": 180},  or {"engine": "edge", "name": "en-US-AriaNeural"}
                                                                or {"engine": "files"} with "file" on every line
   "lines": [{"say": "Most small shops waste hours on ads.", "title": ["Waste [[hours]]?"], "card": "shot1.png"},
             {"say": "Tool one writes your captions.", "title": ["1. [[Captions]]"], "card": "shot2.png", "file": "l2.wav"}],
   "music": {"file": "bed.mp3", "volume": 0.5},   optional
   "gap": 0.25, "accent": "#FFD400", "out": "explainer.mp4"}

Steps: a voice file per line (macOS `say`, the free `edge-tts` package, or your own recordings / any voice service
you already pay for, saved as files) -> lines placed one after another -> captions from the script text (the exact
words, so nothing is misheard), each starting 1-2 frames after its line -> layout.py draws the background, character,
title per line and the line's screenshot card -> build.py adds voice, captions at 70% height and music.
Voice engines: `say` is built into macOS and sounds synthetic. `edge-tts` (pip install edge-tts) uses an unofficial
connection to Microsoft's online voices: it can stop working, and check the terms before using it in paid ads.
Then check:  python3 scripts/check.py OUT.mp4 --spec ig --project OUT_project.json   and  python3 scripts/reelcheck.py OUT.mp4
"""
import argparse, json, os, re, shutil, subprocess, sys
from common import info, run

CJK = re.compile(r"[　-鿿＀-￯]")

def tts(text, out, voice):
    eng = voice.get("engine", "say")
    if eng == "say":
        if not shutil.which("say"):
            sys.exit("the `say` voice is macOS only: use \"engine\": \"edge\" or \"files\"")
        aiff = out + ".aiff"
        cmd = ["say", "-o", aiff] + (["-v", voice["name"]] if voice.get("name") else []) + (["-r", str(voice["rate"])] if voice.get("rate") else [])
        subprocess.run(cmd + [text], check=True)
        run(["-i", aiff, "-ar", "48000", "-ac", "1", out]); os.remove(aiff)
    elif eng == "edge":
        exe = shutil.which("edge-tts")
        cmd = [exe] if exe else [sys.executable, "-m", "edge_tts"]
        mp3 = out + ".mp3"
        r = subprocess.run(cmd + ["--voice", voice.get("name", "en-US-AriaNeural"), "--text", text, "--write-media", mp3]
                           + ([f"--rate={voice['rate']}"] if voice.get("rate") else []), capture_output=True, text=True)
        if r.returncode or not os.path.exists(mp3):
            sys.exit("edge-tts failed (pip install edge-tts; it needs the internet): " + (r.stderr.strip().splitlines() or ["?"])[-1])
        run(["-i", mp3, "-ar", "48000", "-ac", "1", out]); os.remove(mp3)
    else:
        sys.exit(f"unknown voice engine {eng}: say, edge or files")
    return out

def speech_span(path):
    """(start, end) of the speech in a voice file, from silence detection."""
    from vo import segments
    segs = segments(path, noise=-40, min_silence=0.2)
    d = info(path)["duration"]
    return (segs[0][0], segs[-1][1]) if segs else (0.0, d)

def line_captions(text, a, b, fps):
    """Captions for one line spoken from a to b: the script words timed by their share of the characters."""
    from captions import chunk, to_caption
    toks = list(text) if CJK.search(text) and " " not in text.strip() else re.findall(r"\S+\s*", text)
    weights = [max(1, len(re.sub(r"\W", "", t))) for t in toks]
    tot, t, words = sum(weights), a, []
    for tok, w in zip(toks, weights):
        e = t + (b - a) * w / tot
        words.append((tok if CJK.search(tok) else (" " + tok.strip() if words else tok.strip()), t, e)); t = e
    groups = chunk(words, gap=10)
    caps = []
    for i, g in enumerate(groups):
        nxt = groups[i + 1][0][1] if i + 1 < len(groups) else None
        c = to_caption(g, nxt)
        shift = 1.5 / fps
        c["from"] = round(c["from"] + shift, 3); c["char_times"] = [round(x + shift, 3) for x in c["char_times"]]
        c["to"] = round(min(c["to"] + shift, b + 0.35), 3)
        caps.append(c)
    return caps

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("script"); ap.add_argument("--dir"); ap.add_argument("--no-build", action="store_true", help="stop after the project files")
    a = ap.parse_args()
    sp = json.load(open(a.script, encoding="utf-8")); base = os.path.dirname(os.path.abspath(a.script))
    P = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    d = os.path.abspath(a.dir or os.path.join(base, "explainer_build")); os.makedirs(d, exist_ok=True)
    fps, gap, voice = 30, float(sp.get("gap", 0.25)), sp.get("voice", {"engine": "say"})
    lead = 0.3                                            # the first frame is a picture with the title, then the voice starts
    t, voice_items, caps, cards, titles, spans = lead, [], [], [], [], []
    for k, ln in enumerate(sp["lines"]):
        if voice.get("engine") == "files" or ln.get("file"):
            if not ln.get("file"):
                sys.exit(f"line {k + 1} has no \"file\" (voice engine is files)")
            src = P(ln["file"]); wav = os.path.join(d, f"line{k + 1:02d}.wav"); run(["-i", src, "-ar", "48000", "-ac", "1", wav])
        else:
            wav = tts(ln["say"], os.path.join(d, f"line{k + 1:02d}.wav"), voice)
        s0, s1 = speech_span(wav); dur = info(wav)["duration"]
        at = t - s0                                        # place the speech itself at t
        voice_items.append({"file": os.path.basename(wav), "at": round(max(0.0, at), 3)})
        a0, b0 = max(0.0, at) + s0, max(0.0, at) + s1
        caps += line_captions(ln["say"], a0, b0, fps)
        spans.append((a0, b0))
        t = b0 + gap
    total = round(t + 0.6, 3)
    big = sp.get("title")
    first_end = round((spans[1][0] if len(spans) > 1 else total) - 0.05, 3)
    if big:                                                # the big title card, centre of the frame, over the first line
        titles.append({"lines": big, "from": 0, "to": first_end, "y": round(1920 * (0.17 if sp.get("character") else 0.30)), "font_size": sp.get("big_title_size", 150),
                       "accent": sp.get("accent", "#FFD400"), "stroke": 8})
    for k, (ln, (a0, b0)) in enumerate(zip(sp["lines"], spans)):
        if big and k == 0:
            continue                                       # the first line shows the big title instead of its own title and card
        nxt = spans[k + 1][0] if k + 1 < len(spans) else total
        if ln.get("title"):
            titles.append({"lines": ln["title"], "from": 0 if k == 0 else round(a0 - 0.1, 3), "to": round(nxt - 0.05, 3),
                           "accent": sp.get("accent", "#FFD400"), "font_size": sp.get("title_size", 110)})
        if ln.get("card"):
            side = bool(sp.get("character"))                # with a character the card moves right to make room for it
            c = {"file": P(ln["card"]), "from": round(max(0.0, a0 - 0.1), 3), "to": round(nxt - 0.05, 3), "x": 0.57 if side else 0.5,
                 "y": 0.38 if side else 0.40, "width": 0.60 if side else 0.70, "max_height": 0.34, "tilt": (-3, 3)[k % 2], "enter": ("slide", "rise")[k % 2]}
            c.update({kk: v for kk, v in ln.items() if kk in ("x", "y", "width", "max_height", "tilt", "enter", "float", "behind")})
            cards.append(c)
    stem = os.path.splitext(sp.get("out", "explainer.mp4"))[0]
    lay = {"size": [1080, 1920], "fps": fps, "dur": total, "background": P(sp["background"]) if not str(sp.get("background", "#")).startswith("#") else sp.get("background", "#101418"),
           "push": sp.get("push", 1.06), "titles": titles, "cards": cards}
    if sp.get("character"):
        ch = dict(sp["character"]); ch["file"] = P(ch["file"]); ch.setdefault("bottom", 0.36); ch.setdefault("height", 0.26); ch.setdefault("x", 0.17)
        lay["person"] = ch
    lj, cj, pj = (os.path.join(d, f"{stem}_layout.json"), os.path.join(d, f"{stem}_captions.json"), os.path.join(d, f"{stem}_project.json"))
    json.dump(lay, open(lj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(caps, open(cj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    proj = {"out": f"{stem}.mp4", "size": [1080, 1920], "fps": fps, "fade": 0, "margin": 130,
            "shots": [{"src": f"{stem}_layout.mp4", "dur": total, "zoom": 0}],
            "voice": voice_items, "voice_dir": ".",
            "captions": {"file": os.path.basename(cj), "anim": "highlight", "y": round(1920 * 0.70), "stroke": 5, "accent": sp.get("accent", "#FFD400")}}
    if sp.get("music"):
        m = dict(sp["music"]); m["file"] = P(m["file"]); proj["music"] = m
    json.dump(proj, open(pj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(sp['lines'])} lines, {total:.1f}s, {len(caps)} captions -> {d}")
    if a.no_build:
        print(f"next:  python3 scripts/layout.py {lj} --out {os.path.join(d, stem + '_layout.mp4')}  then  python3 scripts/build.py {pj}")
        return
    from layout import build as render_layout
    for w in render_layout(lay, d, os.path.join(d, f"{stem}_layout.mp4")):
        print("  WARN", w)
    here = os.path.dirname(os.path.abspath(__file__))
    r = subprocess.run([sys.executable, os.path.join(here, "build.py"), pj])
    if r.returncode:
        sys.exit(r.returncode)
    print(f"done: {os.path.join(d, stem + '.mp4')}")
    print(f"check:  python3 scripts/check.py {os.path.join(d, stem + '.mp4')} --spec ig --project {pj}")
    print("Listen to it: synthetic voices mispronounce names, prices and Malay or Chinese words; fix the spelling in the script.")

if __name__ == "__main__":
    main()
