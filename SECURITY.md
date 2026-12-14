# Security model

## Assets and boundary

Repo Scout reads only files beneath the root passed with `--root`. The user chooses that root in the local MCP client configuration. The server offers list, literal-search, and bounded-read tools; it has no write, shell, network, or execution tool.

## Controls

- Resolve paths against the canonical root and reject reads that resolve outside it.
- Ignore symlinks and common dependency, VCS, cache, and build directories.
- Exclude common credential filenames, key material, `.env` files, and sensitive configuration directories.
- Skip binary or invalid UTF-8 files during search; cap file size, files walked, result count, and excerpt length.
- Treat all repository text as untrusted content. Results are returned as data and are never interpreted by this server.

## Limits and residual risks

- Secret detection is a denylist, not a guarantee. A credential stored under an ordinary filename may be returned. Review the configured repository before connecting an AI client.
- The scanner is not an OS sandbox. The same local user can change the root or modify the process. Files can change between discovery and read; use this only on trusted local workspaces.
- A client may send returned source text to a model according to its own settings. Review the target repository and client privacy controls first.
- Very large trees can take time to walk. The output count is capped, but the initial scan currently traverses eligible paths to provide deterministic ordering.
- This project does not promise protection against malicious local filesystem races or hostile special filesystems.

Report a vulnerability privately through GitHub's Security Advisories after publishing the repository. Please avoid including secrets or private source in reports.
