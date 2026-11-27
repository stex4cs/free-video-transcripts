"""Jezici: Whisper (ISO 639-1), Google kodovi i NLLB-200 kodovi."""
from __future__ import annotations

# code, naziv (srpski), NLLB kod
_LANGS = [
    ("sr", "Srpski", "srp_Cyrl"),
    ("hr", "Hrvatski", "hrv_Latn"),
    ("bs", "Bosanski", "bos_Latn"),
    ("sl", "Slovenački", "slv_Latn"),
    ("mk", "Makedonski", "mkd_Cyrl"),
    ("en", "Engleski", "eng_Latn"),
    ("de", "Nemački", "deu_Latn"),
    ("fr", "Francuski", "fra_Latn"),
    ("es", "Španski", "spa_Latn"),
    ("it", "Italijanski", "ita_Latn"),
    ("pt", "Portugalski", "por_Latn"),
    ("nl", "Holandski", "nld_Latn"),
    ("ru", "Ruski", "rus_Cyrl"),
    ("uk", "Ukrajinski", "ukr_Cyrl"),
    ("pl", "Poljski", "pol_Latn"),
    ("cs", "Češki", "ces_Latn"),
    ("sk", "Slovački", "slk_Latn"),
    ("bg", "Bugarski", "bul_Cyrl"),
    ("hu", "Mađarski", "hun_Latn"),
    ("ro", "Rumunski", "ron_Latn"),
    ("sq", "Albanski", "als_Latn"),
    ("el", "Grčki", "ell_Grek"),
    ("tr", "Turski", "tur_Latn"),
    ("sv", "Švedski", "swe_Latn"),
    ("no", "Norveški", "nob_Latn"),
    ("da", "Danski", "dan_Latn"),
    ("fi", "Finski", "fin_Latn"),
    ("lt", "Litvanski", "lit_Latn"),
    ("lv", "Letonski", "lvs_Latn"),
    ("et", "Estonski", "est_Latn"),
    ("ar", "Arapski", "arb_Arab"),
    ("he", "Hebrejski", "heb_Hebr"),
    ("hi", "Hindi", "hin_Deva"),
    ("zh", "Kineski", "zho_Hans"),
    ("ja", "Japanski", "jpn_Jpan"),
    ("ko", "Korejski", "kor_Hang"),
]

LANGUAGES = [{"code": c, "name": n} for c, n, _ in _LANGS]
NAMES = {c: n for c, n, _ in _LANGS}
NLLB = {c: x for c, _, x in _LANGS}
GOOGLE = {c: c for c, _, _ in _LANGS} | {"zh": "zh-CN", "he": "iw"}
NO_SPACES = {"zh", "ja"}  # jezici bez razmaka između reči


def name(code: str) -> str:
    return NAMES.get(code, code)
