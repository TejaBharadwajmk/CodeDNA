class CodeDNAError(Exception):
    """Base exception for all CodeDNA SDK errors."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        decision: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.decision = decision


class CodeDNAConnectionError(CodeDNAError):
    """Raised when the gateway cannot be reached."""


class CodeDNATimeoutError(CodeDNAError):
    """Raised when a gateway request times out."""


class CodeDNAAuthenticationError(CodeDNAError):
    """Raised on 401/503 authentication failures (invalid or missing token/admin key)."""


class CodeDNAAuthorizationError(CodeDNAError):
    """Raised on 403 security blocks (revoked token, missing scope, policy deny, approval error)."""


class CodeDNAConflictError(CodeDNAError):
    """Raised on 409 conflicts (approval still pending or already decided)."""


class CodeDNANotFoundError(CodeDNAError):
    """Raised on 404 resource or tool lookup failures."""


class CodeDNAValidationError(CodeDNAError):
    """Raised on 400/422 request or argument validation errors."""
