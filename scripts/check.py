#!/usr/bin/env python3
"""Check a finished video without watching it: size, file size, loudness, frozen picture, short stalls, contact sheet.

  python3 scripts/check.py video.mp4 [--expect 1080x1920] [--sheet sheet.jpg] [--at 39.7 --at 50.3] [--max-mb 30]

--at T      print the loudness just before and at T, to confirm a sound effect really landed there.
--max-mb N  fail if the file is bigger than N MB (upload limits: some forms and chat apps stop at 16-30 MB).
Short stalls are stops of 0.1-1 s where the picture repeats: the stutter viewers call "lag".
Exit code 1 if a check fails. This is a measurement, not a listen: still play the result before publishing.
"""
import argparse, json, os, re, subprocess, sys
from common import ffmpeg, info, run

def loudness(path, step=1.0):
    """RMS level (dB) for each `step` seconds."""
    n = int(48000 * step)
    r = subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-i", path, "-vn", "-af",
                        f"aresample=48000,asetnsamples={n},astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
                        "-f", "null", "-"], capture_output=True, text=True)
    vals = []
    for m in re.finditer(r"RMS_level=(-?[\d.]+|-inf)", r.stdout):
        vals.append(-99.0 if m[1] == "-inf" else float(m[1]))
    return vals

def freezes(path, min_len=1.0):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-i", path, "-an", "-vf", f"freezedetect=n=-60dB:d={min_len}", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", r.stderr)]
    durs = [float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", r.stderr)]
    return list(zip(starts, durs))

def stalls(path, min_len=0.09, max_len=1.0):
    """Short stretches where the picture stops (repeated frames), 0.1-1 s: the stutter viewers call "lag".
    Longer stops are reported by freezes()."""
    return [(s, d) for s, d in freezes(path, min_len) if d < max_len]

def lufs(path):
    """Integrated loudness (LUFS) and true peak (dBTP), or None when there is no sound."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-nostats", "-i", path, "-vn", "-af", "loudnorm=print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr)
    if not m:
        return None
    v = json.loads(m[-1])
    try:
        return float(v["input_i"]), float(v["input_tp"])
    except ValueError:
        return None

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--expect"); p.add_argument("--sheet"); p.add_argument("--at", type=float, action="append", default=[]); p.add_argument("--silent-ok", action="store_true", help="a clip with no audio track is fine (e.g. a title used as a shot)")
    p.add_argument("--max-mb", type=float, help="fail if the file is larger than this many MB")
    a = p.parse_args()
    ok = True
    i = info(a.video)
    mb = os.path.getsize(a.video) / 1e6
    print(f"{a.video}\n  {i['width']}x{i['height']}  {i['fps']:g} fps  {i['duration']:.2f}s  {mb:.1f} MB  audio: {'yes' if i['has_audio'] else 'NO'}")
    if a.max_mb and mb > a.max_mb:
        print(f"  FAIL file is {mb:.1f} MB, over the {a.max_mb:g} MB limit: re-encode a smaller copy"); ok = False
    if a.expect and a.expect.lower() != f"{i['width']}x{i['height']}":
        print(f"  FAIL size: expected {a.expect}"); ok = False
    if i["has_audio"]:
        v = loudness(a.video)
        print("  loudness per second (dB): " + " ".join(f"{x:.0f}" for x in v))
        quiet = [t for t, x in enumerate(v[:-1]) if x < -45]
        if quiet:
            print(f"  WARN near-silent seconds: {quiet}")
        lu = lufs(a.video)
        if lu:
            print(f"  loudness: {lu[0]:.1f} LUFS integrated, peak {lu[1]:.1f} dBTP  (social apps play at about -14)")
            if lu[0] > -10 or lu[1] > -0.5:
                print("  WARN louder than the apps play back: it will be turned down and may distort")
            elif lu[0] < -20:
                print("  WARN much quieter than other videos in the feed")
        fine = loudness(a.video, 0.25)
        for t in a.at:
            k = int(t / 0.25)
            before = fine[max(0, k - 2)] if fine else -99; at = max(fine[k:k + 3]) if fine[k:k + 3] else -99
            verdict = "louder" if at > before + 1.5 else "NOT clearly louder"
            print(f"  cue at {t:.2f}s: {before:.0f} dB before -> {at:.0f} dB  ({verdict})")
    elif a.silent_ok:
        print("  no audio track (allowed)")
    else:
        print("  FAIL no audio track"); ok = False
    fz = freezes(a.video)
    for s, d in fz:
        print(f"  WARN picture frozen {d:.1f}s from {s:.1f}s")
    for s, d in stalls(a.video):
        print(f"  WARN short stall: the picture repeats for {d:.2f}s at {int(s // 60)}:{s % 60:05.2f}; viewers see it as lag")
    if a.sheet:
        n = 12; step = max(i["duration"] / n, 0.1)
        run(["-i", a.video, "-vf", f"fps=1/{step:.3f},scale=-2:320,tile={n}x1", "-frames:v", "1", a.sheet])
        print("  contact sheet:", a.sheet)
    print("  result:", "OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
