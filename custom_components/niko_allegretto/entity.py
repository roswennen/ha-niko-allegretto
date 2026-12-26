"""Base entities for the Niko Allegretto integration."""

from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .allegretto import ZoneState
from .const import DOMAIN
from .coordinator import AllegrettoCoordinator


class AllegrettoEntity(CoordinatorEntity[AllegrettoCoordinator]):
    """Entity of the amplifier."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AllegrettoCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)})


class AllegrettoZoneEntity(CoordinatorEntity[AllegrettoCoordinator]):
    """Entity of a zone."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AllegrettoCoordinator, zone: int, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._zone = zone
        zone_id = f"{coordinator.config_entry.entry_id}_zone_{zone}"
        self._attr_unique_id = f"{zone_id}_{key}"
        self._attr_device_info = ChildDeviceInfo(
            identifiers={(DOMAIN, zone_id)},
            parent_device_id=coordinator.device_id,
            translation_key="zone",
            translation_placeholders={"zone": str(zone)},
        )

    @property
    def zone_state(self) -> ZoneState:
        """Return the state of the zone."""
        return self.coordinator.data.zones[self._zone]

    def _raise_if_off(self) -> None:
        """Raise an error if the zone is off.

        The amplifier ignores volume, tone and balance commands for such a zone.
        """
        if not self.zone_state.is_on:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="zone_off",
                translation_placeholders={"zone": str(self._zone)},
            )
