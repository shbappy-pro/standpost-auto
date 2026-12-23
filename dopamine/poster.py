"""Dopamine Disk post designs (1080x1350): an old film print with a date stamp, warm grain and Bangla serif type."""
import datetime as dt
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")
ROOT = os.path.dirname(HERE)
W, H = 1080, 1350

CREAM = (243, 232, 208)
PAPER = (236, 224, 197)
INK = (43, 28, 20)
MAROON = (128, 28, 30)
MUSTARD = (230, 170, 40)
STAMP = (255, 138, 36)


def _f(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size, layout_engine=ImageFont.Layout.RAQM)


def BN(size): return _f("NotoSerifBengali-ExtraBold.ttf", size)
def BN_B(size): return _f("NotoSerifBengali-Bold.ttf", size)
def LAT(size): return _f("Playfair-BlackItalic.ttf", size)
def TYPE(size): return _f("SpecialElite.ttf", size)
def SANS(size): return ImageFont.truetype(os.path.join(ROOT, "fonts", "HindSiliguri_600SemiBold.ttf"), size,
                                          layout_engine=ImageFont.Layout.RAQM)


def PLAY(size): return _f("Playfair-Bold.ttf", size)


def logo(d, x, y, scale=1.0, color=None):
    """Wordmark like the page's own: a small vinyl disk + DOPAMINE / disk."""
    color = color or INK
    r = int(26 * scale)
    cx, cy = x + r, y + r
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(30, 22, 18))
    for k in (0.78, 0.6):
        rr = int(r * k)
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(70, 60, 55), width=1)
    rl = int(r * 0.36)
    d.ellipse((cx - rl, cy - rl, cx + rl, cy + rl), fill=MAROON)
    d.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=CREAM)
    tx = x + 2 * r + int(12 * scale)
    d.text((tx, y - int(4 * scale)), "DOPAMINE", font=PLAY(int(34 * scale)), fill=color)
    d.text((tx + 4, y + int(38 * scale)), "d   i   s   k", font=TYPE(int(20 * scale)), fill=(120, 90, 70))


def keep_together(text, phrase):
    """Joins the highlight phrase with no-break spaces so wrapping never splits it."""
    if phrase and phrase in text:
        return text.replace(phrase, phrase.replace(" ", "\u00a0")), phrase.replace(" ", "\u00a0")
    return text, None


def headline(d, lines, font, x, y, highlight=None, fill=None, hl_fill=None, hl_text=None, center=False, width=None,
             gap=1.32):
    """Draws wrapped headline lines; the highlight phrase gets a filled box (like the page's old template)."""
    fill, hl_fill, hl_text = fill or INK, hl_fill or (196, 150, 90), hl_text or (40, 25, 15)
    for line in lines:
        lw = d.textlength(line, font=font)
        lx = x + ((width - lw) / 2 if center and width else 0)
        if highlight and highlight in line:
            pre = line.split(highlight, 1)[0]
            px = lx + d.textlength(pre, font=font)
            hw = d.textlength(highlight, font=font)
            d.rounded_rectangle((px - 10, y + font.size * 0.12, px + hw + 10, y + font.size * 1.28), radius=10,
                                fill=hl_fill)
            d.text((lx, y), pre, font=font, fill=fill)
            d.text((px, y), highlight, font=font, fill=hl_text)
            d.text((px + hw, y), line.split(highlight, 1)[1], font=font, fill=fill)
        else:
            d.text((lx, y), line, font=font, fill=fill)
        y += int(font.size * gap)
    return y


def _wrap(draw, text, font, width):
    lines, cur = [], ""
    for word in [w for w in text.split(" ") if w]:
        t = (cur + " " + word).strip()
        if draw.textlength(t, font=font) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _fit(draw, text, maker, width, max_lines, start, low):
    size = start
    while size > low:
        f = maker(size)
        lines = _wrap(draw, text, f, width)
        if len(lines) <= max_lines:
            return f, lines
        size -= 4
    f = maker(low)
    return f, _wrap(draw, text, f, width)[:max_lines]


def _grain(img, amount=18):
    noise = Image.effect_noise(img.size, amount).convert("L")
    noise = ImageOps.autocontrast(noise)
    grain = Image.merge("RGB", (noise, noise, noise))
    return Image.blend(img, Image.composite(img, grain, Image.new("L", img.size, 235)), 0.35)


def _film_look(photo):
    """Warm, slightly faded Kodak-style grade."""
    r, g, b = photo.split()
    r = r.point(lambda v: min(255, int(v * 1.04 + 8)))
    g = g.point(lambda v: int(v * 0.98 + 6))
    b = b.point(lambda v: int(v * 0.86 + 14))
    photo = Image.merge("RGB", (r, g, b))
    return Image.blend(photo, Image.new("RGB", photo.size, (60, 40, 25)), 0.06)


def _cover(img, w, h, focus_y=0.5):
    s = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * s + 0.5), int(img.height * s + 0.5)), Image.LANCZOS)
    x = (img.width - w) // 2
    y = int((img.height - h) * focus_y)
    return img.crop((x, y, x + w, y + h))


def _vignette(size, strength=170):
    w, h = size
    m = Image.new("L", (w // 8, h // 8), 0)
    d = ImageDraw.Draw(m)
    d.ellipse((-w // 40, -h // 40, w // 8 + w // 40, h // 8 + h // 40), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(w // 60)).resize(size, Image.LANCZOS)
    return ImageOps.invert(m).point(lambda v: v * strength // 255)


def _tape(w=150, h=46, angle=0):
    t = Image.new("RGBA", (w, h), (232, 214, 170, 170))
    td = ImageDraw.Draw(t)
    for x in range(0, w, 6):
        td.line((x, 0, x, h), fill=(255, 255, 255, 18))
    return t.rotate(angle, resample=Image.BICUBIC, expand=True)


def render(card, photo_path, out_path, when=None):
    from standpost.textclean import clean_card
    card = clean_card(dict(card))
    """Scrapbook page: the whole photo (never cropped) as a taped print, the words on the paper below it."""
    rnd = random.Random(card.get("headline", ""))
    canvas = _grain(Image.new("RGB", (W, H), PAPER), 30)
    d = ImageDraw.Draw(canvas)

    # header
    logo(d, 60, 34, 1.0)
    chip = card.get("pillar", "স্মৃতির পাতা")
    cf = BN_B(30)
    cw = d.textlength(chip, font=cf) + 44
    d.rounded_rectangle((W - 60 - cw, 38, W - 60, 90), radius=26, fill=MAROON)
    d.text((W - 60 - cw + 22, 64), chip, font=cf, fill=CREAM, anchor="lm")

    # measure the text block first so the photo gets the rest of the page
    maxw = W - 150
    htext, hphrase = keep_together(card["headline"], card.get("highlight"))
    hf, hl = _fit(d, htext, BN, maxw, 2, 64, 46)
    sf, sl = _fit(d, card.get("sub", ""), BN_B, maxw, 2, 36, 28) if card.get("sub") else (BN_B(34), [])
    q = card.get("question", "")
    qf, ql = _fit(d, q, BN_B, W - 220, 2, 36, 28) if q else (BN_B(34), [])
    text_h = len(hl) * int(hf.size * 1.3) + len(sl) * int(sf.size * 1.45) + 40
    q_h = (36 + len(ql) * int(qf.size * 1.4)) if ql else 0
    top, bottom_reserved = 130, text_h + q_h + 120
    box_w, box_h = W - 160, H - top - bottom_reserved - 40

    # the whole photo, fitted (no crop), warm film grade, inside a cream print border
    photo = _film_look(Image.open(photo_path).convert("RGB"))
    photo = ImageOps.contain(photo, (box_w - 44, box_h - 44), Image.LANCZOS)
    photo = _grain(photo, 16)
    border = 22
    pr = Image.new("RGB", (photo.width + border * 2, photo.height + border * 2), CREAM)
    pr.paste(photo, (border, border))
    angle = rnd.uniform(-2.2, 2.2)
    rot = pr.convert("RGBA").rotate(angle, resample=Image.BICUBIC, expand=True)
    shadow = Image.new("RGBA", rot.size, (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 120), (0, 0), rot.split()[3])
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    ox = (W - rot.width) // 2
    avail = H - top - q_h - 110
    group = rot.height + 36 + text_h
    oy = top + max(0, (avail - group) // 2)
    canvas.paste(shadow, (ox + 10, oy + 14), shadow)
    canvas.paste(rot, (ox, oy), rot)
    # tape on two corners
    for (tx, ty, ta) in ((ox - 30, oy - 14, rnd.uniform(25, 40)), (ox + rot.width - 120, oy - 14, rnd.uniform(-40, -25))):
        tp = _tape(angle=ta)
        canvas.paste(tp, (int(tx), int(ty)), tp)

    # words on the paper
    d = ImageDraw.Draw(canvas)
    y = oy + rot.height + 36
    y = headline(d, hl, hf, 75, y, hphrase, center=True, width=W - 150, gap=1.3)
    if sl:
        y += 4
        for line in sl:
            d.text((W // 2, y), line, font=sf, fill=(120, 50, 35), anchor="ma")
            y += int(sf.size * 1.45)
    if ql:
        by = H - q_h - 70
        d.rounded_rectangle((90, by, W - 90, by + q_h), radius=22, fill=MUSTARD, outline=INK, width=3)
        yy = by + 18
        for line in ql:
            d.text((W // 2, yy + qf.size * 0.6), line, font=qf, fill=INK, anchor="mm")
            yy += int(qf.size * 1.4)
    foot = ("সোর্স: " + card["source"]) if card.get("source") else "Where Memories Play Again"
    d.text((60, H - 46), foot[:70], font=BN_B(24), fill=(120, 95, 75))
    d.text((W - 60, H - 46), "fb.com/DopamineDisk", font=TYPE(26), fill=(120, 95, 75), anchor="ra")
    canvas.save(out_path, quality=93)
    return out_path


if __name__ == "__main__":
    import sys
    render({"pillar": "চিনতে পারেন?", "headline": "এই পেন্সিলের আসল কাজ কী ছিল, মনে আছে?",
            "sub": "ক্যাসেটের ফিতা জট পাকালে একটাই ভরসা ছিল, একটা পেন্সিল আর ধৈর্য।",
            "question": "আপনার প্রথম ক্যাসেট কোনটা ছিল? কমেন্টে লিখুন"}, sys.argv[1], sys.argv[2])
