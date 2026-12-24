"""Post a rendered story video (renders branch) as a Facebook reel + Instagram reel.
python scripts/post_story.py NAME VIDEO_PATH [schedule_unix]"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from standpost import facebook, instagram, telegram  # noqa: E402

name, video = sys.argv[1], sys.argv[2]
when = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else None
caption = json.load(open(f"data/stories/{name}.json", encoding="utf-8"))["caption"]
vid = facebook.publish_reel(video, caption, mode="schedule" if when else "publish", schedule_unix=when)
print("facebook reel", vid)
ig = None if when else instagram.crosspost(video, caption, True)
print(ig or "instagram: skipped (scheduled post)")
if telegram.enabled():
    telegram._api("sendMessage", data={"chat_id": os.environ["TELEGRAM_CHAT_ID"],
                  "text": f"✅ স্টোরি রিল {'শিডিউল' if when else 'পোস্ট'} হয়েছে: {name}\nhttps://www.facebook.com/reel/{vid}\n{ig or ''}"})
