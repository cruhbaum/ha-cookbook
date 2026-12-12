"""Kochbuch: Rezepte aus Instagram-Captions sammeln."""
from __future__ import annotations

import logging
from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import (
    DOMAIN,
    EVENT_RECIPE_ADDED,
    EVENT_RECIPE_DELETED,
    PANEL_URL,
    SERVICE_ADD_FROM_INSTAGRAM,
    SERVICE_ADD_RECIPE,
    SERVICE_ADD_TO_TODO,
    SERVICE_DELETE_RECIPE,
    SERVICE_UPDATE_RECIPE,
    STATIC_URL,
)
from .instagram import extract_shortcode, fetch_caption
from .parser import build_recipe
from .scaling import scale_ingredients
from .store import RecipeStore

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor"]

SERVINGS = vol.All(vol.Coerce(int), vol.Range(min=1, max=100))
TAGS = vol.All(cv.ensure_list, [cv.string])

ADD_IG_SCHEMA = vol.Schema(
    {vol.Required("url"): cv.string, vol.Optional("servings"): SERVINGS, vol.Optional("tags", default=[]): TAGS}
)
ADD_SCHEMA = vol.Schema(
    {
        vol.Required("caption"): cv.string,
        vol.Optional("title"): cv.string,
        vol.Optional("source_url", default=""): cv.string,
        vol.Optional("servings"): SERVINGS,
        vol.Optional("tags", default=[]): TAGS,
    }
)
LINES = vol.All(cv.ensure_list, [cv.string])
UPDATE_SCHEMA = vol.Schema(
    {
        vol.Required("recipe_id"): cv.string,
        vol.Optional("title"): vol.All(cv.string, vol.Length(min=1)),
        vol.Optional("description"): cv.string,
        vol.Optional("servings"): SERVINGS,
        vol.Optional("ingredients"): LINES,
        vol.Optional("instructions"): LINES,
        vol.Optional("tags"): LINES,
    }
)
DELETE_SCHEMA = vol.Schema({vol.Required("recipe_id"): cv.string})
TODO_SCHEMA = vol.Schema(
    {
        vol.Required("recipe_id"): cv.string,
        vol.Required("entity_id"): cv.entity_id,
        vol.Optional("servings"): SERVINGS,
        vol.Optional("indexes"): vol.All(cv.ensure_list, [vol.Coerce(int)]),
    }
)
SERVICES = (
    SERVICE_ADD_FROM_INSTAGRAM,
    SERVICE_ADD_RECIPE,
    SERVICE_UPDATE_RECIPE,
    SERVICE_DELETE_RECIPE,
    SERVICE_ADD_TO_TODO,
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = RecipeStore(hass)
    await store.async_load()
    hass.data[DOMAIN] = {"store": store}

    def _get(recipe_id: str) -> dict:
        recipe = store.recipes.get(recipe_id)
        if recipe is None:
            raise ServiceValidationError("Rezept nicht gefunden.")
        return recipe

    def _add(recipe: dict) -> ServiceResponse:
        store.add(recipe)
        hass.bus.async_fire(EVENT_RECIPE_ADDED, {"id": recipe["id"], "title": recipe["title"]})
        return {"recipe": recipe}

    async def add_from_instagram(call: ServiceCall) -> ServiceResponse:
        url = call.data["url"].strip()
        if store.has_shortcode(extract_shortcode(url)):
            raise ServiceValidationError("Dieses Reel ist bereits im Kochbuch.")
        info = await fetch_caption(hass, url)
        return _add(
            build_recipe(
                info["caption"], url, info["author"], info["shortcode"],
                call.data["tags"], servings=call.data.get("servings"),
            )
        )

    async def add_recipe(call: ServiceCall) -> ServiceResponse:
        return _add(
            build_recipe(
                call.data["caption"], call.data["source_url"],
                extra_tags=call.data["tags"], title=call.data.get("title"),
                servings=call.data.get("servings"),
            )
        )

    async def update_recipe(call: ServiceCall) -> None:
        _get(call.data["recipe_id"])
        changes: dict = {}
        for key in ("title", "servings"):
            if key in call.data:
                changes[key] = call.data[key]
        if "description" in call.data:
            changes["description"] = call.data["description"].strip()
        for key in ("ingredients", "instructions"):
            if key in call.data:
                changes[key] = [l.strip() for l in call.data[key] if l.strip()]
        if "tags" in call.data:
            changes["tags"] = sorted({t.strip().lstrip("#").lower() for t in call.data["tags"] if t.strip().lstrip("#")})
        store.update(call.data["recipe_id"], changes)

    async def delete_recipe(call: ServiceCall) -> None:
        rid = call.data["recipe_id"]
        if not store.delete(rid):
            raise ServiceValidationError("Rezept nicht gefunden.")
        hass.bus.async_fire(EVENT_RECIPE_DELETED, {"id": rid})

    async def add_to_todo(call: ServiceCall) -> ServiceResponse:
        recipe = _get(call.data["recipe_id"])
        entity_id = call.data["entity_id"]
        if not entity_id.startswith("todo.") or hass.states.get(entity_id) is None:
            raise ServiceValidationError(f"{entity_id} ist keine vorhandene To-do-Liste.")
        if not recipe["ingredients"]:
            raise ServiceValidationError("Für dieses Rezept wurden keine Zutaten erkannt.")

        items = scale_ingredients(
            recipe["ingredients"], recipe["servings"], call.data.get("servings") or recipe["servings"]
        )
        if (indexes := call.data.get("indexes")) is not None:
            items = [items[i] for i in indexes if 0 <= i < len(items)]
        if not items:
            raise ServiceValidationError("Keine Zutaten ausgewählt.")

        for item in items:
            await hass.services.async_call(
                "todo", "add_item", {"entity_id": entity_id, "item": item}, blocking=True
            )
        return {"added": len(items), "items": items}

    reg = hass.services.async_register
    reg(DOMAIN, SERVICE_ADD_FROM_INSTAGRAM, add_from_instagram, ADD_IG_SCHEMA, SupportsResponse.OPTIONAL)
    reg(DOMAIN, SERVICE_ADD_RECIPE, add_recipe, ADD_SCHEMA, SupportsResponse.OPTIONAL)
    reg(DOMAIN, SERVICE_UPDATE_RECIPE, update_recipe, UPDATE_SCHEMA)
    reg(DOMAIN, SERVICE_DELETE_RECIPE, delete_recipe, DELETE_SCHEMA)
    reg(DOMAIN, SERVICE_ADD_TO_TODO, add_to_todo, TODO_SCHEMA, SupportsResponse.OPTIONAL)

    websocket_api.async_register_command(hass, ws_list)
    websocket_api.async_register_command(hass, ws_scale)

    await hass.http.async_register_static_paths(
        [StaticPathConfig(f"{STATIC_URL}/panel.js", str(Path(__file__).parent / "www" / "panel.js"), False)]
    )
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name="recipe-book-panel",
        frontend_url_path=PANEL_URL,
        module_url=f"{STATIC_URL}/panel.js",
        sidebar_title="Kochbuch",
        sidebar_icon="mdi:chef-hat",
        require_admin=False,
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        for service in SERVICES:
            hass.services.async_remove(DOMAIN, service)
        frontend.async_remove_panel(hass, PANEL_URL)
        hass.data.pop(DOMAIN, None)
    return ok


@websocket_api.websocket_command({vol.Required("type"): "recipe_book/list"})
@callback
def ws_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    store: RecipeStore = hass.data[DOMAIN]["store"]
    connection.send_result(msg["id"], {"recipes": store.sorted_recipes()})


@websocket_api.websocket_command(
    {vol.Required("type"): "recipe_book/scale", vol.Required("recipe_id"): str, vol.Required("servings"): SERVINGS}
)
@callback
def ws_scale(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    store: RecipeStore = hass.data[DOMAIN]["store"]
    recipe = store.recipes.get(msg["recipe_id"])
    if recipe is None:
        connection.send_error(msg["id"], "not_found", "Rezept nicht gefunden")
        return
    connection.send_result(
        msg["id"],
        {"ingredients": scale_ingredients(recipe["ingredients"], recipe["servings"], msg["servings"])},
    )
