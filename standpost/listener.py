"""Always-on Telegram listener (runs inside a ~6 hour GitHub Actions job, then restarts itself).

- Waits for your ✅ / ❌ taps with Telegram long-polling, so an approved post goes to Facebook
  within seconds instead of whenever GitHub's (often hours-late) schedule fires.
- Everything it needs is in the Telegram message itself: the caption message is a reply to the
  video/photo message, so no shared state file is touched (no git conflicts with the auto-post job).
- Every 15 minutes it also starts the "Stand Post auto reels" workflow, because GitHub's own
  15-minute schedule is unreliable.
"""
import datetime as dt
import json
import os
import time

import requests

from standpost import facebook, telegram

CAPTION_HEAD = "📝 ফেসবুক ক্যাপশন:"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")


def _dispatch(workflow):
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not token:
        return
    r = requests.post(f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                      json={"ref": os.environ.get("GITHUB_REF_NAME", "main")}, timeout=30)
    print(f"  dispatch {workflow}: HTTP {r.status_code}")


def _handle(cb, expiry_hours):
    msg = cb.get("message") or {}
    chat = str((msg.get("chat") or {}).get("id"))
    if chat != str(os.environ["TELEGRAM_CHAT_ID"]):
        return  # only your own chat can approve
    verdict, _, arg = (cb.get("data") or "").partition("|")
    cb_id, msg_id = cb["id"], msg.get("message_id")
    if verdict == "ddnew":
        kind = arg if arg in ("image", "reel") else "image"
        code = _dispatch_inputs("dopamine.yml", {"force": kind})
        telegram._api("answerCallbackQuery", data={"callback_query_id": cb_id,
                                                   "text": "🔄 নতুন একটা বানানো হচ্ছে..." if code == 204 else f"⚠️ HTTP {code}"})
        try:  # keep this one in the chat as a queued option: its ✅ still works later
            old_text = msg.get("text") or ""
            telegram._api("editMessageText", data={
                "chat_id": chat, "message_id": msg_id,
                "text": "🗂️ এটা রেখে দেওয়া হলো — পরে চাইলে ✅ চাপলেই পোস্ট হবে।\n\n" + old_text[:3800],
                "reply_markup": json.dumps({"inline_keyboard": [[{"text": "✅ এটাই পোস্ট করুন", "callback_data": "ddok|1"},
                                                                 {"text": "❌ বাদ", "callback_data": "ddno|1"}]]})})
        except Exception as e:  # noqa: BLE001
            print("  edit failed:", e)
        telegram.notify(f"⏳ নতুন {'রিল' if kind == 'reel' else 'ছবির পোস্ট'} বানানো হচ্ছে, ৩-৫ মিনিটে আসবে।")
        return
    if verdict in ("ddok", "ddno"):
        if verdict == "ddno":
            telegram.answer(cb_id, "❌ বাদ দেওয়া হলো।", chat, msg_id)
            return
        text = msg.get("text") or ""
        caption = text.split("📝 ক্যাপশন:", 1)[-1].strip()
        media = msg.get("reply_to_message") or {}
        telegram._api("answerCallbackQuery", data={"callback_query_id": cb_id, "text": "⏳ পোস্ট হচ্ছে..."})
        old = os.environ.get("FB_PAGE_ID"), os.environ.get("FB_PAGE_TOKEN")
        try:
            os.environ["FB_PAGE_ID"] = os.environ.get("DD_FB_PAGE_ID") or "1171773739352927"
            os.environ["FB_PAGE_TOKEN"] = os.environ.get("DD_FB_PAGE_TOKEN", "")
            if media.get("photo"):
                path = telegram.download(media["photo"][-1]["file_id"], os.path.join(OUT, f"dd_{msg_id}.jpg"))
                pid = facebook.publish_photo(path, caption)
            elif media.get("video"):
                path = telegram.download(media["video"]["file_id"], os.path.join(OUT, f"dd_{msg_id}.mp4"))
                pid = facebook.publish_reel(path, caption, mode="publish")
            else:
                raise RuntimeError("ছবি/ভিডিওটা খুঁজে পাওয়া যায়নি")
            telegram.answer(cb_id, f"✅ Dopamine Disk-এ পোস্ট হয়েছে (id {pid})", chat, msg_id)
        except Exception as e:  # noqa: BLE001
            telegram.notify(f"⚠️ Dopamine Disk-এ পোস্ট করা যায়নি: {str(e)[:300]}")
        finally:
            os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"] = old[0] or "", old[1] or ""
        return
    if verdict == "ddel":
        old = os.environ.get("FB_PAGE_ID"), os.environ.get("FB_PAGE_TOKEN")
        try:
            os.environ["FB_PAGE_ID"] = os.environ.get("DD_FB_PAGE_ID") or "1171773739352927"
            os.environ["FB_PAGE_TOKEN"] = os.environ.get("DD_FB_PAGE_TOKEN", "")
            facebook.delete_post(arg)
            telegram.answer(cb_id, "🗑️ Dopamine Disk থেকে মুছে দেওয়া হয়েছে।", chat, msg_id)
        except Exception as e:  # noqa: BLE001
            telegram.answer(cb_id, f"⚠️ মুছতে পারিনি: {str(e)[:150]}", chat, msg_id)
        finally:
            os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"] = old[0] or "", old[1] or ""
        return
    if verdict == "del":
        try:
            facebook.delete_post(arg)
            telegram.answer(cb_id, "🗑️ Facebook থেকে মুছে দেওয়া হয়েছে।", chat, msg_id)
        except Exception as e:  # noqa: BLE001
            telegram.answer(cb_id, f"⚠️ মুছতে পারিনি: {str(e)[:150]}", chat, msg_id)
        return
    if verdict != "ok":
        telegram.answer(cb_id, "❌ বাতিল করা হয়েছে, পোস্ট হবে না।", chat, msg_id)
        return
    sent = dt.datetime.fromtimestamp(msg.get("date", 0), dt.timezone.utc)
    if dt.datetime.now(dt.timezone.utc) - sent > dt.timedelta(hours=expiry_hours):
        telegram.answer(cb_id, f"⌛ {expiry_hours} ঘণ্টার পুরনো খবর, তাই আর পোস্ট করা হলো না।", chat, msg_id)
        return
    text = msg.get("text") or ""
    caption = text.split(CAPTION_HEAD, 1)[-1].strip()
    media = msg.get("reply_to_message") or {}
    telegram._api("answerCallbackQuery", data={"callback_query_id": cb_id, "text": "⏳ পোস্ট হচ্ছে..."})
    try:
        if media.get("photo"):
            path = telegram.download(media["photo"][-1]["file_id"], os.path.join(OUT, f"tg_{msg_id}.jpg"))
            pid = facebook.publish_photo(path, caption)
        elif media.get("video"):
            path = telegram.download(media["video"]["file_id"], os.path.join(OUT, f"tg_{msg_id}.mp4"))
            pid = facebook.publish_reel(path, caption, mode="publish")
        else:
            raise RuntimeError("ছবি/ভিডিওটা খুঁজে পাওয়া যায়নি")
        telegram.answer(cb_id, f"✅ ফেসবুকে পোস্ট হয়েছে (id {pid})", chat, msg_id)
        print("  posted", pid)
    except Exception as e:  # noqa: BLE001
        print("  post failed:", e)
        telegram.notify(f"⚠️ পোস্ট করা যায়নি: {str(e)[:300]}\nআবার চেষ্টা করতে Claude-কে জানান।")


DHAKA = dt.timezone(dt.timedelta(hours=6))


def _repo_json(path):
    """Reads the latest copy of a repo file (the auto-post job keeps state.json up to date)."""
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if repo and token:
        r = requests.get(f"https://api.github.com/repos/{repo}/contents/{path}",
                         headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github.raw"},
                         timeout=30)
        if r.ok:
            return r.json()
    with open(os.path.join(os.path.dirname(OUT), path), encoding="utf-8") as f:
        return json.load(f)


def status_text():
    state, cfg = _repo_json("data/state.json"), _repo_json("config.json")
    now = dt.datetime.now(DHAKA)
    today = now.strftime("%Y-%m-%d")
    todays = sorted((x for x in state.get("log", []) if x.get("date") == today and x.get("posted")),
                    key=lambda x: x["time"])
    times = [dt.datetime.fromisoformat(x["time"]).astimezone(DHAKA) for x in todays]
    cap, gap = cfg.get("max_posts_per_day", 14), cfg.get("min_minutes_between_posts", 25)
    n0, n1 = cfg.get("night_hours_dhaka", [0, 9])
    q0, q1 = cfg.get("quiet_hours_dhaka", [2, 7])
    lines = [f"📊 আজকের অবস্থা ({now:%I:%M %p})", f"✅ আজ পোস্ট হয়েছে: {len(todays)}টা (সীমা {cap}টা)"]
    if times:
        lines.append(f"🕒 শেষ পোস্ট: {times[-1]:%I:%M %p}")
        lines.append("📋 সময়গুলো: " + ", ".join(f"{t:%I:%M %p}" for t in times))
    else:
        lines.append("🕒 আজ এখনো কোনো পোস্ট হয়নি")
    if len(todays) >= cap:
        why = "আজকের সীমা পূর্ণ, রাত ১২টার পর আবার শুরু হবে।"
    elif q0 <= now.hour < q1:
        why = f"এখন বিরতির সময় (রাত {q0}টা থেকে সকাল {q1}টা), এরপর আবার পোস্ট হবে।"
    elif n0 <= now.hour < n1 and sum(n0 <= t.hour < n1 for t in times) >= cfg.get("max_night_posts", 3):
        why = f"রাতের ৩টা পোস্ট হয়ে গেছে, সকাল {n1}টার পর আবার পোস্ট হবে।"
    elif times and (now - times[-1]).total_seconds() < gap * 60:
        nxt = times[-1] + dt.timedelta(minutes=gap)
        why = f"দুই পোস্টের মাঝে {gap} মিনিট ফাঁক রাখা হচ্ছে, পরের পোস্ট {nxt:%I:%M %p}-এর পর।"
    else:
        why = "সিস্টেম চালু আছে, প্রতি ১৫ মিনিটে নতুন খবর খোঁজে। ভালো নতুন খবর এলেই পোস্ট হবে।"
    lines.append("ℹ️ " + why)
    return "\n".join(lines)


def _dispatch_inputs(workflow, inputs):
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    r = requests.post(f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches",
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                      json={"ref": os.environ.get("GITHUB_REF_NAME", "main"), "inputs": inputs}, timeout=30)
    return r.status_code


DD_MODE = os.environ.get("LISTENER_MODE") == "dopamine"


def dd_status_text():
    state = _repo_json("dopamine/state.json")
    now = dt.datetime.now(DHAKA)
    today = now.strftime("%Y-%m-%d")
    done = [x for x in state.get("log", []) if x.get("date") == today]
    lines = [f"💿 Dopamine Disk ({now:%I:%M %p})", f"আজ তৈরি হয়েছে: {len(done)}টা ({', '.join(x['slot'] for x in done) or 'এখনো কিছু না'})",
             "রোজ: দুপুর ১:৩০ ছবি, রাত ৮:৩০ রিল — অনুমোদনের জন্য এখানে আসবে।",
             "নিজের বানানো ছবি/ভিডিও পাঠালে: ক্যাপশন লিখে অনুমোদনের জন্য পাঠাব (চাইলে সাথে এক লাইনে বিষয় লিখুন)।",
             "কোনো ডিজাইন পছন্দ না হলে: নিজে বানিয়ে ওই পোস্টের ক্যাপশন মেসেজে Reply করে পাঠান — সেই ক্যাপশনেই পোস্ট হবে।",
             "নিজের ক্যাপশনসহ হুবহু পোস্ট: শুরুতে ready (এখনই চাইলে now)। পুরোনো ক্লিপ টেমপ্লেটে বসাতে: template | বিষয় | সোর্স।"]
    return "\n".join(lines)


def _post_remake(msg, media, caption):
    """Your own remake of a suggested design, sent as a reply to its caption: post it with that caption."""
    kind, f = media
    if f.get("file_size", 0) > 20 * 1024 * 1024:
        telegram.notify("⚠️ ফাইলটা ২০ MB-এর বেশি, ছোট করে আবার পাঠান।")
        return
    old = os.environ.get("FB_PAGE_ID"), os.environ.get("FB_PAGE_TOKEN")
    try:
        os.environ["FB_PAGE_ID"] = os.environ.get("DD_FB_PAGE_ID") or "1171773739352927"
        os.environ["FB_PAGE_TOKEN"] = os.environ.get("DD_FB_PAGE_TOKEN", "")
        telegram.notify("⏳ আপনার ডিজাইন আর আগের ক্যাপশন দিয়ে পোস্ট হচ্ছে...")
        os.makedirs(OUT, exist_ok=True)
        path = telegram.download(f["file_id"], os.path.join(OUT, f"remake_{msg.get('message_id')}" +
                                                         (".jpg" if kind == "photo" else ".mp4")))
        pid = facebook.publish_photo(path, caption) if kind == "photo" else facebook.publish_reel(path, caption, mode="publish")
        pid = str(pid)
        link = (f"https://www.facebook.com/{pid.split('_')[0]}/posts/{pid.split('_')[1]}" if "_" in pid
                else f"https://www.facebook.com/reel/{pid}")
        buttons = {"inline_keyboard": [[{"text": "🗑️ Dopamine Disk থেকে মুছে দিন", "callback_data": f"ddel|{pid}"[:64]}]]}
        telegram._api("sendMessage", data={"chat_id": os.environ["TELEGRAM_CHAT_ID"],
                                           "text": f"✅ পোস্ট হয়েছে: {link}", "reply_markup": json.dumps(buttons)})
    except Exception as e:  # noqa: BLE001
        telegram.notify(f"⚠️ পোস্ট করা যায়নি: {str(e)[:300]}")
    finally:
        os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"] = old[0] or "", old[1] or ""


def _on_text(msg):
    if str(msg.get("chat", {}).get("id")) != str(os.environ.get("TELEGRAM_CHAT_ID")):
        return  # only answer the owner's chat
    has_media = msg.get("video") or msg.get("photo") or msg.get("document")
    if not DD_MODE:
        if has_media:
            telegram.notify("💿 Dopamine Disk-এর ক্লিপ/ছবি এখন আলাদা bot-এ পাঠান। এই bot শুধু The Stand Post-এর।")
        else:
            telegram.notify(status_text())
        return
    note = msg.get("caption") or ""
    media = None
    if msg.get("video"):
        media = ("video", msg["video"])
    elif msg.get("photo"):
        media = ("photo", msg["photo"][-1])
    elif (msg.get("document") or {}).get("mime_type", "").startswith(("video/", "image/")):
        doc = msg["document"]
        media = ("video" if doc["mime_type"].startswith("video/") else "photo", doc)
    replied = (msg.get("reply_to_message") or {}).get("text") or ""
    if media and "📝 ক্যাপশন:" in replied:
        _post_remake(msg, media, replied.split("📝 ক্যাপশন:", 1)[-1].strip())
        return
    if media:
        kind, f = media
        if f.get("file_size", 0) > 20 * 1024 * 1024:
            telegram.notify("⚠️ ফাইলটা ২০ MB-এর বেশি, Telegram bot এত বড় ফাইল নামাতে পারে না। "
                            "ছোট করে (২ মিনিটের কম বা কম কোয়ালিটিতে) আবার পাঠান।")
            return
        code = _dispatch_inputs("dopamine.yml", {"clip_file": f["file_id"], "clip_kind": kind, "clip_note": note[:900]})
        telegram.notify("💿 পেয়েছি! ক্যাপশন লিখে অনুমোদনের জন্য পাঠাচ্ছি, ২-৪ মিনিট লাগবে।"
                        if code == 204 else f"⚠️ কাজ শুরু করা গেল না (HTTP {code})")
        return
    text = msg.get("text") or ""
    if "http" in text:
        telegram.notify("🔗 লিংক থেকে ভিডিও নামানো হয় না। ক্লিপ/ছবিটা ফোনে সেভ করে সরাসরি এখানে পাঠান, "
                        "ক্যাপশনে লিখুন: বিষয় | সোর্স (যেমন: ৯০ দশকের হরলিক্সের বিজ্ঞাপন | বিটিভি)। "
                        "এখনই পোস্ট চাইলে শেষে now লিখুন।")
        return
    telegram.notify(dd_status_text())


def run(minutes=340, autopost_every=15, expiry_hours=8):
    os.makedirs(OUT, exist_ok=True)
    end = time.time() + minutes * 60
    next_auto = time.time() + 60
    offset = 0
    print(f"Listening on Telegram for {minutes} minutes...")
    while time.time() < end:
        if time.time() >= next_auto:
            if DD_MODE:
                _dispatch("dopamine.yml")  # Dopamine Disk checks its slots about once an hour
                next_auto = time.time() + 60 * 60
            else:
                _dispatch("autopost.yml")
                next_auto = time.time() + autopost_every * 60
        try:
            ups = telegram._api("getUpdates", data={"offset": offset, "timeout": 50,
                                                    "allowed_updates": '["callback_query","message"]'})
        except Exception as e:  # noqa: BLE001
            print("  getUpdates error:", e)
            time.sleep(10)
            continue
        for u in ups:
            offset = max(offset, u["update_id"] + 1)
            if u.get("callback_query"):
                try:
                    _handle(u["callback_query"], expiry_hours)
                except Exception as e:  # noqa: BLE001
                    print("  handle error:", e)
            elif u.get("message"):
                try:
                    _on_text(u["message"])
                except Exception as e:  # noqa: BLE001
                    print("  status error:", e)
    # confirm the last updates so they are not handled twice, then hand over to a fresh run
    try:
        telegram._api("getUpdates", data={"offset": offset, "timeout": 0})
    except Exception:  # noqa: BLE001
        pass
    _dispatch("dopamine-listener.yml" if DD_MODE else "telegram-listener.yml")
