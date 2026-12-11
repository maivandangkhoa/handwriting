"""Vivia's texts in its three languages; `tr("key", args...)` returns the current language's (English if missing).
The tables are generated from Vivia's Android resources (strings_en / _vi / _ko)."""
from .strings_en import STRINGS as EN
from .strings_ko import STRINGS as KO
from .strings_vi import STRINGS as VI

LANGUAGES = ["en", "vi", "ko"]      # the order of the flags in the menu
_TABLES = {"en": EN, "vi": VI, "ko": KO}
_current = "en"


def language() -> str:
    return _current


def set_language(tag: str) -> None:
    global _current
    _current = tag if tag in _TABLES else "en"


def tr(key: str, *args):
    """The string (or, for an array resource, the list) named `key`, with `{0}`, `{1}`… filled from `args`."""
    value = _TABLES[_current].get(key, EN[key])
    return value.format(*args) if args and isinstance(value, str) else value
