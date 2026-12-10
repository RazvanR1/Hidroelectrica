"""Diagnostics: parsed values plus redacted raw responses (for debugging the API)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import CONF_SESSION_TOKEN, CONF_SESSION_USER_ID
from .coordinator import HidroConfigEntry

TO_REDACT = {
    CONF_PASSWORD, CONF_USERNAME, CONF_SESSION_TOKEN, CONF_SESSION_USER_ID,
    "UserID", "UserId", "SessionToken", "Address", "address", "CustomerName",
    "FirstName", "LastName", "Name", "EmailID", "Email", "Mobile", "MobilePhone",
    "PhoneNumber", "distCustomer", "CNP", "Street", "City", "FullName",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HidroConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    accounts = {}
    for uan, state in (coordinator.data or {}).items():
        accounts[uan[-4:]] = {
            "errors": state.errors,
            "parsed": async_redact_data(asdict(state.data), TO_REDACT),
            "raw": async_redact_data(state.raw, TO_REDACT),
        }
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "last_update_success": coordinator.last_update_success,
        "accounts": accounts,
    }
