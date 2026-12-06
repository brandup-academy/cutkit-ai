#!/usr/bin/env python3
"""Reel health check (体检): score the first 3 seconds, text in the safe zone and pacing, and set up three new hooks.

  python3 scripts/reelcheck.py reel.mp4 [--project project.json] [--lang zh] [--out reel_check.md]

Scores out of 10, each with the reasons, from measurements only:
  hook     first frame is not black (2), first words within 1 s (3; within 2 s: 1), something changes in the first
           3 s, a cut or movement (2), text on screen by 1.5 s (3; needs --project, otherwise scored out of 7 and rescaled)
  text     every card inside the app's safe zone, not over a face (needs --project; 10 minus 3 for each problem)
  pacing   2-6 cuts per 10 s is 10, 1-2 or 6-8 is 6, otherwise 3; minus 2 for each frozen stretch over 1 s that is not
           the ending, minus 2 when the video is over 60 s
The report ends with the words of the first 3 s and space for three rewritten hooks: write them (the assistant), each a
different hook type, using only facts the user gave. These are measurements and common practice, not a promise of reach.
"""
import argparse, os, sys
from common import info

def score(video, project=None, lang=None, model="small"):
    from check import cuts, freezes
    from spec import blacks, check_spec
    vi = info(video); dur = vi["duration"]; notes = {"hook": [], "text": [], "pacing": []}
    words = []
    if vi["has_audio"]:
        try:
            from captions import transcribe
            words, _ = transcribe(video, model, lang)
        except SystemExit:
            notes["hook"].append("speech not checked (faster-whisper is not installed)")
    # hook
    got, out_of = 0, 0
    bl = blacks(video, 0.04)
    first_black = any(a < 0.05 for a, b in bl)
    out_of += 2; got += 0 if first_black else 2
    notes["hook"].append("first frame is black: it is the thumbnail in link previews (cover.py --into)" if first_black else "first frame shows a picture")
    if words:
        fw = words[0][1]; out_of += 3; got += 3 if fw <= 1.0 else 1 if fw <= 2.0 else 0
        notes["hook"].append(f"first words at {fw:.1f}s" + ("" if fw <= 1.0 else ": speak within the first second"))
    cs = cuts(video, 0.15)
    still3 = [(a, d) for a, d in freezes(video, 1.0) if a < 3.0]
    moving = any(c < 3.0 for c in cs) or not still3
    out_of += 2; got += 2 if moving else 0
    notes["hook"].append("something changes in the first 3 s" if moving else "the first 3 s hold one still picture: add a cut or movement")
    if project:
        from build import load
        starts = [float(c["from"]) for c in load(project).get("cards", []) if "lines" in c]
        cap = load(project).get("captions")
        if cap:
            import json
            base = os.path.dirname(os.path.abspath(project)); fp = cap["file"] if os.path.isabs(cap["file"]) else os.path.join(base, cap["file"])
            if os.path.exists(fp):
                starts += [c["from"] + float(cap.get("offset", 0)) for c in json.load(open(fp, encoding="utf-8"))]
        first_text = min(starts) if starts else None
        out_of += 3; got += 3 if first_text is not None and first_text <= 1.5 else 0
        notes["hook"].append(f"first text on screen at {first_text:.1f}s" if first_text is not None else "no text on screen: most people watch with the sound off")
    else:
        notes["hook"].append("text on screen not checked (add --project)")
    hook = round(got / out_of * 10) if out_of else 0
    # text
    text = None
    if project:
        issues = [m for l, m in check_spec(video, "ig", project) if l == "WARN" and ("side" in m or "bottom" in m or "face" in m)]
        text = max(0, 10 - 3 * len(issues))
        notes["text"] += issues or ["every card is inside the safe zone"]
    else:
        notes["text"].append("not checked: add --project")
    # pacing
    per10 = len(cs) / dur * 10 if dur else 0
    pacing = 10 if 2 <= per10 <= 6 else 6 if 1 <= per10 < 2 or 6 < per10 <= 8 else 3
    notes["pacing"].append(f"{per10:.1f} cuts per 10 s ({len(cs)} in {dur:.0f} s; hard cuts only: cards sliding in and title changes are not counted)")
    for a, d in freezes(video, 1.0):
        if a + d < dur - 0.5:
            pacing -= 2; notes["pacing"].append(f"frozen {d:.1f}s at {a:.1f}s")
    if dur > 60:
        pacing -= 2; notes["pacing"].append(f"{dur:.0f}s long: short ads hold viewers better under 60 s")
    pacing = max(0, pacing)
    first3 = " ".join(w[0].strip() for w in words if w[1] < 3.0) if words else ""
    return {"hook": hook, "text": text, "pacing": pacing}, notes, first3

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--project"); p.add_argument("--lang"); p.add_argument("--model", default="small"); p.add_argument("--out")
    a = p.parse_args()
    sc, notes, first3 = score(a.video, a.project, a.lang, a.model)
    out = a.out or os.path.splitext(a.video)[0] + "_check.md"
    lines = [f"# Reel health check: {os.path.basename(a.video)}", ""]
    for k, label in (("hook", "First 3 seconds"), ("text", "Text in the safe zone"), ("pacing", "Pacing")):
        lines.append(f"## {label}: {sc[k] if sc[k] is not None else 'not scored'}/10")
        lines += [f"- {n}" for n in notes[k]] + [""]
    lines += ["## Three new hooks (write these)", f"Words in the first 3 s now: {first3 or '(none heard)'}", "",
              "1. (type: question) ", "2. (type: number or result first) ", "3. (type: pain point or curiosity gap) ", "",
              "Use only facts the user gave. These scores are measurements and common practice, not a promise of reach."]
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    for k in ("hook", "text", "pacing"):
        print(f"  {k:7s} {sc[k] if sc[k] is not None else '-'}/10   " + "; ".join(notes[k]))
    print(f"report: {out}  (fill in the three hooks)")

if __name__ == "__main__":
    main()
