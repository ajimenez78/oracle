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
- `src/oracle_api/` is the API package: app factory in `__init__.py`, settings in `config.py`, `ApiError` and the error handlers in `errors.py`, and one blueprint per resource in `routes/`, all under the `/api` blueprint. Only `GET /api/health` is implemented so far.
- Endpoints raise `ApiError(status, code, message, details)` with a code from the contract; they never build error responses themselves. Required environment variables are read with `require_env()` when the app is created.
- `requirements.txt` holds the Lambda dependencies; `requirements-dev.txt` adds development and test tools. `pyproject.toml` holds the pytest settings; its dependencies and `uv.lock` belong to the proof of concept and are not packaged.
- `src/oracle/` is the original proof of concept. Treat it as a read-only reference and never import from it. `vectorize.py` has a Notion reader with timeouts, retries with backoff and jitter, pagination and error handling whose patterns can be reused.
- Tests: `python -m pytest` from the repo root, inside the `.venv` (Python 3.12). Every endpoint gets tests for its success and error responses. No linters or persistence yet.

## Product rules (binding)

- **Human in the loop:** never write to Notion without an explicit user approval. Proposal endpoints are read only.
- **Only moves:** Oracle changes a page's parent. It never edits content, renames or deletes pages.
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
