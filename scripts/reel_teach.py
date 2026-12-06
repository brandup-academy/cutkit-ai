"""Reel format "teach_points": a teaching Reel with 2-5 points, built by scripts/reel.py.

  hook     big title over footage in the first second, then an optional "then" title (e.g. "多半是 / 这 [4] 个问题")
  points   2-5 numbered rows, lit one by one with the voice, earlier rows dimmed, each icon moving until the next row
  demo     optional: "bad" footage with tag chips struck through, then "good" footage with a green label and a note
  cta      typed comment keyword and the logo

Every "line" can be one sentence or a list of sentences (each becomes its own voice take). Media is a path, or
{"file": path, "start": seconds, "speed": 0.8}: videos are trimmed, looped if short, and cropped to 840x472.
Layout follows the IG safe band (text in x 120-960, y 288-1248, at least 28 px). See examples/teach_example/reel.json.
"""
import html, json, os, subprocess, sys
from common import ffmpeg, info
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
    hrel, hvid = prep(h.get("media"), base, work, "hook", e1)
    top.append(media_el(hrel, hvid, "hookvid", 0, e1, 680))
    has2 = bool(h.get("title2"))
    t1 = fit_size(h["title"], 124 if has2 else 150)
    t2 = fit_size(h["title2"], 156) if has2 else 0
    then_at = by["hook_2"]["start"] if "hook_2" in by else round(min(1.9, max(1.3, (by["hook"]["end"] - by["hook"]["start"]) * 0.55)), 2)
    lab = f'<div id="hlab" class="badge" style="left:{LEFT + 4}px;top:684px;background:rgba(0,21,32,.94);color:#fff;font-size:32px;">{rich(h["media_label"])}</div>' if h.get("media_label") and hrel else ""
    then = ""
    if h.get("then"):
        then += f'<div id="hth1" class="title" style="top:306px;font-size:{fit_size(h["then"], 110)}px;opacity:0;">{rich(h["then"])}</div>'
    if h.get("then2"):
        then += f'<div id="hth2" class="title" style="top:440px;font-size:{fit_size(h["then2"], 124)}px;opacity:0;">{rich(h["then2"])}</div>'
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
    scenes.append(f'''      <div id="s5" class="scene clip" data-start="{s:.2f}" data-duration="{total - s:.2f}" data-track-index="0" data-track-kind="graphics">
        <div id="ca" class="title" style="top:310px;font-size:{fit_size(c["title"], 100)}px;">{rich(c["title"])}</div>
        {f'<div id="cb" class="title" style="top:448px;font-size:{fit_size(c["sub"], 62)}px;font-weight:700;">{rich(c["sub"])}</div>' if c.get("sub") else ""}
        <div id="cbox" style="position:absolute;left:150px;top:620px;width:780px;height:110px;border-radius:999px;background:#fff;display:flex;align-items:center;padding:0 40px;color:#1b2533;font-size:44px;font-weight:700;">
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
        js.append(f'      tl.fromTo("#clogo", {{ opacity: 0, y: 80, scale: 0.9 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.5, ease: "back.out(1.6)" }}, {s + 1.8:.2f});')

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

    vo = mix_voice(T, total, work)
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
