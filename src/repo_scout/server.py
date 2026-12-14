"""MCP adapter. All filesystem policy lives in the standard-library scanner."""

from __future__ import annotations

import argparse
import json
from mcp.server import MCPServer

from repo_scout.scanner import RepositoryScanner, ScoutError


def build_server(scanner: RepositoryScanner) -> MCPServer:
    server = MCPServer("claude-repo-scout")

    @server.tool()
    def repo_overview(limit: int = 200) -> str:
        """List eligible files and extension counts in the configured repository."""
        return json.dumps(scanner.overview(limit), ensure_ascii=False, indent=2)

    @server.tool()
    def search_code(query: str, limit: int = 20) -> str:
        """Find case-insensitive literal text in eligible files; never runs the query."""
        return json.dumps(scanner.search(query, limit), ensure_ascii=False, indent=2)

    @server.tool()
    def read_file(path: str, start_line: int = 1, max_lines: int = 100) -> str:
        """Read a bounded UTF-8 excerpt from one repository-relative path."""
        return json.dumps(scanner.read_file(path, start_line, max_lines), ensure_ascii=False, indent=2)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only MCP server for a local code repository")
    parser.add_argument("--root", required=True, help="repository root Claude may inspect")
    args = parser.parse_args()
    try:
        scanner = RepositoryScanner(args.root)
    except (OSError, ScoutError) as exc:
        parser.error(str(exc))
    build_server(scanner).run(transport="stdio")


if __name__ == "__main__":
    main()
