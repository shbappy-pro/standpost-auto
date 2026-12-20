"""Render sample static posts with LIVE crests / flags / Wikimedia photos (used by the preview workflow)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from standpost import poster  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "previews"
os.makedirs(OUT, exist_ok=True)
C = "https://crests.football-data.org/"
samples = [
    ("club_result", {"lines": [["আর্সেনাল বনাম চেলসি", "w"], ["৩ - ১", "g"], ["লন্ডন ডার্বিতে আর্সেনালের দাপট", "w"]],
                     "points": ["টানা ছয় ম্যাচে অপরাজিত আর্সেনাল", "শীর্ষ থেকে ব্যবধান কমল ২ পয়েন্টে"],
                     "question": "ডার্বি নিয়ে আপনার মত কী?", "home_bn": "আর্সেনাল", "away_bn": "চেলসি"},
     {"kind": "result", "sport": "football", "league": "প্রিমিয়ার লিগ", "venue": "Emirates Stadium",
      "source": "football-data.org",
      "home": {"name": "Arsenal", "abbr": "ARS", "score": "3", "winner": True, "crest": C + "57.png"},
      "away": {"name": "Chelsea", "abbr": "CHE", "score": "1", "crest": C + "61.png"},
      "goals": [{"player": "Bukayo Saka", "minute": "12'", "team": "Arsenal", "type": "Goal"},
                {"player": "Cole Palmer", "minute": "64'", "team": "Chelsea", "type": "Penalty - Scored"}]}),
    ("laliga_upcoming", {"lines": [["রিয়াল মাদ্রিদ বনাম বার্সেলোনা", "w"], ["রাত ২:০০", "g"]],
                         "points": ["মৌসুমের প্রথম এল ক্লাসিকো", "শীর্ষস্থান নির্ধারণী লড়াই"],
                         "question": "কে জিতবে এল ক্লাসিকো?", "home_bn": "রিয়াল মাদ্রিদ", "away_bn": "বার্সেলোনা"},
     {"kind": "upcoming", "sport": "football", "league": "লা লিগা", "venue": "Santiago Bernabéu Stadium",
      "date_utc": "2026-12-21T20:00:00Z", "source": "football-data.org",
      "home": {"name": "Real Madrid", "abbr": "RMA", "crest": C + "86.png"},
      "away": {"name": "Barcelona", "abbr": "FCB", "crest": C + "81.svg"}}),
    ("national", {"lines": [["আর্জেন্টিনা বনাম ব্রাজিল", "w"], ["রাত ৮:০০", "g"]],
                  "points": ["শেষ ৫ দেখায় আর্জেন্টিনার ৩ জয়"], "question": "আপনার সাপোর্ট কোন দলে?",
                  "home_bn": "আর্জেন্টিনা", "away_bn": "ব্রাজিল"},
     {"kind": "upcoming", "sport": "football", "league": "প্রীতি ম্যাচ", "date_utc": "2026-12-21T14:00:00Z",
      "home": {"name": "Argentina"}, "away": {"name": "Brazil"}, "source": "ESPN"}),
    ("cricket", {"tag": "ODI • ফলাফল", "lines": [["বাংলাদেশ বনাম শ্রীলঙ্কা", "w"], ["৪২ রানে জিতল বাংলাদেশ", "g"]],
                 "points": ["ম্যাচসেরা: মেহেদী হাসান মিরাজ"], "question": "টাইগারদের জন্য শুভেচ্ছা লিখুন!",
                 "home_bn": "বাংলাদেশ", "away_bn": "শ্রীলঙ্কা"},
     {"kind": "result", "sport": "cricket", "league": "বাংলাদেশ সফর",
      "home": {"name": "Bangladesh", "score": "287/6 (50 ov)", "winner": True},
      "away": {"name": "Sri Lanka", "score": "245 (47.2 ov)"}}),
    ("news_player", {"tag": "খবর", "lines": [["রিয়াল মাদ্রিদে", "w"], ["এমবাপের জোড়া গোল", "g"]],
                     "points": ["লা লিগায় এ মৌসুমে ১৮ গোল করলেন এমবাপে", "টানা পাঁচ ম্যাচে জয় পেল রিয়াল"],
                     "question": "এমবাপে কি এবার ব্যালন ডি'অর জিতবেন?"},
     {"kind": "news", "sport": "football", "source": "BBC Sport, Sky Sports", "photo_of": "Kylian Mbappé"}),
    ("news_player2", {"tag": "খবর", "lines": [["রেকর্ড গড়লেন", "w"], ["সাকিব আল হাসান", "g"]],
                      "points": ["ওয়ানডেতে ৩০০ উইকেটের মাইলফলক"], "question": "সাকিবকে নিয়ে কিছু বলুন"},
     {"kind": "news", "sport": "cricket", "source": "ESPNcricinfo", "photo_of": "Shakib Al Hasan"}),
]
for name, card, item in samples:
    try:
        poster.render(card, item, os.path.join(OUT, name + ".jpg"))
        print("ok", name)
    except Exception as e:  # noqa: BLE001
        print("FAIL", name, e)
