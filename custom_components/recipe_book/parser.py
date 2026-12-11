"""Caption in Rezeptstruktur (Titel, Zutaten, Zubereitung, Tags) zerlegen."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

ING_HEADER = re.compile(
    r"^\W*(zutaten|ingredients|du brauchst|das brauchst du|einkaufsliste)\b", re.I
)
INS_HEADER = re.compile(
    r"^\W*(zubereitung|anleitung|so geht'?s|so geht es|instructions|directions|"
    r"method|steps|schritte)\b",
    re.I,
)
HASHTAG = re.compile(r"#(\w+)", re.UNICODE)
ING_BULLET = re.compile(r"^[\s\-–—•*·▪▫✅👉🔸🔹]+")
INS_BULLET = re.compile(r"^\s*(?:\d+\s*[.):]|[\-–—•*·▪▫✅👉🔸🔹])\s*")


def parse_caption(caption: str, author: str = "") -> dict[str, Any]:
    tags: list[str] = []
    lines: list[str] = []
    for raw in caption.splitlines():
        line = raw.strip()
        if line and not HASHTAG.sub("", line).strip():
            tags.extend(HASHTAG.findall(line))
            continue
        lines.append(line)

    first = next((l for l in lines if l), "")
    if not first or ING_HEADER.match(first) or INS_HEADER.match(first):
        title = f"Rezept von @{author}" if author else "Neues Rezept"
    else:
        title = first[:120]

    section = "intro"
    intro: list[str] = []
    ingredients: list[str] = []
    instructions: list[str] = []
    title_skipped = title == first[:120]

    for line in lines:
        if not line:
            continue
        if len(line) <= 40 and ING_HEADER.match(line):
            section = "ing"
            continue
        if len(line) <= 40 and INS_HEADER.match(line):
            section = "ins"
            continue
        if section == "intro":
            if title_skipped and line == first:
                title_skipped = False
                continue
            intro.append(line)
        elif section == "ing":
            ingredients.append(ING_BULLET.sub("", line))
        else:
            instructions.append(INS_BULLET.sub("", line))

    return {
        "title": title,
        "description": "\n".join(intro),
        "ingredients": [i for i in ingredients if i],
        "instructions": [i for i in instructions if i],
        "tags": sorted({t.lower() for t in tags}),
    }


def build_recipe(
    caption: str,
    source_url: str = "",
    author: str = "",
    shortcode: str = "",
    extra_tags: list[str] | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    parsed = parse_caption(caption, author)
    if title:
        parsed["title"] = title
    parsed["tags"] = sorted(set(parsed["tags"]) | {t.lower() for t in (extra_tags or [])})
    return {
        "id": uuid.uuid4().hex,
        "shortcode": shortcode,
        "source_url": source_url,
        "author": author,
        "caption": caption,
        "created": datetime.now(timezone.utc).isoformat(),
        **parsed,
    }
