"""Section, table, definition, reference and task parsing for specification text.

Pure helpers over the lines of a specification: section bodies, Markdown
tables, stable-ID definitions and references, task blocks and file-boundary
rows, and the path helpers the verification rules share.  Depends only on the
standard library; every function is pure.

Stable IDs fall into the classes ``AC-``, ``AR-``, ``R-``, ``F-``, ``D-``,
``OPEN-``, ``O-`` and ``CL-``; a reference is found only where no letter,
digit or hyphen precedes it.  ``CL-`` closure findings are references only and
never have a definition block.  A range written between two IDs of one class
(with ``through``, ``to``, a dash or dots) expands to every ID in it; a dotted
short range such as ``D-01..5`` is recognised but not expanded.  A fenced code
block is content: ``fenced_lines`` is the one reader that marks fenced lines,
and every reader here ignores them as headings, rules, fields, definitions,
table headers and rows while keeping them in the block that holds them.  The
closure-review section opens no definition.  In a table row, ``\\|`` is a
literal pipe and separates no cells.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ID_PATTERN = re.compile(
    r"(?<![A-Z0-9-])(R-\d+|AR-\d+|F-\d+|D-\d+|AC-\d+|T\d+)(?![A-Z0-9-])"
)


# One pattern for every range form.  The full form (``end`` set) is tried first;
# the dotted short range (``short`` set) has bare end digits that follow the
# dots directly and are not followed by a letter, digit or hyphen.
STABLE_ID_RANGE = re.compile(
    r"`?(?<![A-Za-z0-9-])(?P<prefix>AR|AC|R|F|D|OPEN|O)-(?P<start>\d+)`?\s*"
    r"(?:"
    r"(?P<separator>through|to|[-–—]|\.\.\.?|…)\s*"
    r"`?(?P=prefix)-(?P<end>\d+)`?"
    r"|"
    r"(?P<short_separator>\.\.\.?|…)(?P<short>\d+)(?![A-Za-z0-9-])"
    r")",
    re.IGNORECASE,
)

DOTTED_SEPARATORS = frozenset({"..", "...", "…"})


TASK_HEADING = re.compile(r"^###\s+(T\d+)\s+[—-]\s+(.+?)\s*$")


REFERENCE_TOKEN = re.compile(
    r"(?<![A-Za-z0-9-])((?:AR|AC|R|F|D|OPEN|O|CL)-\d+)(?![A-Za-z0-9-])"
)


# Anchored at column 0: an indented line that begins with an ID is a wrapped
# continuation or a nested note, never a new definition.  Open questions take
# digits only; a closure finding is review history and never matches.
DEFINITION_LINE = re.compile(
    r"^(?:-\s+(?:\[[ xX]\]\s+)?)?(?:\*\*|`)?"
    r"((?:AC|AR|R|F|D)-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*"
    r"|(?:OPEN|O)-\d+(?![A-Za-z0-9]|-[A-Za-z0-9]))"
    r"(?:\*\*|`)?\s*(?:[—–:-]|$)"
)


TABLE_SEPARATOR = re.compile(r"^\|[\s:|-]+\|\s*$")


FENCE_OPENER = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")


CLOSURE_REVIEW_HEADING = "## Closure review"


_ESCAPED_PIPE = "\x00"


TASK_DEPENDS = re.compile(r"^-\s+Depends on:\s*(.+?)\s*$", re.IGNORECASE)


TASK_OWNS = re.compile(r"^-\s+Owns:\s*(.+?)\s*$", re.IGNORECASE)


TASK_BOUNDARIES = re.compile(r"^-\s+Boundaries:\s*(.+?)\s*$", re.IGNORECASE)


@dataclass
class Task:
    task_id: str
    dependencies: set[str] = field(default_factory=set)
    owns: set[str] = field(default_factory=set)
    boundaries: set[str] = field(default_factory=set)


def _parse_csv_ids(value: str, prefix: str) -> set[str]:
    if value.strip().lower() == "none":
        return set()
    return {item for item in ID_PATTERN.findall(value) if item.startswith(prefix)}


def _parse_boundaries(value: str) -> set[str]:
    return {match.strip() for match in re.findall(r"`([^`]+)`", value)}


def fenced_lines(lines: list[str]) -> tuple[list[bool], int | None]:
    """Mark each line that belongs to a fenced code block.

    A fence opens on a line of three or more backticks or tildes at any
    indentation; a backtick line whose remaining text holds a backtick opens
    none.  It closes on a line that, with surrounding whitespace removed, is
    only the opener's character repeated at least as many times.  A fence
    opened with indentation also closes at the first non-blank column-0 line,
    which is then read normally.  The opening and closing lines are fenced.

    A fence that is never closed hides nothing: only its opening line is
    fenced, and the lines after it are read again as ordinary text, so any
    fence that follows is recognised on its own.

    Returns one flag per line and the 1-based line of the first fence left
    open, or ``None``.
    """
    fenced: list[bool] = []
    first_open: int | None = None
    start = 0
    while True:
        flags, opened_at = _scan_fences(lines[start:])
        if opened_at is None:
            fenced.extend(flags)
            return fenced, first_open
        opened_at += start
        if first_open is None:
            first_open = opened_at
        fenced.extend(flags[: opened_at - start])
        start = opened_at


def _scan_fences(lines: list[str]) -> tuple[list[bool], int | None]:
    """Scan ``lines`` once; return the flags and the line of a fence left open."""
    fenced: list[bool] = []
    marker = ""
    indented = False
    opened_at = 0
    for number, line in enumerate(lines, 1):
        if marker:
            stripped = line.strip()
            if (
                stripped
                and set(stripped) == {marker[0]}
                and len(stripped) >= len(marker)
            ):
                marker = ""
                fenced.append(True)
                continue
            if not (indented and stripped and not line[0].isspace()):
                fenced.append(True)
                continue
            marker = ""
        opener = FENCE_OPENER.match(line)
        if opener and not (opener.group(2)[0] == "`" and "`" in opener.group(3)):
            marker = opener.group(2)
            indented = bool(opener.group(1))
            opened_at = number
            fenced.append(True)
        else:
            fenced.append(False)
    return fenced, (opened_at if marker else None)


def closure_review_lines(lines: list[str], fenced: list[bool]) -> list[bool]:
    """Mark the lines of each unfenced ``## Closure review`` section.

    A section runs from its heading to the next unfenced level-2 heading, the
    boundaries ``section_body`` uses; the next heading itself is not marked.
    """
    marked: list[bool] = []
    inside = False
    for line, is_fenced in zip(lines, fenced):
        if not is_fenced:
            if line.strip() == CLOSURE_REVIEW_HEADING:
                inside = True
            elif inside and line.startswith("## "):
                inside = False
        marked.append(inside)
    return marked


def parse_tasks(lines: list[str]) -> dict[str, Task]:
    tasks: dict[str, Task] = {}
    current: Task | None = None
    collecting_boundaries = False
    fenced, _ = fenced_lines(lines)
    for line, is_fenced in zip(lines, fenced):
        if is_fenced:
            continue
        heading = TASK_HEADING.match(line)
        if heading:
            current = Task(heading.group(1))
            tasks[current.task_id] = current
            collecting_boundaries = False
            continue
        if current is None:
            continue
        if line.startswith("## ") or (line.startswith("### ") and not heading):
            current = None
            collecting_boundaries = False
            continue
        if match := TASK_DEPENDS.match(line):
            current.dependencies = _parse_csv_ids(match.group(1), "T")
            collecting_boundaries = False
        elif match := TASK_OWNS.match(line):
            current.owns = _parse_csv_ids(match.group(1), "AC-")
            collecting_boundaries = False
        elif match := TASK_BOUNDARIES.match(line):
            current.boundaries = _parse_boundaries(match.group(1))
            collecting_boundaries = True
        elif collecting_boundaries and line.startswith(("  ", "\t")):
            current.boundaries.update(_parse_boundaries(line))
        elif line.startswith("- ") or not line.strip():
            collecting_boundaries = False
    return tasks


def strip_blanks(lines: list[str]) -> list[str]:
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def section_body(lines: list[str], heading: str) -> list[str]:
    body: list[str] = []
    inside = False
    fenced, _ = fenced_lines(lines)
    for line, is_fenced in zip(lines, fenced):
        if not is_fenced and line.strip() == heading:
            inside = True
            continue
        if inside:
            if not is_fenced and line.startswith("## "):
                break
            body.append(line)
    return strip_blanks(body)


def task_block(lines: list[str], task_id: str) -> list[str]:
    block: list[str] = []
    inside = False
    fenced, _ = fenced_lines(lines)
    for line, is_fenced in zip(lines, fenced):
        heading = None if is_fenced else TASK_HEADING.match(line)
        if heading:
            if heading.group(1) == task_id:
                inside = True
                block.append(line)
                continue
            if inside:
                break
        if inside:
            if not is_fenced and line.startswith(("## ", "### ")):
                break
            block.append(line)
    return strip_blanks(block)


def collect_definitions(lines: list[str]) -> dict[str, list[str]]:
    """Map every stable ID to its defining block.

    The IDs are `AC-NN`, `D-NN`, `F-NN`, `R-NN`, `AR-NN` and, with digits only,
    `OPEN-NN` and `O-NN`; a `CL-NN` closure finding is review history and has
    no block.  A block runs from its column-0 definition line to the next
    definition, unfenced heading, or unfenced `---` rule, and keeps any table
    and any fenced code block inside it; a table outside every block is
    ignored.  Lines of the closure-review section, up to the next unfenced
    level-2 heading, open and extend no block.
    """
    definitions: dict[str, list[str]] = {}
    current: str | None = None
    fenced, _ = fenced_lines(lines)
    review = closure_review_lines(lines, fenced)
    for line, is_fenced, in_review in zip(lines, fenced, review):
        if in_review:
            current = None
            continue
        if is_fenced:
            if current:
                definitions[current].append(line.rstrip())
            continue
        stripped = line.strip()
        if stripped.startswith("#") or stripped == "---":
            current = None
            continue
        match = DEFINITION_LINE.match(line)
        if match:
            current = match.group(1)
            definitions.setdefault(current, []).append(line.rstrip())
            continue
        if current:
            definitions[current].append(line.rstrip())
    return {key: strip_blanks(list(value)) for key, value in definitions.items()}


def referenced_ids(text: str) -> list[str]:
    """Return every cited stable ID once, the IDs of ranges first.

    A range between two IDs of one class expands to every ID in it; a dotted
    short range contributes only its first ID, through the plain citations.
    """
    ordered: list[str] = []
    for match in STABLE_ID_RANGE.finditer(text):
        if match.group("end") is None:
            continue
        prefix = match.group("prefix").upper()
        start = int(match.group("start"))
        end = int(match.group("end"))
        if end < start:
            continue
        width = max(len(match.group("start")), len(match.group("end")))
        for number in range(start, end + 1):
            identifier = f"{prefix}-{number:0{width}d}"
            if identifier not in ordered:
                ordered.append(identifier)
    for match in REFERENCE_TOKEN.finditer(text):
        identifier = match.group(1)
        if identifier not in ordered:
            ordered.append(identifier)
    return ordered


def transitive_referenced_ids(
    text: str,
    definitions: dict[str, list[str]],
    excluded: set[str] | None = None,
) -> list[str]:
    """Expand references found inside referenced definition blocks to closure."""
    excluded = excluded or set()
    ordered: list[str] = []
    pending = list(referenced_ids(text))
    while pending:
        identifier = pending.pop(0)
        if identifier in excluded or identifier in ordered:
            continue
        ordered.append(identifier)
        if identifier not in definitions:
            continue
        nested = referenced_ids("\n".join(definitions[identifier]))
        for reference in nested:
            if (
                reference != identifier
                and reference not in excluded
                and reference not in ordered
            ):
                pending.append(reference)
    return ordered


def table_rows(lines: list[str], header: str) -> list[list[str]]:
    """Return the cell lists of the table under an unfenced header line.

    Fenced lines are never a header, separator or row.  A backslash directly
    before a pipe is a literal pipe, also inside backticks and at the end of a
    row; it separates no cells and the returned cell holds ``|``.  A row
    without one splits on every pipe.
    """
    fenced, _ = fenced_lines(lines)
    for index, line in enumerate(lines):
        if fenced[index] or line.rstrip() != header:
            continue
        rows: list[list[str]] = []
        candidates = lines[index + 1 :]
        candidate_fenced = fenced[index + 1 :]
        for offset, candidate in enumerate(candidates):
            stripped = "" if candidate_fenced[offset] else candidate.rstrip()
            if not stripped.startswith("|"):
                if rows:
                    break
                if not stripped:
                    continue
                break
            if TABLE_SEPARATOR.match(stripped):
                continue
            following = (
                candidates[offset + 1].rstrip()
                if offset + 1 < len(candidates) and not candidate_fenced[offset + 1]
                else ""
            )
            if rows and TABLE_SEPARATOR.match(following):
                break
            protected = stripped.replace("\\|", _ESCAPED_PIPE)
            rows.append(
                [
                    cell.strip().replace(_ESCAPED_PIPE, "|")
                    for cell in protected.strip("|").split("|")
                ]
            )
        return rows
    return []


def explicit_authority_path(token: str) -> bool:
    source = token.split(":", 1)[0]
    return "/" in source or bool(
        re.search(r"\.(?:cfg|ini|json|md|py|toml|txt|ya?ml)$", source)
    )


def source_path_tokens(text: str) -> set[str]:
    paths: set[str] = set()
    for token in re.findall(r"`([^`]+)`", text):
        # Inline code also carries exact shell commands in verification tables.
        # A source-path reference is a single token; treating a command that
        # merely contains a slash as a path can make instruction discovery walk
        # an arbitrary (and potentially overlong) pseudo-directory name.
        if any(character.isspace() for character in token):
            continue
        if explicit_authority_path(token):
            paths.add(re.sub(r":\d+(?:-\d+)?$", "", token))
    return paths


def source_path_citations(text: str) -> list[tuple[str, int | None, int | None]]:
    citations: list[tuple[str, int | None, int | None]] = []
    for token in re.findall(r"`([^`]+)`", text):
        if not explicit_authority_path(token):
            continue
        match = re.match(r"^(.*?):(\d+)(?:-(\d+))?$", token)
        if match:
            citations.append(
                (
                    match.group(1),
                    int(match.group(2)),
                    int(match.group(3) or match.group(2)),
                )
            )
        else:
            citations.append((token, None, None))
    return citations


def boundary_paths(
    lines: list[str], tasks: dict[str, Task], contract: str = "3"
) -> tuple[dict[str, set[str]], dict[tuple[str, str], str], list[str]]:
    header = "| Task | File | Access and purpose |"
    section = section_body(lines, "## File boundaries")
    rows = table_rows(section, header)
    if not rows:
        return (
            {},
            {},
            ["file boundaries must use: " + header],
        )
    writable: dict[str, set[str]] = {}
    purposes: dict[tuple[str, str], str] = {}
    listed: dict[str, set[str]] = {}
    errors: list[str] = []
    for row in rows:
        if len(row) != 3:
            errors.append("malformed file-boundary row")
            continue
        task_ids = [item for item in ID_PATTERN.findall(row[0]) if item.startswith("T")]
        paths = _parse_boundaries(row[1])
        if len(task_ids) != 1 or len(paths) != 1:
            errors.append("each file-boundary row must name one task and one file")
            continue
        task_id = task_ids[0]
        listed.setdefault(task_id, set()).update(paths)
        if row[2].lower().startswith("write:"):
            if not re.search(r"[A-Za-z0-9]", row[2][len("write:") :]):
                errors.append(f"writable boundary purpose is empty for {task_id}")
            writable.setdefault(task_id, set()).update(paths)
            purposes[(task_id, next(iter(paths)))] = row[2]
    for task_id, task in tasks.items():
        missing = sorted(task.boundaries - listed.get(task_id, set()))
        extra = sorted(listed.get(task_id, set()) - task.boundaries)
        if missing:
            errors.append(
                f"file-boundary table omits {task_id} task boundaries: "
                + ", ".join(missing)
            )
        if extra:
            errors.append(
                f"file-boundary table adds paths absent from {task_id} task boundaries: "
                + ", ".join(extra)
            )
    return writable, purposes, errors


def criterion_contract_refs(
    criterion: str, definitions: dict[str, list[str]]
) -> tuple[list[str], list[str]]:
    text = "\n".join(definitions.get(criterion, []))
    referenced = referenced_ids(text)
    requirements = [item for item in referenced if item.startswith(("R-", "AR-"))]
    decisions = [item for item in referenced if item.startswith("D-")]
    return requirements, decisions


def within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def boundary_rows(lines: list[str], task_id: str) -> list[str]:
    section = section_body(lines, "## File boundaries")
    token = re.compile(rf"(?<![A-Za-z0-9]){re.escape(task_id)}(?![0-9])")
    rows: list[str] = []
    heading = ""
    heading_emitted = ""
    header: list[str] = []
    header_emitted = False
    fenced, _ = fenced_lines(section)
    for index, line in enumerate(section):
        if fenced[index]:
            continue
        stripped = line.rstrip()
        if stripped.startswith("### "):
            heading = stripped
            header = []
            header_emitted = False
            continue
        if not stripped.startswith("|"):
            continue
        if TABLE_SEPARATOR.match(stripped):
            continue
        following = (
            section[index + 1]
            if index + 1 < len(section) and not fenced[index + 1]
            else ""
        )
        if TABLE_SEPARATOR.match(following.rstrip()):
            header = [stripped, following.rstrip()]
            header_emitted = False
            continue
        if not token.search(stripped):
            continue
        if heading and heading_emitted != heading:
            if rows:
                rows.append("")
            rows.append(heading)
            rows.append("")
            heading_emitted = heading
            header_emitted = False
        if header and not header_emitted:
            rows.extend(header)
            header_emitted = True
        rows.append(stripped)
    return rows
