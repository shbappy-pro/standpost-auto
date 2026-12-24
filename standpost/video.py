"""Reel video engine v3 for The Stand Post.

Brand (from the Figma file): black #020202, neon green #00FF6A, green-bordered card,
SOURCE header, logo box. Font: Noto Sans Bengali (Black / ExtraBold / SemiBold).

Infographic layout
  header -> tag pill -> headline card (word-by-word kinetic text, green punch line with
  wipe highlight) -> fact rows (number badge with count-up, or numbered icon) ->
  optional stat bars -> pulsing question -> progress bar.

Sound: original music bed + whoosh/hit effects are synthesised here (no copyright),
mixed under the Bangla voice-over when one is given.

card = {"tag", "source", "lines": [[text, "w"|"g"], ...], "points": [...],
        "stats": [{"label", "home", "away"}], "teams": ["home", "away"], "question"}
"""
import math
import os
import re
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, features

W, H, FPS = 1080, 1920, 30
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, "fonts")
BRAND_DIR = os.path.join(ROOT, "brand")

GREEN = (0, 255, 106)
GREEN_DIM = (0, 224, 93)
BG = (2, 2, 2)
WHITE = (255, 255, 255)
MUTED = (160, 172, 166)
BLACK = (0, 0, 0)

if not features.check("raqm"):
    raise RuntimeError("Pillow is missing libraqm - Bangla text would render broken. Install libraqm.")

_FC = {}


def _font(name, size):
    k = (name, size)
    if k not in _FC:
        _FC[k] = ImageFont.truetype(os.path.join(FONT_DIR, name), size, layout_engine=ImageFont.Layout.RAQM)
    return _FC[k]


def F_BLACK(s): return _font("NotoSansBengali_900Black.ttf", s)
def F_XBOLD(s): return _font("NotoSansBengali_800ExtraBold.ttf", s)
def F_BOLD(s): return _font("NotoSansBengali_700Bold.ttf", s)
def F_SEMI(s): return _font("NotoSansBengali_600SemiBold.ttf", s)
def F_MED(s): return _font("NotoSansBengali_500Medium.ttf", s)
def F_LATIN(s): return _font("Poppins_700Bold.ttf", s)


EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
NUM = re.compile(r"[0-9০-৯]+(?:[.,][0-9০-৯]+)?\s?%?")
BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
EN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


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


def word_img(word, fnt, fill):
    l, t, r, b = fnt.getbbox(word)
    asc, desc = fnt.getmetrics()
    img = Image.new("RGBA", (int(r - min(l, 0)) + 12, asc + desc + 12), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((6 - min(l, 0), 6), word, font=fnt, fill=fill)
    return img


# ---------------- brand pieces ----------------

def logo_box(width=230):
    im = Image.open(os.path.join(BRAND_DIR, "logo_box.png")).convert("RGBA")
    return im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)


def header(source):
    img = Image.new("RGBA", (W, 130), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([47, 0, 70, 74], fill=GREEN)
    d.rectangle([47, 103, 70, 104], fill=GREEN)
    d.text((47, 72), "SOURCE", font=F_LATIN(23), fill=WHITE)
    x, f = 158, F_MED(22)
    for i, p in enumerate(["Desk", source or "The Stand Post", "@thestandpost"]):
        if i:
            d.text((x, 74), " | ", font=f, fill=WHITE)
            x += f.getlength(" | ")
        d.text((x, 74), p, font=f, fill=GREEN_DIM)
        x += f.getlength(p)
    return img


def card_frame(w, h, r=30, alpha=255):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=(6, 8, 7, alpha))
    border = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, outline=GREEN + (255,), width=3)
    fade = np.linspace(1.0, 0.1, h)[:, None].repeat(w, axis=1)
    border.putalpha(Image.fromarray((np.array(border.getchannel("A"), np.float32) * fade).astype(np.uint8)))
    img.alpha_composite(border)
    badge = Image.new("RGBA", (92, 78), (0, 0, 0, 0))
    bd = ImageDraw.Draw(badge)
    bd.rounded_rectangle([0, 0, 91, 77], radius=27, fill=GREEN)
    bd.rectangle([0, 50, 40, 77], fill=GREEN)
    bd.rectangle([52, 0, 91, 30], fill=GREEN)
    ip = os.path.join(BRAND_DIR, "icon_film.png")
    if os.path.exists(ip):
        badge.alpha_composite(Image.open(ip).convert("RGBA").resize((52, 52), Image.LANCZOS), (20, 13))
    img.alpha_composite(badge, (1, 1))
    return img


def tab(text):
    text = clean(text) or "THE STAND POST"
    f = F_BOLD(32) if re.search("[\u0980-\u09FF]", text) else F_LATIN(28)
    w, h = max(300, int(f.getlength(text)) + 90), 66
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, -30, w - 1, h - 1], radius=20, fill=(0, 0, 0, 235), outline=GREEN, width=2)
    asc, desc = f.getmetrics()
    d.text(((w - f.getlength(text)) / 2, (h - asc - desc) / 2 - 2), text, font=f, fill=WHITE)
    return img


def background():
    bg = Image.new("RGBA", (W, H), BG + (255,))
    # faint grid (infographic feel)
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W, 60):
        gd.line([x, 0, x, H], fill=(255, 255, 255, 7))
    for y in range(0, H, 60):
        gd.line([0, y, W, y], fill=(255, 255, 255, 7))
    bg.alpha_composite(grid)
    return bg


def cover(img, fx=0.5, fy=0.5):
    """Scale + crop a picture to fill the 1080x1920 frame (fx, fy = which part to keep, 0..1)."""
    s = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * s + 0.5), int(img.height * s + 0.5)), Image.LANCZOS)
    x, y = int((img.width - W) * fx), int((img.height - H) * fy)
    return img.crop((x, y, x + W, y + H))


# ---- cinematic look (story videos): film grade, vignette, grain ----
def _curve(lo, hi, gamma):
    return [max(0, min(255, int(lo + (hi - lo) * ((i / 255) ** gamma)))) for i in range(256)]


GRADE_LUT = _curve(4, 250, 1.12) + _curve(8, 246, 1.0) + _curve(16, 238, 0.92)  # warm highlights, teal shadows


def grade(img):
    """Teal-and-amber film grade with a little extra contrast."""
    from PIL import ImageEnhance
    img = img.convert("RGB").point(GRADE_LUT)
    return ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(1.08)).enhance(1.10)


_VIG = None
_GRAIN = []


def cinematic_finish(fr, t):
    """Vignette + moving film grain over the finished frame."""
    global _VIG
    if _VIG is None:
        yy, xx = np.mgrid[0:H, 0:W]
        r = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
        a = np.clip((r - 0.55) / 0.6, 0, 1) ** 1.6 * 170
        v = np.zeros((H, W, 4), np.uint8)
        v[..., 3] = a.astype(np.uint8)
        _VIG = Image.fromarray(v, "RGBA")
        rng = np.random.default_rng(7)
        for _ in range(6):
            n = rng.normal(0, 6, (H // 2, W // 2)).clip(-30, 30).astype(np.int16)
            _GRAIN.append(np.repeat(np.repeat(n, 2, 0), 2, 1)[..., None])
    fr.alpha_composite(_VIG)
    arr = np.asarray(fr.convert("RGB"), np.int16) + _GRAIN[int(t * 24) % len(_GRAIN)]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


class ClipReader:
    """Streams a video clip as 1080x1920 frames, stretched (slow motion) to `seconds`."""

    MAX_SLOW = 1.35  # more slow-motion than this looks choppy

    def __init__(self, path, seconds):
        dur = self._dur(path) or seconds
        if seconds > dur * self.MAX_SLOW:
            # forward + backward (ping-pong) so a short clip can fill a long scene without heavy slow-motion
            pp = path.rsplit(".", 1)[0] + ".pingpong.mp4"
            if not os.path.exists(pp):
                tmp = pp[:-4] + ".tmp.mp4"
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path, "-filter_complex",
                                "[0:v]split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-an",
                                "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", tmp],
                               check=True)
                os.replace(tmp, pp)
            path, dur = pp, self._dur(pp) or dur * 2
        factor = min(self.MAX_SLOW, max(1.0, seconds / max(dur, 0.1)))
        vf = (f"setpts={factor:.4f}*PTS,fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,"
              f"crop={W}:{H}")
        self.proc = subprocess.Popen(["ffmpeg", "-v", "error", "-stream_loop", "-1", "-i", path, "-vf", vf, "-an",
                                      "-t", f"{seconds + 1:.2f}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                     stdout=subprocess.PIPE)
        self.last = Image.new("RGB", (W, H), BG)

    @staticmethod
    def _dur(path):
        try:
            return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                         path], capture_output=True, text=True).stdout.strip())
        except ValueError:
            return 0.0

    def next(self):
        raw = self.proc.stdout.read(W * H * 3)
        if len(raw) == W * H * 3:
            self.last = Image.frombytes("RGB", (W, H), raw)
        return self.last

    def close(self):
        try:
            self.proc.kill()
        except Exception:  # noqa: BLE001
            pass


def photo_shade(grid=True):
    """Dark gradient over photos (lighter at the top, darkest behind text) + brand grid."""
    a = np.concatenate([np.linspace(70, 20, 260), np.linspace(20, 60, 340), np.linspace(60, 215, 500),
                        np.full(H - 1100, 220.0)])
    sh = np.zeros((H, W, 4), np.uint8)
    sh[..., 3] = a[:, None].astype(np.uint8)
    img = Image.fromarray(sh, "RGBA")
    if not grid:
        return img
    d = ImageDraw.Draw(img)
    for x in range(0, W, 60):
        d.line([x, 0, x, H], fill=(255, 255, 255, 6))
    for y in range(0, H, 60):
        d.line([0, y, W, y], fill=(255, 255, 255, 6))
    return img


def glow_layer():
    g = Image.new("RGBA", (W // 4, H // 4), (0, 0, 0, 0))
    ImageDraw.Draw(g).ellipse([30, 20, 240, 210], fill=GREEN + (70,))
    return g.filter(ImageFilter.GaussianBlur(30)).resize((W, H), Image.BILINEAR)


# ---------------- infographic pieces ----------------

def split_number(text):
    """'৬৫% বলের দখল ছিল স্পেনের' -> ('৬৫%', 'বলের দখল ছিল স্পেনের')"""
    t = clean(text)
    m = NUM.search(t)
    if not m or len(m.group().strip()) > 6:
        return None, t
    rest = (t[:m.start()] + t[m.end():]).strip(" ,:-–")
    return m.group().strip(), re.sub(r"\s{2,}", " ", rest)


def fact_row(text, index):
    """Returns (row_image_without_badge_text, badge_center, number_or_None, badge_radius)."""
    num, _ = split_number(text)
    f = F_SEMI(40)
    lines = wrap(clean(text), f, 760)
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * 1.12)
    h = max(130, lh * len(lines) + 44)
    img = Image.new("RGBA", (986, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, 985, h - 1], radius=24, fill=(255, 255, 255, 13), outline=(255, 255, 255, 28), width=1)
    r = 50
    cx, cy = 26 + r, h // 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(0, 255, 106, 34), outline=GREEN, width=3)
    ty = (h - lh * len(lines)) // 2 - 4
    for i, l in enumerate(lines):
        d.text((26 + 2 * r + 30, ty + i * lh), l, font=f, fill=WHITE)
    return img, (cx, cy), num if num else str(index).translate(BN), r


def badge_text(value, r, progress):
    """Number in the badge; integers count up."""
    shown = value
    m = re.match(r"^([0-9০-৯]+)(.*)$", value)
    if m and progress < 1:
        n = int(m.group(1).translate(EN))
        shown = str(int(round(n * progress))).translate(BN) + m.group(2)
    f = fit(shown, F_BLACK, 46, 2 * r - 14, 1, 22)
    img = Image.new("RGBA", (2 * r, 2 * r), (0, 0, 0, 0))
    l, t, rr, b = f.getbbox(shown)
    ImageDraw.Draw(img).text(((2 * r - (rr - l)) / 2 - l, (2 * r - (b - t)) / 2 - t), shown, font=f, fill=GREEN)
    return img


def stat_bars(stats, teams):
    rows = []
    f, fl = F_BOLD(36), F_MED(30)
    for s in stats[:3]:
        try:
            a = float(str(s["home"]).translate(EN).rstrip("%"))
            b = float(str(s["away"]).translate(EN).rstrip("%"))
        except (ValueError, KeyError):
            continue
        rows.append((s["label"], s["home"], s["away"], a / (a + b) if a + b else 0.5))
    if not rows:
        return None, []
    h = 40 + 110 * len(rows) + (50 if teams else 0)
    img = Image.new("RGBA", (986, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, 985, h - 1], radius=24, fill=(255, 255, 255, 13))
    y = 20
    if teams:
        d.text((30, y), clean(teams[0]), font=fl, fill=GREEN)
        d.text((956 - fl.getlength(clean(teams[1])), y), clean(teams[1]), font=fl, fill=WHITE)
        y += 50
    bars = []
    for label, hv, av, share in rows:
        lw = fl.getlength(clean(label))
        d.text(((986 - lw) / 2, y), clean(label), font=fl, fill=MUTED)
        d.text((30, y), str(hv).translate(BN), font=f, fill=WHITE)
        d.text((956 - f.getlength(str(av).translate(BN)), y), str(av).translate(BN), font=f, fill=WHITE)
        bars.append((y + 62, share))
        y += 110
    return img, bars


def cta(text):
    f = F_XBOLD(44)
    lines = wrap(text, f, 860)
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * 1.1)
    w, h = 986, lh * len(lines) + 56
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=26, fill=GREEN)
    for i, l in enumerate(lines):
        d.text(((w - f.getlength(l)) / 2, 22 + i * lh), l, font=f, fill=BLACK)
    return img


# ---------------- animation helpers ----------------

def clamp(t):
    return max(0.0, min(1.0, t))


def ease_out(t):
    return 1 - (1 - clamp(t)) ** 3


def back_out(t):
    t = clamp(t)
    c1 = 1.70158
    return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2


def paste(canvas, img, x, y, alpha=1.0, scale=1.0):
    if alpha <= 0.01:
        return
    if abs(scale - 1) > 0.003:
        nw, nh = max(1, int(img.width * scale)), max(1, int(img.height * scale))
        x += (img.width - nw) // 2
        y += (img.height - nh) // 2
        img = img.resize((nw, nh), Image.BILINEAR)
    if alpha < 0.99:
        img = img.copy()
        img.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
    x, y = int(x), int(y)
    l, t = max(0, -x), max(0, -y)
    r, b = min(img.width, W - x), min(img.height, H - y)
    if r > l and b > t:
        canvas.alpha_composite(img.crop((l, t, r, b)), (x + l, y + t))


# ---------------- timeline ----------------

class Reel:
    def __init__(self, card):
        self.card = card
        self.bg = background()
        self.glow = glow_layer()
        self.photo = None
        self.clip = None
        self.cine = bool(card.get("cinematic"))
        if card.get("video") and os.path.exists(card["video"]):
            self.photo = Image.new("RGB", (W, H), BG)  # placeholder: layout as a photo scene
            self.shade = photo_shade(not self.cine)
        elif card.get("image") and os.path.exists(card["image"]):
            fx, fy = card.get("focus", [0.5, 0.5])
            self.photo = cover(ImageOps.exif_transpose(Image.open(card["image"])).convert("RGB"), fx, fy)
            if self.cine:
                self.photo = grade(self.photo)
            self.shade = photo_shade(not self.cine)
        self.hdr = header(card.get("source"))
        self.logo = logo_box()
        self.sfx = []          # (time, kind) for the sound track
        self.items = []        # (start, draw_fn)
        self._layout(0)
        spare = 1800 - self.bottom
        if spare > 40:
            self.items, self.sfx = [], []
            # with a photo: push text to the lower part so the picture shows on top
            self._layout(min(spare, 900) if self.photo is not None else min(spare // 2, 260))

    def at(self, t0, fn, sfx=None):
        self.items.append((t0, fn))
        if sfx:
            self.sfx.append((t0, sfx))

    def _layout(self, dy):
        c = self.card
        # ---- headline words ----
        blocks = []
        for text, style in c.get("lines") or []:
            text = clean(text)
            if not text:
                continue
            if style == "g":
                f = fit(text, F_BLACK, 150, 880, 1, 64)
                blocks.append(("g", text, f, wrap(text, f, 880)))
            else:
                f = fit(text, F_XBOLD, 92, 880, 1, 64)
                if len(wrap(text, f, 880)) > 1:
                    f = fit(text, F_XBOLD, 84, 880, 2, 50)
                blocks.append(("w", text, f, wrap(text, f, 880)))
        line_specs, inner = [], 0
        for style, _, f, lines in blocks:
            asc, desc = f.getmetrics()
            lh = int((asc + desc) * (1.0 if style == "g" else 1.08))
            for ln in lines:
                line_specs.append((style, ln, f, lh))
                inner += lh
        self.card_y, self.card_h = 190 + dy, max(520, inner + 170)
        self.card_img = card_frame(986, self.card_h, alpha=175 if c.get("image") else 255)
        self.tab_img = tab(c.get("tag"))

        t = 0.0
        self.at(0.0, self._draw_header)
        self.at(0.25, self._draw_card, "whoosh")
        y = self.card_y + 100 + (self.card_h - 160 - inner) // 2
        t = 0.75
        for style, ln, f, lh in line_specs:
            words = ln.split()
            total = sum(f.getlength(w_) for w_ in words) + f.getlength(" ") * (len(words) - 1)
            x = (W - total) / 2
            color = GREEN if style == "g" else WHITE
            if style == "g":   # highlight wipe behind the punch line
                self.at(t, self._make_wipe(x - 20, y + 8, total + 40, lh - 4, t), "hit")
            for w_ in words:
                img = word_img(w_, f, color)
                self.at(t, self._make_word(img, x - 6, y - 6, t, style))
                x += f.getlength(w_ + " ")
                t += 0.09
            y += lh
            t += 0.25
        self.headline_done = t

        # ---- infographic: stat bars + fact rows ----
        y = self.card_y + self.card_h + 30
        t += 0.6
        stats = c.get("stats") or []
        if stats:
            simg, bars = stat_bars(stats, c.get("teams"))
            if simg is not None:
                self.at(t, self._make_stats(simg, bars, y, t), "whoosh")
                y += simg.height + 18
                t += 1.4
        for i, p in enumerate((c.get("points") or [])[:3]):
            row, (bx, by), num, r = fact_row(p, i + 1)
            if y + row.height > (1640 if c.get("question") else 1812):
                break
            self.at(t, self._make_row(row, bx, by, num, r, y, t), "whoosh")
            y += row.height + 16
            t += 1.35

        # ---- question ----
        if c.get("question"):
            q = cta(c["question"])
            qy = min(y + 24, 1805 - q.height)
            self.at(t, self._make_cta(q, qy, t), "hit")
            t += 0.6
            y = qy + q.height
        self.end_t = t
        self.bottom = y

    # ---- draw functions ----
    def _draw_header(self, frame, t):
        a = ease_out(t / 0.5)
        paste(frame, self.hdr, 0, -40 * (1 - a), a)
        paste(frame, self.logo, W - 47 - self.logo.width, 50 - 40 * (1 - a), a)

    def _draw_card(self, frame, t):
        p = (t - 0.25) / 0.55
        paste(frame, self.card_img, 47, self.card_y + 60 * (1 - ease_out(p)), clamp(p * 2), 0.94 + 0.06 * ease_out(p))
        pt = (t - 0.55) / 0.4
        paste(frame, self.tab_img, (W - self.tab_img.width) // 2, self.card_y - 40 * (1 - ease_out(pt)), clamp(pt * 2))

    def _make_word(self, img, x, y, t0, style):
        def draw(frame, t):
            p = (t - t0) / 0.35
            s = back_out(p) if style == "g" else 0.7 + 0.3 * ease_out(p)
            paste(frame, img, x, y + 30 * (1 - ease_out(p)), clamp(p * 2.5), max(0.2, s))
        return draw

    def _make_wipe(self, x, y, w, h, t0):
        def draw(frame, t):
            p = ease_out((t - t0) / 0.45)
            if p <= 0:
                return
            bar = Image.new("RGBA", (max(1, int(w * p)), int(h)), (0, 255, 106, 26))
            ImageDraw.Draw(bar).rectangle([0, bar.height - 8, bar.width, bar.height], fill=GREEN + (255,))
            paste(frame, bar, x, y)
        return draw

    def _make_row(self, row, bx, by, num, r, y, t0):
        def draw(frame, t):
            p = (t - t0) / 0.5
            x = 47 - 260 * (1 - ease_out(p))
            paste(frame, row, x, y, clamp(p * 2))
            cp = clamp((t - t0 - 0.2) / 0.9)
            if cp > 0:
                b = badge_text(num, r, ease_out(cp))
                paste(frame, b, x + bx - r, y + by - r, clamp(cp * 3), 0.6 + 0.4 * back_out(cp * 1.5))
        return draw

    def _make_stats(self, img, bars, y, t0):
        def draw(frame, t):
            p = (t - t0) / 0.5
            paste(frame, img, 47, y + 40 * (1 - ease_out(p)), clamp(p * 2))
            for i, (by, share) in enumerate(bars):
                q = ease_out((t - t0 - 0.3 - 0.15 * i) / 0.9)
                if q <= 0:
                    continue
                total = 926
                hw = int(total * share * q)
                aw = int(total * (1 - share) * q)
                bar = Image.new("RGBA", (total, 14), (255, 255, 255, 30))
                d = ImageDraw.Draw(bar)
                d.rounded_rectangle([0, 0, max(14, hw), 13], radius=7, fill=GREEN)
                d.rounded_rectangle([total - max(14, aw), 0, total - 1, 13], radius=7, fill=WHITE)
                paste(frame, bar, 77, y + by)
        return draw

    def _make_cta(self, q, qy, t0):
        def draw(frame, t):
            p = (t - t0) / 0.6
            s = back_out(p) if p < 1 else 1 + 0.02 * math.sin((t - t0) * 6)
            paste(frame, q, 47, qy, clamp(p * 2), max(0.2, s))
        return draw

    def start_clip(self, seconds):
        if self.card.get("video") and os.path.exists(self.card["video"]):
            self.clip = ClipReader(self.card["video"], seconds)

    def frame(self, t, duration, progress=None):
        if self.clip is not None:
            fr = self.clip.next()
            fr = (grade(fr) if self.cine else fr).convert("RGBA")
            fr.alpha_composite(self.shade)
            p = clamp(t / 0.4)
            if p < 1:
                fr = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), fr, p)
        elif self.photo is not None:
            # Ken Burns: slow zoom in + slight drift
            z = 1.0 + 0.09 * clamp(t / max(duration, 1))
            if self.card.get("hook"):  # punch-in: starts close, snaps back in the first half second
                z += 0.22 * (1 - ease_out(clamp(t / 0.6)))
            cw, ch = W / z, H / z
            dx = (W - cw) / 2 + 18 * math.sin(t * 0.25)
            dy = (H - ch) / 2
            fr = self.photo.crop((int(dx), int(dy), int(dx + cw), int(dy + ch))).resize((W, H), Image.BILINEAR)
            fr = fr.convert("RGBA")
            fr.alpha_composite(self.shade)
            p = 1 if self.card.get("hook") else clamp(t / 0.6)  # photo fades in from black
            if p < 1:
                fr = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), fr, p)
        else:
            fr = self.bg.copy()
        # breathing glow + slow drift (not over photos)
        g = self.glow if self.photo is None else None
        if g is not None:
            pulse = 0.75 + 0.25 * math.sin(t * 1.6)
            paste(fr, g, int(30 * math.sin(t * 0.4)), int(-60 + 20 * math.cos(t * 0.3)), pulse)
        for t0, fn in self.items:
            if t >= t0:
                fn(fr, t)
        # footer + progress bar
        d = ImageDraw.Draw(fr)
        fnt = F_MED(28)
        foot = "ফলো করুন  •  facebook.com/thestandpost"
        d.text(((W - fnt.getlength(foot)) / 2, 1848), foot, font=fnt, fill=MUTED)
        prog = clamp(t / duration) if progress is None else clamp(progress)
        d.rectangle([0, H - 10, int(W * prog), H], fill=GREEN)
        if self.cine:
            fr = cinematic_finish(fr, t)
            if self.card.get("hook") and t < 0.18:  # white camera flash on the opening frame
                fr = Image.blend(Image.new("RGBA", (W, H), (255, 255, 255, 255)), fr, t / 0.18)
        return fr


# ---------------- sound (original, synthesised) ----------------

SR = 44100


def _env(n, attack, release):
    e = np.ones(n)
    a, r = min(int(attack * SR), n // 2), min(int(release * SR), n // 2)
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r:
        e[-r:] *= np.linspace(1, 0, r)
    return e


def load_audio(path, n):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float64) / 32768
    if len(a) == 0:
        return np.zeros(n)
    reps = int(np.ceil(n / len(a)))
    return np.tile(a, reps)[:n]


def soundtrack(duration, sfx, voice_path=None, voice_delay=0.9, music_path=None):
    n = int(duration * SR)
    out = np.zeros(n)
    t = np.arange(n) / SR
    bpm = 104
    beat = 60 / bpm
    rng = np.random.default_rng(7)
    # pad: A minor / F / C / G, two bars each
    chords = [[220.0, 261.63, 329.63], [174.61, 220.0, 261.63], [261.63, 329.63, 392.0], [196.0, 246.94, 293.66]]
    bar = beat * 4
    for i in range(int(duration / bar) + 1):
        s, e = int(i * bar * SR), min(n, int((i + 1) * bar * SR))
        if s >= n:
            break
        seg = t[s:e]
        tone = sum(np.sin(2 * np.pi * f * seg) + 0.3 * np.sin(2 * np.pi * 2 * f * seg) for f in chords[i % 4])
        out[s:e] += 0.05 * tone * _env(e - s, 0.4, 0.4)
    # kick on every beat, hat on off-beats
    k = int(0.25 * SR)
    kt = np.arange(k) / SR
    kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-kt * 30)) * kt) * np.exp(-kt * 14)
    hat = rng.standard_normal(int(0.05 * SR)) * np.exp(-np.arange(int(0.05 * SR)) / SR * 90)
    hat = np.diff(hat, prepend=0)
    b = 0.0
    while b < duration:
        i = int(b * SR)
        out[i:i + k] += 0.32 * kick[:max(0, min(k, n - i))]
        j = int((b + beat / 2) * SR)
        if j < n:
            out[j:j + len(hat)] += 0.07 * hat[:max(0, min(len(hat), n - j))]
        b += beat
    use_track = bool(music_path and os.path.exists(music_path))
    if use_track:  # licensed / royalty-free track instead of the synth bed; effects still go on top
        m = load_audio(music_path, n)
        out = m / (np.abs(m).max() + 1e-9) * 0.5
    # effects
    for st, kind in sfx:
        i = int(st * SR)
        if i >= n:
            continue
        if kind == "whoosh":
            m = int(0.45 * SR)
            noise = rng.standard_normal(m)
            sweep = np.cumsum(noise) * 0.02
            w = (noise - np.convolve(noise, np.ones(30) / 30, "same")) * np.sin(np.linspace(0, np.pi, m)) ** 2
            w = 0.6 * w + 0.4 * (sweep - sweep.mean()) / (np.abs(sweep).max() + 1e-9) * np.sin(np.linspace(0, np.pi, m))
            seg = w * 0.16
        else:  # hit
            m = int(0.5 * SR)
            mt = np.arange(m) / SR
            seg = (np.sin(2 * np.pi * 70 * mt) * np.exp(-mt * 9) * 0.5
                   + rng.standard_normal(m) * np.exp(-mt * 25) * 0.12)
        out[i:i + m] += seg[:max(0, min(m, n - i))] * (0.6 if use_track else 1.0)
    out *= _env(n, 0.3, 2.5 if use_track else 1.5)
    music = out / (np.abs(out).max() + 1e-9) * 0.55

    if voice_path:
        dec = subprocess.run(["ffmpeg", "-v", "error", "-i", voice_path, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                             capture_output=True, check=True).stdout
        v = np.frombuffer(dec, np.int16).astype(np.float64) / 32768
        vi = int(voice_delay * SR)
        vv = np.zeros(n)
        vv[vi:vi + len(v)] = v[:max(0, n - vi)]
        # duck the music under the voice
        envv = np.convolve(np.abs(vv), np.ones(4410) / 4410, "same")
        duck = 1 - (0.72 if use_track else 0.65) * np.clip(envv / (envv.max() + 1e-9) * 3, 0, 1)
        mix = music * duck * 0.7 + vv * 1.25
    else:
        mix = music
    mix = np.clip(mix / max(1.0, np.abs(mix).max() / 0.95), -1, 1)
    return mix


def write_wav(path, samples):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((samples * 32767).astype(np.int16).tobytes())


# ---------------- render ----------------

def render(card, out_path, voice_path=None, voice_seconds=0.0, min_seconds=12.0):
    from standpost.textclean import clean_card
    card = clean_card(dict(card))
    reel = Reel(card)
    seconds = max(min_seconds, reel.end_t + 3.5, voice_seconds + 2.0)
    wav = out_path + ".wav"
    write_wav(wav, soundtrack(seconds, reel.sfx, voice_path))
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", wav, "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-t", f"{seconds:.2f}", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    black = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    for i in range(int(seconds * FPS)):
        t = i / FPS
        fr = reel.frame(t, seconds)
        if t > seconds - 0.4:
            fr = Image.blend(black, fr, max(0.0, (seconds - t) / 0.4))
        proc.stdin.write(fr.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    os.remove(wav)
    return seconds


IMG_W, IMG_H = 1080, 1350  # 4:5 photo post for the Facebook feed


def image_post(card, out_path):
    """Static 4:5 photo post with the same brand layout as the reels (final frame, no animation)."""
    reel = Reel(card)
    reel.items, reel.sfx = [], []
    reel._layout(0)                       # content starts right under the header
    room = IMG_H - 90
    if reel.photo is None and reel.bottom + 40 < room:  # short card: centre it in the space
        reel.items, reel.sfx = [], []
        reel._layout(max(0, (room - reel.bottom - 40) // 2 - 40))
    t = reel.end_t + 5
    fr = reel.frame(t, t + 1, progress=0).convert("RGB")
    foot = fr.crop((0, 1830, W, 1890))
    body_h = min(reel.bottom + 40, 1820)
    if reel.photo is None and body_h <= room:
        out = fr.crop((0, 0, IMG_W, IMG_H))
    else:  # too tall (or a photo behind): shrink the whole block to fit
        body = fr.crop((0, 0, W, body_h))
        scale = min(1.0, room / body_h)
        body = body.resize((int(W * scale), int(body_h * scale)), Image.LANCZOS)
        out = reel.bg.convert("RGB").crop((0, 0, IMG_W, IMG_H)) if reel.photo is None else \
            Image.new("RGB", (IMG_W, IMG_H), BG)
        out.paste(body, ((IMG_W - body.width) // 2, 0))
    out.paste(foot, (0, IMG_H - foot.height - 10))
    out.save(out_path, quality=92)
    return out_path


def still(card, out_png, at=None):
    reel = Reel(card)
    dur = reel.end_t + 3.5
    reel.frame(at if at is not None else reel.end_t + 2, dur).convert("RGB").save(out_png)
