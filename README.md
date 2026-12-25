# Nyx

Nyx is a development planner: it shows what to build next, what each piece depends on, and whether its code has merged.
It shows plans, progress, and dependencies in a local
browser view. A work item is one specification in its own directory. When work
spans several features or repositories, Nyx helps you see where each item
stands, which pieces depend on one another, and what needs attention next.

Your specifications remain ordinary Markdown files, where you can develop an
idea, describe the intended behavior, and keep the context needed to carry it
through implementation and review. Nyx organizes that work into a board by
project and development stage, giving you an overview without having to open
each specification individually.

You create, edit, and move those files yourself with an editor or your existing
development tools, or you can use an LLM coding agent to help. Either way, the
files remain the shared record of the work, and Nyx provides a consistent place
to follow it. Nyx reads your specifications and displays the result; it does
not edit specifications or move them for you.

![Nyx showing a fictional community-event board in the light theme, with the neighborhood festival card selected.](docs/images/sample-board.png)

*This fictional community-event view shows the board and a selected card in
the light theme. The compact and expanded board views are documented in
[running Nyx](docs/running-nyx.md). The bundled trail-planning software sample
remains available in the [sample walkthrough](examples/sample-specifications/README.md).*

## Following your work items

The board brings work from multiple projects into one view, with project columns
and rows for planning, queued work, implementation, fixes, review, completion,
and archived work. Dependency arrows follow relationships within and across
projects. An arrow shows only an outstanding prerequisite: not merged on `main`,
of unknown merge state, unresolved, or not listed in the served checkouts
document. The work item panel's **Needs** list names the selected card's
outstanding prerequisites, with the reason for each.

Search helps you find work by its title, project, or program—a named group of
related specifications. Mark finished stages in **Settings** and use
**Hide terminal rows** to focus on unfinished work. Uncheck it to reveal finished
rows. A `✦` after a project's name means every clone of its repository, found by
folder name, was clean and synced at the last checkout scan; it is green, yellow
or red from the remote default head's GitHub checks. A missing `✦` is not a
verdict, and the marker has no colour when there are no checks, the lookup is off
or failed, a token cannot read checks, the remote is not GitHub's, or a push
lands between the two calls of one scan
([what it can mean](docs/running-nyx.md#read-and-refresh-the-board)).

The **Repositories** view, chosen with the switch in the header, shows the git
state of your configured checkout folders beside the board: a **Needs
attention** list and each repository's clones and branches. The header search
filters it by repository, checkout, branch and work item names and paths, Code
Status text, and the availability, HEAD and tree words of clone rows (the guide
lists every field). It reads the same state as `nyx checkouts` and changes no
repository. Set the active workspace's checkout folders and GitHub lookup in
the **Settings** panel's **Checkout folders** section. That section writes only
the checkout settings, through the checkout settings `PUT`.
The view is described in [Use the Repositories
view](docs/running-nyx.md#use-the-repositories-view), and the section in
[Change the checkout folders](docs/running-nyx.md#change-the-checkout-folders).

The **Deploy keys** view, chosen with the same switch, reads the local
deploy-key graph file. It shows which repository reads each key, key ages and
last use, and secret-only entries. It draws the graph and a legend and lists
each edge in a table. It never changes the file or contacts GitHub. The view is
described in [Use the Deploy keys
view](docs/running-nyx.md#use-the-deploy-keys-view), and the format is in the
[deploy-key graph format](docs/deploy-key-graph-format.md).

Your plans stay in files you can edit, keep in version control, and use with
other tools. On Linux, Nyx runs locally as a background service and opens in
your browser. On Windows and macOS it runs as a self-contained desktop
application that owns its runtime and shows the same board in the application
window. Setup and runtime state stay account-local, and the board itself
remains a read-only view of the workspace.

## Try the sample

On Linux you need Python 3.12. From the repository root, use the commands below;
virtual environment activation is not required. After starting Nyx, explore the
board before running the final stop command.

Linux (POSIX shell):

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/nyx --setup examples/sample-specifications
.venv/bin/nyx
.venv/bin/nyx --status
.venv/bin/nyx --stop
```

Open **http://127.0.0.1:8765/**. Uncheck **Hide terminal rows**. The API
contract and its implementation are separate whole work items. Select **Plan the
route preview** to highlight its connection to the API contract. Select **Build
the route preview** to highlight its connection to the API implementation. The
[sample walkthrough](examples/sample-specifications/README.md)
explains the fictional software project, its custom stage, and the compact-view
workflow. For a non-programming example, the [workspace guide](docs/workspaces.md)
also shows a fictional community event with a finished permit work item.

Throughout the linked guides, bare `nyx` is shorthand for the console installed
above: `.venv/bin/nyx`. That relative path works from the repository root. When
a guide runs commands from another directory, use the absolute path to that same
console, and quote paths containing spaces.

When files change, Nyx installs the new catalog itself at its next check, within
ten seconds, or at once when you return to the window. Your selection, search and
place on the board stay where they were. Use the stop command above when you are
finished.

Setup saves the workspace location for your account on this host. This setup
choice is separate from the browser's personal
**Hide empty rows and columns** and **Hide terminal rows** preferences, which are
stored only in that browser. The **Settings** panel saves the board row order in the same account-local
configuration, shared by that account's browser and desktop views. The saved order
survives browser reload and a supported Nyx restart, and is keyed by workspace root:
switching from workspace A to workspace B does not apply A's order, while returning
to A restores it. Reordering changes presentation only; it does not rename or move
folders, change completion, approval, dependencies, or execution. If Nyx is
already running with a different setup, stop it before changing the account-local
settings. See [running Nyx](docs/running-nyx.md) for status and configuration
options.

`Completion Prerequisite: UUID` is the one prerequisite row. It names one whole
work item as a prerequisite. A prerequisite is outstanding until the board reads
its target as served merged on `main`. **Settings** holds a
literal set of stage names that you pick beside **Counts as finished**. That
setting decides only which cards are finished rows, which rows **Hide terminal
rows** hides, and the Code Status that `nyx checkouts` reports. Nyx does not
infer a finished row from a row name, row order, cancellation, or Archive. It
never treats a finished stage as evidence verification. The setting is saved in
the account-local configuration for the current workspace root. Another root can
use a different set, and returning to this root restores its own choice.

The same finished-stage selection drives the board's **Hide terminal rows**
control left of **Settings** in the top bar. It starts checked, so rows for
finished stages are hidden until you reveal them, and the preference lives in
the browser like **Hide empty rows and columns**. This is presentation only: it
never changes setup, the catalog, or which prerequisites are outstanding. Every
discovered stage has rows in the catalog; **Hide terminal rows** is the only
control that hides populated stage rows. Unchecking it reveals finished rows and
their cards.

Nyx stores configuration and runtime state in `.nyx` inside your home directory.
This is intentionally a fresh state root: legacy Linux state is neither read nor
migrated, and Nyx does not copy, remove, or fall back to it. Stop Nyx with your
existing installation before upgrading, then rerun setup with the new installation.
Setup saves an absolute workspace path local to that host; rerun setup on each
host using its local workspace location.

## Windows and macOS: the private desktop application

Windows and macOS run Nyx as a self-contained desktop application instead of the
Linux background service. It is a private internal feasibility build, not a
public release, and no support is promised beyond the hosts that were actually
exercised: a hosted Windows Server x64 image and Apple Silicon macOS. Your
operating system may ask you to trust or open the build the first time you run
it.

Build the private artifact from the repository root with the pinned desktop and
build extras. On Windows the build needs Visual Studio 2022 or later, or its Build Tools,
with the MSVC C++ x64 build tools; the block loads that environment so Nuitka can
compile and the deployment tool's `dumpbin` can discover the Qt modules, and it
stops with an error if either is missing:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install '.[desktop,build]'
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) { throw 'vswhere.exe was not found; install Visual Studio 2022 or later, or its Build Tools' }
$vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vs) { throw 'no Visual Studio installation has the MSVC C++ x64 build tools' }
$vcvars = Join-Path $vs 'VC\Auxiliary\Build\vcvars64.bat'
cmd /c "`"$vcvars`" && set" | ForEach-Object {
  if ($_ -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process') }
}
if ($LASTEXITCODE -ne 0) { throw "vcvars64.bat failed with exit code $LASTEXITCODE" }
if (-not (Get-Command dumpbin.exe -ErrorAction SilentlyContinue)) { throw 'dumpbin.exe is not on PATH after loading the build tools' }
.\.venv\Scripts\python.exe scripts\build_desktop.py
```

The build stages `dist\desktop\Nyx\Nyx.exe` on Windows and
`dist/desktop/Nyx.app` on macOS; macOS needs no Visual Studio step and runs the
same virtual environment, install and build commands with `python3.12` and
`.venv/bin/python`. Opening the staged application does not
need a separate Python installation or virtual environment, and there is no
offline-install guarantee.

The first launch shows a workspace chooser. Nyx starts its own runtime and shows
the board in the application window; **Quit**, or closing the only window, stops
that work and exits only after cleanup completes. Use **Change workspace** to
stop, save, and restart; **Cancel** abandons the change and returns to the
current workspace without quitting. Use **Retry** when an incomplete stop or an
unexpected crash recovery is still blocked, and **Close** to finish a blocked
close or a board-display failure. See [running Nyx](docs/running-nyx.md) for
the desktop actions and their limits.

## Track your own work

Create a workspace with a directory for each project, organize specifications
under development stages, and point Nyx at that workspace. A specification is a
Markdown file named `spec.md` in its own directory. Its location supplies its
project and stage; its contents supply its title and other recorded information.

The [workspace guide](docs/workspaces.md) walks through your first specification,
moving work between stages, and adding dependencies when you need them.

Progress and dependency information comes from your specification files. The
work item panel's **Needs** list names the prerequisites still outstanding for a
card. It shows **unresolved target** only when a relationship cannot be resolved.
A card with nothing outstanding has no **Needs** list. The list reports only
recorded relationships and does not imply implementation approval or completion.

## Working with coding agents

An LLM coding agent can help write specifications, update their recorded state,
and move them between stages as part of your development workflow. Give the
agent the same workspace structure and metadata conventions that you use
manually; Nyx reads the resulting files in either case.

This file-based workflow needs no model connection in Nyx. You choose the agent,
its access to your files, and the instructions and review process it follows.
Nyx itself does not launch agents or execute the work described by a specification.

## Documentation

- [Sample walkthrough](examples/sample-specifications/README.md): explore a small project.
- [Your specification workspace](docs/workspaces.md): create and organize your own work.
- [Running Nyx](docs/running-nyx.md): start, stop, check status, and configure board settings.
- [Specification reference](docs/specification-reference.md): metadata, programs, and dependencies.
- [Use the Deploy keys view](docs/running-nyx.md#use-the-deploy-keys-view): read the local deploy-key graph file.
- [Deploy-key graph format](docs/deploy-key-graph-format.md): produce the version 1 file that Nyx reads.

Nyx serves the board on the fixed loopback address without caller
authentication, so other local accounts on the same host can read the catalog
and workspace path, change board settings, and change the active workspace's
checkout folders and GitHub lookup. They can also read the deploy-key file's
contents and path. The browser never edits
specification files; shared or remote hosting is not supported.

## License

Nyx is released under the MIT License; see the LICENSE file in the repository root.
The bundled font nyx/static/Anta-Regular.ttf is licensed separately under the SIL
Open Font License; its terms are in nyx/static/Anta-OFL.txt.
