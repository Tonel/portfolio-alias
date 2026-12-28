# Portfolio Atlas

Portfolio Atlas builds and displays a dataset from the public
[technical-articles portfolio](https://github.com/Tonel/technical-articles). It stores article,
client, platform, date, and metadata records in SQLite; downloaded article Markdown and operational
logs are kept separately. The responsive dashboard is a static site in the repository root and can
be published with GitHub Pages.

## Requirements

- Python 3.11 or newer
- Git
- `SCRAPE_DO_TOKEN` and an AI-provider API key for full article fetching and metadata extraction

The credentials are only needed when running the full sync locally. Keep them in `.env`, which is
git-ignored; never commit or publish the file.

## Install

From the repository root, create a virtual environment and install the project with its development
tools.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

**macOS / Linux**

```shell
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
cp .env.example .env
```

Edit `.env` and set `SCRAPE_DO_TOKEN` and an AI API key before a full sync. OpenAI is the default
provider: set `OPENAI_API_KEY` and, optionally, `OPENAI_MODEL` (default `gpt-6-luna`). To use
OpenRouter, Prime Inference, or another OpenAI-compatible service, set `AI_PROVIDER=compatible`,
`AI_API_KEY`, `AI_MODEL`, and `AI_BASE_URL`. Prime team billing additionally uses `PRIME_TEAM_ID`;
the pipeline sends it only to Prime's API endpoint.
For example, OpenRouter uses `https://openrouter.ai/api/v1`; its model IDs are listed at
[openrouter.ai/models](https://openrouter.ai/models). See `.env.example` for the available settings.

Initialize the local databases:

```shell
portfolio-atlas init
```

## Update the portfolio data

The automatic portfolio-sync GitHub Action has been removed. Refresh the dataset manually from the
repository root whenever the source portfolio changes:

1. Pull the latest source and portfolio changes:

   ```shell
   git pull
   ```

2. Activate `.venv` if it is not already active, then run a full incremental sync:

   ```shell
   portfolio-atlas sync
   ```

   The sync discovers added or changed portfolio links, fetches article content, extracts metadata,
   updates `data/portfolio.sqlite3`, and removes database entries for links no longer present in the
   portfolio. A normal sync skips articles whose metadata is already complete.

3. Review the local changes and run the checks:

   ```shell
   python -m pytest
   python -m ruff check src tests
   python -m ruff format --check src tests
   ```

4. Commit and push the updated database with any intended code or dashboard changes. To publish
   with GitHub Pages, open **Settings → Pages**, choose **Deploy from a branch**, select `main` or
   `master`, and choose `/(root)`. There is no GitHub Actions deployment workflow.

Useful sync variations:

```shell
# Check portfolio discovery and added-at dates without fetching articles or calling OpenAI
portfolio-atlas sync --discover-only

# Smoke test only the first five entries (limited runs do not prune removed rows)
portfolio-atlas sync --discover-only --limit 5

# Re-fetch and re-extract metadata for existing articles
portfolio-atlas sync --reprocess

# Stop scheduling new articles after the first processing failure
portfolio-atlas sync --fail-fast
```

Confirmed 404/410 responses are marked offline. Transient failures are not. Up to five already
running articles may finish after a fail-fast error. `MAX_CONCURRENT_ARTICLES` can lower the worker
count to between one and five.

## Dashboard

The static dashboard lives in the repository root. It includes publication metrics, timeline charts, client/site
and topic breakdowns, and a searchable, filterable article index. It reads the SQLite database in
the browser using SQLite WASM. Dark mode is the default for new visitors; the theme toggle saves an
explicit preference in the browser.

To preview the current local database, serve the repository over HTTP:

```shell
python -m http.server 8000
```

Then open `http://localhost:8000/`. Do not open `index.html` directly from the filesystem:
the browser needs HTTP to load the database.

The root Pages source publishes files committed to the repository root, including
`data/portfolio.sqlite3`. Downloaded Markdown under `articles/`, local operational logs, `.env`, and
private exports should stay local and are git-ignored.

## Optional Medium export

To restore original publication dates for matching Dev.to cross-posts, place a Medium WXR export at
`data/private/medium-export.xml` or set `MEDIUM_EXPORT_XML` to another local path. Keep the export
private and out of Git; it can contain account details or unpublished content. Import its dates
without running a full sync with:

```shell
portfolio-atlas import-medium-dates
```

To use a different file:

```shell
portfolio-atlas import-medium-dates --file path/to/export.xml
```

Dates are applied only for unique normalized title matches. The dashboard prefers the original
Medium publication date, then the current published date, then the date the link was added to the
portfolio.

## Development

Run the test suite and lint checks with:

```shell
python -m pytest
python -m ruff check src tests
python -m ruff format --check src tests
```

Unit tests do not require network access or API credentials.
