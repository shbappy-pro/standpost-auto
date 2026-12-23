"""Removes characters the card fonts cannot draw (emoji, symbols, joiners) so no empty boxes appear."""
import os
import re

from fontTools.ttLib import TTFont

_FONTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
_OK = None
_EMOJI = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\u2B00-\u2BFF\uFE00-\uFE0F\u200D\u20E3]")


def _supported():
    global _OK
    if _OK is None:
        _OK = set()
        for f in ("HindSiliguri_700Bold.ttf", "NotoSansBengali_800ExtraBold.ttf", "Poppins_700Bold.ttf"):
            try:
                _OK |= set(TTFont(os.path.join(_FONTS, f)).getBestCmap())
            except Exception:  # noqa: BLE001
                pass
    return _OK


def clean(text):
    if not isinstance(text, str):
        return text
    text = _EMOJI.sub("", text)
    ok = _supported()
    keep = {0x200C, 0x09CD}  # ZWNJ and hasanta are needed for Bangla conjuncts
    text = "".join(ch for ch in text if ch in "\n\t " or ord(ch) in ok or ord(ch) in keep)
    text = re.sub(r"[ \t]+([!?।,.:;])", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def clean_card(card):
    """Cleans every text field of a card in place (lists of strings too)."""
    for k, v in list(card.items()):
        if isinstance(v, str) and k not in ("caption", "fb_caption", "url", "image", "photo_of"):
            card[k] = clean(v)
        elif isinstance(v, list):
            card[k] = [clean(x) if isinstance(x, str) else x for x in v]
    return card
