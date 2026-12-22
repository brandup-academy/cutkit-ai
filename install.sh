#!/bin/sh
# CutKit installer for macOS and Linux.
#   curl -fsSL https://raw.githubusercontent.com/brandup-academy/cutkit-ai/main/install.sh | sh
# Installs (or updates) CutKit as a skill for Claude Code, Codex, or both, installs its Python packages
# (ffmpeg comes with them; automatic subtitles use Whisper speech recognition through faster-whisper, a separate
# MIT-licensed project), and runs the self-test. Nothing outside the skill folder and your Python packages is changed.
# With nothing set it installs for every agent it finds on this computer: Claude Code (~/.claude/skills/cutkit-ai)
# and Codex (~/.agents/skills/cutkit-ai). If it finds neither, it installs for Claude Code.
#   CUTKIT_AGENT=claude|codex|both   choose the agent yourself
#   CUTKIT_DIR=/some/folder      install into this one folder instead
#   CUTKIT_SUBTITLES=0           leave out automatic subtitles and the voice check (faster-whisper; its speech model,
#                                about 0.5 GB, downloads the first time subtitles are used, not during install)
#   CUTKIT_ZIP=1                 download a zip even if git is installed;  CUTKIT_SKIP_TEST=1  skip the self-test
#   CUTKIT_VIDEO=0               skip the HyperFrames setup (Reels, poster covers, motion titles). By default it runs
#                                scripts/setup_video.py --install: Node.js 22 from nodejs.org into ~/.cutkit/node if there
#                                is none, ffprobe through Homebrew if it is there, and HyperFrames itself
# Running it again updates CutKit (git or zip install); your rules/my-preferences.md is never touched.
set -e
# The braces make sh read this whole file before running any of it. With "curl ... | sh" the script itself is standard
# input, and a program started below (ffmpeg, npx) could otherwise swallow part of the lines still to come.
{
REPO="https://github.com/brandup-academy/cutkit-ai"
say() { printf '%s\n' "$*"; }
has_claude() { [ -d "$HOME/.claude" ] || command -v claude >/dev/null 2>&1; }
has_codex()  { [ -d "$HOME/.codex" ]  || command -v codex  >/dev/null 2>&1; }
CLAUDE_DIR="$HOME/.claude/skills/cutkit-ai"; CODEX_DIR="$HOME/.agents/skills/cutkit-ai"
case "${CUTKIT_AGENT:-auto}" in
  claude) AGENTS="claude" ;;
  codex)  AGENTS="codex" ;;
  both)   AGENTS="claude codex" ;;
  auto)   AGENTS=""
          if has_claude; then AGENTS="claude"; fi
          if has_codex; then AGENTS="${AGENTS:+$AGENTS }codex"; fi
          [ -n "$AGENTS" ] || AGENTS="claude" ;;
  *) say "CUTKIT_AGENT must be claude, codex or both."; exit 1 ;;
esac
[ -z "${CUTKIT_DIR:-}" ] || AGENTS="custom"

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

say "Using $("$PY" --version 2>&1)"

fetch_zip() {   # download main as a zip and copy it into $DEST; files CutKit does not ship (your preferences, .venv) are kept
  tmp=$(mktemp -d)
  curl -fsSL "$REPO/archive/refs/heads/main.zip" -o "$tmp/cutkit.zip"
  unzip -q "$tmp/cutkit.zip" -d "$tmp"
  mkdir -p "$DEST"
  cp -R "$tmp/cutkit-ai-main/." "$DEST/"
  rm -rf "$tmp"
}
is_cutkit() { [ -f "$1/SKILL.md" ] && grep -q "^name: cutkit-ai" "$1/SKILL.md"; }

PKGS="pillow numpy imageio-ffmpeg"
SUBS="skipped"   # yes | failed | skipped
SUBS_WHY=""

install_one() {   # download or update CutKit in $DEST, then make sure its Python packages are there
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
  say "Installing Python packages: $PKGS"
  LOG="$DEST/.pip-install.log"; PIP_PY="$PY"; PIP_FLAGS="--user --disable-pip-version-check"
  if ! "$PY" -m pip install $PIP_FLAGS --quiet $PKGS >"$LOG" 2>&1; then
    if grep -q -e "externally-managed" -e "No module named pip" "$LOG"; then
      say "This Python does not allow user installs here, so CutKit gets its own environment in $DEST/.venv"
      "$PY" -m venv "$DEST/.venv"
      PIP_PY="$DEST/.venv/bin/python"; PIP_FLAGS="--disable-pip-version-check"
      "$PIP_PY" -m pip install $PIP_FLAGS --quiet $PKGS
    else
      cat "$LOG"; exit 1
    fi
  fi
  # Subtitles are an extra: if this Python cannot take them, CutKit still installs and says so.
  if [ "${CUTKIT_SUBTITLES:-1}" != "0" ]; then
    say "Installing automatic subtitles (Whisper speech recognition, through faster-whisper)"
    if "$PIP_PY" -m pip install $PIP_FLAGS --quiet faster-whisper >"$LOG" 2>&1; then
      [ "$SUBS" = "failed" ] || SUBS="yes"
    else
      SUBS="failed"; SUBS_WHY=$(grep -v '^[[:space:]]*$' "$LOG" | tail -2 | tr '\n' ' ')
    fi
  fi
  rm -f "$LOG"
}

FIRST=""; NAMES=""
for agent in $AGENTS; do
  case "$agent" in
    claude) DEST="$CLAUDE_DIR"; name="Claude Code" ;;
    codex)  DEST="$CODEX_DIR";  name="Codex" ;;
    custom) DEST="$CUTKIT_DIR"; name="your AI assistant" ;;
  esac
  install_one
  [ -n "$FIRST" ] || FIRST="$DEST"
  NAMES="${NAMES:+$NAMES and }$name"
  say "CutKit is installed for $name in $DEST"
done

VIDEO="skipped"
if [ "${CUTKIT_VIDEO:-1}" != "0" ]; then
  say "Setting up HyperFrames for Reels, poster covers and motion titles..."
  if "${PIP_PY:-$PY}" "$FIRST/scripts/setup_video.py" --install; then VIDEO="yes"; else VIDEO="partial"; fi
fi

subs_note() {
  case "$SUBS" in
    yes)    say "Automatic subtitles are installed (Whisper speech recognition, through faster-whisper). The speech model, about 0.5 GB, downloads the first time you ask for subtitles." ;;
    failed) say "Automatic subtitles could not be installed on this Python (very new Python versions often cannot take them yet). Everything else works; to try again later:  pip install faster-whisper"
            [ -z "$SUBS_WHY" ] || say "pip said: $SUBS_WHY" ;;
  esac
}
if [ "${CUTKIT_SKIP_TEST:-0}" = "1" ]; then subs_note; say "Self-test skipped."; exit 0; fi
say "Running the self-test (about two minutes)..."
if ! "$PY" "$FIRST/scripts/selftest.py"; then
  say "The self-test reported a FAIL line above. CutKit is installed, but check that line before using it."
  exit 1
fi
say ""
say "CutKit is ready for $NAMES."
subs_note
[ "$VIDEO" != "partial" ] || say "Reels and poster covers still need the step shown above (see the HyperFrames lines). Everything else works now."
say "Open a new chat (in Codex, type \$cutkit-ai first) and describe the ad you want, for example: Make a 15-second ad for my cold brew coffee."
exit 0
}
