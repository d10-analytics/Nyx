"""Read and validate the local deploy-key graph file.

The module owns the file's path rule, its bounded read and version 1 of its
format.  It never creates, writes, renames or deletes the file or its folders,
and it never contacts GitHub.

The path resolves on every call from the process environment:
``$XDG_STATE_HOME/deploy-key-graph/graph.json`` when ``XDG_STATE_HOME`` is
non-empty and absolute, otherwise
``<home>/.local/state/deploy-key-graph/graph.json`` from ``Path.home()``.

``read_key_graph`` returns one plain mapping with ``state`` and the checked
absolute ``path``.  ``absent`` reports a missing file.  ``unreadable`` carries
a ``reason`` for an OS error, a path that is not a regular file after following
links, or a file over ``MAX_OUTPUT_BYTES``.  ``invalid`` carries a ``reason``
that names the first failing place.  ``unsupported`` carries the file's integer
``version`` and its exact decimal ``version_text``.  ``ready`` carries
``graph``, holding only the version 1 fields.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

from .catalog import MAX_OUTPUT_BYTES
from .models import (
    MAX_TEXT_UNITS,
    ProtocolError,
    load_strict_json,
    safe_text,
    utc_timestamp,
)

_FORMAT = "deploy-key-graph"
_VERSION = 1
_DIRECTORY = "deploy-key-graph"
_FILENAME = "graph.json"
_NODE_KINDS = frozenset({"repository", "unknown"})
_EDGE_KINDS = frozenset({"key", "secret_only"})
_READER_BASES = frozenset({"title+secret", "secret"})


class _Invalid(ValueError):
    """A document fails a version 1 rule."""


class _Unsupported(Exception):
    """A document names an integer version other than the supported one."""

    def __init__(self, version: int) -> None:
        super().__init__(version)
        self.version = version


def _key_graph_path() -> Path:
    state_home = os.environ.get("XDG_STATE_HOME", "")
    if state_home and os.path.isabs(state_home):
        base = Path(state_home)
    else:
        base = Path.home() / ".local" / "state"
    return base / _DIRECTORY / _FILENAME


def _bounded_reason(message: str) -> str:
    cleaned = "".join(
        " " if ord(character) < 32 or ord(character) == 127 else character
        for character in message
    )
    return cleaned[:MAX_TEXT_UNITS] or "key graph cannot be read"


def _os_error_reason(error: OSError) -> str:
    detail = error.strerror or error.__class__.__name__
    return _bounded_reason(f"cannot read file: {detail}")


def _unreadable(path: Path, reason: str) -> dict[str, Any]:
    return {"state": "unreadable", "path": str(path), "reason": reason}


def _required(raw: dict[str, Any], field: str, place: str) -> Any:
    if field not in raw:
        raise _Invalid(f"{place}.{field} is missing")
    return raw[field]


def _check_timestamp(value: Any, place: str) -> str:
    try:
        return utc_timestamp(value, place)
    except ProtocolError as error:
        raise _Invalid(str(error)) from None


def _parse_payload(payload: bytes) -> Any:
    try:
        return load_strict_json(payload, "key graph")
    except (ProtocolError, ValueError) as error:
        # A number past the interpreter's digit limit raises ValueError.
        message = str(error)
        if not message.startswith("key graph "):
            message = f"key graph: {message}"
        raise _Invalid(message) from None


def _validate_document(document: Any) -> dict[str, Any]:
    if type(document) is not dict:
        raise _Invalid("top level must be an object")
    graph_info = document.get("graph")
    if type(graph_info) is not dict:
        raise _Invalid("graph must be an object")
    if graph_info.get("format") != _FORMAT:
        raise _Invalid("graph.format must be deploy-key-graph")
    version = graph_info.get("version")
    if type(version) is not int:
        raise _Invalid("graph.version must be an integer")
    if version != _VERSION:
        raise _Unsupported(version)
    for field in ("directed", "multigraph"):
        if document.get(field) is not True:
            raise _Invalid(f"{field} must be true")
    collected_at = _check_timestamp(graph_info.get("collected_at"), "graph.collected_at")
    nodes_value = document.get("nodes")
    if type(nodes_value) is not list:
        raise _Invalid("nodes must be a list")
    node_ids: set[str] = set()
    nodes: list[dict[str, Any]] = []
    for index, raw in enumerate(nodes_value):
        place = f"nodes[{index}]"
        if type(raw) is not dict:
            raise _Invalid(f"{place} must be an object")
        node_id = raw.get("id")
        if not safe_text(node_id):
            raise _Invalid(f"{place}.id must be safe text")
        if node_id in node_ids:
            raise _Invalid(f"{place}.id is repeated")
        node_kind = raw.get("kind")
        if type(node_kind) is not str or node_kind not in _NODE_KINDS:
            raise _Invalid(f"{place}.kind must be repository or unknown")
        node_ids.add(node_id)
        nodes.append({"id": node_id, "kind": node_kind})
    if "edges" not in document:
        if "links" in document:
            raise _Invalid(
                "edges is missing: name the list edges instead of links "
                '(networkx edges="edges")'
            )
        raise _Invalid("edges is missing")
    edges_value = document["edges"]
    if type(edges_value) is not list:
        raise _Invalid("edges must be a list")
    seen_keys: set[tuple[str, str, str]] = set()
    edges: list[dict[str, Any]] = []
    for index, raw in enumerate(edges_value):
        place = f"edges[{index}]"
        if type(raw) is not dict:
            raise _Invalid(f"{place} must be an object")
        kind = _required(raw, "kind", place)
        if type(kind) is not str or kind not in _EDGE_KINDS:
            raise _Invalid(f"{place}.kind must be key or secret_only")
        source = _required(raw, "source", place)
        if type(source) is not str or source not in node_ids:
            raise _Invalid(f"{place}.source is not a listed node id")
        target = _required(raw, "target", place)
        if type(target) is not str or target not in node_ids:
            raise _Invalid(f"{place}.target is not a listed node id")
        key = _required(raw, "key", place)
        if not safe_text(key):
            raise _Invalid(f"{place}.key must be safe text")
        pair_key = (source, target, key)
        if pair_key in seen_keys:
            raise _Invalid(f"{place}.key is repeated for the pair")
        seen_keys.add(pair_key)
        if kind == "secret_only":
            edges.append(
                {"source": source, "target": target, "key": key, "kind": kind}
            )
            continue
        title = _required(raw, "title", place)
        if type(title) is not str or (title != "" and not safe_text(title)):
            raise _Invalid(f"{place}.title must be safe text or empty")
        read_only = _required(raw, "read_only", place)
        if type(read_only) is not bool:
            raise _Invalid(f"{place}.read_only must be a boolean")
        created_at = _check_timestamp(
            _required(raw, "created_at", place), f"{place}.created_at"
        )
        last_used = _required(raw, "last_used", place)
        if last_used is not None:
            last_used = _check_timestamp(last_used, f"{place}.last_used")
        reader_basis = _required(raw, "reader_basis", place)
        if reader_basis is not None and (
            type(reader_basis) is not str or reader_basis not in _READER_BASES
        ):
            raise _Invalid(f"{place}.reader_basis is invalid")
        stores = _required(raw, "secret_stores", place)
        if type(stores) is not list:
            raise _Invalid(f"{place}.secret_stores must be a list")
        cleaned_stores: list[str] = []
        for store_index, store in enumerate(stores):
            if not safe_text(store):
                raise _Invalid(
                    f"{place}.secret_stores[{store_index}] must be safe text"
                )
            cleaned_stores.append(store)
        edges.append(
            {
                "source": source,
                "target": target,
                "key": key,
                "kind": kind,
                "title": title,
                "read_only": read_only,
                "created_at": created_at,
                "last_used": last_used,
                "reader_basis": reader_basis,
                "secret_stores": cleaned_stores,
            }
        )
    return {
        "directed": True,
        "multigraph": True,
        "graph": {
            "format": _FORMAT,
            "version": _VERSION,
            "collected_at": collected_at,
        },
        "nodes": nodes,
        "edges": edges,
    }


def _validate_payload(path: Path, payload: bytes) -> dict[str, Any]:
    try:
        document = _parse_payload(payload)
        graph = _validate_document(document)
    except _Invalid as error:
        return {
            "state": "invalid",
            "path": str(path),
            "reason": _bounded_reason(str(error)),
        }
    except _Unsupported as error:
        return {
            "state": "unsupported",
            "path": str(path),
            "version": error.version,
            "version_text": str(error.version),
        }
    return {"state": "ready", "path": str(path), "graph": graph}


def read_key_graph() -> dict[str, Any]:
    """Read and validate the local deploy-key graph file.

    The path resolves again on every call.  The result is one plain mapping
    holding ``state`` (``absent``, ``unreadable``, ``invalid``, ``unsupported``
    or ``ready``) and the checked absolute ``path``, plus the fields that state
    carries.
    """
    path = _key_graph_path()
    try:
        status = os.stat(path)
    except FileNotFoundError:
        return {"state": "absent", "path": str(path)}
    except OSError as error:
        return _unreadable(path, _os_error_reason(error))
    if not stat.S_ISREG(status.st_mode):
        return _unreadable(path, "not a regular file")
    flags = os.O_RDONLY
    for name in ("O_NONBLOCK", "O_CLOEXEC", "O_BINARY"):
        flags |= getattr(os, name, 0)
    try:
        descriptor = os.open(path, flags)
    except FileNotFoundError:
        return {"state": "absent", "path": str(path)}
    except OSError as error:
        return _unreadable(path, _os_error_reason(error))
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode):
            return _unreadable(path, "not a regular file")
        with os.fdopen(descriptor, "rb") as stream:
            descriptor = -1
            payload = stream.read(MAX_OUTPUT_BYTES + 1)
    except OSError as error:
        return _unreadable(path, _os_error_reason(error))
    finally:
        if descriptor != -1:
            os.close(descriptor)
    if len(payload) > MAX_OUTPUT_BYTES:
        return _unreadable(path, f"file is larger than {MAX_OUTPUT_BYTES} bytes")
    return _validate_payload(path, payload)
