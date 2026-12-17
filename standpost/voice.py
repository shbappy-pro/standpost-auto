"""Bangla voice-over for the auto reels.

1. ElevenLabs (the same voice as the story videos) when ELEVENLABS_API_KEY and
   ELEVENLABS_VOICE_ID are set, up to a monthly character limit (config.json).
2. Otherwise, or if ElevenLabs fails / runs out of credit: free Microsoft Edge TTS.
"""
import asyncio
import datetime as dt
import os
import subprocess

import requests

VOICE = os.environ.get("TTS_VOICE") or "bn-BD-PradeepNeural"  # or bn-BD-NabanitaNeural (female)
EL_MODEL = os.environ.get("ELEVENLABS_MODEL") or "eleven_multilingual_v2"


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True)
    return float(out.stdout.strip() or 0)


def _elevenlabs(text, out_path):
    key, vid = os.environ.get("ELEVENLABS_API_KEY"), os.environ.get("ELEVENLABS_VOICE_ID")
    if not key or not vid:
        return False
    body = {"text": text, "model_id": EL_MODEL,
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "style": 0.2, "use_speaker_boost": True}}
    if EL_MODEL != "eleven_multilingual_v2":  # v3 / flash / turbo accept a forced language
        body["language_code"] = "bn"
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}?output_format=mp3_44100_128",
                      headers={"xi-api-key": key, "Content-Type": "application/json"}, json=body, timeout=90)
    if r.status_code != 200:
        print("  ElevenLabs failed, using Microsoft voice:", r.status_code, r.text[:200])
        return False
    with open(out_path, "wb") as fh:
        fh.write(r.content)
    return True


def make_voice(text, out_path, state=None, cfg=None):
    """Returns (voice_mp3_path, seconds) or (None, 0) if voice-over is off or fails."""
    if not text or os.environ.get("VOICEOVER", "on") == "off":
        return None, 0
    # ElevenLabs within this month's limit
    limit = (cfg or {}).get("elevenlabs_reel_chars_per_month", 8000)
    month = dt.datetime.utcnow().strftime("%Y-%m")
    used = (state or {}).get("el_chars", {}).get(month, 0)
    if used + len(text) <= limit:
        try:
            if _elevenlabs(text, out_path):
                if state is not None:
                    state["el_chars"] = {month: used + len(text)}
                print(f"  voice: ElevenLabs ({used + len(text)}/{limit} chars this month)")
                return out_path, duration(out_path)
        except Exception as e:  # noqa: BLE001
            print("  ElevenLabs error, using Microsoft voice:", e)
    elif os.environ.get("ELEVENLABS_API_KEY"):
        print(f"  ElevenLabs monthly limit reached ({used}/{limit}) - using Microsoft voice")
    try:
        import edge_tts
        asyncio.run(edge_tts.Communicate(text, VOICE, rate="+6%").save(out_path))
        print("  voice: Microsoft", VOICE)
        return out_path, duration(out_path)
    except Exception as e:  # noqa: BLE001
        print("  voice-over skipped:", e)
        return None, 0
