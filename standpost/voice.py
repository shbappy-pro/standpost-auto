"""Free Bangla voice-over with Microsoft Edge TTS (edge-tts), mixed with
optional background music from the music/ folder (use only royalty-free tracks)."""
import asyncio
import glob
import os
import random
import subprocess

VOICE = os.environ.get("TTS_VOICE") or "bn-BD-PradeepNeural"  # or bn-BD-NabanitaNeural (female)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True)
    return float(out.stdout.strip() or 0)


def make_audio(text, out_path, root, delay=1.2):
    """Returns (audio_path, seconds) or (None, 0) if voice/music not available."""
    voice_file = None
    if text and os.environ.get("VOICEOVER", "on") != "off":
        try:
            import edge_tts
            voice_file = out_path + ".voice.mp3"
            asyncio.run(edge_tts.Communicate(text, VOICE, rate="+8%").save(voice_file))
        except Exception as e:  # noqa: BLE001
            print("  voice-over skipped:", e)
            voice_file = None
    tracks = glob.glob(os.path.join(root, "music", "*.mp3"))
    music = random.choice(tracks) if tracks else None
    if not voice_file and not music:
        return None, 0
    vdur = duration(voice_file) + delay if voice_file else 0
    total = max(vdur + 1.5, 12)
    if voice_file and music:
        flt = (f"[0:a]adelay={int(delay * 1000)}|{int(delay * 1000)},volume=1.6[v];"
               f"[1:a]volume=0.18,atrim=0:{total}[m];[v][m]amix=inputs=2:duration=longest[a]")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", voice_file, "-stream_loop", "-1", "-i", music,
               "-filter_complex", flt, "-map", "[a]", "-t", f"{total:.2f}", out_path]
    elif voice_file:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", voice_file,
               "-af", f"adelay={int(delay * 1000)}|{int(delay * 1000)},apad", "-t", f"{total:.2f}", out_path]
    else:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", music,
               "-af", "volume=0.35", "-t", f"{total:.2f}", out_path]
    subprocess.run(cmd, check=True)
    return out_path, vdur
