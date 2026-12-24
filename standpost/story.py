"""Long-form story video (up to ~2 minutes) made of several infographic scenes.

python -m standpost.story data/stories/ronaldo.json output/ronaldo.mp4

Each scene = one card (same layout as the reels) + its own Bangla voice-over.
Scene length follows its voice-over. Music + sound effects run across the whole video.
"""
import json
import os
import subprocess
import sys

import numpy as np

from . import video, voice

MAX_SECONDS = 119


def tts_all(scenes, workdir, rate):
    out = []
    for i, sc in enumerate(scenes):
        path, sec = (None, 0)
        if sc.get("voice_file") and os.path.exists(sc["voice_file"]):  # e.g. ElevenLabs recording
            path = sc["voice_file"]
            tempo = 1 + int(rate.strip("+%")) / 100
            if tempo != 1:  # same voice, a little faster (pitch kept)
                path = os.path.join(workdir, f"v{i}_{rate.strip('+%')}.wav")
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", sc["voice_file"], "-af", f"atempo={tempo:.2f}",
                                path], check=True)
            out.append((path, voice.duration(path)))
            continue
        if sc.get("voice") and os.environ.get("VOICEOVER", "on") != "off":
            try:
                import asyncio
                import edge_tts
                path = os.path.join(workdir, f"v{i}.mp3")
                asyncio.run(edge_tts.Communicate(sc["voice"], voice.VOICE, rate=rate).save(path))
                sec = voice.duration(path)
            except Exception as e:  # noqa: BLE001
                print("  voice skipped:", e)
                path, sec = None, 0
        out.append((path, sec))
    return out


def render_story(story_path, out_path):
    story = json.load(open(story_path, encoding="utf-8"))
    scenes = story["scenes"]
    work = out_path + "_parts"
    os.makedirs(work, exist_ok=True)

    # record missing voice-overs once with ElevenLabs (or Gemini), so speed-ups only re-time them
    for i, sc in enumerate(scenes):
        if sc.get("voice") and not (sc.get("voice_file") and os.path.exists(sc["voice_file"])):
            for name, fn in (("ElevenLabs", voice._elevenlabs), ("Gemini", voice._gemini)):
                out = os.path.join(work, f"rec{i}.{'mp3' if name == 'ElevenLabs' else 'wav'}")
                try:
                    if fn(sc["voice"], out) and voice.duration(out) > 0.5:
                        sc["voice_file"] = out
                        print(f"  scene {i}: {name} voice")
                        break
                except Exception as e:  # noqa: BLE001
                    print(f"  scene {i}: {name} failed:", e)
    # voice-over first: its length decides each scene's length
    recorded = all(sc.get("voice_file") for sc in scenes)
    rates = ("+0%", "+5%", "+10%", "+14%", "+18%", "+22%", "+26%") if recorded else ("+8%", "+16%", "+24%")
    for rate in rates:
        voices = tts_all(scenes, work, rate)
        reels = [video.Reel(sc["card"]) for sc in scenes]
        lens = []
        for reel, (vpath, vsec) in zip(reels, voices):
            pad = 1.0 if recorded else 1.4
            lens.append(max(reel.end_t + 1.6, vsec + pad if vpath else reel.end_t + 3.0, 6.0))
        if sum(lens) <= MAX_SECONDS or not any(v[0] for v in voices):
            break
        print(f"  {sum(lens):.0f}s is too long - speaking faster")
    total = sum(lens)
    print(f"  story length: {total:.1f}s in {len(scenes)} scenes")

    # video: one file per scene, then join without re-encoding
    parts, offset, sfx = [], 0.0, []
    for i, (reel, ln) in enumerate(zip(reels, lens)):
        part = os.path.join(work, f"s{i:02d}.mp4")
        tmp = part[:-4] + ".tmp.mp4"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{video.W}x{video.H}", "-r", str(video.FPS), "-i", "-",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-maxrate", "2500k", "-bufsize", "5000k", "-pix_fmt", "yuv420p", tmp]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        n = int(round(ln * video.FPS))
        reel.start_clip(ln)
        for f in range(n):
            t = f / video.FPS
            fr = reel.frame(t, ln, progress=(offset + t) / total)
            if t < 0.25 and i:  # quick fade-in from black between scenes
                fr = video.Image.blend(video.Image.new("RGBA", fr.size, (0, 0, 0, 255)), fr, t / 0.25)
            if t > ln - 0.25:
                fr = video.Image.blend(video.Image.new("RGBA", fr.size, (0, 0, 0, 255)), fr, max(0, (ln - t) / 0.25))
            proc.stdin.write(fr.convert("RGB").tobytes())
        proc.stdin.close()
        if reel.clip:
            reel.clip.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed on scene %d" % i)
        os.replace(tmp, part)
        parts.append(part)
        sfx += [(offset + s, k) for s, k in reel.sfx]
        offset += n / video.FPS
    listfile = os.path.join(work, "list.txt")
    with open(listfile, "w") as fh:
        fh.writelines(f"file '{os.path.abspath(p)}'\n" for p in parts)
    joined = os.path.join(work, "joined.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listfile,
                    "-c", "copy", joined], check=True)

    # sound: all voice-overs placed at their scene start, music + effects under them
    sr = video.SR
    vtrack = np.zeros(int(offset * sr) + sr)
    start = 0.0
    for (path, sec), ln in zip(voices, lens):
        if path:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(sr), "-"],
                                 capture_output=True, check=True).stdout
            v = np.frombuffer(raw, np.int16).astype(np.float64) / 32768
            i0 = int((start + 0.7) * sr)
            vtrack[i0:i0 + len(v)] += v[:max(0, len(vtrack) - i0)]
        start += int(round(ln * video.FPS)) / video.FPS
    vwav = os.path.join(work, "voice.wav")
    video.write_wav(vwav, np.clip(vtrack, -1, 1))
    mix = video.soundtrack(offset, sfx, vwav if any(p for p, _ in voices) else None, voice_delay=0.0,
                           music_path=story.get("music"))
    awav = os.path.join(work, "mix.wav")
    video.write_wav(awav, mix)
    tmp = out_path[:-4] + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", joined, "-i", awav, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", tmp],
                   check=True)
    os.replace(tmp, out_path)
    return offset, story


if __name__ == "__main__":
    secs, st = render_story(sys.argv[1], sys.argv[2])
    print(f"done: {sys.argv[2]} ({secs:.1f}s)")
    if len(sys.argv) > 3 and sys.argv[3] == "--telegram":
        from . import telegram
        if telegram.enabled():
            telegram.send_manual(sys.argv[2], st.get("caption", ""), ["✅ সব তথ্য প্রকাশিত সূত্র থেকে যাচাই করা"],
                                 st.get("title", "Story"))
            print("sent to Telegram")
