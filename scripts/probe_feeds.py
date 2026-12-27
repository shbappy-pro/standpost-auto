"""Which RSS feeds answer our normal bot User-Agent from GitHub Actions? (no spoofing)"""
import sys
sys.path.insert(0, ".")
import requests
from standpost.sources import UA
URLS = [
 "https://www.independent.co.uk/sport/football/rss", "https://www.independent.co.uk/sport/cricket/rss",
 "https://www.telegraph.co.uk/football/rss.xml", "https://www.telegraph.co.uk/cricket/rss.xml",
 "https://www.espn.com/espn/rss/soccer/news", "https://www.cricbuzz.com/cricket-news/rss",
 "https://www.thedailystar.net/sports/rss.xml", "https://www.goal.com/feeds/en/news",
 "https://feeds.bbci.co.uk/sport/football/rss.xml", "https://www.skysports.com/rss/12341",
 "https://www.espncricinfo.com/rss/content/story/feeds/0.xml", "https://www.90min.com/posts.rss",
 "https://www.football.london/?service=rss", "https://www.mirror.co.uk/sport/football/?service=rss",
 "https://www.theguardian.com/football/rss",
]
for u in URLS:
    try:
        r = requests.get(u, headers=UA, timeout=20)
        print(r.status_code, len(r.content), r.headers.get("content-type", "")[:30], u)
    except Exception as e:
        print("ERR", type(e).__name__, u)
