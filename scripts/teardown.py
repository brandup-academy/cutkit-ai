#!/usr/bin/env python3
"""Reference teardown: take apart a video the user likes and write style.md, which later edits follow.

  python3 scripts/teardown.py ref.mp4 [--out ref_teardown/] [--lang zh] [--no-speech]
                                [--likes 134 --shares 338 --views 9000 --saves 40 --comments 12] [--hook-at 6.0]

Writes into the output folder:
  frames_first3s.jpg  the first 3 seconds at 4 frames per second, labelled (the hook is decided here)
  frames_all.jpg      the whole video at 1 frame per second (2 for videos under 20 s), labelled
  transcript.txt      every spoken phrase with its start time (speech recognition, needs faster-whisper)
  style.md            measured facts plus a part to fill in by looking at the frames

Measured from the file: length, size, frames per second, every hard cut (cuts hidden by a transition or a small
punch-in can be missed: check the frame sheet) and cuts per 10 s, average shot length, when the
first word is spoken, speaking pace, loudness. Not measurable by this script and left for you (the assistant) to fill
in from the frame sheets, marked as such in style.md: caption size, position, colour and characters per line, the hook
type, B-roll timing, colour grade, music style. Speech recognition hears words, not tone or music: anything about
sound beyond loudness and pace is a guess, and style.md says so. Never copy the reference's footage, music or logos.

Why it spread: the script cannot see a post's numbers. Type the counts shown under the post (--likes, --shares, and
--views/--saves/--comments if shown) and style.md gets the share-to-like ratio: about 0.1-0.3 is a normal post carried by
the feed; above 1 it spread because people sent it on, so every line must give a reason to forward it. Where the hook
lands: style.md gives the first word and first cut as a share of the length; once you have found the hook line in the
transcript, pass its time with --hook-at (a hook at 30% of a 21 s clip still works, the same hook at 76% is wasted).
"""
import argparse, os, shutil, sys, tempfile
from common import info, run

def sheet(video, out, t0, t1, fps, cols=6, height=300):
    from PIL import Image, ImageDraw
    from make_card import _load
    from common import find_font
    import glob
    td = tempfile.mkdtemp(prefix="td_")
    try:
        run(["-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", video, "-vf", f"fps={fps},scale=-2:{height}", os.path.join(td, "%05d.png")])
        frames = sorted(glob.glob(os.path.join(td, "*.png")))
        if not frames:
            return 0
        w, h = Image.open(frames[0]).size; pad = 6; rows = (len(frames) + cols - 1) // cols
        im = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + pad) + pad), (24, 24, 24)); d = ImageDraw.Draw(im)
        font = _load(find_font(), max(14, height // 10))
        for k, f in enumerate(frames):
            x, y = pad + (k % cols) * (w + pad), pad + (k // cols) * (h + pad)
            im.paste(Image.open(f).convert("RGB"), (x, y))
            t = t0 + k / fps; lab = f"{int(t // 60)}:{t % 60:04.1f}"
            d.rectangle((x, y, x + font.getlength(lab) + 10, y + font.size + 8), fill=(0, 0, 0)); d.text((x + 5, y + 3), lab, font=font, fill=(255, 230, 0))
        im.save(out, quality=85)
        return len(frames)
    finally:
        shutil.rmtree(td, ignore_errors=True)

def pct(t, dur):
    return f"{t:.1f} s ({t / dur:.0%} of the video)"

def engagement_md(a, dur, first_word, cs):
    """Why it spread (from counts the user typed) and where the hook lands, as a share of the length."""
    out = "\n## Why it spread and where the hook lands\n"
    if a.likes and a.shares is not None:
        r = a.shares / a.likes
        kind = ("spread by forwarding: people sent it to someone; every line must give a reason to forward it" if r > 1 else
                "between feed and forwarding" if r > 0.3 else "a normal post carried by the feed")
        out += f"- Shares / likes: {a.shares} / {a.likes} = {r:.2f}: {kind} (typed in from the post, not measured)\n"
    else:
        out += "- Shares / likes: not given (pass --likes and --shares from the post: above 1 means it spread by forwarding)\n"
    if a.views:
        for k in ("likes", "shares", "saves", "comments"):
            v = getattr(a, k)
            if v is not None:
                out += f"- {k.capitalize()} per view: {v / a.views:.1%}\n"
    if first_word is not None:
        out += f"- First word at {pct(first_word, dur)}\n"
    if cs:
        out += f"- First cut at {pct(cs[0], dur)}\n"
    if a.hook_at is not None:
        late = a.hook_at / dur > 0.5
        out += f"- Hook at {pct(a.hook_at, dur)} (given with --hook-at)" + ("  (late: in the back half, many viewers are gone before it)" if late else "") + "\n"
        out += ("- Our edit: do not copy this timing; bring our hook into the first third of the video\n" if late else
                f"- Our edit: land our hook by {a.hook_at:.1f} s, no later than {a.hook_at / dur:.0%} into the video\n")
    else:
        out += "- Hook at: (fill in from transcript.txt: the time of the line that makes people stay, and its share of the length)\n"
    return out

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("--out"); p.add_argument("--lang"); p.add_argument("--model", default="small")
    p.add_argument("--no-speech", action="store_true", help="skip speech recognition")
    for k in ("views", "likes", "shares", "saves", "comments"):
        p.add_argument(f"--{k}", type=int, help=f"{k} shown under the post (typed in by you)")
    p.add_argument("--hook-at", type=float, help="seconds at which the hook line is spoken or shown")
    a = p.parse_args()
    from check import cuts, lufs
    vi = info(a.video); dur = vi["duration"]
    if dur <= 0:
        sys.exit("could not read the video")
    out = a.out or os.path.splitext(a.video)[0] + "_teardown"
    os.makedirs(out, exist_ok=True)
    n3 = sheet(a.video, os.path.join(out, "frames_first3s.jpg"), 0, min(3.0, dur), 4)
    nall = sheet(a.video, os.path.join(out, "frames_all.jpg"), 0, dur, 2 if dur < 20 else 1, cols=8, height=240)
    cs = cuts(a.video, 0.15)
    shots = [b - a_ for a_, b in zip([0.0] + cs, cs + [dur])]
    per10 = [sum(1 for c in cs if k <= c < k + 10) for k in range(0, int(dur) + 1, 10)] if dur >= 10 else [len(cs)]
    lu = lufs(a.video) if vi["has_audio"] else None
    words, lang = [], None
    if vi["has_audio"] and not a.no_speech:
        try:
            from captions import transcribe, chunk
            words, lang = transcribe(a.video, a.model, a.lang)
        except SystemExit:
            print("note: faster-whisper is not installed: no transcript")
    lines = []
    if words:
        from captions import chunk
        for g in chunk(words):
            lines.append((g[0][1], "".join(w[0] for w in g).strip()))
        with open(os.path.join(out, "transcript.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(f"{t:6.2f}  {s}" for t, s in lines) + "\n")
    first_word = words[0][1] if words else None
    spoken = sum(w[2] - w[1] for w in words)
    import re
    n_units = sum(len(re.findall(r"[㐀-鿿]", w[0])) or (1 if w[0].strip() else 0) for w in words)
    pace = n_units / spoken if spoken > 1 else None
    hook = " ".join(s for t, s in lines if t < 3.0) or "(no speech in the first 3 s)"
    md = f"""# Style reference: {os.path.basename(a.video)}

Taken apart by `scripts/teardown.py`. Later edits follow this file. **Measured** lines come from the file itself;
**look and fill in** lines must be completed from `frames_first3s.jpg` and `frames_all.jpg`, and stay marked as a reading
of the frames. Sound beyond loudness and pace was not heard: tone, music style and sound effects are guesses.

## Measured
- Length {dur:.1f} s, {vi['width']}x{vi['height']}, {vi['fps']:g} fps, {'with' if vi['has_audio'] else 'no'} sound
- Hard cuts: {len(cs)} ({', '.join(f'{c:.1f}' for c in cs[:30])}{' ...' if len(cs) > 30 else ''})
- Cuts per 10 s: {', '.join(map(str, per10))}; average shot {sum(shots) / len(shots):.1f} s, shortest {min(shots):.1f} s, longest {max(shots):.1f} s
- First cut at {cs[0]:.1f} s{'' if cs else ''}
""" if cs else f"""# Style reference: {os.path.basename(a.video)}

Taken apart by `scripts/teardown.py`. Later edits follow this file. **Measured** lines come from the file itself;
**look and fill in** lines must be completed from `frames_first3s.jpg` and `frames_all.jpg`, and stay marked as a reading
of the frames. Sound beyond loudness and pace was not heard: tone, music style and sound effects are guesses.

## Measured
- Length {dur:.1f} s, {vi['width']}x{vi['height']}, {vi['fps']:g} fps, {'with' if vi['has_audio'] else 'no'} sound
- Hard cuts: none found (one continuous shot, or cuts hidden by transitions)
"""
    md += f"""- Loudness: {f'{lu[0]:.1f} LUFS, peak {lu[1]:.1f} dBTP' if lu else 'no sound'}
- Speech: {f'first word at {first_word:.2f} s; language {lang}; about {pace:.1f} words (or Chinese characters) per second while speaking' if words else 'no transcript'}
- Words in the first 3 s: {hook}

## Look and fill in (from the frame sheets)
- Hook type (pick one and say why): question / bold claim / number / result first / pain point / pattern interrupt / curiosity gap / demo
- What is on screen in the first second:
- Captions: size (share of frame height), position (% from top), colour and outline, characters per line, word-by-word or whole lines:
- Title or keyword text: size, position, font style:
- B-roll / cutaways: when they come in (times), how long they stay, what they show:
- Speaker framing: close-up / waist / cut-out over background; punch-ins on cuts (yes/no):
- Colour and light:
- End: call to action wording, end card (yes/no), how long it holds:
- Music and sound (GUESS, not heard): energy, effects on cuts:

## Rules for our edit (fill in, then follow)
- Cut pace: about {(len(cs) / dur * 10) if cs else 0:.1f} cuts per 10 s
- First words within {first_word:.1f} s
""" if words else f"""
## Look and fill in (from the frame sheets)
- Hook type (pick one and say why): question / bold claim / number / result first / pain point / pattern interrupt / curiosity gap / demo
- What is on screen in the first second:
- Captions: size, position, colour and outline, characters per line:
- B-roll / cutaways: when they come in, how long they stay:
- Colour and light:
- End: call to action wording, end card:
- Music and sound (GUESS, not heard):

## Rules for our edit (fill in, then follow)
- Cut pace: about {(len(cs) / dur * 10) if cs else 0:.1f} cuts per 10 s
"""
    md += "- Captions: (copy the measured look above into card settings: font_size, y, line_gap, stroke)\n- Use our own footage, music and brand: copy the structure, never the content.\n"
    md += engagement_md(a, dur, first_word, cs)
    with open(os.path.join(out, "style.md"), "w", encoding="utf-8") as fh:
        fh.write(md)
    print(f"teardown of {os.path.basename(a.video)} -> {out}/")
    print(f"  {len(cs)} cuts ({', '.join(map(str, per10))} per 10 s), first words at {first_word:.2f}s" if words else f"  {len(cs)} cuts, no transcript")
    print(f"  frames_first3s.jpg ({n3} frames), frames_all.jpg ({nall}), style.md" + (", transcript.txt" if words else ""))
    print("Now look at both frame sheets and fill in the 'Look and fill in' part of style.md; keep it marked as read from frames.")

if __name__ == "__main__":
    main()
