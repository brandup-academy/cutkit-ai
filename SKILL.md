---
name: cutkit-ai
description: Make and edit short video ads and promo videos with ffmpeg - one-sentence ad workflow (recipe, storyboard, cost quote, Bloomway assets), 9:16 or 16:9 cuts, effects, transitions, animated text, auto subtitles, brand intro/outro, music and per-shot sound effects, cover thumbnails and social post captions checked against platform limits. Use when asked to make an ad from a sentence, or to cut, re-cut, caption, add text, effects or sound to a promo, trailer, hook or social video.
---

# Promo video editing

## Where things are
The scripts, recipes, rules and docs sit next to this SKILL.md (the skill's base directory). Run them by absolute path, e.g.
`python3 "<skill base directory>/scripts/build.py" project.json`. Write projects, ads and outputs in the user's working folder, never inside the skill folder.
ffmpeg: `ffmpeg` on PATH, the `FFMPEG` environment variable, or `pip install imageio-ffmpeg` (found automatically). Motion titles also need ffprobe (`FFPROBE=...` if it is not on PATH).
Machine-specific notes, if any, are in `rules/my-preferences.md` (not published).

## What this repository is
A toolkit that builds a short promo video from one JSON project file using ffmpeg and Python. There is no GUI.

## Workflow
1. Read `rules/general.md`, then `rules/my-preferences.md` if it exists. The preferences file wins where they differ.
2. Inspect the footage before choosing shots: use `python3 scripts/check.py FILE --sheet sheet.jpg` and look at the contact sheet. Do not guess what a clip contains.
3. Write a project file (see `docs/PROJECT_FORMAT.md`; `examples/demo_project.json` and `examples/fx_project.json` are working examples). Run `python3 scripts/build.py --list` for the valid effect, transition and text-animation names.
4. Build: `python3 scripts/build.py project.json`. It stops with a plain message if a shot, card or cue does not fit; fix the project file, do not work around the check.
5. Sound effects: `python3 scripts/cut_clip.py SRC START clip.mp4` makes a 6 s silent clip for a video-to-sound-effect tool. Generating audio usually costs credits: tell the user the cost and get a yes first. Add the result as a cue; trim with `start`/`end` so the loud part lands on the action. Put voiceover in `voice`, not `cues`: music and effects then dip under it automatically.
6. Verify: `python3 scripts/check.py out.mp4 --expect WxH --at T ...` for each cue time, plus `--grid grid.jpg` (frames every second, each labelled with its m:ss time). Look at the grid. If the project has voice lines with `text`, add `--project project.json` (or `--speech script.txt` for a plain script, one line per row): it listens to the result and confirms every line is heard, near its time. Read every `WARN` line from `build.py` and `check.py` (short stalls, loudness, file size) and fix it.
   When the user is giving notes, build with `--version --note "..."` so every version they watched is kept (`NAME_v01.mp4`, `versions.log`).
   Finish with `--gate` (see "Checkpoints, the quality gate and when to stop" below).
7. Before sending a new version, go through the user's earlier notes one by one and confirm each is fixed, using the sheet and `check.py --at`. Do not hand the user the job of finding what is still wrong.
8. Report what you measured and say plainly that you did not listen to or watch the result. Name anything that is approximate.

## Checkpoints, the quality gate and when to stop
Long edits drift: an agent can keep "fixing" a cut until it is worse, or loosen a check until it passes. Three rules:
1. **Checkpoint every passing version.** Build with `--version --note "..."`, then run `python3 scripts/check.py NAME_vNN.mp4 --gate` (add `--expect`, `--project` as usual). A version that passes the gate is a checkpoint: keep it, never overwrite it.
2. **The gate is fixed.** It passes only with no FAIL and no WARN (a long frozen picture is reported but not counted). It has no options. Never edit `check.py` or the project to make the gate pass without fixing the cause: no removing voice lines from `--project`, no dropping `--expect`, no turning loudness off.
3. **Stop on worse.** The gate logs every result in `gate.log` beside the video. If it says `WORSE than NAME_vNN`, stop editing the new version: go back to that checkpoint, tell the user what you tried and why it was worse, and ask before trying something else. Also stop and report when a note cannot be fixed after two attempts, instead of trying variations.

## Cover and social post (`scripts/cover.py`, `scripts/post.py`)
After the video passes the gate:
1. Cover: `python3 scripts/cover.py out.mp4 --title "LINE ONE|[[LINE TWO]]" [--kicker "..."] --project project.json --candidates picks.jpg --out cover.jpg`. It picks a sharp, well-lit frame with no caption card on it and keeps the title inside the middle 3:4 that Instagram's profile grid shows. Look at the cover and at `picks.jpg`; use `--at T` for a better frame. Only put words the user supplied in the title. `--look editorial` gives a left-aligned serif title in the accent colour with `--kicker` above and `--sub` below, soft shadows and a dark fade at the bottom. Add `--into out.mp4` to also write `out_cover.mp4` with the cover as its first frame: link previews (WhatsApp, Facebook, Telegram) show the first frame, which is black when the video fades in. `--use cover.jpg --into out.mp4` does this with an existing cover.
2. Post: `python3 scripts/post.py new out.mp4 --platforms instagram,tiktok,youtube --project project.json --cover cover.jpg`. It lists the facts in the project. Write each platform's `hook` (first line, with the main search keyword), `body`, one `cta`, a few specific `hashtags` and the `keywords`, from those facts and what the user told you, never invented claims or prices. Run `post.py check post.json` and fix every FAIL and WARN, then `post.py write post.json` for a copy-paste file.
3. Size: `python3 scripts/export.py out.mp4 --web` writes a 720p copy for websites; `--max-mb 16` fits a chat app or upload form. The original is never changed; look at the copy, since compression shows first on text.
4. The user publishes. These scripts never post anything. Platform limits live in `rules/platforms.json` (with the date they were checked); say so if a limit may be out of date.

## Reels: reference teardown, talking-head edit, delivery spec, health check
- **Copy a style:** `python3 scripts/teardown.py ref.mp4` writes frame sheets (the first 3 s at 4 fps, then the whole video), a timed transcript and `style.md` with what was measured (cuts per 10 s, shot length, first word, pace, loudness). Look at both sheets and fill in its "look and fill in" part (caption size, position and colour, hook type, B-roll timing), keeping those lines marked as read from the frames. Follow `style.md` in the edit. Copy the structure, never the reference's footage, music or logos.
- **Talking head:** `python3 scripts/jumpcut.py talk.mp4` makes a cut plan from the sound itself: silences out, retakes (a sentence the speaker restarted) dropped, every cut on a whole frame, every second part 10% closer. Show the plan, the dropped retakes and the uncertain words to the user, and only then run `--render --captions`. It writes the cut, captions that start 1-2 frames after the voice is heard, and a project that burns them in at 70% height (`build.py talk_cut_project.json`). Keep the speaker's words; confirm the uncertain ones before publishing.
- **Delivery spec:** `check.py out.mp4 --spec ig --project project.json --gate` checks 1080x1920, 30 fps, H.264/AAC, -14 LUFS, true peak at or below -1.5 dBTP, sound and picture ending together, black stretches, text inside the app's safe zone (120 px sides, nothing in the bottom 340 px), captions over faces (with OpenCV) and captions shown before the voice.
- **Health check (体检):** `python3 scripts/reelcheck.py reel.mp4 --project project.json` scores the first 3 s, text in the safe zone and pacing, with reasons, and writes a report ending in space for three new hooks: write them, each a different type, from facts the user gave.
- **Music and sound design:** `python3 scripts/music.py scan MUSIC_FOLDER` measures the user's own tracks (tempo, energy, loudness) into `music_library.json`, where each track carries mood tags and a licence: `commercial` (cleared for ads and business accounts), `social` (only inside a platform's music picker) or `unknown`. `music.py analyze VIDEO` measures the pace; look at the frames and name the mood yourself. `music.py suggest VIDEO --library MUSIC_FOLDER --mood "upbeat" [--voice] [--use ad]` ranks tracks and prints the project's `"music"` entry, starting on a beat and quieter under a voiceover; then `beats.py --project` moves the cuts onto the beats. `music.py sfx project.json` proposes a whoosh on cuts, a pop on cards and a ding on the end card from the files in `sfx_dir`. Never put a `social` or `unknown` track into a file. When the user wants a trending sound, run `music.py strip project.json` to build a voice-and-effects version and tell them to add the sound in the app; say that business accounts and ads often cannot use trending sounds. This script cannot see what is trending.
- **Remember what the user wants:** when the user states a lasting editing preference (caption size, colours, pace, words to avoid), add it to `rules/my-preferences.md` and follow it from then on. Never edit the user's own CLAUDE.md or other settings files from this skill. Versions are never overwritten: build with `--version`.

## Reels from one sentence (`scripts/reel.py`)
When the user asks for a Reel in one sentence (e.g. "a reel on 3 mistakes in the first 3 seconds, Chinese voice, keyword 剪片"):
1. Pick the format that fits the idea. `steps` (copy `examples/reel_steps_example/reel.json`) is for a checklist or how-to in 3-6 steps: a hook (`kicker`, `title`, optional `media` for the blurred background) that lists the steps, then one scene per step (`title`, `sub`, `media` image or video, optional `fit: "contain"`, `tags` that pop in while the line is spoken, the spoken `line`), progress dots and a check stamp with a soft tick, an optional `recap` card (`title`, `sub`; each step's `recap` text or its `sub`) and the `cta` end card. Steps with no media show a big step number.
   Write `reel.json` (copy `examples/reel_example/reel.json`). Format `mistake_fix`: a hook (`title`, `sub`, `media`), 1-3 `mistakes` (`mistake`, `fix`, `bad` and `good` media, optional `good_caption`, and the spoken `line_bad` / `line_fix`), an optional `solution` (`kicker`, `title`, `sub`, `rows` or `media`) and the `cta` end card (`title`, `sub`, `keyword`, `line`). `[word]` colours a word with the brand accent. One idea per reel, the hook in the first second, 15-35 s in all. Use only facts and footage the user gave; no URLs, prices or income promises in the video, and no "AI generated" badge (the platform's own label does that).
   Format `teach_points` (a teaching reel: "N points + CTA", copy `examples/teach_example/reel.json`): a `hook` (`title`, optional accent `title2`, `media`, optional `media_label`, and `then` / `then2` shown when the second hook line starts), a `kicker` over 2-5 `points` (`title`, `sub`, `icon`, `line`; icons: face, zigzag, bottle, chain, bulb, clock, camera, text, eye, check, warn, phone, mic, star, music, or an emoji), an optional `demo` with `bad` (`title`, `media`, up to 6 `tags` struck through, up to 2 red `flags`, `caption`) and `good` (`title`, `title2`, `media`, green `label`, `note`, `caption`), and the `cta`. Any `line` may be a list of sentences (one voice take each). Media may be `{"file": ..., "start": s, "speed": x}`; videos are trimmed, looped and cropped to the 840x472 box. Subtitles show only the demo `caption`s (titles already say the rest) unless `"subtitles": "all"`.
   Presenter in `teach_points` (optional): `"presenter": {"hook": "clip.mp4", "cta": "clip.mp4"}` uses lip-synced clips the user already has; `{"provider": "wavespeed", "portrait": "me.jpg", "res": "480p", "scenes": ["hook", "cta"]}` uses clips generated earlier with `python3 scripts/reel_teach.py presenter reel.json`. That command only prints the price; run it, show the user the price, and add `--go` (which spends money on their WaveSpeed key, saved with `keys.py`) only after the user says yes. The portrait must be the user's own face or one they have the right to use; never a celebrity, a client or anyone who has not agreed. `build`/`make` never spend money: a clip that is missing or made for different lines, timing, voice or portrait is skipped with a NOTE and the reel builds without the presenter.
2. Brand kit: `"brand": "brand.json"` with `accent`, `bg`, `ink`, `logo` and optionally a `font` / `cjk_font` file. `examples/reel_example/brand.json` is an example kit; ask for the user's own.
3. Voice is optional: `"voice": {"provider": "minimax", "voice_id": "...", "speed": 1.0}` (default voice `Chinese (Mandarin)_Soft_Girl`) needs a MiniMax key. Run `python3 scripts/keys.py status` to see whether one is saved; it never shows the key. If none is saved, tell the user to run `python3 scripts/keys.py` **themselves** in their own terminal (Mac: Terminal app; Windows: PowerShell) and paste the key there: it refuses input that is not typed in a real terminal, so you cannot and must not enter it. Never ask for a key in chat, never print, log or copy it; if the user pastes one into the chat, tell them to make a new key on the service's website and delete the old one. `"voice": {"provider": "files", "files": [...]}` uses the user's own recordings, one per spoken line in the order `reel.py voice reel.json` lists. Pauses inside each line are cut to 0.17 s so the reel stays tight (`"pause": 0.3` in `voice` to keep more, `null` to keep the voice as spoken). Without a voice the reel is timed by reading speed and silent: add `"music"` (a `commercial` track from `music.py`) or tell the user to add sound in the app.
4. `python3 scripts/reel.py build reel.json` writes the HyperFrames project and `timing.json`; show the user the lines and timing first. Then `reel.py make reel.json` renders it (HyperFrames: Node.js 22+, ffprobe, internet on the first run; one render at a time, about 1-3 GB of free disk), sets loudness to -14 LUFS / -2 dBTP, runs `check.py --spec ig` and makes a poster cover with HyperFrames from the same spec: the hook as a two-line title, a framed picture with a check stamp, the step names as chips (steps format), the comment keyword in a pill and the logo, all inside the 3:4 profile-grid area. `"cover"` can override `title` ("line 1|line 2"), `kicker`, `media`, `chips` or `pill`; `{"style": "frame"}` takes a frame of the video instead and `false` makes none. If Node.js or ffprobe is missing, run `python3 scripts/setup_video.py` (reports) or `--install` (official Node.js build into the user's folder, FFmpeg through Homebrew or winget); never download FFmpeg programs from other sites. Look at frames from the hook, each scene and the end card before handing it over.
5. Footage rotation: `make` records which media each reel used in `reel_history.json` next to the spec and warns when a file was also in one of the last 5 reels. Pick other footage when it warns.

## One-sentence ad workflow (`scripts/ad.py`)
Use this when the user asks for an ad from a short description.
1. Run `python3 scripts/ad.py recipes`, pick the closest recipe, and create the plan: `ad.py new "<their sentence>" --recipe NAME --dir ads/<slug> [--brand brand.json]`.
2. Ask the user the recipe's questions (at most three) and for a product photo if they have one. Do not invent offers, prices, dates, phone numbers or claims; leave a beat's text empty rather than guess.
3. Fill `plan.json`: title, answers, and for every beat an `image_prompt`, a `video_prompt`, on-screen `text` (short: the checker flags long lines), optional `vo` and `sfx_prompt`. Follow each beat's `guide`. Keep the product and people consistent across prompts.
4. Run `ad.py check`. Fix every problem it lists. Show the user the shot table and the cost estimate. Prices in `prices.example.json` are examples: read the real price from Bloomway and say so if you could not.
5. Stage 1, storyboard: after the user agrees to the storyboard cost, generate one still per beat (Bloomway image generation, via MCP or the web workspace) and save each to the beat's `storyboard` path. Run `ad.py build` to make the animatic and show it.
6. Stage 2, production: only after the user approves the animatic AND the remaining cost, generate each beat's video (image-to-video from its still), the music, any voiceover lines and sound effects, saving to the paths in the plan. Generate one item first to confirm the price and quality before the rest.
7. Run `ad.py build`, then `scripts/check.py` on the result with `--expect` and `--sheet`. Report what you measured and that you did not watch or listen to it.
Never start a paid generation without an explicit yes for that stage. `ad.py` itself never spends credits.

## Speech captions (`scripts/captions.py`, optional)
For footage with real speech (talking heads, interviews). Uses Whisper speech recognition through `faster-whisper`, which the installer adds by default (if it is missing: `pip install faster-whisper`, or say so if that fails). The model downloads on first use (~0.5 GB for `small`); tell the user before downloading.
`python3 scripts/captions.py MEDIA --out captions.json --srt out.srt --lang zh|en|ms --hint "brand names"`, then add `"captions": {"file": "captions.json", "anim": "highlight"}` to the project.
Read the printed captions and fix misheard names with `--fix "wrong=right"`. Recognition gives words and timings only: it cannot judge music or sound effects.
For ads whose voiceover is generated from a script, captions are not needed: the text is already in the plan.

## Brand intro / outro (`scripts/motion.py`)
A shot can be `{"motion": {"title": "...", "kicker": "...", "subtitle": "..."}, "dur": 3}`. Python draws it (glow, letter pop, accent bar); nothing extra to install.
Optional: `"engine": "hyperframes"` renders it with HyperFrames (Apache-2.0) instead. That needs Node.js 22+, ffprobe (full FFmpeg) and internet; before the first render, tell the user it downloads HyperFrames and a headless Chrome, and that HyperFrames sends usage telemetry unless they run `npx hyperframes telemetry disable`.
Only put words the user supplied in a motion title. Do not put URLs in it.

## Tools for notes, voiceover, music and screen recordings
- `python3 scripts/locate.py project.json 0.47` says what is on screen at 0:47 of the finished video: the shot and its source time, any transition, cards, cues and voice lines (with their text). Run it for every time in the user's notes before editing.
- `python3 scripts/vo.py segments|tighten|fit|split ...` handles voiceover takes: list the spoken parts, shorten long pauses (`tighten --max-pause 0.5`), fit a take to a length within 85-115% speed with pitch kept (`fit --dur 12`), or split it into one file per line (`split --out-dir lines/`). Use these instead of writing ffmpeg commands by hand.
- `python3 scripts/beats.py --project project.json` finds the music's tempo and shows how each cut would move onto the nearest beat; `--write` saves `project_beats.json` (the original is kept). Cards, cues and voice move with their shot. Check the result by ear.
- `python3 scripts/trim_idle.py rec.mp4 --out trimmed.mp4` removes stretches of a screen recording where the picture is still and nobody speaks, and prints old and new times. Use `box` cards to point at what matters on screen.

## Warnings
Read the `WARN` lines and fix them before showing the result. `build.py` warns about: too-short shots; footage or images used twice;
`shake` on more than one shot or `flash`/`glitch` on more than two; heavily cropped sources with no `cx`/`cy`; text too dense to read,
shrunk to fit, repeated, overlapping another card or covering the logo; a logo with no transparent background; sound effects or voice
lines that overlap or run past the end of the video; highlight boxes shown under 1 s; low disk space. `check.py` warns about frozen pictures, short stalls (0.1-1 s of
repeated frames in moving picture; holds at the start, at the end and before a cut, and repeats in picture that barely moves, are not counted), near-silent seconds, and loudness far from -14 LUFS; with `--project`/`--speech`, voice lines that are missing, unclear or
heard far from their time, and speech that runs into the last frame.

## Reading the user's notes
- Times like "0.47-0.50" or "1.11" mean minutes and seconds (0:47-0:50, 1:11), measured in the version the user watched.
- "Remove 0.04" means remove that moment, not the whole shot. When a note is unclear, ask before cutting.
- Map each time to its shot before editing; transitions shift later shots earlier.


## Handing an approved cut to another agent

After the owner approves the specific video, use `scripts/handover.py save project.json handover.json --approval "owner's words" --brief "next edit" --allow /cards/0/anim`. Pass `--video` when the owner reviewed a numbered export. Repeat `--allow` for each field covered by the brief. Use a fresh record filename for each handoff. Keep this local record with the project and its assets.

The receiving agent runs `handover.py show handover.json`, copies the record's `timeline` to a new project beside the original, and sets a fresh output filename. Run `handover.py check handover.json revision.json` before building. It verifies the approved video's checksum and compares project fields. Then build and review the revision, including any audio or picture that should match. Asset files must remain available at their original paths.

## Conventions
- Card and cue times refer to the finished timeline. Each transition shortens the timeline by its duration.
- Never overwrite the user's source footage. Write outputs to an `out/` folder.
- Only use text, numbers and claims the user supplied. Do not add copy of your own.
- To add sound to a screen recording of an earlier render, run `scripts/find_offset.py` first and prefer the original render.

## Setup
One command installs everything (Python 3.9+ needed): `install.sh` on macOS/Linux, `install.ps1` on Windows (see README). By hand: `pip install pillow numpy imageio-ffmpeg` (ffmpeg comes with it), plus `faster-whisper` for captions and `--speech`. `python3 scripts/selftest.py` must end with every check marked PASS (optional checks may print SKIP).
