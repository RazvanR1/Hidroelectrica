"""Diagnostics: parsed values plus redacted raw responses (for debugging the API)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import REDACTED
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import CONF_ACCOUNTS, CONF_SESSION_TOKEN, CONF_SESSION_USER_ID
from .coordinator import HidroConfigEntry

# Compared without upper/lower case: iHidro writes the same field in several ways.
TO_REDACT = {
    key.lower()
    for key in (
        # login
        CONF_PASSWORD, CONF_USERNAME, CONF_SESSION_TOKEN, CONF_SESSION_USER_ID,
        "UserID", "SessionToken",
        # person and address
        "Address", "CustomerName", "FirstName", "LastName", "FullName", "Name", "CNP",
        "Email", "EmailID", "Mobile", "MobilePhone", "PhoneNumber", "Street", "City",
        # contract, consumption place, meter and invoice numbers
        "UtilityAccountNumber", "AccountNumber", "accountID", "BPNumber", "CustomerNumber",
        "partner", "distCustomer", "distContract", "Installation", "InstallationNumber",
        "POD", "podValue", "Meter", "MeterNumber", "MeterNo", "SerialNumber", "CounterSeries",
        "number", "InvoiceNumber", "invoiceId", "invoiceNo", "exbel", "current_invoice_ref",
    )
}


def _redact(data: Any) -> Any:
    if isinstance(data, dict):
        return {
            key: REDACTED
            if value not in (None, "") and str(key).lower() in TO_REDACT and not isinstance(value, (dict, list))
            else _redact(value)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [_redact(item) for item in data]
    return data


def _entry(data: Any) -> dict[str, Any]:
    """Entry data or options; of the account numbers only the last 4 digits."""
    out = _redact(dict(data))
    if CONF_ACCOUNTS in out:
        out[CONF_ACCOUNTS] = [str(uan)[-4:] for uan in out[CONF_ACCOUNTS] or []]
    return out


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HidroConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    accounts = {}
    for uan, state in (coordinator.data or {}).items():
        accounts[uan[-4:]] = {
            "errors": state.errors,
            "parsed": _redact(asdict(state.data)),
            "raw": _redact(state.raw),
        }
    return {
        "entry": _entry(entry.data),
        "options": _entry(entry.options),
        "last_update_success": coordinator.last_update_success,
        "accounts": accounts,
    }
