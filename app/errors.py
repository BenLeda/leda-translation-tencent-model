from __future__ import annotations


class ProviderError(Exception):
    """Raised when an upstream model provider cannot serve a request.

    Kept in its own module so the translation provider, the polish agent and
    any future model caller can share one error type without circular imports.
    """

    def __init__(self, code: str, message: str, status_code: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
