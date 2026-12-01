#!/bin/sh
# CutKit installer for macOS and Linux.
#   curl -fsSL https://raw.githubusercontent.com/brandup-academy/cutkit-ai/main/install.sh | sh
# Installs (or updates) CutKit for the selected agent, installs its Python packages
# (ffmpeg comes with them), and runs the self-test. Nothing outside that folder and your Python packages is changed.
#   CUTKIT_AGENT=codex          install in ~/.agents/skills/cutkit-ai (default agent: claude)
#   CUTKIT_DIR=/some/folder     override the selected agent's install folder
#   CUTKIT_SUBTITLES=1           also install automatic subtitles and the voice check (faster-whisper, ~0.5 GB model on first use)
#   CUTKIT_ZIP=1                 download a zip even if git is installed;  CUTKIT_SKIP_TEST=1  skip the self-test
# Running it again updates CutKit (git or zip install); your rules/my-preferences.md is never touched.
set -e
REPO="https://github.com/brandup-academy/cutkit-ai"
say() { printf '%s\n' "$*"; }
case "${CUTKIT_AGENT:-claude}" in
  claude) agent_name="Claude Code"; skill_dir=".claude/skills" ;;
  codex)  agent_name="Codex"; skill_dir=".agents/skills" ;;
  *) say "CUTKIT_AGENT must be claude or codex."; exit 1 ;;
esac
DEST="${CUTKIT_DIR:-$HOME/$skill_dir/cutkit-ai}"

PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  say "CutKit needs Python 3.9 or newer, and it was not found."
  case "$(uname -s)" in
    Darwin) say "On a Mac run:  xcode-select --install   (or install Python from https://www.python.org/downloads/), then run this installer again." ;;
    *)      say "Install it with your package manager (for example: sudo apt install python3 python3-pip python3-venv), then run this installer again." ;;
  esac
  exit 1
fi

fetch_zip() {   # download main as a zip and copy it into $DEST; files CutKit does not ship (your preferences, .venv) are kept
  tmp=$(mktemp -d)
  curl -fsSL "$REPO/archive/refs/heads/main.zip" -o "$tmp/cutkit.zip"
  unzip -q "$tmp/cutkit.zip" -d "$tmp"
  mkdir -p "$DEST"
  cp -R "$tmp/cutkit-ai-main/." "$DEST/"
  rm -rf "$tmp"
}
is_cutkit() { [ -f "$1/SKILL.md" ] && grep -q "^name: cutkit-ai" "$1/SKILL.md"; }

mkdir -p "$(dirname "$DEST")"
if is_cutkit "$DEST" && [ -e "$DEST/.git" ]; then
  say "Updating CutKit in $DEST"
  git -C "$DEST" pull --ff-only
elif is_cutkit "$DEST"; then
  say "Updating CutKit in $DEST (zip download)"
  fetch_zip
elif [ -e "$DEST" ]; then
  say "$DEST already exists and is not a CutKit download. Move it away, or set CUTKIT_DIR to install somewhere else."
  exit 1
elif command -v git >/dev/null 2>&1 && [ "${CUTKIT_ZIP:-0}" != "1" ]; then
  say "Downloading CutKit to $DEST"
  git clone --depth 1 --quiet "$REPO.git" "$DEST"
else
  say "Downloading CutKit (zip) to $DEST"
  fetch_zip
fi

PKGS="pillow numpy imageio-ffmpeg"
[ "${CUTKIT_SUBTITLES:-0}" = "1" ] && PKGS="$PKGS faster-whisper"
say "Installing Python packages: $PKGS"
LOG="$DEST/.pip-install.log"
if ! "$PY" -m pip install --user --quiet --disable-pip-version-check $PKGS >"$LOG" 2>&1; then
  if grep -q -e "externally-managed" -e "No module named pip" "$LOG"; then
    say "This Python does not allow user installs here, so CutKit gets its own environment in $DEST/.venv"
    "$PY" -m venv "$DEST/.venv"
    "$DEST/.venv/bin/python" -m pip install --quiet $PKGS
  else
    cat "$LOG"; exit 1
  fi
fi
rm -f "$LOG"

if [ "${CUTKIT_SKIP_TEST:-0}" = "1" ]; then say "CutKit is installed in $DEST (self-test skipped)."; exit 0; fi
say "Running the self-test (about two minutes)..."
if ! "$PY" "$DEST/scripts/selftest.py"; then
  say "The self-test reported a FAIL line above. CutKit is installed in $DEST, but check that line before using it."
  exit 1
fi
say ""
say "CutKit is installed in $DEST."
say "Open $agent_name and describe the ad you want, for example: Make a 15-second ad for my cold brew coffee."
