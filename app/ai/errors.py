class AIError(Exception):
    """Base class for safe, user-presentable AI errors."""

    def __init__(self, user_message: str) -> None:
        self.user_message = user_message
        super().__init__(user_message)


class AIConfigurationError(AIError):
    """Missing or rejected credentials, models, or request configuration."""


class AIRequestError(AIError):
    """A provider rejected a request that should not be retried elsewhere."""


class AIResponseError(AIError):
    """The provider returned a response the application cannot use."""

    def __init__(self, user_message: str, *, retryable: bool = False) -> None:
        super().__init__(user_message)
        self.retryable = retryable


class AITransientError(AIError):
    """A timeout, network outage, rate limit, or provider server failure."""

    def __init__(
        self,
        message: str,
        retry_after: float | None = None,
        *,
        request_count: int = 0,
    ) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.request_count = max(0, request_count)
