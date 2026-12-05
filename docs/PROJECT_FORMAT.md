# Project file format

A project is one JSON file. Paths are relative to that file. Lines starting with `//` are ignored.

## Top level
| key | default | meaning |
|---|---|---|
| `out` | `out.mp4` | output file |
| `size` | `"9:16"` | `"9:16"` 1080x1920, `"16:9"` 1920x1080, `"4:5"` 1080x1350, `"1:1"` 1080x1080, or `[width, height]` |
| `fps` | 30 | frame rate |
| `fade` | 0.3 | fade the picture in and out, seconds; 0 turns it off |
| `look` | `[]` | effects applied to every shot |
| `shots` | required | list of shots, in order |
| `cards` | `[]` | text cards |
| `font`, `cjk_font` | system font | font files for Latin text and for Chinese/Japanese/Korean text |
| `font_index` | 0 | face inside a `.ttc` collection |
| `accent` | `#B0F03E` | colour of `[[highlighted]]` words |
| `upper`, `stroke` | off, 0 | every card in capitals; outline width in pixels for every card (cards can override) |
| `line_gap` | 0.42 | space between the lines of a card, as a share of the text size (cards and `captions` can override). Use it instead of placing each line as its own card |
| `margin` | 90 px per 1080 width | safe margin on each side for text |
| `logo` | none | `{"file", "width": 0.22, "pos": "top-center", "from", "to"}`; width is a fraction of the frame, pos is `top|center|bottom`-`left|center|right` |
| `captions` | none | `{"file": "captions.json", "anim": "highlight", "offset": 0, "font_size", "y", "accent", "stroke", "upper"}`; captions from `scripts/captions.py`, timed per word. `offset` shifts them if the audio starts later in the video |
| `music` | none | `{"file", "start", "volume"}` |
| `sfx_dir` | project folder | folder of sound-effect files |
| `duck` | 0.5 | music level while an effect plays |
| `sfx_gain` | 1.4 | base gain for effects |
| `cues` | `[]` | sound-effect cues |
| `voice` | `[]` | voiceover lines, same format as cues; music and effects dip under them |
| `voice_dir` | `sfx_dir` | folder of voiceover files |
| `voice_duck` | 0.3 | roughly how far music and effects drop while a voice line plays (0.3 = to about a third) |
| `loudness` | -14 | final loudness in LUFS (what Instagram, TikTok and YouTube play back at); `null` leaves the level as mixed |

## Shot
| key | default | meaning |
|---|---|---|
| `src`, `image` or `motion` | required | a video file, a still image, or an animated brand title: `{"title", "kicker", "subtitle", "accent", "bg", "ink", "font"}`. Titles are drawn by Python (no extra installs); add `"engine": "hyperframes"` to render with HyperFrames instead (Node.js 22+, ffprobe, internet) |
| `start` | 0 | where to start in the source, seconds |
| `dur` | required | length in the finished video, seconds |
| `cx`, `cy` | 0.5 | crop centre, 0 = left/top, 1 = right/bottom |
| `zoom` | 0.07 | slow push-in amount; 0 = none, 0.25 = strong |
| `speed` | 1.0 | 2.0 = double speed, 0.5 = slow motion (uses `dur * speed` seconds of source) |
| `fx` | `[]` | effects, applied in order |
| `transition` | cut | how this shot arrives: a name, or `{"type": name, "dur": 0.4}` |

Effects: `grade` `warm` `cool` `bw` `vignette` `grain` `sharpen` `glitch` `mirror` `flash` `dip` `shake` `reverse`.

Transitions: `fade` `fadeblack` `fadewhite` `wipeleft` `wiperight` `wipeup` `wipedown` `slideleft` `slideright` `slideup`
`slidedown` `circleopen` `circleclose` `dissolve` `pixelize` `radial` `zoomin` `smoothleft` `smoothright`.

A transition overlaps two shots, so the video gets shorter by the transition's length. Card and cue times refer to the finished timeline.

## Card
| key | default | meaning |
|---|---|---|
| `lines` | required | list of text lines; `[[words]]` use the accent colour |
| `from`, `to` | required | when it shows, seconds |
| `font_size` | 72 at 1080 wide | starting size; if any line is too wide for the safe width, every line of that card shrinks to the same size |
| `y` | 61% of height | top of the first line, pixels |
| `anim` | `fade` | `fade`, `slide_up`, `slide_down`, or animated text: `typewriter`, `words`, `highlight`, `karaoke` (words light up in turn, outlined), `pop`, `blocks` (each line on its own coloured block that wipes in; line 1 dark, later lines in the accent colour), `cinematic` (the phrase comes into focus, its letters spread apart and a soft accent glow stays behind the text) |
| `reveal` | automatic | seconds the animated reveal takes; it always ends before the card does |
| `upper` | project value | show the lines in capitals |
| `stroke` | project value | dark outline width in pixels (karaoke picks one automatically) |
| `line_gap` | project value (0.42) | space between this card's lines, as a share of the text size |
| `align` | `center` (`left` for blocks) | `left`, `center` or `right` |
| `font`, `cjk_font`, `font_index`, `accent`, `color` | project values | per-card overrides |

For a cinematic card, set `"anim": "cinematic"`. The `reveal` duration controls how quickly the letters settle. To use the same style for transcribed speech, set `captions.anim` to `cinematic`. Each phrase uses its caption start and end times and appears as a whole.

A card with `"box": [x, y, w, h]` (output pixels) instead of `lines` is a highlight box for screen recordings: a rounded outline that
lands with a small pulse, with an optional `label` above it and `color` (default: the accent). Hold it at least 1 s.

## Cue (also used for `voice` lines)
| key | default | meaning |
|---|---|---|
| `file` | required | audio file inside `sfx_dir` |
| `at` | required | when it starts in the video, seconds |
| `start`, `end` | whole file | part of the audio file to use |
| `gain` | 1.0 | multiplier on top of `sfx_gain` |
| `text` | none | voice lines only: the words spoken. `check.py --project` listens to the result and confirms each line is heard, and `locate.py` shows it |

## Ad plan (`plan.json`, used by `scripts/ad.py`)
Created by `ad.py new` from a recipe. Each beat has: `role`, `dur`, `guide` (what the recipe wants), `image_prompt`, `video_prompt`,
`text` (on-screen lines), `anim`, `vo` (voiceover line, optional), `sfx_prompt` (optional), `fx`, `transition`, and the file names the
assets must be saved to: `storyboard` (still), `file` (video), `vo_file`, `sfx_file`. `music.prompt` / `music.file` describe the music.
`brand` points to a brand kit like `brand.example.json`. A beat with `"logo": true` shows the brand logo.

## Versions
`build.py project.json --version [--note "what changed"]` writes `NAME_v01.mp4`, `NAME_v02.mp4`, ... next to `out`, a copy of the
project as `NAME_vNN.json`, one line per version in `versions.log`, and the newest copy at the plain `out` name. Earlier versions are
never overwritten, so any note the user made on an older version can still be looked up.

## Sound
Every input is converted to stereo first, so mono and stereo files mix at the same level. While a cue plays the music drops to
`duck`. While a voice line plays, music and effects are compressed under it. The mix is then measured and set to `loudness` LUFS in
two passes, with peaks kept below -1.5 dBTP. Voiceover from `ad.py` plans goes into `voice` automatically.

## Warnings
`build.py` prints `WARN` lines (the video is still made) when:
- a shot is shorter than 0.8 s, or two shots use the same part of a clip (or the same image);
- `shake` is on more than one shot, `flash` or `glitch` on more than two, or any of them is in `look`;
- a source has a very different shape from the frame and no `cx`/`cy` was set (check the subject is still in frame);
- a card has more than about 9 characters per second to read, a line shrank below 40 px (at 1080 wide), two cards show the same
  text, two cards overlap on screen, or a card covers the logo;
- the logo file has no transparent background;
- sound-effect cues or voice lines overlap, or one runs past the end of the video (it would be cut off);
- a highlight box shows for less than 1 s;
- there is less than 2 GB free for temporary files (below 0.5 GB the build stops before rendering).
