"""Coordinator for the Niko Allegretto integration."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import timedelta
import logging
from typing import override

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DEVICE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .allegretto import (
    AllegrettoClient,
    AllegrettoError,
    AmplifierSettings,
    AmplifierState,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# The amplifier does not report changes that are made on its front panel or with
# a remote control. Reading everything takes about half a second at 9600 baud.
UPDATE_INTERVAL = timedelta(seconds=10)

type AllegrettoConfigEntry = ConfigEntry[AllegrettoCoordinator]


class AllegrettoCoordinator(DataUpdateCoordinator[AmplifierState]):
    """Read the amplifier and send commands to it."""

    config_entry: AllegrettoConfigEntry
    settings: AmplifierSettings
    device_id: str

    def __init__(self, hass: HomeAssistant, entry: AllegrettoConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self.client = AllegrettoClient(entry.data[CONF_DEVICE])
        # Keeps a poll from overwriting the result of a command with older data
        self._lock = asyncio.Lock()

    @override
    async def _async_update_data(self) -> AmplifierState:
        """Read the state, and connect first if needed."""
        async with self._lock:
            try:
                if not self.client.connected:
                    await self.client.connect()
                    self.settings = await self.client.read_settings()
                return await self.client.read_state()
            except AllegrettoError as err:
                # Start over with a new connection on the next update
                await self.client.disconnect()
                raise UpdateFailed(
                    translation_domain=DOMAIN,
                    translation_key="update_failed",
                    translation_placeholders={"error": str(err)},
                ) from err

    async def async_command(
        self,
        command: Callable[[AllegrettoClient], Awaitable[None]],
        *zones: int,
    ) -> None:
        """Send a command and read the zones that it changes."""
        async with self._lock:
            try:
                await command(self.client)
                is_on = await self.client.read_power()
                changed = {zone: await self.client.read_zone(zone) for zone in zones}
            except AllegrettoError as err:
                raise _command_failed(err) from err
            self.async_set_updated_data(
                replace(self.data, is_on=is_on, zones=self.data.zones | changed)
            )

    async def async_setting(
        self, command: Callable[[AllegrettoClient], Awaitable[None]]
    ) -> None:
        """Change an installer setting and read the settings."""
        async with self._lock:
            try:
                await command(self.client)
                self.settings = await self.client.read_settings()
            except AllegrettoError as err:
                raise _command_failed(err) from err
        self.async_update_listeners()


def _command_failed(err: AllegrettoError) -> HomeAssistantError:
    """Return the error to show when a command fails."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="command_failed",
        translation_placeholders={"error": str(err)},
    )
