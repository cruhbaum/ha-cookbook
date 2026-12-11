"""Caption eines öffentlichen Instagram-Reels/Posts auslesen.

Es wird kein Login und keine Instagram-API verwendet. Zuerst wird die
Embed-Seite abgefragt, danach die og:description als Fallback.
Instagram kann das jederzeit blockieren oder ändern.
"""
from __future__ import annotations

import html
import re
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout
from homeassistant.exceptions import HomeAssistantError

SHORTCODE_RE = re.compile(
    r"instagram\.com/(?:[\w.]+/)?(?:reels?|p|tv)/([A-Za-z0-9_-]+)", re.I
)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
}


class InstagramError(HomeAssistantError):
    """Caption konnte nicht gelesen werden."""


def extract_shortcode(url: str) -> str:
    match = SHORTCODE_RE.search(url)
    if not match:
        raise InstagramError(
            "Das ist kein gültiger Instagram-Link (Reel, Post oder TV)."
        )
    return match.group(1)


def _clean_html(fragment: str) -> str:
    fragment = re.sub(r"<br\s*/?>", "\n", fragment, flags=re.I)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    return html.unescape(fragment).strip()


def parse_embed(page: str) -> tuple[str, str] | None:
    """(Autor, Caption) aus der Embed-Seite."""
    match = re.search(
        r'<div class="Caption"[^>]*>(.*?)<div class="CaptionComments"', page, re.S
    )
    if not match:
        return None
    block = match.group(1)
    author = ""
    au = re.search(r'class="CaptionUsername"[^>]*>(.*?)</a>', block, re.S)
    if au:
        author = _clean_html(au.group(1))
        block = re.sub(
            r'<a[^>]*class="CaptionUsername".*?</a>', "", block, flags=re.S
        )
    caption = _clean_html(block)
    return (author, caption) if caption else None


def parse_og(page: str) -> tuple[str, str] | None:
    """(Autor, Caption) aus og:description."""
    match = re.search(
        r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"', page, re.S
    ) or re.search(
        r'<meta[^>]+content="([^"]*)"[^>]+property="og:description"', page, re.S
    )
    if not match:
        return None
    desc = html.unescape(match.group(1))
    cap = re.search(r':\s*[“"](.*)[”"]\.?\s*$', desc, re.S)
    if not cap:
        return None
    author = ""
    au = re.search(r"-\s*(\S+)\s+(?:on|am)\s", desc)
    if au:
        author = au.group(1)
    return author, cap.group(1).strip()


async def _get(session: ClientSession, url: str) -> str | None:
    try:
        async with session.get(
            url, headers=HEADERS, timeout=ClientTimeout(total=15)
        ) as resp:
            if resp.status != 200:
                return None
            return await resp.text()
    except (ClientError, TimeoutError):
        return None


async def fetch_caption(session: ClientSession, url: str) -> dict[str, Any]:
    """Gibt {"shortcode", "author", "caption"} zurück oder wirft InstagramError."""
    code = extract_shortcode(url)

    page = await _get(session, f"https://www.instagram.com/reel/{code}/embed/captioned/")
    result = parse_embed(page) if page else None

    if result is None:
        page = await _get(session, f"https://www.instagram.com/reel/{code}/")
        result = parse_og(page) if page else None

    if result is None:
        raise InstagramError(
            "Die Caption konnte nicht gelesen werden. Das Reel ist evtl. privat, "
            "oder Instagram blockiert den Abruf. Nutze stattdessen den Service "
            "'recipe_book.add_recipe' und füge den Text manuell ein."
        )
    author, caption = result
    return {"shortcode": code, "author": author, "caption": caption}
