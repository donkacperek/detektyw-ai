from __future__ import annotations

from typing import Any

from app.ai.base import AIProvider, ProviderText
from app.ai.errors import AIResponseError, AIRequestError


class GeminiProvider(AIProvider):
    provider_id = "gemini"
    API_ROOT = "https://generativelanguage.googleapis.com/v1beta"

    async def list_models(self) -> list[str]:
        payload = await self.request_json(
            "GET",
            f"{self.API_ROOT}/models",
            headers={"x-goog-api-key": self.require_api_key()},
        )
        models = payload.get("models")
        if not isinstance(models, list):
            raise AIResponseError("Gemini zwróciło listę modeli w nieobsługiwanym formacie.")
        names: set[str] = set()
        for item in models:
            if not isinstance(item, dict):
                continue
            supported = item.get("supportedGenerationMethods", [])
            name = item.get("baseModelId") or item.get("name")
            if isinstance(name, str) and name and (
                "generateContent" in supported or name.startswith("gemini-")
            ):
                names.add(name.removeprefix("models/"))
        return sorted(names)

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
            f"{self.API_ROOT}/interactions",
            headers={
                "x-goog-api-key": self.require_api_key(),
                "Content-Type": "application/json",
            },
            json_body={
                "model": self.model,
                "system_instruction": system_prompt,
                "input": user_prompt,
                "generation_config": {"max_output_tokens": max_output_tokens},
                "store": False,
                **(
                    {
                        "response_format": {
                            "type": "text",
                            "mime_type": "application/json",
                            "schema": response_schema,
                        }
                    }
                    if response_schema
                    else {}
                ),
            },
        )
        text = _gemini_output_text(payload)
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        return ProviderText(
            provider=self.provider_id,
            model=str(payload.get("model") or self.model),
            text=text,
            input_tokens=_int_or_zero(
                usage.get("total_input_tokens", usage.get("initial_input_tokens"))
            ),
            output_tokens=_int_or_zero(
                usage.get("total_output_tokens", usage.get("output_tokens"))
            ),
        )


def _gemini_output_text(payload: dict[str, Any]) -> str:
    chunks: list[str] = []
    for step in payload.get("steps", []):
        if not isinstance(step, dict) or step.get("type") != "model_output":
            continue
        for content in step.get("content", []):
            if isinstance(content, dict) and content.get("type") == "text":
                text = content.get("text")
                if isinstance(text, str) and text.strip():
                    chunks.append(text.strip())
    if not chunks:
        output_text = payload.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            chunks.append(output_text.strip())
    if not chunks:
        raise AIResponseError("Gemini nie zwróciło tekstu odpowiedzi.")
    return "\n".join(chunks)


def _int_or_zero(value: object) -> int:
    return value if isinstance(value, int) and value >= 0 else 0
