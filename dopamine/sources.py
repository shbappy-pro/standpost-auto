"""Free, properly licensed media for Dopamine Disk: Wikimedia Commons photos, Pexels videos,
and Bangladesh events from Wikipedia's "On this day" feed."""
import datetime as dt
import io
import os
import random
import re

import requests
from PIL import Image

UA = {"User-Agent": "DopamineDiskBot/1.0 (https://facebook.com/DopamineDisk; nostalgia posts)"}
FREE = re.compile(r"^(cc0|public domain|pd|no restrictions|cc by(-sa)?( \d\.\d)?|cc-by(-sa)?-\d\.\d)", re.I)


def _strip(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()


def commons_photo(query, used=(), min_w=1000, rnd=None):
    """Returns {"img","credit","title"} for a freely licensed photo matching the query, else None."""
    rnd = rnd or random.Random()
    try:
        r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=40, params={
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
            "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": 30, "prop": "imageinfo",
            "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1600})
        pages = list(((r.json().get("query") or {}).get("pages") or {}).values())
    except Exception as e:  # noqa: BLE001
        print(f"  commons search failed ({query}): {e}")
        return None
    print(f"  commons '{query}': {len(pages)} results")
    if not pages and len(query.split()) > 2:
        return commons_photo(" ".join(query.split()[:2]), used, min_w, rnd)
    rnd.shuffle(pages)
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        if p["title"] in used or ii.get("width", 0) < min_w or ii.get("mime") not in ("image/jpeg", "image/png"):
            continue
        if ii["width"] < ii["height"] * 0.6:  # skip very tall scans
            continue
        meta = ii.get("extmetadata") or {}
        lic = _strip((meta.get("LicenseShortName") or {}).get("value"))
        if not FREE.match(lic or ""):
            continue
        desc = _strip((meta.get("ImageDescription") or {}).get("value")).lower()
        if any(w in desc for w in ("logo", "map", "diagram", "screenshot", "poster")):
            continue
        try:
            data = requests.get(ii.get("thumburl") or ii["url"], headers=UA, timeout=60).content
            img = Image.open(io.BytesIO(data)).convert("RGB")
        except Exception as e:  # noqa: BLE001
            print("   download failed:", str(e)[:100])
            continue
        artist = _strip((meta.get("Artist") or {}).get("value"))
        artist = re.sub(r"^(.{3,}?)\1+$", r"\1", artist)[:40] or "Wikimedia Commons"
        return {"img": img, "title": p["title"], "credit": f"ছবি: {artist} / Wikimedia Commons ({lic})"}
    return None


def pexels_video(query, used=(), rnd=None):
    """Returns {"path","credit","id"} for a free Pexels clip (portrait preferred), else None."""
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    rnd = rnd or random.Random()
    r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": key}, timeout=40,
                     params={"query": query, "per_page": 20, "size": "medium"})
    vids = [v for v in r.json().get("videos", []) if str(v["id"]) not in used and 6 <= v.get("duration", 0) <= 60]
    rnd.shuffle(vids)
    for v in vids:
        files = sorted([f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")],
                       key=lambda f: abs((f.get("height") or 0) - 1280))
        if not files:
            continue
        path = f"/tmp/pexels_{v['id']}.mp4"
        with open(path, "wb") as fh:
            fh.write(requests.get(files[0]["link"], timeout=180).content)
        who = (v.get("user") or {}).get("name") or "Pexels"
        return {"path": path, "id": str(v["id"]), "credit": f"ভিডিও: {who} / Pexels"}
    return None


BD_WORDS = ("Bangladesh", "Dhaka", "Bengali", "Bangla", "Chittagong", "Sylhet", "East Pakistan")


def on_this_day(day=None, y0=1971, y1=2005):
    """Bangladesh-related events from Wikipedia's 'On this day' for this date, between y0 and y1."""
    day = day or dt.date.today()
    url = f"https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/all/{day:%m}/{day:%d}"
    try:
        data = requests.get(url, headers=UA, timeout=40).json()
    except Exception as e:  # noqa: BLE001
        print("  on-this-day error:", e)
        return []
    out = []
    for kind in ("selected", "events", "births", "deaths"):
        for ev in data.get(kind, []) or []:
            year, text = ev.get("year"), ev.get("text", "")
            if not year or not (y0 <= int(year) <= y1) or not any(w in text for w in BD_WORDS):
                continue
            page = (ev.get("pages") or [{}])[0]
            out.append({"kind": kind, "year": int(year), "text": text,
                        "page": page.get("titles", {}).get("normalized") or page.get("title"),
                        "url": ((page.get("content_urls") or {}).get("desktop") or {}).get("page")})
    return out
