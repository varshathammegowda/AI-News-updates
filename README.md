# AI News Intelligence

AI News Intelligence collects AI focused RSS and Atom feeds, groups duplicate coverage, classifies and scores stories, and presents a searchable briefing. It keeps the original FastAPI, SQLAlchemy, and SQLite architecture and adds a React dashboard. AI enrichment is optional; feed collection and deterministic scoring continue when no LLM key is configured or the provider is unavailable.

## Features

- Configurable RSS/Atom sources with per-feed error handling and normalized metadata.
- Automatic hourly feed refresh while the backend is running, plus a manual dashboard refresh.
- Exact duplicate detection using normalized URLs, normalized headline hashes, and stable content hashes.
- Conservative similar-headline grouping that retains every publication and links related records to the original story.
- Rule-based category and AI-relevance classification, with optional structured LLM summaries and entities.
- Explainable deterministic importance scores from 1 to 10, optionally blended with a validated AI score.
- Filterable API and responsive React dashboard with search, source/category/date/importance filters, and top stories.
- SQLite schema upgrade on startup for existing local databases.

## Architecture

```mermaid
flowchart LR
  A[RSS / Atom sources] --> B[Fetcher and metadata normalization]
  B --> C[URL and headline exact matching]
  C --> D[Related story grouping]
  D --> E[Category and relevance rules]
  E --> F[Deterministic importance score]
  E -. optional .-> G[OpenAI-compatible enrichment]
  F --> H[(SQLite articles)]
  G -. validated result .-> H
  H --> I[FastAPI]
  I --> J[React dashboard]
```

Backend code is in `backend/app`: routes expose the API, SQLAlchemy models and database setup persist articles, and service modules handle feed fetching, normalization, deduplication, classification, enrichment, and scoring. `frontend` contains the Vite/React client.

## News processing

Each enabled feed is fetched independently. Titles, descriptions, links, authors, images, and publication dates are normalized; malformed entries are skipped and a failed source does not abort the other feeds.

Canonical URLs discard fragments, `www`, default ports, and common tracking parameters. Headline hashes ignore case, markup, punctuation, and repeated whitespace. For cross-publication coverage, normalized headlines are compared against recent records; a similarity threshold of 0.86 links likely matches with `duplicate_of_id` and a shared story key. Source records are preserved.

Category and relevance rules provide a local fallback. Without an LLM key, the summary uses the available feed description and leaves AI-only analysis fields empty. If `LLM_API_KEY` is configured, an OpenAI-compatible chat-completions endpoint may add a concise summary, why it matters, impact, entities, category, relevance, and score. Pydantic validation rejects malformed responses, and provider errors leave the deterministic result intact. The dashboard and latest-news API omit records classified as not AI relevant by default; use `relevant_only=false` to inspect them.

The deterministic score starts at 3/10. It adds 2.5 for major-impact terms, 1.5 for technical terms, 0.75 for novelty, 0.75 for broad potential impact, and 0.75 for an established or primary source; low-signal wording subtracts 2. The result is clamped to 1–10. When valid AI enrichment is available, the stored score blends 65% deterministic score with 35% AI score. The API returns the signals in `importance_reason`, and the dashboard exposes them on the score badge.

## Tech stack

- Python 3.10+, FastAPI, Pydantic, SQLAlchemy, SQLite
- `feedparser`, `httpx`, `beautifulsoup4`
- React 19 and Vite
- Pytest and Oxlint

## Configuration

Copy `backend/.env.example` to `backend/.env`. Keep real credentials there; `.env` and `.env.*` are ignored by Git, with `.env.example` allowed. The frontend only reads the public API base URL from `frontend/.env`; never put the LLM key in frontend variables.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./ai_news.db` | SQLAlchemy database URL |
| `NEWS_FETCH_TIMEOUT` | `15` | Per-feed request timeout in seconds |
| `NEWS_REFRESH_INTERVAL_MINUTES` | `60` | Automatic refresh interval while the backend runs |
| `NEWS_SOURCES` | built-in feeds | Optional JSON array of source name, URL, category, and enabled fields |
| `LLM_API_KEY` | empty | Optional provider key; `OPENAI_API_KEY` is also accepted |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible API base URL |
| `LLM_MODEL` | `gpt-4o-mini` | Chat-completions model identifier |
| `LLM_TIMEOUT` | `20` | Provider timeout in seconds |
| `LOG_LEVEL` | `INFO` | Python logging level |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000/api` | Browser-visible backend URL |

Example custom feeds:

```dotenv
NEWS_SOURCES=[{"name":"Example AI Lab","url":"https://example.com/feed.xml","category":"AI Research","enabled":true}]
```

## Run locally

Start the backend in one terminal. With `uv` (Python and requirements are provisioned on demand):

```powershell
cd backend
Copy-Item .env.example .env
uv run --python 3.12 --with-requirements requirements.txt python -m uvicorn app.main:app --reload
```

Or use an installed Python environment:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Start the dashboard in another terminal:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open the Vite URL shown in the terminal. If the API is hosted elsewhere, set `VITE_API_BASE_URL` in `frontend/.env` and restart Vite. SQLite tables are created and upgraded at backend startup.

Fetch feeds from the dashboard's **Refresh feeds** button or with:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/news/fetch
```

## API

Interactive documentation is at `http://127.0.0.1:8000/docs`.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health check |
| `GET` | `/api/news` | Search and filter articles; supports `page`, `limit`, `search`, `category`, `source`, `from_date`, `to_date`, `min_importance`, `relevant_only`, and `include_duplicates` |
| `GET` | `/api/news/{id}` | Article details |
| `GET` | `/api/news/trending` | Stories from the last 30 days ranked by related-source coverage and importance |
| `POST` | `/api/news/fetch` | Fetch enabled feeds |
| `GET` | `/api/categories` | Supported categories and counts |
| `GET` | `/api/sources` | Configured sources |
| `GET` | `/api/stats` | Article, importance, duplicate, and category counts |

Example:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/api/news?category=AI%20Models&min_importance=6&page=1&limit=12'
```

## Tests and checks

Run backend tests from `backend` (the `uv` form works without a separate Python install):

```powershell
uv run --python 3.12 --with-requirements requirements.txt python -m pytest -p no:cacheprovider
```

Run frontend checks from `frontend`:

```powershell
npm.cmd run lint
npm.cmd run build
```

## Future improvements

- Add migrations through Alembic as schema changes grow.
- Improve event similarity with multilingual embeddings and source-specific credibility configuration.
- Add historical trend windows and user-controlled saved topics.
