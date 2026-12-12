"""Zutatenmengen auf eine andere Portionszahl umrechnen."""
from __future__ import annotations

import re

_FR = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125}
_AMT = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d*\s?[½¼¾⅓⅔⅛]|\d+(?:[.,]\d+)?)"
_LEAD = re.compile(
    rf"^\s*(?P<a>{_AMT})(?:\s*(?P<sep>-|–|bis|to)\s*(?P<b>{_AMT}))?(?P<rest>.*)$", re.S
)


def _value(text: str) -> float | None:
    text = text.strip()
    try:
        m = re.fullmatch(r"(\d+)\s+(\d+)/(\d+)", text)
        if m:
            return int(m[1]) + int(m[2]) / int(m[3])
        m = re.fullmatch(r"(\d+)/(\d+)", text)
        if m:
            return int(m[1]) / int(m[2])
        m = re.fullmatch(r"(\d*)\s?([½¼¾⅓⅔⅛])", text)
        if m:
            return (int(m[1]) if m[1] else 0) + _FR[m[2]]
        return float(text.replace(",", "."))
    except (ZeroDivisionError, ValueError):
        return None


def _fmt(x: float) -> str:
    if x >= 100:
        s = str(round(x))
    elif x >= 10:
        s = f"{round(x, 1):g}"
    else:
        s = f"{round(x, 2):g}"
    if s == "0":
        s = "0.01"
    return s.replace(".", ",")


def scale_ingredient(line: str, factor: float) -> str:
    """Skaliert die führende Mengenangabe, alles ohne Menge bleibt unverändert."""
    if factor == 1:
        return line
    m = _LEAD.match(line)
    if not m:
        return line
    a = _value(m["a"])
    if a is None:
        return line
    out = _fmt(a * factor)
    if m["b"]:
        b = _value(m["b"])
        if b is None:
            return line
        sep = "-" if m["sep"] in ("-", "–") else f" {m['sep']} "
        out += f"{sep}{_fmt(b * factor)}"
    return out + m["rest"]


def scale_ingredients(ingredients: list[str], base: int, target: int) -> list[str]:
    factor = target / base if base else 1
    return [scale_ingredient(i, factor) for i in ingredients]
