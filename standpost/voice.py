"""Bangla voice-over for the auto reels.

1. ElevenLabs (Snigdha) only if ELEVENLABS_API_KEY + ELEVENLABS_VOICE_ID are set, within a monthly limit.
2. Google Gemini TTS, voice "Leda", told to speak warm Dhaka-accent Bangla (free tier, GEMINI_API_KEY).
3. If both fail: free Microsoft Edge TTS (Nabanita, soft).
"""
import asyncio
import base64
import datetime as dt
import os
import subprocess

import requests

VOICE = os.environ.get("TTS_VOICE") or "bn-BD-NabanitaNeural"
GEMINI_VOICE = os.environ.get("GEMINI_VOICE") or "Leda"
GEMINI_TTS_MODELS = ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]
STYLE = ("Read this in natural Bangladeshi Bangla (Dhaka accent, not Kolkata, no English accent), "
         "like a warm, expressive female sports presenter on Bangladeshi TV - emotional and engaging, "
         "clear pronunciation, natural pauses:\n\n")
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


def _gemini(text, out_path):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return False
    body = {"contents": [{"parts": [{"text": STYLE + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEMINI_VOICE}}}}}
    for model in GEMINI_TTS_MODELS:
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              params={"key": key}, json=body, timeout=120)
        except requests.RequestException as e:
            print(f"  Gemini TTS {model}: {type(e).__name__}")
            continue
        if r.status_code != 200:
            print(f"  Gemini TTS {model}: HTTP {r.status_code} {r.text[:120]!r}")
            continue
        try:
            part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
        except (KeyError, IndexError):
            continue
        raw = out_path + ".pcm"
        with open(raw, "wb") as fh:
            fh.write(base64.b64decode(part["data"]))
        rate = "24000"
        m = __import__("re").search(r"rate=(\d+)", part.get("mimeType", ""))
        if m:
            rate = m.group(1)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", rate, "-ac", "1", "-i", raw,
                        "-b:a", "160k", out_path], check=True)
        os.remove(raw)
        print(f"  voice: Gemini {model} / {GEMINI_VOICE}")
        return True
    return False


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
        print(f"  ElevenLabs monthly limit reached ({used}/{limit})")
    try:
        if _gemini(text, out_path):
            return out_path, duration(out_path)
    except Exception as e:  # noqa: BLE001
        print("  Gemini TTS error:", e)
    try:
        import edge_tts
        asyncio.run(edge_tts.Communicate(text, VOICE, rate="-4%", pitch="-3Hz").save(out_path))
        print("  voice: Microsoft", VOICE)
        return out_path, duration(out_path)
    except Exception as e:  # noqa: BLE001
        print("  voice-over skipped:", e)
        return None, 0
