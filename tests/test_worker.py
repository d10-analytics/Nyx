"""Behavioral checks for installed worker configuration transport."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from launch_shadow import (
    install_proof_environment,
    marked_copy_imports,
    plant_marked_copy,
    plant_shadow,
    proof_environment,
    shadow_imports,
)

from nyx import catalog, state, worker
from nyx._native_claim import NativeClaim
from nyx.models import SCHEMA_VERSION, parse_catalog


class _Buffer:
    def __init__(self) -> None:
        self.writes: list[bytes] = []
        self.flush_count = 0

    def write(self, value: bytes) -> int:
        self.writes.append(value)
        return len(value)

    def flush(self) -> None:
        self.flush_count += 1


class _Stdout:
    def __init__(self) -> None:
        self.buffer = _Buffer()


def test_worker_main_loads_once_and_transports_configuration_by_identity(
    tmp_path: Path,
) -> None:
    root = (tmp_path / "specification-root").resolve()
    configuration = state.Configuration(
        root,
        completed_stages={str(root): ("Done",)},
    )
    load_count = 0
    scanner_arguments: list[tuple[object, object, object]] = []
    stdout = _Stdout()

    def load_configuration() -> state.Configuration:
        nonlocal load_count
        load_count += 1
        return configuration

    def scan_catalog(
        received_root: object,
        *,
        completed_stage_names: object,
        configuration_revision: object,
    ) -> str:
        scanner_arguments.append(
            (received_root, completed_stage_names, configuration_revision)
        )
        return "catalog ✓"

    with (
        patch.object(worker.state, "load_configuration", side_effect=load_configuration),
        patch.object(worker, "scan_catalog", side_effect=scan_catalog),
        patch.object(worker.sys, "stdout", stdout),
    ):
        assert worker._worker_main() == 0

    assert load_count == 1
    assert len(scanner_arguments) == 1
    received_root, received_completed, received_revision = scanner_arguments[0]
    assert received_root is root
    assert received_completed is configuration.completed_stage_names
    assert received_revision == configuration.revision
    assert stdout.buffer.writes == ["catalog ✓".encode("utf-8")]
    assert stdout.buffer.flush_count == 1


def test_inherited_worker_rejects_substituted_claim_before_configuration_load() -> None:
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        actual_path = root / "recovery.lock"
        substituted_path = root / "substituted.lock"
        claim = NativeClaim(actual_path)
        assert claim.acquire(blocking=False)
        read_fd, write_fd = os.pipe()
        loads = 0

        def load_configuration() -> state.Configuration:
            nonlocal loads
            loads += 1
            raise AssertionError("configuration must not load")

        try:
            with (
                patch.object(
                    worker.NativeClaim,
                    "receive_handle",
                    side_effect=lambda fd, **_kwargs: os.dup(fd),
                ),
                patch.object(
                    worker.state,
                    "load_configuration",
                    side_effect=load_configuration,
                ),
            ):
                assert (
                    worker._worker_main(
                        recovery_fd=claim.fd,
                        recovery_path=substituted_path,
                        parent_liveness_fd=read_fd,
                    )
                    == 4
                )
            assert loads == 0
        finally:
            os.close(write_fd)
            claim.close()


def test_inherited_worker_validates_claim_and_parent_observation_before_one_load() -> None:
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        claim = NativeClaim(root / "recovery.lock")
        assert claim.acquire(blocking=False)
        read_fd, write_fd = os.pipe()
        configuration = state.Configuration(root)
        stdout = _Stdout()
        loaded = 0

        def load_configuration() -> state.Configuration:
            nonlocal loaded
            loaded += 1
            return configuration

        with (
            patch.object(
                worker.NativeClaim,
                "receive_handle",
                side_effect=lambda fd, **_kwargs: os.dup(fd),
            ),
            patch.object(worker.state, "load_configuration", side_effect=load_configuration),
            patch.object(worker, "scan_catalog", return_value="exact bytes"),
            patch.object(worker.sys, "stdout", stdout),
        ):
            try:
                assert (
                    worker._worker_main(
                        recovery_fd=claim.fd,
                        recovery_path=claim.path,
                        parent_liveness_fd=read_fd,
                    )
                    == 0
                )
            finally:
                os.close(write_fd)

        assert loaded == 1
        assert stdout.buffer.writes == [b"exact bytes"]
        assert claim.held
        claim.close()


def test_parent_observer_joins_on_normal_close() -> None:
    read_fd, write_fd = os.pipe()
    observer = worker._ParentLossObserver(read_fd)
    try:
        observer.start()
        observer.close()
        assert not observer._thread.is_alive()
        with pytest.raises(OSError):
            os.fstat(read_fd)
    finally:
        os.close(write_fd)


def test_inherited_worker_completes_while_parent_liveness_pipe_remains_open() -> None:
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = root / "home"
        home.mkdir()
        workspace = root / "workspace"
        workspace.mkdir()
        environment = {"HOME": str(home), "USERPROFILE": str(home)}
        with patch.dict(os.environ, environment):
            state.setup(workspace)
            paths = state.state_paths()
            claim = NativeClaim(paths.runtime_directory / "recovery.lock")
            assert claim.acquire(blocking=False)
            read_fd, write_fd = os.pipe()
            manager = worker.CatalogWorkerManager(
                timeout=2,
                recovery_claim=claim,
                recovery_path=claim.path,
                parent_liveness_fd=read_fd,
            )
            try:
                catalog = json.loads(manager.fetch_catalog())
                assert catalog["schema_version"] == SCHEMA_VERSION
                assert manager.close(time.monotonic() + 2)
                assert manager.active_count == 0
                assert claim.held
            finally:
                manager.close(time.monotonic() + 2)
                os.close(write_fd)
                os.close(read_fd)
                claim.close()


class _HandleInheritanceRaceError(Exception):
    """A concurrent fetch cleared a handle another fetch was still passing."""


_WINDOWS_ERROR_BAD_PARAMETER = 87
_RACE_WAIT_SECONDS = 20.0
_RACE_PARK_SECONDS = 10.0


@pytest.mark.skipif(
    os.name != "nt",
    reason="handle inheritance toggling is the Windows spawn branch; run on the Windows source-suite shards",
)
@pytest.mark.xfail(
    condition=os.name == "nt",
    raises=_HandleInheritanceRaceError,
    strict=True,
    reason="on Windows a concurrent fetch clears a handle another fetch passes (error 87)",
)
def test_overlapping_fetches_keep_inherited_handles_inheritable_for_each_spawn() -> None:
    with TemporaryDirectory() as temporary:
        base = Path(temporary)
        home = base / "home"
        home.mkdir()
        workspace = base / "workspace"
        source = workspace / "Fictional" / "Queue" / "source"
        source.mkdir(parents=True)
        source.joinpath("spec.md").write_text(
            "# Source\nPackage ID: 11111111-1111-4111-8111-111111111111\n",
            encoding="utf-8",
        )
        environment = {"HOME": str(home), "USERPROFILE": str(home)}
        with patch.dict(os.environ, environment):
            state.setup(workspace)
            state.save_configuration_owned(
                workspace,
                paths=state.state_paths(),
                completed_stage_names=["Done"],
            )
            expected_output = _Stdout()
            with patch.object(worker.sys, "stdout", expected_output):
                expected_status = worker._worker_main()
            if expected_status != 0:
                pytest.fail(f"expected-payload worker run returned {expected_status}")
            expected = json.loads(expected_output.buffer.writes[0])

            paths = state.state_paths()
            claim = NativeClaim(paths.runtime_directory / "recovery.lock")
            if not claim.acquire(blocking=False):
                pytest.fail("recovery claim could not be acquired")
            read_fd, write_fd = os.pipe()
            manager = worker.CatalogWorkerManager(
                timeout=30,
                recovery_claim=claim,
                recovery_path=claim.path,
                parent_liveness_fd=read_fd,
            )

            events: list[tuple[str, str]] = []
            events_lock = threading.Lock()
            marks = {"A": 0, "B": 0}
            clears = {"A": 0, "B": 0}
            b_marked = threading.Event()
            a_cleared = threading.Event()
            released_by_timeout: list[bool] = []
            real_set = os.set_handle_inheritable
            real_popen = subprocess.Popen

            def record(name: str, kind: str) -> None:
                with events_lock:
                    events.append((name, kind))

            def wrapped_set(handle: int, inheritable: bool) -> None:
                name = threading.current_thread().name
                real_set(handle, inheritable)
                if name not in marks:
                    return
                record(name, "set" if inheritable else "clear")
                if inheritable:
                    marks[name] += 1
                    return
                clears[name] += 1
                if name == "A" and clears["A"] == marks["A"]:
                    a_cleared.set()

            def wrapped_popen(*arguments: object, **keywords: object) -> object:
                name = threading.current_thread().name
                if name == "B":
                    b_marked.set()
                    if not a_cleared.wait(_RACE_PARK_SECONDS):
                        released_by_timeout.append(True)
                if name in marks:
                    record(name, "popen")
                return real_popen(*arguments, **keywords)

            results: dict[str, str] = {}
            failures: dict[str, BaseException] = {}

            def fetch(name: str) -> None:
                try:
                    results[name] = manager.fetch_catalog()
                except BaseException as error:
                    failures[name] = error

            threads = {
                name: threading.Thread(target=fetch, args=(name,), name=name, daemon=True)
                for name in ("B", "A")
            }
            try:
                with patch.object(os, "set_handle_inheritable", wrapped_set), patch.object(
                    subprocess, "Popen", wrapped_popen
                ):
                    threads["B"].start()
                    if not b_marked.wait(_RACE_WAIT_SECONDS):
                        pytest.fail("fetch B never reached its spawn after marking handles")
                    threads["A"].start()
                    for thread in threads.values():
                        thread.join(_RACE_WAIT_SECONDS * 2)
                    if any(thread.is_alive() for thread in threads.values()):
                        pytest.fail("a forced fetch did not finish within the bounded wait")
            finally:
                manager.close(time.monotonic() + 5)
                os.close(write_fd)
                os.close(read_fd)
                claim.close()

            with events_lock:
                observed = list(events)
            collapsed: list[tuple[str, str]] = []
            for event in observed:
                if not collapsed or collapsed[-1] != event:
                    collapsed.append(event)
            expected_sequence = [
                ("B", "set"),
                ("A", "set"),
                ("A", "popen"),
                ("A", "clear"),
                ("B", "popen"),
            ]
            # The overlap is forced only while the product still toggles
            # inheritability: when A never clears while B is parked (spawns are
            # serialized, inheritance is counted, or no toggling remains), B was
            # released by the bounded wait and only the outcome is judged below.
            if not released_by_timeout and collapsed[: len(expected_sequence)] != expected_sequence:
                pytest.fail(f"forced interleaving did not occur as designed; observed {collapsed!r}")

            if failures:
                error = failures.get("B")
                if (
                    set(failures) == {"B"}
                    and isinstance(error, OSError)
                    and getattr(error, "winerror", None) == _WINDOWS_ERROR_BAD_PARAMETER
                ):
                    if "A" not in results or json.loads(results["A"]) != expected:
                        pytest.fail("fetch A did not return the expected catalog")
                    raise _HandleInheritanceRaceError(
                        f"fetch B hit process-creation error 87: {error!r}"
                    ) from error
                pytest.fail(f"unexpected fetch failures: {failures!r}")

            assert json.loads(results["A"]) == expected
            assert json.loads(results["B"]) == expected
            assert manager.active_count == 0


def test_worker_scan_uses_one_saved_policy_and_exact_configuration_revision() -> None:
    with TemporaryDirectory() as temporary:
        base = Path(temporary)
        home = base / "home"
        home.mkdir()
        workspace = base / "workspace"
        source = workspace / "Fictional" / "Queue" / "source"
        target = workspace / "Fictional" / "Done" / "target"
        target.mkdir(parents=True)
        source.mkdir(parents=True)
        source.joinpath("spec.md").write_text(
            "# Source\nPackage ID: 11111111-1111-4111-8111-111111111111\nOwner Note: worker text\n"
            "Completion Prerequisite: 22222222-2222-4222-8222-222222222222\n",
            encoding="utf-8",
        )
        target.joinpath("spec.md").write_text(
            "# Target\nPackage ID: 22222222-2222-4222-8222-222222222222\n",
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home)}):
            state.setup(workspace)
            paths = state.state_paths()
            saved = state.save_configuration_owned(
                workspace,
                paths=paths,
                completed_stage_names=["Done"],
            )
            stdout = _Stdout()
            with patch.object(worker.sys, "stdout", stdout):
                assert worker._worker_main() == 0
        payload = json.loads(stdout.buffer.writes[0])
        assert set(payload) == {
            "catalog_digest", "configuration_revision", "discovery_diagnostics", "entries",
            "identity_coverage", "inventory", "program_coverage", "programs",
            "schema_version", "terminal_stages",
        }
        assert payload["schema_version"] == SCHEMA_VERSION
        assert payload["terminal_stages"] == ["Done"]
        assert all("board_visible" not in entry for entry in payload["entries"])
        assert parse_catalog(payload).as_dict() == payload
        assert payload["configuration_revision"] == saved.revision
        source_entry = next(
            item for item in payload["entries"] if item["package_id"] == "11111111-1111-4111-8111-111111111111"
        )
        assert source_entry["reported_fields"] == [{"name": "Owner Note", "value": "worker text"}]
        assert source_entry["relationship"]["prerequisites"] == [{
            "target_package_id": "22222222-2222-4222-8222-222222222222",
            "reason": "resolved",
        }]


def test_worker_reports_oversized_catalog_with_size_status() -> None:
    with TemporaryDirectory() as temporary:
        base = Path(temporary)
        home = base / "home"
        home.mkdir()
        workspace = base / "workspace"
        source = workspace / "Fictional" / "Queue" / "source"
        source.mkdir(parents=True)
        source.joinpath("spec.md").write_text(
            "# Source\nPackage ID: 11111111-1111-4111-8111-111111111111\n",
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home)}):
            state.setup(workspace)
            state.save_configuration_owned(
                workspace,
                paths=state.state_paths(),
                completed_stage_names=["Done"],
            )
            stdout = _Stdout()
            with patch.object(worker.sys, "stdout", stdout), patch.object(
                catalog, "MAX_OUTPUT_BYTES", 10
            ):
                assert worker._worker_main() == 8
        assert stdout.buffer.writes == []
        assert stdout.buffer.flush_count == 0


def test_partial_inherited_worker_objects_are_rejected_without_loading_config() -> None:
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        claim = NativeClaim(root / "recovery.lock")
        assert claim.acquire(blocking=False)
        loads = 0

        def load_configuration() -> state.Configuration:
            nonlocal loads
            loads += 1
            raise AssertionError("configuration must not load")

        try:
            with patch.object(worker.state, "load_configuration", side_effect=load_configuration):
                assert (
                    worker._worker_main(
                        recovery_fd=claim.fd,
                        recovery_path=claim.path,
                    )
                    == 4
                )
            assert loads == 0
        finally:
            claim.close()


def test_partial_native_handle_mapping_closes_received_object_before_config_load():
    with (
        patch.object(
            worker.NativeClaim,
            "receive_handle",
            side_effect=[41, OSError("invalid liveness handle")],
        ) as receive,
        patch.object(worker.os, "close") as close,
    ):
        assert (
            worker._receive_worker_inheritance(
                101,
                Path("recovery.lock"),
                202,
            )
            is None
        )

    assert receive.call_args_list[0].args == (101,)
    assert receive.call_args_list[0].kwargs == {}
    assert receive.call_args_list[1].args == (202,)
    assert receive.call_args_list[1].kwargs == {"read_only": True}
    close.assert_called_once_with(41)


@pytest.mark.skipif(
    os.name == "nt",
    reason="direct descriptor fixture is POSIX-only; native handle proof uses the shell path",
)
def test_parent_loss_terminates_a_scanning_desktop_worker_and_releases_recovery_claim():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = root / "home"
        home.mkdir()
        workspace = root / "workspace"
        workspace.mkdir()
        marker = root / "scan-started"
        with patch.object(state, "resolve_account_home", return_value=home):
            state.setup(workspace)
            paths = state.state_paths()
        claim = NativeClaim(paths.runtime_directory / "recovery.lock")
        assert claim.acquire(blocking=False)
        read_fd, write_fd = os.pipe()
        script = (
            "import os,sys,time\n"
            "from pathlib import Path\n"
            "from nyx import state,worker\n"
            "state.resolve_account_home=lambda: Path(os.environ['NYX_TEST_HOME'])\n"
            "marker=Path(sys.argv[4])\n"
            "def scan(*args,**kwargs):\n"
            "    marker.write_text('started')\n"
            "    time.sleep(30)\n"
            "    return 'late'\n"
            "worker.scan_catalog=scan\n"
            "raise SystemExit(worker._worker_main(recovery_fd=int(sys.argv[1]),\n"
            "    recovery_path=Path(sys.argv[2]), parent_liveness_fd=int(sys.argv[3])))\n"
        )
        environment = os.environ.copy()
        environment["NYX_TEST_HOME"] = str(home)
        child = subprocess.Popen(
            [sys.executable, "-c", script, str(claim.fd), str(claim.path), str(read_fd), str(marker)],
            cwd=Path(__file__).parents[1],
            env=environment,
            pass_fds=(claim.fd, read_fd),
        )
        try:
            deadline = time.monotonic() + 5
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert marker.exists()
            os.close(write_fd)
            write_fd = -1
            assert child.wait(timeout=5) == 7
            claim.close()
            assert NativeClaim.probe(claim.path) == "free"
        finally:
            if write_fd >= 0:
                os.close(write_fd)
            os.close(read_fd)
            claim.close()


_OBSERVER_THREAD_NAME = "nyx-worker-parent-observer"


def _observer_threads() -> list[threading.Thread]:
    return [
        thread
        for thread in threading.enumerate()
        if thread.name == _OBSERVER_THREAD_NAME and thread.is_alive()
    ]


def test_liveness_only_worker_observes_parent_before_one_configuration_load() -> None:
    with TemporaryDirectory() as temporary:
        configuration = state.Configuration(Path(temporary))
        read_fd, write_fd = os.pipe()
        stdout = _Stdout()
        observer_alive_at_load: list[bool] = []

        def load_configuration() -> state.Configuration:
            observer_alive_at_load.append(bool(_observer_threads()))
            return configuration

        assert _observer_threads() == []
        try:
            with (
                patch.object(
                    worker.NativeClaim,
                    "receive_handle",
                    side_effect=lambda fd, **_kwargs: os.dup(fd),
                ) as receive,
                patch.object(worker.state, "load_configuration", side_effect=load_configuration),
                patch.object(worker, "scan_catalog", return_value="exact bytes"),
                patch.object(worker.sys, "stdout", stdout),
            ):
                assert worker._worker_main(parent_liveness_fd=read_fd) == 0
        finally:
            os.close(write_fd)
            os.close(read_fd)

        assert stdout.buffer.writes == [b"exact bytes"]
        assert receive.call_count == 1
        assert receive.call_args.args == (read_fd,)
        assert receive.call_args.kwargs == {"read_only": True}
        assert observer_alive_at_load == [True]
        assert _observer_threads() == []


@pytest.mark.skipif(
    os.name == "nt",
    reason="direct descriptor fixture is POSIX-only; native handle proof uses the shell path",
)
def test_parent_loss_terminates_a_scanning_liveness_only_worker():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = root / "home"
        home.mkdir()
        workspace = root / "workspace"
        workspace.mkdir()
        marker = root / "scan-started"
        with patch.object(state, "resolve_account_home", return_value=home):
            state.setup(workspace)
        read_fd, write_fd = os.pipe()
        script = (
            "import os,sys,time\n"
            "from pathlib import Path\n"
            "from nyx import state,worker\n"
            "state.resolve_account_home=lambda: Path(os.environ['NYX_TEST_HOME'])\n"
            "marker=Path(sys.argv[1])\n"
            "def scan(*args,**kwargs):\n"
            "    marker.write_text('started')\n"
            "    time.sleep(30)\n"
            "    return 'late'\n"
            "worker.scan_catalog=scan\n"
            "raise SystemExit(worker.worker_entrypoint(sys.argv[2:]))\n"
        )
        environment = os.environ.copy()
        environment["NYX_TEST_HOME"] = str(home)
        child = subprocess.Popen(
            [sys.executable, "-c", script, str(marker), "--parent-liveness-fd", str(read_fd)],
            cwd=Path(__file__).parents[1],
            env=environment,
            pass_fds=(read_fd,),
        )
        try:
            deadline = time.monotonic() + 5
            while (
                not marker.exists()
                and child.poll() is None
                and time.monotonic() < deadline
            ):
                time.sleep(0.01)
            assert marker.exists(), child.poll()
            time.sleep(0.5)
            assert child.poll() is None
            os.close(write_fd)
            write_fd = -1
            assert child.wait(timeout=5) == 7
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            if write_fd >= 0:
                os.close(write_fd)
            os.close(read_fd)


@pytest.mark.parametrize(
    "present",
    [
        ("recovery_fd",),
        ("recovery_path",),
        ("recovery_fd", "parent_liveness_fd"),
        ("recovery_path", "parent_liveness_fd"),
    ],
    ids=["recovery-fd", "recovery-path", "recovery-fd-liveness", "recovery-path-liveness"],
)
def test_incomplete_claim_inheritance_is_rejected_without_observer_or_load(present) -> None:
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        claim = NativeClaim(root / "recovery.lock")
        assert claim.acquire(blocking=False)
        read_fd, write_fd = os.pipe()
        available = {
            "recovery_fd": claim.fd,
            "recovery_path": claim.path,
            "parent_liveness_fd": read_fd,
        }
        loads = 0
        original_start = worker._ParentLossObserver.start

        def load_configuration() -> state.Configuration:
            nonlocal loads
            loads += 1
            raise AssertionError("configuration must not load")

        try:
            with (
                patch.object(
                    worker.NativeClaim,
                    "receive_handle",
                    side_effect=lambda fd, **_kwargs: os.dup(fd),
                ),
                patch.object(
                    worker._ParentLossObserver,
                    "start",
                    autospec=True,
                    side_effect=original_start,
                ) as observer_start,
                patch.object(worker.state, "load_configuration", side_effect=load_configuration),
            ):
                arguments = {name: available[name] for name in present}
                assert worker._worker_main(**arguments) == 4
            assert loads == 0
            observer_start.assert_not_called()
            assert _observer_threads() == []
            assert claim.held
        finally:
            os.close(write_fd)
            os.close(read_fd)
            claim.close()


def test_manager_refuses_a_recovery_claim_without_parent_liveness() -> None:
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        claim = NativeClaim(root / "recovery.lock")
        assert claim.acquire(blocking=False)
        marker = root / "worker-started"
        manager = worker.CatalogWorkerManager(
            command_factory=lambda: [
                sys.executable,
                "-c",
                "import sys; from pathlib import Path; Path(sys.argv[1]).write_text('started')",
                str(marker),
            ],
            timeout=5,
            recovery_claim=claim,
        )
        try:
            with pytest.raises(worker.WorkerError) as error:
                manager.fetch_catalog()
            assert error.value.code == "producer_unavailable"
            assert manager.active_count == 0
            time.sleep(0.5)
            assert not marker.exists()
            assert claim.held
        finally:
            assert manager.close(time.monotonic() + 5)
            claim.close()


def _packaged_layout(tmp_path: Path, *, with_helper: bool) -> tuple[Path, Path]:
    application = tmp_path / "application"
    application.mkdir()
    executable = application / ("Nyx.exe" if os.name == "nt" else "Nyx")
    executable.write_text("", encoding="utf-8")
    helper_name = "NyxWorker.exe" if os.name == "nt" else "NyxWorker"
    helper = application / "NyxWorker" / helper_name
    if with_helper:
        helper.parent.mkdir()
        helper.write_text("", encoding="utf-8")
    return executable, helper


def test_packaged_application_selects_the_bundled_console_helper(tmp_path, monkeypatch):
    executable, helper = _packaged_layout(tmp_path, with_helper=True)
    monkeypatch.setattr(worker.sys, "frozen", True, raising=False)
    monkeypatch.setattr(worker.sys, "executable", str(executable))

    assert worker.bundled_worker_command() == [str(helper)]
    assert worker.default_worker_command() == [str(helper)]


def test_packaged_application_resolves_the_console_helper_from_the_launcher_path(
    tmp_path, monkeypatch
):
    executable, helper = _packaged_layout(tmp_path, with_helper=True)
    missing = tmp_path / "relocated" / "python"
    monkeypatch.setattr(worker.sys, "frozen", True, raising=False)
    monkeypatch.setattr(worker.sys, "executable", str(missing))
    monkeypatch.setattr(worker.sys, "argv", [str(executable), *worker.sys.argv[1:]])

    assert not missing.exists()
    assert worker.bundled_worker_command() == [str(helper)]


def test_packaged_application_without_helper_fails_closed_instead_of_reentering_gui(
    tmp_path, monkeypatch
):
    executable, _ = _packaged_layout(tmp_path, with_helper=False)
    monkeypatch.setattr(worker.sys, "frozen", True, raising=False)
    monkeypatch.setattr(worker.sys, "executable", str(executable))

    assert worker.bundled_worker_command() is None
    with pytest.raises(worker.WorkerError) as error:
        worker.default_worker_command()
    assert error.value.code == "producer_unavailable"


def test_source_application_keeps_the_module_worker_entry(tmp_path, monkeypatch):
    monkeypatch.delattr(worker.sys, "frozen", raising=False)
    assert worker.bundled_worker_command() is None
    assert worker.default_worker_command() == [
        worker.sys.executable,
        "-P",
        "-m",
        "nyx.worker",
    ]


def _installed_package_root(tmp_path: Path, name: str = "installed-root") -> Path:
    """Create a tree that can stand in for the package this module loaded."""

    root = (tmp_path / name).resolve()
    (root / "nyx").mkdir(parents=True)
    return root


def _patch_installation(
    monkeypatch,
    root: Path,
    *,
    module_file: Path | None = None,
    site_directories: tuple[str, ...] = (),
    user_site: str | None = None,
    user_site_enabled: bool = True,
    no_user_site: bool = False,
) -> None:
    """Report ``root`` as where this module loaded and the listed site folders."""

    user_site_directory = str(root / "user-site") if user_site is None else user_site
    monkeypatch.setattr(
        worker,
        "__file__",
        str(root / "nyx" / "worker.py" if module_file is None else module_file),
    )
    monkeypatch.setattr(
        worker,
        "site",
        SimpleNamespace(
            getsitepackages=lambda: list(site_directories),
            getusersitepackages=lambda: user_site_directory,
            ENABLE_USER_SITE=user_site_enabled,
        ),
    )
    monkeypatch.setattr(
        worker,
        "sys",
        SimpleNamespace(
            flags=SimpleNamespace(no_user_site=no_user_site),
            executable=sys.executable,
        ),
    )


def test_source_child_environment_inherits_for_a_packaged_application(tmp_path, monkeypatch):
    root = _installed_package_root(tmp_path, name=f"root{os.pathsep}name")
    _patch_installation(monkeypatch, root)
    monkeypatch.setenv("PYTHONPATH", "inherited-entry")
    monkeypatch.setattr(worker, "_is_packaged_application", lambda: True)

    assert worker.source_child_environment() is None


@pytest.mark.parametrize("spelling", ["site-entry", "module-location"])
def test_source_child_environment_inherits_an_equivalent_site_path(
    tmp_path, monkeypatch, spelling
):
    root = _installed_package_root(tmp_path)
    (root / "extra").mkdir()
    indirect = str(root / "extra" / "..")
    if spelling == "site-entry":
        site_directories = (indirect,)
        module_file = None
    else:
        site_directories = (str(root),)
        module_file = Path(indirect) / "nyx" / "worker.py"
    _patch_installation(
        monkeypatch,
        root,
        module_file=module_file,
        site_directories=site_directories,
    )
    monkeypatch.delenv("PYTHONPATH", raising=False)

    assert worker.source_child_environment() is None


def test_source_child_environment_inherits_an_installed_location_with_the_separator(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path, name=f"root{os.pathsep}name")
    _patch_installation(monkeypatch, root, site_directories=(str(root),))
    monkeypatch.setenv("PYTHONPATH", "")

    assert worker.source_child_environment() is None


def test_source_child_environment_consults_the_user_site_only_when_it_is_enabled(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path, name="user-site")
    monkeypatch.delenv("PYTHONPATH", raising=False)
    _patch_installation(monkeypatch, root, user_site=str(root), user_site_enabled=True)
    assert worker.source_child_environment() is None

    _patch_installation(monkeypatch, root, user_site=str(root), user_site_enabled=False)
    assert worker.source_child_environment() == {**os.environ, "PYTHONPATH": str(root)}


def test_source_child_environment_prepends_at_a_site_directory_with_an_import_path(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path, name="site-packages")
    _patch_installation(monkeypatch, root, site_directories=(str(root),))
    monkeypatch.setenv("PYTHONPATH", "vendor")

    assert worker.source_child_environment() == {
        **os.environ,
        "PYTHONPATH": str(root) + os.pathsep + "vendor",
    }


def test_source_child_environment_prepends_when_user_site_packages_are_disabled(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path, name="site-packages")
    _patch_installation(monkeypatch, root, site_directories=(str(root),), no_user_site=True)
    monkeypatch.delenv("PYTHONPATH", raising=False)

    assert worker.source_child_environment() == {**os.environ, "PYTHONPATH": str(root)}


def test_source_child_environment_prepends_the_package_directory_for_a_source_run(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _patch_installation(monkeypatch, root)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.chdir(elsewhere)
    before = dict(os.environ)

    environment = worker.source_child_environment()

    assert environment == {**before, "PYTHONPATH": str(root)}
    assert environment is not os.environ
    assert dict(os.environ) == before


def test_source_child_environment_replaces_an_empty_import_path(tmp_path, monkeypatch):
    root = _installed_package_root(tmp_path)
    _patch_installation(monkeypatch, root)
    monkeypatch.setenv("PYTHONPATH", "")

    environment = worker.source_child_environment()

    assert environment is not None
    assert environment["PYTHONPATH"] == str(root)


def test_source_child_environment_keeps_inherited_entries_after_the_directory(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path)
    inherited = os.pathsep.join([str(tmp_path / "vendor"), "relative-entry"])
    _patch_installation(monkeypatch, root)
    monkeypatch.setenv("PYTHONPATH", inherited)

    assert worker.source_child_environment() == {
        **os.environ,
        "PYTHONPATH": str(root) + os.pathsep + inherited,
    }


def test_source_child_environment_prepends_even_when_the_first_entry_is_the_directory(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path)
    _patch_installation(monkeypatch, root)
    monkeypatch.setenv("PYTHONPATH", str(root))

    assert worker.source_child_environment() == {
        **os.environ,
        "PYTHONPATH": str(root) + os.pathsep + str(root),
    }


def test_source_child_environment_prepends_before_a_relative_first_entry(tmp_path, monkeypatch):
    root = _installed_package_root(tmp_path)
    _patch_installation(monkeypatch, root)
    monkeypatch.chdir(root)
    monkeypatch.setenv("PYTHONPATH", ".")

    environment = worker.source_child_environment()

    assert environment == {**os.environ, "PYTHONPATH": str(root) + os.pathsep + "."}
    assert os.path.realpath(".") == str(root)


def test_source_child_environment_refuses_a_source_directory_with_the_separator(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path, name=f"root{os.pathsep}name")
    _patch_installation(monkeypatch, root)
    monkeypatch.delenv("PYTHONPATH", raising=False)

    with pytest.raises(worker.WorkerError) as error:
        worker.source_child_environment()

    assert error.value.code == "producer_unavailable"


def test_source_child_environment_needs_no_platform_specific_path_object(tmp_path, monkeypatch):
    root = _installed_package_root(tmp_path)
    _patch_installation(monkeypatch, root)
    monkeypatch.delenv("PYTHONPATH", raising=False)

    with patch.object(worker.os, "name", "nt"):
        environment = worker.source_child_environment()

    assert environment == {**os.environ, "PYTHONPATH": str(root)}


class _EmptyWorkerPipe:
    """A spawned child's pipe that is already at end of file."""

    def read(self, size: int = -1) -> bytes:
        return b""

    def close(self) -> None:
        pass


def _recording_popen(records: list[tuple[list[str], dict[str, object]]]):
    """Build a ``Popen`` stand-in that records one spawn and exits cleanly."""

    class _RecordingProcess:
        def __init__(self, arguments, **keywords) -> None:
            records.append((list(arguments), dict(keywords)))
            self.stdout = _EmptyWorkerPipe()
            self.stderr = _EmptyWorkerPipe()
            self.returncode = 0

        def poll(self) -> int:
            return 0

        def wait(self, timeout: float | None = None) -> int:
            return 0

        def terminate(self) -> None:
            pass

    return _RecordingProcess


def test_default_worker_spawn_carries_the_launching_package_on_its_import_path(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path)
    _patch_installation(monkeypatch, root)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    records: list[tuple[list[str], dict[str, object]]] = []
    manager = worker.CatalogWorkerManager()
    try:
        with patch.object(worker.subprocess, "Popen", _recording_popen(records)):
            assert manager.fetch_catalog() == b""
    finally:
        # A completed fetch hands its child to manager-owned cleanup that runs
        # after the request returns, so emptiness is asserted where the manager
        # guarantees it instead of racing the reaping thread.
        assert manager.close(time.monotonic() + 5)
    assert manager.active_count == 0

    assert len(records) == 1
    command, options = records[0]
    assert command == [sys.executable, "-P", "-m", "nyx.worker"]
    environment = options["env"]
    assert environment["PYTHONPATH"] == str(root)
    assert {
        key: value for key, value in environment.items() if key != "PYTHONPATH"
    } == {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}


def test_default_worker_spawn_inherits_the_environment_from_a_site_installation(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path, name="site-packages")
    _patch_installation(monkeypatch, root, site_directories=(str(root),))
    monkeypatch.delenv("PYTHONPATH", raising=False)
    records: list[tuple[list[str], dict[str, object]]] = []
    manager = worker.CatalogWorkerManager()
    try:
        with patch.object(worker.subprocess, "Popen", _recording_popen(records)):
            assert manager.fetch_catalog() == b""
    finally:
        assert manager.close(time.monotonic() + 5)

    assert worker.source_child_environment() is None
    assert len(records) == 1
    command, options = records[0]
    assert command == [sys.executable, "-P", "-m", "nyx.worker"]
    assert options.get("env") is None


def test_injected_worker_command_keeps_the_inherited_environment(tmp_path, monkeypatch):
    root = _installed_package_root(tmp_path)
    _patch_installation(monkeypatch, root)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    factory_command = [sys.executable, "-c", "pass"]
    records: list[tuple[list[str], dict[str, object]]] = []
    manager = worker.CatalogWorkerManager(command_factory=lambda: factory_command)
    try:
        with patch.object(worker.subprocess, "Popen", _recording_popen(records)):
            assert manager.fetch_catalog() == b""
    finally:
        assert manager.close(time.monotonic() + 5)

    assert worker.source_child_environment() is not None
    assert len(records) == 1
    command, options = records[0]
    assert command == factory_command
    assert options.get("env") is None


def test_default_worker_spawn_is_refused_before_starting_for_a_separator_root(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path, name=f"root{os.pathsep}name")
    _patch_installation(monkeypatch, root)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    records: list[tuple[list[str], dict[str, object]]] = []
    manager = worker.CatalogWorkerManager()
    try:
        with patch.object(worker.subprocess, "Popen", _recording_popen(records)):
            with pytest.raises(worker.WorkerError) as error:
                manager.fetch_catalog()
        assert error.value.code == "producer_unavailable"
        # The refused spawn registers no child and starts no cleanup thread, so
        # its reservation is already released where the error surfaces.
        assert manager.active_count == 0
    finally:
        assert manager.close(time.monotonic() + 5)
    assert records == []


def test_default_worker_spawn_refuses_a_separator_root_on_the_windows_branch(
    tmp_path, monkeypatch
):
    root = _installed_package_root(tmp_path, name=f"root{os.pathsep}name")
    _patch_installation(monkeypatch, root)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    records: list[tuple[list[str], dict[str, object]]] = []
    manager = worker.CatalogWorkerManager()
    try:
        # The reported platform selects the native handle cleanup, which must
        # stay well defined when the refused spawn raises before any transfer.
        with patch.object(worker.os, "name", "nt"), patch.object(
            worker.subprocess, "Popen", _recording_popen(records)
        ):
            with pytest.raises(worker.WorkerError) as error:
                manager.fetch_catalog()
        assert error.value.code == "producer_unavailable"
        assert manager.active_count == 0
    finally:
        assert manager.close(time.monotonic() + 5)
    assert records == []


def test_console_helper_entry_emits_the_same_exact_bytes_as_the_module_entry():
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        home = root / "home"
        home.mkdir()
        workspace = root / "workspace"
        workspace.mkdir()
        environment = {"HOME": str(home), "USERPROFILE": str(home)}
        with patch.dict(os.environ, environment):
            state.setup(workspace)
        module_entry = subprocess.run(
            [sys.executable, "-m", "nyx.worker"],
            cwd=Path(__file__).parents[1],
            env={**os.environ, **environment},
            capture_output=True,
        )
        helper_entry = subprocess.run(
            [sys.executable, "-m", "nyx.desktop_worker"],
            cwd=Path(__file__).parents[1],
            env={**os.environ, **environment},
            capture_output=True,
        )

    assert module_entry.returncode == 0, module_entry.stderr
    assert helper_entry.returncode == 0, helper_entry.stderr
    assert helper_entry.stdout == module_entry.stdout
    assert helper_entry.stdout.decode("utf-8")


def _configured_state(tmp_path: Path, monkeypatch, *, pythonpath: str | None = None):
    """Configure Nyx under a fresh home with one catalog entry."""

    home = tmp_path / "home"
    home.mkdir()
    workspace = tmp_path / "workspace"
    package = workspace / "Fictional" / "Queue" / "sample"
    package.mkdir(parents=True)
    package.joinpath("spec.md").write_text("# Sample catalog entry\n", encoding="utf-8")
    install_proof_environment(monkeypatch, home, pythonpath=pythonpath)
    state.setup(workspace)
    return state.state_paths()


def _fetch_and_close(manager: worker.CatalogWorkerManager) -> dict[str, object]:
    try:
        payload = json.loads(manager.fetch_catalog())
    finally:
        assert manager.close(time.monotonic() + 5)
    return payload


def test_worker_in_its_state_directory_ignores_shadow_modules_planted_there(
    tmp_path, monkeypatch
):
    paths = _configured_state(tmp_path, monkeypatch)
    marker = tmp_path / "shadow-imports.log"
    plant_shadow(paths.state_directory, marker)
    assert "PYTHONPATH" not in os.environ

    payload = _fetch_and_close(
        worker.CatalogWorkerManager(working_directory=paths.state_directory, timeout=15)
    )

    assert payload["schema_version"] == SCHEMA_VERSION
    assert parse_catalog(payload).as_dict() == payload
    assert [entry["package_path"] for entry in payload["entries"]] == [
        "Fictional/Queue/sample"
    ]
    assert shadow_imports(marker) == []


def test_worker_runs_in_its_state_directory_instead_of_the_launch_directory(
    tmp_path, monkeypatch
):
    paths = _configured_state(tmp_path, monkeypatch, pythonpath=".")
    launch = tmp_path / "launch"
    launch.mkdir()
    marker = tmp_path / "shadow-imports.log"
    plant_shadow(launch, marker)
    monkeypatch.chdir(launch)
    assert Path.cwd() == launch.resolve()
    assert os.environ["PYTHONPATH"] == "."

    payload = _fetch_and_close(
        worker.CatalogWorkerManager(working_directory=paths.state_directory, timeout=15)
    )

    assert payload["schema_version"] == SCHEMA_VERSION
    assert parse_catalog(payload).as_dict() == payload
    assert shadow_imports(marker) == []


def test_missing_worker_directory_fails_without_falling_back_to_the_launch_directory(
    tmp_path, monkeypatch
):
    _configured_state(tmp_path, monkeypatch, pythonpath=".")
    launch = tmp_path / "launch"
    launch.mkdir()
    marker = tmp_path / "shadow-imports.log"
    plant_shadow(launch, marker)
    monkeypatch.chdir(launch)
    missing = tmp_path / "missing-state-directory"
    manager = worker.CatalogWorkerManager(working_directory=missing, timeout=15)

    try:
        with pytest.raises(OSError):
            manager.fetch_catalog()
        assert manager.active_count == 0
    finally:
        assert manager.close(time.monotonic() + 5)
    assert not missing.exists()
    assert shadow_imports(marker) == []


def test_worker_inherits_the_import_root_of_the_process_that_started_it(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    workspace = tmp_path / "workspace"
    package = workspace / "Fictional" / "Queue" / "sample"
    package.mkdir(parents=True)
    package.joinpath("spec.md").write_text("# Sample catalog entry\n", encoding="utf-8")
    install_proof_environment(monkeypatch, home)
    state.setup(workspace)
    paths = state.state_paths()
    launch = tmp_path / "launch"
    launch.mkdir()
    marker = tmp_path / "marked-copy.log"
    copy_root = plant_marked_copy(tmp_path / "marked-copy", marker)
    payload_path = tmp_path / "worker-catalog.json"
    script = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from nyx import worker\n"
        "manager = worker.CatalogWorkerManager(working_directory=Path(sys.argv[2]))\n"
        "try:\n"
        "    payload = manager.fetch_catalog()\n"
        "finally:\n"
        "    manager.close(time.monotonic() + 15)\n"
        "Path(sys.argv[3]).write_bytes(payload)\n"
    )

    completed = subprocess.run(
        [
            sys.executable,
            "-P",
            "-c",
            script,
            str(copy_root),
            str(paths.state_directory),
            str(payload_path),
        ],
        cwd=launch,
        env=proof_environment(home),
        capture_output=True,
        timeout=120,
    )

    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    payload = json.loads(payload_path.read_bytes())
    assert payload["schema_version"] == SCHEMA_VERSION
    assert [entry["package_path"] for entry in payload["entries"]] == [
        "Fictional/Queue/sample"
    ]
    records = marked_copy_imports(marker)
    launchers = [directory for argv, directory in records if "nyx.worker" not in argv]
    workers = [directory for argv, directory in records if "nyx.worker" in argv]
    assert [directory.resolve() for directory in launchers] == [copy_root]
    assert [directory.resolve() for directory in workers] == [copy_root]


_NO_WINDOW = 0x08000000
_DETACHED = 0x00000008


def _fetch_recorded_spawns(
    monkeypatch, tmp_path: Path, *, packaged: bool, reported_name: str | None
) -> list[tuple[str, list[str], dict[str, object]]]:
    """Fetch both kinds through a recording ``Popen`` and return each spawn.

    ``reported_name`` patches the platform ``os.name`` the worker reads; ``None``
    leaves the host's own branch in place.
    """

    if packaged:
        helper_name = "NyxWorker.exe" if (reported_name or os.name) == "nt" else "NyxWorker"
        staged = tmp_path / "staged"
        (staged / "NyxWorker").mkdir(parents=True)
        (staged / "NyxWorker" / helper_name).write_text("", encoding="utf-8")
        monkeypatch.setattr(worker, "_is_packaged_application", lambda: True)
        monkeypatch.setattr(worker, "_packaged_executable_roots", lambda: (staged,))
    else:
        root = _installed_package_root(tmp_path)
        _patch_installation(monkeypatch, root)
        monkeypatch.delenv("PYTHONPATH", raising=False)
    records: list[tuple[list[str], dict[str, object]]] = []
    spawns: list[tuple[str, list[str], dict[str, object]]] = []
    manager = worker.CatalogWorkerManager()
    try:
        with contextlib.ExitStack() as stack:
            if reported_name is not None:
                stack.enter_context(patch.object(worker.os, "name", reported_name))
            stack.enter_context(
                patch.object(worker.subprocess, "Popen", _recording_popen(records))
            )
            for kind, fetch in (
                (worker.CATALOG_KIND, manager.fetch_catalog),
                (worker.CHECKOUTS_KIND, lambda: manager.fetch_checkouts(network=False)),
            ):
                fetch()
                assert len(records) == len(spawns) + 1
                spawns.append((kind, *records[-1]))
    finally:
        assert manager.close(time.monotonic() + 5)
    return spawns


@pytest.mark.parametrize("packaged", [False, True], ids=["source", "packaged"])
def test_windows_workers_start_with_a_windowless_console_for_both_kinds(
    tmp_path, monkeypatch, packaged
):
    spawns = _fetch_recorded_spawns(
        monkeypatch, tmp_path, packaged=packaged, reported_name="nt"
    )

    assert [kind for kind, _, _ in spawns] == [worker.CATALOG_KIND, worker.CHECKOUTS_KIND]
    for kind, command, options in spawns:
        flags = options["creationflags"]
        assert flags & _NO_WINDOW, kind
        assert not flags & _DETACHED, kind
        assert "startupinfo" not in options
        assert "start_new_session" not in options
        assert options["close_fds"] is True
        if packaged:
            assert command[0].endswith("NyxWorker.exe")
        else:
            assert command[:3] == [sys.executable, "-P", "-m"]


@pytest.mark.parametrize("packaged", [False, True], ids=["source", "packaged"])
def test_host_workers_pass_only_the_host_spawn_keywords(tmp_path, monkeypatch, packaged):
    spawns = _fetch_recorded_spawns(monkeypatch, tmp_path, packaged=packaged, reported_name=None)

    for kind, command, options in spawns:
        if os.name == "nt":
            assert options["creationflags"] & _NO_WINDOW
            assert not options["creationflags"] & _DETACHED
        else:
            assert "creationflags" not in options
            assert "startupinfo" not in options
            assert options.get("start_new_session", False) is (kind == worker.CHECKOUTS_KIND)
