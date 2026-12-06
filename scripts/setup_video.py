#!/usr/bin/env python3
"""Get this computer ready for the HyperFrames parts of CutKit (Reels, poster covers, motion titles).

  python3 scripts/setup_video.py             # report what is ready and what is missing (changes nothing)
  python3 scripts/setup_video.py --install   # install what is missing, then report

HyperFrames needs three things:
  Node.js 22+   if there is none (or it is older), --install downloads the official build from nodejs.org, checks it
                against nodejs.org's SHA-256 list, and unpacks it into your own folder (~/.cutkit/node, or
                %LOCALAPPDATA%\\cutkit\\node on Windows). No administrator rights; nothing else on the computer changes.
  ffprobe       part of a full FFmpeg install. --install uses the computer's own package manager when it has one
                (Homebrew on a Mac, winget on Windows). Otherwise it prints the one command to run. CutKit never downloads
                FFmpeg programs from other websites.
  HyperFrames   the renderer itself (Apache-2.0), fetched once with npx at the version CutKit is tested with, so the first
                Reel does not wait for it. It downloads a headless Chrome on its first render.
The install scripts (install.sh, install.ps1) run this with --install unless CUTKIT_VIDEO=0.
"""
import argparse, hashlib, os, platform, re, shutil, subprocess, sys, tarfile, tempfile, urllib.request, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import find_npx, find_ffprobe, local_node_dir

NODE_MAJOR = 22
NODE_DIST = f"https://nodejs.org/dist/latest-v{NODE_MAJOR}.x/"


def node_version(npx):
    """Major version of the Node.js next to this npx, or 0."""
    node = os.path.join(os.path.dirname(npx), "node.exe" if os.name == "nt" else "node")
    node = node if os.path.exists(node) else shutil.which("node")
    try:
        out = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=20).stdout
        return int(re.match(r"v(\d+)", out.strip()).group(1))
    except Exception:
        return 0


def node_asset():
    """The nodejs.org file name pattern for this computer, e.g. darwin-arm64.tar.gz."""
    arch = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower())
    if not arch:
        sys.exit(f"no official Node.js build for this processor ({platform.machine()}): install Node.js {NODE_MAJOR}+ yourself")
    if sys.platform == "darwin":
        return f"darwin-{arch}.tar.gz"
    if sys.platform.startswith("linux"):
        return f"linux-{arch}.tar.gz"
    if os.name == "nt":
        return f"win-{arch}.zip"
    sys.exit(f"no official Node.js build for {sys.platform}: install Node.js {NODE_MAJOR}+ yourself")


def install_node():
    suffix = node_asset()
    sums = urllib.request.urlopen(NODE_DIST + "SHASUMS256.txt", timeout=60).read().decode()
    m = re.search(r"^([0-9a-f]{64})\s+(node-v[\d.]+-" + re.escape(suffix) + r")$", sums, re.M)
    if not m:
        sys.exit(f"nodejs.org lists no {suffix} build in {NODE_DIST}")
    want, name = m.groups()
    print(f"Downloading {name} from nodejs.org ...")
    tmp = tempfile.mkdtemp(prefix="cutkit_node_")
    try:
        path = os.path.join(tmp, name)
        h = hashlib.sha256()
        with urllib.request.urlopen(NODE_DIST + name, timeout=300) as r, open(path, "wb") as fh:
            for block in iter(lambda: r.read(1 << 20), b""):
                h.update(block); fh.write(block)
        if h.hexdigest() != want:
            sys.exit("the Node.js download does not match nodejs.org's checksum, so it was not installed")
        unpack = os.path.join(tmp, "x")
        if name.endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                z.extractall(unpack)
        else:
            with tarfile.open(path) as t:
                if hasattr(tarfile, "data_filter"):
                    t.extractall(unpack, filter="data")
                else:
                    t.extractall(unpack)
        top = os.path.join(unpack, os.listdir(unpack)[0])
        dest = local_node_dir()
        shutil.rmtree(dest, ignore_errors=True)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(top, dest)
        print(f"Node.js installed in {dest} (only CutKit uses it)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def install_ffprobe():
    """Through the computer's package manager only. Returns a command for the user when it cannot do it itself."""
    if sys.platform == "darwin":
        brew = shutil.which("brew") or next((p for p in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew") if os.path.exists(p)), None)
        if brew:
            print("Installing FFmpeg (includes ffprobe) with Homebrew ...")
            subprocess.run([brew, "install", "ffmpeg"])
            return None
        return ("Install Homebrew from https://brew.sh (one command), then run:  brew install ffmpeg\n"
                "   or download ffprobe from the macOS link on https://ffmpeg.org/download.html and set FFPROBE to its path")
    if os.name == "nt":
        if shutil.which("winget"):
            print("Installing FFmpeg (includes ffprobe) with winget; accept its prompts ...")
            subprocess.run(["winget", "install", "-e", "--id", "Gyan.FFmpeg"])
            return "If ffprobe is still not found, open a new PowerShell window (winget updates PATH for new windows only)."
        return "Install FFmpeg from https://ffmpeg.org/download.html (Windows builds) and add its bin folder to PATH"
    for mgr, cmd in (("apt-get", "sudo apt-get install -y ffmpeg"), ("dnf", "sudo dnf install -y ffmpeg"), ("pacman", "sudo pacman -S ffmpeg")):
        if shutil.which(mgr):
            return f"Run:  {cmd}"
    return "Install FFmpeg (it includes ffprobe) with your package manager"


def warm_hyperframes(npx, node_dir):
    from motion import HF_VERSION
    env = dict(os.environ)
    if node_dir:
        env["PATH"] = node_dir + os.pathsep + env.get("PATH", "")
    print(f"Fetching HyperFrames {HF_VERSION} ...")
    r = subprocess.run([npx, "--yes", f"hyperframes@{HF_VERSION}", "--version"], env=env, capture_output=True, text=True, timeout=600)
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true", help="install what is missing")
    a = ap.parse_args()
    todo = []

    npx, node_dir = find_npx()
    if npx and node_version(npx) >= NODE_MAJOR:
        node_msg = f"ready (Node.js {node_version(npx)})"
    elif a.install:
        install_node()
        npx, node_dir = find_npx()
        node_msg = "ready (installed for CutKit)" if npx and node_version(npx) >= NODE_MAJOR else "NOT ready"
    else:
        node_msg = "missing" if not npx else f"too old (Node.js {node_version(npx)}, needs {NODE_MAJOR}+)"
        todo.append("python3 scripts/setup_video.py --install")

    probe = find_ffprobe()
    if not probe and a.install:
        hint = install_ffprobe()
        probe = find_ffprobe()
        if not probe and hint:
            todo.append(hint)
    elif not probe:
        todo.append("python3 scripts/setup_video.py --install")
    probe_msg = f"ready ({probe})" if probe else "missing"

    hf_msg = "not checked"
    if npx and node_version(npx) >= NODE_MAJOR:
        hf_msg = "ready" if (not a.install or warm_hyperframes(npx, node_dir)) else "could not be fetched (check the internet connection)"
        if not a.install:
            hf_msg = "fetched on the first render"

    print(f"Node.js:     {node_msg}")
    print(f"ffprobe:     {probe_msg}")
    print(f"HyperFrames: {hf_msg}")
    ready = bool(npx and node_version(npx) >= NODE_MAJOR and probe)
    if ready:
        print("Reels, poster covers and motion titles are ready.")
    else:
        print("Reels, poster covers and motion titles need the missing parts above. Everything else in CutKit works without them.")
        for t in dict.fromkeys(todo):
            print(" -> " + t)
    sys.exit(0 if ready else 1)


if __name__ == "__main__":
    main()
