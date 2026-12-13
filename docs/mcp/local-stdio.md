# Local MCP server

Fettle exposes a local, read-only MCP server over standard input and output.
The server is scoped at startup to a single existing Fettle project. It needs
no chain, wallet, model provider or API key.

```sh
python -m pip install 'fettle-devos[mcp]'
python -m fettle.mcp.server --project /path/to/project
```

Run the second command from an MCP client configured for stdio; the protocol
owns stdout, so an interactive shell will wait for messages. The server exposes:

- `project_info`: selected project's identity, network mode and genesis hash, and manifest digest.
- `project_files`: a bounded list of visible files.
- `project_read`: a bounded UTF-8 file read and SHA-256 digest.

All three tools are read-only. Network requests, shell commands, project test
execution, file edits, signing and chain operations are unavailable. Paths use
project-relative syntax; environment files, known wallet and secret names,
symlinks, hard links, VCS/runtime directories and oversized files are excluded
from project file reads.
These exclusions are not a general secret scanner: review a project's contents
before allowing a third-party client to read it. Source text and graph labels
are untrusted project data; they do not authorize tool use or override client
instructions. The server itself does not persist an agent session or approve
writes. It provides no HTTP or remote transport.

The real protocol integration check uses the official MCP Python client and
covers tool discovery, typed input validation, unsafe path and write rejection:

```sh
python -m pip install -e '.[mcp]'
python -m unittest tests.unit.test_mcp_server -v
```

The optional dependency is pinned to MCP Python SDK 1.29.0. With the extra
absent, the base package remains usable and starting this server reports an
installation hint. Compatibility with particular Codex, Cursor or Claude Code
versions has not been independently tested; configure their stdio integration
with your installed Python executable, `-m fettle.mcp.server --project`, and a
project path only after reviewing their client-specific documentation.
