"""Static 4:5 image posts (1080x1350) for the Facebook feed — designed as posters, not reel frames.

Layouts
  result   scoreboard: team badges, big score (winner in green), status chip, scorers per team
  upcoming scoreboard with kick-off time (Dhaka) in the middle
  cricket  two score rows + result line
  news / history / other   editorial: tag, big headline with a green accent line, numbered facts

Brand: black #020202, neon green #00FF6A, Noto Sans Bengali; logo top-left, source + handle in the footer.
"""
import datetime as dt
import os
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from standpost import media

from standpost.video import (BG, BN, F_BLACK, F_BOLD, F_LATIN, F_MED, F_SEMI, F_XBOLD, GREEN, MUTED, WHITE, clean,
                             fit, logo_box, wrap)

W, H = 1080, 1350
M = 72                      # outer margin
PANEL = (12, 15, 14)
LINE = (255, 255, 255, 22)
DHAKA = dt.timezone(dt.timedelta(hours=6))
BN_MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর",
             "নভেম্বর", "ডিসেম্বর"]


def _bn(x):
    return str(x).translate(BN)


def _date_bn(d=None):
    d = d or dt.datetime.now(DHAKA)
    return f"{_bn(d.day)} {BN_MONTHS[d.month - 1]} {_bn(d.year)}"


def _hex(c, default=(120, 130, 140)):
    c = (c or "").lstrip("#")
    if len(c) != 6:
        return default
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _lum(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def _center(d, cx, y, text, font, fill):
    d.text((cx - font.getlength(text) / 2, y), text, font=font, fill=fill)


def _in_box(d, box, text, font, fill):
    """Text centred both ways inside a box, using the real glyph bounds (Bangla sits high otherwise)."""
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    x = (box[0] + box[2]) / 2 - (r - l) / 2 - l
    y = (box[1] + box[3]) / 2 - (b - t) / 2 - t
    d.text((x, y), text, font=font, fill=fill)


def _base():
    img = Image.new("RGBA", (W, H), BG + (255,))
    # soft green glow top-left + faint grid
    g = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
    ImageDraw.Draw(g).ellipse([-60, -70, 150, 120], fill=GREEN + (38,))
    img.alpha_composite(g.filter(ImageFilter.GaussianBlur(28)).resize((W, H), Image.BILINEAR))
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W, 54):
        gd.line([x, 0, x, H], fill=(255, 255, 255, 6))
    for y in range(0, H, 54):
        gd.line([0, y, W, y], fill=(255, 255, 255, 6))
    img.alpha_composite(grid)
    return img


def _chrome(img, tag, source, date_text=None):
    """Header (logo, tag, date) and footer (source, handle, green base line)."""
    d = ImageDraw.Draw(img)
    logo = logo_box(196)
    img.alpha_composite(logo, (M, 58))
    # tag pill on the right
    tag = clean(tag) or "দ্য স্ট্যান্ড পোস্ট"
    f = F_BOLD(28)
    tw = int(f.getlength(tag)) + 52
    x1 = W - M
    d.rounded_rectangle([x1 - tw, 62, x1, 112], radius=25, outline=GREEN, width=2)
    _in_box(d, [x1 - tw, 62, x1, 112], tag, f, WHITE)
    fd = F_MED(24)
    dt_txt = date_text or _date_bn()
    d.text((x1 - fd.getlength(dt_txt), 124), dt_txt, font=fd, fill=MUTED)
    d.line([M, 182, W - M, 182], fill=LINE, width=1)
    # footer (+ photo credit just above it)
    credit = img.info.get("credit")
    if credit:
        fc = F_MED(17)
        d.text((W - M - fc.getlength(credit), H - 132), credit, font=fc, fill=(150, 158, 152))
    d.line([M, H - 104, W - M, H - 104], fill=LINE, width=1)
    fs = F_MED(24)
    src = "সূত্র: " + (clean(source) or "দ্য স্ট্যান্ড পোস্ট ডেস্ক")
    d.text((M, H - 82), src, font=fs, fill=MUTED)
    handle = "facebook.com/thestandpost"
    fl = F_LATIN(22)
    d.text((W - M - fl.getlength(handle), H - 80), handle, font=fl, fill=GREEN)
    d.rectangle([0, H - 10, W, H], fill=GREEN)


def _panel(img, box, r=34):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle(box, radius=r, fill=PANEL + (228,), outline=(255, 255, 255, 26), width=2)
    ld.rounded_rectangle([box[0] + 60, box[1] - 1, box[2] - 60, box[1] + 3], radius=2, fill=GREEN + (255,))
    img.alpha_composite(layer)


def _badge(team, size=150):
    """Round team badge from the team colours + short name (no club crests: those are trademarks)."""
    s = size * 3
    cols = [_hex(c) for c in (team.get("colors") or [])] or [(120, 130, 140)]
    main = cols[0]
    if _lum(main) > 235 and team.get("alt"):          # white kit -> use the alt colour for contrast
        main = _hex(team["alt"], main)
    ring = _hex(team.get("alt"), (255, 255, 255)) if team.get("alt") else (255, 255, 255)
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, s - 1, s - 1], fill=ring)
    d.ellipse([14, 14, s - 15, s - 15], fill=main)
    abbr = team.get("abbr")
    if not abbr:
        words = re.findall(r"[A-Za-z]+", team.get("name", ""))
        abbr = "".join(w[0] for w in words[:3]) if len(words) > 1 else (words[0][:3] if words else "?")
        if abbr.upper() in ("ASS", "SEX", "FUK", "FAG", "NIG"):  # avoid awkward cuts
            abbr = abbr[:2]
    abbr = abbr.upper()[:4]
    f = F_LATIN(int(s * (0.30 if len(abbr) <= 3 else 0.24)))
    tc = (10, 10, 10) if _lum(main) > 160 else (255, 255, 255)
    l, t, r, b = f.getbbox(abbr)
    d.text(((s - (r - l)) / 2 - l, (s - (b - t)) / 2 - t), abbr, font=f, fill=tc)
    return im.resize((size, size), Image.LANCZOS)


# ---------------- pictures ----------------

def _fade(h, start=0.35, end=1.0, power=1.6):
    """Alpha ramp (top->bottom) used to melt a photo into the black page."""
    a = np.linspace(0, 1, h) ** power * (end - start) + start
    return (a * 255).astype(np.uint8)


def _cover(photo, w, h, focus_y=0.4):
    s = max(w / photo.width, h / photo.height)
    p = photo.resize((int(photo.width * s + 0.5), int(photo.height * s + 0.5)), Image.LANCZOS)
    x = (p.width - w) // 2
    y = int(max(0, min(p.height - h, (p.height - h) * focus_y)))
    return p.crop((x, y, x + w, y + h))


def _hero(img, photo, height, focus_y=0.35, dim=0.35, credit=None):
    """Full-width photo at the top that fades into the page; brand-green tint; optional credit."""
    ph = _cover(photo.convert("RGB"), W, height, focus_y)
    ph = Image.blend(ph, Image.new("RGB", ph.size, (0, 40, 22)), 0.12).convert("RGBA")
    shade = Image.new("RGBA", (W, height), BG + (0,))
    shade.putalpha(Image.fromarray(np.repeat(_fade(height, dim)[:, None], W, axis=1)))
    ph.alpha_composite(shade)
    top = Image.new("RGBA", (W, 220), (0, 0, 0, 0))   # keep the logo/date readable
    top.putalpha(Image.fromarray(np.repeat(np.linspace(200, 0, 220).astype(np.uint8)[:, None], W, axis=1)))
    ph.alpha_composite(top)
    img.alpha_composite(ph, (0, 0))
    img.info["credit"] = credit  # printed above the footer by _chrome


def _flag_split(fh, fa, height):
    """Both national flags side by side with a diagonal cut, blurred - a match 'versus' backdrop."""
    left = _cover(fh.convert("RGB"), W, height, 0.5).filter(ImageFilter.GaussianBlur(3))
    right = _cover(fa.convert("RGB"), W, height, 0.5).filter(ImageFilter.GaussianBlur(3))
    mask = Image.new("L", (W, height), 0)
    ImageDraw.Draw(mask).polygon([(W * 0.58, 0), (W, 0), (W, height), (W * 0.42, height)], fill=255)
    out = Image.composite(right, left, mask)
    d = ImageDraw.Draw(out)
    d.line([(W * 0.58, 0), (W * 0.42, height)], fill=GREEN, width=6)
    return out


def _color_split(h, a, height):
    ch = _hex((h.get("colors") or [None])[0], (40, 60, 50))
    ca = _hex((a.get("colors") or [None])[0], (40, 50, 60))
    out = Image.new("RGB", (W, height), ch)
    mask = Image.new("L", (W, height), 0)
    ImageDraw.Draw(mask).polygon([(W * 0.58, 0), (W, 0), (W, height), (W * 0.42, height)], fill=255)
    out = Image.composite(Image.new("RGB", (W, height), ca), out, mask)
    return out.filter(ImageFilter.GaussianBlur(2))


def _match_backdrop(item):
    """(picture, credit): flags for national teams, else a free stadium photo, else the team colours."""
    h, a = item["home"], item["away"]
    fh, fa = media.flag(h.get("name")), media.flag(a.get("name"))
    if fh and fa:
        return _flag_split(fh, fa, 860), None
    got = media.wiki_photo(item.get("venue")) if item.get("venue") else None
    if got:
        return got
    return _color_split(h, a, 860), None


def _emblem(team, size=150):
    """National flag in a ring, else the real club crest, else a colour badge."""
    fl = media.flag(team.get("name"))
    if fl:
        s = size * 3
        disc = ImageOps.fit(fl.convert("RGB"), (s, s), Image.LANCZOS).convert("RGBA")
        mask = Image.new("L", (s, s), 0)
        ImageDraw.Draw(mask).ellipse([10, 10, s - 11, s - 11], fill=255)
        out = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        ImageDraw.Draw(out).ellipse([0, 0, s - 1, s - 1], fill=(255, 255, 255, 255))
        out.paste(disc, (0, 0), mask)
        return out.resize((size, size), Image.LANCZOS)
    cr = media.crest(team)
    if cr is not None:
        box = cr.getbbox()
        cr = cr.crop(box) if box else cr
        cr.thumbnail((int(size * 0.92), int(size * 0.92)), Image.LANCZOS)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([8, 8, size - 8, size - 8], fill=(255, 255, 255, 40))
        out.alpha_composite(glow.filter(ImageFilter.GaussianBlur(12)))
        out.alpha_composite(cr, ((size - cr.width) // 2, (size - cr.height) // 2))
        return out
    return _badge(team, size)


def _team_block(img, d, team, name_bn, cx, top):
    img.alpha_composite(_emblem(team), (int(cx - 75), top))
    f = fit(name_bn, F_BOLD, 40, 300, 2, 28)
    y = top + 172
    for ln in wrap(name_bn, f, 300)[:2]:
        _center(d, cx, y, ln, f, WHITE)
        y += int(f.size * 1.3)


def _scorers(goals, team_name):
    out = []
    for g in goals or []:
        if g.get("team") != team_name:
            continue
        who = (g.get("player") or "").split()[-1] if g.get("player") else "?"
        extra = " (OG)" if "Own" in (g.get("type") or "") else (" (P)" if "Penalty" in (g.get("type") or "") else "")
        out.append(f"{who} {g.get('minute', '')}{extra}".strip())
    return out[:4]


def _headline_text(card, style="w", idx=None):
    ls = [l for l in (card.get("lines") or []) if clean(l[0])]
    if idx is not None:
        return clean(ls[idx][0]) if len(ls) > idx else ""
    return [clean(t) for t, s in ls if s == style]


def _fact_rows(img, d, points, y, bottom):
    """Numbered facts: green number, text, hairline between rows. Spreads rows out to fill the space."""
    f = F_SEMI(38)
    rows = []
    for p in points[:3]:
        p = clean(p)
        if p:
            rows.append(wrap(p, f, W - 2 * M - 100)[:2])
    if not rows:
        return y
    heights = [len(r) * 54 + 40 for r in rows]
    while rows and y + sum(heights) > bottom:
        rows.pop(), heights.pop()
    free = bottom - y - sum(heights)
    gap = min(free / (len(rows) + 1), 44) if rows else 0
    y += gap
    for i, (lines, h) in enumerate(zip(rows, heights)):
        d.text((M, y + 2), _bn(f"{i + 1:02d}"), font=F_BLACK(40), fill=GREEN)
        ty = y
        for ln in lines:
            d.text((M + 100, ty), ln, font=f, fill=WHITE)
            ty += 54
        y += h + gap
        if i < len(rows) - 1:
            d.line([M + 100, y - gap / 2 - 18, W - M, y - gap / 2 - 18], fill=LINE, width=1)
    return y


def _question(img, d, q, bottom):
    q = clean(q)
    if not q:
        return
    f = fit(q, F_BOLD, 34, W - 2 * M - 80, 1, 26)
    y = bottom - 96
    d.rounded_rectangle([M, y, W - M, y + 74], radius=37, fill=(6, 38, 22), outline=GREEN, width=2)
    _in_box(d, [M, y, W - M, y + 74], q, f, WHITE)



# ---------------- layouts ----------------

def _football(card, item, path):
    img = _base()
    h, a = item["home"], item["away"]
    hn, an = card.get("home_bn") or h["name"], card.get("away_bn") or a["name"]
    upcoming = item["kind"] == "upcoming"
    pic, credit = _match_backdrop(item)
    _hero(img, pic, 860, 0.5, 0.32, credit)
    _chrome(img, item.get("league") or card.get("tag"), item.get("source") or card.get("source"))
    d = ImageDraw.Draw(img)

    status = "আসন্ন ম্যাচ" if upcoming else "পূর্ণ সময়"
    f = F_BOLD(26)
    sw = f.getlength(status) + 44
    d.rounded_rectangle([W / 2 - sw / 2, 214, W / 2 + sw / 2, 260], radius=23, fill=GREEN)
    _in_box(d, [W / 2 - sw / 2, 214, W / 2 + sw / 2, 260], status, f, (0, 0, 0))

    top = 290
    bottom = top + (340 if upcoming or not item.get("goals") else 400)
    _panel(img, [M, top, W - M, bottom])
    d = ImageDraw.Draw(img)
    _team_block(img, d, h, hn, M + 170, top + 60)
    _team_block(img, d, a, an, W - M - 170, top + 60)
    if upcoming:
        tm = card.get("time") or ""
        if not tm and item.get("date_utc"):
            k = dt.datetime.fromisoformat(item["date_utc"].replace("Z", "+00:00")).astimezone(DHAKA)
            tm = _bn(k.strftime("%I:%M").lstrip("0"))
        _center(d, W / 2, top + 105, tm, F_BLACK(96), GREEN)
        _center(d, W / 2, top + 230, "বাংলাদেশ সময়", F_MED(28), MUTED)
    else:
        hs, as_ = str(h.get("score") or 0), str(a.get("score") or 0)
        fs = F_BLACK(150)
        win_h = h.get("winner") or (hs.isdigit() and as_.isdigit() and int(hs) > int(as_))
        win_a = a.get("winner") or (hs.isdigit() and as_.isdigit() and int(as_) > int(hs))
        sh, sa = _bn(hs), _bn(as_)
        l, t, r, b = d.textbbox((0, 0), "০", font=fs)
        mid = top + 52 + (t + b) / 2
        d.rounded_rectangle([W / 2 - 18, mid - 4, W / 2 + 18, mid + 4], radius=4, fill=MUTED)
        d.text((W / 2 - 46 - fs.getlength(sh), top + 52), sh, font=fs, fill=GREEN if win_h else WHITE)
        d.text((W / 2 + 46, top + 52), sa, font=fs, fill=GREEN if win_a else WHITE)
        # scorers under each team
        fsc = F_LATIN(22)
        for cx, team in ((M + 170, h), (W - M - 170, a)):
            y = top + 300
            for s in _scorers(item.get("goals"), team["name"])[:3]:
                _center(d, cx, y, "⚽ " if False else s, fsc, MUTED)
                y += 30

    # headline + facts
    head = ""
    for t, s in card.get("lines") or []:
        if s == "w" and "বনাম" not in t:
            head = clean(t)
    if upcoming:
        head = head if head and "বাংলাদেশ সময়" not in head else "কে জিতবে আজ?"
    pts = [p for p in (card.get("points") or []) if not clean(p).startswith("গোল:")]
    y = bottom + 50
    if head and not pts:  # nothing else to show: give the headline the room, centred
        f = fit(head, F_XBOLD, 80, W - 2 * M, 2, 48)
        n = len(wrap(head, f, W - 2 * M)[:2])
        area = (H - 130 - (100 if card.get("question") else 0)) - bottom
        y = bottom + max(40, (area - n * int(f.size * 1.28) - 40) // 2)
    if head:
        f = fit(head, F_XBOLD, 80 if not pts else 66, W - 2 * M, 2, 44)
        for ln in wrap(head, f, W - 2 * M)[:2]:
            _center(d, W / 2, y, ln, f, WHITE)
            y += int(f.size * 1.28)
        d.rectangle([W / 2 - 40, y + 8, W / 2 + 40, y + 14], fill=GREEN)
        y += 46
    bottom_area = H - 130 - (100 if card.get("question") else 0)
    _fact_rows(img, d, pts, y, bottom_area)
    _question(img, d, card.get("question"), H - 130)
    return img


def _cricket(card, item, path):
    img = _base()
    h, a = item["home"], item["away"]
    fh, fa = media.flag(h.get("name")), media.flag(a.get("name"))
    if fh and fa:
        _hero(img, _flag_split(fh, fa, 760), 760, 0.5, 0.55)
    hn, an = card.get("home_bn") or h["name"], card.get("away_bn") or a["name"]
    _chrome(img, card.get("tag") or item.get("league"), item.get("source") or card.get("source"))
    d = ImageDraw.Draw(img)
    league = clean(item.get("league") or "")
    if league:
        _center(d, W / 2, 214, league, F_SEMI(30), MUTED)
    top = 280
    for i, (team, name) in enumerate(((h, hn), (a, an))):
        y0 = top + i * 190
        _panel(img, [M, y0, W - M, y0 + 166], r=28)
        d = ImageDraw.Draw(img)
        img.alpha_composite(_emblem(team, 106), (M + 30, y0 + 30))
        fn = fit(name, F_BOLD, 44, 420, 1, 30)
        d.text((M + 160, y0 + 50), name, font=fn, fill=WHITE)
        sc = clean(team.get("score") or "")
        m = re.match(r"([\d/]+)\s*(\(.*\))?", sc)
        runs, extra = (m.group(1), (m.group(2) or "")) if m else (sc, "")
        extra = re.sub(r",?\s*target \d+", "", extra).replace("ov", "ওভার").replace("/50", "")
        fr = F_BLACK(76)
        col = GREEN if team.get("winner") else WHITE
        d.text((W - M - 36 - fr.getlength(_bn(runs)), y0 + 26), _bn(runs), font=fr, fill=col)
        if extra and extra != "()":
            fe = F_MED(24)
            d.text((W - M - 36 - fe.getlength(_bn(extra)), y0 + 118), _bn(extra), font=fe, fill=MUTED)
    y = top + 2 * 190 + 30
    head = _headline_text(card, "g")
    summary = clean(item.get("summary") or "")
    text = head[0] if head and head[0] != "ম্যাচ শেষ" else (summary or "ম্যাচ শেষ")
    f = fit(text, F_XBOLD, 60, W - 2 * M, 2, 40)
    for ln in wrap(text, f, W - 2 * M)[:2]:
        _center(d, W / 2, y, ln, f, GREEN)
        y += int(f.size * 1.3)
    y += 30
    pts = [p for p in card.get("points") or [] if not re.match(r"^.{1,30}:\s*[০-৯\d]", clean(p))]
    _fact_rows(img, d, pts, y, H - 130 - (100 if card.get("question") else 0))
    _question(img, d, card.get("question"), H - 130)
    return img


def _editorial(card, item, path):
    img = _base()
    got = media.wiki_photo(item.get("photo_of")) if item.get("photo_of") else None
    y = 236
    if got:
        _hero(img, got[0], 700, 0.22, 0.15, got[1])
        y = 540
    _chrome(img, card.get("tag"), item.get("source") or card.get("source"))
    d = ImageDraw.Draw(img)
    lines = [(clean(t), s) for t, s in (card.get("lines") or []) if clean(t)]
    # kicker (first white line when the card has 3 lines, e.g. a date in history posts)
    if len(lines) >= 3 and lines[0][1] == "w":
        d.text((M + 34, y), lines[0][0], font=F_BOLD(34), fill=MUTED)
        y += 64
        lines = lines[1:]
    top = y
    maxw = W - 2 * M - 34
    for t, s in lines:
        f = fit(t, F_BLACK, 92 if s == "g" else 84, maxw, 2, 52)
        for ln in wrap(t, f, maxw)[:2]:
            d.text((M + 34, y), ln, font=f, fill=GREEN if s == "g" else WHITE)
            y += int(f.size * 1.22)
    d.rectangle([M, top + 14, M + 9, y - 10], fill=GREEN)
    y += 44
    d.line([M, y, W - M, y], fill=LINE, width=1)
    y += 40
    bottom = H - 130 - (100 if card.get("question") else 0)
    _fact_rows(img, d, card.get("points") or [], y, bottom)
    _question(img, d, card.get("question"), H - 130)
    return img


def render(card, item, out_path):
    from standpost.textclean import clean_card
    card = clean_card(dict(card))
    item = item or {}
    kind, sport = item.get("kind"), item.get("sport")
    if kind in ("result", "upcoming") and sport == "football" and item.get("home"):
        img = _football(card, item, out_path)
    elif kind == "result" and sport == "cricket" and item.get("home"):
        img = _cricket(card, item, out_path)
    else:
        img = _editorial(card, item, out_path)
    img.convert("RGB").save(out_path, quality=93)
    return out_path
