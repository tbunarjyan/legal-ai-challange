# web

The lawyer-facing surface: a Next.js app over the Python API in `src/lps/api`.

Run both from the repository root:

```bash
make start        # API on :8000, app on :3000, or the next free port up from each
```

Both numbers are contended on a machine already running Docker or another Next app,
so `start` shifts up if it has to and prints what it chose. The API port it picked is
passed to the web app as `LPS_API_URL`, so the proxy below cannot end up aimed at
someone else's server.

Or run them separately, which is what you want when you are only changing one side:

```bash
make api          # uvicorn with reload, interactive docs at :8000/docs
make web          # next dev, expects the API on :8000
```

## How it talks to Python

`next.config.ts` rewrites `/api/*` to the FastAPI process, so the browser only ever
sees one origin. There is no base URL to configure in the client, no CORS preflight
on the hot path, and the SSE stream at `/api/jobs/:id/events` arrives as a
same-origin response.

Everything goes through `lib/api.ts`. Types live in `lib/types.ts`, hand-written and
narrowed to what the UI reads — the API's own schema is the Pydantic models, and
`/docs` is the place to read those.

## Watching a long run

A learn or generate run takes a minute or more on a live backend, so it is a job
rather than a request: `POST /api/learn` returns a job id immediately and
`hooks/use-job.ts` follows the stage events over SSE. The hook also polls the job,
which is not redundant — a dropped stream should not leave a finished run spinning.

## Where the code came from

The design system, the dashboard shell, the sidebar and the `components/ui`
primitives are adapted from a Next.js app in a neighbouring project (shadcn
new-york, Tailwind v4 `@theme` tokens, Radix). What was not carried over:

- **The brand palette.** The token structure is the same; the colours are this
  project's own, because the originals are another company's brand.
- **The AG Grid wrapper.** Nothing here is longer than a few dozen rows or edited in
  place, so `components/data-grid.tsx` is a sortable table over the shadcn primitive
  instead. If a screen ever needs virtualisation or cell editing, that wrapper is
  still the answer.

## Conventions

- **Numeric guards are explicit.** Write `{rows.length > 0 && …}`, never
  `{rows.length && …}` — the second renders a literal `0` when the list is empty.
  Biome's `noLeakedRender` is off because it cannot tell a string guard from a
  numeric one and flagged two dozen safe ones; this convention is what makes that
  safe, so keep to it.
- `components/ui/**` is vendored. It is linted more loosely on purpose and should
  stay replaceable from the shadcn registry.
- **Internal names get read through `lib/labels.ts`.** Variable and stage names arrive
  as `plaintiff_employee_id` and `TEMPLATE_QA`; `humanize` turns them into "Plaintiff
  employee ID" and "Template QA". The raw name still shows where it has to be matched
  against something — a `{{slot}}` in a pattern, an element id in a check.
- **The intake form and the last document survive navigation.** Generate keeps both in
  session storage, keyed by template id, because a filled form and a drafted document
  are expensive and a lawyer will leave the page to check a clause. Session rather than
  local storage, so a draft cannot resurface days later looking current.

## Checking it

```bash
make test-web     # typecheck, lint, production build
```

`scripts/` holds two Playwright scripts used while building this: `screenshots.mjs`
photographs every page, and `smoke.mjs` / `smoke-generate.mjs` drive a real learn and
a real generate run through the browser. Both force the offline backend, so they cost
nothing. They need a local Chrome and both servers running.
