"""Turns facts into Bangla text: the on-screen card + the Facebook caption.

With GEMINI_API_KEY set, Google's free Gemini tier writes natural Bangla.
Without it, a built-in template writer handles match results and fixtures
(news needs Gemini, because it must be translated).
"""
import datetime as dt
import json
import os
import re

import requests

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
BN_MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট",
             "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]
DHAKA = dt.timezone(dt.timedelta(hours=6))

# Common names, used when Gemini is not available (Gemini handles the rest).
BN_NAMES = {
    "Argentina": "আর্জেন্টিনা", "Brazil": "ব্রাজিল", "Spain": "স্পেন", "France": "ফ্রান্স",
    "Germany": "জার্মানি", "Portugal": "পর্তুগাল", "England": "ইংল্যান্ড", "Italy": "ইতালি",
    "Netherlands": "নেদারল্যান্ডস", "Bangladesh": "বাংলাদেশ", "India": "ভারত", "Pakistan": "পাকিস্তান",
    "Sri Lanka": "শ্রীলঙ্কা", "Australia": "অস্ট্রেলিয়া", "New Zealand": "নিউজিল্যান্ড",
    "South Africa": "দক্ষিণ আফ্রিকা", "West Indies": "ওয়েস্ট ইন্ডিজ", "Afghanistan": "আফগানিস্তান",
    "Zimbabwe": "জিম্বাবুয়ে", "Ireland": "আয়ারল্যান্ড",
    "Real Madrid": "রিয়াল মাদ্রিদ", "Barcelona": "বার্সেলোনা", "Atlético Madrid": "অ্যাতলেতিকো মাদ্রিদ",
    "Manchester United": "ম্যানচেস্টার ইউনাইটেড", "Manchester City": "ম্যানচেস্টার সিটি",
    "Liverpool": "লিভারপুল", "Arsenal": "আর্সেনাল", "Chelsea": "চেলসি",
    "Tottenham Hotspur": "টটেনহ্যাম", "Newcastle United": "নিউক্যাসল", "Aston Villa": "অ্যাস্টন ভিলা",
    "Bayern Munich": "বায়ার্ন মিউনিখ", "Borussia Dortmund": "ডর্টমুন্ড", "Paris Saint-Germain": "পিএসজি",
    "Juventus": "জুভেন্টাস", "Inter Milan": "ইন্টার মিলান", "AC Milan": "এসি মিলান", "Napoli": "নাপোলি",
    "Inter Miami CF": "ইন্টার মায়ামি", "Inter Miami": "ইন্টার মায়ামি",
    "Bayern München": "বায়ার্ন মিউনিখ", "Internazionale Milano": "ইন্টার মিলান", "Milan": "এসি মিলান",
    "Paris Saint-Germain": "পিএসজি", "Atlético de Madrid": "অ্যাতলেতিকো মাদ্রিদ", "Club Atlético de Madrid": "অ্যাতলেতিকো মাদ্রিদ",
    "Real Madrid": "রিয়াল মাদ্রিদ", "Barcelona": "বার্সেলোনা", "Al Nassr": "আল নাসর", "Hull City": "হাল সিটি",
}


def bn(n):
    return str(n).translate(BN_DIGITS)


def bn_name(name):
    return BN_NAMES.get(name, name)


def dhaka_time(iso):
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(DHAKA)
    h = t.hour % 12 or 12
    part = "রাত" if t.hour >= 20 or t.hour < 4 else "ভোর" if t.hour < 6 else "সকাল" if t.hour < 12 \
        else "দুপুর" if t.hour < 15 else "বিকাল" if t.hour < 18 else "সন্ধ্যা"
    return f"{part} {bn(h)}:{bn(f'{t.minute:02d}')}", f"{bn(t.day)} {BN_MONTHS[t.month - 1]}"


# ---------------- Gemini ----------------

_MODELS = None


def _candidate_models(key):
    """Free-tier friendly order: env override, then stable 'flash' models, then 'flash-lite'."""
    global _MODELS
    if _MODELS is not None:
        return _MODELS
    want = os.environ.get("GEMINI_MODEL")
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                     params={"key": key, "pageSize": 200}, timeout=20)
    r.raise_for_status()
    names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    bad = ("image", "tts", "audio", "live", "embedding", "exp", "preview", "omni", "thinking")
    flash = sorted([n for n in names if "flash" in n and "lite" not in n and not any(x in n for x in bad)], reverse=True)
    lite = sorted([n for n in names if "flash-lite" in n and not any(x in n for x in bad)], reverse=True)
    rest = [n for n in names if "flash" in n and n not in flash and n not in lite]
    # mix stronger and lighter models so one exhausted quota doesn't block the run
    mixed = []
    for a, b in zip(flash + [None] * len(lite), lite + [None] * len(flash)):
        mixed += [m for m in (a, b) if m]
    _MODELS = ([want] if want else []) + mixed + rest
    print("  Gemini models to try:", ", ".join(_MODELS[:6]))
    return _MODELS


_DEAD = [False]


def gemini_call(key, body):
    """Call Gemini. On no-quota / overloaded / timeout, retry once, then try the next model."""
    import time
    if _DEAD[0]:
        raise RuntimeError("Gemini unavailable earlier in this run - skipping")
    last = None
    started = time.time()
    for model in list(_candidate_models(key))[:8]:
        if time.time() - started > 180:
            break
        for attempt in range(2):
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  params={"key": key}, json=body, timeout=30)
            except requests.RequestException as e:
                last = f"{model}: {type(e).__name__}"
                print(f"    Gemini {model}: {type(e).__name__}")
                break  # slow model - move on
            if r.status_code != 200:
                print(f"    Gemini {model}: HTTP {r.status_code} {r.text[:120]!r}")
            if r.status_code in (403, 404):
                last = f"{model}: {r.status_code}"
                break  # not available for this key - next model
            if r.status_code == 429:
                last = f"{model}: 429 (free quota used up)"
                break  # quota is per model - try the next one right away
            if r.status_code >= 500:
                last = f"{model}: {r.status_code}"
                time.sleep(5)
                continue
            r.raise_for_status()
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return re.sub(r"^```(json)?|```$", "", text.strip()).strip()
    _DEAD[0] = True
    raise RuntimeError("no Gemini model answered (" + (last or "none") + ")")


RULES = """তুমি "The Stand Post" নামে একটি বাংলাদেশি স্পোর্টস ফেসবুক পেজের কনটেন্ট লেখক।
নিয়ম:
- শুধু নিচে দেওয়া তথ্য ব্যবহার করবে। কোনো স্কোর, পরিসংখ্যান, উক্তি বা ঘটনা নিজে বানাবে না।
- গুজব, অনুমান বা কারও ব্যক্তিগত জীবন নিয়ে অপমানজনক কিছু লিখবে না। নিরপেক্ষ থাকবে।
- খেলোয়াড় ও দলের নাম বাংলায় লিখবে (বাংলাদেশে প্রচলিত বানানে)। সংখ্যা বাংলা অঙ্কে।
- ভাষা সহজ, প্রাণবন্ত, ফেসবুকের দর্শকদের জন্য।
- ক্যাপশন ছাড়া আর কোনো কী-তে (tag, headline, big_lines, points, question ইত্যাদি) ইমোজি বা বিশেষ চিহ্ন দেবে না — এগুলো ছবিতে বসে।
- "stats" শুধু তখনই দেবে যখন তথ্যে দুই দলের তুলনামূলক সংখ্যা আছে (যেমন বলের দখল, শট)। না থাকলে [] দেবে।
শুধু JSON ফেরত দেবে, এই কী-গুলো দিয়ে:
{"tag": "কার্ডের উপরের ছোট ট্যাগ, ১-৩ শব্দ, যেমন ফাইনাল / হট আপডেট / প্রিমিয়ার লিগ", "headline": "সর্বোচ্চ ৮ শব্দের শিরোনাম",
 "big_lines": ["শিরোনামকে ৩ ভাগে: ১ম লাইন (২-৪ শব্দ)", "২য় লাইন: মূল চমকের ১-২ শব্দ, সবচেয়ে বড় করে দেখানো হবে", "৩য় লাইন (২-৪ শব্দ)"],
 "home_bn": "প্রথম দলের বাংলা নাম বা null", "away_bn": "দ্বিতীয় দলের বাংলা নাম বা null",
 "lines": ["স্কোরকার্ডের নিচে ছোট লাইন, যেমন গোলদাতা ও মিনিট; না থাকলে খালি"],
 "points": ["২-৩টি মূল তথ্য, প্রতিটি সর্বোচ্চ ১০ শব্দ। কোনো তথ্যে সংখ্যা থাকলে সংখ্যাটা লাইনের শুরুতে রাখো"],
 "stats": [{"label": "বাংলা লেবেল", "home": "প্রথম দলের সংখ্যা", "away": "দ্বিতীয় দলের সংখ্যা"}],
 "stats_teams": ["প্রথম দল", "দ্বিতীয় দল"],
 "question": "দর্শকের কাছে একটি প্রশ্ন, যাতে তারা কমেন্ট করে",
 "voiceover": "২-৩ বাক্যের বাংলা ধারাভাষ্য, ২০ সেকেন্ডের কম",
 "caption": "ফেসবুক ক্যাপশন: ইমোজি দিয়ে শিরোনাম, তারপর ৩-৫ লাইনে ঘটনা, শেষে প্রশ্ন + 👇",
 "hashtags": ["৪-৬টি প্রাসঙ্গিক হ্যাশট্যাগ, # ছাড়া, ইংরেজিতে, যেমন দলের নাম বা লিগ"]}"""


def gemini_write(facts, kind_hint):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    body = {
        "contents": [{"parts": [{"text": RULES + f"\n\nপোস্টের ধরন: {kind_hint}\nতথ্য (JSON):\n"
                                 + json.dumps(facts, ensure_ascii=False, default=str)}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
    }
    return json.loads(gemini_call(key, body))


# ---------------- card building ----------------

def _hashtags(tags):
    clean = []
    for t in tags or []:
        t = re.sub(r"[^\w]", "", str(t).lstrip("#"))
        if t and t.lower() not in {x.lower() for x in clean}:
            clean.append(t)
    return " ".join("#" + t for t in (clean + ["TheStandPost"])[:7])


def _team_colors(team):
    cols = list(team.get("colors") or [])
    if team.get("alt"):
        cols.append(team["alt"])
    return cols[:3] or ["#8899AA"]


def fallback_text(item):
    """Template Bangla for results / fixtures when Gemini is unavailable."""
    h, a = item["home"], item["away"]
    hn, an = bn_name(h["name"]), bn_name(a["name"])
    if item["kind"] == "upcoming":
        tm, day = dhaka_time(item["date_utc"])
        return {"tag": f"{item.get('league', '')}  •  আসন্ন ম্যাচ", "headline": "কে জিতবে আজ?",
                "home_bn": hn, "away_bn": an, "lines": [], "points": [],
                "question": f"আপনার সাপোর্ট কোন দলে? {hn} না {an}?",
                "voiceover": f"আজ মুখোমুখি {hn} এবং {an}। আপনার সাপোর্ট কোন দলে?",
                "caption": f"🔥 আজ মাঠে {hn} বনাম {an}!\n\n⏰ বাংলাদেশ সময় {day}, {tm}\n\nকে জিতবে বলে মনে করেন? কমেন্টে লিখুন 👇",
                "hashtags": [h["name"].replace(" ", ""), a["name"].replace(" ", ""), "Football"]}
    if item["sport"] == "football":
        hs, as_ = int(h.get("score") or 0), int(a.get("score") or 0)
        if hs == as_:
            headline = "সমতায় শেষ ম্যাচ"
        else:
            headline = f"জয় পেল {hn if hs > as_ else an}"
        lines = [f"{g['player']} {bn(g['minute'])}" + (" (আত্মঘাতী)" if "Own" in g.get("type", "") else "")
                 for g in item.get("goals", [])][:4]
        lines = ["গোল: " + ", ".join(lines)] if lines else []
        return {"tag": f"{item.get('league', '')}  •  পূর্ণ সময়", "headline": headline,
                "home_bn": hn, "away_bn": an, "lines": lines, "points": [],
                "question": "ম্যাচটা নিয়ে আপনার মত কী?",
                "voiceover": f"{hn} {bn(hs)}, {an} {bn(as_)}। {headline}।",
                "caption": f"⚽ {hn} {bn(hs)} - {bn(as_)} {an}\n\n{headline}!\n\nম্যাচটা নিয়ে আপনার মত কী? 👇",
                "hashtags": [h["name"].replace(" ", ""), a["name"].replace(" ", ""), "Football"]}
    # cricket
    summ = item.get("summary") or ""
    return {"tag": f"{item.get('format') or 'ক্রিকেট'}  •  ফলাফল", "headline": "ম্যাচ শেষ",
            "home_bn": hn, "away_bn": an, "lines": [summ] if summ else [],
            "points": [f"ম্যাচসেরা: {item['potm']}"] if item.get("potm") else [],
            "question": "এই ম্যাচ নিয়ে আপনার মত কী?",
            "voiceover": f"{hn} বনাম {an}। {summ}",
            "caption": f"🏏 {hn} বনাম {an}\n\n{summ}\n\nআপনার মত কমেন্টে জানান 👇",
            "hashtags": ["Cricket", h["name"].replace(" ", ""), a["name"].replace(" ", "")]}


def write(item):
    """Returns (card, caption, voiceover) for an item, or None if it can't be written."""
    kind = item["kind"]
    facts = {k: v for k, v in item.items() if k not in ("id",)}
    if kind == "history":
        txt = item["text"]
    else:
        txt = None
        try:
            txt = gemini_write(facts, {"result": "ম্যাচের ফলাফল", "upcoming": "আসন্ন ম্যাচ (প্রিভিউ)",
                                       "news": "খেলোয়াড়/ক্লাবের খবর"}.get(kind, kind))
        except Exception as e:  # noqa: BLE001 - fall back to templates on any AI error
            print("  Gemini error:", e)
        if not txt:
            if kind == "news":
                return None
            txt = fallback_text(item)

    card = {"tag": txt.get("tag", ""), "points": list(txt.get("points", []))[:3],
            "stats": [x for x in (txt.get("stats") or []) if isinstance(x, dict)][:3],
            "teams": txt.get("stats_teams"),
            "question": txt.get("question"), "source": item.get("source")}
    big = [x for x in (txt.get("big_lines") or []) if x]
    if kind in ("result", "upcoming"):
        h, a = item["home"], item["away"]
        hn, an = txt.get("home_bn") or bn_name(h["name"]), txt.get("away_bn") or bn_name(a["name"])
        card["home_bn"], card["away_bn"] = hn, an
        if kind == "upcoming":
            tm, day = dhaka_time(item["date_utc"])
            card["lines"] = [[f"{hn} বনাম {an}", "w"], [tm, "g"], [f"{day} • বাংলাদেশ সময়", "w"]]
        elif item["sport"] == "football":
            score = f"{bn(h.get('score') or 0)} - {bn(a.get('score') or 0)}"
            card["lines"] = [[f"{hn} বনাম {an}", "w"], [score, "g"], [txt["headline"], "w"]]
            card["points"] = list(txt.get("lines", []))[:2] + card["points"]
        else:
            card["lines"] = [[f"{hn} বনাম {an}", "w"], [txt["headline"], "g"]]
            rows = []
            for t_, n_ in ((h, hn), (a, an)):
                sc = _short_cricket(bn(t_.get("score") or ""))
                if sc:
                    rows.append(f"{n_}: {sc}")
            card["points"] = rows + card["points"]
        card["points"] = card["points"][:3]
    elif kind == "history":
        card["lines"] = [[f"{item['date_bn']}, {item.get('year_line', '').split('•')[0].strip()}", "w"]] + \
            _split_headline(txt["headline"])
    else:
        card["lines"] = [[big[0], "w"], [big[1], "g"]] + ([[big[2], "w"]] if len(big) > 2 else []) \
            if len(big) >= 2 else _split_headline(txt["headline"])

    caption = txt.get("caption", "").strip()
    if kind == "news" and item.get("source"):
        caption += f"\n\nসূত্র: {item['source']}"
    caption += "\n\n" + _hashtags(txt.get("hashtags"))
    return card, caption, txt.get("voiceover", "")


def _split_headline(text):
    """'৩৬ বছরের অপেক্ষা শেষ, আর্জেন্টিনা বিশ্বচ্যাম্পিয়ন!' -> white part + green punch."""
    if "," in text:
        a, b = text.split(",", 1)
        return [[a.strip(), "w"], [b.strip(), "g"]]
    words = text.split()
    if len(words) <= 2:
        return [[text, "g"]]
    k = max(1, len(words) - 2)
    return [[" ".join(words[:k]), "w"], [" ".join(words[k:]), "g"]]


def _short_cricket(score):
    """'২৫৬ (৪৯.৩/৫০ ov, target ২৮৪)' -> '২৫৬ (৪৯.৩ ওভার)'"""
    if not score:
        return None
    m = re.match(r"^([^\s(]+)\s*\(([\d০-৯.]+)", score)
    if m:
        return f"{m.group(1)} ({m.group(2)} ওভার)"
    return score.split(" (")[0]
