"""Reel video engine for The Stand Post - styled after the brand's Figma reel templates
(black #020202 background, neon green #00FF6A, green-bordered card, "SOURCE" header,
logo box top-right, Hind Siliguri Bold headlines with a green punch line).

card = {
  "tag":      "FINAL" / "আজকের দিনে" ...      (tab on top of the card)
  "source":   "ESPN" / "BBC Sport" / None      (header: Desk | <source> | @thestandpost)
  "lines":    [["স্পেন", "w"], ["চ্যাম্পিয়ন", "g"], ["হলো যে গোলে", "w"]]   (big card text)
  "points":   ["...", "..."]                   (detail rows under the card)
  "question": "..."                            (green call-to-action box)
}
"""
import math
import os
import re
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

W, H, FPS = 1080, 1920, 30
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, "fonts")
BRAND_DIR = os.path.join(ROOT, "brand")

GREEN = (0, 255, 106)        # #00FF6A  brand green
GREEN_TXT = (0, 224, 93)     # #00E05D  header text green
BG = (2, 2, 2)               # #020202
WHITE = (255, 255, 255)
MUTED = (165, 175, 170)
BLACK = (0, 0, 0)

if not features.check("raqm"):
    raise RuntimeError("Pillow is missing libraqm - Bangla text would render broken. Install libraqm.")


def _font(name, size):
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size, layout_engine=ImageFont.Layout.RAQM)


def F_BOLD(s): return _font("HindSiliguri_700Bold.ttf", s)
def F_SEMI(s): return _font("HindSiliguri_600SemiBold.ttf", s)
def F_MED(s): return _font("HindSiliguri_500Medium.ttf", s)
def F_LATIN(s): return _font("Poppins_700Bold.ttf", s)


EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")


def clean(text):
    return EMOJI.sub("", str(text or "")).strip()


def wrap(text, fnt, max_w):
    words, lines, cur = clean(text).split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if fnt.getlength(t) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def fit(text, maker, size, max_w, max_lines, min_size=40):
    while size > min_size:
        f = maker(size)
        ls = wrap(text, f, max_w)
        if len(ls) <= max_lines and all(f.getlength(l) <= max_w for l in ls):
            return f
        size -= 4
    return maker(min_size)


def text_block(text, fnt, fill, max_w, line_gap=1.12):
    lines = wrap(text, fnt, max_w)
    asc, desc = fnt.getmetrics()
    lh = int((asc + desc) * line_gap)
    w = max([int(fnt.getlength(l)) for l in lines] + [1]) + 20
    img = Image.new("RGBA", (w, lh * len(lines) + 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        d.text(((w - fnt.getlength(l)) / 2, 6 + i * lh), l, font=fnt, fill=fill)
    return img


# ---------------- brand pieces ----------------

def logo_box(width=248):
    p = os.path.join(BRAND_DIR, "logo_box.png")
    im = Image.open(p).convert("RGBA")
    return im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)


def header(source):
    """Green bar + SOURCE + 'Desk | <source> | @thestandpost' (as in the Figma reels)."""
    img = Image.new("RGBA", (W, 130), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([47, 0, 47 + 23, 74], fill=GREEN)
    d.rectangle([47, 103, 47 + 23, 104], fill=GREEN)
    d.text((47, 72), "SOURCE", font=F_LATIN(23), fill=WHITE)
    parts = ["Desk", source or "The Stand Post", "@thestandpost"]
    x, f = 158, F_MED(23)
    for i, p in enumerate(parts):
        if i:
            d.text((x, 72), " | ", font=f, fill=WHITE)
            x += f.getlength(" | ")
        d.text((x, 72), p, font=f, fill=GREEN_TXT)
        x += f.getlength(p)
    return img


def card_frame(w, h, r=30):
    """Black rounded card with a green border that fades out towards the bottom."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=(0, 0, 0, 255))
    border = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, outline=GREEN + (255,), width=2)
    fade = np.linspace(1.0, 0.08, h)[:, None].repeat(w, axis=1)
    a = (np.array(border.getchannel("A"), dtype=np.float32) * fade).astype(np.uint8)
    border.putalpha(Image.fromarray(a))
    img.alpha_composite(border)
    # green corner badge with film icon (top-left)
    badge = Image.new("RGBA", (92, 78), (0, 0, 0, 0))
    bd = ImageDraw.Draw(badge)
    bd.rounded_rectangle([0, 0, 91, 77], radius=27, fill=GREEN)
    bd.rectangle([0, 50, 40, 77], fill=GREEN)     # square bottom-left
    bd.rectangle([52, 0, 91, 30], fill=GREEN)     # square top-right
    icon_p = os.path.join(BRAND_DIR, "icon_film.png")
    if os.path.exists(icon_p):
        icon = Image.open(icon_p).convert("RGBA").resize((52, 52), Image.LANCZOS)
        badge.alpha_composite(icon, (20, 13))
    img.alpha_composite(badge, (1, 1))
    return img


def tab(text):
    f = F_BOLD(33) if re.search("[ঀ-৿]", text) else F_LATIN(30)
    text = clean(text)
    w = max(300, int(f.getlength(text)) + 90)
    h = 67
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, -30, w - 1, h - 1], radius=20, fill=(0, 0, 0, 230), outline=GREEN, width=2)
    tw = f.getlength(text)
    asc, desc = f.getmetrics()
    d.text(((w - tw) / 2, (h - asc - desc) / 2 - 2), text, font=f, fill=WHITE)
    return img


def detail_row(text):
    f = F_SEMI(40)
    lines = wrap(text, f, 900)
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * 1.15)
    w, h = 986, lh * len(lines) + 34
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=18, fill=(255, 255, 255, 14))
    d.rectangle([0, 14, 6, h - 14], fill=GREEN)
    for i, l in enumerate(lines):
        d.text((36, 12 + i * lh), l, font=f, fill=WHITE)
    return img


def cta(text):
    f = F_BOLD(46)
    lines = wrap(text, f, 880)
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * 1.12)
    w, h = 986, lh * len(lines) + 54
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=26, fill=GREEN)
    for i, l in enumerate(lines):
        d.text(((w - f.getlength(l)) / 2, 22 + i * lh), l, font=f, fill=BLACK)
    return img


def background():
    bg = Image.new("RGBA", (W, H), BG + (255,))
    glow = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([35, 30, 235, 215], fill=GREEN + (60,))
    glow = glow.filter(ImageFilter.GaussianBlur(30)).resize((W, H), Image.BILINEAR)
    bg.alpha_composite(glow)
    return bg


# ---------------- animation ----------------

def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def back_out(t):
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2


def paste_clipped(canvas, img, x, y):
    l, t = max(0, -x), max(0, -y)
    r, b = min(img.width, W - x), min(img.height, H - y)
    if r <= l or b <= t:
        return
    canvas.alpha_composite(img.crop((l, t, r, b)), (x + l, y + t))


class El:
    def __init__(self, img, x, y, start, dur=0.5, anim="up"):
        self.img, self.x, self.y, self.start, self.dur, self.anim = img, x, y, start, dur, anim

    def draw(self, canvas, t):
        if t < self.start:
            return
        p = (t - self.start) / self.dur
        a = ease_out(p)
        img, dx, dy = self.img, 0, 0
        if self.anim == "up":
            dy = int((1 - a) * 50)
        elif self.anim == "down":
            dy = int(-(1 - a) * 50)
        elif self.anim == "left":
            dx = int(-(1 - a) * 300)
        elif self.anim in ("pop", "pulse"):
            s = back_out(p) if p < 1 else 1.0
            if self.anim == "pulse" and p >= 1:
                s = 1 + 0.02 * math.sin((t - self.start - self.dur) * 6)
            s = max(s, 0.05)
            if abs(s - 1) > 0.002:
                img = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.BILINEAR)
            dx = (self.img.width - img.width) // 2
            dy = (self.img.height - img.height) // 2
        alpha = min(1.0, max(0.0, p * 2))
        if alpha <= 0:
            return
        if alpha < 1:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
        paste_clipped(canvas, img, int(self.x + dx), int(self.y + dy))


# ---------------- layout ----------------

def build_elements(card):
    els = []
    els.append(El(header(card.get("source")), 0, 0, 0.0, 0.5, "down"))
    lb = logo_box()
    els.append(El(lb, W - 47 - lb.width, 46, 0.1, 0.5, "down"))

    # big card text
    blocks = []
    for text, style in card.get("lines") or []:
        if not clean(text):
            continue
        if style == "g":
            f = fit(text, F_BOLD, 170, 900, 1, 70)
            blocks.append(text_block(text, f, GREEN, 900, 1.05))
        else:
            f = fit(text, F_BOLD, 104, 900, 1, 70)
            if len(wrap(text, f, 900)) > 1:
                f = fit(text, F_BOLD, 96, 900, 2, 54)
            blocks.append(text_block(text, f, WHITE, 900, 1.12))
    inner = sum(b.height for b in blocks)
    card_y, card_h = 174, max(640, inner + 190)
    els.append(El(card_frame(986, card_h), 47, card_y, 0.3, 0.6, "pop"))
    tg = tab(card.get("tag") or "THE STAND POST")
    els.append(El(tg, (W - tg.width) // 2, card_y, 0.6, 0.4, "down"))

    y = card_y + 105 + (card_h - 190 - inner) // 2
    t = 0.9
    for b in blocks:
        els.append(El(b, (W - b.width) // 2, y, t, 0.55, "pop"))
        y += b.height
        t += 0.45

    y = card_y + card_h + 34
    t += 0.5
    for p in (card.get("points") or [])[:3]:
        r = detail_row(p)
        if y + r.height > 1660:
            break
        els.append(El(r, 47, y, t, 0.5, "left"))
        y += r.height + 16
        t += 1.2

    if card.get("question"):
        q = cta(card["question"])
        qy = min(max(y + 14, 1450), 1800 - q.height)
        els.append(El(q, 47, qy, t, 0.6, "pulse"))
        t += 0.6
    f = F_MED(30)
    foot = "ফলো করুন  •  facebook.com/thestandpost"
    fi = Image.new("RGBA", (W, 50), (0, 0, 0, 0))
    ImageDraw.Draw(fi).text(((W - f.getlength(foot)) / 2, 4), foot, font=f, fill=MUTED)
    els.append(El(fi, 0, 1840, t, 0.5))
    return els, t


def render(card, out_path, min_seconds=12.0, audio_path=None, audio_seconds=0.0):
    bg = background()
    els, last_t = build_elements(card)
    seconds = max(min_seconds, last_t + 3.5, audio_seconds + 1.0)
    n = int(seconds * FPS)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if audio_path:
        cmd += ["-i", audio_path]
    else:
        cmd += ["-f", "lavfi", "-t", f"{seconds:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
    cmd += ["-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-t", f"{seconds:.2f}",
            "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    black = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    for i in range(n):
        t = i / FPS
        frame = bg.copy()
        for e in els:
            e.draw(frame, t)
        if t > seconds - 0.4:
            frame = Image.blend(black, frame, max(0.0, (seconds - t) / 0.4))
        proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    return seconds


def still(card, out_png, at=None):
    els, last_t = build_elements(card)
    frame = background()
    for e in els:
        e.draw(frame, at if at is not None else last_t + 2)
    frame.convert("RGB").save(out_png)
