# spec-format

The `system.toml` beside this file is the exact membership authority; this
README is narrative only.

## Responsibilities

- Owns the reading of a specification anchor's header: the bounded header cut,
  the BOM-aware UTF-8 header text, the single-value metadata lines, and the
  package-owned relationship rows (`Package ID`, `Program Membership`,
  `Superseded By`, `Completion Prerequisite`). The retired `Prerequisite` and
  `Claim` labels are not header labels: a header line carrying one adds no
  relationship row. The catalog also keeps such a line out of the reported
  fields, so it is not searchable text.
- Owns the lexical rules of a git branch name. Callers add their own bounds and
  normalisation before calling it.
- Owns the parsing of specification text in `nyx/spec_body.py`: section bodies,
  Markdown tables, stable-ID definitions and references (ranged and
  transitive), task blocks (`parse_tasks`, `Task`, `task_block`), file-boundary
  rows and paths (`boundary_rows`, `boundary_paths`), source-path and
  authority-path tokens, `strip_blanks` and `within`, with the regular
  expressions they share.
  The stable-ID classes are `AC-`, `AR-`, `R-`, `F-`, `D-`, `OPEN-`, `O-` and
  `CL-`. A reference counts only where no letter, digit or hyphen precedes it.
  Every class except `CL-` has a column-0 definition block (the open-question
  classes with digits only); a `CL-` closure finding is review history and has
  none. A range written with `through`, `to`, a dash or dots between two IDs of
  one class expands to every ID in it; a dotted short range such as `D-01..5`
  is recognised and not expanded, so only its first ID is a citation. One fence
  reader (`fenced_lines`) marks the lines of a fenced code block: a fence opens
  on three or more backticks or tildes at any indentation, closes on the same
  character at least as many times, and an indented fence also ends at the first
  non-blank column-0 line. Fenced lines never start or end a section, task
  block or definition and are never a heading, field, definition, table header
  or row, but they stay in the block that holds them and their IDs still count
  as citations. Lines from the `## Closure review` heading to the next level-2
  heading open and extend no definition. In a table row `\|` is a literal pipe
  and the cell holds `|`.
- Owns the package validator in `nyx/spec_validation.py`: the required
  sections, the sanity, closure and critique-contract rules, the verification
  authorities, task and traceability rules, the branch-header check (strict
  `not applicable — <reason>` grammar, then `branch_name_is_lexical`), the
  retired-label rule that rejects the retired relationship rows in a live
  package, the rule that rejects a closure finding cited in a task excerpt, and
  the lifecycle-folder rules. A package in Done, Archive or Reference is exempt
  from the dotted-range, open-question-range, excerpt-closure and unclosed-fence
  checks and is checked only for the `through`, `to` and dash range forms. When
  the fence-aware check of such a package reports errors, it is checked once
  more with code-fence detection switched off (`fence_detection_disabled` in
  `nyx/spec_body.py`, which makes `fenced_lines` mark nothing and is restored on
  exit); if that reading is clean the package is valid, otherwise the fence-aware
  errors are returned, so a stray fence marker cannot invalidate a finished
  package. Every other
  stage, including one that cannot be read, is checked in full. Its public names are `validate_spec`,
  `validate_package`, `validate_package_attachments` and `package_lifecycle`.
- `package_lifecycle`, `validate_spec` and `validate_package`, the functions
  that determine a package's stage folder, take the specification root
  (`spec_root`) explicitly and have no default root. They also take
  `non_package_folders`, the names of top-level folders of the root that are
  not product folders (empty by default), so a caller supplies its own.
  `validate_package_attachments` takes the package folder, the already-read
  specification lines and the lifecycle name, and no root.
- `validate_package` returns the specification and lifecycle-folder errors
  only. It does not validate the content of a retrospective or a merge
  summary. Of `retrospective.md` it reads only the `Status:` line: an
  `Awaiting_Closeout` or `Done` package needs `Status: READY`.
- The validator reads no environment variable and never writes. It imports
  only the standard library and the two sibling parsers of this system.
- Depends only on the standard library and holds no state.

## Outside this boundary

- The catalog document, its protocol limits and its diagnostics (`catalog`).
- Which header values the catalog admits or tolerates as valid.

## Collaborators

- Used by `catalog`.

## Cross-system invariants

- `spec_header.py` and `spec_body.py` import nothing from Nyx;
  `spec_validation.py` imports the other two and reads the metadata lines only
  through `metadata_value` and `metadata_values`.
- The header byte limit, the header cut, the four header labels, the retired
  relationship labels and the metadata readers are defined only in
  `nyx/spec_header.py`; consumers import them and never define a second copy.
  `tests/test_spec_header.py` enforces this.
