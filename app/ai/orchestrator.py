from __future__ import annotations

import asyncio
from dataclasses import dataclass
from math import ceil

from app.ai.base import AIProvider, ProviderText
from app.ai.errors import AITransientError


MAX_AUTOMATIC_RETRY_DELAY_SECONDS = 30.0


@dataclass(frozen=True, slots=True)
class AIResult:
    response: ProviderText
    used_fallback: bool
    notice: str | None = None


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
    ) -> AIResult:
        try:
            response = await self._generate_with_retry(
                self.preferred,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                max_output_tokens=max_output_tokens,
            )
            return AIResult(response=response, used_fallback=False)
        except AITransientError:
            if not self.fallback_enabled or self.fallback is None:
                raise
            response = await self._generate_with_retry(
                self.fallback,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                max_output_tokens=max_output_tokens,
            )
            notice = (
                f"{self.preferred.provider_id} jest chwilowo niedostępny. "
                f"Tym razem użyto dostawcy {self.fallback.provider_id}."
            )
            return AIResult(response=response, used_fallback=True, notice=notice)

    async def _generate_with_retry(
        self,
        provider: AIProvider,
        *,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int,
    ) -> ProviderText:
        attempt = 0
        while True:
            try:
                return await provider.generate_text(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    max_output_tokens=max_output_tokens,
                )
            except AITransientError as error:
                if attempt >= self.retry_count:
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
                    raise AITransientError(message, error.retry_after or delay) from error
                await asyncio.sleep(delay)
                attempt += 1
