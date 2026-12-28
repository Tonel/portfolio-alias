import pytest
from pydantic import ValidationError

from portfolio_pipeline.ai import normalize_metadata
from portfolio_pipeline.models import ArticleMetadata


def test_normalize_metadata_dates_categories_and_duplicates() -> None:
    result = normalize_metadata(
        ArticleMetadata(
            published_at="2024-01-02",
            updated_at=None,
            original_categories=[" AI ", "ai", ""],
            categories=["AI", "AI", "web scraping"],
        )
    )
    assert result.published_at == "2024-01-02T00:00:00+00:00"
    assert result.original_categories == ["AI"]
    assert result.categories == ["AI", "web scraping"]


def test_invalid_date_is_treated_as_unknown() -> None:
    result = normalize_metadata(
        ArticleMetadata(
            published_at="not-a-date",
            updated_at=None,
            original_categories=[],
            categories=["other"],
        )
    )
    assert result.published_at is None


def test_category_schema_rejects_uncontrolled_values() -> None:
    with pytest.raises(ValidationError):
        ArticleMetadata(
            published_at=None,
            updated_at=None,
            original_categories=[],
            categories=["a brand new category"],
        )


def test_category_schema_rejects_programming_as_too_generic() -> None:
    with pytest.raises(ValidationError):
        ArticleMetadata(
            published_at=None,
            updated_at=None,
            original_categories=[],
            categories=["programming"],
        )
