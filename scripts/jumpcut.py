#!/usr/bin/env python3
"""Talking-head auto-edit: cut the silences and the retakes (NG), punch in on alternate jump cuts, add captions.

  python3 scripts/jumpcut.py talk.mp4                    # 1. plan only: writes talk_cutplan.json and prints it
  python3 scripts/jumpcut.py talk.mp4 --render           # 2. after the user agrees: talk_cut.mp4 (+ captions)

Step 1 always comes first: show the plan to the user (what is kept, which retakes are dropped, which words the speech
recognition is unsure of) and render only after they agree. Edit the plan file to keep or drop parts by hand.

Cuts come from the sound itself (ffmpeg silencedetect), not from transcript times, which are often 0.1-0.3 s off. Each kept
part gets a little room before and after the voice (--lead, --tail) and every cut lands on a whole frame.
Retakes: when a part is followed by one that starts with the same words, the speaker restarted the sentence, so the
earlier part is dropped (needs faster-whisper; --keep-ng turns this off). Read the dropped list: a repeated phrase can be
deliberate.
--punch 0.1   every second part is shown 10% closer (8-12% hides a jump cut without looking like a zoom); 0 turns it off.
--captions    with --render: writes talk_cut_captions.json timed to the cut, each caption starting 1-2 frames after the
              voice is heard, plus talk_cut_project.json that burns them in with build.py. The speaker's words are kept as
              recognised; fix names with --hint and confirm the words listed as uncertain before publishing.
Options: --noise -35 (dB counted as silence)  --min-silence 0.35  --lead 0.10  --tail 0.15  --lang zh|en|ms  --hint "..."
"""
import argparse, difflib, json, os, re, sys
from common import info, run
from vo import silences

def speech_parts(path, noise=-35, min_silence=0.35, lead=0.10, tail=0.15):
    """Spoken stretches (start, end) with room around them, merged where they meet."""
    quiet, dur = silences(path, noise, min_silence)
    parts, t = [], 0.0
    for a, b in quiet:
        if a > t:
            parts.append((t, a))
        t = b
    if dur > t:
        parts.append((t, dur))
    out = []
    for a, b in parts:
        if b - a < 0.12:                                     # a click or a breath, not speech
            continue
        a, b = max(0.0, a - lead), min(dur, b + tail)
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out, dur

def snap(parts, fps, dur):
    """Start on the frame at or before, end on the frame at or after: every cut on a whole frame."""
    import math
    f = 1.0 / fps
    return [(math.floor(a / f + 1e-6) * f, min(dur, math.ceil(b / f - 1e-6) * f)) for a, b in parts]

def _toks(text):
    out = []
    for w in re.sub(r"[^\w㐀-鿿]+", " ", text.lower()).split():
        out += list(w) if re.search(r"[㐀-鿿]", w) else [w]
    return out

def find_retakes(parts, words):
    """Indexes of parts that the next part restarts (same opening words)."""
    texts = ["".join(w[0] for w in words if a - 0.05 <= (w[1] + w[2]) / 2 <= b + 0.05) for a, b in parts]
    ng = []
    for i in range(len(parts) - 1):
        t1, t2 = _toks(texts[i]), _toks(texts[i + 1])
        if len(t1) < 2 or not t2:
            continue
        head = t2[:len(t1) + 2]
        if difflib.SequenceMatcher(None, t1, head[:len(t1)]).ratio() >= 0.6 or \
           (len(t1) >= 3 and difflib.SequenceMatcher(None, t1, head).ratio() >= 0.7):
            ng.append(i)
    return ng, texts

def make_plan(path, a):
    vi = info(path)
    if not vi["has_audio"]:
        sys.exit("this video has no sound: jump cuts are found from the speech")
    fps = vi["fps"] or 30
    parts, dur = speech_parts(path, a.noise, a.min_silence, a.lead, a.tail)
    if not parts:
        sys.exit("no speech found: try a higher --noise (e.g. -30) if the room is noisy")
    parts = snap(parts, fps, dur)
    words, uncertain, ng, texts = [], [], [], [""] * len(parts)
    try:
        from captions import transcribe
        words, _ = transcribe(path, a.model, a.lang, a.hint, probs=True)
    except SystemExit as e:
        print(f"note: no speech recognition ({e}), so retakes are not found and there are no captions")
    if words:
        if not a.keep_ng:
            ng, texts = find_retakes(parts, words)
        else:
            texts = find_retakes(parts, words)[1]
        uncertain = [{"word": w[0].strip(), "at": round(w[1], 2), "confidence": round(w[3], 2)} for w in words if w[3] < 0.5 and w[0].strip()]
    keep = [p for i, p in enumerate(parts) if i not in ng]
    plan = {"source": os.path.abspath(path), "fps": fps, "duration": round(dur, 3),
            "keep": [[round(x, 4), round(y, 4)] for x, y in keep],
            "dropped_retakes": [{"from": round(parts[i][0], 2), "to": round(parts[i][1], 2), "text": texts[i].strip()} for i in ng],
            "uncertain_words": uncertain, "punch": a.punch,
            "words": [[w[0], round(w[1], 3), round(w[2], 3)] for w in words]}
    return plan

def print_plan(plan, path):
    new = sum(b - a for a, b in plan["keep"])
    print(f"cut plan for {os.path.basename(plan['source'])}: {plan['duration']:.1f}s -> {new:.1f}s, {len(plan['keep'])} parts, "
          f"{max(0, len(plan['keep']) - 1)} jump cuts")
    words = plan["words"]
    for k, (a, b) in enumerate(plan["keep"]):
        txt = "".join(w[0] for w in words if a - 0.05 <= (w[1] + w[2]) / 2 <= b + 0.05).strip()
        zoom = " (closer)" if plan["punch"] and k % 2 else ""
        print(f"  keep {a:7.2f}-{b:7.2f}{zoom}  {txt[:70]}")
    for d in plan["dropped_retakes"]:
        print(f"  DROP retake {d['from']:.2f}-{d['to']:.2f}  \"{d['text'][:60]}\" (restarted in the next part)")
    if plan["uncertain_words"]:
        print("  words to confirm with the speaker (recognition unsure): " +
              ", ".join(f"\"{u['word']}\" at {u['at']:.1f}s" for u in plan["uncertain_words"][:20]))
    print(f"plan saved: {path}\nShow this plan to the user and render with --render only after they agree.")

def render(plan, out, punch):
    vi = info(plan["source"]); W, H = vi["width"], vi["height"]; fps = plan["fps"]
    fc, lab = [], []
    for k, (a, b) in enumerate(plan["keep"]):
        v = f"[0:v]trim={a:.4f}:{b:.4f},setpts=PTS-STARTPTS"
        if punch and k % 2:
            v += f",scale=trunc({W}*{1 + punch}/2)*2:-2,crop={W}:{H}"
        fc.append(v + f",fps={fps},setsar=1[v{k}]")
        fc.append(f"[0:a]atrim={a:.4f}:{b:.4f},asetpts=PTS-STARTPTS,afade=t=in:d=0.012,afade=t=out:st={max(0, b - a - 0.02):.4f}:d=0.02[a{k}]")
        lab += [f"[v{k}]", f"[a{k}]"]
    fc.append(f"{''.join(lab)}concat=n={len(plan['keep'])}:v=1:a=1[v][a]")
    run(["-i", plan["source"], "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18",
         "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-r", f"{fps:g}", "-movflags", "+faststart", out])

def cut_captions(plan, out_video, max_chars=None):
    """Captions on the cut timeline, each starting 1-2 frames after the voice is actually heard."""
    from captions import chunk, to_caption
    from check import loudness
    from spec import voice_onset
    words, mapped, t0 = plan["words"], [], 0.0
    for a, b in plan["keep"]:
        for w, s, e in words:
            if a - 0.05 <= (s + e) / 2 <= b + 0.05:
                mapped.append((w, max(0.0, s - a + t0), max(0.0, e - a + t0)))
        t0 += b - a
    if not mapped:
        return []
    groups = chunk(mapped, max_chars); caps = []
    levels = loudness(out_video, 0.05); delay = 1.5 / plan["fps"]
    for i, g in enumerate(groups):
        c = to_caption(g, groups[i + 1][0][1] if i + 1 < len(groups) else None)
        on = voice_onset(levels, c["from"])
        start = (on if on is not None and abs(on - c["from"]) < 0.3 else c["from"]) + delay
        shift = start - c["from"]
        c["from"] = round(start, 3); c["char_times"] = [round(x + shift, 3) for x in c["char_times"]]
        c["to"] = round(max(c["to"], c["from"] + 0.4), 3)
        caps.append(c)
    for i in range(len(caps) - 1):
        caps[i]["to"] = round(min(caps[i]["to"], caps[i + 1]["from"] - 0.02), 3)
    return caps

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--plan", help="plan file (default VIDEO_cutplan.json)")
    p.add_argument("--render", action="store_true"); p.add_argument("--out")
    p.add_argument("--captions", action="store_true", help="with --render: captions timed to the cut, and a project that burns them in")
    p.add_argument("--punch", type=float, default=0.10); p.add_argument("--keep-ng", action="store_true")
    p.add_argument("--noise", type=float, default=-35); p.add_argument("--min-silence", type=float, default=0.35)
    p.add_argument("--lead", type=float, default=0.10); p.add_argument("--tail", type=float, default=0.15)
    p.add_argument("--lang"); p.add_argument("--hint"); p.add_argument("--model", default="small")
    a = p.parse_args()
    if not 0 <= a.punch <= 0.2:
        sys.exit("--punch must be between 0 and 0.2 (0.08-0.12 hides a jump cut)")
    stem = os.path.splitext(a.video)[0]
    plan_path = a.plan or stem + "_cutplan.json"
    if not a.render:
        plan = make_plan(a.video, a)
        json.dump(plan, open(plan_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print_plan(plan, plan_path)
        return
    if not os.path.exists(plan_path):
        sys.exit(f"no plan at {plan_path}: run without --render first and show the plan to the user")
    plan = json.load(open(plan_path, encoding="utf-8"))
    out = a.out or stem + "_cut.mp4"
    if os.path.abspath(out) == os.path.abspath(plan["source"]):
        sys.exit("--out must be a new file: the original is never overwritten")
    render(plan, out, plan.get("punch", a.punch))
    print(f"wrote {out}  ({info(out)['duration']:.2f}s, {len(plan['keep']) - 1} jump cuts)")
    if a.captions:
        caps = cut_captions(plan, out)
        if not caps:
            print("no captions: no recognised words (is faster-whisper installed?)")
            return
        cj, pj = os.path.splitext(out)[0] + "_captions.json", os.path.splitext(out)[0] + "_project.json"
        json.dump(caps, open(cj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        vi = info(out)
        json.dump({"out": os.path.basename(os.path.splitext(out)[0]) + "_captioned.mp4", "size": [vi["width"], vi["height"]],
                   "fps": plan["fps"], "fade": 0,
                   "shots": [{"src": os.path.basename(out), "dur": round(vi["duration"] - 0.02, 3), "zoom": 0}],
                   "voice": [{"file": os.path.basename(out), "at": 0}], "voice_dir": ".",
                   "captions": {"file": os.path.basename(cj), "anim": "highlight", "y": round(vi["height"] * 0.70)}},
                  open(pj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"captions: {cj} ({len(caps)}), project: {pj}")
        print(f"burn them in:  python3 scripts/build.py {pj}   (captions sit at 70% height, inside the app's safe zone)")
        if plan["uncertain_words"]:
            print("confirm these words with the speaker first: " + ", ".join(u["word"] for u in plan["uncertain_words"][:20]))

if __name__ == "__main__":
    main()
