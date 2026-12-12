"""Persistente Speicherung der Rezepte."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import DEFAULT_SERVINGS, STORAGE_KEY, STORAGE_VERSION


class RecipeStore:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.recipes: dict[str, dict[str, Any]] = {}
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        data = await self._store.async_load()
        self.recipes = (data or {}).get("recipes", {})
        for recipe in self.recipes.values():
            recipe.setdefault("servings", DEFAULT_SERVINGS)

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(lambda: {"recipes": self.recipes}, 1)
        for listener in list(self._listeners):
            listener()

    @callback
    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def sorted_recipes(self) -> list[dict[str, Any]]:
        return sorted(self.recipes.values(), key=lambda r: r["created"], reverse=True)

    def has_shortcode(self, shortcode: str) -> bool:
        return bool(shortcode) and any(
            r.get("shortcode") == shortcode for r in self.recipes.values()
        )

    @callback
    def add(self, recipe: dict[str, Any]) -> None:
        self.recipes[recipe["id"]] = recipe
        self._changed()

    @callback
    def delete(self, recipe_id: str) -> bool:
        if self.recipes.pop(recipe_id, None) is None:
            return False
        self._changed()
        return True

    @callback
    def update(self, recipe_id: str, changes: dict[str, Any]) -> bool:
        recipe = self.recipes.get(recipe_id)
        if recipe is None:
            return False
        recipe.update(changes)
        self._changed()
        return True
