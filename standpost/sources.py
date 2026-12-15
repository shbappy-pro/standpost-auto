"""Free data sources: ESPN public JSON (scores, fixtures, news) and BBC Sport RSS.

Every function returns a list of plain dict "items":
  {id, kind: result|upcoming|news, sport: football|cricket, ...facts}
Facts only - no wording. writer.py turns facts into Bangla.
"""
import datetime as dt
import html
import re
import xml.etree.ElementTree as ET

import requests

UA = {"User-Agent": "Mozilla/5.0 (StandPostBot; +https://facebook.com/thestandpost)"}
ESPN = "https://site.api.espn.com/apis/site/v2/sports"


def _get(url, **kw):
    r = requests.get(url, headers=UA, timeout=20, **kw)
    r.raise_for_status()
    return r


# ---------------- football ----------------

def football_events(league, date=None):
    params = {"dates": date} if date else {}
    return _get(f"{ESPN}/soccer/{league}/scoreboard", params=params).json().get("events", [])


def parse_football(ev, league_name, league_code=None):
    c = ev["competitions"][0]
    teams = {x["homeAway"]: x for x in c["competitors"]}
    h, a = teams.get("home"), teams.get("away")
    if not h or not a:
        return None
    id2name = {x["team"]["id"]: x["team"]["displayName"] for x in c["competitors"]}
    goals, reds = [], []
    for d in c.get("details") or []:
        who = ", ".join(p["displayName"] for p in d.get("athletesInvolved") or [])
        typ = (d.get("type") or {}).get("text", "")
        minute = (d.get("clock") or {}).get("displayValue", "")
        if d.get("scoringPlay"):
            goals.append({"player": who, "minute": minute, "team": id2name.get((d.get("team") or {}).get("id"), ""),
                          "type": typ})
        elif "Red" in typ:
            reds.append({"player": who, "minute": minute})
    stats = {}
    for side, x in (("home", h), ("away", a)):
        stats[side] = {s["name"]: s.get("displayValue") for s in x.get("statistics") or []}
    st = ev["status"]["type"]
    hl = (c.get("headlines") or [{}])[0]

    def team(x):
        t = x["team"]
        return {"name": t["displayName"], "abbr": t.get("abbreviation"),
                "colors": ["#" + t["color"]] if t.get("color") else [],
                "alt": "#" + t["alternateColor"] if t.get("alternateColor") else None,
                "score": x.get("score"), "winner": x.get("winner")}

    return {
        "id": f"fb-{ev['id']}-{st.get('state')}",
        "sport": "football", "league": league_name, "league_code": league_code,
        "kind": "result" if st.get("completed") else ("upcoming" if st.get("state") == "pre" else "live"),
        "date_utc": ev.get("date"), "status": st.get("detail"),
        "home": team(h), "away": team(a), "goals": goals, "red_cards": reds, "stats": stats,
        "recap": hl.get("description"), "recap_title": hl.get("shortLinkText"),
        "venue": (c.get("venue") or {}).get("fullName"),
    }


# ---------------- cricket ----------------

def cricket_scorepanel(date=None):
    params = {"dates": date} if date else {}
    return _get(f"{ESPN}/cricket/scorepanel", params=params).json().get("scores", [])


def parse_cricket(ev, league_name):
    c = ev["competitions"][0]
    comp = c["competitors"]
    if len(comp) != 2:
        return None
    st = (ev.get("status") or {}).get("type") or {}
    status = c.get("status") or ev.get("status") or {}
    potm = None
    for fa in status.get("featuredAthletes") or []:
        if fa.get("abbreviation") == "POTM":
            potm = (fa.get("athlete") or {}).get("displayName")

    def team(x):
        t = x["team"]
        return {"name": t["displayName"], "abbr": t.get("abbreviation"),
                "colors": ["#" + t["color"]] if t.get("color") else [],
                "score": x.get("score"), "winner": str(x.get("winner")).lower() == "true"}

    return {
        "id": f"cr-{ev['id']}-{st.get('state')}",
        "sport": "cricket", "league": league_name, "format": (c.get("class") or {}).get("eventType"),
        "kind": "result" if st.get("state") == "post" else ("upcoming" if st.get("state") == "pre" else "live"),
        "date_utc": ev.get("date"), "status": st.get("detail"),
        "summary": ev.get("status", {}).get("summary") or status.get("summary"),
        "home": team(comp[0]), "away": team(comp[1]), "potm": potm,
        "stage": c.get("description"),
    }


# ---------------- news ----------------

RUMOUR = re.compile(r"\b(rumou?rs?|transfer talk|gossip|reportedly|could|might|eyeing|linked|speculation)\b", re.I)


def espn_news(league):
    arts = _get(f"{ESPN}/soccer/{league}/news", params={"limit": 15}).json().get("articles", [])
    out = []
    for a in arts:
        out.append({
            "id": "news-espn-" + str(a.get("id") or a.get("headline")),
            "sport": "football", "kind": "news", "source": "ESPN",
            "title": a.get("headline", ""), "summary": a.get("description", ""),
            "published": a.get("published"),
            "players": [c.get("description") for c in a.get("categories") or [] if c.get("type") == "athlete"],
            "teams": [c.get("description") for c in a.get("categories") or [] if c.get("type") == "team"],
        })
    return out


TRUSTED_RSS = {
    # name: (url, sport)
    "BBC Sport (football)": ("https://feeds.bbci.co.uk/sport/football/rss.xml", "football"),
    "BBC Sport (cricket)": ("https://feeds.bbci.co.uk/sport/cricket/rss.xml", "cricket"),
    "Sky Sports": ("https://www.skysports.com/rss/12040", "football"),
    "The Guardian (football)": ("https://www.theguardian.com/football/rss", "football"),
    "The Guardian (cricket)": ("https://www.theguardian.com/sport/cricket/rss", "cricket"),
    "ESPNcricinfo": ("https://www.espncricinfo.com/rss/content/story/feeds/0.xml", "cricket"),
}


def rss(name):
    url, sport = TRUSTED_RSS[name]
    root = ET.fromstring(_get(url).content)
    outlet = name.split(" (")[0]
    out = []
    for it in root.iter("item"):
        title = html.unescape((it.findtext("title") or "").strip())
        link = (it.findtext("link") or "").strip()
        summary = re.sub(r"<[^>]+>", " ", html.unescape(it.findtext("description") or "")).strip()
        out.append({
            "id": "news-" + re.sub(r"\W+", "", outlet.lower()) + "-" + link.split("?")[0].rstrip("/").split("/")[-1][-60:],
            "sport": sport, "kind": "news", "source": outlet, "link": link,
            "title": title, "summary": summary[:400],
            "published": it.findtext("pubDate"), "players": [], "teams": [],
        })
    return out


def is_rumour(item):
    return bool(RUMOUR.search(item.get("title", "") + " " + item.get("summary", "")))


def today_ymd(offset_days=0):
    return (dt.datetime.utcnow() + dt.timedelta(days=offset_days)).strftime("%Y%m%d")
