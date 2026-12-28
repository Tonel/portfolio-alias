from portfolio_pipeline.portfolio import (
    canonical_url,
    make_portfolio_articles,
    parse_portfolio,
)


def test_parse_portfolio_sections_and_annotations() -> None:
    source = """# Portfolio
## Client One
- [A post](https://blog.client-one.com/a/) (Ghostwriting)
- [Translated](https://dev.to/person/translated) (Translation only)
- [Selected chapters](https://client-one.com/report) (only chapters 2 and 3)
"""
    entries = parse_portfolio(source)
    assert len(entries) == 3
    assert entries[0].client_name == "Client One"
    assert entries[0].ghostwriting is True
    assert entries[1].translation_only is True
    assert entries[2].partial is True


def test_h3_links_are_imported_but_deeper_subsection_links_are_ignored() -> None:
    source = """## Client
- [Top-level article](https://example.com/top)
### Topic
- [H3 article](https://example.com/h3)
#### Detail
- [Deeper link](https://example.com/deeper)
### Another topic
- [Another H3 article](https://example.com/another-h3)
## Another Client
- [Another article](https://example.com/another)
"""
    assert [entry.title for entry in parse_portfolio(source)] == [
        "Top-level article",
        "H3 article",
        "Another H3 article",
        "Another article",
    ]
    assert [entry.client_name for entry in parse_portfolio(source)] == [
        "Client",
        "Client",
        "Client",
        "Another Client",
    ]


def test_duplicate_canonical_urls_are_deduplicated() -> None:
    source = """## Client
- [One](https://example.com/post/)
- [Duplicate](https://www.example.com/post)
"""
    assert len(parse_portfolio(source)) == 1


def test_canonical_url_keeps_query_and_drops_fragment() -> None:
    assert canonical_url("HTTPS://WWW.Example.com/a/?x=1#section") == "https://example.com/a?x=1"


def test_article_ids_are_deterministic_and_added_at_is_required() -> None:
    entry = parse_portfolio("## Example\n- [Article](https://example.com/post)\n")
    article = make_portfolio_articles(
        entry, {"https://example.com/post": "2024-01-02T03:04:05+00:00"}
    )[0]
    assert len(article.article_id) == 20
    assert article.added_at.startswith("2024-01-02")


def test_own_blog_platform_uses_client_name() -> None:
    entry = parse_portfolio("## DbVisualizer\n- [Article](https://dbvis.com/blog/post)\n")
    article = make_portfolio_articles(
        entry, {"https://dbvis.com/blog/post": "2024-01-02T03:04:05+00:00"}
    )[0]
    assert article.platform_name == "DbVisualizer"
    assert article.platform_id == "own-dbvis-com--dbvisualizer"


def test_brand_domains_are_recognized_as_client_websites() -> None:
    source = """## Apostrophe
- [Apostrophe](https://apostrophecms.com/blog/example)
- [Documentation](https://docs.apostrophecms.org/guide)
## Semaphore
- [Semaphore](https://semaphoreci.com/blog/example)
"""
    entries = parse_portfolio(source)
    articles = make_portfolio_articles(
        entries,
        {
            "https://apostrophecms.com/blog/example": "2024-01-02T03:04:05+00:00",
            "https://semaphoreci.com/blog/example": "2024-01-02T03:04:05+00:00",
            "https://docs.apostrophecms.org/guide": "2024-01-02T03:04:05+00:00",
        },
    )
    assert [article.platform_id for article in articles] == [
        "own-apostrophecms-com--apostrophe",
        "own-docs-apostrophecms-org--apostrophe",
        "own-semaphoreci-com--semaphore",
    ]


def test_scraping_club_is_classified_as_substack() -> None:
    entry = parse_portfolio(
        "## The Web Scraping Club\n- [Article](https://scraping.club/p/example)\n"
    )
    article = make_portfolio_articles(
        entry, {"https://scraping.club/p/example": "2024-01-02T03:04:05+00:00"}
    )[0]
    assert article.platform_name == "Substack"
    assert article.platform_id == "platform-substack-scraping-club--the-web-scraping-club"


def test_known_publisher_subdomains_keep_the_publisher_identity() -> None:
    entry = parse_portfolio(
        "## Client\n- [Article](https://news.hackernoon.com/article/example)\n"
    )
    article = make_portfolio_articles(
        entry, {"https://news.hackernoon.com/article/example": "2024-01-02T03:04:05+00:00"}
    )[0]
    assert article.platform_name == "HackerNoon"
    assert article.domain == "news.hackernoon.com"
    assert article.platform_id == "platform-news-hackernoon-com--client"


def test_known_outlet_brand_names_are_not_inferred_from_host_labels() -> None:
    source = """## Bright Data
- [Hugging Face](https://huggingface.co/blog/example)
- [LlamaIndex](https://llamaindex.ai/blog/example)
- [Proxy Reviews](https://privateproxyreviews.com/example)
- [TechJury](https://techjury.net/example)
"""
    entries = parse_portfolio(source)
    articles = make_portfolio_articles(
        entries,
        {canonical_url(entry.url): "2024-01-02T03:04:05+00:00" for entry in entries},
    )
    assert [article.platform_name for article in articles] == [
        "Hugging Face",
        "LlamaIndex",
        "Private Proxy Reviews",
        "TechJury",
    ]


def test_client_match_does_not_use_arbitrary_domain_substrings() -> None:
    entry = parse_portfolio("## AI\n- [Article](https://mail.example.com/article)\n")
    article = make_portfolio_articles(
        entry, {"https://mail.example.com/article": "2024-01-02T03:04:05+00:00"}
    )[0]
    assert article.platform_id == "platform-mail-example-com--ai"


def test_author_page_urls_for_semaphore_medium_and_arctype() -> None:
    source = """## Built In
- [Built In article](https://builtin.com/articles/example)
## OpenReplay
- [OpenReplay article](https://blog.openreplay.com/example)
## Twilio
- [Twilio article](https://www.twilio.com/en-us/blog/example)
## Strapi
- [Strapi article](https://strapi.io/blog/example)
## Semaphore
- [Semaphore article](https://semaphoreci.com/blog/example)
## Medium
- [Medium article](https://medium.com/@someone/example)
## Arctype
- [Arctype article](https://dev.to/arctype/example)
"""
    entries = parse_portfolio(source)
    articles = make_portfolio_articles(
        entries,
        {
            "https://builtin.com/articles/example": "2024-01-02T03:04:05+00:00",
            "https://blog.openreplay.com/example": "2024-01-02T03:04:05+00:00",
            "https://twilio.com/en-us/blog/example": "2024-01-02T03:04:05+00:00",
            "https://strapi.io/blog/example": "2024-01-02T03:04:05+00:00",
            "https://semaphoreci.com/blog/example": "2024-01-02T03:04:05+00:00",
            "https://medium.com/@someone/example": "2024-01-02T03:04:05+00:00",
            "https://dev.to/arctype/example": "2024-01-02T03:04:05+00:00",
        },
    )
    assert articles[0].author_url == "https://builtin.com/authors/antonello-zanini"
    assert articles[1].author_url == "https://blog.openreplay.com/authors/antonello-zanini/"
    assert articles[2].author_url == "https://www.twilio.com/en-us/blog/authors/author.antonellozanini"
    assert articles[3].author_url == "https://strapi.io/user/antonello-zanini"
    assert articles[4].author_url == "https://semaphore.io/blog/author/antonello-zanini"
    assert articles[5].author_url == "https://medium.com/@antozanini"
    assert articles[6].author_url is None


def test_author_pages_are_scoped_to_the_actual_client_website() -> None:
    source = """## CanvasXpress
- [CanvasXpress article](https://dev.to/canvasxpress/example)
## CapMonster Cloud
- [CapMonster article](https://dev.to/capmonster/example)
## Browser Use
- [Browser Use article](https://levelup.gitconnected.com/example)
"""
    entries = parse_portfolio(source)
    articles = make_portfolio_articles(
        entries,
        {canonical_url(entry.url): "2024-01-02T03:04:05+00:00" for entry in entries},
    )
    assert [article.author_url for article in articles] == [None, None, None]


def test_translation_only_does_not_imply_partial() -> None:
    entry = parse_portfolio(
        "## Client\n- [Translated article](https://example.com/translated) (Translation only)\n"
    )[0]
    assert entry.translation_only is True
    assert entry.partial is False


def test_translation_and_partial_scope_can_both_be_set() -> None:
    entry = parse_portfolio(
        "## Client\n- [Translated excerpt](https://example.com/excerpt) "
        "(Translation only; only chapter 2)\n"
    )[0]
    assert entry.translation_only is True
    assert entry.partial is True


def test_link_titles_with_brackets_keep_the_outer_markdown_link() -> None:
    entry = parse_portfolio(
        "## Client\n- [[Get Started] New Project](https://example.com/start) (Ghostwriting)\n"
    )[0]
    assert entry.title == "[Get Started] New Project"
    assert entry.ghostwriting is True
