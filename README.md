# CutKit

[![selftest](https://github.com/brandup-academy/cutkit-ai/actions/workflows/test.yml/badge.svg)](https://github.com/brandup-academy/cutkit-ai/actions/workflows/test.yml)

English · [中文](README.zh-CN.md)

**Make a short video ad from one sentence, with Claude Code or Codex doing the editing.**
The AI assistant writes the plan, you generate the shots, and CutKit cuts them into a finished ad with captions, transitions, music and sound effects. It is plain ffmpeg and Python, so it also works from the command line on its own.

<img src="docs/media/cutkit-showreel.gif" height="292" alt="A 16:9 AI showreel cut by CutKit, with captions such as NO CAMERA. NO CREW."> <img src="docs/media/cutkit-demo.gif" height="292" alt="A 14-second vertical coffee ad built by CutKit: five shots with typewriter captions">

*Left: a 16:9 showreel. Right: a 14-second 9:16 product ad. Each was cut by CutKit from one project file: shots, captions, music and sound effects. The footage is AI-generated, and Kopi Pagi is a made-up brand.*

## Quick start

You need [Claude Code](https://claude.com/claude-code) or Codex. Paste this sentence into either one:

> Install CutKit from https://github.com/brandup-academy/cutkit-ai and run its self-test.

Or run the installer yourself (Python 3.9+ needed):

```bash
# Mac / Linux
curl -fsSL https://raw.githubusercontent.com/brandup-academy/cutkit-ai/main/install.sh | sh
```

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/brandup-academy/cutkit-ai/main/install.ps1 | iex
```

The installer finds which assistant you have and installs CutKit as a skill for it: `~/.claude/skills/cutkit-ai` for Claude Code, `~/.agents/skills/cutkit-ai` for Codex, both if you have both. It installs Pillow, numpy and `imageio-ffmpeg` (which includes ffmpeg), adds automatic subtitles (Whisper speech recognition, through `faster-whisper`), then builds and checks short practice videos. Required checks should say `PASS`; the subtitle read-back can say `SKIP`. The speech model, about 0.5 GB, is not downloaded during install: it arrives the first time you ask for subtitles. Run the same command again to update; your private preferences are kept.

Options, set before the command: `CUTKIT_AGENT=claude|codex|both` to choose the assistant yourself, `CUTKIT_SUBTITLES=0` to leave out automatic subtitles and the voice check, `CUTKIT_DIR=/some/folder` to install somewhere else.

Then open a new chat and describe the ad you want, for example: *"Make a 15-second ad for my cold brew coffee."* In Codex, type `$cutkit-ai` first to select the skill.

<details><summary>If you are an AI assistant asked to install CutKit</summary>

1. Check for Python 3.9+ (`python3 --version`, or `py -3 --version` on Windows). If it is missing, tell the user and, with their OK, install it: `xcode-select --install` on a Mac, `winget install Python.Python.3.12` on Windows, the system package manager on Linux.
2. The installer also adds automatic subtitles and the voice check (`faster-whisper`). Nothing large is downloaded now; tell the user that the first time they ask for subtitles a speech model of about 0.5 GB downloads. Set `CUTKIT_SUBTITLES=0` only if they say they do not want it.
3. Run the installer for the user's system (the commands above). It detects Claude Code and Codex on its own; set `CUTKIT_AGENT` only if the user asks for a specific one.
4. Report the result of the self-test: every required line should start with `PASS`. Quote any `FAIL` line in full.
5. Tell the user to open a new chat so the skill loads (in Codex, select it with `$cutkit-ai`), and give them one example request.

Do not use `sudo`, and do not change anything outside the skill folder and the user's Python packages.
</details>

<details><summary>Install by hand</summary>

For Codex, use `~/.agents/skills/cutkit-ai` in both commands below.

```bash
git clone https://github.com/brandup-academy/cutkit-ai.git ~/.claude/skills/cutkit-ai
cd ~/.claude/skills/cutkit-ai
pip install pillow numpy imageio-ffmpeg
python3 scripts/selftest.py
```

If you already have ffmpeg you can skip `imageio-ffmpeg`, or point to it with the `FFMPEG` environment variable. To update, run `git pull` in the folder.
</details>

## What it does

| Feature | Details |
|---|---|
| Sizes | `9:16` vertical, `16:9` horizontal, `4:5` feed, `1:1`, or any `[width, height]` |
| Shots | Trim, crop position, push-in zoom, speed change, reverse, still images |
| Effects | Colour grades (grade / warm / cool / bw), vignette, grain, sharpen, flash, shake, glitch, mirror |
| Transitions | 19, including fades, flash to white, slides, wipes, circle open, pixelize and zoom |
| Caption cards | Any ttf/otf/ttc font, separate fonts for Latin and Chinese text, accent colour, safe margins, fade or slide in |
| Animated text | Typewriter, word by word, word highlight, karaoke (outlined, each word lights up), pop, coloured blocks that wipe in line by line, and a cinematic style with soft glow, widening letter spacing and a blur-to-sharp reveal |
| Auto subtitles | Recognises speech in English, Chinese, Malay and more; each word lights up as it is spoken; exports `.srt` (optional) |
| Logo | Any corner or centred; can appear only at the end |
| Brand intro and outro | Animated title with glow and letter-by-letter reveal, drawn in Python (HyperFrames optional) |
| Screen recordings | Cut out stretches where nothing moves and nobody speaks; highlight boxes that point at a button or field |
| Voiceover tools | List the spoken parts, shorten long pauses, fit a take to a length (pitch kept), split a take into lines |
| Beat sync | Finds the music's tempo and moves each cut onto the nearest beat |
| Notes and versions | Look up what is on screen at any time a viewer names ("0.47"); keep every version with a log of what changed |
| Quality warnings | Warns about text too small or too dense to read, shots too short, the same footage or text used twice, cards overlapping each other or the logo, a logo with no transparent background, overused shake or flash, sound cut off at the end, and low disk space |
| One-sentence ad | 4 ad recipes, a brand profile file, a storyboard preview first, and a cost quote before anything is generated |
| Music | Start point, volume, automatic fade in and out |
| Sound effects | Placed by time; the music dips automatically under each one |
| Voiceover | Its own track: music and effects dip under every line so the voice stays clear |
| Loudness | Every input made stereo, and the finished mix set to -14 LUFS, the level Instagram, TikTok and YouTube play at |
| Checks | Verify without watching: size, file size, loudness (per second and LUFS), frozen pictures, short stutters, a timed frame grid, and a speech check that listens to the result and confirms every voice line is heard at its time (optional) |

Run `python3 scripts/build.py --list` for every effect, transition and text animation name.

## One-sentence ad

```bash
python3 scripts/ad.py recipes                          # list the ad recipes
python3 scripts/ad.py new "Make a 15-second ad for my cold brew coffee" --recipe product_showcase_15s --dir ads/kopi
python3 scripts/ad.py check ads/kopi                   # check the plan, list what still needs generating and the rough cost
python3 scripts/ad.py build ads/kopi                   # build; shots without video yet use their storyboard stills
```

The flow: one sentence plus two or three questions → the AI assistant writes the storyboard and copy from a recipe (`plan.json`) → cheap storyboard stills first, cut into a preview for you to approve → after you approve it and the cost, the videos, music, voiceover and sound effects are generated → CutKit edits and checks the result.

`examples/ad_example/` is a finished example plan. `scripts/ad.py` never spends credits itself: generation is done by you or your AI assistant in Bloomway.

Recipes are in `recipes/` (product showcase, restaurant promo, hiring, course or event) and can be edited. Fill in `brand.example.json` once and every ad uses it. `prices.example.json` holds example prices; replace them with the prices Bloomway shows you.

## What it is not

It is not CapCut: there is no interface, no timeline preview, no sticker templates, no keyframe animation, no beauty filter or background removal. You or your AI assistant decide which shot goes where; CutKit carries that decision out exactly, and can repeat it.

## Optional features

**Auto subtitles**

```bash
pip install faster-whisper   # already there if you used the installer
python3 scripts/captions.py talk.mp4 --out captions.json --srt talk.srt --hint "Brand name, WhatsApp"
```

Then add `"captions": {"file": "captions.json", "anim": "highlight"}` to the project file. The first run downloads the speech model (`small` by default, about 0.5 GB). Brand and people's names are often misheard: pass them with `--hint` and fix the rest with `--fix "wrong=right"`. Read the subtitles before you publish.

**Speech check**: with `faster-whisper` installed, `python3 scripts/check.py out.mp4 --project project.json` listens to the finished video and confirms each voice line (its `text`) is heard, near its time.

**HyperFrames titles**: brand intros and outros are drawn in Python by default (`python3 scripts/motion.py intro.mp4 --title "BrandUp Academy" --kicker "AI VIDEO LAB"`). Add `--engine hyperframes` (or `"engine": "hyperframes"` in the shot) to render them with HyperFrames instead; that needs Node.js 22+, ffprobe (a full FFmpeg) and internet. Details: [docs/RESOURCES.md](docs/RESOURCES.md).

## More examples

```bash
python3 scripts/build.py examples/fx_project.json
```

Builds a horizontal demo of the effects and transitions at `examples/out/fx_16x9.mp4`.

## Files

| File | What it is for |
|---|---|
| `scripts/ad.py` | One-sentence ad: create the plan, check and quote, build |
| `scripts/build.py` | Build a video from one project file |
| `scripts/anim_text.py` | Animated text |
| `scripts/captions.py` | Auto subtitles (optional); drops lines Whisper invents at the end such as "Thanks for watching" |
| `scripts/motion.py` + `motion/` | Brand intro and outro (Python, or HyperFrames) |
| `scripts/check.py` | Check a finished video: grid, stalls, loudness, speech; `--gate` is the fixed pass/fail quality gate |
| `scripts/check_edits.py` | Check the edits: a local page with one button per change in a new version, with a before button |
| `scripts/cover.py` | Cover thumbnail: best frame plus title, kept inside the profile-grid crop |
| `scripts/post.py` | Social post captions per platform, checked against `rules/platforms.json` |
| `scripts/teardown.py` | Take apart a reference video: frame sheets, transcript, cuts per 10 s, a `style.md` to follow; shares/likes and hook position when given |
| `scripts/review.py` | Review after posting: rates per video, best and worst, three changes for the next video |
| `scripts/jumpcut.py` | Talking-head edit: silences and retakes out, frame-exact cuts, punch-ins, captions after the voice |
| `scripts/reelcheck.py` | Reel health check: score the first 3 s, safe-zone text and pacing; room for 3 new hooks |
| `scripts/spec.py` | Delivery spec (`check.py --spec ig`): size, fps, codecs, loudness, peak, length, black frames, safe zone |
| `scripts/export.py` | Smaller copy for the web (`--web`, 720p) or under a size limit (`--max-mb 16`) |
| `scripts/locate.py` | What is on screen at a given time of the finished video |
| `scripts/vo.py` | Voiceover: script length before recording (5.2 Chinese characters/s), segments, tighten pauses, fit to length, split into lines |
| `scripts/beats.py` | Music tempo, and cuts moved onto the beat |
| `scripts/trim_idle.py` | Cut idle stretches out of a screen recording |
| `install.sh` / `install.ps1` | One-command install for Mac/Linux and Windows |
| `scripts/make_card.py` | Draw a single caption card |
| `scripts/mix_sfx.py` | Add sound effects to an existing video |
| `scripts/cut_clip.py` | Cut a silent clip to give an AI sound-effect tool |
| `scripts/find_offset.py` | Find the offset between a screen recording and the original render |
| `docs/TUTORIAL.md` | Step-by-step tutorial |
| `docs/PROJECT_FORMAT.md` | Every option in the project file |
| `docs/RESOURCES.md` | Other tools you can install: voiceover, web design, motion graphics |
| `recipes/` | Ad recipes |
| `brand.example.json` / `prices.example.json` | Example brand profile and price list |
| `rules/general.md` | General editing rules |
| `rules/my-preferences.example.md` | Example of a personal preferences file |
| `AGENTS.md` / `SKILL.md` | Instructions for Codex and Claude Code |

## Cover, caption and the quality gate

- **Cover:** `scripts/cover.py` scores frames for sharpness, light and contrast, skips frames that already carry a caption, and puts your title on the best one, inside the middle 3:4 that Instagram's profile grid shows. `--candidates` writes the six best frames to choose from. `--into out.mp4` also puts the cover on the video's first frame, which link previews in WhatsApp and Facebook show.
- **Smaller copies:** `scripts/export.py --web` makes a 720p copy for websites; `--max-mb 16` fits chat apps and upload forms.
- **Caption:** `scripts/post.py` sets up one post per platform (Instagram, Facebook, TikTok, YouTube Shorts, Xiaohongshu) from the facts in your project. Your assistant writes the hook, body, call to action and hashtags; `post.py check` measures them against each platform's limits and the things feeds reward in the video: words on screen in the first 1.5 s, text for sound-off viewing, length, a cover. It is a checklist of limits and common practice, not a promise of reach.
- **Quality gate:** `check.py --gate` passes a video only with no failures and no warnings, has no options to loosen, and logs every version. When a later version is worse, it names the last good one to go back to, so long editing sessions do not drift.

## Reels: copy a style, cut a talking head, check before posting

- **Reference teardown:** `teardown.py ref.mp4` measures a video you like (cuts per 10 s, shot length, when the first word comes, pace, loudness), writes frame sheets and a transcript, and sets up `style.md` for your assistant to finish from the frames and follow. Give it the post's likes and shares and the second the hook lands, and it says whether the video spread by forwarding and when your hook should land.
- **Review after posting:** type each posted video's numbers into `stats.csv`; `review.py report` compares rates (completion, swipe, shares, saves, follows) and ends with three changes for the next video, which `review.py next` prints before you plan it.
- **Talking-head edit:** `jumpcut.py talk.mp4` plans the cut from the sound: silences out, restarted sentences dropped, cuts on whole frames, alternate parts 10% closer. You see the plan before anything is rendered. `--render --captions` adds captions timed to start just after the voice.
- **Delivery spec and health check:** `check.py --spec ig` checks the file against what Reels expects; `reelcheck.py` scores the first 3 seconds, safe-zone text and pacing, and leaves room for three new hooks.

## What is tested

Tested on macOS with ffmpeg 7.1 and Python 3.9. On every push, GitHub Actions also runs the self-test (`scripts/selftest.py`) on Windows and Ubuntu with Python 3.11: it builds the 8-second demo, the animated-text example and the one-sentence ad example, then checks size, length and sound, plus the newer tools: time lookup, versions, frame grid, voiceover tightening, blocks and karaoke text, the Python intro, beat finding, idle trimming and highlight boxes.
On Windows and Ubuntu that run only confirms that speech recognition loads; reading speech back (auto subtitles, the speech check) is tested on macOS, and HyperFrames titles are not part of the automated run. It is the only testing done on Windows and Linux so far.

- The animated text and all scripts are this repository's own code and depend only on Pillow, numpy and ffmpeg. No third-party programs are bundled.
- HyperFrames titles (optional) call [HyperFrames](https://github.com/heygen-com/hyperframes) (Apache-2.0), downloaded at run time through `npx`. It is not included in this repository.
- Auto subtitles and the speech check are not CutKit's own technology: they use OpenAI's Whisper speech recognition through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (both MIT). The installer adds it from PyPI by default; it and its speech models are not part of this repository.
- Cutting, mixing and encoding are done by [FFmpeg](https://ffmpeg.org) (LGPL/GPL), which arrives through [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) (BSD-2-Clause). It is not part of this repository either.
- Apart from the two preview images above, no footage, music or fonts are bundled. Without a font setting, CutKit looks for a system font; use fonts you have the right to use.
- `check.py` measures; it does not replace a person watching and listening. **Check the edits:** after a new version, your assistant writes the list of changes and opens a page on your computer (`scripts/check_edits.py`) with one button per change. Press it to watch that change, before and after. You never look up times yourself.

## Using it with Bloomway

This toolkit does the editing. Footage, music and sound effects can come from [Bloomway](https://bloomway.ai/?ref=BWUF5CQXX); shots can be planned first in Bloomway's open-source [World Director](https://github.com/bloomway-ai/bloomway-world-director) (MIT, [try it in the browser](https://bloomway-ai.github.io/bloomway-world-director/)).

1. **Previs** in World Director: blockout world, character blocking, camera paths.
2. **Generate** shots and music in Bloomway, in the web workspace or from an AI assistant over MCP.
3. **Sound effects:** cut a 6 s silent clip with `scripts/cut_clip.py` and run Bloomway's video-to-sound-effect on it.
4. **Assemble** with `scripts/build.py` and verify with `scripts/check.py`.

World Director produces blockout previs, not final footage. Follow Bloomway's terms of use for generated content.
The Bloomway links on this page are BrandUp's referral link: sign up through it and Bloomway currently takes 9% off your first purchase; we may earn a commission.
Example: [BLOOMWAY RUN](https://bloomway-run.vercel.app), a playable AI film game whose visuals and music were generated with Bloomway; its trailers were cut and sound-designed with this workflow.

## Third-party licenses and publishing

CutKit code is licensed under [MIT](LICENSE). For redistribution, check each component's license for the version you ship. HyperFrames requires the Apache-2.0 license, applicable notices and a notice in modified files. FFmpeg's terms depend on its build. [HyperFrames license](https://github.com/heygen-com/hyperframes/blob/main/LICENSE) · [FFmpeg legal](https://ffmpeg.org/legal.html)

[Hypit](https://github.com/hypit-ai/hypit/blob/main/LICENSE) is a separate tool a team can evaluate. Its license permits internal and client video production and requires prior written commercial authorization for commercial redistribution or third-party hosting of its functionality. Rights in source material and third-party model terms still apply.

The current workflow ends with a video export for the account owner to review, listen to and publish manually. Instagram monitoring and API publishing are planned features.

## Contributing

Recipes, doc fixes, translations and bug reports are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to add a recipe and the checks to run before a pull request.

## Built with Claude

CutKit was built with Claude Code, using Claude Opus 5.5 and Claude Fable 5.2.

## About

**[BrandUp Academy](https://www.brandupdesignmarketing.com/academy/)** is the training brand of BrandUp Design Marketing, an ad agency that plans, produces and runs Facebook and Instagram advertising for brands. Its courses are taught by the agency's teaching team.
The Academy is online only. Its course is the **AI Video & Short Drama Masterclass**, a recorded online course; the syllabus is on the [course page](https://www.brandupdesignmarketing.com/academy/#masterclass). This toolkit is the open-source auto-editing step of the workflow on the [AI Ad Toolkit](https://www.brandupdesignmarketing.com/academy/ai-tools/) page.

*Learn AI. Create better content. Grow your brand.*

MIT License © 2026 BrandUp One Sdn Bhd

### Reels from one sentence

Say what the Reel is about and CutKit writes a reel spec, voices it (optional, MiniMax), animates it with HyperFrames, sets the loudness, checks it against Instagram's delivery spec and makes a cover.

```bash
python3 scripts/reel.py build examples/reel_example/reel.json   # write the animated project and its timing
python3 scripts/reel.py make  examples/reel_example/reel.json   # render, loudness, IG check, cover
```

**Your own API keys, set once:** run `python3 scripts/keys.py` yourself in a terminal and paste your MiniMax key (or WaveSpeed) when asked. The key is hidden while you paste, tested with a free call, and saved in `~/.config/cutkit/keys.env`, readable only by you. Your AI assistant can only run `keys.py status`, which says set or not set; it never sees the key. No key? Reels still work: silent with music, or with your own recordings (`"voice": {"provider": "files", ...}`).

**Teaching reel, "4 points + CTA"** (`"format": "teach_points"`, see `examples/teach_example/reel.json`): a hook over footage, 2-5 numbered points lit one by one with the voice, an optional bad → good demo with struck-through tags, and the typed-comment end card. A presenter is optional: your own lip-synced clips, or clips made from your own photo with WaveSpeed (`python3 scripts/reel_teach.py presenter reel.json` shows the price first; `--go` generates).

The first format is **mistake → fix**: a hook, up to three mistakes shown on two phones (before with a red ✕, after with a green ✓), an optional solution card and an end card with a typed comment keyword and your logo. Colours, logo and font come from your brand kit. The second format is **steps**: a hook that lists 3-6 steps, then one scene per step with progress dots, a media box, tags and a check stamp, an optional "save this" recap card and the same end card (`examples/reel_steps_example/reel.json`). It warns when the same footage was used in one of your last five reels. Every Reel also gets a designed poster cover from the same spec (two-line title, framed picture with a check stamp, step chips, comment-keyword pill, logo), kept inside the 3:4 area Instagram shows on your profile grid. Rendering needs Node.js 22+ and ffprobe; the installer sets them up (`python3 scripts/setup_video.py --install`: the official Node.js build into your own folder, FFmpeg through Homebrew or winget) and HyperFrames downloads a headless Chrome on first use.

### Music and sound design
`scripts/music.py` picks background music from your own library by tempo, energy, mood and licence, plans sound effects on cuts and cards, and makes a no-music version for posts where you add a trending sound inside the app. Tracks are tagged `commercial`, `social` or `unknown`; only `commercial` tracks are ever put into a file. It does not download music or know what is trending.
