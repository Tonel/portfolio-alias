from portfolio_pipeline.history import _LINK


def test_history_link_pattern_handles_bracketed_link_titles() -> None:
    line = "- [[Get Started] New Project](https://example.com/start) (Ghostwriting)"
    assert _LINK.findall(line) == [("[Get Started] New Project", "https://example.com/start")]
