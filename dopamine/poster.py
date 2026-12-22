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


def _wrap(draw, text, font, width):
    lines, cur = [], ""
    for word in text.split():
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


def render(card, photo_path, out_path, when=None):
    """card: {pillar, headline, sub, question}."""
    when = when or dt.date.today()
    rnd = random.Random(card.get("headline", ""))
    canvas = Image.new("RGB", (W, H), PAPER)

    # paper texture
    canvas = _grain(canvas, 30)

    # the photo print, slightly rotated like an album photo
    pw, ph = 960, 950
    photo = _film_look(_cover(Image.open(photo_path).convert("RGB"), pw, ph, card.get("focus_y", 0.55)))
    shade = Image.new("RGB", photo.size, (20, 12, 8))
    photo = Image.composite(shade, photo, _vignette(photo.size, 120))
    # dark fade at the top of the photo for the headline
    fade = Image.linear_gradient("L").resize((pw, ph)).point(lambda v: max(0, 235 - int(v * 1.55)))
    photo = Image.composite(Image.new("RGB", photo.size, (22, 14, 9)), photo, fade)
    photo = _grain(photo, 22)

    border = 26
    print_img = Image.new("RGB", (pw + border * 2, ph + border * 2 + 60), CREAM)
    print_img.paste(photo, (border, border))
    pd = ImageDraw.Draw(print_img)

    # film-camera orange date stamp, bottom-right of the photo
    stamp = f"'{card.get('stamp_year', 95):02d} {when:%m} {when:%d}"
    sf = _f("SpecialElite.ttf", 40)
    sx, sy = border + pw - pd.textlength(stamp, font=sf) - 30, border + ph - 66
    glow = Image.new("RGBA", print_img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((sx, sy), stamp, font=sf, fill=STAMP + (200,))
    glow = glow.filter(ImageFilter.GaussianBlur(4))
    print_img.paste(glow, (0, 0), glow)
    pd.text((sx, sy), stamp, font=sf, fill=(255, 176, 90))

    # handwritten-style caption on the white strip
    if card.get("source"):
        pd.text((border + 6, border + ph + 18), ("সোর্স: " + card["source"])[:60], font=BN_B(26), fill=(110, 80, 60))
    else:
        pd.text((border + 6, border + ph + 12), "Where Memories Play Again", font=LAT(34), fill=(110, 80, 60))
    handle = "fb.com/DopamineDisk"
    hf = TYPE(28)
    pd.text((border + pw - pd.textlength(handle, font=hf), border + ph + 18), handle, font=hf, fill=(120, 90, 70))

    # shadow + rotation
    angle = rnd.uniform(-1.6, 1.6)
    rot = print_img.convert("RGBA").rotate(angle, resample=Image.BICUBIC, expand=True)
    shadow = Image.new("RGBA", rot.size, (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 130), (0, 0), rot.split()[3])
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    ox, oy = (W - rot.width) // 2, 92
    canvas.paste(shadow, (ox + 10, oy + 16), shadow)
    canvas.paste(rot, (ox, oy), rot)

    d = ImageDraw.Draw(canvas)
    # top bar: logo text + pillar chip
    d.text((60, 26), "Dopamine Disk", font=LAT(46), fill=MAROON)
    chip = card.get("pillar", "স্মৃতির পাতা")
    cf = BN_B(30)
    cw = d.textlength(chip, font=cf) + 44
    d.rounded_rectangle((W - 60 - cw, 30, W - 60, 82), radius=26, fill=MAROON)
    d.text((W - 60 - cw + 22, 56), chip, font=cf, fill=CREAM, anchor="lm")

    # headline + sub over the dark top of the photo
    x0, maxw = ox + 70, pw - 130
    hf, hl = _fit(d, card["headline"], BN, maxw, 3, 74, 50)
    y = oy + 80
    for line in hl:
        d.text((x0 + 3, y + 4), line, font=hf, fill=(0, 0, 0))
        d.text((x0, y), line, font=hf, fill=CREAM)
        y += int(hf.size * 1.32)
    if card.get("sub"):
        sf2, sl = _fit(d, card["sub"], BN_B, maxw, 3, 40, 30)
        y += 6
        d.rectangle((x0, y + 6, x0 + 70, y + 12), fill=MUSTARD)
        y += 30
        for line in sl:
            d.text((x0 + 2, y + 3), line, font=sf2, fill=(0, 0, 0))
            d.text((x0, y), line, font=sf2, fill=(245, 225, 190))
            y += int(sf2.size * 1.45)

    # question banner at the bottom (drives comments)
    if card.get("question"):
        q = card["question"]
        qf, ql = _fit(d, q, BN_B, W - 200, 2, 40, 30)
        bh = 40 + len(ql) * int(qf.size * 1.4)
        by = H - bh - 40
        d.rounded_rectangle((70, by, W - 70, by + bh), radius=22, fill=MUSTARD)
        d.rounded_rectangle((70, by, W - 70, by + bh), radius=22, outline=INK, width=3)
        yy = by + 20
        for line in ql:
            d.text((W // 2, yy + qf.size * 0.6), line, font=qf, fill=INK, anchor="mm")
            yy += int(qf.size * 1.4)

    canvas = _grain(canvas, 14)
    canvas.save(out_path, quality=93)
    return out_path


if __name__ == "__main__":
    import sys
    render({"pillar": "চিনতে পারেন?", "headline": "এই পেন্সিলের আসল কাজ কী ছিল, মনে আছে?",
            "sub": "ক্যাসেটের ফিতা জট পাকালে একটাই ভরসা ছিল, একটা পেন্সিল আর ধৈর্য।",
            "question": "আপনার প্রথম ক্যাসেট কোনটা ছিল? কমেন্টে লিখুন"}, sys.argv[1], sys.argv[2])
