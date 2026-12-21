"""Interface languages.

The English text is the key, so the interface works without a catalog and shows English for anything missing.
``tr`` translates text written in the interface. ``tr_message`` translates text that comes from the engine, which
knows nothing about languages, by matching it against templates such as ``"noise draw {i} of {n}"``.
"""

from __future__ import annotations

import re
from functools import lru_cache

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

from .locales import ja, zh

LANGUAGES = {"en": "English", "ja": "日本語", "zh": "简体中文"}
_CATALOGS = {"ja": ja, "zh": zh}
_QT_CATALOGS = {"ja": "qtbase_ja", "zh": "qtbase_zh_CN"}
# Japanese and Chinese share code points that are drawn differently, so the right font has to come first.
_FONTS = {"ja": ["Hiragino Sans", "Yu Gothic UI", "Meiryo", "Noto Sans CJK JP"],
          "zh": ["PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC"]}
_current = "en"
_translator: QTranslator | None = None


def system_language() -> str:
    """First language of the desktop that the interface supports, else English."""
    for name in QLocale.system().uiLanguages():
        code = name.replace("_", "-").split("-")[0].lower()
        if code in LANGUAGES:
            return code
    return "en"


def language() -> str:
    return _current


def set_language(code: str) -> None:
    """Language of everything built from now on. Widgets that already exist keep their text."""
    global _current
    _current = code if code in LANGUAGES else "en"


def install(app, code: str) -> None:
    """Set the language, with a matching font and Qt's own buttons and dialogs. Call before building windows."""
    global _translator
    set_language(code)
    if _current == "en":
        return
    font = app.font()
    font.setFamilies([font.family(), *_FONTS[_current]])
    app.setFont(font)
    _translator = QTranslator(app)
    if _translator.load(_QT_CATALOGS[_current], QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(_translator)


def tr(text: str, context: str = "", **values) -> str:
    """Translate interface text, then fill in ``{placeholders}``. ``context`` separates words with two meanings."""
    catalog = _CATALOGS.get(_current)
    if catalog is not None:
        text = catalog.TEXT.get(f"{context}|{text}") or catalog.TEXT.get(text, text)
    return text.format(**values) if values else text


@lru_cache(maxsize=None)
def _templates(code: str) -> tuple[tuple[re.Pattern, str], ...]:
    out = []
    for source, target in _CATALOGS[code].MESSAGES.items():
        parts = re.split(r"\{(\w+)\}", source)
        pattern = "".join(re.escape(p) if i % 2 == 0 else f"(?P<{p}>.+?)" for i, p in enumerate(parts))
        out.append((re.compile(pattern, re.DOTALL), target))
    return tuple(out)


def tr_message(text: str) -> str:
    """Translate a sentence from the engine, or return it unchanged. ``{msg}`` stands for a nested sentence."""
    if _current not in _CATALOGS:
        return text
    for pattern, target in _templates(_current):
        m = pattern.fullmatch(text)
        if m:
            return target.format(**{k: tr_message(v) if k == "msg" else v for k, v in m.groupdict().items()})
    return text
