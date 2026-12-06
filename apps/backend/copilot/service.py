from dataclasses import dataclass

from copilot.generator import generate_response
from copilot.llm import LlmProvider
from copilot.orchestrator import (
    InvestigationResult,
    run_investigation,
)
from domain.models import CopilotResponse


@dataclass
class CopilotTurn:
    response: CopilotResponse
    investigation: InvestigationResult


class CopilotService:
    def __init__(self, llm: LlmProvider):
        self.llm = llm
        self.history: list[dict[str, str]] = []

    async def ask(
        self,
        question: str,
    ) -> CopilotTurn:

        investigation = await run_investigation(
            question=question,
            llm=self.llm,
            conversation_history=self.history[-8:],
        )

        response = await generate_response(
            llm=self.llm,
            investigation=investigation,
        )

        self.history.extend(
            [
                {
                    "role": "user",
                    "content": question,
                },
                {
                    "role": "assistant",
                    "content": response.answer_summary,
                },
            ]
        )

        self.history = self.history[-8:]

        return CopilotTurn(
            response=response,
            investigation=investigation,
        )

    def clear_history(self) -> None:
        self.history.clear()
