"""Custom application exceptions for structured error handling."""


class AppError(Exception):
    """Base application error."""

    def __init__(self, message: str, status_code: int = 500, detail: str | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.detail = detail or message


class ProviderError(AppError):
    """Raised when an external cryptocurrency data provider fails."""

    def __init__(self, provider: str, message: str, status_code: int = 502):
        super().__init__(message=f"{provider} error: {message}", status_code=status_code)
        self.provider = provider


class RateLimitError(ProviderError):
    """Raised when a provider rate limit (HTTP 429) is hit."""

    def __init__(self, provider: str, retry_after: int | None = None):
        msg = "Rate limit exceeded"
        if retry_after:
            msg += f" (retry after {retry_after}s)"
        super().__init__(provider=provider, message=msg, status_code=429)
        self.retry_after = retry_after


class ResourceNotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str = "Resource not found"):
        super().__init__(message=message, status_code=404)
