"""The HTTP API the web app is built on.

  app      - the FastAPI application and its routers.
  deps     - the config, store and cache one request needs.
  jobs     - long pipeline calls as watchable jobs, streamed over SSE.
  models   - the wire contract for anything the domain has no model for.
  routers  - one module per area, mirroring the CLI's commands.

Run it with `make api`, or `uvicorn lps.api:app --reload`.
"""

from __future__ import annotations

from lps.api.app import app, create_app

__all__ = ["app", "create_app"]
