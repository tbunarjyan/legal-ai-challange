"""Google Gemini adapter, on the google-genai client.

The SDK reports everything through one `APIError` carrying an HTTP code, so the
shared status handling in `remote` does the classifying.
"""

from __future__ import annotations

from types import ModuleType

from lps.provider.remote import RemoteProvider
from lps.provider.types import PageImage

MODEL_PREFIX = "models/"


class GeminiProvider(RemoteProvider):
    name = "gemini"
    module = "google.genai"
    vision = True

    def _build_client(self, sdk: ModuleType) -> object:
        # The SDK takes its timeout in milliseconds.
        options = {"timeout": self.backend.timeout_seconds * 1000} if self.backend.timeout_seconds else None
        return sdk.Client(api_key=self.backend.api_key, http_options=options)

    def _transient_types(self, sdk: ModuleType) -> tuple[type[BaseException], ...]:
        import httpx

        # A transport error carries no status, so it has to be named by class.
        return (sdk.errors.ServerError, httpx.TransportError)

    def _send(self, role: str, prompt: str, model: str, image: PageImage | None = None) -> str:
        config: dict = {}
        if self.backend.temperature is not None:
            config["temperature"] = self.backend.temperature
        if self.backend.max_output_tokens is not None:
            config["max_output_tokens"] = self.backend.max_output_tokens

        response = self.client.models.generate_content(
            model=model, contents=self._contents(prompt, image), config=config or None
        )
        return getattr(response, "text", "") or ""

    def _contents(self, prompt: str, image: PageImage | None) -> object:
        """Request contents: the prompt, or the page image alongside it."""
        if image is None:
            return prompt
        return [
            self.sdk.types.Part.from_bytes(data=image.png, mime_type="image/png"),
            prompt,
        ]

    def models(self) -> list[str]:
        try:
            # The list API returns fully qualified names; the generate call takes
            # the bare ID, so report what can be pasted into config.yaml.
            names = (getattr(model, "name", "") for model in self.client.models.list())
            return sorted(name.removeprefix(MODEL_PREFIX) for name in names if name)
        except Exception:
            return []
