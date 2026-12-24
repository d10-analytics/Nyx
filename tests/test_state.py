import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest

from nyx import runtime, state
from nyx.catalog import scan_catalog


def isolated_home(root: Path) -> Path:
    home = root / "account-home"
    home.mkdir(mode=0o755)
    return home


def isolated_root(root: Path, name: str) -> Path:
    path = root / name
    path.mkdir()
    return path


def configure_home(home: Path):
    return patch.object(Path, "home", return_value=home), patch.object(
        state, "_current_uid", return_value=state._current_uid()
    )


def test_account_home_comes_from_controlled_path_home_even_when_environment_differs():
    with TemporaryDirectory() as temporary:
        home = isolated_home(Path(temporary))
        with patch.object(Path, "home", return_value=home), patch.dict(
            os.environ, {"HOME": str(Path(temporary) / "wrong")}
        ):
            assert state.resolve_account_home() == home


def test_state_paths_use_exact_home_nyx_children_without_observation_creation():
    with TemporaryDirectory() as temporary:
        home = isolated_home(Path(temporary))
        with patch.object(Path, "home", return_value=home):
            paths = state.state_paths()
            assert paths.account_home == home
            assert paths.state_directory == home / ".nyx"
            assert paths.config_file == home / ".nyx" / "config" / "config.json"
            assert paths.runtime_directory == home / ".nyx" / "runtime"
            assert not (home / ".nyx").exists()


def test_setup_uses_controlled_home_and_persists_canonical_empty_symlink_root():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        actual = isolated_root(root, "empty-root")
        supplied = root / "root-link"
        supplied.symlink_to(actual, target_is_directory=True)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch, patch.dict(
            os.environ, {"HOME": str(root / "other-home"), "XDG_CONFIG_HOME": str(root / "other-xdg")}
        ):
            result = state.setup(supplied)
            paths = state.state_paths()
            loaded = state.load_configuration(paths)

        assert result.specification_root == actual.resolve()

        assert loaded == result
        payload = json.loads(paths.config_file.read_text(encoding="utf-8"))
        assert payload == {
            "schema_version": 4,
            "specification_root": str(actual.resolve()),
        }
        assert paths.config_file.is_relative_to(home)
        assert not (root / "other-home").exists()
        assert not (root / "other-xdg").exists()


def test_setup_accepts_empty_root_and_defers_malformed_children_to_catalog():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        spec_root = isolated_root(root, "spec-root")
        malformed = spec_root / "Fictional" / "Queue" / "malformed"
        malformed.mkdir(parents=True)
        malformed.joinpath("spec.md").write_text("not a valid package", encoding="utf-8")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            result = state.setup(spec_root)
            assert result.specification_root == spec_root.resolve()
            catalog = json.loads(scan_catalog(result.specification_root))
            assert catalog["entries"][0]["package_id"] is None
            assert set(catalog["entries"][0]["relationship"]) == {"prerequisites", "program"}
            assert catalog["identity_coverage"] == {"state": "complete", "diagnostics": []}


def test_valid_inactive_configuration_survives_loading_in_a_new_process():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        spec_root = isolated_root(root, "spec-root")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(spec_root)

        probe = (
            "import sys\n"
            "from pathlib import Path\n"
            "from nyx import state\n"
            "state.resolve_account_home = lambda: Path(sys.argv[1])\n"
            "print(state.load_configuration().specification_root)\n"
        )
        completed = subprocess.run(
            [sys.executable, "-c", probe, str(home)],
            cwd=Path(__file__).parents[1],
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        assert completed.stdout.strip() == str(spec_root.resolve())


def test_invalid_replacement_preserves_exact_previous_configuration_bytes():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        missing = root / "missing"
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            config_file = state.state_paths().config_file
            before = config_file.read_bytes()
            with pytest.raises(state.SpecificationRootError):
                state.setup(missing)
            assert config_file.read_bytes() == before
            assert state.load_configuration().specification_root == first.resolve()


def test_expired_admission_preserves_existing_configuration_and_claims():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            claims = [paths.runtime_directory / "operation.lock", paths.runtime_directory / "lease.lock"]
            for claim in claims:
                claim.write_bytes(b"claim-bytes")
            before = {
                path: (path.lstat().st_ino, path.lstat().st_size, path.read_bytes())
                for path in claims
            }
            config_before = paths.config_file.read_bytes()
            original_lstat = state._lstat
            lookup_count = 0

            def delayed_admission_lookup(path):
                nonlocal lookup_count
                lookup_count += 1
                if lookup_count == 1:
                    time.sleep(0.03)
                return original_lstat(path)

            with patch.object(runtime, "STARTUP_TIMEOUT", 0.01), patch.object(
                state, "_lstat", side_effect=delayed_admission_lookup
            ), pytest.raises(runtime.StartupError):
                state.setup(second)

            assert paths.config_file.read_bytes() == config_before
            after = {
                path: (path.lstat().st_ino, path.lstat().st_size, path.read_bytes())
                for path in claims
            }

        assert after == before


def test_schema_one_loads_defaults_without_writing_and_explicit_setup_migrates():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            paths.config_file.write_text(
                json.dumps({"schema_version": 1, "specification_root": str(first.resolve())}) + "\n",
                encoding="utf-8",
            )
            before = paths.config_file.read_bytes()
            assert state.load_configuration(paths) == state.Configuration(first.resolve())
            assert paths.config_file.read_bytes() == before
            migrated = state.setup(second)

        assert migrated == state.Configuration(second.resolve())
        assert json.loads(paths.config_file.read_text(encoding="utf-8")) == {
            "schema_version": 4,
            "specification_root": str(second.resolve()),
        }


def test_root_keyed_stage_orders_migrate_and_preserve_each_literal_workspace():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        marker = first / "source.txt"
        marker.write_bytes(b"source remains unchanged")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            legacy = {
                "schema_version": 1,
                "specification_root": str(first.resolve()),
            }
            paths.config_file.write_text(json.dumps(legacy) + "\n", encoding="utf-8")
            assert state.load_configuration(paths).stage_orders == {}
            first_saved = state.save_configuration_owned(
                first,
                stage_order=["Testing", "testing", "Booking"],
                paths=paths,
            )
            second_saved = state.save_configuration_owned(
                second,
                stage_order=["Event", "Idea"],
                paths=paths,
            )
            reloaded = state.load_configuration(paths)
            payload = json.loads(paths.config_file.read_text(encoding="utf-8"))

        assert first_saved.stage_order == ("Testing", "testing", "Booking")
        assert second_saved.stage_order == ("Event", "Idea")
        assert reloaded.stage_orders == {
            str(first.resolve()): ("Testing", "testing", "Booking"),
            str(second.resolve()): ("Event", "Idea"),
        }
        assert payload["stage_orders"] == {
            str(first.resolve()): ["Testing", "testing", "Booking"],
            str(second.resolve()): ["Event", "Idea"],
        }

        assert marker.read_bytes() == b"source remains unchanged"


@pytest.mark.parametrize(
    "invalid_order",
    [["Queue", "Queue"], ["Queue", "bad/name"], ["Queue", "bad\\name"], ["Queue", ""]],
)
def test_invalid_stage_order_fails_before_replacement_and_preserves_policy(invalid_order):
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        workspace = isolated_root(root, "workspace")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(workspace)
            paths = state.state_paths()
            before = paths.config_file.read_bytes()
            with pytest.raises(state.StageOrderError):
                state.save_configuration_owned(workspace, stage_order=invalid_order, paths=paths)
            assert paths.config_file.read_bytes() == before
            loaded = state.revalidate_configuration(paths)

        assert loaded.stage_orders == {}


def test_stage_order_revision_changes_only_for_validated_configuration_bytes():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        workspace = isolated_root(root, "workspace")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            initial = state.setup(workspace)
            paths = state.state_paths()
            first_revision = state.configuration_revision(initial)
            saved = state.save_configuration_owned(
                workspace,
                stage_order=["Testing", "testing"],
                paths=paths,
            )
            assert saved.revision != first_revision
            assert state.configuration_revision(paths) == saved.revision
            assert state.revalidate_configuration(paths) == saved

            before = paths.config_file.read_bytes()
            with pytest.raises(state.StageOrderError):
                state.save_configuration_owned(
                    workspace,
                    stage_order=["Testing", "Testing"],
                    paths=paths,
                )
            for map_keyword in ("stage_orders", "completed_stages"):
                with pytest.raises(TypeError):
                    state.save_configuration_owned(
                        workspace,
                        paths=paths,
                        **{map_keyword: {str(workspace.resolve()): ["Testing"]}},
                    )
                with pytest.raises(TypeError):
                    state.validate_configuration_candidate(
                        workspace,
                        paths=paths,
                        **{map_keyword: {str(workspace.resolve()): ["Testing"]}},
                    )
            assert paths.config_file.read_bytes() == before


def test_validated_stage_orders_cannot_be_mutated_after_configuration_creation():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        workspace = isolated_root(root, "workspace").resolve()
        configuration = state.Configuration(
            workspace,
            stage_orders={str(workspace): ("A", "B")},
        )
        before_revision = configuration.revision
        before_payload = configuration.as_dict()

        with pytest.raises(TypeError):
            configuration.stage_orders[str(workspace)] = ("A", "A")

        assert configuration.revision == before_revision
        assert configuration.as_dict() == before_payload


def test_empty_current_stage_order_resets_only_that_workspace():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            state.save_configuration_owned(first, stage_order=["A"], paths=paths)
            state.save_configuration_owned(second, stage_order=["B"], paths=paths)
            reset = state.save_configuration_owned(first, stage_order=[], paths=paths)
            loaded = state.load_configuration(paths)

        assert reset.stage_orders == {str(second.resolve()): ("B",)}
        assert loaded.stage_orders == {str(second.resolve()): ("B",)}


def test_root_keyed_completed_stages_are_optional_canonical_and_root_local():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            legacy = {"schema_version": 1, "specification_root": str(first.resolve())}
            paths.config_file.write_text(json.dumps(legacy) + "\n", encoding="utf-8")
            before = paths.config_file.read_bytes()
            assert state.load_configuration(paths).completed_stages == {}
            assert paths.config_file.read_bytes() == before

            first_saved = state.save_configuration_owned(
                first,
                paths=paths,
                stage_order=["Queue", "Done"],
                completed_stage_names=["Done", "Queue"],
            )
            second_saved = state.save_configuration_owned(
                second,
                paths=paths,
                stage_order=["Archive"],
                completed_stage_names=["Review"],
            )
            loaded = state.load_configuration(paths)
            payload = json.loads(paths.config_file.read_text(encoding="utf-8"))

        assert first_saved.completed_stage_names == ("Done", "Queue")
        assert second_saved.completed_stage_names == ("Review",)
        assert loaded.completed_stages == {
            str(first.resolve()): ("Done", "Queue"),
            str(second.resolve()): ("Review",),
        }
        assert payload["completed_stages"] == {
            str(first.resolve()): ["Done", "Queue"],
            str(second.resolve()): ["Review"],
        }


def test_completed_stage_roots_out_of_sorted_order_are_rejected_on_load():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            state.save_configuration_owned(
                first,
                paths=paths,
                stage_order=["Queue", "Done"],
                completed_stage_names=["Done", "Queue"],
            )
            state.save_configuration_owned(
                second,
                paths=paths,
                stage_order=["Archive"],
                completed_stage_names=["Review"],
            )
            saved = json.loads(paths.config_file.read_text(encoding="utf-8"))
            completed = saved["completed_stages"]
            reversed_payload = {
                **saved,
                "completed_stages": dict(reversed(list(completed.items()))),
            }
            paths.config_file.write_text(
                json.dumps(reversed_payload) + "\n", encoding="utf-8"
            )
            with pytest.raises(state.ConfigurationError) as rejected:
                state.load_configuration(paths)
            sorted_payload = {**saved, "completed_stages": dict(sorted(completed.items()))}
            paths.config_file.write_text(json.dumps(sorted_payload) + "\n", encoding="utf-8")
            loaded = state.load_configuration(paths)

        first_key, second_key = str(first.resolve()), str(second.resolve())
        assert list(reversed_payload["completed_stages"]) == [second_key, first_key]
        assert list(sorted_payload["completed_stages"]) == [first_key, second_key]
        assert reversed_payload == sorted_payload
        assert type(rejected.value) is state.ConfigurationError
        assert str(rejected.value) == "Nyx configuration completed stages are not canonical"
        assert loaded.completed_stages == {
            first_key: ("Done", "Queue"),
            second_key: ("Review",),
        }


@pytest.mark.parametrize("invalid", [["Done", "Done"], ["bad/name"], ["bad\\name"], [""]])
def test_invalid_completed_stage_policy_fails_before_replacement(invalid):
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        workspace = isolated_root(root, "workspace")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(workspace)
            paths = state.state_paths()
            before = paths.config_file.read_bytes()
            with pytest.raises(state.CompletedStageError):
                state.save_configuration_owned(
                    workspace,
                    paths=paths,
                    completed_stage_names=invalid,
                )
            assert paths.config_file.read_bytes() == before


def test_clearing_completed_stages_removes_only_the_active_root():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            state.save_configuration_owned(
                first, paths=paths, completed_stage_names=["Done"]
            )
            state.save_configuration_owned(
                second, paths=paths, completed_stage_names=["Archive"]
            )
            cleared = state.save_configuration_owned(
                first, paths=paths, completed_stage_names=[]
            )

        assert cleared.completed_stages == {str(second.resolve()): ("Archive",)}
        assert state.load_configuration(paths).completed_stage_names == ()


def test_runtime_setup_preserves_saved_stage_orders_when_reapplying_existing_configuration():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        workspace = isolated_root(root, "workspace")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(workspace)
            paths = state.state_paths()
            state.save_configuration_owned(workspace, stage_order=["A", "B"], paths=paths)

            state.setup(workspace)
            reloaded = state.load_configuration(paths)

        assert reloaded.stage_orders == {str(workspace.resolve()): ("A", "B")}


def test_post_replace_verification_failure_keeps_new_record_without_claiming_rollback():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            verify_record = state._verify_record

            def fail_after_replacement(path):
                verify_record(path)
                if json.loads(path.read_text(encoding="utf-8"))["specification_root"] == str(second.resolve()):
                    raise OSError("post-replace verification failed")

            with patch.object(state, "_verify_record", side_effect=fail_after_replacement), pytest.raises(
                state.ConfigurationCommitVerificationError, match="replaced but could not be verified"
            ):
                state.setup(second)

        assert json.loads(paths.config_file.read_text(encoding="utf-8")) == {
            "schema_version": 4,
            "specification_root": str(second.resolve()),
        }


def test_owned_save_classifies_pre_replacement_failure_without_creating_first_record():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        workspace = isolated_root(root, "workspace")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            with patch.object(state.os, "replace", side_effect=OSError("injected")), pytest.raises(
                state.ConfigurationError
            ):
                state.save_configuration_owned(workspace, paths=paths)
            assert not paths.config_file.exists()


def test_candidate_validation_is_canonical_and_does_not_write_configuration():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        supplied = root / "second-link"
        supplied.symlink_to(second, target_is_directory=True)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            before = paths.config_file.read_bytes()
            candidate = state.validate_configuration_candidate(supplied, paths=paths)
            assert candidate == state.Configuration(second.resolve())
            assert paths.config_file.read_bytes() == before


def test_owned_save_classifies_post_replacement_verification_and_revalidation():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            original_verify = state._verify_record
            failed = False

            def verify_once(path):
                nonlocal failed
                details = original_verify(path)
                if path == paths.config_file and json.loads(path.read_text())["specification_root"] == str(
                    second.resolve()
                ) and not failed:
                    failed = True
                    raise OSError("injected post-replacement verification failure")
                return details

            with patch.object(state, "_verify_record", side_effect=verify_once), pytest.raises(
                state.ConfigurationCommitVerificationError
            ):
                state.save_configuration_owned(second, paths=paths)
            assert state.load_configuration(paths).specification_root == second.resolve()
            assert state.revalidate_configuration(paths) == state.Configuration(second.resolve())


def test_atomic_replacement_failure_preserves_previous_configuration_bytes():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            before = paths.config_file.read_bytes()
            with patch.object(state.os, "replace", side_effect=OSError("injected")), pytest.raises(
                state.ConfigurationError
            ):
                state.setup(second)
            assert paths.config_file.read_bytes() == before
            assert state.load_configuration().specification_root == first.resolve()
            assert list(paths.config_directory.glob(f".{state.CONFIG_FILENAME}.*")) == []


def test_preexisting_nyx_directory_symlink_is_rejected_without_writing_through_it():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        spec_root = isolated_root(root, "spec-root")
        external = root / "external"
        external.mkdir(mode=0o700)
        (home / ".nyx").symlink_to(external, target_is_directory=True)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch, pytest.raises(state.AccountHomeError):
            state.setup(spec_root)
        assert list(external.iterdir()) == []


@pytest.mark.skipif(sys.platform != "win32", reason="requires a native Windows junction")
def test_preexisting_nyx_directory_junction_is_rejected_without_writing_through_it():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        external = root / "external"
        external.mkdir()
        junction = home / ".nyx"
        completed = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(junction), str(external)],
            check=False,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr
        assert junction.is_junction()

        with patch.object(Path, "home", return_value=home), pytest.raises(
            state.AccountHomeError, match="ordinary directory"
        ):
            state.state_paths(create=True)

        assert junction.is_junction()
        assert list(external.iterdir()) == []


@pytest.mark.parametrize("wrong_type", ["file", "symlink"])
def test_managed_root_wrong_type_is_rejected_without_following_or_repairing(wrong_type):
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        external = root / "external"
        external.mkdir()
        managed = home / ".nyx"
        if wrong_type == "file":
            managed.write_bytes(b"sentinel")
        else:
            managed.symlink_to(external, target_is_directory=True)
        with patch.object(Path, "home", return_value=home), pytest.raises(state.AccountHomeError):
            state.state_paths(create=True)
        assert managed.is_symlink() if wrong_type == "symlink" else managed.read_bytes() == b"sentinel"
        assert list(external.iterdir()) == []


def test_changed_managed_target_is_rejected_after_creation_without_writing_through_replacement():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        external = root / "external"
        external.mkdir()
        original_mkdir = Path.mkdir

        def replace_root(path, *args, **kwargs):
            original_mkdir(path, *args, **kwargs)
            if path == home / ".nyx":
                path.rmdir()
                path.symlink_to(external, target_is_directory=True)

        with patch.object(Path, "home", return_value=home), patch.object(
            Path, "mkdir", replace_root
        ), pytest.raises(state.AccountHomeError, match="ordinary directory"):
            state.state_paths(create=True)
        assert list(external.iterdir()) == []


@pytest.mark.parametrize("child_name", ["config", "runtime"])
@pytest.mark.parametrize("wrong_type", ["file", "symlink"])
def test_managed_child_wrong_type_is_rejected_without_following(wrong_type, child_name):
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        managed_root = home / ".nyx"
        managed_root.mkdir()
        external = root / "external"
        external.mkdir()
        child = managed_root / child_name
        if wrong_type == "file":
            child.write_bytes(b"sentinel")
        else:
            child.symlink_to(external, target_is_directory=True)
        with patch.object(Path, "home", return_value=home), pytest.raises(state.AccountHomeError):
            state.state_paths(create=True)
        assert child.is_symlink() if wrong_type == "symlink" else child.read_bytes() == b"sentinel"
        assert list(external.iterdir()) == []


def test_state_children_are_ordinary_directories_and_no_deployment_record_is_written():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        spec_root = isolated_root(root, "spec-root")
        original_home_mode = stat.S_IMODE(home.stat().st_mode)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(spec_root)
            paths = state.state_paths()

        assert stat.S_IMODE(home.stat().st_mode) == original_home_mode
        for directory in (paths.state_directory, paths.config_directory, paths.runtime_directory):
            assert directory.is_dir()
            assert not directory.is_symlink()
        assert paths.config_file.is_file()
        assert not paths.deployment_file.exists()


def test_existing_general_parents_are_not_repermissioned():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        nyx_root = home / ".nyx"
        config_parent = nyx_root / "config"
        runtime_parent = nyx_root / "runtime"
        nyx_root.mkdir(mode=0o755)
        config_parent.mkdir(mode=0o755)
        runtime_parent.mkdir(mode=0o755)
        config_mode = stat.S_IMODE(config_parent.stat().st_mode)
        runtime_mode = stat.S_IMODE(runtime_parent.stat().st_mode)
        spec_root = isolated_root(root, "spec-root")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(spec_root)
        assert stat.S_IMODE(config_parent.stat().st_mode) == config_mode
        assert stat.S_IMODE(runtime_parent.stat().st_mode) == runtime_mode


def test_root_inside_package_or_interpreter_footprint_is_rejected_before_state_creation():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        footprint = root / "footprint"
        footprint.mkdir()
        forbidden = footprint / "spec-root"
        forbidden.mkdir()
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch, patch.object(
            state, "_installation_footprints", return_value=(footprint.resolve(),)
        ), pytest.raises(state.SpecificationRootError):
            state.setup(forbidden)
        assert not (home / ".config").exists()


def test_state_admission_is_portable_across_platform_labels():
    with TemporaryDirectory() as temporary:
        home = isolated_home(Path(temporary))
        spec_root = isolated_root(Path(temporary), "spec-root")
        with patch.object(state.sys, "platform", "darwin"), patch.object(
            Path, "home", return_value=home
        ):
            paths = state.state_paths(create=True)
            state.persist_configuration(paths, spec_root.resolve())
        assert paths.config_file.exists()


def _managed_snapshot(home: Path) -> dict[str, tuple[str, bytes | None, int]]:
    snapshot: dict[str, tuple[str, bytes | None, int]] = {}
    if not home.exists():
        return snapshot
    for path in sorted(home.rglob("*")):
        relative = str(path.relative_to(home))
        details = path.lstat()
        if stat.S_ISREG(details.st_mode):
            content: bytes | None = path.read_bytes()
            kind = "file"
        elif stat.S_ISDIR(details.st_mode):
            content = None
            kind = "directory"
        else:
            content = None
            kind = "other"
        snapshot[relative] = (kind, content, stat.S_IMODE(details.st_mode))
    return snapshot


def test_configuration_observation_reports_confirmed_absence_without_defaults_or_writes():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        before = _managed_snapshot(home)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            observed = state.observe_configuration()
        assert observed.status == "not_configured"
        assert observed.specification_root is None

        assert observed.diagnostic is None
        assert _managed_snapshot(home) == before


@pytest.mark.parametrize("schema_version", [1, 2, 3])
@pytest.mark.parametrize("legacy_policy", [[], ["Queue"], ["bad/name"], [None, 3, {}, "Done", "Done"]])
def test_configuration_observation_returns_valid_schema_data_only_when_configured(schema_version, legacy_policy):
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        spec_root = isolated_root(root, "spec-root")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.state_paths(create=True)
            paths = state.state_paths()
            payload = {
                "schema_version": schema_version,
                "specification_root": str(spec_root.resolve()),
            }
            if schema_version == 2:
                payload["hidden_stages"] = legacy_policy
            paths.config_file.write_text(json.dumps(payload) + "\n", encoding="utf-8")
            os.chmod(paths.config_file, 0o600)
            before = _managed_snapshot(home)
            observed = state.observe_configuration()
            assert state.load_configuration(paths) == state.Configuration(spec_root.resolve())

        assert observed.status == "configured"
        assert observed.specification_root == spec_root.resolve()

        assert observed.configuration == state.Configuration(
            spec_root.resolve()
        )
        assert _managed_snapshot(home) == before


@pytest.mark.parametrize(
    "payload",
    [
        {"schema_version": 2, "hidden_stages": ["Queue"], "specification_root": "/tmp/root", "extra": 1},
        {"schema_version": 99, "hidden_stages": [], "specification_root": "/tmp/root"},
        {"schema_version": 2, "specification_root": "/tmp/root"},
        {"schema_version": 2, "hidden_stages": None, "specification_root": "/tmp/root"},
        {"schema_version": 2, "hidden_stages": "Done", "specification_root": "/tmp/root"},
        {"schema_version": 2, "hidden_stages": {}, "specification_root": "/tmp/root"},
        {"schema_version": 3, "hidden_stages": [], "specification_root": "/tmp/root"},
        {"schema_version": 3, "hidden_stages": ["Done"], "specification_root": "/tmp/root"},
        {"schema_version": 5, "specification_root": "/tmp/root"},
        *[{"schema_version": version, "specification_root": "/tmp/root"}
          for version in (0, -1, None, True, 2.0, "3")],
    ],
)
def test_configuration_observation_collapses_invalid_and_unsupported_records(payload):
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            paths.config_file.write_text(json.dumps(payload) + "\n", encoding="utf-8")
            os.chmod(paths.config_file, 0o600)
            before = paths.config_file.read_bytes()
            with pytest.raises(state.ConfigurationError):
                state.load_configuration(paths)
            observed = state.observe_configuration()
            assert paths.config_file.read_bytes() == before
        assert observed.status == "unavailable"
        assert observed.diagnostic == state.CONFIGURATION_UNAVAILABLE
        assert observed.specification_root is None


def test_configuration_observation_collapses_path_resolution_value_error():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            paths.config_file.write_text(
                json.dumps(
                    {
                        "schema_version": 2,
                        "hidden_stages": [],
                        "specification_root": "/\x00",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            before = paths.config_file.read_bytes()
            before_mode = stat.S_IMODE(paths.config_file.stat().st_mode)
            observed = state.observe_configuration()

        assert stat.S_IMODE(paths.config_file.stat().st_mode) == before_mode
        assert observed == state.ConfigurationObservation(
            "unavailable", diagnostic=state.CONFIGURATION_UNAVAILABLE
        )
        assert paths.config_file.read_bytes() == before


def test_configuration_observation_reports_concurrent_valid_replacement_as_unavailable():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()
            original_load = state.load_configuration
            replacement = paths.config_directory / "replacement.json"
            replacement.write_bytes(state._configuration_bytes(second.resolve()))

            def replace_during_read(selected):
                os.replace(replacement, paths.config_file)
                return original_load(selected)

            with patch.object(state, "load_configuration", side_effect=replace_during_read):
                observed = state.observe_configuration()

        assert observed == state.ConfigurationObservation(
            "unavailable", diagnostic=state.CONFIGURATION_UNAVAILABLE
        )
        assert state.load_configuration(paths) == state.Configuration(
            second.resolve()
        )


def test_configuration_observation_isolated_from_unsafe_runtime_ancestry():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        spec_root = isolated_root(root, "spec-root")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(spec_root)
            paths = state.state_paths()
            os.chmod(paths.runtime_directory, 0o755)
            with patch.object(state, "state_paths", side_effect=AssertionError("aggregate paths used")):
                observed = state.observe_configuration()
        assert observed.status == "configured"
        assert observed.specification_root == spec_root.resolve()


def test_runtime_observation_isolated_from_unsafe_configuration_and_has_no_create_path():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            paths.config_file.write_text("not json\n", encoding="utf-8")
            os.chmod(paths.config_file, 0o600)
            os.chmod(paths.config_directory, 0o755)
            before = _managed_snapshot(home)
            with patch.object(state, "state_paths", side_effect=AssertionError("aggregate paths used")), patch.object(
                state, "load_configuration", side_effect=AssertionError("configuration read")
            ):
                observed = state.observe_runtime()
        assert observed.status == "not_running"
        assert observed.paths is not None
        assert _managed_snapshot(home) == before
        assert not paths.runtime_directory.joinpath("operation.lock").exists()


def test_runtime_observation_reports_incomplete_or_unsafe_layout_without_mutation():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            paths.runtime_directory.rmdir()
            before = _managed_snapshot(home)
            assert state.observe_runtime().status == "not_running"
            assert _managed_snapshot(home) == before
            paths.runtime_directory.mkdir(mode=0o700)
            paths.runtime_directory.joinpath("instance.json").write_text("{}\n", encoding="utf-8")
            os.chmod(paths.runtime_directory.joinpath("instance.json"), 0o644)
            before = _managed_snapshot(home)
            assert state.observe_runtime().status == "unknown"
            assert _managed_snapshot(home) == before


def test_runtime_observation_preserves_empty_claims_and_metadata():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            claims = [paths.runtime_directory / "operation.lock", paths.runtime_directory / "lease.lock"]
            for claim in claims:
                claim.write_bytes(b"")
            before = {
                claim: (
                    claim.lstat().st_dev,
                    claim.lstat().st_ino,
                    claim.lstat().st_mode,
                    claim.lstat().st_size,
                    claim.lstat().st_mtime_ns,
                    claim.lstat().st_ctime_ns,
                    claim.read_bytes(),
                )
                for claim in claims
            }

            observed = state.observe_runtime()

        after = {
            claim: (
                claim.lstat().st_dev,
                claim.lstat().st_ino,
                claim.lstat().st_mode,
                claim.lstat().st_size,
                claim.lstat().st_mtime_ns,
                claim.lstat().st_ctime_ns,
                claim.read_bytes(),
            )
            for claim in claims
        }
        assert observed.status == "unknown"
        assert after == before


def test_runtime_observation_rejects_runtime_symlink_without_following_it():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        external = root / "external"
        external.mkdir()
        outside_claim = external / "operation.lock"
        outside_claim.write_bytes(b"outside")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            paths.runtime_directory.rmdir()
            paths.runtime_directory.symlink_to(external, target_is_directory=True)
            observed = state.observe_runtime()

        assert observed.status == "unknown"
        assert outside_claim.read_bytes() == b"outside"


@pytest.mark.skipif(sys.platform != "win32", reason="requires a native Windows junction")
def test_runtime_observation_rejects_runtime_junction_without_following_it():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        external = root / "external"
        external.mkdir()
        outside_claim = external / "operation.lock"
        outside_claim.write_bytes(b"outside")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            paths.runtime_directory.rmdir()
            completed = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(paths.runtime_directory), str(external)],
                check=False,
                capture_output=True,
                text=True,
            )
            assert completed.returncode == 0, completed.stderr
            observed = state.observe_runtime()

        assert observed.status == "unknown"
        assert outside_claim.read_bytes() == b"outside"


def test_fresh_runtime_observation_does_not_create_runtime_directory_or_lock():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            before = _managed_snapshot(home)
            observed = state.observe_runtime()
        assert observed.status == "not_running"
        assert _managed_snapshot(home) == before
        assert not (home / ".nyx").exists()


def test_runtime_observation_bounds_unavailable_controlled_home_as_unknown():
    with patch.object(Path, "home", side_effect=OSError("home unavailable")):
        observed = state.observe_runtime()

    assert observed == state.RuntimeObservation("unknown")


def _packaged_application(tmp_path, monkeypatch, *, with_helper=True):
    """Simulate a standalone application whose executable is relocated."""

    import sys

    application = tmp_path / "Nyx"
    application.mkdir()
    executable = application / ("Nyx.exe" if os.name == "nt" else "Nyx")
    executable.write_text("", encoding="utf-8")
    if with_helper:
        helper = application / "NyxWorker"
        helper.mkdir()
        (helper / ("NyxWorker.exe" if os.name == "nt" else "NyxWorker")).write_text(
            "", encoding="utf-8"
        )
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))
    return application, executable


def test_packaged_application_footprints_reject_application_and_helper_subtrees(
    tmp_path, monkeypatch
):
    application, executable = _packaged_application(tmp_path, monkeypatch)
    workspaces = [application / "workspace", application / "NyxWorker" / "workspace"]
    for workspace in workspaces:
        workspace.mkdir()
    external = tmp_path / "external"
    external.mkdir()

    footprints = state._packaged_footprints()
    assert executable.parent in footprints
    assert executable.parent / "NyxWorker" in footprints

    for workspace in workspaces:
        with pytest.raises(state.SpecificationRootError):
            state.resolve_specification_root(workspace)
    assert state.resolve_specification_root(external) == external.resolve()


def test_packaged_macos_bundle_footprints_reject_bundle_subtrees(tmp_path, monkeypatch):
    import sys

    executable = tmp_path / "Nyx.app" / "Contents" / "MacOS" / "Nyx"
    executable.parent.mkdir(parents=True)
    executable.write_text("", encoding="utf-8")
    resources = tmp_path / "Nyx.app" / "Contents" / "Resources"
    frameworks = tmp_path / "Nyx.app" / "Contents" / "Frameworks"
    resources.mkdir()
    frameworks.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    footprints = state._packaged_footprints()
    assert (tmp_path / "Nyx.app") in footprints
    assert resources in footprints
    assert frameworks in footprints
    with pytest.raises(state.SpecificationRootError):
        state.resolve_specification_root(resources)
    external = tmp_path / "external"
    external.mkdir()
    assert state.resolve_specification_root(external) == external.resolve()


def test_source_installation_footprints_do_not_add_application_roots(tmp_path, monkeypatch):
    import sys

    monkeypatch.delattr(sys, "frozen", raising=False)
    external = tmp_path / "external"
    external.mkdir()
    assert state._packaged_footprints() == ()
    expected = [Path(state.__file__).resolve().parent]
    prefix = Path(sys.prefix)
    if prefix.exists():
        expected.append(prefix.resolve())
    assert state._installation_footprints() == tuple(dict.fromkeys(expected))
    assert state.resolve_specification_root(external) == external.resolve()


def test_footprint_rejection_preserves_prior_configuration_bytes(tmp_path, monkeypatch):
    application, _ = _packaged_application(tmp_path, monkeypatch)
    home = isolated_home(tmp_path)
    external = isolated_root(tmp_path, "external")
    inside = application / "workspace"
    inside.mkdir()
    home_patch, uid_patch = configure_home(home)
    with home_patch, uid_patch:
        paths = state.state_paths(create=True)
        state.save_configuration_owned(external, paths=paths)
        before = paths.config_file.read_bytes()
        with pytest.raises(state.SpecificationRootError):
            state.save_configuration_owned(inside, paths=paths)
        assert paths.config_file.read_bytes() == before


def test_persisted_configuration_inside_a_packaged_footprint_stays_unavailable(
    tmp_path, monkeypatch
):
    application, _ = _packaged_application(tmp_path, monkeypatch)
    inside = application / "workspace"
    inside.mkdir()
    external = tmp_path / "external"
    external.mkdir()
    home = isolated_home(tmp_path)
    home_patch, uid_patch = configure_home(home)
    with home_patch, uid_patch:
        paths = state.state_paths(create=True)
        state.persist_configuration(paths, external.resolve())
        assert state.load_configuration(paths).specification_root == external.resolve()
        state.persist_configuration(paths, inside.resolve())
        with pytest.raises(state.ConfigurationError):
            state.load_configuration(paths)
        with pytest.raises(state.ConfigurationError):
            state.revalidate_configuration(paths)
        observed = state.observe_configuration()
    assert observed.status == "unavailable"
    assert observed.specification_root is None


def test_packaged_worker_helper_rejects_a_workspace_elsewhere_in_the_application(
    tmp_path, monkeypatch
):
    import sys

    application = tmp_path / "Nyx"
    application.mkdir()
    helper_directory = application / "NyxWorker"
    helper_directory.mkdir()
    helper = helper_directory / ("NyxWorker.exe" if os.name == "nt" else "NyxWorker")
    helper.write_text("", encoding="utf-8")
    inside_application = application / "workspace"
    inside_application.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(helper))

    with pytest.raises(state.SpecificationRootError):
        state.resolve_specification_root(inside_application)


@pytest.mark.parametrize("missing", ["state-directory", "config-directory", "config-file"])
def test_missing_configuration_sites_raise_configuration_missing_error(tmp_path, missing):
    home = isolated_home(tmp_path)
    with patch.object(state, "resolve_account_home", return_value=home):
        paths = state.state_paths()
        if missing != "state-directory":
            paths.state_directory.mkdir(mode=0o700)
        if missing == "config-file":
            paths.config_directory.mkdir(mode=0o700)
        with pytest.raises(state.ConfigurationMissingError) as error:
            state.load_configuration(paths)
    assert isinstance(error.value, state.ConfigurationError)
    assert str(error.value) == "Nyx configuration is missing"


def test_malformed_configuration_keeps_exact_configuration_error_type(tmp_path):
    home = isolated_home(tmp_path)
    with patch.object(state, "resolve_account_home", return_value=home):
        paths = state.state_paths(create=True)
        paths.config_file.write_bytes(b"{")
        with pytest.raises(state.ConfigurationError) as error:
            state.load_configuration(paths)
    assert type(error.value) is state.ConfigurationError
    assert str(error.value) == "Nyx configuration cannot be read"


DEEP_LEVELS = 200_000


def stale_key_scenario(root: Path):
    """Save A's settings, make B active, then move A and relink its old path."""

    root = root.resolve()
    home = isolated_home(root)
    workspace_a = isolated_root(root, "A")
    workspace_b = isolated_root(root, "B")
    home_patch, uid_patch = configure_home(home)
    with home_patch, uid_patch:
        paths = state.state_paths(create=True)
        state.save_configuration_owned(
            workspace_a,
            paths=paths,
            stage_order=("Queue", "Done"),
            completed_stage_names=("Done",),
        )
        config_a = state.load_configuration(paths)
        runtime.setup(workspace_b)
        config_b = state.load_configuration(paths)
    stored = json.loads(paths.config_file.read_text(encoding="utf-8"))
    entries_a = (
        stored["stage_orders"][str(workspace_a)],
        stored["completed_stages"][str(workspace_a)],
    )
    revisions_before_move = (config_a.revision, config_b.revision)
    moved = root / "A-moved"
    workspace_a.rename(moved)
    workspace_a.symlink_to(moved, target_is_directory=True)
    return {
        "home_patches": (home_patch, uid_patch),
        "paths": paths,
        "a": workspace_a,
        "b": workspace_b,
        "moved": moved,
        "config_a": config_a,
        "config_b": config_b,
        "entries_a": entries_a,
        "revisions_before_move": revisions_before_move,
    }


def assert_entries_a_preserved(scenario) -> None:
    stored = json.loads(scenario["paths"].config_file.read_text(encoding="utf-8"))
    key = str(scenario["a"])
    assert (stored["stage_orders"][key], stored["completed_stages"][key]) == scenario["entries_a"]


def test_moved_and_relinked_keys_load_and_setup_keeps_every_entry():
    with TemporaryDirectory() as temporary:
        scenario = stale_key_scenario(Path(temporary))
        paths = scenario["paths"]
        home_patch, uid_patch = scenario["home_patches"]
        with home_patch, uid_patch:
            loaded = state.load_configuration(paths)
            assert loaded.specification_root == scenario["b"]
            assert_entries_a_preserved(scenario)
            assert runtime.setup(scenario["b"]).specification_root == scenario["b"]
            assert_entries_a_preserved(scenario)
            moved_config = runtime.setup(scenario["moved"])
            assert moved_config.specification_root == scenario["moved"]
            assert_entries_a_preserved(scenario)
            assert state.observe_configuration().state == "configured"


def test_settings_follow_the_original_path_not_the_moved_workspace():
    with TemporaryDirectory() as temporary:
        scenario = stale_key_scenario(Path(temporary))
        home_patch, uid_patch = scenario["home_patches"]
        with home_patch, uid_patch:
            assert runtime.setup(scenario["moved"]).stage_order == ()
            through_link = runtime.setup(scenario["a"])
            assert through_link.specification_root == scenario["moved"]
            assert through_link.stage_order == ()
            scenario["a"].unlink()
            scenario["moved"].rename(scenario["a"])
            restored = runtime.setup(scenario["a"])
            assert restored.stage_order == ("Queue", "Done")
            assert restored.completed_stage_names == ("Done",)


def test_configuration_revision_is_stable_after_stored_keys_stop_resolving():
    import hashlib

    with TemporaryDirectory() as temporary:
        scenario = stale_key_scenario(Path(temporary))
        paths = scenario["paths"]
        home_patch, uid_patch = scenario["home_patches"]
        with home_patch, uid_patch:
            # The captured objects were built before the move; their revision
            # must not depend on the live filesystem.
            captured = {
                "a": scenario["config_a"].revision,
                "b": scenario["config_b"].revision,
            }
            assert captured["a"] != captured["b"]
            active = state.load_configuration(paths)
            assert active.revision == hashlib.sha256(paths.config_file.read_bytes()).hexdigest()
            assert active.revision == state.configuration_revision(paths)
            assert active.revision == scenario["config_b"].revision


def test_configuration_revision_does_not_touch_the_filesystem(monkeypatch):
    with TemporaryDirectory() as temporary:
        scenario = stale_key_scenario(Path(temporary))
        configuration = scenario["config_a"]
        expected = configuration.revision

        def forbidden(*args, **kwargs):
            raise AssertionError("revision touched the filesystem")

        monkeypatch.setattr(Path, "resolve", forbidden)
        monkeypatch.setattr(os.path, "realpath", forbidden)
        assert configuration.revision == expected


def deep_array(levels: int) -> str:
    return "[" * levels + "]" * levels


def test_deep_stored_record_is_a_configuration_error_not_a_recursion_error():
    with TemporaryDirectory() as temporary:
        root = Path(temporary).resolve()
        home = isolated_home(root)
        workspace = isolated_root(root, "A")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            state.save_configuration_owned(workspace, paths=paths)
            text = (
                '{"schema_version":3,"specification_root":'
                + json.dumps(str(workspace))
                + ',"stage_orders":{"/x":'
                + deep_array(DEEP_LEVELS)
                + "}}"
            )
            paths.config_file.write_text(text, encoding="utf-8")
            os.chmod(paths.config_file, 0o600)
            with pytest.raises(RecursionError):
                json.loads(text)
            before = paths.config_file.read_bytes()
            with pytest.raises(state.ConfigurationError, match="cannot be read"):
                state.load_configuration(paths)
            assert paths.config_file.read_bytes() == before
            assert state.observe_configuration().state == "unavailable"


# Built from the platform's own absolute root so each key is absolute and fails
# only the clause under test (drive-less "/x" is not absolute on Windows).
FILESYSTEM_ROOT = os.path.abspath(os.sep)
INVALID_KEYS = (
    "relative/path",
    os.path.join(FILESYSTEM_ROOT, "a", "..", "b"),
    os.path.join(FILESYSTEM_ROOT, "trailing") + os.sep,
    os.path.join(FILESYSTEM_ROOT, "nul\x00key"),
)


def valid_record(workspace: Path, orders: dict, completed: dict) -> str:
    return json.dumps(
        {
            "schema_version": 3,
            "specification_root": str(workspace),
            "stage_orders": orders,
            "completed_stages": completed,
        },
        sort_keys=True,
    )


@pytest.mark.parametrize("key", INVALID_KEYS)
@pytest.mark.parametrize("field", ["stage_orders", "completed_stages"])
def test_invalid_stored_keys_are_rejected_on_load_with_file_unchanged(key, field):
    with TemporaryDirectory() as temporary:
        root = Path(temporary).resolve()
        home = isolated_home(root)
        workspace = isolated_root(root, "A")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            state.save_configuration_owned(workspace, paths=paths)
            orders = {key: ["Queue"]} if field == "stage_orders" else {}
            completed = {key: ["Done"]} if field == "completed_stages" else {}
            paths.config_file.write_text(
                valid_record(workspace, orders, completed), encoding="utf-8"
            )
            os.chmod(paths.config_file, 0o600)
            before = paths.config_file.read_bytes()
            message = (
                "stage orders are invalid"
                if field == "stage_orders"
                else "completed stages are invalid"
            )
            with pytest.raises(state.ConfigurationError, match=message):
                state.load_configuration(paths)
            assert paths.config_file.read_bytes() == before


@pytest.mark.parametrize("key", INVALID_KEYS + (7, None))
def test_invalid_keys_are_rejected_by_the_configuration_constructor(key):
    with pytest.raises(state.StageOrderError):
        state.Configuration(Path("/workspace"), stage_orders={key: ("Queue",)})
    with pytest.raises(state.CompletedStageError):
        state.Configuration(Path("/workspace"), completed_stages={key: ("Done",)})


def test_normalized_absolute_key_naming_no_directory_is_accepted_unchanged():
    key = os.path.join(FILESYSTEM_ROOT, "nonexistent", "never", "created")
    configuration = state.Configuration(
        Path("/workspace"),
        stage_orders={key: ("Queue",)},
        completed_stages={key: ("Done",)},
    )
    assert dict(configuration.stage_orders) == {key: ("Queue",)}
    assert dict(configuration.completed_stages) == {key: ("Done",)}


def test_revisions_captured_before_the_move_are_unchanged_after_it():
    with TemporaryDirectory() as temporary:
        scenario = stale_key_scenario(Path(temporary))
        after_move = (scenario["config_a"].revision, scenario["config_b"].revision)
        assert after_move == scenario["revisions_before_move"]


def _write_record(paths, payload) -> bytes:
    data = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    paths.config_file.write_bytes(data)
    return data


def _checkout_entry(*folders, github_lookup=False):
    return {"folders": list(folders), "github_lookup": github_lookup}


def _observe_record(payload):
    """Write a record into a fresh isolated home and observe it as the CLI does."""

    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        spec_root = isolated_root(root, "spec-root")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.state_paths(create=True)
            paths = state.state_paths()
            record = {"specification_root": str(spec_root.resolve()), **payload}
            before = _write_record(paths, record)
            observed = state.observe_configuration()
            assert paths.config_file.read_bytes() == before
        return observed, spec_root.resolve()


@pytest.mark.parametrize("schema_version", [3, 4])
def test_record_without_checkout_settings_loads_with_an_empty_map(schema_version):
    observed, spec_root = _observe_record({"schema_version": schema_version})
    assert observed.status == "configured"
    assert dict(observed.checkout_settings) == {}
    assert observed.configuration.checkout_folders == ()


def test_schema_four_checkout_settings_load_per_workspace_and_follow_the_active_root():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        active = isolated_root(root, "active")
        other = isolated_root(root, "other")
        without_entry = isolated_root(root, "without-entry")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.state_paths(create=True)
            paths = state.state_paths()
            # Lexically valid, native folders that do not exist on disk.
            missing = (str(root / "missing" / "one"), str(root / "missing" / "two"))
            elsewhere = str(root / "elsewhere")
            settings = {
                str(active.resolve()): _checkout_entry(*missing, github_lookup=True),
                str(other.resolve()): _checkout_entry(elsewhere),
            }
            payload = {
                "schema_version": 4,
                "specification_root": str(active.resolve()),
                "checkout_settings": settings,
            }
            _write_record(paths, payload)
            observed = state.observe_configuration()
            assert observed.status == "configured"
            configuration = observed.configuration
            assert configuration.checkout_folders == missing
            assert configuration.checkout_settings[str(active.resolve())].github_lookup is True
            assert configuration.checkout_settings[str(other.resolve())].folders == (elsewhere,)
            assert not Path(missing[0]).exists()

            payload["specification_root"] = str(without_entry.resolve())
            _write_record(paths, payload)
            assert state.observe_configuration().configuration.checkout_folders == ()


def _abs(*parts):
    """A native, absolute, normalized path built from the platform anchor."""

    return os.path.normpath(os.path.join(os.path.abspath(os.sep), *parts))


_ROOT = _abs("tmp", "workspace")
_A = _abs("a")
_B = _abs("b")


@pytest.mark.parametrize(
    "payload",
    [
        {"schema_version": 1, "checkout_settings": {}},
        {"schema_version": 2, "hidden_stages": [], "checkout_settings": {}},
        {"schema_version": 3, "checkout_settings": {}},
        {"schema_version": 3, "checkout_settings": {_ROOT: _checkout_entry(_A)}},
        {"schema_version": 5},
        {"schema_version": 4, "checkout_settings": []},
        {"schema_version": 4, "checkout_settings": {_ROOT: {**_checkout_entry(_A), "extra": 1}}},
        {"schema_version": 4, "checkout_settings": {_ROOT: {"github_lookup": False}}},
        {"schema_version": 4, "checkout_settings": {_ROOT: {"folders": [_A]}}},
        {"schema_version": 4, "checkout_settings": {_ROOT: [_A]}},
        {"schema_version": 4, "checkout_settings": {"relative": _checkout_entry(_A)}},
        {"schema_version": 4, "checkout_settings": {_abs("tmp", "a") + os.sep + ".." + os.sep + "b": _checkout_entry(_A)}},
        {"schema_version": 4, "checkout_settings": {_abs("tmp", "a") + os.sep: _checkout_entry(_A)}},
        {"schema_version": 4, "checkout_settings": {_ROOT: _checkout_entry("relative")}},
        {"schema_version": 4, "checkout_settings": {_ROOT: _checkout_entry(_A + os.sep + "." + os.sep + "b")}},
        {"schema_version": 4, "checkout_settings": {_ROOT: _checkout_entry(_A + "\x00b")}},
        {"schema_version": 4, "checkout_settings": {_ROOT: _checkout_entry()}},
        {"schema_version": 4, "checkout_settings": {_ROOT: _checkout_entry(_B, _A)}},
        {"schema_version": 4, "checkout_settings": {_ROOT: _checkout_entry(_A, _A)}},
        {"schema_version": 4, "checkout_settings": {_ROOT: {"folders": _A, "github_lookup": False}}},
        {"schema_version": 4, "checkout_settings": {_ROOT: {"folders": {_A: 1}, "github_lookup": False}}},
        {"schema_version": 4, "checkout_settings": {_ROOT: {"folders": [_A], "github_lookup": 1}}},
        {"schema_version": 4, "checkout_settings": {_ROOT: {"folders": [_A], "github_lookup": "yes"}}},
        {"schema_version": 4, "checkout_settings": {_ROOT: {"folders": [_A], "github_lookup": None}}},
    ],
)
def test_invalid_checkout_settings_records_are_unavailable_and_left_unchanged(payload):
    # _observe_record asserts the file bytes are unchanged after observation.
    observed, _ = _observe_record(payload)
    assert observed.status == "unavailable"
    assert observed.configuration is None


def test_save_paths_carry_checkout_settings_and_revision_covers_them():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.state_paths(create=True)
            paths = state.state_paths()
            settings = {
                str(first.resolve()): _checkout_entry(str(root / "one"), github_lookup=True),
                str(second.resolve()): _checkout_entry(str(root / "two"), str(root / "zed")),
            }
            record = {
                "schema_version": 4,
                "specification_root": str(first.resolve()),
                "checkout_settings": settings,
            }
            _write_record(paths, record)
            revision = state.configuration_revision(paths)

            # The owned save seam carries the stored map from the record on disk.
            state.save_configuration_owned(second, paths=paths, stage_order=["A"])
            stored = json.loads(paths.config_file.read_bytes())
            assert stored["checkout_settings"] == settings
            assert stored["specification_root"] == str(second.resolve())

            # The revision covers the map: records differing only in it differ.
            changed = json.loads(paths.config_file.read_bytes())
            changed["checkout_settings"][str(first.resolve())]["github_lookup"] = False
            before = state.configuration_revision(paths)
            _write_record(paths, changed)
            assert state.configuration_revision(paths) != before
            assert revision != state.configuration_revision(paths)

            # An unchanged schema 3 record rewritten as schema 4 keeps its revision.
            legacy = {"schema_version": 3, "specification_root": str(first.resolve())}
            _write_record(paths, legacy)
            legacy_revision = state.configuration_revision(paths)
            state.persist_configuration(paths, first.resolve())
            assert json.loads(paths.config_file.read_bytes())["schema_version"] == 4
            assert state.configuration_revision(paths) == legacy_revision


def _owned_checkout_world(root: Path):
    """An isolated home holding a record for one active and one other workspace.

    The active workspace has a stage order and a completed-stage policy, and
    each workspace has its own checkout entry, so a save can be seen to leave
    every other value alone. Returns the home patch parts and the pieces the
    callers assert against.
    """

    home = isolated_home(root)
    active = isolated_root(root, "active")
    other = isolated_root(root, "other")
    return home, active, other


def _checkout_records(root: Path, active: Path, other: Path) -> dict[str, object]:
    """A schema 4 record naming both workspaces and the other workspace's entry."""

    elsewhere = str(root / "elsewhere")
    return {
        "schema_version": 4,
        "specification_root": str(active.resolve()),
        "stage_orders": {str(active.resolve()): ["Queue", "Review"]},
        "completed_stages": {str(active.resolve()): ["Queue"]},
        "checkout_settings": {
            str(other.resolve()): _checkout_entry(elsewhere, github_lookup=True),
        },
    }


def test_an_owned_save_writes_the_active_checkout_entry_and_keeps_every_other_value():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home, active, other = _owned_checkout_world(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.state_paths(create=True)
            paths = state.state_paths()
            record = _checkout_records(root, active, other)
            _write_record(paths, record)
            before_revision = state.configuration_revision(paths)
            first = str(root / "one")
            second = str(root / "two")

            saved = state.save_configuration_owned(
                active,
                paths=paths,
                checkout_folders=[second, first, second],
                github_lookup=True,
            )

            stored = json.loads(paths.config_file.read_bytes())
            assert stored["checkout_settings"] == {
                str(active.resolve()): {
                    "folders": [first, second],
                    "github_lookup": True,
                },
                **record["checkout_settings"],
            }
            assert stored["stage_orders"] == record["stage_orders"]
            assert stored["completed_stages"] == record["completed_stages"]
            assert saved.checkout_folders == (first, second)
            assert saved.checkout_github_lookup is True
            assert saved.stage_order == ("Queue", "Review")
            assert state.configuration_revision(paths) == saved.revision
            assert saved.revision != before_revision


def test_an_owned_save_with_an_empty_folder_list_removes_only_the_active_entry():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home, active, other = _owned_checkout_world(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.state_paths(create=True)
            paths = state.state_paths()
            record = _checkout_records(root, active, other)
            record["checkout_settings"][str(active.resolve())] = _checkout_entry(
                str(root / "saved"), github_lookup=True
            )
            _write_record(paths, record)

            saved = state.save_configuration_owned(
                active, paths=paths, checkout_folders=(), github_lookup=True
            )

            stored = json.loads(paths.config_file.read_bytes())
            assert str(active.resolve()) not in stored["checkout_settings"]
            assert stored["checkout_settings"] == {
                str(other.resolve()): record["checkout_settings"][str(other.resolve())]
            }
            assert saved.checkout_folders == ()
            assert saved.checkout_github_lookup is True
            assert state.load_configuration(paths).checkout_folders == ()
            assert state.load_configuration(paths).checkout_settings[
                str(other.resolve())
            ].folders


def test_the_browser_editor_starts_from_the_default_lookup_the_state_owner_defines():
    script = (Path(state.__file__).parent / "static" / "app.js").read_text(encoding="utf-8")
    declared = re.findall(r"const DEFAULT_GITHUB_LOOKUP = (true|false);", script)
    assert declared == [("true" if state.DEFAULT_CHECKOUT_GITHUB_LOOKUP else "false")]
    assert "github_lookup: DEFAULT_GITHUB_LOOKUP}" in script
    assert "github_lookup: false" not in script


def test_candidate_validation_applies_the_checkout_keywords_without_writing():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home, active, other = _owned_checkout_world(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.state_paths(create=True)
            paths = state.state_paths()
            record = _checkout_records(root, active, other)
            _write_record(paths, record)
            before = paths.config_file.read_bytes()
            saved_revision = state.configuration_revision(paths)
            folder = str(root / "folder")

            candidate = state.validate_configuration_candidate(
                active, paths=paths, checkout_folders=[folder], github_lookup=True
            )

            assert paths.config_file.read_bytes() == before
            assert candidate.checkout_folders == (folder,)
            assert candidate.checkout_github_lookup is True
            assert candidate.revision != saved_revision

            carried = state.validate_configuration_candidate(
                active, paths=paths, stage_order=["Archive"]
            )
            assert carried.checkout_folders == ()
            assert carried.stage_order == ("Archive",)
            assert paths.config_file.read_bytes() == before


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("relative", "checkout folders are invalid"),
        ("nul", "checkout folders are invalid"),
        ("unnormalized", "checkout folders are invalid"),
        ("text", "checkout folders are invalid"),
        ("lookup-not-bool", "boolean GitHub lookup"),
        ("lookup-missing", "boolean GitHub lookup"),
        ("lookup-alone", "must accompany"),
    ],
)
def test_invalid_checkout_save_keywords_are_refused_and_leave_the_record(case, message):
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home, active, other = _owned_checkout_world(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.state_paths(create=True)
            paths = state.state_paths()
            _write_record(paths, _checkout_records(root, active, other))
            before = paths.config_file.read_bytes()
            saved = str(root / "saved")
            keywords = {
                "relative": {"checkout_folders": ["relative"]},
                "nul": {"checkout_folders": [saved + "\x00"]},
                "unnormalized": {
                    "checkout_folders": [saved + os.sep + ".." + os.sep + "saved"]
                },
                "text": {"checkout_folders": "absolute-text"},
                "lookup-not-bool": {"checkout_folders": [saved], "github_lookup": 1},
                "lookup-missing": {"checkout_folders": [saved]},
                "lookup-alone": {"github_lookup": True},
            }[case]
            with pytest.raises(state.ConfigurationError, match=message):
                state.save_configuration_owned(active, paths=paths, **keywords)
            assert paths.config_file.read_bytes() == before


def test_a_folder_that_disappears_after_saving_still_loads_and_keeps_its_entry():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home, active, other = _owned_checkout_world(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.state_paths(create=True)
            paths = state.state_paths()
            folder = root / "folder"
            folder.mkdir()
            _write_record(paths, _checkout_records(root, active, other))
            saved = state.save_configuration_owned(
                active, paths=paths, checkout_folders=[str(folder)], github_lookup=True
            )
            folder.rmdir()
            assert not folder.exists()

            reloaded = state.load_configuration(paths)
            assert reloaded.checkout_folders == (str(folder),)
            assert reloaded.checkout_github_lookup is True
            assert reloaded.revision == saved.revision


# -- the shared atomic replacement and the checkout verdict cache ------------


def test_atomic_replace_replaces_the_target_and_leaves_no_temporary():
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        target = directory / "record.json"
        target.write_bytes(b"old")

        state.atomic_replace(directory, target, b"new", prefix=".record.json.")

        assert target.read_bytes() == b"new"
        assert sorted(item.name for item in directory.iterdir()) == ["record.json"]


def test_atomic_replace_failure_keeps_the_target_and_removes_the_temporary():
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        target = directory / "record.json"
        target.write_bytes(b"old")

        with patch.object(state.os, "replace", side_effect=OSError("injected")), pytest.raises(OSError):
            state.atomic_replace(directory, target, b"new", prefix=".record.json.")

        assert target.read_bytes() == b"old"
        assert sorted(item.name for item in directory.iterdir()) == ["record.json"]


def test_atomic_replace_reports_a_failure_after_the_replacement_as_replaced():
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        target = directory / "record.json"

        with patch.object(state, "_sync_directory", side_effect=OSError("injected")), pytest.raises(
            state.ReplaceVerificationError
        ) as raised:
            state.atomic_replace(directory, target, b"new", prefix=".record.json.")

        assert raised.value.replaced is True
        assert target.read_bytes() == b"new"


def test_atomic_replace_rejects_an_expired_deadline_as_an_os_error():
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        target = directory / "record.json"

        with pytest.raises(OSError) as raised:
            state.atomic_replace(
                directory, target, b"new", prefix=".record.json.", deadline_ns=time.monotonic_ns() - 1
            )

        assert isinstance(raised.value, state.OperationDeadlineError)
        assert not target.exists()
        assert list(directory.iterdir()) == []


def test_configuration_admission_errors_still_propagate_unchanged():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        workspace = isolated_root(root, "workspace")
        external = root / "external"
        external.mkdir()
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            paths = state.state_paths(create=True)
            paths.config_directory.rmdir()
            paths.config_directory.symlink_to(external, target_is_directory=True)
            with pytest.raises(state.AccountHomeError):
                state.save_configuration_owned(workspace, paths=paths)
        assert list(external.iterdir()) == []


def cache_directory(home: Path) -> Path:
    return home / ".nyx" / "cache"


def test_cache_reads_report_nothing_stored_for_every_missing_level():
    with TemporaryDirectory() as temporary:
        home = isolated_home(Path(temporary))
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            assert state.read_checkout_cache() is None
            (home / ".nyx").mkdir()
            assert state.read_checkout_cache() is None
            cache_directory(home).mkdir()
            assert state.read_checkout_cache() is None
            (cache_directory(home) / "checkouts.json").write_bytes(b"{}")
            assert state.read_checkout_cache() == b"{}"
            assert state.checkout_cache_path() == cache_directory(home) / "checkouts.json"


def test_cache_reads_refuse_links_non_files_and_oversized_files():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            cache = cache_directory(home)
            cache.mkdir(parents=True)
            target = cache / "checkouts.json"
            target.mkdir()
            with pytest.raises(state.CheckoutCacheError):
                state.read_checkout_cache()
            target.rmdir()
            target.write_bytes(b" " * state.CHECKOUT_CACHE_MAX_BYTES)
            assert len(state.read_checkout_cache() or b"") == state.CHECKOUT_CACHE_MAX_BYTES
            target.write_bytes(b" " * (state.CHECKOUT_CACHE_MAX_BYTES + 1))
            with pytest.raises(state.CheckoutCacheError):
                state.read_checkout_cache()
            target.unlink()
            valid = root / "valid.json"
            valid.write_bytes(b"{}")
            try:
                target.symlink_to(valid)
            except OSError:
                pytest.skip("this lane does not grant the symbolic-link privilege")
            with pytest.raises(state.CheckoutCacheError):
                state.read_checkout_cache()


def test_cache_directory_that_is_a_link_is_refused_for_reads_and_writes():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        external = root / "external"
        external.mkdir()
        (external / "checkouts.json").write_bytes(b"{}")
        (home / ".nyx").mkdir()
        try:
            cache_directory(home).symlink_to(external, target_is_directory=True)
        except OSError:
            pytest.skip("this lane does not grant the symbolic-link privilege")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            with pytest.raises(state.CheckoutCacheError):
                state.read_checkout_cache()
            with pytest.raises(state.CheckoutCacheError):
                state.write_checkout_cache(b"{}", deadline_ns=time.monotonic_ns() + 10**10)
        assert (external / "checkouts.json").read_bytes() == b"{}"
        assert sorted(item.name for item in external.iterdir()) == ["checkouts.json"]


def test_cache_write_never_creates_the_state_directory_but_creates_cache():
    with TemporaryDirectory() as temporary:
        home = isolated_home(Path(temporary))
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            deadline = time.monotonic_ns() + 10**10
            assert state.write_checkout_cache(b"{}", deadline_ns=deadline) is False
            assert list(home.iterdir()) == []
            (home / ".nyx").mkdir()
            assert state.write_checkout_cache(b"{}", deadline_ns=deadline) is True
            assert sorted(item.name for item in (home / ".nyx").iterdir()) == ["cache"]
            assert sorted(item.name for item in cache_directory(home).iterdir()) == ["checkouts.json"]
            assert state.read_checkout_cache() == b"{}"


def test_cache_write_after_the_deadline_creates_nothing():
    with TemporaryDirectory() as temporary:
        home = isolated_home(Path(temporary))
        (home / ".nyx").mkdir()
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch, pytest.raises(state.OperationDeadlineError):
            state.write_checkout_cache(b"{}", deadline_ns=time.monotonic_ns() - 1)
        assert list((home / ".nyx").iterdir()) == []


def test_configuration_failure_after_the_shared_replacement_stays_a_commit_verification_error():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        first = isolated_root(root, "first")
        second = isolated_root(root, "second")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(first)
            paths = state.state_paths()

            with patch.object(state, "_sync_directory", side_effect=OSError("injected")), pytest.raises(
                state.ConfigurationCommitVerificationError, match="replaced but could not be verified"
            ):
                state.setup(second)

        assert json.loads(paths.config_file.read_text(encoding="utf-8"))["specification_root"] == str(
            second.resolve()
        )
        assert sorted(item.name for item in paths.config_directory.iterdir()) == ["config.json"]


def _junction_only(target: Path):
    """Report a link or reparse point for ``target`` through ``Path.is_junction`` only."""

    def is_junction(self: Path) -> bool:
        return self == target

    return patch.object(Path, "is_junction", is_junction, create=True)


def test_save_and_scan_refuse_a_root_whose_resolved_path_is_a_reparse_point():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        saved_root = isolated_root(root, "saved-root")
        marked = isolated_root(root, "marked-root")
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            state.setup(saved_root)
            paths = state.state_paths()
            before = paths.config_file.read_bytes()
            with _junction_only(marked.resolve()):
                with pytest.raises(state.SpecificationRootError, match="link or reparse point"):
                    state.setup(marked)
                assert paths.config_file.read_bytes() == before
                with pytest.raises(state.SpecificationRootError, match="link or reparse point"):
                    state.validate_configuration_candidate(marked, paths=paths)
                assert paths.config_file.read_bytes() == before
                with pytest.raises(ValueError, match="specification root cannot be read"):
                    scan_catalog(marked.resolve())


@pytest.mark.skipif(sys.platform != "win32", reason="requires a native Windows junction")
def test_setup_of_a_real_junction_root_persists_its_literal_target():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = isolated_home(root)
        actual = isolated_root(root, "actual-root")
        junction = root / "root-junction"
        completed = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(junction), str(actual)],
            check=False,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr
        home_patch, uid_patch = configure_home(home)
        with home_patch, uid_patch:
            result = state.setup(junction)
        assert result.specification_root == actual.resolve()
