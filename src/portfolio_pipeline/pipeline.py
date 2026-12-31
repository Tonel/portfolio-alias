from __future__ import annotations

import hashlib
import re
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from curl_cffi import requests as curl_requests

from .ai import ArticleMetadataExtractor
from .config import Settings
from .database import PortfolioDatabase
from .fetcher import ArticleFetcher, FetchError
from .history import GitHistoryResolver, HistoryLookupError
from .logging_db import RunLogger
from .medium_export import MediumImportResult, import_medium_original_dates
from .models import PortfolioArticle
from .portfolio import canonical_url, make_portfolio_articles, parse_portfolio


class PipelineError(RuntimeError):
    pass


def extract_seo_title(markdown: str) -> str:
    """Read the scraped document title metadata emitted by the Markdown fetcher."""
    match = re.search(r"(?m)^\s*-\s*Title:\s*(.*?)\s*$", markdown)
    return match.group(1).strip() if match else ""


class PortfolioPipeline:
    def __init__(
        self,
        settings: Settings,
        database: PortfolioDatabase,
        logger: RunLogger,
    ) -> None:
        self.settings = settings
        self.database = database
        self.logger = logger

    def _process_article(
        self,
        index: int,
        total: int,
        article: PortfolioArticle,
        fetcher: ArticleFetcher,
        extractor: ArticleMetadataExtractor,
        reprocess: bool,
        fail_fast: bool,
    ) -> None:
        current = self.database.get_article(article.article_id)
        if current is None:
            return
        if current["metadata_status"] == "complete" and not reprocess:
            return
        if current["online"] == 0 and not reprocess:
            return

        local_path = (
            self.settings.articles_directory / article.client_id / f"{article.article_id}.md"
        )
        self.logger.info(
            "article_started",
            f"Processing article {index}/{total}: {article.title}",
            entity_type="article",
            entity_id=article.article_id,
        )
        try:
            result = fetcher.fetch(article.url, expected_title=article.title)
            checked_at = datetime.now(UTC).isoformat(timespec="seconds")
            self.database.set_availability(article.article_id, True, checked_at)
            self._atomic_write(local_path, result.markdown)
            digest = hashlib.sha256(result.markdown.encode("utf-8")).hexdigest()
            relative_path = local_path.relative_to(
                self.settings.portfolio_database.parent.parent
            ).as_posix()
            self.database.set_markdown(article.article_id, relative_path, digest)
            metadata = extractor.extract(article.title, result.markdown)
            # The file rename and SQLite commit are separate; a retry can safely reuse the path.
            self.database.set_metadata(
                article.article_id, metadata, "complete", extract_seo_title(result.markdown)
            )
            self.logger.info(
                "article_processed",
                f"Saved Markdown and extracted article metadata via {result.source}",
                entity_type="article",
                entity_id=article.article_id,
                details={
                    "source": result.source,
                    "bytes": len(result.markdown.encode("utf-8")),
                },
            )
        except FetchError as exc:
            if exc.status_code in {404, 410}:
                checked_at = datetime.now(UTC).isoformat(timespec="seconds")
                self.database.set_availability(article.article_id, False, checked_at)
                self.logger.warning(
                    "article_offline",
                    f"Confirmed unavailable (HTTP {exc.status_code})",
                    entity_type="article",
                    entity_id=article.article_id,
                )
            else:
                self.database.mark_metadata_failed(article.article_id)
                self.logger.error(
                    "article_fetch_failed",
                    str(exc),
                    entity_type="article",
                    entity_id=article.article_id,
                )
                if fail_fast:
                    raise PipelineError(f"Article fetch failed: {article.title}") from exc
        except Exception as exc:
            self.database.mark_metadata_failed(article.article_id)
            self.logger.error(
                "article_processing_failed",
                f"{type(exc).__name__}: metadata processing failed",
                entity_type="article",
                entity_id=article.article_id,
            )
            if fail_fast:
                raise PipelineError(f"Article processing failed: {article.title}") from exc

    def _fetch_portfolio(self) -> str:
        # A GitHub raw URL avoids login/interstitial HTML from scraping the repository page.
        parts = [
            part
            for part in urlsplit(self.settings.portfolio_url).path.strip("/").split("/")
            if part
        ]
        if urlsplit(self.settings.portfolio_url).hostname != "github.com" or len(parts) < 2:
            raise PipelineError("PORTFOLIO_URL must identify a GitHub repository")
        owner, repository = parts[:2]
        raw_url = (
            f"https://raw.githubusercontent.com/{owner}/{repository}/"
            f"{self.settings.repository_branch}/README.md"
        )
        if self.settings.scrape_do_token:
            try:
                response = curl_requests.get(
                    "https://api.scrape.do/",
                    params={
                        "token": self.settings.scrape_do_token,
                        "url": raw_url,
                        "output": "markdown",
                    },
                    impersonate="chrome",
                    timeout=self.settings.http_timeout_seconds,
                    allow_redirects=True,
                )
                if response.status_code >= 400:
                    raise curl_requests.RequestsError(
                        f"Scrape.do returned HTTP {response.status_code}"
                    )
                if response.text.strip() and parse_portfolio(response.text):
                    return response.text
                self.logger.warning(
                    "portfolio_scrape_fallback",
                    "Scrape.do returned no recognizable portfolio entries; retrying raw GitHub",
                )
            except curl_requests.RequestsError as exc:
                self.logger.warning(
                    "portfolio_scrape_fallback",
                    f"Scrape.do README request failed ({type(exc).__name__}); retrying raw GitHub",
                )

        # Direct raw GitHub remains a fallback if the proxy is unavailable or returns bad content.
        response = curl_requests.get(
            raw_url,
            impersonate="chrome",
            timeout=self.settings.http_timeout_seconds,
            allow_redirects=True,
        )
        if response.status_code >= 400:
            raise PipelineError(f"GitHub raw README returned HTTP {response.status_code}")
        if not response.text.strip() or not parse_portfolio(response.text):
            raise PipelineError("GitHub returned no recognizable portfolio README entries")
        return response.text

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Replacing from the same directory avoids exposing a partially written Markdown file.
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary.write(content)
            temporary_path = Path(temporary.name)
        temporary_path.replace(path)

    def sync(
        self,
        *,
        discover_only: bool = False,
        limit: int | None = None,
        reprocess: bool = False,
        fail_fast: bool = False,
    ) -> dict[str, int]:
        if not discover_only and not self.settings.ai_api_key:
            key_name = {
                "openai": "OPENAI_API_KEY",
                "compatible": "AI_API_KEY",
            }[self.settings.ai_provider]
            raise PipelineError(f"{key_name} is required unless --discover-only is used")
        if not discover_only and not self.settings.ai_model:
            raise PipelineError(
                "Set AI_MODEL when using a compatible provider"
            )
        markdown = self._fetch_portfolio()
        entries = parse_portfolio(markdown)
        if not entries:
            raise PipelineError("No article links were found; refusing to alter the database")
        if limit is not None:
            entries = entries[:limit]
        self.logger.info("portfolio_parsed", f"Found {len(entries)} unique portfolio articles")

        resolver = GitHistoryResolver(
            self.settings.repository_url,
            self.settings.repository_branch,
            self.settings.portfolio_database.parent / ".cache" / "technical-articles-full",
        )
        url_keys = {canonical_url(entry.url) for entry in entries}
        try:
            added_at = resolver.introduced_at(url_keys)
        except HistoryLookupError as exc:
            raise PipelineError(str(exc)) from exc
        missing = url_keys - added_at.keys()
        if missing:
            raise PipelineError(
                f"Git history did not identify introduction commits for {len(missing)} links; "
                "no records were written"
            )
        articles = make_portfolio_articles(entries, added_at)

        new_count = 0
        present_article_ids = {article.article_id for article in articles}
        for article in articles:
            new_count += int(
                self.database.upsert_portfolio_article(
                    article, present_article_ids=present_article_ids
                )
            )
        self._move_renamed_article_files(articles)
        self.logger.info(
            "portfolio_upserted",
            f"Upserted {len(articles)} portfolio rows ({new_count} new)",
        )
        self.import_medium_dates()
        if limit is None:
            deleted_count = self.database.delete_missing_articles(
                {article.article_id for article in articles}
            )
            if deleted_count:
                self.logger.info(
                    "portfolio_pruned",
                    f"Deleted {deleted_count} articles no longer listed in the portfolio",
                )
        if discover_only:
            return self.database.counts()

        fetcher = ArticleFetcher(
            self.settings.scrape_do_token or "",
            timeout=self.settings.http_timeout_seconds,
            request_delay=self.settings.request_delay_seconds,
        )
        extractor = ArticleMetadataExtractor(
            self.settings.ai_api_key or "",
            self.settings.ai_model,
            self.settings.max_article_chars,
            provider=self.settings.ai_provider,
            base_url=self.settings.ai_base_url,
            team_id=(
                self.settings.prime_team_id
                if self.settings.ai_provider == "compatible"
                and urlsplit(self.settings.ai_base_url or "").hostname == "api.pinference.ai"
                else None
            ),
        )
        # Submit only one worker-pool's worth at a time so fail-fast can stop future work.
        with ThreadPoolExecutor(
            max_workers=self.settings.max_concurrent_articles,
            thread_name_prefix="article-sync",
        ) as executor:
            articles_to_process = iter(enumerate(articles, start=1))
            pending = set()

            def submit_next() -> bool:
                try:
                    index, article = next(articles_to_process)
                except StopIteration:
                    return False
                pending.add(
                    executor.submit(
                        self._process_article,
                        index,
                        len(articles),
                        article,
                        fetcher,
                        extractor,
                        reprocess,
                        fail_fast,
                    )
                )
                return True

            for _ in range(self.settings.max_concurrent_articles):
                if not submit_next():
                    break
            while pending:
                completed, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in completed:
                    future.result()
                for _ in completed:
                    if not submit_next():
                        break

        counts = self.database.counts()
        self.logger.info("sync_complete", f"Sync complete: {counts}")
        return counts

    def import_medium_dates(self, export_path: Path | None = None) -> MediumImportResult:
        path = export_path or self.settings.medium_export_xml
        try:
            result = import_medium_original_dates(self.database, path)
        except (ET.ParseError, OSError) as exc:
            self.logger.warning(
                "medium_export_invalid",
                f"Optional Medium export could not be read ({type(exc).__name__}); dates unchanged",
            )
            return MediumImportResult(found=path.is_file())
        if not result.found:
            self.logger.info(
                "medium_export_missing",
                f"Optional Medium export not found at {path}; continuing without it",
            )
        else:
            self.logger.info(
                "medium_dates_imported",
                f"Matched {result.matching_articles}/{result.devto_articles} dev.to articles from "
                f"{result.exported_posts} published export entries; "
                f"updated {result.updated_articles} dates; "
                f"{result.unmatched_articles} article titles unmatched "
                f"({result.ambiguous_titles} ambiguous export titles skipped)",
            )
        return result

    def _move_renamed_article_files(self, articles: list[PortfolioArticle]) -> None:
        repository_root = self.settings.portfolio_database.parent.parent
        for article in articles:
            row = self.database.get_article(article.article_id)
            if row is None or not row["markdown_path"]:
                continue
            old_path = (repository_root / row["markdown_path"]).resolve()
            new_path = (
                self.settings.articles_directory / article.client_id / f"{article.article_id}.md"
            ).resolve()
            if old_path == new_path or not old_path.is_file() or new_path.exists():
                continue
            new_path.parent.mkdir(parents=True, exist_ok=True)
            old_path.replace(new_path)
            relative_path = new_path.relative_to(repository_root).as_posix()
            self.database.set_markdown(article.article_id, relative_path, row["markdown_sha256"])
