"""Anthropic adapter, on the Messages API.

`max_output_tokens` is required rather than optional here: the Messages API has no
default for it.
"""

from __future__ import annotations

import base64
from types import ModuleType

from lps.config import ConfigError
from lps.provider.remote import RemoteProvider
from lps.provider.types import PageImage


class AnthropicProvider(RemoteProvider):
    name = "anthropic"
    module = "anthropic"
    vision = True

    def _build_client(self, sdk: ModuleType) -> object:
        if self.backend.max_output_tokens is None:
            raise ConfigError(
                "provider.backends.anthropic.max_output_tokens must be set: "
                "the Messages API requires an output ceiling on every call."
            )
        return sdk.Anthropic(api_key=self.backend.api_key, timeout=self.backend.timeout_seconds)

    def _transient_types(self, sdk: ModuleType) -> tuple[type[BaseException], ...]:
        return (sdk.APIConnectionError, sdk.APITimeoutError, sdk.RateLimitError, sdk.InternalServerError)

    def _send(self, role: str, prompt: str, model: str, image: PageImage | None = None) -> str:
        request: dict = {
            "model": model,
            "max_tokens": self.backend.max_output_tokens,
            "messages": [{"role": "user", "content": _content(prompt, image)}],
        }
        if self.backend.temperature is not None:
            request["temperature"] = self.backend.temperature

        response = self.client.messages.create(**request)
        # Thinking models answer with several blocks; only the text ones are ours.
        return "".join(getattr(block, "text", "") for block in response.content)

    def models(self) -> list[str]:
        try:
            return sorted(model.id for model in self.client.models.list())
        except Exception:
            return []


def _content(prompt: str, image: PageImage | None) -> str | list[dict]:
    """Message content: bare text, or the page image before the instructions.

    Image first because Anthropic reads a document better when the instructions
    come after what they refer to.
    """
    if image is None:
        return prompt
    return [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": base64.b64encode(image.png).decode(),
            },
        },
        {"type": "text", "text": prompt},
    ]
