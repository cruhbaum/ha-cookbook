"""Persistente Speicherung der Rezepte und des Wochenplans."""
from __future__ import annotations

from collections.abc import Callable
import uuid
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
        # [{"id", "name", "subs": [{"id", "name"}]}]
        self.categories: list[dict[str, Any]] = []
        self._listeners: list[Callable[[], None]] = []

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.recipes = data.get("recipes", {})
        self.categories = data.get("categories", [])
        for recipe in self.recipes.values():
            recipe.setdefault("servings", DEFAULT_SERVINGS)
            recipe.setdefault("category_id", None)
            recipe.setdefault("subcategory_id", None)
        plan = (data.get("plan") or [])[:MEAL_PLAN_SLOTS]
        plan += [None] * (MEAL_PLAN_SLOTS - len(plan))
        self.plan = [p if p and p.get("recipe_id") in self.recipes else None for p in plan]

    def _data(self) -> dict[str, Any]:
        return {"recipes": self.recipes, "plan": self.plan, "categories": self.categories}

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

    # ------------------------------------------------------------ Kategorien
    def find_category(self, ref: str | None) -> dict[str, Any] | None:
        """Kategorie per ID oder (ohne Groß-/Kleinschreibung) per Name."""
        if not ref:
            return None
        ref_l = ref.strip().lower()
        for cat in self.categories:
            if cat["id"] == ref or cat["name"].lower() == ref_l:
                return cat
        return None

    def find_sub(self, ref: str | None, cat: dict[str, Any] | None = None):
        """(Kategorie, Unterkategorie) per ID, bei gegebener Kategorie auch per Name."""
        if not ref:
            return None
        ref_l = ref.strip().lower()
        for c in [cat] if cat else self.categories:
            for sub in c["subs"]:
                if sub["id"] == ref or (cat and sub["name"].lower() == ref_l):
                    return c, sub
        return None

    def resolve_category(self, cat_ref: str | None, sub_ref: str | None) -> tuple[str | None, str | None]:
        """Prüft Kategorie/Unterkategorie (ID oder Name) und gibt die IDs zurück."""
        if not cat_ref:
            if sub_ref:
                raise ValueError("Eine Unterkategorie braucht eine Kategorie.")
            return None, None
        cat = self.find_category(cat_ref)
        if cat is None:
            raise ValueError(f"Kategorie „{cat_ref}“ nicht gefunden.")
        if not sub_ref:
            return cat["id"], None
        found = self.find_sub(sub_ref, cat)
        if found is None:
            raise ValueError(f"Unterkategorie „{sub_ref}“ gibt es in „{cat['name']}“ nicht.")
        return cat["id"], found[1]["id"]

    def _unique(self, siblings: list[dict[str, Any]], name: str, exclude: str | None = None) -> None:
        if any(x["name"].lower() == name.lower() and x["id"] != exclude for x in siblings):
            raise ValueError(f"„{name}“ gibt es schon.")

    @callback
    def category_add(self, name: str, parent_ref: str | None = None) -> dict[str, Any]:
        name = name.strip()
        if not name:
            raise ValueError("Der Name darf nicht leer sein.")
        parent = None
        if parent_ref:
            parent = self.find_category(parent_ref)
            if parent is None:
                raise ValueError(f"Kategorie „{parent_ref}“ nicht gefunden.")
        siblings = parent["subs"] if parent else self.categories
        self._unique(siblings, name)
        item: dict[str, Any] = {"id": uuid.uuid4().hex[:8], "name": name}
        if parent is None:
            item["subs"] = []
        siblings.append(item)
        self._changed()
        return item

    @callback
    def category_rename(self, ref: str, name: str) -> None:
        name = name.strip()
        if not name:
            raise ValueError("Der Name darf nicht leer sein.")
        if cat := self.find_category(ref):
            self._unique(self.categories, name, cat["id"])
            cat["name"] = name
        elif found := self.find_sub(ref):
            self._unique(found[0]["subs"], name, found[1]["id"])
            found[1]["name"] = name
        else:
            raise ValueError("Kategorie nicht gefunden.")
        self._changed()

    @callback
    def category_delete(self, ref: str) -> None:
        """Löscht eine Kategorie (samt Unterkategorien) oder Unterkategorie, Rezepte bleiben."""
        if cat := self.find_category(ref):
            self.categories.remove(cat)
            for recipe in self.recipes.values():
                if recipe.get("category_id") == cat["id"]:
                    recipe["category_id"] = recipe["subcategory_id"] = None
        elif found := self.find_sub(ref):
            found[0]["subs"].remove(found[1])
            for recipe in self.recipes.values():
                if recipe.get("subcategory_id") == found[1]["id"]:
                    recipe["subcategory_id"] = None
        else:
            raise ValueError("Kategorie nicht gefunden.")
        self._changed()
