"""What PRISM needs from a language model. Providers implement ReviewModel."""

from typing import Any, Protocol


class ModelUnavailableError(Exception):
    """The model cannot be reached or did not answer. Carries no prompt or answer text."""


class ReviewModel(Protocol):
    @property
    def name(self) -> str: ...

    async def complete(self, system: str, user: str, schema: dict[str, Any]) -> str:
        """Return the model's answer, which should be JSON that follows the schema.

        The answer is untrusted. Raises ModelUnavailableError if there is none.
        """
        ...
