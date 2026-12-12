"""Zutaten auf eine To-do-Liste übertragen (zusammenfassen, nichts doppelt anlegen)."""
from __future__ import annotations

from typing import Any

from homeassistant.exceptions import HomeAssistantError

from .merge import merge_ingredients


async def _existing_items(hass, entity_id: str) -> list[str]:
    try:
        result = await hass.services.async_call(
            "todo", "get_items", {"entity_id": entity_id, "status": ["needs_action"]},
            blocking=True, return_response=True,
        )
    except HomeAssistantError:
        return []
    items = ((result or {}).get(entity_id) or {}).get("items") or []
    return [i["summary"] for i in items if i.get("summary")]


async def send_to_todo(hass, entity_id: str, items: list[str]) -> dict[str, Any]:
    """Fasst die Zutaten zusammen und gleicht sie mit der offenen Liste ab.

    Gleiche Zutat schon auf der Liste: Menge wird dort addiert (umbenannt).
    Identischer Eintrag: wird übersprungen. Sonst: neu angelegt.
    """
    items = merge_ingredients(items)
    existing = await _existing_items(hass, entity_id)
    added = merged = skipped = 0

    async def add(item: str) -> None:
        await hass.services.async_call(
            "todo", "add_item", {"entity_id": entity_id, "item": item}, blocking=True
        )
        existing.append(item)

    for item in items:
        match = None
        for idx, old in enumerate(existing):
            combined = merge_ingredients([old, item])
            if len(combined) == 1:
                match = (idx, old, combined[0])
                break
        if match is None:
            await add(item)
            added += 1
            continue
        idx, old, combined = match
        if combined == old:
            skipped += 1
            continue
        try:
            await hass.services.async_call(
                "todo", "update_item", {"entity_id": entity_id, "item": old, "rename": combined}, blocking=True
            )
            existing[idx] = combined
            merged += 1
        except HomeAssistantError:  # Liste kann nicht umbenennen: neu anlegen
            await add(item)
            added += 1
    return {"added": added, "merged": merged, "skipped": skipped, "items": items}
