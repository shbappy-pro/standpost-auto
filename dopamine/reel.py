"""Dopamine Disk reel template (1080x1920):
cream card on top (logo, pillar, headline, source), footage in the middle, maroon band with a question below.
Footage can be a video clip or a still photo (slow Ken Burns). Warm film grade, grain and a '95 date stamp."""
import datetime as dt
import os
import subprocess

from PIL import Image, ImageDraw, ImageFilter

from dopamine.poster import BN, BN_B, CREAM, INK, LAT, MAROON, MUSTARD, STAMP, TYPE, _fit, _grain, headline, keep_together, logo

W, H = 1080, 1920
TOP, MID = 640, 1020          # card height, footage height
BOT = H - TOP - MID           # bottom band


def overlay(card, path, when=None):
    from standpost.textclean import clean_card
    card = clean_card(dict(card))
    when = when or dt.date.today()
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    paper = _grain(Image.new("RGB", (W, TOP), (240, 229, 204)), 26)
    img.paste(paper, (0, 0))
    d = ImageDraw.Draw(img)
    # logo row
    logo(d, 60, 44, 1.25)
    chip = card.get("pillar", "স্মৃতির পাতা")
    cf = BN_B(32)
    cw = d.textlength(chip, font=cf) + 48
    d.rounded_rectangle((W - 60 - cw, 52, W - 60, 110), radius=29, fill=MAROON)
    d.text((W - 60 - cw + 24, 81), chip, font=cf, fill=CREAM, anchor="lm")
    d.line((60, 140, W - 60, 140), fill=(150, 110, 80), width=2)
    # headline
    htext, hphrase = keep_together(card["headline"], card.get("highlight"))
    hf, hl = _fit(d, htext, BN, W - 120, 3, 78, 52)
    y = headline(d, hl, hf, 60, 172, hphrase, gap=1.3)
    if card.get("sub"):
        sf, sl = _fit(d, card["sub"], BN_B, W - 160, 2, 36, 28)
        y += 14
        y0 = y
        for line in sl:
            d.text((84, y), line, font=sf, fill=(70, 45, 30))
            y += int(sf.size * 1.45)
        d.rectangle((60, y0 + 4, 66, y - 8), fill=MAROON)

    # torn-edge shadow under the card
    sh = Image.new("RGBA", (W, 40), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle((0, 0, W, 14), fill=(0, 0, 0, 120))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)), (0, TOP))
    # bottom band
    by = TOP + MID
    d.rectangle((0, by, W, H), fill=MAROON + (255,))
    d.rectangle((0, by, W, by + 8), fill=MUSTARD + (255,))
    q = card.get("question") or "আপনার স্মৃতি কমেন্টে লিখুন"
    qf, ql = _fit(d, q, BN_B, W - 140, 2, 42, 32)
    yy = by + 36
    for line in ql:
        d.text((W // 2, yy + qf.size * 0.6), line, font=qf, fill=CREAM, anchor="mm")
        yy += int(qf.size * 1.4)
    if card.get("source"):
        d.text((W // 2, H - 96), ("সোর্স: " + card["source"])[:70], font=BN_B(26), fill=(240, 205, 170), anchor="mm")
    d.text((W // 2, H - 50), "Where Memories Play Again  •  fb.com/DopamineDisk", font=TYPE(28),
           fill=(240, 200, 160), anchor="mm")
    img.save(path)
    return path


def _contain_still(src, out):
    from PIL import ImageOps
    im = Image.open(src).convert("RGB")
    bg = ImageOps.fit(im, (W, MID)).filter(ImageFilter.GaussianBlur(30))
    bg = Image.blend(bg, Image.new("RGB", bg.size, (15, 10, 6)), 0.35)
    fg = ImageOps.contain(im, (W, MID), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (MID - fg.height) // 2))
    bg.save(out, quality=95)
    return out


def slideshow(stills, seconds, out, fps=30):
    """Several photos -> one moving clip (slow zoom on each, soft crossfades)."""
    work = os.path.dirname(os.path.abspath(out))
    n = len(stills)
    fade = 0.8
    seg = (seconds + fade * (n - 1)) / n
    parts = []
    for i, st in enumerate(stills):
        still = _contain_still(st, os.path.join(work, f"dd_slide{i}.jpg"))
        part = os.path.join(work, f"dd_slide{i}.mp4")
        frames = int(seg * fps)
        z = "min(1.0+0.07*on/{f},1.07)".format(f=frames) if i % 2 == 0 else "max(1.07-0.07*on/{f},1.0)".format(f=frames)
        _run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", still, "-vf",
              f"scale={W * 2}:{MID * 2},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{MID}:fps={fps}",
              "-t", f"{seg:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", part])
        parts.append(part)
    if n == 1:
        os.replace(parts[0], out)
        return out
    inputs, chain, last, offset = [], [], "[0:v]", 0.0
    for p_ in parts:
        inputs += ["-i", p_]
    for i in range(1, n):
        offset += seg - fade
        tag = f"[x{i}]"
        chain.append(f"{last}[{i}:v]xfade=transition=fade:duration={fade}:offset={offset:.2f}{tag}")
        last = tag
    _run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(chain), "-map", last,
          "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", out])
    return out


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-800:])


def _dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def _has_audio(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    return bool(out)


GRADE = "eq=saturation=0.88:contrast=1.04,colorbalance=rs=.06:gs=.02:bs=-.07:rh=.04:bh=-.05,noise=alls=8:allf=t"


def make(card, out_path, footage, voice=None, keep_clip_audio=False, max_len=90, music=None, when=None):
    """footage: path to .mp4 or image. voice: narration mp3 or None.
    keep_clip_audio: for clips sent by the admin - original sound plays (lowered under the narration)."""
    work = os.path.dirname(os.path.abspath(out_path))
    ov = overlay(card, os.path.join(work, "dd_overlay.png"), when)
    vdur = _dur(voice) if voice else 0
    is_video = footage.lower().endswith((".mp4", ".mov", ".m4v", ".webm", ".mkv", ".ogv"))
    if is_video:
        cdur = _dur(footage)
        length = min(max_len, max(cdur if keep_clip_audio else 0, vdur + 1.5, 10))
    else:
        length = min(max_len, max(vdur + 1.5, 10))
    fps = 30
    inputs, fil = [], []
    if is_video:
        inputs += ["-stream_loop", "-1", "-i", footage]
        # whole frame visible (no crop), blurred copy fills the empty space
        fil.append(f"[0:v]fps={fps},split[s1][s2];"
                   f"[s1]scale={W}:{MID}:force_original_aspect_ratio=increase,crop={W}:{MID},boxblur=24:2,"
                   f"eq=brightness=-0.12:saturation=0.7[bgv];"
                   f"[s2]scale={W}:{MID}:force_original_aspect_ratio=decrease[fgv];"
                   f"[bgv][fgv]overlay=(W-w)/2:(H-h)/2,{GRADE}[v0]")
    else:
        footage = _contain_still(footage, os.path.join(work, "dd_still.jpg"))
        inputs += ["-loop", "1", "-i", footage]
        frames = int(length * fps)
        fil.append(f"[0:v]scale={W * 2}:{MID * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{MID * 2},"
                   f"zoompan=z='min(1.0+0.06*on/{frames},1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                   f":d={frames}:s={W}x{MID}:fps={fps},{GRADE}[v0]")
    inputs += ["-loop", "1", "-i", ov]
    fil.append(f"color=c=black:s={W}x{H}:r={fps}[bg];[bg][v0]overlay=0:{TOP}[b1];[b1][1:v]overlay=0:0,format=yuv420p[v]")
    # audio: vinyl crackle bed + narration + (optional) clip sound
    n = 2
    amix = []
    inputs += ["-f", "lavfi", "-t", str(length), "-i", "anoisesrc=color=pink:amplitude=0.02:seed=7"]
    fil.append(f"[{n}:a]highpass=f=900,lowpass=f=6000,volume=0.5[crk]")
    amix.append("[crk]")
    n += 1
    if voice:
        inputs += ["-i", voice]
        fil.append(f"[{n}:a]adelay=600|600,volume=1.25[nar]")
        amix.append("[nar]")
        n += 1
    clip_audio = is_video and keep_clip_audio and _has_audio(footage)
    if clip_audio:
        duck_end = vdur + 0.8 if voice else 0
        fil.append(f"[0:a]volume='if(lt(t,{duck_end:.2f}),0.22,1.0)':eval=frame,asplit=2[ca][key]")
        amix.append("[ca]")
    if music:
        inputs += ["-stream_loop", "-1", "-i", music]
        # soft bed; dips further whenever the clip or the narration is speaking/singing
        fil.append(f"[{n}:a]volume={2.2 if not clip_audio else 1.2},afade=t=in:d=1.5[mus0]")
        if clip_audio:
            fil.append("[mus0][key]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[mus]")
        else:
            fil.append("[mus0]anull[mus]")
        amix.append("[mus]")
        n += 1
    elif clip_audio:
        fil.append("[key]anullsink")
    fil.append("".join(amix) + f"amix=inputs={len(amix)}:duration=longest:normalize=0,"
               f"alimiter=limit=0.89,atrim=0:{length:.2f},afade=t=out:st={max(0, length - 1.2):.2f}:d=1.2[a]")
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fil), "-map", "[v]", "-map", "[a]",
           "-t", f"{length:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-maxrate", "5M", "-bufsize", "10M", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path]
    _run(cmd)
    return out_path
