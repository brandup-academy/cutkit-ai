#!/usr/bin/env python3
"""Cut the idle stretches out of a screen recording: where the picture is still AND nobody is speaking.

  python3 scripts/trim_idle.py rec.mp4                       # show what would be cut
  python3 scripts/trim_idle.py rec.mp4 --out trimmed.mp4 [--min-idle 1.5] [--keep 0.4] [--noise -40]

A stretch counts as idle when the picture does not change for at least --min-idle seconds and, if the recording has sound,
it is also quiet (below --noise dB) for that time, so narration over a still screen is never cut. Each idle stretch is
shortened to --keep seconds. The plan lists old and new times, so notes made on the original can be found in the result.
"""
import argparse, json, os, sys
from common import info, run
from check import freezes
from vo import silences

def idle_spans(path, min_idle=1.5, noise=-40):
    still = freezes(path, min_idle); i = info(path)
    if not i["has_audio"]:
        return [(s, s + d) for s, d in still]
    quiet, _ = silences(path, noise, min_idle)
    out = []
    for s, d in still:
        for a, b in quiet:
            lo, hi = max(s, a), min(s + d, b)
            if hi - lo >= min_idle:
                out.append((lo, hi))
    return out

def plan(path, min_idle=1.5, keep=0.4, noise=-40):
    dur = info(path)["duration"]; cuts = []
    for a, b in idle_spans(path, min_idle, noise):
        c0, c1 = a + keep / 2, b - keep / 2
        if c1 - c0 > 0.1:
            cuts.append((c0, c1))
    segs, t = [], 0.0
    for c0, c1 in cuts:
        if c0 > t:
            segs.append((t, c0))
        t = c1
    if dur > t:
        segs.append((t, dur))
    return cuts, segs, dur

def render(path, segs, out):
    has_a = info(path)["has_audio"]; fc, lab = [], []
    for k, (a, b) in enumerate(segs):
        fc.append(f"[0:v]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS[v{k}]")
        lab.append(f"[v{k}]")
        if has_a:
            fc.append(f"[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.01,afade=t=out:st={max(0, b - a - 0.01):.3f}:d=0.01[a{k}]")
            lab.append(f"[a{k}]")
    fc.append(f"{''.join(lab)}concat=n={len(segs)}:v=1:a={1 if has_a else 0}[v]" + ("[a]" if has_a else ""))
    run(["-i", path, "-filter_complex", ";".join(fc), "-map", "[v]"] + (["-map", "[a]", "-c:a", "aac", "-b:a", "192k"] if has_a else []) +
        ["-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--out"); p.add_argument("--min-idle", type=float, default=1.5)
    p.add_argument("--keep", type=float, default=0.4); p.add_argument("--noise", type=float, default=-40)
    a = p.parse_args()
    cuts, segs, dur = plan(a.video, a.min_idle, a.keep, a.noise)
    if not cuts:
        print(f"no idle stretch of {a.min_idle}s or more found"); return
    removed = sum(c1 - c0 for c0, c1 in cuts); new_t = 0.0
    print(f"{len(cuts)} idle stretches, {removed:.1f}s to remove ({dur:.1f}s -> {dur - removed:.1f}s)")
    for a0, b0 in segs:
        print(f"  keep {a0:7.2f}-{b0:7.2f}s  ->  new {new_t:7.2f}-{new_t + b0 - a0:7.2f}s"); new_t += b0 - a0
    if a.out:
        render(a.video, segs, a.out)
        with open(os.path.splitext(a.out)[0] + "_segments.json", "w") as fh:
            json.dump([{"from": round(x, 3), "to": round(y, 3)} for x, y in segs], fh, indent=1)
        print("wrote", a.out, f"({info(a.out)['duration']:.1f}s)")

if __name__ == "__main__":
    main()
