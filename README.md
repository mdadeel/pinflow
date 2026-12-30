# PinFlow — Pinterest Automation Platform

**Automate your Pinterest workflow with AI-generated pin metadata, scheduling and publishing through the official Pinterest v5 API.**

```
watch folder / web upload ──► SQLite (pins) ──► analyzer (LLM vision → title, description, tags, board)
                                                   │
                         web UI (Next.js) ◄── FastAPI /api + /ws ──► scheduler ──► Pinterest v5 API
```

> **Build status:** some commands reference modules that are not in this repository
> (see [Not available in this build](#not-available-in-this-build)). `scan`, `web2api`,
> `process-csv`, `export-csv`, `retry-failed` and `POST /api/pipeline/run` report
> "not available in this build" instead of running.

---

## Quick start

```bash
# 1. Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate

# 2. Install the package in development mode
pip install -e ".[dev]"

# 3. Copy the environment file and fill in required keys
cp .env.example .env
# - OPENROUTER_API_KEY: required for AI vision metadata generation
# - PINTEREST_ACCESS_TOKEN: required for publishing to Pinterest
# - PINTEREST_BOARD_ID: fallback board ID

# 4. Start the backend server (binds to 127.0.0.1:8000 by default)
./venv/bin/python -m pinterest_automation.main serve

# 5. Start the frontend (separate terminal)
cd pinterest-web
npm ci             # first time only
npm run dev        # http://localhost:3000
```

---

## Environment Variables (`.env`)

Defaults below are the ones in `pinterest_automation/config/settings.py`.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `OPENROUTER_API_KEY` | yes, unless `LLM_API_KEY` or `LLM_PROVIDERS` is set | — | API key for AI vision metadata generation via OpenRouter |
| `PINTEREST_ACCESS_TOKEN` | **yes** (to publish) | — | Pinterest user access token (scopes: `boards:read`, `pins:read`, `pins:write`, `user_accounts:read`) |
| `PINTEREST_BOARD_ID` | no | — | Fallback board ID when AI category mapping doesn't match |
| `OPENROUTER_MODEL` | no | `google/gemini-2.5-flash` | Vision model used for metadata generation |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` / `LLM_PROTOCOL` | no | OpenRouter URL / — / — / `openai` | Single custom OpenAI-chat or Anthropic-messages endpoint |
| `LLM_PROVIDERS` | no | — | JSON list of providers for automatic failover (see `.env.example`) |
| `ANALYSIS_WORKERS` | no | `3` | Number of concurrent LLM calls during analysis |
| `BATCH_SIZE` | no | `25` | Pins analyzed per batch |
| `POSTS_PER_DAY` | no | `5` | Maximum pins posted per UTC day (scheduled + already published) |
| `POST_HOURS` | no | `8,11,14,17,20` | UTC hours used as posting slots |
| `WATCH_DIR` | no | `images` | Folder scanned for new images |
| `IMAGES_DIR` | no | `pinterest_automation/storage/images` | Where web uploads are stored |
| `DB_URL` | no | `sqlite:///pinterest_automation/data.db` | SQLAlchemy database URL |
| `BOARD_OVERRIDES` | no | `{}` | JSON map of AI category → Pinterest board ID, e.g. `{"Lofi":"1234567890"}` |
| `HOST` / `PORT` | no | `127.0.0.1` / `8000` | Address `serve` binds to. Use `0.0.0.0` only behind a firewall and with `API_KEY` set |
| `API_KEY` | no (recommended) | — | When set, every `/api/*` request needs an `X-API-Key` header (401 otherwise) |
| `ALLOWED_ORIGINS` | no | `http://localhost:3000` | Comma-separated CORS origins |
| `WS_SECRET` | no | — | Token required on `/ws` when set (the web UI does not send it yet) |
| `NEXT_PUBLIC_API_URL` / `NEXT_PUBLIC_API_KEY` | no | `http://localhost:8000` / — | Frontend settings. `NEXT_PUBLIC_*` values are inlined into the browser bundle, so the key is readable by anyone who can load the UI: use it only as a local, single-user shared token |

### Not available in this build

Commit `b3e0c02` made `main.py` depend on modules and settings that were never committed
(`processors.csv_pipeline`, `services.gemini_sidecar`, `exporters.csv_export_service`,
`services.retry_service`, `image_watcher.ingest_raw_images`, and the `RAW_IMAGES_DIR` /
`GEMINI_WEB2API_MODEL` settings). Until they are committed or the commands are removed:

| Command / endpoint | Behaviour |
|---|---|
| `scan`, `web2api`, `process-csv`, `export-csv`, `retry-failed` | log "not available in this build" and exit with code 3 |
| `run-once` | skips the scan step with a warning, then analyzes, schedules and publishes pins already in the database |
| `daemon` | runs without the 5-minute scan job (nightly report only) |
| `serve` | starts without the Gemini sidecar |
| `POST /api/pipeline/run` | responds `501` before doing any work |

Images uploaded through the web UI (`POST /api/uploads`) are still ingested normally.
The web navigation also links to `/exports`, `/settings`, `/errors`, `/gallery` and `/profile`,
which have no pages in this repository yet (they show a 404).

> ⚠️ **Do not commit `.env` or `mini.md`** — these contain API keys and are listed in `.gitignore`. The `mini.md` file holds personal API keys and must never be committed or shared.

---

## Pinterest API Token

1. Create/choose an app at the [Pinterest developer console](https://developers.pinterest.com/).
2. Generate a user token with scopes: `boards:read`, `pins:read`, `pins:write`, `user_accounts:read`.
3. Paste it as `PINTEREST_ACCESS_TOKEN` in `.env`.
4. Tokens expire (~30 days): regenerate and replace when publishing starts failing auth.

---

## Usage

```bash
# Scan folder for new images and register in database (not available in this build)
./venv/bin/python -m pinterest_automation.main scan

# Generate AI metadata via OpenRouter (or another configured provider)
./venv/bin/python -m pinterest_automation.main analyze [--limit N]

# Assign scheduling slots (pins must be status `ready`)
./venv/bin/python -m pinterest_automation.main schedule [--limit N]

# Publish one pin immediately
./venv/bin/python -m pinterest_automation.main publish-now --id 42

# Run one full cycle: scan + analyze + schedule + publish due (scan is skipped in this build)
./venv/bin/python -m pinterest_automation.main run-once

# Long-running scheduler loop (daemon mode)
./venv/bin/python -m pinterest_automation.main daemon

# Serve the API, WebSocket and server-rendered dashboard on 127.0.0.1:8000
./venv/bin/python -m pinterest_automation.main serve

# Sync analytics for published pins
./venv/bin/python -m pinterest_automation.main sync-analytics --days 30

# Generate daily/weekly report
./venv/bin/python -m pinterest_automation.main report --kind daily
```

---

## Pipeline States

```
pending ────► ready ────► scheduled ────► published
   │              │
   └──────(retries)──────► failed    MAX_RETRIES=5 → terminal
```

- Schedules live in SQLite, so runs are restart-safe.
- Failed publishes back off and retry up to `MAX_RETRIES` before the pin becomes permanently failed.
- A publish that may have reached Pinterest (5xx, timeout, or a success response without a pin id) is marked `failed` instead of retried, so it cannot create a duplicate. Check the board, then use **Retry** in the UI.
- **Retry** keeps a pin's metadata if the attempt fails; **Reset** is the explicit wipe.

---

## Frontend (pinterest-web)

A Next.js 16 SPA providing:
- Drag-drop upload with SHA-256 duplicate detection
- Kanban queue: drag pins between **Uploaded / Ready / Scheduled / Published / Failed**
- Visual calendar scheduler (`/calendar`)
- Analytics center (`/analytics`) with click/save/impression tracking
- Live activity feed over WebSocket (`/ws`)
- Pin editor: review/generate/approve pipeline steps

### Run

```bash
# Terminal 1 — backend (serves /api/* and /ws on :8000)
./venv/bin/python -m pinterest_automation.main serve

# Terminal 2 — frontend
cd pinterest-web
npm run dev        # http://localhost:3000
```

The frontend expects the API at `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). CORS allows only `http://localhost:3000`.

---

## AI Provider Configuration

The metadata generator (`analyzer`) calls an LLM. Default is OpenRouter (`OPENROUTER_API_KEY`).

Other OpenAI-chat or Anthropic-messages compatible providers can be configured via:
- `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_PROTOCOL`
- `LLM_PROTOCOL` is `openai` (chat/completions) or `anthropic` (messages)

See `.env.example` for the full schema.

---

## Development & Commands

```bash
# Frontend lint, tests & build
cd pinterest-web && npm ci && npm run lint && npm test && npm run build

# Backend tests and lint (ruff is in the dev extra)
./venv/bin/python -m pytest
./venv/bin/python -m ruff check .
```

CI (`.github/workflows/ci.yml`) runs the same checks on every push and pull request.

---

## Limitations

- Alt text is stored locally only — Pinterest v5 create-pin has no `alt_text` field.
- `post_hours` are UTC.
- Single Pinterest account per instance.
- Analytics window = since each pin's publish date.
- Duplicate detection compares stored SHA-256 `image_hash` values, so it only finds byte-identical files. Perceptual near-duplicate detection would need a pHash and is out of scope.

---

## License

MIT License. See `LICENSE` for details.