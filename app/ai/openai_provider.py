from __future__ import annotations

from typing import Any

from app.ai.base import AIProvider, ProviderText
from app.ai.errors import AIResponseError, AIRequestError


class OpenAIProvider(AIProvider):
    provider_id = "openai"
    API_ROOT = "https://api.openai.com/v1"

    async def list_models(self) -> list[str]:
        payload = await self.request_json(
            "GET",
            f"{self.API_ROOT}/models",
            headers={"Authorization": f"Bearer {self.require_api_key()}"},
        )
        data = payload.get("data")
        if not isinstance(data, list):
            raise AIResponseError("OpenAI zwróciło listę modeli w nieobsługiwanym formacie.")
        return sorted(
            {str(item["id"]) for item in data if isinstance(item, dict) and item.get("id")}
        )

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int = 700,
        response_schema: dict[str, Any] | None = None,
    ) -> ProviderText:
        self.validate_prompt_size(system_prompt, user_prompt)
        if not 1 <= max_output_tokens <= 4096:
            raise AIRequestError("Limit odpowiedzi musi wynosić od 1 do 4096 tokenów.")
        payload = await self.request_json(
            "POST",
            f"{self.API_ROOT}/responses",
            headers={
                "Authorization": f"Bearer {self.require_api_key()}",
                "Content-Type": "application/json",
            },
            json_body={
                "model": self.model,
                "instructions": system_prompt,
                "input": user_prompt,
                "max_output_tokens": max_output_tokens,
                "store": False,
                **(
                    {
                        "text": {
                            "format": {
                                "type": "json_schema",
                                "name": "detektyw_interview_response",
                                "strict": True,
                                "schema": response_schema,
                            }
                        }
                    }
                    if response_schema
                    else {}
                ),
            },
        )
        text = _openai_output_text(payload)
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        return ProviderText(
            provider=self.provider_id,
            model=str(payload.get("model") or self.model),
            text=text,
            input_tokens=_int_or_zero(usage.get("input_tokens")),
            output_tokens=_int_or_zero(usage.get("output_tokens")),
        )


def _openai_output_text(payload: dict[str, Any]) -> str:
    chunks: list[str] = []
    for item in payload.get("output", []):
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if isinstance(content, dict) and content.get("type") == "output_text":
                text = content.get("text")
                if isinstance(text, str) and text.strip():
                    chunks.append(text.strip())
    if not chunks:
        raise AIResponseError("OpenAI nie zwróciło tekstu odpowiedzi.")
    return "\n".join(chunks)


def _int_or_zero(value: object) -> int:
    return value if isinstance(value, int) and value >= 0 else 0
