#!/usr/bin/env python3
"""End-to-end self test: make demo media, build the demo project, verify the result.  python3 scripts/selftest.py"""
import os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.dirname(here)
why = {}                    # check name -> what went wrong, printed under its FAIL line
CI = os.environ.get("GITHUB_ACTIONS") == "true"   # on GitHub, repeat failures as annotations: those can be read without signing in
if CI:
    def _crash(kind, err, tb):
        print("::error::selftest stopped: %s: ...%s" % (kind.__name__, str(err)[-400:].replace("\n", " ")), flush=True)
        sys.__excepthook__(kind, err, tb)
    sys.excepthook = _crash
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
ad = subprocess.run([sys.executable, os.path.join(here, "ad.py"), "build", os.path.join(root, "examples", "ad_example")], capture_output=True, text=True, encoding="utf-8", errors="replace")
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
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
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
           "voice": [{"file": "voice.wav", "at": 3.0}], "voice_dir": demo}, open(vp, "w", encoding="utf-8"))
vr = subprocess.run([sys.executable, os.path.join(here, "build.py"), vp], capture_output=True, text=True, encoding="utf-8", errors="replace")
before, during = (band_rms(os.path.join(td, "voice.mp4"), 1.2, 2.6), band_rms(os.path.join(td, "voice.mp4"), 3.4, 4.6)) if vr.returncode == 0 else (0, 0)
checks += [(f"voiceover: music dips under the voice ({before - during:.0f} dB)", vr.returncode == 0 and before - during >= 4)]
# warnings: a project with deliberate mistakes must be flagged
wp = os.path.join(td, "warn.json")
json.dump({"out": os.path.join(td, "warn.mp4"), "size": [640, 360], "fps": 30, "fade": 0, "sfx_dir": os.path.join(demo, "sfx"),
           "shots": [{"src": os.path.join(demo, "clip_a.mp4"), "start": 0, "dur": 2, "fx": ["shake"]},
                     {"src": os.path.join(demo, "clip_a.mp4"), "start": 1, "dur": 2, "fx": ["shake"]}],
           "cards": [{"lines": ["SAME TEXT"], "from": 0.2, "to": 1.6}, {"lines": ["SAME TEXT"], "from": 1.0, "to": 2.4}],
           "cues": [{"file": "boom.wav", "at": 1.0}, {"file": "chime.wav", "at": 1.5}, {"file": "boom.wav", "at": 3.5}]}, open(wp, "w", encoding="utf-8"))
wr = subprocess.run([sys.executable, os.path.join(here, "build.py"), wp], capture_output=True, text=True, encoding="utf-8", errors="replace")
for name, needle in (("footage used twice", "reuse the same part"), ("repeated text", "show the same text"),
                     ("overlapping cards", "overlap on screen"), ("too much shake", "'shake' is used on 2 shots"),
                     ("overlapping sound effects", "overlap by"), ("sound cut off at the end", "past the end of the video")):
    checks += [(f"warnings: {name} is flagged", wr.returncode == 0 and needle in wr.stdout)]
# stall detector: a planted 0.3 s freeze is found
sp = os.path.join(td, "stall.mp4")
run(["-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=3", "-vf", "loop=loop=9:size=1:start=45,setpts=N/30/TB", "-c:v", "libx264", "-pix_fmt", "yuv420p", sp])
st = stalls(sp)
st_demo = stalls(out)
checks += [("stalls: a 0.3s stutter is detected", len(st) == 1 and abs(st[0][0] - 1.5) < 0.1 and 0.25 < st[0][1] < 0.4),
           ("stalls: none in the demo", not st_demo)]
why["stalls: none in the demo"] = f"stalls found (start, length): {st_demo}"

def py(script, *args, env=None):
    return subprocess.run([sys.executable, os.path.join(here, script)] + [str(x) for x in args], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)

def speech_model_ready():   # the test never downloads the 0.5 GB speech model by itself
    try:
        from faster_whisper.utils import download_model
        download_model("small", local_files_only=True); return True
    except Exception:
        return False
# Tools that use speech recognition when it is installed (jumpcut, reelcheck) run offline unless the model is already here:
# on a fresh computer the first use downloads it, and an unsigned download from CI can time out or be rate-limited.
NO_DL = None if speech_model_ready() else dict(os.environ, HF_HUB_OFFLINE="1")
def tail(*rs):
    return " | ".join(x.strip()[-300:] for r in rs if r is not None for x in (r.stdout, r.stderr) if x and x.strip())

# locate: "0.04" in a note means 0:04 of the finished video
lr = py("locate.py", os.path.join(root, "examples", "demo_project.json"), "0.04")
checks += [("locate: 0.04 is read as 0:04 and mapped to shot 2 and the boom cue", lr.returncode == 0 and "shot 2 of 3" in lr.stdout and "boom.wav" in lr.stdout)]
# grid: a labelled review sheet is written
gp = os.path.join(td, "grid.jpg"); gr = py("check.py", out, "--grid", gp)
checks += [("grid: timed frame grid written", gr.returncode == 0 and os.path.exists(gp) and os.path.getsize(gp) > 5000)]
# versions: two builds with --version keep both files and a log
vp2 = os.path.join(td, "ver.json")
json.dump({"out": os.path.join(td, "ver.mp4"), "size": [320, 180], "fps": 30, "fade": 0, "loudness": None,
           "shots": [{"src": os.path.join(demo, "clip_a.mp4"), "dur": 1.0, "zoom": 0}]}, open(vp2, "w", encoding="utf-8"))
py("build.py", vp2, "--version", "--note", "first"); py("build.py", vp2, "--version", "--note", "second")
log = open(os.path.join(td, "versions.log"), encoding="utf-8").read() if os.path.exists(os.path.join(td, "versions.log")) else ""
checks += [("versions: v01 and v02 kept, with a log", all(os.path.exists(os.path.join(td, f)) for f in ("ver_v01.mp4", "ver_v02.mp4", "ver_v02.json", "ver.mp4"))
            and "first" in log and "second" in log)]
# voiceover: a 2 s pause is shortened
vw = os.path.join(td, "take.wav")
run(["-f", "lavfi", "-i", "sine=f=300:d=0.6", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=2", "-f", "lavfi", "-i", "sine=f=300:d=0.6",
     "-filter_complex", "[0:a]aresample=44100[a];[2:a]aresample=44100[c];[a][1:a][c]concat=n=3:v=0:a=1", vw])
tr = py("vo.py", "tighten", vw, os.path.join(td, "take_t.wav"), "--max-pause", "0.5")
tl = info(os.path.join(td, "take_t.wav"))["duration"] if tr.returncode == 0 else 0
checks += [(f"voiceover: a 2s pause is tightened (3.2s -> {tl:.1f}s)", 1.5 < tl < 1.9)]
# caption styles and the Python intro/outro (no Node.js needed)
sr = py("build.py", os.path.join(root, "examples", "styles_project.json"))
si = info(os.path.join(root, "examples", "out", "styles_9x16.mp4")) if sr.returncode == 0 else {"duration": 0}
checks += [("text styles: blocks and karaoke example builds (6.0s)", abs(si["duration"] - 6.0) < 0.15)]

# Cinematic text must open out and come into focus before its fade; exercise the actual exported overlays.
from PIL import Image
import anim_text
cinema = os.path.join(td, "cinematic")
anim_text.render(cinema, ["CUTKIT [[AI]]"], 1.5, fps=10, anim="cinematic", size=(480, 200), y=30, font_size=48)
def caption_ink(frame):
    with Image.open(os.path.join(cinema, f"{frame:05d}.png")) as image:
        return image.getchannel("A")
early, settled, hold, last = [caption_ink(i) for i in (0, 9, 11, 14)]
def solid_width(alpha):
    box = alpha.point(lambda a: 255 if a >= 170 else 0).getbbox()
    return box[2] - box[0] if box else 0
checks += [("cinematic: letters open out, resolve, hold and fade",
            0 < solid_width(early) < solid_width(settled)
            and settled.histogram()[255] > early.histogram()[255]
            and settled.tobytes() == hold.tobytes()
            and 0 < last.getextrema()[1] < settled.getextrema()[1])]

mr = py("build.py", os.path.join(root, "examples", "motion_project.json"))
mi = info(os.path.join(root, "examples", "out", "motion_9x16.mp4")) if mr.returncode == 0 else {"duration": 0, "width": 0}
checks += [("motion: brand intro/outro drawn in Python and built (8.2s)", abs(mi["duration"] - 8.2) < 0.15 and mi["width"] == 1080)]
# beats: a 120 BPM click track
ck = os.path.join(td, "click.wav")
run(["-f", "lavfi", "-i", "aevalsrc='if(lt(mod(t,0.5),0.02),sin(2*PI*1500*t),0)':s=22050:d=8", ck])
from beats import beats as find_beats
bpm, bt = find_beats(ck)
checks += [(f"beats: a 120 BPM click track reads as {bpm:.0f} BPM, on the clicks", abs(bpm - 120) < 3 and bool(bt) and
            max(abs(b - round(b * 2) / 2) for b in bt) < 0.03)]
# screen recordings: a 3 s still stretch is cut down, and a short highlight box is flagged
rec = os.path.join(td, "rec.mp4")
run(["-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=2", "-vf", "loop=loop=90:size=1:start=59,setpts=N/30/TB", "-c:v", "libx264", "-pix_fmt", "yuv420p", rec])
ir = py("trim_idle.py", rec, "--out", os.path.join(td, "rec_t.mp4"))
rt = info(os.path.join(td, "rec_t.mp4"))["duration"] if ir.returncode == 0 and os.path.exists(os.path.join(td, "rec_t.mp4")) else 0
checks += [(f"screen recording: idle stretch trimmed ({info(rec)['duration']:.1f}s -> {rt:.1f}s)", 1.9 < rt < 3.0)]
bx = os.path.join(td, "box.json")
json.dump({"out": os.path.join(td, "box.mp4"), "size": [640, 360], "fps": 30, "fade": 0, "loudness": None,
           "shots": [{"src": os.path.join(demo, "clip_a.mp4"), "dur": 3.0, "zoom": 0}],
           "cards": [{"box": [200, 120, 240, 90], "label": "Click here", "from": 0.5, "to": 2.5},
                     {"box": [40, 40, 100, 60], "from": 2.0, "to": 2.6}]}, open(bx, "w", encoding="utf-8"))
br = py("build.py", bx)
checks += [("screen recording: highlight boxes build, and a 0.6s box is flagged", br.returncode == 0 and os.path.exists(os.path.join(td, "box.mp4"))
            and "hold it at least 1s" in br.stdout)]
# cover: a sharp frame with no caption card on it, the title drawn on top, at the video's size
cv = os.path.join(td, "cover.jpg")
cr = py("cover.py", out, "--project", os.path.join(root, "examples", "demo_project.json"), "--title", "ONE LINE|[[ONE AD]]", "--out", cv)
cw = Image.open(cv).size if cr.returncode == 0 and os.path.exists(cv) else (0, 0)
checks += [("cover: thumbnail written at the video's size, off the caption cards", cw == (info(out)["width"], info(out)["height"]) and "frame at" in cr.stdout)]
# quality gate: the demo passes, a worse later version is told to go back
gd = os.path.join(td, "gate"); os.makedirs(gd)
shutil.copy(out, os.path.join(gd, "g_v01.mp4")); shutil.copy(sp, os.path.join(gd, "g_v02.mp4"))
g1 = py("check.py", os.path.join(gd, "g_v01.mp4"), "--gate"); g2 = py("check.py", os.path.join(gd, "g_v02.mp4"), "--gate")
checks += [("gate: the demo passes; a version with a stall fails and points back to v01",
            g1.returncode == 0 and "gate: PASS" in g1.stdout and g2.returncode == 1 and "WORSE than g_v01.mp4" in g2.stdout)]
why[checks[-1][0]] = "v01: " + tail(g1) + " || v02: " + tail(g2)
# post: limits and video checks for the caption
pj = os.path.join(td, "post.json")
py("post.py", "new", out, "--platforms", "instagram,youtube", "--project", os.path.join(root, "examples", "demo_project.json"), "--cover", cv, "--out", pj)
pd = json.load(open(pj, encoding="utf-8")) if os.path.exists(pj) else {"posts": {"instagram": {}, "youtube": {}}}
pd["posts"]["instagram"].update(hook="One sentence in, one ad out.", body="Edited with CutKit.", cta="Comment PLAY.", hashtags=["aivideo", "ads"], keywords=["ad"])
pd["posts"]["youtube"].update(title="One sentence, one ad", hook="One sentence in, one ad out.", cta="Subscribe.", hashtags=["shorts"], keywords=["ad"])
json.dump(pd, open(pj, "w", encoding="utf-8")); p1 = py("post.py", "check", pj)
pd["posts"]["instagram"]["hashtags"] = [f"tag{k}" for k in range(8)]
json.dump(pd, open(pj, "w", encoding="utf-8")); p2 = py("post.py", "check", pj)
checks += [("post: a complete caption passes; 8 Instagram hashtags fail the limit", p1.returncode == 0 and p2.returncode == 1 and "over the limit of 5" in p2.stdout)]
# stalls: a hold that ends on a cut is not lag
hc = os.path.join(td, "hold_cut.mp4")
run(["-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=1.5", "-f", "lavfi", "-i", "mandelbrot=s=320x240:r=30", "-filter_complex",
     "[0:v]tpad=stop_mode=clone:stop_duration=0.4[a];[1:v]trim=duration=1.5,setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1,format=yuv420p",
     "-c:v", "libx264", hc])
checks += [("stalls: a hold before a cut is not counted", not stalls(hc))]
# line gap: a larger line_gap moves the second line down
from make_card import layout
l1 = [it["y"] for it in layout(["ONE", "TWO"], (1080, 1920), y=500) if it["line"] == 1]
l2 = [it["y"] for it in layout(["ONE", "TWO"], (1080, 1920), y=500, line_gap=0.9) if it["line"] == 1]
checks += [("line gap: line_gap 0.9 puts the second line lower than the default", bool(l1 and l2) and l2[0] > l1[0] + 20)]
# speech check: numbers match however they are written
from check import _tokens
checks += [("speech: \"$25\" matches \"twenty-five dollars\"", _tokens("Only $25 today") == _tokens("only twenty-five dollars today"))]
# export: a web copy and a copy under a size limit
ew = py("export.py", out, "--web", "--out", os.path.join(td, "web.mp4"))
em = py("export.py", out, "--max-mb", "1", "--out", os.path.join(td, "small.mp4"))
wi = info(os.path.join(td, "web.mp4")) if ew.returncode == 0 else {"width": 0}
checks += [("export: --web is 720 wide; --max-mb 1 is under 1 MB", wi["width"] == 720 and em.returncode == 0
            and os.path.getsize(os.path.join(td, "small.mp4")) <= 1e6)]
# cover on the first frame: one frame longer, and the first frame is no longer black
shutil.copy(out, os.path.join(td, "cv.mp4"))
ci = py("cover.py", os.path.join(td, "cv.mp4"), "--title", "COLD BREW", "--at", "5", "--out", os.path.join(td, "cv.jpg"), "--into", os.path.join(td, "cv.mp4"))
cvp = os.path.join(td, "cv_cover.mp4"); fp = os.path.join(td, "first.png")
ok_cv = ci.returncode == 0 and os.path.exists(cvp)
if ok_cv:
    run(["-i", cvp, "-frames:v", "1", "-vf", "scale=90:-2", fp])
    from PIL import Image, ImageStat
    ok_cv = abs(info(cvp)["duration"] - i["duration"] - 1 / 30) < 0.03 and ImageStat.Stat(Image.open(fp).convert("L")).mean[0] > 20
checks += [("cover: --into puts the cover on the first frame (one frame longer)", ok_cv)]
# delivery spec: the demo meets the ig spec; with a voice line, sound and picture still end together
from spec import check_spec, _stream_len
sres = check_spec(out, "ig", os.path.join(root, "examples", "demo_project.json"))
checks += [("spec: the demo meets the ig delivery spec (size, fps, codecs, loudness, peak, length, safe zone)",
            not [m for l, m in sres if l in ("FAIL", "WARN")])]
vv = os.path.join(td, "voice.mp4")
if os.path.exists(vv):
    lv_, la_ = _stream_len(vv, "v"), _stream_len(vv, "a")
    checks += [(f"mix: with a voice line the sound runs the full length ({la_:.2f}s of {lv_:.2f}s)", bool(lv_ and la_) and abs(lv_ - la_) <= 0.07)]
# jump cuts: two spoken parts with a long silence between them become one cut, on whole frames
tk = os.path.join(td, "talk.mp4")
run(["-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=4", "-f", "lavfi",
     "-i", "sine=f=300:d=4,volume='if(between(t,1.2,2.8),0,1)':eval=frame", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", tk])
j1 = py("jumpcut.py", tk, "--keep-ng", env=NO_DL); j2 = py("jumpcut.py", tk, "--render", env=NO_DL)
jp = json.load(open(os.path.join(td, "talk_cutplan.json"), encoding="utf-8")) if j1.returncode == 0 else {"keep": []}
jd = info(os.path.join(td, "talk_cut.mp4"))["duration"] if j2.returncode == 0 else 0
on_frames = all(abs(x * 30 - round(x * 30)) < 1e-3 for k in jp["keep"] for x in k)
checks += [(f"jumpcut: the silence is cut (4.0s -> {jd:.1f}s), two parts, cuts on whole frames",
            len(jp["keep"]) == 2 and on_frames and 2.3 < jd < 3.2)]
why[checks[-1][0]] = f"keep {jp['keep']}: " + tail(j1, j2)
# teardown and health check write their reports
tdn = py("teardown.py", out, "--out", os.path.join(td, "tear"), "--no-speech")
st_md = open(os.path.join(td, "tear", "style.md"), encoding="utf-8").read() if tdn.returncode == 0 else ""
_hc = re.search(r"Hard cuts: \d+ \(([^)]*)\)", st_md)
checks += [("teardown: frames and style.md find the demo's cuts at 3.0 and 5.5 s", bool(_hc) and {"3.0", "5.5"} <= set(x.strip() for x in _hc[1].split(",")) and os.path.exists(os.path.join(td, "tear", "frames_first3s.jpg")))]
tde = py("teardown.py", out, "--out", os.path.join(td, "tear2"), "--no-speech", "--likes", "100", "--shares", "250", "--hook-at", "6")
st2 = open(os.path.join(td, "tear2", "style.md"), encoding="utf-8").read() if tde.returncode == 0 else ""
checks += [("teardown: shares/likes 2.50 read as spread by forwarding, a hook at 6 s of 8 flagged as late",
            "2.50" in st2 and "forwarding" in st2 and "do not copy this timing" in st2)]
# script length before a voiceover is made: 52 Chinese characters at 5.2 a second is 10 s
with open(os.path.join(td, "script.txt"), "w", encoding="utf-8") as fh:
    fh.write("一" * 26 + "\n" + "二" * 26 + "\n")
ve = py("vo.py", "estimate", os.path.join(td, "script.txt"), "--target", "20")
checks += [("vo estimate: 52 Chinese characters read as 10.0 s, too short for 20 s", ve.returncode == 0 and "10.0" in ve.stdout and "TOO SHORT" in ve.stdout)]
# captions: lines Whisper invents over silence at the end are dropped, the same words really spoken are kept
from captions import is_invented
checks += [("captions: an unsure '字幕志愿者' at the end is dropped, a clearly spoken '谢谢观看' and normal speech are kept",
            is_invented("字幕志愿者 李宗盛", 0.6, -1.2, [0.3, 0.4], 9.5, 10)
            and not is_invented("谢谢观看", 0.02, -0.2, [0.95, 0.9], 9.2, 10, last=True)
            and not is_invented("今天教你做冷萃", 0.05, -0.3, [0.9, 0.92], 9.0, 10, last=True))]
# review after posting: rates, the gap between best and worst, three changes read back for the next video
sp = os.path.join(td, "stats.csv")
with open(sp, "w", encoding="utf-8") as fh:
    fh.write("video,posted,views,likes,shares,saves,follows,completion,swipe\na,2026-11-01,12000,600,90,300,30,31,24\nb,2026-11-05,800,40,60,10,2,18,41\n")
rv = py("review.py", "report", sp)
rv_md = open(os.path.join(td, "review.md"), encoding="utf-8").read() if rv.returncode == 0 else ""
rn1 = py("review.py", "next", td)
with open(os.path.join(td, "review.md"), "w", encoding="utf-8") as fh:
    fh.write(rv_md.replace("1. [stage] \n", "1. [hook] show the result in the first second\n"))
rn2 = py("review.py", "next", td)
checks += [("review: rates and a 15x gap between best and worst, 3 changes required before the next video",
            "15x apart" in rv_md and "7.5%" in rv_md and "Next video" in rv_md and rn1.returncode != 0
            and rn2.returncode == 0 and "[hook]" in rn2.stdout)]
rc = py("reelcheck.py", out, "--project", os.path.join(root, "examples", "demo_project.json"), "--out", os.path.join(td, "rc.md"), env=NO_DL)
checks += [("reelcheck: scores hook, text and pacing and leaves room for 3 hooks",
            rc.returncode == 0 and "pacing" in rc.stdout and os.path.exists(os.path.join(td, "rc.md"))
            and "Three new hooks" in open(os.path.join(td, "rc.md"), encoding="utf-8").read())]
why[checks[-1][0]] = tail(rc)
ce = py("cover.py", out, "--look", "editorial", "--kicker", "NEW", "--title", "COLD BREW", "--sub", "Every morning", "--at", "5", "--out", os.path.join(td, "ed.jpg"))
checks += [("cover: editorial look written inside the grid crop", ce.returncode == 0 and os.path.exists(os.path.join(td, "ed.jpg")) and "WARN" not in ce.stdout)]
# music and sound design: library scan, licence filter, sound-effect plan, no-music version
ml = os.path.join(td, "musiclib"); os.makedirs(os.path.join(ml, "sfx"), exist_ok=True)
for nm in ("upbeat_bed", "trend_sound"):
    run(["-f", "lavfi", "-i", "sine=f=180:d=20", "-af", "volume='if(lt(mod(t,0.5),0.06),1,0.02)':eval=frame", os.path.join(ml, nm + ".wav")])
run(["-f", "lavfi", "-i", "sine=f=700:d=0.2", os.path.join(ml, "sfx", "whoosh.wav")])
ms = py("music.py", "scan", ml, "--license", "commercial")
lib = json.load(open(os.path.join(ml, "music_library.json"), encoding="utf-8")) if ms.returncode == 0 else {"tracks": []}
checks += [("music: library scan measures tempo (120 bpm test track)", len(lib["tracks"]) == 2 and all(112 <= t["bpm"] <= 128 for t in lib["tracks"]))]
for t in lib["tracks"]:
    t["license"] = "social" if t["file"].startswith("trend") else "commercial"
json.dump(lib, open(os.path.join(ml, "music_library.json"), "w", encoding="utf-8"))
mg = py("music.py", "suggest", out, "--library", ml, "--mood", "upbeat", "--use", "ad")
checks += [("music: suggests the licensed track and never the social-only one",
            mg.returncode == 0 and '"music"' in mg.stdout and "upbeat_bed.wav" in mg.stdout.split("add to the project")[-1] and "skip  trend_sound.wav" in mg.stdout)]
from build import load as _load_pj
mp = _load_pj(os.path.join(root, "examples", "demo_project.json")); mp["sfx_dir"] = os.path.join(ml, "sfx"); mp.pop("cues", None)
json.dump(mp, open(os.path.join(ml, "p.json"), "w", encoding="utf-8"))
mx = py("music.py", "sfx", os.path.join(ml, "p.json"), "--write"); mn = py("music.py", "strip", os.path.join(ml, "p.json"))
mxj = json.load(open(os.path.join(ml, "p_sfx.json"), encoding="utf-8")) if os.path.exists(os.path.join(ml, "p_sfx.json")) else {}
mnj = json.load(open(os.path.join(ml, "p_nomusic.json"), encoding="utf-8")) if os.path.exists(os.path.join(ml, "p_nomusic.json")) else {"music": 1}
checks += [("music: a whoosh is planned on each cut and the original project is kept", len([c for c in mxj.get("cues", []) if c["file"] == "whoosh.wav"]) == 2),
           ("music: the no-music version drops only the music", "music" not in mnj and mnj.get("out", "").endswith("_nomusic.mp4"))]
shutil.rmtree(td, ignore_errors=True)
# reel agent: the example spec builds a HyperFrames project (no render: that needs Node and Chrome), silent and timed by text
rs = os.path.join(root, "examples", "reel_example", "reel.json")
rp = os.path.join(root, "examples", "out", "reel_example_project")
shutil.rmtree(rp, ignore_errors=True)
rb = subprocess.run([sys.executable, os.path.join(here, "reel.py"), "build", rs], capture_output=True, text=True, encoding="utf-8", errors="replace")
rpage = open(os.path.join(rp, "index.html"), encoding="utf-8").read() if rb.returncode == 0 else ""
rtime = json.load(open(os.path.join(rp, "timing.json"), encoding="utf-8")) if rb.returncode == 0 else {"total": 0, "lines": []}
starts = [x["start"] for x in rtime["lines"]]
from reel import chunk
checks += [("reel agent: example spec builds a HyperFrames project with hook, 3 mistakes, solution and end card",
            rb.returncode == 0 and all(f'id="{i}"' in rpage for i in ("s1", "s2", "s3", "s4", "sso", "sce")) and "{{" not in rpage),
           ("reel agent: 9 lines in order, 15-35 s, before-side stills (no timed video inside a timed scene)",
            len(starts) == 9 and starts == sorted(starts) and 15 <= rtime["total"] <= 35 and 'id="m1bm" class="scr" src="assets/media/m1bad.jpg"' in rpage),
           ("reel agent: subtitles split at punctuation and never inside a Latin word",
            chunk("CutKit 可以帮你自动检查这三点，免费开源。", True) == ["CutKit 可以帮你自动检查这三点", "免费开源"]
            and all(" " not in c or c.split(" ")[0] for c in chunk("Comment CUTKIT and I will send you the install guide today.", False))
            and "CUTKI" not in " ".join(c for c in chunk("Comment CUTKIT and I will send you the install guide today.", False) if "CUTKIT" not in c))]

# reel agent, steps format: hook checklist, one scene per step with dots and stamp, recap, end card; videos sit outside the scenes
ss = os.path.join(root, "examples", "reel_steps_example", "reel.json")
sp = os.path.join(root, "examples", "out", "reel_steps_example_project")
shutil.rmtree(sp, ignore_errors=True)
sb = subprocess.run([sys.executable, os.path.join(here, "reel.py"), "build", ss], capture_output=True, text=True, encoding="utf-8", errors="replace")
spage = open(os.path.join(sp, "index.html"), encoding="utf-8").read() if sb.returncode == 0 else ""
stime = json.load(open(os.path.join(sp, "timing.json"), encoding="utf-8")) if sb.returncode == 0 else {"total": 0, "lines": []}
sbeats = [x["beat"] for x in stime["lines"]]
scene_html = "".join(re.findall(r'<div id="s\d" class="scene clip".*?\n      </div>', spage, re.S))
checks += [("reel agent (steps): builds hook checklist, 4 step scenes, progress dots, recap and end card",
            sb.returncode == 0 and all(f'id="{i}"' in spage for i in ("s1", "s2", "s5", "prog", "dot4", "st4", "srec", "sce")) and "{{" not in spage),
           ("reel agent (steps): lines hook, step1-4, recap, cta; 15-35 s; videos outside timed scenes; no media -> big number",
            sbeats == ["hook", "step1", "step2", "step3", "step4", "recap", "cta"] and 15 <= stime["total"] <= 35
            and "<video" not in scene_html and 'class="mwrap"' in spage and 'class="bignum">04<' in spage)]

# poster cover: both examples build a cover page with the title, framed media, keyword pill and logo inside the 3:4 grid
from reel import load as reel_load, build_cover
cov_ok = []
for ex, need_chips in (("reel_example", False), ("reel_steps_example", True), ("teach_example", True)):
    cs, cb, cbr = reel_load(os.path.join(root, "examples", ex, "reel.json"))
    cdir = os.path.join(td, "cover_" + ex)
    try:
        _, inside = build_cover(cs, cb, cbr, cdir)
        cp = open(os.path.join(cdir, "index.html"), encoding="utf-8").read()
        cov_ok.append(inside and 'class="t l1"' in cp and 'class="card"' in cp and 'class="pill"' in cp and 'class="logo"' in cp
                      and ('class="chip"' in cp) == need_chips and "{{" not in cp)
    except SystemExit:
        cov_ok.append(False)
# HyperFrames tools: a stand-in that is not a real ffprobe is refused (the trap that broke renders on a Mac with a wrapper script)
from common import ffprobe_ok
fake = os.path.join(td, "ffprobe_fake.py")
open(fake, "w").write("#!/bin/sh\necho not ffprobe\n"); os.chmod(fake, 0o755)
checks += [("poster cover: mistake_fix, steps and teach_points covers build title, media card, chips (steps, points), keyword pill and logo inside the 3:4 grid", all(cov_ok)),
           ("HyperFrames setup: a fake ffprobe is refused", not ffprobe_ok(fake))]

# teaching reel: 4 points + demo + end card, silent, timed by text; every text box inside the IG safe band
ts = os.path.join(root, "examples", "teach_example", "reel.json")
tp = os.path.join(root, "examples", "out", "teach_example_project")
shutil.rmtree(tp, ignore_errors=True)
tb = subprocess.run([sys.executable, os.path.join(here, "reel.py"), "build", ts], capture_output=True, text=True, encoding="utf-8", errors="replace")
tpage = open(os.path.join(tp, "index.html"), encoding="utf-8").read() if tb.returncode == 0 else ""
ttime = json.load(open(os.path.join(tp, "timing.json"), encoding="utf-8")) if tb.returncode == 0 else {"total": 0, "lines": []}
tops = [int(t) for t in re.findall(r'class="(?:title|kick|prow|act|badge)[^"]*"[^>]*?top:(\d+)px', tpage)]
checks += [("teach reel: example builds hook, 4 points, bad and good demo, end card",
            tb.returncode == 0 and all(f'id="{i}"' in tpage for i in ("s1", "s2", "s3", "s4", "s5", "pr3")) and "{{" not in tpage),
           ("teach reel: 11 lines in order, 15-35 s, text boxes start inside the safe band (y 288-1248)",
            len(ttime["lines"]) == 11 and [x["start"] for x in ttime["lines"]] == sorted(x["start"] for x in ttime["lines"])
            and 15 <= ttime["total"] <= 35 and bool(tops) and min(tops) >= 288 and max(tops) <= 1180)]
# presenter quote with a MiniMax voice not made yet: the quote must not call MiniMax (it costs money before the user says yes)
qs = os.path.join(root, "examples", "teach_example", "_quote_test.json")
qspec = json.load(open(ts, encoding="utf-8"))
qspec["voice"] = {"provider": "minimax", "voice_id": "test", "speed": 1.0}
qspec["presenter"] = {"provider": "wavespeed", "portrait": "../reel_example/logo.svg", "res": "480p"}
qspec["out"] = "../out/_quote_test.mp4"
json.dump(qspec, open(qs, "w", encoding="utf-8"), ensure_ascii=False)
qcode = ("import sys; sys.path.insert(0, sys.argv[1]); import reel, reel_teach\n"
         "def paid(*a, **k): raise SystemExit('MiniMax was called')\n"
         "reel.minimax_tts = paid\n"
         "reel_teach.cmd_presenter(sys.argv[2], go=False)\n")
qr = subprocess.run([sys.executable, "-c", qcode, here, qs], capture_output=True, text=True, encoding="utf-8", errors="replace")
os.remove(qs)
shutil.rmtree(os.path.join(root, "examples", "out", "_quote_test_project"), ignore_errors=True)
checks += [("presenter quote: a voice not made yet is estimated, MiniMax is not called and nothing is spent",
            qr.returncode == 0 and "MiniMax was called" not in qr.stdout + qr.stderr and "nothing was spent" in qr.stdout
            and "US$" in qr.stdout)]
kp = subprocess.run([sys.executable, os.path.join(here, "keys.py"), "set", "minimax"], input="not-a-key\n", capture_output=True,
                    text=True, encoding="utf-8", errors="replace")
checks += [("keys: a key cannot be piped in by a program (only typed in a real terminal)", kp.returncode != 0 and "terminal" in kp.stderr)]

have_whisper = bool(importlib.util.find_spec("faster_whisper"))
if have_whisper:            # installed by default: at least make sure it loads on this computer
    lw = subprocess.run([sys.executable, "-c", "import faster_whisper"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    checks += [("subtitles: speech recognition (faster-whisper) loads", lw.returncode == 0)]
if have_whisper and shutil.which("say") and speech_model_ready():      # optional: captions (macOS voice for the test audio)
    td = tempfile.mkdtemp()
    subprocess.run(["say", "-v", "Samantha", "-o", os.path.join(td, "v.aiff"), "Kopi Pagi is ready in ten seconds. WhatsApp us to order."], check=True)
    r = subprocess.run([sys.executable, os.path.join(here, "captions.py"), os.path.join(td, "v.aiff"), "--out", os.path.join(td, "c.json"),
                        "--lang", "en", "--hint", "Kopi Pagi, WhatsApp"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    caps = json.load(open(os.path.join(td, "c.json"), encoding="utf-8")) if r.returncode == 0 else []
    text = " ".join(" ".join(c["lines"]) for c in caps)
    checks += [("captions: speech recognised with word timings", bool(caps) and all(len("".join(c["lines"]).replace(" ", "")) == len(c["char_times"]) for c in caps)),
               ("captions: names spelled from --hint (Kopi Pagi, WhatsApp)", "Kopi Pagi" in text and "WhatsApp" in text)]
    from check import speech_check
    found, _ = speech_check(os.path.join(td, "v.aiff"), ["WhatsApp us to order.", "Free delivery every Sunday."], "en", "Kopi Pagi, WhatsApp")
    checks += [("speech check: a spoken line is heard and a line never said is reported missing", found[0][1] >= 0.75 and found[1][1] < 0.45)]
    shutil.rmtree(td, ignore_errors=True)
elif not have_whisper:
    print("SKIP  captions (automatic subtitles are not installed: `pip install faster-whisper`)")
else:
    print("SKIP  captions read-back (needs the speech model, downloaded on first use, and the macOS `say` voice)")
for name, ok in checks:
    print(("PASS  " if ok else "FAIL  ") + name)
    if not ok and why.get(name):
        print("      " + why[name])
    if CI and not ok:
        print("::error::FAIL " + name + (" -- " + why[name][-500:] if why.get(name) else ""))
sys.exit(0 if all(ok for _, ok in checks) else 1)
