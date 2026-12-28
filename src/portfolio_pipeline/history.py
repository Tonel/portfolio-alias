from __future__ import annotations

import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from .portfolio import canonical_url

_COMMIT = re.compile(r"^([0-9a-f]{40})\x1f(\d+)$")
_LINK = re.compile(r"\[(.+?)\]\((https?://[^)\s]+)\)")


class HistoryLookupError(RuntimeError):
    pass


def _git(args: list[str], cwd: Path, timeout: int = 180) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HistoryLookupError(f"Git history operation failed ({type(exc).__name__})") from exc
    if result.returncode:
        raise HistoryLookupError(result.stderr.strip() or "Git command failed")
    return result.stdout


class GitHistoryResolver:
    def __init__(self, repository_url: str, branch: str, cache_dir: Path) -> None:
        self.repository_url = repository_url
        self.branch = branch
        self.cache_dir = cache_dir

    def _checkout(self) -> Path:
        self.cache_dir.parent.mkdir(parents=True, exist_ok=True)
        if (self.cache_dir / ".git").exists():
            _git(["fetch", "--quiet", "origin", self.branch], self.cache_dir)
            _git(
                ["checkout", "--quiet", "-B", self.branch, f"origin/{self.branch}"],
                self.cache_dir,
            )
            return self.cache_dir
        if self.cache_dir.exists():
            raise HistoryLookupError(
                f"History cache path is not a Git repository: {self.cache_dir}"
            )
        _git(
            [
                "clone",
                "--quiet",
                # Fetch history blobs up front; partial clones otherwise make log -p
                # issue a slow network request for many historical README versions.
                "--branch",
                self.branch,
                self.repository_url,
                str(self.cache_dir),
            ],
            self.cache_dir.parent,
        )
        return self.cache_dir

    def introduced_at(self, urls: set[str]) -> dict[str, str]:
        if not urls:
            return {}
        repository = self._checkout()
        patch = _git(
            # Oldest-first patches let the first added occurrence define added_at.
            ["log", "--reverse", "--format=%H%x1f%ct", "-p", "--", "README.md"],
            repository,
            timeout=300,
        )
        found: dict[str, str] = {}
        timestamp: str | None = None
        for line in patch.splitlines():
            commit = _COMMIT.match(line)
            if commit:
                timestamp = datetime.fromtimestamp(int(commit.group(2)), UTC).isoformat(
                    timespec="seconds"
                )
                continue
            if timestamp and line.startswith("+") and not line.startswith("+++"):
                for _, url in _LINK.findall(line[1:]):
                    try:
                        key = canonical_url(url)
                    except ValueError:
                        continue
                    if key in urls and key not in found:
                        found[key] = timestamp
        return found


def repository_for_portfolio_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.hostname != "github.com":
        raise HistoryLookupError("Portfolio URL must point to a public GitHub repository")
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) < 2:
        raise HistoryLookupError("Portfolio GitHub URL must include owner and repository")
    return f"https://github.com/{parts[0]}/{parts[1]}.git"
