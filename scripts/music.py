#!/usr/bin/env python3
"""Music and sound design: measure a video's pace, pick music from your own library by tempo, energy, mood and licence,
plan sound effects, and make a version without music for adding a trending sound inside the app.

  python3 scripts/music.py scan MUSIC_FOLDER [--license commercial|social|unknown] [--tags "upbeat,corporate"]
  python3 scripts/music.py analyze VIDEO
  python3 scripts/music.py suggest VIDEO --library MUSIC_FOLDER [--mood "upbeat,warm"] [--voice] [--use ad|organic] [--top 3]
  python3 scripts/music.py sfx project.json [--write]
  python3 scripts/music.py strip project.json

scan     measures every audio file (length, tempo, loudness, energy) and writes MUSIC_FOLDER/music_library.json. Tags come
         from --tags and from words in the file name; edit the file to add mood tags and the right licence per track.
analyze  measures the video: length, cuts per 10 s, average shot, how much of it has sound, and the tempo range that would put
         cuts on beats. Mood is not measured: look at the frames (check.py --grid) and name it yourself with --mood.
suggest  ranks library tracks for the video and prints the project "music" entry for the best one, with a start point on a
         beat, the volume (lower with --voice, for a video that has a voiceover). Tracks marked "social" or "unknown" are never offered for --use ad.
sfx      proposes a sound effect for each cut, transition, card and the end card, matched to files in the project's sfx_dir by
         name (whoosh, pop, click, riser, ding, impact). --write saves project_sfx.json; the original is kept.
strip    writes project_nomusic.json (voice and effects only, same loudness) for posts where the music is a trending sound
         added inside Instagram, TikTok or Facebook.

Licences: "commercial" = you hold a licence that covers ads and business accounts. "social" = only allowed inside a
platform's own music picker; it can never be put into the file, and business accounts and ads often cannot use it at all.
"unknown" = not checked, treated as not usable. This script cannot see what is trending and does not download music.
Tempo finding is an estimate: listen before you publish. After choosing, `beats.py --project` moves the cuts onto the beats.
"""
import argparse, json, os, re, sys
from common import info

AUDIO = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".aiff", ".aif")
LICENSES = ("commercial", "social", "unknown")
SFX_KINDS = {"cut": ("whoosh", "swoosh", "swish"), "transition": ("whoosh", "swoosh", "riser", "transition"),
             "card": ("pop", "click", "tick", "blip"), "end": ("ding", "chime", "bell", "success"), "hit": ("impact", "hit", "boom", "thud")}

def _energy(bpm, lu):
    if not bpm:
        return "low"
    return "high" if bpm >= 124 else "mid" if bpm >= 96 else "low"

def scan(folder, license_="unknown", tags=""):
    from beats import beats
    from check import lufs
    lib_path = os.path.join(folder, "music_library.json")
    old = {t["file"]: t for t in json.load(open(lib_path, encoding="utf-8"))["tracks"]} if os.path.exists(lib_path) else {}
    extra = [t.strip().lower() for t in tags.split(",") if t.strip()]
    tracks = []
    for f in sorted(os.listdir(folder)):
        if not f.lower().endswith(AUDIO):
            continue
        p = os.path.join(folder, f); d = info(p)["duration"]
        bpm, bt = beats(p, 0, min(d, 90)); lu = lufs(p)
        name_tags = [w for w in re.split(r"[^a-z]+", os.path.splitext(f)[0].lower()) if len(w) > 2]
        prev = old.get(f, {})
        tracks.append({"file": f, "duration": round(d, 2), "bpm": round(bpm, 1), "energy": _energy(bpm, lu),
                       "lufs": round(lu[0], 1) if lu else None, "first_beat": bt[0] if bt else 0.0,
                       "tags": sorted(set(prev.get("tags", []) + name_tags + extra)),
                       "license": prev.get("license", license_), "source": prev.get("source", "")})
        print(f"  {f:40s} {d:6.1f}s  {bpm:5.1f} bpm  {tracks[-1]['energy']:4s}  {tracks[-1]['license']}")
    json.dump({"note": "Edit tags, license (commercial / social / unknown) and source per track. Re-running scan keeps your edits.",
               "tracks": tracks}, open(lib_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(tracks)} tracks -> {lib_path}")
    if any(t["license"] == "unknown" for t in tracks):
        print("Some tracks have licence 'unknown' and will not be suggested: set each to commercial or social in the file.")
    return tracks

def analyze(video):
    from check import cuts
    from vo import segments
    vi = info(video); dur = vi["duration"]
    cs = cuts(video, 0.15)
    shot = dur / (len(cs) + 1) if dur else 0
    speech = 0.0                                          # share of the time with any sound: speech and music are not told apart
    if vi["has_audio"]:
        speech = sum(b - a for a, b in segments(video, noise=-38, min_silence=0.3)) / dur if dur else 0
    # tempos at which the average shot is 2, 4 or 8 beats long
    cand = sorted({round(60 * k / shot) for k in (2, 4, 8, 16) if shot and 80 <= 60 * k / shot <= 160})
    per10 = len(cs) / dur * 10 if dur else 0
    energy = "high" if per10 >= 5 else "mid" if per10 >= 2 else "low"
    return {"duration": round(dur, 2), "cuts": len(cs), "cuts_per_10s": round(per10, 1), "avg_shot": round(shot, 2),
            "sound_share": round(speech, 2), "has_audio": vi["has_audio"], "fit_bpm": cand, "energy": energy}

def suggest(video, folder, mood="", use="organic", top=3, voice=False):
    lib_path = os.path.join(folder, "music_library.json")
    tracks = json.load(open(lib_path, encoding="utf-8"))["tracks"] if os.path.exists(lib_path) else scan(folder)
    a = analyze(video); a["voice"] = voice; want = [m.strip().lower() for m in mood.split(",") if m.strip()]
    out, skipped = [], []
    for t in tracks:
        if t["license"] != "commercial":
            skipped.append((t["file"], "licence is 'social': add it inside the app, it cannot go into the file" if t["license"] == "social"
                            else "licence not checked (unknown)"))
            continue
        if t["duration"] + 0.05 < a["duration"]:
            skipped.append((t["file"], f"only {t['duration']:.0f}s long")); continue
        why, score = [], 0.0
        if a["fit_bpm"] and t["bpm"]:
            best = min(a["fit_bpm"], key=lambda b: min(abs(t["bpm"] - b), abs(t["bpm"] * 2 - b), abs(t["bpm"] / 2 - b)))
            off = min(abs(t["bpm"] - best), abs(t["bpm"] * 2 - best), abs(t["bpm"] / 2 - best)) / best
            score += max(0, 3 - off * 20); why.append(f"{t['bpm']:.0f} bpm vs {best} that fits the cuts")
        else:
            why.append(f"{t['bpm']:.0f} bpm (no cuts to fit)")
        if t["energy"] == a["energy"]:
            score += 2; why.append(f"{t['energy']} energy matches the pace")
        elif a["voice"] and t["energy"] == "low":
            score += 1; why.append("calm bed under speech")
        hit = sorted(set(want) & set(t["tags"]))
        if hit:
            score += 2 * len(hit); why.append("mood: " + ", ".join(hit))
        out.append((score, t, why))
    out.sort(key=lambda x: -x[0])
    return a, out[:top], skipped, want

def music_entry(t, a, folder):
    talk = a.get("voice")
    return {"file": os.path.join(folder, t["file"]), "start": t.get("first_beat", 0.0), "volume": 0.45 if talk else 1.0}

def _sfx_file(sfx_dir, kind):
    if not os.path.isdir(sfx_dir):
        return None
    for f in sorted(os.listdir(sfx_dir)):
        if f.lower().endswith(AUDIO) and any(k in f.lower() for k in SFX_KINDS[kind]):
            return f
    return None

def sfx_plan(project_path):
    from build import load
    pj = load(project_path); base = os.path.dirname(os.path.abspath(project_path))
    sfx_dir = os.path.join(base, pj.get("sfx_dir", "."))
    shots = pj.get("shots", []); t, plan = 0.0, []
    have = [float(c["at"]) for c in pj.get("cues", [])]
    for i, s in enumerate(shots):
        d = float(s.get("dur", 0)); tr = s.get("transition")
        if i > 0:
            td = float(s.get("transition_dur", 0.4)) if tr else 0.0
            at = t - td
            plan.append((round(max(0, at - 0.08), 2), "transition" if tr else "cut", f"shot {i} -> {i + 1}" + (f" ({tr})" if tr else "")))
            t -= td
        t += d
    for k, c in enumerate(pj.get("cards", [])):
        if "lines" in c and float(c.get("from", 0)) > 0.2:
            plan.append((round(float(c["from"]), 2), "card", "card: " + " / ".join(c["lines"])[:30]))
    if shots:
        plan.append((round(max(0, t - float(shots[-1].get("dur", 0)) + 0.1), 2), "end", "last shot / end card"))
    plan.sort()
    out, last = [], -9
    for at, kind, why in plan:
        if at - last < 0.6 or any(abs(at - h) < 0.4 for h in have):      # not on top of another effect
            continue
        out.append({"at": at, "kind": kind, "why": why, "file": _sfx_file(sfx_dir, kind)}); last = at
    return pj, out, sfx_dir

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan"); p.add_argument("folder"); p.add_argument("--license", default="unknown", choices=LICENSES); p.add_argument("--tags", default="")
    p = sub.add_parser("analyze"); p.add_argument("video")
    p = sub.add_parser("suggest"); p.add_argument("video"); p.add_argument("--library", required=True); p.add_argument("--mood", default="")
    p.add_argument("--use", default="organic", choices=("ad", "organic")); p.add_argument("--top", type=int, default=3)
    p.add_argument("--voice", action="store_true", help="the video has a voiceover: prefer calmer music and set it quieter")
    p = sub.add_parser("sfx"); p.add_argument("project"); p.add_argument("--write", action="store_true")
    p = sub.add_parser("strip"); p.add_argument("project")
    a = ap.parse_args()
    if a.cmd == "scan":
        scan(a.folder, a.license, a.tags)
    elif a.cmd == "analyze":
        r = analyze(a.video)
        print(f"{r['duration']:.1f}s, {r['cuts']} cuts ({r['cuts_per_10s']} per 10 s, average shot {r['avg_shot']:.1f}s), "
              f"sound {r['sound_share'] * 100:.0f}% of the time (speech and music are not told apart)")
        print(f"pace: {r['energy']} energy; tempos that put cuts on beats: {', '.join(map(str, r['fit_bpm'])) or 'any (no cuts)'} bpm")
        print("mood is not measured: look at the frames and pass it to suggest with --mood")
    elif a.cmd == "suggest":
        an, best, skipped, want = suggest(a.video, a.library, a.mood, a.use, a.top, a.voice)
        print(f"video: {an['duration']:.1f}s, {an['cuts_per_10s']} cuts per 10 s, {'with voiceover' if an['voice'] else 'no voiceover'}, {an['energy']} energy"
              + (f", mood asked: {', '.join(want)}" if want else ", no mood given (ranked on tempo and energy only)"))
        for sc, t, why in best:
            print(f"  {sc:4.1f}  {t['file']}  [{t['license']}]  " + "; ".join(why))
        for f, why in skipped:
            print(f"  skip  {f}: {why}")
        if not best:
            print("no usable track: add licensed music to the library and set its licence to commercial")
            if a.use == "organic":
                print("for an organic post you can instead add a trending sound in the app: python3 scripts/music.py strip project.json")
            sys.exit(1)
        e = music_entry(best[0][1], an, a.library)
        print('add to the project:  "music": ' + json.dumps(e, ensure_ascii=False)
              + ('   (music dips under the voice automatically: "voice_duck")' if an["voice"] else ""))
        print("then: python3 scripts/beats.py --project project.json   to move the cuts onto the beats. Listen before publishing.")
    elif a.cmd == "sfx":
        pj, plan, sfx_dir = sfx_plan(a.project)
        if not plan:
            print("no sound effects to add (or the project already has cues at those times)"); return
        for c in plan:
            print(f"  {c['at']:6.2f}s  {c['kind']:10s} {c['file'] or 'NO FILE (' + '/'.join(SFX_KINDS[c['kind']][:2]) + ')':28s} {c['why']}")
        miss = sorted({c["kind"] for c in plan if not c["file"]})
        if miss:
            print(f"no file in {sfx_dir} for: {', '.join(miss)}. Add sounds named e.g. " + ", ".join(SFX_KINDS[m][0] + ".wav" for m in miss))
        if a.write:
            new = dict(pj); new["cues"] = sorted(pj.get("cues", []) + [{"file": c["file"], "at": c["at"], "volume": 0.6 if c["kind"] in ("cut", "transition") else 0.8}
                                                                    for c in plan if c["file"]], key=lambda c: c["at"])
            out = os.path.splitext(a.project)[0] + "_sfx.json"
            json.dump(new, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"wrote {out} ({len(new['cues'])} cues). Fewer is better: remove any that crowd the voice.")
    elif a.cmd == "strip":
        pj = json.load(open(a.project, encoding="utf-8"))
        had = pj.pop("music", None)
        stem, ext = os.path.splitext(pj.get("out", "out.mp4")); pj["out"] = stem + "_nomusic" + ext
        out = os.path.splitext(a.project)[0] + "_nomusic.json"
        json.dump(pj, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"wrote {out}" + ("" if had else " (the project had no music)") + f"; build it: python3 scripts/build.py {out}")
        print("In the app: add the trending sound, keep the original audio at 100% and set the music to about 15-25% when there is speech.")
        print("Trending sounds are often not available to business accounts or for ads: check in the app before planning around one.")

if __name__ == "__main__":
    main()
