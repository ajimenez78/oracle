# Oracle

Oracle connects to your Notion workspace and helps you organize unstructured pages and notes with the **PARA method** (Projects, Areas, Resources, Archives). An AI reads the pages you select, proposes where each one should go and explains why. You review the proposals, choose the destination and approve what gets applied. Oracle never changes Notion without your approval, and every applied batch can be undone.

## Status

MVP in development. The backend API is built first; the frontend consumes it through the contract in [`openapi.yaml`](openapi.yaml).

Why the project looks like this, and what changed from the original idea, is explained in [`docs/product_feedback/product_feedback.md`](docs/product_feedback/product_feedback.md).

## How it works

1. **Connect.** The user signs in with Notion (OAuth 2.0) and chooses which pages Oracle can access.
2. **Confirm the PARA structure.** Oracle suggests which pages the user already uses as Projects, Areas, Resources and Archives, whatever their names. The user confirms or corrects them, and can ask Oracle to create the ones that are missing.
3. **Select.** The user picks the pages to organize (the `scope`).
4. **Propose.** Oracle analyzes those pages in the background and proposes a PARA destination for each one. Ambiguous pages get several options, each with a short reason, plus a suggested one.
5. **Review and apply.** The user chooses a destination for each change and approves only the ones they want. Oracle moves those pages and records where each one was before.
6. **Undo.** The user can revert an applied batch. If a page was moved manually in Notion after the batch, Oracle reports a conflict instead of overwriting it.

## Product rules

- **Human in the loop.** The AI only proposes. Nothing is written to Notion until the user approves it.
- **Only moves, with one exception.** Oracle changes a page's parent. It never edits content, renames or deletes pages. The only pages it creates are empty PARA root pages that are missing, each one expressly approved by the user. Undo does not delete them.
- **The structure is never assumed.** The AI suggests the PARA pages; only the ones the user confirms are used as destinations, together with their existing subpages.
- **Traceable and reversible.** Before moving a page, Oracle stores its original parent so the whole batch (`changeSetId`) can be undone.
- **On demand.** Everything runs when the user asks. There is no background sync and no automatic change.

### Out of scope for the MVP

- Conversational chatbot over the notes.
- Autonomous agents.
- Automatic generation of drafts or content.
- Automatic or scheduled background synchronization.
- Sources other than Notion.

## API

Base URL: `/api`. All endpoints use `application/json`, except the OAuth redirects. The full contract, with request and response schemas and error codes, is in [`openapi.yaml`](openapi.yaml) and is the single agreement between frontend and backend.

| Method | Path | Result | What it does |
|---|---|---|---|
| `GET` | `/api/auth/notion` | Redirect | Starts the Notion OAuth flow. |
| `GET` | `/api/auth/notion/callback` | Redirect | Exchanges the OAuth code for a Notion token and creates the user session. |
| `GET` | `/api/pages` | `200` | Lists the pages the user authorized, so the frontend can build the `scope`. |
| `GET` | `/api/structure` | `200` | Returns the confirmed PARA structure and which categories are missing or no longer available. |
| `PATCH` | `/api/structure` | `200` | Saves the pages the user confirmed or corrected. Does not change Notion. |
| `POST` | `/api/structure/detect` | `200` | The AI suggests a page for each PARA category. Saves nothing. |
| `POST` | `/api/structure/pages` | `200` | Creates in Notion the missing root pages the user approved. |
| `POST` | `/api/proposals` | `202` | Starts an asynchronous analysis of the pages in `scope`. Returns the proposal `id` with status `processing`. |
| `GET` | `/api/proposals/{id}` | `200` | Returns the proposal status (`processing`, `ready`, `failed`) and its changes with options. Read only. |
| `POST` | `/api/proposals/{id}/apply` | `200` | Applies only the approved changes, each to the destination the user chose. Returns a `changeSetId`. |
| `POST` | `/api/changes/{id}/undo` | `200` | Reverts an applied batch, unless a page was moved again in Notion afterwards. |

## Architecture

```
Frontend ──> API Gateway ──> AWS Lambda (Flask) ──> Notion API
                                   │           └──> OpenAI API
                                   └──> Persistence (DynamoDB)
```

- **One Flask app behind API Gateway.** Flask handles routing inside a single Lambda function, wrapped with `serverless-wsgi`. This is already set up in [`serverless.yml`](serverless.yml) and [`src/app.py`](src/app.py).
- **Frontend and API share a domain.** CloudFront serves the site and sends `/api/*` to API Gateway, so the browser sends the `SameSite=Lax` session cookie and the API needs no CORS. `FRONTEND_URL` and `NOTION_REDIRECT_URI` must use that domain, not the API Gateway one, or the cookies are set on the wrong site. The distribution is defined in the frontend repository (`infra/hosting.yml`).
- **Proposals are asynchronous.** API Gateway cuts requests at 29 seconds, and analyzing several pages with an LLM can take longer. `POST /api/proposals` stores the request, answers `202 Accepted` right away and the analysis runs in the background. The frontend polls `GET /api/proposals/{id}` until it is `ready` or `failed`.
- **AI only where it is needed.** The LLM classifies pages and explains its choices (OpenAI Structured Outputs, so the response always matches a JSON schema). Applying and undoing are plain Notion API calls, so they are predictable.

### Stack

| Area | Choice |
|---|---|
| Language | Python 3.12 |
| Web framework | Flask |
| Hosting | AWS Lambda (arm64) behind API Gateway, deployed with Serverless Framework v4 |
| Notion | Official REST API, OAuth 2.0 public integration |
| AI | OpenAI API with Structured Outputs |
| Persistence | DynamoDB: sessions and the PARA structure; proposals and change batches are planned |

### Open technical questions

- **Moving pages in Notion.** `POST /v1/pages/{id}/move` accepts a page or a data source as the new parent, not the workspace. So a page that was at the top level can be moved, but the API offers no documented way to undo that move. Decide what to do with those pages before building `apply` and `undo` ([docs](https://developers.notion.com/reference/move-page)).
- **Creating root pages in Notion.** Checked in the [Notion docs](https://developers.notion.com/reference/post-page) on 2026-12-22: a public OAuth integration can create pages at the top level of the workspace (`parent: {"workspace": true}`), where they are private; an internal one cannot. It needs the *Insert content* capability, and Notion answers 403 without it. After changing the capabilities, [users must sign in again](https://developers.notion.com/reference/capabilities). Still to test: that Oracle can access the pages it creates, which the docs do not state.
- **Revoked Notion access.** If the user removes Oracle in Notion, Notion answers 401 and `GET /api/pages` returns a `502 notion_error`. It should return `401 unauthorized` so the frontend asks the user to log in again; this comes with the Notion token refresh work.
- **Background work.** How the analysis runs after the `202` (asynchronous Lambda invocation or a queue) is decided when that endpoint is built.

## Repository layout

```
openapi.yaml           API contract (OpenAPI 3.0.3)
src/app.py             Entry point: builds the app for Lambda and `flask run`
src/oracle_api/        Backend API package
  __init__.py          App factory (create_app)
  authentication.py    Reads the session of the current request (require_session)
  config.py            Settings read from environment variables
  dynamodb.py          Access to DynamoDB, shared by the stores
  errors.py            ApiError and error handlers (contract error format)
  llm.py               OpenAI API client (the only module that calls OpenAI)
  notion.py            Notion API client (the only module that calls Notion)
  sessions.py          Session model and session stores
  structure.py         Finds the pages of the PARA structure
  structure_store.py   Stores of the confirmed PARA structure
  routes/              One blueprint per resource, under /api
tests/                 pytest suite
src/oracle/            Original proof of concept (read-only reference)
openspec/              Specs and change history (OpenSpec workflow)
docs/                  Product research and historical design documents
serverless.yml         Lambda and API Gateway configuration
requirements.txt       Dependencies packaged into Lambda
requirements-dev.txt   Local development and test dependencies
pyproject.toml         pytest settings and the proof of concept's environment
```

## Local development

Requires Python 3.12 (the Lambda runtime). With [uv](https://docs.astral.sh/uv/):

```
uv venv --python 3.12 .venv
uv pip install --python .venv -r requirements-dev.txt
cp .env.example .env
```

Fill in `.env`. The app does not start if a required variable is missing:

| Variable | Value |
|---|---|
| `ORACLE_ENVIRONMENT` | `development`, `test` or `production` |
| `NOTION_CLIENT_ID` | OAuth client ID of the Notion integration |
| `NOTION_CLIENT_SECRET` | OAuth client secret of the Notion integration. Never commit or share it |
| `NOTION_REDIRECT_URI` | `http://localhost:5000/api/auth/notion/callback` (also registered in the Notion integration) |
| `FRONTEND_URL` | Where the OAuth callback sends the user back, for example `http://localhost:3000` |

Run the tests:

```
.venv/Scripts/python -m pytest        # Windows
.venv/bin/python -m pytest            # macOS / Linux
```

Run the API on http://localhost:5000 (for example `GET /api/health`):

```
flask --app app:app run --debug       # with the venv active and PYTHONPATH=src
```

In VS Code, the **Oracle API (Flask)** and **Oracle tests (pytest)** launch configurations in `.vscode/launch.json` run both with the debugger attached.

To run the API through the Lambda handler with an emulated API Gateway (`serverless offline start`), and to deploy it, see [`README-SERVERLESS.md`](README-SERVERLESS.md).

Every package the Lambda code imports must be listed in `requirements.txt`. Development-only packages go in `requirements-dev.txt`. `pyproject.toml` and `uv.lock` are not used for the Lambda package.

### DynamoDB Local (optional)

Without `SESSIONS_TABLE_NAME` and `STRUCTURES_TABLE_NAME`, sessions and PARA structures are kept in memory and lost on restart. To run the same stores as in AWS, start DynamoDB Local (it needs Docker) and create the tables:

```bash
docker run --rm -d --name oracle-dynamodb -p 8000:8000 amazon/dynamodb-local

aws dynamodb create-table \
  --profile local \
  --endpoint-url http://localhost:8000 \
  --table-name oracle-local-sessions \
  --billing-mode PAY_PER_REQUEST \
  --attribute-definitions AttributeName=sessionHash,AttributeType=S \
  --key-schema AttributeName=sessionHash,KeyType=HASH

aws dynamodb create-table \
  --profile local \
  --endpoint-url http://localhost:8000 \
  --table-name oracle-local-structures \
  --billing-mode PAY_PER_REQUEST \
  --attribute-definitions AttributeName=workspaceId,AttributeType=S AttributeName=notionUserId,AttributeType=S \
  --key-schema AttributeName=workspaceId,KeyType=HASH AttributeName=notionUserId,KeyType=RANGE
```

`local` is an AWS CLI profile with made-up keys and a region (`aws configure --profile local`). Then uncomment the DynamoDB variables in `.env`. The tables disappear when the container stops.

## Privacy

- The text of the pages the user selects is sent to the AI provider (OpenAI) only to classify them.
- To detect the PARA structure, the titles and hierarchy of the pages the user authorized are sent to the AI provider, but not their text.
- The Notion integration needs to read content, to update it, because moving a page changes its parent, and to insert it, to create the missing PARA root pages.
- Notion tokens are stored on the server and are never logged or sent to the frontend.

## History

Oracle started as a RAG chatbot that answered questions from a Notion second brain. After talking with users, the team changed the MVP to the organization assistant described above.

- [`docs/PRODUCT_BRIEF.md`](docs/PRODUCT_BRIEF.md), [`docs/SPEC.md`](docs/SPEC.md) and [`docs/CLOUD_DESIGN.md`](docs/CLOUD_DESIGN.md) describe that original scope. They are kept as history and are no longer the source of truth.
- [`src/oracle/`](src/oracle/) holds the original proof of concept. `vectorize.py` contains a Notion reader (block traversal, pagination, retries) whose patterns can be reused. `run_chat.py` (Gradio + LangChain chat) is not part of the MVP.
