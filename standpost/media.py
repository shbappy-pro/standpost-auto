"""Pictures for the static posts: national flags, club crests, and free-licence photos.

- Flags: bundled PNGs in brand/flags (flag-icons, MIT; flags themselves are public domain).
- Crests: the logo URL the match API gives (ESPN / football-data.org), downloaded at run time.
- Photos: Wikipedia's lead image for a player or a stadium, used ONLY when Wikimedia Commons says
  the licence is free (CC0 / Public domain / CC BY / CC BY-SA). The credit line is returned with it
  and printed on the post. Never Google or press-agency photos.
Every function returns None when nothing suitable is found, so the design falls back cleanly.
"""
import io
import json
import os
import re

import requests
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLAGS = os.path.join(ROOT, "brand", "flags")
CACHE = os.path.join(ROOT, "output", "media_cache")
UA = {"User-Agent": "TheStandPostBot/1.0 (https://facebook.com/thestandpost; automated sports posts)"}
FREE = re.compile(r"^(cc0|public domain|pd|cc by(-sa)?( \d\.\d)?|cc-by(-sa)?-\d\.\d)", re.I)

_countries = None


def _get(url, **kw):
    r = requests.get(url, headers=UA, timeout=25, **kw)
    r.raise_for_status()
    return r


def _open(data, url=""):
    if url.lower().endswith(".svg") or data[:5] in (b"<?xml", b"<svg ") or b"<svg" in data[:300]:
        try:
            import cairosvg
            data = cairosvg.svg2png(bytestring=data, output_width=600)
        except Exception:  # noqa: BLE001 - no cairo: skip SVG crests
            return None
    return Image.open(io.BytesIO(data)).convert("RGBA")


def _cached(key, url):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, re.sub(r"[^\w.-]", "_", key)[-120:])
    if os.path.exists(path):
        with open(path, "rb") as fh:
            return fh.read()
    data = _get(url).content
    with open(path, "wb") as fh:
        fh.write(data)
    return data


# ---------------- flags ----------------

def country_code(name):
    global _countries
    if _countries is None:
        with open(os.path.join(FLAGS, "countries.json"), encoding="utf-8") as fh:
            _countries = {k.lower(): v for k, v in json.load(fh).items()}
    n = re.sub(r"\s+(U-?\d+|Women|W)$", "", (name or "").strip(), flags=re.I).lower()
    return _countries.get(n)


def flag(name):
    code = country_code(name)
    p = code and os.path.join(FLAGS, code + ".png")
    return Image.open(p).convert("RGBA") if p and os.path.exists(p) else None


# ---------------- crests ----------------

def crest(team):
    url = (team or {}).get("crest")
    if not url:
        return None
    try:
        return _open(_cached("crest_" + url.rsplit("/", 1)[-1], url), url)
    except Exception as e:  # noqa: BLE001
        print("  crest skipped:", e)
        return None


# ---------------- free-licence photos (Wikipedia / Wikimedia Commons) ----------------

def _strip_html(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


def wiki_photo(title, min_width=700):
    """(image, credit) for the lead picture of an English Wikipedia article, if freely licensed."""
    if not title:
        return None
    try:
        q = _get("https://en.wikipedia.org/w/api.php", params={
            "action": "query", "format": "json", "redirects": 1, "titles": title,
            "prop": "pageimages", "piprop": "name|original"}).json()
        page = next(iter((q.get("query") or {}).get("pages", {}).values()), {})
        name, orig = page.get("pageimage"), (page.get("original") or {})
        if not name or orig.get("width", 0) < min_width or name.lower().endswith((".svg", ".gif")):
            return None
        info = _get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "titles": "File:" + name, "prop": "imageinfo",
            "iiprop": "url|extmetadata", "iiurlwidth": 1400}).json()
        ii = (next(iter(info["query"]["pages"].values())).get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = _strip_html((meta.get("LicenseShortName") or {}).get("value"))
        if not FREE.match(lic or ""):
            print(f"  photo skipped ({title}): licence '{lic}' is not free")
            return None
        artist = _strip_html((meta.get("Artist") or {}).get("value"))[:40] or "Wikimedia Commons"
        url = ii.get("thumburl") or ii.get("url")
        img = _open(_cached("wiki_" + name, url), url)
        if img is None:
            return None
        credit = f"ছবি: {artist} / Wikimedia Commons ({lic})"
        return img, credit
    except Exception as e:  # noqa: BLE001
        print(f"  photo skipped ({title}): {e}")
        return None
