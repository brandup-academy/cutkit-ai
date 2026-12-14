#!/usr/bin/env python3
"""Open a finished video on a local page with one button per moment to check, so a person can watch and listen before it ships.

  python3 scripts/listen.py video.mp4 --at "0:03 the opening line" --at "0:12 the price on the end card"
  python3 scripts/listen.py video.mp4 --points points.txt     one moment per row: TIME then what should be heard
  python3 scripts/listen.py video.mp4 --srt video.srt         one button per subtitle line

TIME is seconds (48.3), m:ss (0:48) or h:mm:ss. Each button starts --lead seconds early (default 0.5).
The page also plays the whole video from the start. Open the printed address; Ctrl+C stops it.
Only this computer can open the page (127.0.0.1). It serves this one video and nothing is uploaded or changed.
check.py measures a video; this is the human listen that comes after it.
"""
import argparse, html, http.server, mimetypes, os, re, sys

CSS = """body{margin:0;background:#12181c;color:#fff;font:16px/1.5 system-ui,sans-serif;padding:16px}
main{max-width:960px;margin:auto}h1{font-size:18px;margin:0 0 12px;overflow-wrap:anywhere}
video{width:100%;max-height:70vh;display:block;background:#000}
button{display:flex;gap:12px;width:100%;text-align:left;margin:8px 0;padding:12px;border:1px solid #56646c;border-radius:8px;
background:#202a30;color:#fff;font:inherit;cursor:pointer}button:hover,button:focus-visible{border-color:#ffe600}
b{color:#ffe600;min-width:3.5em}"""
JS = """const v=document.querySelector('video');document.querySelectorAll('button').forEach(b=>b.onclick=()=>
{v.currentTime=+b.dataset.t;v.play()})"""

def seconds(t):
    """'48.3', '0:48' or '1:02:03' as seconds; SRT's '00:00:48,300' too."""
    if not re.fullmatch(r"(\d+:){0,2}\d+([.,]\d+)?", t):
        raise ValueError(f"not a time: {t!r} (use 48.3, 0:48 or 1:02:03)")
    out = 0.0
    for part in t.replace(",", ".").split(":"):
        out = out * 60 + float(part)
    return out

def clock(s):
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"

def point(row):
    t, _, text = row.strip().partition(" ")
    return seconds(t), text.strip()

def srt_points(path):
    with open(path, encoding="utf-8-sig") as f:
        blocks = re.split(r"\n\s*\n", f.read().replace("\r\n", "\n"))
    out = []
    for b in blocks:
        m = re.search(r"([\d:,.]+)\s*-->.*\n([\s\S]+)", b)
        if m:
            out.append((seconds(m[1]), " ".join(re.sub(r"<[^>]+>", "", m[2]).split())))
    return out

def page(name, points, lead):
    rows = [(max(0.0, t - lead), clock(t), text) for t, text in points] + [(0.0, "0:00", "Play from the start")]
    btn = "".join(f'<button data-t="{a:.2f}"><b>{c}</b><span>{html.escape(x)}</span></button>' for a, c, x in rows)
    n = html.escape(name)
    return (f'<!doctype html><html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{n}</title>'
            f'<style>{CSS}</style><main><h1>{n}</h1><video controls preload="auto" src="/video"></video>{btn}</main>'
            f'<script>{JS}</script></html>').encode("utf-8")

def byte_range(header, size):
    """(first, last) for a Range header, None for the whole file, False if it cannot be served."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header or "")
    if not m or not (m[1] or m[2]):
        return None
    if not m[1]:
        return (max(0, size - int(m[2])), size - 1) if int(m[2]) and size else False
    a, z = int(m[1]), min(int(m[2]) if m[2] else size - 1, size - 1)
    return (a, z) if a <= z else False

def server(video, points, lead=0.5, port=0):
    body, kind = page(os.path.basename(video), points, lead), mimetypes.guess_type(video)[0] or "video/mp4"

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
            if self.path != "/video":
                self.send_error(404)
                return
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
    ap.add_argument("video")
    ap.add_argument("--at", action="append", default=[], metavar='"TIME TEXT"')
    ap.add_argument("--points")
    ap.add_argument("--srt")
    ap.add_argument("--lead", type=float, default=0.5)
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    if not os.path.isfile(a.video):
        sys.exit(f"No such video: {a.video}")
    try:
        points = [point(r) for r in a.at]
        if a.points:
            with open(a.points, encoding="utf-8-sig") as f:
                points += [point(r) for r in f if r.strip()]
        if a.srt:
            points += srt_points(a.srt)
    except (OSError, ValueError) as e:
        sys.exit(str(e))
    try:
        s = server(a.video, sorted(points), a.lead, a.port)
    except OSError as e:
        sys.exit(f"Port {a.port} is not available ({e.strerror}); try --port {a.port + 1}")
    print(f"Open http://127.0.0.1:{s.server_address[1]}/  ({len(points)} moments). Ctrl+C stops it.", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass

if __name__ == "__main__":
    main()
