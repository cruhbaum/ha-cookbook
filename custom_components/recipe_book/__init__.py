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
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    DOMAIN,
    EVENT_RECIPE_ADDED,
    EVENT_RECIPE_DELETED,
    PANEL_URL,
    SERVICE_ADD_FROM_INSTAGRAM,
    SERVICE_ADD_RECIPE,
    SERVICE_DELETE_RECIPE,
    STATIC_URL,
)
from .instagram import extract_shortcode, fetch_caption
from .parser import build_recipe
from .store import RecipeStore

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor"]

ADD_IG_SCHEMA = vol.Schema(
    {vol.Required("url"): cv.string, vol.Optional("tags", default=[]): vol.All(cv.ensure_list, [cv.string])}
)
ADD_SCHEMA = vol.Schema(
    {
        vol.Required("caption"): cv.string,
        vol.Optional("title"): cv.string,
        vol.Optional("source_url", default=""): cv.string,
        vol.Optional("tags", default=[]): vol.All(cv.ensure_list, [cv.string]),
    }
)
DELETE_SCHEMA = vol.Schema({vol.Required("recipe_id"): cv.string})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = RecipeStore(hass)
    await store.async_load()
    hass.data[DOMAIN] = {"store": store}

    def _add(recipe: dict) -> ServiceResponse:
        store.add(recipe)
        hass.bus.async_fire(EVENT_RECIPE_ADDED, {"id": recipe["id"], "title": recipe["title"]})
        return {"recipe": recipe}

    async def add_from_instagram(call: ServiceCall) -> ServiceResponse:
        url = call.data["url"].strip()
        if store.has_shortcode(extract_shortcode(url)):
            raise ServiceValidationError("Dieses Reel ist bereits im Kochbuch.")
        info = await fetch_caption(async_get_clientsession(hass), url)
        return _add(
            build_recipe(info["caption"], url, info["author"], info["shortcode"], call.data["tags"])
        )

    async def add_recipe(call: ServiceCall) -> ServiceResponse:
        return _add(
            build_recipe(
                call.data["caption"],
                call.data["source_url"],
                extra_tags=call.data["tags"],
                title=call.data.get("title"),
            )
        )

    async def delete_recipe(call: ServiceCall) -> None:
        rid = call.data["recipe_id"]
        if not store.delete(rid):
            raise ServiceValidationError("Rezept nicht gefunden.")
        hass.bus.async_fire(EVENT_RECIPE_DELETED, {"id": rid})

    hass.services.async_register(DOMAIN, SERVICE_ADD_FROM_INSTAGRAM, add_from_instagram, ADD_IG_SCHEMA, SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, SERVICE_ADD_RECIPE, add_recipe, ADD_SCHEMA, SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, SERVICE_DELETE_RECIPE, delete_recipe, DELETE_SCHEMA)

    websocket_api.async_register_command(hass, ws_list)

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
        for service in (SERVICE_ADD_FROM_INSTAGRAM, SERVICE_ADD_RECIPE, SERVICE_DELETE_RECIPE):
            hass.services.async_remove(DOMAIN, service)
        frontend.async_remove_panel(hass, PANEL_URL)
        hass.data.pop(DOMAIN, None)
    return ok


@websocket_api.websocket_command({vol.Required("type"): "recipe_book/list"})
@callback
def ws_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    store: RecipeStore = hass.data[DOMAIN]["store"]
    connection.send_result(msg["id"], {"recipes": store.sorted_recipes()})
