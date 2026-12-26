"""Client for the Allegretto amplifiers."""

import asyncio
from collections.abc import Awaitable, Callable
import logging
from typing import Final, override

import serialx

from .exceptions import (
    AllegrettoCommandError,
    AllegrettoConnectionError,
    AllegrettoError,
    AllegrettoTimeoutError,
)
from .models import AmplifierSettings, AmplifierState, Model, ZoneState
from .protocol import (
    ALL,
    BAUDRATE,
    GAIN_STEP,
    Decoder,
    ParameterReply,
    Reply,
    StatusReply,
    encode,
    tone_to_level,
)

_LOGGER = logging.getLogger(__name__)

CONNECT_TIMEOUT: Final = 10

# A reply takes about 0.1 seconds. The amplifier ignores everything for up to 1.5
# seconds after a command: the longest is when a command wakes it up.
REPLY_TIMEOUT: Final = 0.3
ATTEMPTS: Final = 10
COMMAND_ATTEMPTS: Final = 3

# The amplifier has fewer steps for the volume and the balance than the protocol
# has values, so it can report a value that is one lower or higher
ROUNDING: Final = 1

# The factory default, then every device: not every firmware answers a status
# request that is sent to every device.
ADDRESSES: Final = ((1, 1), (ALL, ALL))


class _Connection(asyncio.Protocol):
    """Match received replies with the request that is waiting for them."""

    def __init__(self) -> None:
        """Initialize the connection."""
        self.closed = False
        self._decoder = Decoder()
        self._waiter: tuple[Callable[[Reply], bool], asyncio.Future[Reply]] | None = (
            None
        )

    @override
    def data_received(self, data: bytes) -> None:
        """Hand a matching reply to the waiting request."""
        for reply in self._decoder.feed(data):
            _LOGGER.debug("Received %s", reply)
            if self._waiter is None:
                continue
            matches, future = self._waiter
            if matches(reply) and not future.done():
                future.set_result(reply)

    @override
    def connection_lost(self, exc: Exception | None) -> None:
        """Fail the waiting request."""
        self.closed = True
        if self._waiter is not None and not (future := self._waiter[1]).done():
            future.set_exception(AllegrettoConnectionError("Connection lost"))

    async def wait_for(self, matches: Callable[[Reply], bool]) -> Reply:
        """Wait for a matching reply."""
        future: asyncio.Future[Reply] = asyncio.get_running_loop().create_future()
        self._waiter = (matches, future)
        try:
            async with asyncio.timeout(REPLY_TIMEOUT):
                return await future
        finally:
            self._waiter = None


class AllegrettoClient:
    """Control an Allegretto A44 or A88 over a serial connection."""

    def __init__(self, url: str) -> None:
        """Initialize the client for a serial port or a serialx URL."""
        self._url = url
        self._transport: asyncio.Transport | None = None
        self._connection: _Connection | None = None
        self._lock = asyncio.Lock()
        self._address, self._group = ADDRESSES[0]
        self.model = Model.A44

    @property
    def connected(self) -> bool:
        """Return whether the serial connection is open."""
        return self._connection is not None and not self._connection.closed

    async def connect(self) -> None:
        """Open the serial connection and identify the amplifier."""
        await self.disconnect()
        connection = _Connection()
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                transport, _ = await serialx.create_serial_connection(
                    asyncio.get_running_loop(),
                    lambda: connection,
                    self._url,
                    baudrate=BAUDRATE,
                )
        except (OSError, ValueError) as err:
            raise AllegrettoConnectionError(
                f"Cannot open the serial port: {err}"
            ) from err
        self._transport, self._connection = transport, connection

        try:
            await self._identify()
        except AllegrettoError:
            await self.disconnect()
            raise

    async def _identify(self) -> None:
        """Find the address and the model of the amplifier."""
        for self._address, self._group in ADDRESSES:
            try:
                await self.read_zone(1)
            except AllegrettoTimeoutError:
                continue
            self.model = Model.A88 if await self._read_parameter("D") else Model.A44
            return
        raise AllegrettoTimeoutError("The amplifier does not answer")

    async def disconnect(self) -> None:
        """Close the serial connection."""
        if self._transport is not None:
            self._transport.close()
        self._transport = None
        self._connection = None

    # Status

    async def read_state(self) -> AmplifierState:
        """Read the state of the amplifier and all its zones."""
        return AmplifierState(
            is_on=await self.read_power(),
            zones={
                zone: await self.read_zone(zone)
                for zone in range(1, self.model.zones + 1)
            },
        )

    async def read_power(self) -> bool:
        """Read whether the amplifier is on or in standby."""
        return bool(await self._read_parameter("C"))

    async def read_zone(self, zone: int) -> ZoneState:
        """Read the state of a zone."""
        reply = await self._request(
            self._encode("STA", zone=zone),
            lambda reply: isinstance(reply, StatusReply) and reply.zone == zone,
        )
        assert isinstance(reply, StatusReply)
        return reply.state

    async def read_settings(self) -> AmplifierSettings:
        """Read the installer settings."""
        return AmplifierSettings(
            gain={
                zone: await self._read_parameter("A", zone) * GAIN_STEP
                for zone in range(1, self.model.zones + 1)
            },
            microphone_gain=await self._read_parameter("9") * GAIN_STEP,
            microphone_volume={
                zone: await self._read_parameter("B", zone)
                for zone in range(1, self.model.zones + 1)
            },
        )

    async def _read_parameter(self, parameter: str, zone: int = 1) -> int:
        """Read a parameter."""
        reply = await self._request(
            self._encode("RPA", zone=zone, subcommand=parameter),
            lambda reply: (
                isinstance(reply, ParameterReply) and reply.parameter == parameter
            ),
        )
        assert isinstance(reply, ParameterReply)
        return reply.value

    # Commands
    #
    # The amplifier does not acknowledge commands, so every change is read back.

    async def set_power(self, on: bool) -> None:
        """Turn the amplifier on, or turn off all zones and go to standby."""

        async def done() -> bool:
            return await self.read_power() is on

        await self._change(self._encode("PWR", subcommand=str(int(on))), done)

    async def set_zone_power(self, zone: int, on: bool) -> None:
        """Turn a zone on or off. Turning a zone on wakes up the amplifier."""
        await self._change_zone(
            zone, "MUT", str(int(not on)), "99", lambda state: state.is_on is on
        )

    async def select_source(self, zone: int, source: int) -> None:
        """Select the source of a zone. This also turns on the zone."""
        await self._change_zone(
            zone, "SRC", "2", f"{source:02d}", lambda state: state.source == source
        )

    async def set_volume(self, zone: int, volume: int) -> None:
        """Set the volume (0 to 99) of a zone that is on."""
        await self._change_zone(
            zone,
            "VOL",
            "2",
            f"{volume:02d}",
            lambda state: abs(state.volume - volume) <= ROUNDING,
        )

    async def set_balance(self, zone: int, balance: int) -> None:
        """Set the balance (0 to 99, centred at 50) of a zone that is on."""
        await self._change_zone(
            zone,
            "BAL",
            "2",
            f"{balance:02d}",
            lambda state: abs(state.balance - balance) <= ROUNDING,
        )

    async def set_treble(self, zone: int, tone: int) -> None:
        """Set the treble (-14 to 14 dB) of a zone that is on."""
        await self._change_zone(
            zone,
            "HIG",
            "2",
            f"{tone_to_level(tone):02d}",
            lambda state: state.treble == tone,
        )

    async def set_bass(self, zone: int, tone: int) -> None:
        """Set the bass (-14 to 14 dB) of a zone that is on."""
        await self._change_zone(
            zone,
            "LOW",
            "2",
            f"{tone_to_level(tone):02d}",
            lambda state: state.bass == tone,
        )

    async def set_microphone_call(self, zones: set[int]) -> None:
        """Play the microphone in these zones only. An empty set ends the call."""

        async def done() -> bool:
            state = await self.read_state()
            return zones == state.zones_in_call

        mask = sum(1 << (zone - 1) for zone in zones)
        await self._change(self._encode("CAL", value=f"{mask:02X}"), done)

    async def set_gain(self, zone: int, gain: int) -> None:
        """Set the gain (0 to 30 dB) of a zone.

        The documentation says that this is the gain of an input. On a real A44
        it changes the zone, whatever source the zone plays.
        """
        await self._change_parameter("A", gain // GAIN_STEP, zone)

    async def set_microphone_gain(self, gain: int) -> None:
        """Set the gain (0 to 30 dB) of the microphone input."""
        await self._change_parameter("9", gain // GAIN_STEP)

    async def set_microphone_volume(self, zone: int, volume: int) -> None:
        """Set the volume (0 to 99) of the microphone in a zone."""
        await self._change_parameter("B", volume, zone)

    async def recall_preset(self, zone: int, preset: int) -> None:
        """Recall a preset (1 to 16) in a zone.

        The contents of a preset cannot be read, so the result is not checked.
        """
        await self._send(
            self._encode("PRS", zone=zone, subcommand="0", value=f"{preset:02d}")
        )

    async def store_preset(self, zone: int, preset: int) -> None:
        """Store the state of a zone in a preset (1 to 16), without a check."""
        await self._send(
            self._encode("PRS", zone=zone, subcommand="1", value=f"{preset:02d}")
        )

    async def _change_zone(
        self,
        zone: int,
        command: str,
        subcommand: str,
        value: str,
        matches: Callable[[ZoneState], bool],
    ) -> None:
        """Change a zone."""

        async def done() -> bool:
            return matches(await self.read_zone(zone))

        await self._change(
            self._encode(command, zone=zone, subcommand=subcommand, value=value), done
        )

    async def _change_parameter(
        self, parameter: str, value: int, zone: int = 1
    ) -> None:
        """Change a parameter."""

        async def done() -> bool:
            return await self._read_parameter(parameter, zone) == value

        await self._change(
            self._encode("SPA", zone=zone, subcommand=parameter, value=f"{value:02d}"),
            done,
        )

    async def _change(
        self, message: bytes, done: Callable[[], Awaitable[bool]]
    ) -> None:
        """Send a command until the amplifier has carried it out."""
        for _ in range(COMMAND_ATTEMPTS):
            await self._send(message)
            if await done():
                return
            _LOGGER.debug("Not carried out: %s", message)
        raise AllegrettoCommandError(f"Not carried out: {message.decode()}")

    # Transport

    def _encode(
        self, command: str, *, zone: int = 9, subcommand: str = "0", value: str = "99"
    ) -> bytes:
        """Encode a command for this amplifier."""
        return encode(
            command,
            address=self._address,
            group=self._group,
            zone=zone,
            subcommand=subcommand,
            value=value,
        )

    def _write(self, message: bytes) -> _Connection:
        """Write a message to the serial port."""
        if self._transport is None or self._connection is None:
            raise AllegrettoConnectionError("Not connected")
        if self._connection.closed:
            raise AllegrettoConnectionError("Connection lost")
        _LOGGER.debug("Sending %s", message)
        self._transport.write(message)
        return self._connection

    async def _send(self, message: bytes) -> None:
        """Send a command and wait until the amplifier is ready for the next one."""
        async with self._lock:
            self._write(message)
            await self._exchange(
                self._encode("RPA", zone=1, subcommand="C"),
                lambda reply: isinstance(reply, ParameterReply),
            )

    async def _request(self, message: bytes, matches: Callable[[Reply], bool]) -> Reply:
        """Send a request and return its reply."""
        async with self._lock:
            return await self._exchange(message, matches)

    async def _exchange(
        self, message: bytes, matches: Callable[[Reply], bool]
    ) -> Reply:
        """Repeat a request until there is a reply."""
        for _ in range(ATTEMPTS):
            try:
                return await self._write(message).wait_for(matches)
            except TimeoutError:
                _LOGGER.debug("No reply to %s", message)
        raise AllegrettoTimeoutError(f"No reply to {message.decode()}")
