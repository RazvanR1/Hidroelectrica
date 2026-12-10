"""Number entity holding the index you are about to send."""

from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HidroConfigEntry
from .entity import HidroEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HidroConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(HidroIndexInput(coordinator, uan) for uan in coordinator.data)


class HidroIndexInput(HidroEntity, RestoreNumber):
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = 9_999_999
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_icon = "mdi:counter"

    def __init__(self, coordinator, uan: str) -> None:
        super().__init__(coordinator, uan, "index_nou")
        self._value: float | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) is not None:
            self._value = last.native_value

    @property
    def native_value(self) -> float | None:
        if self._value is not None:
            return self._value
        reading = self.acc_data.last_reading()
        return reading.value if reading else None

    async def async_set_native_value(self, value: float) -> None:
        self._value = value
        self.async_write_ha_state()
