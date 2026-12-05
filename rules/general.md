# General editing rules

These apply to any short promo video. They are the reasons behind the tool's defaults.

## Frame
- Vertical is 1080x1920 for Reels, TikTok and Douyin. Feed is 1080x1350. Horizontal is 1920x1080.
- Keep text at least 90 px from the left and right edges of a 1080-wide frame (the tool's default margin). The app's like/comment/share column covers the right side, so keep key words short.
- Keep important text away from the very top and bottom of a vertical frame; the app draws its own captions and buttons there. Check on a phone.
- Safe zones are for text only. Never shrink the picture, add black bars or leave empty space to respect them: fill the frame and move the text.
- When the source has a different shape from the frame, much of it is cropped away. Check the subject (face, product, the button being explained) is still in frame, and set `cx`/`cy` if not.

## Text
- Only use words the owner wrote or approved.
- A typing animation must finish before the cut.
- One idea per card. If a line needs shrinking below about 40 px at 1080 wide, split it.
- Captions sit below faces and away from the centre of the action; move them with `y` when they cover something.
- Never show the same words twice, and never put a card on top of another card or the logo.
- Do not print URLs that cannot be tapped. Put the link in the caption or bio and say so.
- An end card carries one call to action, in at most two lines: no URL, no extra claims or numbers.

## Picture
- Open with the strongest image, not a logo or a black title card.
- No frozen or duplicated stretches: run `check.py` and look at the contact sheet.
- Use effects to support a moment (a flash on an impact, shake on an explosion). An effect on every shot reads as noise; repeated shaking or flashing reads as a glitch. Never flash between two parts of the same clip.
- Do not use the same footage twice in one video.
- Stutters of a tenth of a second are seen as "lag". `check.py` reports them; replace or retime the shot.

## Logos
- Use the real logo file, with a transparent background. Never type a brand name in a font as a stand-in.
- Do not let an image or video model draw a logo or a sign; overlay the real file. If a generated shot shows a wrong logo or someone else's signage, crop it out or cover it.

## AI-generated footage
Check every generated clip before using it:
- on-screen text, prices and currency, signs (generated text is often garbled or wrong for the market);
- extra limbs, duplicate people, faces that change between shots;
- props and products that change shape or colour between shots;
- action that reads backwards or unclearly (opening or closing? coming or going?);
- logos (see above).

## Sound
- Give each video in a set its own music.
- Put a sound effect where the action is visible; trim the effect so its loudest part lands on the action.
- Lower the music to about half while an effect plays.
- Voiceover is the most important sound: put it in `voice`, so music and effects dip under it. Voice lines must not overlap or run past the end of the video.
- Finished videos are set to -14 LUFS, the level Instagram, TikTok and YouTube play back at, so every version sounds the same.
- There is no short-clip exemption for commercial music: matching systems recognise a song in seconds. Use music you have the right to use.
- Measuring loudness is not listening. Play the result before publishing.

## Lessons from real edits
- Cutting into a shot or a voice file can cut off the first word: a Malay ad lost the start of its opening line this way. Run `check.py --project` and treat an "unclear" first line as a cut word: move the cut earlier, never just accept it.
- When music buries the voice in a long mix, lower `voice_duck` (for example 0.15) and listen again. One mix needed a fixed dip of about 14 dB under the voice.
- Two lines of one caption belong in one card: set the gap with `line_gap`. Placing each line as its own card sets off the overlap warning and drifts out of line.
- The first frame is the thumbnail in WhatsApp and Facebook link previews, and it is black when the video fades in. Put the cover there with `cover.py --into`.
- Chat apps and forms stop at 16-30 MB. Send a copy from `export.py --max-mb`, never a re-export by hand.
- A hold at the end of an animated title, before a cut or on the end card is not lag; `check.py` leaves it out. A repeat in the middle of moving picture is lag: fix it.

## Claims
- Only state numbers (time spent, cost, results) the owner has confirmed.
- Do not say something was AI-generated unless it was.
- Check that you have the right to publish the footage, music and fonts you use.
