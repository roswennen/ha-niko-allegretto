"""Constants for the Niko Allegretto integration."""

from typing import Final

DOMAIN: Final = "niko_allegretto"

MANUFACTURER: Final = "Niko"

ATTR_PRESET: Final = "preset"
SERVICE_RECALL_PRESET: Final = "recall_preset"
SERVICE_STORE_PRESET: Final = "store_preset"


def source_key(source: int) -> str:
    """Return the option that holds the name of a source.

    This is also the translation key of a source without a name.
    """
    return f"source_{source}"
