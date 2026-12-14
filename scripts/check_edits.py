#!/usr/bin/env python3
"""Check the edits (检查视频修改): a local page with one button per change in a new version of a video.

  python3 scripts/check_edits.py new.mp4 --changes changes.txt
  python3 scripts/check_edits.py new.mp4 --at "0:12 | price card said 20 | now says 25" --at "0:30 the end card stays 1 s longer"
  python3 scripts/check_edits.py new.mp4 --changes changes.txt --before old.mp4     also a "before" button per change

One change per row, in plain words:   TIME | what it was | what it is now | OLD TIME
TIME is where the change is in the NEW video (cuts shift everything after them): seconds (48.3), m:ss or h:mm:ss.
"what it was" and OLD TIME (the same moment in the --before video) are optional; "TIME what changed" also works.
The agent that made the edits writes this list: the viewer never looks up times. Lines starting with # are skipped.

Each button starts --lead seconds early (default 0.5). Open the printed address; Ctrl+C stops it.
Only this computer can open the page (127.0.0.1). It serves these videos only and nothing is uploaded or changed.
check.py measures a video; this is the person watching and listening after it.
"""
import argparse, html, http.server, mimetypes, os, re, sys

CSS = """body{margin:0;background:#12181c;color:#fff;font:16px/1.5 system-ui,sans-serif;padding:16px}
main{max-width:960px;margin:auto}h1{font-size:18px;margin:0;overflow-wrap:anywhere}p{margin:4px 0 12px;color:#b8c4ca}
video{width:100%;max-height:60vh;display:block;background:#000}
.row{display:flex;gap:8px;margin:8px 0}button{padding:12px;border:1px solid #56646c;border-radius:8px;background:#202a30;
color:#fff;font:inherit;cursor:pointer}button:hover,button:focus-visible{border-color:#ffe600}
.now{display:flex;gap:12px;flex:1;text-align:left}b{color:#ffe600;min-width:3.5em}s{color:#b8c4ca}"""
JS = """const v=document.querySelector('video'),say=document.querySelector('p');
document.querySelectorAll('button').forEach(b=>b.onclick=()=>{const go=()=>{v.currentTime=+b.dataset.t;v.play()};
say.textContent=b.dataset.src==='/before'?'Playing: BEFORE (old version) 改前':'Playing: NOW (new version) 改后';
if(v.getAttribute('src')===b.dataset.src){go()}else{v.addEventListener('loadedmetadata',go,{once:true});v.src=b.dataset.src}})"""
TITLE = "Check the edits · 检查视频修改"

def seconds(t):
    """'48.3', '0:48', '1:02:03' or '00:00:48,300' as seconds."""
    if not re.fullmatch(r"(\d+:){0,2}\d+([.,]\d+)?", t):
        raise ValueError(f"not a time: {t!r} (use 48.3, 0:48 or 1:02:03)")
    out = 0.0
    for part in t.replace(",", ".").split(":"):
        out = out * 60 + float(part)
    return out

def clock(s):
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"

def change(row):
    """'TIME | was | now | OLD TIME' (or 'TIME what changed') as (seconds, was, now, old seconds or None)."""
    m = re.match(r"\s*([^\s|]+)\s*(.*)$", row.strip())
    if not m:
        raise ValueError(f"no time at the start of this change: {row.strip()!r}")
    t, rest = seconds(m[1]), m[2].strip()
    parts = [x.strip() for x in rest[1:].split("|")] if rest.startswith("|") else [x.strip() for x in rest.split("|")]
    if len(parts) > 3 or not any(parts[:2]):
        raise ValueError(f"write each change as TIME | what it was | what it is now | OLD TIME, not {row.strip()!r}")
    was, now = (parts[0], parts[1]) if len(parts) > 1 else ("", parts[0])
    old = seconds(parts[2]) if len(parts) > 2 and parts[2] else None
    return t, was, now, old

def check_times(changes, duration, before_duration=None):
    """A time past the end almost always means it was read from the old version: say so."""
    for t, _, now, old in changes:
        if t > duration:
            raise ValueError(f"{clock(t)} ({now}) is past the end of the new video ({clock(duration)} long): "
                             "use the time in the NEW version")
        if old is not None and before_duration is not None and old > before_duration:
            raise ValueError(f"old time {clock(old)} ({now}) is past the end of the --before video ({clock(before_duration)} long)")

def page(name, changes, lead, before=False):
    def button(kind, src, t, inside):
        return f'<button class="{kind}" data-src="{src}" data-t="{max(0.0, t - lead):.2f}">{inside}</button>'
    rows = []
    for t, was, now, old in changes:
        text = (f"<s>{html.escape(was)}</s> → " if was else "") + html.escape(now)
        row = button("now", "/video", t, f"<b>{clock(t)}</b><span>{text}</span>")
        if before and old is not None:
            row += button("before", "/before", old, "Before 改前")
        rows.append(f'<div class="row">{row}</div>')
    rows.append(f'<div class="row">{button("now", "/video", 0, "<b>0:00</b><span>Play the new version from the start</span>")}</div>')
    return (f'<!doctype html><html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{TITLE}</title>'
            f'<style>{CSS}</style><main><h1>{TITLE}</h1><p>{html.escape(name)} · {len(changes)} changes · press one to watch it</p>'
            f'<video controls preload="auto" src="/video"></video>{"".join(rows)}</main><script>{JS}</script></html>').encode("utf-8")

def byte_range(header, size):
    """(first, last) for a Range header, None for the whole file, False if it cannot be served."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header or "")
    if not m or not (m[1] or m[2]):
        return None
    if not m[1]:
        return (max(0, size - int(m[2])), size - 1) if int(m[2]) and size else False
    a, z = int(m[1]), min(int(m[2]) if m[2] else size - 1, size - 1)
    return (a, z) if a <= z else False

def server(video, changes, lead=0.5, port=0, before=None):
    body = page(os.path.basename(video), changes, lead, bool(before))
    files = {"/video": video, **({"/before": before} if before else {})}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def head(self, code, kind, length, extra=()):
            self.send_response(code)
            for k, v in [("Content-Type", kind), ("Content-Length", str(length)), ("Cache-Control", "no-store"), *extra]:
                self.send_header(k, v)
            self.end_headers()

        def do_GET(self):
            if self.path == "/":
                self.head(200, "text/html; charset=utf-8", len(body))
                self.wfile.write(body)
                return
            video = files.get(self.path)
            if not video:
                self.send_error(404)
                return
            kind = mimetypes.guess_type(video)[0] or "video/mp4"
            # Browsers only let the viewer jump in a video when the server answers Range requests.
            with open(video, "rb") as f:
                size = os.fstat(f.fileno()).st_size
                r = byte_range(self.headers.get("Range"), size)
                if r is False:
                    self.head(416, kind, 0, [("Content-Range", f"bytes */{size}")])
                    return
                a, z = r or (0, size - 1)
                extra = [("Accept-Ranges", "bytes")] + ([("Content-Range", f"bytes {a}-{z}/{size}")] if r else [])
                self.head(206 if r else 200, kind, z - a + 1, extra)
                f.seek(a)
                left = z - a + 1
                try:
                    while left:
                        chunk = f.read(min(left, 1 << 18))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass  # the viewer jumped or closed the page

    return http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="the NEW version")
    ap.add_argument("--changes", help="file with one change per row")
    ap.add_argument("--at", action="append", default=[], metavar='"TIME | WAS | NOW"')
    ap.add_argument("--before", help="the old version, for a before button on rows that give OLD TIME")
    ap.add_argument("--lead", type=float, default=0.5)
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    for path in (a.video, a.before):
        if path and not os.path.isfile(path):
            sys.exit(f"No such video: {path}")
    try:
        rows = list(a.at)
        if a.changes:
            with open(a.changes, encoding="utf-8-sig") as f:
                rows += [r for r in f if r.strip() and not r.lstrip().startswith("#")]
        changes = sorted((change(r) for r in rows), key=lambda c: c[0])
        if not changes:
            sys.exit("no changes to check: give --changes FILE or --at \"TIME | what it was | what it is now\"")
        from common import info
        check_times(changes, info(a.video)["duration"], info(a.before)["duration"] if a.before else None)
    except (OSError, ValueError) as e:
        sys.exit(str(e))
    if a.before and not any(c[3] is not None for c in changes):
        print("note: no row gives an OLD TIME, so there are no before buttons")
    try:
        s = server(a.video, changes, a.lead, a.port, a.before)
    except OSError as e:
        sys.exit(f"Port {a.port} is not available ({e.strerror}); try --port {a.port + 1}")
    print(f"Open http://127.0.0.1:{s.server_address[1]}/  ({len(changes)} changes). Ctrl+C stops it.", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
