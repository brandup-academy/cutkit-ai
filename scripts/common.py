"""Shared helpers: locate ffmpeg, read media info, find a usable font."""
import os, re, shutil, subprocess, sys

def _use_private_env():
    """If the packages are missing here but the installer made CutKit its own environment (.venv), re-run in it."""
    try:
        import PIL, numpy  # noqa: F401
        return
    except ImportError:
        pass
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for py in (os.path.join(root, ".venv", "bin", "python"), os.path.join(root, ".venv", "Scripts", "python.exe")):
        if os.path.exists(py) and os.path.abspath(sys.executable) != os.path.abspath(py):
            os.execv(py, [py] + sys.argv)

_use_private_env()

# Windows consoles and pipes often default to a legacy code page; print Chinese text safely everywhere.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

def ffmpeg():
    p = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        sys.exit("ffmpeg not found. Install ffmpeg, or set FFMPEG=/path/to/ffmpeg, or `pip install imageio-ffmpeg`.")

def run(args):
    """Run ffmpeg quietly; raise with the error text if it fails."""
    r = subprocess.run([ffmpeg(), "-y", "-v", "error", "-nostdin"] + [str(a) for a in args],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("ffmpeg failed:\n" + r.stderr.strip()[-2000:])
    return r

def info(path):
    """Return dict(duration, width, height, fps, has_audio) parsed from `ffmpeg -i`."""
    if not os.path.exists(path):
        sys.exit(f"file not found: {path}")
    err = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-i", str(path)], capture_output=True, text=True).stderr
    d = {"duration": 0.0, "width": 0, "height": 0, "fps": 0.0, "has_audio": "Audio:" in err}
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    if m:
        d["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    if m:
        d["width"], d["height"] = int(m[1]), int(m[2])
    m = re.search(r"([\d.]+) fps", err)
    if m:
        d["fps"] = float(m[1])
    return d

_LATIN = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc",
          "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
          "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
_CJK = ["/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc", "/System/Library/Fonts/Supplemental/Songti.ttc",
        "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"]

def find_font(cjk=False):
    """Return the first system font that exists, or None (Pillow's built-in font is used then)."""
    for p in (_CJK if cjk else _LATIN):
        if os.path.exists(p):
            return p
    return None


# ---------- HyperFrames tools: Node.js (npx) and ffprobe ----------

def local_node_dir():
    """Where setup_video.py puts its own Node.js (official nodejs.org build) when the computer has none."""
    if os.name == "nt":
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "cutkit", "node")
    return os.path.join(os.path.expanduser("~"), ".cutkit", "node")


def find_npx():
    """npx on PATH, else the one in CutKit's own Node.js folder. Returns (npx path or None, folder to put on PATH or None)."""
    npx = shutil.which("npx")
    if npx:
        return npx, None
    d = local_node_dir()
    cand = os.path.join(d, "npx.cmd") if os.name == "nt" else os.path.join(d, "bin", "npx")
    if os.path.exists(cand):
        return cand, os.path.dirname(cand)
    return None, None


def ffprobe_ok(path):
    """True when `path` is a real ffprobe (HyperFrames asks it for JSON; stand-ins that only wrap ffmpeg fail this)."""
    try:
        r = subprocess.run([path, "-hide_banner", "-v", "error", "-print_format", "json", "-show_program_version"],
                           capture_output=True, text=True, timeout=20)
        return r.returncode == 0 and '"program_version"' in r.stdout
    except Exception:
        return False


def find_ffprobe():
    """FFPROBE from the environment, else ffprobe on PATH, else the usual Homebrew folders; only a working one counts."""
    for p in (os.environ.get("FFPROBE"), shutil.which("ffprobe"), "/opt/homebrew/bin/ffprobe", "/usr/local/bin/ffprobe"):
        if p and os.path.exists(p) and ffprobe_ok(p):
            return p
    return None

# ---------- API keys (MiniMax voice, WaveSpeed presenter) ----------
# A key is read from the environment first, then from the file that `scripts/keys.py` writes when the user pastes a key
# into their own terminal. Keys are never printed, logged or written anywhere else.

def keys_file():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "cutkit", "keys.env")

def read_keys_file(path=None):
    path = path or keys_file()
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
    return out

def get_key(name):
    """The value of NAME (e.g. MINIMAX_API_KEY) from the environment or the keys file; '' when not set."""
    v = os.environ.get(name, "").strip()
    return v or read_keys_file().get(name, "")
