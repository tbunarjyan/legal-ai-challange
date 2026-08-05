# Every target sets up the environment it needs, so `make start` works from a
# fresh clone. Commands run offline unless the target says otherwise: a live
# target passes --provider explicitly rather than relying on auto-detection,
# because "whichever key happens to be in .env" is not a thing to bill by accident.

VENV    := .venv
PYTHON  := $(VENV)/bin/python
LPS     := $(VENV)/bin/lps
STAMP   := $(VENV)/.installed
WEB     := web
WEB_STAMP := $(WEB)/node_modules/.installed
PROVIDER ?= fake
TYPE     ?= all
FACTS    ?= examples/dps_neumann.yaml
PDFS     ?= samples/real
# Where the two servers start looking. `start` shifts up from here if a port is
# taken, which on a machine already running Docker or another Next app is normal.
API_PORT ?= 8000
WEB_PORT ?= 3000

.DEFAULT_GOAL := help
.PHONY: help start api web setup live ingest ingest-live demo demo-live eval calibrate test test-web providers learn generate reset clean clean-cache

help:  ## Show the targets
	@echo "Legal Pattern System"
	@echo
	@grep -hE '^[a-z-]+:.*?##' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  \033[1m%-13s\033[0m %s\n", $$1, $$2}'
	@echo
	@echo "  Variables: PROVIDER=fake|openai|anthropic|gemini|cursor  TYPE=dps|cfd|all"
	@echo "             FACTS=path/to/case.yaml  PDFS=path/to/pdfs"

# Both servers, one Ctrl-C. The API is backgrounded and killed with the web server
# through a trap, because a stray uvicorn holding the SQLite file is a confusing
# thing to debug the next morning. Ports shift up if the defaults are taken, and the
# chosen API port is handed to the web app so the proxy cannot point at the wrong one.
start: $(STAMP) $(WEB_STAMP)  ## Run the app in a browser: upload filings, learn, draft, review
	@set -e; \
	  api=$$($(PYTHON) scripts/free_port.py $(API_PORT)); \
	  web=$$($(PYTHON) scripts/free_port.py $(WEB_PORT)); \
	  echo "API  on http://localhost:$$api  (docs at /docs)"; \
	  echo "App  on http://localhost:$$web   - Ctrl-C stops both"; \
	  ( sleep 4; command -v open >/dev/null 2>&1 && open http://localhost:$$web || true ) >/dev/null 2>&1 & \
	  trap 'kill 0' EXIT INT TERM; \
	  $(VENV)/bin/uvicorn lps.api:app --port $$api --log-level warning & \
	  cd $(WEB) && LPS_API_URL=http://127.0.0.1:$$api ./node_modules/.bin/next dev --turbopack --port $$web

api: $(STAMP)  ## Run only the Python API, with reload and interactive docs
	$(VENV)/bin/uvicorn lps.api:app --port $(API_PORT) --reload

# LPS_API_URL is passed through so this works against an API on a shifted port too.
web: $(WEB_STAMP)  ## Run only the web app. Expects the API on $(API_PORT)
	cd $(WEB) && LPS_API_URL=http://127.0.0.1:$(API_PORT) ./node_modules/.bin/next dev --turbopack --port $(WEB_PORT)

setup: $(STAMP) $(WEB_STAMP)  ## Install the Python package and the web app
	@echo "Ready. Run 'make start' for the app, or 'make demo' for the pipeline."

# The stamp file tracks pyproject rather than the venv directory, so editing
# dependencies reinstalls and nothing else does.
$(STAMP): pyproject.toml
	@test -d $(VENV) || uv venv --python 3.11
	uv pip install --python $(PYTHON) -e ".[dev]"
	@touch $(STAMP)

$(WEB_STAMP): $(WEB)/package.json
	cd $(WEB) && pnpm install
	@touch $(WEB_STAMP)

live: $(STAMP)  ## Install the four backend SDKs, for running on real models
	uv pip install --python $(PYTHON) -e ".[dev,live]"
	@test -f .env || cp .env.example .env
	@echo "Put a key in .env, then: make providers"

ingest: $(STAMP)  ## Transcribe PDFs to markdown. Offline this reads the text layer, free
	$(LPS) -v ingest $(PDFS) --provider $(PROVIDER)

# One model call per page. `make ingest-live PDFS=samples/real` is 25 pages, which
# is a couple of cents on the cheap tier at the default DPI.
ingest-live: $(STAMP)  ## Transcribe PDFs with a real vision model. Billed per page
	$(LPS) -v ingest $(PDFS) --provider $(if $(filter fake,$(PROVIDER)),openai,$(PROVIDER))

demo: $(STAMP)  ## Learn, approve, generate and check both document types, offline and free
	$(LPS) demo --reset --provider $(PROVIDER)

demo-live: $(STAMP)  ## The same run on a real model. Billed. PROVIDER=openai by default
	$(LPS) demo --provider $(if $(filter fake,$(PROVIDER)),openai,$(PROVIDER))

eval: $(STAMP)  ## Leave-one-out reconstruction and the seeded corruption suite
	$(LPS) eval $(TYPE) --details --provider $(PROVIDER)

calibrate: $(STAMP)  ## Sweep the variant-merging threshold and show what each value costs
	$(LPS) calibrate $(TYPE) --provider $(PROVIDER)

test: $(STAMP)  ## Run the Python test suite
	$(PYTHON) -m pytest -q

test-web: $(WEB_STAMP)  ## Typecheck, lint and build the web app
	cd $(WEB) && ./node_modules/.bin/tsc --noEmit && ./node_modules/.bin/biome check . && ./node_modules/.bin/next build

providers: $(STAMP)  ## Which backends have a key, and whether their models resolve
	$(LPS) providers --check

learn: $(STAMP)  ## Learn one template from the sample corpus. TYPE=dps|cfd|all
	$(LPS) learn $(TYPE) --stages --provider $(PROVIDER)

generate: $(STAMP)  ## Draft a document from case facts. FACTS=examples/....yaml
	$(LPS) generate $(FACTS) --provider $(PROVIDER)

reset: $(STAMP)  ## Empty the database and the generated documents
	rm -f data/lps.db data/lps.db-wal data/lps.db-shm out/*.md
	@echo "Database and output cleared."

clean:  ## Remove the virtualenv, node_modules, the database and generated documents
	rm -rf $(VENV) .pytest_cache data/lps.db* out/*.md $(WEB)/node_modules $(WEB)/.next
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

# Not part of `clean`: the cache holds the answers of runs that were paid for, and
# a replay of a live run is worth more than the disk it occupies.
clean-cache:  ## Also drop the recorded model-call cache, so the next live run pays again
	rm -rf cache
