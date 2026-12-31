from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from .models import PortfolioArticle

# Parse simple portfolio list links while preserving trailing parenthetical annotations.
_LINK = re.compile(r"\[(.+?)\]\((https?://[^)\s]+)\)(.*)$")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_KNOWN_PUBLISHERS = {
    "dev.to": "Dev.to",
    "medium.com": "Medium",
    "hackernoon.com": "HackerNoon",
    "builtin.com": "Built In",
    "github.com": "GitHub",
    "kaggle.com": "Kaggle",
    "sourceforge.net": "SourceForge",
    "geekflare.com": "Geekflare",
    "huggingface.co": "Hugging Face",
    "llamaindex.ai": "LlamaIndex",
    "privateproxyreviews.com": "Private Proxy Reviews",
    "techjury.net": "TechJury",
    "levelup.gitconnected.com": "Medium",
    "pub.towardsai.net": "Medium",
    "scraping.club": "Substack",
}
_KNOWN_OWN_DOMAINS = {
    "dbvis.com": "dbvisualizer",
    "apostrophecms.com": "apostrophe",
    "docs.apostrophecms.org": "apostrophe",
    "semaphoreci.com": "semaphore",
}
_KNOWN_PLATFORM_IDS = {"scraping.club": "platform-substack-scraping-club"}
_KNOWN_AUTHOR_URLS = {
    ("bright-data", "brightdata.com"): "https://brightdata.com/blog/authors/antonello-zanini",
    ("proxy-seller", "proxy-seller.com"): "https://proxy-seller.com/blog/authors/antonello-zanini/",
    ("built-in", "builtin.com"): "https://builtin.com/authors/antonello-zanini",
    ("dev-to", "dev.to"): "https://dev.to/antozanini",
    ("img-ly", "img.ly"): "https://img.ly/blog/author/antozanini95/",
    ("apify", "blog.apify.com"): "https://blog.apify.com/author/antonello/",
    ("appsignal", "blog.appsignal.com"): "https://blog.appsignal.com/authors/antonello-zanini.html",
    ("codemotion", "codemotion.com"): "https://www.codemotion.com/magazine/author/antonello-zanini/",
    ("logrocket", "blog.logrocket.com"): "https://blog.logrocket.com/author/antonello-zanini/",
    ("auth0", "auth0.com"): "https://auth0.com/blog/authors/antonello-zanini/",
    ("openreplay", "blog.openreplay.com"): "https://blog.openreplay.com/authors/antonello-zanini/",
    ("sitepoint", "sitepoint.com"): "https://www.sitepoint.com/author/azanini/",
    ("semaphore", "semaphoreci.com"): "https://semaphore.io/blog/author/antonello-zanini",
    ("strapi", "strapi.io"): "https://strapi.io/user/antonello-zanini",
    ("twilio", "twilio.com"): "https://www.twilio.com/en-us/blog/authors/author.antonellozanini",
    ("medium", "medium.com"): "https://medium.com/@antozanini",
    ("medium", "levelup.gitconnected.com"): "https://medium.com/@antozanini",
    ("medium", "pub.towardsai.net"): "https://medium.com/@antozanini",
}


@dataclass(frozen=True)
class PortfolioEntry:
    client_name: str
    title: str
    url: str
    ghostwriting: bool
    translation_only: bool
    partial: bool


def canonical_url(url: str) -> str:
    # Keep meaningful query parameters but remove fragments and cosmetic trailing slashes.
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ValueError(f"Unsupported article URL: {url!r}")
    host = parts.hostname.lower().removeprefix("www.")
    port = f":{parts.port}" if parts.port and parts.port not in {80, 443} else ""
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), f"{host}{port}", path, parts.query, ""))


def _slug(value: str) -> str:
    result = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return result or "unknown"


def _known_publisher(domain: str) -> str | None:
    for publisher_domain, name in _KNOWN_PUBLISHERS.items():
        if domain == publisher_domain or domain.endswith(f".{publisher_domain}"):
            return name
    return None


def _platform_for(client_name: str, url: str) -> tuple[str, str, str]:
    domain = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    client_suffix = _slug(client_name)
    publisher_name = _known_publisher(domain)
    if publisher_name:
        name = publisher_name
        base_id = _KNOWN_PLATFORM_IDS.get(domain, f"platform-{_slug(domain)}")
        platform_id = f"{base_id}--{client_suffix}"
        return platform_id, name, domain

    client_compact = re.sub(r"[^a-z0-9]", "", client_name.casefold())
    host_labels = [
        re.sub(r"[^a-z0-9]", "", label)
        for label in domain.split(".")
        if label not in {"www", "blog", "news", "docs", "go", "community"}
    ]
    # Match the complete brand label (or a concatenated brand domain), not arbitrary
    # substrings such as "ai" in "mail".
    # Known publishing platforms win over name matching (for example, the Medium client section).
    own_domain = (
        client_compact in host_labels
        or client_compact == "".join(host_labels)
        or _KNOWN_OWN_DOMAINS.get(domain) == client_compact
    )
    if own_domain:
        return f"own-{_slug(domain)}--{client_suffix}", client_name, domain
    label = next(
        (
            part
            for part in domain.split(".")
            if part not in {"www", "blog", "news", "docs", "go", "community"}
        ),
        "unknown",
    )
    return f"platform-{_slug(domain)}--{client_suffix}", label.replace("-", " ").title(), domain


def parse_portfolio(markdown: str) -> list[PortfolioEntry]:
    entries: list[PortfolioEntry] = []
    current_client: str | None = None
    in_deeper_subsection = False

    for line in markdown.splitlines():
        heading = _HEADING.match(line)
        if heading:
            level, title = heading.groups()
            if len(level) == 2:
                current_client = title.strip()
                in_deeper_subsection = False
            elif len(level) == 3:
                # H3 headings subdivide a client section; their links still belong to that client.
                in_deeper_subsection = False
            elif len(level) > 3:
                in_deeper_subsection = True
            else:
                current_client = None
                in_deeper_subsection = False
            continue
        if not current_client or in_deeper_subsection:
            continue
        link = _LINK.search(line.strip())
        if not link:
            continue
        title, url, notes = link.groups()
        try:
            canonical_url(url)
        except ValueError:
            continue
        note_text = notes.casefold()
        scope_notes = re.sub(r"\btranslation\s+only\b", "", note_text)
        entries.append(
            PortfolioEntry(
                client_name=current_client,
                title=title.strip(),
                url=url.strip(),
                ghostwriting=bool(re.search(r"\bghostwriting\b", note_text)),
                translation_only=bool(re.search(r"\btranslation\s+only\b", note_text)),
                partial=bool(re.search(r"\bonly\b|\bpartial(?:ly)?\b", scope_notes)),
            )
        )

    seen: set[str] = set()
    unique: list[PortfolioEntry] = []
    for entry in entries:
        key = canonical_url(entry.url)
        if key not in seen:
            seen.add(key)
            unique.append(entry)
    return unique


def make_portfolio_articles(
    entries: list[PortfolioEntry], added_at_by_url: dict[str, str]
) -> list[PortfolioArticle]:
    result: list[PortfolioArticle] = []
    for entry in entries:
        normalized = canonical_url(entry.url)
        added_at = added_at_by_url.get(normalized)
        if not added_at:
            raise ValueError(f"No introducing commit found for portfolio URL {entry.url}")
        article_id = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:20]
        client_id = _slug(entry.client_name)
        platform_id, platform_name, domain = _platform_for(entry.client_name, entry.url)
        author_url = _KNOWN_AUTHOR_URLS.get((client_id, domain))
        result.append(
            PortfolioArticle(
                client_name=entry.client_name,
                client_id=client_id,
                title=entry.title,
                url=entry.url,
                article_id=article_id,
                platform_id=platform_id,
                platform_name=platform_name,
                domain=domain,
                ghostwriting=entry.ghostwriting,
                translation_only=entry.translation_only,
                partial=entry.partial,
                added_at=added_at,
                author_url=author_url,
            )
        )
    return result
