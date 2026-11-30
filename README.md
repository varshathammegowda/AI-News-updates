# AI News Intelligence

AI News Intelligence is a modular service for collecting and organizing news about the artificial intelligence industry. Step 1 establishes RSS/Atom ingestion, persistent article storage, deduplication, and a REST API. The AI enrichment and user-facing features are planned for later steps.

## Current functionality

- Fetches configurable RSS and Atom feeds with per-source error handling.
- Normalizes titles, descriptions, links, publication dates, authors, and available images.
- Stores articles in SQLite and prevents repeat inserts with a unique content hash.
- Provides paginated, filterable article queries plus source and statistics endpoints.
- Includes tests that mock feeds, so the test suite does not depend on live services.

## Architecture

The FastAPI entry point is `backend/app/main.py`. Routes are in `backend/app/routes/`; SQLAlchemy persistence is defined in `models.py` and `database.py`; Pydantic API response schemas are in `schemas.py`; and feed parsing and deduplication are isolated in `services/`. Configuration comes from environment variables and `.env`.

```text
ai-news-intelligence/
├── backend/
│   ├── app/
│   │   ├── routes/
│   │   └── services/
│   ├── tests/
│   ├── .env.example
│   └── requirements.txt
├── frontend/                 # reserved for a later step
├── .gitignore
├── LICENSE
└── README.md
```

## Install

Requires Python 3.10 or newer. From the project root, create and activate a virtual environment, then install the backend dependencies:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On macOS or Linux, use `python3 -m venv .venv` and `source .venv/bin/activate` instead.

## Configuration

The example environment file sets:

- `DATABASE_URL` — SQLAlchemy URL; SQLite is the default.
- `NEWS_FETCH_TIMEOUT` — per-feed HTTP timeout in seconds.
- `LOG_LEVEL` — Python logging level, such as `INFO` or `DEBUG`.
- `NEWS_SOURCES` — optional JSON array of sources with `name`, `url`, `category`, and `enabled` fields.

When `NEWS_SOURCES` is empty, a small set of public AI-focused feeds is used. Source categories are configurable, so additional categories such as AI News, AI Companies, AI Research, AI Models, AI Agents, AI Hardware, AI Startups, and AI Regulation can be added without changing the storage schema. Do not put credentials or secrets in source control.

## Run the API

From `backend`, with the virtual environment active:

```powershell
uvicorn app.main:app --reload
```

The SQLite database and tables are initialized when the application starts. The interactive API documentation is at <http://127.0.0.1:8000/docs>.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health status |
| `GET` | `/api/news?page=1&limit=20&category=AI%20Research&source=MIT&search=model` | List and filter articles |
| `GET` | `/api/news/{id}` | Retrieve an article |
| `POST` | `/api/news/fetch` | Fetch all enabled sources |
| `GET` | `/api/sources` | List configured sources |
| `GET` | `/api/stats` | Article and category counts |

For example:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/news/fetch
Invoke-RestMethod 'http://127.0.0.1:8000/api/news?page=1&limit=10'
```

## Tests

From `backend`, run:

```powershell
python -m pytest
```

All feed requests in tests are mocked; no external source needs to be online.

## Roadmap

- **Step 1 (current):** backend foundation, feed ingestion, deduplication, and API.
- **Step 2:** AI-generated summaries, topic classification, company/model tracking, and importance scoring.
- **Step 3:** trending detection, React dashboard, scheduled ingestion, and email notifications.
