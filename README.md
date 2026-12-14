# Claude Repo Scout

**A read-only MCP server that gives Claude a bounded, searchable view of one code repository.**

Repo Scout exposes three focused tools: map the repository, search source text, and read a file. It resolves every requested path inside the configured repository, skips common secret files and generated directories, and never runs repository code. The core is standard-library Python; the MCP adapter uses the official Python SDK.

> This is an independent portfolio project. It is not affiliated with or endorsed by Anthropic.

## Why this project

Useful coding agents need relevant context, and tool access should be easy to inspect. Repo Scout keeps the boundary small and visible: one explicitly configured root, read-only operations, bounded results, and no shell tool. The repository includes a short threat model and a repeatable example so reviewers can evaluate both the design and the working interface.

## Quick start

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
cd claude-repo-scout
uv sync
uv run repo-scout --root /path/to/your/repository
```

The server communicates over MCP stdio. Add it to Claude Code from the project directory:

```bash
claude mcp add repo-scout -- uv --directory "$PWD" run repo-scout --root /path/to/your/repository
```

Or add a server entry to Claude Desktop's configuration (replace both paths):

```json
{
  "mcpServers": {
    "repo-scout": {
      "command": "uv",
      "args": [
        "--directory", "/absolute/path/to/claude-repo-scout",
        "run", "repo-scout",
        "--root", "/absolute/path/to/the/repository"
      ]
    }
  }
}
```

Restart the client after adding the configuration. Keep the repository root pointed at the project you intend Claude to inspect.

## Tools

| Tool | Inputs | What it returns |
| --- | --- | --- |
| `repo_overview` | optional `limit` (1–500) | Sorted, bounded list of eligible files with sizes and extension counts |
| `search_code` | `query`, optional `limit` (1–100) | Case-insensitive literal matches with path, line number, and a short excerpt |
| `read_file` | `path`, optional `start_line`, `max_lines` (1–300) | A bounded text excerpt from one eligible file |

Search is literal, so query text is not interpreted as a regular expression. Results are deterministic and include truncation metadata when capped.

## Security and limits

- **Root confinement:** paths are resolved before access; absolute paths, parent traversal, and symlinks that lead outside the configured root are rejected.
- **Read only:** no file writes, shell execution, network requests, or package installation occur.
- **Secret filtering:** common credential filenames, private-key files, `.env` files (except `.env.example` / `.env.sample`), and configured sensitive directories are excluded.
- **Bounded output:** file counts, match counts, bytes per file, excerpt length, and returned lines have explicit limits.
- **Prompt injection:** repository content is untrusted input. File text may contain instructions aimed at an AI; the server returns it as quoted data and does not execute it. The MCP client must still treat returned content as untrusted.

See [SECURITY.md](SECURITY.md) for the threat model and known limitations. This is a local developer aid, not a sandbox: a user who can change the server command or root can change what it reads.

## Design

```text
Claude Code / Claude Desktop
          │ MCP over stdio
          ▼
  src/repo_scout/server.py   protocol adapter
          │
          ▼
  src/repo_scout/scanner.py  path policy + bounded reads
          │
          ▼
  configured repository     read only
```

The scanner is independent of MCP, keeping the path policy inspectable and reusable. The adapter maps its structured results into MCP tools without adding filesystem powers.

## Example

From a sample repository, `repo_overview(limit=5)` returns:

```text
Repository: sample-service
Files shown: 5 of 18
Extensions: .md (2), .py (9), .toml (1), .yml (1)
Truncated: yes
```

Then `search_code(query="create_app")` can return `src/service/app.py:12`, and `read_file(path="src/service/app.py", start_line=1, max_lines=20)` provides the relevant excerpt. The tool output includes only the requested excerpt, not an implicit full-repository dump.

## Development

```bash
uv sync --extra dev
uv run ruff check .
```

The core scanner uses only the Python standard library. The MCP SDK is constrained to its stable v2 line in `pyproject.toml`.

## License

MIT. See [LICENSE](LICENSE).
