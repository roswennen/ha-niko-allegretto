"""Diagnostics for the Niko Allegretto integration."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_DEVICE
from homeassistant.core import HomeAssistant

from .coordinator import AllegrettoConfigEntry

# The port can hold a serial number, or the key of a remote serial port
TO_REDACT = {CONF_DEVICE}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AllegrettoConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    return {
        "data": async_redact_data(entry.data, TO_REDACT),
        "options": dict(entry.options),
        "model": coordinator.client.model.label,
        "last_update_success": coordinator.last_update_success,
        "state": asdict(coordinator.data),
        "settings": asdict(coordinator.settings),
    }
