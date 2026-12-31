"""New Year 2027 posts.
  schedule_fb : schedule The Stand Post + Dopamine Disk Facebook photos for 00:00 Bangladesh time
  post_now    : post The Stand Post to Instagram at midnight (cron)"""
import json
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from standpost import instagram  # noqa: E402
from standpost.facebook import GRAPH  # noqa: E402

AT = 1798740000  # 2027-01-01 00:00 Asia/Dhaka
CAP = json.load(open("data/newyear/captions.json", encoding="utf-8"))
mode = sys.argv[1]


def schedule(page, token, img, caption):
    with open(img, "rb") as fh:
        r = requests.post(f"{GRAPH}/{page}/photos", timeout=120, files={"source": fh},
                          data={"caption": caption, "published": "false", "scheduled_publish_time": AT,
                                "unpublished_content_type": "SCHEDULED", "access_token": token})
    print(page, "scheduled:", r.status_code, r.text[:300])
    return r.ok


if mode == "schedule_fb":
    # already done on Dec 31 (Stand Post post 122160845583345498); Dopamine Disk posts at midnight instead
    sys.exit(0 if schedule(os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"], "data/newyear/standpost_ny2027.jpg",
                           CAP["standpost"]) else 1)
elif mode in ("post_now", "dd_only"):
    wait = AT - time.time()
    if wait > 0:
        print(f"waiting {wait/60:.1f} min until midnight")
        time.sleep(wait)
    ok = True
    # Dopamine Disk's app can't schedule (#3), so it publishes right at midnight instead
    with open("data/newyear/dopamine_ny2027.jpg", "rb") as fh:
        r = requests.post(f"{GRAPH}/{os.environ['DD_FB_PAGE_ID']}/photos", timeout=120, files={"source": fh},
                          data={"caption": CAP["dopamine"], "published": "true", "access_token": os.environ["DD_FB_PAGE_TOKEN"]})
    print("dopamine facebook:", r.status_code, r.text[:200])
    ok &= r.ok
    if mode == "dd_only":
        sys.exit(0 if ok else 1)
    try:
        print("instagram:", instagram.publish_photo("data/newyear/standpost_ny2027.jpg", CAP["standpost"]))
    except Exception as e:  # noqa: BLE001
        ok = False
        print("instagram FAILED:", e)
    sys.exit(0 if ok else 1)
