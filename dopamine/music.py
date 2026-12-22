"""Background music for reels. Uses your own tracks in dopamine/music/<mood>*.mp3 if present
(only add music you have the rights to), otherwise generates an original soft pad that matches the mood."""
import glob
import os
import random
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
N = {"C3": 130.81, "D3": 146.83, "E3": 164.81, "F3": 174.61, "G3": 196.0, "A3": 220.0, "B3": 246.94,
     "C4": 261.63, "D4": 293.66, "E4": 329.63, "F4": 349.23, "G4": 392.0, "A4": 440.0, "B4": 493.88, "C5": 523.25}
# each mood: chord progression (3 notes each), seconds per chord
MOODS = {
    "warm":    ([("C3", "E4", "G4"), ("A3", "C4", "E4"), ("F3", "A4", "C5"), ("G3", "B4", "D4")], 4.0),
    "sad":     ([("A3", "C4", "E4"), ("F3", "A3", "C4"), ("C3", "E4", "G4"), ("G3", "B3", "D4")], 5.0),
    "playful": ([("C3", "E4", "G4"), ("F3", "A4", "C5"), ("G3", "B4", "D4"), ("C3", "E4", "G4")], 2.0),
    "dramatic": ([("A3", "C4", "E4"), ("E3", "G4", "B4"), ("F3", "A3", "C4"), ("E3", "G4", "B4")], 4.0),
}


def _note_expr(prog, idx, per):
    total = per * len(prog)
    expr = str(N[prog[-1][idx]])
    for k in range(len(prog) - 2, -1, -1):
        expr = f"if(lt(mod(t,{total}),{per * (k + 1)}),{N[prog[k][idx]]},{expr})"
    return expr


def generate(mood, seconds, out):
    prog, per = MOODS.get(mood, MOODS["warm"])
    env = f"(0.55-0.45*cos(2*PI*mod(t,{per})/{per}))"
    voices = []
    for i in range(3):
        f = _note_expr(prog, i, per)
        voices.append(f"(sin(2*PI*{f}*t)+0.3*sin(4*PI*{f}*t)+0.12*sin(6*PI*{f}*t))")
    bass = f"0.6*sin(2*PI*({_note_expr(prog, 0, per)})/2*t)"
    expr = f"0.09*{env}*({'+'.join(voices)}+{bass})"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
           f"aevalsrc='{expr}':s=44100:d={seconds:.1f}",
           "-af", "lowpass=f=1800,tremolo=f=0.25:d=0.15,aecho=0.8:0.7:120|260:0.3|0.2,"
                  "afade=t=in:d=1.5", "-ac", "2", out]
    subprocess.run(cmd, check=True)
    return out


def pick(mood, seconds, out, rnd=None):
    rnd = rnd or random.Random()
    own = glob.glob(os.path.join(HERE, "music", f"{mood}*.mp3")) or glob.glob(os.path.join(HERE, "music", "*.mp3"))
    if own:
        return rnd.choice(own), None
    return generate(mood, seconds, out), "original"
