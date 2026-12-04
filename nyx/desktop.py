"""Native desktop entry and first-launch workspace chooser.

The desktop entry owns the account lifetime while the shell is visible.  It
uses the portable state owner for configuration and the shared application
runtime for HTTP/catalog work; it never starts the retained Linux daemon.

Qt is imported only when :func:`main` is called.  Importing this module is
therefore safe in the dependency-light Linux console and wheel paths.
"""

from __future__ import annotations

import argparse
import functools
import os
import sys
import threading
import time
import warnings
from dataclasses import dataclass
from typing import Any

from . import runtime, state
from ._native_claim import NativeClaim
from .app_runtime import ApplicationPortUnavailableError, ApplicationRuntime
from .worker import CatalogWorkerManager

APPLICATION_CLAIM_FILENAME = "lease.lock"
RECOVERY_CLAIM_FILENAME = "recovery.lock"
ALREADY_OPEN_MESSAGE = "Nyx is already open"
UNAVAILABLE_MESSAGE = "Nyx is unavailable"
BOARD_FAILURE_MESSAGE = "Nyx board could not be displayed; choose Close"
CLOSING_PROGRESS_MESSAGE = "Closing Nyx; waiting for its work to stop"
SAVE_PROGRESS_MESSAGE = "Changing workspace; restarting Nyx work"
RETRY_PROGRESS_MESSAGE = "Retrying; waiting for Nyx work"
UNSUPPORTED_PLATFORM_MESSAGE = "nyx-desktop: the desktop application runs only on Windows and macOS; on Linux use 'nyx'"
PRESENTATION_PROFILE_NAME = "nyx-presentation"
PRESENTATION_DIRECTORY = "presentation"


class DesktopError(RuntimeError):
    """Base class for bounded desktop-entry errors."""


class AlreadyOpenError(DesktopError):
    """A qualified account application claim is already held."""


class DesktopUnavailableError(DesktopError):
    """Account state or native claims cannot be safely admitted."""


class DesktopDependencyError(DesktopError):
    """The optional desktop dependency is not installed."""


class SelectionUnavailableError(DesktopError):
    """Selection cannot be changed while persisted state is unverified."""


@dataclass(frozen=True)
class DesktopSnapshot:
    """The chooser-visible state without exposing raw persisted diagnostics."""

    status: str
    configuration: state.Configuration | None = None
    diagnostic: str | None = None


@dataclass(frozen=True)
class _PendingSwitch:
    configuration: state.Configuration
    runtime_expected: bool


@dataclass(frozen=True)
class _OperationOutcome:
    """How one window lifecycle operation ended on the pool thread."""

    kind: str
    error: BaseException | None = None


class DesktopClaims:
    """Hold the account and recovery claims for one desktop application."""

    def __init__(self, paths: state.StatePaths) -> None:
        self.paths = paths
        self.application = NativeClaim(paths.runtime_directory / APPLICATION_CLAIM_FILENAME)
        self.recovery = NativeClaim(paths.runtime_directory / RECOVERY_CLAIM_FILENAME)
        self.parent_liveness_read, self.parent_liveness_write = os.pipe()
        self._recovery_blocked = False
        self._held = False

    @property
    def held(self) -> bool:
        return self._held and self.application.held and self.recovery.held

    @property
    def recovery_blocked(self) -> bool:
        return self._held and self.application.held and not self.recovery.held

    def acquire(self) -> None:
        # The operation claim serializes admission with legacy setup/start.
        # It is deliberately released only after both long-lived claims are
        # held; the application and recovery claims then span the shell.
        operation = runtime._operation_lock(self.paths, timeout=0.0)
        try:
            if not operation.acquire(blocking=False):
                raise DesktopUnavailableError(UNAVAILABLE_MESSAGE)
            try:
                if not self.application.acquire(blocking=False):
                    raise AlreadyOpenError(ALREADY_OPEN_MESSAGE)
                try:
                    if not self.recovery.acquire(blocking=False):
                        self._recovery_blocked = True
                except BaseException:
                    self.application.close()
                    raise
            except BaseException:
                raise
        except AlreadyOpenError:
            raise
        except DesktopUnavailableError:
            raise
        except (OSError, RuntimeError, state.StateError) as error:
            raise DesktopUnavailableError(UNAVAILABLE_MESSAGE) from error
        finally:
            operation.close()
        self._held = True

    def retry_recovery(self) -> bool:
        """Acquire the former worker claim after its children terminate."""

        if not self._held or not self.application.held:
            raise DesktopUnavailableError(UNAVAILABLE_MESSAGE)
        if self.recovery.held:
            self._recovery_blocked = False
            return True
        operation = runtime._operation_lock(self.paths, timeout=0.0)
        try:
            if not operation.acquire(blocking=False):
                return False
            acquired = self.recovery.acquire(blocking=False)
            if acquired:
                self._recovery_blocked = False
            return acquired
        except OSError as error:
            raise DesktopUnavailableError(UNAVAILABLE_MESSAGE) from error
        finally:
            operation.close()

    def close(self) -> None:
        try:
            os.close(self.parent_liveness_write)
        except OSError:
            pass
        try:
            os.close(self.parent_liveness_read)
        except OSError:
            pass
        self.recovery.close()
        self.application.close()
        self._held = False

    def __enter__(self) -> "DesktopClaims":
        self.acquire()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class DesktopSession:
    """A claim-held desktop session with optional shared runtime workers."""

    def __init__(self, *, paths: state.StatePaths | None = None) -> None:
        claims: DesktopClaims | None = None
        try:
            selected_paths = state.state_paths(create=True) if paths is None else paths
            claims = DesktopClaims(selected_paths)
            claims.acquire()
        except AlreadyOpenError:
            if claims is not None:
                claims.close()
            raise
        except DesktopUnavailableError:
            if claims is not None:
                claims.close()
            raise
        except (OSError, state.StateError, RuntimeError) as error:
            if claims is not None:
                claims.close()
            raise DesktopUnavailableError(UNAVAILABLE_MESSAGE) from error
        assert claims is not None
        self.claims = claims
        self.paths = selected_paths
        self._closed = False
        self._unverified = False
        self._pending_error: str | None = None
        self._application_runtime: ApplicationRuntime | None = None
        self._runtime_start_failed = False
        self._shutdown_blocked = False
        self._switch_blocked = False
        self._switch_in_progress = False
        # Set from the window's thread while a workspace change runs on
        # another; the change reads it at each of its acceptance points.
        self._quit_requested = threading.Event()
        self._pending_switch: _PendingSwitch | None = None
        self.snapshot = self._observe()
        if self.claims.recovery_blocked:
            self.snapshot = DesktopSnapshot(
                "recovery_blocked", diagnostic="Nyx is recovering; retry when workers exit."
            )

    @property
    def unverified(self) -> bool:
        return self._unverified

    @property
    def configuration(self) -> state.Configuration | None:
        return self.snapshot.configuration

    @property
    def pending_error(self) -> str | None:
        return self._pending_error

    @property
    def runtime(self) -> ApplicationRuntime | None:
        return self._application_runtime

    @property
    def recovery_blocked(self) -> bool:
        return self.claims.recovery_blocked

    @property
    def runtime_retryable(self) -> bool:
        return self.snapshot.status == "runtime_blocked"

    @property
    def shutdown_blocked(self) -> bool:
        return self._shutdown_blocked

    @property
    def switch_blocked(self) -> bool:
        return self._switch_blocked

    @property
    def switch_in_progress(self) -> bool:
        return self._switch_in_progress

    @property
    def switch_retryable(self) -> bool:
        return self._pending_switch is not None

    def retry_recovery(self) -> bool:
        """Retry former-worker cleanup without changing persisted state."""

        if self._closed:
            raise DesktopUnavailableError("Nyx desktop session is closed")
        acquired = self.claims.retry_recovery()
        if not acquired:
            self.snapshot = DesktopSnapshot(
                "recovery_blocked", diagnostic="Nyx is recovering; retry when workers exit."
            )
            return False
        self._pending_error = None
        self.snapshot = self._observe()
        return self.snapshot.status == "configured"

    def retry_runtime(self, *, deadline: float | None = None) -> bool:
        """Acquire crash recovery and retry an incomplete runtime start."""

        if self._closed:
            raise DesktopUnavailableError("Nyx desktop session is closed")
        if self.claims.recovery_blocked and not self.retry_recovery():
            return False
        selected_deadline = (
            time.monotonic() + runtime.STARTUP_TIMEOUT
            if deadline is None
            else deadline
        )
        if self._application_runtime is not None:
            if not self._runtime_start_failed:
                return True
            try:
                cleaned = self._application_runtime.cleanup_start_failure(
                    selected_deadline
                )
            except Exception:
                cleaned = False
            if not cleaned:
                self._pending_error = "Nyx runtime cleanup is incomplete; retry"
                configuration = self.snapshot.configuration or self._observe().configuration
                self.snapshot = DesktopSnapshot(
                    "runtime_blocked",
                    configuration,
                    diagnostic=UNAVAILABLE_MESSAGE,
                )
                return False
            self._application_runtime = None
            self._runtime_start_failed = False
        try:
            self.start_runtime(deadline=selected_deadline)
        except DesktopUnavailableError:
            return False
        return True

    def retry_workspace_switch(self) -> bool:
        """Retry a stopped or blocked workspace switch with retained claims."""

        if self._closed:
            raise DesktopUnavailableError("Nyx desktop session is closed")
        pending = self._pending_switch
        if pending is None:
            return False
        recovering_committed = self._unverified
        persisted = self.revalidate()
        self._switch_blocked = False
        if recovering_committed and persisted == pending.configuration:
            self._pending_switch = None
            if not pending.runtime_expected:
                return True
            try:
                self.start_runtime()
            except DesktopError:
                return False
            return True
        try:
            self._switch_to(pending.configuration, pending.runtime_expected)
        except DesktopError:
            return False
        return not self._switch_blocked and not self._unverified

    def start_runtime(
        self,
        *,
        deadline: float | None = None,
        static_ready: Any | None = None,
    ) -> ApplicationRuntime:
        """Start the shared application runtime after desktop admission."""

        if self._closed or not self.claims.held:
            raise DesktopUnavailableError(UNAVAILABLE_MESSAGE)
        if self.snapshot.status not in {"configured", "runtime_blocked"}:
            raise DesktopUnavailableError(UNAVAILABLE_MESSAGE)
        if self._application_runtime is not None:
            if self._runtime_start_failed:
                raise DesktopUnavailableError(UNAVAILABLE_MESSAGE)
            return self._application_runtime
        selected_deadline = (
            time.monotonic() + runtime.STARTUP_TIMEOUT
            if deadline is None
            else deadline
        )
        workers = CatalogWorkerManager(
            recovery_claim=self.claims.recovery,
            recovery_path=self.claims.recovery.path,
            parent_liveness_fd=self.claims.parent_liveness_read,
            working_directory=self.paths.state_directory,
        )
        application = ApplicationRuntime(
            port=runtime.PORT,
            deadline=selected_deadline,
            workers=workers,
        )
        self._application_runtime = application
        try:
            configuration = self.snapshot.configuration
            if configuration is None:
                raise DesktopUnavailableError(UNAVAILABLE_MESSAGE)
            application.capture_configuration(configuration, self.paths)
            application.start(static_ready=static_ready)
            application.admit_catalog()
        except BaseException as error:
            self._runtime_start_failed = True
            try:
                cleaned = application.cleanup_start_failure(selected_deadline)
            except Exception:
                cleaned = False
            if cleaned:
                self._application_runtime = None
                self._runtime_start_failed = False
            self._pending_error = (
                runtime.PORT_UNAVAILABLE_MESSAGE
                if isinstance(error, ApplicationPortUnavailableError)
                else "Nyx runtime could not start; retry"
            )
            configuration = self.snapshot.configuration or self._observe().configuration
            self.snapshot = DesktopSnapshot(
                "runtime_blocked",
                configuration,
                diagnostic=UNAVAILABLE_MESSAGE,
            )
            raise DesktopUnavailableError(UNAVAILABLE_MESSAGE) from error
        self._runtime_start_failed = False
        self._shutdown_blocked = False
        self._pending_error = None
        self.snapshot = self._observe()
        return application

    def _observe(self) -> DesktopSnapshot:
        try:
            observation = state.observe_configuration()
        except state.StateError:
            return DesktopSnapshot("unavailable", diagnostic=UNAVAILABLE_MESSAGE)
        if observation.status == "configured":
            return DesktopSnapshot("configured", observation.configuration)
        if observation.status == "not_configured":
            return DesktopSnapshot("not_configured")
        return DesktopSnapshot("unavailable", diagnostic=UNAVAILABLE_MESSAGE)

    def _stop_runtime_for_switch(self) -> bool:
        application = self._application_runtime
        if application is None:
            return not self._runtime_start_failed
        deadline = time.monotonic() + runtime.SHUTDOWN_TIMEOUT
        try:
            if self._runtime_start_failed:
                stopped = application.cleanup_start_failure(deadline)
            else:
                stopped = application.shutdown(deadline)
        except Exception:
            stopped = False
        if not stopped:
            self._shutdown_blocked = True
            return False
        self._application_runtime = None
        self._runtime_start_failed = False
        self._shutdown_blocked = False
        return True

    def _finish_switch_failure(self, message: str) -> None:
        self._switch_blocked = True
        self._pending_error = message
        configuration = self.snapshot.configuration or self._observe().configuration
        self.snapshot = DesktopSnapshot("switch_blocked", configuration)

    def _finish_switch_close(self) -> None:
        self._switch_in_progress = False
        self._pending_switch = None
        self._switch_blocked = False
        self.close()

    def _switch_to(
        self,
        configuration: state.Configuration,
        runtime_expected: bool,
    ) -> state.Configuration:
        self._switch_in_progress = True
        self._switch_blocked = False
        self._pending_switch = _PendingSwitch(configuration, runtime_expected)
        try:
            if not self._stop_runtime_for_switch():
                self._switch_in_progress = False
                self._finish_switch_failure(
                    "Nyx workers are still stopping; retry workspace change"
                )
                raise SelectionUnavailableError(self._pending_error or UNAVAILABLE_MESSAGE)
            if self._quit_requested.is_set():
                self._finish_switch_close()
                raise SelectionUnavailableError("Nyx workspace change canceled")
            try:
                committed = state.save_configuration_owned(
                    configuration.specification_root,
                    paths=self.paths,
                )
            except state.ConfigurationCommitVerificationError as error:
                self._unverified = True
                self._switch_in_progress = False
                self._pending_error = "Nyx configuration was saved but is unverified"
                self.snapshot = DesktopSnapshot(
                    "unavailable", diagnostic=UNAVAILABLE_MESSAGE
                )
                raise SelectionUnavailableError(self._pending_error) from error
            except (state.ConfigurationError, state.StateError) as error:
                self._switch_in_progress = False
                if runtime_expected and self.snapshot.status != "not_configured":
                    self._finish_switch_failure("Nyx workspace could not be saved")
                else:
                    self._pending_switch = None
                    self._switch_blocked = False
                    self._pending_error = "Nyx workspace could not be saved"
                    self.snapshot = self._observe()
                raise SelectionUnavailableError(self._pending_error or UNAVAILABLE_MESSAGE) from error

            self._pending_switch = None
            self._switch_blocked = False
            self._unverified = False
            self._pending_error = None
            self.snapshot = DesktopSnapshot("configured", committed)
            if self._quit_requested.is_set():
                self._finish_switch_close()
                return committed
            if runtime_expected:
                try:
                    self.start_runtime()
                except DesktopError:
                    if self._quit_requested.is_set():
                        self._finish_switch_close()
                    raise
            self._switch_in_progress = False
            if self._quit_requested.is_set():
                self._finish_switch_close()
            return committed
        finally:
            # This marker covers only the call that is executing now; a switch
            # that failed unexpectedly keeps its pending record retryable, and
            # a later close runs the ordinary close path instead of recording
            # a Quit.
            self._switch_in_progress = False

    def choose_workspace(
        self,
        specification_root: str | os.PathLike[str],
    ) -> state.Configuration:
        """Validate and atomically save a chooser selection while claims are held."""

        if self._closed:
            raise DesktopUnavailableError("Nyx desktop session is closed")
        if not self.claims.held:
            raise SelectionUnavailableError(
                "Nyx is recovering; retry when workers exit"
            )
        if self._unverified:
            raise SelectionUnavailableError(
                "Nyx configuration is unverified; retry the workspace change or reopen Nyx"
            )
        if self.snapshot.status == "unavailable":
            raise SelectionUnavailableError(
                "Nyx configuration is unavailable; repair it and reopen Nyx"
            )
        if self._switch_in_progress or self._switch_blocked:
            raise SelectionUnavailableError(
                "Nyx workspace change is awaiting cleanup; retry it first"
            )
        try:
            current = (
                None
                if self.snapshot.status == "not_configured"
                else state.revalidate_configuration(self.paths)
            )
            configuration = state.validate_configuration_candidate(
                specification_root,
                paths=self.paths,
            )
        except state.StateError as error:
            self._pending_error = "Nyx workspace could not be validated"
            raise SelectionUnavailableError(self._pending_error) from error
        # A switch that failed unexpectedly leaves its pending record here and
        # a save supersedes it, so the selection restarts the service that the
        # failed switch expected and the board reopens, as Retry would.
        runtime_expected = (
            self.snapshot.status == "not_configured"
            or self._application_runtime is not None
            or (
                self._pending_switch is not None
                and self._pending_switch.runtime_expected
            )
        )
        if self._runtime_start_failed:
            raise SelectionUnavailableError(
                "Nyx runtime cleanup is incomplete; retry before changing workspace"
            )
        if current is not None and current != self.snapshot.configuration:
            self.snapshot = DesktopSnapshot("configured", current)
        return self._switch_to(configuration, runtime_expected)

    def revalidate(self) -> state.Configuration:
        """Retry state-owner validation after a committed verification failure."""

        if self._closed:
            raise DesktopUnavailableError("Nyx desktop session is closed")
        if not self.claims.held:
            raise SelectionUnavailableError(
                "Nyx is recovering; retry when workers exit"
            )
        try:
            configuration = state.revalidate_configuration(self.paths)
        except state.StateError as error:
            self._pending_error = "Nyx configuration remains unavailable"
            self.snapshot = DesktopSnapshot("unavailable", diagnostic=UNAVAILABLE_MESSAGE)
            raise SelectionUnavailableError(self._pending_error) from error
        self._unverified = False
        self._pending_error = None
        self.snapshot = DesktopSnapshot("configured", configuration)
        return configuration

    def cancel(self) -> None:
        """Abandon a replacement choice while the current workspace stays open.

        Only a chooser failure can leave an error while a configured workspace
        is current, so cancelling clears it.  Claims, the runtime, and the
        persisted configuration are untouched, and the session never closes.
        """

        if self._closed:
            return
        if self.snapshot.status == "configured" and not self._switch_in_progress:
            self._pending_error = None

    def request_quit(self) -> None:
        """Ask a running workspace change to end by closing the session.

        This only records the request, so it never waits and may be called
        from another thread while the change runs.  Before the new workspace
        is saved the change is abandoned and the previous one stays saved;
        after it, the saved workspace stays.  Nothing else acts on the
        request; the next :meth:`close` that proceeds consumes it, stops any
        runtime, and closes the session.  If that stop is incomplete, the
        session instead stays open in the ``shutdown_blocked`` state with
        its runtime still running, which after the save is the new
        workspace's, and a later close must succeed before the session is
        closed.  The desktop window chains one such close when the change
        ends with the session still open.
        """

        self._quit_requested.set()

    def close(self) -> None:
        """Close the session and release everything it holds.

        A close that arrives while a workspace change is executing only records
        a Quit request: the change owns the session until it returns, and it
        carries the close out only at its own acceptance points, where it reads
        that request.  A change that ends any other way leaves the session open
        with the Quit still recorded, and the next :meth:`close` that proceeds
        consumes it; the desktop window chains that close automatically.  The
        ordinary path stops any remaining runtime, releases both claims, and
        marks the session closed.  When that stop does not complete, the session
        instead stays open in the ``shutdown_blocked`` state with its runtime
        still running, and a later close must succeed before the session is
        closed.
        """

        if self._closed:
            return
        if self._switch_in_progress:
            self.request_quit()
            return
        self._quit_requested.clear()
        self._pending_switch = None
        self._switch_blocked = False
        if self._application_runtime is not None:
            deadline = time.monotonic() + runtime.SHUTDOWN_TIMEOUT
            try:
                if self._runtime_start_failed:
                    closed = self._application_runtime.cleanup_start_failure(deadline)
                else:
                    closed = self._application_runtime.shutdown(deadline)
            except Exception:
                closed = False
            if not closed:
                self._shutdown_blocked = True
                self._pending_error = "Nyx workers are still stopping; retry Close"
                self.snapshot = DesktopSnapshot(
                    "shutdown_blocked",
                    self.snapshot.configuration,
                    diagnostic=UNAVAILABLE_MESSAGE,
                )
                return
            self._application_runtime = None
            self._runtime_start_failed = False
        self._shutdown_blocked = False
        self.claims.close()
        self._closed = True

    def __enter__(self) -> "DesktopSession":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _load_qt() -> dict[str, Any]:
    """Load Qt only for the GUI entry, never during ordinary package import."""

    try:
        from PySide6 import QtCore, QtWebEngineCore, QtWebEngineWidgets, QtWidgets
    except ImportError as error:  # pragma: no cover - host dependency selection
        raise DesktopDependencyError(
            "PySide6 with QtWebEngine is required; install the nyx[desktop] extra"
        ) from error
    return {
        "QtCore": QtCore,
        "QtWidgets": QtWidgets,
        "QtWebEngineCore": QtWebEngineCore,
        "QtWebEngineWidgets": QtWebEngineWidgets,
    }


def _build_window(qt: dict[str, Any], session: DesktopSession) -> Any:
    QtCore = qt["QtCore"]
    QtWidgets = qt["QtWidgets"]
    QtWebEngineCore = qt["QtWebEngineCore"]
    QtWebEngineWidgets = qt["QtWebEngineWidgets"]

    class OperationRelay(QtCore.QObject):
        """Carry an operation's outcome from the pool thread to the GUI thread."""

        completed = QtCore.Signal(object)

    class DesktopWindow(QtWidgets.QMainWindow):
        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("Nyx")
            self.resize(720, 460)
            self._session = session
            # Lifecycle calls that wait on runtime cleanup or startup run one
            # at a time on this pool, so the window keeps serving events.  The
            # session belongs to the pool thread from submission until the
            # relay, which lives on this thread, delivers the outcome here.
            self._operation: str | None = None
            # A Quit or window close that arrived while an operation ran; the
            # operation's completion carries it out.
            self._quit_recorded = False
            self._pool = QtCore.QThreadPool(self)
            self._pool.setMaxThreadCount(1)
            self._relay = OperationRelay(self)
            self._relay.completed.connect(
                self._operation_completed, QtCore.Qt.ConnectionType.QueuedConnection
            )
            self._board_failed = False
            # The runtime object the view last navigated to; a different
            # admitted runtime after a user action means the board is stale.
            self._board_runtime: Any = None
            self._root = QtWidgets.QLineEdit(self)
            self._status = QtWidgets.QLabel(self)
            self._status.setWordWrap(True)
            # The status shares the bar with the buttons, so a long unbroken
            # value must not claim the window's minimum width; the tooltip
            # carries the whole text.
            self._status.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Ignored,
                QtWidgets.QSizePolicy.Policy.Preferred,
            )
            self._root_label = QtWidgets.QLabel("Workspace root", self)
            self._root_label.setBuddy(self._root)
            self._change = QtWidgets.QPushButton("Change workspace", self)
            self._save = QtWidgets.QPushButton("Save workspace", self)
            self._cancel = QtWidgets.QPushButton("Cancel", self)
            self._retry = QtWidgets.QPushButton("Retry", self)
            self._quit = QtWidgets.QPushButton("Quit", self)
            self._changing = self._session.snapshot.status == "not_configured"
            self._change.clicked.connect(self._begin_change)
            self._save.clicked.connect(self._save_selection)
            self._cancel.clicked.connect(self._end_change)
            self._retry.clicked.connect(self._recover)
            self._quit.clicked.connect(self.close)
            # The status text and the controls that stay available form one
            # bar row; the text takes the row's free width.  The chooser row is
            # one container, so showing or hiding it moves the label, the field
            # and both of its actions together.
            bar = QtWidgets.QHBoxLayout()
            bar.addWidget(self._status, 1)
            bar.addWidget(self._change)
            bar.addWidget(self._retry)
            bar.addWidget(self._quit)
            self._editor = QtWidgets.QWidget(self)
            editor = QtWidgets.QHBoxLayout(self._editor)
            editor.addWidget(self._root_label)
            editor.addWidget(self._root, 1)
            editor.addWidget(self._save)
            editor.addWidget(self._cancel)
            body = QtWidgets.QWidget(self)
            layout = QtWidgets.QVBoxLayout(body)
            layout.addLayout(bar)
            layout.addWidget(self._editor)
            self._profile = self._presentation_profile()
            self._board = QtWebEngineWidgets.QWebEngineView(self)
            self._page = QtWebEngineCore.QWebEnginePage(self._profile, self._board)
            self._page.settings().setAttribute(
                QtWebEngineCore.QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard,
                True,
            )
            self._board.setPage(self._page)
            self._board.loadFinished.connect(self._board_load_finished)
            # Only the board takes the window's surplus height; the rows above
            # keep their natural height.
            layout.addWidget(self._board, 1)
            self.setCentralWidget(body)
            self._render()

        def _presentation_profile(self) -> Any:
            """Return the persistent presentation profile for this account.

            The board's compact preference lives in page storage only; the
            profile keeps that storage under the account state directory so a
            normal reopen observes the same value.  This introduces no new
            configuration authority and no account-level mutation.
            """

            presentation = self._session.paths.state_directory / PRESENTATION_DIRECTORY
            presentation.mkdir(parents=True, exist_ok=True)
            # A named profile is persistent; parenting it to the window keeps a
            # Python-object lifetime from outliving the shell.  Both storage
            # paths must be overridden before the first page is created for the
            # profile, which this ordering guarantees.
            profile = QtWebEngineCore.QWebEngineProfile(PRESENTATION_PROFILE_NAME, self)
            profile.setPersistentStoragePath(str(presentation))
            profile.setCachePath(str(presentation / "cache"))
            return profile

        def _open_board(self) -> bool:
            """Navigate to the board only from the admitted, owned runtime."""

            board = getattr(self, "_board", None)
            if board is None or not self._session.claims.held:
                return False
            application = self._session.runtime
            accessor = getattr(application, "board_url", None)
            if not callable(accessor):
                return False
            try:
                url = accessor()
            except RuntimeError:
                return False
            self._board_failed = False
            board.setUrl(QtCore.QUrl(url))
            self._board_runtime = application
            return True

        def _open_replaced_board(self) -> None:
            """Navigate once when a user action left a different runtime."""

            application = self._session.runtime
            if application is not None and application is not self._board_runtime:
                self._open_board()

        def _board_load_finished(self, ok: bool) -> None:
            if self._operation is not None:
                # The session belongs to the running operation, so the result
                # is ignored without reading it; the operation's outcome
                # screen stands until the next load result.
                return
            if ok:
                # A load result carries no navigation identity, so a failure
                # reported for a navigation the view has since replaced is
                # cleared by the current board's successful load.  The view
                # already shows that board, so nothing navigates again.
                if self._board_failed:
                    self._board_failed = False
                    self._render()
                return
            if self._board_failed or self._session.runtime is None:
                return
            # Show the failure screen and keep the admitted work running; the
            # Close action, Quit, or closing the window reaps it.
            self._board_failed = True
            self._render()

        def _settle_board_failure(self) -> None:
            """Reap admitted work through the window's ordinary Close."""

            self.close()

        def _set_status(self, text: str) -> None:
            """Write the status text and its tooltip together.

            The label shares the bar with the buttons, so a value that does not
            fit stays readable through its tooltip; writing both here keeps
            them from drifting apart.
            """

            self._status.setText(text)
            self._status.setToolTip(text)

        def _render(self) -> None:
            if self._operation is not None:
                # The session belongs to the pool thread until the operation
                # completes, so this reads only the window's own state and
                # leaves every control's visibility as the settled render left
                # it.  Quit and the window close stay available to record a
                # Quit.
                if self._operation == "close" or self._quit_recorded:
                    self._set_status(CLOSING_PROGRESS_MESSAGE)
                elif self._operation == "save":
                    self._set_status(SAVE_PROGRESS_MESSAGE)
                else:
                    self._set_status(RETRY_PROGRESS_MESSAGE)
                self._root.setEnabled(False)
                self._change.setEnabled(False)
                self._save.setEnabled(False)
                self._cancel.setEnabled(False)
                self._retry.setEnabled(False)
                return
            snapshot = self._session.snapshot
            if self._board_failed:
                # Only a blocked session close records ``shutdown_blocked``, and
                # its retry message replaces the failure explanation.  Any other
                # pending error (a rejected choice or a blocked workspace
                # change) predates the failure and must not explain it.
                if snapshot.status == "shutdown_blocked":
                    self._set_status(
                        self._session.pending_error or BOARD_FAILURE_MESSAGE
                    )
                else:
                    self._set_status(BOARD_FAILURE_MESSAGE)
                self._root.setEnabled(False)
                self._change.setEnabled(False)
                self._save.setEnabled(False)
                self._cancel.setEnabled(False)
                self._render_recovery()
                return
            if snapshot.status == "configured" and snapshot.configuration is not None:
                if not self._changing:
                    self._root.setText(str(snapshot.configuration.specification_root))
                if self._session.pending_error is not None:
                    self._set_status(self._session.pending_error)
                elif self._changing:
                    self._set_status("Choose a replacement workspace.")
                else:
                    self._set_status(
                        f"Workspace: {snapshot.configuration.specification_root}"
                    )
                self._root.setEnabled(self._changing)
                self._change.setEnabled(not self._changing)
                self._save.setEnabled(self._changing)
                self._cancel.setEnabled(self._changing)
            elif snapshot.status == "not_configured":
                self._changing = True
                self._set_status(
                    self._session.pending_error or "Choose a workspace to begin."
                )
                self._root.setEnabled(True)
                self._change.setEnabled(False)
                self._save.setEnabled(True)
                self._cancel.setEnabled(False)
            elif snapshot.status == "switch_blocked":
                self._set_status(
                    self._session.pending_error
                    or "Workspace change is waiting for runtime cleanup."
                )
                self._root.setEnabled(False)
                self._change.setEnabled(False)
                self._save.setEnabled(False)
                self._cancel.setEnabled(False)
            else:
                self._set_status(
                    self._session.pending_error
                    or snapshot.diagnostic
                    or "Workspace configuration is unavailable."
                )
                self._root.setEnabled(False)
                self._change.setEnabled(False)
                self._save.setEnabled(False)
                self._cancel.setEnabled(False)
            self._render_recovery()

        def _recovery_action(self) -> tuple[str, Any] | None:
            """Return the recovery button's label and handler, if it applies.

            This is the only derivation of the recovery button: rendering takes
            its label and enablement from it, and a click runs its handler.
            """

            if self._board_failed:
                return "Close", self._settle_board_failure
            if self._session.switch_retryable:
                return "Retry", self._retry_workspace_switch
            if self._session.shutdown_blocked:
                return "Close", self.close
            if self._session.recovery_blocked or self._session.runtime_retryable:
                return "Retry", self._retry_runtime
            return None

        def _render_recovery(self) -> None:
            action = self._recovery_action()
            self._retry.setText("Retry" if action is None else action[0])
            self._retry.setEnabled(action is not None)
            self._render_visibility(action)

        def _render_visibility(self, action: tuple[str, Any] | None) -> None:
            """Show only the controls this settled screen can use.

            Every exit from the settled render comes through the recovery
            render, so this runs after the status branches have set their flags
            and reads the state they left.  The in-flight branch never reaches
            it, which keeps the screen still while an operation owns the
            session.
            """

            editor_shown = self._changing and not self._board_failed
            # Cancel applies exactly where the settled render enables it: a
            # saved workspace is being replaced.
            configured = self._session.snapshot.status == "configured"
            self._editor.setVisible(editor_shown)
            self._change.setVisible(not editor_shown)
            self._cancel.setVisible(editor_shown and configured)
            self._retry.setVisible(action is not None)
            self._quit.setVisible(True)

        def _recover(self) -> None:
            if self._operation is not None:
                return
            action = self._recovery_action()
            if action is not None:
                action[1]()

        def _begin_change(self) -> None:
            if self._operation is not None:
                return
            self._changing = True
            self._render()

        def _end_change(self) -> None:
            if self._operation is not None:
                return
            self._session.cancel()
            self._changing = False
            self._render()

        def _submit(self, kind: str, call: Any) -> None:
            """Run one session lifecycle call on the pool thread."""

            self._operation = kind
            self._render()
            relay = self._relay

            def run() -> None:
                try:
                    call()
                except BaseException as error:  # delivered to the GUI thread
                    outcome = _OperationOutcome(kind, error)
                else:
                    outcome = _OperationOutcome(kind)
                relay.completed.emit(outcome)

            self._pool.start(run)

        def _operation_completed(self, outcome: _OperationOutcome) -> None:
            # Clear the marker first, so an unexpected failure cannot leave
            # every later action, including Close, refused.  A recorded Quit
            # is consumed here, so at most one close follows it.
            self._operation = None
            quit_recorded = self._quit_recorded
            self._quit_recorded = False
            error = outcome.error
            if error is not None and not isinstance(error, DesktopError):
                if quit_recorded:
                    self._carry_out_quit()
                # Show the current session state before the failure surfaces;
                # a packaged build may have nowhere to report it.
                self._render()
                raise error
            if outcome.kind != "close":
                # The settled render below writes the status the session now
                # reports, so a bounded error's own text never reaches the
                # screen and must not be written here.
                if error is None:
                    self._changing = False
                self._open_replaced_board()
            if quit_recorded:
                if self._carry_out_quit():
                    return
            elif outcome.kind == "close" and self._session._closed:
                self.close()
                return
            self._render()

        def _carry_out_quit(self) -> bool:
            """Act on a Quit recorded during the operation that just ended.

            Return whether the window closed.  When the operation could not
            close the session itself, one more full close carries out the
            Quit, and that close's own outcome is final.
            """

            if self._session._closed:
                self.close()
                return True
            self._submit("close", self._session.close)
            return False

        def _save_selection(self) -> None:
            if self._operation is not None:
                return
            self._submit(
                "save",
                functools.partial(self._session.choose_workspace, self._root.text()),
            )

        def _retry_workspace_switch(self) -> None:
            self._run_retry(self._session.retry_workspace_switch)

        def _retry_runtime(self) -> None:
            self._run_retry(self._session.retry_runtime)

        def _run_retry(self, operation: Any) -> None:
            self._submit("retry", operation)

        def closeEvent(self, event: Any) -> None:
            # Every Close path arrives here.  The close itself runs on the
            # pool; its completion closes the window again once the session
            # has closed, and only that second close is accepted.
            event.ignore()
            if self._operation is not None:
                # The session belongs to the running operation; only record
                # the Quit, and let that operation's completion act on it.
                self._quit_recorded = True
                self._session.request_quit()
                self._render()
                return
            if self._session._closed:
                event.accept()
                return
            self._submit("close", self._session.close)

    # Keep the QtCore reference live for native binding implementations that
    # inspect the class module while delivering close events.
    _ = QtCore
    return DesktopWindow()


def _flush_deferred_deletes(application: Any) -> None:
    """Drive queued deferred deletions so released Qt objects really die.

    ``deleteLater`` only posts an event, and a plain ``processEvents`` call does
    not dispatch posted deferred-deletion events.  A page, view, or profile
    released with only ``processEvents`` can therefore stay alive, keeping its
    on-disk storage locked, until process teardown.  Posting the deletion
    explicitly with bounded event pumping makes the release observable.
    """

    try:
        qt_core = _load_qt()["QtCore"]
    except Exception:
        qt_core = None
    core_application = getattr(qt_core, "QCoreApplication", None)
    q_event = getattr(qt_core, "QEvent", None)
    deferred = getattr(getattr(q_event, "Type", None), "DeferredDelete", None)
    if deferred is None:
        deferred = getattr(q_event, "DeferredDelete", None)
    pump = getattr(application, "processEvents", None)
    for _ in range(8):
        if core_application is not None and deferred is not None:
            try:
                core_application.sendPostedEvents(None, deferred)
            except Exception:
                pass
        if callable(pump):
            try:
                pump()
            except RuntimeError:
                pass


def _force_delete(obj: Any) -> None:
    """Delete a Qt object synchronously when deferred deletion did not run."""

    try:
        import shiboken6
    except ImportError:
        return
    namespace = getattr(shiboken6, "Shiboken", shiboken6)
    is_valid = getattr(shiboken6, "isValid", None) or getattr(namespace, "isValid", None)
    delete = getattr(shiboken6, "delete", None) or getattr(namespace, "delete", None)
    if is_valid is None or delete is None:
        return
    try:
        if is_valid(obj):
            delete(obj)
    except Exception:
        pass


def _destroy_presentation_object(obj: Any, application: Any) -> None:
    """Detach one presentation object and drive its deletion to completion."""

    if obj is None:
        return
    try:
        set_parent = getattr(obj, "setParent", None)
        if callable(set_parent):
            set_parent(None)
    except RuntimeError:
        return
    try:
        delete_later = getattr(obj, "deleteLater", None)
        if callable(delete_later):
            delete_later()
    except RuntimeError:
        return
    _flush_deferred_deletes(application)
    _force_delete(obj)


def _safe_window_attribute(window: Any, name: str) -> Any:
    """Read a window attribute without touching an already-deleted Qt object."""

    try:
        return getattr(window, name, None)
    except RuntimeError:
        return None


def _release_presentation(application: Any, window: Any) -> None:
    """Tear down the presentation profile so its on-disk storage flushes.

    A lifecycle operation still running on the window's pool finishes first,
    and its relay is disconnected.  A Quit recorded during that operation is
    withdrawn, because Qt still delivers a completion posted before the
    disconnect and that completion must not start a close during teardown.
    The window is then hidden rather than closed, for the same reason; the
    caller owns the final session close.

    Qt WebEngine only guarantees that persistent page storage is written when
    the disk-based profile is destroyed, so the window's page, view, and
    profile are destroyed here in child-before-owner order instead of waiting
    for process teardown.  The release is idempotent: a repeated call, or Qt
    objects that are already gone, are harmless.
    """

    if window is None:
        return
    pool = _safe_window_attribute(window, "_pool")
    try:
        wait = getattr(pool, "waitForDone", None)
        if callable(wait):
            wait()
    except RuntimeError:
        pass
    try:
        if _safe_window_attribute(window, "_quit_recorded") is not None:
            window._quit_recorded = False
    except (AttributeError, RuntimeError, TypeError):
        pass
    relay = _safe_window_attribute(window, "_relay")
    try:
        with warnings.catch_warnings():
            # A repeated release finds nothing left to disconnect.
            warnings.simplefilter("ignore", RuntimeWarning)
            relay.completed.disconnect()
    except (AttributeError, RuntimeError, TypeError):
        pass
    try:
        hide = getattr(window, "hide", None)
        if callable(hide):
            hide()
    except RuntimeError:
        pass
    page = _safe_window_attribute(window, "_page")
    board = _safe_window_attribute(window, "_board")
    profile = _safe_window_attribute(window, "_profile")
    for attribute in ("_page", "_board", "_profile"):
        try:
            setattr(window, attribute, None)
        except (AttributeError, RuntimeError, TypeError):
            pass
    _destroy_presentation_object(page, application)
    _destroy_presentation_object(board, application)
    _destroy_presentation_object(profile, application)


def _report_desktop_error(message: str) -> None:
    """Write a bounded diagnostic when the windowed build owns no stream."""

    stream = sys.stderr
    if stream is None:
        return
    try:
        print(message, file=stream)
    except (OSError, ValueError):
        pass


def _startup_failure_text(error: DesktopError) -> str:
    """Return the standard-error text for a pre-window startup failure."""

    if isinstance(error, AlreadyOpenError):
        return str(error)
    return f"nyx-desktop: {error}"


def _keep_failure_status_on_platform_exit() -> None:
    """Make a native process exit taken from here on report status 1.

    On macOS an application quit request is answered by AppKit, which can end
    the process through the C library's ``exit(0)`` while the startup failure
    box is shown, before this entry returns its failure status and without
    running the interpreter's own exit handlers.  Registering the C library's
    ``_exit`` with status 1 as the latest C exit handler makes that exit, and
    the ordinary exit after ``main`` returns 1, report 1.  It is armed only
    for the packaged startup failure whose only remaining outcome is status 1,
    so no other status changes.  Other hosts close the box through their own
    window close, which returns through ``main``.
    """

    if sys.platform != "darwin":
        return
    import ctypes

    library = ctypes.CDLL(None)
    register = getattr(library, "__cxa_atexit")
    register.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    register.restype = ctypes.c_int
    exit_without_cleanup = ctypes.cast(getattr(library, "_exit"), ctypes.c_void_p)
    if register(exit_without_cleanup, ctypes.c_void_p(1), None) != 0:
        raise OSError("the startup failure status could not be preserved")


def _present_startup_failure(message: str) -> None:
    """Show ``message`` in a Nyx message box and wait until it is dismissed.

    The box is explicitly non-modal: a parentless message box is otherwise
    application-modal, and a modal panel is neither listed as an ordinary
    top-level window on macOS nor finished by an application quit request.
    Its single button is also its escape button, so closing the window
    finishes it, and finishing it quits the application.  The event loop runs
    only when this call created the application, as the shell entry does; only
    then is the failure status kept across a native exit of that loop.
    """

    qt = _load_qt()
    QtCore = qt["QtCore"]
    QtWidgets = qt["QtWidgets"]
    application = QtWidgets.QApplication.instance()
    owns_application = application is None
    if application is None:
        application = QtWidgets.QApplication(sys.argv[:1])
    box = QtWidgets.QMessageBox()
    box.setWindowTitle("Nyx")
    box.setText(message)
    box.setStandardButtons(QtWidgets.QMessageBox.StandardButton.Ok)
    box.setWindowModality(QtCore.Qt.WindowModality.NonModal)
    box.finished.connect(application.quit)
    box.show()
    if owns_application:
        try:
            _keep_failure_status_on_platform_exit()
        except (AttributeError, OSError):
            # The message stays visible even where the C library offers no
            # exit-handler registration; only the macOS quit status is at stake.
            pass
        application.exec()


def _report_startup_failure(error: DesktopError) -> None:
    """Report a failure that happened before the desktop window existed.

    A packaged application has no console a person can read, so it presents
    the message natively; a source run writes its standard-error text.  When
    the message box cannot be loaded or shown, the standard-error text is
    written instead.  The caller's exit status never depends on presentation.
    """

    if state._is_packaged_application():
        try:
            _present_startup_failure(str(error))
        except Exception:
            pass
        else:
            return
    _report_desktop_error(_startup_failure_text(error))


def main(argv: list[str] | None = None) -> int:
    """Run the optional GUI entry while retaining the console entry unchanged."""

    parser = argparse.ArgumentParser(prog="nyx-desktop")
    parser.add_argument("--recovery-fd", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--recovery-path", type=str, help=argparse.SUPPRESS)
    parser.add_argument("--parent-liveness-fd", type=int, help=argparse.SUPPRESS)
    options = parser.parse_args(argv)
    if not runtime.desktop_host():
        _report_desktop_error(UNSUPPORTED_PLATFORM_MESSAGE)
        return 2
    if (
        options.recovery_fd is not None
        or options.recovery_path is not None
        or options.parent_liveness_fd is not None
    ):
        # Inherited-object worker arguments belong to the private console
        # helper.  Refusing them here keeps the GUI entry from ever answering
        # a worker request with a second application window.
        _report_desktop_error(
            "nyx-desktop: worker inheritance must run through the private worker entry"
        )
        return 2
    try:
        session = DesktopSession()
    except DesktopError as error:
        _report_startup_failure(error)
        return 1
    application: Any = None
    window: Any = None
    try:
        try:
            qt = _load_qt()
        except DesktopError as error:
            _report_desktop_error(f"nyx-desktop: {error}")
            return 1
        application = qt["QtWidgets"].QApplication.instance()
        owns_application = application is None
        if application is None:
            application = qt["QtWidgets"].QApplication(sys.argv[:1])
        if session.snapshot.status == "configured":
            try:
                session.start_runtime()
            except DesktopError:
                # The same window owns the visible retry path for an incomplete
                # startup or cleanup; do not drop its claims in an error exit.
                pass
        window = _build_window(qt, session)
        window.show()
        window._open_board()
        if not owns_application:
            return 0
        return int(application.exec())
    finally:
        _release_presentation(application, window)
        session.close()


if __name__ == "__main__":  # pragma: no cover - native host entry
    raise SystemExit(main())


__all__ = [
    "ALREADY_OPEN_MESSAGE",
    "APPLICATION_CLAIM_FILENAME",
    "DesktopClaims",
    "DesktopDependencyError",
    "DesktopError",
    "DesktopSession",
    "DesktopSnapshot",
    "DesktopUnavailableError",
    "RECOVERY_CLAIM_FILENAME",
    "SelectionUnavailableError",
    "main",
]
