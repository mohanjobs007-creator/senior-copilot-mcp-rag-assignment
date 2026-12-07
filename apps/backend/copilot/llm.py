import asyncio
import json
import re
from typing import Any, Protocol

import httpx

from config.settings import LlmSettings


class LlmError(Exception):
    pass


class LlmProvider(Protocol):
    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]: ...


async def post_with_retry(
    client: httpx.AsyncClient,
    *args: Any,
    **kwargs: Any,
) -> httpx.Response:

    for attempt in range(3):
        response = await client.post(*args, **kwargs)

        if response.status_code not in (502, 503, 504):
            return response

        if attempt == 2:
            return response

        delay = 2**attempt

        print(f"LLM HTTP {response.status_code}. Retrying in {delay}s.")

        await asyncio.sleep(delay)

    raise RuntimeError("Unexpected retry state")


class GeminiProvider:
    def __init__(self, settings: LlmSettings):
        self.settings = settings

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:

        model = self.settings.llm_model.removeprefix("models/")

        if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
            raise LlmError("Invalid model configuration")

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

        headers = {
            "x-goog-api-key": (self.settings.llm_api_key.get_secret_value()),
            "Content-Type": "application/json",
        }

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": user_prompt}],
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": 4096,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    url,
                    headers=headers,
                    json=payload,
                )

                response.raise_for_status()

                body = response.json()

            candidate = body["candidates"][0]

            if candidate.get("finishReason") != "STOP":
                raise LlmError("LLM response was incomplete or blocked")

            parts = candidate["content"]["parts"]

            text = "".join(part.get("text", "") for part in parts if not part.get("thought", False))

            result = json.loads(text)

            if not isinstance(result, dict):
                raise LlmError("Expected a JSON object from the LLM")

            return result

        except httpx.TimeoutException:
            raise LlmError("LLM request timed out") from None

        except httpx.HTTPStatusError as exc:
            raise LlmError(f"LLM API returned HTTP {exc.response.status_code}") from None

        except httpx.RequestError:
            raise LlmError("LLM connection failed") from None

        except (ValueError, KeyError, IndexError, TypeError):
            raise LlmError("Invalid LLM response") from None


def load_llm() -> LlmProvider:

    settings = LlmSettings()

    if settings.llm_provider.lower() == "gemini":
        return GeminiProvider(settings)

    raise LlmError("Unsupported LLM provider")
