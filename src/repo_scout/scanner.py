"""Small, deterministic filesystem scanner with an explicit read-only boundary."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import os
import re
from collections import Counter

DEFAULT_MAX_FILES = 2_000
DEFAULT_MAX_FILE_BYTES = 256_000
DEFAULT_MAX_MATCHES = 100
DEFAULT_MAX_LINES = 300

IGNORED_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "vendor",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build",
    "coverage", ".next", ".turbo",
}
SENSITIVE_DIRS = {".ssh", ".aws", ".azure", ".gnupg", ".kube", ".config"}
SENSITIVE_NAMES = {
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "credentials", "credentials.json",
    "secrets.json", "secret.json", "token.json", "service-account.json",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore"}
MAX_SEARCH_QUERY = 200


class ScoutError(ValueError):
    """A user-correctable request or repository-boundary error."""


@dataclass(frozen=True)
class FileEntry:
    path: str
    size_bytes: int


@dataclass(frozen=True)
class SearchMatch:
    path: str
    line: int
    excerpt: str


def _sensitive(path: Path, root: Path) -> bool:
    relative = path.relative_to(root)
    parts = {part.lower() for part in relative.parts}
    name = path.name.lower()
    if parts & SENSITIVE_DIRS or name in SENSITIVE_NAMES or path.suffix.lower() in SENSITIVE_SUFFIXES:
        return True
    if name.startswith(".env") and name not in {".env.example", ".env.sample"}:
        return True
    return False


def _inside_root(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


class RepositoryScanner:
    """Read eligible text files under one resolved root. No writes or process execution."""

    def __init__(self, root: str | Path, *, max_files: int = DEFAULT_MAX_FILES,
                 max_file_bytes: int = DEFAULT_MAX_FILE_BYTES) -> None:
        resolved = Path(root).expanduser().resolve(strict=True)
        if not resolved.is_dir():
            raise ScoutError("Repository root must be a directory.")
        if max_files < 1 or max_file_bytes < 1:
            raise ScoutError("Scanner limits must be positive.")
        self.root = resolved
        self.max_files = max_files
        self.max_file_bytes = max_file_bytes

    def _eligible_files(self):
        found: list[Path] = []
        for current, dirs, files in os.walk(self.root, followlinks=False):
            current_path = Path(current)
            dirs[:] = sorted(
                d for d in dirs
                if d not in IGNORED_DIRS
                and d.lower() not in SENSITIVE_DIRS
                and not (current_path / d).is_symlink()
            )
            for filename in sorted(files):
                path = current_path / filename
                if path.is_symlink() or _sensitive(path, self.root):
                    continue
                try:
                    resolved = path.resolve(strict=True)
                    size = resolved.stat().st_size
                except OSError:
                    continue
                if not _inside_root(resolved, self.root) or not resolved.is_file():
                    continue
                if size > self.max_file_bytes:
                    continue
                found.append(resolved)
                if len(found) >= self.max_files:
                    return sorted(found, key=lambda p: p.relative_to(self.root).as_posix()), True
        return sorted(found, key=lambda p: p.relative_to(self.root).as_posix()), False

    def overview(self, limit: int = 200) -> dict:
        if not 1 <= limit <= 500:
            raise ScoutError("limit must be between 1 and 500.")
        paths, capped = self._eligible_files()
        entries = [FileEntry(p.relative_to(self.root).as_posix(), p.stat().st_size) for p in paths]
        counts = Counter(Path(item.path).suffix.lower() or "[no extension]" for item in entries)
        shown = entries[:limit]
        return {
            "repository": self.root.name,
            "root": str(self.root),
            "files": [asdict(item) for item in shown],
            "total_eligible_files": len(entries),
            "shown": len(shown),
            "truncated": capped or len(entries) > limit,
            "extensions": dict(sorted(counts.items())),
            "limits": {"max_files": self.max_files, "max_file_bytes": self.max_file_bytes},
        }

    def search(self, query: str, limit: int = 20) -> dict:
        query = query.strip()
        if not query or len(query) > MAX_SEARCH_QUERY:
            raise ScoutError(f"query must contain 1–{MAX_SEARCH_QUERY} characters.")
        if not 1 <= limit <= DEFAULT_MAX_MATCHES:
            raise ScoutError(f"limit must be between 1 and {DEFAULT_MAX_MATCHES}.")
        paths, capped_files = self._eligible_files()
        matches: list[SearchMatch] = []
        needle = query.casefold()
        stopped = False
        for path in paths:
            try:
                with path.open("rb") as stream:
                    raw = stream.read(self.max_file_bytes + 1)
                if len(raw) > self.max_file_bytes:
                    continue
                text = raw.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for number, line in enumerate(text.splitlines(), 1):
                if needle in line.casefold():
                    matches.append(SearchMatch(
                        path.relative_to(self.root).as_posix(), number, line[:240]
                    ))
                    if len(matches) >= limit:
                        stopped = True
                        break
            if stopped:
                break
        return {
            "query": query,
            "matches": [asdict(item) for item in matches],
            "match_count": len(matches),
            "truncated": stopped or capped_files,
        }

    def read_file(self, path: str, start_line: int = 1, max_lines: int = 100) -> dict:
        if not 1 <= start_line:
            raise ScoutError("start_line must be at least 1.")
        if not 1 <= max_lines <= DEFAULT_MAX_LINES:
            raise ScoutError(f"max_lines must be between 1 and {DEFAULT_MAX_LINES}.")
        candidate = Path(path)
        if candidate.is_absolute():
            raise ScoutError("Use a repository-relative path.")
        lexical = self.root / candidate
        if any(part.is_symlink() for part in (lexical, *lexical.parents) if part != self.root.parent):
            raise ScoutError("Symlinks are not readable through Repo Scout.")
        try:
            resolved = lexical.resolve(strict=True)
        except (OSError, RuntimeError):
            raise ScoutError("File does not exist or cannot be resolved.") from None
        if not _inside_root(resolved, self.root):
            raise ScoutError("Path escapes the configured repository root.")
        if not resolved.is_file() or _sensitive(resolved, self.root):
            raise ScoutError("This path is not an eligible repository file.")
        if any(part in IGNORED_DIRS for part in resolved.relative_to(self.root).parts):
            raise ScoutError("This path is inside an excluded generated directory.")
        if resolved.stat().st_size > self.max_file_bytes:
            raise ScoutError(f"File exceeds the {self.max_file_bytes}-byte read limit.")
        try:
            content = resolved.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            raise ScoutError("File is not readable UTF-8 text.") from None
        lines = content.splitlines()
        excerpt = lines[start_line - 1:start_line - 1 + max_lines]
        return {
            "path": resolved.relative_to(self.root).as_posix(),
            "start_line": start_line,
            "lines_returned": len(excerpt),
            "total_lines": len(lines),
            "truncated": start_line - 1 + len(excerpt) < len(lines),
            "content": "\n".join(excerpt),
        }
