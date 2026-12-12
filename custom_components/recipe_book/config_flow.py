"""Config Flow und Optionen (Übersetzung) für das Kochbuch."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import DOMAIN

TRANSLATORS = [
    selector.SelectOptionDict(value="none", label="Keine automatische Übersetzung"),
    selector.SelectOptionDict(value="ai_task", label="KI-Aufgabe (Home Assistant AI Task, z. B. Claude, OpenAI, Gemini)"),
    selector.SelectOptionDict(value="deepl", label="DeepL"),
    selector.SelectOptionDict(value="libretranslate", label="LibreTranslate"),
]


class RecipeBookConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einfacher Ein-Klick-Flow."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return RecipeBookOptionsFlow()

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Kochbuch", data={})
        return self.async_show_form(step_id="user")


class RecipeBookOptionsFlow(OptionsFlow):
    """Übersetzungsdienst auswählen und einrichten."""

    def __init__(self) -> None:
        self._data: dict = {}

    def _text(self, password: bool = False, url: bool = False) -> selector.TextSelector:
        kind = (
            selector.TextSelectorType.PASSWORD if password
            else selector.TextSelectorType.URL if url
            else selector.TextSelectorType.TEXT
        )
        return selector.TextSelector(selector.TextSelectorConfig(type=kind))

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        opts = self.config_entry.options
        if user_input is not None:
            self._data = {**opts, **user_input}
            translator = user_input["translator"]
            if translator == "none":
                return self.async_create_entry(data=self._data)
            return await getattr(self, f"async_step_{translator}")()
        schema = vol.Schema(
            {
                vol.Required("translator", default=opts.get("translator", "none")): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=TRANSLATORS, mode=selector.SelectSelectorMode.LIST)
                ),
                vol.Required("auto_translate", default=opts.get("auto_translate", True)): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

    async def async_step_ai_task(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self._data["ai_task_entity"] = user_input.get("ai_task_entity")
            return self.async_create_entry(data=self._data)
        schema = vol.Schema(
            {
                vol.Optional(
                    "ai_task_entity",
                    description={"suggested_value": self.config_entry.options.get("ai_task_entity")},
                ): selector.EntitySelector(selector.EntitySelectorConfig(domain="ai_task"))
            }
        )
        return self.async_show_form(step_id="ai_task", data_schema=schema)

    async def async_step_deepl(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self._data["deepl_api_key"] = user_input["deepl_api_key"].strip()
            return self.async_create_entry(data=self._data)
        schema = vol.Schema(
            {
                vol.Required(
                    "deepl_api_key",
                    description={"suggested_value": self.config_entry.options.get("deepl_api_key")},
                ): self._text(password=True)
            }
        )
        return self.async_show_form(step_id="deepl", data_schema=schema)

    async def async_step_libretranslate(self, user_input=None) -> ConfigFlowResult:
        opts = self.config_entry.options
        if user_input is not None:
            self._data["libretranslate_url"] = user_input["libretranslate_url"].strip()
            self._data["libretranslate_api_key"] = user_input.get("libretranslate_api_key", "")
            return self.async_create_entry(data=self._data)
        schema = vol.Schema(
            {
                vol.Required(
                    "libretranslate_url",
                    description={"suggested_value": opts.get("libretranslate_url")},
                ): self._text(url=True),
                vol.Optional(
                    "libretranslate_api_key",
                    description={"suggested_value": opts.get("libretranslate_api_key")},
                ): self._text(password=True),
            }
        )
        return self.async_show_form(step_id="libretranslate", data_schema=schema)
