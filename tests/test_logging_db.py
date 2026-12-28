import sqlite3
from pathlib import Path

from portfolio_pipeline.logging_db import RunLogger


class _AsciiOutput:
    encoding = "ascii"

    def __init__(self) -> None:
        self.content = ""

    def write(self, text: str) -> int:
        self.content += text
        return len(text)

    def flush(self) -> None:
        pass


def test_logger_escapes_console_unsupported_text_but_preserves_database(
    tmp_path: Path, monkeypatch
) -> None:
    output = _AsciiOutput()
    monkeypatch.setattr("sys.stdout", output)
    database_path = tmp_path / "logs.sqlite3"
    logger = RunLogger(database_path)

    logger.info("article_started", "Title with a thin space:\u200a")

    assert "\\u200a" in output.content
    with sqlite3.connect(database_path) as connection:
        message = connection.execute("SELECT message FROM logs").fetchone()[0]
    assert message == "Title with a thin space:\u200a"
