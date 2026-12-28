from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Keep normalized topics bounded so dashboard filters remain useful and consistent.
Category = Literal[
    "AI",
    "web scraping",
    "news",
    "web development",
    "databases",
    "software engineering",
    "software testing",
    "cybersecurity",
    "cloud computing",
    "data engineering",
    "career",
    "marketing",
    "other",
]


class ArticleMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    published_at: str | None
    updated_at: str | None
    original_categories: list[str] = Field(description="Explicit source categories, if present")
    categories: list[Category] = Field(description="One to three normalized main topics")


@dataclass(frozen=True)
class PortfolioArticle:
    client_name: str
    client_id: str
    title: str
    url: str
    article_id: str
    platform_id: str
    platform_name: str
    domain: str
    ghostwriting: bool
    translation_only: bool
    partial: bool
    added_at: str
    author_url: str | None = None
