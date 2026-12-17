"""Free Bangla voice-over with Microsoft Edge TTS (edge-tts)."""
import asyncio
import os
import subprocess

VOICE = os.environ.get("TTS_VOICE") or "bn-BD-PradeepNeural"  # or bn-BD-NabanitaNeural (female)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True)
    return float(out.stdout.strip() or 0)


def make_voice(text, out_path):
    """Returns (voice_mp3_path, seconds) or (None, 0) if voice-over is off or fails."""
    if not text or os.environ.get("VOICEOVER", "on") == "off":
        return None, 0
    try:
        import edge_tts
        asyncio.run(edge_tts.Communicate(text, VOICE, rate="+6%").save(out_path))
        return out_path, duration(out_path)
    except Exception as e:  # noqa: BLE001
        print("  voice-over skipped:", e)
        return None, 0
