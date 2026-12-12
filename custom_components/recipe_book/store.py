"""Persistente Speicherung der Rezepte und des Wochenplans."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import DEFAULT_SERVINGS, MEAL_PLAN_SLOTS, STORAGE_KEY, STORAGE_VERSION


class RecipeStore:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.recipes: dict[str, dict[str, Any]] = {}
        # Jeder Platz: {"recipe_id": str, "servings": int} oder None
        self.plan: list[dict[str, Any] | None] = [None] * MEAL_PLAN_SLOTS
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.recipes = data.get("recipes", {})
        for recipe in self.recipes.values():
            recipe.setdefault("servings", DEFAULT_SERVINGS)
        plan = (data.get("plan") or [])[:MEAL_PLAN_SLOTS]
        plan += [None] * (MEAL_PLAN_SLOTS - len(plan))
        self.plan = [p if p and p.get("recipe_id") in self.recipes else None for p in plan]

    def _data(self) -> dict[str, Any]:
        return {"recipes": self.recipes, "plan": self.plan}

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(self._data, 1)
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
        self.plan = [None if p and p["recipe_id"] == recipe_id else p for p in self.plan]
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

    # ------------------------------------------------------------ Wochenplan
    @callback
    def plan_set(self, index: int, entry: dict[str, Any] | None) -> None:
        self.plan[index] = entry
        self._changed()

    @callback
    def plan_clear(self) -> None:
        self.plan = [None] * MEAL_PLAN_SLOTS
        self._changed()
