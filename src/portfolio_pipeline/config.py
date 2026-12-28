from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    portfolio_url: str
    repository_url: str
    repository_branch: str
    portfolio_database: Path
    log_database: Path
    medium_export_xml: Path
    articles_directory: Path
    scrape_do_token: str | None
    ai_provider: str
    ai_api_key: str | None
    ai_model: str
    ai_base_url: str | None
    prime_team_id: str | None
    http_timeout_seconds: float
    request_delay_seconds: float
    max_concurrent_articles: int
    max_article_chars: int

    @classmethod
    def from_environment(cls, root: Path | None = None) -> Settings:
        root = (root or Path.cwd()).resolve()
        load_dotenv(root / ".env", override=False)
        ai_provider = os.getenv("AI_PROVIDER", "openai").strip().casefold()
        if ai_provider not in {"openai", "compatible"}:
            raise ValueError("AI_PROVIDER must be 'openai' or 'compatible'")

        provider_model = {
            "openai": os.getenv("OPENAI_MODEL", "").strip() or "gpt-6-luna",
            "compatible": "",
        }[ai_provider]
        ai_base_url = os.getenv("AI_BASE_URL", "").strip() or None

        def path_setting(name: str, default: str) -> Path:
            path = Path(os.getenv(name, default)).expanduser()
            # Relative paths stay anchored to the repository even when invoked from a script.
            return (root / path).resolve() if not path.is_absolute() else path.resolve()

        portfolio_url = os.getenv(
            "PORTFOLIO_URL", "https://github.com/Tonel/technical-articles"
        ).strip()
        repository_url = os.getenv("PORTFOLIO_REPOSITORY", "").strip()
        if not repository_url:
            # The common case needs only PORTFOLIO_URL; explicit repo URLs remain an override.
            parts = [part for part in urlsplit(portfolio_url).path.strip("/").split("/") if part]
            if urlsplit(portfolio_url).hostname != "github.com" or len(parts) < 2:
                raise ValueError(
                    "Set PORTFOLIO_REPOSITORY when PORTFOLIO_URL is not a GitHub repository URL"
                )
            repository_url = f"https://github.com/{parts[0]}/{parts[1]}.git"

        return cls(
            portfolio_url=portfolio_url,
            repository_url=repository_url,
            repository_branch=os.getenv("PORTFOLIO_BRANCH", "main").strip(),
            portfolio_database=path_setting("PORTFOLIO_DATABASE", "data/portfolio.sqlite3"),
            log_database=path_setting("LOG_DATABASE", "data/pipeline-logs.sqlite3"),
            medium_export_xml=path_setting("MEDIUM_EXPORT_XML", "data/private/medium-export.xml"),
            articles_directory=path_setting("ARTICLES_DIRECTORY", "articles"),
            scrape_do_token=os.getenv("SCRAPE_DO_TOKEN") or None,
            ai_provider=ai_provider,
            ai_api_key=(os.getenv("AI_API_KEY") or os.getenv("OPENAI_API_KEY") or None),
            ai_model=os.getenv("AI_MODEL", "").strip() or provider_model,
            ai_base_url=ai_base_url,
            prime_team_id=os.getenv("PRIME_TEAM_ID", "").strip() or None,
            http_timeout_seconds=float(os.getenv("HTTP_TIMEOUT_SECONDS", "45")),
            request_delay_seconds=max(0.0, float(os.getenv("REQUEST_DELAY_SECONDS", "1"))),
            max_concurrent_articles=max(1, min(5, int(os.getenv("MAX_CONCURRENT_ARTICLES", "5")))),
            max_article_chars=max(1000, int(os.getenv("MAX_ARTICLE_CHARS", "50000"))),
        )
