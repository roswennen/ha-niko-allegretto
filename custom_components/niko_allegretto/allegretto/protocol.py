"""Encoding and decoding of the Allegretto serial protocol.

A command always has 18 characters: ``*ccc,xx,yy,z,a,bb;``. The documentation
marks unused fields with ``*``. The amplifier takes that character for the start
of a new command and ignores the message, so unused fields hold a digit here.
"""

from dataclasses import dataclass
import re
from typing import Final

from .models import ZoneState

BAUDRATE: Final = 9600

ALL: Final = 99
ALL_ZONES: Final = 9

MAX_LEVEL: Final = 99
BALANCE_CENTER: Final = 50
MAX_TONE: Final = 14
GAIN_STEP: Final = 2
MAX_GAIN: Final = 30
MAX_PRESET: Final = 16

_TONE_STEPS: Final = 14
_MAX_BUFFER: Final = 256

_STATUS = re.compile(r"\*STR,([1-8]),(\d\d),(\d\d),(\d\d),(\d\d),([1-9]),([01])")
_PARAMETER = re.compile(r"\*PAR,([0-9A-D]),(\d\d)")


@dataclass(frozen=True, slots=True)
class StatusReply:
    """Answer to a status request of a zone."""

    zone: int
    state: ZoneState


@dataclass(frozen=True, slots=True)
class ParameterReply:
    """Answer to a parameter request."""

    parameter: str
    value: int


type Reply = StatusReply | ParameterReply


def encode(
    command: str,
    *,
    address: int,
    group: int,
    zone: int = ALL_ZONES,
    subcommand: str = "0",
    value: str = "99",
) -> bytes:
    """Encode a command."""
    return (
        f"*{command},{address:02d},{group:02d},{zone:d},{subcommand},{value};"
    ).encode("ascii")


def level_to_tone(level: int) -> int:
    """Convert a treble or bass level (0 to 99) to decibels."""
    return round(level * _TONE_STEPS / 100) * 2 - MAX_TONE


def tone_to_level(tone: int) -> int:
    """Convert decibels to a treble or bass level (0 to 99)."""
    return min(MAX_LEVEL, (tone + MAX_TONE) // 2 * 100 // _TONE_STEPS)


def _decode(message: str) -> Reply | None:
    """Decode one message, without its end character."""
    # Anything in front of the last start character is an incomplete message.
    message = message[max(message.rfind("*"), 0) :]
    if match := _STATUS.fullmatch(message):
        zone, volume, balance, treble, bass, source, mute = map(int, match.groups())
        return StatusReply(
            zone,
            ZoneState(
                is_on=not mute,
                source=source,
                volume=volume,
                balance=balance,
                treble=level_to_tone(treble),
                bass=level_to_tone(bass),
            ),
        )
    if match := _PARAMETER.fullmatch(message):
        return ParameterReply(match[1], int(match[2]))
    return None


class Decoder:
    """Turn received bytes into replies."""

    def __init__(self) -> None:
        """Start with an empty buffer."""
        self._buffer = ""

    def feed(self, data: bytes) -> list[Reply]:
        """Add received bytes and return the replies they complete."""
        *messages, rest = (self._buffer + data.decode("ascii", "replace")).split(";")
        self._buffer = rest[-_MAX_BUFFER:]
        return [reply for message in messages if (reply := _decode(message))]
