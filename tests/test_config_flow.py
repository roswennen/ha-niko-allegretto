"""Tests for the config flow."""

from unittest.mock import patch

import pytest

from custom_components.niko_allegretto.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_DEVICE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from .amplifier import PORT, Amplifier


@pytest.mark.parametrize(
    ("zones", "title"), [(4, "Allegretto A44"), (8, "Allegretto A88")]
)
async def test_user(hass: HomeAssistant, amplifier: Amplifier, title: str) -> None:
    """Set up an amplifier."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_DEVICE: PORT}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == title
    assert result["data"] == {CONF_DEVICE: PORT}
    assert result["result"].state is ConfigEntryState.LOADED


@pytest.mark.parametrize(
    ("silent", "error", "expected"),
    [
        (False, OSError("busy"), "cannot_connect"),
        (False, ValueError("bad URL"), "cannot_connect"),
        (False, RuntimeError, "unknown"),
        (True, None, "no_reply"),
    ],
)
async def test_errors(
    hass: HomeAssistant,
    amplifier: Amplifier,
    silent: bool,
    error: Exception | None,
    expected: str,
) -> None:
    """Show an error, close the port and recover."""
    amplifier.silent = silent
    amplifier.open_error = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={CONF_DEVICE: PORT}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}
    assert not amplifier.is_open

    amplifier.silent = False
    amplifier.open_error = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_DEVICE: PORT}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_already_configured(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, amplifier: Amplifier
) -> None:
    """A port can only be used once."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={CONF_DEVICE: PORT}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure(
    hass: HomeAssistant, entry: MockConfigEntry, amplifier: Amplifier
) -> None:
    """Move the amplifier to another port."""
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_DEVICE: "/dev/ttyUSB3"}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_DEVICE: "/dev/ttyUSB3"}


async def test_options(hass: HomeAssistant, loaded_entry: MockConfigEntry) -> None:
    """Name the sources."""
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert [str(key) for key in result["data_schema"].schema] == [
        f"source_{source}" for source in range(1, 5)
    ]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"source_1": "TV", "source_2": "TV"}
    )
    assert result["errors"] == {"base": "duplicate_source"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"source_1": "Radio", "source_2": " TV ", "source_3": " "}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry.options == {"source_1": "Radio", "source_2": "TV"}
    state = hass.states.get("media_player.allegretto_a44_zone_1")
    assert state.attributes["source_list"] == ["Radio", "TV", "source_3", "source_4"]
    assert state.state == "off"


async def test_options_of_an_entry_that_is_not_loaded(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Offer all sources of the largest model."""
    with patch("custom_components.niko_allegretto.async_setup_entry"):
        result = await hass.config_entries.options.async_init(entry.entry_id)
    assert len(result["data_schema"].schema) == 8
