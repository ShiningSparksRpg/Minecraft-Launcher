"""SparkyFriends local deterministic safety filter (not a trained AI model)."""
import re
import unicodedata
from .neural_moderation import risk_score

PHRASES=frozenset(("hello","play_together","ready","thanks","good_game","later"))
MODES=frozenset(("","survival","creative","rpg","pvp"))
LANGUAGES=frozenset(("","ru","en","de","fr","es"))
def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKC",text).casefold() if unicodedata.category(c)!="Cf")

def inspect_text(text):
    if not isinstance(text,str) or len(text)>500:
        return "invalid_text"
    text=normalize(text)
    if re.search(r"https?://|www\.|discord\.gg|t\.me|[\w.+-]+@[\w.-]+\.[a-z]{2,}",text):
        return "external_contact"
    if re.search(r"(?:\+?\d[\s().-]*){7,}",text):
        return "personal_contact"
    if re.search(r"\b(?:send (?:me )?(?:your )?(?:address|password|phone|nudes)|what is your address|пришли (?:свой )?(?:адрес|пароль|номер телефона|интимное фото))\b",text):
        return "unsafe_contact"
    return None

def neural_signal(text):
    """Advisory signal only. Never permits text rejected by strict policy."""
    try:
        score=risk_score(normalize(text))
    except Exception:
        return "unavailable"
    if score is None:
        return "uncertain"
    return "review" if score>=0.90 else "no_signal"

def inspect_profile(bio,mode,language,version):
    for value in (bio,mode,language,version):
        reason=inspect_text(value)
        if reason:
            return reason
    if mode not in MODES or language not in LANGUAGES or not re.fullmatch(r"(?:\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)?",version):
        return "invalid_profile"
    if bio:
        return "neural_review" if neural_signal(bio)=="review" else "free_text_disabled"
    return None

def inspect_message(phrase):
    reason=inspect_text(phrase)
    if reason:
        return reason
    if phrase in PHRASES:
        return None
    return "neural_review" if neural_signal(phrase)=="review" else "free_text_disabled"
