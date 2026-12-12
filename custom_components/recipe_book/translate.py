"""Automatische Übersetzung von Rezepten (AI Task, DeepL oder LibreTranslate)."""
from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping
from typing import Any

from aiohttp import ClientError, ClientTimeout
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession


class TranslationError(HomeAssistantError):
    """Übersetzung fehlgeschlagen."""


def base_lang(code: str | None) -> str:
    return (code or "").replace("_", "-").lower().split("-")[0]


def _majority(values: list[str]) -> str | None:
    values = [v for v in values if v]
    return Counter(values).most_common(1)[0][0] if values else None


def _pack(fields: Mapping[str, Any]) -> tuple[list[str], list[tuple[str, int | None]]]:
    texts: list[str] = []
    refs: list[tuple[str, int | None]] = []
    for key in ("title", "description"):
        if fields.get(key):
            texts.append(fields[key])
            refs.append((key, None))
    for key in ("ingredients", "instructions"):
        for i, text in enumerate(fields.get(key) or []):
            texts.append(text)
            refs.append((key, i))
    return texts, refs


def _unpack(fields: Mapping[str, Any], refs, out: list[str]) -> dict[str, Any]:
    res: dict[str, Any] = {
        "title": fields.get("title", ""),
        "description": fields.get("description", ""),
        "ingredients": list(fields.get("ingredients") or []),
        "instructions": list(fields.get("instructions") or []),
    }
    for (key, idx), text in zip(refs, out):
        if idx is None:
            res[key] = text
        else:
            res[key][idx] = text
    return res


async def translate_fields(
    hass, options: Mapping[str, Any], fields: Mapping[str, Any], target: str
) -> tuple[dict[str, Any] | None, str | None]:
    """Gibt (übersetzte Felder oder None, erkannte Quellsprache) zurück.

    None bedeutet: Das Rezept ist bereits in der Zielsprache.
    """
    translator = options.get("translator", "none")
    backends = {"ai_task": _ai_task, "deepl": _deepl, "libretranslate": _libretranslate}
    if translator not in backends:
        raise TranslationError("Kein Übersetzungsdienst eingerichtet.")
    texts, refs = _pack(fields)
    if not texts:
        return None, None
    out, detected = await backends[translator](hass, options, texts, target)
    if len(out) != len(texts):
        raise TranslationError("Die Übersetzung hat eine andere Anzahl an Zeilen geliefert.")
    if detected and base_lang(detected) == base_lang(target):
        return None, detected
    return _unpack(fields, refs, out), detected


async def _post(session, url: str, payload: dict, headers: dict | None = None) -> Any:
    try:
        async with session.post(
            url, json=payload, headers=headers, timeout=ClientTimeout(total=60)
        ) as resp:
            if resp.status in (401, 403):
                raise TranslationError("Zugriff verweigert, bitte den API-Schlüssel prüfen.")
            if resp.status == 456:
                raise TranslationError("Das Kontingent des Übersetzungsdienstes ist aufgebraucht.")
            if resp.status >= 400:
                raise TranslationError(f"Fehler {resp.status}: {(await resp.text())[:200]}")
            return await resp.json(content_type=None)
    except (ClientError, TimeoutError) as err:
        raise TranslationError(f"Verbindung fehlgeschlagen: {err}") from err


# --------------------------------------------------------------------- DeepL
def _deepl_target(code: str) -> str:
    c = code.replace("_", "-").lower()
    special = {
        "en": "EN-US", "en-us": "EN-US", "en-gb": "EN-GB",
        "pt": "PT-PT", "pt-pt": "PT-PT", "pt-br": "PT-BR",
        "zh": "ZH-HANS", "zh-hans": "ZH-HANS", "zh-cn": "ZH-HANS",
        "zh-hant": "ZH-HANT", "zh-tw": "ZH-HANT",
        "nb": "NB", "no": "NB",
    }
    return special.get(c, c.split("-")[0].upper())


async def _deepl(hass, options, texts, target):
    key = (options.get("deepl_api_key") or "").strip()
    if not key:
        raise TranslationError("DeepL: API-Schlüssel fehlt.")
    host = "api-free.deepl.com" if key.endswith(":fx") else "api.deepl.com"
    session = async_get_clientsession(hass)
    out: list[str] = []
    detected: list[str] = []
    for i in range(0, len(texts), 50):  # DeepL erlaubt max. 50 Texte pro Anfrage
        chunk = texts[i : i + 50]
        data = await _post(
            session,
            f"https://{host}/v2/translate",
            {"text": chunk, "target_lang": _deepl_target(target)},
            {"Authorization": f"DeepL-Auth-Key {key}"},
        )
        items = (data or {}).get("translations") or []
        if len(items) != len(chunk):
            raise TranslationError("DeepL: unerwartete Antwort.")
        out += [t.get("text", "") for t in items]
        detected += [t.get("detected_source_language", "") for t in items]
    return out, _majority(detected)


# ------------------------------------------------------------ LibreTranslate
async def _libretranslate(hass, options, texts, target):
    url = (options.get("libretranslate_url") or "").strip().rstrip("/")
    if not url:
        raise TranslationError("LibreTranslate: Server-URL fehlt.")
    c = target.replace("_", "-").lower()
    payload: dict[str, Any] = {
        "q": texts,
        "source": "auto",
        "target": "zh" if c.startswith("zh") else c.split("-")[0],
        "format": "text",
    }
    if options.get("libretranslate_api_key"):
        payload["api_key"] = options["libretranslate_api_key"]
    data = await _post(async_get_clientsession(hass), f"{url}/translate", payload)
    translated = (data or {}).get("translatedText")
    if not isinstance(translated, list):
        raise TranslationError("LibreTranslate: unerwartete Antwort.")
    det = (data or {}).get("detectedLanguage")
    if isinstance(det, dict):
        det = [det]
    langs = [d.get("language", "") for d in det if isinstance(d, dict)] if isinstance(det, list) else []
    return [str(t) for t in translated], _majority(langs)


# ------------------------------------------------------------------ AI Task
async def _ai_task(hass, options, texts, target):
    if not hass.services.has_service("ai_task", "generate_data"):
        raise TranslationError(
            "Die Integration 'AI Task' ist nicht vorhanden (benötigt Home Assistant 2025.8 oder neuer "
            "und einen KI-Anbieter wie Claude, OpenAI oder Gemini)."
        )
    instructions = (
        f"Translate every string of the following JSON array into the language with code '{target}'. "
        f"Return exactly {len(texts)} items in the same order. Keep all numbers and amounts unchanged, "
        "translate unit words and ingredient names, and keep ingredient lines starting with their amount. "
        "Add no comments or extra text. If a string is already in the target language, return it unchanged. "
        "In source_language return the ISO 639-1 code of the original language of the recipe.\n\n"
        f"{json.dumps(texts, ensure_ascii=False)}"
    )
    data: dict[str, Any] = {
        "task_name": "Recipe translation",
        "instructions": instructions,
        "structure": {
            "translations": {
                "description": "The translated strings, same order and count as the input",
                "required": True,
                "selector": {"text": {"multiple": True}},
            },
            "source_language": {
                "description": "ISO 639-1 code of the original language",
                "required": True,
                "selector": {"text": {}},
            },
        },
    }
    if options.get("ai_task_entity"):
        data["entity_id"] = options["ai_task_entity"]
    try:
        result = await hass.services.async_call(
            "ai_task", "generate_data", data, blocking=True, return_response=True
        )
    except HomeAssistantError as err:
        raise TranslationError(f"KI-Aufgabe fehlgeschlagen: {err}") from err
    payload = (result or {}).get("data")
    if not isinstance(payload, dict) or not isinstance(payload.get("translations"), list):
        raise TranslationError("Die KI hat keine verwertbare Übersetzung geliefert.")
    return [str(t) for t in payload["translations"]], payload.get("source_language")
