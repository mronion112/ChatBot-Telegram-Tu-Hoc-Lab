import json
from functools import lru_cache
from pathlib import Path

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"
SUPPORTED_LANGS = ["vi", "en", "ru"]
FALLBACK_LANG = "vi"


def safe_lang(code: str | None) -> str:
    code = (code or "").lower().strip()
    if code.startswith("en"):
        return "en"
    if code.startswith("ru"):
        return "ru"
    return "vi"


@lru_cache(maxsize=8)
def _load(lang: str) -> dict:
    path = LOCALES_DIR / f"{lang}.json"
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        if lang != FALLBACK_LANG:
            return _load(FALLBACK_LANG)
        return {}


def t(locale: str | None, message_key: str, **kwargs) -> str:
    lang = locale if locale in SUPPORTED_LANGS else FALLBACK_LANG
    value = _load(lang).get(message_key)
    if value is None and lang != FALLBACK_LANG:
        value = _load(FALLBACK_LANG).get(message_key)
    if value is None:
        return message_key
    if kwargs:
        try:
            return str(value).format(**kwargs)
        except Exception:
            return str(value)
    return str(value)


def lang_label(lang: str) -> str:
    labels = {"vi": "🇻🇳 Tiếng Việt", "en": "🇬🇧 English", "ru": "🇷🇺 Русский"}
    return labels.get(lang, labels["vi"])
