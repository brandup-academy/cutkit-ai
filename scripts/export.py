#!/usr/bin/env python3
"""Make a smaller copy of a finished video for the web, chat apps and upload forms. The original is never changed.

  python3 scripts/export.py out.mp4 --web                 out_web.mp4: 720 px on the short side, good quality, starts fast
  python3 scripts/export.py out.mp4 --max-mb 16           out_16mb.mp4: fits under 16 MB (WhatsApp shares, many forms)
  python3 scripts/export.py out.mp4 --max-mb 8 --short 540 --out small.mp4

--web       720 px on the short side (1080x1920 becomes 720x1280), quality set by CRF 24, sound 128 kb/s.
--max-mb N  aim the bitrate at the length of the video so the file is under N MB, then measure it and try again with a lower
            bitrate if it is still over. Very short limits for long videos look soft: then use --short 540 as well.
--short PX  the short side in pixels (default 720 with --web; with --max-mb, the original size unless given).
Both use H.264 + AAC with the index at the start of the file (`faststart`), so a browser can start playing before it
has downloaded the whole file. Check the copy with check.py and look at it: compression shows first on text and fine detail.
"""
import argparse, os, sys
from common import info, run

def _scale(vi, short):
    if not short or min(vi["width"], vi["height"]) <= short:
        return []
    if vi["width"] <= vi["height"]:
        return ["-vf", f"scale={short}:-2:flags=lanczos"]
    return ["-vf", f"scale=-2:{short}:flags=lanczos"]

def export(video, out=None, web=False, max_mb=None, short=None, audio_kbps=128):
    vi = info(video)
    if vi["duration"] <= 0:
        sys.exit("could not read the video's length")
    if web and short is None:
        short = 720
    stem = os.path.splitext(video)[0]
    out = out or (f"{stem}_{max_mb:g}mb.mp4" if max_mb else f"{stem}_web.mp4")
    if os.path.abspath(out) == os.path.abspath(video):
        sys.exit("--out must be a new file: the original is never overwritten")
    common = _scale(vi, short) + ["-c:v", "libx264", "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    common += ["-c:a", "aac", "-b:a", f"{audio_kbps}k"] if vi["has_audio"] else ["-an"]
    if not max_mb:
        run(["-i", video] + common + ["-crf", "24", out])
        return out, None
    target = max_mb * 8e6 * 0.94                       # bits; a little room for the container
    kbps = (target / vi["duration"] - (audio_kbps * 1000 if vi["has_audio"] else 0)) / 1000
    for attempt in range(4):
        if kbps < 150:
            sys.exit(f"{max_mb:g} MB is too small for {vi['duration']:.0f}s of video: shorten it or allow more MB")
        run(["-i", video] + common + ["-b:v", f"{kbps:.0f}k", "-maxrate", f"{kbps * 1.5:.0f}k", "-bufsize", f"{kbps * 2:.0f}k", out])
        mb = os.path.getsize(out) / 1e6
        if mb <= max_mb:
            return out, kbps
        kbps *= max_mb / mb * 0.95
    sys.exit(f"could not get under {max_mb:g} MB (last try {mb:.1f} MB): use --short 540 or allow more MB")

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--out")
    p.add_argument("--web", action="store_true", help="720p copy for websites")
    p.add_argument("--max-mb", type=float, help="stay under this many MB")
    p.add_argument("--short", type=int, help="short side in pixels")
    a = p.parse_args()
    if not a.web and not a.max_mb:
        sys.exit("choose --web, --max-mb N, or both")
    out, kbps = export(a.video, a.out, a.web, a.max_mb, a.short)
    before, after = os.path.getsize(a.video) / 1e6, os.path.getsize(out) / 1e6
    vi = info(out)
    print(f"wrote {out}  {vi['width']}x{vi['height']}  {after:.1f} MB (was {before:.1f} MB)" + (f"  video {kbps:.0f} kb/s" if kbps else ""))
    print("Look at it before sending: compression shows first on text and fine detail.")

if __name__ == "__main__":
    main()
