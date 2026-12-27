"""Bangla copy for Dopamine Disk posts (Gemini). Concrete, human, Bangladeshi. Never invents facts.
Two passes: a writer pass with a randomly chosen post format, then an editor pass that fixes spelling,
cuts clichés and checks nothing was made up. A cliché filter retries anything that still sounds machine-written."""
import json
import os
import random
import re

from standpost.writer import gemini_call

VOICE = """তুমি "Dopamine Disk" পেজের লেখক। পেজটা বাংলাদেশের ৮০-৯০ দশক আর ২০০০-এর শুরুর দিনগুলো নিয়ে।
পাঠক: ২৮-৪৫ বছরের বাংলাদেশি, যারা ওই সময়ে বড় হয়েছেন। লেখা পড়ে তাদের মনে হবে "আরে, এটা তো আমার বাসার কথা!"

কীভাবে লিখবে:
- একজন মানুষ নিজের ছোটবেলার কথা বলছে, এমন সুরে। কবিতা বা রচনার ভাষা নয়, আড্ডার ভাষা। সহজ চলিত বাংলা।
- পাঠককে "আপনি" বলবে, নিজেদের "আমরা"।
- সাধারণ আবেগের কথা না বলে একটা নির্দিষ্ট ছোট দৃশ্য দেখাও: কে কী করছিল, কোন শব্দ, কোন জিনিস, কোন বকা।
  খারাপ: "সেই দিনগুলো ছিল অসাধারণ।"  ভালো: "ফিতা জট পাকালে আব্বা পেন্সিল ঢুকিয়ে এমন মনোযোগে ঘোরাতেন, যেন বোমা নিষ্ক্রিয় করছেন।"
- বাংলাদেশি বাস্তবতা: লোডশেডিং, বিটিভি, পাড়ার দোকান, মফস্বল, নানাবাড়ি, ঈদের ছুটি, স্কুলের টিফিন, আম্মা-আব্বার শাসন। হালকা রসিকতা চলবে।
- বাক্য ছোট রাখো। একটা অনুচ্ছেদে ১-৩টা বাক্য।
- শেষের প্রশ্ন এমন হবে যার উত্তর দিতে ভাবতে হয় না (একটা শব্দ, একটা নাম, একটা বিকল্প বেছে নেওয়া, বা নিজের ছোট গল্প)।
  "মনে পড়ে?", "মনে আছে?", "আপনারও কি মনে পড়ে?" ধরনের একঘেয়ে শেষ কখনো নয়। প্রশ্নটা বিষয়ের সাথে নির্দিষ্ট হবে,
  যেমন "আপনাদের বাসায় অ্যান্টেনা ঘোরানোর দায়িত্ব কার ছিল?" বা "ঘুড়ি কাটা গেলে আপনি দৌড়াতেন, নাকি কাঁদতেন?"
- প্রতিটা লাইনে প্রাণ থাকবে: কাজ, কথা, শব্দ, মজা। খালি বর্ণনা বা ভাববাচ্য নয়।
- ইন্দ্রিয়ের বর্ণনা (গন্ধ, শব্দ, স্বাদ, স্পর্শ) বাস্তবে সত্যি হতে হবে। যে জিনিসের গন্ধ হয় না তার গন্ধ লিখবে না।
  ভুল: "নাগরদোলার ঘ্রাণ", "ঘুড়ির সুর", "টিভির স্বাদ"। ঠিক: "মেলার জিলাপির ঘ্রাণ", "নাগরদোলার ক্যাঁচক্যাঁচ শব্দ", "নতুন বইয়ের গন্ধ"।
  লেখার আগে নিজেকে জিজ্ঞেস করো: বাস্তবে কি এটা এমন হয়? না হলে লিখবে না।

এগুলো কখনো লিখবে না (এগুলো যন্ত্রের লেখার মতো শোনায়):
সোনালী দিন/অধ্যায়, স্মৃতির পাতায়, হৃদয়ের মণিকোঠায়, অদ্ভুত ভালোলাগা, আজও বেঁচে আছে, এক অন্যরকম অনুভূতি, ভাষায় প্রকাশ করা যায় না,
সেই দিনগুলো আর ফিরে আসবে না, কোথায় হারিয়ে গেল সেই দিন, নস্টালজিয়ায় ডুবে, মন ছুঁয়ে যায়, সত্যিই অসাধারণ, এক কথায় অসাধারণ।

তথ্যের নিয়ম (খুব কড়া):
- কোনো তারিখ, সাল, দাম, সংখ্যা, মানুষের নাম, অনুষ্ঠানের নাম বা ঘটনা নিজে বানাবে না। নিচে দেওয়া থাকলেই শুধু লিখবে।
- দাম বা সাল লিখতে ইচ্ছা হলে লিখবে না, বরং পাঠককে জিজ্ঞেস করবে ("আপনার সময় দাম কত ছিল?")।
- কোনো গান, কবিতা, সিনেমার সংলাপ বা বইয়ের লাইন উদ্ধৃত করবে না।
- রাজনীতি, ধর্ম, কাউকে ছোট করা, বা "আগের দিনই ভালো ছিল, এখনকার ছেলেমেয়েরা খারাপ" ধরনের কথা নয়।
- ইমোজি ক্যাপশনে সর্বোচ্চ ২টা, শিরোনাম/সাব/প্রশ্নে একটাও নয়।"""

FORMATS = {
    "scene": "ধরন: একটা দৃশ্যের গল্প। প্রথম লাইনে একটা নির্দিষ্ট মুহূর্ত ('রাত ৮টা, কারেন্ট গেল...' ধরনের, কিন্তু সময়-সংখ্যা বানিয়ে নয়)। "
             "তারপর ২-৩টা ছোট অনুচ্ছেদে কী হতো, কে কী বলত। শেষে প্রশ্ন।",
    "checklist": "ধরন: চেকলিস্ট। হুক: 'যাদের বাসায় এটা ছিল, তারা এগুলো জানেন:' ধরনের। তারপর ৪-৫টা ছোট লাইন, প্রতিটা '• ' দিয়ে শুরু, "
                 "প্রতিটা একটা নির্দিষ্ট অভিজ্ঞতা। শেষে 'আপনি কয়টার সাথে মিল পেলেন?' ধরনের প্রশ্ন।",
    "choice": "ধরন: বেছে নিন। বিষয় নিয়ে ২-৩ লাইনের ছোট স্মৃতি, তারপর পাঠককে দুই বা তিনটা বিকল্প থেকে একটা বেছে নিতে বলো "
              "(যেমন 'আপনি কোন দলে ছিলেন: ক) ... খ) ...')। বিকল্পগুলো মজার আর বাস্তব হবে।",
    "then_now": "ধরন: তখন আর এখন। ২-৩টা জোড়া লাইন: 'তখন: ...' / 'এখন: ...'। হালকা রসিকতা, কাউকে ছোট না করে। "
                "শেষে প্রশ্ন: আপনার কাছে কোনটা মিস করেন।",
    "confession": "ধরন: স্বীকারোক্তি। হুক: 'সত্যি করে বলুন, আপনিও কি এটা করতেন?' ধরনের। ছোটবেলার একটা দুষ্টুমি বা অভ্যাস "
                  "যেটা প্রায় সবাই করেছে, ২-৩টা ছোট অনুচ্ছেদে। শেষে প্রশ্ন।",
}

KEYS = """শুধু JSON ফেরত দাও, এই কী-গুলো সহ:
headline: ছবির ওপর বড় শিরোনাম, ২৫-৫৫ অক্ষর। নির্দিষ্ট আর কৌতূহল জাগানো। সাধারণ কথা নয় ("মনে পড়ে?" একা যথেষ্ট নয়)।
highlight: শিরোনাম থেকে হুবহু নেওয়া ১-৩ শব্দ, সবচেয়ে চোখে পড়ার মতো অংশ (একই বানানে)
sub: শিরোনামের নিচে এক লাইন, ৪০-৯০ অক্ষর, একটা নির্দিষ্ট ছোট দৃশ্য
question: কমেন্ট টানার মতো প্রশ্ন, ২০-৫০ অক্ষর, সহজে উত্তর দেওয়া যায়
caption: ফেসবুক ক্যাপশন, ৫০-১১০ শব্দ, ওপরের ধরন মেনে। প্রথম লাইনে বিষয়ের মূল শব্দ (ফেসবুক সার্চের জন্য)। অনুচ্ছেদের মাঝে ফাঁকা লাইন।
  শেষে আলাদা লাইনে প্রশ্ন, তারপর ৫-৮টা ইংরেজি হ্যাশট্যাগ: #DopamineDisk অবশ্যই, মানুষ যা সার্চ করে (#Nostalgia #90sKids #ChildhoodMemories
  #Bangladesh #RetroBangladesh), আর বিষয়ের ১-২টা নির্দিষ্ট ইংরেজি ট্যাগ (#CassetteTape ধরনের)। বাংলা হ্যাশট্যাগ নয়।
narration: রিলের ভয়েসওভার, ৩৫-৫৫ শব্দ, মুখে বলার মতো ছোট ছোট বাক্য, ইমোজি/হ্যাশট্যাগ নয়, শেষে প্রশ্ন
mood: warm, sad, playful বা dramatic (ইংরেজিতে একটা)"""

EDITOR = """তুমি একজন কড়া বাংলা সম্পাদক। নিচে "Dopamine Disk" পেজের একটা পোস্টের JSON আর লেখকের পাওয়া তথ্য (BRIEF) আছে।
কাজ:
১. বানান, যুক্তাক্ষর আর ব্যাকরণ ঠিক করো (জোড়া লেগে যাওয়া শব্দ আলাদা করো)।
২. যন্ত্রের মতো শোনানো বা ক্লিশে কথা কেটে নির্দিষ্ট, মানুষের মতো কথা বসাও। নিষিদ্ধ: সোনালী দিন/অধ্যায়, স্মৃতির পাতায়, হৃদয়, অদ্ভুত ভালোলাগা,
   আজও বেঁচে আছে, অন্যরকম অনুভূতি, ভাষায় প্রকাশ করা যায় না, ফিরে আসবে না, হারিয়ে গেল, নস্টালজিয়ায় ডুবে, মন ছুঁয়ে যায়, অসাধারণ।
৩. বাস্তবে অসম্ভব বা অযৌক্তিক কথা ধরো আর ঠিক করো: যে জিনিসের গন্ধ/শব্দ/স্বাদ হয় না তার গন্ধ/শব্দ/স্বাদ (যেমন "নাগরদোলার ঘ্রাণ" ভুল,
   "নাগরদোলার ক্যাঁচক্যাঁচ" ঠিক), ভুল সময়ের জিনিস, বা বাংলাদেশে যা হতো না।
   জিনিসের গঠনও ঠিক হতে হবে: যেমন কুপিতে কাঁচের চিমনি থাকে না (হারিকেনে থাকে), ৯০-এর পাড়ার অফিসে সাধারণত এসি নয়, ফ্যান।
   caption, sub আর narration একে অপরের সাথে মিলবে, কোথাও উল্টো কথা থাকবে না।
   বাংলা অক্ষরে লেখা ইংরেজি শব্দের ভুল বানান ঠিক করো বা বাংলা বসাও (যেমন "পিনপড্রপ নীরবতা" নয়, "পিনপতন নীরবতা")।
৪. "মনে পড়ে?", "মনে আছে?" ধরনের একঘেয়ে শেষ বা প্রশ্ন থাকলে বিষয়ের সাথে নির্দিষ্ট, সহজে উত্তর দেওয়া যায় এমন প্রশ্নে বদলাও।
৫. BRIEF-এ নেই এমন কোনো তারিখ, সাল, দাম, সংখ্যা, নাম বা ঘটনা থাকলে সেই অংশ মুছে দাও বা প্রশ্নে বদলে দাও।
৬. caption-এ "• " দিয়ে শুরু হওয়া লাইন থাকলে সেগুলো রাখবে। যা ঠিক আছে তা বদলাবে না। দৈর্ঘ্য প্রায় একই রাখবে। headline থেকে highlight হুবহু থাকতে হবে।
৭. হ্যাশট্যাগ শুধু ইংরেজি।
একই কী-সহ শুধু সংশোধিত JSON ফেরত দাও।"""

CLICHES = re.compile(r"সোনালী|সোনালি দিন|স্মৃতির পাতা|হৃদয়|মণিকোঠা|অদ্ভুত ভালোলাগা|আজও বেঁচে|অন্যরকম অনুভূতি|ভাষায় প্রকাশ|"
                     r"ফিরে আসবে না|হারিয়ে গেল|নস্টালজিয়ায় ডুব|মন ছুঁয়ে|অসাধারণ|মনে পড়ে|মনে আছে\?|"
                     r"নাগরদোলার (ঘ্রাণ|গন্ধ)|ঘুড়ির (ঘ্রাণ|গন্ধ|সুর)|টিভির (ঘ্রাণ|গন্ধ|স্বাদ)")
DEFAULT_TAGS = "#DopamineDisk #Nostalgia #90sKids #ChildhoodMemories #Bangladesh #RetroBangladesh"


def fix_tags(caption):
    """Hashtags: English only, no duplicates, #DopamineDisk always there, 5-9 tags at the end."""
    tags = re.findall(r"#[^\s#]+", caption)
    body = re.sub(r"#[^\s#]+", "", caption)
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    good = []
    for t in tags + DEFAULT_TAGS.split():
        t = t.rstrip(".,!?;:।")
        if re.fullmatch(r"#[A-Za-z0-9]*[A-Za-z][A-Za-z0-9]*", t) and t.lower() not in [g.lower() for g in good]:
            good.append(t)
    if "#dopaminedisk" in [g.lower() for g in good]:
        good = ["#DopamineDisk"] + [g for g in good if g.lower() != "#dopaminedisk"]
    return body + "\n\n" + " ".join(good[:9])


def _tidy(out):
    """Small safety fixes the model sometimes misses."""
    for k in ("headline", "sub", "question"):
        if out.get(k):
            out[k] = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", str(out[k])).strip()
    if out.get("highlight") and out["highlight"] not in out.get("headline", ""):
        out["highlight"] = ""
    out["caption"] = fix_tags(out.get("caption", ""))
    return out


def _cliche_count(out):
    return len(CLICHES.findall(" ".join(str(out.get(k, "")) for k in ("headline", "sub", "caption", "narration"))))


def _ask(key, parts, temp):
    body = {"contents": [{"parts": parts}], "generationConfig": {"temperature": temp, "responseMimeType": "application/json"}}
    out = json.loads(gemini_call(key, body))
    return out[0] if isinstance(out, list) else out


def write(topic=None, fact=None, clip_note=None, image=None, fmt=None):
    key = os.environ.get("GEMINI_API_KEY")
    if fact:
        brief = (f"বিষয়: আজকের এই দিনে ({fact['year']} সাল)।\nএকমাত্র তথ্য (ইংরেজি, উইকিপিডিয়া থেকে): {fact['text']}\n"
                 "এই তথ্যের বাইরে কোনো নির্দিষ্ট তথ্য যোগ করবে না। শিরোনামে সালটা রাখবে (বাংলা অঙ্কে)।")
        fmt = fmt or "scene"
    elif clip_note:
        brief = (f"বিষয়: পেজ অ্যাডমিনের পাঠানো একটি ছবি/ভিডিও। অ্যাডমিনের নোট: {clip_note['text'] or '(নোট নেই — ছবি দেখে বুঝে নাও)'}\n"
                 f"সোর্স: {clip_note.get('source') or 'অজানা'}। নোটের বাইরে কোনো নির্দিষ্ট তথ্য যোগ করবে না।")
    else:
        brief = (f"বিষয়: {topic['topic']}।\nএটা সবার চেনা সাধারণ স্মৃতি। নির্দিষ্ট তথ্য (সাল, দাম, নাম) ছাড়া, "
                 "শুধু চেনা দৃশ্য আর অভিজ্ঞতা দিয়ে লেখো।")
    fmt = fmt if fmt in FORMATS else random.choice(list(FORMATS))
    parts = [{"text": VOICE + "\n\n" + FORMATS[fmt] + "\n\n" + KEYS + "\n\n" + brief}]
    if image and os.path.exists(image):
        import base64
        import io
        from PIL import Image
        im = Image.open(image).convert("RGB")
        im.thumbnail((768, 768))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        parts.append({"text": "ছবিটা (বা ভিডিওর একটা ফ্রেম) দেখে কী দেখা যাচ্ছে সেটা বুঝে লেখো। ছবিতে যা নেই তা বানাবে না।"})
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}})

    best, err = None, None
    for attempt in range(3):
        try:
            out = _ask(key, parts, 0.95)
            if not (out.get("headline") and out.get("caption")):
                continue
            try:  # editor pass
                ed = _ask(key, [{"text": EDITOR + "\n\nBRIEF:\n" + brief + "\n\nPOST:\n" + json.dumps(out, ensure_ascii=False)}], 0.2)
                if ed.get("headline") and ed.get("caption"):
                    out = ed
            except Exception as e:  # noqa: BLE001
                print("  editor pass skipped:", str(e)[:100])
            out = _tidy(out)
            out["format"] = fmt
            n = _cliche_count(out) + (2 if fmt == "checklist" and "•" not in out["caption"] else 0)
            print(f"  writer: format={fmt}, clichés={n}")
            if best is None or n < best.get("_score", 99):
                out["_score"] = n
                best = out
            if n == 0:
                out.pop("_score", None)
                return out
        except Exception as e:  # noqa: BLE001
            err = e
            print("  writer retry:", str(e)[:120])
    if best:
        best.pop("_score", None)
        return best
    print("  writer fallback:", err)
    t = (fact and f"{fact['year']} সালের আজকের দিন") or (clip_note and clip_note["text"]) or topic["topic"]
    return {"headline": t[:55], "sub": "আপনার বাসায় কি এমন ছিল?", "question": "আপনার স্মৃতিটা কমেন্টে লিখুন",
            "caption": f"{t}\n\nআপনার বাসায় কেমন ছিল? কমেন্টে লিখুন।\n\n" + DEFAULT_TAGS,
            "narration": f"{t}। আপনার বাসায় কেমন ছিল?", "mood": "warm", "format": "fallback"}
