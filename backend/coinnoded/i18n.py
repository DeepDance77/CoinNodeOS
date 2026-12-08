"""Sprache der Meldungen: Deutsch oder Englisch, je nach Umschalter in der Oberfläche (Kopfzeile X-Lang)."""
from __future__ import annotations

import contextvars

LANG: contextvars.ContextVar[str] = contextvars.ContextVar("lang", default="de")


def L(de: str, en: str) -> str:  # noqa: N802 - kurz, weil es überall steht
    return en if LANG.get() == "en" else de


def pick(header: str | None) -> str:
    h = (header or "").lower()
    return "en" if h.startswith("en") else "de"
