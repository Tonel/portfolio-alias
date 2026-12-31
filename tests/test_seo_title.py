from portfolio_pipeline.pipeline import extract_seo_title


def test_extract_seo_title_from_markdown_metadata() -> None:
    assert extract_seo_title("- Meta: charset: utf-8\n- Title: Example SEO title  \n") == (
        "Example SEO title"
    )


def test_extract_seo_title_is_empty_when_metadata_is_missing() -> None:
    assert extract_seo_title("# Article heading\n") == ""
