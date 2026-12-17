"""Publish a reel to a Facebook Page with the official Graph API (free).

Needs: FB_PAGE_ID and FB_PAGE_TOKEN (a long-lived Page access token with
pages_show_list, pages_read_engagement, pages_manage_posts).
"""
import os
import time

import requests

API_VER = os.environ.get("FB_API_VERSION", "v25.0")
GRAPH = f"https://graph.facebook.com/{API_VER}"


def _check(r):
    if r.status_code >= 400:
        raise RuntimeError(f"Facebook API error {r.status_code}: {r.text[:500]}")
    return r.json()


def publish_reel(video_path, description, mode="publish", schedule_unix=None):
    """mode: publish | draft | schedule. Returns the video id."""
    page, token = os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"]
    start = _check(requests.post(f"{GRAPH}/{page}/video_reels",
                                 data={"upload_phase": "start", "access_token": token}, timeout=60))
    vid = start["video_id"]
    upload_url = start.get("upload_url") or f"https://rupload.facebook.com/video-upload/{API_VER}/{vid}"
    size = os.path.getsize(video_path)
    with open(video_path, "rb") as fh:
        _check(requests.post(upload_url, data=fh, timeout=600, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)}))
    finish = {"upload_phase": "finish", "video_id": vid, "access_token": token, "description": description}
    if mode == "draft":
        finish["video_state"] = "DRAFT"
    elif mode == "schedule" and schedule_unix:
        finish["video_state"] = "SCHEDULED"
        finish["scheduled_publish_time"] = str(int(schedule_unix))
    else:
        finish["video_state"] = "PUBLISHED"
    _check(requests.post(f"{GRAPH}/{page}/video_reels", data=finish, timeout=60))
    # wait for processing so failures show up in the log
    for _ in range(30):
        st = _check(requests.get(f"{GRAPH}/{vid}", params={"fields": "status", "access_token": token}, timeout=30))
        s = (st.get("status") or {})
        vs = s.get("video_status")
        if vs in ("ready", "published") or (s.get("publishing_phase") or {}).get("status") == "complete":
            break
        if vs == "error":
            raise RuntimeError(f"Facebook processing error: {s}")
        time.sleep(10)
    return vid


def publish_photo(image_path, caption):
    """Static image post on the Page feed. Returns the post id."""
    page, token = os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"]
    with open(image_path, "rb") as fh:
        res = _check(requests.post(f"{GRAPH}/{page}/photos", data={"caption": caption, "published": "true",
                                                                    "access_token": token},
                                   files={"source": fh}, timeout=120))
    return res.get("post_id") or res.get("id")


def check_token():
    page, token = os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"]
    return _check(requests.get(f"{GRAPH}/{page}", params={"fields": "name,followers_count", "access_token": token},
                               timeout=30))
