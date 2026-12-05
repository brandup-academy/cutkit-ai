#!/usr/bin/env python3
"""Check a finished video without watching it: size, file size, loudness, frozen picture, short stalls, contact sheet.

  python3 scripts/check.py video.mp4 [--expect 1080x1920] [--sheet sheet.jpg] [--grid review.jpg [--every 1]]
                                     [--at 39.7 --at 50.3] [--max-mb 30] [--speech lines.txt | --project project.json]

--grid FILE one frame every `--every` seconds (default 1), each labelled with its time (0:07), for reviewing a whole cut.
--speech FILE  the voiceover script, one line per row: the video's speech is transcribed (faster-whisper) and every line
            is reported as found (with its time), garbled, or MISSING. --project uses the `text` of each `voice` line
            instead and also flags lines that play more than 0.5 s away from their `at` time. --lang en|zh|ms helps.

--at T      print the loudness just before and at T, to confirm a sound effect really landed there.
--max-mb N  fail if the file is bigger than N MB (upload limits: some forms and chat apps stop at 16-30 MB).
Short stalls are stops of 0.1-1 s where the picture repeats: the stutter viewers call "lag".
Exit code 1 if a check fails. This is a measurement, not a listen: still play the result before publishing.

--gate      the fixed quality gate: every WARN except a long frozen picture counts as an issue, and the video passes only with 0 issues
            (and no FAIL). The rules are fixed in this file and have no options, so they cannot be loosened
            for one video. Each run is logged in gate.log beside the video; when a later version has more
            issues than the best one logged, the gate says which version to go back to.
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

def grid(path, out, every=1.0, cols=6, height=240):
    """A review sheet: one frame every `every` seconds, labelled m:ss, in rows of `cols`."""
    import tempfile, shutil, glob
    from PIL import Image, ImageDraw
    from make_card import _load
    from common import find_font
    td = tempfile.mkdtemp(prefix="grid_")
    try:
        run(["-i", path, "-vf", f"fps=1/{every},scale=-2:{height}", os.path.join(td, "%05d.png")])
        frames = sorted(glob.glob(os.path.join(td, "*.png")))
        if not frames:
            return None
        w0, h0 = Image.open(frames[0]).size; rows = (len(frames) + cols - 1) // cols; pad = 6
        sheet = Image.new("RGB", (cols * (w0 + pad) + pad, rows * (h0 + pad) + pad), (24, 24, 24))
        font = _load(find_font(), max(14, height // 9)); d = ImageDraw.Draw(sheet)
        for k, f in enumerate(frames):
            x, y = pad + (k % cols) * (w0 + pad), pad + (k // cols) * (h0 + pad)
            sheet.paste(Image.open(f).convert("RGB"), (x, y))
            t = k * every; label = f"{int(t // 60)}:{t % 60:04.1f}" if every < 1 else f"{int(t // 60)}:{int(t % 60):02d}"
            d.rectangle((x, y, x + font.getlength(label) + 10, y + font.size + 8), fill=(0, 0, 0))
            d.text((x + 5, y + 3), label, font=font, fill=(255, 230, 0))
        sheet.save(out, quality=85)
        return len(frames)
    finally:
        shutil.rmtree(td, ignore_errors=True)

_PUNCT = re.compile(r"[^\w\u3040-\u30ff\u3400-\u9fff]+")

def _tokens(text):
    """Lower-case words; Chinese/Japanese characters count one by one."""
    out = []
    for w in _PUNCT.sub(" ", text.lower()).split():
        out += list(w) if re.search(r"[\u3040-\u30ff\u3400-\u9fff]", w) else [w]
    return out

def speech_check(path, lines, lang=None, hint=None, model="small"):
    """Transcribe the video and find each expected line. Returns [(line, score, start, end)], score 0-1."""
    import difflib
    from captions import transcribe
    words, _ = transcribe(path, model=model, lang=lang, hint=hint)
    heard = []                                            # (token, start, end)
    for w, a, b in words:
        for t in _tokens(w):
            heard.append((t, a, b))
    toks = [h[0] for h in heard]; res = []
    for line in lines:
        want = _tokens(line); best = (0.0, None, None)
        if not want or not toks:
            res.append((line, 0.0, None, None)); continue
        for n in range(max(1, int(len(want) * 0.6)), int(len(want) * 1.4) + 2):
            for i in range(0, max(1, len(toks) - n + 1)):
                r = difflib.SequenceMatcher(None, want, toks[i:i + n]).ratio()
                if r > best[0]:
                    best = (r, heard[i][1], heard[min(i + n, len(heard)) - 1][2])
        res.append((line,) + best)
    return res, words

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--expect"); p.add_argument("--sheet"); p.add_argument("--at", type=float, action="append", default=[]); p.add_argument("--silent-ok", action="store_true", help="a clip with no audio track is fine (e.g. a title used as a shot)")
    p.add_argument("--max-mb", type=float, help="fail if the file is larger than this many MB")
    p.add_argument("--grid", help="write a review sheet: one labelled frame per --every seconds")
    p.add_argument("--every", type=float, default=1.0)
    p.add_argument("--speech", help="voiceover script, one line per row, to check against what is actually heard")
    p.add_argument("--project", help="project file: check the `text` of each voice line, and its timing")
    p.add_argument("--lang"); p.add_argument("--hint", help="names to spell right, e.g. \"Kopi Pagi, WhatsApp\"")
    p.add_argument("--gate", action="store_true", help="fixed quality gate: pass only with no FAIL and no WARN; logged in gate.log")
    a = p.parse_args()
    ok = True
    issues = []
    def warn(msg):
        print("  WARN " + msg); issues.append(msg)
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
            warn(f"near-silent seconds: {quiet}")
        lu = lufs(a.video)
        if lu:
            print(f"  loudness: {lu[0]:.1f} LUFS integrated, peak {lu[1]:.1f} dBTP  (social apps play at about -14)")
            if lu[0] > -10 or lu[1] > -0.5:
                warn("louder than the apps play back: it will be turned down and may distort")
            elif lu[0] < -20:
                warn("much quieter than other videos in the feed")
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
        print(f"  WARN picture frozen {d:.1f}s from {s:.1f}s (not counted by --gate: still slides and end cards are often meant to hold)")
    for s, d in stalls(a.video):
        warn(f"short stall: the picture repeats for {d:.2f}s at {int(s // 60)}:{s % 60:05.2f}; viewers see it as lag")
    if a.sheet:
        n = 12; step = max(i["duration"] / n, 0.1)
        run(["-i", a.video, "-vf", f"fps=1/{step:.3f},scale=-2:320,tile={n}x1", "-frames:v", "1", a.sheet])
        print("  contact sheet:", a.sheet)
    expected = []
    if a.speech:
        with open(a.speech, encoding="utf-8") as fh:
            expected = [(ln.strip(), None) for ln in fh if ln.strip()]
    if a.project:
        from build import load
        expected += [(v["text"], float(v["at"])) for v in load(a.project).get("voice", []) if v.get("text")]
    if expected:
        found, words = speech_check(a.video, [e[0] for e in expected], a.lang, a.hint)
        print(f"  speech: {len(words)} words heard")
        for (line, at), (_, score, t0, t1) in zip(expected, found):
            short = line if len(line) <= 48 else line[:45] + "..."
            if score >= 0.75:
                msg = f"  heard   {t0:6.2f}s  \"{short}\""
                if at is not None and abs(t0 - at) > 0.5:
                    msg += f"   WARN expected at {at:.2f}s"; issues.append(f"\"{short}\" heard at {t0:.2f}s, expected {at:.2f}s")
                print(msg)
            elif score >= 0.45:
                warn(f"unclear at {t0:.2f}s ({score:.0%} match): \"{short}\" may be cut, covered by music or misread")
            else:
                print(f"  FAIL missing: \"{short}\""); ok = False
        if words and i["duration"] - words[-1][2] < 0.15:
            warn("speech runs right up to the last frame: the last word may be cut off")
    if a.grid:
        n = grid(a.video, a.grid, a.every)
        print(f"  review sheet: {a.grid} ({n} frames, one every {a.every:g}s)")
    print("  result:", "OK" if ok else "FAILED")
    if a.gate:
        n = len(issues) + (0 if ok else 100)       # a FAIL always ranks below any number of warnings
        passed = ok and not issues
        print(f"  gate: {'PASS' if passed else 'FAIL'} ({'no' if passed else len(issues)} issue{'' if len(issues) == 1 else 's'}{'' if ok else ' + a FAIL'})")
        best = gate_log(a.video, n)
        if best and best[1] < n:
            print(f"  gate: WORSE than {best[0]} ({best[1]} issues). Go back to that version instead of editing this one further.")
        sys.exit(0 if passed else 1)
    sys.exit(0 if ok else 1)

def gate_log(video, n):
    """Append this result to gate.log beside the video; return (name, issues) of the best earlier entry, if any."""
    import time
    log = os.path.join(os.path.dirname(os.path.abspath(video)), "gate.log")
    best = None
    if os.path.exists(log):
        for line in open(log, encoding="utf-8"):
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3 and parts[1].isdigit() and parts[0] != os.path.basename(video):
                if best is None or int(parts[1]) < best[1]:
                    best = (parts[0], int(parts[1]))
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(f"{os.path.basename(video)}\t{n}\t{time.strftime('%Y-%m-%d %H:%M')}\n")
    return best

if __name__ == "__main__":
    main()
