"""Behavioral proofs for the deploy-key graph file reader and its server route."""

from __future__ import annotations

import http.client
import json
import os
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from key_graph_fixtures import (
    KEY_EDGE_FIELDS,
    graph_document,
    graph_path,
    write_graph,
)

from nyx import catalog, key_graph, server
from nyx.models import MAX_TEXT_UNITS

MAX_OUTPUT_BYTES = catalog.MAX_OUTPUT_BYTES
REPOSITORY_ROOT = Path(__file__).parents[1].resolve()
FORMAT_DOCUMENT = REPOSITORY_ROOT / "docs" / "deploy-key-graph-format.md"
GUIDE_DOCUMENT = REPOSITORY_ROOT / "docs" / "running-nyx.md"
README_DOCUMENT = REPOSITORY_ROOT / "README.md"
_VERSION_ONE_FIELDS = (
    "directed",
    "multigraph",
    "graph",
    "format",
    "version",
    "collected_at",
    "nodes",
    "id",
    "kind",
    "edges",
    "source",
    "target",
    "key",
    *KEY_EDGE_FIELDS,
)


@pytest.fixture
def state_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    state = tmp_path / "state"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    return state


def test_path_resolution_follows_environment_on_every_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    first = tmp_path / "first-state"
    second = tmp_path / "second-state"
    home_default = (
        home / ".local" / "state" / "deploy-key-graph" / "graph.json"
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))

    monkeypatch.setenv("XDG_STATE_HOME", str(first))
    assert key_graph.read_key_graph() == {
        "state": "absent",
        "path": str(first / "deploy-key-graph" / "graph.json"),
    }

    monkeypatch.setenv("XDG_STATE_HOME", "relative/state")
    assert key_graph.read_key_graph() == {
        "state": "absent",
        "path": str(home_default),
    }

    monkeypatch.setenv("XDG_STATE_HOME", "")
    assert key_graph.read_key_graph() == {
        "state": "absent",
        "path": str(home_default),
    }

    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    assert key_graph.read_key_graph() == {
        "state": "absent",
        "path": str(home_default),
    }

    monkeypatch.setenv("XDG_STATE_HOME", str(second))
    assert key_graph.read_key_graph() == {
        "state": "absent",
        "path": str(second / "deploy-key-graph" / "graph.json"),
    }
    assert not (tmp_path / "relative").exists()
    assert not (home / ".local").exists()
    assert not first.exists()
    assert not second.exists()


def test_path_does_not_read_config_or_use_nyx_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    state = tmp_path / "state"
    config = home / ".nyx" / "config.json"
    config.parent.mkdir(parents=True)
    config.write_text("synthetic-not-json", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XDG_STATE_HOME", str(state))

    outcome = key_graph.read_key_graph()

    assert outcome == {
        "state": "absent",
        "path": str(state / "deploy-key-graph" / "graph.json"),
    }
    assert config.read_text(encoding="utf-8") == "synthetic-not-json"
    assert sorted(item.relative_to(home).as_posix() for item in home.rglob("*")) == [
        ".nyx",
        ".nyx/config.json",
    ]
    assert not state.exists()


def test_missing_file_is_absent_and_creates_nothing(state_home: Path) -> None:
    path = graph_path(state_home)
    assert key_graph.read_key_graph() == {"state": "absent", "path": str(path)}
    assert not path.parent.exists()
    assert not state_home.exists()


def test_directory_at_the_path_is_unreadable(state_home: Path) -> None:
    path = graph_path(state_home)
    path.mkdir(parents=True)
    outcome = key_graph.read_key_graph()
    assert set(outcome) == {"state", "path", "reason"}
    assert outcome["state"] == "unreadable"
    assert outcome["path"] == str(path)
    assert "regular" in outcome["reason"]
    assert path.is_dir()


def test_reading_never_creates_or_changes_the_file_or_its_folders(
    state_home: Path,
) -> None:
    write_graph(state_home, graph_document())
    path = graph_path(state_home)
    entries_before = sorted(
        item.relative_to(state_home).as_posix() for item in state_home.rglob("*")
    )
    bytes_before = path.read_bytes()
    mtime_before = path.stat().st_mtime_ns

    outcome = key_graph.read_key_graph()

    assert outcome["state"] == "ready"
    assert path.read_bytes() == bytes_before
    assert path.stat().st_mtime_ns == mtime_before
    assert sorted(
        item.relative_to(state_home).as_posix() for item in state_home.rglob("*")
    ) == entries_before


def _padded_document(size: int) -> bytes:
    base = json.dumps(graph_document()).encode("utf-8")
    assert len(base) <= size
    return base + b" " * (size - len(base))


def test_file_of_the_exact_byte_bound_is_ready(state_home: Path) -> None:
    path = graph_path(state_home)
    path.parent.mkdir(parents=True)
    payload = _padded_document(MAX_OUTPUT_BYTES)
    assert len(payload) == MAX_OUTPUT_BYTES
    path.write_bytes(payload)

    outcome = key_graph.read_key_graph()

    assert set(outcome) == {"state", "path", "graph"}
    assert outcome["state"] == "ready"
    assert outcome["path"] == str(path)
    assert outcome["graph"] == graph_document()


def test_file_one_byte_over_the_bound_is_unreadable(state_home: Path) -> None:
    path = graph_path(state_home)
    path.parent.mkdir(parents=True)
    payload = _padded_document(MAX_OUTPUT_BYTES + 1)
    assert len(payload) == MAX_OUTPUT_BYTES + 1
    path.write_bytes(payload)

    outcome = key_graph.read_key_graph()

    assert set(outcome) == {"state", "path", "reason"}
    assert outcome["state"] == "unreadable"
    assert outcome["path"] == str(path)
    assert outcome["reason"]


def test_replaced_file_is_read_again(state_home: Path) -> None:
    first_document = graph_document()
    first_document["graph"]["collected_at"] = "2026-01-02T00:00:00Z"
    write_graph(state_home, first_document)
    first = key_graph.read_key_graph()
    assert first["state"] == "ready"
    assert first["graph"]["graph"]["collected_at"] == "2026-01-02T00:00:00Z"

    second_document = graph_document()
    second_document["graph"]["collected_at"] = "2026-01-03T00:00:00Z"
    write_graph(state_home, second_document)
    second = key_graph.read_key_graph()

    assert second["state"] == "ready"
    assert second["graph"]["graph"]["collected_at"] == "2026-01-03T00:00:00Z"
    assert second["path"] == first["path"] == str(graph_path(state_home))


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes require POSIX")
def test_named_pipe_is_unreadable_without_blocking(state_home: Path) -> None:
    path = graph_path(state_home)
    path.parent.mkdir(parents=True)
    os.mkfifo(path)
    outcome: dict[str, Any] = {}

    def read() -> None:
        try:
            outcome["result"] = key_graph.read_key_graph()
        except BaseException as error:  # noqa: BLE001
            outcome["error"] = error

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    thread.join(timeout=2.0)
    if thread.is_alive():
        try:
            writer = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        except OSError:
            pass
        else:
            os.close(writer)
        thread.join(timeout=2.0)
        pytest.fail("reading a named pipe blocked")
    if "error" in outcome:
        raise outcome["error"]
    result = outcome["result"]
    assert set(result) == {"state", "path", "reason"}
    assert result["state"] == "unreadable"
    assert result["path"] == str(path)
    assert "regular" in result["reason"]


@pytest.mark.skipif(os.name == "nt", reason="uses a POSIX non-directory parent error")
def test_other_os_error_is_unreadable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "plain-file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_STATE_HOME", str(blocker))

    outcome = key_graph.read_key_graph()

    assert set(outcome) == {"state", "path", "reason"}
    assert outcome["state"] == "unreadable"
    assert outcome["path"] == str(blocker / "deploy-key-graph" / "graph.json")
    assert outcome["reason"]


@pytest.mark.skipif(
    os.name == "nt", reason="symbolic links need extra privileges on Windows"
)
def test_links_are_followed(state_home: Path, tmp_path: Path) -> None:
    target = tmp_path / "target.json"
    target.write_text(json.dumps(graph_document()), encoding="utf-8")
    path = graph_path(state_home)
    path.parent.mkdir(parents=True)
    os.symlink(target, path)

    outcome = key_graph.read_key_graph()
    assert outcome["state"] == "ready"
    assert outcome["graph"] == graph_document()

    os.unlink(path)
    directory = tmp_path / "target-directory"
    directory.mkdir()
    os.symlink(directory, path, target_is_directory=True)
    outcome = key_graph.read_key_graph()
    assert outcome["state"] == "unreadable"
    assert "regular" in outcome["reason"]

    os.unlink(path)
    os.symlink(tmp_path / "missing.json", path)
    assert key_graph.read_key_graph() == {"state": "absent", "path": str(path)}


def _payload(document: dict[str, Any]) -> bytes:
    return json.dumps(document).encode("utf-8")


def _edge_index(document: dict[str, Any], kind: str) -> int:
    return next(
        index
        for index, edge in enumerate(document["edges"])
        if edge["kind"] == kind
    )


def _document_payload(
    mutate: Callable[[dict[str, Any]], object],
) -> Callable[[], bytes]:
    def build() -> bytes:
        document = graph_document()
        mutate(document)
        return _payload(document)

    return build


def _over_limit_integer_payload(mutate: Callable[[dict[str, Any]], object]) -> bytes:
    document = graph_document()
    mutate(document)
    payload = _payload(document)
    marker = b'"__over_limit__"'
    assert payload.count(marker) == 1
    return payload.replace(marker, b"9" * 5000)


def _update_document(document: dict[str, Any], **changes: Any) -> None:
    document.update(changes)


def _update_graph(document: dict[str, Any], **changes: Any) -> None:
    document["graph"].update(changes)


def _update_node(document: dict[str, Any], index: int, **changes: Any) -> None:
    document["nodes"][index].update(changes)


def _replace_node(document: dict[str, Any], index: int, value: Any) -> None:
    document["nodes"][index] = value


def _update_edge(document: dict[str, Any], index: int, **changes: Any) -> None:
    document["edges"][index].update(changes)


def _replace_edge(document: dict[str, Any], index: int, value: Any) -> None:
    document["edges"][index] = value


def _remove_field(
    document: dict[str, Any], collection: str, index: int, field: str
) -> None:
    document[collection][index].pop(field)


def _rename_edges_to_links(document: dict[str, Any]) -> None:
    document["links"] = document.pop("edges")


def _repeat_key_on_pair(document: dict[str, Any], first: int, second: int) -> None:
    source = document["edges"][first]
    document["edges"][second].update(
        source=source["source"], target=source["target"], key=source["key"]
    )


def _invalid_cases() -> list[Any]:
    document = graph_document()
    key_index = _edge_index(document, "key")
    secret_index = _edge_index(document, "secret_only")
    key_place = f"edges[{key_index}]"
    cases: list[Any] = [
        pytest.param(
            lambda: _payload(graph_document()) + b"\xff",
            ("key graph",),
            id="non-utf-8",
        ),
        pytest.param(
            lambda: b'{"directed": true',
            ("key graph",),
            id="invalid-json",
        ),
        pytest.param(
            lambda: _payload(graph_document())[:-1]
            + b', "duplicate": 1, "duplicate": 2}',
            ("duplicate",),
            id="duplicate-key",
        ),
        pytest.param(
            lambda: _payload(graph_document())[:-1] + b', "extra": NaN}',
            ("NaN",),
            id="non-finite-number",
        ),
        pytest.param(
            lambda: _over_limit_integer_payload(
                partial(_update_graph, version="__over_limit__")
            ),
            ("key graph",),
            id="graph-version-over-integer-limit",
        ),
        pytest.param(
            lambda: _over_limit_integer_payload(
                partial(_update_document, extra="__over_limit__")
            ),
            ("key graph",),
            id="extra-field-over-integer-limit",
        ),
        pytest.param(lambda: b"[]", ("top level",), id="top-level-not-object"),
        pytest.param(
            _document_payload(partial(_update_document, graph=[])),
            ("graph must be an object",),
            id="graph-not-object",
        ),
        pytest.param(
            _document_payload(partial(_update_graph, format="other")),
            ("graph.format",),
            id="format-not-deploy-key-graph",
        ),
        pytest.param(
            _document_payload(partial(_update_graph, version=True)),
            ("graph.version",),
            id="version-boolean",
        ),
        pytest.param(
            _document_payload(partial(_update_graph, version=1.0)),
            ("graph.version",),
            id="version-float",
        ),
        pytest.param(
            _document_payload(partial(_update_graph, format="other", version=2)),
            ("graph.format",),
            id="format-before-version",
        ),
        pytest.param(
            _document_payload(partial(_update_document, directed=False)),
            ("directed",),
            id="directed-not-true",
        ),
        pytest.param(
            _document_payload(partial(_update_document, multigraph=False)),
            ("multigraph",),
            id="multigraph-not-true",
        ),
        pytest.param(
            _document_payload(
                partial(_update_graph, collected_at="2026-02-30T00:00:00Z")
            ),
            ("graph.collected_at",),
            id="collected-at-not-real-instant",
        ),
        pytest.param(
            _document_payload(
                partial(_update_graph, collected_at="2026-01-01T00:00:00")
            ),
            ("graph.collected_at",),
            id="collected-at-wrong-shape",
        ),
        pytest.param(
            _document_payload(partial(_update_document, nodes={})),
            ("nodes must be a list",),
            id="nodes-not-list",
        ),
        pytest.param(
            _document_payload(partial(_replace_node, index=1, value="not-an-object")),
            ("nodes[1]",),
            id="node-not-object",
        ),
        pytest.param(
            _document_payload(partial(_update_node, index=0, id="bad\nid")),
            ("nodes[0].id",),
            id="node-id-not-safe-text",
        ),
        pytest.param(
            _document_payload(
                lambda document: document["nodes"][1].update(
                    id=document["nodes"][0]["id"]
                )
            ),
            ("nodes[1].id",),
            id="duplicate-node-id",
        ),
        pytest.param(
            _document_payload(partial(_update_node, index=1, kind="directory")),
            ("nodes[1].kind",),
            id="node-kind-invalid",
        ),
        pytest.param(
            _document_payload(lambda document: document.pop("edges")),
            ("edges is missing",),
            id="edges-absent",
        ),
        pytest.param(
            _document_payload(_rename_edges_to_links),
            ("links", "edges", 'edges="edges"'),
            id="links-instead-of-edges",
        ),
        pytest.param(
            _document_payload(partial(_update_document, edges={})),
            ("edges must be a list",),
            id="edges-not-list",
        ),
        pytest.param(
            _document_payload(partial(_replace_edge, index=1, value="not-an-object")),
            ("edges[1]",),
            id="edge-not-object",
        ),
        pytest.param(
            _document_payload(partial(_update_edge, index=0, kind="other")),
            ("edges[0].kind",),
            id="edge-kind-invalid",
        ),
        pytest.param(
            _document_payload(partial(_update_edge, index=0, source="missing-repository")),
            ("edges[0].source",),
            id="source-not-listed",
        ),
        pytest.param(
            _document_payload(partial(_update_edge, index=0, target="missing-reader")),
            ("edges[0].target",),
            id="target-not-listed",
        ),
        pytest.param(
            _document_payload(partial(_update_edge, index=key_index, key="bad\nkey")),
            (f"{key_place}.key",),
            id="key-not-safe-text",
        ),
        pytest.param(
            _document_payload(
                partial(_repeat_key_on_pair, first=key_index, second=key_index + 1)
            ),
            (f"edges[{key_index + 1}].key",),
            id="key-repeated-in-pair",
        ),
    ]
    for field in KEY_EDGE_FIELDS:
        cases.append(
            pytest.param(
                _document_payload(
                    partial(
                        _remove_field,
                        collection="edges",
                        index=key_index,
                        field=field,
                    )
                ),
                (f"{key_place}.{field}",),
                id=f"key-edge-missing-{field}",
            )
        )
    cases.extend(
        [
            pytest.param(
                _document_payload(partial(_update_edge, index=key_index, title=5)),
                (f"{key_place}.title",),
                id="key-title-not-string",
            ),
            pytest.param(
                _document_payload(
                    partial(_update_edge, index=key_index, title="bad\ntitle")
                ),
                (f"{key_place}.title",),
                id="key-title-not-safe-text",
            ),
            pytest.param(
                _document_payload(partial(_update_edge, index=key_index, read_only="yes")),
                (f"{key_place}.read_only",),
                id="key-read-only-not-boolean",
            ),
            pytest.param(
                _document_payload(
                    partial(_update_edge, index=key_index, created_at="2026-01-01T00:00:00")
                ),
                (f"{key_place}.created_at",),
                id="key-created-at-wrong-shape",
            ),
            pytest.param(
                _document_payload(
                    partial(
                        _update_edge,
                        index=key_index,
                        last_used="2026-02-30T00:00:00Z",
                    )
                ),
                (f"{key_place}.last_used",),
                id="key-last-used-not-real-instant",
            ),
            pytest.param(
                _document_payload(
                    partial(_update_edge, index=key_index, reader_basis="secret-only")
                ),
                (f"{key_place}.reader_basis",),
                id="key-reader-basis-invalid",
            ),
            pytest.param(
                _document_payload(partial(_update_edge, index=key_index, reader_basis=1)),
                (f"{key_place}.reader_basis",),
                id="key-reader-basis-wrong-type",
            ),
            pytest.param(
                _document_payload(
                    partial(_update_edge, index=key_index, secret_stores="Example holder")
                ),
                (f"{key_place}.secret_stores",),
                id="key-secret-stores-not-list",
            ),
            pytest.param(
                _document_payload(
                    partial(_update_edge, index=key_index, secret_stores=[""])
                ),
                (f"{key_place}.secret_stores[0]",),
                id="key-secret-stores-item-not-safe",
            ),
            pytest.param(
                _document_payload(partial(_update_edge, index=key_index, secret_stores=[5])),
                (f"{key_place}.secret_stores[0]",),
                id="key-secret-stores-item-not-string",
            ),
        ]
    )
    for field in ("source", "target", "key", "kind"):
        cases.append(
            pytest.param(
                _document_payload(
                    partial(
                        _remove_field,
                        collection="edges",
                        index=secret_index,
                        field=field,
                    )
                ),
                (f"edges[{secret_index}].{field}",),
                id=f"secret-only-missing-{field}",
            )
        )
    return cases


@pytest.mark.parametrize("build_payload, expected", _invalid_cases())
def test_invalid_document_names_the_first_failing_place(
    state_home: Path,
    build_payload: Callable[[], bytes],
    expected: tuple[str, ...],
) -> None:
    path = graph_path(state_home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(build_payload())

    outcome = key_graph.read_key_graph()

    assert set(outcome) == {"state", "path", "reason"}
    assert outcome["state"] == "invalid"
    assert outcome["path"] == str(path)
    reason = outcome["reason"]
    assert isinstance(reason, str)
    assert reason
    assert len(reason) <= MAX_TEXT_UNITS
    for fragment in expected:
        assert fragment in reason


def test_fixture_document_is_ready(state_home: Path) -> None:
    write_graph(state_home, graph_document())

    outcome = key_graph.read_key_graph()

    assert outcome == {
        "state": "ready",
        "path": str(graph_path(state_home)),
        "graph": graph_document(),
    }


def _clear_edges(document: dict[str, Any]) -> None:
    document["edges"] = []


def _accepted_mutations() -> list[Any]:
    document = graph_document()
    key_index = _edge_index(document, "key")
    key_edge = document["edges"][key_index]
    other_index = next(
        index
        for index, edge in enumerate(document["edges"])
        if edge["kind"] == "key"
        and (edge["source"], edge["target"])
        != (key_edge["source"], key_edge["target"])
    )
    unknown_index = next(
        index
        for index, node in enumerate(document["nodes"])
        if node["id"] == "unknown-reader:7"
    )
    return [
        pytest.param(
            partial(_update_edge, index=key_index, title=""),
            id="empty-title",
        ),
        pytest.param(
            partial(_update_edge, index=key_index, last_used=None, reader_basis=None),
            id="null-last-used-and-reader-basis",
        ),
        pytest.param(
            partial(_update_edge, index=key_index, secret_stores=[]),
            id="empty-secret-stores",
        ),
        pytest.param(
            partial(_update_edge, index=key_index, source=key_edge["target"]),
            id="self-loop",
        ),
        pytest.param(
            partial(_update_edge, index=other_index, key=key_edge["key"]),
            id="same-key-on-different-pair",
        ),
        pytest.param(_clear_edges, id="empty-edges"),
        pytest.param(
            partial(_update_node, index=unknown_index, kind="repository"),
            id="node-kind-decides-not-id-text",
        ),
    ]


@pytest.mark.parametrize("mutate", _accepted_mutations())
def test_accepted_variants_are_ready(
    state_home: Path, mutate: Callable[[dict[str, Any]], object]
) -> None:
    document = graph_document()
    mutate(document)
    write_graph(state_home, document)

    outcome = key_graph.read_key_graph()

    assert set(outcome) == {"state", "path", "graph"}
    assert outcome["state"] == "ready"
    assert outcome["path"] == str(graph_path(state_home))
    assert outcome["graph"] == document


def test_extra_fields_at_every_level_are_ignored_and_dropped(
    state_home: Path,
) -> None:
    document = graph_document()
    key_index = _edge_index(document, "key")
    secret_index = _edge_index(document, "secret_only")
    document["extra"] = {"nested": True}
    document["graph"]["extra"] = "ignored"
    document["nodes"][0]["extra"] = "ignored"
    document["edges"][key_index]["extra"] = "ignored"
    document["edges"][key_index]["rotate-by"] = "2099-01-01"
    document["edges"][secret_index]["extra"] = "ignored"
    write_graph(state_home, document)

    outcome = key_graph.read_key_graph()

    assert outcome["state"] == "ready"
    graph = outcome["graph"]
    assert graph == graph_document()
    assert set(graph) == {"directed", "multigraph", "graph", "nodes", "edges"}
    assert set(graph["graph"]) == {"format", "version", "collected_at"}
    for node in graph["nodes"]:
        assert set(node) == {"id", "kind"}
    for edge in graph["edges"]:
        expected = {"source", "target", "key", "kind"}
        if edge["kind"] == "key":
            expected |= set(KEY_EDGE_FIELDS)
        assert set(edge) == expected


@pytest.mark.parametrize("version", [0, 2, 42])
def test_unsupported_version_is_reported_before_version_one_rules(
    state_home: Path, version: int
) -> None:
    document = graph_document()
    document["graph"]["version"] = version
    document["directed"] = False
    write_graph(state_home, document)

    outcome = key_graph.read_key_graph()

    assert outcome == {
        "state": "unsupported",
        "path": str(graph_path(state_home)),
        "version": version,
        "version_text": str(version),
    }


def test_unsupported_version_keeps_exact_decimal_text(state_home: Path) -> None:
    version = 9007199254740993
    document = graph_document()
    document["graph"]["version"] = version
    write_graph(state_home, document)

    outcome = key_graph.read_key_graph()

    assert outcome == {
        "state": "unsupported",
        "path": str(graph_path(state_home)),
        "version": 9007199254740993,
        "version_text": "9007199254740993",
    }


def test_two_faults_name_the_earlier_node(state_home: Path) -> None:
    document = graph_document()
    document["nodes"][0]["kind"] = "directory"
    document["nodes"][1]["id"] = "bad\nid"
    write_graph(state_home, document)

    outcome = key_graph.read_key_graph()

    assert outcome["state"] == "invalid"
    assert "nodes[0].kind" in outcome["reason"]
    assert "nodes[1].id" not in outcome["reason"]


def test_two_faults_name_the_earlier_section(state_home: Path) -> None:
    document = graph_document()
    document["graph"]["collected_at"] = "not-a-timestamp"
    document["edges"][0]["kind"] = "other"
    write_graph(state_home, document)

    outcome = key_graph.read_key_graph()

    assert outcome["state"] == "invalid"
    assert "graph.collected_at" in outcome["reason"]


_ROUTE_SECURITY_HEADERS = (
    ("X-Frame-Options", "DENY"),
    ("X-Content-Type-Options", "nosniff"),
    (
        "Content-Security-Policy",
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "style-src-attr 'unsafe-inline'; img-src 'self'; font-src 'self'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'",
    ),
)
_SERVER_KINDS = ("standalone", "application")


class _UnusedCatalogProvider:
    def fetch_catalog(self) -> Any:
        raise AssertionError("the key-graph route reached the catalog provider")


class _UnusedSettingsProvider:
    def get_settings(self) -> Any:
        raise AssertionError("the key-graph route reached the settings provider")


@pytest.fixture
def served_state_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    return tmp_path


@contextmanager
def _running_server(kind: str) -> Iterator[int]:
    provider = _UnusedCatalogProvider()
    if kind == "standalone":
        instance = server.create_server(provider, port=0)
    else:
        assert kind == "application"
        instance = server._create_application_server(
            provider, port=0, settings_provider=_UnusedSettingsProvider()
        )
    thread = threading.Thread(target=instance.serve_forever, daemon=True)
    thread.start()
    try:
        yield instance.server_port
    finally:
        try:
            instance.shutdown()
            thread.join(timeout=5.0)
            if thread.is_alive():
                pytest.fail("key graph server thread did not stop")
        finally:
            instance.server_close()


def _http_request(
    port: int, method: str, host: str | None = None
) -> tuple[int, list[tuple[str, str]], bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {} if host is None else {"Host": host}
    try:
        connection.request(method, "/api/key-graph", headers=headers)
        response = connection.getresponse()
        return response.status, response.getheaders(), response.read()
    finally:
        connection.close()


def _header_values(headers: list[tuple[str, str]], name: str) -> list[str]:
    wanted = name.lower()
    return [value for key, value in headers if key.lower() == wanted]


def _assert_security_headers(headers: list[tuple[str, str]]) -> None:
    for name, value in _ROUTE_SECURITY_HEADERS:
        assert _header_values(headers, name) == [value], name


def _assert_key_graph_headers(headers: list[tuple[str, str]]) -> None:
    assert _header_values(headers, "Content-Type") == ["application/json"]
    assert _header_values(headers, "Cache-Control") == ["no-store"]
    _assert_security_headers(headers)


def _headers_without_date(headers: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(name, value) for name, value in headers if name.lower() != "date"]


@pytest.mark.parametrize("server_kind", _SERVER_KINDS)
def test_key_graph_route_serves_each_read_state_on_every_server(
    server_kind: str, served_state_home: Path
) -> None:
    path = graph_path(served_state_home)
    with _running_server(server_kind) as port:
        status, headers, body = _http_request(port, "GET")
        assert status == 200
        _assert_key_graph_headers(headers)
        assert json.loads(body) == {"state": "absent", "path": str(path)}

        path.parent.mkdir(parents=True)
        path.write_text('{"directed": true}', encoding="utf-8")
        status, headers, body = _http_request(port, "GET")
        assert status == 200
        _assert_key_graph_headers(headers)
        outcome = json.loads(body)
        assert set(outcome) == {"state", "path", "reason"}
        assert outcome["state"] == "invalid"
        assert outcome["path"] == str(path)
        assert outcome["reason"]

        write_graph(served_state_home, graph_document())
        status, headers, body = _http_request(port, "GET")
        assert status == 200
        _assert_key_graph_headers(headers)
        assert json.loads(body) == {
            "state": "ready",
            "path": str(path),
            "graph": graph_document(),
        }

        unsupported = graph_document()
        unsupported["graph"]["version"] = 2
        write_graph(served_state_home, unsupported)
        status, headers, body = _http_request(port, "GET")
        assert status == 200
        _assert_key_graph_headers(headers)
        assert json.loads(body) == {
            "state": "unsupported",
            "path": str(path),
            "version": 2,
            "version_text": "2",
        }

        path.unlink()
        path.mkdir()
        status, headers, body = _http_request(port, "GET")
        assert status == 200
        _assert_key_graph_headers(headers)
        outcome = json.loads(body)
        assert set(outcome) == {"state", "path", "reason"}
        assert outcome["state"] == "unreadable"
        assert outcome["path"] == str(path)
        assert outcome["reason"]


@pytest.mark.parametrize("server_kind", _SERVER_KINDS)
def test_key_graph_route_head_matches_get_without_a_body(
    server_kind: str, served_state_home: Path
) -> None:
    write_graph(served_state_home, graph_document())
    with _running_server(server_kind) as port:
        get_status, get_headers, get_body = _http_request(port, "GET")
        head_status, head_headers, head_body = _http_request(port, "HEAD")
    assert get_status == 200
    assert head_status == 200
    _assert_key_graph_headers(get_headers)
    _assert_key_graph_headers(head_headers)
    assert json.loads(get_body)["state"] == "ready"
    assert head_body == b""
    assert _headers_without_date(head_headers) == _headers_without_date(get_headers)


@pytest.mark.parametrize("server_kind", _SERVER_KINDS)
def test_key_graph_route_rejects_other_methods_and_foreign_hosts(
    server_kind: str, served_state_home: Path
) -> None:
    write_graph(served_state_home, graph_document())
    with _running_server(server_kind) as port:
        for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE"):
            status, headers, body = _http_request(port, method)
            assert status == 405
            _assert_security_headers(headers)
            assert body == b"Method not allowed\n"
        for host in (f"outside.invalid:{port}", f"127.0.0.1:{port + 1}"):
            assert _http_request(port, "GET", host=host)[0] == 404
            assert _http_request(port, "HEAD", host=host)[0] == 404
            assert _http_request(port, "POST", host=host)[0] == 404


@pytest.mark.parametrize("server_kind", _SERVER_KINDS)
def test_key_graph_route_reads_a_replaced_file_again(
    server_kind: str, served_state_home: Path
) -> None:
    first = graph_document()
    first["graph"]["collected_at"] = "2026-01-02T00:00:00Z"
    write_graph(served_state_home, first)
    with _running_server(server_kind) as port:
        status, headers, body = _http_request(port, "GET")
        assert status == 200
        _assert_key_graph_headers(headers)
        assert json.loads(body) == {
            "state": "ready",
            "path": str(graph_path(served_state_home)),
            "graph": first,
        }

        second = graph_document()
        second["graph"]["collected_at"] = "2026-01-03T00:00:00Z"
        write_graph(served_state_home, second)
        status, headers, body = _http_request(port, "GET")
        assert status == 200
        _assert_key_graph_headers(headers)
        assert json.loads(body) == {
            "state": "ready",
            "path": str(graph_path(served_state_home)),
            "graph": second,
        }


def _home_path_markers() -> tuple[str, ...]:
    """Absolute account home path markers, assembled so this source holds none."""
    return (
        "/".join(("", "home", "")),
        "/".join(("", "Users", "")),
        "\\".join(("C:", "Users")),
    )


def _normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _document_section(document: str, heading: str) -> str:
    assert heading in document, heading
    return document.split(heading, 1)[1].split("\n## ", 1)[0]


def test_format_document_example_is_ready(state_home: Path) -> None:
    document = FORMAT_DOCUMENT.read_text(encoding="utf-8")
    assert document.count("```") == 2
    examples = re.findall(r"^```json\n(.*?)^```", document, re.MULTILINE | re.DOTALL)
    assert len(examples) == 1
    example = examples[0]
    payload = json.loads(example)
    assert any(node["kind"] == "unknown" for node in payload["nodes"])
    assert {"key", "secret_only"} <= {edge["kind"] for edge in payload["edges"]}
    path = graph_path(state_home)
    path.parent.mkdir(parents=True)
    path.write_text(example, encoding="utf-8")

    outcome = key_graph.read_key_graph()

    assert outcome == {
        "state": "ready",
        "path": str(path),
        "graph": payload,
    }


def test_format_document_names_fields_links_rule_states_and_no_home_path() -> None:
    document = FORMAT_DOCUMENT.read_text(encoding="utf-8")
    for field in _VERSION_ONE_FIELDS:
        assert f"`{field}`" in document, field
    for fragment in (
        "`deploy-key-graph`",
        "`links`",
        "`edges`",
        'edges="edges"',
        "networkx",
        "`absent`",
        "`unreadable`",
        "`invalid`",
        "`unsupported`",
        "`ready`",
        "YYYY-MM-DDTHH:MM:SSZ",
        "$XDG_STATE_HOME/deploy-key-graph/graph.json",
        "~/.local/state/deploy-key-graph/graph.json",
    ):
        assert fragment in document, fragment
    for marker in _home_path_markers():
        assert marker not in document, marker


def test_guide_readme_and_capture_document_the_deploy_keys_view() -> None:
    guide = GUIDE_DOCUMENT.read_text(encoding="utf-8")
    readme = README_DOCUMENT.read_text(encoding="utf-8")
    guide_section = _document_section(guide, "## Use the Deploy keys view")
    normalized_section = _normalized(guide_section)
    assert (
        guide.index("## Use the Repositories view")
        < guide.index("## Use the Deploy keys view")
        < guide.index("## Capture and review the fictional example")
    )
    assert "$XDG_STATE_HOME/deploy-key-graph/graph.json" in guide_section
    assert "~/.local/state/deploy-key-graph/graph.json" in guide_section
    assert "](deploy-key-graph-format.md)" in guide_section
    assert "**Board**, **Repositories** and **Deploy keys**" in normalized_section
    for state in ("absent", "unreadable", "invalid", "unsupported", "ready"):
        assert f"`{state}`" in guide_section, state
    for marker in ("legend", "against the current time", "**Search**", "hidden"):
        assert marker in normalized_section, marker
    repositories_section = _normalized(
        _document_section(guide, "## Use the Repositories view")
    )
    assert "**Board**, **Repositories** and **Deploy keys** switch" in repositories_section

    documentation = _document_section(readme, "## Documentation")
    assert "docs/deploy-key-graph-format.md" in documentation
    assert "docs/running-nyx.md#use-the-deploy-keys-view" in documentation
    assert "**Deploy keys**" in _normalized(readme)

    assert "read the deploy-key file's contents and path" in _normalized(readme)
    for heading in ("### Desktop limits", "## If something looks wrong"):
        section = _normalized(_document_section(guide, heading))
        assert "read the deploy-key file's contents and path" in section, heading

    capture = _normalized(
        _document_section(guide, "## Capture and review the fictional example")
    )
    isolation = capture.split("Stop the owner's Nyx instance", 1)[0]
    assert "`XDG_STATE_HOME`" in isolation
    assert "inside that home" in isolation
    description = capture.split("The first image is", 1)[1]
    assert (
        "Each of the four images shows the **Board**, **Repositories** and "
        "**Deploy keys** switch"
    ) in description
