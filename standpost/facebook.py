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


def publish_reel(video_path, description, mode="publish", schedule_unix=None, ai_label=True):
    """mode: publish | draft | schedule. Returns the video id.
    ai_label: Meta requires the "AI info" label on reels narrated with a realistic AI voice."""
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
    if ai_label:
        finish["is_ai_generated"] = "true"
    r = requests.post(f"{GRAPH}/{page}/video_reels", data=finish, timeout=60)
    if r.status_code >= 400 and ai_label and "is_ai_generated" in r.text:
        print("  AI label not accepted by this API version - publishing without it; add it in the app")
        finish.pop("is_ai_generated")
        r = requests.post(f"{GRAPH}/{page}/video_reels", data=finish, timeout=60)
    _check(r)
    if ai_label:
        try:  # second way Meta documents for video labels; harmless if already set
            requests.post(f"{GRAPH}/{vid}", data={"video_labels": '["LABELED_AI_GENERATED"]',
                                                   "access_token": token}, timeout=30)
        except requests.RequestException:
            pass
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


def delete_post(post_id):
    page, token = os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"]
    r = requests.delete(f"{GRAPH}/{post_id}", params={"access_token": token}, timeout=60)
    return _check(r)


def check_token():
    page, token = os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"]
    return _check(requests.get(f"{GRAPH}/{page}", params={"fields": "name,followers_count", "access_token": token},
                               timeout=30))


NEEDED = {"pages_manage_posts", "pages_read_engagement", "pages_show_list"}


def check_report():
    """Plain-Bangla report on the Page token: which Page, permissions, expiry. Never prints the token."""
    import datetime as _dt
    page, token = os.environ.get("FB_PAGE_ID"), os.environ.get("FB_PAGE_TOKEN")
    if not page or not token:
        return "❌ GitHub Secrets-এ FB_PAGE_ID বা FB_PAGE_TOKEN নেই।"
    info = check_token()
    dbg = _check(requests.get(f"{GRAPH}/debug_token", params={"input_token": token, "access_token": token},
                              timeout=30)).get("data", {})
    scopes = set(dbg.get("scopes") or [])
    missing = NEEDED - scopes
    exp = dbg.get("expires_at") or 0
    exp_txt = "কখনো শেষ হবে না" if not exp else _dt.datetime.utcfromtimestamp(exp).strftime("%Y-%m-%d") + " তারিখে শেষ হবে"
    lines = [f"পেজ: {info.get('name')} (ফলোয়ার {info.get('followers_count', '?')})",
             f"টোকেনের ধরন: {dbg.get('type', '?')}, মেয়াদ: {exp_txt}"]
    if dbg.get("type") != "PAGE":
        lines.append("⚠️ এটা পেজ টোকেন নয় — /me/accounts থেকে পেজের টোকেন নিন।")
    if missing:
        lines.append("⚠️ অনুমতি নেই: " + ", ".join(sorted(missing)))
    try:
        ig = requests.get(f"{GRAPH}/{page}", params={"fields": "instagram_business_account{username,followers_count},connected_instagram_account{username}",
                                                     "access_token": token}, timeout=30).json()
        iga = ig.get("instagram_business_account")
        if iga:
            lines.append(f"Instagram: @{iga.get('username')} (ফলোয়ার {iga.get('followers_count', '?')}) যুক্ত আছে")
        elif "error" in ig:
            lines.append("Instagram: দেখা যায়নি — " + str(ig["error"].get("message", ""))[:120])
        elif ig.get("connected_instagram_account"):
            lines.append("Instagram: @" + str(ig["connected_instagram_account"].get("username")) +
                         " যুক্ত, কিন্তু টোকেন দিয়ে পোস্ট করার অনুমতি নেই — টোকেন নতুন করে বানাতে হবে")
        else:
            lines.append("Instagram: এই পেজের সাথে কোনো Instagram প্রফেশনাল অ্যাকাউন্ট যুক্ত নেই")
        lines.append("Instagram অনুমতি: " + ", ".join(sorted(x for x in scopes if x.startswith("instagram"))) or "নেই")
    except Exception as e:  # noqa: BLE001
        lines.append(f"Instagram: যাচাই করা যায়নি ({e})")
    ok = dbg.get("is_valid") and not missing and dbg.get("type") == "PAGE"
    return ("✅ Facebook সংযোগ ঠিক আছে\n" if ok else "❌ Facebook সংযোগে সমস্যা\n") + "\n".join(lines)
