# Operations reference

This reference covers configuration and runtime behavior. For the quick start, see the
[repository README](../README.md).

## What the pipeline does

- Reads client sections and article titles/URLs from the portfolio README. H2 headings identify
  clients; links under H2 and H3 headings are imported, while H4-and-deeper links are ignored.
- Uses the portfolio repository's Git history to set each article's `added_at` to the commit
  that introduced its link.
- Stores clients, platforms, article metadata, and Markdown paths/hashes in SQLite.
- Downloads article Markdown to `articles/<client-id>/<article-id>.md`. The Markdown body is
  stored in that file, not in SQLite.
- Stores informational, warning, and error events in a separate `data/pipeline-logs.sqlite3`
  database and prints the same events to the terminal.

## Requirements and setup

Use Python 3.11 or newer. From the repository root:

```shell
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Set `SCRAPE_DO_TOKEN` and the API key for your chosen provider in `.env` for a full sync. Never
commit `.env`.
OpenAI is the default provider; `OPENAI_MODEL` defaults to `gpt-6-luna`. For Prime Inference or any
other OpenAI-compatible service, set `AI_PROVIDER=compatible`, `AI_API_KEY`, `AI_MODEL`, and
`AI_BASE_URL` to the provider's endpoint and exact catalog model ID. For example, OpenRouter's base
URL is `https://openrouter.ai/api/v1`; choose an available model ID from
[its model catalog](https://openrouter.ai/models). The same variables apply to Prime Inference;
use its current endpoint and model ID from its [documentation](https://docs.primeintellect.ai/inference/overview).
The portfolio's repository URL is inferred from `PORTFOLIO_URL`.
`PORTFOLIO_REPOSITORY` is optional and only needed to override that inference.
Existing process environment variables take precedence over values in `.env`.

| Setting | Default | Purpose |
| --- | --- | --- |
| `PORTFOLIO_URL` | `https://github.com/Tonel/technical-articles` | Portfolio page to read |
| `PORTFOLIO_BRANCH` | `main` | Branch used for portfolio and Git history |
| `PORTFOLIO_DATABASE` | `data/portfolio.sqlite3` | Main, web-facing database |
| `LOG_DATABASE` | `data/pipeline-logs.sqlite3` | Separate operational log database |
| `MEDIUM_EXPORT_XML` | `data/private/medium-export.xml` | Optional local Medium WXR export for original Dev.to publication dates |
| `ARTICLES_DIRECTORY` | `articles` | Downloaded Markdown files |
| `AI_PROVIDER` | `openai` | `openai` or `compatible` |
| `OPENAI_API_KEY` | — | API key when using the default OpenAI provider |
| `OPENAI_MODEL` | `gpt-6-luna` | OpenAI model ID |
| `AI_API_KEY` | — | API key for a compatible provider; overrides `OPENAI_API_KEY` |
| `AI_MODEL` | — | Compatible provider model ID |
| `AI_BASE_URL` | — | Compatible provider's OpenAI-style API base URL |
| `PRIME_TEAM_ID` | — | Prime team billing ID; used only with Prime's API endpoint |
| `HTTP_TIMEOUT_SECONDS` | `45` | Network timeout |
| `REQUEST_DELAY_SECONDS` | `1` | Delay between article requests |
| `MAX_CONCURRENT_ARTICLES` | `5` | Article workers, bounded to 1–5 |
| `MAX_ARTICLE_CHARS` | `50000` | Maximum Markdown characters sent per AI extraction |

Example OpenRouter configuration:

```dotenv
AI_PROVIDER=compatible
AI_API_KEY=your-openrouter-key
AI_MODEL=provider/model-id
AI_BASE_URL=https://openrouter.ai/api/v1
```

Replace `provider/model-id` with an exact ID from OpenRouter's live model catalog. Keep real API
keys only in the local, git-ignored `.env` file.

## Commands

Initialize both databases:

```shell
portfolio-atlas init
```

Import portfolio entries and Git-derived `added_at` values without article requests or OpenAI:

```shell
portfolio-atlas sync --discover-only
```

Run a full incremental sync:

```shell
portfolio-atlas sync
```

Retry failed article processing or deliberately refresh metadata:

```shell
portfolio-atlas sync --reprocess
```

Stop scheduling new articles after the first fetch or metadata-processing failure:

```shell
portfolio-atlas sync --fail-fast
```

At most `MAX_CONCURRENT_ARTICLES` already-running articles may finish after a failure. Confirmed
404/410 responses are recorded as offline and do not stop a fail-fast run.

For a small smoke run, limit discovery to the first entries:

```shell
portfolio-atlas sync --discover-only --limit 5
```

`--limit` is intended for local checks; run without it for a complete portfolio sync. Successful
metadata is skipped on later runs unless `--reprocess` is supplied. Confirmed 404/410 responses
set `online` to false; transient fetch failures do not.

## Original Medium publication dates

Some Dev.to posts were first published on Medium. To keep their date from being confused with a
later import/cross-post date, the database has an `original_publication_date` field. Place the
Medium WordPress eXtended RSS export at `data/private/medium-export.xml`, or set
`MEDIUM_EXPORT_XML` to another local path. This file is optional and is ignored by Git; do not
commit it because it may contain private drafts or account information.

Each regular sync checks for the export and safely continues if it is absent or unreadable. Only
published export entries with a unique, normalized title/date match are applied to Dev.to URLs;
unmatched or conflicting titles are left unchanged. To import dates without running a portfolio
sync:

```shell
portfolio-atlas import-medium-dates
```

Or specify the export path with `portfolio-atlas import-medium-dates --file path/to/export.xml`.
The website's timeline and date filters use `original_publication_date` first, then `published_at`,
then `added_at`.

## Fetch and metadata behavior

- Portfolio retrieval targets the public GitHub raw README through Scrape.do when configured,
  rather than scraping the repository page. If the proxy fails or returns unrecognized content,
  it falls back to the raw GitHub endpoint directly.
- Ordinary article URLs use the scrape.do API with Markdown output, up to three attempts, and
  bounded backoff. If it still fails, the pipeline uses `curl_cffi` directly and converts the
  semantic article/main HTML to Markdown after removing script/style and similar non-content
  blocks.
- For articles hosted on `scrape.do`, the pipeline does not target the scrape.do API. It uses
  `curl_cffi` against the article slug with `.md` appended and the trailing slash removed.
- OpenAI's Python SDK `responses.parse()` returns typed structured output. The pipeline checks
  date values and category rules before writing metadata; it does not re-parse JSON.
- Client/platform/article rows are incremental. New links are added, existing source fields are
  refreshed, and completed AI metadata is not reprocessed by default. A unique same-client,
  same-title article whose URL changes is migrated to the new URL-derived ID and queued for
  refresh; ambiguous title matches are not migrated automatically.
- Full syncs delete database rows for articles no longer listed in the portfolio. Limited runs
  (`--limit`) never prune, so smoke tests cannot remove unprocessed rows. Markdown files are
  retained when a database row is pruned.
- Article downloads and metadata extraction run in a bounded worker pool. Set
  `MAX_CONCURRENT_ARTICLES` from 1 to 5 to tune throughput against provider quotas.

## Publishing the dashboard

Portfolio data is refreshed manually with `portfolio-atlas sync`; there is no scheduled
portfolio-sync workflow or GitHub Actions deployment workflow. To publish manually, copy
`data/portfolio.sqlite3` to `web/data/portfolio.sqlite3` and deploy the `web/` directory using your
chosen hosting method.

Downloaded Markdown under `articles/` is local and git-ignored. The separate operational log
database is also ignored and is not included in the web-facing data. Keep `.env`, private exports,
and API credentials out of the deployed directory.

## Development checks

```shell
python -m pytest
python -m ruff check src tests
python -m ruff format --check src tests
```

Unit tests do not require network access or API credentials.
