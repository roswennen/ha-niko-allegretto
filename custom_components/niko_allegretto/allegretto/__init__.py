"""Asynchronous client for the Niko Allegretto A44 and A88 audio systems.

This package does not depend on Home Assistant.
"""

from .client import AllegrettoClient
from .exceptions import (
    AllegrettoCommandError,
    AllegrettoConnectionError,
    AllegrettoError,
    AllegrettoTimeoutError,
)
from .models import AmplifierSettings, AmplifierState, Model, ZoneState

__all__ = [
    "AllegrettoClient",
    "AllegrettoCommandError",
    "AllegrettoConnectionError",
    "AllegrettoError",
    "AllegrettoTimeoutError",
    "AmplifierSettings",
    "AmplifierState",
    "Model",
    "ZoneState",
]
