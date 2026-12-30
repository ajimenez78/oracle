# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Oracle is an MVP SaaS (frontend + backend API) that connects to Notion and helps users organize unstructured pages with the PARA method (Projects, Areas, Resources, Archives). An LLM proposes moves with reasons and alternatives; the user reviews, chooses and approves; Oracle applies only the approved moves and can undo them.

## Sources of truth

- **`README.md`**: product scope, rules, endpoints and architecture of the MVP.
- **`openapi.yaml`**: the API contract between frontend and backend. If code and contract disagree, the contract wins.
- **`docs/product_feedback/product_feedback.md`**: why the MVP is scoped this way.
- **History only:** `docs/SPEC.md`, `docs/PRODUCT_BRIEF.md` and `docs/CLOUD_DESIGN.md` describe the original RAG chatbot with microservices (ingestion, knowledge, chat, EventBridge, S3 Vectors). Do not follow that architecture and do not edit those files.

## Current state

- `src/app.py` only builds the app with `create_app()`. serverless-wsgi loads its `app` object in Lambda (`custom.wsgi.app: src/app.app`), so keep that name and location.
- `src/oracle_api/` is the API package: app factory in `__init__.py`, settings in `config.py`, `ApiError` and the error handlers in `errors.py`, and one blueprint per resource in `routes/`, all under the `/api` blueprint. `notion.py` is the only module that calls the Notion API. `sessions.py` holds the session model, the `SessionStore` protocol and its stores, with no Flask code; `authentication.py` reads the session of the current request with `require_session()`.
- Implemented so far: `GET /api/health`, `GET /api/auth/notion` (redirect to Notion with a `state` cookie against CSRF), `GET /api/auth/notion/callback` (checks `state`, exchanges the code for a Notion token and creates the user session), `GET /api/pages` (one batch of the pages the user shared, with Notion's cursor passed through as `cursor`/`nextCursor`), `POST /api/structure/detect` (the AI suggests a page for each PARA category; it saves nothing), and `GET` and `PATCH /api/structure` (read and confirm the PARA structure).
- Sessions: the callback creates a random session ID, stores the session under the SHA-256 hash of that ID, never the ID itself, and sends the ID in the `oracle_session` cookie (`HttpOnly`, `SameSite=Lax`, 7 days). Protected routes call `require_session()` first: it accepts that cookie or `Authorization: Bearer <id>` (the cookie wins) and raises a 401 `unauthorized` when the session is missing, unknown or expired, deleting expired ones. The store lives in `app.config["SESSION_STORE"]`: `DynamoDbSessionStore` when `SESSIONS_TABLE_NAME` is set (always in Lambda, defined in `serverless.yml`) and `InMemorySessionStore` otherwise (tests and local runs).
- DynamoDB sessions: the key is `sessionHash` and `expiresAt` is a Unix timestamp in seconds, the format the table TTL needs. The TTL can delete late, so `require_session()` always checks the expiry itself. Reads use `ConsistentRead`, so a request right after the login finds its session. `save()` turns AWS errors into `SessionStoreError`; the callback redirects with `error=internal_error`, and AWS errors in other routes become the generic 500.
- User identity: the session ID changes on every login, so user data must never be stored under it. `Session.notion_user_id` (from `owner.user.id` in the OAuth token response) is stable: identify a user's data in a workspace by `workspace_id` plus `notion_user_id`. Do not use `bot_id`: Notion does not document that it stays the same after a new authorization.
- Endpoints raise `ApiError(status, code, message, details)` with a code from the contract; they never build error responses themselves. The exception is the OAuth callback: the browser arrives from Notion, so it always redirects to `FRONTEND_URL`, with an `error` query parameter when something fails.
- Required environment variables are read with `require_env()` when the app is created (see `.env.example`). The Lambda variables are defined in `serverless.yml` (values from SSM Parameter Store, see `README-SERVERLESS.md`), never by hand in the console: a deploy replaces the whole set. Add a new required variable there before the code that needs it, or the whole API fails at startup. Secrets use `field(repr=False)` so they never appear in logs.
- Calls to Notion have a timeout, send `Notion-Version` (`NOTION_VERSION`, currently `2026-12-01`) and raise `NotionError`, whose message carries the status code but never the response body. Read-only calls go through `notion_session`, which retries 429, 5xx and 529 with `NOTION_RETRY`: 3 attempts in total, `Retry-After` capped at 5 seconds and read timeouts not retried, so the worst case stays under the 29-second API Gateway limit. It retries `POST` because `/v1/search` only reads: do not use it for calls that write to Notion. The OAuth token exchange is not retried on purpose: the code is single use, and the user can start the flow again.
- Routes turn a `NotionError` into `ApiError(502, "notion_error", ...)`. Known gap: a revoked Notion access (Notion answers 401) also becomes a 502, not a 401 that would send the user back to log in.
- Notion page objects are reduced to `NotionPage` by `to_notion_page()`. The title is the property whose `type` is `title` (its name changes between databases), joined from its rich text parts; a page without title gets `""`. The parent id is stored under a key named like `parent.type`, and `NOTION_PARENT_TYPES` maps that type to the contract `parentType`. Since Notion API version 2025-09-03, a page inside a database has a `data_source_id` parent (`dataSource` in the contract). An unknown parent type raises `KeyError`; `list_pages()` skips that page and logs only its id, so one odd page does not break the listing.
- Confirmed structure: `structure_store.py` holds the `StructureStore` protocol and its stores, in `app.config["STRUCTURE_STORE"]`: DynamoDB when `STRUCTURES_TABLE_NAME` is set, memory otherwise. It keeps one item per `workspaceId` and `notionUserId` with the page id of each category (`pageIds`), never the title. `GET /api/structure` reads the four pages from Notion in parallel with `get_page()`, which returns `None` for a page that was deleted or is not shared (`unavailable`) and raises `NotionError` for a failure, so a Notion outage never looks like a lost page. `PATCH` normalizes the ids as UUIDs before comparing them or using them in a Notion URL, checks the pages and only then saves.
- `dynamodb.py` opens the tables with short timeouts, for every store. A new table needs its own entry in `serverless.yml` (table, IAM statement and variable).
- `llm.py` is the only module that calls OpenAI. `ask_openai(messages, schema, settings)` uses the Responses API with a strict JSON Schema, reasoning effort `low` and `store=False` (OpenAI keeps responses for at least 30 days by default). The model is `OPENAI_MODEL`, `gpt-6-luna` if not set. The SDK retries once, with a 10-second timeout per attempt. Failures, refusals and incomplete answers raise `AnalysisError`, which routes turn into `ApiError(502, "analysis_failed", ...)`.
- PARA detection (`structure.py`): the AI gets the title and parent of each page, numbered from 1, never the text, and answers with a page number or `null` per category. A number that does not exist or is repeated in two categories gives `not_found`. `collect_pages()` reads at most 500 pages and asks for no new batch after 5 seconds; `truncated` tells when some were left out. Known gap: if Notion and OpenAI are both very slow, or OpenAI asks for a long `Retry-After`, the request can pass the 28-second Lambda timeout and be cut.
- Lambda packaging: the Lambda is arm64 and the CI runner is x86, so `pipCmdExtraArgs` in `serverless.yml` asks for arm64 wheels. Every package in `requirements.txt` needs one (or a pure Python wheel), or the deploy fails.
- `requirements.txt` holds the Lambda dependencies; `requirements-dev.txt` adds development and test tools. `pyproject.toml` holds the pytest settings; its dependencies and `uv.lock` belong to the proof of concept and are not packaged.
- `src/oracle/` is the original proof of concept. Treat it as a read-only reference and never import from it. `vectorize.py` has a Notion reader with timeouts, retries with backoff and jitter, pagination and error handling whose patterns can be reused.
- Tests: `python -m pytest` from the repo root, inside the `.venv` (Python 3.12). Every endpoint gets tests for its success and error responses. Tests never reach Notion, OpenAI or AWS: `test_dynamodb_sessions.py` and `test_structure_store.py` fake DynamoDB with `moto`, `test_notion.py` fakes HTTP with `responses`, `test_llm.py` runs the real OpenAI SDK over a fake `httpx2` transport, and route tests replace the `notion` functions with `monkeypatch` where they are imported (`oracle_api.routes.auth.exchange_code_for_token`, `oracle_api.routes.pages.list_pages`). Every test that registers a `responses` mock needs `@responses.activate`, or the request really goes out; retries are checked by counting `responses.calls`. Shared fixtures live in `tests/conftest.py`; the `session_store` and `structure_store` fixtures are the same stores the test app uses, so tests can save or inspect data directly; `logged_in_client` has a valid session and `fake_aws` starts `moto`. No linters yet.

## Product rules (binding)

- **Human in the loop:** never write to Notion without an explicit user approval. Proposal endpoints are read only.
- **Only moves, with one exception:** Oracle changes a page's parent. It never edits content, renames or deletes pages. The only pages it creates are empty PARA root pages that are missing, each one expressly approved by the user (`POST /api/structure/pages`). Undo does not delete them.
- **PARA structure:** the AI suggests which pages are Projects, Areas, Resources and Archives; only the user confirms them. Store the Notion page ids, never the names. Proposal destinations are the confirmed pages or their existing subpages.
- **Undo:** before moving a page, store its original parent. Undo works per batch (`changeSetId`) and must detect conflicts (the page was moved again after the batch) instead of overwriting them.
- **Out of scope:** chatbot, autonomous agents, automatic content generation, background sync. Do not build them.
- **Notion API limits first:** before implementing `apply` or `undo`, check in the official Notion docs which parent changes are supported and handle unsupported cases with a clear error.

## Engineering rules

- **English only** for every identifier: modules, classes, functions, variables, database tables, JSON keys and endpoints. JSON keys use camelCase as in the contract (`pageId`, `changeSetId`, `suggestedDestinationId`); Python code uses snake_case internally.
- **Contract first:** change `openapi.yaml` before implementing or changing an endpoint.
- **Respect the 29-second API Gateway limit:** any work that can take longer (LLM analysis of several pages) runs asynchronously and is polled by the client.
- **AI only where it is needed:** the LLM classifies and explains, using OpenAI Structured Outputs. Applying and undoing moves are plain Notion API calls without AI.
- **Keep session handling modular:** it must support an `HttpOnly` session cookie and `Authorization: Bearer <token>` until the frontend chooses.
- **Dependencies:** every package imported by Lambda code goes in `requirements.txt`. No LangChain and no Gradio in deployed code; call the provider SDKs directly. Explain why before adding a dependency or AWS resource.
- **Resilient external calls:** every call to Notion or OpenAI has a timeout and retries with backoff for 429 and 5xx.
- **Secrets and data:** never commit or log tokens, secrets or real Notion content. Tests never call real external services.
- When uncertain, state the assumption explicitly instead of guessing silently.

## Workflow

- Changes can be tracked with OpenSpec (`openspec/`, commands `/opsx:*`).
- Conventional commits.
- Day-to-day work happens on `develop`; `main` is the target branch for PRs.
