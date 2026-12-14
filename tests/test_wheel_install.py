"""Verify behavior from one built wheel when the source checkout is unavailable."""

from __future__ import annotations

import http.client
import io
import json
import os
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from conftest import skip_if_service_port_is_held
from launch_shadow import plant_shadow, shadow_imports

REPOSITORY_ROOT = Path(__file__).parents[1].resolve()
EXPECTED_MODULES = {
    "nyx/__init__.py",
    "nyx/app_runtime.py",
    "nyx/catalog.py",
    "nyx/checkout_join.py",
    "nyx/checkouts.py",
    "nyx/cli.py",
    "nyx/key_graph.py",
    "nyx/models.py",
    "nyx/_native_claim.py",
    "nyx/desktop.py",
    "nyx/desktop_worker.py",
    "nyx/runtime.py",
    "nyx/server.py",
    "nyx/state.py",
    "nyx/worker.py",
}
EXPECTED_ASSETS = {
    "nyx/static/index.html",
    "nyx/static/app.js",
    "nyx/static/style.css",
    "nyx/static/theme.js",
    "nyx/static/d10-diamond.svg",
    "nyx/static/Anta-Regular.ttf",
    "nyx/static/Anta-OFL.txt",
}


def _prohibited_sequences() -> tuple[bytes, ...]:
    return (
        b"".join((b"v", bytes((50,)))),
        b" ".join((b"survives", b"migration")),
        b"_".join((b"viewer", b"migration")),
    )


def _assert_packaged_wording_clean(archive: zipfile.ZipFile) -> None:
    for name in archive.namelist():
        if not (
            name.startswith("nyx/")
            and (name.endswith(".py") or name.startswith("nyx/static/"))
        ):
            continue
        payload = archive.read(name).lower()
        for sequence in _prohibited_sequences():
            assert sequence not in payload, f"{name} contains forbidden bytes {sequence!r}"


def _wheel_path() -> Path:
    wheels = sorted((REPOSITORY_ROOT / "dist").glob("*.whl"))
    if not wheels:
        pytest.skip("the installed-wheel lane runs after the wheel-build step")
    assert len(wheels) == 1
    return wheels[0]


def _venv_executable(venv: Path, name: str) -> Path:
    directory = venv / ("Scripts" if os.name == "nt" else "bin")
    candidates = [directory / name]
    if os.name == "nt" and not name.endswith(".exe"):
        candidates.insert(0, directory / f"{name}.exe")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise AssertionError(f"virtual environment executable is missing: {candidates}")


def _installed_environment(home: Path) -> dict[str, str]:
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYTHONPATH", "PYTHONHOME"}
    }
    environment["HOME"] = str(home)
    environment["USERPROFILE"] = str(home)
    return environment


def _desktop_host() -> bool:
    """Match the production desktop selection for the installed console."""

    return os.name == "nt" or sys.platform == "darwin"


def _run_installed_console(
    console: Path, arguments: list[str], *, root: Path, home: Path
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(console), *arguments],
        cwd=root,
        env=_installed_environment(home),
        check=False,
        capture_output=True,
        text=True,
    )


def _native_claim_probe(interpreter: Path, claim: Path, *, root: Path, home: Path) -> str:
    probe = textwrap.dedent(
        """
        import sys
        from pathlib import Path
        from nyx._native_claim import NativeClaim

        claim = NativeClaim(Path(sys.argv[1]))
        print("busy" if not claim.acquire(create=False, blocking=False) else "free")
        claim.close()
        """
    )
    result = subprocess.run(
        [str(interpreter), "-c", probe, str(claim)],
        cwd=root,
        env=_installed_environment(home),
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_venv_executable_selects_windows_scripts_and_exe(tmp_path, monkeypatch):
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    python = scripts / "python.exe"
    console = scripts / "nyx.exe"
    python.touch()
    console.touch()
    monkeypatch.setattr(os, "name", "nt")

    assert _venv_executable(tmp_path, "python") == python
    assert _venv_executable(tmp_path, "nyx") == console


def test_wheel_contains_every_module_and_frontend_asset():
    wheel = _wheel_path()
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    assert EXPECTED_MODULES <= names
    assert EXPECTED_ASSETS <= names


def test_wheel_metadata_declares_the_mit_license():
    wheel = _wheel_path()
    with zipfile.ZipFile(wheel) as archive:
        metadata_names = [
            name for name in archive.namelist() if name.endswith(".dist-info/METADATA")
        ]
        assert len(metadata_names) == 1
        metadata = archive.read(metadata_names[0]).decode("utf-8")
    assert "License-Expression: MIT" in metadata.splitlines()


def test_wheel_ships_the_license_text_in_dist_info():
    wheel = _wheel_path()
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
    assert any(name.endswith(".dist-info/licenses/LICENSE") for name in names), (
        "the wheel does not carry the root LICENSE under dist-info/licenses/"
    )


@pytest.mark.parametrize(
    "sequence", _prohibited_sequences(), ids=lambda sequence: sequence.decode("ascii")
)
def test_wheel_audit_rejects_each_prohibited_sequence(sequence: bytes):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("nyx/models.py", b"# " + sequence.upper())
    stream.seek(0)
    with zipfile.ZipFile(stream) as archive:
        with pytest.raises(AssertionError, match="forbidden bytes"):
            _assert_packaged_wording_clean(archive)


def test_built_wheel_python_and_static_members_have_current_terms():
    wheel = _wheel_path()
    with zipfile.ZipFile(wheel) as archive:
        _assert_packaged_wording_clean(archive)


@pytest.mark.skipif(
    _desktop_host(),
    reason="the desktop hosts replace the detached console lifecycle with artifact proof",
)
def test_installed_wheel_serves_api_and_real_browser_behavior_without_checkout_imports():
    wheel = _wheel_path()
    skip_if_service_port_is_held()
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        venv = root / "venv"
        subprocess.run(
            [sys.executable, "-m", "venv", str(venv)],
            check=True,
        )
        interpreter = _venv_executable(venv, "python")
        subprocess.run(
            [str(interpreter), "-m", "pip", "install", "--no-deps", str(wheel)],
            check=True,
            capture_output=True,
            text=True,
        )
        console = _venv_executable(venv, "nyx")
        home = root / "home"
        home.mkdir()
        specification_root = root / "specifications"
        package = specification_root / "Fictional" / "Queue" / "installed-demo"
        package.mkdir(parents=True)
        package.joinpath("spec.md").write_text(
            "# Installed catalog entry\nStatus: approved\nClosure: approved\n",
            encoding="utf-8",
        )
        provenance = subprocess.run(
            [
                str(interpreter),
                "-c",
                "import nyx, nyx.app_runtime; print(nyx.__file__); print(nyx.app_runtime.__file__)",
            ],
            cwd=root,
            env=_installed_environment(home),
            check=False,
            capture_output=True,
            text=True,
        )
        assert provenance.returncode == 0, provenance.stderr
        provenance_lines = provenance.stdout.splitlines()
        assert len(provenance_lines) == 2
        installed_module = Path(provenance_lines[0]).resolve()
        installed_app_runtime = Path(provenance_lines[1]).resolve()
        assert installed_module.is_relative_to(venv.resolve())
        assert not installed_module.is_relative_to(REPOSITORY_ROOT)
        assert installed_app_runtime.is_relative_to(venv.resolve())
        assert not installed_app_runtime.is_relative_to(REPOSITORY_ROOT)

        setup = _run_installed_console(
            console, ["--setup", str(specification_root)], root=root, home=home
        )
        assert setup.returncode == 0, setup.stderr
        assert setup.stdout.strip() == f"configured {specification_root.resolve()}"
        instance_file = home / ".nyx" / "runtime" / "instance.json"
        claim_file = home / ".nyx" / "runtime" / "lease.lock"
        launcher_code = textwrap.dedent(
            """
            import json
            import subprocess
            import sys

            result = subprocess.run([sys.argv[1]], capture_output=True, text=True, check=False)
            print(
                json.dumps({
                    "returncode": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                }),
                flush=True,
            )
            sys.stdin.buffer.read()
            """
        )
        launcher_kwargs: dict[str, object] = {
            "cwd": root,
            "env": _installed_environment(home),
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
        }
        if os.name == "nt":
            launcher_kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
        else:
            launcher_kwargs["start_new_session"] = True
        launcher = subprocess.Popen(
            [str(interpreter), "-c", launcher_code, str(console)], **launcher_kwargs
        )
        try:
            assert launcher.stdout is not None
            line = launcher.stdout.readline()
            assert line, launcher.stderr.read() if launcher.stderr is not None else ""
            launcher_result = json.loads(line)
            assert launcher_result == {
                "returncode": 0,
                "stdout": "http://127.0.0.1:8765/\n",
                "stderr": "",
            }
        finally:
            launcher.terminate()
            launcher.wait(timeout=10)

        first_instance = json.loads(instance_file.read_text(encoding="utf-8"))
        assert first_instance["url"] == "http://127.0.0.1:8765/"
        running = _run_installed_console(console, ["--status"], root=root, home=home)
        assert running.returncode == 0, running.stderr
        assert running.stdout.splitlines() == [
            "Configuration: configured",
            f'Workspace: {json.dumps(str(specification_root.resolve()))}',
            "Runtime: running",
            'URL: "http://127.0.0.1:8765/"',
        ]
        assert _native_claim_probe(interpreter, claim_file, root=root, home=home) == "busy"
        connection = http.client.HTTPConnection("127.0.0.1", 8765, timeout=5)
        connection.request("GET", "/api/catalog", headers={"Host": "127.0.0.1:8765"})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        assert response.status == 200
        payload = json.loads(body)
        assert [entry["package_path"] for entry in payload["entries"]] == [
            "Fictional/Queue/installed-demo"
        ]

        reused = _run_installed_console(console, [], root=root, home=home)
        assert reused.returncode == 0, reused.stderr
        assert reused.stdout.strip() == "http://127.0.0.1:8765/"
        assert json.loads(instance_file.read_text(encoding="utf-8"))["instance_id"] == (
            first_instance["instance_id"]
        )
        stopped = _run_installed_console(console, ["--stop"], root=root, home=home)
        assert stopped.returncode == 0, stopped.stderr
        assert stopped.stdout.strip() == "stopped"
        assert not instance_file.exists()
        assert _native_claim_probe(interpreter, claim_file, root=root, home=home) == "free"
        after_stop = _run_installed_console(console, ["--status"], root=root, home=home)
        assert after_stop.returncode == 0, after_stop.stderr
        assert after_stop.stdout.splitlines() == [
            "Configuration: configured",
            f'Workspace: {json.dumps(str(specification_root.resolve()))}',
            "Runtime: not running",
        ]
        rejection = subprocess.run(
            [
                str(interpreter),
                "-c",
                textwrap.dedent(
                    """
                    import http.client
                    import json
                    import threading
                    from nyx.models import SCHEMA_VERSION, canonical_digest
                    from nyx.server import create_server

                    baseline = {
                        "schema_version": SCHEMA_VERSION,
                        "configuration_revision": None,
                        "inventory": {
                            "projects": [{"name": "Fictional", "availability": "complete"}],
                            "stages": [],
                        },
                        "terminal_stages": [],
                        "identity_coverage": {"state": "complete", "diagnostics": []},
                        "program_coverage": {"state": "complete", "diagnostics": []},
                        "discovery_diagnostics": [],
                        "entries": [],
                        "programs": [],
                    }
                    malformed = []
                    legacy = json.loads(json.dumps(baseline))
                    legacy["schema_version"] = 3
                    legacy["catalog_digest"] = canonical_digest(legacy)
                    malformed.append(legacy)
                    schema_four = json.loads(json.dumps(baseline))
                    schema_four["schema_version"] = 4
                    schema_four["catalog_digest"] = canonical_digest(schema_four)
                    malformed.append(schema_four)
                    revision = json.loads(json.dumps(baseline))
                    revision["configuration_revision"] = []
                    revision["catalog_digest"] = canonical_digest(revision)
                    malformed.append(revision)
                    duplicate = json.loads(json.dumps(baseline))
                    duplicate["inventory"]["projects"].append(
                        dict(duplicate["inventory"]["projects"][0])
                    )
                    duplicate["catalog_digest"] = canonical_digest(duplicate)
                    malformed.append(duplicate)

                    for value in malformed:
                        service = create_server(lambda value=value: value, port=0)
                        thread = threading.Thread(target=service.serve_forever)
                        thread.start()
                        try:
                            connection = http.client.HTTPConnection(
                                "127.0.0.1", service.server_port, timeout=5
                            )
                            connection.request(
                                "GET",
                                "/api/catalog",
                                headers={"Host": f"127.0.0.1:{service.server_port}"},
                            )
                            response = connection.getresponse()
                            body = response.read()
                            connection.close()
                            assert response.status == 502
                            assert json.loads(body) == {"error": "producer_protocol_error"}
                        finally:
                            service.shutdown()
                            thread.join(timeout=5)
                            service.server_close()
                    """
                ),
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=root,
            env=_installed_environment(home),
        )
        assert rejection.returncode == 0, rejection.stderr
        probe = root / "probe.py"
        probe.write_text(
            textwrap.dedent(
                """
                import http.client
                import json
                import threading
                import sys
                from nyx.models import SCHEMA_VERSION, canonical_digest
                from nyx.server import create_server

                entry = {
                    "package_id": "123e4567-e89b-42d3-a456-426614174000",
                    "package_path": "Fictional/Queue/installed-demo",
                    "project": "Fictional",
                    "stage": "Queue",
                    "declared": {
                        "title": "Installed catalog entry",
                        "target_project": "Fictional",
                        "status": "ready",
                    },
                    "relationship": {
                        "prerequisites": [
                            {
                                "target_package_id": "123e4567-e89b-42d3-a456-426614174099",
                                "reason": "unresolved",
                            }
                        ],
                        "program": {
                            "program_id": None,
                            "title": None,
                            "resolution": "not_declared",
                        },
                    },
                    "reported_fields": [],
                }
                catalog = {
                    "schema_version": SCHEMA_VERSION,
                    "configuration_revision": None,
                    "inventory": {
                        "projects": [{"name": "Fictional", "availability": "complete"}],
                        "stages": [
                            {"project": "Fictional", "stage": "Queue", "availability": "complete"},
                            {
                                "project": "Fictional",
                                "stage": "Under_Development",
                                "availability": "complete",
                            },
                        ],
                    },
                    "terminal_stages": [],
                    "identity_coverage": {"state": "complete", "diagnostics": []},
                    "program_coverage": {"state": "complete", "diagnostics": []},
                    "discovery_diagnostics": [],
                    "entries": [entry],
                    "programs": [],
                }
                catalog["catalog_digest"] = canonical_digest(catalog)
                service = create_server(lambda: catalog, port=0)
                thread = threading.Thread(target=service.serve_forever)
                thread.start()
                print(json.dumps({"module": __import__("nyx").__file__, "port": service.server_port}), flush=True)
                try:
                    sys.stdin.readline()
                finally:
                    service.shutdown()
                    thread.join(timeout=5)
                    service.server_close()
                """
            ),
            encoding="utf-8",
        )
        environment = _installed_environment(home)
        process = subprocess.Popen(
            [str(interpreter), str(probe)],
            cwd=root,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            assert process.stdout is not None
            line = process.stdout.readline()
            assert line, process.stderr.read() if process.stderr is not None else ""
            details = json.loads(line)
            installed_module = Path(details["module"]).resolve()
            port = int(details["port"])
            assert installed_module.is_relative_to(venv.resolve())
            assert not installed_module.is_relative_to(REPOSITORY_ROOT)

            connection = http.client.HTTPConnection("127.0.0.1", port)
            connection.request("GET", "/api/catalog", headers={"Host": f"127.0.0.1:{port}"})
            response = connection.getresponse()
            body = response.read()
            connection.close()
            assert response.status == 200
            served = json.loads(body)["entries"][0]
            assert served["package_path"] == "Fictional/Queue/installed-demo"
            assert served["relationship"] == {
                "prerequisites": [{
                    "target_package_id": "123e4567-e89b-42d3-a456-426614174099",
                    "reason": "unresolved",
                }],
                "program": {
                    "program_id": None,
                    "title": None,
                    "resolution": "not_declared",
                },
            }

            pytest.importorskip("playwright.sync_api")
            from playwright.sync_api import sync_playwright

            with sync_playwright() as api:
                browser = api.chromium.launch()
                page = browser.new_page()
                try:
                    page.goto(f"http://127.0.0.1:{port}/")
                    page.locator(".card-title").wait_for(timeout=15000)
                    assert page.locator(".column-head").all_inner_texts() == ["Fictional"]
                    compact = page.get_by_label("Hide empty rows and columns", exact=True)
                    assert compact.is_checked()
                    assert page.locator(".row-head").all_inner_texts() == ["Queue"]
                    assert page.locator(".card-title").all_inner_texts() == [
                        "Installed catalog entry"
                    ]
                    assert page.locator(
                        '.card[data-package-path="Fictional/Queue/installed-demo"]'
                    ).count() == 1
                    assert page.locator("#board").inner_text().count(
                        "Installed catalog entry"
                    ) == 1
                    compact.uncheck()
                    assert page.locator(".row-head").all_inner_texts() == [
                        "Queue",
                        "Under Development",
                    ]
                    assert page.locator(
                        '.board-row[data-lifecycle="Under_Development"] .card'
                    ).count() == 0
                finally:
                    page.close()
                    browser.close()
        finally:
            if process.poll() is None:
                assert process.stdin is not None
                process.stdin.write("\n")
                process.stdin.close()
            process.wait(timeout=10)


@pytest.mark.skipif(
    _desktop_host(),
    reason="the desktop hosts replace the detached console lifecycle with artifact proof",
)
def test_installed_wheel_serves_catalog_when_launched_from_a_shadow_directory():
    """The installed console's daemon ignores modules in the launch directory.

    The console runs from a directory holding a ``nyx`` package and a
    ``json`` module that record their import in a marker, with no
    ``PYTHONPATH``.  A daemon that inherited that directory as its import
    path would import the shadow and never serve the catalog.
    """

    wheel = _wheel_path()
    skip_if_service_port_is_held()
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        venv = root / "venv"
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        interpreter = _venv_executable(venv, "python")
        subprocess.run(
            [str(interpreter), "-m", "pip", "install", "--no-deps", str(wheel)],
            check=True,
            capture_output=True,
            text=True,
        )
        console = _venv_executable(venv, "nyx")
        home = root / "home"
        home.mkdir()
        specification_root = root / "specifications"
        package = specification_root / "Fictional" / "Queue" / "installed-demo"
        package.mkdir(parents=True)
        package.joinpath("spec.md").write_text(
            "# Installed catalog entry\nStatus: approved\nClosure: approved\n",
            encoding="utf-8",
        )
        launch = root / "launch"
        marker = root / "shadow-imports.log"
        plant_shadow(launch, marker)

        # The shadow is live in this environment: an interpreter whose import
        # path starts at the launch directory records the shadowed ``json``.
        control = subprocess.run(
            [str(interpreter), "-c", "import json"],
            cwd=launch,
            env=_installed_environment(home),
            check=False,
            capture_output=True,
            text=True,
        )
        assert control.returncode == 0, control.stderr
        assert shadow_imports(marker) == ["json"]
        marker.unlink()

        setup = _run_installed_console(
            console, ["--setup", str(specification_root)], root=launch, home=home
        )
        assert setup.returncode == 0, setup.stderr
        assert setup.stdout.strip() == f"configured {specification_root.resolve()}"

        try:
            started = _run_installed_console(console, [], root=launch, home=home)
            assert started.returncode == 0, started.stderr
            assert started.stdout == "http://127.0.0.1:8765/\n"
            connection = http.client.HTTPConnection("127.0.0.1", 8765, timeout=5)
            connection.request("GET", "/api/catalog", headers={"Host": "127.0.0.1:8765"})
            response = connection.getresponse()
            body = response.read()
            connection.close()
            assert response.status == 200
            assert [entry["package_path"] for entry in json.loads(body)["entries"]] == [
                "Fictional/Queue/installed-demo"
            ]
        finally:
            stopped = _run_installed_console(console, ["--stop"], root=launch, home=home)
        assert stopped.returncode == 0, stopped.stderr
        assert stopped.stdout.strip() == "stopped"
        assert not (home / ".nyx" / "runtime" / "instance.json").exists()
        assert shadow_imports(marker) == []


@pytest.mark.skipif(
    not _desktop_host(),
    reason="the installed desktop console is selected on Windows and macOS",
)
def test_installed_wheel_desktop_console_refuses_lifecycle_and_routes_to_the_app():
    wheel = _wheel_path()
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        venv = root / "venv"
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        interpreter = _venv_executable(venv, "python")
        subprocess.run(
            [str(interpreter), "-m", "pip", "install", "--no-deps", str(wheel)],
            check=True,
            capture_output=True,
            text=True,
        )
        console = _venv_executable(venv, "nyx")
        home = root / "home"
        home.mkdir()
        specification_root = root / "specifications"
        package = specification_root / "Fictional" / "Queue" / "installed-demo"
        package.mkdir(parents=True)
        package.joinpath("spec.md").write_text(
            "# Installed catalog entry\nStatus: approved\nClosure: approved\n",
            encoding="utf-8",
        )
        # The wheel keeps its runtime/import coverage on the desktop hosts even
        # though the console no longer drives the detached service.
        provenance = subprocess.run(
            [
                str(interpreter),
                "-c",
                "import importlib, json; "
                "print(json.dumps({name: importlib.import_module(name).__file__ for name in "
                "('nyx', 'nyx.app_runtime', 'nyx.catalog', 'nyx.models', 'nyx.server', "
                "'nyx.worker')}))",
            ],
            cwd=root,
            env=_installed_environment(home),
            check=False,
            capture_output=True,
            text=True,
        )
        assert provenance.returncode == 0, provenance.stderr
        imported = json.loads(provenance.stdout)
        assert set(imported) == {
            "nyx",
            "nyx.app_runtime",
            "nyx.catalog",
            "nyx.models",
            "nyx.server",
            "nyx.worker",
        }
        for name, location in imported.items():
            module_path = Path(location).resolve()
            assert module_path.is_relative_to(venv.resolve()), (name, module_path)
            assert not module_path.is_relative_to(REPOSITORY_ROOT), (name, module_path)

        # Retired lifecycle options fail bounded and leave no state behind,
        # before any configuration or runtime record is written.
        for arguments in (
            ["--setup", str(specification_root)],
            ["--status"],
            ["--stop"],
        ):
            completed = _run_installed_console(console, arguments, root=root, home=home)
            assert completed.returncode == 2, (arguments, completed.stderr)
            assert completed.stdout == ""
            assert completed.stderr.startswith("nyx: ")
            assert "desktop application" in completed.stderr
        assert not (home / ".nyx").exists()

        # Empty arguments enter the owned application, never the detached
        # daemon: this isolated environment installs no GUI dependency, so the
        # application reports its bounded dependency error instead of serving.
        launched = _run_installed_console(console, [], root=root, home=home)
        assert launched.returncode == 1, launched.stderr
        assert launched.stdout == ""
        assert "nyx-desktop:" in launched.stderr
        assert "http://127.0.0.1:8765/" not in launched.stderr
        assert not (home / ".nyx" / "runtime" / "instance.json").exists()
