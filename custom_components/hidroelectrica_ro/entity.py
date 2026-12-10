"""Shared entity base."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN, MANUFACTURER
from .coordinator import AccountState, HidroCoordinator
from .parser import AccountData


class HidroEntity(CoordinatorEntity[HidroCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: HidroCoordinator, uan: str, key: str) -> None:
        super().__init__(coordinator)
        self.uan = uan
        self._attr_translation_key = key
        self._attr_unique_id = f"{uan}_{key}"
        acc = coordinator.data[uan].account
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uan)},
            name=f"Hidroelectrica {uan}",
            manufacturer=MANUFACTURER,
            model="Loc de consum energie electrică",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://ihidro.ro",
            suggested_area=None,
            serial_number=coordinator.data[uan].data.pod,
        )
        self._address = acc.address

    @property
    def state_obj(self) -> AccountState | None:
        return (self.coordinator.data or {}).get(self.uan)

    @property
    def acc_data(self) -> AccountData:
        st = self.state_obj
        return st.data if st else AccountData()

    @property
    def available(self) -> bool:
        return super().available and self.state_obj is not None
