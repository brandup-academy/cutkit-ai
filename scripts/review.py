#!/usr/bin/env python3
"""Review after posting: turn the numbers of published videos into "what to change in the next one".

  python3 scripts/review.py template stats.csv             # write an empty stats sheet with the right columns
  python3 scripts/review.py report stats.csv [--out review.md] [--last 30]
  python3 scripts/review.py next review.md                 # print the three changes to apply to the next video

The script reads no platform and never signs in: copy the numbers from the app's insights (Instagram, TikTok, YouTube,
WeChat Channels) into stats.csv, one row per video, 48 hours or more after posting. Columns:
  video, posted (YYYY-MM-DD), platform, views, likes, comments, shares, saves, follows,
  completion (% who watched to the end), swipe (% who left in the first seconds; Instagram "skip rate")
Only video and views are needed; empty cells are skipped.

`report` writes review.md: each video's rates against health lines, the best and worst video and how far apart they
are, what the account grows on, and a closing "Next video" part with three changes to fill in. Write them as edits you
can make in the script, hook, cut or title, each naming the stage it changes. Before planning the next video, run
`next` and apply them: that closes the loop from posting back to the next idea.

Health lines are starting points taken from a WeChat Channels course (checked Dec 2026), not platform rules: compare
the account with itself over time more than with these numbers. Rates matter more than views: a post with 500 views
and 4% shares is a better model than one with 5,000 views and 0.3%.
"""
import argparse, csv, os, re, sys
from datetime import date

COLS = ["video", "posted", "platform", "views", "likes", "comments", "shares", "saves", "follows", "completion", "swipe"]
# name, how it is computed, healthy when, what it means when it is not
LINES = [
    ("completion", "completion %", lambda v: 25 <= v, "25-35% or more", "viewers leave in the middle: too long, or a stretch with nothing new"),
    ("swipe", "swipe %", lambda v: v < 30, "under 30%", "the first 3 seconds do not hold: change the hook"),
    ("share rate", "shares / views", lambda v: v >= 1.5, "1.5-3%", "no reason to send it to someone"),
    ("save rate", "saves / views", lambda v: v > 2, "over 2%", "useful, but not worth keeping"),
    ("follows / 1000 views", "follows per 1,000 views", lambda v: v > 3, "over 3", "people like the video but not the account"),
]


def num(x):
    x = (x or "").strip().replace(",", "").replace("%", "")
    if not x:
        return None
    try:
        return float(x)
    except ValueError:
        sys.exit(f"not a number in stats.csv: {x!r}")


def load(path, last=None):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if (r.get("video") or "").strip()]
    if not rows:
        sys.exit(f"{path} has no videos: one row per video, at least the columns video and views")
    out = []
    for r in rows:
        v = {k: num(r.get(k)) for k in COLS[3:]}
        if not v["views"]:
            print(f"note: {r['video']} has no views: skipped")
            continue
        v.update(video=r["video"].strip(), posted=(r.get("posted") or "").strip(), platform=(r.get("platform") or "").strip())
        out.append(v)
    out.sort(key=lambda v: v["posted"])
    return out[-last:] if last else out


def rates(v):
    per = lambda k, scale=100: (v[k] / v["views"] * scale) if v.get(k) is not None else None
    return {"completion": v.get("completion"), "swipe": v.get("swipe"), "share rate": per("shares"),
            "save rate": per("saves"), "follows / 1000 views": per("follows", 1000),
            "shares / likes": (v["shares"] / v["likes"]) if v.get("shares") is not None and v.get("likes") else None}


def fmt(name, x):
    if x is None:
        return "-"
    return f"{x:.2f}" if name == "shares / likes" else f"{x:.1f}" + ("" if name.startswith("follows") else "%")


def report(rows):
    R = [(v, rates(v)) for v in rows]
    names = [n for n, *_ in LINES] + ["shares / likes"]
    md = [f"# Review: {len(rows)} videos ({rows[0]['posted'] or '?'} to {rows[-1]['posted'] or '?'})", "",
          f"Written by `scripts/review.py` on {date.today().isoformat()} from numbers typed into the stats sheet. "
          "Health lines are starting points, not platform rules.", "",
          "| video | views | " + " | ".join(names) + " |", "|" + "---|" * (len(names) + 2)]
    for v, r in R:
        cells = []
        for n, _, ok, *_ in LINES:
            x = r[n]
            cells.append(fmt(n, x) + ("" if x is None or ok(x) else " ⚠"))
        cells.append(fmt("shares / likes", r["shares / likes"]))
        md.append(f"| {v['video']} | {v['views']:,.0f} | " + " | ".join(cells) + " |")
    hi = max(rows, key=lambda v: v["views"]); lo = min(rows, key=lambda v: v["views"])
    md += ["", "## What the numbers say", "",
           f"- Most viewed: {hi['video']} ({hi['views']:,.0f}); least: {lo['video']} ({lo['views']:,.0f})"
           + (f", {hi['views'] / lo['views']:.0f}x apart. Same account and process: the gap is mostly the topic." if len(rows) > 1 and lo["views"] else "")]
    for n, label, ok, healthy, meaning in LINES:
        vals = [(v, r[n]) for v, r in R if r[n] is not None]
        if not vals:
            continue
        avg = sum(x for _, x in vals) / len(vals)
        best = max(vals, key=lambda t: t[1]) if n != "swipe" else min(vals, key=lambda t: t[1])
        state = "healthy" if ok(avg) else f"below the line: {meaning}"
        md.append(f"- {label}: average {fmt(n, avg)} (healthy {healthy}), {state}; best {best[0]['video']} {fmt(n, best[1])}")
    sl = [(v, r["shares / likes"]) for v, r in R if r["shares / likes"] is not None]
    if sl:
        top = max(sl, key=lambda t: t[1])
        md.append(f"- Shares / likes: highest {top[0]['video']} {top[1]:.2f}" + (": it spread by forwarding; study why someone would send it" if top[1] > 1 else ""))
    drivers = []
    for n, label, ok, *_ in LINES:
        vals = [r[n] for _, r in R if r[n] is not None]
        if vals and ok(sum(vals) / len(vals)):
            drivers.append(label)
    md += [f"- The account grows on: {', '.join(drivers) if drivers else 'nothing yet above its health line'}"
           " (decide from the table, not from views alone)", "",
           "## Next video: change these 3", "",
           "Fill in from the table above. Each one is an edit you can make, and names the stage it changes:",
           "topic, script, hook, cut, captions, cover or title. Example: `1. [script] keep it under 40 s: completion falls after 30 s`.", "",
           "1. [stage] ", "2. [stage] ", "3. [stage] ", ""]
    return "\n".join(md)


NEXT = re.compile(r"^##\s*Next video", re.I)


def next_changes(path):
    if os.path.isdir(path):
        path = os.path.join(path, "review.md")
    if not os.path.exists(path):
        sys.exit(f"no review yet: {path}")
    lines = open(path, encoding="utf-8").read().splitlines()
    start = next((i for i, x in enumerate(lines) if NEXT.match(x)), None)
    if start is None:
        sys.exit(f"{path} has no 'Next video' part")
    items = [x.strip() for x in lines[start + 1:] if re.match(r"^\s*\d+\.", x)]
    filled = [x for x in items if re.sub(r"^\d+\.\s*(\[stage\])?\s*", "", x).strip()]
    if not filled:
        sys.exit(f"the three changes in {path} are not filled in yet")
    return filled


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("template"); t.add_argument("csv")
    r = sub.add_parser("report"); r.add_argument("csv"); r.add_argument("--out"); r.add_argument("--last", type=int, help="only the newest N videos")
    n = sub.add_parser("next"); n.add_argument("review", help="review.md, or the folder that holds it")
    a = p.parse_args()
    if a.cmd == "template":
        if os.path.exists(a.csv):
            sys.exit(f"{a.csv} already exists: not overwritten")
        with open(a.csv, "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerow(COLS)
        print(f"wrote {a.csv}: one row per posted video; completion and swipe are percentages from the app's insights")
    elif a.cmd == "report":
        rows = load(a.csv, a.last)
        if not rows:
            sys.exit("no video with views to review")
        out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.csv)), "review.md")
        if os.path.exists(out) and next_filled(out):
            keep = out[:-3] + f"_{date.today().isoformat()}.md"
            os.replace(out, keep)
            print(f"the previous review is kept as {keep}")
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(report(rows))
        print(f"wrote {out}: read the table, then fill in the three changes at the end")
    else:
        for x in next_changes(a.review):
            print(x)


def next_filled(path):
    try:
        return bool(next_changes(path))
    except SystemExit:
        return False


if __name__ == "__main__":
    main()
