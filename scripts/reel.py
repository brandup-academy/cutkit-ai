#!/usr/bin/env python3
"""One-sentence Reel agent: a reel spec (reel.json) becomes a finished, checked 9:16 Reel.

  python3 scripts/reel.py make reel.json            # voice -> animate -> render -> loudness -> IG check -> cover
  python3 scripts/reel.py build reel.json           # only write the HyperFrames project (no render), to preview or edit
  python3 scripts/reel.py voice reel.json           # only make the voice lines and print their lengths
  python3 scripts/reel.py history reel.json         # footage-rotation check against the last reels

The assistant writes reel.json from the user's one sentence (see SKILL.md "Reels from one sentence"); this script does the
rest. Formats: "mistake_fix" (hook, 1-3 mistake -> fix pairs on two phones, optional solution card) and "steps" (hook with
the checklist, 3-6 numbered steps with progress dots, a media box, tags and a check stamp, optional recap card), and
"teach_points" (hook over footage, 2-5 numbered points lit one by one, optional bad -> good demo; see reel_teach.py). All
end on the typed-comment end card with the logo. Text is plain; wrap a word in [brackets] to colour it with the brand accent.

Voice is optional. "voice": {"provider": "minimax", "voice_id": "...", "speed": 1.0} uses the MiniMax speech API with the
key saved by `scripts/keys.py` (or MINIMAX_API_KEY in the environment; never printed or written anywhere).
"voice": {"provider": "files", "files": ["vo/1.wav", ...]} uses recordings you made yourself, one file per spoken line in
the order `reel.py voice` lists them. Without a voice the scenes are timed from the text length and the reel has no sound, so add music (a "music" file, or in the app at posting time).

Rendering needs HyperFrames (Node.js 22+, ffprobe, internet on the first run; see motion.py). The finished file is
loudness-normalised to -14 LUFS / true peak -2 dB and checked against the IG delivery spec (scripts/check.py --spec ig).
"""
import argparse, hashlib, html, json, os, re, shutil, subprocess, sys, tempfile, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ffmpeg, info, find_npx, find_ffprobe, get_key
from motion import HF_VERSION, _expose

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = {"mistake_fix": "reel_mistake_fix", "steps": "reel_steps", "teach_points": "reel_teach_points"}
DEFAULT_VOICE = "Chinese (Mandarin)_Soft_Girl"
SAFE = (120, 960, 288, 1248)          # IG safe band: x 120-960, y 288-1248
ROTATION_WINDOW = 5                   # warn when a footage file was used in any of the last N reels
X_SVG = '<svg viewBox="0 0 40 40"><path d="M11 11 L29 29 M29 11 L11 29" stroke="#fff" stroke-width="6" stroke-linecap="round" fill="none"/></svg>'
OK_SVG = '<svg viewBox="0 0 40 40"><path d="M8 21 L17 30 L32 12" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>'
PHONE_UI = ('<div class="grad"></div><div class="rail"><i></i><i></i><i></i><i></i></div>'
            '<div class="bar"><b class="av"></b><b class="nm"></b><b class="l1"></b><b class="l2"></b></div>')
DEFAULT_FONT = "'Noto Sans SC', sans-serif"
GOOGLE_FONT = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@700;800;900&display=block" />'


# ---------- spec ----------

def load(spec_path):
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    base = os.path.dirname(os.path.abspath(spec_path))
    spec["_base"] = base
    fmt = spec.get("format", "mistake_fix")
    if fmt not in TEMPLATES:
        sys.exit(f"format must be one of {list(TEMPLATES)}")
    brand = {}
    if spec.get("brand"):
        bp = os.path.join(base, spec["brand"])
        with open(bp, encoding="utf-8") as fh:
            brand = json.load(fh)
        brand["_dir"] = os.path.dirname(bp)
    if fmt == "mistake_fix" and not 1 <= len(spec.get("mistakes") or []) <= 3:
        sys.exit("mistake_fix needs 1 to 3 entries in \"mistakes\"")
    if fmt == "teach_points" and not 2 <= len(spec.get("points") or []) <= 5:
        sys.exit("teach_points needs 2 to 5 entries in \"points\"")
    if fmt == "steps":
        st = spec.get("steps") or []
        if not 3 <= len(st) <= 6:
            sys.exit("steps needs 3 to 6 entries in \"steps\"")
        for i, x in enumerate(st, 1):
            if not x.get("title"):
                sys.exit(f"step {i} needs a \"title\"")
    for k in ("hook", "cta"):
        if k not in spec:
            sys.exit(f"reel.json needs \"{k}\"")
    return spec, base, brand


def is_cjk(s):
    return bool(re.search(r"[㐀-鿿]", s))


def plain(s):
    return re.sub(r"[\[\]]", "", s or "")


def rich(s):
    """Escape text, then turn [word] into an accent-coloured span."""
    return re.sub(r"\[([^\]]+)\]", r'<span class="y">\1</span>', html.escape(s or ""))


def text_units(s):
    """Width of `s` in em of a bold face: CJK full width, Latin capitals and digits wider than lower case, spaces count."""
    s = plain(s)
    return sum(1.0 if is_cjk(c) else 0.3 if c.isspace() else 0.68 if (c.isupper() or c.isdigit()) else 0.58 for c in s)


def type_width(s, px):
    """Width in px of `s` typed at `px` (bold): CJK full width, Latin capitals and digits wider than lower case."""
    w = 0.0
    for c in plain(s):
        w += 1.0 if is_cjk(c) else 0.74 if (c.isupper() or c.isdigit()) else 0.3 if c.isspace() else 0.6
    return int(max(60, w * px + 8))


def fit_size(s, max_px, width=840, lines=1):
    """Largest font size (px) that keeps `s` within `lines` lines of `width` px."""
    u = max(text_units(s), 1)
    return int(max(28, min(max_px, width * lines / (u * 1.02))))


def lines_of(spec):
    """Voice lines in order, each tagged with the beat it belongs to."""
    if spec.get("format") == "teach_points":
        from reel_teach import lines_teach
        return lines_teach(spec)
    h = spec["hook"]
    if spec.get("format") == "steps":
        out = [("hook", h.get("line") or "，".join(plain(x) for x in (h.get("kicker"), h["title"]) if x))]
        for i, x in enumerate(spec["steps"], 1):
            out.append((f"step{i}", x.get("line") or plain(x["title"]) + "，" + plain(x.get("sub", ""))))
        if spec.get("recap"):
            out.append(("recap", spec["recap"].get("line") or plain(spec["recap"]["title"])))
        out.append(("cta", spec["cta"].get("line") or plain(spec["cta"]["title"])))
        return out
    out = [("hook", h.get("line") or plain(h["title"]) + "，" + plain(h.get("sub", "")))]
    for i, m in enumerate(spec["mistakes"], 1):
        out.append((f"m{i}bad", m.get("line_bad") or plain(m["mistake"])))
        out.append((f"m{i}fix", m.get("line_fix") or plain(m["fix"])))
    if spec.get("solution"):
        out.append(("solution", spec["solution"].get("line") or plain(spec["solution"]["title"])))
    out.append(("cta", spec["cta"].get("line") or plain(spec["cta"]["title"])))
    return out


# ---------- voice ----------

TRIM = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse"


def base_dir_of(spec):
    return spec.get("_base", ".")


def minimax_tts(text, out_wav, voice_id, speed, lang_boost):
    key = get_key("MINIMAX_API_KEY")
    if not key:
        sys.exit("voice provider minimax needs a MiniMax key: run `python3 scripts/keys.py` yourself in a terminal and paste it there\n"
                 "(or set MINIMAX_API_KEY, or drop \"voice\" for a silent reel)")
    body = {"model": "speech-2.6-hd", "text": text, "stream": False,
            "voice_setting": {"voice_id": voice_id, "speed": speed, "vol": 1, "pitch": 0},
            "audio_setting": {"sample_rate": 44100, "bitrate": 128000, "format": "mp3", "channel": 1},
            "language_boost": lang_boost}
    host = get_key("MINIMAX_API_HOST") or "https://api.minimax.io"
    req = urllib.request.Request(host + "/v1/t2a_v2", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=120))
    except Exception as e:                                   # never echo the request: it carries the key
        sys.exit(f"MiniMax speech request failed: {type(e).__name__}")
    if r.get("base_resp", {}).get("status_code") != 0:
        sys.exit(f"MiniMax speech refused the line: {r.get('base_resp', {}).get('status_msg', 'unknown error')}")
    mp3 = out_wav[:-4] + ".mp3"
    with open(mp3, "wb") as fh:
        fh.write(bytes.fromhex(r["data"]["audio"]))
    subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", mp3, "-af", TRIM, "-ar", "48000", out_wav], check=True)
    os.remove(mp3)


def compress_pauses(wav, keep=0.17, min_gap=0.2):
    """Shorten every pause inside a spoken line to `keep` seconds (TTS leaves long gaps at commas and full stops)."""
    probe = subprocess.run([ffmpeg(), "-hide_banner", "-i", wav, "-af", f"silencedetect=n=-40dB:d={min_gap}", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", probe)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", probe)]
    total = info(wav)["duration"]
    cuts = [(a + keep / 2, b - keep / 2) for a, b in zip(st, en) if b - a > keep + 0.04 and b < total - 0.01]
    if not cuts:
        return
    keepers, t = [], 0.0
    for a, b in cuts:
        keepers.append((t, a)); t = b
    keepers.append((t, total))
    fc = "".join(f"[0:a]atrim={a:.4f}:{b:.4f},asetpts=PTS-STARTPTS[s{k}];" for k, (a, b) in enumerate(keepers))
    fc += "".join(f"[s{k}]" for k in range(len(keepers))) + f"concat=n={len(keepers)}:v=0:a=1[o]"
    tmp = wav[:-4] + ".tmp.wav"
    subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", wav, "-filter_complex", fc, "-map", "[o]", tmp], check=True)
    os.replace(tmp, wav)


# speaking pace used to estimate a MiniMax line that has not been made yet (same as `vo.py estimate`)
SPEECH_RATE_ZH, SPEECH_RATE_EN = 5.2, 2.6


def _voice_sig(text, v):
    return hashlib.sha1(json.dumps([text, v, v.get("pause", 0.17)], ensure_ascii=False).encode()).hexdigest()[:12]


def voice_to_make(spec, work):
    """MiniMax lines with no matching take saved in the project yet: [(line number, text)]. Making these costs money."""
    v = spec.get("voice")
    if not v or v.get("provider", "minimax") != "minimax":
        return []
    vdir = os.path.join(work, "assets", "vo")
    todo = []
    for i, (_, text) in enumerate(lines_of(spec), 1):
        wav = os.path.join(vdir, f"l{i}.wav")
        stamp = wav + ".sig"
        if not (os.path.exists(wav) and os.path.exists(stamp) and open(stamp).read() == _voice_sig(text, v)):
            todo.append((i, text))
    return todo


def spoken_seconds(text, speed=1.0):
    """Estimated length of a line spoken by MiniMax, before it is made."""
    secs = text_units(text) / SPEECH_RATE_ZH if is_cjk(text) else len(text.split()) / SPEECH_RATE_EN
    return round(max(1.0, secs / max(0.5, speed)), 2)


def make_voice(spec, work, estimate=False):
    """Returns [(beat, text, wav or None, seconds)].
    estimate=True never calls MiniMax: a line with no saved take gets wav None and an estimated length."""
    v = spec.get("voice")
    lang = spec.get("lang", "zh")
    out = []
    vdir = os.path.join(work, "assets", "vo")
    os.makedirs(vdir, exist_ok=True)
    lines = lines_of(spec)
    made = []
    if v and v.get("provider") == "files" and len(v.get("files") or []) != len(lines):
        sys.exit(f"voice \"files\" needs one recording per spoken line ({len(lines)}), in this order:\n" +
                 "\n".join(f"  {i}. {t}" for i, (_, t) in enumerate(lines, 1)))
    for i, (beat, text) in enumerate(lines, 1):
        if v and v.get("provider") == "files":
            src = os.path.join(base_dir_of(spec), v["files"][i - 1])
            if not os.path.exists(src):
                sys.exit(f"voice file not found: {v['files'][i - 1]}")
            wav = os.path.join(vdir, f"l{i}.wav")
            subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-af", TRIM, "-ar", "48000", "-ac", "1", wav], check=True)
            if v.get("pause") is not None:
                compress_pauses(wav, float(v["pause"]))
            out.append((beat, text, wav, info(wav)["duration"]))
        elif v:
            if v.get("provider", "minimax") != "minimax":
                sys.exit("voice provider must be \"minimax\" or \"files\" (or leave voice out)")
            wav = os.path.join(vdir, f"l{i}.wav")
            pause = v.get("pause", 0.17)              # longest pause kept inside a line, in seconds; null keeps the TTS pauses
            sig = _voice_sig(text, v)
            stamp = wav + ".sig"
            if not (os.path.exists(wav) and os.path.exists(stamp) and open(stamp).read() == sig):
                if estimate:
                    out.append((beat, text, None, spoken_seconds(text, float(v.get("speed", 1.0)))))
                    continue
                made.append(text)
                boost = {"zh": "Chinese", "en": "English", "ms": "Malay"}.get(lang, "auto")
                minimax_tts(text, wav, v.get("voice_id", DEFAULT_VOICE), float(v.get("speed", 1.0)), boost)
                if pause is not None:
                    compress_pauses(wav, float(pause))
                with open(stamp, "w") as fh:
                    fh.write(sig)
            out.append((beat, text, wav, info(wav)["duration"]))
        else:
            # silent reel: reading time, about 4.5 Chinese characters or 2.6 English words per second, at least 1.2 s
            secs = max(1.2, text_units(text) / 4.5 if is_cjk(text) else len(text.split()) / 2.6)
            out.append((beat, text, None, round(secs, 2)))
    if made:
        # say so: MiniMax bills these characters, so nobody should report this run as free
        print(f"NOTE  MiniMax speech made for {len(made)} line(s), {sum(len(t) for t in made)} characters "
              "(MiniMax charges for these; saved takes are reused next time for free)")
    return out


# ---------- timing ----------

def timeline(voice, spec):
    gap = {"hook": 0.35, "bad": 0.25, "fix": 0.55, "solution": 0.4, "step": 0.3, "recap": 0.4, "cta": 0.0}
    t, T = 0.1, []
    for beat, text, wav, d in voice:
        T.append({"beat": beat, "text": text, "wav": wav, "start": round(t, 2), "end": round(t + d, 2)})
        kind = "bad" if beat.endswith("bad") else "fix" if beat.endswith("fix") else "step" if beat.startswith("step") else beat
        t += d + gap.get(kind, 0.35)
    total = round(T[-1]["end"] + float(spec["cta"].get("hold", 1.6)), 2)
    return T, total


def mix_voice(T, total, work, ticks=()):
    """Voice lines at their start times, plus a soft synthesised tick at each time in `ticks` (a step being checked)."""
    wavs = [x for x in T if x["wav"]]
    if not wavs:
        return None
    out = os.path.join(work, "assets", "vo", "vo.wav")
    args = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y"]
    for x in wavs:
        args += ["-i", x["wav"]]
    fl = "".join(f"[{i}:a]aresample=48000,adelay={int(x['start']*1000)}|{int(x['start']*1000)}[a{i}];" for i, x in enumerate(wavs))
    n = len(wavs)
    for j, t in enumerate(ticks):
        args += ["-f", "lavfi", "-i", "sine=frequency=1568:duration=0.09", "-f", "lavfi", "-i", "sine=frequency=2350:duration=0.09"]
        a, b = n + 2 * j, n + 2 * j + 1
        fl += (f"[{a}:a][{b}:a]amix=inputs=2:normalize=0,afade=t=in:d=0.004,afade=t=out:st=0.012:d=0.078:curve=exp,"
               f"volume=0.22,aresample=48000,adelay={int(t*1000)}|{int(t*1000)}[t{j}];")
    fl += ("".join(f"[a{i}]" for i in range(n)) + "".join(f"[t{j}]" for j in range(len(ticks)))
           + f"amix=inputs={n + len(ticks)}:normalize=0,apad,atrim=0:{total}[o]")
    subprocess.run(args + ["-filter_complex", fl, "-map", "[o]", "-ar", "48000", "-ac", "2", out], check=True)
    return "assets/vo/vo.wav"


# ---------- assets ----------

def media(path, base, work, name):
    """Copy a media file into the project; returns (relative path, is_video)."""
    if not path:
        return None, False
    src = os.path.join(base, path)
    if not os.path.exists(src):
        sys.exit(f"media not found: {path}")
    ext = os.path.splitext(src)[1].lower()
    rel = f"assets/media/{name}{ext}"
    dst = os.path.join(work, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    return rel, ext in (".mp4", ".mov", ".webm", ".m4v")


def still(path, base, work, name, at=1.0):
    """A frame of a video (or the image itself) copied into the project as JPG; returns the relative path."""
    if not path:
        return None
    rel, vid = media(path, base, work, name)
    if not vid:
        return rel
    src = os.path.join(work, rel)
    dst_rel = f"assets/media/{name}.jpg"
    t = min(at, max(0.0, info(src)["duration"] - 0.1))
    subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1",
                    "-q:v", "3", os.path.join(work, dst_rel)], check=True)
    os.remove(src)
    return dst_rel


def media_tag(rel, is_video, start, dur, el_id, cls="scr", track=3, media_start=0.0):
    if not rel:
        return ""
    if is_video:
        ms = f' data-media-start="{float(media_start):.2f}"' if media_start else ""
        return (f'<video id="{el_id}" class="clip {cls}" src="{rel}" muted playsinline data-start="{start:.2f}" '
                f'data-duration="{dur:.2f}"{ms} data-track-index="{track}"></video>')
    return f'<img id="{el_id}" class="{cls}" src="{rel}" alt="" />'


# ---------- page ----------

def chunk(text, cjk):
    """Subtitle chunks of at most about 14 Chinese characters (or 32 Latin characters): split at punctuation first, then
    into even pieces that never cut through a Latin word; trailing punctuation is dropped."""
    lim = 14 if cjk else 32
    out = []
    for p in re.split(r"(?<=[，。！？,.!?、；;：:])\s*", text):
        p = p.strip().rstrip("，。、；;：:,")
        if not p:
            continue
        n = -(-int(text_units(p) if cjk else len(p)) // lim)        # pieces needed
        if n <= 1:
            out.append(p)
            continue
        # cut points: between two CJK characters, or at a space; never inside a run of Latin letters/digits
        ok = [i for i in range(1, len(p)) if p[i - 1] == " " or p[i] == " " or not (p[i - 1].isascii() and p[i].isascii())]
        cuts, last = [], 0
        for k in range(1, n):
            target = round(len(p) * k / n)
            best = min((i for i in ok if i > last), key=lambda i: abs(i - target), default=None)
            if best:
                cuts.append(best); last = best
        for a, b in zip([0] + cuts, cuts + [len(p)]):
            if p[a:b].strip():
                out.append(p[a:b].strip())
    return out


def _mistake_fix(spec, base, brand, work, T, by, cjk, accent):
    """Hook on a phone, 1-3 mistake -> fix pairs on two phones, optional solution card."""
    scenes, goods, js = [], [], []

    # S1 hook
    h = spec["hook"]
    s_end = by["m1bad"]["start"] - 0.15
    hrel, hvid = still(h.get("media"), base, work, "hook"), False
    t1 = fit_size(h["title"], 170, 840, 1)
    t2 = fit_size(h.get("sub", ""), 110, 840, 1) if h.get("sub") else 0
    sub_at = round(min(1.9, max(1.3, (by["hook"]["end"] - by["hook"]["start"]) * 0.55)), 2)
    scenes.append(f'''      <div id="s1" class="scene clip" data-start="0" data-duration="{s_end:.2f}" data-track-index="0" data-track-kind="graphics">
        <div id="s1t1" class="title" style="top:300px;font-size:{t1}px;">{rich(h["title"])}</div>
        {f'<div id="s1t2" class="title" style="top:340px;font-size:{t2}px;opacity:0;">{rich(h["sub"])}</div>' if h.get("sub") else ""}
        <div id="s1ph" class="phone" style="left:200px;top:347px;zoom:1.5;">
          {media_tag(hrel, hvid, 0, s_end, "s1m")}
          {PHONE_UI}
        </div>
      </div>''')
    js.append(f'''      tl.fromTo("#s1t1", {{ scale: 1.25 }}, {{ scale: 1, duration: 0.35, ease: B }}, 0);
      tl.fromTo("#s1ph", {{ y: 140, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.4, ease: E }}, 0.05);''')
    if h.get("sub"):
        js.append(f'''      tl.to("#s1t1", {{ opacity: 0, scale: 0.9, duration: 0.2 }}, {sub_at - 0.15});
      tl.fromTo("#s1t2", {{ opacity: 0, scale: 0.85 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: B }}, {sub_at});''')

    # mistake scenes
    ms = spec["mistakes"]
    nxt_beats = [f"m{i}bad" for i in range(2, len(ms) + 1)] + (["solution"] if spec.get("solution") else ["cta"])
    for i, m in enumerate(ms, 1):
        s = round(by[f"m{i}bad"]["start"] - 0.15, 2)
        f = round(by[f"m{i}fix"]["start"] - 0.05, 2)
        e = round(by[nxt_beats[i - 1]]["start"] - 0.15, 2)
        brel, bvid = still(m.get("bad"), base, work, f"m{i}bad"), False
        grel, gvid = media(m.get("good"), base, work, f"m{i}good")
        tfs = min(fit_size(m["mistake"], 60), fit_size(m["fix"], 60))
        label = m.get("label") or (f"错误 {i} / {len(ms)}" if cjk else f"MISTAKE {i} / {len(ms)}")
        bcap = f'<div class="pcap" style="color:#fff;font-size:{fit_size(m["bad_caption"], 42, 215, 1)}px;">{rich(m["bad_caption"])}</div>' if m.get("bad_caption") else ""
        gcap = f'<div id="m{i}gt" class="pcap" style="font-size:{fit_size(m["good_caption"], 46, 215, 1)}px;">{rich(m["good_caption"])}</div>' if m.get("good_caption") else ""
        goods.append(f'      <div id="gw{i}" class="gwrap">{media_tag(grel, gvid, f, e - f, f"g{i}m", cls="", track=3, media_start=m.get("good_start", 0))}</div>')
        scenes.append(f'''      <div id="s{i+1}" class="scene clip" data-start="{s:.2f}" data-duration="{e - s:.2f}" data-track-index="0" data-track-kind="graphics">
        <div class="lab"><span id="m{i}l">{html.escape(label)}</span></div>
        <div id="m{i}x" class="title mis" style="font-size:{tfs}px;">{rich(m["mistake"])}</div>
        <div id="m{i}f" class="title fix" style="font-size:{tfs}px;opacity:0;">{rich(m["fix"])}</div>
        <div id="m{i}b" class="phone" style="left:86px;">{media_tag(brel, bvid, s, e - s, f"m{i}bm")}{PHONE_UI}{bcap}</div>
        <div id="m{i}g" class="phone glass" style="left:425px;opacity:0;">{gcap}{PHONE_UI}</div>
        <div id="m{i}bx" class="badge bad" style="left:63px;">{X_SVG}</div>
        <div id="m{i}gv" class="badge good" style="left:402px;">{OK_SVG}</div>
        <svg id="m{i}ar" class="arrow" viewBox="0 0 40 40"><path d="M6 20 H32 M22 10 L32 20 L22 30" stroke="{accent}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>
      </div>''')
        p = f"#m{i}"
        js.append(f'''      tl.fromTo("{p}l", {{ scale: 0 }}, {{ scale: 1, duration: 0.3, ease: B }}, {s} + 0.05);
      tl.fromTo("{p}x", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {s} + 0.12);
      tl.fromTo("{p}b", {{ opacity: 0, y: 160 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: E }}, {s} + 0.15);
      tl.fromTo("{p}bx", {{ scale: 0, rotation: -30 }}, {{ scale: 1, rotation: 0, duration: 0.35, ease: B }}, {s} + 0.6);
      tl.to("{p}x", {{ opacity: 0.45, duration: 0.25 }}, {f});
      tl.fromTo("{p}f", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {f} + 0.05);
      tl.fromTo("{p}ar", {{ opacity: 0, x: -24 }}, {{ opacity: 1, x: 0, duration: 0.3, ease: E }}, {f});
      tl.fromTo(["{p}g", "#gw{i}"], {{ opacity: 0, x: 90 }}, {{ opacity: 1, x: 0, duration: 0.4, ease: E }}, {f} + 0.05);
      tl.fromTo("{p}gv", {{ scale: 0, rotation: 30 }}, {{ scale: 1, rotation: 0, duration: 0.35, ease: B }}, {f} + 0.4);
      tl.to("{p}b", {{ opacity: 0.6, duration: 0.3 }}, {f} + 0.2);
      tl.set("#gw{i}", {{ opacity: 0 }}, {e});''')
        if m.get("good_caption"):
            js.append(f'      tl.fromTo("#m{i}gt", {{ scale: 1.35, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.35, ease: B }}, {f} + 0.3);')

    # solution card (optional)
    if spec.get("solution"):
        so = spec["solution"]
        s = round(by["solution"]["start"] - 0.15, 2)
        e = round(by["cta"]["start"] - 0.15, 2)
        srel, svid = media(so.get("media"), base, work, "solution")
        rows = so.get("rows") or []
        body = (f'<div id="socard" class="card">' + "".join(
            f'<div id="r{k}" class="row"><span class="ok">{OK_SVG}</span>{rich(r)}</div>' for k, r in enumerate(rows, 1)) + "</div>") if rows else \
            ""
        if srel and not rows:
            goods.append(f'      <div id="socard" class="media-big" style="opacity:0;">{media_tag(srel, svid, s, e - s, "som", cls="")}</div>')
            js.append(f'      tl.set("#socard", {{ opacity: 0 }}, {e});')
        scenes.append(f'''      <div id="sso" class="scene clip" data-start="{s:.2f}" data-duration="{e - s:.2f}" data-track-index="0" data-track-kind="graphics">
        {f'<div id="sok" class="title" style="top:300px;font-size:{fit_size(so["kicker"], 48)}px;font-weight:700;color:var(--muted);">{rich(so["kicker"])}</div>' if so.get("kicker") else ""}
        <div id="son" class="title" style="top:370px;font-size:{fit_size(so["title"], 150)}px;">{rich(so["title"])}</div>
        {f'<div id="sos" class="title" style="top:590px;font-size:{fit_size(so["sub"], 70)}px;color:var(--accent);">{rich(so["sub"])}</div>' if so.get("sub") else ""}
        {body}
      </div>''')
        js.append(f'''      tl.fromTo("#son", {{ opacity: 0, scale: 1.3 }}, {{ opacity: 1, scale: 1, duration: 0.4, ease: "back.out(1.6)" }}, {s} + 0.1);''')
        if so.get("kicker"):
            js.append(f'      tl.fromTo("#sok", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {s} + 0.05);')
        if body or (srel and not rows):
            js.append(f'      tl.fromTo("#socard", {{ opacity: 0, y: 120 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: E }}, {s} + 0.45);')
        if so.get("sub"):
            js.append(f'      tl.fromTo("#sos", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {s} + 0.9);')
        for k in range(1, len(rows) + 1):
            js.append(f'      tl.fromTo("#r{k}", {{ opacity: 0, x: -30 }}, {{ opacity: 1, x: 0, duration: 0.25, ease: E }}, {s} + {0.8 + (k - 1) * 0.35:.2f});')

    return scenes, goods, js, []


def blurred_bg(rel, work, name):
    """A dark, blurred full-frame background made from a still in the project; returns the relative path."""
    if not rel:
        return None
    out_rel = f"assets/media/{name}.jpg"
    vf = ("scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=18:2,scale=1080:1920,"
          "eq=brightness=-0.12:saturation=0.8")
    subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", os.path.join(work, rel), "-vf", vf,
                    "-frames:v", "1", "-q:v", "3", os.path.join(work, out_rel)], check=True)
    return out_rel


MT, MH = 604, 626        # steps: media box top and height (840 wide at x 120), inside the IG safe band


def _steps(spec, base, brand, work, T, by, cjk, accent):
    """Hook with the checklist, then one scene per step: progress dots, title, media box, tags, check stamp; optional recap."""
    scenes, goods, js, ticks = [], [], [], []
    steps = spec["steps"]
    n = len(steps)
    after = "recap" if spec.get("recap") else "cta"

    # S1 hook: kicker + big title over a blurred frame of the first step, then the empty checklist slides in
    h = spec["hook"]
    s_end = round(by["step1"]["start"] - 0.1, 2)
    hsrc = h.get("media") or next((x.get("media") for x in steps if x.get("media")), None)
    hbg = blurred_bg(still(hsrc, base, work, "hook_src"), work, "hook_bg") if hsrc else None
    pitch = min(102, int(560 / n))
    rows = "".join(
        f'<div class="hrow" style="top:{22 + i * pitch}px;height:{pitch - 12}px;"><div class="hbox"></div>'
        f'<span class="hn">{i + 1:02d}</span><span class="hl" style="font-size:{fit_size(x["title"], 56, 520)}px;">{rich(x["title"])}</span></div>'
        for i, x in enumerate(steps))
    kick = ""
    if h.get("kicker"):
        kick = (f'<div id="hk" class="title" style="top:300px;white-space:nowrap;font-size:{fit_size(h["kicker"], 92)}px;'
                f'text-shadow:0 4px 20px rgba(0,0,0,.5);">{rich(h["kicker"])}</div>')
    if hbg:
        goods.append(
            f'      <img id="hookbg" class="clip" src="{hbg}" alt="" data-start="0" data-duration="{s_end:.2f}" data-track-index="1" '
            f'style="position:absolute;left:0;top:0;width:1080px;height:1920px;" />\n'
            f'      <div id="hookdim" class="clip" data-start="0" data-duration="{s_end:.2f}" data-track-index="2" '
            f'style="position:absolute;left:0;top:0;width:1080px;height:1920px;'
            f'background:linear-gradient(180deg,rgba(0,0,0,.55) 0%,rgba(0,0,0,.3) 45%,rgba(0,0,0,.6) 100%);"></div>')
        js.append(f'      tl.fromTo("#hookbg", {{ scale: 1.0 }}, {{ scale: 1.1, duration: {s_end}, ease: "none" }}, 0);')
    ht_top = 410 if kick else 330
    scenes.append(
        f'      <div id="s1" class="scene clip" data-start="0" data-duration="{s_end:.2f}" data-track-index="0" data-track-kind="graphics">\n'
        f'        {kick}\n'
        f'        <div id="ht" class="title" style="top:{ht_top}px;font-size:{fit_size(h["title"], 150)}px;'
        f'text-shadow:0 6px 26px rgba(0,0,0,.55);">{rich(h["title"])}</div>\n'
        f'        <div id="hc" class="hcard" style="height:{44 + n * pitch}px;">{rows}</div>\n'
        f'      </div>')
    title_at = round(min(1.2, max(0.5, (by["hook"]["end"] - by["hook"]["start"]) * 0.45)), 2) if kick else 0.0
    if kick:
        js.append('      tl.fromTo("#hk", { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.3, ease: E }, 0);')
    js.append(f'      tl.fromTo("#ht", {{ opacity: 0, scale: 1.4 }}, {{ opacity: 1, scale: 1, duration: 0.4, ease: B }}, {title_at});')
    js.append('      tl.fromTo("#hc", { opacity: 0, y: 80 }, { opacity: 1, y: 0, duration: 0.4, ease: E }, 0.25);')
    js.append('      tl.fromTo("#hc .hrow", { opacity: 0, x: 70 }, { opacity: 1, x: 0, duration: 0.3, stagger: 0.12, ease: E }, 0.4);')
    js.append(f'      tl.to("#hc .hbox", {{ borderColor: "{accent}", duration: 0.15, stagger: 0.07 }}, {round(title_at + 0.45, 2)});')

    # progress dots over all step scenes
    p0, p1 = s_end, round(by[after]["start"] - 0.1, 2)
    dots = "".join(f'<div class="dot" id="dot{i}"><span class="dn" id="dn{i}">{i}</span>'
                   f'<span class="dn" id="dk{i}" style="opacity:0;">✓</span></div>' for i in range(1, n + 1))
    goods.append(f'      <div id="prog" class="clip" data-start="{p0:.2f}" data-duration="{p1 - p0:.2f}" data-track-index="7">'
                 f'<div class="dots" id="dots">{dots}</div></div>')
    js.append(f'      tl.fromTo("#dots", {{ opacity: 0, y: -20 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {p0});')

    for i, x in enumerate(steps, 1):
        line = by[f"step{i}"]
        s = round(line["start"] - 0.1, 2)
        e = round(by[f"step{i + 1}" if i < n else after]["start"] - 0.1, 2)
        stamp = round(max(line["start"] + 0.6, line["end"] - 0.35), 2)
        ticks.append(stamp)
        rel, vid = media(x.get("media"), base, work, f"step{i}")
        fit = "contain" if x.get("fit") == "contain" else "cover"
        if rel and vid:
            vtag = media_tag(rel, True, s, e - s, f"v{i}", cls="", track=3, media_start=x.get("media_start", 0))
            vtag = vtag.replace("<video ", f'<video style="object-fit:{fit};" ', 1)
            goods.append(f'      <div id="mv{i}" class="mwrap" style="opacity:0;">{vtag}</div>')
            inner = f'<div id="m{i}" class="media" style="background:transparent;"></div>'
            js.append(f'      tl.fromTo("#mv{i}", {{ opacity: 0, y: 60 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: E }}, {s} + 0.12);')
            js.append(f'      tl.set("#mv{i}", {{ opacity: 0 }}, {e});')
        elif rel:
            inner = (f'<div id="m{i}" class="media"><img id="m{i}i" src="{rel}" alt="" '
                     f'style="width:100%;height:100%;object-fit:{fit};" /></div>')
            js.append(f'      tl.fromTo("#m{i}i", {{ scale: 1.0 }}, {{ scale: 1.06, duration: {e - s:.2f}, ease: "none" }}, {s});')
        else:
            inner = f'<div id="m{i}" class="media"><div class="bignum">{i:02d}</div></div>'
        tags = x.get("tags") or []
        tag_html = ""
        if tags:
            tag_html = (f'<div class="tags" style="top:{MT + MH - 112}px;">'
                        + "".join(f'<span id="g{i}_{k}" class="tag">{rich(t)}</span>' for k, t in enumerate(tags)) + "</div>")
        sub = ""
        if x.get("sub"):
            sub = f'<div id="u{i}" class="title sub" style="top:507px;font-size:{fit_size(x["sub"], 56)}px;">{rich(x["sub"])}</div>'
        scenes.append(
            f'      <div id="s{i + 1}" class="scene clip" data-start="{s:.2f}" data-duration="{e - s:.2f}" data-track-index="0" data-track-kind="graphics">\n'
            f'        <div id="t{i}" class="title" style="top:372px;font-size:{fit_size(x["title"], 112)}px;">{rich(x["title"])}</div>\n'
            f'        {sub}\n        {inner}\n        {tag_html}\n'
            f'        <div id="st{i}" class="stamp">{OK_SVG}</div>\n'
            f'      </div>')
        js.append(f'      tl.to("#dot{i}", {{ backgroundColor: "{accent}", borderColor: "{accent}", color: "#13213a", scale: 1.12, duration: 0.25, ease: B }}, {s} + 0.05);')
        js.append(f'      tl.fromTo("#t{i}", {{ opacity: 0, scale: 1.25 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: "back.out(1.8)" }}, {s} + 0.08);')
        js.append(f'      tl.fromTo("#m{i}", {{ opacity: 0, y: 60 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: E }}, {s} + 0.12);')
        js.append(f'      tl.fromTo("#st{i}", {{ opacity: 0, scale: 2.2, rotation: -25 }}, {{ opacity: 1, scale: 1, rotation: 0, duration: 0.3, ease: "back.out(2.5)" }}, {stamp});')
        js.append(f'      tl.set("#dn{i}", {{ opacity: 0 }}, {stamp});')
        js.append(f'      tl.set("#dk{i}", {{ opacity: 1 }}, {stamp});')
        js.append(f'      tl.to("#dot{i}", {{ backgroundColor: "rgba(0,0,0,0)", borderColor: "#3ddc84", color: "#3ddc84", scale: 1, duration: 0.2 }}, {stamp});')
        if sub:
            js.append(f'      tl.fromTo("#u{i}", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {s} + 0.3);')
        span = max(0.4, stamp - line["start"] - 0.3)
        for k in range(len(tags)):
            at = round(line["start"] + 0.3 + span * k / max(1, len(tags)), 2)
            js.append(f'      tl.fromTo("#g{i}_{k}", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: B }}, {at});')

    # recap card (optional): every step ticked
    if spec.get("recap"):
        r = spec["recap"]
        s = round(by["recap"]["start"] - 0.1, 2)
        e = round(by["cta"]["start"] - 0.1, 2)
        rp = min(110, int(560 / n))
        rrows = "".join(
            f'<div class="rrow" style="top:{24 + k * rp}px;height:{rp - 14}px;"><span class="rbox">{OK_SVG}</span>'
            f'<span class="rl">{rich(x["title"])}</span><span class="rd">{rich(x.get("recap") or x.get("sub", ""))}</span></div>'
            for k, x in enumerate(steps))
        rsub = ""
        if r.get("sub"):
            rsub = f'<div id="rs" class="title" style="top:490px;font-size:{fit_size(r["sub"], 64)}px;font-weight:800;">{rich(r["sub"])}</div>'
        scenes.append(
            f'      <div id="srec" class="scene clip" data-start="{s:.2f}" data-duration="{e - s:.2f}" data-track-index="0" data-track-kind="graphics">\n'
            f'        <div id="rt" class="title" style="top:330px;font-size:{fit_size(r["title"], 130)}px;">{rich(r["title"])}</div>\n'
            f'        {rsub}\n'
            f'        <div id="rc" class="rcard" style="height:{48 + n * rp}px;">{rrows}</div>\n'
            f'      </div>')
        js.append(f'      tl.fromTo("#rt", {{ opacity: 0, scale: 1.3 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: B }}, {s} + 0.08);')
        js.append(f'      tl.fromTo("#rc", {{ opacity: 0, y: 80 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: E }}, {s} + 0.2);')
        js.append(f'      tl.fromTo("#rc .rrow", {{ opacity: 0, x: -40 }}, {{ opacity: 1, x: 0, duration: 0.25, stagger: 0.1, ease: E }}, {s} + 0.4);')
        # keep the held card alive: a slow push on the card and title, and the ticks pulse once in a wave
        js.append(f'      tl.to(["#rc", "#rt"], {{ scale: 1.04, duration: {max(0.5, e - s - 0.6):.2f}, ease: "none" }}, {s} + 0.6);')
        js.append(f'      tl.fromTo("#rc .rbox", {{ scale: 1 }}, {{ scale: 1.18, duration: 0.18, yoyo: true, repeat: 1, stagger: 0.12, ease: "power1.inOut" }}, {s} + {0.4 + 0.1 * n + 0.3:.2f});')
        if rsub:
            js.append(f'      tl.fromTo("#rs", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {s} + 0.3);')
    return scenes, goods, js, ticks


FORMATS = {"mistake_fix": _mistake_fix, "steps": _steps}


def build_page(spec, base, brand, work, voice):
    if spec.get("format") == "teach_points":
        from reel_teach import build_teach
        return build_teach(spec, base, brand, work, voice)
    T, total = timeline(voice, spec)
    by = {x["beat"]: x for x in T}
    cjk = spec.get("lang", "zh") == "zh"
    accent = brand.get("accent", "#FFF000")
    fmt = spec.get("format", "mistake_fix")
    page = open(os.path.join(ROOT, "motion", TEMPLATES[fmt], "index.html"), encoding="utf-8").read()

    font_face, font, font_link, logo_rel = brand_assets(brand, base, work, cjk)

    scenes, goods, js, ticks = FORMATS[fmt](spec, base, brand, work, T, by, cjk, accent)
    caps = []

    # end card: CTA title, typed comment box with the keyword, logo
    c = spec["cta"]
    s = round(by["cta"]["start"] - 0.15, 2)
    kw = c.get("keyword", "")
    kw_w = type_width(kw, 46)
    logo = f'<img id="celogo" src="{logo_rel}" alt="" style="position:absolute;left:240px;top:850px;width:600px;height:200px;object-fit:contain;" />' if logo_rel else ""
    scenes.append(f'''      <div id="sce" class="scene clip" data-start="{s:.2f}" data-duration="{total - s:.2f}" data-track-index="0" data-track-kind="graphics">
        <div id="cet" class="title" style="top:300px;font-size:{fit_size(c["title"], 120)}px;">{rich(c["title"])}</div>
        {f'<div id="ces" class="title" style="top:450px;font-size:{fit_size(c["sub"], 56)}px;font-weight:700;">{rich(c["sub"])}</div>' if c.get("sub") else ""}
        <div id="cebox" style="position:absolute;left:150px;top:620px;width:780px;height:110px;border-radius:999px;background:#fff;display:flex;align-items:center;padding:0 40px;color:#1b2533;font-size:46px;font-weight:700;">
          <span id="cetype" style="white-space:nowrap;overflow:hidden;display:inline-block;width:0;">{html.escape(kw)}</span>
          <span style="margin-left:auto;color:#3b82f6;font-size:36px;">{html.escape(c.get("send", "发送" if cjk else "Send"))}</span>
        </div>
        {logo}
      </div>''')
    js.append(f'''      tl.fromTo("#cet", {{ opacity: 0, scale: 1.2 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2)" }}, {s} + 0.05);
      tl.fromTo("#cebox", {{ y: 120, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.4, ease: E }}, {s} + 0.35);
      tl.fromTo("#cetype", {{ width: 0 }}, {{ width: {kw_w}, duration: 0.5, ease: "steps({max(2, len(kw))})" }}, {s} + 0.8);''')
    if c.get("sub"):
        js.append(f'      tl.fromTo("#ces", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: E }}, {s} + 1.4);')
    if logo:
        js.append(f'      tl.fromTo("#celogo", {{ opacity: 0, y: 80, scale: 0.9 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.5, ease: "back.out(1.6)" }}, {s} + 1.9);')

    # subtitles: only where no big title already says the line (solution and CTA), unless "subtitles": "all"
    subs_for = {x["beat"] for x in T} if spec.get("subtitles") == "all" else ({"solution", "cta"} if fmt == "mistake_fix" else set())
    k = 0
    for j, x in enumerate(T):
        if x["beat"] not in subs_for or spec.get("subtitles") == "none":
            continue
        nxt = T[j + 1]["start"] if j + 1 < len(T) else total
        end = min(x["end"] + 0.3, nxt - 0.05)
        parts = chunk(x["text"], cjk)
        n = sum(len(p) for p in parts) or 1
        t = x["start"]
        for q, ptxt in enumerate(parts):
            d = (x["end"] - x["start"]) * len(ptxt) / n
            e2 = end if q == len(parts) - 1 else t + d
            k += 1
            caps.append(f'        <div id="k{k}" class="cap clip" data-start="{t:.2f}" data-duration="{e2 - t:.2f}" data-track-index="6">{html.escape(ptxt)}</div>')
            t += d

    vo = mix_voice(T, total, work, ticks)
    audio = f'      <audio id="vo" class="clip" src="{vo}" data-start="0" data-duration="{total}" data-track-index="9"></audio>' if vo else ""
    bg = brand.get("bg", "#002330")
    vals = {"LANG": "zh-CN" if cjk else spec.get("lang", "en"), "FONT_FACE": font_face, "FONT_LINK": font_link, "FONT": font, "BG": bg,
            "BG2": brand.get("bg2", shade(bg, 0.6)), "GLOW": brand.get("glow", tint(bg, 0.18)), "ACCENT": accent,
            "INK": brand.get("ink", "#FFFFFF"), "MUTED": brand.get("muted", "#9fb3cf"), "TOTAL": total, "AUDIO": audio,
            "GOOD_MEDIA": "\n".join(goods), "SCENES": "\n\n".join(scenes), "CAPTIONS": "\n".join(caps), "JS": "\n".join(js)}
    for key, val in vals.items():
        page = page.replace("{{" + key + "}}", str(val))
    with open(os.path.join(work, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(page)
    with open(os.path.join(work, "hyperframes.json"), "w", encoding="utf-8") as fh:
        json.dump({"media": {"autoProxy": True}}, fh)
    with open(os.path.join(work, "timing.json"), "w", encoding="utf-8") as fh:
        json.dump({"total": total, "lines": [{k2: x[k2] for k2 in ("beat", "text", "start", "end")} for x in T]}, fh, ensure_ascii=False, indent=1)
    return total, T


def _rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def shade(h, f):
    return "#" + "".join(f"{int(c * f):02x}" for c in _rgb(h))


def tint(h, f):
    return "#" + "".join(f"{int(c + (255 - c) * f):02x}" for c in _rgb(h))


# ---------- render, loudness, check ----------

def hf_env():
    npx, node_dir = find_npx()
    if not npx:
        sys.exit("Reels need Node.js 22+ for HyperFrames. Run:  python3 scripts/setup_video.py --install")
    probe = find_ffprobe()
    if not probe:
        sys.exit("Reels need ffprobe (part of a full FFmpeg install). Run:  python3 scripts/setup_video.py --install")
    bin_dir = tempfile.mkdtemp(prefix="reel_bin_")
    _expose(ffmpeg(), bin_dir, "ffmpeg")
    _expose(probe, bin_dir, "ffprobe")
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([bin_dir] + ([node_dir] if node_dir else []) + [env.get("PATH", "")])
    return npx, env, bin_dir


def render(work, raw):
    npx, env, bin_dir = hf_env()
    try:
        r = subprocess.run([npx, "--yes", f"hyperframes@{HF_VERSION}", "render", "-o", os.path.abspath(raw), "--fps", "30",
                            "--quality", "high", "--quiet"], cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0 or not os.path.exists(raw):
            sys.exit("HyperFrames render failed:\n" + (r.stderr or r.stdout)[-2500:])
    finally:
        shutil.rmtree(bin_dir, ignore_errors=True)


def finish(raw, out, music=None, music_vol=0.18, has_voice=True):
    """Loudness -14 LUFS / TP -2 dB; optional music bed under the voice (or alone for a silent reel)."""
    args = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", raw]
    if music:
        args += ["-stream_loop", "-1", "-i", music]
        dur = info(raw)["duration"]
        mv = music_vol if has_voice else 1.0
        if has_voice:
            fc = (f"[1:a]volume={mv},afade=t=in:d=0.5,afade=t=out:st={max(0, dur - 1.2):.2f}:d=1.2[m];"
                  f"[0:a][m]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-2.0:LRA=11[a]")
        else:
            fc = (f"[1:a]atrim=0:{dur:.2f},afade=t=in:d=0.5,afade=t=out:st={max(0, dur - 1.2):.2f}:d=1.2,"
                  f"loudnorm=I=-14:TP=-2.0:LRA=11[a]")
        args += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
    elif has_voice:
        args += ["-af", "loudnorm=I=-14:TP=-2.0:LRA=11", "-map", "0:v", "-map", "0:a"]
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a", "-shortest"]
    args += ["-t", f"{info(raw)['duration']:.3f}", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out]
    subprocess.run(args, check=True)


def ig_check(out):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check.py"), out, "--spec", "ig"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout.strip())
    return r.returncode == 0


# ---------- poster cover (HyperFrames, one frame) ----------

GRID = (240, 1680)       # Instagram's profile grid shows the middle 3:4 of a 9:16 cover: y 240-1680


def brand_assets(brand, base, work, cjk):
    """Copy the brand font and logo into a project; returns (font_face css, font family, font link, logo path or None)."""
    font_face, font, font_link = "", DEFAULT_FONT, GOOGLE_FONT
    ff = (brand.get("cjk_font") if cjk else brand.get("font")) or brand.get("font")
    if ff and os.path.exists(os.path.join(brand.get("_dir", base), ff)):
        dst = os.path.join(work, "assets", "fonts", os.path.basename(ff))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(brand.get("_dir", base), ff), dst)
        font_face = f'      @font-face {{ font-family: "BrandFont"; src: url("assets/fonts/{os.path.basename(ff)}"); font-weight: 100 900; }}'
        font, font_link = '"BrandFont", sans-serif', ""
    logo_rel = None
    if brand.get("logo"):
        lp = os.path.join(brand.get("_dir", base), brand["logo"])
        if os.path.exists(lp):
            logo_rel = "assets/img/logo" + os.path.splitext(lp)[1].lower()
            os.makedirs(os.path.join(work, "assets", "img"), exist_ok=True)
            shutil.copy2(lp, os.path.join(work, logo_rel))
    return font_face, font, font_link, logo_rel


def cover_plan(spec):
    """What goes on the poster cover, taken from the reel spec; "cover" keys override each part."""
    c = spec.get("cover") if isinstance(spec.get("cover"), dict) else {}
    h, fmt = spec["hook"], spec.get("format", "mistake_fix")
    cjk = spec.get("lang", "zh") == "zh"
    if c.get("title"):
        lines = c["title"].split("|")
    elif fmt == "steps":
        lines = [h["kicker"], h["title"]] if h.get("kicker") else [h["title"]]
    elif fmt == "teach_points":
        lines = [h["title"]] + ([h["title2"]] if h.get("title2") else [])
    else:
        lines = [h["title"]] + ([h["sub"]] if h.get("sub") else [])
    if fmt == "steps":
        media_src = next(((x["media"], x.get("media_start", 0)) for x in spec["steps"] if x.get("media")), (h.get("media"), 0))
        chips = [x["title"] for x in spec["steps"]]
    elif fmt == "teach_points":
        demo = spec.get("demo") or {}
        m = (demo.get("good") or {}).get("media") or h.get("media")
        media_src = (media_file(m), m.get("start", 0) if isinstance(m, dict) else 0)
        chips = [x["title"] for x in spec["points"]]
    else:
        m1 = spec["mistakes"][0]
        media_src = (m1.get("good"), m1.get("good_start", 0)) if m1.get("good") else (h.get("media"), 0)
        chips = []
    if c.get("media"):
        media_src = (c["media"], c.get("media_start", 0))
    chips = c.get("chips", chips) or []
    kw = spec["cta"].get("keyword", "")
    pill = c.get("pill") or ((f"留言「{kw}」" if cjk else f"Comment {kw}") if kw else "")
    return {"kicker": c.get("kicker", ""), "lines": lines[:2], "media": media_src, "chips": chips[:6], "pill": pill}


def build_cover(spec, base, brand, work):
    """Write the poster-cover HyperFrames project (kicker, two-line title, framed media with a check stamp, chips, keyword
    pill, logo), everything kept inside the 3:4 grid area. Returns the project folder."""
    cjk = spec.get("lang", "zh") == "zh"
    os.makedirs(work, exist_ok=True)
    plan = cover_plan(spec)
    font_face, font, font_link, logo_rel = brand_assets(brand, base, work, cjk)
    src, at = plan["media"]
    img = still(src, base, work, "cover_media", at=float(at) + 1.0) if src else None

    k_fs = fit_size(plan["kicker"], 46, 900) if plan["kicker"] else 0
    l1 = plan["lines"][0]
    l2 = plan["lines"][1] if len(plan["lines"]) > 1 else ""
    l1_fs = fit_size(l1, 132 if l2 else 150, 900)
    l2_fs = fit_size(l2, 158, 900) if l2 else 0
    n = len(plan["chips"])
    chip_fs = 0
    if n:
        units = sum(text_units(x) for x in plan["chips"])
        chip_fs = int(max(26, min(40, (960 - n * 86 - (n - 1) * 14) / max(units + n, 1))))
    # stack top to bottom; the media card takes whatever height is left, between 420 and 600 px
    fixed = ((k_fs + 24) if k_fs else 0) + int(l1_fs * 1.12) + 20 + ((int(l2_fs * 1.12) + 40) if l2 else 24) \
        + (110 if n else 0) + (130 if plan["pill"] else 0) + (110 if logo_rel else 0)
    card_h = int(max(420, min(600, GRID[1] - 50 - GRID[0] - fixed - (36 if img else 0)))) if img else 0
    y = GRID[0] + 50
    body = []
    if k_fs:
        body.append(f'      <div class="t kick" style="top:{y}px;font-size:{k_fs}px;">{rich(plan["kicker"])}</div>'); y += k_fs + 24
    body.append(f'      <div class="t l1" style="top:{y}px;font-size:{l1_fs}px;">{rich(l1)}</div>'); y += int(l1_fs * 1.12) + 20
    if l2:
        body.append(f'      <div class="t l2" style="top:{y}px;font-size:{l2_fs}px;">{rich(l2)}</div>'); y += int(l2_fs * 1.12) + 40
    else:
        y += 24
    if img:
        body.append(f'      <div class="card" style="top:{y}px;"><img src="{img}" alt="" style="height:{card_h}px;" />'
                    f'<div class="stamp">{OK_SVG}</div></div>'); y += card_h + 8 + 36
    if n:
        chips = "".join(f'<span class="chip" style="font-size:{chip_fs}px;"><b>✓</b>{rich(x)}</span>' for x in plan["chips"])
        body.append(f'      <div class="chips" style="top:{y}px;">{chips}</div>'); y += 110
    if plan["pill"]:
        body.append(f'      <div class="pill" style="top:{y}px;font-size:{fit_size(plan["pill"], 58, 620)}px;">{html.escape(plan["pill"])}</div>'); y += 130
    if logo_rel:
        body.append(f'      <img class="logo" src="{logo_rel}" alt="" style="top:{y}px;height:100px;" />'); y += 100
    bg = brand.get("bg", "#002330")
    vals = {"LANG": "zh-CN" if cjk else spec.get("lang", "en"), "FONT_FACE": font_face, "FONT_LINK": font_link, "FONT": font, "BG": bg,
            "BG2": brand.get("bg2", shade(bg, 0.6)), "GLOW": brand.get("glow", tint(bg, 0.18)), "ACCENT": brand.get("accent", "#FFF000"),
            "INK": brand.get("ink", "#FFFFFF"), "MUTED": brand.get("muted", "#bfe1eb"), "BODY": "\n".join(body)}
    off = max(0, (GRID[1] - y) // 2)                      # centre the stack inside the grid area when it is short
    body = [f'      <div style="position:absolute;left:0;top:{off}px;width:1080px;height:1920px;">'] + body + ["      </div>"]
    y += off
    page = open(os.path.join(ROOT, "motion", "reel_cover", "index.html"), encoding="utf-8").read()
    for key, val in vals.items():
        page = page.replace("{{" + key + "}}", str(val))
    with open(os.path.join(work, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(page)
    with open(os.path.join(work, "hyperframes.json"), "w", encoding="utf-8") as fh:
        json.dump({"media": {"autoProxy": True}}, fh)
    with open(os.path.join(work, "cover.json"), "w", encoding="utf-8") as fh:
        json.dump({"bottom": y, "grid": GRID, "inside_grid": y <= GRID[1]}, fh)
    return work, y <= GRID[1]


def render_cover(spec, base, brand, work, out_jpg):
    """Render the poster cover as one frame and save it as a JPG."""
    proj, inside = build_cover(spec, base, brand, work)
    raw = os.path.join(proj, "cover_raw.mp4")
    render(proj, raw)
    subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "0.1", "-i", raw, "-frames:v", "1", "-q:v", "2", out_jpg], check=True)
    os.remove(raw)
    return inside


# ---------- footage rotation ----------

def fingerprint(path):
    hsh = hashlib.sha1()
    with open(path, "rb") as fh:
        hsh.update(fh.read(4 * 1024 * 1024))
    return hsh.hexdigest()[:16]


def media_file(m):
    """A media entry is a path, or {"file": path, "start": s, "speed": x}."""
    return m.get("file") if isinstance(m, dict) else m


def footage(spec, base):
    files = [spec["hook"].get("media"), (spec.get("solution") or {}).get("media")]
    for m in spec.get("mistakes") or []:
        files += [m.get("bad"), m.get("good")]
    files += [x.get("media") for x in spec.get("steps") or []]
    demo = spec.get("demo") or {}
    files += [(demo.get("bad") or {}).get("media"), (demo.get("good") or {}).get("media")]
    files = [media_file(f) for f in files]
    return [f for f in files if f and os.path.exists(os.path.join(base, f))]


def history_path(spec, base):
    return os.path.join(base, spec.get("history", "reel_history.json")) if spec.get("history") != "" else None


def rotation(spec, base, name, record=False):
    hp = history_path(spec, base)
    if not hp:
        return []
    hist = json.load(open(hp, encoding="utf-8")) if os.path.exists(hp) else []
    recent = [h for h in hist if h["reel"] != name][-ROTATION_WINDOW:]
    warn = []
    for f in footage(spec, base):
        fp = fingerprint(os.path.join(base, f))
        used = [h["reel"] for h in recent if fp in h["footage"]]
        if used:
            warn.append(f"footage reused: {f} was also in {', '.join(used)} (last {ROTATION_WINDOW} reels)")
    if record:
        hist = [h for h in hist if h["reel"] != name] + [{"reel": name, "footage": [fingerprint(os.path.join(base, f)) for f in footage(spec, base)]}]
        with open(hp, "w", encoding="utf-8") as fh:
            json.dump(hist, fh, indent=1)
    return warn


# ---------- commands ----------

def paths(spec, base, spec_path):
    stem = os.path.splitext(os.path.basename(spec.get("out") or spec_path))[0]
    name = spec.get("name") or stem
    out = os.path.normpath(os.path.join(base, spec.get("out", f"out/{name}.mp4")))
    work = os.path.join(os.path.dirname(out), f"{name}_project")
    return name, out, work


def cmd_build(spec_path):
    spec, base, brand = load(spec_path)
    name, out, work = paths(spec, base, spec_path)
    os.makedirs(work, exist_ok=True)
    for w in rotation(spec, base, name):
        print("WARN ", w)
    voice = make_voice(spec, work)
    total, T = build_page(spec, base, brand, work, voice)
    print(f"project: {work}  ({total}s, {len(T)} lines, voice {'on' if voice[0][2] else 'off'})")
    if spec.get("cover") is not False and (spec.get("cover") or {}).get("style", "poster") == "poster":
        cproj, inside = build_cover(spec, base, brand, os.path.join(os.path.dirname(out), f"{name}_cover_project"))
        print(f"cover project: {cproj}" + ("" if inside else "  (WARN: reaches below the 3:4 grid area)"))
    return spec, base, brand, name, out, work, total, voice


def cmd_make(spec_path):
    spec, base, brand, name, out, work, total, voice = cmd_build(spec_path)
    T = json.load(open(os.path.join(work, "timing.json"), encoding="utf-8"))["lines"]
    first_fix = next((x["start"] for x in T if x["beat"] in ("m1fix", "step1", "good")), 1.0)
    if not 15 <= total <= 35:
        print(f"WARN  length {total}s is outside 15-35 s for a Reel: shorten or add lines")
    raw = os.path.join(work, "raw.mp4")
    print("rendering with HyperFrames (first run downloads it and a headless Chrome) ...")
    render(work, raw)
    music = os.path.join(base, spec["music"]) if spec.get("music") else None
    finish(raw, out, music, float(spec.get("music_volume", 0.18)), has_voice=bool(voice[0][2]))
    os.remove(raw)
    ok = ig_check(out)
    rotation(spec, base, name, record=True)
    cover = spec.get("cover")
    cv = os.path.join(os.path.dirname(out), f"{name}_cover.jpg")
    style = (cover or {}).get("style", "poster") if cover is not False else None
    if style == "poster":
        # designed poster from the spec: title, framed media with a check stamp, chips, keyword pill, logo (HyperFrames)
        inside = render_cover(spec, base, brand, os.path.join(os.path.dirname(out), f"{name}_cover_project"), cv)
        print("cover:", cv, "" if inside else "(WARN: something reaches below the 3:4 grid area: shorten the title or chips)")
    elif style == "title":
        # older look: a frame of the video with the title over it (scripts/cover.py)
        args = [sys.executable, os.path.join(ROOT, "scripts", "cover.py"), out, "--out", cv,
                "--title", re.sub(r"\[([^\]]+)\]", r"[[\1]]", cover.get("title", plain(spec["hook"]["title"]))),
                "--accent", brand.get("accent", "#FFF000"),
                "--at", str(cover.get("at", round(first_fix + 1.0, 2))), "--place", cover.get("place", "middle")]
        if cover.get("look"):
            args += ["--look", cover["look"]]
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
        print("cover:", cv if r.returncode == 0 else "not made (" + (r.stderr or r.stdout).strip()[-200:] + ")")
    elif style == "frame":
        hook_end = next(x["end"] for x in T if x["beat"] == "hook")
        at = cover.get("at", 0.6 if spec.get("format", "mistake_fix") == "mistake_fix" else round(min(2.2, hook_end), 2))
        r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", str(at), "-i", out, "-frames:v", "1", "-q:v", "2", cv])
        print("cover:", cv if r.returncode == 0 else "not made")
    print(("PASS " if ok else "CHECK FAILED ") + out)
    sys.exit(0 if ok else 1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["make", "build", "voice", "history"])
    p.add_argument("spec")
    a = p.parse_args()
    if a.cmd == "make":
        cmd_make(a.spec)
    elif a.cmd == "build":
        cmd_build(a.spec)
    elif a.cmd == "voice":
        spec, base, _ = load(a.spec)
        _, _, work = paths(spec, base, a.spec)
        for beat, text, wav, d in make_voice(spec, work):
            print(f"{beat:9s} {d:5.2f}s  {text}")
    else:
        spec, base, _ = load(a.spec)
        name, _, _ = paths(spec, base, a.spec)
        w = rotation(spec, base, name)
        print("\n".join("WARN  " + x for x in w) or "no footage reused in the last %d reels" % ROTATION_WINDOW)


if __name__ == "__main__":
    main()
