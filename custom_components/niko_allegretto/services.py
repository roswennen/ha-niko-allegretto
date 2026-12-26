"""Actions of the Niko Allegretto integration."""

import probatio

from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, service

from .allegretto.protocol import MAX_PRESET
from .const import ATTR_PRESET, DOMAIN, SERVICE_RECALL_PRESET, SERVICE_STORE_PRESET


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    for name in (SERVICE_RECALL_PRESET, SERVICE_STORE_PRESET):
        service.async_register_platform_entity_service(
            hass,
            DOMAIN,
            name,
            entity_domain=MEDIA_PLAYER_DOMAIN,
            schema={
                probatio.Required(ATTR_PRESET): probatio.All(
                    cv.positive_int, probatio.Range(min=1, max=MAX_PRESET)
                )
            },
            func=f"async_{name}",
        )
