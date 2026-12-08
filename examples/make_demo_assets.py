#!/usr/bin/env python3
"""Generate copyright-free practice media with ffmpeg (test patterns, a synth music bed, two effects).

  python3 examples/make_demo_assets.py        -> examples/demo_assets/
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from common import run

# Audio is written as WAV: it needs no encoder (ffmpeg's MP3 encoder asserts on some Windows machines).
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_assets")
os.makedirs(os.path.join(out, "sfx"), exist_ok=True)
V = ["-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p"]
# clip_c must visibly move: at gradients speed=0.05 a frame changed by under one 8-bit level, so x264 stored some frames
# as repeats (more or fewer with the encoder's thread count) and the stall check failed on random CI runs. At 0.2 it changes
# about 1-2 levels a frame, with no near-repeats even at -50 dB. The seed fixes the otherwise random colours and directions.
for name, src in [("clip_a", "testsrc2=s=1920x1080:r=30"), ("clip_b", "mandelbrot=s=1920x1080:r=30"), ("clip_c", "gradients=s=1920x1080:r=30:speed=0.2:seed=3")]:
    run(["-f", "lavfi", "-t", "8", "-i", src] + V + [os.path.join(out, name + ".mp4")])
run(["-f", "lavfi", "-t", "30", "-i", "sine=f=110:r=48000", "-f", "lavfi", "-t", "30", "-i", "sine=f=165:r=48000", "-f", "lavfi", "-t", "30", "-i", "sine=f=220:r=48000",
     "-filter_complex", "[0][1][2]amix=inputs=3:normalize=0,tremolo=f=2:d=0.6,volume=0.12,pan=stereo|c0=c0|c1=c0", os.path.join(out, "music.wav")])
run(["-f", "lavfi", "-t", "2", "-i", "anoisesrc=c=brown:r=48000:a=0.9",
     "-af", "afade=t=in:d=0.05,afade=t=out:st=0.3:d=1.7,pan=stereo|c0=c0|c1=c0", os.path.join(out, "sfx", "boom.wav")])
run(["-f", "lavfi", "-t", "1.2", "-i", "sine=f=660:r=48000",
     "-af", "vibrato=f=9:d=0.6,afade=t=out:st=0.2:d=1.0,volume=0.8,pan=stereo|c0=c0|c1=c0", os.path.join(out, "sfx", "chime.wav")])
run(["-f", "lavfi", "-t", "2", "-i", "sine=f=1000:r=48000",      # a stand-in "voice": a 1 kHz tone that pulses like speech
     "-af", "tremolo=f=4:d=0.9,afade=t=in:d=0.05,afade=t=out:st=1.8:d=0.2,volume=0.5,pan=stereo|c0=c0|c1=c0", os.path.join(out, "voice.wav")])
print("demo assets in", out)
