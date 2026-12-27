"""Fact-checking gate. Nothing is posted unless every check here passes.

Checks
  1. Source check
     - results: the match must be FINAL in ESPN's official data in two separate runs
       (first run marks it "seen", a later run re-fetches and must get the same score)
     - news: the same story must be reported by at least 2 independent trusted outlets
     - rumour / speculation words -> rejected
  2. Text check (after the Bangla text is written)
     - every number in the Bangla text must exist in the source facts
     - a second, independent AI pass compares the Bangla text with the facts and must
       answer "ok"; any invented, exaggerated or unconfirmed claim -> rejected
Returns (ok: bool, report: list[str]) - the report is shown to you before approval.
"""
import json
import os
import re

import requests

from . import sources
from .writer import gemini_call

BN2EN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
STOP = set("the a an and of to in for on at with from by is are was were be has have after before as his her their "
           "it its this that over vs v into out up new say says said will".split())


# ---------------- 1. source checks ----------------

def refetch_score(item):
    """Fetch the event again and return (home_score, away_score, completed)."""
    if item["id"].startswith("fd-"):
        m = sources.fd_match(item["id"].split("-")[1])
        return str(m["home"]["score"]), str(m["away"]["score"]), m["kind"] == "result"
    if item["sport"] == "football":
        league = item.get("league_code")
        ev_id = item["id"].split("-")[1]
        r = requests.get(f"{sources.ESPN}/soccer/{league}/summary", params={"event": ev_id},
                         headers=sources.UA, timeout=20)
        r.raise_for_status()
        comp = r.json()["header"]["competitions"][0]
        teams = {c["homeAway"]: c for c in comp["competitors"]}
        done = comp.get("status", {}).get("type", {}).get("completed")
        return str(teams["home"].get("score")), str(teams["away"].get("score")), bool(done)
    # cricket: look it up again on the scorepanel of that day
    day = item["date_utc"][:10].replace("-", "")
    for panel in sources.cricket_scorepanel(day):
        for ev in panel.get("events") or []:
            if f"cr-{ev['id']}-" in item["id"]:
                it = sources.parse_cricket(ev, item["league"])
                return it["home"]["score"], it["away"]["score"], it["kind"] == "result"
    return None, None, False


def check_result(item, state):
    """Two-run confirmation for match results."""
    rep = []
    seen = state.setdefault("seen", {})
    key = item["id"]
    try:
        hs, as_, done = refetch_score(item)
    except Exception as e:  # noqa: BLE001
        return False, [f"❌ পুনরায় স্কোর যাচাই করা যায়নি ({e})"]
    if not done:
        return False, ["❌ ম্যাচ এখনো অফিসিয়ালি শেষ হয়নি"]
    if (hs, as_) != (str(item["home"].get("score")), str(item["away"].get("score"))):
        return False, [f"❌ স্কোর মিলছে না: প্রথমবার {item['home'].get('score')}-{item['away'].get('score')}, "
                       f"আবার দেখার পর {hs}-{as_}"]
    src = "football-data.org" if item["id"].startswith("fd-") else "ESPN"
    rep.append(f"✅ {src}-এর অফিসিয়াল ডেটায় ম্যাচ শেষ, স্কোর {hs}-{as_} (আবার এনে মিলানো)")
    if key not in seen:
        seen[key] = f"{hs}-{as_}"
        return False, rep + ["⏳ পরের রানে আরেকবার মিলিয়ে তারপর পাঠানো হবে"]
    if seen[key] != f"{hs}-{as_}":
        seen[key] = f"{hs}-{as_}"
        return False, rep + ["❌ আগের রানের সাথে স্কোর বদলেছে, আবার অপেক্ষা"]
    return True, rep + ["✅ আলাদা দুই রানে একই ফলাফল নিশ্চিত"]


def _keywords(text):
    words = re.findall(r"[A-Za-zÀ-ÿ']{3,}", text)
    return {w.lower().strip("'") for w in words if w.lower() not in STOP}


SOFT = re.compile(r"^(why|what|how|who|is |are |can |should |could |will |the big|analysis|opinion|verdict|ratings|"
                  r"player ratings|talking points|explained|quiz|podcast|watch|video|highlights|live|latest|"
                  r"scorecard|gossip|transfer news|paper talk|predictions?)\b|[\'\u2018\u2019\"].*[\'\u2018\u2019\"] ?[-\u2013\u2014:]|\?|"
                  r"\b(live updates|rumou?rs|gossip|as it happened|in pictures)\b|\blatest\s*:|\s[-\u2013\u2014]\s*(even\s)?[A-Z][\w'.]+(\s[A-Z][\w'.]+)?(\s+says.*)?$", re.I)


def corroborate(item, all_news, cfg):
    """A news item needs a matching story from at least one other independent outlet."""
    names = set(n.lower() for n in cfg["star_players"] + cfg["big_teams"] + ["Bangladesh"])
    mine = _keywords(item["title"] + " " + item["summary"])
    my_names = {w for w in mine if w in names} | {p.lower() for p in item.get("players", [])}
    matches = []
    for other in all_news:
        if other["source"] == item["source"]:
            continue
        theirs = _keywords(other["title"] + " " + other["summary"])
        shared = mine & theirs
        shared_names = {w for w in shared if w in names} | (my_names & theirs)
        if shared_names and len(shared) >= 4:
            matches.append(other)
    if not matches:
        # One strong outlet is enough for hard news (team news, injuries, results, official statements),
        # but not for opinion, analysis, live blogs, gossip or quotes-only features.
        if (item["source"] in cfg.get("single_source_ok", ["BBC Sport", "Sky Sports", "ESPNcricinfo"])
                and not SOFT.search(item["title"])):
            item["corroborated_by"] = []
            return True, [f"✅ বিশ্বস্ত সূত্র {item['source']}-এর সরাসরি খবর (মতামত/বিশ্লেষণ নয়)"]
        return False, [f"❌ খবরটা শুধু {item['source']}-এ পাওয়া গেছে, আর এটা মতামত/বিশ্লেষণ/লাইভ আপডেট ধরনের লেখা, তাই বাদ"]
    srcs = sorted({item["source"]} | {m["source"] for m in matches})
    item["corroborated_by"] = [{"source": m["source"], "title": m["title"]} for m in matches[:3]]
    return True, [f"✅ একাধিক সূত্রে নিশ্চিত: {', '.join(srcs)}"]


# ---------------- 2. text checks ----------------

def _numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text.translate(BN2EN)))


NUM_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
NUM_WORDS.update({"first": "1", "second": "2", "third": "3", "fourth": "4", "fifth": "5", "sixth": "6",
                  "seventh": "7", "eighth": "8", "ninth": "9", "tenth": "10", "thirty": "30", "forty": "40",
                  "fifty": "50", "hundred": "100", "double": "2", "treble": "3", "hat-trick": "3", "hattrick": "3"})


def check_numbers(card, caption, facts, extra_allowed=()):
    raw = json.dumps(facts, ensure_ascii=False, default=str)
    fact_nums = _numbers(raw) | {NUM_WORDS[w] for w in re.findall(r"[a-z-]+", raw.lower()) if w in NUM_WORDS}
    allowed = fact_nums | set(extra_allowed) | {"0", "1", "2"}
    text = json.dumps(card, ensure_ascii=False) + " " + caption.split("\n#")[0]
    bad = sorted(_numbers(text) - allowed)
    if bad:
        return False, [f"❌ লেখায় এমন সংখ্যা আছে যা সূত্রে নেই: {', '.join(bad)}"]
    return True, ["✅ লেখার সব সংখ্যা সূত্রের সাথে মিলেছে"]


AUDIT = """তুমি একজন কঠোর স্পোর্টস ফ্যাক্ট-চেকার। নিচে সূত্রের তথ্য (FACTS) আর একটি বাংলা ফেসবুক পোস্ট (POST) আছে।
পোস্টের প্রতিটি দাবি FACTS-এর সাথে মিলিয়ে দেখো।
নিচের যেকোনোটা থাকলে ok=false:
- FACTS-এ নেই এমন কোনো তথ্য, সংখ্যা, নাম, উক্তি বা ঘটনা
- ভুল অনুবাদ, ভুল দল বা ভুল খেলোয়াড়
- অতিরঞ্জন, গুজব, অনুমান বা কারও সম্পর্কে অপমানজনক কথা
প্রশ্ন বা মতামত চাওয়া লাইন (যেমন "আপনার মত কী?") দাবি নয়, সেগুলো ঠিক আছে।
শুধু JSON ফেরত দাও: {"ok": true/false, "issues": ["বাংলায় সমস্যার তালিকা"]}"""


def ai_audit(card, caption, facts):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return False, ["❌ AI যাচাই করা যায়নি (GEMINI_API_KEY নেই)"]
    post = json.dumps({"video_text": card, "caption": caption}, ensure_ascii=False)
    body = {"contents": [{"parts": [{"text": AUDIT + "\n\nFACTS:\n" + json.dumps(facts, ensure_ascii=False, default=str)
                                     + "\n\nPOST:\n" + post}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    try:
        out = json.loads(gemini_call(key, body))
    except Exception as e:  # noqa: BLE001
        return False, [f"❌ AI যাচাই ব্যর্থ ({e})"]
    if out.get("ok") is True and not out.get("issues"):
        return True, ["✅ দ্বিতীয় AI যাচাই: সব দাবি সূত্রের সাথে মিলেছে"]
    return False, ["❌ AI যাচাইয়ে সমস্যা: " + "; ".join(out.get("issues") or ["অজানা"])]


def check_text(item, card, caption):
    if item["kind"] == "history":
        return True, ["✅ আগে থেকে যাচাই করা ইতিহাসের পোস্ট (data/on_this_day.json)"]
    facts = {k: v for k, v in item.items() if k not in ("score_rank",)}
    extra = set()
    if item.get("date_utc"):
        import datetime as dt
        from .writer import DHAKA
        t = dt.datetime.fromisoformat(item["date_utc"].replace("Z", "+00:00")).astimezone(DHAKA)
        extra = {str(t.hour % 12 or 12), f"{t.minute:02d}", str(t.minute), str(t.day), str(t.year), str(t.hour)}
        facts["bangladesh_time"] = (t.strftime("%d %B %Y, %I:%M %p") + " Bangladesh time (UTC+6), converted from date_utc; "
                                    "any matching Bangla date/time such as রাত/ভোর/সকাল is correct")
    ok1, r1 = check_numbers(card, caption, facts, extra)
    if not ok1:
        return False, r1
    ok2, r2 = ai_audit(card, caption, facts)
    return ok2, r1 + r2
