"""Media players for the zones of a Niko Allegretto amplifier."""

from typing import override

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .allegretto.models import MICROPHONE_SOURCE
from .allegretto.protocol import MAX_LEVEL
from .const import DOMAIN, source_key
from .coordinator import AllegrettoConfigEntry, AllegrettoCoordinator
from .entity import AllegrettoZoneEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AllegrettoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a media player for every zone."""
    coordinator = entry.runtime_data
    async_add_entities(
        AllegrettoMediaPlayer(coordinator, zone) for zone in coordinator.data.zones
    )


class AllegrettoMediaPlayer(AllegrettoZoneEntity, MediaPlayerEntity):
    """A zone of the amplifier.

    The amplifier has one state for a zone that is off and a zone that is muted,
    so there is no separate mute.
    """

    _attr_device_class = MediaPlayerDeviceClass.RECEIVER
    _attr_name = None
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.SELECT_SOURCE
    )
    _attr_translation_key = "zone"
    _attr_volume_step = 5 / MAX_LEVEL

    def __init__(self, coordinator: AllegrettoCoordinator, zone: int) -> None:
        """Initialize the media player."""
        super().__init__(coordinator, zone, "media_player")
        self._attr_source_list = [
            coordinator.config_entry.options.get(source_key(source))
            or source_key(source)
            for source in range(1, coordinator.client.model.sources + 1)
        ]

    @property
    @override
    def state(self) -> MediaPlayerState:
        """Return whether the zone is on."""
        return MediaPlayerState.ON if self.zone_state.is_on else MediaPlayerState.OFF

    @property
    @override
    def volume_level(self) -> float:
        """Return the volume."""
        return self.zone_state.volume / MAX_LEVEL

    @property
    @override
    def source(self) -> str | None:
        """Return the name of the source."""
        source = self.zone_state.source
        if source == MICROPHONE_SOURCE:
            return "microphone"
        if self.source_list is None or source > len(self.source_list):
            return None
        return self.source_list[source - 1]

    @override
    async def async_turn_on(self) -> None:
        """Turn the zone on."""
        await self.coordinator.async_command(
            lambda client: client.set_zone_power(self._zone, True), self._zone
        )

    @override
    async def async_turn_off(self) -> None:
        """Turn the zone off."""
        await self.coordinator.async_command(
            lambda client: client.set_zone_power(self._zone, False), self._zone
        )

    @override
    async def async_set_volume_level(self, volume: float) -> None:
        """Set the volume."""
        self._raise_if_off()
        await self.coordinator.async_command(
            lambda client: client.set_volume(self._zone, round(volume * MAX_LEVEL)),
            self._zone,
        )

    @override
    async def async_select_source(self, source: str) -> None:
        """Select a source. The amplifier also turns the zone on."""
        if self.source_list is None or source not in self.source_list:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_source",
                translation_placeholders={"source": source},
            )
        number = self.source_list.index(source) + 1
        await self.coordinator.async_command(
            lambda client: client.select_source(self._zone, number), self._zone
        )

    async def async_recall_preset(self, preset: int) -> None:
        """Recall a preset in the zone."""
        await self.coordinator.async_command(
            lambda client: client.recall_preset(self._zone, preset), self._zone
        )

    async def async_store_preset(self, preset: int) -> None:
        """Store the state of the zone in a preset."""
        await self.coordinator.async_command(
            lambda client: client.store_preset(self._zone, preset), self._zone
        )
