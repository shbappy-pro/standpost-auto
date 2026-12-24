"""Download freely licensed Wikimedia Commons photos for story videos, plus a credits file.
python scripts/fetch_commons.py OUTDIR "query one" "query two" ...   (up to 6 candidates per query)"""
import io
import json
import os
import re
import sys

import requests
from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from dopamine.sources import FREE, UA, _commons_api, _strip  # noqa: E402


def main(out, queries):
    os.makedirs(out, exist_ok=True)
    credits, seen, n = {}, set(), 0
    for qi, q in enumerate(queries):
        data = _commons_api({"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
                             "gsrsearch": f"{q} filetype:bitmap", "gsrlimit": 30, "prop": "imageinfo",
                             "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1400})
        pages = sorted(((data.get("query") or {}).get("pages") or {}).values(), key=lambda p: p.get("index", 99))
        k = 0
        for p in pages:
            ii = (p.get("imageinfo") or [{}])[0]
            if k >= 6 or p["title"] in seen or ii.get("width", 0) < 800 or ii.get("mime") not in ("image/jpeg", "image/png"):
                continue
            meta = ii.get("extmetadata") or {}
            lic = _strip((meta.get("LicenseShortName") or {}).get("value"))
            if not FREE.match(lic or ""):
                continue
            try:
                img = Image.open(io.BytesIO(requests.get(ii.get("thumburl") or ii["url"], headers=UA, timeout=60).content))
                img = ImageOps.exif_transpose(img).convert("RGB")
            except Exception:  # noqa: BLE001
                continue
            seen.add(p["title"])
            name = f"q{qi}_{k}.jpg"
            img.save(os.path.join(out, name), quality=90)
            artist = re.sub(r"\s+", " ", _strip((meta.get("Artist") or {}).get("value")))[:60] or "Wikimedia"
            credits[name] = {"title": p["title"], "artist": artist, "license": lic, "query": q,
                             "desc": _strip((meta.get("ImageDescription") or {}).get("value"))[:200],
                             "date": _strip((meta.get("DateTimeOriginal") or {}).get("value"))[:30]}
            k += 1
            n += 1
        print(q, "->", k)
    json.dump(credits, open(os.path.join(out, "credits.json"), "w"), ensure_ascii=False, indent=1)
    print("total", n)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
