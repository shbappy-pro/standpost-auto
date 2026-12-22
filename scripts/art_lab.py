"""Scratch: tries free image generators for Dopamin Disk art and saves results."""
import base64, os, sys, time, urllib.parse
import requests

OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
PROMPTS = {
 "cover": "Wide cinematic photograph of a 1990s Bangladeshi middle-class drawing room at golden afternoon, "
          "an old wooden-cabinet CRT television with a crocheted cover on top, a cassette tape player with "
          "loose audio cassettes, a transistor radio, a steel tiffin carrier, window with iron grill and warm "
          "sunlight beams, dust in the air, faded floral wallpaper, nostalgic, shot on Kodak Gold 200 film, "
          "soft grain, warm muted colors, shallow depth of field, no people, no text, no logos",
 "shop":  "Photograph of a 1990s Bangladeshi neighborhood mudi dokan (small grocery shop) at dusk, hanging "
          "strips of snack packets, glass candy jars, a kerosene lamp glow, old tin signboard without readable "
          "text, nostalgic film photo, Kodak Portra grain, warm tones, no people, no text",
 "cassette": "Close-up still life photograph of old audio cassettes, a pencil rewinding a tape, a worn wooden "
          "table, warm window light, 1990s nostalgia, film grain, no text, no people",
}

def gemini(name, prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key: return "no key"
    for model in ["gemini-2.5-flash-image", "gemini-2.0-flash-preview-image-generation"]:
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                          json={"contents":[{"parts":[{"text":prompt}]}],
                                "generationConfig":{"responseModalities":["TEXT","IMAGE"]}}, timeout=180)
        if r.ok:
            for p in r.json()["candidates"][0]["content"]["parts"]:
                if "inlineData" in p:
                    open(f"{OUT}/gemini-{name}.png","wb").write(base64.b64decode(p["inlineData"]["data"]))
                    return f"ok {model}"
        print(model, r.status_code, r.text[:300])
    return "failed"

def pollinations(name, prompt, w=1640, h=720):
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) + f"?width={w}&height={h}&nologo=true&model=flux&seed=7"
    for i in range(3):
        try:
            r = requests.get(url, timeout=240)
            if r.ok and r.headers.get("content-type","").startswith("image"):
                open(f"{OUT}/poll-{name}.jpg","wb").write(r.content); return "ok"
            print("poll", r.status_code, r.text[:200])
        except Exception as e: print("poll err", e)
        time.sleep(10)
    return "failed"

for n, p in PROMPTS.items():
    print(n, "gemini:", gemini(n, p))
    print(n, "pollinations:", pollinations(n, p))
