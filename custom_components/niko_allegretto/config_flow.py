"""Config flow for the Niko Allegretto integration."""

import logging
from typing import Any, override

import probatio

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_DEVICE
from homeassistant.core import callback
from homeassistant.helpers.selector import SerialPortSelector, TextSelector

from .allegretto import (
    AllegrettoClient,
    AllegrettoConnectionError,
    AllegrettoTimeoutError,
)
from .const import DOMAIN, source_key
from .coordinator import AllegrettoConfigEntry

_LOGGER = logging.getLogger(__name__)

DATA_SCHEMA = probatio.Schema({probatio.Required(CONF_DEVICE): SerialPortSelector()})


class AllegrettoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up an amplifier."""

    @staticmethod
    @callback
    @override
    def async_get_options_flow(
        config_entry: AllegrettoConfigEntry,
    ) -> AllegrettoOptionsFlow:
        """Return the options flow."""
        return AllegrettoOptionsFlow()

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the serial port."""
        return await self._async_step_port("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for another serial port."""
        return await self._async_step_port("reconfigure", user_input)

    async def _async_step_port(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Test the serial port, then create or update the entry."""
        errors: dict[str, str] = {}
        reconfigure = self.source == SOURCE_RECONFIGURE
        if user_input is not None:
            # A port that is in use, by this amplifier too, cannot be tested
            self._async_abort_entries_match(user_input)
            client = AllegrettoClient(user_input[CONF_DEVICE])
            try:
                await client.connect()
            except AllegrettoConnectionError:
                errors["base"] = "cannot_connect"
            except AllegrettoTimeoutError:
                errors["base"] = "no_reply"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                if reconfigure:
                    return self.async_update_reload_and_abort(
                        self._get_reconfigure_entry(), data=user_input
                    )
                return self.async_create_entry(
                    title=f"Allegretto {client.model.label}", data=user_input
                )
            finally:
                await client.disconnect()

        if user_input is None and reconfigure:
            user_input = dict(self._get_reconfigure_entry().data)
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(DATA_SCHEMA, user_input),
            errors=errors,
        )


class AllegrettoOptionsFlow(OptionsFlowWithReload):
    """Name the sources."""

    config_entry: AllegrettoConfigEntry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the names of the sources."""
        errors: dict[str, str] = {}
        if user_input is not None:
            names = {
                key: name.strip() for key, name in user_input.items() if name.strip()
            }
            if len(set(names.values())) == len(names):
                return self.async_create_entry(data=names)
            errors["base"] = "duplicate_source"

        # The number of sources is only known while the entry is loaded, so fall
        # back to the A88, which has the most
        sources = 8
        if (
            coordinator := getattr(self.config_entry, "runtime_data", None)
        ) is not None:
            sources = coordinator.client.model.sources
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema(
                    {
                        probatio.Optional(source_key(source)): TextSelector()
                        for source in range(1, sources + 1)
                    }
                ),
                user_input or self.config_entry.options,
            ),
            errors=errors,
        )
