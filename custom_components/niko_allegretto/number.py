"""Numbers for the Niko Allegretto integration."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import override

from homeassistant.components.number import NumberEntity, NumberEntityDescription
from homeassistant.const import EntityCategory, UnitOfSoundPressure
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .allegretto import AllegrettoClient, AmplifierSettings, ZoneState
from .allegretto.protocol import (
    BALANCE_CENTER,
    GAIN_STEP,
    MAX_GAIN,
    MAX_LEVEL,
    MAX_TONE,
)
from .coordinator import AllegrettoConfigEntry, AllegrettoCoordinator
from .entity import AllegrettoEntity, AllegrettoZoneEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class ZoneNumberDescription(NumberEntityDescription):
    """Describes a number that belongs to the state of a zone."""

    value_fn: Callable[[ZoneState], int]
    set_fn: Callable[[AllegrettoClient, int, int], Awaitable[None]]


@dataclass(frozen=True, kw_only=True)
class SettingDescription(NumberEntityDescription):
    """Describes a number that is an installer setting."""

    value_fn: Callable[[AmplifierSettings], int]
    set_fn: Callable[[AllegrettoClient, int], Awaitable[None]]


ZONE_NUMBERS = (
    ZoneNumberDescription(
        key="bass",
        translation_key="bass",
        entity_category=EntityCategory.CONFIG,
        native_min_value=-MAX_TONE,
        native_max_value=MAX_TONE,
        native_step=2,
        native_unit_of_measurement=UnitOfSoundPressure.DECIBEL,
        value_fn=lambda zone: zone.bass,
        set_fn=lambda client, zone, value: client.set_bass(zone, value),
    ),
    ZoneNumberDescription(
        key="treble",
        translation_key="treble",
        entity_category=EntityCategory.CONFIG,
        native_min_value=-MAX_TONE,
        native_max_value=MAX_TONE,
        native_step=2,
        native_unit_of_measurement=UnitOfSoundPressure.DECIBEL,
        value_fn=lambda zone: zone.treble,
        set_fn=lambda client, zone, value: client.set_treble(zone, value),
    ),
    ZoneNumberDescription(
        key="balance",
        translation_key="balance",
        entity_category=EntityCategory.CONFIG,
        native_min_value=-BALANCE_CENTER,
        native_max_value=MAX_LEVEL - BALANCE_CENTER,
        native_step=1,
        value_fn=lambda zone: zone.balance - BALANCE_CENTER,
        set_fn=lambda client, zone, value: client.set_balance(
            zone, value + BALANCE_CENTER
        ),
    ),
)


def _gain_description(
    key: str,
    value_fn: Callable[[AmplifierSettings], int],
    set_fn: Callable[[AllegrettoClient, int], Awaitable[None]],
    placeholders: dict[str, str] | None = None,
) -> SettingDescription:
    """Describe the gain of an input."""
    return SettingDescription(
        key=key,
        translation_key="input_gain" if placeholders else key,
        translation_placeholders=placeholders,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        native_min_value=0,
        native_max_value=MAX_GAIN,
        native_step=GAIN_STEP,
        native_unit_of_measurement=UnitOfSoundPressure.DECIBEL,
        value_fn=value_fn,
        set_fn=set_fn,
    )


MICROPHONE_GAIN = _gain_description(
    "microphone_gain",
    lambda settings: settings.microphone_gain,
    lambda client, value: client.set_microphone_gain(value),
)


def _input_gain(source: int) -> SettingDescription:
    """Describe the gain of a line input."""
    return _gain_description(
        f"input_gain_{source}",
        lambda settings: settings.input_gain[source],
        lambda client, value: client.set_input_gain(source, value),
        {"source": str(source)},
    )


def _microphone_volume(zone: int) -> SettingDescription:
    """Describe the volume of the microphone in a zone."""
    return SettingDescription(
        key="microphone_volume",
        translation_key="microphone_volume",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        native_min_value=0,
        native_max_value=MAX_LEVEL,
        native_step=1,
        value_fn=lambda settings: settings.microphone_volume[zone],
        set_fn=lambda client, value: client.set_microphone_volume(zone, value),
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AllegrettoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers."""
    coordinator = entry.runtime_data
    entities: list[NumberEntity] = [
        AllegrettoSetting(coordinator, description)
        for description in (
            *map(_input_gain, coordinator.settings.input_gain),
            MICROPHONE_GAIN,
        )
    ]
    for zone in coordinator.data.zones:
        entities.extend(
            AllegrettoZoneNumber(coordinator, zone, description)
            for description in ZONE_NUMBERS
        )
        entities.append(
            AllegrettoZoneSetting(coordinator, zone, _microphone_volume(zone))
        )
    async_add_entities(entities)


class AllegrettoZoneNumber(AllegrettoZoneEntity, NumberEntity):
    """A tone or balance control of a zone."""

    entity_description: ZoneNumberDescription

    def __init__(
        self,
        coordinator: AllegrettoCoordinator,
        zone: int,
        description: ZoneNumberDescription,
    ) -> None:
        """Initialize the number."""
        super().__init__(coordinator, zone, description.key)
        self.entity_description = description

    @property
    @override
    def native_value(self) -> int:
        """Return the value."""
        return self.entity_description.value_fn(self.zone_state)

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the value."""
        self._raise_if_off()
        await self.coordinator.async_command(
            lambda client: self.entity_description.set_fn(
                client, self._zone, int(value)
            ),
            self._zone,
        )


class _SettingMixin(NumberEntity):
    """A number that reads and changes an installer setting."""

    coordinator: AllegrettoCoordinator
    entity_description: SettingDescription

    @property
    @override
    def native_value(self) -> int:
        """Return the value."""
        return self.entity_description.value_fn(self.coordinator.settings)

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the value."""
        await self.coordinator.async_setting(
            lambda client: self.entity_description.set_fn(client, int(value))
        )


class AllegrettoSetting(AllegrettoEntity, _SettingMixin):
    """An installer setting of the amplifier."""

    def __init__(
        self, coordinator: AllegrettoCoordinator, description: SettingDescription
    ) -> None:
        """Initialize the number."""
        super().__init__(coordinator, description.key)
        self.entity_description = description


class AllegrettoZoneSetting(AllegrettoZoneEntity, _SettingMixin):
    """An installer setting of a zone."""

    def __init__(
        self,
        coordinator: AllegrettoCoordinator,
        zone: int,
        description: SettingDescription,
    ) -> None:
        """Initialize the number."""
        super().__init__(coordinator, zone, description.key)
        self.entity_description = description
