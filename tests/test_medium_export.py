from dataclasses import replace
from pathlib import Path

from portfolio_pipeline.database import PortfolioDatabase
from portfolio_pipeline.medium_export import import_medium_original_dates
from portfolio_pipeline.models import PortfolioArticle

_WP = "http://wordpress.org/export/1.2/"


def _devto_article(title: str, article_id: str, url: str) -> PortfolioArticle:
    return replace(
        PortfolioArticle(
            client_name="Example",
            client_id="example",
            title="Placeholder",
            url="https://example.com/placeholder",
            article_id="placeholder-article-123456",
            platform_id="own-example",
            platform_name="Example",
            domain="example.com",
            ghostwriting=False,
            translation_only=False,
            partial=False,
            added_at="2024-01-02T03:04:05+00:00",
        ),
        client_name="Dev.to",
        client_id="devto",
        title=title,
        url=url,
        article_id=article_id,
        platform_id="platform-dev-to",
        platform_name="Dev.to",
        domain="dev.to",
    )


def test_medium_export_dates_apply_only_to_unambiguous_devto_title_matches(
    tmp_path: Path,
) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    devto = _devto_article(
        "A  Useful Guide!",
        "devto-article-123456789",
        "https://dev.to/antozanini/a-useful-guide-1234",
    )
    external = replace(
        _devto_article(
            "A Useful Guide",
            "external-article-123456",
            "https://example.com/a-useful-guide",
        ),
        client_name="Example",
        client_id="example",
        platform_id="platform-example",
        platform_name="Example",
        domain="example.com",
    )
    ambiguous = _devto_article(
        "Ambiguous Story",
        "devto-ambiguous-123456",
        "https://dev.to/antozanini/ambiguous-story-1234",
    )
    for article in (devto, external, ambiguous):
        database.upsert_portfolio_article(article)

    export = tmp_path / "medium-export.xml"
    export.write_text(
        f"""<?xml version="1.0"?>
        <rss xmlns:wp="{_WP}"><channel>
          <item><title>A Useful Guide</title><wp:status>publish</wp:status>
            <wp:post_date_gmt>2020-03-04 10:30:00</wp:post_date_gmt></item>
          <item><title>Ambiguous Story</title><wp:status>publish</wp:status>
            <wp:post_date_gmt>2020-03-04 10:30:00</wp:post_date_gmt></item>
          <item><title>Ambiguous Story</title><wp:status>publish</wp:status>
            <wp:post_date_gmt>2021-03-04 10:30:00</wp:post_date_gmt></item>
          <item><title>Draft Story</title><wp:status>draft</wp:status>
            <wp:post_date_gmt>2019-03-04 10:30:00</wp:post_date_gmt></item>
        </channel></rss>""",
        encoding="utf-8",
    )

    result = import_medium_original_dates(database, export)

    assert result.found is True
    assert result.devto_articles == 2
    assert result.matching_articles == 1
    assert result.unmatched_articles == 1
    assert result.updated_articles == 1
    assert result.ambiguous_titles == 1
    assert database.get_article(devto.article_id)["original_publication_date"] == (
        "2020-03-04T10:30:00+00:00"
    )
    assert database.get_article(external.article_id)["original_publication_date"] is None
    assert database.get_article(ambiguous.article_id)["original_publication_date"] is None


def test_missing_medium_export_is_an_optional_noop(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    result = import_medium_original_dates(database, tmp_path / "not-present.xml")
    assert result.found is False
    assert result.updated_articles == 0
