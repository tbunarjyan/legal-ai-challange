"""The single path every model call takes.

Structured output is enforced here rather than delegated to a backend feature,
because the backend is swappable and not all of them have one: render prompt,
check cache, call, extract JSON, validate against a Pydantic model, repair once,
retry once, then give up loudly.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from lps import prompts
from lps.config import Config
from lps.observability import call_log, describe_call
from lps.provider.errors import ContractError
from lps.provider.types import Budget, Cache, CallRecord, PageImage, Provider, Recorder
from lps.settings import setting

FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)
MAX_RAW_IN_REPAIR: int = int(setting("contract.max_raw_in_repair"))
MAX_RAW_IN_TRACE: int = int(setting("contract.max_raw_in_trace"))

T = TypeVar("T", bound=BaseModel)


def extract_json(text: str) -> str:
    """Pull a JSON object out of a model reply that may wrap it in prose."""
    match = FENCE.search(text)
    if match:
        return match.group(1).strip()

    start = text.find("{")
    if start == -1:
        raise ContractError("No JSON object found in model output.")

    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    raise ContractError("Unterminated JSON object in model output.")


def cache_key(provider: str, role: str, model: str, prompt: str, image: PageImage | None = None) -> str:
    """Content address of one call.

    The provider name is part of the key. Without it, an offline test run and a
    live run share entries, so the deterministic stand-in's answers would be
    served to a real run and the run would look like it had happened.

    The image is too, and it has to be: every page of a PDF is sent with the same
    transcriber prompt, so a key over the prompt alone would make page 1's
    transcript the answer for the whole document.
    """
    digest = hashlib.sha256()
    digest.update(provider.encode())
    digest.update(role.encode())
    digest.update(model.encode())
    digest.update(prompts.PROMPT_VERSION.encode())
    digest.update(prompt.encode())
    if image is not None:
        digest.update(image.png)
    return digest.hexdigest()


def call_json(
    provider: Provider,
    role: str,
    payload: dict,
    schema: type[T],
    *,
    config: Config,
    budget: Budget | None = None,
    cache: Cache | None = None,
    recorder: Recorder | None = None,
    run_id: str = "adhoc",
    check: Callable[[T], str] | None = None,
) -> T:
    """Call one agent role and return validated output, or raise ContractError.

    `check` states what the schema cannot: a requirement about the answer's content
    rather than its shape. It returns an empty string when the answer is usable and
    the complaint otherwise, and a complaint goes down the same repair ladder as a
    validation error. A model that returns a well-formed object with the substance
    left out is a real failure mode of the cheap tiers, and it is not one a schema
    can describe.
    """
    model = config.model_for(role)
    prompt = prompts.render(config.prompts_dir, role, payload)
    key = cache_key(getattr(provider, "name", "unknown"), role, model, prompt)
    started = time.monotonic()

    cached = cache.get(key) if cache else None
    if cached is not None:
        try:
            result = schema.model_validate_json(cached)
        except ValidationError as error:
            raise ContractError(f"Cached output for '{role}' no longer matches its schema: {error}") from error
        _record(recorder, run_id, role, model, key, True, 0, started, ok=True)
        return result

    def usable(result: T) -> str:
        return check(result) if check else ""

    attempts = 0
    max_repairs = int(config.budget.get("max_repair_attempts", 1))
    # Attempt ladder: first try, then `max_repairs` repair calls carrying the
    # validation errors, then one fresh retry with the original prompt.
    ladder = ["initial"] + ["repair"] * max_repairs + ["retry"]
    last_error = ""
    last_raw = ""
    current_prompt = prompt

    for index, _stage in enumerate(ladder):
        if budget:
            budget.spend(role)
        attempts += 1
        raw = provider.complete(role, current_prompt, payload, model)
        last_raw = raw
        try:
            result = schema.model_validate_json(extract_json(raw))
            complaint = usable(result)
        except (ValidationError, ContractError, json.JSONDecodeError) as error:
            complaint = f"{type(error).__name__}: {error}"

        if complaint:
            last_error = complaint
            # The prompt is chosen for the attempt that comes next: a repair stage
            # carries the failure back, a retry starts clean from the original.
            following = ladder[index + 1] if index + 1 < len(ladder) else ""
            current_prompt = _repair_prompt(prompt, raw, last_error) if following == "repair" else prompt
            continue

        if cache:
            cache.put(key, result.model_dump_json())
        _record(recorder, run_id, role, model, key, False, attempts, started, ok=True)
        return result

    _record(
        recorder, run_id, role, model, key, False, attempts, started,
        ok=False, error=last_error, raw=last_raw,
    )
    raise ContractError(
        f"Role '{role}' failed to return valid {schema.__name__} after {attempts} attempts. "
        f"Last error: {last_error}"
    )


def call_text(
    provider: Provider,
    role: str,
    payload: dict,
    *,
    config: Config,
    image: PageImage | None = None,
    budget: Budget | None = None,
    cache: Cache | None = None,
    recorder: Recorder | None = None,
    run_id: str = "adhoc",
) -> str:
    """Call one role whose answer is prose, not JSON, and return it.

    The transcriber is the only such role: its output is the markdown of a page,
    and wrapping that in a JSON string would mean escaping a document's worth of
    newlines and quotes for a model that is already being asked to be careful.
    There is no repair ladder for the same reason - there is no schema to repair
    against, so a bad answer is a retry, and an empty one is a failure the caller
    handles by falling back to the text layer.
    """
    model = config.model_for(role)
    prompt = prompts.render(config.prompts_dir, role, payload)
    key = cache_key(getattr(provider, "name", "unknown"), role, model, prompt, image)
    started = time.monotonic()

    cached = cache.get(key) if cache else None
    if cached is not None:
        _record(recorder, run_id, role, model, key, True, 0, started, ok=True)
        return cached

    attempts = 0
    last_error = ""
    for _ in range(1 + int(config.budget.get("max_repair_attempts", 1))):
        if budget:
            budget.spend(role)
        attempts += 1
        try:
            text = provider.complete(role, prompt, payload, model, image)
        except Exception as error:
            last_error = f"{type(error).__name__}: {error}"
            continue
        if text.strip():
            if cache:
                cache.put(key, text)
            _record(recorder, run_id, role, model, key, False, attempts, started, ok=True)
            return text
        last_error = "The model returned nothing."

    _record(recorder, run_id, role, model, key, False, attempts, started, ok=False, error=last_error)
    raise ContractError(f"Role '{role}' returned no usable text after {attempts} attempts. {last_error}")


def _repair_prompt(original: str, raw: str, error: str) -> str:
    return (
        f"{original}\n\n"
        "---\n"
        "Your previous reply was not usable.\n\n"
        f"Previous reply:\n{raw[:MAX_RAW_IN_REPAIR]}\n\n"
        f"What was wrong:\n{error}\n\n"
        "Return only the corrected JSON object. No prose, no code fence commentary."
    )


def _record(
    recorder: Recorder | None,
    run_id: str,
    role: str,
    model: str,
    key: str,
    cache_hit: bool,
    attempts: int,
    started: float,
    *,
    ok: bool,
    error: str = "",
    raw: str = "",
) -> None:
    latency_ms = int((time.monotonic() - started) * 1000)
    call_log.log(
        logging.INFO if ok else logging.ERROR,
        "%s %s",
        run_id,
        describe_call(role, model, cache_hit, attempts, latency_ms, ok, error),
    )

    if recorder is None:
        return
    recorder.record_call(
        CallRecord(
            run_id=run_id,
            role=role,
            model=model,
            prompt_version=prompts.PROMPT_VERSION,
            prompt_hash=key,
            cache_hit=cache_hit,
            attempts=attempts,
            latency_ms=latency_ms,
            ok=ok,
            error=error,
            raw=raw[:MAX_RAW_IN_TRACE],
        )
    )
