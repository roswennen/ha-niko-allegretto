"""Tests for the protocol."""

import pytest

from custom_components.niko_allegretto.allegretto import ZoneState
from custom_components.niko_allegretto.allegretto.protocol import (
    Decoder,
    ParameterReply,
    StatusReply,
    encode,
    level_to_tone,
    tone_to_level,
)


def test_encode() -> None:
    """Unused fields hold digits, and a command has 18 characters."""
    command = encode("VOL", address=1, group=1, zone=2, subcommand="2", value="59")
    assert command == b"*VOL,01,01,2,2,59;"
    assert encode("PWR", address=99, group=99) == b"*PWR,99,99,9,0,99;"


@pytest.mark.parametrize(
    ("level", "tone"),
    [(0, -14), (35, -4), (42, -2), (50, 0), (57, 2), (64, 4), (99, 14)],
)
def test_tone(level: int, tone: int) -> None:
    """The levels are those that the amplifier reports."""
    assert level_to_tone(level) == tone
    assert tone_to_level(tone) == level


def test_every_tone_survives_a_round_trip() -> None:
    """Setting a tone shows the same tone."""
    for tone in range(-14, 15, 2):
        assert level_to_tone(tone_to_level(tone)) == tone


def test_decode() -> None:
    """Replies are found in noise, in parts and next to each other."""
    decoder = Decoder()
    assert decoder.feed(b"\xff\x00;*STR,3,65,50,5") == []
    assert decoder.feed(b"7,42,1,1;*PAR,C,01;*ST") == [
        StatusReply(3, ZoneState(False, 1, 65, 50, 2, -2)),
        ParameterReply("C", 1),
    ]
    assert decoder.feed(b"*PAR,D,00;*PAR,Z,00;*VOL,01,01,4,2,00;") == [
        ParameterReply("D", 0)
    ]


def test_buffer_is_limited() -> None:
    """A line without end character does not fill the memory."""
    decoder = Decoder()
    decoder.feed(b"x" * 10_000)
    assert len(decoder._buffer) == 256
    assert decoder.feed(b"*PAR,C,00;") == [ParameterReply("C", 0)]
