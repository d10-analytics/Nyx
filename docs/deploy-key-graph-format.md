# Deploy-key graph format

Version 1 of Nyx's deploy-key graph file is a JSON document that any tool can
produce. Nyx reads the file for the **Deploy keys** view. It never writes the
file and never contacts GitHub.

## File location

Nyx looks for the file at `$XDG_STATE_HOME/deploy-key-graph/graph.json` when
`XDG_STATE_HOME` is set to an absolute path. Otherwise it reads
`~/.local/state/deploy-key-graph/graph.json` under the account's home folder.
The same rule applies on every platform, from the environment of the Nyx
process. Nyx ignores a relative `XDG_STATE_HOME` value and uses the home
default.

## Version 1 document

The top level is an object with these fields.

| Field | Type | Allowed values |
| --- | --- | --- |
| `directed` | boolean | `true` |
| `multigraph` | boolean | `true` |
| `graph` | object | the metadata object below |
| `nodes` | array | node objects, described below |
| `edges` | array | edge objects, described below |

The `graph` object holds these fields.

| Field | Type | Allowed values |
| --- | --- | --- |
| `format` | string | `deploy-key-graph` |
| `version` | integer | `1` |
| `collected_at` | string | a UTC timestamp |

Each node object holds these fields.

| Field | Type | Allowed values |
| --- | --- | --- |
| `id` | string | safe text, unique among the nodes |
| `kind` | string | `repository` or `unknown` |

A node id is an arbitrary identifier. Nyx reads no meaning from its text. The
`kind` field decides whether a node is a repository or an unknown node.

Each edge reads from `source` to `target`. `source` is the repository that is
read, and `target` is the repository that reads it. Both fields must name
listed node ids. Every edge holds these fields.

| Field | Type | Allowed values |
| --- | --- | --- |
| `source` | string | a listed node `id` |
| `target` | string | a listed node `id` |
| `key` | string | safe text, unique for the ordered pair (`source`, `target`) |
| `kind` | string | `key` or `secret_only` |

A `key` edge also holds these fields.

| Field | Type | Allowed values |
| --- | --- | --- |
| `title` | string | safe text, or the empty string |
| `read_only` | boolean | `true` or `false` |
| `created_at` | string | a UTC timestamp |
| `last_used` | string or null | a UTC timestamp, or `null` for a key never used |
| `reader_basis` | string or null | `title+secret`, `secret`, or `null` |
| `secret_stores` | array | safe-text strings, possibly empty |

A `secret_only` edge holds only the four basic fields above. It has no key
details.

A UTC timestamp is a string in the form `YYYY-MM-DDTHH:MM:SSZ`. It names a real
instant in UTC.

Safe text is a non-empty string of at most 1,024 UTF-16 code units with no
control characters or surrogate code points.

The edge list field is named `edges`. An edge list named `links` is invalid.
The networkx node-link writer uses `links` by default, so pass `edges="edges"`
when you produce the file with networkx.

Nyx ignores extra fields at every level. A tool can add its own fields without
changing the version 1 fields that Nyx reads.

A document whose integer `graph.version` is not `1` reads as `unsupported` with
that version. Nyx decides this after the top-level, `graph` and `graph.format`
checks, and before every other version 1 rule.

## Read states

Nyx reports one of five states for the file.

- `absent`: the file does not exist. The state carries the checked path.
- `unreadable`: Nyx cannot read the file. This includes an OS error, a path
  that is not a regular file after following links, and a file larger than
  Nyx's read limit. The state carries the checked path and a reason.
- `invalid`: the document fails a version 1 rule. The state carries the
  checked path and a reason that names the first failing place.
- `unsupported`: the document names an integer version other than 1. The state
  carries the checked path and that version.
- `ready`: the document passes every version 1 rule. The state carries the
  checked path and the version 1 fields.

Nyx checks the file in Python. A browser reads the outcome and does not check
the document again.

## Example

```json
{
  "directed": true,
  "multigraph": true,
  "graph": {
    "format": "deploy-key-graph",
    "version": 1,
    "collected_at": "2026-01-01T00:00:00Z"
  },
  "nodes": [
    {
      "id": "example-repository-a",
      "kind": "repository"
    },
    {
      "id": "example-repository-b",
      "kind": "repository"
    },
    {
      "id": "unknown-reader:7",
      "kind": "unknown"
    }
  ],
  "edges": [
    {
      "source": "example-repository-a",
      "target": "example-repository-b",
      "key": "example-key-1",
      "kind": "key",
      "title": "Example deployment key",
      "read_only": true,
      "created_at": "2026-01-02T03:04:05Z",
      "last_used": "2026-01-03T04:05:06Z",
      "reader_basis": "title+secret",
      "secret_stores": [
        "Example secret holder"
      ]
    },
    {
      "source": "example-repository-a",
      "target": "unknown-reader:7",
      "key": "example-secret-key",
      "kind": "secret_only"
    }
  ]
}
```
