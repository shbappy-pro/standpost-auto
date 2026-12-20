"""Make short Bangla voice samples with the free Microsoft voices (used by the preview workflow)."""
import asyncio
import os
import sys

import edge_tts

OUT = sys.argv[1] if len(sys.argv) > 1 else "voices"
os.makedirs(OUT, exist_ok=True)
TEXT = ("আজ রাতে মুখোমুখি আর্সেনাল আর ম্যানচেস্টার ইউনাইটেড। টানা ছয় ম্যাচ অপরাজিত আর্সেনাল, "
        "কিন্তু ইউনাইটেডও ছন্দে আছে। কে জিতবে বলে মনে করেন? কমেন্টে জানান।")
VOICES = [("1_nabanita_normal", "bn-BD-NabanitaNeural", "+0%", "+0Hz"),
          ("2_nabanita_soft", "bn-BD-NabanitaNeural", "-4%", "-3Hz"),
          ("3_nabanita_news", "bn-BD-NabanitaNeural", "+8%", "+0Hz"),
          ("4_tanishaa_kolkata", "bn-IN-TanishaaNeural", "+0%", "+0Hz"),
          ("5_pradeep_current", "bn-BD-PradeepNeural", "+6%", "+0Hz")]


async def main():
    for name, voice, rate, pitch in VOICES:
        await edge_tts.Communicate(TEXT, voice, rate=rate, pitch=pitch).save(os.path.join(OUT, name + ".mp3"))
        print("ok", name)

asyncio.run(main())
