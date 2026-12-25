"""Sensor mit der Anzahl der Rezepte."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([RecipeCountSensor(hass.data[DOMAIN]["store"], entry)])


class RecipeCountSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Rezepte"
    _attr_icon = "mdi:chef-hat"
    _attr_should_poll = False
    _attr_native_unit_of_measurement = "Rezepte"

    def __init__(self, store, entry: ConfigEntry) -> None:
        self._store = store
        self._attr_unique_id = f"{entry.entry_id}_count"

    @property
    def native_value(self) -> int:
        return len(self._store.recipes)

    @property
    def extra_state_attributes(self) -> dict:
        # Nur Titel, damit das Attribut klein bleibt.
        recipes = self._store.recipes
        return {
            "titles": [r["title"] for r in self._store.sorted_recipes()][:50],
            "categories": {
                c["name"]: sum(1 for r in recipes.values() if r.get("category_id") == c["id"])
                for c in self._store.categories
            },
            "uncategorized": sum(1 for r in recipes.values() if not r.get("category_id")),
            "meal_plan": [
                recipes[p["recipe_id"]]["title"] if p and p["recipe_id"] in recipes else None
                for p in self._store.plan
            ],
        }

    async def async_added_to_hass(self) -> None:
        @callback
        def _update() -> None:
            self.async_write_ha_state()

        self.async_on_remove(self._store.add_listener(_update))
