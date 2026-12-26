"""An amplifier that behaves like a real A44 (measured on 26 December 2026)."""

import asyncio
from dataclasses import dataclass
import re
from typing import Any

COMMAND = re.compile(
    r"\*([A-Z]{3}),(\d\d),(\d\d),(\d),([0-9A-D]),([0-9A-F]{2});", re.ASCII
)
PORT = "/dev/ttyUSB0"


@dataclass
class Zone:
    """State of a zone, in the units of the protocol."""

    volume: int = 40
    balance: int = 50
    treble: int = 50
    bass: int = 50
    source: int = 1
    muted: bool = True


class Amplifier(asyncio.Transport):
    """Amplifier at the other end of the serial port."""

    def __init__(self, zones: int = 4) -> None:
        """Initialize the amplifier."""
        super().__init__()
        self.zones = {zone: Zone() for zone in range(1, zones + 1)}
        self.power = False
        self.address = "01"
        self.answers_all = True
        self.silent = False
        self.lose_replies = 0
        self.busy = 0
        self.ignore_commands = 0
        self.open_error: Exception | None = None
        self.is_open = False
        self.commands: list[str] = []
        self.parameters = {
            "9": {1: 15},
            "A": {3: 8},
            "B": dict.fromkeys(self.zones, 79),
        }
        self.presets: dict[int, Zone] = {}
        self._before_call: dict[int, tuple[int, bool]] = {}
        self._protocol: asyncio.Protocol | None = None

    async def open(
        self, loop: asyncio.AbstractEventLoop, factory: Any, url: str, **kwargs: Any
    ) -> tuple[asyncio.Transport, asyncio.Protocol]:
        """Replace serialx.create_serial_connection."""
        assert kwargs == {"baudrate": 9600}
        if self.open_error:
            raise self.open_error
        # The real port is opened exclusively
        assert not self.is_open
        self.is_open = True
        self._protocol = factory()
        return self, self._protocol

    def close(self) -> None:
        """Close the port."""
        self.lose_connection()

    def lose_connection(self, error: Exception | None = None) -> None:
        """Close the port, as when the USB adapter is unplugged."""
        if self.is_open:
            self.is_open = False
            self._protocol.connection_lost(error)

    def write(self, data: bytes) -> None:
        """Receive a command."""
        message = data.decode()
        assert len(message) == 18
        self.commands.append(message)
        match = COMMAND.fullmatch(message)
        assert match, f"The amplifier ignores {message}"
        name, address, group, zone, sub, value = match.groups()
        if self.silent or address != group or address not in (self.address, "99"):
            return
        if self.busy:
            self.busy -= 1
            return
        was_on = self.power
        if name in ("STA", "RPA"):
            if name == "STA" and address == "99" and not self.answers_all:
                return
            if self.lose_replies:
                self.lose_replies -= 1
                return
            reply = self._status(int(zone)) if name == "STA" else self._read(sub, zone)
            asyncio.get_running_loop().call_soon(self.receive, reply)
        elif self.ignore_commands:
            self.ignore_commands -= 1
        else:
            getattr(self, f"_{name.lower()}")(int(zone), sub, value)
            if self.power != was_on:
                # The real amplifier hears nothing for 0.6 to 1.4 seconds
                self.busy = 5

    def receive(self, message: str) -> None:
        """Send bytes to Home Assistant, in two parts."""
        if self.is_open:
            self._protocol.data_received(message[:7].encode())
            self._protocol.data_received(message[7:].encode())

    def _status(self, zone: int) -> str:
        state = self.zones[zone]
        return (
            f"*STR,{zone},{state.volume:02d},{state.balance:02d},{state.treble:02d},"
            f"{state.bass:02d},{state.source},{state.muted:d};"
        )

    def _read(self, sub: str, zone: str) -> str:
        fixed = {"C": int(self.power), "D": int(len(self.zones) == 8)}
        value = fixed.get(sub, self.parameters.get(sub, {}).get(int(zone), 0))
        return f"*PAR,{sub},{value:02d};"

    def _pwr(self, zone: int, sub: str, value: str) -> None:
        self.power = sub == "1"
        if not self.power:
            for state in self.zones.values():
                state.muted = True

    def _mut(self, zone: int, sub: str, value: str) -> None:
        self.zones[zone].muted = sub == "1"
        self.power = self.power or sub == "0"

    def _src(self, zone: int, sub: str, value: str) -> None:
        assert sub == "2"
        self.zones[zone].source = int(value)
        self.zones[zone].muted = False
        self.power = True

    def _level(self, name: str, zone: int, sub: str, value: int) -> None:
        assert sub == "2"
        if not self.zones[zone].muted:
            setattr(self.zones[zone], name, value)

    def _vol(self, zone: int, sub: str, value: str) -> None:
        # 80 steps for 100 values
        self._level("volume", zone, sub, (int(value) * 4 // 5 * 5 + 2) // 4)

    def _bal(self, zone: int, sub: str, value: str) -> None:
        self._level("balance", zone, sub, int(value))

    def _hig(self, zone: int, sub: str, value: str) -> None:
        self._level("treble", zone, sub, int(value))

    def _low(self, zone: int, sub: str, value: str) -> None:
        self._level("bass", zone, sub, int(value))

    def _spa(self, zone: int, sub: str, value: str) -> None:
        self.parameters[sub][zone] = int(value)

    def _prs(self, zone: int, sub: str, value: str) -> None:
        if sub == "1":
            self.presets[int(value)] = Zone(**vars(self.zones[zone]))
        else:
            self.zones[zone] = Zone(**vars(self.presets[int(value)]))
            self.power = True

    def _cal(self, zone: int, sub: str, value: str) -> None:
        mask = int(value, 16)
        for number, state in self.zones.items():
            in_call = state.source == 9
            if mask & 1 << (number - 1):
                if not in_call:
                    self._before_call[number] = (state.source, state.muted)
                state.source, state.muted, self.power = 9, False, True
            elif in_call:
                state.source, state.muted = self._before_call.pop(number)
