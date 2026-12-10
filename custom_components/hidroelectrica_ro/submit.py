"""Self-reading (autocitire) submission with sanity checks."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from . import parser
from .api import HidroError
from .const import DOMAIN, EVENT_READING_SUBMITTED, REGISTER_CONSUMPTION
from .coordinator import HidroCoordinator

_LOGGER = logging.getLogger(__name__)
MAX_JUMP_KWH = 10000


def _status(resp: dict[str, Any] | None) -> tuple[bool | None, str | None]:
    """(ok, message) from a SEW response; ok is None when we cannot tell."""
    res = parser.result(resp)
    if not isinstance(res, dict):
        return None, None
    status = str(parser.get(res, "Status", "status") or "").lower()
    message = parser.get(res, "Message", "message", "ErrorMessage")
    data = res.get("Data")
    if isinstance(data, dict):
        message = message or parser.get(data, "Message", "ErrorMessage")
    if status in ("success", "1", "true", "ok"):
        return True, message
    if status in ("error", "fail", "failed", "0", "false"):
        return False, message
    return None, message


async def async_submit_reading(
    coordinator: HidroCoordinator, uan: str, value: int, *, dry_run: bool = False
) -> dict[str, Any]:
    state = (coordinator.data or {}).get(uan)
    if state is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="unknown_account",
            translation_placeholders={"account": uan},
        )
    data = state.data
    last = data.last_reading(REGISTER_CONSUMPTION)
    if last and value < last.value:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="index_too_low",
            translation_placeholders={"value": str(value), "last": f"{last.value:.0f}"},
        )
    if last and value - last.value > MAX_JUMP_KWH:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="index_too_high",
            translation_placeholders={"value": str(value), "last": f"{last.value:.0f}"},
        )
    if not dry_run and not (data.window and data.window.is_open):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="window_closed",
            translation_placeholders={
                "start": data.window.start.strftime("%d.%m.%Y") if data.window and data.window.start else "?",
                "end": data.window.end.strftime("%d.%m.%Y") if data.window and data.window.end else "?",
            },
        )
    if not data.meter:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="no_meter"
        )

    previous = next(
        (
            r for r in data.previous_read
            if str(parser.get(r, "registerCat", "Register") or REGISTER_CONSUMPTION)
            == REGISTER_CONSUMPTION
        ),
        data.previous_read[0] if data.previous_read else None,
    )
    api = coordinator.api
    acc = state.account
    result: dict[str, Any] = {"cont": uan, "index": value, "ultimul_index": last.value if last else None}
    try:
        check = await api.async_validate_reading(acc, data.meter, value, REGISTER_CONSUMPTION)
        ok, msg = _status(check)
        result["validare"] = {"ok": ok, "mesaj": msg}
        if ok is False:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="rejected",
                translation_placeholders={"message": msg or "validare respinsă"},
            )
        if dry_run:
            return result
        resp = await api.async_submit_reading(
            acc, data.meter, value, REGISTER_CONSUMPTION, previous, data.pod or ""
        )
    except HidroError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="api_error",
            translation_placeholders={"error": str(err)},
        ) from err
    ok, msg = _status(resp)
    _LOGGER.info("Răspuns trimitere index %s pentru %s: %s", value, uan, resp)
    if ok is False:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="rejected",
            translation_placeholders={"message": msg or "trimitere respinsă"},
        )
    result["trimis"] = True
    result["mesaj"] = msg
    coordinator.hass.bus.async_fire(EVENT_READING_SUBMITTED, {"cont": uan, "index": value})
    coordinator.request_heavy()
    await coordinator.async_request_refresh()
    return result
