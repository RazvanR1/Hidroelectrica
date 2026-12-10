"""Config, re-auth and options flows."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import HidroAccount, HidroApi, HidroAuthError, HidroError
from .const import (
    CONF_ACCOUNTS,
    CONF_IMPORT_STATISTICS,
    CONF_SCAN_INTERVAL,
    CONF_SESSION_TOKEN,
    CONF_SESSION_USER_ID,
    DOMAIN,
    MAX_SCAN_MINUTES,
    MIN_SCAN_MINUTES,
)

CREDENTIALS = vol.Schema(
    {
        vol.Required(CONF_USERNAME): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.EMAIL, autocomplete="username")
        ),
        vol.Required(CONF_PASSWORD): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD, autocomplete="current-password")
        ),
    }
)


def _account_options(accounts: list[HidroAccount]) -> list[selector.SelectOptionDict]:
    return [
        selector.SelectOptionDict(
            value=a.uan, label=f"{a.uan} · {a.address or a.customer_name or ''}".strip(" ·")
        )
        for a in accounts
    ]


class HidroConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._creds: dict[str, Any] = {}
        self._session: dict[str, Any] = {}
        self._accounts: list[HidroAccount] = []

    async def _try_login(self, user_input: dict[str, Any]) -> str | None:
        api = HidroApi(
            async_get_clientsession(self.hass),
            user_input[CONF_USERNAME].strip(),
            user_input[CONF_PASSWORD],
        )
        try:
            await api.async_login()
            self._accounts = await api.async_get_accounts()
        except HidroAuthError:
            return "invalid_auth"
        except HidroError:
            return "cannot_connect"
        if not self._accounts:
            return "no_accounts"
        self._session = {
            CONF_SESSION_USER_ID: api.user_id,
            CONF_SESSION_TOKEN: api.session_token,
        }
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_USERNAME].strip().lower())
            self._abort_if_unique_id_configured()
            if not (err := await self._try_login(user_input)):
                self._creds = {**user_input, CONF_USERNAME: user_input[CONF_USERNAME].strip()}
                if len(self._accounts) == 1:
                    return self._create([self._accounts[0].uan])
                return await self.async_step_accounts()
            errors["base"] = err
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(CREDENTIALS, user_input or {}),
            errors=errors,
        )

    async def async_step_accounts(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None and user_input.get(CONF_ACCOUNTS):
            return self._create(user_input[CONF_ACCOUNTS])
        return self.async_show_form(
            step_id="accounts",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ACCOUNTS, default=[a.uan for a in self._accounts]
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=_account_options(self._accounts), multiple=True
                        )
                    )
                }
            ),
        )

    def _create(self, accounts: list[str]) -> ConfigFlowResult:
        return self.async_create_entry(
            title=f"Hidroelectrica ({self._creds[CONF_USERNAME]})",
            data={**self._creds, **self._session, CONF_ACCOUNTS: accounts},
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            creds = {CONF_USERNAME: entry.data[CONF_USERNAME], **user_input}
            if not (err := await self._try_login(creds)):
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD], **self._session}
                )
            errors["base"] = err
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): CREDENTIALS.schema[CONF_PASSWORD]}),
            description_placeholders={"username": entry.data[CONF_USERNAME]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry) -> HidroOptionsFlow:
        return HidroOptionsFlow()


class HidroOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        entry = self.config_entry
        opts = entry.options
        schema: dict[Any, Any] = {
            vol.Required(
                CONF_SCAN_INTERVAL, default=opts.get(CONF_SCAN_INTERVAL, 60)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=MIN_SCAN_MINUTES, max=MAX_SCAN_MINUTES, step=5,
                    unit_of_measurement="min", mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_IMPORT_STATISTICS, default=opts.get(CONF_IMPORT_STATISTICS, True)
            ): selector.BooleanSelector(),
        }
        coordinator = getattr(entry, "runtime_data", None)
        accounts = await _safe_accounts(coordinator) if coordinator else []
        if accounts and len(accounts) > 1:
            schema[
                vol.Required(
                    CONF_ACCOUNTS,
                    default=opts.get(CONF_ACCOUNTS) or entry.data.get(CONF_ACCOUNTS) or [a.uan for a in accounts],
                )
            ] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=_account_options(accounts), multiple=True)
            )
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))


async def _safe_accounts(coordinator) -> list[HidroAccount]:
    try:
        return await coordinator.api.async_get_accounts()
    except HidroError:
        return list(coordinator.accounts)
