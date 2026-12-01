#!/usr/bin/env python3
"""Voiceover tools: see where the speech is, shorten long pauses, fit a take to a length, split it into lines.

  python3 scripts/vo.py segments vo.wav                       # print each spoken part with its start and end
  python3 scripts/vo.py tighten vo.wav out.wav [--max-pause 0.5]   # shorten every pause longer than max-pause
  python3 scripts/vo.py fit vo.wav out.wav --dur 12.0         # speed up or slow down (pitch kept) to last 12 s
  python3 scripts/vo.py split vo.wav --out-dir lines/         # one file per spoken line, plus lines.json

Silence is anything quieter than --noise (default -35 dB) for at least --min-silence seconds (default 0.25).
`fit` only changes speed by up to 15% either way: more than that sounds unnatural, so it stops and says so.
`split` writes lines.json ([{"file", "dur"}]) that can be turned into `voice` entries in a project file.
"""
import argparse, json, os, re, subprocess, sys
from common import ffmpeg, info, run

def silences(path, noise=-35, min_silence=0.25):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-i", path, "-vn", "-af", f"silencedetect=noise={noise}dB:d={min_silence}",
                        "-f", "null", "-"], capture_output=True, text=True)
    st = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    dur = info(path)["duration"]
    if len(en) < len(st):
        en.append(dur)
    return [(max(0.0, a), b) for a, b in zip(st, en)], dur

def segments(path, noise=-35, min_silence=0.25):
    """Spoken parts as (start, end)."""
    sil, dur = silences(path, noise, min_silence)
    out, t = [], 0.0
    for a, b in sil:
        if a - t > 0.05:
            out.append((t, a))
        t = b
    if dur - t > 0.05:
        out.append((t, dur))
    return out

def _concat(path, parts, out, lead=0.0):
    """Join (start, end) parts of `path` with short fades so the joins do not click."""
    fc, labels = [], []
    for k, (a, b) in enumerate(parts):
        f = min(0.01, (b - a) / 4)
        fc.append(f"[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d={f:.3f},afade=t=out:st={b - a - f:.3f}:d={f:.3f}[p{k}]")
        labels.append(f"[p{k}]")
    fc.append(f"{''.join(labels)}concat=n={len(parts)}:v=0:a=1[a]")
    run(["-i", path, "-filter_complex", ";".join(fc), "-map", "[a]", out])

def tighten(path, out, max_pause=0.5, noise=-35):
    """Shorten every pause longer than max_pause to max_pause (half kept at each side). Returns (old, new) length."""
    sil, dur = silences(path, noise, max_pause)
    keep, t = [], 0.0
    for a, b in sil:
        if a <= 0.01 or b >= dur - 0.01:                  # leading and trailing silence: trim to a short breath
            cut_a, cut_b = (0.0, max(0.0, b - 0.1)) if a <= 0.01 else (min(dur, a + 0.15), dur)
        else:
            half = max_pause / 2; cut_a, cut_b = a + half, b - half
        if cut_b - cut_a > 0.02:
            if cut_a > t:
                keep.append((t, cut_a))
            t = cut_b
    if dur - t > 0.02:
        keep.append((t, dur))
    _concat(path, keep, out)
    return dur, info(out)["duration"]

def fit(path, out, target):
    dur = info(path)["duration"]; rate = dur / target
    if not 0.85 <= rate <= 1.15:
        sys.exit(f"the take is {dur:.2f}s; fitting it to {target:.2f}s needs {rate:.0%} speed, beyond 85-115%. "
                 f"Tighten the pauses first, cut a line, or change the shot length.")
    run(["-i", path, "-af", f"atempo={rate:.5f}", out])
    return dur, info(out)["duration"]

def split(path, out_dir, noise=-35, min_gap=0.45):
    os.makedirs(out_dir, exist_ok=True)
    segs = segments(path, noise, min_gap); lines = []
    for k, (a, b) in enumerate(segs, 1):
        a2, b2 = max(0.0, a - 0.05), b + 0.08
        f = os.path.join(out_dir, f"line{k:02d}.wav")
        run(["-ss", f"{a2:.3f}", "-t", f"{b2 - a2:.3f}", "-i", path, "-vn", f])
        lines.append({"file": os.path.basename(f), "dur": round(b2 - a2, 3), "source_start": round(a2, 3)})
    with open(os.path.join(out_dir, "lines.json"), "w", encoding="utf-8") as fh:
        json.dump(lines, fh, indent=1)
    return lines

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("segments"); s.add_argument("audio"); s.add_argument("--noise", type=float, default=-35); s.add_argument("--min-silence", type=float, default=0.25)
    t = sub.add_parser("tighten"); t.add_argument("audio"); t.add_argument("out"); t.add_argument("--max-pause", type=float, default=0.5); t.add_argument("--noise", type=float, default=-35)
    f = sub.add_parser("fit"); f.add_argument("audio"); f.add_argument("out"); f.add_argument("--dur", type=float, required=True)
    sp = sub.add_parser("split"); sp.add_argument("audio"); sp.add_argument("--out-dir", required=True); sp.add_argument("--noise", type=float, default=-35); sp.add_argument("--min-gap", type=float, default=0.45)
    a = p.parse_args()
    if a.cmd == "segments":
        segs = segments(a.audio, a.noise, a.min_silence)
        for k, (s0, s1) in enumerate(segs, 1):
            print(f"  {k:2d}  {s0:7.2f} - {s1:7.2f}s  ({s1 - s0:.2f}s)")
        gaps = [segs[k + 1][0] - segs[k][1] for k in range(len(segs) - 1)]
        if gaps:
            print(f"  pauses: longest {max(gaps):.2f}s, average {sum(gaps) / len(gaps):.2f}s")
    elif a.cmd == "tighten":
        old, new = tighten(a.audio, a.out, a.max_pause, a.noise)
        print(f"wrote {a.out}: {old:.2f}s -> {new:.2f}s (pauses longer than {a.max_pause}s shortened)")
    elif a.cmd == "fit":
        old, new = fit(a.audio, a.out, a.dur)
        print(f"wrote {a.out}: {old:.2f}s -> {new:.2f}s")
    else:
        lines = split(a.audio, a.out_dir, a.noise, a.min_gap)
        print(f"wrote {len(lines)} lines to {a.out_dir} (lines.json lists them)")

if __name__ == "__main__":
    main()
