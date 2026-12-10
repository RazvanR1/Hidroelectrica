"""Buttons: send the index from the number entity, refresh now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import HidroConfigEntry
from .entity import HidroEntity
from .submit import async_submit_reading


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HidroConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[ButtonEntity] = []
    for uan in coordinator.data:
        entities.append(HidroSubmitButton(coordinator, uan))
        entities.append(HidroRefreshButton(coordinator, uan))
    async_add_entities(entities)


class HidroSubmitButton(HidroEntity, ButtonEntity):
    _attr_icon = "mdi:send-circle"

    def __init__(self, coordinator, uan: str) -> None:
        super().__init__(coordinator, uan, "trimite_index")

    async def async_press(self) -> None:
        number_id = er.async_get(self.hass).async_get_entity_id(
            "number", DOMAIN, f"{self.uan}_index_nou"
        )
        state = self.hass.states.get(number_id) if number_id else None
        try:
            value = int(float(state.state))  # type: ignore[union-attr]
        except (AttributeError, TypeError, ValueError) as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="no_index_set"
            ) from err
        await async_submit_reading(self.coordinator, self.uan, value)


class HidroRefreshButton(HidroEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator, uan: str) -> None:
        super().__init__(coordinator, uan, "actualizeaza")

    async def async_press(self) -> None:
        self.coordinator.request_heavy()
        await self.coordinator.async_request_refresh()
