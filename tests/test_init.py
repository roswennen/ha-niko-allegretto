"""Tests for the setup and the coordinator."""

from datetime import timedelta

import pytest

from custom_components.niko_allegretto.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator

from .amplifier import Amplifier

ZONE = "media_player.allegretto_a44_zone_1"


async def _poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_load_and_unload(
    hass: HomeAssistant, amplifier: Amplifier, loaded_entry: MockConfigEntry
) -> None:
    """Close the port when the entry is unloaded."""
    assert loaded_entry.state is ConfigEntryState.LOADED
    assert amplifier.is_open
    assert await hass.config_entries.async_unload(loaded_entry.entry_id)
    assert loaded_entry.state is ConfigEntryState.NOT_LOADED
    assert not amplifier.is_open


async def test_devices(hass: HomeAssistant, loaded_entry: MockConfigEntry) -> None:
    """The zones are parts of the amplifier."""
    registry = dr.async_get(hass)
    amplifier = registry.async_get(loaded_entry.runtime_data.device_id)
    assert (amplifier.manufacturer, amplifier.model) == ("Niko", "Allegretto A44")
    zone = registry.async_get_child_device_by_identifier(
        (DOMAIN, f"{loaded_entry.entry_id}_zone_4"), loaded_entry.entry_id
    )
    assert zone.name == "Zone 4"
    assert zone.parent_device_id == amplifier.id


@pytest.mark.parametrize("silent", [True, False])
async def test_not_ready(
    hass: HomeAssistant, amplifier: Amplifier, entry: MockConfigEntry, silent: bool
) -> None:
    """Retry the setup, and do not keep the port open."""
    amplifier.silent = silent
    amplifier.open_error = None if silent else OSError("no such port")
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not amplifier.is_open


async def test_address(
    hass: HomeAssistant, amplifier: Amplifier, entry: MockConfigEntry
) -> None:
    """Send to every device if the default address does not answer."""
    amplifier.address = "07"
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert amplifier.commands[-1] == "*STA,99,99,4,0,99;"


async def test_a_lost_reply_is_no_problem(
    hass: HomeAssistant,
    amplifier: Amplifier,
    loaded_entry: MockConfigEntry,
) -> None:
    """Ask again when a reply is lost, and ignore replies to other requests."""
    amplifier.receive("*PAR,C,01;")
    amplifier.lose_replies = 2
    await _poll(hass)
    assert hass.states.get(ZONE).state == "off"


@pytest.mark.parametrize("unplugged", [True, False])
async def test_reconnect(
    hass: HomeAssistant,
    amplifier: Amplifier,
    loaded_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
    unplugged: bool,
) -> None:
    """Become unavailable, log it once and recover."""
    if unplugged:
        amplifier.lose_connection(OSError("unplugged"))
        amplifier.open_error = OSError("no such port")
    else:
        amplifier.silent = True
    caplog.clear()
    await _poll(hass)
    await _poll(hass)
    assert hass.states.get(ZONE).state == "unavailable"
    errors = [record for record in caplog.records if record.levelname == "ERROR"]
    assert len(errors) == 1
    assert "Failed to read the amplifier" in errors[0].getMessage()

    amplifier.open_error = None
    amplifier.silent = False
    amplifier.zones[1].muted = False
    await _poll(hass)
    assert hass.states.get(ZONE).state == "on"


async def test_connection_lost_during_a_request(
    hass: HomeAssistant,
    amplifier: Amplifier,
    loaded_entry: MockConfigEntry,
) -> None:
    """Fail the request at once."""
    amplifier.receive = lambda message: amplifier.lose_connection()
    await _poll(hass)
    assert hass.states.get(ZONE).state == "unavailable"


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    loaded_entry: MockConfigEntry,
) -> None:
    """Do not show the port, which can hold a serial number."""
    diagnostics = await get_diagnostics_for_config_entry(
        hass, hass_client, loaded_entry
    )
    assert diagnostics["data"] == {"device": "**REDACTED**"}
    assert diagnostics["model"] == "A44"
    assert diagnostics["state"]["zones"]["1"]["volume"] == 40
    assert diagnostics["settings"]["input_gain"] == {"1": 0, "2": 0, "3": 16, "4": 0}
