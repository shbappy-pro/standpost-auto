"""Dopamine Disk autopilot: 1 image post + 1 reel a day (free-licence media), plus clips the admin sends on Telegram.

Run by .github/workflows/dopamine.yml. Facebook credentials: DD_FB_PAGE_ID / DD_FB_PAGE_TOKEN."""
import argparse
import contextlib
import datetime as dt
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests  # noqa: E402

from dopamine import music, poster, reel, sources, writer  # noqa: E402
from standpost import facebook, telegram, voice  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
CFG = os.path.join(HERE, "config.json")
OUT = os.path.join(os.path.dirname(HERE), "output", "dopamine")
DHAKA = dt.timezone(dt.timedelta(hours=6))


def load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return d


def save(p, data):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


@contextlib.contextmanager
def dd_page():
    """Point the shared Facebook helpers at the Dopamine Disk page for the duration of the block."""
    old = os.environ.get("FB_PAGE_ID"), os.environ.get("FB_PAGE_TOKEN")
    os.environ["FB_PAGE_ID"] = os.environ.get("DD_FB_PAGE_ID", "1171773739352927")
    os.environ["FB_PAGE_TOKEN"] = os.environ.get("DD_FB_PAGE_TOKEN", "")
    try:
        yield
    finally:
        for k, v in zip(("FB_PAGE_ID", "FB_PAGE_TOKEN"), old):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def publish_photo(path, caption, when_unix=None):
    page, token = os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"]
    data = {"caption": caption, "access_token": token}
    if when_unix:
        data.update({"published": "false", "scheduled_publish_time": str(int(when_unix))})
    with open(path, "rb") as fh:
        r = requests.post(f"{facebook.GRAPH}/{page}/photos", data=data, files={"source": fh}, timeout=120)
    res = facebook._check(r)
    return res.get("post_id") or res.get("id")


def notify(pid, title, kind, extra=""):
    if not telegram.enabled():
        return
    pid = str(pid)
    link = (f"https://www.facebook.com/{pid.split('_')[0]}/posts/{pid.split('_')[1]}" if "_" in pid
            else f"https://www.facebook.com/reel/{pid}")
    icon = {"reel": "🎬", "image": "🖼️"}.get(kind, "📌")
    text = f"💿 Dopamine Disk {icon} {title}\n{link}\n{extra}\nভুল থাকলে নিচের বাটনে চাপুন, Facebook থেকে মুছে যাবে।"
    buttons = {"inline_keyboard": [[{"text": "🗑️ Dopamine Disk থেকে মুছে দিন", "callback_data": f"ddel|{pid}"[:64]}]]}
    telegram._api("sendMessage", data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text[:4000],
                                       "reply_markup": json.dumps(buttons), "disable_web_page_preview": "true"})


def short_credit(credit):
    c = credit.split(": ", 1)[-1]
    return c.split(" / ", 1)[-1] if " / " in c else c


CAPTION_HEAD = "📝 ক্যাপশন:"


def send_for_review(media, raw, copy, cap, kind, regen=True):
    """Approval mode: the finished post + a ✅/❌ choice, and the raw photo + texts to design it yourself."""
    chat = os.environ["TELEGRAM_CHAT_ID"]
    if raw and os.path.exists(raw):
        pack = (f"🎨 নিজে ডিজাইন করতে চাইলে (মূল ছবি + লেখা):\n\nশিরোনাম: {copy.get('headline','')}\n"
                f"উপশিরোনাম: {copy.get('sub','')}\nপ্রশ্ন: {copy.get('question','')}\n\n"
                "ডিজাইন করে এখানে পাঠান, ক্যাপশনে লিখুন: ready + আপনার ক্যাপশন (এখনই চাইলে now)।")
        with open(raw, "rb") as fh:
            telegram._api("sendDocument", data={"chat_id": chat, "caption": pack[:1000]}, files={"document": fh})
    head = f"💿 Dopamine Disk — অনুমোদনের অপেক্ষায় ({'রিল' if kind == 'reel' else 'ছবি'}):\n{copy.get('headline','')}"
    msg, _ = telegram._send_media(chat, media, head)
    row = [{"text": "✅ পোস্ট করুন", "callback_data": "ddok|1"}]
    if regen:
        row.append({"text": "🔄 আরেকটা বানাও", "callback_data": f"ddnew|{kind}"})
    buttons = {"inline_keyboard": [row, [{"text": "❌ বাদ দিন", "callback_data": "ddno|1"}]]}
    telegram._api("sendMessage", data={"chat_id": chat, "text": CAPTION_HEAD + "\n\n" + cap[:3800],
                                       "reply_to_message_id": msg["message_id"], "reply_markup": json.dumps(buttons)})


def caption_with_credit(copy, credit):
    cap = copy.get("caption", "").strip()
    if credit:
        cap += f"\n\n📷 {credit}"
    return cap


def make_image_post(state, rnd, today):
    """Image post: 'On this day' (Bangladesh, 1971-2005) when there is one with a free photo, else a memory topic."""
    used = set(state.get("used_photos", []))
    facts = [f for f in sources.on_this_day(today) if f"{today:%m%d}-{f['year']}" not in state.get("used_facts", [])]
    for fact in facts[:4]:
        ph = sources.commons_photo(fact["page"] or fact["text"][:60], used, min_w=900, rnd=rnd) if fact.get("page") else None
        if ph:
            copy = writer.write(fact=fact)
            copy["pillar"], copy["stamp_year"] = "আজকের এই দিনে", fact["year"] % 100
            state.setdefault("used_facts", []).append(f"{today:%m%d}-{fact['year']}")
            src = f"উইকিপিডিয়া: {fact['url']}" if fact.get("url") else ""
            return copy, ph, src
    topics = load(os.path.join(HERE, "topics.json"), [])
    recent = state.get("used_topics", [])[-50:]
    for t in rnd.sample(topics, len(topics)):
        if t["id"] in recent:
            continue
        ph = sources.commons_photo(t["commons"], used, rnd=rnd, subject=t["topic"])
        if ph:
            copy = writer.write(topic=t)
            copy["pillar"] = t["pillar"]
            state.setdefault("used_topics", []).append(t["id"])
            return copy, ph, ""
    raise RuntimeError("no photo found")


def run_image(state, rnd, today, dry):
    copy, ph, src = make_image_post(state, rnd, today)
    os.makedirs(OUT, exist_ok=True)
    raw = os.path.join(OUT, "photo.jpg")
    ph["img"].save(raw, quality=95)
    copy["source"] = "Wikimedia Commons"
    out = os.path.join(OUT, f"post-{today}.jpg")
    poster.render(copy, raw, out, today)
    cap = caption_with_credit(copy, ph["credit"]) + (f"\n🔗 {src}" if src else "")
    state.setdefault("used_photos", []).append(ph["title"])
    print("IMAGE:", copy["headline"])
    with open(out.rsplit(".", 1)[0] + ".txt", "w", encoding="utf-8") as fh:
        fh.write(cap)
    if dry:
        print("----- CAPTION -----\n" + cap + "\n----- CARD -----\n" + json.dumps({k: copy.get(k) for k in ("headline", "sub", "question", "narration", "format")}, ensure_ascii=False))
        return out, cap
    if load(CFG, {}).get("approval", True):
        send_for_review(out, raw, copy, cap, "image")
        return "review", cap
    with dd_page():
        pid = publish_photo(out, cap)
    notify(pid, copy["headline"], "image")
    return pid, cap


def run_reel(state, rnd, today, dry):
    topics = load(os.path.join(HERE, "topics.json"), [])
    recent = state.get("used_topics", [])[-50:]
    footage, credit, t = None, "", None
    cands = [x for x in rnd.sample(topics, len(topics)) if x["id"] not in recent]
    for t in cands[:5]:  # real video first
        clip = (sources.pixabay_video(t["pexels"], state.get("used_videos", []), rnd=rnd)
                or sources.pexels_video(t["pexels"], state.get("used_videos", []), rnd=rnd)
                or sources.commons_video(t["commons"], state.get("used_videos", []), rnd=rnd, subject=t["topic"]))
        if clip:
            footage, credit = clip["path"], clip["credit"]
            state.setdefault("used_videos", []).append(clip["id"])
            break
    if not footage:  # no real video: a moving slideshow of 3-4 real photos of the topic
        os.makedirs(OUT, exist_ok=True)
        for t in cands[:6]:
            used = set(state.get("used_photos", []))
            stills, credits = [], []
            for k in range(4):
                ph = sources.commons_photo(t["commons"], used, rnd=rnd, subject=t["topic"], checks=4)
                if not ph:
                    break
                path = os.path.join(OUT, f"reel_photo{k}.jpg")
                ph["img"].save(path, quality=95)
                stills.append(path)
                credits.append(ph["credit"])
                used.add(ph["title"])
            if len(stills) >= 2:
                state.setdefault("used_photos", []).extend(sorted(used - set(state.get("used_photos", []))))
                footage = reel.slideshow(stills, 26, os.path.join(OUT, "slides.mp4"))
                credit = "; ".join(dict.fromkeys(credits))
                break
    if not footage:
        raise RuntimeError("no footage")
    copy = writer.write(topic=t)
    copy["pillar"] = t["pillar"]
    copy["source"] = "Wikimedia Commons" if ";" in credit else short_credit(credit)
    os.makedirs(OUT, exist_ok=True)
    vpath, _ = voice.make_voice(copy.get("narration", ""), os.path.join(OUT, "voice.mp3"))
    mpath, _ = music.pick(copy.get("mood", "warm"), 70, os.path.join(OUT, "music.mp3"), rnd)
    out = os.path.join(OUT, f"reel-{today}.mp4")
    reel.make(copy, out, footage, voice=vpath, music=mpath, when=today)
    cap = caption_with_credit(copy, credit) + "\n🎙️ ভয়েসওভার AI দিয়ে তৈরি"
    state.setdefault("used_topics", []).append(t["id"])
    print("REEL:", copy["headline"])
    with open(out.rsplit(".", 1)[0] + ".txt", "w", encoding="utf-8") as fh:
        fh.write(cap)
    if dry:
        print("----- CAPTION -----\n" + cap + "\n----- CARD -----\n" + json.dumps({k: copy.get(k) for k in ("headline", "sub", "question", "narration", "format")}, ensure_ascii=False))
        return out, cap
    if load(CFG, {}).get("approval", True):
        send_for_review(out, footage if footage.endswith(".jpg") else None, copy, cap, "reel")
        return "review", cap
    with dd_page():
        vid = facebook.publish_reel(out, cap, mode="publish", ai_label=bool(vpath))
    notify(vid, copy["headline"], "reel")
    return vid, cap


def parse_note(note):
    """'বিষয় | সোর্স' or two lines; 'now' anywhere = post right away."""
    note = (note or "").strip()
    now_flag = bool(__import__("re").search(r"(^|\s)(now|এখনই)(\s|$)", note, __import__("re").I))
    note = __import__("re").sub(r"(^|\s)(now|এখনই)(\s|$)", " ", note, flags=__import__("re").I).strip()
    parts = [x.strip() for x in __import__("re").split(r"\||\n", note) if x.strip()]
    text = parts[0] if parts else "পুরোনো দিনের একটি স্মৃতি"
    source = ""
    for x in parts[1:]:
        source = x.split(":", 1)[-1].strip() if x.lower().startswith(("source", "সোর্স")) else x
    return {"text": text, "source": source}, now_flag


def next_clip_time(state, cfg, now):
    h, m = map(int, cfg.get("clip_time", "22:00").split(":"))
    taken = set(state.get("clip_days", []))
    day = now.date()
    for i in range(0, 60):
        d = day + dt.timedelta(days=i)
        at = dt.datetime(d.year, d.month, d.day, h, m, tzinfo=DHAKA)
        if str(d) not in taken and at > now + dt.timedelta(minutes=20):
            return at
    return now + dt.timedelta(minutes=30)


def run_clip(state, cfg, file_id, kind, note, dry):
    now = dt.datetime.now(DHAKA)
    import re
    ready = bool(re.search(r"(^|\s)(ready|রেডি)(\s|$)", note or "", re.I))
    note = re.sub(r"(^|\s)(ready|রেডি)(\s|$)", " ", note or "", flags=re.I).strip()
    use_template = bool(re.search(r"(^|\s)(template|টেমপ্লেট)(\s|$)", note, re.I))
    note = re.sub(r"(^|\s)(template|টেমপ্লেট)(\s|$)", " ", note, flags=re.I).strip()
    clip_note, now_flag = parse_note(note)
    os.makedirs(OUT, exist_ok=True)
    ext = ".jpg" if kind == "photo" else ".mp4"
    src_path = telegram.download(file_id, os.path.join(OUT, "clip" + ext))
    if not ready and not use_template:
        # your own photo/video: write the caption (looking at the picture), then ask for approval
        frame = src_path
        if kind != "photo":
            frame = os.path.join(OUT, "clip_frame.jpg")
            __import__("subprocess").run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "2", "-i", src_path,
                                          "-frames:v", "1", frame])
        if not note:
            clip_note["text"] = ""
        copy = writer.write(clip_note=clip_note, image=frame)
        cap = copy.get("caption", "").strip()
        if clip_note.get("source"):
            cap = writer.fix_tags(cap + f"\n\n📌 সোর্স: {clip_note['source']}")
        print("OWN:", copy.get("headline"))
        if dry:
            return src_path
        send_for_review(src_path, None, copy, cap, "reel" if kind != "photo" else "image", regen=False)
        return "review"
    if ready:  # your own finished design: post as it is
        cap = re.sub(r"(^|\s)(now|এখনই)(\s|$)", " ", note, flags=re.I).strip()
        cap = writer.fix_tags(cap)
        when = None if now_flag else next_clip_time(state, cfg, now)
        if dry:
            return src_path
        with dd_page():
            if kind == "photo":
                pid = publish_photo(src_path, cap, when.timestamp() if when else None)
            else:
                pid = facebook.publish_reel(src_path, cap, mode="schedule" if when else "publish",
                                            schedule_unix=when.timestamp() if when else None, ai_label=False)
        if when:
            state.setdefault("clip_days", []).append(str(when.date()))
        notify(pid, cap.split("\n")[0][:60], "reel" if kind != "photo" else "image",
               f"⏰ পোস্ট হবে: {when:%d %b, %I:%M %p}" if when else "✅ এখনই পোস্ট হয়েছে")
        return pid
    copy = writer.write(clip_note=clip_note)
    copy["pillar"] = "স্মৃতির ঝাঁপি"
    copy["source"] = clip_note["source"] or "সংগৃহীত"
    cap = copy.get("caption", "").strip()
    if clip_note["source"]:
        cap += f"\n\n📌 সোর্স: {clip_note['source']}"
    when = None if now_flag else next_clip_time(state, cfg, now)
    if kind == "photo":
        out = os.path.join(OUT, "clip-post.jpg")
        poster.render(copy, src_path, out, now.date())
    else:
        mpath, _ = music.pick(copy.get("mood", "warm"), 95, os.path.join(OUT, "music.mp3"))
        out = os.path.join(OUT, "clip-reel.mp4")
        reel.make(copy, out, src_path, keep_clip_audio=True, music=mpath, when=now.date())
    print("CLIP:", copy["headline"], "->", when or "now")
    if dry:
        return out
    if cfg.get("approval", True) and not now_flag:
        send_for_review(out, None, copy, cap, "reel" if kind != "photo" else "image", regen=False)
        return "review"
    with dd_page():
        if kind == "photo":
            pid = publish_photo(out, cap, when.timestamp() if when else None)
        else:
            pid = facebook.publish_reel(out, cap, mode="schedule" if when else "publish",
                                        schedule_unix=when.timestamp() if when else None, ai_label=False)
    if when:
        state.setdefault("clip_days", []).append(str(when.date()))
        state["clip_days"] = state["clip_days"][-60:]
    notify(pid, copy["headline"], "reel" if kind != "photo" else "image",
           f"⏰ পোস্ট হবে: {when:%d %b, %I:%M %p}" if when else "✅ এখনই পোস্ট হয়েছে")
    return pid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", choices=["image", "reel", "check"])
    ap.add_argument("--clip-file")
    ap.add_argument("--clip-kind", default="video")
    ap.add_argument("--clip-note", default="")
    args = ap.parse_args()
    cfg = load(CFG, {})
    state = load(STATE, {"log": []})
    if args.force == "check":
        with dd_page():
            rep = facebook.check_report()
        print(rep)
        if telegram.enabled():
            telegram.notify("💿 Dopamine Disk টোকেন যাচাই:\n" + rep)
        return 0
    if args.clip_file:
        try:
            run_clip(state, cfg, args.clip_file, args.clip_kind, args.clip_note, args.dry_run)
        except Exception as e:  # noqa: BLE001
            print("clip failed:", e)
            if telegram.enabled():
                telegram.notify(f"⚠️ Dopamine Disk: ক্লিপটা থেকে পোস্ট বানানো যায়নি: {str(e)[:300]}")
        if not args.dry_run:
            save(STATE, state)
        return 0
    now = dt.datetime.now(DHAKA)
    today = now.date()
    rnd = random.Random(time.time())
    done = {x["slot"] for x in state["log"] if x["date"] == str(today)}
    todo = []
    if args.force:
        todo = [args.force]
    else:
        for slot in cfg.get("slots", []):
            h, m = map(int, slot["at"].split(":"))
            due = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if slot["kind"] not in done and due <= now < due + dt.timedelta(hours=cfg.get("late_window_hours", 4)):
                todo.append(slot["kind"])
    if not todo:
        print("Nothing due now.")
        return 0
    if not args.dry_run and not os.environ.get("DD_FB_PAGE_TOKEN"):
        print("DD_FB_PAGE_TOKEN secret is missing - add it in GitHub Secrets.")
        return 0
    for kind in todo[:1]:  # one post per run
        try:
            pid, _ = (run_image if kind == "image" else run_reel)(state, rnd, today, args.dry_run)
            state["log"].append({"date": str(today), "slot": kind, "id": str(pid), "time": now.isoformat()})
        except Exception as e:  # noqa: BLE001
            print(f"{kind} failed:", e)
            if telegram.enabled() and not args.dry_run:
                telegram.notify(f"⚠️ Dopamine Disk {kind} পোস্ট হয়নি: {str(e)[:300]}")
    state["log"] = state["log"][-200:]
    for k in ("used_photos", "used_videos", "used_topics", "used_facts"):
        state[k] = state.get(k, [])[-400:]
    if not args.dry_run:
        save(STATE, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
