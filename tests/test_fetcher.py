import pytest

from portfolio_pipeline import fetcher
from portfolio_pipeline.fetcher import (
    FetchError,
    FetchResult,
    scrape_do_markdown_url,
    validate_article_result,
)


def test_scrape_do_direct_markdown_url_handles_trailing_slash() -> None:
    assert (
        scrape_do_markdown_url("https://scrape.do/blog/example/?ref=portfolio")
        == "https://scrape.do/blog/example.md?ref=portfolio"
    )


def test_scrape_do_direct_markdown_url_does_not_duplicate_extension() -> None:
    assert scrape_do_markdown_url("https://scrape.do/blog/example.md") == (
        "https://scrape.do/blog/example.md"
    )


def test_article_result_rejects_cross_domain_redirects() -> None:
    result = FetchResult(
        "# Expected article title",
        200,
        "curl_cffi",
        "https://smartbear.com/blog/",
    )
    with pytest.raises(FetchError, match="redirected"):
        validate_article_result(
            "https://reflect.run/articles/expected-article/",
            "Expected article title",
            result,
        )


def test_article_result_accepts_different_page_heading() -> None:
    result = FetchResult("# SmartBear Blog", 200, "scrape.do-api")
    validate_article_result(
        "https://reflect.run/articles/everything-you-need-to-know/",
        "Everything you need to know about NoSuchElementException in Selenium",
        result,
    )


def test_article_result_accepts_matching_article_heading() -> None:
    result = FetchResult(
        "# Everything you need to know about NoSuchElementException in Selenium",
        200,
        "scrape.do-api",
    )
    validate_article_result(
        "https://reflect.run/articles/everything-you-need-to-know/",
        "Everything you need to know about NoSuchElementException in Selenium",
        result,
    )


def test_direct_markdown_fetch_returns_the_response(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        status_code = 200
        text = "# Expected article title"
        url = "https://scrape.do/blog/expected-article.md"

    monkeypatch.setattr(fetcher.curl_requests, "get", lambda *args, **kwargs: Response())
    result = fetcher.ArticleFetcher("token", request_delay=0).fetch(
        "https://scrape.do/blog/expected-article/", "Expected article title"
    )
    assert result.markdown == "# Expected article title"
    assert result.final_url == "https://scrape.do/blog/expected-article.md"


def test_scrape_do_404_uses_direct_fallback_before_marking_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    article_fetcher = fetcher.ArticleFetcher("token", request_delay=0)

    def scrape_do_404(_url: str) -> FetchResult:
        raise FetchError("Article is no longer available", 404)

    result = FetchResult(
        "# Kaggle article",
        200,
        "curl_cffi",
        "https://www.kaggle.com/code/brightdataml/example",
    )
    monkeypatch.setattr(article_fetcher, "_fetch_via_scrape_do", scrape_do_404)
    monkeypatch.setattr(article_fetcher, "_fetch_direct_fallback", lambda _url: result)

    assert article_fetcher.fetch("https://www.kaggle.com/code/brightdataml/example").markdown == (
        "# Kaggle article"
    )
