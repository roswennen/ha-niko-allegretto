"""Tests for the entities and actions."""

from datetime import timedelta

import pytest

from custom_components.niko_allegretto.const import DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from .amplifier import Amplifier

pytestmark = pytest.mark.usefixtures("entity_registry_enabled_by_default")

ZONE_1 = "media_player.allegretto_a44_zone_1"
ZONE_2 = "media_player.allegretto_a44_zone_2"
POWER = "switch.allegretto_a44_power"


async def _call(
    hass: HomeAssistant, action: str, entity_id: str, **data: object
) -> None:
    domain, service = action.split(".")
    await hass.services.async_call(
        domain, service, {"entity_id": entity_id, **data}, blocking=True
    )


async def test_entities(hass: HomeAssistant, loaded_entry: MockConfigEntry) -> None:
    """Every zone and the amplifier have their entities."""
    entries = er.async_entries_for_config_entry(
        er.async_get(hass), loaded_entry.entry_id
    )
    assert len(entries) == 4 * (1 + 5 + 1) + 1 + 1
    assert all(hass.states.get(entry.entity_id) for entry in entries)
    assert {entry.entity_id for entry in entries if "zone_1" in entry.entity_id} == {
        ZONE_1,
        "number.allegretto_a44_zone_1_balance",
        "number.allegretto_a44_zone_1_bass",
        "number.allegretto_a44_zone_1_gain",
        "number.allegretto_a44_zone_1_microphone_volume",
        "number.allegretto_a44_zone_1_treble",
        "switch.allegretto_a44_zone_1_microphone_call",
    }


async def test_zone(
    hass: HomeAssistant, amplifier: Amplifier, loaded_entry: MockConfigEntry
) -> None:
    """Turn a zone on, change it and turn it off."""
    assert hass.states.get(ZONE_1).state == "off"
    await _call(hass, "media_player.turn_on", ZONE_1)
    assert not amplifier.zones[1].muted
    state = hass.states.get(ZONE_1)
    assert state.state == "on"
    assert state.attributes["volume_level"] == pytest.approx(40 / 99)
    assert state.attributes["source"] == "source_1"
    assert hass.states.get(POWER).state == "on"
    assert hass.states.get(ZONE_2).state == "off"

    await _call(hass, "media_player.volume_set", ZONE_1, volume_level=0.2)
    assert amplifier.zones[1].volume == 20
    await _call(hass, "media_player.volume_up", ZONE_1)
    assert amplifier.zones[1].volume == 25
    await _call(hass, "media_player.volume_down", ZONE_1)
    assert amplifier.zones[1].volume == 20
    await _call(hass, "media_player.volume_set", ZONE_1, volume_level=1)
    assert amplifier.zones[1].volume == 99
    assert hass.states.get(ZONE_1).attributes["volume_level"] == 1

    await _call(hass, "media_player.turn_off", ZONE_1)
    assert amplifier.zones[1].muted
    assert hass.states.get(ZONE_1).state == "off"


async def test_commands_right_after_waking_up(
    hass: HomeAssistant, amplifier: Amplifier, loaded_entry: MockConfigEntry
) -> None:
    """Do not lose commands while the amplifier wakes up."""
    client = loaded_entry.runtime_data.client
    await client.select_source(1, 2)
    await client.set_volume(1, 8)
    await client.set_power(False)
    await client.set_zone_power(2, True)
    await client.set_volume(2, 8)
    assert (amplifier.zones[1].source, amplifier.zones[1].volume) == (2, 8)
    assert (amplifier.zones[1].muted, amplifier.zones[2].volume) == (True, 8)


async def test_lost_command(
    hass: HomeAssistant, amplifier: Amplifier, loaded_entry: MockConfigEntry
) -> None:
    """Repeat a command that the amplifier did not carry out."""
    amplifier.ignore_commands = 2
    await _call(hass, "media_player.turn_on", ZONE_1)
    assert hass.states.get(ZONE_1).state == "on"


async def test_volume_is_rounded(
    hass: HomeAssistant, amplifier: Amplifier, loaded_entry: MockConfigEntry
) -> None:
    """Accept the nearest volume, and show it."""
    await _call(hass, "media_player.turn_on", ZONE_1)
    amplifier.commands.clear()
    await _call(hass, "media_player.volume_set", ZONE_1, volume_level=11 / 99)
    assert sum(command.startswith("*VOL") for command in amplifier.commands) == 1
    state = hass.states.get(ZONE_1)
    assert state.attributes["volume_level"] == pytest.approx(10 / 99)


async def test_source_turns_the_zone_on(
    hass: HomeAssistant, amplifier: Amplifier, loaded_entry: MockConfigEntry
) -> None:
    """Show that the amplifier turns the zone on."""
    await _call(hass, "media_player.select_source", ZONE_2, source="source_3")
    assert amplifier.zones[2].source == 3
    assert hass.states.get(ZONE_2).state == "on"
    with pytest.raises(ServiceValidationError):
        await _call(hass, "media_player.select_source", ZONE_2, source="Tape")


async def test_unknown_source(
    hass: HomeAssistant,
    amplifier: Amplifier,
    loaded_entry: MockConfigEntry,
) -> None:
    """An A44 has no source 7."""
    amplifier.zones[1].source = 7
    amplifier.zones[1].muted = False
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "source" not in hass.states.get(ZONE_1).attributes


@pytest.mark.parametrize(
    ("number", "value", "field", "level"),
    [
        ("bass", -4, "bass", 35),
        ("treble", 14, "treble", 99),
        ("balance", -50, "balance", 0),
    ],
)
async def test_tone_and_balance(
    hass: HomeAssistant,
    amplifier: Amplifier,
    loaded_entry: MockConfigEntry,
    number: str,
    value: int,
    field: str,
    level: int,
) -> None:
    """Only change the tone and balance of a zone that is on."""
    entity_id = f"number.allegretto_a44_zone_1_{number}"
    assert hass.states.get(entity_id).state == "0"
    for action, target, data in (
        ("number.set_value", entity_id, {"value": value}),
        ("media_player.volume_set", ZONE_1, {"volume_level": 0.5}),
    ):
        with pytest.raises(ServiceValidationError, match="Zone 1 is off"):
            await _call(hass, action, target, **data)
    assert amplifier.commands == []

    await _call(hass, "media_player.turn_on", ZONE_1)
    await _call(hass, "number.set_value", entity_id, value=value)
    assert getattr(amplifier.zones[1], field) == level
    assert hass.states.get(entity_id).state == str(value)


@pytest.mark.parametrize(
    ("number", "before", "value", "parameter", "index", "raw"),
    [
        ("a44_zone_3_gain", "16", 30, "A", 3, 15),
        ("a44_microphone_gain", "30", 4, "9", 1, 2),
        ("a44_zone_2_microphone_volume", "79", 5, "B", 2, 5),
    ],
)
async def test_settings(
    hass: HomeAssistant,
    amplifier: Amplifier,
    loaded_entry: MockConfigEntry,
    number: str,
    before: str,
    value: int,
    parameter: str,
    index: int,
    raw: int,
) -> None:
    """Change an installer setting."""
    entity_id = f"number.allegretto_{number}"
    assert hass.states.get(entity_id).state == before
    await _call(hass, "number.set_value", entity_id, value=value)
    assert amplifier.parameters[parameter][index] == raw
    assert hass.states.get(entity_id).state == str(value)


async def test_power(
    hass: HomeAssistant, amplifier: Amplifier, loaded_entry: MockConfigEntry
) -> None:
    """Turning the amplifier off turns every zone off."""
    await _call(hass, "switch.turn_on", POWER)
    assert amplifier.power
    assert hass.states.get(ZONE_1).state == "off"
    await _call(hass, "media_player.turn_on", ZONE_1)
    await _call(hass, "switch.turn_off", POWER)
    assert not amplifier.power
    assert hass.states.get(POWER).state == "off"
    assert hass.states.get(ZONE_1).state == "off"


async def test_microphone_call(
    hass: HomeAssistant, amplifier: Amplifier, loaded_entry: MockConfigEntry
) -> None:
    """Add zones to a call and remove them again."""
    first = "switch.allegretto_a44_zone_1_microphone_call"
    fourth = "switch.allegretto_a44_zone_4_microphone_call"
    await _call(hass, "switch.turn_on", first)
    await _call(hass, "switch.turn_on", fourth)
    assert [zone for zone, state in amplifier.zones.items() if state.source == 9] == [
        1,
        4,
    ]
    assert hass.states.get(ZONE_1).attributes["source"] == "microphone"
    await _call(hass, "switch.turn_off", first)
    assert hass.states.get(first).state == "off"
    assert hass.states.get(fourth).state == "on"
    await _call(hass, "switch.turn_off", fourth)
    assert "*CAL,01,01,9,0,00;" in amplifier.commands
    assert hass.states.get("media_player.allegretto_a44_zone_4").state == "off"


async def test_presets(
    hass: HomeAssistant, amplifier: Amplifier, loaded_entry: MockConfigEntry
) -> None:
    """Store the state of a zone and recall it in another zone."""
    await _call(hass, "media_player.select_source", ZONE_1, source="source_4")
    await _call(hass, f"{DOMAIN}.store_preset", ZONE_1, preset=16)
    await _call(hass, f"{DOMAIN}.recall_preset", ZONE_2, preset=16)
    assert hass.states.get(ZONE_2).attributes["source"] == "source_4"


@pytest.mark.parametrize(
    ("action", "entity_id", "data"),
    [
        ("media_player.turn_on", ZONE_1, {}),
        ("number.set_value", "number.allegretto_a44_zone_1_gain", {"value": 2}),
    ],
)
async def test_command_fails(
    hass: HomeAssistant,
    amplifier: Amplifier,
    loaded_entry: MockConfigEntry,
    action: str,
    entity_id: str,
    data: dict[str, int],
) -> None:
    """Show an error when the amplifier does not answer or is gone."""
    amplifier.ignore_commands = 99
    with pytest.raises(HomeAssistantError, match="Not carried out"):
        await _call(hass, action, entity_id, **data)
    amplifier.silent = True
    with pytest.raises(HomeAssistantError, match="No reply"):
        await _call(hass, action, entity_id, **data)
    amplifier.lose_connection()
    with pytest.raises(HomeAssistantError, match="Connection lost"):
        await _call(hass, action, entity_id, **data)
    await loaded_entry.runtime_data.client.disconnect()
    with pytest.raises(HomeAssistantError, match="Not connected"):
        await _call(hass, action, entity_id, **data)
