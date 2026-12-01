#!/usr/bin/env python3
"""Find what is on screen at a time in the finished video: which shot, where in its source, which cards and sounds.

  python3 scripts/locate.py project.json 0:47 1:11 0.04
  python3 scripts/locate.py project.json 0.47 --seconds      # treat 0.47 as 0.47 seconds

Times can be written M:SS (0:47), M:SS.s (1:11.5), or the way people often write them in notes: "0.47" means 0:47 and
"1.11" means 1:11 (minutes.seconds). A plain number without a dot ("12") is seconds. Use --seconds to read every number
as seconds. Times refer to the finished timeline, after transitions.
"""
import argparse, json, os, re, sys
from common import info
from build import load

def parse_time(text, seconds=False):
    t = text.strip()
    m = re.fullmatch(r"(\d+):(\d{1,2}(?:\.\d+)?)", t)
    if m:
        return int(m[1]) * 60 + float(m[2]), f"{t} = {int(m[1]) * 60 + float(m[2]):.2f}s"
    m = re.fullmatch(r"(\d+)\.(\d{2})", t)
    if m and not seconds and int(m[2]) < 60:
        v = int(m[1]) * 60 + int(m[2])
        return float(v), f"{t} read as {m[1]}:{m[2]} = {v}s (use --seconds if you meant {t} seconds)"
    try:
        return float(t), f"{t} = {float(t):.2f}s"
    except ValueError:
        sys.exit(f"cannot read the time '{text}'. Write it like 0:47, 1:11.5 or 12")

def timeline(pj):
    """Start time of every shot on the finished timeline, its duration, and the total length."""
    shots = pj.get("shots") or sys.exit("project has no shots")
    starts, total = [0.0], float(shots[0]["dur"])
    for s in shots[1:]:
        tr = s.get("transition"); td = 0.0
        if tr:
            td = float((tr if isinstance(tr, dict) else {}).get("dur", 0.4))
        starts.append(total - td); total += float(s["dur"]) - td
    return starts, total

def describe(pj, base, t):
    shots = pj["shots"]; starts, total = timeline(pj)
    out = []
    if t > total + 0.01:
        return [f"  past the end: the video is {total:.2f}s long"]
    on = [i for i, s in enumerate(shots) if starts[i] - 1e-6 <= t < starts[i] + float(s["dur"]) - 1e-6] or [len(shots) - 1]
    for i in on:
        s = shots[i]; into = t - starts[i]
        what = s.get("src") or s.get("image") or ("motion title: " + s["motion"].get("title", "") if "motion" in s else "?")
        line = f"  shot {i + 1} of {len(shots)} ({what}), {into:.2f}s into a {float(s['dur']):.2f}s shot"
        if "src" in s:
            src_t = float(s.get("start", 0)) + into * float(s.get("speed", 1.0))
            line += f"; source time {src_t:.2f}s"
        if s.get("fx"):
            line += f"; fx {', '.join(s['fx'])}"
        out.append(line)
    if len(on) > 1:
        out.append(f"  (inside the transition between shots {on[0] + 1} and {on[-1] + 1})")
    for k, c in enumerate(pj.get("cards", [])):
        if "box" in c and float(c["from"]) <= t <= float(c["to"]):
            out.append(f"  highlight box {k + 1} at {c['box']} ({c['from']}-{c['to']}s)")
        elif float(c["from"]) <= t <= float(c["to"]):
            out.append(f"  card {k + 1}: \"{' / '.join(c.get('lines', []))}\" ({c['from']}-{c['to']}s)")
    for kind, key, folder in (("cue", "cues", pj.get("sfx_dir", ".")), ("voice line", "voice", pj.get("voice_dir", pj.get("sfx_dir", ".")))):
        for k, c in enumerate(pj.get(key, [])):
            fp = c["file"] if os.path.isabs(c["file"]) else os.path.join(base, folder, c["file"])
            try:
                ln = float(c.get("end", info(fp)["duration"])) - float(c.get("start", 0))
            except SystemExit:
                ln = 0.0
            if float(c["at"]) <= t <= float(c["at"]) + ln:
                extra = f" \"{c['text']}\"" if c.get("text") else ""
                out.append(f"  {kind} {k + 1} ({c['file']}){extra}, {t - float(c['at']):.2f}s in")
    return out

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("project"); p.add_argument("times", nargs="+"); p.add_argument("--seconds", action="store_true")
    a = p.parse_args()
    pj = load(a.project); base = os.path.dirname(os.path.abspath(a.project))
    for text in a.times:
        t, how = parse_time(text, a.seconds)
        print(how)
        for line in describe(pj, base, t):
            print(line)

if __name__ == "__main__":
    main()
