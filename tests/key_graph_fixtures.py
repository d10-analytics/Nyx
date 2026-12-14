"""Invented deploy-key graph documents for the key-graph proofs.

The base document holds every composition the board view draws: a chain of
three repositories, a two-node cycle, two keys on one pair, a writable key, a
secret-only pair, an unknown reader node, a self-loop and a markup-shaped id.
Every name and value here is invented.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURE_COLLECTED_AT = "2026-01-01T00:00:00Z"
KEY_EDGE_FIELDS = (
    "title",
    "read_only",
    "created_at",
    "last_used",
    "reader_basis",
    "secret_stores",
)


def graph_path(state_home: Path) -> Path:
    """Return the graph file path inside one state home directory."""
    return Path(state_home) / "deploy-key-graph" / "graph.json"


def graph_document() -> dict[str, Any]:
    """Return a fresh version 1 document with invented names and keys."""
    chain_a = "example-repository-a"
    chain_b = "example-repository-b"
    chain_c = "example-repository-c"
    cycle_x = "example-repository-x"
    cycle_y = "example-repository-y"
    unknown = "unknown-reader:7"
    markup = "<b>x</b>"
    nodes = [
        {"id": chain_a, "kind": "repository"},
        {"id": chain_b, "kind": "repository"},
        {"id": chain_c, "kind": "repository"},
        {"id": cycle_x, "kind": "repository"},
        {"id": cycle_y, "kind": "repository"},
        {"id": unknown, "kind": "unknown"},
        {"id": markup, "kind": "repository"},
    ]

    def key_edge(
        source: str,
        target: str,
        key: str,
        **changes: Any,
    ) -> dict[str, Any]:
        edge: dict[str, Any] = {
            "source": source,
            "target": target,
            "key": key,
            "kind": "key",
            "title": f"Example title for {key}",
            "read_only": True,
            "created_at": "2026-01-02T03:04:05Z",
            "last_used": None,
            "reader_basis": "title+secret",
            "secret_stores": ["Example holder"],
        }
        edge.update(changes)
        return edge

    edges = [
        key_edge(
            chain_a,
            chain_b,
            "example-key-1",
            read_only=False,
            last_used="2026-02-03T04:05:06Z",
            secret_stores=["Example holder one"],
        ),
        key_edge(
            chain_a,
            chain_b,
            "example-key-2",
            title="Example title two",
            reader_basis="secret",
            secret_stores=["Example holder two"],
        ),
        key_edge(
            chain_b,
            chain_c,
            "example-key-3",
            title="Example title three",
            last_used="2026-02-07T08:09:10Z",
            reader_basis=None,
            secret_stores=[],
        ),
        key_edge(
            cycle_x,
            cycle_y,
            "example-key-4",
            title="Example title four",
            secret_stores=["Example holder four"],
        ),
        key_edge(
            cycle_y,
            cycle_x,
            "example-key-5",
            title="Example title five",
            last_used="2026-02-09T10:11:12Z",
            reader_basis="secret",
            secret_stores=["Example holder five"],
        ),
        {
            "source": chain_a,
            "target": chain_c,
            "key": "example-secret-key",
            "kind": "secret_only",
        },
        key_edge(
            chain_a,
            chain_a,
            "example-key-6",
            title="",
            reader_basis=None,
            secret_stores=[],
        ),
        key_edge(
            chain_c,
            unknown,
            "example-key-7",
            title="Example title seven",
            reader_basis="secret",
            secret_stores=["Example holder seven"],
        ),
        key_edge(
            chain_a,
            markup,
            "example-key-8",
            title="Example title eight",
        ),
    ]
    return {
        "directed": True,
        "multigraph": True,
        "graph": {
            "format": "deploy-key-graph",
            "version": 1,
            "collected_at": FIXTURE_COLLECTED_AT,
        },
        "nodes": nodes,
        "edges": edges,
    }


def write_graph(state_home: Path, document: dict[str, Any] | None = None) -> Path:
    """Write a document under one state home and return the graph file path."""
    path = graph_path(state_home)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = graph_document() if document is None else document
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path
