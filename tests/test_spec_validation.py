"""Tests of the specification validator rules."""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from spec_fixtures import (  # noqa: F401
    CLEAN_LEDGER,
    VALID_SPEC,
    VALID_SPEC_V3,
    VALIDATOR,
    with_ledger,
)

from nyx import spec_body, spec_validation


class ValidateWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "AGENTS.md").write_text("test authority\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write(self, name: str, content: str) -> Path:
        path = self.root / name
        path.write_text(
            content.replace("Target repo: /tmp/repo", f"Target repo: {self.repo}"),
            encoding="utf-8",
        )
        return path

    def test_valid_spec_passes(self) -> None:
        spec = self.write("spec.md", VALID_SPEC)
        self.assertEqual([], VALIDATOR.validate_spec(spec))

    def test_contract_two_requires_closure_matrix(self) -> None:
        start = VALID_SPEC.index("## Closure matrix")
        end = VALID_SPEC.index("## Verification")
        spec = self.write("spec.md", VALID_SPEC[:start] + VALID_SPEC[end:])
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(
            any("missing required section: ## Closure matrix" in e for e in errors)
        )

    def test_under_development_package_accepts_legacy_contract_two(self) -> None:
        package = self.root / "specs" / "under_development" / "feature"
        package.mkdir(parents=True)
        spec = package / "spec.md"
        spec.write_text(
            VALID_SPEC,
            encoding="utf-8",
        )
        self.assertEqual([], VALIDATOR.validate_spec(spec))

    def test_contract_two_remains_supported_outside_active_critique(self) -> None:
        spec = self.write("spec.md", VALID_SPEC)
        self.assertEqual([], VALIDATOR.validate_spec(spec))

    def test_valid_contract_three_uses_generated_traceability(self) -> None:
        spec = self.write("spec.md", VALID_SPEC_V3)
        self.assertEqual([], VALIDATOR.validate_spec(spec))
        self.assertNotIn("## Closure matrix", VALID_SPEC_V3)

    def test_contract_three_requires_complete_reconciled_preflight(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC_V3.replace(
                "| Commit order | `T01` dependency and boundaries | RECONCILED |\n",
                "| Commit order | `T01` dependency and boundaries | OPEN |\n",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("'Commit order' is not RECONCILED" in e for e in errors))

    def test_contract_three_requires_criterion_requirement_and_decision_refs(
        self,
    ) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC_V3.replace("Under `R-01` and `D-01`, ", ""),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("AC-01 must cite" in e for e in errors))

    def test_contract_three_requires_owned_ac_in_each_writable_purpose(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC_V3.replace(
                "Write: natural trigger proof for `AC-01`",
                "Write: natural trigger proof",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("purpose must cite an owned AC ID" in e for e in errors))

    def test_contract_three_rejects_stored_closure_matrix(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC_V3.replace(
                "## Closure preflight",
                "## Closure matrix\n\nOld duplicate.\n\n## Closure preflight",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("remove stored ## Closure matrix" in e for e in errors))

    def test_contract_three_queue_requires_recorded_human_gates(self) -> None:
        package = self.root / "specs" / "queue" / "feature"
        package.mkdir(parents=True)
        spec = package / "spec.md"
        spec.write_text(
            VALID_SPEC_V3.replace("Closure: approved", "Closure: pending").replace(
                "Human Sanity Decision: AFFIRMED", "Human Sanity Decision: PENDING"
            ),
            encoding="utf-8",
        )
        errors = VALIDATOR.validate_package(package)
        self.assertTrue(any("requires Closure: approved" in error for error in errors))
        self.assertTrue(
            any("affirmative human sanity decision" in error for error in errors)
        )

    def test_contract_three_queue_rejects_affirmed_nonproceed_recommendation(
        self,
    ) -> None:
        package = self.root / "specs" / "queue" / "feature"
        package.mkdir(parents=True)
        spec = package / "spec.md"
        spec.write_text(
            VALID_SPEC_V3.replace(
                "Target repo: /tmp/repo", f"Target repo: {self.repo}"
            ).replace(
                "Sanity Recommendation: IMPLEMENT", "Sanity Recommendation: REJECT"
            ),
            encoding="utf-8",
        )
        errors = VALIDATOR.validate_package(package)
        self.assertTrue(any("cannot affirm and queue" in error for error in errors))

    def test_contract_three_requires_complete_sanity_metadata(self) -> None:
        content = VALID_SPEC_V3
        for line in (
            "Sanity Recommendation: IMPLEMENT\n",
            "Sanity Baseline: abc123\n",
            "Human Sanity Decision: AFFIRMED\n",
        ):
            content = content.replace(line, "")
        errors = VALIDATOR.validate_spec(self.write("spec.md", content))
        self.assertTrue(
            any("requires Sanity Recommendation" in error for error in errors)
        )

    def test_proceed_to_design_accepts_queue_only_with_existing_human_gates(
        self,
    ) -> None:
        package = self.root / "specs" / "queue" / "feature"
        package.mkdir(parents=True)
        spec = package / "spec.md"
        content = VALID_SPEC_V3.replace(
            "Target repo: /tmp/repo", f"Target repo: {self.repo}"
        ).replace(
            "Sanity Recommendation: IMPLEMENT",
            "Sanity Recommendation: PROCEED_TO_DESIGN",
        )
        spec.write_text(content, encoding="utf-8")
        self.assertEqual([], VALIDATOR.validate_package(package))

        spec.write_text(
            content.replace("Closure: approved", "Closure: pending").replace(
                "Human Sanity Decision: AFFIRMED", "Human Sanity Decision: PENDING"
            ),
            encoding="utf-8",
        )
        errors = VALIDATOR.validate_package(package)
        self.assertTrue(any("requires Closure: approved" in error for error in errors))
        self.assertTrue(
            any("affirmative human sanity decision" in error for error in errors)
        )

    def test_verification_matrix_requires_exactly_eight_cells(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC_V3.replace(
                "| Full suite | `AGENTS.md` | `pytest` | pre-queue | capable-host local | skip known-incompatible sandbox | no | no |",
                "| Full suite | `AGENTS.md` |",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("exactly 8 cells" in error for error in errors))

    def test_contract_three_rejects_missing_verification_authority_file(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC_V3.replace("`AGENTS.md`", "`missing-ci.yml`"),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(
            any("cites missing authority file" in error for error in errors)
        )

    def test_excerpt_validation_expands_references_transitively(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC_V3.replace(
                "- `D-01` — Use the existing owner.",
                "- `D-01` — Use the existing owner under `F-99`.",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(
            any("T01 excerpt cites undefined IDs: F-99" in error for error in errors)
        )

    def test_multiline_task_boundaries_match_boundary_table(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace(
                "- Boundaries: `src/a.py`, `tests/test_a.py`.",
                "- Boundaries: `src/a.py`,\n  `tests/test_a.py`.",
            ),
        )
        self.assertEqual([], VALIDATOR.validate_spec(spec))

    def test_contract_two_rejects_ranged_stable_ids(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace("`R-01`, `D-01`", "`R-01`–`R-03`, `D-01`"),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("explicit stable-ID expansion" in e for e in errors))

    def test_contract_two_rejects_free_form_verification_authority(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace(
                "| Full suite | `AGENTS.md` |", "| Full suite | predecessor contract |"
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("free-form authority" in e for e in errors))

    def test_contract_two_rejects_undefined_verification_authority(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace(
                "| Full suite | `AGENTS.md` |", "| Full suite | `F-99` |"
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("undefined authority F-99" in e for e in errors))

    def test_contract_two_requires_exact_writable_boundary_mapping(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace(
                "`src/a.py`: `ExistingOwner.apply` implementation; `tests/test_a.py`: natural trigger proof",
                "`tests/missing.py`: output check",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("non-writable or unbounded paths" in e for e in errors))
        self.assertTrue(
            any("omits writable file-purpose ownership" in e for e in errors)
        )

    def test_contract_two_requires_task_and_boundary_table_paths_to_match(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace(
                "| T01 | `tests/test_a.py` | Write: natural trigger proof for `AC-01` |\n",
                "",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(
            any("file-boundary table omits T01 task boundaries" in e for e in errors)
        )

    def test_contract_two_requires_every_reconciled_invariant_class(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace(
                "| Commit order | Production-first and test-first | T01 decomposition | RECONCILED |\n",
                "",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("'commit order' row; found 0" in e for e in errors))

    def test_partial_sanity_contract_fails(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace("Sanity Baseline: abc123\n", ""),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("incomplete sanity contract" in error for error in errors))

    def test_sanity_baseline_must_match_approved_baseline(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace("Sanity Baseline: abc123", "Sanity Baseline: def456"),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(
            any("Sanity Baseline must match Baseline" in error for error in errors)
        )

    def test_approved_spec_cannot_have_pending_sanity_decision(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace(
                "Human Sanity Decision: AFFIRMED",
                "Human Sanity Decision: PENDING",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("cannot be PENDING" in error for error in errors))

    def test_sanity_reviewed_spec_requires_verification_matrix(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace(
                "| Lane | Authority | Command | Required stage | Runner | Sandbox policy | CI-only | Push required |\n",
                "",
            ),
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(any("verification matrix header" in error for error in errors))

    def test_duplicate_definition_fails(self) -> None:
        spec = self.write(
            "spec.md",
            VALID_SPEC.replace(
                "- `R-01` — Do the thing.",
                "- `R-01` — Do the thing.\n- `R-01` — Duplicate.",
            ),
        )
        self.assertTrue(
            any(
                "duplicate ID definitions: R-01" in error
                for error in VALIDATOR.validate_spec(spec)
            )
        )

    def test_missing_primary_owner_fails(self) -> None:
        spec = self.write(
            "spec.md", VALID_SPEC.replace("- Owns: `AC-01`.", "- Owns: none.")
        )
        errors = VALIDATOR.validate_spec(spec)
        self.assertTrue(
            any(
                "AC-01 must have exactly one primary task owner" in error
                for error in errors
            )
        )

    def test_dependency_cycle_fails(self) -> None:
        content = VALID_SPEC.replace("- Depends on: none.", "- Depends on: `T02`.")
        content = content.replace(
            "## Verification",
            """### T02 — Complete the thing
- Objective: Complete it.
- Owns: `AC-02`.
- Depends on: `T01`.
- Boundaries: `src/b.py`, `tests/test_b.py`.
- Risk: standard.
- Implementation: Complete the behavior.
- Behavioral proof: Assert the exact result.
## Verification""",
        ).replace(
            "## Tasks",
            "## Tasks\n\n- [ ] `AC-02` — placeholder\n",
        )
        spec = self.write("spec.md", content)
        self.assertTrue(
            any(
                "task dependency cycle" in error
                for error in VALIDATOR.validate_spec(spec)
            )
        )


class AuthorityFileTests(unittest.TestCase):
    """A relative authority path resolves against the Target repo."""

    AUTHORITY = "fictional-authority.md"

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.spec_root = Path(self.temp_dir.name) / "Specification_Library"
        self.repo = Path(self.temp_dir.name) / "repository"
        self.repo.mkdir()
        self.authority = self.repo / self.AUTHORITY
        self.authority.write_text("first\nsecond\nthird\n", encoding="utf-8")
        self.package = self.spec_root / "Aurora" / "Queue" / "group" / "feature"
        self.package.mkdir(parents=True)

    def errors(self, citation: str) -> list[str]:
        spec = self.package / "spec.md"
        spec.write_text(
            VALID_SPEC_V3.replace("Target repo: /tmp/repo", f"Target repo: {self.repo}")
            .replace("| Full suite | `AGENTS.md` |", f"| Full suite | `{citation}` |"),
            encoding="utf-8",
        )
        return spec_validation.validate_spec(spec, self.spec_root)

    def test_authority_file_is_found_under_the_target_repo_only(self) -> None:
        self.assertFalse((Path.cwd() / self.AUTHORITY).exists())
        self.assertEqual([], self.errors(self.AUTHORITY))
        self.authority.unlink()
        self.assertIn(
            "verification lane 'Full suite' cites missing authority file: "
            f"{self.authority}",
            self.errors(self.AUTHORITY),
        )

    def test_cited_line_range_must_lie_inside_the_authority_file(self) -> None:
        for citation in ("1-3", "2", "3-3", "1"):
            with self.subTest(citation=citation):
                self.assertEqual([], self.errors(f"{self.AUTHORITY}:{citation}"))
        for citation, reported in (
            ("1-4", "1-4"),
            ("4", "4-4"),
            ("0-2", "0-2"),
            ("3-2", "3-2"),
        ):
            with self.subTest(citation=citation):
                self.assertIn(
                    "verification lane 'Full suite' authority range is outside file: "
                    f"{self.authority}:{reported}",
                    self.errors(f"{self.AUTHORITY}:{citation}"),
                )


class BranchVerdictTests(unittest.TestCase):
    """The validator keeps its own verdict on every recorded branch value."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.spec_root = Path(self.temp_dir.name) / "Specification_Library"
        self.repo = Path(self.temp_dir.name) / "repository"
        self.repo.mkdir()
        (self.repo / "AGENTS.md").write_text("test authority\n", encoding="utf-8")
        self.package = self.spec_root / "Aurora" / "Queue" / "group" / "feature"
        self.package.mkdir(parents=True)

    def branch_errors(self, value: str) -> list[str]:
        spec = self.package / "spec.md"
        spec.write_text(
            VALID_SPEC_V3.replace("Target repo: /tmp/repo", f"Target repo: {self.repo}")
            .replace("Branch: spec/example", f"Branch: {value}"),
            encoding="utf-8",
        )
        return [
            error
            for error in spec_validation.validate_spec(spec, self.spec_root)
            if error.startswith("invalid Branch: value:")
        ]

    def test_invalid_values_keep_their_verdict(self) -> None:
        for value in (
            "`spec/fictional-board`",
            "not applicable (fictional reason)",
            "Not Applicable \u2014 r",
            "",
        ):
            with self.subTest(value=value):
                self.assertEqual(
                    [f"invalid Branch: value: {value}"], self.branch_errors(value)
                )

    def test_valid_values_keep_their_verdict(self) -> None:
        long_name = "spec/" + "a" * 1995
        self.assertEqual(2000, len(long_name))
        for value in (
            long_name,
            "not applicable \u2014 fictional reason",
            "spec/fictional-board",
        ):
            with self.subTest(value=value[:40]):
                self.assertEqual([], self.branch_errors(value))

    def test_branch_value_check_calls_the_shared_lexical_rule(self) -> None:
        module = Path(__file__).parents[1] / "nyx" / "spec_validation.py"
        match = re.search(
            r"(?ms)^def _branch_value_is_valid\(.*?(?=^def )",
            module.read_text(encoding="utf-8"),
        )
        self.assertIsNotNone(match)
        self.assertIn("branch_name_is_lexical(value)", match.group(0))


DECISION_WITH_FENCE = [
    "- `D-01` — Quote the layout.",
    "  ```text",
    "  ## Layout",
    "  ### T09 — Fenced task",
    "  ---",
    "  - `D-09` — fenced definition",
    "  ```",
    "  Prose after the fence.",
    "- `D-02` — Second decision.",
]


class SpecBodyReferenceTests(unittest.TestCase):
    def test_every_cited_class_is_returned_once_ranges_first(self) -> None:
        text = (
            "`AC-01` OPEN-02 O-03 CL-04 AR-05 R-06 F-07 D-08 `A2` SHA-256 UTF-8 "
            "AC-01 AC-10 to AC-12"
        )
        self.assertEqual(
            [
                "AC-10", "AC-11", "AC-12", "AC-01", "OPEN-02", "O-03", "CL-04",
                "AR-05", "R-06", "F-07", "D-08",
            ],
            spec_body.referenced_ids(text),
        )

    def test_a_preceding_letter_digit_or_hyphen_hides_every_class(self) -> None:
        text = "xAC-01 -OPEN-02 1O-03 aCL-04 xD-05..D-07 AC-9x OPEN-8-b"
        self.assertEqual(["D-07"], spec_body.referenced_ids(text))

    def test_collect_definitions_reads_open_question_blocks(self) -> None:
        lines = [
            "- `OPEN-01` — first",
            "  wrapped",
            "- **O-02** — second",
            "O-03: third",
            "OPEN-04",
            "---",
            "- `OPEN-5a` — suffix",
            "  - `OPEN-06` — indented",
            "- `CL-01` — closure bullet",
            "---",
            "- `D-01` — decision",
        ]
        self.assertEqual(
            {
                "OPEN-01": ["- `OPEN-01` — first", "  wrapped"],
                "O-02": ["- **O-02** — second"],
                "O-03": ["O-03: third"],
                "OPEN-04": ["OPEN-04"],
                "D-01": ["- `D-01` — decision"],
            },
            spec_body.collect_definitions(lines),
        )

    def test_open_question_with_a_hyphenated_suffix_has_no_block(self) -> None:
        lines = [
            "- `OPEN-01-draft` — suffix",
            "O-02-note: suffix",
            "- **O-03-x** — suffix",
            "- `OPEN-04` — digits only",
        ]
        self.assertEqual(
            {"OPEN-04": ["- `OPEN-04` — digits only"]},
            spec_body.collect_definitions(lines),
        )

    def test_transitive_exclusion_is_by_ownership_not_by_class(self) -> None:
        definitions = {
            "AC-01": ["- [ ] `AC-01` — owned"],
            "AC-02": ["- [ ] `AC-02` — foreign, cites `AC-01` and `D-05`"],
            "D-05": ["- `D-05` — decision"],
        }
        self.assertEqual(
            ["AC-02", "D-05"],
            spec_body.transitive_referenced_ids(
                "see AC-01 and AC-02", definitions, {"AC-01"}
            ),
        )

    def test_dotted_ranges_expand_in_each_class(self) -> None:
        for text in ("D-03..D-07", "`D-03`...`D-07`", "D-03 … D-07", "d-03 .. d-07"):
            with self.subTest(text=text):
                self.assertEqual(
                    ["D-03", "D-04", "D-05", "D-06", "D-07"],
                    spec_body.referenced_ids(text),
                )
        for text in ("OPEN-1 through OPEN-3", "OPEN-1 to OPEN-3", "OPEN-1 – OPEN-3",
                     "OPEN-1..OPEN-3"):
            with self.subTest(text=text):
                self.assertEqual(
                    ["OPEN-1", "OPEN-2", "OPEN-3"], spec_body.referenced_ids(text)
                )
        self.assertEqual(["AC-1", "AC-2"], spec_body.referenced_ids("AC-1..AC-2"))
        self.assertEqual(["O-1", "O-2"], spec_body.referenced_ids("O-1...O-2"))

    def test_short_ranges_return_only_their_first_id_and_are_matched(self) -> None:
        for text in ("D-03..5", "`D-03`...5", "D-03…5", "`D-03`..5"):
            with self.subTest(text=text):
                self.assertEqual(["D-03"], spec_body.referenced_ids(text))
                self.assertEqual(1, len(list(spec_body.STABLE_ID_RANGE.finditer(text))))
        for text in ("D-03 - 5", "D-03-5", "D-03 … 5", "D-03..5a", "D-03..5-x"):
            with self.subTest(text=text):
                self.assertEqual([], list(spec_body.STABLE_ID_RANGE.finditer(text)))

    def test_ranges_do_not_cross_classes_or_start_inside_a_token(self) -> None:
        self.assertEqual(["AR-1", "R-3"], spec_body.referenced_ids("AR-1 to R-3"))
        self.assertEqual(["R-3"], spec_body.referenced_ids("xR-1 to R-3"))
        self.assertEqual(["CL-1", "CL-2"], spec_body.referenced_ids("CL-1 to CL-2"))
        self.assertEqual(["CL-1", "CL-2"], spec_body.referenced_ids("CL-1..CL-2"))
        self.assertEqual(
            ["OPEN-1", "O-3"], spec_body.referenced_ids("OPEN-1 through O-3")
        )

    def test_fence_reader_rules(self) -> None:
        cases = {
            "backtick": (["a", "```", "b", "```", "c"], [False, True, True, True, False], None),
            "tilde not closed by backticks": (
                ["~~~", "```", "x"], [True, True, True], 1),
            "shorter run does not close": (
                ["````", "```", "x", "````", "y"], [True, True, True, True, False], None),
            "closer with whitespace": (["```", "x", "  ```  ", "y"], [True, True, True, False], None),
            "backtick in info string opens none": (
                ["``` has ` tick", "x"], [False, False], None),
            "indented fence ends at column 0": (
                ["  ``` prose", "  more", "", "col0", "tail"],
                [True, True, True, False, False], None),
            "indented fence closes on column-0 marker": (
                ["  ```", "  x", "```", "y"], [True, True, True, False], None),
            "column-0 fence stays open": (["```", "col0", "tail"], [True, True, True], 1),
        }
        for name, (lines, flags, opened) in cases.items():
            with self.subTest(name=name):
                self.assertEqual((flags, opened), spec_body.fenced_lines(lines))

    def test_every_reader_keeps_the_text_after_a_fenced_decision(self) -> None:
        lines = ["## Decisions", *DECISION_WITH_FENCE, "## Next"]
        self.assertEqual(DECISION_WITH_FENCE, spec_body.section_body(lines, "## Decisions"))
        definitions = spec_body.collect_definitions(lines)
        self.assertEqual(
            {"D-01": DECISION_WITH_FENCE[:-1], "D-02": [DECISION_WITH_FENCE[-1]]},
            definitions,
        )

    def test_column_zero_fence_with_headings_keeps_the_block(self) -> None:
        lines = ["- `D-01` — x", "```", "## H", "---", "- `D-09` — y", "```", "after",
                 "- `D-02` — z"]
        self.assertEqual(
            {"D-01": lines[:7], "D-02": ["- `D-02` — z"]},
            spec_body.collect_definitions(lines),
        )
        self.assertEqual(lines, spec_body.section_body(["## S", *lines, "## E"], "## S"))

    def test_task_readers_ignore_fenced_headings_and_fields(self) -> None:
        lines = [
            "### T01 — First",
            "- Owns: `AC-01`.",
            "- Depends on: none.",
            "- Boundaries: `a.py`.",
            "```",
            "## Layout",
            "### T02 — Fenced",
            "- Owns: `AC-09`.",
            "- Depends on: T05.",
            "- Boundaries: `z.py`.",
            "```",
            "Prose after.",
            "### T03 — Third",
            "- Owns: `AC-03`.",
        ]
        tasks = spec_body.parse_tasks(lines)
        self.assertEqual(["T01", "T03"], list(tasks))
        self.assertEqual({"AC-01"}, tasks["T01"].owns)
        self.assertEqual(set(), tasks["T01"].dependencies)
        self.assertEqual({"a.py"}, tasks["T01"].boundaries)
        self.assertEqual(lines[:12], spec_body.task_block(lines, "T01"))
        self.assertEqual(lines[12:], spec_body.task_block(lines, "T03"))
        self.assertEqual([], spec_body.task_block(lines, "T02"))

    def test_closure_review_lines_open_and_extend_nothing(self) -> None:
        lines = [
            "- **AC-01** — note",
            "## Closure review",
            "- **AC-01** — appended",
            "- `D-05` — unused",
            "  - `D-01` — indented",
            "- [ ] `AC-77` — checkbox",
            "## Appendix",
            "- `D-06` — after",
        ]
        with_notes = spec_body.collect_definitions(lines)
        self.assertEqual(
            {"AC-01": [lines[0]], "D-06": ["- `D-06` — after"]}, with_notes
        )
        self.assertEqual(
            lines[2:6], spec_body.section_body(lines, "## Closure review")
        )

    def test_table_rows_decode_escaped_pipes_only(self) -> None:
        header = "| A | B |"
        lines = [
            header,
            "| - | - |",
            "| x \\| y | `p \\| q` |",
            "| tail \\|",
            "| a | b \\||",
            "| `p|q` | z |",
            "| plain | row |",
        ]
        self.assertEqual(
            [
                ["x | y", "`p | q`"],
                ["tail |"],
                ["a", "b |"],
                ["`p", "q`", "z"],
                ["plain", "row"],
            ],
            spec_body.table_rows(lines, header),
        )

    def test_table_readers_skip_fenced_headers_and_rows(self) -> None:
        header = "| Task | File | Access and purpose |"
        quoted = ["```", header, "| --- | --- | --- |", "| T09 | `no.py` | Write: x |", "```"]
        real = [header, "| --- | --- | --- |", "| T01 | `a.py` | Write: y |"]
        lines = ["## File boundaries", *quoted, *real]
        self.assertEqual(
            [["T01", "`a.py`", "Write: y"]], spec_body.table_rows(lines, header)
        )
        tasks = {"T01": spec_body.Task("T01", boundaries={"a.py"})}
        writable, _purposes, errors = spec_body.boundary_paths(lines, tasks)
        self.assertEqual(({"T01": {"a.py"}}, []), (writable, errors))
        self.assertEqual(
            [*real[:2], real[2]], spec_body.boundary_rows(lines, "T01")
        )
        self.assertEqual([], spec_body.boundary_rows(lines, "T09"))


class ReferenceCompletenessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.specs = self.root / "specs"
        self.repo = self.root / "repo"
        self.repo.mkdir()
        (self.repo / "AGENTS.md").write_text("test authority\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def validate(self, text: str, stage: str = "Queue") -> list[str]:
        package = self.specs / "Fiction" / stage / "feature"
        package.mkdir(parents=True, exist_ok=True)
        spec = package / "spec.md"
        spec.write_text(
            text.replace("Target repo: /tmp/repo", f"Target repo: {self.repo}"),
            encoding="utf-8",
        )
        return spec_validation.validate_spec(spec, self.specs)

    def two_tasks(self, *, define_decision: bool) -> str:
        text = VALID_SPEC_V3.replace(
            "Extend the existing owner.", "Extend the existing owner; see `AC-02`."
        ).replace(
            "- [ ] `AC-01`",
            "- [ ] `AC-02` — Under `R-01` and `D-02`, the second thing is observable.\n"
            "- [ ] `AC-01`",
        ).replace(
            "## Closure preflight\n",
            "### T02 — Second\n- Owns: `AC-02`.\n- Depends on: none.\n"
            "- Boundaries: `src/b.py`.\n## Closure preflight\n",
        ).replace(
            "| T01 | `tests/test_a.py` | Write: natural trigger proof for `AC-01` |",
            "| T01 | `tests/test_a.py` | Write: natural trigger proof for `AC-01` |\n"
            "| T02 | `src/b.py` | Write: second owner for `AC-02` |",
        )
        if define_decision:
            text = text.replace(
                "- `D-01` — Use the existing owner.",
                "- `D-01` — Use the existing owner.\n- `D-02` — Second decision.",
            )
        return text

    def test_cited_criterion_of_another_task_resolves_through_its_block(self) -> None:
        self.assertEqual(
            [
                "T01 excerpt cites undefined IDs: D-02",
                "T02 excerpt cites undefined IDs: D-02",
            ],
            self.validate(self.two_tasks(define_decision=False)),
        )
        self.assertEqual([], self.validate(self.two_tasks(define_decision=True)))

    def test_undefined_criterion_and_open_question_are_named(self) -> None:
        text = VALID_SPEC_V3.replace(
            "Extend the existing owner.",
            "Extend the existing owner; see `AC-07` and `OPEN-03`.",
        )
        self.assertEqual(
            ["T01 excerpt cites undefined IDs: AC-07, OPEN-03"], self.validate(text)
        )
        defined = text.replace(
            "- `D-01` — Use the existing owner.",
            "- `D-01` — Use the existing owner.\n- `OPEN-03` — Question.\n"
            "- [ ] `AC-07` — Under `R-01` and `D-01`, extra.",
        ).replace("- [ ] `AC-07` —", "- `AC-07` —")
        self.assertEqual([], self.validate(defined))

    def test_ranges_are_reported_in_a_live_package(self) -> None:
        for written in (
            "`D-01`..`D-01`", "D-01...D-01", "D-01…D-01", "`D-01`..1", "D-01…1",
            "OPEN-01 through OPEN-01", "O-01 to O-01", "OPEN-01..OPEN-01",
        ):
            with self.subTest(written=written):
                text = VALID_SPEC_V3.replace(
                    "Extend the existing owner.", f"Extend the existing owner: {written}."
                )
                errors = self.validate(text)
                self.assertIn(
                    "explicit stable-ID expansion is required; ranged references "
                    f"found: {written}",
                    errors,
                )
        for prose in ("D-01 - 3 items", "D-01 … 3 items", "D-01..3a", "D-01..3-b"):
            with self.subTest(prose=prose):
                text = VALID_SPEC_V3.replace(
                    "Extend the existing owner.", f"Extend the existing owner: {prose}."
                )
                self.assertEqual(
                    [], [e for e in self.validate(text) if "ranged" in e]
                )

    def test_closure_finding_has_its_own_error(self) -> None:
        message = (
            "T01 excerpt cites closure finding CL-01; restate the correction in the "
            "text that cites it"
        )
        from_task = VALID_SPEC_V3.replace(
            "Extend the existing owner.", "Extend the existing owner per `CL-01`."
        )
        self.assertEqual([message], self.validate(from_task))
        from_decision = VALID_SPEC_V3.replace(
            "- `D-01` — Use the existing owner.",
            "- `D-01` — Use the existing owner, as `CL-01` found.",
        )
        self.assertEqual([message], self.validate(from_decision))
        both = from_task.replace(
            "- `D-01` — Use the existing owner.",
            "- `D-01` — Use the existing owner, as `CL-01` found. See `D-90`.",
        )
        self.assertEqual(
            ["T01 excerpt cites undefined IDs: D-90", message], self.validate(both)
        )

    def test_closure_finding_outside_every_excerpt_is_not_an_error(self) -> None:
        text = VALID_SPEC_V3 + "- `CL-01` — history note\n- Raised as CL-02.\n"
        self.assertEqual([], self.validate(text))

    def test_fenced_definitions_criteria_and_sections_are_content(self) -> None:
        fenced = "```\n- `D-01` — duplicate\n- [ ] `AC-09` — orphan\n```\n"
        section = "## Documentation and human materials"
        text = VALID_SPEC_V3.replace(section, f"{section}\n{fenced}", 1)
        self.assertEqual([], self.validate(text))
        section = "## Documentation and human materials"
        hidden = VALID_SPEC_V3.replace(section, f"```\n{section}\n```")
        self.assertIn(f"missing required section: {section}", self.validate(hidden))

    def test_closure_preflight_and_matrix_only_in_a_fence_are_missing(self) -> None:
        preflight = "## Closure preflight"
        hidden = VALID_SPEC_V3.replace(preflight, f"```\n{preflight}\n```", 1)
        self.assertIn(f"missing required section: {preflight}", self.validate(hidden))
        matrix = "## Closure matrix"
        self.assertIn(matrix, VALID_SPEC)
        hidden = VALID_SPEC.replace(matrix, f"```\n{matrix}\n```", 1)
        self.assertIn(
            f"Critique contract 2 spec is missing required section: {matrix}",
            self.validate(hidden),
        )

    def test_verification_header_only_in_a_fence_is_missing(self) -> None:
        header = spec_validation.VERIFICATION_MATRIX_HEADER
        hidden = VALID_SPEC_V3.replace(header, f"```\n{header}\n```", 1)
        self.assertIn(
            "sanity-reviewed spec is missing the required verification matrix header",
            self.validate(hidden),
        )
        quoted = VALID_SPEC_V3.replace(
            "## Verification\n",
            f"## Verification\n```\n{header}\n| --- |\n| bad | row |\n```\n",
        )
        self.assertEqual([], self.validate(quoted))
        only_quote = quoted.replace(f"\n{header}\n| --- | --- | --- | --- | --- | "
                                    "--- | --- | --- |\n", "\n", 1)
        self.assertEqual(
            [
                "sanity-reviewed spec is missing the required verification matrix "
                "header"
            ],
            self.validate(only_quote),
        )

    def test_file_boundary_quote_in_a_fence_is_not_read(self) -> None:
        quoted = (
            "## File boundaries\n```\n| Task | File | Access and purpose |\n"
            "| --- | --- | --- |\n| T09 | `zz.py` | Write: x |\n```\n"
        )
        text = VALID_SPEC_V3.replace("## File boundaries\n", quoted, 1)
        self.assertEqual([], self.validate(text))

    def test_fenced_closure_headings_do_not_count(self) -> None:
        fenced = "```\n## Closure review\n## Closure matrix\n```\n"
        text = VALID_SPEC_V3.replace(
            "## Documentation and human materials\n",
            "## Documentation and human materials\n" + fenced,
        )
        self.assertEqual([], self.validate(text))

    def test_range_and_undefined_id_in_a_fenced_task_part_are_reported(self) -> None:
        text = VALID_SPEC_V3.replace(
            "- Behavioral proof: Assert the exact result.",
            "- Behavioral proof: Assert the exact result.\n```\nD-90 and R-01 to R-01\n```",
        )
        errors = self.validate(text)
        self.assertIn("T01 excerpt cites undefined IDs: D-90", errors)
        self.assertTrue(any("R-01 to R-01" in error for error in errors), errors)

    def test_unclosed_fence_is_reported_with_its_line(self) -> None:
        lines = VALID_SPEC_V3.splitlines()
        text = VALID_SPEC_V3 + "```\ntail\n"
        self.assertIn(
            f"unclosed code fence opened at line {len(lines) + 1}", self.validate(text)
        )
        indented = VALID_SPEC_V3.replace(
            "- Focused checks: test A.", "  ``` wrapped prose\n- Focused checks: test A."
        )
        self.assertEqual([], self.validate(indented))

    def test_finished_stage_retries_without_fence_detection(self) -> None:
        stray = VALID_SPEC_V3.replace("\n## Requirements\n", "\n```\n## Requirements\n")
        fenced_only = VALID_SPEC_V3.replace(
            "\n## Closure preflight",
            "\n```\n- `D-01` — dup\n## Objective\n```\n## Closure preflight",
            1,
        )
        broken = stray.replace("## Objective\n", "", 1)
        with spec_body.fence_detection_disabled():
            self.assertNotEqual([], self.validate(fenced_only, "Queue"))
        for stage in ("Done", "Archive", "Reference"):
            with self.subTest(stage=stage):
                self.assertEqual([], self.validate(VALID_SPEC_V3, stage))
                self.assertEqual([], self.validate(stray, stage))
                self.assertEqual([], self.validate(fenced_only, stage))
                self.assertIn(
                    "missing required section: ## Objective",
                    self.validate(broken, stage),
                )
        for stage in ("Queue", "In_Progress"):
            with self.subTest(stage=stage):
                self.assertIn(
                    "missing required section: ## Requirements",
                    self.validate(stray, stage),
                )
        with self.assertRaises(RuntimeError), spec_body.fence_detection_disabled():
            raise RuntimeError
        self.assertEqual(
            ([False, True, True, True], None),
            spec_body.fenced_lines(["a", "```", "b", "```"]),
        )
        with spec_body.fence_detection_disabled():
            self.assertEqual(
                ([False, False, False, False], None),
                spec_body.fenced_lines(["a", "```", "b", "```"]),
            )
        self.assertEqual(
            ([False, True, True, True], None),
            spec_body.fenced_lines(["a", "```", "b", "```"]),
        )

    def test_notes_below_the_ledger_change_no_definition_or_error(self) -> None:
        notes = (
            "\n- **AC-01** — appended note\n- `D-05` — unused\n- `D-01` — repeat\n"
            "- [ ] `AC-77` — checkbox\n  - `D-06` — indented\n"
        )
        before = VALID_SPEC_V3.splitlines()
        after = (VALID_SPEC_V3 + notes).splitlines()
        self.assertEqual(
            spec_body.collect_definitions(before), spec_body.collect_definitions(after)
        )
        self.assertEqual([], self.validate(VALID_SPEC_V3 + notes))
        broken = (VALID_SPEC_V3 + notes).replace('"attempts": [', '"attempts": [,', 1)
        self.assertTrue(
            any("invalid closure ledger JSON" in e for e in self.validate(broken))
        )
        later = VALID_SPEC_V3 + notes + "\n## Appendix\n- `D-05` — defined again\n"
        self.assertEqual(
            ["- `D-05` — defined again"],
            spec_body.collect_definitions(later.splitlines())["D-05"],
        )

    def test_escaped_pipe_command_is_accepted_and_bare_pipe_is_explained(self) -> None:
        command = "| Full suite | `AGENTS.md` | `pytest` |"
        self.assertIn(command, VALID_SPEC_V3)
        escaped = VALID_SPEC_V3.replace(command, "| Full suite | `AGENTS.md` | `a \\| b` |")
        self.assertEqual([], self.validate(escaped))
        bare = VALID_SPEC_V3.replace(command, "| Full suite | `AGENTS.md` | `a | b` |")
        self.assertEqual(
            [
                "verification matrix row must have exactly 8 cells; found 9; write a "
                "literal pipe in a cell as \\|"
            ],
            self.validate(bare),
        )

    def stage_text(self) -> tuple[str, str, int]:
        base = VALID_SPEC_V3.replace(
            "- `D-01` — Use the existing owner.",
            "- `D-01` — Use the existing owner.\n- `D-02` — Second.\n"
            "- `OPEN-01` — Question.\n- `OPEN-02` — Question.",
        )
        items = (
            "Extend the existing owner: `D-01`..`D-02`, R-01..1, "
            "OPEN-01 through OPEN-02, CL-01, D-90."
        )
        text = base.replace("Extend the existing owner.", items)
        opened = len(text.splitlines()) + 1
        return base, text + "```\ntail\n", opened

    def test_finished_stages_ignore_the_new_rules_and_live_stages_apply_them(
        self,
    ) -> None:
        base, text, opened = self.stage_text()
        for stage in ("Done", "Archive", "Reference"):
            with self.subTest(stage=stage):
                self.assertEqual(self.validate(base, stage), self.validate(text, stage))
        outside = self.root / "elsewhere" / "done" / "feature"
        outside.mkdir(parents=True)
        for content in (base, text):
            (outside / "spec.md").write_text(
                content.replace("Target repo: /tmp/repo", f"Target repo: {self.repo}"),
                encoding="utf-8",
            )
            self.assertEqual(
                [], spec_validation.validate_spec(outside / "spec.md", self.specs)
            )
        expected = (
            "explicit stable-ID expansion is required; ranged references found: "
            "`D-01`..`D-02`, R-01..1, OPEN-01 through OPEN-02",
            "T01 excerpt cites closure finding CL-01; restate the correction in the "
            "text that cites it",
            "T01 excerpt cites undefined IDs: D-90",
            f"unclosed code fence opened at line {opened}",
        )
        for stage in (
            "Under_Development", "Queue", "In_Progress", ".pipeline", "Needs_Fixes",
            "Awaiting_Retrospective", "Awaiting_Closeout",
        ):
            with self.subTest(stage=stage):
                errors = self.validate(text, stage)
                for message in expected:
                    self.assertIn(message, errors)
        unstaged = self.root / "elsewhere" / "spec.md"
        unstaged.write_text(
            text.replace("Target repo: /tmp/repo", f"Target repo: {self.repo}"),
            encoding="utf-8",
        )
        with self.subTest(stage="no stage folder"):
            errors = spec_validation.validate_spec(unstaged, self.specs)
            for message in expected:
                self.assertIn(message, errors)
        with self.subTest(stage="unknown stage directory"):
            errors = self.validate(text, "Bogus_Stage")
            for message in expected:
                self.assertIn(message, errors)

    def test_contract_two_applies_the_same_stage_rules(self) -> None:
        text = VALID_SPEC.replace(
            "Extend the existing owner.", "Extend the existing owner per `CL-01`, D-01..1."
        )
        self.assertEqual([], self.validate(text, "Done"))
        errors = self.validate(text, "Queue")
        self.assertIn(
            "T01 excerpt cites closure finding CL-01; restate the correction in the "
            "text that cites it",
            errors,
        )
        self.assertIn(
            "explicit stable-ID expansion is required; ranged references found: D-01..1",
            errors,
        )

    def test_finished_stage_still_rejects_the_older_range_forms(self) -> None:
        for written in ("R-01 through R-01", "R-01 to R-01", "R-01 – R-01", "AC-01 to AC-01"):
            with self.subTest(written=written):
                text = VALID_SPEC_V3.replace(
                    "Extend the existing owner.", f"Extend the existing owner: {written}."
                )
                self.assertEqual(
                    [
                        "explicit stable-ID expansion is required; ranged references "
                        f"found: {written}"
                    ],
                    self.validate(text, "Done"),
                )
