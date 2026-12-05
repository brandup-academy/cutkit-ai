#!/usr/bin/env python3
"""Finish a video's sound: sound-effect cues and voiceover over its music bed, then set the overall loudness.

  python3 scripts/mix_sfx.py --video base.mp4 --out out.mp4 [--cues cues.json] [--voice voice.json]
                             [--sfx-dir DIR] [--voice-dir DIR] [--duck 0.5] [--gain 1.4] [--loudness -14 | --no-loudness]

cues.json / voice.json: [{"file": "roar.wav", "at": 39.7, "start": 0.0, "end": 6.0, "gain": 1.0}, ...]
  file  audio file (relative to --sfx-dir / --voice-dir)    at    position in the video, seconds
  start/end  part of the audio file to use (default: the whole file)        gain  optional multiplier
Music dips to `duck` while a sound effect plays. While a voice line plays, music and effects are compressed under
the voice so it stays clear. Every input is made stereo first, so mono and stereo files mix at the same level.
The result is normalised to `loudness` LUFS (default -14, what Instagram, TikTok and YouTube play back at) with a
two-pass measurement, and peaks are kept below -1.5 dBTP (aimed at -2.0, since AAC encoding raises them a little). The picture is copied, not re-encoded.
"""
import argparse, json, os, re, subprocess, sys
from common import run, info, ffmpeg

STEREO = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"

def _clip(idx, path, c, gain, label, vdur, voice=False):
    full = info(path)["duration"]
    s = float(c.get("start", 0.0)); e = float(c.get("end", full)); t = float(c["at"])
    if not 0 <= s < e:
        sys.exit(f"{label} ({c['file']}): need 0 <= start < end")
    if t >= vdur:
        sys.exit(f"{label} ({c['file']}): at={t} is past the end of the video ({vdur:.2f}s)")
    d = e - s
    fi, fo = (min(0.02, d / 4), min(0.08, d / 4)) if voice else (min(0.15, d / 3), min(0.4, d / 2))
    ms = int(round(t * 1000))
    return (f"[{idx}:a]atrim={s}:{e},asetpts=PTS-STARTPTS,{STEREO},volume={gain * float(c.get('gain', 1.0))},"
            f"afade=t=in:d={fi:.3f},afade=t=out:st={d - fo:.3f}:d={fo:.3f},adelay={ms}|{ms}"), t, d

def _graph(video, cues, voice, sfx_dir, voice_dir, duck, gain, voice_duck):
    """ffmpeg inputs and filter lines that end in [mix]."""
    vi = info(video); vdur = vi["duration"]
    ins, fc = ["-i", video], []
    if vi["has_audio"]:
        bed = "[0:a]"
    else:                                                   # silent picture: mix over silence
        ins += ["-f", "lavfi", "-t", vdur, "-i", "anullsrc=r=48000:cl=stereo"]; bed = "[1:a]"
    sfx, windows = [], []
    for i, c in enumerate(cues or []):
        ins += ["-i", os.path.join(sfx_dir, c["file"])]
        line, t, d = _clip(_count(ins) - 1, os.path.join(sfx_dir, c["file"]), c, gain, f"cue {i}", vdur)
        fc.append(line + f"[s{i}]"); sfx.append(f"[s{i}]")
        windows.append(f"between(t,{max(0, t - 0.15):.2f},{t + d + 0.15:.2f})")
    level = f",volume='if(gt({'+'.join(windows)},0),{duck},1)':eval=frame" if windows else ""
    fc.append(f"{bed}{STEREO}{level}[bed]")
    if sfx:
        fc.append(f"[bed]{''.join(sfx)}amix=inputs={len(sfx) + 1}:normalize=0:duration=first[ms]")
    else:
        fc.append("[bed]anull[ms]")
    vo = []
    for i, c in enumerate(voice or []):
        ins += ["-i", os.path.join(voice_dir, c["file"])]
        line, _, _ = _clip(_count(ins) - 1, os.path.join(voice_dir, c["file"]), c, 1.0, f"voice line {i}", vdur, voice=True)
        fc.append(line + f"[v{i}]"); vo.append(f"[v{i}]")
    if vo:
        if len(vo) > 1:
            fc.append(f"{''.join(vo)}amix=inputs={len(vo)}:normalize=0:duration=longest,apad,atrim=0:{vdur:.3f},asplit=2[vk0][vm]")
        else:
            fc.append(f"{vo[0]}apad,atrim=0:{vdur:.3f},asplit=2[vk0][vm]")
        fc.append("[vk0]volume=10,apad[vk]")             # the compressor listens to a +20 dB copy, so quiet recordings still trigger it
        # music and effects drop to about `voice_duck` of their level while the voice speaks: the compressor works hard
        # and `mix` keeps (1 - mix) of the dry signal, so the depth does not depend on how loud the voice file is
        wet = max(0.0, min(0.95, 1 - float(voice_duck)))
        # both inputs padded and the result trimmed: sidechaincompress stops early and drops the last ~0.4 s otherwise
        fc.append(f"[ms]apad[msp];[msp][vk]sidechaincompress=threshold=0.003:ratio=20:attack=20:release=350:knee=2:mix={wet:.2f},"
                  f"atrim=0:{vdur:.3f}[duck]")
        fc.append("[duck][vm]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95[mix]")
    else:
        fc.append("[ms]alimiter=limit=0.95[mix]")
    return ins, fc

def _count(ins):
    return sum(1 for a in ins if a == "-i")

def measure(ins, fc, target, tp=-1.5, lra=11):
    """First loudnorm pass: returns the measured values, or None for silence."""
    graph = ";".join(fc + [f"[mix]loudnorm=I={target}:TP={tp}:LRA={lra}:print_format=json[a]"])
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-nostats"] + [str(a) for a in ins] +
                       ["-filter_complex", graph, "-map", "[a]", "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr)
    if r.returncode != 0 or not m:
        sys.exit("ffmpeg failed while measuring loudness:\n" + r.stderr.strip()[-1500:])
    v = json.loads(m[-1])
    try:
        if float(v["input_i"]) < -60:
            return None
    except ValueError:                                      # "-inf": silence
        return None
    return v

def mix(video, out, cues=None, sfx_dir=".", duck=0.5, gain=1.4, voice=None, voice_dir=None, loudness=-14, voice_duck=0.3):
    voice_dir = voice_dir or sfx_dir
    ins, fc = _graph(video, cues, voice, sfx_dir, voice_dir, duck, gain, voice_duck)
    final = "[mix]anull[a]"
    if loudness not in (None, False):
        target = float(loudness); v = measure(ins, fc, target)
        if v:
            final = (f"[mix]loudnorm=I={target}:TP=-2.0:LRA=11:measured_I={v['input_i']}:measured_TP={v['input_tp']}:"
                     f"measured_LRA={v['input_lra']}:measured_thresh={v['input_thresh']}:offset={v['target_offset']}:linear=true,"
                     f"aresample=48000[a]")
            print(f"  loudness: {float(v['input_i']):.1f} LUFS measured, set to {target:g} LUFS")
    run(ins + ["-filter_complex", ";".join(fc + [final]), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    return out

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--video", required=True); p.add_argument("--out", required=True)
    p.add_argument("--cues"); p.add_argument("--voice")
    p.add_argument("--sfx-dir", default="."); p.add_argument("--voice-dir")
    p.add_argument("--duck", type=float, default=0.5); p.add_argument("--gain", type=float, default=1.4)
    p.add_argument("--loudness", type=float, default=-14); p.add_argument("--no-loudness", action="store_true")
    a = p.parse_args()
    def _load(f):
        if not f:
            return []
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    cues, voice = _load(a.cues), _load(a.voice)
    if not cues and not voice and a.no_loudness:
        sys.exit("nothing to do: give --cues and/or --voice, or leave loudness on")
    print("wrote", mix(a.video, a.out, cues, a.sfx_dir, a.duck, a.gain, voice=voice, voice_dir=a.voice_dir,
                       loudness=None if a.no_loudness else a.loudness))
