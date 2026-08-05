"""OpenAI adapter, on the Responses API.

The module is named after the vendor like its siblings; `import openai` inside it
still resolves to the installed package, because Python 3 imports are absolute.
"""

from __future__ import annotations

import base64
from types import ModuleType

from lps.provider.remote import RemoteProvider
from lps.provider.types import PageImage


class OpenAIProvider(RemoteProvider):
    name = "openai"
    module = "openai"
    vision = True

    def _build_client(self, sdk: ModuleType) -> object:
        return sdk.OpenAI(api_key=self.backend.api_key, timeout=self.backend.timeout_seconds)

    def _transient_types(self, sdk: ModuleType) -> tuple[type[BaseException], ...]:
        return (sdk.APIConnectionError, sdk.APITimeoutError, sdk.RateLimitError, sdk.InternalServerError)

    def _send(self, role: str, prompt: str, model: str, image: PageImage | None = None) -> str:
        request: dict = {"model": model, "input": _input(prompt, image)}
        if self.backend.temperature is not None:
            request["temperature"] = self.backend.temperature
        if self.backend.max_output_tokens is not None:
            request["max_output_tokens"] = self.backend.max_output_tokens

        response = self.client.responses.create(**request)
        # `output_text` is the SDK's concatenation of the text parts, which is all
        # this system asks a model to produce.
        return getattr(response, "output_text", "") or ""

    def models(self) -> list[str]:
        try:
            return sorted(model.id for model in self.client.models.list())
        except Exception:
            return []


def _input(prompt: str, image: PageImage | None) -> str | list[dict]:
    """The Responses API `input`: a bare string, or one message with the page.

    `detail: high` is what makes the model read the text rather than describe the
    layout. It is not the expensive choice it sounds like: the tile count is set by
    the image's dimensions, which the renderer already keeps just above the point
    where OpenAI stops looking.
    """
    if image is None:
        return prompt
    encoded = base64.b64encode(image.png).decode()
    return [
        {
            "role": "user",
            "content": [
                {"type": "input_text", "text": prompt},
                {
                    "type": "input_image",
                    "image_url": f"data:image/png;base64,{encoded}",
                    "detail": "high",
                },
            ],
        }
    ]
