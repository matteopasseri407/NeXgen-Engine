"""Shared error type for provider-specific connector refusals."""


class ConnectorError(RuntimeError):
    """A provider refused a request with a display-safe message."""
