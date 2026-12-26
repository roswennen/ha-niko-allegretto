"""Switches for the Niko Allegretto integration."""

from typing import Any, override

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AllegrettoConfigEntry, AllegrettoCoordinator
from .entity import AllegrettoEntity, AllegrettoZoneEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AllegrettoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AllegrettoPowerSwitch(coordinator),
            *(
                AllegrettoMicrophoneSwitch(coordinator, zone)
                for zone in coordinator.data.zones
            ),
        ]
    )


class AllegrettoPowerSwitch(AllegrettoEntity, SwitchEntity):
    """The power of the amplifier. Turning it off turns off every zone."""

    _attr_translation_key = "power"

    def __init__(self, coordinator: AllegrettoCoordinator) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, "power")

    @property
    @override
    def is_on(self) -> bool:
        """Return whether the amplifier is on."""
        return self.coordinator.data.is_on

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the amplifier on."""
        await self._async_set_power(True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off all zones and put the amplifier in standby."""
        await self._async_set_power(False)

    async def _async_set_power(self, on: bool) -> None:
        """Change the power."""
        await self.coordinator.async_command(
            lambda client: client.set_power(on), *self.coordinator.data.zones
        )


class AllegrettoMicrophoneSwitch(AllegrettoZoneEntity, SwitchEntity):
    """Plays the microphone in a zone.

    The amplifier returns to the previous state of the zone after the call.
    """

    _attr_entity_registry_enabled_default = False
    _attr_translation_key = "microphone_call"

    def __init__(self, coordinator: AllegrettoCoordinator, zone: int) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, zone, "microphone_call")

    @property
    @override
    def is_on(self) -> bool:
        """Return whether the zone plays the microphone."""
        return self._zone in self.coordinator.data.zones_in_call

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start the microphone call in this zone."""
        await self._async_call(self.coordinator.data.zones_in_call | {self._zone})

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """End the microphone call in this zone."""
        await self._async_call(self.coordinator.data.zones_in_call - {self._zone})

    async def _async_call(self, zones: set[int]) -> None:
        """Set the zones of the call, which is one setting for all zones."""
        await self.coordinator.async_command(
            lambda client: client.set_microphone_call(zones),
            *self.coordinator.data.zones,
        )
