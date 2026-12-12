"""Gleiche Zutaten zusammenfassen (z. B. 200 g Mehl + 300 g Mehl = 500 g Mehl)."""
from __future__ import annotations

import re

from .scaling import _LEAD, _fmt, _value

# kanonisch: (Singular, Plural, Schreibweisen)
_UNIT_DEFS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "g": ("g", "g", ("g", "gr", "gramm")),
    "kg": ("kg", "kg", ("kg",)),
    "ml": ("ml", "ml", ("ml",)),
    "l": ("l", "l", ("l", "liter")),
    "dl": ("dl", "dl", ("dl",)),
    "cl": ("cl", "cl", ("cl",)),
    "el": ("EL", "EL", ("el", "esslöffel", "essl")),
    "tl": ("TL", "TL", ("tl", "teelöffel")),
    "tbsp": ("tbsp", "tbsp", ("tbsp",)),
    "tsp": ("tsp", "tsp", ("tsp",)),
    "prise": ("Prise", "Prisen", ("prise", "prisen")),
    "bund": ("Bund", "Bund", ("bund", "bunde")),
    "dose": ("Dose", "Dosen", ("dose", "dosen")),
    "packung": ("Packung", "Packungen", ("packung", "packungen", "pck", "pkg")),
    "päckchen": ("Päckchen", "Päckchen", ("päckchen",)),
    "stück": ("Stück", "Stück", ("stück", "stücke", "stk")),
    "scheibe": ("Scheibe", "Scheiben", ("scheibe", "scheiben")),
    "zehe": ("Zehe", "Zehen", ("zehe", "zehen")),
    "tasse": ("Tasse", "Tassen", ("tasse", "tassen")),
    "becher": ("Becher", "Becher", ("becher",)),
    "glas": ("Glas", "Gläser", ("glas", "gläser")),
    "cup": ("cup", "cups", ("cup", "cups")),
    "oz": ("oz", "oz", ("oz",)),
    "lb": ("lb", "lbs", ("lb", "lbs")),
}
_ALIAS = {a: canon for canon, (_, _, aliases) in _UNIT_DEFS.items() for a in aliases}
# Einheiten, die ineinander umgerechnet werden: (Familie, Faktor zur Basiseinheit)
_FAMILY = {"g": ("mass", 1), "kg": ("mass", 1000), "ml": ("vol", 1), "l": ("vol", 1000), "dl": ("vol", 100), "cl": ("vol", 10)}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower()).strip(" ,.;:")


def parse_ingredient(line: str) -> tuple[float, str, str] | None:
    """(Menge, kanonische Einheit oder "", Name) oder None, wenn nicht summierbar."""
    m = _LEAD.match(line)
    if not m or m["b"]:  # keine Menge oder ein Bereich wie 2-3
        return None
    amount = _value(m["a"])
    if amount is None:
        return None
    rest = m["rest"].strip()
    first, _, tail = rest.partition(" ")
    canon = _ALIAS.get(first.lower().rstrip("."), "")
    name = (tail if canon else rest).strip()
    return (amount, canon, name) if name else None


def merge_ingredients(lines: list[str]) -> list[str]:
    """Fasst gleiche Zutaten mit gleicher Einheit zusammen, Reihenfolge bleibt erhalten."""
    groups: dict[tuple, dict] = {}
    order: list[tuple] = []
    for line in (l.strip() for l in lines):
        if not line:
            continue
        parsed = parse_ingredient(line)
        if parsed is None:
            key: tuple = ("raw", _norm(line))
            if key not in groups:
                groups[key] = {"raw": line}
                order.append(key)
            continue
        amount, canon, name = parsed
        family = _FAMILY.get(canon)
        key = (family[0], _norm(name)) if family else (canon, _norm(name))
        base = amount * (family[1] if family else 1)
        group = groups.get(key)
        if group is None:
            groups[key] = {"lines": [line], "total": base, "canon": canon, "name": name, "family": family[0] if family else None}
            order.append(key)
        else:
            group["lines"].append(line)
            group["total"] += base

    out: list[str] = []
    for key in order:
        g = groups[key]
        if "raw" in g:
            out.append(g["raw"])
        elif len(g["lines"]) == 1:
            out.append(g["lines"][0])
        else:
            total = g["total"]
            if g["family"] == "mass":
                unit, value = ("kg", total / 1000) if total >= 1000 else ("g", total)
            elif g["family"] == "vol":
                unit, value = ("l", total / 1000) if total >= 1000 else ("ml", total)
            else:
                value = total
                sing, plural, _ = _UNIT_DEFS[g["canon"]] if g["canon"] else ("", "", ())
                unit = sing if abs(value - 1) < 1e-9 else plural
            out.append(" ".join(p for p in (_fmt(value), unit, g["name"]) if p))
    return out
