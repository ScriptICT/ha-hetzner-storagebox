"""Config and options flow."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import HetznerApiError, HetznerAuthError, HetznerStorageBoxApi
from .const import (
    CONF_API_TOKEN,
    CONF_CRITICAL_THRESHOLD,
    CONF_DAYS_WARNING,
    CONF_NOTIFY,
    CONF_SCAN_INTERVAL,
    CONF_SNAPSHOT_THRESHOLD,
    CONF_THRESHOLD,
    DEFAULT_CRITICAL_THRESHOLD,
    DEFAULT_DAYS_WARNING,
    DEFAULT_NOTIFY,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SNAPSHOT_THRESHOLD,
    DEFAULT_THRESHOLD,
    DOMAIN,
)

TOKEN_SCHEMA = vol.Schema(
    {vol.Required(CONF_API_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}
)


class HetznerStorageBoxConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _validate(self, token: str) -> tuple[dict[str, str], int]:
        api = HetznerStorageBoxApi(async_get_clientsession(self.hass), token)
        try:
            boxes = await api.list_storage_boxes()
        except HetznerAuthError:
            return {"base": "invalid_auth"}, 0
        except HetznerApiError:
            return {"base": "cannot_connect"}, 0
        return {}, len(boxes)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_API_TOKEN].strip()
            errors, count = await self._validate(token)
            if not errors:
                if count == 0:
                    errors["base"] = "no_boxes"
                else:
                    return self.async_create_entry(
                        title="Hetzner Storage Boxes", data={CONF_API_TOKEN: token}
                    )
        return self.async_show_form(step_id="user", data_schema=TOKEN_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_API_TOKEN].strip()
            errors, _ = await self._validate(token)
            if not errors:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_API_TOKEN: token}
                )
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=TOKEN_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return HetznerStorageBoxOptionsFlow()


class HetznerStorageBoxOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_CRITICAL_THRESHOLD] <= user_input[CONF_THRESHOLD]:
                errors["base"] = "critical_below_warning"
            else:
                return self.async_create_entry(data=user_input)
        opts = user_input or self.config_entry.options

        def percent(min_: int = 50) -> NumberSelector:
            return NumberSelector(
                NumberSelectorConfig(min=min_, max=100, step=1, unit_of_measurement="%",
                                     mode=NumberSelectorMode.SLIDER)
            )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_THRESHOLD, default=opts.get(CONF_THRESHOLD, DEFAULT_THRESHOLD)
                ): percent(),
                vol.Required(
                    CONF_CRITICAL_THRESHOLD,
                    default=opts.get(CONF_CRITICAL_THRESHOLD, DEFAULT_CRITICAL_THRESHOLD),
                ): percent(),
                vol.Required(
                    CONF_DAYS_WARNING, default=opts.get(CONF_DAYS_WARNING, DEFAULT_DAYS_WARNING)
                ): NumberSelector(
                    NumberSelectorConfig(min=0, max=365, step=1, unit_of_measurement="d",
                                         mode=NumberSelectorMode.BOX)
                ),
                vol.Required(
                    CONF_SNAPSHOT_THRESHOLD,
                    default=opts.get(CONF_SNAPSHOT_THRESHOLD, DEFAULT_SNAPSHOT_THRESHOLD),
                ): percent(0),
                vol.Required(
                    CONF_NOTIFY, default=opts.get(CONF_NOTIFY, DEFAULT_NOTIFY)
                ): BooleanSelector(),
                vol.Required(
                    CONF_SCAN_INTERVAL, default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
                ): NumberSelector(
                    NumberSelectorConfig(min=5, max=1440, step=1, unit_of_measurement="min",
                                         mode=NumberSelectorMode.BOX)
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
