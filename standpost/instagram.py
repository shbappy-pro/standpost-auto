"""Cross-post to the Instagram professional account linked to the Facebook Page (same Page token).

Photos: Instagram needs a public image URL, so the card is uploaded to the Page as an unpublished
photo and Facebook's own URL is used. Reels: uploaded straight to Instagram (resumable upload).
Does nothing when no Instagram account is linked to the Page."""
import os
import time

import requests

from standpost.facebook import GRAPH

CAPTION_MAX = 2200


def _tok():
    return os.environ["FB_PAGE_TOKEN"].strip()


def _get(path, **params):
    params["access_token"] = _tok()
    r = requests.get(f"{GRAPH}/{path}", params=params, timeout=60)
    d = r.json()
    if r.status_code >= 400 or "error" in d:
        raise RuntimeError(f"Instagram error {r.status_code}: {str(d)[:300]}")
    return d


def _post(path, files=None, **data):
    data["access_token"] = _tok()
    r = requests.post(f"{GRAPH}/{path}", data=data, files=files, timeout=180)
    d = r.json()
    if r.status_code >= 400 or "error" in d:
        raise RuntimeError(f"Instagram error {r.status_code}: {str(d)[:300]}")
    return d


def account():
    """(id, username) of the linked Instagram account, or (None, None)."""
    d = _get(os.environ["FB_PAGE_ID"], fields="instagram_business_account{id,username}")
    a = d.get("instagram_business_account") or {}
    return a.get("id"), a.get("username")


def _caption(text):
    tags, out = 0, []
    for w in (text or "").split(" "):
        if w.startswith("#"):
            tags += 1
            if tags > 25:
                continue
        out.append(w)
    return " ".join(out)[:CAPTION_MAX]


def _wait(container, tries=60, every=5):
    for _ in range(tries):
        st = _get(container, fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the media ({st})")
        time.sleep(every)
    raise RuntimeError("Instagram took too long to process the media")


def publish_photo(image_path, caption):
    ig, _ = account()
    if not ig:
        return None
    with open(image_path, "rb") as fh:
        ph = _post(f"{os.environ['FB_PAGE_ID']}/photos", files={"source": fh}, published="false")
    imgs = _get(ph["id"], fields="images").get("images") or []
    url = max(imgs, key=lambda i: i.get("width", 0))["source"]
    c = _post(f"{ig}/media", image_url=url, caption=_caption(caption))["id"]
    _wait(c, tries=20, every=3)
    return _post(f"{ig}/media_publish", creation_id=c)["id"]


def publish_reel(video_path, caption):
    ig, _ = account()
    if not ig:
        return None
    c = _post(f"{ig}/media", media_type="REELS", upload_type="resumable", caption=_caption(caption),
              share_to_feed="true")["id"]
    size = os.path.getsize(video_path)
    with open(video_path, "rb") as fh:
        r = requests.post(f"https://rupload.facebook.com/ig-api-upload/{GRAPH.rsplit('/', 1)[-1]}/{c}",
                          headers={"Authorization": f"OAuth {_tok()}", "offset": "0", "file_size": str(size)},
                          data=fh, timeout=600)
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram upload failed {r.status_code}: {r.text[:300]}")
    _wait(c)
    return _post(f"{ig}/media_publish", creation_id=c)["id"]


def crosspost(media, caption, is_reel):
    """Best effort: returns a short Bangla status line (never raises)."""
    try:
        mid = publish_reel(media, caption) if is_reel else publish_photo(media, caption)
        return None if mid is None else f"📸 Instagram-এও পোস্ট হয়েছে (id {mid})"
    except Exception as e:  # noqa: BLE001
        return f"⚠️ Instagram-এ পোস্ট হয়নি: {str(e)[:200]}"
