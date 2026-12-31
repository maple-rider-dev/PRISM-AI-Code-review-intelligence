"""Models served by Ollama."""

import logging
from typing import Any

import httpx
from pydantic import AliasPath, BaseModel, ConfigDict, Field, ValidationError

from prism.ai.provider import ModelUnavailableError

logger = logging.getLogger(__name__)

# Ollama silently cuts a prompt that does not fit, so review.MAX_SECTION_BYTES must leave room for
# the instructions and the answer even if every byte were a token.
CONTEXT_TOKENS = 16_384
ANSWER_TOKENS = 6_000  # includes thinking
# The first request also loads the model.
TIMEOUT = httpx.Timeout(180, connect=5)


class _Answer(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    content: str = Field(validation_alias=AliasPath("message", "content"))


class OllamaModel:
    def __init__(self, http: httpx.AsyncClient, url: str, name: str, *, think: bool = True) -> None:
        self._http = http
        self._url = url.rstrip("/")
        self._name = name
        self._think = think

    @property
    def name(self) -> str:
        return self._name

    async def complete(self, system: str, user: str, schema: dict[str, Any]) -> str:
        body = {
            "model": self._name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "format": schema,
            "stream": False,
            "think": self._think,
            "options": {
                "temperature": 0,
                "seed": 1,
                "num_ctx": CONTEXT_TOKENS,
                "num_predict": ANSWER_TOKENS,
            },
        }
        try:
            response = await self._http.post(
                f"{self._url}/api/chat", json=body, timeout=TIMEOUT, follow_redirects=False
            )
        except httpx.TransportError as exc:
            logger.warning("Ollama is not reachable", extra={"reason": type(exc).__name__})
            raise ModelUnavailableError from None
        if response.status_code != 200:  # for example 404: not installed, or 400: cannot think
            logger.warning("Ollama refused", extra={"ollama_status": response.status_code})
            raise ModelUnavailableError
        try:
            return _Answer.model_validate_json(response.content).content
        except ValidationError:
            logger.warning("Ollama sent an unexpected answer")
            raise ModelUnavailableError from None
