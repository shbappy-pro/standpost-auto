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


def _commons_api(params):
    """Commons API with polite retries (it rate-limits bursts)."""
    import time
    for attempt in range(4):
        r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=40, params=params)
        if r.status_code == 429 or "ratelimited" in r.text[:300]:
            wait = int(r.headers.get("retry-after", "0") or 0) or 5 * (attempt + 1)
            print(f"   commons busy (HTTP {r.status_code}), waiting {wait}s")
            time.sleep(min(wait, 30))
            continue
        data = r.json()
        if "error" in data:
            print("   commons error:", str(data["error"])[:150])
            if "busy" in str(data["error"]) and attempt < 3:
                time.sleep(8 * (attempt + 1))
                continue
        time.sleep(0.6)
        return data
    return {}


def _strip(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()


def looks_right(img, subject, strict=False):
    """Ask Gemini (vision) whether the photo shows the whole subject clearly - not a close-up part,
    not a diagram, no big text. Returns True when unsure (no key / error)."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return True
    import base64
    import json as _json
    small = img.copy()
    small.thumbnail((640, 640))
    buf = io.BytesIO()
    small.save(buf, "JPEG", quality=80)
    prompt = (f"Subject: {subject}. Does this photo show the WHOLE subject clearly (not only a close-up part of it), "
              "as a real photograph suitable for a Bangladeshi 80s-90s nostalgia post? Reject diagrams, maps, scans of "
              "documents, heavy text, people as the main focus, or blurry images. Give a lower score if it clearly "
              "belongs to a foreign context (foreign-language signs, Western streets) instead of Bangladesh/South Asia "
              "or a universal object. Answer JSON: {\"ok\": true/false, \"score\": 0-10}")
    body = {"contents": [{"parts": [{"text": prompt},
                                    {"inline_data": {"mime_type": "image/jpeg",
                                                     "data": base64.b64encode(buf.getvalue()).decode()}}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    for model in ("gemini-flash-latest", "gemini-flash-lite-latest"):
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              params={"key": key}, json=body, timeout=40)
            if r.status_code != 200:
                continue
            out = _json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
            out = out[0] if isinstance(out, list) else out
            ok = bool(out.get("ok")) and int(out.get("score", 0)) >= 6
            print(f"   vision check: ok={out.get('ok')} score={out.get('score')}")
            return ok
        except Exception as e:  # noqa: BLE001
            print("   vision check error:", str(e)[:80])
    print("   vision check unavailable ->", "reject" if strict else "accept")
    return not strict


def video_looks_right(path, subject):
    import subprocess
    frame = path + ".jpg"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "3", "-i", path, "-frames:v", "1", frame])
    if not os.path.exists(frame):
        return False
    return looks_right(Image.open(frame).convert("RGB"), subject, strict=True)


def commons_video(query, used=(), rnd=None, max_mb=40, subject=None, checks=2):
    """A freely licensed real video from Wikimedia Commons. Returns {"path","credit","id"} or None."""
    rnd = rnd or random.Random()
    try:
        data = _commons_api({
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
            "gsrsearch": f"{query} filetype:video", "gsrlimit": 25, "prop": "videoinfo|imageinfo",
            "viprop": "url|size|mediatype|extmetadata|derivatives", "iiprop": "extmetadata"})
        pages = list(((data.get("query") or {}).get("pages") or {}).values())
    except Exception as e:  # noqa: BLE001
        print(f"  commons video search failed ({query}): {e}")
        return None
    print(f"  commons video '{query}': {len(pages)} results")
    rnd.shuffle(pages)
    for p in pages:
        vi = (p.get("videoinfo") or [{}])[0]
        if p["title"] in used or vi.get("size", 0) > max_mb * 1024 * 1024:
            continue
        dur = float(vi.get("duration") or 0)
        if dur and not (6 <= dur <= 600):
            continue
        meta = vi.get("extmetadata") or ((p.get("imageinfo") or [{}])[0].get("extmetadata") or {})
        lic = _strip((meta.get("LicenseShortName") or {}).get("value"))
        if not FREE.match(lic or ""):
            continue
        derivs = vi.get("derivatives") or []
        pick = next((d["src"] for d in derivs if "720p" in d.get("transcodekey", "") and d["src"].endswith(".webm")), None) \
            or next((d["src"] for d in derivs if "480p" in d.get("transcodekey", "")), None) or vi.get("url")
        if not pick:
            continue
        from urllib.parse import urlparse
        ext = os.path.splitext(urlparse(pick).path)[1].lower()
        ext = ext if ext in (".webm", ".ogv", ".mp4", ".mov") else ".webm"
        path = f"/tmp/commons_video_{abs(hash(p['title'])) % 10**8}{ext}"
        try:
            with open(path, "wb") as fh:
                fh.write(requests.get(pick, headers=UA, timeout=300).content)
        except Exception as e:  # noqa: BLE001
            print("   video download failed:", str(e)[:100])
            continue
        if checks <= 0:
            return None
        checks -= 1
        if not video_looks_right(path, subject or query):
            continue
        artist = _strip((meta.get("Artist") or {}).get("value"))
        artist = re.sub(r"^(.{3,}?)\1+$", r"\1", artist)[:40] or "Wikimedia Commons"
        return {"path": path, "id": p["title"], "credit": f"ভিডিও: {artist} / Wikimedia Commons ({lic})"}
    return None


def commons_photo(query, used=(), min_w=1000, rnd=None, subject=None, checks=5):
    """Returns {"img","credit","title"} for a freely licensed photo matching the query, else None."""
    rnd = rnd or random.Random()
    try:
        data = _commons_api({
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
            "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": 30, "prop": "imageinfo",
            "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1600})
        pages = list(((data.get("query") or {}).get("pages") or {}).values())
    except Exception as e:  # noqa: BLE001
        print(f"  commons search failed ({query}): {e}")
        return None
    print(f"  commons '{query}': {len(pages)} results")
    if not pages and len(query.split()) > 2:
        return commons_photo(" ".join(query.split()[:2]), used, min_w, rnd, subject, checks)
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
        desc = _strip((meta.get("ImageDescription") or {}).get("value")).lower() + " " + p["title"].lower()
        if any(w in desc for w in ("logo", "map", "diagram", "screenshot", "poster", "detail", "close-up",
                                   "closeup", "macro", "interior of", "inside", "part of")):
            continue
        try:
            data = requests.get(ii.get("thumburl") or ii["url"], headers=UA, timeout=60).content
            img = Image.open(io.BytesIO(data)).convert("RGB")
        except Exception as e:  # noqa: BLE001
            print("   download failed:", str(e)[:100])
            continue
        if checks <= 0:
            return None
        checks -= 1
        if not looks_right(img, subject or query):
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


def pixabay_video(query, used=(), rnd=None):
    """Free Pixabay clip (Pixabay Content License). Returns {"path","credit","id"} or None."""
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return None
    rnd = rnd or random.Random()
    try:
        r = requests.get("https://pixabay.com/api/videos/", timeout=40,
                         params={"key": key, "q": query[:100], "per_page": 30, "safesearch": "true"})
        hits = [h for h in r.json().get("hits", []) if str(h["id"]) not in used and 6 <= h.get("duration", 0) <= 60]
    except Exception as e:  # noqa: BLE001
        print("  pixabay error:", str(e)[:100])
        return None
    print(f"  pixabay '{query}': {len(hits)} results")
    rnd.shuffle(hits)
    for h in hits[:4]:
        v = h.get("videos") or {}
        f = v.get("medium") or v.get("large") or v.get("small")
        if not f or not f.get("url"):
            continue
        path = f"/tmp/pixabay_{h['id']}.mp4"
        try:
            with open(path, "wb") as fh:
                fh.write(requests.get(f["url"], timeout=180).content)
        except Exception:  # noqa: BLE001
            continue
        if not video_looks_right(path, query):
            continue
        return {"path": path, "id": str(h["id"]), "credit": f"ভিডিও: {h.get('user') or 'Pixabay'} / Pixabay"}
    return None
