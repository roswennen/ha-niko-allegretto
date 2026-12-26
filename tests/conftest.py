"""Fixtures for the Niko Allegretto integration."""

from collections.abc import Generator
from unittest.mock import patch

import pytest

from custom_components.niko_allegretto.const import DOMAIN
from homeassistant.const import CONF_DEVICE
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from .amplifier import PORT, Amplifier


@pytest.fixture
def zones() -> int:
    """Return the number of zones of the amplifier."""
    return 4


@pytest.fixture
def amplifier(zones: int) -> Generator[Amplifier]:
    """Connect a fake amplifier to every serial port."""
    device = Amplifier(zones)
    client = "custom_components.niko_allegretto.allegretto.client"
    with (
        patch(f"{client}.serialx.create_serial_connection", device.open),
        patch(f"{client}.REPLY_TIMEOUT", 0.02),
    ):
        yield device


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a config entry that is not set up."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Allegretto A44",
        data={CONF_DEVICE: PORT},
        entry_id="01JGALLEGRETTO0000000000A4",
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant, amplifier: Amplifier, entry: MockConfigEntry
) -> MockConfigEntry:
    """Return a config entry that is set up."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    amplifier.commands.clear()
    return entry
