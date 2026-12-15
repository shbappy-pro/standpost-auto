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
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime
            return parsedate_to_datetime(s)
        except Exception:  # noqa: BLE001
            return None


# ---------------- collecting candidates ----------------

def mentions(text, names):
    t = text.lower()
    return [n for n in names if re.search(r"\b" + re.escape(n.lower()) + r"\b", t)]


def collect(cfg):
    items, now = [], now_utc()
    big = set(cfg["big_teams"])
    weights = {"fifa.world": 60, "uefa.champions": 45, "uefa.euro": 55, "conmebol.america": 55,
               "eng.1": 30, "esp.1": 30, "ita.1": 20, "ger.1": 20, "fra.1": 15}

    for league, lname in cfg["football_leagues"].items():
        for day in (sources.today_ymd(-1), sources.today_ymd(0), sources.today_ymd(1)):
            try:
                evs = sources.football_events(league, day)
            except Exception as e:  # noqa: BLE001
                print(f"  skip {league} {day}: {e}")
                continue
            for ev in evs:
                it = sources.parse_football(ev, lname)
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
        for sec, sp in (("football", "football"), ("cricket", "cricket")):
            try:
                news += sources.bbc_rss(sec, sp)
            except Exception as e:  # noqa: BLE001
                print(f"  skip bbc {sec}: {e}")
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

def run(args):
    cfg = load_json(os.path.join(ROOT, "config.json"), {})
    state = load_json(STATE, {"posted": {}, "log": []})
    now = now_utc()
    dhaka = now.astimezone(DHAKA)

    q0, q1 = cfg.get("quiet_hours_dhaka", [2, 7])
    if not args.force and q0 <= dhaka.hour < q1:
        print(f"Quiet hours in Dhaka ({dhaka:%H:%M}) - nothing to do.")
        return 0

    today_posts = [x for x in state["log"] if x["date"] == dhaka.strftime("%Y-%m-%d") and x.get("posted")]
    left_today = cfg.get("max_posts_per_day", 8) - len(today_posts)
    if state["log"] and not args.force:
        last = parse_time(state["log"][-1]["time"])
        if last and now - last < dt.timedelta(minutes=cfg.get("min_minutes_between_posts", 45)):
            print("Posted recently - waiting.")
            return 0
    if left_today <= 0 and not args.force:
        print("Daily limit reached.")
        return 0

    if args.fixtures:
        items = load_json(args.fixtures, [])
    else:
        items = collect(cfg)
    h = history_item(cfg, state)
    if h:
        items.append(h)

    fresh = [i for i in items if i["id"] not in state["posted"]]
    fresh.sort(key=lambda i: i.get("score_rank", 0), reverse=True)
    print(f"Found {len(items)} items, {len(fresh)} new.")
    for i in fresh[:8]:
        print(f"  [{i.get('score_rank')}] {i['kind']:8} {i['id']}  {i.get('title') or (i.get('home', {}).get('name', '') + ' v ' + i.get('away', {}).get('name', ''))}")

    limit = args.limit or min(cfg.get("max_posts_per_run", 1), left_today if not args.force else 99)
    os.makedirs(OUT, exist_ok=True)
    done = 0
    for it in fresh:
        if done >= limit:
            break
        try:
            done += make_and_post(it, cfg, state, args)
        except Exception:  # noqa: BLE001 - one bad item must not stop the run
            traceback.print_exc()
            state["posted"][it["id"]] = "error"
        if not args.dry_run:
            save_json(STATE, prune(state))
    print(f"Done: {done} reel(s).")
    return 0


def make_and_post(it, cfg, state, args):
    from standpost import video, voice
    print(f"\n>> {it['kind']} {it['id']}")
    res = writer.write(it)
    if not res:
        print("  could not write text (news needs GEMINI_API_KEY) - skipped")
        return 0
    card, caption, vo = res
    base = os.path.join(OUT, re.sub(r"[^\w-]", "_", it["id"]))
    audio, asec = voice.make_audio(vo, base + ".m4a", ROOT) if not args.no_voice else (None, 0)
    seconds = video.render(card, base + ".mp4", audio_path=audio, audio_seconds=asec)
    save_json(base + ".json", {"card": card, "caption": caption, "voiceover": vo})
    print(f"  video: {base}.mp4 ({seconds:.1f}s)\n  caption:\n" + "\n".join("    " + l for l in caption.splitlines()))

    posted = False
    if not args.dry_run:
        from standpost import facebook
        vid = facebook.publish_reel(base + ".mp4", caption, mode=cfg.get("post_mode", "draft"))
        print(f"  Facebook video id: {vid} ({cfg.get('post_mode')})")
        posted = True
    now = now_utc()
    state["posted"][it["id"]] = now.isoformat()
    state["log"].append({"id": it["id"], "time": now.isoformat(), "posted": posted,
                         "date": now.astimezone(DHAKA).strftime("%Y-%m-%d")})
    return 1


def prune(state):
    cutoff = (now_utc() - dt.timedelta(days=10)).isoformat()
    state["posted"] = {k: v for k, v in state["posted"].items() if k.startswith("history-") or v == "error" or v > cutoff}
    state["log"] = state["log"][-200:]
    return state


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="make reels but do not post")
    ap.add_argument("--fixtures", help="load items from a JSON file instead of the internet")
    ap.add_argument("--force", action="store_true", help="ignore quiet hours and limits")
    ap.add_argument("--limit", type=int, help="max reels this run")
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("--check", action="store_true", help="check the Facebook token and exit")
    a = ap.parse_args()
    if a.check:
        from standpost import facebook
        print(facebook.check_token())
        sys.exit(0)
    sys.exit(run(a))
