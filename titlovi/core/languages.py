"""Jezici: Whisper (ISO 639-1), Google kodovi i engleski nazivi (TranslateGemma, Qwen)."""
from __future__ import annotations

# code, naziv (srpski)
_LANGS = [
    ("sr", "Srpski"),
    ("hr", "Hrvatski"),
    ("bs", "Bosanski"),
    ("sl", "Slovenački"),
    ("mk", "Makedonski"),
    ("en", "Engleski"),
    ("de", "Nemački"),
    ("fr", "Francuski"),
    ("es", "Španski"),
    ("it", "Italijanski"),
    ("pt", "Portugalski"),
    ("nl", "Holandski"),
    ("ru", "Ruski"),
    ("uk", "Ukrajinski"),
    ("pl", "Poljski"),
    ("cs", "Češki"),
    ("sk", "Slovački"),
    ("bg", "Bugarski"),
    ("hu", "Mađarski"),
    ("ro", "Rumunski"),
    ("sq", "Albanski"),
    ("el", "Grčki"),
    ("tr", "Turski"),
    ("sv", "Švedski"),
    ("no", "Norveški"),
    ("da", "Danski"),
    ("fi", "Finski"),
    ("lt", "Litvanski"),
    ("lv", "Letonski"),
    ("et", "Estonski"),
    ("ar", "Arapski"),
    ("he", "Hebrejski"),
    ("hi", "Hindi"),
    ("zh", "Kineski"),
    ("ja", "Japanski"),
    ("ko", "Korejski"),
    ("id", "Indonežanski"),
    ("ms", "Malajski"),
    ("vi", "Vijetnamski"),
    ("fa", "Persijski"),
]

ENGLISH = {
    "sr": "Serbian", "hr": "Croatian", "bs": "Bosnian", "sl": "Slovenian", "mk": "Macedonian", "en": "English",
    "de": "German", "fr": "French", "es": "Spanish", "it": "Italian", "pt": "Portuguese", "nl": "Dutch",
    "ru": "Russian", "uk": "Ukrainian", "pl": "Polish", "cs": "Czech", "sk": "Slovak", "bg": "Bulgarian",
    "hu": "Hungarian", "ro": "Romanian", "sq": "Albanian", "el": "Greek", "tr": "Turkish", "sv": "Swedish",
    "no": "Norwegian", "da": "Danish", "fi": "Finnish", "lt": "Lithuanian", "lv": "Latvian", "et": "Estonian",
    "ar": "Arabic", "he": "Hebrew", "hi": "Hindi", "zh": "Chinese", "ja": "Japanese", "ko": "Korean",
    "id": "Indonesian", "ms": "Malay", "vi": "Vietnamese", "fa": "Persian",
}

LANGUAGES = [{"code": c, "name": n} for c, n in _LANGS]
NAMES = {c: n for c, n in _LANGS}
GOOGLE = {c: c for c, _ in _LANGS} | {"zh": "zh-CN", "he": "iw"}
NO_SPACES = {"zh", "ja"}  # jezici bez razmaka između reči


def name(code: str) -> str:
    return NAMES.get(code, code)
