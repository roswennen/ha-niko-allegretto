"""The Niko Allegretto integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, MANUFACTURER
from .coordinator import AllegrettoConfigEntry, AllegrettoCoordinator
from .services import async_setup_services

PLATFORMS = [Platform.MEDIA_PLAYER, Platform.NUMBER, Platform.SWITCH]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions of the integration."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AllegrettoConfigEntry) -> bool:
    """Set up an amplifier from a config entry."""
    coordinator = AllegrettoCoordinator(hass, entry)
    # Also closes the serial port when the setup fails
    entry.async_on_unload(coordinator.client.disconnect)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    # The zones are child devices, which need the id of the amplifier
    coordinator.device_id = (
        dr.async_get(hass)
        .async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer=MANUFACTURER,
            model=f"Allegretto {coordinator.client.model.label}",
            name=entry.title,
        )
        .id
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AllegrettoConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
