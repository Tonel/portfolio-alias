from __future__ import annotations

import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

from .database import PortfolioDatabase

_WP_NAMESPACE = "http://wordpress.org/export/1.2/"


@dataclass(frozen=True)
class MediumImportResult:
    found: bool
    exported_posts: int = 0
    devto_articles: int = 0
    matching_articles: int = 0
    unmatched_articles: int = 0
    updated_articles: int = 0
    ambiguous_titles: int = 0


def normalize_title(title: str) -> str:
    normalized = unicodedata.normalize("NFKC", title).casefold()
    return "".join(character for character in normalized if character.isalnum())


def _published_date(item: ET.Element) -> str | None:
    post_date_gmt = item.findtext(f"{{{_WP_NAMESPACE}}}post_date_gmt", default="").strip()
    if post_date_gmt and not post_date_gmt.startswith("0000-00-00"):
        try:
            parsed = datetime.strptime(post_date_gmt, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
            return parsed.isoformat(timespec="seconds")
        except ValueError:
            pass

    pub_date = item.findtext("pubDate", default="").strip()
    if pub_date:
        try:
            parsed = parsedate_to_datetime(pub_date)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            return parsed.astimezone(UTC).isoformat(timespec="seconds")
        except (TypeError, ValueError, OverflowError):
            pass

    post_date = item.findtext(f"{{{_WP_NAMESPACE}}}post_date", default="").strip()
    if post_date and not post_date.startswith("0000-00-00"):
        try:
            parsed = datetime.strptime(post_date, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
            return parsed.isoformat(timespec="seconds")
        except ValueError:
            pass
    return None


def import_medium_original_dates(
    database: PortfolioDatabase, export_path: Path
) -> MediumImportResult:
    """Apply unambiguous Medium WXR dates to matching dev.to article rows."""
    if not export_path.is_file():
        return MediumImportResult(found=False)

    dates_by_title: dict[str, set[str]] = {}
    exported_posts = 0
    for _, item in ET.iterparse(export_path, events=("end",)):
        if item.tag != "item":
            continue
        title = (item.findtext("title") or "").strip()
        status = item.findtext(f"{{{_WP_NAMESPACE}}}status", default="").strip().casefold()
        date = _published_date(item)
        key = normalize_title(title)
        if status == "publish" and key and date:
            dates_by_title.setdefault(key, set()).add(date)
            exported_posts += 1
        item.clear()

    unambiguous_dates = {
        title: next(iter(dates)) for title, dates in dates_by_title.items() if len(dates) == 1
    }
    ambiguous_titles = sum(len(dates) > 1 for dates in dates_by_title.values())
    updates: dict[str, str] = {}
    devto_articles = 0
    for article in database.list_articles():
        hostname = (urlsplit(article["url"]).hostname or "").casefold().removeprefix("www.")
        if hostname != "dev.to":
            continue
        devto_articles += 1
        date = unambiguous_dates.get(normalize_title(article["title"]))
        if date:
            updates[article["string_id"]] = date

    updated = database.set_original_publication_dates(updates)
    return MediumImportResult(
        found=True,
        exported_posts=exported_posts,
        devto_articles=devto_articles,
        matching_articles=len(updates),
        unmatched_articles=devto_articles - len(updates),
        updated_articles=updated,
        ambiguous_titles=ambiguous_titles,
    )
