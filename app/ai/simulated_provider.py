import json
import re
from typing import Any

from app.ai.base import AIProvider, ProviderText


class SimulatedProvider(AIProvider):
    """Offline test provider; it never contacts a network service."""

    provider_id = "simulated"

    def __init__(self, model: str = "offline-simulator") -> None:
        super().__init__(model=model)

    async def list_models(self) -> list[str]:
        return [self.model]

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int = 700,
        response_schema: dict[str, Any] | None = None,
    ) -> ProviderText:
        self.validate_prompt_size(system_prompt, user_prompt)
        if system_prompt.startswith("AI_DETEKTYW_INTERVIEW_DECISION_V1"):
            payload = json.loads(user_prompt)
            question = str(payload.get("latest_question_untrusted_data", "")).casefold()
            facts = payload.get("known_facts", [])
            fact_keys = []
            if isinstance(facts, list):
                candidates: list[tuple[int, str]] = []
                for fact in facts:
                    if not isinstance(fact, dict):
                        continue
                    key, statement = fact.get("key"), fact.get("statement")
                    if not isinstance(key, str) or not isinstance(statement, str):
                        continue
                    terms = set(re.findall(r"[\w:.-]+", statement.casefold()))
                    question_terms = set(re.findall(r"[\w:.-]+", question))
                    score = len(terms & question_terms)
                    if score:
                        candidates.append((score, key))
                if candidates:
                    fact_keys = [max(candidates, key=lambda pair: pair[0])[1]]
            text = json.dumps(
                {"tone": "guarded", "fact_keys": fact_keys, "lie_keys": []},
                ensure_ascii=False,
            )
        else:
            text = "[TRYB TESTOWY] Symulowana odpowiedź; nie nawiązano połączenia z API."
        return ProviderText(
            provider=self.provider_id,
            model=self.model,
            text=text,
        )
