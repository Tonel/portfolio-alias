from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from .models import ArticleMetadata, PortfolioArticle

_SCHEMA = """
PRAGMA foreign_keys = ON;
-- SQLite stores JSON as validated text and booleans as constrained 0/1 integers.
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clients (
    string_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    source_heading TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS platforms (
    string_id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES clients(string_id),
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    url TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('own_blog', 'publisher', 'other')),
    author_url TEXT,
    UNIQUE(client_id, domain)
);
CREATE TABLE IF NOT EXISTS articles (
    string_id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES clients(string_id),
    platform_id TEXT NOT NULL REFERENCES platforms(string_id),
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    seo_title TEXT NOT NULL DEFAULT '',
    published_at TEXT,
    original_publication_date TEXT,
    updated_at TEXT,
    added_at TEXT NOT NULL,
    original_categories TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(original_categories)),
    categories TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(categories)),
    ghostwriting INTEGER NOT NULL DEFAULT 0 CHECK (ghostwriting IN (0, 1)),
    translation_only INTEGER NOT NULL DEFAULT 0 CHECK (translation_only IN (0, 1)),
    partial INTEGER NOT NULL DEFAULT 0 CHECK (partial IN (0, 1)),
    online INTEGER NOT NULL DEFAULT 1 CHECK (online IN (0, 1)),
    availability_checked_at TEXT,
    markdown_path TEXT,
    markdown_sha256 TEXT,
    metadata_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (metadata_status IN ('pending', 'complete', 'failed')),
    metadata_processed_at TEXT,
    created_at TEXT NOT NULL,
    record_updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_articles_url ON articles(url);
CREATE INDEX IF NOT EXISTS idx_articles_client ON articles(client_id);
CREATE INDEX IF NOT EXISTS idx_articles_platform ON articles(platform_id);
CREATE INDEX IF NOT EXISTS idx_articles_added_at ON articles(added_at);
"""


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class PortfolioDatabase:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(_SCHEMA)
            # The legacy platforms table is referenced by articles and must be
            # rebuilt with a different key shape during v5.
            connection.execute("PRAGMA foreign_keys = OFF")
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(articles)").fetchall()
            }
            if "original_publication_date" not in columns:
                connection.execute("ALTER TABLE articles ADD COLUMN original_publication_date TEXT")
            if "seo_title" not in columns:
                connection.execute(
                    "ALTER TABLE articles ADD COLUMN seo_title TEXT NOT NULL DEFAULT ''"
                )
            platform_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(platforms)").fetchall()
            }
            if "author_url" not in platform_columns:
                connection.execute("ALTER TABLE platforms ADD COLUMN author_url TEXT")
            connection.execute(
                "INSERT OR IGNORE INTO schema_version(version, applied_at) VALUES (1, ?)",
                (utc_now(),),
            )
            connection.execute(
                "INSERT OR IGNORE INTO schema_version(version, applied_at) VALUES (2, ?)",
                (utc_now(),),
            )
            connection.execute(
                "INSERT OR IGNORE INTO schema_version(version, applied_at) VALUES (3, ?)",
                (utc_now(),),
            )
            latest_version = connection.execute(
                "SELECT MAX(version) FROM schema_version"
            ).fetchone()[0]
            if latest_version is None or latest_version < 4:
                for row in connection.execute(
                    "SELECT string_id, original_categories, categories FROM articles"
                ).fetchall():
                    original_categories = json.loads(row["original_categories"])
                    categories = json.loads(row["categories"])
                    if isinstance(original_categories, list):
                        original_categories = [
                            value
                            for value in original_categories
                            if not (
                                isinstance(value, str) and value.strip().casefold() == "programming"
                            )
                        ]
                    if isinstance(categories, list):
                        categories = [
                            value
                            for value in categories
                            if not (
                                isinstance(value, str) and value.strip().casefold() == "programming"
                            )
                        ]
                    connection.execute(
                        """
                        UPDATE articles SET original_categories = ?, categories = ?
                        WHERE string_id = ?
                        """,
                        (
                            json.dumps(original_categories, ensure_ascii=False),
                            json.dumps(categories, ensure_ascii=False),
                            row["string_id"],
                        ),
                    )
                connection.execute(
                    "INSERT INTO schema_version(version, applied_at) VALUES (4, ?)",
                    (utc_now(),),
                )
            if latest_version is None or latest_version < 5:
                platform_columns = {
                    row["name"]
                    for row in connection.execute("PRAGMA table_info(platforms)").fetchall()
                }
                if not {"client_id", "url"}.issubset(platform_columns):
                    connection.execute("PRAGMA defer_foreign_keys = ON")
                    connection.execute(
                        """
                        CREATE TABLE platforms_v5 (
                            string_id TEXT PRIMARY KEY,
                            client_id TEXT NOT NULL REFERENCES clients(string_id),
                            name TEXT NOT NULL,
                            domain TEXT NOT NULL,
                            url TEXT NOT NULL,
                            kind TEXT NOT NULL CHECK (kind IN ('own_blog', 'publisher', 'other')),
                            author_url TEXT,
                            UNIQUE(client_id, domain)
                        )
                        """
                    )
                    old_platforms = connection.execute(
                        "SELECT string_id, name, domain, kind, author_url FROM platforms"
                    ).fetchall()
                    for platform in old_platforms:
                        client_ids = connection.execute(
                            """
                            SELECT DISTINCT client_id FROM articles
                            WHERE platform_id = ? ORDER BY client_id
                            """,
                            (platform["string_id"],),
                        ).fetchall()
                        for client_row in client_ids:
                            client_id = client_row["client_id"]
                            platform_id = f"{platform['string_id']}--{client_id}"
                            platform_url = platform["author_url"] or f"https://{platform['domain']}/"
                            connection.execute(
                                """
                                INSERT INTO platforms_v5 (
                                    string_id, client_id, name, domain, url, kind, author_url
                                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    platform_id,
                                    client_id,
                                    platform["name"],
                                    platform["domain"],
                                    platform_url,
                                    platform["kind"],
                                    platform["author_url"],
                                ),
                            )
                            connection.execute(
                                """
                                UPDATE articles SET platform_id = ?
                                WHERE platform_id = ? AND client_id = ?
                                """,
                                (platform_id, platform["string_id"], client_id),
                            )
                    connection.execute("DROP TABLE platforms")
                    connection.execute("ALTER TABLE platforms_v5 RENAME TO platforms")
                connection.execute(
                    "INSERT INTO schema_version(version, applied_at) VALUES (5, ?)",
                    (utc_now(),),
                )
            if latest_version is None or latest_version < 6:
                connection.execute(
                    "UPDATE platforms SET url = 'https://' || domain || '/'"
                )
                connection.execute(
                    "INSERT INTO schema_version(version, applied_at) VALUES (6, ?)",
                    (utc_now(),),
                )
            latest_version = connection.execute(
                "SELECT MAX(version) FROM schema_version"
            ).fetchone()[0]
            if latest_version is None or latest_version < 7:
                connection.execute(
                    "INSERT INTO schema_version(version, applied_at) VALUES (7, ?)",
                    (utc_now(),),
                )
            connection.execute("PRAGMA foreign_keys = ON")
            foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
            if foreign_key_errors:
                raise sqlite3.IntegrityError(
                    f"Schema migration left invalid foreign keys: {foreign_key_errors}"
                )

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def upsert_portfolio_article(
        self, article: PortfolioArticle, *, present_article_ids: set[str] | None = None
    ) -> bool:
        now = utc_now()
        present_article_ids = present_article_ids or {article.article_id}
        # A transaction keeps lookup rows and the article row in sync on each upsert.
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO clients(string_id, name, source_heading)
                VALUES (?, ?, ?)
                ON CONFLICT(string_id) DO UPDATE SET
                    name = excluded.name, source_heading = excluded.source_heading
                """,
                (article.client_id, article.client_name, article.client_name),
            )
            platform_kind = "own_blog" if article.platform_id.startswith("own-") else "publisher"
            connection.execute(
                """
                INSERT INTO platforms(
                    string_id, client_id, name, domain, url, kind, author_url
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(client_id, domain) DO UPDATE SET
                    name = excluded.name,
                    url = excluded.url,
                    kind = excluded.kind,
                    author_url = COALESCE(excluded.author_url, platforms.author_url)
                """,
                (
                    article.platform_id,
                    article.client_id,
                    article.platform_name,
                    article.domain,
                    f"https://{article.domain}/",
                    platform_kind,
                    article.author_url,
                ),
            )
            platform = connection.execute(
                "SELECT string_id FROM platforms WHERE client_id = ? AND domain = ?",
                (article.client_id, article.domain),
            ).fetchone()
            existing = connection.execute(
                "SELECT metadata_status FROM articles WHERE string_id = ?",
                (article.article_id,),
            ).fetchone()
            if existing is None:
                url_owner = connection.execute(
                    "SELECT string_id FROM articles WHERE url = ?", (article.url,)
                ).fetchone()
                candidates = connection.execute(
                    """
                    SELECT string_id, url FROM articles
                    WHERE client_id = ? AND lower(title) = lower(?) AND string_id != ?
                    """,
                    (article.client_id, article.title, article.article_id),
                ).fetchall()
                candidates = [
                    candidate
                    for candidate in candidates
                    if candidate["string_id"] not in present_article_ids
                    and candidate["url"] != article.url
                ]
                if url_owner is None and len(candidates) == 1:
                    old_id = candidates[0]["string_id"]
                    connection.execute(
                        """
                        UPDATE articles
                        SET string_id = ?, platform_id = ?, url = ?, title = ?,
                            published_at = NULL, updated_at = NULL,
                            original_categories = '[]', categories = '[]',
                            online = 1, availability_checked_at = NULL,
                            metadata_status = 'pending', metadata_processed_at = NULL,
                            record_updated_at = ?
                        WHERE string_id = ?
                        """,
                        (
                            article.article_id,
                            platform["string_id"] if platform else article.platform_id,
                            article.url,
                            article.title,
                            now,
                            old_id,
                        ),
                    )
                    existing = candidates[0]
            connection.execute(
                """
                INSERT INTO articles (
                    string_id, client_id, platform_id, url, title, added_at,
                    ghostwriting, translation_only, partial, created_at, record_updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(string_id) DO UPDATE SET
                    client_id = excluded.client_id,
                    platform_id = excluded.platform_id,
                    url = excluded.url,
                    title = excluded.title,
                    ghostwriting = excluded.ghostwriting,
                    translation_only = excluded.translation_only,
                    partial = excluded.partial,
                    record_updated_at = excluded.record_updated_at
                """,
                (
                    article.article_id,
                    article.client_id,
                    platform["string_id"] if platform else article.platform_id,
                    article.url,
                    article.title,
                    article.added_at,
                    int(article.ghostwriting),
                    int(article.translation_only),
                    int(article.partial),
                    now,
                    now,
                ),
            )
            connection.execute(
                """
                DELETE FROM platforms
                WHERE NOT EXISTS (
                    SELECT 1 FROM articles WHERE articles.platform_id = platforms.string_id
                )
                """
            )
        return existing is None

    def get_article(self, article_id: str) -> sqlite3.Row | None:
        with self.connect() as connection:
            return connection.execute(
                "SELECT * FROM articles WHERE string_id = ?", (article_id,)
            ).fetchone()

    def list_articles(self) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return connection.execute(
                "SELECT * FROM articles ORDER BY added_at, string_id"
            ).fetchall()

    def delete_missing_articles(self, present_ids: set[str]) -> int:
        # An empty set is never interpreted as an instruction to erase the whole portfolio.
        if not present_ids:
            return 0
        with self.connect() as connection:
            existing_ids = {
                row["string_id"]
                for row in connection.execute("SELECT string_id FROM articles").fetchall()
            }
            missing_ids = existing_ids - present_ids
            connection.executemany(
                "DELETE FROM articles WHERE string_id = ?",
                ((article_id,) for article_id in missing_ids),
            )
            connection.execute(
                """
                DELETE FROM platforms
                WHERE NOT EXISTS (
                    SELECT 1 FROM articles WHERE articles.platform_id = platforms.string_id
                )
                """
            )
        return len(missing_ids)

    def set_availability(self, article_id: str, online: bool, checked_at: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE articles
                SET online = ?, availability_checked_at = ?, record_updated_at = ?
                WHERE string_id = ?
                """,
                (int(online), checked_at, checked_at, article_id),
            )

    def set_markdown(self, article_id: str, path: str, digest: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE articles
                SET markdown_path = ?, markdown_sha256 = ?, record_updated_at = ?
                WHERE string_id = ?
                """,
                (path, digest, utc_now(), article_id),
            )

    def set_metadata(
        self, article_id: str, metadata: ArticleMetadata, status: str, seo_title: str = ""
    ) -> None:
        now = utc_now()
        # JSON encoding is explicit so arrays round-trip consistently across SQLite clients.
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE articles
                SET published_at = ?, updated_at = ?, original_categories = ?,
                    categories = ?, seo_title = ?, metadata_status = ?, metadata_processed_at = ?,
                    record_updated_at = ?
                WHERE string_id = ?
                """,
                (
                    metadata.published_at,
                    metadata.updated_at,
                    json.dumps(metadata.original_categories, ensure_ascii=False),
                    json.dumps(metadata.categories, ensure_ascii=False),
                    seo_title,
                    status,
                    now,
                    now,
                    article_id,
                ),
            )

    def set_original_publication_dates(self, updates: dict[str, str]) -> int:
        if not updates:
            return 0
        now = utc_now()
        with self.connect() as connection:
            cursor = connection.executemany(
                """
                UPDATE articles
                SET original_publication_date = ?, record_updated_at = ?
                WHERE string_id = ?
                  AND original_publication_date IS NOT ?
                """,
                ((date, now, article_id, date) for article_id, date in updates.items()),
            )
            return cursor.rowcount

    def set_platform_author_urls(
        self, updates: dict[str, str | None], *, client_id: str | None = None
    ) -> int:
        if not updates:
            return 0
        with self.connect() as connection:
            cursor = connection.executemany(
                """
                UPDATE platforms
                SET author_url = ?
                WHERE domain = ? AND (? IS NULL OR client_id = ?)
                """,
                (
                    (url, domain, client_id, client_id)
                    for domain, url in updates.items()
                ),
            )
            return cursor.rowcount

    def mark_metadata_failed(self, article_id: str) -> None:
        now = utc_now()
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE articles SET metadata_status = 'failed',
                    metadata_processed_at = ?, record_updated_at = ?
                WHERE string_id = ?
                """,
                (now, now, article_id),
            )

    def counts(self) -> dict[str, int]:
        with self.connect() as connection:
            return {
                table: int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                for table in ("clients", "platforms", "articles")
            }
