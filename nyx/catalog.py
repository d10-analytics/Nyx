"""Dependency-light canonical catalog projection engine."""
from __future__ import annotations

import json
import os
import re
import stat
from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal, NamedTuple

from .models import (
    DECLARED_FIELDS,
    MAX_REPORTED_FIELDS,
    MAX_TEXT_UNITS,
    SCHEMA_VERSION,
    _safe_component,
    _safe_text,
    _text_units,
)
from .spec_header import (
    _HEADER_BYTE_LIMIT,
    _HEADER_LABELS,
    RETIRED_HEADER_LABELS,
    _catalog_anchor_text,
    _uuid,
    _uuid_candidates,
    branch_name_is_lexical,
    metadata_value,
    parse_header,
    read_header,
)
from .state import (
    CompletedStageError,
    _validate_completed_stage_names,
)

MAX_OUTPUT_BYTES = 2 * 1024 * 1024


class CatalogOutputTooLargeError(ValueError):
    """The rendered catalog would exceed ``MAX_OUTPUT_BYTES``."""


_INVALID_POLICY = object()

CATALOG_DIAGNOSTIC_MESSAGES = {
    "invalid_package": "invalid package",
    "unreadable_anchor": "unreadable anchor",
    "nonregular_anchor": "nonregular anchor",
    "changed_during_read": "changed during read",
    "discovery_unavailable": "discovery unavailable",
    "duplicate_program_id": "duplicate program identity",
}
# The longest diagnostic message plus its ``": "`` separator leaves this many
# UTF-16 units for the path a nested diagnostic may name, so every message the
# producer builds stays within the shared text bound.  Derived, not hard-coded:
# a longer message text lowers the limit.
_MAX_ADMITTED_PATH_UNITS = MAX_TEXT_UNITS - (
    max(_text_units(text) for text in CATALOG_DIAGNOSTIC_MESSAGES.values()) + 2
)

# Raw header values the scan keeps for ``scan_package_heads``; the rendered
# catalog never reads them.
_JOIN_LABELS = {"target_repo": "Target repo", "branch": "Branch", "baseline": "Baseline"}
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
# A retired relationship label is still a header-shaped line in an old package,
# so it is excluded beside the live labels: a finished card's All fields and
# search never show one.
_REPORTED_EXCLUSIONS = {
    label.translate(_ASCII_LOWER)
    for label in (*_HEADER_LABELS, *RETIRED_HEADER_LABELS, "Status", "Target repo")
}
_REPORTED_FIELD = re.compile(r"^\s*(?:\*\*)?([A-Z][^:*`<>|\[\]\x00-\x1f\x7f]{0,63}?)(?:\*\*:|:\*\*|:)(.*)$")


def _screen_text(value: str) -> str:
    value = "".join(" " if ord(c) < 32 or ord(c) == 127 else c for c in value).strip()
    units = 0
    end = 0
    for character in value:
        units += 2 if ord(character) > 0xFFFF else 1
        if units > MAX_TEXT_UNITS:
            break
        end += 1
    value = value[:end]
    return value if _safe_text(value) else ""


def _display_cleanup(value: str) -> str:
    """Return one header value without the decoration a writer added around it.

    A leading ``**`` comes off only when whitespace follows it, together with
    that whitespace, so a value that carries its own emphasis
    (``**APPROVED** 2026-08-27``) is shown as written.  The value is trimmed
    first and the one backtick pair enclosing the whole value then removed.
    """
    value = value.strip()
    if value.startswith("**") and value[2:3].isspace():
        value = value[2:].lstrip()
    return _strip_enclosing_pair(value)


def _reported_fields(lines: list[str]) -> list[dict[str, str]]:
    fields = []
    seen = set()
    for line in lines:
        match = _REPORTED_FIELD.fullmatch(line)
        if match is None:
            continue
        name, value = match.groups()
        name = name.strip()
        folded = name.translate(_ASCII_LOWER)
        if folded in _REPORTED_EXCLUSIONS:
            continue
        value = _screen_text(_display_cleanup(value))
        if not value or folded in seen:
            continue
        seen.add(folded)
        fields.append({"name": name, "value": value})
        if len(fields) == MAX_REPORTED_FIELDS:
            break
    return sorted(fields, key=lambda field: field["name"])



def _completion_policy(
    values: Iterable[str] | None,
) -> tuple[str, ...] | None | object:
    """Validate one optional literal completion policy without exposing input."""
    if values is None:
        return None
    try:
        return _validate_completed_stage_names(values)
    except (CompletedStageError, TypeError, ValueError):
        return _INVALID_POLICY


def _catalog_relative(path: Path, spec_root: Path) -> str:
    """Return the stable POSIX path exposed by the catalog protocol."""
    return path.relative_to(spec_root).as_posix()


def _catalog_safe_component(value: str) -> bool:
    """Return whether a filesystem name can be admitted as a catalog component."""
    return _safe_component(value)


def _catalog_diagnostic(code: str, package_path: str) -> dict[str, str]:
    return {
        "code": code,
        "message": f"{CATALOG_DIAGNOSTIC_MESSAGES[code]}: {package_path}",
    }


def _catalog_declared(lines: list[str]) -> dict[str, str | None]:
    title: str | None = None
    for line in lines:
        match = re.match(r"^#\s+(.+)", line)
        if match:
            title = match.group(1).rstrip()
            break

    values = dict.fromkeys(DECLARED_FIELDS)
    status = metadata_value(lines, "Status")
    values.update(
        title=title,
        status=None if status is None else _display_cleanup(status),
    )
    target_repo = metadata_value(lines, "Target repo")
    if target_repo is not None:
        try:
            target_path = Path(normalize_header_value(target_repo))
            if target_path.name and target_path.name not in {".", ".."}:
                values["target_project"] = target_path.name
        except (OSError, ValueError):
            pass
    return {key: _screen_text(value) if value is not None else None for key, value in values.items()}


def _catalog_mode_readable(mode: int, *, directory: bool = False) -> bool:
    read_bits = stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH
    if not mode & read_bits:
        return False
    if directory:
        execute_bits = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        return bool(mode & execute_bits)
    return True


def _catalog_is_reparse(info: os.stat_result) -> bool:
    """Return whether an entry is a static link or Windows reparse point."""
    if stat.S_ISLNK(info.st_mode):
        return True
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(getattr(info, "st_file_attributes", 0) & reparse)


def _catalog_is_document_link_name(name: str) -> bool:
    """Return whether a linked entry has a literal Markdown document name."""
    return name.endswith(".md")


def _catalog_admit_directory(path: Path, *, root: bool = False) -> Path:
    """Admit a literal readable directory without following links."""
    try:
        info = os.lstat(path)
    except (OSError, TypeError, ValueError) as error:
        if root:
            raise ValueError("specification root cannot be read") from error
        raise
    if _catalog_is_reparse(info) or not stat.S_ISDIR(info.st_mode):
        if root:
            raise ValueError("specification root cannot be read")
        raise OSError("catalog directory is not a literal directory")
    if not _catalog_mode_readable(info.st_mode, directory=True):
        if root:
            raise ValueError("specification root cannot be read")
        raise PermissionError("catalog directory cannot be read")
    return path


def _catalog_scandir(path: Path):
    """Enumerate a pathname after its parent admission check."""
    return os.scandir(path)


def _catalog_identity(info: os.stat_result) -> tuple[int, int, int, int, int, int, int]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
        getattr(info, "st_file_attributes", 0),
    )


def _catalog_read_anchor(path: Path) -> tuple[bytes | None, str | None]:
    """Read an admitted regular anchor with best-effort identity checks."""
    last_data: bytes | None = None
    for _ in range(2):
        try:
            before = os.lstat(path)
        except OSError:
            return None, "unreadable_anchor"
        if _catalog_is_reparse(before) or not stat.S_ISREG(before.st_mode):
            return None, "nonregular_anchor"
        if not _catalog_mode_readable(before.st_mode):
            return None, "unreadable_anchor"
        try:
            with path.open("rb") as stream:
                last_data = stream.read(_HEADER_BYTE_LIMIT + 3)
        except OSError:
            return last_data, "unreadable_anchor"
        try:
            after = os.lstat(path)
        except OSError:
            return last_data, "changed_during_read"
        if _catalog_identity(before) == _catalog_identity(after):
            return last_data, None
    return last_data, "changed_during_read"


def _diagnostic(code: str, package_path: str | None = None) -> dict[str, str]:
    message = CATALOG_DIAGNOSTIC_MESSAGES.get(code, "catalog diagnostic")
    if package_path:
        message = f"{message}: {package_path}"
    return {"code": code, "message": message}


def _empty_declared() -> dict[str, str | None]:
    return dict.fromkeys(DECLARED_FIELDS)


_PROGRAM_FIELD = re.compile(
    r"^\s*\*{0,2}(Program ID|Program Title)\*{0,2}\s*:\s?(.*)"
)


def _program_candidate_ids(value: str) -> set[str]:
    return _uuid_candidates(value)


def _parse_program_descriptor(
    lines: list[str], directory_id: str | None, program_path: str
) -> tuple[dict[str, object], set[str], list[dict[str, str]]]:
    values: dict[str, list[str]] = {"Program ID": [], "Program Title": []}
    for line in lines:
        match = _PROGRAM_FIELD.match(line)
        if match:
            values[match.group(1)].append(match.group(2).rstrip())

    candidates: set[str] = set()
    for value in values["Program ID"]:
        candidates.update(_program_candidate_ids(value))
    diagnostics: list[dict[str, str]] = []
    has_forbidden_content = any(
        line.strip() and not _PROGRAM_FIELD.match(line) for line in lines
    )
    program_id: str | None = None
    title: str | None = None
    valid = (
        len(values["Program ID"]) == 1
        and len(values["Program Title"]) == 1
        and not has_forbidden_content
    )
    if valid:
        program_id = _uuid(values["Program ID"][0].strip())
        title_value = values["Program Title"][0]
        if (
            program_id is None
            or directory_id is None
            or program_id != directory_id
            or not 1 <= len(title_value) <= 120
            or any(ord(character) < 32 or ord(character) == 127 for character in title_value)
        ):
            valid = False
        else:
            title = title_value
    if not valid:
        diagnostics.append(_diagnostic("invalid_package", program_path))
    return (
        {
            "program_id": program_id,
            "title": title,
            "program_path": program_path,
            "candidate_ids": candidates,
            "diagnostics": diagnostics,
        },
        candidates,
        diagnostics,
    )


def _scan_programs(
    repository_path: Path,
    spec_root: Path,
    programs: list[dict[str, object]],
    diagnostics: list[dict[str, str]],
) -> None:
    """Read program metadata through the shared pathname scanner."""
    reference_path = repository_path / "Reference"
    namespace_path = reference_path / "Programs"
    try:
        _catalog_admit_directory(reference_path)
    except FileNotFoundError:
        return
    except OSError:
        diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(reference_path, spec_root)))
        return
    try:
        _catalog_admit_directory(namespace_path)
    except FileNotFoundError:
        return
    except OSError:
        diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(namespace_path, spec_root)))
        return
    try:
        with _catalog_scandir(namespace_path) as entries:
            children = sorted(entries, key=lambda item: item.name)
    except OSError:
        diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(namespace_path, spec_root)))
        return
    for child in children:
        directory_id = _uuid(child.name)
        if directory_id is None:
            continue
        program_dir = namespace_path / child.name
        program_path = _catalog_relative(program_dir, spec_root)
        try:
            _catalog_admit_directory(program_dir)
        except FileNotFoundError:
            diagnostics.append(_catalog_diagnostic("discovery_unavailable", program_path))
            continue
        except OSError:
            diagnostics.append(_diagnostic("invalid_package", program_path))
            continue
        data, read_diagnostic = _catalog_read_anchor(program_dir / "program.md")
        if data is None:
            diagnostics.append(_catalog_diagnostic(read_diagnostic or "unreadable_anchor", program_path))
            continue
        text = _catalog_anchor_text(data, cut=False)
        if text is None:
            diagnostics.append(_catalog_diagnostic("invalid_package", program_path))
            continue
        lines = text.splitlines()
        parsed, candidates, parsed_diagnostics = _parse_program_descriptor(
            lines, directory_id, program_path
        )
        parsed["candidate_ids"] = candidates
        parsed["read_diagnostic"] = read_diagnostic
        if read_diagnostic:
            parsed["diagnostics"].append(_catalog_diagnostic(read_diagnostic, program_path))
            diagnostics.append(_catalog_diagnostic(read_diagnostic, program_path))
        programs.append(parsed)
        diagnostics.extend(parsed_diagnostics)


def _program_index(
    descriptors: list[dict[str, object]],
) -> dict[str, list[dict[str, object]]]:
    index: dict[str, list[dict[str, object]]] = {}
    for descriptor in descriptors:
        program_id = descriptor.get("program_id")
        if program_id is not None:
            index.setdefault(str(program_id), []).append(descriptor)
    return index


def _resolve_program(
    relationship: dict[str, object],
    program_index: dict[str, list[dict[str, object]]],
    program_coverage_complete: bool,
) -> None:
    context = relationship["program"]
    program_id = context["program_id"]
    if program_id is None:
        return
    if not program_coverage_complete:
        context["resolution"] = "unknown"
        return
    candidates = program_index.get(program_id, [])
    if not candidates:
        context["resolution"] = "unknown"
    elif len(candidates) > 1:
        context["resolution"] = "unknown"
    else:
        descriptor = candidates[0]
        if descriptor["diagnostics"]:
            context["resolution"] = "unknown"
        else:
            context["resolution"] = "resolved"
            context["title"] = descriptor["title"]


def _scan_stage(
    stage_path: Path,
    lifecycle: str,
    spec_root: Path,
    records: list[dict[str, object]],
    discovery_diagnostics: list[dict[str, str]],
) -> bool:
    """Traverse one lifecycle stage using pathname admission at every boundary."""
    pending: list[Path] = [stage_path]
    complete = True
    while pending:
        current = pending.pop()
        try:
            with _catalog_scandir(current) as entries:
                children = sorted(entries, key=lambda item: item.name)
        except OSError:
            discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(current, spec_root)))
            complete = False
            continue
        anchor = next((child for child in children if child.name == "spec.md"), None)
        if anchor is not None:
            package_path = _catalog_relative(current, spec_root)
            data, read_diagnostic = _catalog_read_anchor(current / "spec.md")
            declared = _empty_declared()
            relationship = None
            candidates: set[str] = set()
            package_id: str | None = None
            reported_fields = []
            join: dict[str, str | None] = dict.fromkeys(_JOIN_LABELS)
            decode_diagnostic: str | None = None
            if data is not None:
                lines, decode_diagnostic = read_header(data)
                if lines:
                    declared = _catalog_declared(lines)
                    join = {
                        key: metadata_value(lines, label)
                        for key, label in _JOIN_LABELS.items()
                    }
                    relationship, candidates, package_id = parse_header(lines)
                    reported_fields = _reported_fields(lines)
            records.append(
                {
                    "package_path": package_path,
                    "lifecycle": lifecycle,
                    "stage": stage_path.name,
                    "data": data,
                    "read_diagnostic": (
                        read_diagnostic
                        if data is None
                        else read_diagnostic or decode_diagnostic
                    ),
                    "declared": declared,
                    "relationship": relationship,
                    "candidate_ids": candidates,
                    "package_id": package_id,
                    "reported_fields": reported_fields,
                    "join": join,
                }
            )
            continue
        for child in children:
            if child.name in {".pipeline", "Reference"}:
                continue
            child_path = current / child.name
            parent_relative = _catalog_relative(current, spec_root)
            # Admit the child before ``stat``, the Markdown-link exemption and
            # the directory test: an unadmitted name or an over-limit relative
            # path yields a diagnostic naming the admitted parent, never the
            # raw child, and marks the stage incomplete.
            if not _safe_component(child.name) or _text_units(
                f"{parent_relative}/{child.name}"
            ) > _MAX_ADMITTED_PATH_UNITS:
                discovery_diagnostics.append(
                    _catalog_diagnostic("discovery_unavailable", parent_relative)
                )
                complete = False
                continue
            try:
                child_info = child.stat(follow_symlinks=False)
            except OSError:
                discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(child_path, spec_root)))
                complete = False
                continue
            if _catalog_is_reparse(child_info):
                if _catalog_is_document_link_name(child.name):
                    continue
                discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(child_path, spec_root)))
                complete = False
                continue
            if not stat.S_ISDIR(child_info.st_mode):
                continue
            if not _catalog_mode_readable(child_info.st_mode, directory=True):
                discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(child_path, spec_root)))
                complete = False
                continue
            pending.append(child_path)
    return complete


def _build_candidate_index(
    records: Iterable[dict[str, object]],
) -> dict[str, list[dict[str, object]]]:
    """Index scan records by every package ID they could answer to."""
    index: dict[str, list[dict[str, object]]] = {}
    for record in records:
        for candidate in record["candidate_ids"]:
            index.setdefault(candidate, []).append(record)
    return index


def _resolve_edge_target(
    source: dict[str, object],
    row: dict[str, object],
    index: dict[str, list[dict[str, object]]],
    identity_complete: bool,
) -> dict[str, object] | None:
    """Return the target record a prerequisite row resolves to, or None.

    A row resolves only when it names exactly one readable, identified package
    other than the source, and the scan's identity coverage is complete.  A row
    naming the source itself never resolves, so the board keeps drawing it as
    an unresolved target.
    """
    target_id = row["target_package_id"]
    if target_id is None or not identity_complete:
        return None
    candidates = index.get(target_id, [])
    if len(candidates) != 1:
        return None
    target = candidates[0]
    if target is source or target.get("read_diagnostic") is not None:
        return None
    if target.get("package_id") != target_id or not target.get("relationship"):
        return None
    return target


def _edge(
    source: dict[str, object],
    row: dict[str, object],
    index: dict[str, list[dict[str, object]]],
    identity_complete: bool,
) -> dict[str, object]:
    """Serve one prerequisite row as its target and resolution reason."""
    return {
        "target_package_id": row["target_package_id"],
        "reason": (
            "resolved"
            if _resolve_edge_target(source, row, index, identity_complete)
            else "unresolved"
        ),
    }


def _render_entry(
    record: dict[str, object],
    index: dict[str, list[dict[str, object]]],
    identity_complete: bool,
    program_index: dict[str, list[dict[str, object]]],
    program_coverage_complete: bool,
) -> dict[str, object]:
    relationship = record["relationship"]
    if relationship is None:
        relationship = {
            "prerequisites": [],
            "program": {
                "program_id": None,
                "title": None,
                "resolution": "not_declared",
            },
        }
    _resolve_program(
        relationship,
        program_index,
        program_coverage_complete,
    )
    rendered_edges = [
        _edge(record, row, index, identity_complete)
        for row in relationship["prerequisites"]
    ]
    rendered_edges.sort(key=lambda edge: str(edge["target_package_id"] or ""))
    package_path = str(record["package_path"])
    path_parts = package_path.split("/")
    project, stage = path_parts[0], path_parts[1]
    return {
        "package_id": record["package_id"],
        "package_path": package_path,
        "project": project,
        "stage": stage,
        "declared": record["declared"],
        "reported_fields": record["reported_fields"],
        "relationship": {
            "prerequisites": rendered_edges,
            "program": dict(relationship["program"]),
        },
    }


class _CatalogScan(NamedTuple):
    """One captured scan of a specification root, before any rendering."""

    records: list[dict[str, object]]
    discovery_diagnostics: list[dict[str, str]]
    identity_diagnostics: list[dict[str, str]]
    program_descriptors: list[dict[str, object]]
    program_diagnostics: list[dict[str, str]]
    inventory_projects: list[dict[str, str]]
    inventory_stages: list[dict[str, str]]


def _scan_specification_root(spec_root: Path) -> _CatalogScan:
    """Capture every package record, inventory and diagnostic of one root."""
    records: list[dict[str, object]] = []
    discovery_diagnostics: list[dict[str, str]] = []
    program_descriptors: list[dict[str, object]] = []
    program_diagnostics: list[dict[str, str]] = []
    inventory_projects: list[dict[str, str]] = []
    inventory_stages: list[dict[str, str]] = []
    spec_root = Path(spec_root)
    root_path = _catalog_admit_directory(spec_root, root=True)
    try:
        with _catalog_scandir(root_path) as entries:
            repositories = sorted(entries, key=lambda item: item.name)
    except OSError as error:
        raise ValueError("specification root cannot be read") from error
    for repository in repositories:
        if repository.name.startswith(".") or repository.name == "Reference":
            continue
        repository_path = spec_root / repository.name
        if not _catalog_safe_component(repository.name):
            discovery_diagnostics.append(
                _catalog_diagnostic("discovery_unavailable", _catalog_relative(spec_root, spec_root))
            )
            continue
        try:
            repository_info = repository.stat(follow_symlinks=False)
        except OSError:
            discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(spec_root, spec_root)))
            inventory_projects.append({"name": repository.name, "availability": "incomplete"})
            continue
        if _catalog_is_reparse(repository_info):
            if _catalog_is_document_link_name(repository.name):
                continue
            discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(spec_root, spec_root)))
            continue
        if not stat.S_ISDIR(repository_info.st_mode):
            continue
        if not _catalog_mode_readable(repository_info.st_mode, directory=True):
            discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(repository_path, spec_root)))
            inventory_projects.append({"name": repository.name, "availability": "incomplete"})
            continue
        project_inventory = {"name": repository.name, "availability": "complete"}
        inventory_projects.append(project_inventory)
        _scan_programs(
            repository_path, spec_root,
            program_descriptors, program_diagnostics,
        )
        try:
            with _catalog_scandir(repository_path) as stage_entries:
                stage_candidates = sorted(stage_entries, key=lambda item: item.name)
        except OSError:
            discovery_diagnostics.append(
                _catalog_diagnostic("discovery_unavailable", _catalog_relative(repository_path, spec_root))
            )
            project_inventory["availability"] = "incomplete"
            stage_candidates = []
        for stage_entry in stage_candidates:
                directory = stage_entry.name
                if (
                    directory.startswith(".")
                    or directory in {"Reference", ".pipeline"}
                    or not _catalog_safe_component(directory)
                ):
                    if not directory.startswith(".") and directory not in {"Reference", ".pipeline"}:
                        discovery_diagnostics.append(
                            _catalog_diagnostic("discovery_unavailable", _catalog_relative(repository_path, spec_root))
                        )
                    continue
                stage_path = repository_path / directory
                try:
                    stage_info = stage_entry.stat(follow_symlinks=False)
                except OSError:
                    discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(stage_path, spec_root)))
                    inventory_stages.append(
                        {"project": repository.name, "stage": directory, "availability": "incomplete"}
                    )
                    project_inventory["availability"] = "incomplete"
                    continue
                if _catalog_is_reparse(stage_info):
                    if _catalog_is_document_link_name(directory):
                        continue
                    discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(repository_path, spec_root)))
                    continue
                if not stat.S_ISDIR(stage_info.st_mode):
                    continue
                if not _catalog_mode_readable(stage_info.st_mode, directory=True):
                    discovery_diagnostics.append(_catalog_diagnostic("discovery_unavailable", _catalog_relative(stage_path, spec_root)))
                    inventory_stages.append(
                        {"project": repository.name, "stage": directory, "availability": "incomplete"}
                    )
                    project_inventory["availability"] = "incomplete"
                    continue
                stage_inventory = {
                    "project": repository.name,
                    "stage": directory,
                    "availability": "complete",
                }
                inventory_stages.append(stage_inventory)
                if not _scan_stage(
                    stage_path, directory, spec_root,
                    records, discovery_diagnostics,
                ):
                    stage_inventory["availability"] = "incomplete"
                    project_inventory["availability"] = "incomplete"

    discovery_diagnostics.sort(key=lambda item: (item["code"], item["message"]))
    identity_diagnostics = list(discovery_diagnostics)
    for record in records:
        if record["read_diagnostic"] in {
            "unreadable_anchor",
            "nonregular_anchor",
            "changed_during_read",
            "invalid_package",
        }:
            identity_diagnostics.append(
                _diagnostic(record["read_diagnostic"], record["package_path"])
            )
    identity_diagnostics.sort(key=lambda item: (item["code"], item["message"]))
    return _CatalogScan(
        records,
        discovery_diagnostics,
        identity_diagnostics,
        program_descriptors,
        program_diagnostics,
        inventory_projects,
        inventory_stages,
    )


def _build_catalog(
    spec_root: Path,
    *,
    completed_stage_names: Iterable[str] | None = None,
    configuration_revision: str | None = None,
) -> str:
    """Build the relationship catalog from one captured scan."""
    completion_policy_value = _completion_policy(completed_stage_names)
    completion_policy = (
        completion_policy_value
        if completion_policy_value is not _INVALID_POLICY
        and completion_policy_value is not None
        else None
    )
    # Terminal stages are the literal stages the account marks as "counts as
    # finished" (the completion policy).  Nyx exposes them to the browser as a
    # display grouping only: the board keeps finished rows on the page and the
    # "Hide terminal rows" control decides whether they are shown.
    #
    # The policy also answers which packages are finished, for the package
    # heads a checkout read joins against.  It never evaluates a prerequisite:
    # an edge is resolved by the target it names alone.
    #
    # The completion policy is already canonical (sorted and unique) because it
    # comes from ``_validate_completed_stage_names``.  An invalid or absent
    # policy yields no terminal stages rather than surfacing a partial set.
    terminal_stages = tuple(completion_policy) if completion_policy else ()
    if configuration_revision is not None and not isinstance(configuration_revision, str):
        raise ValueError("configuration revision must be text or null")
    scan = _scan_specification_root(Path(spec_root))
    records = scan.records
    discovery_diagnostics = scan.discovery_diagnostics
    identity_diagnostics = scan.identity_diagnostics
    program_descriptors = scan.program_descriptors
    program_diagnostics = scan.program_diagnostics
    inventory_projects = scan.inventory_projects
    inventory_stages = scan.inventory_stages
    index = _build_candidate_index(records)
    identity_complete = not identity_diagnostics

    program_index = _program_index(program_descriptors)
    for candidate, candidates in program_index.items():
        if len(candidates) > 1:
            for descriptor in candidates:
                descriptor["diagnostics"].append(
                    _diagnostic("duplicate_program_id", descriptor["program_path"])
                )
            program_diagnostics.extend(
                _diagnostic("duplicate_program_id", descriptor["program_path"])
                for descriptor in candidates
            )
    program_diagnostics.sort(key=lambda item: (item["code"], item["message"]))
    program_coverage_complete = not program_diagnostics
    for record in records:
        relationship = record.get("relationship")
        if relationship is None:
            continue
        program_id = relationship["program"].get("program_id")
        if program_id is not None:
            for descriptor in program_index.get(program_id, []):
                descriptor.setdefault("member_package_ids", []).append(record.get("package_id"))

    records.sort(key=lambda record: str(record["package_path"]))
    entries = [
        _render_entry(
            record,
            index,
            identity_complete,
            program_index,
            program_coverage_complete,
        )
        for record in records
    ]
    emitted_program_ids = {
        record["relationship"]["program"]["program_id"]
        for record in records
        if record.get("relationship")
        and record["relationship"]["program"].get("program_id") is not None
    }
    rendered_programs = []
    for descriptor in sorted(
        (
            item
            for item in program_descriptors
            if item.get("program_id") is not None
            and not item.get("diagnostics")
            and item["program_id"] in emitted_program_ids
        ),
        key=lambda item: str(item["program_id"]),
    ):
        rendered_programs.append(
            {
                "program_id": descriptor["program_id"],
                "title": descriptor["title"],
                "member_package_ids": sorted(
                    member
                    for member in descriptor.get("member_package_ids", [])
                    if member is not None
                ),
            }
        )
    catalog: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "catalog_digest": None,
        "configuration_revision": configuration_revision,
        "inventory": {
            "projects": inventory_projects,
            "stages": inventory_stages,
        },
        "terminal_stages": list(terminal_stages),
        "identity_coverage": {"state": "complete" if identity_complete else "incomplete", "diagnostics": identity_diagnostics},
        "program_coverage": {
            "state": "complete" if program_coverage_complete else "incomplete",
            "diagnostics": program_diagnostics,
        },
        "discovery_diagnostics": discovery_diagnostics,
        "entries": entries,
        "programs": rendered_programs,
    }
    digest_input = dict(catalog)
    digest_input.pop("catalog_digest")
    catalog["catalog_digest"] = sha256(
        json.dumps(digest_input, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    rendered = json.dumps(catalog, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    if len(rendered.encode("utf-8")) + 1 > MAX_OUTPUT_BYTES:
        raise CatalogOutputTooLargeError("catalog output exceeds 2 MiB")
    return rendered


def build_catalog(
    spec_root: Path,
    *,
    completed_stage_names: Iterable[str] | None = None,
    configuration_revision: str | None = None,
) -> str:
    """Build the deterministic catalog without shared validation hooks."""
    return _build_catalog(
        spec_root,
        completed_stage_names=completed_stage_names,
        configuration_revision=configuration_revision,
    )


def scan_catalog(
    spec_root: Path,
    *,
    completed_stage_names: Iterable[str] | None = None,
    configuration_revision: str | None = None,
) -> str:
    """Build the deterministic catalog."""
    return _build_catalog(
        spec_root,
        completed_stage_names=completed_stage_names,
        configuration_revision=configuration_revision,
    )


_NOT_APPLICABLE = "not applicable"


def _strip_enclosing_pair(value: str) -> str:
    """Return ``value`` without the one backtick pair that wraps the whole value.

    A pair comes off only when it encloses a value longer than two characters
    and no other backtick lies between its ends, so two code spans and a
    double-backticked word stay as written.
    """
    if (
        len(value) > 2
        and value.startswith("`")
        and value.endswith("`")
        and "`" not in value[1:-1]
    ):
        return value[1:-1]
    return value


def normalize_header_value(raw: str) -> str:
    """Return one raw header value without its bold-label residue or backticks.

    Removes a leading ``**`` and the spaces after it (the value of
    ``**Label:** text`` arrives as ``** text``), trims, and drops the one pair
    of backticks that wraps the whole value.  The pair is removed only when it
    encloses the value and holds no other backtick, so a value made of several
    code spans is returned as written.
    """
    value = raw
    if value.startswith("**"):
        value = value[2:].lstrip(" ")
    return _strip_enclosing_pair(value.strip())


def _is_branch_name(value: str) -> bool:
    """Lexical subset of ``git check-ref-format --branch`` plus the text bound."""
    if _text_units(value) > MAX_TEXT_UNITS:
        return False
    return branch_name_is_lexical(value)


@dataclass(frozen=True)
class TargetRepoHead:
    """A package's ``Target repo:`` header: ``usable``, ``invalid`` or ``absent``."""

    status: Literal["usable", "invalid", "absent"]
    path: str | None


@dataclass(frozen=True)
class BranchHead:
    """A package's ``Branch:`` header.

    ``declared`` carries the branch name; ``not_applicable`` is the documented
    form for a package with no branch; any other present value is ``invalid``.
    """

    status: Literal["declared", "not_applicable", "invalid", "absent"]
    name: str | None


@dataclass(frozen=True)
class BaselineHead:
    """A package's ``Baseline:`` header.

    ``declared`` carries the full lowercase commit ID (40 or 64 hex characters);
    any other present value is ``invalid``.
    """

    status: Literal["declared", "invalid", "absent"]
    sha: str | None


@dataclass(frozen=True)
class PackageHead:
    """The header facts of one package that a checkout can be joined to."""

    package_path: str
    package_id: str | None
    finished: bool
    superseded: bool
    target_repo: TargetRepoHead
    branch: BranchHead
    baseline: BaselineHead


@dataclass(frozen=True)
class PackageScanRecord:
    """The header facts of one package the catalog lists, never its contents.

    ``package_path`` is relative to the specification root; ``stage`` is the raw
    stage folder name.  ``read_diagnostic`` is the catalog's read diagnostic for
    the specification (``None`` when it was read).  ``relationship`` is the
    parsed relationship (``None`` when the header was not readable), whose
    ``prerequisites`` rows carry the target package ID a completion row names
    and nothing else.  A consumer that needs the specification text reads
    ``package_path`` under the root itself.
    """

    package_path: str
    stage: str
    read_diagnostic: str | None
    relationship: dict[str, object] | None
    candidate_ids: frozenset[str]
    package_id: str | None


@dataclass(frozen=True)
class PackageScan:
    """Package records of one scan; ``status`` is the scan's identity coverage."""

    status: Literal["complete", "incomplete"]
    records: tuple[PackageScanRecord, ...]


@dataclass(frozen=True)
class PackageHeads:
    """Package heads of one scan; ``status`` is the scan's identity coverage."""

    status: Literal["complete", "incomplete"]
    heads: tuple[PackageHead, ...]


def _target_repo_head(raw: str | None) -> TargetRepoHead:
    value = normalize_header_value(raw) if raw is not None else ""
    if not value:
        return TargetRepoHead("absent", None)
    if os.path.isabs(value):
        return TargetRepoHead("usable", value)
    return TargetRepoHead("invalid", None)


def _branch_head(raw: str | None) -> BranchHead:
    value = normalize_header_value(raw) if raw is not None else ""
    if not value:
        return BranchHead("absent", None)
    if value[: len(_NOT_APPLICABLE)].translate(_ASCII_LOWER) == _NOT_APPLICABLE:
        return BranchHead("not_applicable", None)
    if _is_branch_name(value):
        return BranchHead("declared", value)
    return BranchHead("invalid", None)


_COMMIT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


def _baseline_head(raw: str | None) -> BaselineHead:
    tokens = (normalize_header_value(raw) if raw is not None else "").split()
    if not tokens:
        return BaselineHead("absent", None)
    token = _strip_enclosing_pair(tokens[0])
    if _COMMIT_ID.fullmatch(token):
        return BaselineHead("declared", token)
    return BaselineHead("invalid", None)


def _finished_stages(completed_stage_names: Iterable[str] | None) -> frozenset[str]:
    """The stages that finish a package: empty unless the policy is valid and non-empty."""
    value = _completion_policy(completed_stage_names)
    return frozenset(value) if value is not _INVALID_POLICY and value else frozenset()


def finished_policy(
    completed_stage_names: Iterable[str] | None,
) -> Literal["configured", "not_configured"]:
    """Say whether ``completed_stage_names`` is a valid, non-empty completion policy."""
    return "configured" if _finished_stages(completed_stage_names) else "not_configured"


def scan_packages(spec_root: Path) -> PackageScan:
    """Return one record per package the catalog lists under one root.

    Wraps the one scan the catalog renders from; it walks the tree once and
    reads no file again.  Records are ordered by package path.  An unreadable
    root raises the catalog's ``ValueError``.
    """
    scan = _scan_specification_root(Path(spec_root))
    records = tuple(
        PackageScanRecord(
            package_path=str(record["package_path"]),
            stage=str(record["stage"]),
            read_diagnostic=record["read_diagnostic"],
            relationship=record["relationship"],
            candidate_ids=frozenset(record["candidate_ids"]),
            package_id=record["package_id"],
        )
        for record in sorted(scan.records, key=lambda item: str(item["package_path"]))
    )
    return PackageScan(
        status="incomplete" if scan.identity_diagnostics else "complete",
        records=records,
    )


def scan_package_heads(
    spec_root: Path,
    *,
    completed_stage_names: Iterable[str] | None = None,
) -> PackageHeads:
    """Return the header facts of every package under one specification root.

    Uses the scan the catalog renders from.  An unreadable root raises the
    catalog's ``ValueError``.  A package is finished only when its stage is in
    a valid, non-empty ``completed_stage_names``; otherwise no package is
    finished (see ``finished_policy``).
    """
    finished_stages = _finished_stages(completed_stage_names)
    scan = _scan_specification_root(Path(spec_root))
    heads = []
    for record in sorted(scan.records, key=lambda item: str(item["package_path"])):
        relationship = record["relationship"]
        join = record["join"]
        heads.append(
            PackageHead(
                package_path=str(record["package_path"]),
                package_id=record["package_id"],
                finished=record["stage"] in finished_stages,
                superseded=bool(
                    relationship
                    and relationship["superseded_by"]["package_id"] is not None
                ),
                target_repo=_target_repo_head(join["target_repo"]),
                branch=_branch_head(join["branch"]),
                baseline=_baseline_head(join["baseline"]),
            )
        )
    return PackageHeads(
        status="incomplete" if scan.identity_diagnostics else "complete",
        heads=tuple(heads),
    )
