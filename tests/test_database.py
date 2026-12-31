from pathlib import Path

from portfolio_pipeline.database import PortfolioDatabase
from portfolio_pipeline.models import PortfolioArticle


def _article() -> PortfolioArticle:
    return PortfolioArticle(
        client_name="Apify",
        client_id="apify",
        title="Example",
        url="https://blog.apify.com/example/",
        article_id="12345678901234567890",
        platform_id="own-blog-apify",
        platform_name="Own blog",
        domain="blog.apify.com",
        ghostwriting=False,
        translation_only=False,
        partial=False,
        added_at="2024-01-02T03:04:05+00:00",
    )


def test_upsert_is_incremental_and_stores_no_markdown_body(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    assert database.upsert_portfolio_article(_article()) is True
    assert database.upsert_portfolio_article(_article()) is False
    row = database.get_article("12345678901234567890")
    assert row is not None
    assert row["added_at"] == "2024-01-02T03:04:05+00:00"
    assert row["markdown_path"] is None
    assert "markdown" not in row.keys() or row["markdown"] is None
    assert row["original_publication_date"] is None
    assert row["seo_title"] == ""
    assert database.counts() == {"clients": 1, "platforms": 1, "articles": 1}
    with database.connect() as connection:
        assert connection.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 7
        platform = connection.execute(
            "SELECT client_id, url FROM platforms WHERE domain = 'blog.apify.com'"
        ).fetchone()
    assert platform["client_id"] == "apify"
    assert platform["url"] == "https://blog.apify.com/"


def test_database_adds_original_publication_date_to_existing_schema(tmp_path: Path) -> None:
    path = tmp_path / "portfolio.sqlite3"
    database = PortfolioDatabase(path)
    with database.connect() as connection:
        connection.execute("ALTER TABLE articles DROP COLUMN original_publication_date")

    migrated = PortfolioDatabase(path)
    with migrated.connect() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(articles)")}
    assert "original_publication_date" in columns


def test_platform_author_urls_are_optional_and_persisted(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    database.upsert_portfolio_article(_article())
    assert (
        database.set_platform_author_urls(
            {"blog.apify.com": "https://blog.apify.com/author/antonello/"}
        )
        == 1
    )
    with database.connect() as connection:
        row = connection.execute(
            "SELECT author_url, url FROM platforms WHERE domain = 'blog.apify.com'"
        ).fetchone()
    assert row["author_url"] == "https://blog.apify.com/author/antonello/"
    assert row["url"] == "https://blog.apify.com/"


def test_upsert_keeps_author_url_separate_from_platform_homepage(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    article = PortfolioArticle(**{**_article().__dict__, "author_url": "https://example.com/authors/antonello/"})

    database.upsert_portfolio_article(article)

    with database.connect() as connection:
        row = connection.execute(
            "SELECT author_url, url FROM platforms WHERE domain = 'blog.apify.com'"
        ).fetchone()
    assert row["author_url"] == "https://example.com/authors/antonello/"
    assert row["url"] == "https://blog.apify.com/"


def test_platform_author_url_can_be_cleared_for_one_client(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    arctype = PortfolioArticle(
        **{
            **_article().__dict__,
            "client_name": "Arctype",
            "client_id": "arctype",
            "title": "Arctype article",
            "url": "https://dev.to/arctype/article",
            "article_id": "arctype-article-id-1234",
            "platform_id": "platform-dev-to--arctype",
            "platform_name": "Dev.to",
            "domain": "dev.to",
            "author_url": "https://dev.to/antozanini",
        }
    )
    other = PortfolioArticle(
        **{
            **arctype.__dict__,
            "client_name": "Other Client",
            "client_id": "other-client",
            "title": "Other article",
            "url": "https://dev.to/other-client/article",
            "article_id": "other-article-id-12345",
            "platform_id": "platform-dev-to--other-client",
        }
    )
    database.upsert_portfolio_article(arctype)
    database.upsert_portfolio_article(other)

    assert database.set_platform_author_urls({"dev.to": None}, client_id="arctype") == 1

    with database.connect() as connection:
        rows = connection.execute(
            """
            SELECT client_id, author_url, url FROM platforms
            WHERE domain = 'dev.to' ORDER BY client_id
            """
        ).fetchall()
    assert tuple(rows[0]) == ("arctype", None, "https://dev.to/")
    assert tuple(rows[1]) == ("other-client", "https://dev.to/antozanini", "https://dev.to/")


def test_platforms_are_scoped_to_client_and_website(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    first = PortfolioArticle(
        **{
            **_article().__dict__,
            "client_name": "Client One",
            "client_id": "client-one",
            "title": "First article",
            "url": "https://dev.to/client-one/first-article",
            "article_id": "first-article-id-12345",
            "platform_id": "platform-dev-to--client-one",
            "platform_name": "Dev.to",
            "domain": "dev.to",
        }
    )
    second = PortfolioArticle(
        **{
            **first.__dict__,
            "client_name": "Client Two",
            "client_id": "client-two",
            "title": "Second article",
            "url": "https://dev.to/client-two/second-article",
            "article_id": "second-article-id-1234",
            "platform_id": "platform-dev-to--client-two",
        }
    )
    database.upsert_portfolio_article(first)
    database.upsert_portfolio_article(second)

    with database.connect() as connection:
        rows = connection.execute(
            "SELECT string_id, client_id, domain FROM platforms ORDER BY client_id"
        ).fetchall()
    assert [tuple(row) for row in rows] == [
        ("platform-dev-to--client-one", "client-one", "dev.to"),
        ("platform-dev-to--client-two", "client-two", "dev.to"),
    ]


def test_platform_identity_is_stable_for_an_existing_client_website(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    original = PortfolioArticle(
        **{
            **_article().__dict__,
            "platform_id": "platform-before",
        }
    )
    changed = PortfolioArticle(
        **{
            **original.__dict__,
            "title": "Another article",
            "url": "https://blog.apify.com/another/",
            "article_id": "another-article-id-12345",
            "platform_id": "platform-after",
        }
    )
    database.upsert_portfolio_article(original)
    database.upsert_portfolio_article(changed)

    with database.connect() as connection:
        rows = connection.execute(
            """
            SELECT string_id FROM platforms
            WHERE client_id = 'apify' AND domain = 'blog.apify.com'
            """
        ).fetchall()
        references = connection.execute(
            "SELECT DISTINCT platform_id FROM articles ORDER BY platform_id"
        ).fetchall()
    assert [row["string_id"] for row in rows] == ["platform-before"]
    assert [row["platform_id"] for row in references] == ["platform-before"]


def test_schema_v5_splits_legacy_shared_platforms_by_client(tmp_path: Path) -> None:
    import sqlite3

    path = tmp_path / "legacy.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
        INSERT INTO schema_version VALUES (4, '2024-01-01T00:00:00+00:00');
        CREATE TABLE clients (
            string_id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, source_heading TEXT NOT NULL
        );
        CREATE TABLE platforms (
            string_id TEXT PRIMARY KEY, name TEXT NOT NULL, domain TEXT NOT NULL UNIQUE,
            kind TEXT NOT NULL, author_url TEXT
        );
        CREATE TABLE articles (
            string_id TEXT PRIMARY KEY, client_id TEXT NOT NULL REFERENCES clients(string_id),
            platform_id TEXT NOT NULL REFERENCES platforms(string_id), url TEXT NOT NULL,
            title TEXT NOT NULL, added_at TEXT NOT NULL
        );
        INSERT INTO clients VALUES ('client-one', 'Client One', 'Client One');
        INSERT INTO clients VALUES ('client-two', 'Client Two', 'Client Two');
        INSERT INTO platforms VALUES ('platform-dev-to', 'Dev.to', 'dev.to', 'publisher', NULL);
        INSERT INTO articles VALUES (
            'article-one', 'client-one', 'platform-dev-to',
            'https://dev.to/client-one/one', 'One', '2024-01-01'
        );
        INSERT INTO articles VALUES (
            'article-two', 'client-two', 'platform-dev-to',
            'https://dev.to/client-two/two', 'Two', '2024-01-02'
        );
        """
    )
    connection.close()

    database = PortfolioDatabase(path)
    with database.connect() as connection:
        platforms = connection.execute(
            "SELECT string_id, client_id, domain, url FROM platforms ORDER BY client_id"
        ).fetchall()
        version = connection.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
        foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
    assert [tuple(row) for row in platforms] == [
        ("platform-dev-to--client-one", "client-one", "dev.to", "https://dev.to/"),
        ("platform-dev-to--client-two", "client-two", "dev.to", "https://dev.to/"),
    ]
    assert version == 7
    assert foreign_key_errors == []


def test_schema_v6_normalizes_platform_url_to_homepage(tmp_path: Path) -> None:
    path = tmp_path / "portfolio.sqlite3"
    database = PortfolioDatabase(path)
    database.upsert_portfolio_article(_article())
    with database.connect() as connection:
        connection.execute(
            "UPDATE platforms SET url = ?, author_url = ? WHERE domain = ?",
            (
                "https://blog.apify.com/author/antonello/",
                "https://blog.apify.com/author/antonello/",
                "blog.apify.com",
            ),
        )
        connection.execute("DELETE FROM schema_version WHERE version >= 6")

    PortfolioDatabase(path)

    with database.connect() as connection:
        row = connection.execute(
            "SELECT url, author_url FROM platforms WHERE domain = 'blog.apify.com'"
        ).fetchone()
        version = connection.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
    assert row["url"] == "https://blog.apify.com/"
    assert row["author_url"] == "https://blog.apify.com/author/antonello/"
    assert version == 7


def test_schema_v4_removes_programming_from_existing_article_topics(tmp_path: Path) -> None:
    path = tmp_path / "portfolio.sqlite3"
    database = PortfolioDatabase(path)
    article = _article()
    database.upsert_portfolio_article(article)
    with database.connect() as connection:
        connection.execute(
            "UPDATE articles SET original_categories = ?, categories = ? WHERE string_id = ?",
            (
                '["Programming", "Engineering"]',
                '["programming", "web scraping"]',
                article.article_id,
            ),
        )
        connection.execute("DELETE FROM schema_version WHERE version >= 4")

    PortfolioDatabase(path)
    with database.connect() as connection:
        row = connection.execute(
            "SELECT original_categories, categories FROM articles WHERE string_id = ?",
            (article.article_id,),
        ).fetchone()
        version = connection.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
    assert row["original_categories"] == '["Engineering"]'
    assert row["categories"] == '["web scraping"]'
    assert version == 7


def test_delete_missing_articles_removes_only_unlisted_rows(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    article = _article()
    database.upsert_portfolio_article(article)

    assert database.delete_missing_articles({"a-different-article"}) == 1
    assert database.get_article(article.article_id) is None
    assert database.counts()["platforms"] == 0


def test_delete_missing_articles_does_not_clear_on_empty_input(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    article = _article()
    database.upsert_portfolio_article(article)

    assert database.delete_missing_articles(set()) == 0
    assert database.get_article(article.article_id) is not None


def test_url_change_updates_existing_article_identity(tmp_path: Path) -> None:
    database = PortfolioDatabase(tmp_path / "portfolio.sqlite3")
    old_article = _article()
    database.upsert_portfolio_article(old_article)
    new_article = PortfolioArticle(
        **{
            **old_article.__dict__,
            "article_id": "new-article-id-123456",
            "url": "https://docs.apify.com/example-corrected/",
            "platform_id": "own-docs-apify-com--apify",
            "domain": "docs.apify.com",
        }
    )

    assert (
        database.upsert_portfolio_article(new_article, present_article_ids={new_article.article_id})
        is False
    )
    assert database.get_article(old_article.article_id) is None
    updated = database.get_article(new_article.article_id)
    assert updated is not None
    assert updated["url"] == new_article.url
    assert updated["metadata_status"] == "pending"
    assert database.counts()["platforms"] == 1
    with database.connect() as connection:
        platform = connection.execute("SELECT domain FROM platforms").fetchone()
    assert platform["domain"] == "docs.apify.com"
