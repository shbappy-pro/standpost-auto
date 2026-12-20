"""Bangla voice samples with Gemini TTS (free tier, uses GEMINI_API_KEY)."""
import base64
import os
import subprocess
import sys

import requests

OUT = sys.argv[1] if len(sys.argv) > 1 else "voices"
os.makedirs(OUT, exist_ok=True)
KEY = os.environ["GEMINI_API_KEY"]
TEXT = ("আজ রাতে মুখোমুখি আর্সেনাল আর ম্যানচেস্টার ইউনাইটেড। টানা ছয় ম্যাচ অপরাজিত আর্সেনাল, "
        "কিন্তু ইউনাইটেডও ছন্দে আছে। কে জিতবে বলে মনে করেন? কমেন্টে জানান।")
STYLE = ("Read this in natural Bangladeshi Bangla (Dhaka accent, not Kolkata, no English accent), "
         "like a warm, expressive female sports presenter on Bangladeshi TV - emotional and engaging, "
         "clear pronunciation, natural pauses:\n\n")
MODELS = ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"]
VOICES = ["Kore", "Aoede", "Leda", "Zephyr", "Sulafat"]

ok_model = None
for model in MODELS:
    for voice in VOICES if ok_model in (None, model) else []:
        body = {"contents": [{"parts": [{"text": STYLE + TEXT}]}],
                "generationConfig": {"responseModalities": ["AUDIO"],
                                     "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          params={"key": KEY}, json=body, timeout=120)
        if r.status_code != 200:
            print("FAIL", model, voice, r.status_code, r.text[:200])
            break
        part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
        pcm = base64.b64decode(part["data"])
        name = f"gemini_{model.split('-')[1]}_{voice}"
        raw = os.path.join(OUT, name + ".pcm")
        open(raw, "wb").write(pcm)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", raw,
                        "-b:a", "128k", os.path.join(OUT, name + ".mp3")], check=True)
        os.remove(raw)
        print("ok", name, part.get("mimeType"))
        ok_model = model
    if ok_model:
        break
