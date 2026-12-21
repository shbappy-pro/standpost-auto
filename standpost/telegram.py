"""Approval through a private Telegram bot (free).

Each reel that passes every check is sent to you on Telegram with the caption and the
full verification report, plus two buttons:  ✅ পোস্ট করুন   ❌ বাতিল
Only your own chat (TELEGRAM_CHAT_ID) can approve. On the next run the approved reel is
downloaded back from Telegram and posted to the Page.

Secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
"""
import json
import os

import requests


def _api(method, **kw):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    r = requests.post(f"https://api.telegram.org/bot{token}/{method}", timeout=120, **kw)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {data}")
    return data["result"]


def enabled():
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def _send_media(chat, path, head):
    """Sends a reel (.mp4) or an image post (.jpg/.png). Returns (message, file_id)."""
    with open(path, "rb") as fh:
        if path.lower().endswith((".jpg", ".jpeg", ".png")):
            # as a document too would keep full quality, but a photo previews best on the phone
            msg = _api("sendPhoto", data={"chat_id": chat, "caption": head[:1000]}, files={"photo": fh})
            return msg, msg["photo"][-1]["file_id"]
        msg = _api("sendVideo", data={"chat_id": chat, "caption": head[:1000], "supports_streaming": "true"},
                   files={"video": fh})
        return msg, msg["video"]["file_id"]


def send_for_approval(key, video_path, caption, report, title):
    chat = os.environ["TELEGRAM_CHAT_ID"]
    head = f"🆕 অনুমোদনের অপেক্ষায়: {title}\n\n🔎 যাচাই রিপোর্ট:\n" + "\n".join(report)
    msg, fid = _send_media(chat, video_path, head)
    buttons = {"inline_keyboard": [[{"text": "✅ পোস্ট করুন", "callback_data": f"ok|{key}"[:64]},
                                    {"text": "❌ বাতিল", "callback_data": f"no|{key}"[:64]}]]}
    _api("sendMessage", data={"chat_id": chat, "text": "📝 ফেসবুক ক্যাপশন:\n\n" + caption[:3800],
                              "reply_to_message_id": msg["message_id"], "reply_markup": json.dumps(buttons)})
    return fid


def read_decisions(offset):
    """Returns (decisions [(key, 'ok'|'no', callback_id, chat_id, message_id)], new_offset)."""
    chat = str(os.environ["TELEGRAM_CHAT_ID"])
    ups = _api("getUpdates", data={"offset": offset, "timeout": 0, "allowed_updates": json.dumps(["callback_query"])})
    out = []
    for u in ups:
        offset = max(offset, u["update_id"] + 1)
        cb = u.get("callback_query")
        if not cb or "|" not in (cb.get("data") or ""):
            continue
        msg = cb.get("message") or {}
        if str((msg.get("chat") or {}).get("id")) != chat:  # only you can approve
            continue
        verdict, key = cb["data"].split("|", 1)
        out.append((key, verdict, cb["id"], msg["chat"]["id"], msg["message_id"]))
    return out, offset


def answer(callback_id, text, chat_id=None, message_id=None):
    try:
        _api("answerCallbackQuery", data={"callback_query_id": callback_id, "text": text[:190]})
    except Exception:  # noqa: BLE001 - already answered / too old: still update the message
        pass
    try:
        if chat_id and message_id:
            _api("editMessageReplyMarkup", data={"chat_id": chat_id, "message_id": message_id,
                                                 "reply_markup": json.dumps({"inline_keyboard": []})})
            _api("sendMessage", data={"chat_id": chat_id, "text": text, "reply_to_message_id": message_id})
    except Exception as e:  # noqa: BLE001
        print("  telegram answer failed:", e)


def notify(text):
    try:
        _api("sendMessage", data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text[:4000]})
    except Exception as e:  # noqa: BLE001
        print("  telegram notify failed:", e)


def download(file_id, out_path):
    f = _api("getFile", data={"file_id": file_id})
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    r = requests.get(f"https://api.telegram.org/file/bot{token}/{f['file_path']}", timeout=300)
    r.raise_for_status()
    with open(out_path, "wb") as fh:
        fh.write(r.content)
    return out_path


def send_manual(video_path, caption, report, title):
    """Manual-post mode: send the finished reel or image + caption for you to post yourself."""
    chat = os.environ["TELEGRAM_CHAT_ID"]
    is_img = video_path.lower().endswith((".jpg", ".jpeg", ".png"))
    how = ("👉 ছবিটা সেভ করুন, নিচের ক্যাপশন কপি করে ফেসবুকে ছবির পোস্ট দিন।" if is_img else
           "👉 ভিডিওটা সেভ করুন, নিচের ক্যাপশন কপি করে ফেসবুকে রিল হিসেবে পোস্ট করুন।")
    head = (("🖼️" if is_img else "🎬") + f" পোস্টের জন্য প্রস্তুত: {title}\n\n🔎 যাচাই রিপোর্ট:\n"
            + "\n".join(report) + "\n\n" + how)
    msg, _ = _send_media(chat, video_path, head)
    _api("sendMessage", data={"chat_id": chat, "text": caption[:4000], "reply_to_message_id": msg["message_id"]})


def send_posted(post_id, title, report, is_reel):
    """After an automatic post: a short note with the Facebook link and a delete button."""
    chat = os.environ["TELEGRAM_CHAT_ID"]
    pid = str(post_id)
    link = (f"https://www.facebook.com/{pid.split('_')[0]}/posts/{pid.split('_')[1]}" if "_" in pid else f"https://www.facebook.com/reel/{pid}")
    text = (("🎬" if is_reel else "🖼️") + f" অটো পোস্ট হয়েছে: {title}\n{link}\n\n🔎 যাচাই রিপোর্ট:\n"
            + "\n".join(report)[:3000] + "\n\nভুল থাকলে নিচের বাটনে চাপুন, সাথে সাথে Facebook থেকে মুছে যাবে।")
    buttons = {"inline_keyboard": [[{"text": "🗑️ Facebook থেকে মুছে দিন", "callback_data": f"del|{pid}"[:64]}]]}
    try:
        _api("sendMessage", data={"chat_id": chat, "text": text[:4000], "reply_markup": json.dumps(buttons),
                                  "disable_web_page_preview": "true"})
    except Exception as e:  # noqa: BLE001
        print("  telegram notify failed:", e)
