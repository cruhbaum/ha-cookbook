"""Kochbuch: Rezepte aus Instagram-Captions sammeln."""
from __future__ import annotations

import logging
import re
from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import (
    DOMAIN,
    EVENT_RECIPE_ADDED,
    EVENT_RECIPE_DELETED,
    EVENT_UPDATED,
    MEAL_PLAN_SLOTS,
    PANEL_URL,
    SERVICE_ADD_FROM_INSTAGRAM,
    SERVICE_ADD_RECIPE,
    SERVICE_ADD_CATEGORY,
    SERVICE_ADD_TO_PLAN,
    SERVICE_ADD_TO_TODO,
    SERVICE_CLEAR_PLAN,
    SERVICE_DELETE_CATEGORY,
    SERVICE_DELETE_RECIPE,
    SERVICE_PLAN_TO_TODO,
    SERVICE_RENAME_CATEGORY,
    SERVICE_REMOVE_FROM_PLAN,
    SERVICE_TRANSLATE_RECIPE,
    SERVICE_UPDATE_RECIPE,
    STATIC_URL,
)
from .instagram import SHORTCODE_RE, extract_shortcode, fetch_caption
from .parser import build_recipe
from .scaling import scale_ingredients
from .store import RecipeStore
from .todo import send_to_todo
from .translate import TranslationError, translate_fields

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor"]

def http_url(value) -> str:
    """Leer oder ein http(s)-Link (kein javascript: o. Ä.)."""
    value = cv.string(value).strip()
    if value and not re.match(r"^https?://", value, re.I):
        raise vol.Invalid("Der Link muss mit http:// oder https:// beginnen.")
    return value


SERVINGS = vol.All(vol.Coerce(int), vol.Range(min=1, max=100))
TAGS = vol.All(cv.ensure_list, [cv.string])

CATEGORY_OPTS = {vol.Optional("category_id"): cv.string, vol.Optional("subcategory_id"): cv.string}
TRANSLATE_OPTS = {vol.Optional("language"): cv.string, vol.Optional("translate"): cv.boolean}
ADD_IG_SCHEMA = vol.Schema(
    {
        vol.Required("url"): cv.string,
        vol.Optional("servings"): SERVINGS,
        vol.Optional("tags", default=[]): TAGS,
        **TRANSLATE_OPTS,
        **CATEGORY_OPTS,
    }
)
ADD_SCHEMA = vol.Schema(
    {
        vol.Required("caption"): cv.string,
        vol.Optional("title"): cv.string,
        vol.Optional("source_url", default=""): http_url,
        vol.Optional("servings"): SERVINGS,
        vol.Optional("tags", default=[]): TAGS,
        **TRANSLATE_OPTS,
        **CATEGORY_OPTS,
    }
)
LINES = vol.All(cv.ensure_list, [cv.string])
UPDATE_SCHEMA = vol.Schema(
    {
        vol.Required("recipe_id"): cv.string,
        vol.Optional("title"): vol.All(cv.string, vol.Length(min=1)),
        vol.Optional("description"): cv.string,
        vol.Optional("servings"): SERVINGS,
        vol.Optional("source_url"): http_url,
        **CATEGORY_OPTS,
        vol.Optional("ingredients"): LINES,
        vol.Optional("instructions"): LINES,
        vol.Optional("tags"): LINES,
    }
)
TRANSLATE_SCHEMA = vol.Schema({vol.Required("recipe_id"): cv.string, vol.Optional("language"): cv.string})
SLOT = vol.All(vol.Coerce(int), vol.Range(min=1, max=MEAL_PLAN_SLOTS))
PLAN_ADD_SCHEMA = vol.Schema(
    {vol.Required("recipe_id"): cv.string, vol.Optional("slot"): SLOT, vol.Optional("servings"): SERVINGS}
)
PLAN_REMOVE_SCHEMA = vol.Schema({vol.Required("slot"): SLOT})
PLAN_TODO_SCHEMA = vol.Schema({vol.Required("entity_id"): cv.entity_id})
ADD_CAT_SCHEMA = vol.Schema({vol.Required("name"): cv.string, vol.Optional("parent_id"): cv.string})
RENAME_CAT_SCHEMA = vol.Schema({vol.Required("category_id"): cv.string, vol.Required("name"): cv.string})
DELETE_CAT_SCHEMA = vol.Schema({vol.Required("category_id"): cv.string})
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
    SERVICE_TRANSLATE_RECIPE,
    SERVICE_ADD_TO_PLAN,
    SERVICE_REMOVE_FROM_PLAN,
    SERVICE_CLEAR_PLAN,
    SERVICE_PLAN_TO_TODO,
    SERVICE_ADD_CATEGORY,
    SERVICE_RENAME_CATEGORY,
    SERVICE_DELETE_CATEGORY,
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = RecipeStore(hass)
    await store.async_load()
    hass.data[DOMAIN] = {"store": store}

    # Das Panel lädt sich bei jeder Änderung selbst neu.
    entry.async_on_unload(store.add_listener(lambda: hass.bus.async_fire(EVENT_UPDATED)))

    def _check_todo(entity_id: str) -> None:
        if not entity_id.startswith("todo.") or hass.states.get(entity_id) is None:
            raise ServiceValidationError(f"{entity_id} ist keine vorhandene To-do-Liste.")

    def _get(recipe_id: str) -> dict:
        recipe = store.recipes.get(recipe_id)
        if recipe is None:
            raise ServiceValidationError("Rezept nicht gefunden.")
        return recipe

    def _translator_ready() -> bool:
        return entry.options.get("translator", "none") != "none"

    async def _translate(recipe: dict, language: str) -> str | None:
        """Übersetzt ein Rezept in place. Gibt einen Fehlertext oder None zurück."""
        source = recipe.get("original") or {
            "title": recipe.get("title", ""),
            "description": recipe.get("description", ""),
            "ingredients": recipe.get("ingredients", []),
            "instructions": recipe.get("instructions", []),
        }
        try:
            result, detected = await translate_fields(hass, entry.options, source, language)
        except TranslationError as err:
            _LOGGER.warning("Übersetzung fehlgeschlagen: %s", err)
            recipe["translation_error"] = str(err)
            return str(err)
        recipe.pop("translation_error", None)
        recipe["language"] = language
        if detected:
            recipe["source_language"] = detected
        if result is None:  # bereits in der Zielsprache
            recipe.update(source)
            recipe.pop("original", None)
        else:
            recipe["original"] = source
            recipe.update(result)
        return None

    async def _prepare(recipe: dict, call: ServiceCall) -> None:
        want = call.data.get("translate")
        if want is None:
            want = _translator_ready() and entry.options.get("auto_translate", True)
        if want:
            if not _translator_ready():
                raise ServiceValidationError(
                    "Kein Übersetzungsdienst eingerichtet (Einstellungen → Kochbuch → Konfigurieren)."
                )
            await _translate(recipe, call.data.get("language") or hass.config.language)

    def _categories(data) -> tuple[str | None, str | None]:
        try:
            return store.resolve_category(data.get("category_id"), data.get("subcategory_id"))
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err

    def _add(recipe: dict) -> ServiceResponse:
        store.add(recipe)
        hass.bus.async_fire(EVENT_RECIPE_ADDED, {"id": recipe["id"], "title": recipe["title"]})
        return {"recipe": recipe}

    async def add_from_instagram(call: ServiceCall) -> ServiceResponse:
        url = call.data["url"].strip()
        if store.has_shortcode(extract_shortcode(url)):
            raise ServiceValidationError("Dieses Reel ist bereits im Kochbuch.")
        info = await fetch_caption(hass, url)
        recipe = build_recipe(
            info["caption"], url, info["author"], info["shortcode"],
            call.data["tags"], servings=call.data.get("servings"),
        )
        recipe["category_id"], recipe["subcategory_id"] = _categories(call.data)
        await _prepare(recipe, call)
        return _add(recipe)

    async def add_recipe(call: ServiceCall) -> ServiceResponse:
        link = SHORTCODE_RE.search(call.data["source_url"])
        recipe = build_recipe(
            call.data["caption"], call.data["source_url"],
            shortcode=link.group(1) if link else "",
            extra_tags=call.data["tags"], title=call.data.get("title"),
            servings=call.data.get("servings"),
        )
        recipe["category_id"], recipe["subcategory_id"] = _categories(call.data)
        await _prepare(recipe, call)
        return _add(recipe)

    async def translate_recipe(call: ServiceCall) -> ServiceResponse:
        recipe = _get(call.data["recipe_id"])
        if not _translator_ready():
            raise ServiceValidationError(
                "Kein Übersetzungsdienst eingerichtet (Einstellungen → Kochbuch → Konfigurieren)."
            )
        error = await _translate(recipe, call.data.get("language") or hass.config.language)
        store.update(recipe["id"], {})  # speichern
        if error:
            raise HomeAssistantError(f"Übersetzung fehlgeschlagen: {error}")
        return {"recipe": recipe}

    async def update_recipe(call: ServiceCall) -> None:
        recipe = _get(call.data["recipe_id"])
        changes: dict = {}
        if "category_id" in call.data or "subcategory_id" in call.data:
            if "category_id" in call.data:
                cat_ref, sub_ref = call.data["category_id"], call.data.get("subcategory_id")
            else:  # nur Unterkategorie ändern
                cat_ref, sub_ref = recipe.get("category_id"), call.data["subcategory_id"]
            changes["category_id"], changes["subcategory_id"] = _categories(
                {"category_id": cat_ref, "subcategory_id": sub_ref}
            )
        for key in ("title", "servings"):
            if key in call.data:
                changes[key] = call.data[key]
        if "source_url" in call.data:
            changes["source_url"] = call.data["source_url"]
            link = SHORTCODE_RE.search(call.data["source_url"])
            changes["shortcode"] = link.group(1) if link else ""
        if "description" in call.data:
            changes["description"] = call.data["description"].strip()
        for key in ("ingredients", "instructions"):
            if key in call.data:
                changes[key] = [l.strip() for l in call.data[key] if l.strip()]
        if "tags" in call.data:
            changes["tags"] = sorted({t.strip().lstrip("#").lower() for t in call.data["tags"] if t.strip().lstrip("#")})
        store.update(call.data["recipe_id"], changes)

    async def add_category(call: ServiceCall) -> ServiceResponse:
        try:
            item = store.category_add(call.data["name"], call.data.get("parent_id"))
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        return {"category": item}

    async def rename_category(call: ServiceCall) -> None:
        try:
            store.category_rename(call.data["category_id"], call.data["name"])
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err

    async def delete_category(call: ServiceCall) -> None:
        try:
            store.category_delete(call.data["category_id"])
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err

    async def delete_recipe(call: ServiceCall) -> None:
        rid = call.data["recipe_id"]
        if not store.delete(rid):
            raise ServiceValidationError("Rezept nicht gefunden.")
        hass.bus.async_fire(EVENT_RECIPE_DELETED, {"id": rid})

    async def add_to_todo(call: ServiceCall) -> ServiceResponse:
        recipe = _get(call.data["recipe_id"])
        entity_id = call.data["entity_id"]
        _check_todo(entity_id)
        if not recipe["ingredients"]:
            raise ServiceValidationError("Für dieses Rezept wurden keine Zutaten erkannt.")

        items = scale_ingredients(
            recipe["ingredients"], recipe["servings"], call.data.get("servings") or recipe["servings"]
        )
        if (indexes := call.data.get("indexes")) is not None:
            items = [items[i] for i in indexes if 0 <= i < len(items)]
        if not items:
            raise ServiceValidationError("Keine Zutaten ausgewählt.")

        return await send_to_todo(hass, entity_id, items)

    async def add_to_meal_plan(call: ServiceCall) -> None:
        recipe = _get(call.data["recipe_id"])
        servings = call.data.get("servings") or recipe["servings"]
        slot = call.data.get("slot")
        if slot is None:
            if any(p and p["recipe_id"] == recipe["id"] for p in store.plan):
                raise ServiceValidationError("Dieses Rezept ist schon im Wochenplan.")
            free = next((i for i, p in enumerate(store.plan) if p is None), None)
            if free is None:
                raise ServiceValidationError(
                    f"Der Wochenplan ist voll ({MEAL_PLAN_SLOTS} Rezepte). Entferne zuerst ein Rezept."
                )
            index = free
        else:
            index = slot - 1
        store.plan_set(index, {"recipe_id": recipe["id"], "servings": servings})

    async def remove_from_meal_plan(call: ServiceCall) -> None:
        store.plan_set(call.data["slot"] - 1, None)

    async def clear_meal_plan(call: ServiceCall) -> None:
        store.plan_clear()

    async def meal_plan_to_todo(call: ServiceCall) -> ServiceResponse:
        entity_id = call.data["entity_id"]
        _check_todo(entity_id)
        items: list[str] = []
        for entry_ in store.plan:
            if entry_ and (recipe := store.recipes.get(entry_["recipe_id"])):
                items += scale_ingredients(recipe["ingredients"], recipe["servings"], entry_["servings"])
        if not items:
            raise ServiceValidationError("Der Wochenplan enthält keine Zutaten.")
        return await send_to_todo(hass, entity_id, items)

    reg = hass.services.async_register
    reg(DOMAIN, SERVICE_ADD_FROM_INSTAGRAM, add_from_instagram, ADD_IG_SCHEMA, SupportsResponse.OPTIONAL)
    reg(DOMAIN, SERVICE_ADD_RECIPE, add_recipe, ADD_SCHEMA, SupportsResponse.OPTIONAL)
    reg(DOMAIN, SERVICE_UPDATE_RECIPE, update_recipe, UPDATE_SCHEMA)
    reg(DOMAIN, SERVICE_DELETE_RECIPE, delete_recipe, DELETE_SCHEMA)
    reg(DOMAIN, SERVICE_ADD_CATEGORY, add_category, ADD_CAT_SCHEMA, SupportsResponse.OPTIONAL)
    reg(DOMAIN, SERVICE_RENAME_CATEGORY, rename_category, RENAME_CAT_SCHEMA)
    reg(DOMAIN, SERVICE_DELETE_CATEGORY, delete_category, DELETE_CAT_SCHEMA)
    reg(DOMAIN, SERVICE_ADD_TO_PLAN, add_to_meal_plan, PLAN_ADD_SCHEMA)
    reg(DOMAIN, SERVICE_REMOVE_FROM_PLAN, remove_from_meal_plan, PLAN_REMOVE_SCHEMA)
    reg(DOMAIN, SERVICE_CLEAR_PLAN, clear_meal_plan)
    reg(DOMAIN, SERVICE_PLAN_TO_TODO, meal_plan_to_todo, PLAN_TODO_SCHEMA, SupportsResponse.OPTIONAL)
    reg(DOMAIN, SERVICE_TRANSLATE_RECIPE, translate_recipe, TRANSLATE_SCHEMA, SupportsResponse.OPTIONAL)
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
    connection.send_result(msg["id"], {"recipes": store.sorted_recipes(), "plan": store.plan, "categories": store.categories})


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
