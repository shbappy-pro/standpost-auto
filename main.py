"""The Stand Post - automatic reel poster.

Run:  python main.py               (normal run: find news, make reels, post)
      python main.py --dry-run     (make reels, do not post)
      python main.py --fixtures tests/fixtures.json --dry-run   (offline test)
      python main.py --check       (check Facebook token)
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from standpost import sources, writer  # noqa: E402

DHAKA = writer.DHAKA
STATE = os.path.join(ROOT, "data", "state.json")
OUT = os.path.join(ROOT, "output")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def parse_time(s):
    """Any timestamp string -> timezone-aware UTC datetime (naive ones are taken as UTC), or None."""
    if not s:
        return None
    t = None
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime
            t = parsedate_to_datetime(s)
        except Exception:  # noqa: BLE001
            return None
    if t is None:
        return None
    return t.replace(tzinfo=dt.timezone.utc) if t.tzinfo is None else t.astimezone(dt.timezone.utc)


# ---------------- collecting candidates ----------------

def mentions(text, names):
    t = text.lower()
    return [n for n in names if re.search(r"\b" + re.escape(n.lower()) + r"\b", t)]


ALL_NEWS = []  # every recent trusted story, used to cross-check news


ALIASES = {"Manchester United": ["Man United", "Manchester United"], "Manchester City": ["Man City", "Manchester City"],
           "Bayern Munich": ["Bayern"], "Paris Saint-Germain": ["Paris Saint-Germain", "PSG"],
           "Inter Milan": ["Internazionale", "Inter"], "AC Milan": ["Milan"], "Barcelona": ["Barcelona", "Barça"],
           "Real Madrid": ["Real Madrid"]}


def is_big_team(name, cfg):
    n = (name or "").lower()
    for b in cfg["big_teams"]:
        for a in ALIASES.get(b, [b]):
            if a.lower() == n or re.search(r"\b" + re.escape(a.lower()) + r"\b", n):
                return True
    return False


def collect(cfg):
    items, now = [], now_utc()
    big = set(cfg["big_teams"])
    weights = {"fifa.world": 60, "uefa.champions": 45, "uefa.euro": 55, "conmebol.america": 55,
               "eng.1": 30, "esp.1": 30, "ita.1": 20, "ger.1": 20, "fra.1": 15}

    fd_weights = {"WC": 60, "EC": 55, "CL": 45, "PL": 30, "PD": 30, "SA": 20, "BL1": 20, "FL1": 15}
    if os.environ.get("FOOTBALL_DATA_API_KEY"):
        try:
            fd = sources.fd_matches(sources.today_ymd(-1, dash=True), sources.today_ymd(1, dash=True))
        except Exception as e:  # noqa: BLE001
            print(f"  skip football-data.org: {e}")
            fd = []
        print(f"  football-data.org: {len(fd)} matches (yesterday-tomorrow)")
        for it in fd:
            start = parse_time(it["date_utc"])
            is_big = is_big_team(it["home"]["name"], cfg) or is_big_team(it["away"]["name"], cfg)
            base = fd_weights.get(it["league_code"], 10) + (60 if is_big else 0)
            if it["kind"] == "result" and start and now - start < dt.timedelta(hours=14):
                it["score_rank"] = base + 20
                items.append(it)
            elif (it["kind"] == "upcoming" and cfg.get("upcoming_posts") and is_big and start
                  and dt.timedelta(hours=1) < start - now < dt.timedelta(hours=9)):
                it["score_rank"] = base - 10
                items.append(it)
    football_leagues = {} if os.environ.get("FOOTBALL_DATA_API_KEY") else cfg["football_leagues"]
    for league, lname in football_leagues.items():
        for day in (sources.today_ymd(-1), sources.today_ymd(0), sources.today_ymd(1)):
            try:
                evs = sources.football_events(league, day)
            except Exception as e:  # noqa: BLE001
                print(f"  skip {league} {day}: {e}")
                continue
            for ev in evs:
                it = sources.parse_football(ev, lname, league)
                if not it:
                    continue
                start = parse_time(it["date_utc"])
                is_big = it["home"]["name"] in big or it["away"]["name"] in big
                base = weights.get(league, 10) + (60 if is_big else 0)
                if it["kind"] == "result" and start and now - start < dt.timedelta(hours=14):
                    it["score_rank"] = base + 20
                    items.append(it)
                elif (it["kind"] == "upcoming" and cfg.get("upcoming_posts") and is_big and start
                      and dt.timedelta(hours=1) < start - now < dt.timedelta(hours=9)):
                    it["score_rank"] = base - 10
                    items.append(it)

    teams = set(cfg["cricket_teams"])
    for day in (sources.today_ymd(-1), sources.today_ymd(0)):
        try:
            panels = sources.cricket_scorepanel(day)
        except Exception as e:  # noqa: BLE001
            print(f"  skip cricket {day}: {e}")
            continue
        for panel in panels:
            lname = (panel.get("leagues") or [{}])[0].get("name", "")
            for ev in panel.get("events") or []:
                it = sources.parse_cricket(ev, lname)
                if not it or it["kind"] != "result":
                    continue
                names = {it["home"]["name"], it["away"]["name"]}
                international = names <= teams
                keyword = any(k.lower() in lname.lower() for k in cfg["cricket_leagues_keyword"])
                if not (international or (keyword and names & teams) or
                        any(k.lower() in lname.lower() for k in ("bangladesh premier", "indian premier"))):
                    continue
                start = parse_time(it["date_utc"])
                if start and now - start > dt.timedelta(hours=36):
                    continue
                it["score_rank"] = 50 + (70 if "Bangladesh" in names else 0) + (20 if international else 0)
                items.append(it)

    if cfg.get("news_posts"):
        news = []
        for lg in cfg["news_leagues"]:
            try:
                news += sources.espn_news(lg)
            except Exception as e:  # noqa: BLE001
                print(f"  skip news {lg}: {e}")
        for name in sources.TRUSTED_RSS:
            try:
                news += sources.rss(name)
            except Exception as e:  # noqa: BLE001
                print(f"  skip {name}: {e}")
        recent = [n for n in news if not (parse_time(n.get("published")) and
                                          now - parse_time(n.get("published")) > dt.timedelta(hours=24))]
        ALL_NEWS[:] = recent
        for n in news:
            if sources.is_rumour(n):
                continue
            pub = parse_time(n.get("published"))
            if pub and now - pub > dt.timedelta(hours=10):
                continue
            text = n["title"] + " " + n["summary"]
            stars = mentions(text, cfg["star_players"]) + [p for p in n.get("players", [])
                                                         if mentions(p, cfg["star_players"])]
            bigt = mentions(text, cfg["big_teams"] + ["Bangladesh"])
            if not stars and not bigt:
                continue
            n["score_rank"] = 40 + 25 * bool(stars) + 10 * len(bigt[:2]) + (40 if "Bangladesh" in text else 0)
            items.append(n)
    return items


def _int(x):
    m = re.match(r"\s*(\d+)", str(x or ""))
    return int(m.group(1)) if m else None


def reel_reason(it, cfg):
    """Why this item could go viral (-> video reel), or None (-> static image post)."""
    kind = it.get("kind")
    if kind == "history":
        return "আজকের দিনে ইতিহাস"
    home, away = it.get("home") or {}, it.get("away") or {}
    names = [home.get("name", ""), away.get("name", "")]
    text = " ".join([it.get("title", ""), it.get("summary", "")] + names + list(it.get("players") or []))
    if re.search(r"\bBangladesh\b", text):
        return "বাংলাদেশ"
    stars = mentions(text, cfg.get("star_players", []))
    if stars:
        return "তারকা খেলোয়াড়: " + ", ".join(stars[:2])
    if kind in ("result", "upcoming") and it.get("sport", "football") == "football":
        hb, ab = is_big_team(names[0], cfg), is_big_team(names[1], cfg)
        if hb and ab:
            return "বড় দুই দলের লড়াই"
        big_cup = it.get("league_code") in ("WC", "EC") or it.get("league") in ("বিশ্বকাপ", "ইউরো", "কোপা আমেরিকা")
        if big_cup and (hb or ab):
            return "বড় টুর্নামেন্ট"
        if kind == "result":
            hs, as_ = _int(home.get("score")), _int(away.get("score"))
            if hs is not None and as_ is not None:
                if (hb and hs < as_) or (ab and as_ < hs):
                    return "অঘটন: বড় দল হেরেছে"
                if (hb or ab) and abs(hs - as_) >= 4:
                    return "বড় ব্যবধানের জয়"
    return None


def history_item(cfg, state):
    if not cfg.get("history_posts"):
        return None
    today = dt.datetime.now(DHAKA)
    md = today.strftime("%m-%d")
    for h in load_json(os.path.join(ROOT, "data", "on_this_day.json"), []):
        hid = f"history-{h['md']}-{today.year}"
        if h["md"] == md and hid not in state["posted"]:
            return {"id": hid, "kind": "history", "sport": h["sport"], "date_bn": h["date_bn"],
                    "year_line": h.get("year_line"), "text": h["text"], "score_rank": 75}
    return None


# ---------------- main ----------------

def process_approvals(cfg, state, args):
    """Post reels you approved on Telegram since the last run."""
    from standpost import telegram
    if not telegram.enabled() or args.dry_run:
        return 0
    if cfg.get("approval_listener"):  # the always-on listener posts approvals; only tidy up old entries here
        for key, p in list(state.get("pending", {}).items()):
            if now_utc() - parse_time(p["sent"]) > dt.timedelta(hours=cfg.get("approval_expiry_hours", 8)):
                state["pending"].pop(key)
                state["posted"][p["id"]] = "expired"
        return 0
    decisions, state["tg_offset"] = telegram.read_decisions(state.get("tg_offset", 0))
    posted = 0
    for key, verdict, cb_id, chat_id, msg_id in decisions:
        p = state.setdefault("pending", {}).pop(key, None)
        if not p:
            telegram.answer(cb_id, "এটা আগেই সম্পন্ন বা মেয়াদোত্তীর্ণ।")
            continue
        if verdict != "ok":
            state["posted"][p["id"]] = "rejected"
            telegram.answer(cb_id, "❌ বাতিল করা হয়েছে, পোস্ট হবে না।", chat_id, msg_id)
            continue
        try:
            from standpost import facebook
            if p.get("media") == "photo":
                path = telegram.download(p["file_id"], os.path.join(OUT, key + ".jpg"))
                vid = facebook.publish_photo(path, p["caption"])
            else:
                path = telegram.download(p["file_id"], os.path.join(OUT, key + ".mp4"))
                vid = facebook.publish_reel(path, p["caption"], mode="publish")
            mark_posted(state, p["id"], True)
            telegram.answer(cb_id, f"✅ ফেসবুকে পোস্ট হয়েছে (video id {vid})", chat_id, msg_id)
            posted += 1
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            state["pending"][key] = p  # keep it, try again next time
            telegram.answer(cb_id, f"⚠️ পোস্ট করা যায়নি: {e}. পরে আবার চেষ্টা হবে।", chat_id, msg_id)
    # expire old pending items (news gets stale)
    for key, p in list(state.get("pending", {}).items()):
        if now_utc() - parse_time(p["sent"]) > dt.timedelta(hours=cfg.get("approval_expiry_hours", 8)):
            state["pending"].pop(key)
            state["posted"][p["id"]] = "expired"
    return posted


def run(args):
    cfg = load_json(os.path.join(ROOT, "config.json"), {})
    state = load_json(STATE, {"posted": {}, "log": []})
    os.makedirs(OUT, exist_ok=True)
    now = now_utc()
    dhaka = now.astimezone(DHAKA)

    try:
        n = process_approvals(cfg, state, args)
        if n:
            print(f"Posted {n} approved reel(s).")
    finally:
        if not args.dry_run:
            save_json(STATE, prune(state))

    if args.approvals_only:
        return 0
    missing = [k for k in ("GEMINI_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") if not os.environ.get(k)]
    if missing and not args.dry_run and not args.fixtures:
        print("Setup not finished - missing secrets: " + ", ".join(missing) + ". Nothing done.")
        return 0
    q0, q1 = cfg.get("quiet_hours_dhaka", [2, 7])
    if not args.force and q0 <= dhaka.hour < q1:
        print(f"Quiet hours in Dhaka ({dhaka:%H:%M}) - no new reels.")
        return 0
    today = dhaka.strftime("%Y-%m-%d")
    made_today = len([x for x in state["log"] if x["date"] == today])
    left_today = cfg.get("max_posts_per_day", 8) - made_today - len(state.get("pending", {}))
    if left_today <= 0 and not args.force:
        print("Daily limit reached (posted + waiting for approval).")
        return 0
    # keep the day spread out: a cap for the night hours, and a minimum gap between posts
    todays = [x for x in state["log"] if x["date"] == today]
    n0, n1 = cfg.get("night_hours_dhaka", [0, 9])
    if not args.force and n0 <= dhaka.hour < n1:
        night = [x for x in todays if n0 <= parse_time(x["time"]).astimezone(DHAKA).hour < n1]
        if len(night) >= cfg.get("max_night_posts", 3):
            print(f"Night limit reached ({len(night)} posts before {n1}:00) - saving the rest of today's posts for the day.")
            return 0
    gap = cfg.get("min_minutes_between_posts", 25)
    if todays and not args.force:
        last = max(parse_time(x["time"]) for x in todays)
        mins = (now - last).total_seconds() / 60
        if mins < gap:
            print(f"Last post {mins:.0f} min ago - waiting {gap} min between posts.")
            return 0

    items = load_json(args.fixtures, []) if args.fixtures else collect(cfg)
    h = history_item(cfg, state)
    if h:
        items.append(h)
    uniq = {}
    for i in items:
        uniq.setdefault(i["id"], i)
    items = list(uniq.values())
    done_ids = set(state["posted"]) | {p["id"] for p in state.get("pending", {}).values()}
    fresh = [i for i in items if i["id"] not in done_ids]
    fresh.sort(key=lambda i: i.get("score_rank", 0), reverse=True)
    print(f"Found {len(items)} items, {len(fresh)} new.")

    # force skips quiet hours and daily limits, but never posts more than one run's worth at once
    limit = args.limit or min(cfg.get("max_posts_per_run", 2), left_today if not args.force else 99)
    done = 0
    for it in fresh[:12]:
        if done >= limit:
            break
        try:
            done += make_one(it, cfg, state, args)
        except Exception:  # noqa: BLE001 - one bad item must not stop the run
            traceback.print_exc()
            state["posted"][it["id"]] = "error"
        if not args.dry_run:
            save_json(STATE, prune(state))
    print(f"Done: {done} post(s) made.")
    return 0


def make_one(it, cfg, state, args):
    from standpost import poster, telegram, verify, video, voice  # noqa: F401
    title = it.get("title") or (it.get("home", {}).get("name", "") + " v " + it.get("away", {}).get("name", ""))
    print(f"\n>> {it['kind']} {it['id']}  {title}")

    # ---- check 0: same story already posted in the last 18 hours? (match result + 3 news pieces on it) ----
    mine = verify._keywords(title)
    cutoff = (now_utc() - dt.timedelta(hours=18)).isoformat()
    for old in state.get("recent_topics", []):
        if old["time"] > cutoff and mine and len(mine & set(old["words"])) >= max(2, 0.5 * min(len(mine), len(old["words"]))):
            print(f"  same story already posted ({old['title'][:60]}) - skip")
            state["posted"][it["id"]] = "duplicate"
            return 0

    # ---- check 1: is the information itself confirmed? ----
    if args.fixtures and it["kind"] in ("result", "upcoming"):
        ok, report = True, ["(টেস্ট ডেটা: সূত্র যাচাই বাদ)"]
    elif it["kind"] == "result":
        ok, report = verify.check_result(it, state)
    elif it["kind"] == "news":
        if sources.is_rumour(it):
            ok, report = False, ["❌ গুজব বা অনুমানভিত্তিক খবর"]
        else:
            ok, report = verify.corroborate(it, ALL_NEWS, cfg)
    elif it["kind"] == "upcoming":
        ok, report = True, ["✅ ESPN-এর অফিসিয়াল সূচি থেকে নেওয়া ম্যাচ ও সময়"]
    else:
        ok, report = True, []
    for line in report:
        print("  " + line)
    if not ok:
        if "⏳" not in " ".join(report):  # waiting for 2nd confirmation is not a rejection
            state["posted"][it["id"]] = "rejected"
        return 0

    # ---- write the Bangla text, then check 2: does the text match the facts? ----
    res, text_report = None, []
    for attempt in range(2):
        res = writer.write(it)
        if not res:
            print("  Bangla text could not be written now (Gemini busy) - will try again next run")
            return 0
        card, caption, vo = res
        if args.fixtures and not os.environ.get("GEMINI_API_KEY"):
            ok2, text_report = True, ["(টেস্ট: AI যাচাই বাদ, GEMINI_API_KEY নেই)"]
        else:
            ok2, text_report = verify.check_text(it, card, caption)
        for line in text_report:
            print("  " + line)
        if ok2:
            break
    if not ok2:
        state["posted"][it["id"]] = "rejected"
        if telegram.enabled() and not args.dry_run:
            telegram.notify(f"🚫 বাদ দেওয়া হলো: {title}\n" + "\n".join(report + text_report))
        return 0
    report = report + text_report

    # ---- reel (could go viral) or static image (everything else) ----
    fmt = cfg.get("post_format", "auto")
    reason = reel_reason(it, cfg) if fmt == "auto" else None
    is_reel = fmt == "reel" or (fmt == "auto" and reason is not None)
    report = report + ["🎬 রিল: " + reason if reason else ("🎬 রিল" if is_reel else "🖼️ ছবির পোস্ট (সাধারণ খবর)")]
    base = os.path.join(OUT, re.sub(r"[^\w-]", "_", it["id"]))
    if is_reel and not args.no_voice and "AI দিয়ে তৈরি" not in caption:
        caption = caption.rstrip() + "\n\n🎙️ ভয়েসওভার AI দিয়ে তৈরি"
    if is_reel:
        vpath, vsec = voice.make_voice(vo, base + ".voice.mp3", state, cfg) if not args.no_voice else (None, 0)
        seconds = video.render(card, base + ".mp4", voice_path=vpath, voice_seconds=vsec)
        if vpath:
            print(f"  voice-over: {vsec:.1f}s")
        media = base + ".mp4"
        print(f"  video: {media} ({seconds:.1f}s)")
    else:
        text = " ".join([it.get("title", ""), it.get("summary", "")] + list(it.get("players") or []))
        stars = mentions(text, cfg.get("star_players", []))
        if stars:
            it["photo_of"] = cfg.get("player_wiki", {}).get(stars[0], stars[0])
        media = poster.render(card, it, base + ".jpg")
        print(f"  image: {media}")
    save_json(base + ".json", {"card": card, "caption": caption, "voiceover": vo, "report": report})
    print("  caption:\n" + "\n".join("    " + l for l in caption.splitlines()))
    if args.dry_run:
        return 1

    # ---- manual posting (no Facebook API yet, or its secrets are missing) ----
    fb_ready = bool(os.environ.get("FB_PAGE_ID") and os.environ.get("FB_PAGE_TOKEN"))
    if cfg.get("publish_via", "manual") != "manual" and not fb_ready:
        print("  FB_PAGE_ID / FB_PAGE_TOKEN not set - falling back to manual posting")
    if cfg.get("publish_via", "manual") == "manual" or not fb_ready:
        if not telegram.enabled():
            print("  Telegram is not set up - nowhere to send the reel")
            return 0
        telegram.send_manual(media, caption, report, title)
        mark_posted(state, it["id"], False)
        print("  sent to Telegram for manual posting")
        return 1

    # ---- approval or direct post ----
    if cfg.get("approval", "telegram") == "telegram":
        if not telegram.enabled():
            print("  approval is on but Telegram is not set up - NOT posting")
            return 0
        key = re.sub(r"[^\w-]", "", it["id"])[-50:]
        fid = telegram.send_for_approval(key, media, caption, report, title)
        if cfg.get("approval_listener"):
            mark_posted(state, it["id"], False)  # sent; the listener posts it when you tap ✅
            print("  sent to Telegram for approval")
            return 1
        state.setdefault("pending", {})[key] = {"id": it["id"], "file_id": fid, "caption": caption,
                                                 "media": "reel" if is_reel else "photo",
                                                 "sent": now_utc().isoformat()}
        print("  sent to Telegram for approval")
        return 1
    from standpost import facebook
    if is_reel:
        vid = facebook.publish_reel(media, caption, mode=cfg.get("post_mode", "publish"))
    else:
        vid = facebook.publish_photo(media, caption)
    print(f"  Facebook post id: {vid}")
    mark_posted(state, it["id"], True)
    state.setdefault("recent_topics", []).append({"time": now_utc().isoformat(), "title": title, "words": sorted(mine)})
    state["recent_topics"] = state["recent_topics"][-40:]
    report = list(report or [])
    try:  # from here on the post is live: nothing below may undo the count
        if cfg.get("instagram_crosspost", True):
            from standpost import instagram
            ig_line = instagram.crosspost(media, caption, is_reel)
            if ig_line:
                print("  " + ig_line)
                report.append(ig_line)
        if telegram.enabled():
            telegram.send_posted(vid, title, report, is_reel)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    return 1


def mark_posted(state, item_id, posted):
    now = now_utc()
    state["posted"][item_id] = now.isoformat()
    state["log"].append({"id": item_id, "time": now.isoformat(), "posted": posted,
                         "date": now.astimezone(DHAKA).strftime("%Y-%m-%d")})


def prune(state):
    cutoff = (now_utc() - dt.timedelta(days=10)).isoformat()
    state["posted"] = {k: v for k, v in state["posted"].items()
                       if k.startswith("history-") or not v[:1].isdigit() or v > cutoff}
    state["seen"] = dict(list(state.get("seen", {}).items())[-300:])
    state["log"] = state["log"][-200:]
    return state


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="make reels but do not post")
    ap.add_argument("--fixtures", help="load items from a JSON file instead of the internet")
    ap.add_argument("--force", action="store_true", help="ignore quiet hours and limits")
    ap.add_argument("--limit", type=int, help="max reels this run")
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("--approvals-only", action="store_true", help="only post reels approved on Telegram")
    ap.add_argument("--check", action="store_true", help="check the Facebook token and exit")
    ap.add_argument("--tg-debug", action="store_true", help="show Telegram webhook / queued updates and exit")
    ap.add_argument("--listen", action="store_true", help="always-on Telegram listener (GitHub job)")
    a = ap.parse_args()
    if a.listen:
        from standpost import listener
        c = load_json(os.path.join(ROOT, "config.json"), {})
        listener.run(expiry_hours=c.get("approval_expiry_hours", 8))
        sys.exit(0)
    if a.tg_debug:
        from standpost import telegram
        info = telegram._api("getWebhookInfo")
        print("webhook set:", bool(info.get("url")), "| host:", (info.get("url") or "").split("/")[2:3],
              "| pending updates:", info.get("pending_update_count"), "| last error:", info.get("last_error_message"))
        if not info.get("url"):
            ups = telegram._api("getUpdates", data={"offset": 0, "timeout": 0})
            print("queued updates:", len(ups), [list(u.keys())[1] for u in ups][:10])
        sys.exit(0)
    if a.check:
        from standpost import facebook, telegram
        try:
            msg = facebook.check_report()
        except Exception as e:  # noqa: BLE001
            msg = f"❌ Facebook সংযোগ কাজ করছে না: {e}"
        print(msg)
        if telegram.enabled():
            telegram.notify(msg)
        sys.exit(0 if msg.startswith("✅") else 1)
    sys.exit(run(a))
