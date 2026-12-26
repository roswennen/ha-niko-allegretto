"""State of an Allegretto amplifier."""

from dataclasses import dataclass
from enum import Enum
from typing import Final

MICROPHONE_SOURCE: Final = 9


class Model(Enum):
    """Models that speak the Allegretto protocol."""

    A44 = ("A44", 4)
    A88 = ("A88", 8)

    def __init__(self, label: str, size: int) -> None:
        """Set the name of the model and its number of zones and inputs."""
        self.label = label
        self.zones = size
        self.sources = size


@dataclass(frozen=True, slots=True)
class ZoneState:
    """State of one zone, in the units of the amplifier.

    The volume runs from 0 to 99. The balance runs from 0 to 99 and is centred
    at 50. Treble and bass are in decibels.
    """

    is_on: bool
    source: int
    volume: int
    balance: int
    treble: int
    bass: int


@dataclass(frozen=True, slots=True)
class AmplifierState:
    """State of the amplifier and its zones."""

    is_on: bool
    zones: dict[int, ZoneState]

    @property
    def zones_in_call(self) -> set[int]:
        """Return the zones that play the microphone."""
        return {
            zone
            for zone, state in self.zones.items()
            if state.is_on and state.source == MICROPHONE_SOURCE
        }


@dataclass(frozen=True, slots=True)
class AmplifierSettings:
    """Installer settings, which only change over the serial connection."""

    input_gain: dict[int, int]
    microphone_gain: int
    microphone_volume: dict[int, int]
