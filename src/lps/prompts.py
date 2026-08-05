"""Prompt loading.

Prompts live in files under prompts/ so they are reviewable and versioned in git
rather than buried in string literals. The file name carries the version, and the
version is recorded with every call in the trace.
"""

from __future__ import annotations

import json
from pathlib import Path

from lps.settings import setting

PROMPT_VERSION: str = str(setting("agents.prompt_version"))


def prompt_path(prompts_dir: Path, role: str) -> Path:
    return prompts_dir / f"{role}.{PROMPT_VERSION}.md"


def render(prompts_dir: Path, role: str, payload: dict) -> str:
    """Fill the {{PAYLOAD}} placeholder of a prompt file with the call input."""
    path = prompt_path(prompts_dir, role)
    if not path.exists():
        raise FileNotFoundError(f"Missing prompt file: {path}")
    body = path.read_text()
    return body.replace("{{PAYLOAD}}", json.dumps(payload, indent=2, ensure_ascii=False))
