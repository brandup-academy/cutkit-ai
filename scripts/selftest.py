#!/usr/bin/env python3
"""End-to-end self test: make demo media, build the demo project, verify the result.  python3 scripts/selftest.py"""
import os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.dirname(here)
from common import info, ffmpeg, run
import re
from check import loudness
subprocess.run([sys.executable, os.path.join(root, "examples", "make_demo_assets.py")], check=True)
subprocess.run([sys.executable, os.path.join(here, "build.py"), os.path.join(root, "examples", "demo_project.json")], check=True)
out = os.path.join(root, "examples", "out", "demo_9x16.mp4")
i = info(out); v = loudness(out, 0.25)
checks = [("size is 1080x1920", (i["width"], i["height"]) == (1080, 1920)),
          ("length is 8.0s", abs(i["duration"] - 8.0) < 0.15),
          ("has audio", i["has_audio"]),
          ("boom at 3.0s is louder than the music before it", max(v[12:15]) > v[10] + 3),
          ("chime at 5.5s is louder than the music before it", max(v[22:25]) > v[20] + 3)]
subprocess.run([sys.executable, os.path.join(root, "examples", "ad_example", "make_placeholder_assets.py")], check=True, stdout=subprocess.DEVNULL)
subprocess.run([sys.executable, os.path.join(here, "build.py"), os.path.join(root, "examples", "text_project.json")], check=True, stdout=subprocess.DEVNULL)
ad = subprocess.run([sys.executable, os.path.join(here, "ad.py"), "build", os.path.join(root, "examples", "ad_example")], capture_output=True, text=True)
ai = info(os.path.join(root, "examples", "ad_example", "out", "kopi_pagi_cold_brew_animatic.mp4")) if ad.returncode == 0 else {"duration": 0}
ti = info(os.path.join(root, "examples", "out", "text_9x16.mp4"))
checks += [("animated-text example builds (12.0s)", abs(ti["duration"] - 12.0) < 0.15),
           ("one-sentence ad example builds an animatic (14.2s)", abs(ai["duration"] - 14.2) < 0.15)]
import shutil, importlib.util, json, tempfile
from check import lufs, stalls

def band_rms(path, t0, t1, lowpass=300):
    """Mean RMS (dB) of the low band between t0 and t1: the music under a 1 kHz test voice."""
    r = subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-ss", str(t0), "-t", str(t1 - t0), "-i", path, "-vn", "-af",
                        f"lowpass=f={lowpass},lowpass=f={lowpass},astats=metadata=1:reset=0,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
                        "-f", "null", "-"], capture_output=True, text=True)
    vals = [float(x) for x in re.findall(r"RMS_level=(-?[\d.]+)", r.stdout)]
    return vals[-1] if vals else -99.0

demo = os.path.join(root, "examples", "demo_assets")
td = tempfile.mkdtemp()
lu = lufs(out)
checks += [("loudness: the demo is set to -14 LUFS", bool(lu) and abs(lu[0] + 14) < 1.5)]
# voiceover: music must dip while the voice speaks
vp = os.path.join(td, "voice.json")
json.dump({"out": os.path.join(td, "voice.mp4"), "size": [640, 360], "fps": 30, "fade": 0,
           "shots": [{"src": os.path.join(demo, "clip_a.mp4"), "dur": 6.0, "zoom": 0}],
           "music": {"file": os.path.join(demo, "music.wav"), "start": 2},
           "voice": [{"file": "voice.wav", "at": 3.0}], "voice_dir": demo}, open(vp, "w"))
vr = subprocess.run([sys.executable, os.path.join(here, "build.py"), vp], capture_output=True, text=True)
before, during = (band_rms(os.path.join(td, "voice.mp4"), 1.2, 2.6), band_rms(os.path.join(td, "voice.mp4"), 3.4, 4.6)) if vr.returncode == 0 else (0, 0)
checks += [(f"voiceover: music dips under the voice ({before - during:.0f} dB)", vr.returncode == 0 and before - during >= 4)]
# warnings: a project with deliberate mistakes must be flagged
wp = os.path.join(td, "warn.json")
json.dump({"out": os.path.join(td, "warn.mp4"), "size": [640, 360], "fps": 30, "fade": 0, "sfx_dir": os.path.join(demo, "sfx"),
           "shots": [{"src": os.path.join(demo, "clip_a.mp4"), "start": 0, "dur": 2, "fx": ["shake"]},
                     {"src": os.path.join(demo, "clip_a.mp4"), "start": 1, "dur": 2, "fx": ["shake"]}],
           "cards": [{"lines": ["SAME TEXT"], "from": 0.2, "to": 1.6}, {"lines": ["SAME TEXT"], "from": 1.0, "to": 2.4}],
           "cues": [{"file": "boom.wav", "at": 1.0}, {"file": "chime.wav", "at": 1.5}, {"file": "boom.wav", "at": 3.5}]}, open(wp, "w"))
wr = subprocess.run([sys.executable, os.path.join(here, "build.py"), wp], capture_output=True, text=True)
for name, needle in (("footage used twice", "reuse the same part"), ("repeated text", "show the same text"),
                     ("overlapping cards", "overlap on screen"), ("too much shake", "'shake' is used on 2 shots"),
                     ("overlapping sound effects", "overlap by"), ("sound cut off at the end", "past the end of the video")):
    checks += [(f"warnings: {name} is flagged", wr.returncode == 0 and needle in wr.stdout)]
# stall detector: a planted 0.3 s freeze is found
sp = os.path.join(td, "stall.mp4")
run(["-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=3", "-vf", "loop=loop=9:size=1:start=45,setpts=N/30/TB", "-c:v", "libx264", "-pix_fmt", "yuv420p", sp])
st = stalls(sp)
checks += [("stalls: a 0.3s stutter is detected", len(st) == 1 and abs(st[0][0] - 1.5) < 0.1 and 0.25 < st[0][1] < 0.4),
           ("stalls: none in the demo", not stalls(out))]
shutil.rmtree(td, ignore_errors=True)
if importlib.util.find_spec("faster_whisper") and shutil.which("say"):      # optional: captions (macOS voice for the test audio)
    td = tempfile.mkdtemp()
    subprocess.run(["say", "-v", "Samantha", "-o", os.path.join(td, "v.aiff"), "Kopi Pagi is ready in ten seconds. WhatsApp us to order."], check=True)
    r = subprocess.run([sys.executable, os.path.join(here, "captions.py"), os.path.join(td, "v.aiff"), "--out", os.path.join(td, "c.json"),
                        "--lang", "en", "--hint", "Kopi Pagi, WhatsApp"], capture_output=True, text=True)
    caps = json.load(open(os.path.join(td, "c.json"))) if r.returncode == 0 else []
    text = " ".join(" ".join(c["lines"]) for c in caps)
    checks += [("captions: speech recognised with word timings", bool(caps) and all(len("".join(c["lines"]).replace(" ", "")) == len(c["char_times"]) for c in caps)),
               ("captions: names spelled from --hint (Kopi Pagi, WhatsApp)", "Kopi Pagi" in text and "WhatsApp" in text)]
    shutil.rmtree(td, ignore_errors=True)
else:
    print("SKIP  captions (needs `pip install faster-whisper`; the test voice needs macOS `say`)")
if shutil.which("npx") and (os.environ.get("FFPROBE") or shutil.which("ffprobe")):   # optional: HyperFrames titles
    r = subprocess.run([sys.executable, os.path.join(here, "build.py"), os.path.join(root, "examples", "motion_project.json")], capture_output=True, text=True)
    mi = info(os.path.join(root, "examples", "out", "motion_9x16.mp4")) if r.returncode == 0 else {"duration": 0, "width": 0}
    checks += [("motion: brand intro/outro rendered with HyperFrames and built (8.2s)", abs(mi["duration"] - 8.2) < 0.15 and mi["width"] == 1080)]
else:
    print("SKIP  motion titles (needs Node.js 22+ and ffprobe)")
for name, ok in checks:
    print(("PASS  " if ok else "FAIL  ") + name)
sys.exit(0 if all(ok for _, ok in checks) else 1)
