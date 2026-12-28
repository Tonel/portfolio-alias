from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from bs4 import BeautifulSoup
from curl_cffi import requests as curl_requests
from markdownify import markdownify


@dataclass(frozen=True)
class FetchResult:
    markdown: str
    status_code: int
    source: str
    final_url: str | None = None


class FetchError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def scrape_do_markdown_url(article_url: str) -> str:
    parts = urlsplit(article_url)
    path = parts.path.rstrip("/")
    if not path.endswith(".md"):
        path += ".md"
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def validate_article_result(
    requested_url: str, expected_title: str | None, result: FetchResult
) -> None:
    if result.final_url:
        requested_host = (urlsplit(requested_url).hostname or "").casefold().removeprefix("www.")
        final_host = (urlsplit(result.final_url).hostname or "").casefold().removeprefix("www.")
        if requested_host and final_host and requested_host != final_host:
            raise FetchError(
                f"Article redirected from {requested_host} to unrelated host {final_host}",
                result.status_code,
            )

    if not expected_title:
        return
    heading_match = re.search(r"(?m)^#{1,2}\s+(.+?)\s*#*\s*$", result.markdown)
    if not heading_match:
        return
    ignored_words = {"a", "an", "and", "for", "how", "in", "is", "of", "on", "the", "to", "with"}
    expected_words = {
        word
        for word in re.findall(r"[a-z0-9]+", expected_title.casefold())
        if word not in ignored_words
    }
    heading_words = {
        word
        for word in re.findall(r"[a-z0-9]+", heading_match.group(1).casefold())
        if word not in ignored_words
    }
    overlap = len(expected_words & heading_words) / max(1, len(expected_words))
    if len(expected_words) >= 3 and overlap < 0.2:
        raise FetchError("Fetched page heading does not match the portfolio article title")


class ArticleFetcher:
    def __init__(
        self,
        token: str,
        timeout: float = 45,
        request_delay: float = 1,
    ) -> None:
        self.token = token
        self.timeout = timeout
        self.request_delay = request_delay

    @staticmethod
    def _is_scrape_do_host(url: str) -> bool:
        return (urlsplit(url).hostname or "").lower().removeprefix("www.") == "scrape.do"

    def _fetch_direct_markdown(self, url: str) -> FetchResult:
        # Scrape.do's proxy cannot target its own site; its article routes serve Markdown directly.
        try:
            # The scrape.do origin serves article Markdown at this URL shape without its proxy API.
            response = curl_requests.get(
                scrape_do_markdown_url(url),
                impersonate="chrome",
                timeout=self.timeout,
                allow_redirects=True,
            )
        except Exception as exc:
            raise FetchError(f"Direct Markdown request failed ({type(exc).__name__})") from exc
        if response.status_code in {404, 410}:
            raise FetchError("Article is no longer available", response.status_code)
        if response.status_code >= 400:
            raise FetchError(
                f"Direct Markdown request returned HTTP {response.status_code}",
                response.status_code,
            )
        text = response.text.strip()
        if not text or text.lower().startswith("<!doctype html"):
            raise FetchError("Direct response was empty or not Markdown", response.status_code)
        return FetchResult(text, response.status_code, "scrape.do-direct-markdown", response.url)

    def _fetch_via_scrape_do(self, url: str) -> FetchResult:
        last_error: FetchError | None = None
        # Three attempts are deliberately bounded before the direct curl_cffi fallback.
        for attempt in range(1, 4):
            try:
                response = curl_requests.get(
                    "https://api.scrape.do/",
                    params={
                        "token": self.token,
                        "url": url,
                        "output": "markdown",
                        "transparentResponse": "true",
                    },
                    impersonate="chrome",
                    timeout=self.timeout,
                    allow_redirects=True,
                )
                # Transparent responses preserve the target's status for reliable offline flags.
                target_status = response.headers.get("scrape.do-initial-status-code")
                status_code = (
                    int(target_status)
                    if target_status and target_status.isdigit()
                    else response.status_code
                )
                if status_code in {404, 410}:
                    raise FetchError("Article is no longer available", status_code)
                if response.status_code >= 400 or status_code >= 400:
                    raise FetchError(f"Scrape.do returned HTTP {status_code}", status_code)
                markdown = response.text.strip()
                if not markdown:
                    raise FetchError("Scrape.do returned an empty response", status_code)
                return FetchResult(markdown, status_code, "scrape.do-api")
            except FetchError as exc:
                last_error = exc
                if exc.status_code in {404, 410}:
                    raise
            except curl_requests.RequestsError as exc:
                last_error = FetchError(f"Scrape.do request failed ({type(exc).__name__})")
            if attempt < 3:
                time.sleep(min(8.0, (2**attempt) + random.random()))
        raise last_error or FetchError("Scrape.do request failed")

    def fetch(self, url: str, expected_title: str | None = None) -> FetchResult:
        if self._is_scrape_do_host(url):
            result = self._fetch_direct_markdown(url)
        else:
            try:
                result = self._fetch_via_scrape_do(url)
            except FetchError as scrape_error:
                if scrape_error.status_code in {404, 410}:
                    raise
                try:
                    result = self._fetch_direct_fallback(url)
                except FetchError as fallback_error:
                    raise FetchError(
                        f"Scrape.do failed ({scrape_error}); "
                        f"curl_cffi fallback failed ({fallback_error})",
                        fallback_error.status_code,
                    ) from scrape_error
        if self.request_delay:
            time.sleep(self.request_delay)
        validate_article_result(url, expected_title, result)
        return result

    def _fetch_direct_fallback(self, url: str) -> FetchResult:
        try:
            response = curl_requests.get(
                url,
                impersonate="chrome",
                timeout=self.timeout,
                allow_redirects=True,
            )
        except Exception as exc:
            raise FetchError(f"curl_cffi fallback failed ({type(exc).__name__})") from exc
        if response.status_code in {404, 410}:
            raise FetchError("Article is no longer available", response.status_code)
        if response.status_code >= 400:
            raise FetchError(
                f"curl_cffi returned HTTP {response.status_code}", response.status_code
            )
        text = response.text.strip()
        if not text:
            raise FetchError("curl_cffi returned an empty response", response.status_code)
        if "html" in response.headers.get("content-type", "").casefold():
            # Keep navigation/scripts out of the LLM input while preserving semantic article markup.
            text = self._html_to_markdown(text)
        if not text:
            raise FetchError("curl_cffi response could not be converted to Markdown")
        return FetchResult(text, response.status_code, "curl_cffi", response.url)

    @staticmethod
    def _html_to_markdown(html: str) -> str:
        # Remove rendering-only payloads before converting, and prefer semantic article content.
        soup = BeautifulSoup(html, "html.parser")
        for node in soup.select("script, style, noscript, template, svg, iframe, canvas"):
            node.decompose()
        content = soup.select_one("article") or soup.select_one("main") or soup.body or soup
        return markdownify(str(content), heading_style="ATX").strip()
