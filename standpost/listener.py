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


def _on_text(msg):
    if str(msg.get("chat", {}).get("id")) != str(os.environ.get("TELEGRAM_CHAT_ID")):
        return  # only answer the owner's chat
    telegram.notify(status_text())


def run(minutes=340, autopost_every=15, expiry_hours=8):
    os.makedirs(OUT, exist_ok=True)
    end = time.time() + minutes * 60
    next_auto = time.time() + 60
    offset = 0
    print(f"Listening on Telegram for {minutes} minutes...")
    while time.time() < end:
        if time.time() >= next_auto:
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
    _dispatch("telegram-listener.yml")
