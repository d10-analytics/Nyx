# key-graph

The `system.toml` beside this file is the exact membership authority. This
README is narrative only.

## Responsibilities

- Reads the local deploy-key graph file and returns one outcome with the
  absolute path: `absent`, `unreadable`, `invalid`, `unsupported` or `ready`.
- Resolves the path on every call from the process environment:
  `$XDG_STATE_HOME/deploy-key-graph/graph.json` when `XDG_STATE_HOME` is
  non-empty and absolute, otherwise
  `<home>/.local/state/deploy-key-graph/graph.json`.
- Reads at most `MAX_OUTPUT_BYTES + 1` bytes. It refuses a path that is not a
  regular file after following links before any blocking open.
- Validates version 1 of the format. An integer version other than 1 reads
  `unsupported` and carries the version. A valid document returns only the
  version 1 fields. A reason names the first failing place.
- The format is this system's own public input. Any tool can produce it.

## Outside this boundary

- Never creates, writes, renames or deletes the file or its folders.
- Never contacts GitHub. It never collects, refreshes or edits the file.
- HTTP routing and the browser view (`application-serving`, `board-web`).

## Collaborators

- Depends on `protocols` for strict JSON loading, the safe-text rule and the
  UTC timestamp rule, and on `catalog` for the `MAX_OUTPUT_BYTES` bound.

## Cross-system invariants

- `MAX_OUTPUT_BYTES` bounds bytes read from the deploy-key graph file. See
  [catalog invariants](../catalog/README.md#cross-system-invariants).
