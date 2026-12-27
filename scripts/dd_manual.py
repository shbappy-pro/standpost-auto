"""Send a hand-made Dopamine Disk post (image + json with caption) to the DD Telegram bot for approval.
python scripts/dd_manual.py dopamine/manual/NAME"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dopamine import main as dd  # noqa: E402

base = sys.argv[1]
copy = json.load(open(base + ".json", encoding="utf-8"))
media = base + "_post.jpg" if os.path.exists(base + "_post.jpg") else base + "_post.mp4"
dd.send_for_review(media, base + ".jpg", copy, copy["caption"], "reel" if media.endswith(".mp4") else "image", regen=False)
print("sent for approval:", media)
