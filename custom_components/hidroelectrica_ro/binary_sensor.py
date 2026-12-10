"""Binary sensors: reading window open, overdue bill."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HidroConfigEntry
from .entity import HidroEntity
from .parser import AccountData


@dataclass(frozen=True, kw_only=True)
class HidroBinaryDescription(BinarySensorEntityDescription):
    value: Callable[[AccountData], bool | None]
    attrs: Callable[[AccountData], dict[str, Any]] | None = None


def _window_attrs(d: AccountData) -> dict[str, Any]:
    w = d.window
    if not w:
        return {}
    today = date.today()
    return {
        "inceput": w.start.isoformat() if w.start else None,
        "sfarsit": w.end.isoformat() if w.end else None,
        "zile_ramase": (w.end - today).days if w.is_open and w.end else None,
        "zile_pana_la_deschidere": (w.start - today).days if not w.is_open and w.start and w.start >= today else None,
        "ultima_zi": bool(w.is_open and w.end == today),
    }


BINARY_SENSORS = (
    HidroBinaryDescription(
        key="fereastra_citire",
        value=lambda d: d.window.is_open if d.window else None,
        attrs=_window_attrs,
    ),
    HidroBinaryDescription(
        key="factura_restanta",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value=lambda d: d.overdue_amount > 0 if d.balance is not None else None,
        attrs=lambda d: {"suma_restanta": d.overdue_amount, "scadenta": d.balance_due.isoformat() if d.balance_due else None},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HidroConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        HidroBinary(coordinator, uan, desc)
        for uan in coordinator.data
        for desc in BINARY_SENSORS
    )


class HidroBinary(HidroEntity, BinarySensorEntity):
    entity_description: HidroBinaryDescription

    def __init__(self, coordinator, uan: str, desc: HidroBinaryDescription) -> None:
        super().__init__(coordinator, uan, desc.key)
        self.entity_description = desc

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value(self.acc_data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs
        return fn(self.acc_data) if fn else None
