"""Hidroelectrica România (iHidro) integration."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import HidroApi, HidroAuthError, HidroError
from .const import (
    ATTR_ACCOUNT,
    ATTR_DRY_RUN,
    ATTR_INDEX,
    CONF_ACCOUNTS,
    CONF_SESSION_TOKEN,
    CONF_SESSION_USER_ID,
    DOMAIN,
    SERVICE_REFRESH,
    SERVICE_SUBMIT_READING,
)
from .coordinator import HidroConfigEntry, HidroCoordinator
from .submit import async_submit_reading

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.NUMBER, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SUBMIT_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_INDEX): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional(ATTR_ACCOUNT): cv.string,
        vol.Optional(ATTR_DRY_RUN, default=False): cv.boolean,
    }
)


def _coordinators(hass: HomeAssistant) -> list[HidroCoordinator]:
    return [
        e.runtime_data
        for e in hass.config_entries.async_loaded_entries(DOMAIN)
        if getattr(e, "runtime_data", None)
    ]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register services once for all entries."""

    async def submit(call: ServiceCall) -> ServiceResponse:
        wanted = call.data.get(ATTR_ACCOUNT)
        matches = [
            (c, uan)
            for c in _coordinators(hass)
            for uan in (c.data or {})
            if wanted in (None, uan)
        ]
        if not matches:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="unknown_account",
                translation_placeholders={"account": wanted or "-"},
            )
        if len(matches) > 1:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="pick_account"
            )
        coordinator, uan = matches[0]
        return await async_submit_reading(
            coordinator, uan, call.data[ATTR_INDEX], dry_run=call.data[ATTR_DRY_RUN]
        )

    async def refresh(call: ServiceCall) -> None:
        for coordinator in _coordinators(hass):
            coordinator.request_heavy()
            await coordinator.async_request_refresh()

    hass.services.async_register(
        DOMAIN, SERVICE_SUBMIT_READING, submit, schema=SUBMIT_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(DOMAIN, SERVICE_REFRESH, refresh)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HidroConfigEntry) -> bool:
    api = HidroApi(
        async_get_clientsession(hass),
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        entry.data.get(CONF_SESSION_USER_ID),
        entry.data.get(CONF_SESSION_TOKEN),
    )
    try:
        accounts = await api.async_get_accounts()
    except HidroAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except HidroError as err:
        raise ConfigEntryNotReady(str(err)) from err

    selected = entry.options.get(CONF_ACCOUNTS) or entry.data.get(CONF_ACCOUNTS)
    if selected:
        accounts = [a for a in accounts if a.uan in selected] or accounts

    coordinator = HidroCoordinator(hass, entry, api, accounts)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HidroConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
