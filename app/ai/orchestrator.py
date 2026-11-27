from __future__ import annotations

import asyncio
from dataclasses import dataclass
from math import ceil
from typing import Any

from app.ai.base import AIProvider, ProviderText
from app.ai.errors import AITransientError


MAX_AUTOMATIC_RETRY_DELAY_SECONDS = 30.0


@dataclass(frozen=True, slots=True)
class AIResult:
    response: ProviderText
    used_fallback: bool
    notice: str | None = None
    request_count: int = 1


class AIOrchestrator:
    def __init__(
        self,
        preferred: AIProvider,
        fallback: AIProvider | None = None,
        *,
        fallback_enabled: bool = True,
        retry_count: int = 1,
        base_retry_delay: float = 0.3,
    ) -> None:
        self.preferred = preferred
        self.fallback = fallback
        self.fallback_enabled = fallback_enabled
        self.retry_count = max(0, retry_count)
        self.base_retry_delay = max(0.0, base_retry_delay)

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int = 700,
        response_schema: dict[str, Any] | None = None,
        max_requests: int | None = None,
    ) -> AIResult:
        if max_requests is not None and max_requests < 1:
            raise ValueError("max_requests must be positive")
        preferred_attempts = self.retry_count + 1
        if max_requests is not None:
            preferred_attempts = min(preferred_attempts, max_requests)
        try:
            response, request_count = await self._generate_with_retry(
                self.preferred,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                max_output_tokens=max_output_tokens,
                response_schema=response_schema,
                max_attempts=preferred_attempts,
            )
            return AIResult(
                response=response, used_fallback=False, request_count=request_count
            )
        except AITransientError as preferred_error:
            if not self.fallback_enabled or self.fallback is None:
                raise
            fallback_budget = (
                max_requests - preferred_error.request_count
                if max_requests is not None
                else self.retry_count + 1
            )
            if fallback_budget < 1:
                raise
            try:
                response, fallback_request_count = await self._generate_with_retry(
                    self.fallback,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    max_output_tokens=max_output_tokens,
                    response_schema=response_schema,
                    max_attempts=min(self.retry_count + 1, fallback_budget),
                )
            except AITransientError as fallback_error:
                fallback_error.request_count += preferred_error.request_count
                raise
            notice = (
                f"{self.preferred.provider_id} jest chwilowo niedostępny. "
                f"Tym razem użyto dostawcy {self.fallback.provider_id}."
            )
            return AIResult(
                response=response,
                used_fallback=True,
                notice=notice,
                request_count=preferred_error.request_count + fallback_request_count,
            )

    async def _generate_with_retry(
        self,
        provider: AIProvider,
        *,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int,
        response_schema: dict[str, Any] | None,
        max_attempts: int,
    ) -> tuple[ProviderText, int]:
        attempt = 0
        request_count = 0
        while True:
            request_count += 1
            try:
                response = await provider.generate_text(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    max_output_tokens=max_output_tokens,
                    response_schema=response_schema,
                )
                return response, request_count
            except AITransientError as error:
                if attempt >= max_attempts - 1:
                    error.request_count = request_count
                    raise
                delay = (
                    error.retry_after
                    if error.retry_after is not None
                    else self.base_retry_delay * (2**attempt)
                )
                if delay > MAX_AUTOMATIC_RETRY_DELAY_SECONDS:
                    seconds = ceil(delay)
                    message = error.user_message
                    if f"{seconds} s" not in message:
                        message += f" Poczekaj co najmniej {seconds} s przed kolejną próbą."
                    raise AITransientError(
                        message,
                        error.retry_after or delay,
                        request_count=request_count,
                    ) from error
                await asyncio.sleep(delay)
                attempt += 1
