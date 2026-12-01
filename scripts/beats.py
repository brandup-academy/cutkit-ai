#!/usr/bin/env python3
"""Find the beats in a music file, and move a project's cuts onto them.

  python3 scripts/beats.py music.wav [--start 2 --dur 20]           # tempo and beat times
  python3 scripts/beats.py --project project.json [--max-shift 0.3] [--write]

With --project, the music is the project's `music` (its `start` is respected). Every cut between shots is moved to the
nearest beat within --max-shift seconds; shot lengths change to match, and cards, cues and voice lines move with the shot
they belong to. Without --write it only prints the plan; with --write it saves project_beats.json next to the project
(the original is never changed). Beat finding is an estimate: check the result by ear.
"""
import argparse, json, os, subprocess, sys
from common import ffmpeg
import numpy as np

SR, HOP, WIN = 22050, 256, 1024

def _decode(path, start=0.0, dur=None):
    cmd = [ffmpeg(), "-v", "error", "-nostdin", "-ss", str(start)] + (["-t", str(dur)] if dur else []) + \
          ["-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)

def onset_envelope(y):
    """Spectral flux: how much new energy arrives in each frame."""
    if len(y) < WIN:
        return np.zeros(1)
    n = 1 + (len(y) - WIN) // HOP
    frames = np.lib.stride_tricks.as_strided(y, shape=(n, WIN), strides=(y.strides[0] * HOP, y.strides[0])) * np.hanning(WIN)
    mag = np.log1p(np.abs(np.fft.rfft(frames, axis=1)) * 10)
    flux = np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)
    flux = np.concatenate([[0], flux])
    flux -= np.convolve(flux, np.ones(16) / 16, mode="same")          # remove the slow loudness trend
    return np.maximum(flux, 0)

def beats(path, start=0.0, dur=None):
    """Returns (bpm, [beat times in seconds from `start`])."""
    env = onset_envelope(_decode(path, start, dur)); fps = SR / HOP
    if env.max() <= 0:
        return 0.0, []
    env = env / env.max()
    ac = np.correlate(env, env, mode="full")[len(env) - 1:]
    lo, hi = int(fps * 60 / 180), int(fps * 60 / 70)                 # 70-180 BPM
    if hi >= len(ac):
        return 0.0, []
    lag = lo + int(np.argmax(ac[lo:hi] * np.exp(-((np.arange(lo, hi) - fps * 60 / 115) / (fps * 0.4)) ** 2 * 0.15)))
    period = lag / fps; bpm = 60 / period
    # phase: the offset whose beat grid lands on the most onset energy
    best, phase = -1, 0
    for off in range(lag):
        sc = env[off::lag].sum()
        if sc > best:
            best, phase = sc, off
    out, i = [], phase
    while i < len(env):                                              # walk the grid, snapping each beat to a nearby onset peak
        w = max(1, int(lag * 0.1)); a, b = max(0, i - w), min(len(env), i + w + 1)
        j = a + int(np.argmax(env[a:b])); out.append(round(j / fps + WIN / (2 * SR), 3)); i = j + lag   # frame centre
    return bpm, out

def snap_project(pj, base, max_shift=0.3):
    m = pj.get("music") or sys.exit("the project has no music to find beats in")
    mpath = m["file"] if os.path.isabs(m["file"]) else os.path.join(base, m["file"]); ms = float(m.get("start", 0))
    shots = pj["shots"]
    starts, total = [0.0], float(shots[0]["dur"]); tds = [0.0]
    for s in shots[1:]:
        tr = s.get("transition"); td = float((tr if isinstance(tr, dict) else {}).get("dur", 0.4)) if tr else 0.0
        tds.append(td); starts.append(total - td); total += float(s["dur"]) - td
    bpm, bt = beats(mpath, ms, total + 1)
    if not bt:
        sys.exit("no clear beat found in the music")
    new_starts, plan = [0.0], []
    for i in range(1, len(shots)):
        near = min(bt, key=lambda b: abs(b - starts[i]))
        ns = near if abs(near - starts[i]) <= max_shift else starts[i]
        lo = new_starts[-1] + tds[i] + 0.5                             # every shot keeps at least 0.5 s plus its transition
        ns = max(ns, lo)
        new_starts.append(ns); plan.append((i + 1, starts[i], ns))
    new = json.loads(json.dumps(pj))
    for i in range(len(shots) - 1):
        new["shots"][i]["dur"] = round(new_starts[i + 1] - new_starts[i] + tds[i + 1], 3)
    new["shots"][-1]["dur"] = round(max(0.5, starts[-1] + float(shots[-1]["dur"]) - new_starts[-1]), 3)
    def shift(t):
        k = max(i for i in range(len(starts)) if starts[i] <= t + 1e-6)
        return round(t + new_starts[k] - starts[k], 3)
    for c in new.get("cards", []):
        d = float(c["to"]) - float(c["from"]); c["from"] = shift(float(c["from"])); c["to"] = round(c["from"] + d, 3)
    for key in ("cues", "voice"):
        for c in new.get(key, []):
            c["at"] = shift(float(c["at"]))
    return bpm, plan, new

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("music", nargs="?"); p.add_argument("--start", type=float, default=0); p.add_argument("--dur", type=float)
    p.add_argument("--project"); p.add_argument("--max-shift", type=float, default=0.3); p.add_argument("--write", action="store_true")
    a = p.parse_args()
    if a.project:
        from build import load
        pj = load(a.project); base = os.path.dirname(os.path.abspath(a.project))
        bpm, plan, new = snap_project(pj, base, a.max_shift)
        print(f"music tempo about {bpm:.0f} BPM")
        for n, old, ns in plan:
            print(f"  cut into shot {n}: {old:6.2f}s -> {ns:6.2f}s" + ("" if abs(ns - old) > 0.005 else "  (no beat close enough)"))
        if a.write:
            out = os.path.splitext(a.project)[0] + "_beats.json"
            with open(out, "w", encoding="utf-8") as fh:
                json.dump(new, fh, indent=1, ensure_ascii=False)
            print("wrote", out, "(build it, then check the cuts by ear)")
        return
    if not a.music:
        sys.exit("give a music file or --project")
    bpm, bt = beats(a.music, a.start, a.dur)
    print(f"tempo about {bpm:.0f} BPM, {len(bt)} beats")
    print("  " + " ".join(f"{b:.2f}" for b in bt))

if __name__ == "__main__":
    main()
