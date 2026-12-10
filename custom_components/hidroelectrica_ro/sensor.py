"""Sensors: numeric money/energy values plus dates, all usable in automations."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MONTHS_RO, REGISTER_CONSUMPTION, REGISTER_PRODUCTION
from .coordinator import HidroConfigEntry
from .entity import HidroEntity
from .parser import AccountData

RON = "RON"


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _days_until(d: date | None) -> int | None:
    return (d - date.today()).days if d else None


@dataclass(frozen=True, kw_only=True)
class HidroSensorDescription(SensorEntityDescription):
    value: Callable[[AccountData], Any]
    attrs: Callable[[AccountData], dict[str, Any]] | None = None
    exists: Callable[[AccountData], bool] = lambda d: True


def _balance_attrs(d: AccountData) -> dict[str, Any]:
    return {
        "scadenta": _iso(d.balance_due),
        "zile_pana_la_scadenta": _days_until(d.balance_due),
        "restant": d.overdue_amount > 0,
        "referinta_factura": d.current_invoice_ref,
    }


def _invoice_attrs(d: AccountData) -> dict[str, Any]:
    inv = d.last_invoice
    if not inv:
        return {}
    return {
        "numar": inv.number,
        "data_emiterii": _iso(inv.issued),
        "scadenta": _iso(inv.due),
        "tip": inv.kind,
        "facturi": [i.as_dict() for i in d.invoices[-24:]],
    }


def _index_attrs(d: AccountData) -> dict[str, Any]:
    last, prev = d.last_reading(), d.previous_reading()
    return {
        "data_citirii": _iso(last.when) if last else None,
        "tip_citire": last.kind if last else None,
        "serie_contor": d.meter,
        "index_anterior": prev.value if prev else None,
        "data_index_anterior": _iso(prev.when) if prev else None,
        "istoric": [r.as_dict() for r in d.readings if r.register == REGISTER_CONSUMPTION][-24:],
    }


def _usage_attrs(d: AccountData) -> dict[str, Any]:
    last = d.last_month_usage
    out: dict[str, Any] = {}
    if last:
        out["luna"] = f"{MONTHS_RO[last.month.month - 1]} {last.month.year}"
        out["cost"] = last.cost
        out["perioada_facturare"] = last.period
        out["zile"] = last.days
        if last.days:
            out["medie_zilnica_kwh"] = round(last.kwh / last.days, 2)
    out["lunar"] = [u.as_dict() for u in d.usage[-24:]]
    return out


def _payments_attrs(d: AccountData) -> dict[str, Any]:
    year = date.today().year
    items = [p for p in d.payments if p.paid and p.paid.year == year]
    return {
        "numar_plati": len(items),
        "ultima_plata": items[-1].as_dict() if items else None,
        "plati": [p.as_dict() for p in items],
    }


def _contract_attrs(d: AccountData) -> dict[str, Any]:
    prev = d.previous_read[0] if d.previous_read else {}
    from .parser import get

    return {
        "pod": d.pod,
        "instalatie": d.installation,
        "cod_partener": d.partner,
        "serie_contor": d.meter,
        "prosumator": d.prosumer,
        "distribuitor": get(prev, "distributor", "Distributor"),
        "interval_citire": get(prev, "meterInterval", "MeterInterval"),
        "contract_distributie": get(prev, "distContract"),
        "data_contract_distributie": get(prev, "distContractDate"),
    }


SENSORS: tuple[HidroSensorDescription, ...] = (
    HidroSensorDescription(
        key="sold",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=RON,
        suggested_display_precision=2,
        value=lambda d: d.balance,
        attrs=_balance_attrs,
    ),
    HidroSensorDescription(
        key="restanta",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=RON,
        suggested_display_precision=2,
        value=lambda d: d.overdue_amount if d.balance is not None else None,
    ),
    HidroSensorDescription(
        key="scadenta",
        device_class=SensorDeviceClass.DATE,
        value=lambda d: d.balance_due if d.balance and d.balance > 0 else None,
        attrs=lambda d: {"zile_ramase": _days_until(d.balance_due)},
    ),
    HidroSensorDescription(
        key="ultima_factura",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=RON,
        suggested_display_precision=2,
        value=lambda d: d.last_invoice.amount if d.last_invoice else None,
        attrs=_invoice_attrs,
        exists=lambda d: bool(d.invoices),
    ),
    HidroSensorDescription(
        key="index",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=0,
        value=lambda d: (r.value if (r := d.last_reading()) else None),
        attrs=_index_attrs,
    ),
    HidroSensorDescription(
        key="index_productie",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=0,
        value=lambda d: (r.value if (r := d.last_reading(REGISTER_PRODUCTION)) else None),
        exists=lambda d: d.prosumer,
    ),
    HidroSensorDescription(
        key="data_ultimei_citiri",
        device_class=SensorDeviceClass.DATE,
        value=lambda d: (r.when if (r := d.last_reading()) else None),
    ),
    HidroSensorDescription(
        key="consum_luna",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=0,
        value=lambda d: d.last_month_usage.kwh if d.last_month_usage else None,
        attrs=_usage_attrs,
    ),
    HidroSensorDescription(
        key="consum_an",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=0,
        value=lambda d: d.usage_for_year(date.today().year),
    ),
    HidroSensorDescription(
        key="plati_an",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=RON,
        suggested_display_precision=2,
        value=lambda d: d.payments_for_year(date.today().year) or (0.0 if d.payments else None),
        attrs=_payments_attrs,
    ),
    HidroSensorDescription(
        key="fereastra_inceput",
        device_class=SensorDeviceClass.DATE,
        value=lambda d: d.window.start if d.window else None,
    ),
    HidroSensorDescription(
        key="fereastra_sfarsit",
        device_class=SensorDeviceClass.DATE,
        value=lambda d: d.window.end if d.window else None,
    ),
    HidroSensorDescription(
        key="contract",
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda d: d.pod,
        attrs=_contract_attrs,
    ),
)

_UNRECORDED = frozenset({"facturi", "istoric", "lunar", "plati"})


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HidroConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        HidroSensor(coordinator, uan, desc)
        for uan, state in coordinator.data.items()
        for desc in SENSORS
        if desc.exists(state.data)
    )


class HidroSensor(HidroEntity, SensorEntity):
    entity_description: HidroSensorDescription
    _unrecorded_attributes = _UNRECORDED

    def __init__(self, coordinator, uan: str, desc: HidroSensorDescription) -> None:
        super().__init__(coordinator, uan, desc.key)
        self.entity_description = desc

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.acc_data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs
        return fn(self.acc_data) if fn else None
