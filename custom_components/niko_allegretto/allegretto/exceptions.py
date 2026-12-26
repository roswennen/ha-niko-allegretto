"""Exceptions raised by the Allegretto client."""


class AllegrettoError(Exception):
    """Base class for all errors of the Allegretto client."""


class AllegrettoConnectionError(AllegrettoError):
    """The serial port cannot be opened, or the connection was lost."""


class AllegrettoTimeoutError(AllegrettoError):
    """The amplifier did not answer."""


class AllegrettoCommandError(AllegrettoError):
    """The amplifier answers, but it does not carry out a command."""
