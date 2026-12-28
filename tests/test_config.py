from pathlib import Path

import pytest

from portfolio_pipeline.config import Settings


@pytest.mark.parametrize(("configured", "expected"), [("1", 1), ("4", 4), ("8", 5), ("0", 1)])
def test_concurrency_setting_is_bounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, configured: str, expected: int
) -> None:
    monkeypatch.setenv("MAX_CONCURRENT_ARTICLES", configured)
    settings = Settings.from_environment(tmp_path)
    assert settings.max_concurrent_articles == expected


def test_concurrency_defaults_to_five(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MAX_CONCURRENT_ARTICLES", raising=False)
    assert Settings.from_environment(tmp_path).max_concurrent_articles == 5


def test_ai_defaults_to_openai(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "AI_PROVIDER",
        "AI_API_KEY",
        "AI_MODEL",
        "AI_BASE_URL",
        "OPENAI_API_KEY",
        "OPENAI_MODEL",
        "PRIME_TEAM_ID",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = Settings.from_environment(tmp_path)
    assert settings.ai_provider == "openai"
    assert settings.ai_model == "gpt-6-luna"
    assert settings.ai_api_key is None


def test_compatible_provider_uses_generic_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AI_PROVIDER", "compatible")
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setenv("AI_MODEL", "vendor/model")
    monkeypatch.setenv("AI_BASE_URL", "https://example.test/v1")
    settings = Settings.from_environment(tmp_path)
    assert settings.ai_api_key == "test-key"
    assert settings.ai_model == "vendor/model"
    assert settings.ai_base_url == "https://example.test/v1"


def test_prime_team_id_is_read_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIME_TEAM_ID", "team-id")
    settings = Settings.from_environment(tmp_path)
    assert settings.prime_team_id == "team-id"
