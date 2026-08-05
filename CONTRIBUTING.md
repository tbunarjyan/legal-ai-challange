# Contributing

Thanks for taking an interest. This is a small project with strong opinions about a narrow
problem, so the most useful thing you can do before writing code is open an issue and say
what you are trying to change.

## Getting set up

You need Python 3.11+, [uv](https://github.com/astral-sh/uv) and
[pnpm](https://pnpm.io). Everything else installs itself.

```bash
make setup    # the Python package and the web app
make test     # 199 tests, offline, about eight seconds
make test-web # typecheck, lint and production build
make start    # both servers, browser opens on the app
```

**No API key is needed for any of this**, and none of it makes a network call. The offline
provider answers from the structured payload, so the tests, the demo and the evaluation are
deterministic and free. If you find yourself needing a key to run something, that is a bug —
please report it.

## What a good change looks like

Both suites have to pass, and neither is slow enough to justify skipping:

```bash
make test && make test-web
```

Beyond that:

- **Add a test that fails before your change.** The Python suite runs offline in seconds, so
  there is no excuse not to. For UI work, `web/scripts/smoke.mjs` and
  `web/scripts/smoke-generate.mjs` drive real runs through a browser against the offline
  backend.
- **Keep determinism where it is deterministic.** Parsing, alignment, rendering, arithmetic
  and validation are code and should stay code. If a change moves work from code into an
  agent, the pull request should say why the deterministic version cannot work.
- **New tunables go in `config.yaml`**, with a comment saying what changing them does. The
  project's rule is that a developer can retune the system from one file.
- **Follow the comment style already in the files.** Comments here explain constraints and
  trade-offs the code cannot show. They do not narrate what the next line does.

## Conventions

Python is formatted and linted with [Ruff](https://docs.astral.sh/ruff/), and every structure
that crosses a boundary is a Pydantic model in `src/lps/schemas/`. The front end is checked
with [Biome](https://biomejs.dev); `web/README.md` documents the conventions specific to it,
including a couple of lint rules that are off on purpose and what keeps that safe.

Prompts live in `prompts/` and are versioned. Changing one is a behavioural change, so say so
in the pull request and re-run `make eval` if the change could move the numbers.

## Reporting a bug

Please include what you ran, which provider was active (`lps providers`), and the run id if
there is one — `lps run show <run-id>` prints the full stage timeline and every model call,
which usually contains the answer.

## Security

If you find something with security implications, please do not open a public issue. Email
the maintainer instead.
