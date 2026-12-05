#!/usr/bin/env python3
"""Plan and check the social post that goes with a finished video: caption, hashtags, title, cover, and the
things feeds reward in the video itself (a hook in the first seconds, captions for sound-off viewing, length).

  python3 scripts/post.py new  out.mp4 --platforms instagram,tiktok [--project project.json] [--cover cover.jpg] [--out post.json]
  python3 scripts/post.py check post.json
  python3 scripts/post.py write post.json [--out post.md]

`new` writes post.json with one entry per platform and the facts found in the project (its on-screen text and voice
lines), so the caption is written from what the user supplied. Fill `hook`, `body`, `cta`, `hashtags` and `keywords`
(plus `title` where the platform has one), then run `check`: it measures every limit in rules/platforms.json and the
video checks below, and exits 1 on a FAIL. `write` makes a copy-paste file with one section per platform.

Video checks (from the project file and the video):
  hook     on-screen text or a voice line starts within the first 1.5 s (viewers decide in the first seconds)
  sound    captions or on-screen text are present, so the video works with the sound off
  length   within the platform's maximum, and a note when it is over 60 s
  shape    9:16, and a cover image exists
Caption checks: length limits, the hook fits in the preview before "more", at least one keyword in the hook
(search inside the apps reads captions), one call to action, hashtag count, no links where they are not clickable.
These are platform limits and common practice, not a promise of reach. Platform rules change: see rules/platforms.json.
"""
import argparse, json, os, re, sys
from common import info

HERE = os.path.dirname(os.path.abspath(__file__))
PLATFORMS = os.path.join(HERE, "..", "rules", "platforms.json")
URL = re.compile(r"https?://|www\.", re.I)

def rules():
    with open(PLATFORMS, encoding="utf-8") as fh:
        return json.load(fh)

def project_facts(path):
    """On-screen text and voice lines from a project file, and when the first one starts."""
    from build import load
    pj = load(path)
    facts, starts = [], []
    for c in pj.get("cards", []):
        txt = " ".join(c.get("lines", [])) if isinstance(c.get("lines"), list) else c.get("text") or c.get("label") or ""
        txt = re.sub(r"\[\[|\]\]", "", txt).strip()
        if txt:
            facts.append(txt); starts.append(float(c.get("from", 0)))
    for v in pj.get("voice", []):
        if v.get("text"):
            facts.append(v["text"].strip()); starts.append(float(v.get("at", 0)))
    t = 0.0
    for s in pj.get("shots", []):
        if s.get("motion", {}).get("title"):
            facts.append(s["motion"]["title"]); starts.append(t)
        t += float(s.get("dur", 0))
    has_captions = bool(pj.get("captions")) or bool(pj.get("cards"))
    return facts, (min(starts) if starts else None), has_captions

def cmd_new(a):
    r = rules()
    names = [p.strip() for p in a.platforms.split(",") if p.strip()]
    bad = [n for n in names if n not in r or n.startswith("_") or n == "checked"]
    if bad:
        sys.exit(f"unknown platform: {', '.join(bad)} (choose from {', '.join(k for k in r if not k.startswith('_') and k != 'checked')})")
    post = {"video": os.path.abspath(a.video), "cover": os.path.abspath(a.cover) if a.cover else None,
            "project": os.path.abspath(a.project) if a.project else None, "facts": [], "posts": {}}
    if a.project:
        post["facts"] = project_facts(a.project)[0]
    for n in names:
        entry = {"hook": "", "body": "", "cta": "", "hashtags": [], "keywords": []}
        if r[n].get("title_max"):
            entry["title"] = ""
        post["posts"][n] = entry
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(post, fh, ensure_ascii=False, indent=2)
    print(f"wrote {a.out} for {', '.join(r[n]['label'] for n in names)}")
    if post["facts"]:
        print("facts from the project (write the caption from these and from what the user told you):")
        for f in post["facts"]:
            print("  - " + f)
    print("Fill hook (the first line), body, cta (one), hashtags and keywords, then run: post.py check " + a.out)

def caption(e):
    tags = " ".join(h if h.startswith("#") else "#" + h for h in e.get("hashtags", []))
    return "\n\n".join(x for x in (e.get("hook", "").strip(), e.get("body", "").strip(), e.get("cta", "").strip(), tags) if x)

def cmd_check(a):
    r = rules()
    with open(a.post, encoding="utf-8") as fh:
        post = json.load(fh)
    fails, warns = [], []
    vi = info(post["video"]) if post.get("video") and os.path.exists(post["video"]) else None
    if not vi:
        fails.append("video file not found: " + str(post.get("video")))
    first, has_text = None, None
    if post.get("project") and os.path.exists(post["project"]):
        _, first, has_text = project_facts(post["project"])
    if not post.get("cover") or not os.path.exists(post["cover"]):
        warns.append("no cover image: make one with scripts/cover.py and set `cover`")
    if vi:
        if vi["height"] <= vi["width"]:
            warns.append(f"the video is {vi['width']}x{vi['height']}: short-video feeds are 9:16 (vertical)")
        if first is None and post.get("project"):
            warns.append("no on-screen text or voice line found: add a hook in the first 1.5 s")
        elif first is not None and first > 1.5:
            warns.append(f"the first words appear at {first:.1f}s: put the hook on screen within 1.5 s")
        if has_text is False:
            warns.append("no captions or on-screen text: most people watch with the sound off")
        if vi["duration"] > 60:
            warns.append(f"the video is {vi['duration']:.0f}s long: short ads usually hold viewers better under 60 s")
    for n, e in post.get("posts", {}).items():
        pr = r.get(n)
        if not pr or n.startswith("_"):
            fails.append(f"{n}: unknown platform"); continue
        L = pr["label"]
        hook, cap, tags = e.get("hook", "").strip(), caption(e), e.get("hashtags", [])
        if not hook:
            fails.append(f"{L}: `hook` is empty: write the first line of the caption")
        if not e.get("cta", "").strip():
            warns.append(f"{L}: no call to action: say the one thing the viewer should do")
        elif len(re.findall(r"[.!?。！？]\s*\S", e["cta"].strip())) >= 1:
            warns.append(f"{L}: the call to action has more than one sentence: keep it to one action")
        if pr.get("caption_max") and len(cap) > pr["caption_max"]:
            fails.append(f"{L}: caption is {len(cap)} characters, over the {pr['caption_max']} limit")
        if pr.get("preview_chars") and len(hook) > pr["preview_chars"]:
            warns.append(f"{L}: the hook is {len(hook)} characters; only about {pr['preview_chars']} show before \"more\"")
        if pr.get("hashtags_max") is not None and len(tags) > pr["hashtags_max"]:
            fails.append(f"{L}: {len(tags)} hashtags, over the limit of {pr['hashtags_max']}" + (f" ({pr['hashtags_note']})" if pr.get("hashtags_note") else ""))
        elif len(tags) > 8:
            warns.append(f"{L}: {len(tags)} hashtags: a few specific ones work better than many broad ones")
        if len(set(t.lower().lstrip("#") for t in tags)) < len(tags):
            warns.append(f"{L}: a hashtag is repeated")
        kws = [k.lower() for k in e.get("keywords", []) if k.strip()]
        if not kws:
            warns.append(f"{L}: no `keywords`: name the words people would search for")
        elif not any(k in hook.lower() for k in kws):
            warns.append(f"{L}: none of the keywords is in the hook: search reads the start of the caption most")
        if pr.get("links_clickable") is False and URL.search(cap):
            warns.append(f"{L}: the caption has a link, which is not clickable there: point to the profile link instead")
        if pr.get("title_max"):
            title = e.get("title", "").strip()
            if not title:
                fails.append(f"{L}: `title` is empty")
            elif len(title) > pr["title_max"]:
                fails.append(f"{L}: title is {len(title)} characters, over the {pr['title_max']} limit")
        if vi and pr.get("max_seconds") and vi["duration"] > pr["max_seconds"]:
            fails.append(f"{L}: the video is {vi['duration']:.0f}s, over the {pr['max_seconds']} s maximum")
    for w in warns:
        print("  WARN " + w)
    for f in fails:
        print("  FAIL " + f)
    print(f"  result: {'OK' if not fails else 'FAILED'} ({len(warns)} warning{'s' if len(warns) != 1 else ''})  limits checked {r.get('checked')}")
    sys.exit(1 if fails else 0)

def cmd_write(a):
    r = rules()
    with open(a.post, encoding="utf-8") as fh:
        post = json.load(fh)
    out = [f"# Post copy\n\nVideo: {post.get('video')}\nCover: {post.get('cover') or '(none)'}\n"]
    for n, e in post.get("posts", {}).items():
        out.append(f"## {r.get(n, {}).get('label', n)}\n")
        if e.get("title"):
            out.append(f"Title: {e['title']}\n")
        out.append(caption(e) + "\n")
    path = a.out or os.path.splitext(a.post)[0] + ".md"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    print("wrote", path, "- review it before posting; nothing is published by this script.")

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new"); n.add_argument("video"); n.add_argument("--platforms", default="instagram")
    n.add_argument("--project"); n.add_argument("--cover"); n.add_argument("--out", default="post.json")
    c = sub.add_parser("check"); c.add_argument("post")
    w = sub.add_parser("write"); w.add_argument("post"); w.add_argument("--out")
    a = p.parse_args()
    {"new": cmd_new, "check": cmd_check, "write": cmd_write}[a.cmd](a)

if __name__ == "__main__":
    main()
