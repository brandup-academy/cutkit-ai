"""Reel format "teach_points": a teaching Reel with 2-5 points, built by scripts/reel.py.

  hook     big title over footage in the first second, then an optional "then" title (e.g. "多半是 / 这 [4] 个问题")
  points   2-5 numbered rows, lit one by one with the voice, earlier rows dimmed, each icon moving until the next row
  demo     optional: "bad" footage with tag chips struck through, then "good" footage with a green label and a note
  cta      typed comment keyword and the logo

In the hook's "then" / "then2", [[word]] is the accent colour in larger type. Every "line" can be one sentence or a list of sentences (each becomes its own voice take). Media is a path, or
{"file": path, "start": seconds, "speed": 0.8}: videos are trimmed, looped if short, and cropped to 840x472.
Layout follows the IG safe band (text in x 120-960, y 288-1248, at least 28 px). See examples/teach_example/reel.json.

Presenter (optional): a talking presenter says the hook and the end-card line, full width under the title.
  "presenter": {"hook": "clips/hook.mp4", "cta": "clips/cta.mp4"}       ready clips, lip-synced to the scene audio
  "presenter": {"provider": "wavespeed", "portrait": "me.jpg", "res": "480p", "scenes": ["hook", "cta"]}
The second form makes the clips with WaveSpeed LongCat (paid, key saved by scripts/keys.py). It never happens inside
`reel.py build` or `make`: run it yourself, see the price first, and only --go spends money:
  python3 scripts/reel_teach.py presenter reel.json          # cuts each scene's audio, prints the price, spends nothing
  python3 scripts/reel_teach.py presenter reel.json --go     # generates the clips into presenter/ next to reel.json
Clips are tied to the voice: when a spoken line changes, the old clip is ignored and the reel falls back to footage until
you generate again. Use only your own face, or a portrait you have the right to use.
"""
import hashlib, html, json, math, os, re, shutil, subprocess, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ffmpeg, info, get_key
from reel import (ROOT, SAFE, TEMPLATES, brand_assets, chunk, fit_size, is_cjk, mix_voice, plain, rich, shade, text_units,
                  tint, media_file, type_width)

W, H = 840, 472                      # footage box: the full width of the safe band
LEFT = SAFE[0]


# ---------- icons (stroke drawings in the brand accent; any other text is shown as is, e.g. an emoji) ----------

def icons(a, m):
    s = 'viewBox="0 0 120 120" width="112" height="112"'
    st = f'fill="none" stroke="{a}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"'
    return {
        "face": f'<svg {s}><circle cx="40" cy="52" r="26" {st}/><circle cx="80" cy="68" r="26" fill="none" stroke="{m}" stroke-width="6" stroke-dasharray="8 7"/><path d="M30 100 q30 16 60 0" {st}/><path d="M84 92 l8 8 -10 5" {st}/></svg>',
        "zigzag": f'<svg {s}><path d="M14 86 L38 40 L58 78 L80 30 L96 62" {st} stroke-width="7"/><path d="M86 60 l10 4 3 -11" {st} stroke-width="7"/></svg>',
        "bottle": f'<svg {s}><path d="M50 14 h20 v16 l10 14 v58 a6 6 0 0 1 -6 6 h-28 a6 6 0 0 1 -6 -6 v-58 l10 -14 z" {st}/><text x="60" y="88" text-anchor="middle" font-size="40" font-weight="900" fill="{m}">?</text></svg>',
        "chain": f'<svg {s}><rect x="8" y="44" width="46" height="30" rx="15" {st} transform="rotate(-20 31 59)"/><rect x="66" y="48" width="46" height="30" rx="15" {st} transform="rotate(-20 89 63)"/><path d="M58 30 l4 -12 M68 34 l10 -8 M54 92 l-4 12 M64 90 l8 10" stroke="{m}" stroke-width="5" stroke-linecap="round"/></svg>',
        "bulb": f'<svg {s}><path d="M40 62 a26 26 0 1 1 40 0 c-6 7 -8 12 -8 20 h-24 c0 -8 -2 -13 -8 -20 z" {st}/><path d="M48 94 h24 M52 106 h16" {st}/></svg>',
        "clock": f'<svg {s}><circle cx="60" cy="60" r="44" {st}/><path d="M60 32 v30 l20 12" {st}/></svg>',
        "camera": f'<svg {s}><rect x="12" y="36" width="72" height="54" rx="10" {st}/><path d="M84 54 l24 -14 v46 l-24 -14 z" {st}/></svg>',
        "text": f'<svg {s}><path d="M24 30 h72 M60 30 v64" {st} stroke-width="8"/><path d="M40 94 h40" stroke="{m}" stroke-width="6" stroke-linecap="round"/></svg>',
        "eye": f'<svg {s}><path d="M10 60 q50 -50 100 0 q-50 50 -100 0 z" {st}/><circle cx="60" cy="60" r="14" fill="none" stroke="{m}" stroke-width="6"/></svg>',
        "check": f'<svg {s}><circle cx="60" cy="60" r="44" {st}/><path d="M38 62 l15 15 l30 -32" {st} stroke-width="7"/></svg>',
        "warn": f'<svg {s}><path d="M60 14 l50 88 h-100 z" {st}/><path d="M60 46 v26" {st} stroke-width="8"/><circle cx="60" cy="86" r="4" fill="{m}"/></svg>',
        "phone": f'<svg {s}><rect x="34" y="10" width="52" height="100" rx="10" {st}/><path d="M52 94 h16" stroke="{m}" stroke-width="6" stroke-linecap="round"/></svg>',
        "mic": f'<svg {s}><rect x="44" y="12" width="32" height="56" rx="16" {st}/><path d="M30 56 a30 30 0 0 0 60 0 M60 86 v20 M44 106 h32" {st}/></svg>',
        "star": f'<svg {s}><path d="M60 12 l14 30 l33 4 l-24 22 l7 33 l-30 -17 l-30 17 l7 -33 l-24 -22 l33 -4 z" {st}/></svg>',
        "music": f'<svg {s}><path d="M46 86 v-62 l50 -10 v62" {st}/><circle cx="34" cy="88" r="12" {st}/><circle cx="84" cy="78" r="12" {st}/></svg>',
    }


ICON_NAMES = list(icons("#000", "#000"))


def rich_big(s):
    """Like rich(), and [[word]] is the accent colour plus larger type (a number in a title, e.g. "这 [[4]] 个问题")."""
    t = html.escape(s or "")
    t = re.sub(r"\[\[([^\]]+)\]\]", r'<span class="y big">\1</span>', t)
    return re.sub(r"\[([^\]]+)\]", r'<span class="y">\1</span>', t)


# ---------- spec -> voice lines ----------

def _lines(val, fallback):
    if isinstance(val, list):
        return [t for t in val if t] or [fallback]
    return [val or fallback]


def lines_teach(spec):
    """[(beat, text)]: beats are hook, hook_2, p1..pN, bad, bad_2, good, good_2, cta."""
    out = []

    def add(sec, val, fallback):
        for k, t in enumerate(_lines(val, fallback), 1):
            out.append((sec if k == 1 else f"{sec}_{k}", t))

    h = spec["hook"]
    add("hook", h.get("line"), plain(h["title"]) + plain(h.get("title2", "")))
    for i, p in enumerate(spec["points"], 1):
        add(f"p{i}", p.get("line"), plain(p["title"]))
    demo = spec.get("demo") or {}
    if demo.get("bad"):
        add("bad", demo["bad"].get("line"), plain(demo["bad"].get("title", "")))
    if demo.get("good"):
        add("good", demo["good"].get("line"), plain(demo["good"].get("title", "")))
    add("cta", spec["cta"].get("line"), plain(spec["cta"]["title"]))
    return out


def sec_of(beat):
    return beat.split("_")[0]


def timeline_teach(voice, spec):
    """Lines back to back: a short breath inside a section, a longer one between sections."""
    t, T = 0.15, []
    for j, (beat, text, wav, d) in enumerate(voice):
        T.append({"beat": beat, "text": text, "wav": wav, "start": round(t, 2), "end": round(t + d, 2)})
        if j + 1 < len(voice):
            a, b = sec_of(beat), sec_of(voice[j + 1][0])
            gap = 0.18 if a == b else 0.28 if (a[0] == "p" and b[0] == "p") else 0.35 if a == "hook" else 0.4
            t += d + gap
    total = round(T[-1]["end"] + float(spec["cta"].get("hold", 1.6)), 2)
    return T, total


# ---------- media ----------

def prep(m, base, work, name, dur, w=W, h=H):
    """Footage for a box of w x h shown for `dur` s: video is trimmed, looped if short, slowed or sped up, cropped;
    a picture is copied. Returns (relative path, is_video) or (None, False)."""
    path = media_file(m)
    if not path:
        return None, False
    src = os.path.join(base, path)
    if not os.path.exists(src):
        sys.exit(f"media not found: {path}")
    ext = os.path.splitext(src)[1].lower()
    os.makedirs(os.path.join(work, "assets", "media"), exist_ok=True)
    if ext not in (".mp4", ".mov", ".webm", ".m4v"):
        rel = f"assets/media/{name}{ext}"
        subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-vf",
                        f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2}", os.path.join(work, rel)], check=True)
        return rel, False
    start = float(m.get("start", 0)) if isinstance(m, dict) else 0.0
    speed = float(m.get("speed", 1.0)) if isinstance(m, dict) else 1.0
    rel = f"assets/media/{name}.mp4"
    subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", src,
                    "-vf", f"setpts=(PTS-STARTPTS)/{speed:.4f},fps=30,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1",
                    "-t", f"{dur + 0.2:.2f}", "-an", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    os.path.join(work, rel)], check=True)
    return rel, True


def media_el(rel, vid, el_id, start, dur, top, h=H, track=1):
    if not rel:
        return ""
    style = f"top:{top}px;height:{h}px;"
    if vid:
        return (f'<video id="{el_id}" class="vid clip" src="{rel}" muted playsinline data-start="{start:.2f}" data-duration="{dur:.2f}" '
                f'data-track-index="{track}" style="{style}"></video>')
    return (f'<img id="{el_id}" class="vid clip" src="{rel}" alt="" data-start="{start:.2f}" data-duration="{dur:.2f}" '
            f'data-track-index="{track}" style="{style}" />')


# ---------- presenter ----------

WAVESPEED = "https://api.wavespeed.ai/api/v3"
PRES_PRICE = {"480p": 0.04, "720p": 0.08}        # US$ per second of audio (WaveSpeed LongCat page, 6 Dec 2026): check before relying on it
PRES_MIN, PRES_MAX = 3.0, 64.0                   # seconds billed at least / longest clip


def scene_starts(T, total):
    """Where each scene starts and ends: {"hook": (0, e), "p": .., "bad": .., "good": .., "cta": (s, total)}."""
    first = {}
    for x in T:
        first.setdefault(sec_of(x["beat"])[0] if sec_of(x["beat"])[0] == "p" else sec_of(x["beat"]), x)
    order = [k for k in ("hook", "p", "bad", "good", "cta") if k in first]
    st = {k: (0.0 if k == "hook" else round(first[k]["start"] - 0.1, 2)) for k in order}
    return {k: (st[k], st[order[i + 1]] if i + 1 < len(order) else total) for i, k in enumerate(order)}


def presenter_windows(T, total):
    """The stretch of the voice track the presenter speaks: the whole hook scene, and the end card until its line ends."""
    sc = scene_starts(T, total)
    cta_end = round(max(x["end"] for x in T if sec_of(x["beat"]) == "cta") + 0.12, 2)
    return {"hook": sc["hook"], "cta": (sc["cta"][0], min(cta_end, total))}


def presenter_scenes(spec):
    p = spec.get("presenter") or {}
    if not p:
        return []
    want = p.get("scenes") or [k for k in ("hook", "cta") if p.get(k)] or ["hook", "cta"]
    return [k for k in ("hook", "cta") if k in want]


def cut_presenter_audio(spec, work, T, total):
    """Cut each presenter scene out of the mixed voice track. Returns {scene: (wav path, seconds, signature)}."""
    vo = os.path.join(work, "assets", "vo", "vo.wav")
    out = {}
    if not os.path.exists(vo):
        return out
    pdir = os.path.join(work, "assets", "presenter")
    os.makedirs(pdir, exist_ok=True)
    win = presenter_windows(T, total)
    p = spec.get("presenter") or {}
    for k in presenter_scenes(spec):
        a, b = win[k]
        wav = os.path.join(pdir, f"{k}.wav")
        subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", vo,
                        "-ac", "1", "-ar", "44100", "-map_metadata", "-1", "-fflags", "+bitexact", wav], check=True)
        # signature: the words and their timing inside the scene, the portrait and the size; a changed line makes old clips stale
        said = [(x["text"], round(x["start"] - a, 2), round(x["end"] - a, 2)) for x in T if sec_of(x["beat"]) == k]
        sig = hashlib.sha1(json.dumps([said, spec.get("voice"), p.get("portrait"), p.get("res", "480p")], ensure_ascii=False,
                                      sort_keys=True).encode()).hexdigest()[:12]
        out[k] = (wav, round(b - a, 2), sig)
    return out


def generated_clip(base, name, scene):
    return os.path.join(base, "presenter", f"{name}_{scene}.mp4")


def presenter_clips(spec, base, work, name, audio):
    """{scene: path relative to the project} for every presenter scene that has a usable clip; prints why one is skipped."""
    p = spec.get("presenter") or {}
    out = {}
    for k, (wav, secs, sig) in audio.items():
        src = None
        if p.get(k):                                           # a clip the user supplies
            src = os.path.join(base, p[k])
            if not os.path.exists(src):
                sys.exit(f"presenter clip not found: {p[k]}")
            d = info(src)["duration"]
            if abs(d - secs) > 0.25:
                print(f"WARN  presenter clip {p[k]} is {d:.2f}s but the {k} audio is {secs:.2f}s: lips may be out of sync, make it again")
        else:                                                  # a clip made earlier by `reel_teach.py presenter --go`
            g = generated_clip(base, name, k)
            if os.path.exists(g) and os.path.exists(g + ".sig") and open(g + ".sig").read().strip() == sig:
                src = g
            elif os.path.exists(g):
                print(f"NOTE  presenter clip for the {k} is older than the voice lines: not used. Make it again with reel_teach.py presenter")
            else:
                print(f"NOTE  no presenter clip for the {k} yet: the reel is built without it. See the price with reel_teach.py presenter")
        if src:
            rel = f"assets/presenter/{k}.mp4"
            shutil.copy2(src, os.path.join(work, rel))
            out[k] = rel
    return out


def _ws(method, url, key, body=None, soft=False):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=120))
    except Exception as e:                                     # never echo the request: it carries the key
        if soft:                                               # a status check that fails is retried: the paid job keeps running
            return {"status": "retry", "error": type(e).__name__}
        sys.exit(f"WaveSpeed request failed: {type(e).__name__}")
    return r.get("data", r)


def _ws_upload(path, key):
    t = _ws("POST", f"{WAVESPEED}/media/uploads", key, {"filename": os.path.basename(path), "size": os.path.getsize(path)})
    up = t["upload"]                                           # short-lived signed URL: never printed, and the key is not sent to it
    with open(path, "rb") as fh:
        req = urllib.request.Request(up["url"], method=up.get("method", "PUT"), data=fh.read(), headers=up.get("headers", {}))
    urllib.request.urlopen(req, timeout=300).read()
    return t["download_url"]


def wavespeed_avatar(portrait, wav, out, res, key):
    task = _ws("POST", f"{WAVESPEED}/wavespeed-ai/longcat-avatar", key,
               {"image": _ws_upload(portrait, key), "audio": _ws_upload(wav, key), "resolution": res})
    pid, wait, misses = task["id"], 2, 0
    print(f"WaveSpeed job {pid} started (if this stops, the job still finishes on WaveSpeed: do not resubmit)")
    while True:
        time.sleep(wait)
        wait = min(wait * 1.5, 15)
        r = _ws("GET", f"{WAVESPEED}/predictions/{pid}/result", key, soft=True)
        if r.get("status") == "retry":
            misses += 1
            if misses > 40:
                sys.exit(f"WaveSpeed stopped answering about job {pid}; it may still finish there: do not resubmit")
            continue
        misses = 0
        if r.get("status") == "completed":
            urllib.request.urlretrieve(r["outputs"][0], out)
            return
        if r.get("status") in ("failed", "canceled", "cancelled"):
            sys.exit(f"WaveSpeed presenter {r.get('status')}: {r.get('error')}")


def cmd_presenter(spec_path, go):
    """Quote (default) or generate (--go) the presenter clips for a reel spec."""
    from reel import load, paths, make_voice, voice_to_make
    spec, base, _ = load(spec_path)
    name, _, work = paths(spec, base, spec_path)
    p = spec.get("presenter") or {}
    if p.get("provider") != "wavespeed" or not p.get("portrait"):
        sys.exit('add to reel.json:  "presenter": {"provider": "wavespeed", "portrait": "your_photo.jpg", "res": "480p"}')
    res = p.get("res", "480p")
    if res not in PRES_PRICE:
        sys.exit('presenter "res" must be "480p" or "720p"')
    portrait = os.path.join(base, p["portrait"])
    if not os.path.exists(portrait):
        sys.exit(f"presenter portrait not found: {p['portrait']}")
    os.makedirs(work, exist_ok=True)
    if not spec.get("voice"):
        sys.exit("a presenter needs a voice: add \"voice\" to reel.json first (the lips follow the voice track)")
    pending = voice_to_make(spec, work)
    if pending:
        # the voice is not made yet: quote from an estimated length so the quote itself never pays for speech
        est = make_voice(spec, work, estimate=True)
        T, total = timeline_teach(est, spec)
        win = presenter_windows(T, total)
        est_cost = 0.0
        print(f"the voice is not made yet ({len(pending)} line(s), {sum(len(t) for _, t in pending)} characters for MiniMax):"
              " clip lengths below are estimates with a 15% margin")
        for k in presenter_scenes(spec):
            if p.get(k):
                print(f"{k:5s} uses your own clip {p[k]}")
                continue
            secs = win[k][1] - win[k][0]
            if secs > PRES_MAX:
                sys.exit(f"the {k} audio would be about {secs:.1f}s; the presenter service takes at most {PRES_MAX:.0f}s per clip")
            billed = max(float(math.ceil(secs * 1.15)), PRES_MIN)
            est_cost += billed * PRES_PRICE[res]
            print(f"{k:5s} about {secs:5.2f}s of speech -> up to {billed:.0f}s at {res}: about US${billed * PRES_PRICE[res]:.2f}")
        print(f"total: about US${est_cost:.2f} on WaveSpeed, plus MiniMax speech for the characters above."
              " Check the current prices on the WaveSpeed and MiniMax pages.")
        if not go:
            print("quote only, nothing was spent (no speech made, no clip made). Add --go to make the voice and the clips.")
            return
        voice = make_voice(spec, work)
    else:
        est_cost = None
        voice = make_voice(spec, work)
    if not voice[0][2]:
        sys.exit("a presenter needs a voice: add \"voice\" to reel.json first (the lips follow the voice track)")
    T, total = timeline_teach(voice, spec)
    mix_voice(T, total, work)
    audio = cut_presenter_audio(spec, work, T, total)
    todo, cost = [], 0.0
    for k, (wav, secs, sig) in audio.items():
        if p.get(k):
            print(f"{k:5s} uses your own clip {p[k]}")
            continue
        g = generated_clip(base, name, k)
        fresh = os.path.exists(g) and os.path.exists(g + ".sig") and open(g + ".sig").read().strip() == sig
        if secs > PRES_MAX:
            sys.exit(f"the {k} audio is {secs:.1f}s; the presenter service takes at most {PRES_MAX:.0f}s per clip")
        billed = max(float(math.ceil(secs - 1e-6)), PRES_MIN)   # quoted in whole seconds, so the quote is never below the charge
        print(f"{k:5s} {secs:5.2f}s of speech -> billed {billed:.2f}s at {res}: about US${billed * PRES_PRICE[res]:.2f}"
              + ("   (already made for these lines: skipped)" if fresh else ""))
        if not fresh:
            todo.append((k, wav, g, sig))
            cost += billed * PRES_PRICE[res]
    if not todo:
        print("nothing to generate")
        return
    print(f"total: about US${cost:.2f} for {len(todo)} clip(s). Check the current price on the WaveSpeed page.")
    if not go:
        print("quote only, nothing was spent. Add --go to generate.")
        return
    if est_cost is not None and cost > est_cost + 1e-9:
        sys.exit(f"the voice came out longer than estimated: US${cost:.2f} against the US${est_cost:.2f} quoted. Nothing was sent"
                 " to WaveSpeed. Show the user this price and run --go again if they agree (the voice is saved and is not paid for again).")
    key = get_key("WAVESPEED_API_KEY")
    if not key:
        sys.exit("no WaveSpeed key saved: run `python3 scripts/keys.py` yourself in a terminal and paste it there")
    os.makedirs(os.path.join(base, "presenter"), exist_ok=True)
    for k, wav, g, sig in todo:
        print(f"generating the {k} clip ...")
        wavespeed_avatar(portrait, wav, g, res, key)
        with open(g + ".sig", "w") as fh:
            fh.write(sig)
        print("saved", g)
    print("done: run reel.py build (or make) again to put the presenter into the reel")


# ---------- page ----------

def build_teach(spec, base, brand, work, voice):
    T, total = timeline_teach(voice, spec)
    by = {x["beat"]: x for x in T}
    first = {}
    last = {}
    for x in T:
        first.setdefault(sec_of(x["beat"]), x)
        last[sec_of(x["beat"])] = x
    cjk = spec.get("lang", "zh") == "zh"
    accent = brand.get("accent", "#FFF000")
    muted = brand.get("muted", "#9fb3cf")
    ICONS = icons(accent, muted)
    page = open(os.path.join(ROOT, "motion", TEMPLATES["teach_points"], "index.html"), encoding="utf-8").read()
    font_face, font, font_link, logo_rel = brand_assets(brand, base, work, cjk)
    demo = spec.get("demo") or {}
    pts = spec["points"]
    n = len(pts)

    # scene boundaries: each scene starts just before its first line
    vo = mix_voice(T, total, work)
    pres = {}
    if spec.get("presenter"):
        if vo:
            name = os.path.basename(work)[:-len("_project")] if os.path.basename(work).endswith("_project") else os.path.basename(work)
            pres = presenter_clips(spec, base, work, name, cut_presenter_audio(spec, work, T, total))
        else:
            print("NOTE  a presenter needs a voice track: skipped")
    order = ["hook", "p"] + (["bad"] if demo.get("bad") else []) + (["good"] if demo.get("good") else []) + ["cta"]
    sec_start = {"hook": 0.0, "p": round(by["p1"]["start"] - 0.1, 2)}
    for k in ("bad", "good", "cta"):
        if k in first:
            sec_start[k] = round(first[k]["start"] - 0.1, 2)
    nxt = {order[i]: sec_start[order[i + 1]] for i in range(len(order) - 1)}
    nxt["cta"] = total
    S = sec_start

    top, scenes, js, caps = [], [], [], []

    # S1 hook
    h = spec["hook"]
    e1 = nxt["hook"]
    if pres.get("hook"):
        hrel, hvid = None, False
        top.append(f'<video id="phook" class="pres clip" data-layout-allow-overflow src="{pres["hook"]}" muted playsinline data-start="0" data-duration="{e1:.2f}" data-track-index="1"></video>')
        top.append(f'<div id="fhook" class="pfade clip" data-start="0" data-duration="{e1:.2f}" data-track-index="2"></div>')
        js.append(f'      tl.fromTo("#phook", {{ scale: 1 }}, {{ scale: 1.04, duration: {e1:.2f}, ease: "none", transformOrigin: "50% 30%" }}, 0);')
    else:
        hrel, hvid = prep(h.get("media"), base, work, "hook", e1)
        top.append(media_el(hrel, hvid, "hookvid", 0, e1, 680))
    has2 = bool(h.get("title2"))
    t1 = fit_size(h["title"], 124 if has2 else 150)
    t2 = fit_size(h["title2"], 156) if has2 else 0
    then_at = by["hook_2"]["start"] if "hook_2" in by else round(min(1.9, max(1.3, (by["hook"]["end"] - by["hook"]["start"]) * 0.55)), 2)
    lab = f'<div id="hlab" class="badge" style="left:{LEFT + 4}px;top:684px;background:rgba(0,21,32,.94);color:#fff;font-size:32px;">{rich(h["media_label"])}</div>' if h.get("media_label") and hrel else ""
    then = ""
    if h.get("then"):
        then += f'<div id="hth1" class="title" style="top:306px;font-size:{fit_size(h["then"], 110)}px;opacity:0;">{rich_big(h["then"])}</div>'
    if h.get("then2"):
        then += f'<div id="hth2" class="title" style="top:440px;font-size:{fit_size(h["then2"], 124)}px;opacity:0;">{rich_big(h["then2"])}</div>'
    scenes.append(f'''      <div id="s1" class="scene clip" data-start="0" data-duration="{e1:.2f}" data-track-index="0" data-track-kind="graphics">
        <div id="h1a" class="title" style="top:{306 if has2 else 360}px;font-size:{t1}px;text-shadow:0 4px 20px rgba(0,0,0,.5);">{rich(h["title"])}</div>
        {f'<div id="h1b" class="title y" style="top:446px;font-size:{t2}px;text-shadow:0 6px 26px rgba(0,0,0,.55);">{rich(h["title2"])}</div>' if has2 else ""}
        {lab}
        {then}
      </div>''')
    js.append(f'''      tl.fromTo("{'#h1b' if has2 else '#h1a'}", {{ scale: 1 }}, {{ scale: 1.07, duration: 0.18, yoyo: true, repeat: 1, ease: "power2.out" }}, 0.25);''')
    if hrel:
        drift = ['"#hookvid"'] + (['"#hlab"'] if lab else [])
        js.append(f'''      tl.fromTo([{", ".join(drift)}], {{ y: 0 }}, {{ y: -14, duration: {e1:.2f}, ease: "none" }}, 0);
      tl.to([{", ".join(drift)}], {{ x: -10, duration: 0.05, yoyo: true, repeat: 5, ease: "none" }}, 1.0);''')
    if then:
        js.append(f'''      tl.to({json.dumps(["#h1a"] + (["#h1b"] if has2 else []))}, {{ opacity: 0, y: -14, duration: 0.2 }}, {then_at - 0.15:.2f});''')
        if h.get("then"):
            js.append(f'      tl.fromTo("#hth1", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.25, ease: E }}, {then_at - 0.02:.2f});')
        if h.get("then2"):
            js.append(f'      tl.fromTo("#hth2", {{ opacity: 0, scale: 1.5 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2.2)" }}, {then_at + 0.1:.2f});')

    # S2 points
    s, e = S["p"], nxt["p"]
    pitch = min(196, (1240 - 420) // n)
    rh = pitch - 20
    k = rh / 176
    rows = []
    for i, p in enumerate(pts):
        ic = p.get("icon", "")
        icon = ICONS.get(ic) or (f'<span style="font-size:{int(84 * k)}px;line-height:{int(112 * k)}px;">{html.escape(ic)}</span>' if ic else "")
        tw = int(840 - (146 + 30) * k - (140 * k if icon else 20))
        sub = p.get("sub", "")
        tfs = fit_size(p["title"], int(72 * k), tw)
        sfs = fit_size(sub, int(40 * k), tw) if sub else 0
        num = int(92 * k)
        rows.append(f'''        <div class="prow" id="pr{i}" style="top:{420 + i * pitch}px;height:{rh}px;">
          <div class="pnum" id="pn{i}" style="left:{int(26 * k)}px;top:{(rh - num) // 2 - 4}px;width:{num}px;height:{num}px;line-height:{num}px;font-size:{int(58 * k)}px;">{i + 1}</div>
          <div class="ptit" style="left:{int(146 * k)}px;top:{int((16 if sub else 44) * k)}px;font-size:{tfs}px;">{rich(p["title"])}</div>
          {f'<div class="pcau" style="left:{int(148 * k)}px;top:{int(104 * k)}px;font-size:{sfs}px;">{rich(sub)}</div>' if sub else ""}
          {f'<div class="pico" style="top:{(rh - int(112 * k)) // 2 - 4}px;transform:scale({k:.3f});transform-origin:100% 0;">{icon}</div>' if icon else ""}
        </div>''')
    kick = spec.get("kicker", "")
    scenes.append(f'''      <div id="s2" class="scene clip" data-start="{s:.2f}" data-duration="{e - s:.2f}" data-track-index="0" data-track-kind="graphics">
        {f'<div id="k2" class="kick" style="top:304px;font-size:{fit_size(kick, 56)}px;color:var(--accent);">{rich(kick)}</div>' if kick else ""}
{chr(10).join(rows)}
      </div>''')
    if kick:
        js.append(f'''      tl.fromTo("#k2", {{ opacity: 0, y: -20 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {s:.2f});
      tl.fromTo("#k2", {{ scale: 1 }}, {{ scale: 1.04, duration: {max(0.5, e - s - 0.4):.2f}, ease: "none" }}, {s + 0.35:.2f});''')
    for i, p in enumerate(pts):
        t0 = round(by[f"p{i + 1}"]["start"] - 0.08, 2)
        t1 = round((by[f"p{i + 2}"]["start"] - 0.08 if i + 1 < n else e) - 0.05, 2)
        js.append(f'''      tl.fromTo("#pr{i}", {{ opacity: 0, x: 90 }}, {{ opacity: 1, x: 0, duration: 0.35, ease: E }}, {t0});
      tl.fromTo("#pr{i}", {{ borderColor: "#1f4c60" }}, {{ borderColor: "{accent}", duration: 0.2 }}, {t0 + 0.05:.2f});
      tl.fromTo("#pn{i}", {{ scale: 0 }}, {{ scale: 1, duration: 0.3, ease: "back.out(3)" }}, {t0 + 0.1:.2f});''')
        if i > 0:
            js.append(f'      tl.to("#pr{i - 1}", {{ opacity: 0.5, borderColor: "#1f4c60", duration: 0.25 }}, {t0 + 0.05:.2f});')
        if p.get("icon"):
            js.append(f'      tl.fromTo("#pr{i} .pico svg, #pr{i} .pico span", {{ rotation: -8, scale: 1 }}, {{ rotation: 8, scale: 1.12, duration: {max(0.2, (t1 - t0 - 0.4) / 3):.2f}, yoyo: true, repeat: 2, ease: "sine.inOut" }}, {t0 + 0.4:.2f});')
    # all rows back to full strength soon after the last one lights up, so the whole list is readable at once
    if n > 1:
        js.append(f'      tl.to({json.dumps([f"#pr{i}" for i in range(n - 1)])}, {{ opacity: 1, duration: 0.25 }}, {min(by[f"p{n}"]["start"] + 0.9, e - 0.3):.2f});')

    def caption_for(sec, txt):
        x = last[sec]
        a = x["start"]
        b = min(x["end"] + 0.3, (T[T.index(x) + 1]["start"] if T.index(x) + 1 < len(T) else total) - 0.02)
        caps.append(f'        <div id="c_{x["beat"]}" class="cap clip" data-start="{a:.2f}" data-duration="{b - a:.2f}" data-track-index="6"><div class="bx">{rich(txt)}</div></div>')

    # S3 bad demo
    if demo.get("bad"):
        b = demo["bad"]
        s, e = S["bad"], nxt["bad"]
        brel, bvid = prep(b.get("media"), base, work, "bad", e - s)
        top.append(media_el(brel, bvid, "bvid", s, e - s, 480))
        hit = last["bad"]["start"] if last["bad"] is not first["bad"] else round((by["bad"]["start"] + by["bad"]["end"]) / 2, 2)
        chips = []
        for j, tag in enumerate((b.get("tags") or [])[:6]):
            r, c = divmod(j, 3)
            chips.append(f'<div class="act" id="ac{j}" style="left:{LEFT + c * 288}px;top:{984 + r * 86}px;font-size:{fit_size(tag, 40, 220)}px;"><span>{rich(tag)}</span><div class="strike" data-layout-allow-occlusion></div></div>')
        flags = (b.get("flags") or [])[:2]
        fl = ""
        if flags:
            fl += f'<div id="bf0" class="badge" style="left:{LEFT + 16}px;top:880px;background:var(--bad);color:#fff;font-size:34px;opacity:0;">{rich(flags[0])}</div>'
        if len(flags) > 1:
            fl += f'<div id="bf1" class="badge" style="right:{1080 - SAFE[1] + 16}px;top:880px;background:var(--bad);color:#fff;font-size:34px;opacity:0;">{rich(flags[1])}</div>'
        blab = f'<div id="blab" class="badge" style="left:{LEFT + 4}px;top:484px;background:rgba(0,21,32,.94);color:#fff;font-size:32px;">{rich(b["media_label"])}</div>' if b.get("media_label") and brel else ""
        kicker = b.get("kicker", "✕ 翻车示范" if cjk else "✕ BEFORE")
        scenes.append(f'''      <div id="s3" class="scene clip" data-start="{s:.2f}" data-duration="{e - s:.2f}" data-track-index="0" data-track-kind="graphics">
        <div id="k3" class="kick" style="top:300px;font-size:44px;color:var(--bad);">{rich(kicker)}</div>
        <div id="t3" class="title" style="top:360px;font-size:{fit_size(b.get("title", ""), 78)}px;">{rich(b.get("title", ""))}</div>
        {blab}
        {fl}
        {"".join(chips)}
      </div>''')
        js.append(f'''      tl.fromTo({json.dumps(["#bvid"] + (["#blab"] if blab else []))}, {{ opacity: 0, y: 80 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: E }}, {s:.2f});
      tl.fromTo("#k3", {{ opacity: 0, y: 16 }}, {{ opacity: 1, y: 0, duration: 0.25, ease: E }}, {s + 0.05:.2f});
      tl.fromTo("#t3", {{ opacity: 0, scale: 1.2 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: "back.out(1.8)" }}, {s + 0.1:.2f});''')
        if chips:
            js.append(f'''      tl.fromTo("#s3 .act", {{ opacity: 0, scale: 0.6 }}, {{ opacity: 1, scale: 1, duration: 0.25, stagger: 0.22, ease: "back.out(2.5)" }}, {s + 0.5:.2f});
      tl.fromTo("#s3 .strike", {{ scaleX: 0, transformOrigin: "0% 50%" }}, {{ scaleX: 1, duration: 0.18, stagger: 0.12, ease: "power2.out" }}, {hit + 0.05:.2f});
      tl.to("#s3 .act span", {{ opacity: 0.45, duration: 0.2, stagger: 0.12 }}, {hit + 0.1:.2f});''')
        if flags:
            js.append(f'      tl.fromTo("#bf0", {{ opacity: 0, scale: 0.7 }}, {{ opacity: 1, scale: 1, duration: 0.25, ease: "back.out(2.5)" }}, {min(s + 1.6, e - 0.6):.2f});')
        if len(flags) > 1:
            js.append(f'      tl.fromTo("#bf1", {{ opacity: 0, scale: 0.7 }}, {{ opacity: 1, scale: 1, duration: 0.25, ease: "back.out(2.5)" }}, {min(hit + 1.0, e - 0.4):.2f});')
        if b.get("caption"):
            caption_for("bad", b["caption"])

    # S4 good demo
    if demo.get("good"):
        g = demo["good"]
        s, e = S["good"], nxt["good"]
        grel, gvid = prep(g.get("media"), base, work, "good", e - s)
        top.append(media_el(grel, gvid, "gvid", s, e - s, 576))
        note_at = last["good"]["start"] if last["good"] is not first["good"] else min(s + 1.2, e - 0.6)
        g2 = g.get("title2", "")
        label = g.get("label", "")
        scenes.append(f'''      <div id="s4" class="scene clip" data-start="{s:.2f}" data-duration="{e - s:.2f}" data-track-index="0" data-track-kind="graphics">
        <div id="t4a" class="title" style="top:302px;font-size:{fit_size(g.get("title", ""), 100)}px;">{rich(g.get("title", ""))}</div>
        {f'<div id="t4b" class="title y" style="top:420px;font-size:{fit_size(g2, 110)}px;">{rich(g2)}</div>' if g2 else ""}
        {f'<div id="glab" class="badge" style="left:{LEFT + 16}px;top:592px;background:var(--good);color:#03261a;">{rich(label)}</div>' if label and grel else ""}
        {f'<div id="gnote" class="badge" style="left:{LEFT + 16}px;top:970px;background:rgba(0,21,32,.92);color:var(--accent);font-size:34px;opacity:0;">{rich(g["note"])}</div>' if g.get("note") and grel else ""}
      </div>''')
        js.append(f'''      tl.fromTo("#t4a", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {s + 0.05:.2f});
      tl.fromTo("#gvid", {{ opacity: 0, scale: 0.92 }}, {{ opacity: 1, scale: 1, duration: 0.45, ease: E }}, {s:.2f});''')
        if g2:
            js.append(f'      tl.fromTo("#t4b", {{ opacity: 0, scale: 1.3 }}, {{ opacity: 1, scale: 1, duration: 0.4, ease: "back.out(2)" }}, {s + 0.6:.2f});')
        if label and grel:
            js.append(f'      tl.fromTo("#glab", {{ opacity: 0, x: -30 }}, {{ opacity: 1, x: 0, duration: 0.3, ease: E }}, {s + 0.4:.2f});')
        if g.get("note") and grel:
            js.append(f'      tl.fromTo("#gnote", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.3, ease: E }}, {note_at:.2f});')
        if g.get("caption"):
            caption_for("good", g["caption"])

    # S5 end card
    c = spec["cta"]
    s = S["cta"]
    kw = c.get("keyword", "")
    kw_w = type_width(kw, 44)
    logo = f'<img id="clogo" src="{logo_rel}" alt="" style="position:absolute;left:200px;top:850px;width:680px;height:185px;object-fit:contain;" />' if logo_rel else ""
    pc_end = None
    if pres.get("cta"):
        pc_end = presenter_windows(T, total)["cta"][1]
        top.append(f'<video id="pcta" class="pres clip" data-layout-allow-overflow src="{pres["cta"]}" muted playsinline data-start="{s:.2f}" data-duration="{pc_end - s:.2f}" data-track-index="1"></video>')
        top.append(f'<div id="fcta" class="pfade clip" data-start="{s:.2f}" data-duration="{pc_end - s:.2f}" data-track-index="2"></div>')
        js.append(f'''      tl.fromTo("#pcta", {{ opacity: 0, scale: 1.03 }}, {{ opacity: 1, scale: 1, duration: 0.3, ease: E, transformOrigin: "50% 30%" }}, {s:.2f});
      tl.to("#pcta", {{ opacity: 0, duration: 0.3 }}, {pc_end - 0.3:.2f});''')
    scenes.append(f'''      <div id="s5" class="scene clip" data-start="{s:.2f}" data-duration="{total - s:.2f}" data-track-index="0" data-track-kind="graphics">
        <div id="ca" class="title" style="top:310px;font-size:{fit_size(c["title"], 100)}px;">{rich(c["title"])}</div>
        {f'<div id="cb" class="title" style="top:448px;font-size:{fit_size(c["sub"], 62)}px;font-weight:700;">{rich(c["sub"])}</div>' if c.get("sub") else ""}
        <div id="cbox" style="position:absolute;left:150px;top:{1130 if pres.get("cta") else 620}px;{"box-shadow:0 16px 40px rgba(0,0,0,.45);" if pres.get("cta") else ""}width:780px;height:110px;border-radius:999px;background:#fff;display:flex;align-items:center;padding:0 40px;color:#1b2533;font-size:44px;font-weight:700;">
          <span id="ctype" style="white-space:nowrap;overflow:hidden;display:inline-block;width:0;">{html.escape(kw)}</span>
          <span style="margin-left:auto;color:#3b82f6;font-size:36px;">{html.escape(c.get("send", "发送" if cjk else "Send"))}</span>
        </div>
        {logo}
      </div>''')
    js.append(f'''      tl.fromTo("#ca", {{ opacity: 0, scale: 1.2 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2)" }}, {s + 0.05:.2f});
      tl.fromTo("#cbox", {{ y: 120, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.4, ease: E }}, {s + 0.6:.2f});
      tl.fromTo("#ctype", {{ width: 0 }}, {{ width: {kw_w}, duration: 0.7, ease: "steps({max(2, len(kw))})" }}, {s + 1.0:.2f});''')
    if c.get("sub"):
        js.append(f'      tl.fromTo("#cb", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: E }}, {s + 0.4:.2f});')
    if logo:
        js.append(f'      tl.fromTo("#clogo", {{ opacity: 0, y: 80, scale: 0.9 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.5, ease: "back.out(1.6)" }}, {(pc_end - 0.1) if pc_end else (s + 1.8):.2f});')

    # subtitles: the demo "caption"s by default (titles already say the rest); "subtitles": "all" puts every line on screen
    if spec.get("subtitles") == "all":
        caps.clear()
        for j, x in enumerate(T):
            end = min(x["end"] + 0.3, (T[j + 1]["start"] if j + 1 < len(T) else total) - 0.05)
            parts = chunk(x["text"], cjk)
            tot = sum(len(p) for p in parts) or 1
            t = x["start"]
            for q, ptxt in enumerate(parts):
                d = (x["end"] - x["start"]) * len(ptxt) / tot
                e2 = end if q == len(parts) - 1 else t + d
                caps.append(f'        <div id="k{j}_{q}" class="cap clip" data-start="{t:.2f}" data-duration="{e2 - t:.2f}" data-track-index="6"><div class="bx">{html.escape(ptxt)}</div></div>')
                t += d
    elif spec.get("subtitles") == "none":
        caps.clear()

    audio = f'      <audio id="vo" class="clip" src="{vo}" data-start="0" data-duration="{total}" data-track-index="9"></audio>' if vo else ""
    bg = brand.get("bg", "#002330")
    vals = {"LANG": "zh-CN" if cjk else spec.get("lang", "en"), "FONT_FACE": font_face, "FONT_LINK": font_link, "FONT": font, "BG": bg,
            "BG2": brand.get("bg2", shade(bg, 0.6)), "GLOW": brand.get("glow", tint(bg, 0.18)), "ACCENT": accent,
            "INK": brand.get("ink", "#FFFFFF"), "MUTED": muted, "TOTAL": total, "AUDIO": audio,
            "MEDIA": "\n".join(x for x in top if x), "SCENES": "\n\n".join(scenes), "CAPTIONS": "\n".join(caps), "JS": "\n".join(js)}
    for key, val in vals.items():
        page = page.replace("{{" + key + "}}", str(val))
    with open(os.path.join(work, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(page)
    with open(os.path.join(work, "hyperframes.json"), "w", encoding="utf-8") as fh:
        json.dump({"media": {"autoProxy": True}}, fh)
    with open(os.path.join(work, "timing.json"), "w", encoding="utf-8") as fh:
        json.dump({"total": total, "scenes": S, "lines": [{k2: x[k2] for k2 in ("beat", "text", "start", "end")} for x in T]},
                  fh, ensure_ascii=False, indent=1)
    return total, T


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "presenter":
        cmd_presenter(a[1], "--go" in a[2:])
    else:
        sys.exit(__doc__)
