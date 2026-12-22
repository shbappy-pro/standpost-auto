"""Bangla copy for Dopamine Disk posts (Gemini), warm nostalgic voice. Never invents facts."""
import json
import os

from standpost.writer import gemini_call

RULES = """তুমি "Dopamine Disk" নামের একটি বাংলাদেশি নস্টালজিয়া ফেসবুক পেজের লেখক।
পাঠক: যারা ৮০-৯০ দশক আর ২০০০-এর শুরুতে বড় হয়েছেন।
স্টাইল: উষ্ণ, আবেগী, গল্পের মতো, "আমরা" দিয়ে লেখা — যেন বন্ধু পুরোনো দিনের কথা মনে করিয়ে দিচ্ছে। সহজ চলিত বাংলা।
- পাঠককে সবসময় "আপনি" বলে সম্বোধন করবে, কখনো "তুমি" বা "তুই" নয়।
- শব্দ, গন্ধ, আলো, ছোট ছোট দৃশ্যের বর্ণনা দিয়ে আবেগ জাগাবে (যেমন বিকেলের রোদ, মায়ের ডাক, রেডিওর খসখসে আওয়াজ)।
নিয়ম:
- কোনো তারিখ, নাম, সংখ্যা, দাম বা ঘটনা নিজে বানাবে না। নির্দিষ্ট তথ্য শুধু নিচে দেওয়া থাকলে লিখবে।
- কোনো গান, কবিতা বা বইয়ের লাইন উদ্ধৃত করবে না।
- রাজনীতি, ধর্ম বা কাউকে খোঁচা দেওয়া কিছু লিখবে না।
- ইমোজি অল্প (ক্যাপশনে সর্বোচ্চ ৩টা)। হ্যাশট্যাগ ক্যাপশনের শেষে ৪-৬টা।
শুধু JSON ফেরত দাও, এই কী-গুলো সহ:
headline: ছবির ওপর বড় শিরোনাম, ৩৫-৬০ অক্ষর, কৌতূহল জাগানো (প্রশ্ন হলে ভালো)
sub: শিরোনামের নিচে এক লাইনের আবেগী বাক্য, ৬০-110 অক্ষর
question: কমেন্ট টানার মতো ছোট প্রশ্ন, ২৫-55 অক্ষর
caption: ফেসবুক ক্যাপশন, ৮০-150 শব্দ। গঠন: এক লাইনের হুক, তারপর ২-৩টা ছোট অনুচ্ছেদ (মাঝে ফাঁকা লাইন), শেষে আলাদা লাইনে প্রশ্ন, তারপর হ্যাশট্যাগ (#DopamineDisk থাকবে, বাকিগুলো বাংলা-ইংরেজি মিশিয়ে বিষয়ভিত্তিক)
highlight: শিরোনাম থেকে হুবহু নেওয়া ১-৩ শব্দের সবচেয়ে আবেগী অংশ (শিরোনামে যেমন আছে ঠিক তেমন বানানে)
narration: রিলের ভয়েসওভার, ৪০-60 শব্দ, শোনার উপযোগী, কোনো ইমোজি/হ্যাশট্যাগ নয়
mood: বিষয়ের আবেগ — warm, sad, playful, dramatic এর একটি (ইংরেজিতে)
আর ক্যাপশনের প্রথম লাইনে বিষয়ের মূল শব্দগুলো রাখবে যাতে ফেসবুক সার্চে পাওয়া যায় (SEO)।"""


def write(topic=None, fact=None, clip_note=None):
    key = os.environ.get("GEMINI_API_KEY")
    if fact:
        brief = (f"বিষয়: আজকের এই দিনে ({fact['year']} সাল)।\nএকমাত্র তথ্য (ইংরেজি, উইকিপিডিয়া থেকে): {fact['text']}\n"
                 "এই তথ্যের বাইরে কোনো নির্দিষ্ট তথ্য যোগ করবে না। শিরোনামে সালটা রাখবে (বাংলা অঙ্কে)।")
    elif clip_note:
        brief = (f"বিষয়: পেজ অ্যাডমিনের পাঠানো একটি পুরোনো ক্লিপ/ছবি। অ্যাডমিনের নোট: {clip_note['text']}\n"
                 f"সোর্স: {clip_note.get('source') or 'অজানা'}। নোটের বাইরে কোনো নির্দিষ্ট তথ্য যোগ করবে না।")
    else:
        brief = f"বিষয়: {topic['topic']}। এটা সবার পরিচিত সাধারণ স্মৃতি — নির্দিষ্ট তথ্য ছাড়াই আবেগ দিয়ে লেখো।"
    body = {"contents": [{"parts": [{"text": RULES + "\n\n" + brief}]}],
            "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}}
    err = None
    for _ in range(3):
        try:
            out = json.loads(gemini_call(key, body))
            if isinstance(out, list):
                out = out[0]
            if out.get("headline") and out.get("caption"):
                return out
        except Exception as e:  # noqa: BLE001
            err = e
            print("  writer retry:", str(e)[:120])
    if True:
        print("  writer fallback:", err)
        t = (fact and f"{fact['year']} সালের আজকের দিন") or (clip_note and clip_note["text"]) or topic["topic"]
        return {"headline": t[:60], "sub": "মনে পড়ে সেই দিনগুলোর কথা?", "question": "আপনার স্মৃতি কমেন্টে লিখুন",
                "caption": f"{t}\n\nআপনার কী মনে পড়ে? কমেন্টে লিখুন।\n\n#DopamineDisk #নস্টালজিয়া #৯০দশক #শৈশব",
                "narration": f"{t}। মনে পড়ে সেই দিনগুলোর কথা?", "mood": "warm"}
