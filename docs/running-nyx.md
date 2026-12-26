# Running Nyx

[Return to Nyx](../README.md).

Linux runs Nyx as a background service driven by the installed console. Windows
and macOS run a self-contained desktop application that owns its runtime; that
application is a private internal feasibility build, not a public release, and
this guide makes no support promise beyond the hosts that were actually
exercised. The sections below cover both.

## Linux: install and try the sample

You need Python 3.12. From the repository root, these commands use the installed
console directly and require no virtual environment activation. Explore the
board after starting Nyx, before running the final stop command.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/nyx --setup examples/sample-specifications
.venv/bin/nyx
.venv/bin/nyx --status
.venv/bin/nyx --stop
```

Throughout the Linux sections, bare `nyx` means `.venv/bin/nyx`. That relative
path works from the repository root. From another directory, use the absolute
path to the same installed console and quote paths containing spaces.

Nyx reads and displays specifications; it does not edit them or move them
between directories. Setup and runtime commands write account-local configuration
and runtime state. The board's compact preference is separate and belongs only
to the browser.

## Set up a workspace

```bash
nyx --setup path/to/specifications
nyx
```

Replace `path/to/specifications` with your workspace directory. Setup saves its
absolute location for the current account on this host. The browser runs
at **http://127.0.0.1:8765/**.

Run `nyx` again to reuse an already running, ready instance. It prints the same
URL rather than starting a second instance.

## Upgrade or use another host

Configuration and runtime state live in `.nyx` inside your home directory.
This is intentionally a fresh state root: legacy Linux state is neither read nor
migrated. Nyx does not copy, remove, or fall back to those legacy locations.
Stop Nyx with your existing installation before upgrading, then rerun setup
with the new installation.

Saved workspace paths are absolute and local to each host. Rerun setup on every
host using its local workspace location, even when the specification files are
copied or synchronized between hosts.

## Check status and stop

```bash
nyx --status
nyx --stop
```

Status reports the configured workspace and runtime state. It
does not start or reconfigure Nyx. Stopping an already stopped instance is safe.
Both commands are Linux service commands; the desktop application does not
provide them.

`nyx --stop` has five seconds in total: that time covers waiting for any other
Nyx command to finish, sending the stop, and waiting for the running instance
to finish cleanup. If the time runs out once Nyx has started sending the stop,
it prints `nyx: Nyx shutdown timed out; ownership was retained and the outcome
is unknown; check with nyx --status` and exits 1. The instance kept ownership
of the runtime and may still finish stopping, so the outcome is unknown rather
than failed; `nyx --status` is the authority, and you can rerun `nyx --stop`
safely.

If the time runs out before Nyx starts sending the stop, the instance was never
asked to stop: it keeps running and keeps ownership of the runtime. The command
exits 1 with a message for the step it was on. Waiting for another Nyx command
prints `nyx: another Nyx operation is in progress`; running out just after that
wait prints `nyx: control deadline expired`; running out while preparing the
Nyx state directories prints `nyx: Nyx shutdown timed out; ownership was
retained`. Check with `nyx --status`, then rerun `nyx --stop` once the other
command has finished.

### Recover an unreadable runtime record

`nyx --status` reads only, so it is the signal before recovery: a runtime record
that is unreadable or malformed and has no owning instance reports
`Runtime: unknown` with the `runtime state unavailable` diagnostic. While no
instance owns the runtime, `nyx --stop` removes that record exactly as it
removes a valid stale record and prints the ordinary `stopped` result; there is
no separate recovery message. With no owning instance, starting with `nyx` still
refuses while the record cannot be read, and its message names the recovery step
and ends `; run 'nyx --stop' to recover`. Recovery requires that no instance owns
the runtime. For an unreadable record, a live owner still refuses both start and
stop and keeps the record in place. Removal is permanent, because Nyx cannot
distinguish a genuinely damaged record from a temporarily unreadable one.

## Inspect checkouts

```text
nyx checkouts
nyx checkouts --json
nyx checkouts --no-network
```

`nyx checkouts` lists the git checkouts found in the checkout folders configured
for the current workspace: first the lines of the Needs attention list (below),
then one line per clone and one indented line per linked
worktree, in the same order as the document. `--json` prints the full document
instead, and `--no-network` skips every remote check (see below). It works on Linux, Windows and macOS from a Python installation of Nyx;
the packaged desktop application has no `nyx` command. It never starts, stops or
inspects the Nyx service, never launches the desktop application, and cannot be
combined with `--setup`, `--stop` or `--status`; `--no-network` is accepted only
with `checkouts`.

After the attention lines and before the checkouts, a few lines report problems
with the setup itself.
`git missing` means no `git` was found on `PATH`, and `git too_old <version>`
means git is older than 2.36 (without a version when git's answer could not be
read); either way no checkouts are listed. `folder <path> <status>` names a
configured folder that is `missing`, `unreadable` or `not_directory`.
`diagnostic <code> <path>` reports something left out of the list:
`not_a_repository` for a directory that has a `.git` entry but is not the top of
its own repository, and `unrepresentable_path` for a checkout whose path cannot
be shown safely, such as one containing a control character, where the path is
the folder or clone it belongs under, or `null` for a configured folder itself.
`checkout_cache_unreadable` and `checkout_cache_write_failed` report the verdict
cache described below, with the cache file's path: the first means the file was
present but could not be used and was treated as empty, the second means it
could not be updated. Neither changes any verdict or any other part of the
document.

Each clone or worktree line starts with the checkout's path, quoted as a JSON
string. A clone line then shows its availability element (see Availability
below). Every line gives, separated by two spaces, its branch as `branch "<name>"`,
`detached <sha>`, or `unborn "<name>"` for a branch with no commits yet. The
branch, unborn and default names are JSON strings, like paths: `分支-fix` prints
as `"\u5206\u652f-fix"` and `café-fix` as `"caf\u00e9-fix"`. The line then gives
the `staged`, `unstaged`, `untracked` and `conflicted` counts and any `operations`
in progress such as `merge`. A clone line shows, after the availability element, its main worktree's branch and
counts, or `main <status>` when that worktree could not be read; a bare
repository's line has neither. A clone line with an `origin` remote then adds,
separated by two spaces and in this order, four more elements.

- `remote live`, `remote recorded <reason> <time>`, `remote off` or
  `remote failed <reason>`. `live` means Nyx asked `origin` and got an answer;
  `recorded` means it did not get one, and Nyx used the last successful check of
  that remote it had saved, taken at `<time>` (UTC, such as
  `2026-10-23T09:15:00Z`): the reason is why no check was used, either
  `remote_checks_off` when `--no-network` was given or one of the failure reasons
  below; `off` means `--no-network` was given and no check of that remote was
  saved; `failed` means the check did not succeed and none was saved, and the
  reason is one of
  `unreachable`, `not_found`, `authentication_failed`, `timed_out` or `failed`.
  The reason is only a category: no URL, user name, password or error text is
  ever printed.
- `branches <basis> local-only <n>`, followed by `unknown <m>` when a
  comparison could not be made. `<basis>` is `live` under a live check,
  `recorded` under a recorded one and `cached` when the check is off or failed
  with no saved check, whatever the number of local branches.
  `local-only <n>` counts local branches with no same-name branch on `origin`.
  `branches recorded` is the status of the check; under it an individual branch
  that the clone's own newer remote-tracking branch decided is compared on the
  `cached` basis (see recorded values below).
- The default branch, in one of three forms. With a live check:
  `default "<name>" live <relation> cached <relation> tracking live <relation>
  fetched <time>`, comparing the local default branch with the remote's, then
  with this clone's remote-tracking copy, and that copy with the remote's. Under a
  recorded check each comparison with the remote shows `recorded` in place of
  `live`, and one the clone's own newer remote-tracking branch decided shows
  `cached`. Without a check: `default "<name>" cached <relation> fetched <time>`. A
  clone that has never fetched shows `never fetched` in place of
  `fetched <time>`. A clone whose remote has no default branch (an empty remote,
  or one with a detached `HEAD`) shows `no live default`, or `no recorded default`
  when the saved check has none, and one whose default is not known without asking
  the remote shows `no cached default`.
- The pull-request lookup, in one of four forms: `pr live`,
  `pr recorded <reason> <time>`, `pr off <reason>` or `pr unavailable <reason>`.
  It is on every line of a clone with an `origin` remote, and GitHub lookup
  below explains each form. The plain lines show only this summary; each branch's
  pull requests are in the `--json` document.

Whether each local branch is already merged into the remote's default branch
is a verdict, and appears only in the `--json` document: the plain lines
never show a branch's verdict itself, only the Removable summary described
below. In each clone, `verdict_base` names the
default branch the verdicts are judged against, its commit, and its `basis`.
The branch is the default branch named by the check the verdicts rest on: the
live check when it answered, otherwise the saved check. When that check names
none (an empty remote, or one with a detached `HEAD`), and when there is no
check, it is the name the clone's own remote-tracking copy points to, or else the
name every clone of the remote agrees on. A saved check's name is never used
while the live check answered. The `live` basis is the remote's current commit for
that name, taken from the clone itself or borrowed read-only from a sibling
clone that has it (named in `objects_from`). The `recorded` basis is the commit
the last successful check saw for that name, found in the clone or borrowed from
a sibling in the same way. The `cached` basis, "base stale",
is the clone's own remote-tracking copy of that branch, which can be older than
the remote until you fetch; a branch shown as merged against a stale base was
merged into what the clone last saw, which the remote may since have moved
past. A clone with no `origin` remote or no default branch name has no base. So
does a clone that has a default branch name but neither the remote's current
commit for it (in the clone or borrowed from a sibling) nor its own
remote-tracking copy of that branch; a saved check's commit counts as the
remote's current commit here. Every verdict in a clone with no base is
`unknown` with the reason `no_base`. A clone git could not read or that has too
many branches, described below, has no branches, no worktrees and no base, so it
has no verdicts at all. In every other clone, every local branch except the base branch
itself, and every worktree on a detached `HEAD`, gets a verdict: `state` is
`merged`, `not_merged` or `unknown`.

A `merged` verdict names the first rung of this ladder that proved it, tried in
this order. `ancestor`: the branch's commit is already in the base's history, so
nothing on the branch is missing from the base. `pull_request`: GitHub lookup,
described below, lists a merged pull request that proves it. `patch_equivalent`: the branch
has no merge commits and every one of its own commits has a counterpart in the
base with the same change (the same patch identity, whitespace included), as
after a rebase or a cherry-pick. `squash_equivalent`: the branch's whole change
since it left the base has the same patch identity as one commit on the base, as
after a squash merge. Both patch rungs also require that the base commit with the
matching change made it where the branch made it. A patch identity ignores where a
change lands, so Nyx finds the base commit with the same identity (for a squash,
the one with the identity of the branch's whole change) and compares that commit's
change with the branch's, file by file: the commit left the file as the branch's
change leaves it, or, for a text file, merging the branch's change into the file
the commit started from gives the file the commit left. A change that only looks
the same, indented differently or made at another place in a repeated block,
never reads as merged. What the base did to those lines after landing them does
not matter, and a branch with its own root commit, sharing no history with the
base, is judged the same way. Nyx reads objects and merges copies of files in a
temporary directory of its own: it writes to no repository and does not even
touch the modification time of an object file. A branch can still read
`not_merged` when the landing commit left a binary file, a symbolic link or a
submodule differently from the branch, so no content merge applies, or when the
content merge of a text file does not reproduce the file the commit left (a
conflict, a landing resolved by hand, or one made with another diff algorithm
than the default). Nyx tries the eight newest base commits with
the identity, and a match among them proves `merged`; a file over 1 MiB that
landed unchanged needs no content merge, so it does not prevent that. The verdict
is `unknown` with the reason `history_limit`, never `merged`, only when no commit
Nyx tried matched and the check could not finish: a landing that needed a content
merge of a file over 1 MiB, a branch change or a landing that touched more than
5,000 paths, a landing that needed more than 16 content merges, or more than eight
base commits with the identity. `tree_equal`: the branch's file contents are identical to the content of
some commit on the base. `not_merged` has the rung `none`: every rung that could
run found nothing. An `unknown` branch or worktree verdict has no rung and one
of six reasons.
`no_base` is described above. `incomplete_clone` means the clone is shallow or
partial, so only the `ancestor` and `pull_request` rungs run and the others are skipped rather
than fetching missing files. `git_too_old` means git is older than 2.39: the two
patch rungs, `patch_equivalent` and `squash_equivalent`, need 2.39 for exact patch
identities and telling two different changes to the same binary file apart, so they
are skipped, and `ancestor`, `pull_request` and `tree_equal` still run. `history_limit` means the branch or the
comparison was too large to check within the fixed bounds. `deadline` means one
git call reached its 10-second cap or the 60 seconds, less the half second kept
for the cache write, ran out, and `failed` means a git call failed. A shallow or
partial clone shows `incomplete_clone` in preference to `git_too_old`.

Verdicts that took git a long time to compute are remembered in
`~/.nyx/cache/checkouts.json`, so a later run that cannot decide a branch in
time can still answer from them. The same file keeps the last successful remote
checks, described below. The cache is used only when `~/.nyx` already exists; Nyx never creates that
directory for it, and it is created inside `~/.nyx` as `cache/` when first
needed. It stores only verdicts decided in full by git 2.39 or later in a clone
that is neither shallow nor partial, and only for the rungs other than
`ancestor` and `pull_request`, together with the `not_merged` answer. A remembered answer is used
only in place of an `unknown` verdict that this run could not decide for lack of
time, a failed call, a size bound, a shallow or partial clone or a git older than
2.39. It never replaces a verdict the run decides itself, so a warm
run differs from a cold run only where the cold run says `unknown`: the
warm run may give the remembered verdict instead, whatever the reason
(`incomplete_clone`, `git_too_old`, `history_limit`, `deadline` or `failed`).
`history_limit` is a cost bound, not a fact about the branch, and the bound on the
shared comparison depends on the other branches in the clone, which is why a
remembered answer may stand in for it. A warm run therefore does the same git
work as a cold run, spending the time it has left re-checking. It runs the size checks, the merge bases and the shared
comparison for every remaining branch first, then each branch's own checks, its
`tree_equal` rung and the `not_merged` decision finish before the next branch
starts. Both steps take the branches in one order: those with no remembered
answer first, then those with the oldest remembered answer, then the newest. A
verdict the run decides always wins over a remembered one, and a remembered
answer stands in only where that re-check does not finish. Every branch whose
check the run finishes, `ancestor` and `pull_request` aside, is remembered again with the time of
this run, so the oldest answers are re-checked first next time and a clone is
covered a few branches at a time over successive runs, but only within these
limits. A budget that ends inside the shared steps (the size checks, merge
bases and shared comparison) decides no new branch, although remembered answers
still stand in. Branches that can never be remembered, because one of their
steps fails or reaches the 10-second cap or because they are `history_limit`,
are worked first on every run. The 8,192 remembered answers are shared by all
clones, and any beyond them are dropped and recomputed. A run that decides no new
verdict and makes no successful remote check leaves the file untouched; every
successful remote check rewrites it with that check's time. Only a shallow or partial clone, where no check beyond `ancestor` and `pull_request` can
run, looks up first. Under git older than 2.39, the lookup comes after the size
check and the `tree_equal` rung, so a remembered answer never replaces a
`tree_equal` verdict that the cold run decides. A repository's diff attributes
(`.gitattributes` in the tree and `info/attributes`) can make Nyx compare a
file by its blob identity instead of by hunks, which can only make matching
stricter. A `not_merged` they caused is remembered like any other, but it
stands in only for a later `unknown`, so once the attributes are gone a run
that decides the branch reports its own verdict. A file that is
missing, damaged, too large or from another version is ignored. Deleting it costs time,
because the verdicts are recomputed, and it loses the saved remote checks: offline
runs then show only the clone's own fetched refs until a networked run checks again.

The saved remote checks are kept per remote in the same file. For each remote they
hold the whole answer of the last successful `git ls-remote` (its default branch
and every branch tip) and of the last successful `gh` request (for each branch name asked about, the
same-repository pull requests among the newest 10 from any repository), each
with the time the check was started. A successful check replaces only its own half, and a failed
check changes nothing. When two runs save a check of the same remote at once, the
one started later is kept. A saved check dated more than five minutes after the
current time, as a clock that ran ahead can leave, is not believed: Nyx treats that
half as never saved, so the remote is shown as it would be with no saved check,
and the next write of the file leaves it out. All saved checks together are held to 2 MiB, newest first; a
remote whose saved check alone exceeds that is not kept and behaves as if it had
none. A file written by an earlier version of Nyx, which has no saved checks, is
read as empty without a diagnostic and replaced on the next write, so the verdicts
are recomputed once.

The relation is `equal`, `ahead`, `behind`, `diverged`, `differs` (different,
but not counted, as in a shallow clone), `absent` (one of the two branches does
not exist) or `unknown`. `cached` only ever labels a basis, as `live` and `recorded` do; the time a clone
last fetched is always `fetched <time>`. A clone without an `origin` remote shows
`no origin remote` and no branch or default elements. A clone git refused or
could not read shows its path, its availability element (`unknown`) and its status
instead: `unsafe_ownership` when
git refuses it for ownership, `timed_out` when git did not finish in time,
`too_many_branches` when the clone has more than 100 local branches (the default
branch included), and otherwise `failed`. A `too_many_branches` clone is not
examined, so it shows no facts and no verdicts; it stays listed with the other
clones of its remote but lends them no objects and takes no part in choosing
their default branch name. A checkout that could not be read has no Removable
elements.

A branch whose changes a larger sibling appears to carry is folded under that
sibling, so a stack of task branches under one package branch reads as one
group. The `--json` document records this as `contained_in` on the folded
branch, and as a `containment` outcome on the clone. A non-default branch is
contained in another non-default local branch of the same clone when every one of
its own commits, the commits not on the base, is also an own commit of the other
branch, or, for a commit that is not a merge, has a counterpart among the other
branch's own commits with the same patch identity, as after a rebase or a
cherry-pick. A patch-identity match follows the change's patch, not the place it
landed, so it also groups a change whose identical hunk sits at a different
place in the container's own history; the grouping then names a container that
does not hold the change. This is a grouping only, never a statement about
removal. A branch with no own commits
does not fold. The default branch is never a container. The nearest container
wins: a branch folds under the container with the fewest own commits, provided
that container has strictly more than the branch, and a tie goes to the name that
sorts first. Two branches at the same commit never fold into each other, and
two branches that contain each other's changes fold only the smaller. A branch
with more than 2,000 own commits neither folds nor contains. The grouping is
computed fresh on every run and is never remembered. `containment` is one of six
values. `complete`: every branch was examined, and `contained_in` is set where a
branch folds. In every other value no branch is folded, because a partial grouping
would hide the difference between "not contained" and "never checked".
`deadline`: the 60 seconds ran out first, or a single git call reached its
10-second cap. `failed`: a git call failed.
`no_base`: the clone has no base to measure own commits from. `incomplete`: the
clone is shallow or partial, so patch identity cannot be proved. `git_too_old`:
git is older than 2.39, which the patch comparison needs.

Removable says whether deleting a branch or removing a linked worktree would
lose nothing that is not already on the base. It is a fact about data loss, not
a prediction of any cleanup tool's checks: it does not require the main worktree
to be on the default branch, clean or up to date, and it does not read a package's
lifecycle stage. The `--json` document gives every non-default branch and every
linked worktree of a clone a `removable` value, `{removable, blockers}`, where
`blockers` lists in this order every reason it is not Removable and is empty
exactly when it is. The base branch and the main worktree have none, and the
main worktree is never offered for removal. A branch's blockers are
`not_merged`, cleared when the branch is merged into the base; `verdict_unknown`,
cleared when the cause of its `unknown` verdict is fixed: a clone with no base gets
one once it has an `origin` remote and has fetched its default branch, deepening a
shallow clone or upgrading git lifts those limits, and a later run that finishes in
time with no failing git call decides a `deadline` or `failed` verdict, but a branch
too large to check, `history_limit`, stays blocked until its commits are in the
base's history or the branch changes to fit the bounds; `checked_out_in_main_worktree`, cleared by
switching the main worktree to another branch; and, for a linked worktree that
holds the branch, `worktree_not_clean` and `worktree_locked`, cleared by
cleaning that worktree and unlocking it. A branch held by a linked
worktree is Removable once that worktree is, because git refuses to delete a
branch while the worktree exists, and the worktree's own blockers say when
removing it is safe. A branch held by a worktree Nyx does not list reads
`worktree_not_clean` until git no longer registers it. That applies to a
worktree whose path is unrepresentable and to one that another repository
claims. The `--json` document marks the branch `checkout_skipped`. A linked
worktree's blockers are `not_merged` and
`verdict_unknown`, the verdict of the branch it is on, or of its own detached commit;
`not_clean`; and `locked`, cleared by unlocking it. A worktree's `not_merged` is
cleared when its work lands on the remote's default branch and a later run sees
it there. Its `verdict_unknown` is cleared when the cause of the `unknown`
verdict is fixed, in the same ways as a branch's, and a later run then decides it. A worktree on the base branch, or on a branch with
no commits yet, has no branch verdict that shows its commit is merged, so it stays
`verdict_unknown` while it is on that branch. Moving it to another branch or
removing it changes that, and a first commit on the unborn branch gives the branch
a normal verdict on the next run. `not_clean` is cleared by
committing, stashing or discarding any staged, unstaged, untracked or conflicted
file, finishing an operation in progress or removing a stale `index.lock`. Ignored
files never block. A worktree whose directory is gone and that is not locked,
shown with the status `failed` and `prunable`, has no files to lose, so only its
verdict and its lock apply. Git stops calling a locked worktree prunable, so a
locked worktree whose directory is gone reads as unreadable: it is `not_clean` and
`locked`, its branch is `worktree_not_clean` and `worktree_locked`, and its plain
line is `failed  blocker not_clean`. Unlocking it lets a later run read it as
prunable, and then only its verdict and its lock apply. A worktree git could not
read for any other reason is `not_clean` for as
long as it cannot be read, and stays blocked until it is readable again or is
removed; one whose commit cannot be read is `verdict_unknown` on the same terms.
Stashes belong to the
whole clone and are untouched by either removal. A clone's `removable_count`
gives `branches` and `worktrees`, the number of Removable non-default branches
and of Removable linked worktrees. The two are counted separately, so a branch
and the worktree holding it count once each. A clone with no base counts zero of
both.

In the plain output a clone line ends with
`removable <b> branches, <w> worktrees`, equal to its `removable_count`, after
the default facts, a bare repository's included. Each linked worktree line ends
with `removable` or `blocker <first blocker>`, the first entry of its
`blockers`, and this follows the status of a worktree that could not be read:
`failed  removable` is a worktree whose directory is gone and whose branch is
merged. A checkout that could not be read keeps its `<path>  <status>` line and
gains no count. For a clone, its availability element, always `unknown`, stands
between the path and the status; a linked worktree line has no availability
element.

By default `nyx checkouts` is networked: it asks each distinct `origin` remote
once, so clones that share a remote share one answer, and compares against what
the remote has now. It stops waiting after 60 seconds in total; a remote it
could not ask or finish asking falls back to its last saved check, shown as
`remote recorded <reason> <time>`, or, with none saved, to the clone's cached
values, shown as `remote failed <reason>`. When a clone lacks a commit that it needs for a count,
the count may be borrowed read-only from a sibling clone of the same remote
that has the commit; the JSON document names that sibling. Nyx's own SSH runs
in batch mode, so it never stops to ask for a password or passphrase, unless you
configured an SSH command yourself. An SSH command or credential helper that you
configured runs exactly as configured, so whether it asks for input depends on
that configuration. When a remote check runs out of time, Nyx stops git itself
but not the programs git started to reach the remote, such as your SSH command,
a credential helper or git's HTTP helper. Such a program can keep running after
`nyx checkouts` has printed its result and exited, and a prompt it opened can
stay on the terminal until that program ends or you stop it. `--no-network`
makes no network connection at all and answers from the checks that earlier
networked runs saved, shown as `remote recorded remote_checks_off <time>`. A
remote with no saved check shows `remote off`, and its values come from the
remote-tracking branches the clone already has, so they can be older than the
remote until you fetch.

GitHub lookup is on by default: a workspace with no saved checkout settings has it
on, and the **Checkout folders** editor saves the choice with the folders, so a
first save keeps it on unless you clear its checkbox (see [Your specification
workspace](workspaces.md#checkout-folders), which also gives the `github_lookup`
setting for a hand edit). A workspace with no folders reads no repository, so the
default asks GitHub nothing until folders are saved. It needs the GitHub CLI, `gh`,
found in an absolute `PATH` directory (`gh.exe` on Windows) and logged in; without
one the lookup reports `gh_missing` or `not_authenticated` below and the scan
still completes. Nyx uses the login and token variables you already have
and ignores `GH_HOST` and `GH_REPO`. A networked run makes one `gh` request per
GitHub repository, however many clones share it, in the same 60 seconds as the git
remote checks, and `--no-network` makes none. The request only reads: it asks for
the newest 10 pull requests whose head branch has each local branch name of that
repository's clones, and for the default branch head's commit and check rollup
state in the same request. A token that cannot read the head's checks still
keeps its pull requests and leaves the CI state unknown. Whether a remote is on
GitHub is judged from the `origin` URL as configured, even when an `insteadOf`
rewrite sends git elsewhere: the host must
be `github.com` or a `*.ghe.com` host, and the path exactly `owner/repo`. Any
other host, a GitHub Enterprise Server host included, is `not_github` and is never
asked.

The `--json` document gives each remote a `pr_lookup` of `status`, `reason` and
`checked_at`. `live` means GitHub answered this run. `recorded` means no answer was
used and the last successful lookup is shown, with its time. `off` means no
request was made, and `unavailable` means it was tried and failed with no saved
lookup. The reason says why, and what clears it:

- `setting_off`: the workspace saved `github_lookup` as off, so no request is made;
  check the box in the **Checkout folders** editor to turn it on.
- `remote_checks_off`: `--no-network` was given; run without it.
- `not_github`: the `origin` URL is not a GitHub repository by the rule above; it
  clears only when the URL is.
- `gh_missing`: no `gh` was found; install it or put its directory on `PATH`.
- `not_authenticated`: `gh` has no valid login for that host; run `gh auth login`.
- `not_found`: GitHub does not show the repository to that login; it clears when
  the login can see it.
- `rate_limited`: GitHub's rate limit was reached; it clears when the limit resets.
- `timed_out`: `gh` did not answer within 10 seconds or the time left; try again.
- `failed`: any other failure, including an answer Nyx cannot use and a remote
  with no readable clone to ask from.

A saved lookup stands in when the request was not made because of
`remote_checks_off` or failed with any reason except `setting_off` and
`not_github`.

With a lookup, each branch in `--json` lists `pull_requests`: of the
newest 10 pull requests whose head branch has the branch's name, those from the
same repository (not a fork), so fewer than 10 may be listed and an older
same-repository request is not, each with its `number`, `state` and
`head_matches`, which is true
when the request's head is the branch's current commit. The `pull_request` rung
reports `merged` when a merged pull request from the same repository into the
base branch has a head branch that is a local branch at the commit, and its head
is the commit or contains it; the verdict names the request in `pull_request`. A
pull request is never matched on the commit alone, and one whose
`head_matches` is false decides only if it is merged into the base and its head
contains the commit; otherwise the git checks decide as if it were not listed. A
commit no local branch holds takes no `pull_request` rung. The rung is never
remembered in the cache file.

The `--json` document gives each remote a `default_branch` of `name`, `sha` and
`ci`: `name` and `sha` are the default branch name and head commit the live check
named when it answered, else what the saved check named, each `null` when that
check named none. With no check, `name` is the name every clone of the remote
agrees on, or `null` when they do not agree, and `sha` is `null`. `ci` is the
GitHub check state of that head from the same request: `passed`, `pending` or
`failed`, or `null` whenever no state is known from this scan. It is `null` when
there are no checks, the token cannot read them, the GitHub lookup is off or
failed, the remote is not GitHub's, remote checks are off, the remote check
failed or was answered from a saved check, the pull request lookup was answered
from saved facts, or the commit the checks describe is not the head this scan's
live `ls-remote` reported (for example a push between the two calls). The check
state is never saved in the cache file.

Recorded values are the last successful remote check and pull-request lookup of
each remote, kept in the cache file and used when a run is offline or a check
fails. They are labelled `recorded` with the check's time in `remote recorded
<reason> <time>`, `pr recorded <reason> <time>`, `branches recorded` and the
default element's comparisons, and in `--json` `remote.check` carries `checked_at`
only when its status is `recorded`, while `pr_lookup` always carries it. A value
is as old as its time: a branch pushed since is not in it. The clone's own newer
push or fetch takes precedence for the branch comparisons, the local default
branch's comparison with the remote and the verdict base: where the clone's
remote-tracking branch differs from the saved value and its reflog shows an update
at or after the saved check's time, Nyx keeps the clone's own value, on the
`cached` basis. That depends on the clone keeping a reflog for the remote-tracking
branch. It does not see a newer push when reflogs are disabled, when the branch was
deleted with `git push --delete` or the remote-tracking branch pruned with
`git fetch --prune`, or when a force-push moved the remote branch back to an older
commit and left the clone's ref unchanged; the saved value then stands until a
networked run checks again. The comparison of the remote's default branch with the
clone's remote-tracking copy always uses the saved value.

The command is read-only: it changes no repository, takes no git lock, writes
no alternates file and never fetches, so asking a remote leaves every clone as
it was. Its only lasting write is the cache file of remembered verdicts and the last
successful remote checks, which changes no repository: the temporary files that hold the output of git and `gh`, the `gh` request file
and the copies of file contents it compares are made in the system's temporary directory and removed
before it exits. It exits 0 whenever it can print a document, including when git is
missing, a folder is unavailable or a remote check failed; it exits 1 with one
line only when the configuration is unavailable, the document exceeds 2 MiB, or
a temporary file or directory it needs cannot be made, which it reports as
`nyx: checkouts: unable to collect (<reason>)`.
With no folders configured it says `no checkout folders are configured` and
exits 0.

Checkout folders are set per workspace, in the account's configuration record.
The **Settings** panel of the board has a **Checkout folders** section that
changes them and the GitHub lookup; see [Change the checkout
folders](#change-the-checkout-folders). The same record can be edited by hand
when no board is running; see [Your specification
workspace](workspaces.md#checkout-folders).

The `--json` document records the revision of the configuration the collection
loaded as `configuration_revision`, or `null` when no record was loaded. It also
lists, under `folder_suggestions`, the parent folders whose configuration would
bring a package's unseen `Target repo:` checkout into view: each entry gives the
folder's `path` and its `package_count`, the number of packages that one folder
would reveal. A package contributes its parent only when discovery would accept
its target as a checkout (a directory holding a `.git` entry, not a link), no
configured folder already reveals it, and the parent is neither the filesystem
root nor already configured. The entries are in natural path order. The list is
empty when the package scan is unavailable, and it is read from the filesystem
alone, so git's availability cannot change it.

### Served checkout state

The Linux service and the private desktop application answer requests for
checkout data at the same loopback address that serves the board. The answer is
an object with two elements: `checkouts`, the document `nyx checkouts --json`
prints, and `remote_checks`, the schedule and the last check. A request is
answered from the latest finished collection, kept in memory: the document's
`observed_at` is that collection's time, and a `recorded` value keeps the time
of the check it came from, so the answer says how old it is. Once a document
exists, a request is answered at once from it; a collection runs behind the
answer and the request does not wait for it. The exception is the first request
after a settings save: the served document was collected under the settings
from before the save, so that request waits for a collection that reads the new
settings. A checkout folders save and a board settings save both mark their
inputs changed, so the collection that follows either one starts at once,
outside the interval below.

The cycle is request-driven. While something requests checkout data, Nyx starts
one collection at most about every three minutes, counted from the start of the
last one, and every collection scans the configured folders and checks their
remotes network, with the GitHub lookup when it is enabled. While nothing
requests checkout data, Nyx makes no network call. A board page requests
checkout data while it is open, including while its window is hidden, so an
open board is what keeps the cycle running. With no checkout folders
configured, a collection reaches no repository and makes no network call
either. One collection runs at a time, and at most one waits: a request that
needs a document while one runs shares that collection instead of starting
another.

The first request of a runtime waits for a collection, because there is no
document yet. A collection that fails before a document exists answers with
its category, and every request for about a minute after it started is answered
with that category without starting another collection; the first request after
that minute starts the next collection, which clears the category if it
succeeds. Once a document exists, a failed background collection does not
replace it: the old answer keeps serving, and a failed collection is not
retried automatically before its next due time.

`remote_checks` reports the schedule and the last check. `state` is `running`
while a collection is in flight or waiting and `idle` otherwise.
`interval_seconds` is 180, and `next_due_at` is when the next collection falls
due, or null when the next request starts one. `last` is null until the
runtime's first collection finishes; then it gives that collection's
`started_at` and `finished_at`, its
`outcome` (`completed` or the category of a failed collection), and, after a
completed collection, each remote's key with its `check` and `pr_lookup` status
and reason.

Serving never fetches: a collection reads the configured folders with read-only
git calls and asks each remote with `git ls-remote`, exactly as `nyx checkouts`
does, so it leaves every clone as it was.

When Nyx cannot answer with a document, or is starting or stopping, the request
fails with one category, and each clears in its own way:

- `checkouts_unavailable`: Nyx is not accepting checkout work yet or is
  closing; it clears once Nyx serves the request again. The request also fails
  while Nyx cannot read the account's configuration record, because the record
  is malformed or unreadable; it clears once the record is readable again. It
  also fails when Nyx cannot start or contain the worker that collects the
  data; it clears once a collection worker starts.
- `checkouts_cancelled`: Nyx is stopping and dropped the collection; it clears
  when the service or application starts again.
- `checkouts_failed`: the collection failed unexpectedly; it clears when a
  later collection publishes a document.
- `checkouts_timeout`: the collection did not finish within its budget
  of 60 seconds; it clears when a later collection finishes in time.
- `checkouts_output_too_large`: the collection's document exceeded the 2 MiB
  bound; it clears when a later collection's document fits. A collection worker
  that crashes reports `checkouts_failed` instead.
- `checkouts_protocol_error`: the collection returned a document Nyx could not
  read; it clears when a later collection returns a valid one.

A check that fails reports its category as `remote_checks.last.outcome` until
the next check finishes.

### Baseline and base drift

A package header may carry `Baseline: <commit>`: the default-branch commit the
work started from, written as a full 40 or 64 character lower-case hex ID (a
short ID, upper-case letters or a name is `invalid`, and no value is `absent`;
`Sanity Baseline:` is a different field and is never read as this one). The
package's `baseline` in `--json` holds `status` (`declared`, `invalid` or
`absent`), `sha` (set exactly when declared), `drift` and `checkout`.

`drift` compares the Baseline with the base the target clone judges its verdicts
against (`verdict_base`), in the shape of the other comparisons. It is present
only for an unfinished package with a declared Baseline whose target is a `clone`
or a `worktree`, when git is available, and is otherwise null. Its `relation`
is `equal` when the Baseline is the base commit; `behind` when the base has moved
past the Baseline, which is the "base moved" case; `ahead` or `diverged` when the
Baseline holds commits the base lacks, as with a stale cached base or a Baseline
off the default branch's history; `differs` when no count can be made, because
the target clone is shallow or partial, no clone holds the Baseline commit, a call
failed or, on a `cached` base, the count could not start; `unknown` when the 60
seconds or a single call's 10-second cap ran out, or any other git call could not
start; and `absent` when the
clone has no base or could not be read. Counts are made read-only. When the
target clone lacks the Baseline commit, a sibling clone of the same remote may
lend it, named in `objects_from`. Drift is computed on every run and never saved.
The `basis` is the base's: `live`, `recorded` or `cached`.

`checkout` places the checkout itself against the same two commits. It holds
`sha`, `vs_baseline` and `vs_base`, and is null exactly when `drift` is.
`sha` is the commit C: the head of the worktree the target names, or of the
clone's main worktree when the target is the clone, and it is null when that head
cannot be read (a missing or unreadable worktree, or no commit yet), in which case
`vs_baseline` is `unknown` and `vs_base` is `unknown` or, with no base, `absent`.
`vs_baseline` compares C with the Baseline. It is `equal` when C is the
Baseline, with no git call. Otherwise it is `unknown` when the clone is shallow or
partial or unreadable, or when the check that the clone holds the Baseline commit
could not settle; `differs` when a complete clone lacks the Baseline commit; and,
when the commit is held, `ahead` (C holds commits the Baseline lacks), `behind`
(the Baseline holds commits C lacks) or `diverged` (both) from one count. A count
that failed, ran out of time or found no difference between distinct commits is
`unknown`. It never takes the relation absent, and its basis is always `cached`.
`vs_base` compares C with the base the clone judges its verdicts against. It is
`absent` exactly when the clone has no base and `equal` when C is the base
commit, with no git call. Otherwise it is `unknown` when the clone is shallow or
partial or unreadable; then one count gives `ahead`, `behind` or `diverged`, and
`unknown` when the count ran out of time or, on a `live` or `recorded` base,
never ran; any other count that failed, or found no difference between distinct
commits, is `differs`, which on a `cached` base includes a count that never ran.
`vs_base` carries the base's basis (`live`, `recorded` or `cached`).
Neither comparison has an `objects_from`. Each count is one read-only
call per distinct commit and Baseline, or commit and base, and is recomputed on every run
and never saved.

### The merge fact of a work item

Each package in `--json` carries `merged_on_main`, the answer to whether that
package's own branch has reached the default branch. Every listed package carries
it, a finished package and a package whose target is not a clone or a worktree
included. The collection computes it on every run and never saves it.

`merged_on_main` takes one of these three values:

- `merged`: the package's Code Status is `merged`. Without a Code Status, it reads
  `merged` when a merged request into the repository's base names its branch on a
  clone or worktree target.
- `not_merged`: the package's Code Status is `in_progress`, `pr_open`,
  `awaiting_merge`, `no_commits_yet` or `superseded`.
- `unknown`: the package's Code Status is `unknown`, or its branch is not usable.
  A package with no Code Status and a usable branch reads `merged` only through a
  merged request, and `unknown` otherwise.

A branch is not usable when it is the default branch, when it does not apply, or
when the package declares none. Nothing here reads a stage or follows a successor.
A package that declares neither `Target repo:` nor `Branch:` is not listed at all.

### Availability

Every clone line starts, right after its path, with an availability element, and
`--json` gives each clone `availability` with a `state`, its `reasons` and
`assigned_to`. The state answers whether the clone is ready to start new work:

- `free` (shown as `free <rank>`): nothing prevents starting there. The rank counts from 1 among the
  free clones of the same repository, nearest first (see Ranking).
- `assigned` (shown as `assigned <path>[,<path>]`): nothing prevents it, but an unfinished package
  targets the clone (its `Target repo:` is the clone, or a linked worktree of it).
  The paths are the packages', quoted as JSON strings. Finish or retarget the
  package to clear it.
- `occupied` (shown as `occupied <reason>[,<reason>]`): the main worktree holds something. The reasons
  appear in this order. `not_on_default_branch`: the main worktree is on a branch
  other than the default branch (only judged when the default branch's name is
  known); switch it back. `detached_head`: it is on a detached `HEAD`; check out
  the default branch. `linked_worktrees`: the clone has linked worktrees, a
  prunable one included; remove them. `uncommitted_changes`: it has a staged,
  unstaged, untracked or conflicted file; commit, stash or discard it.
  `operation_in_progress`: a merge, rebase or similar operation is under way;
  finish or abort it. A bare repository can only have `linked_worktrees`.
- `unknown`: nothing can be said. An `unknown` clone lists no reasons.

The state is decided in this order. It is `unknown` when git could not read the
clone, when a clone with a working tree has a main worktree that could not be
read, or when the package scan is unavailable. Otherwise it is `occupied` when
there is any reason. Otherwise it is `unknown` when the clone has a working tree
and no default branch name is known. Otherwise it is `assigned` when an
unfinished package targets it, and else `free`. A clone with no `origin` remote
and one untracked file therefore shows `occupied uncommitted_changes`, not
`unknown`, even though its default branch name may be unknown.

A bare repository is read only through a linked worktree in a checkout folder.
With none it gets no clone line; a directory whose `.git` is itself a bare
repository is a `failed` clone and `unknown`.

**Ranking.** Free clones of one repository are ordered by how their local default
branch compares with the remote's default head (the live or recorded answer, else
the cached one; a clone without a local default branch ranks as `absent`): the
relation `equal`, then `behind`, `ahead`, `diverged`, `differs`, `unknown` and
`absent`; then by the total number of commits apart, a clone whose count cannot
be made last; then by path. A default branch that is ahead ranks after one that is
behind because its extra commits are unique work, not a clean start. The first
free clone in the list is the best place to start. `--json` lists each
repository's free clones in this order as `free_clones`.

### Needs attention

The top-level `attention` list holds what a person should act on, one item per
row to look at, and the plain output prints it first, one line per item. With no
live or saved remote answer, as on a first `--no-network` run, the list rests on
the clones' own fetched refs and can differ from a networked run's. Items are
grouped in classes, in this order, and within a class by code in the order
listed, then clone path, worktree path, branch name and first package path. With
no item the output starts
with `attention none`. An item line is

```text
attention <code> ["<clone>"] [worktree "<path>"] [branch "<name>"] [packages "<path>"[,"<path>"]] [count <n>] [pr <n>]
```

and shows only the elements the item sets: each path and name is quoted as a JSON
string, `packages` are the package directories, `count` is the number the code
defines and `pr` is an open pull request's number. In `--json` an item also gives
its `class`, its `repository` (the remote key of the group holding the item's clone, or, for
`awaiting_merge`, of the branch entry's group; null for a group without `origin`
and for items naming no clone or entry) and its null or empty unset fields. Every item clears itself when its
cause is gone and a later run sees that.

*Unique work* is what, as far as this run can tell, exists only on this
machine:

- `branch_unpushed` (clone, branch, count): a branch holds commits its remote
  branch lacks (`count` of them), counting only a branch other than the default
  branch (only judged when the clone has a base) that no other branch contains
  and that is not already merged. This includes a branch that has diverged from
  its remote copy, which a plain push rejects. Push it (after reconciling a
  diverged branch with its remote copy), or merge or delete the branch.
- `branch_not_pushed` (clone, branch): the same, but the branch has no copy on
  the remote: the live or saved answer says so or, with neither, this clone
  holds no remote-tracking branch for it, even if the remote has one. Push it.
- `default_branch_ahead` (clone, branch, count): the local default branch holds
  `count` commits the remote's default branch lacks. Push or reset them.
- `stash` (clone, count): the clone has `count` stashes. Pop or drop them (applying a stash keeps it).
- `uncommitted_changes` (clone, worktree, count): a worktree, the main one
  included, has `count` changed files (the staged, unstaged, untracked and
  conflicted counts added, 0 when only an operation is in progress) or an
  operation in progress. Commit, stash or discard them, or finish the operation.

*Awaiting merge*:

- `awaiting_merge` (branch, packages, pr): a branch raises this item under the
  rule stated in Code Status of specification packages below. The `pr` element
  is present when a pull request is open. It clears when the work is merged.

*Cleanup ready*:

- `removable` (clone, count): the clone holds `count` Removable branches and
  linked worktrees together, but the count leaves out a branch an unfinished
  package of this clone or a sibling clone still uses, and a worktree on it. Remove
  them. Finishing such a package lifts the exclusion, so the count then rises.

*Base moved*:

- `base_moved` (clone, worktree, packages, count): an unfinished package's base
  has moved past its Baseline by `count` commits (drift `behind`). Bring the work
  up to date and set the new `Baseline:`, or finish the package. Any other drift
  raises nothing, so a base that moved but could not be counted is not listed.

*Configuration* is something to fix before the rest can be trusted:

- `target_repo_missing` and `target_repo_not_git` (packages): an unfinished
  package whose `Branch:` does not say `not applicable` names a `Target repo:` inside a configured
  checkout folder where nothing exists or no git checkout is the top level. Create
  the clone or correct the header. A target outside the folders raises no item,
  because a specification root shared across machines names paths of other
  machines; neither does an `invalid` target.
- `branch_invalid` (clone, worktree, packages): an unfinished package whose
  `Target repo:` is a clone, or a linked worktree of one, has a `Branch:` value
  that is not a branch name; correct the header. A package whose target is not
  such a checkout raises no item for its branch.
- `upstream_mismatch` (clone, branch): a branch's upstream is not the same-named
  branch of `origin`; set it again.
- `never_fetched` (clone): the clone has never fetched; fetch.
- `no_origin_remote` (clone): the clone has no `origin` remote; add one.
- `checkout_unavailable` (clone): git could not read the clone (its line shows the
  status); fix the cause. A linked worktree that cannot be read raises no item.
- `finished_stages_not_configured`: the workspace selects no stage under **Counts
  as finished**, so no package is finished; select one. While the package scan is
  unavailable only `package_scan_unavailable` is listed, not this item.
- `package_scan_incomplete`: some specification could not be read whole; make it
  readable.
- `package_scan_unavailable`: the workspace has no specification root or Nyx
  cannot read it; set one.

### Code Status of specification packages

The `--json` document also lists, under `packages`, every specification package
whose `spec.md` header has a `Target repo:` or a `Branch:`, and gives a package
that declares a branch a Code Status: one line saying where its branch work
stands. A package has a Code Status only when its target is a `clone` or a
`worktree` and its branch is found in a readable clone or on the remote. A
relative, missing or invalid target, a target outside the checkout folders, git
missing or too old, a branch that is the repository's default branch, and a
branch found nowhere all leave it empty. The plain lines show a package only by its path: after `assigned` on the clone
line it is assigned to, and in the attention lines that name it. The Code Status
text and the rest of the package record are in the `--json` document, and a
package that has a Code Status also shows that text on its board card.
`package_scan.status` is
`unavailable` when the workspace has no specification root or Nyx cannot read it,
and then no package is listed. It is `complete` when Nyx read every specification
whole, and `incomplete` when some specification could not be read whole. A package
whose `spec.md` cannot be read is not listed in `packages`, so an `incomplete` scan
means a package may exist that the list does not show; rule 3 below never concludes
`awaiting merge (no PR)` on an `incomplete` scan. `package_scan.finished_policy` is
`configured` or `not_configured`, as described below.

**On the board.** A card whose package has a Code Status shows it as a
tag under its folder name, holding exactly the text
`nyx checkouts --json` gives for that package; the browser shows what it is
served and rebuilds nothing. That text comes from Nyx's last successful checkout
scan: while a board page is open Nyx rescans about every three minutes, and the
line updates on its own. The line is part of the card's
search text. It is hidden while Nyx has no scan to serve, and the issues panel
then says `Code Status unavailable`. It is also hidden, with no message, while
the board displays a configuration other than the one the scan was made under.
A board settings save on the same page keeps it hidden until that save's own
checkouts read answers with a scan of the new configuration. The page requests
that read at once. A checkout folder save on the
same page keeps it hidden only until that save's own checkouts read answers with
a scan of the new folders, which the page requests at once, and the page installs
the new catalog itself. When a checkouts read is already in flight at the save,
the page sends no read of its own, and the line follows at the next ten-second
check instead. After a configuration change saved elsewhere, such as
settings saved from another page, the scan arrives first and the line stays
hidden until the next check installs the new catalog.

Each listed package also has a `baseline` (see Baseline and base drift above).
When every package that names a branch in its repository is finished and reads
`awaiting merge (no PR)` or `PR #N open`, and the package scan is complete, the
branch also appears in the Needs attention list, as one `awaiting_merge` item
that lists those packages. A finished package that shares its branch with an
unfinished one in that repository, or that is listed by an `incomplete` scan,
raises no item.

**Matching.** Nyx uses the package's `Target repo:` whole, as the path of a
checkout, not only its last path component (the browser still shows just the last
component). The path must be absolute. It names a clone, or a linked worktree of
a clone, when it is the same directory as that checkout, judged by the
directory's device and inode, which a symbolic link or a different letter case on
a case-insensitive filesystem does not change. A filesystem that reports no inode
compares the real path instead, with the host's case normalization. The package's `target` says what it found:
`clone`, `worktree`, `missing` (no such path), `not_git` (a path that exists but
is not the top level of a git checkout), `outside_folders` (a git checkout that
is not in any configured checkout folder), `invalid` (a value that is not an
absolute path), `absent` (no `Target repo:`), or `unchecked` (git is missing or
too old). A package that declares
`Branch: name` is matched to the local branches named exactly `name` in the
readable clones of its target's repository, meaning the clones that share one
`origin` remote; a clone with no `origin` remote is a repository of its own. The
same name in another repository is never matched, so seven repositories may each
use `spec/fictional-lantern-festival` without confusing one another. Only
clones whose status is ok are searched. Any other clone, whether git could not
read it or refused it, as for a clone with too many branches, contributes no
branch and is not seen: work on the branch inside it changes neither the other
clones' matches nor any package's Code Status. A branch that is
the repository's default branch is never a package branch: the package's `branch`
status is `default_branch` and it has no Code Status. The default branch is the
repository's known default branch name or, when that is unknown, the base a
readable clone judges its verdicts against; Nyx assumes no name. A package that
declares a branch found in no readable clone and not on the remote has no Code
Status either. In the `--json` document each local branch lists the packages it
serves: those that name it and those that name a branch it is folded under (see
the grouping above).

Several packages can name the same branch of the same repository, for example an
archived package beside the one still active. They share the branch, and each has
its own Code Status. A package counts as finished only when its stage folder is
one of the stages selected under **Counts as finished** for the workspace (see
[Your specification workspace](workspaces.md#mark-finished-work-items)). That
setting decides finished rows, **Hide terminal rows** and this Code Status, and it
decides no prerequisite. The stage's name, the `Status:` header and the package's
other fields play no part. With no stage selected,
`package_scan.finished_policy` is `not_configured` and no package is finished.

**Remote copy.** Besides the local branches, the branch may have a copy on the
remote. Under a live check it is the remote's own answer. Under a recorded check
it is the saved answer, unless a clone of the repository holds its own
remote-tracking branch that differs from the saved one and moved at or after the
saved check (see recorded values above); the newest such clone answers. When
there is no answer at all, the copy is read from the remote-tracking branches that
the readable clones hold: the one that moved last supplies the commit, and a
remote-tracking branch whose move time cannot be read ranks below every one that
has a move time. Fetch times play no part. When no readable clone holds the
remote-tracking branch, the copy is `unknown`, never `absent`: without an answer
Nyx cannot tell a branch that was never pushed from one that no clone recorded.
Only a live or saved answer says `absent`. The copy is `present`, `absent` or `unknown`. A repository with no `origin` remote
has no remote copy.

In the `--json` document each `package_branches[]` entry carries the copy's
verdict as `remote_verdict`. It is null exactly when there is nothing to decide:
the repository has no `origin` remote, the copy is not `present`, or the copy's
commit is the tip of a local copy of the branch. A present copy at a commit no
local copy has is decided by a merged, same-repository pull request into the
default branch whose head is that commit, or else by the same ladder in a clone
that holds the commit, judged against that clone's base. Two `unknown` reasons
belong to this verdict alone: `objects_missing`, when no clone of the repository
holds that commit, and `ambiguous_tip`, when a clone does hold it and the commit
lies on the default branch's first-parent history, where a fast-forward merge and
a branch pushed with no commit of its own look alike. A branch or worktree verdict
never carries either reason.

**Reading a Code Status.** Each copy has a verdict (see the verdicts above): a
local copy has its own, and a present remote copy has the verdict of one of its
local copies at the same commit, or else its own `remote_verdict`. A branch that
exists only on the remote gets a verdict from a clone that holds its tip, or from
a merged pull request whose head is its tip; with neither it reads `merge state
unknown`. A remote copy at a commit no local copy holds is therefore judged on
its own, even when a local copy is ahead of, behind or diverged from it. A copy
whose verdict is `unknown`, such as a branch in a clone with no base, counts as
neither merged nor not merged. The first of these rules that matches
decides the text, and the order matters:

0. At least one local copy exists, every local copy is a branch with no commit of its
   own, and the remote copy, if there is one, is at the commit of one of them:
   `no commits yet`. A local copy has no commit of its own when its
   reflog holds exactly one entry, the branch's creation (`branch: Created from ...`),
   and its tip is among the latest 5,000 commits of the default branch's first-parent
   history. This rule comes before rule 3, so a finished or superseded package whose
   branch has no commit reads `no commits yet` too. Rules 1 to 4 keep
   their numbers.
1. Every copy is merged: `merged · cleanup pending (N worktrees)`, where N counts
   the distinct checkouts that have the branch checked out, the package's own
   target included. When none does, it reads `merged · cleanup pending (N
   branches)`, with N the number of local copies. A single one reads `1 worktree`
   or `1 branch`. When no local copy exists there is nothing to clean up, so it
   reads plain `merged`.
2. A pull request for the branch is open in the lookup's listing (live or saved;
   it needs the GitHub lookup): `PR #N open`, with the highest open number, and
   ` · N unpushed` after it only when the push state below is unpushed.
3. Some copy is not merged, and then:
   - every package that names the branch in this repository is finished:
     `awaiting merge (no PR)`; Nyx concludes this only when it read every
     package, so when a specification could not be read (`package_scan.status` is
     `incomplete`) a package that may share the branch is unseen and this rule
     never matches;
   - otherwise, the package has a well-formed `Superseded By:` header, whether or
     not its successor exists: `superseded · branch retained`;
   - otherwise: the push state.
4. Any other case, because a copy could not be judged: `merge state unknown`.

An archived package therefore reads its push state, not `awaiting merge`, while a
package that names the same branch is still unfinished.

The push state is `not pushed` when the remote copy is absent; `N unpushed`, with
N the largest number of commits any local copy is ahead of its remote copy, when
a local copy is ahead of or has diverged from it; `pushed` when every local copy
equals or is behind its remote copy; and `push state unknown` otherwise.

When the branch is also checked out in a working tree other than the one the
package's `Target repo:` names, the text ends with ` · in <name>, <name>`: the last path
component of each such checkout, in natural order. If the whole text with every
name written out would be longer than 1,024 UTF-16 code units, it says ` · in N other
worktrees` instead. The `--json` document keeps every path.

**Limits.** These follow from what Nyx computes today.

- When the check for a branch with no commit of its own did not run, because its
  reflog read or its first-parent listing was cut by the time limit or failed, or
  because the branch moved during the run, that copy counts as unknown in rules 1
  to 4 and can never make the package read `merged · cleanup pending ...`. With no
  other deciding copy the package reads `merge state unknown`; a copy of the same
  branch that is not merged, or an open pull request, still decides by rules 2 and
  3.
- A fresh branch whose reflog gained any other entry (renamed, reset with
  `git branch -f`, or fast-forwarded to a newer default head) reads
  `merged · cleanup pending ...`, like a branch that was merged.
- A branch checked out from a remote branch that was fast-forward merged reads
  `no commits yet`.
- A clone with no branch reflog, such as a bare repository or one with
  `core.logAllRefUpdates=false`, or whose reflog has expired, reads
  `merged · cleanup pending ...` for such a branch.
- A branch with no commit of its own that is 5,000 or more first-parent commits
  behind the default branch reads `merged · cleanup pending ...`.
- A package branch whose copy exists only on the remote and whose commit is on the
  default branch's first-parent history, within the newest 5,000 commits, reads
  `merge state unknown` unless a merged, same-repository pull request into the
  default branch whose head is that commit proves it merged: without that proof,
  the commit is either a branch fast-forward merged or one pushed with no commit
  of its own, and a remote-tracking branch cannot tell which. A commit older than
  that bound is not read against that history, so it stays merged.
- A clone whose status is not ok, such as one git could not read or one with too many branches, is not seen (see matching above).
- With no live or saved remote answer, a branch deleted on the remote stays
  present at the tip of any clone that has not pruned it, so a deleted branch
  reads by the verdict of the clone that still holds its tip: the deletion shows
  only once a networked run answers.
- With no live or saved remote answer, a branch that was never pushed reads
  `push state unknown`; until a networked run answers.

## Choose board row order

When account settings are available, the toolbar includes a collapsed **Settings**
panel whose **Board** section holds a row-order editor. It lists the literal stage
names known to the current workspace. Use
**Move up** and **Move down** to arrange them, then choose **Save**. Save writes
the order to this account's configuration and the board applies it without moving
any folders or changing work item state. The saved order is shared by this
account's browser and desktop views, survives browser reload and a supported Nyx
restart, and is kept separately for each workspace root.

**Cancel** discards the unsaved moves and unsaved completion choices and performs
no write. **Reset** clears the current root's row order and completed-stage set;
the board then follows the canonical inventory order. An absent saved stage name stays in the editor
as a retained literal, marked as unavailable, but it produces no board row. A new
eligible stage that is not yet saved follows the saved names and is appended in
canonical inventory order. If the settings service cannot load, the board remains
usable in canonical inventory order and shows **Reload board settings** so you
can retry. A conflict or reload-needed Save requires that reload, which replaces
the unsaved draft with the current saved order. Any other failed Save leaves the
prior saved order and unsaved draft in place so you can retry.

The same collapsed **Settings** panel also lists **Counts as finished**
beside every literal stage name. Select the stages whose names count as finished,
then choose **Save** to persist the row order and completion policy together.
**Cancel** drops both kinds of unsaved change; **Reset** clears the
current root's row order and completed-stage set. Saved names that are
temporarily absent remain available in the panel as literal settings,
marked as unavailable when appropriate. If settings cannot be loaded, choose
**Reload board settings** to retry. After a successful save, Nyx refreshes the
catalog only when its configuration revision matches the saved settings before
showing changed dependency results; a conflict or failed refresh keeps the last
valid board and tells you to reload or retry.

When board settings are saved elsewhere, such as from another tab, a page picks
up the change the next time it applies a board update. Without unsaved changes
it loads the saved settings. With an unsaved draft it keeps the draft, disables
**Save**, and shows "Board settings changed elsewhere. Reload board settings to
replace this unsaved draft." Choose **Reload board settings** to replace the
draft with the saved settings; Nyx never discards the draft on its own.

**Click empty space to deselect** is a separate checkbox in **Settings**.
It starts unchecked, so clicking a selected card again clears the selection.
When checked, clicking an empty cell, row label, or other empty board space
also clears it; clicking another card selects that card. The choice applies
immediately and is saved in this browser when storage is available. It remains
available if saved board settings cannot load. **Save**, **Cancel**, and
**Reset** affect the saved row settings, not this checkbox.

Selecting a stage as finished also marks its rows as terminal on the board. The
**Hide terminal rows** checkbox left of **Settings** in the top bar starts
checked. It hides finished rows until you reveal them, and the choice is stored
in the browser like **Hide empty rows and columns**. This grouping is
presentation only: it does not change setup, the catalog, or which dependencies
count as satisfied. Every discovered stage remains in the catalog; uncheck
**Hide terminal rows** to reveal finished rows. This is the only control that
hides populated stage rows.

## Change the checkout folders

The **Settings** panel holds a **Checkout folders** section for the active
workspace's checkout folders and its GitHub lookup. The section is shown unless
the server offers no checkout state at all. Opening the panel loads the saved
folders, each listed with a remove button. Type an absolute path in **Checkout
folder path** and choose **Add** (or press **Enter**); the list changes only as
a draft until you choose **Save checkout folders**, and **Cancel checkout
folder changes** drops the draft. Under the path field, **Add** buttons offer the
parent folders that would bring a package's unseen `Target repo:` checkout into
view, each with the number of work items it would reveal (`Add /home/me/code (3
work items)`); these are the `folder_suggestions` of the document, offered once
a scan is ready, and a folder already in the list is not offered. The checkbox
**Look up pull requests with the GitHub CLI (gh)** is the workspace's lookup
switch described under [Inspect checkouts](#inspect-checkouts). It is checked
for a workspace with no saved settings; clear it to turn the lookup off for this
workspace.

A save is checked by the server. A folder it refuses stays in the draft with its
reason beside it (`This folder does not exist.`, `This path is not absolute.`,
`This path is not a folder.`, `This folder cannot be read.` or `This is not a
usable path.`) and the status line says `The checkout folders were not saved. Fix
the marked folders and save again.`; nothing was saved. A folder that is already
saved is not refused for being missing, so a list keeps saving while one of its
drives is away. The saved list is sorted and keeps each folder once, so the list
shown after a save can differ in order from the draft. Saving an empty list
stores no folders and removes the workspace's saved settings, so the lookup
returns to its default, on; when the box was cleared before the save, the editor
adds `With no folders the pull-request lookup setting is not kept.` to its saved
message.

When the record changed after the editor loaded it, such as a save from another
page, the save is not applied. (A running board does not notice a hand edit of
the record, and a save from the editor overwrites it; stop Nyx before editing by
hand, as [Without the board](workspaces.md#without-the-board) says.) Your draft
stays, and the status
says `Save not applied: the checkout folders changed elsewhere.` (or, when the
saved folders cannot be compared, `the saved checkout folders are not available
to compare`) beside **Reload checkout folders**, which replaces the draft with
the saved folders. An editor with no draft reloads quietly when it sees a
changed record, and one with a draft says `The checkout folders changed elsewhere.`
and offers the same reload. While that reload is offered, the list, the path
field, the suggestions and the checkbox take no edits; **Cancel checkout folder
changes** still drops the draft. The **Board** section and this one share one
record revision, so a board settings save never marks a folder draft as changed
elsewhere, and a folder save never marks a board settings draft.

A successful save installs the new catalog on the page and asks at once for a
scan of the new folders, so the view shows them without waiting for the next
scan. When a checkouts read is already in flight at the save, that read answers
with the folders as they were, the page sends no second read, and the view shows
the new folders at the next ten-second check. The first folder save writes a schema 4 record. A Windows or macOS desktop
application built before this version refuses a schema 4 record, so rebuild the
desktop application at this version before the first save there; see [Your
specification workspace](workspaces.md#checkout-folders).

## Windows and macOS: the private desktop application

The desktop application is a self-contained build; it does not require users to
install Python or create a virtual environment. It is a private internal
feasibility build, not a public release, and there is no offline-install
guarantee. It has been exercised on a hosted Windows Server x64 image and on
Apple Silicon macOS; it is not a claim about every Windows or Intel Mac client.
Your operating system may ask you to trust or open the build the first time you
run it.

### Build the private artifact

From the repository root, install the pinned desktop and build extras and run
the build driver.

On Windows the build needs Visual Studio 2022 or later, or its Build Tools, with the MSVC
C++ x64 build tools (the **Desktop development with C++** workload). The block
loads that toolchain's environment with `vswhere` and `vcvars64.bat` before the
build: Nuitka compiles with it, and the deployment tool uses its `dumpbin` to
discover the Qt modules the application depends on. If the toolchain or
`dumpbin` is missing, the block stops with an error instead of building.
Windows PowerShell:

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

macOS (POSIX shell):

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install '.[desktop,build]'
.venv/bin/python scripts/build_desktop.py
```

The driver stages `dist\desktop\Nyx\Nyx.exe` on Windows and
`dist/desktop/Nyx.app` on macOS, together with the private worker helper and the
board resources. Open the staged executable or application bundle directly; the
staged build resolves its own dependencies and does not run from the source
checkout.

### Open, change, recover, and quit

The first launch shows a workspace chooser. Select the workspace directory and
save it; Nyx starts its own runtime and displays the board in the application
window's embedded web view. There is no detached daemon behind the window and
no `nyx --setup`, `nyx --status`, or `nyx --stop` on these hosts; those options
report that the desktop application has no lifecycle commands.

The controls above the board change with the state of the window. The
workspace-root field and **Save workspace** appear only while choosing a
workspace, and **Change workspace** is hidden while choosing.
Hovering the status text shows it in full.

- **Change workspace** stops the current work, saves the new workspace, and
  restarts. An incomplete stop keeps the previously saved workspace and shows a
  visible **Retry** rather than mixing the two workspaces.
- **Cancel** appears only while changing a saved workspace, and is hidden at
  the first launch. It discards the replacement choice and
  returns to the current workspace without quitting; the current board keeps
  running and nothing is saved.
- The recovery button appears only when there is something to recover, and
  reads **Retry** or **Close**. **Retry** repeats a stopped workspace change or
  a runtime start.
- If the board cannot be displayed, the window stays open with the message
  "Nyx board could not be displayed; choose Close", the recovery button reads
  **Close**, and the board's work keeps running until you choose. If the board
  then loads successfully again, the window leaves the failure screen and shows
  its usual controls.
- **Close** finishes a blocked close or a board-display failure: it stops the
  work and closes the window once the work has stopped. If cleanup is still
  blocked, the window stays open, reports that Nyx workers are still stopping,
  and keeps **Close** available to retry.
- **Quit**, and closing the only window, request the same visible shutdown. The
  window exits only after its owned cleanup has finished. After a board-display
  failure they stop the board's work the same way **Close** does.
- **Close**, **Quit**, closing the window, **Save workspace**, and **Retry**
  return at once and keep the window responsive while Nyx's work stops or
  starts. The window shows what it is waiting for ("Closing Nyx; waiting for
  its work to stop", "Changing workspace; restarting Nyx work", or "Retrying;
  waiting for Nyx work") and disables the other actions until that finishes.
  The window closes once cleanup finishes; if cleanup is incomplete, it stays
  open, reports that Nyx workers are still stopping, and keeps **Close**
  available to retry.
- **Quit** stays available while Nyx is working. During a workspace change it
  takes effect as soon as it can: before the new workspace is saved, the change
  is abandoned and the previous workspace stays saved; after it is saved, the
  new workspace stays saved and its work is stopped before the window closes.
- One application owns the account on this host. A separately launched second
  process reports that Nyx is already open and exits without changing state;
  normal operating-system activation of the running application still works.
  The packaged application shows that message, or a startup failure such as
  `Nyx is unavailable`, in a Nyx message box and exits when the box is
  dismissed. A source run prints the message to standard error instead.
- After an unexpected crash, reopening visibly blocks the runtime start and
  workspace changes until the former workers have terminated, then permits
  **Retry**. An incomplete recovery stays visibly blocked rather than reported
  as successful.

### Desktop limits

The application serves the board on the fixed loopback address without caller
authentication, so other local accounts on the same host can read the catalog and
workspace path, change board settings, and change the active workspace's checkout
folders and GitHub lookup. They can also read the deploy-key file's contents and
path. It does not edit specifications. It has no automatic startup, auto-update, remote
or shared hosting, cross-host configuration synchronization, or agent
execution. Configuration and runtime state still live under `.nyx` in your home
directory. The private worker helper can also collect checkout state, although
the application itself neither requests nor shows it. That collection needs
`git` in an absolute directory on the `PATH` the application starts with: the
helper searches that `PATH` only, so with a `git` your terminal can run but the
application cannot, its checkout document reports `git missing` and lists no
checkout. Add the directory holding `git` (`git.exe` on Windows) to the
environment that starts the application. On macOS, an application opened from Finder searches
the fixed `PATH` macOS gives it, `/usr/bin:/bin:/usr/sbin:/sbin`, where `git` is
a Command Line Tools placeholder: the collection checks the developer tools
before it starts that `git`, so without them its checkout document reports `git
missing` and lists no checkout instead of raising the installer prompt on every
refresh. Install the Command Line Tools with `xcode-select --install` in your own
shell, or start the application from an environment whose `PATH` names a
complete `git`. On Linux the desktop application refuses to start and
directs you to use the `nyx` console entry instead.

## Maintainer: record cloud-placeholder behavior

Hosted CI cannot provide OneDrive or Dropbox placeholders, so a maintainer runs
this procedure once on a Windows host with both providers enabled and keeps the
filled record as the evidence. It changes no Nyx setting and no specification
content; use a disposable test folder inside each provider's sync folder.

Nyx treats an entry as a link when `os.lstat` reports a symbolic link or the
`FILE_ATTRIBUTE_REPARSE_POINT` bit (`0x400`) in `st_file_attributes`. A cloud
placeholder can carry that bit, so the record decides whether Nyx hides or
refuses placeholder content.

**Setup (once per provider).** Create `<sync folder>\nyx-probe\specs` holding
one repository folder, one stage folder inside it, and one package folder
inside that containing a file named exactly `spec.md`
(`specs\<repository>\<stage>\<package>\spec.md`; a card exists only for such
a file). Also create an empty `<sync folder>\nyx-probe\empty` folder. Wait until the
provider reports the files as synced.

**States (repeat for each provider, OneDrive then Dropbox).** Set the state on
the `specs` folder, the repository folder and `spec.md`, then record the table before
each Nyx observation:

| State | How to reach it |
| --- | --- |
| Online-only | OneDrive: **Free up space**. Dropbox: **Make online-only** (Smart Sync). |
| Pinned | OneDrive: **Always keep on this device**. Dropbox: **Make available offline**. |
| Hydrated | Open the file so the content is downloaded, without pinning (OneDrive **Free up space** and Dropbox **Make online-only** both undone). |

**Fields to record (Python, for each of the workspace root `specs`, the
repository folder and `spec.md` itself, per provider and state).** Run `os.lstat(path)` and record
exactly these values:

| Field | Record |
| --- | --- |
| `st_file_attributes` | Value in hexadecimal, plus whether bit `0x400` (reparse point) is set |
| `st_reparse_tag` | Value in hexadecimal, or `absent` if the attribute does not exist |
| `stat.S_ISDIR` / `stat.S_ISREG` | `True` or `False` for the root and entry |
| `stat.S_ISLNK` | `True` or `False` |
| Other attribute bits | Whether `0x1000` (offline), `0x400000` (recall on data access) and `0x40000` (recall on open) are set |

**Nyx observations (same provider and state).** Save the root as the
workspace and open the board, then record for each row below what Nyx shows.
The code expects the following when the reparse bit is set on the root. Save
refuses the root. The desktop shows `Nyx workspace could not be validated`,
and any previous workspace stays in place. This host has no `nyx --setup`.
When Save refuses the root, record the remaining observation rows (board,
cards, issues panel, repository folder, `spec.md` entry, header reading) as
`not reached`. The descendant expectations that follow apply only to a root
without the reparse bit. A reparse repository or stage folder is skipped
silently if its name ends in `.md`. Any other one is reported as an
incomplete-discovery issue. A reparse `spec.md` still produces a card,
carrying a nonregular-anchor diagnostic. The record states
whether each state matches those expectations.

| Observation | Record |
| --- | --- |
| Save with `specs` as the workspace root | Accepted or refused, and any message shown (expected for a reparse root: refused with `Nyx workspace could not be validated`) |
| Board after Save | Cards listed, or `not reached` when Save refused the root |
| Cards listed | Card count against the number of specifications that exist |
| Workspace or refresh issues panel | Present or absent, and the issue codes and paths shown |
| Repository folder entry | Listed, skipped silently, or reported as an issue |
| `spec.md` entry | Card present or absent, and the diagnostic shown (expected for a reparse file: card with a nonregular anchor) |
| Reading a card's specification header | Content shown, or the unreadable or nonregular anchor message |
| Open a card, then refresh | Whether either action downloads the file (provider status changes to hydrated) |
| Empty `empty` folder as a control | Accepted with zero cards and no issue panel |

Close the record with one line per provider and state naming the observed
behavior as `matches the code expectation` or `differs`, quoting the differing
values. A difference is a finding to file, not a documentation change.

## Read and refresh the board

Use **Search** to search card metadata, including work item titles, projects,
and program names. The board draws an arrow only for a prerequisite that is
outstanding. A prerequisite is outstanding when it is not merged on `main` or
its merge state is unknown. It is also outstanding when its target did not
resolve or the served checkouts document does not list its target. Column depth,
lane planning, the eight-lane cap and card positions still read every declared
prerequisite. A card therefore does not move when a prerequisite merges.

Selecting a card emphasises its drawn and dashed outstanding arrows and marks
only the cards at the other end of those connections. Selecting a provider that
is merged on `main` marks no dependent, because its merge satisfies every
connection to its dependents. To see a provider in a finished row,
uncheck **Hide terminal rows**.

A card with no outstanding prerequisite turns teal and says "No outstanding
prerequisite." as its start text for a screen reader. Neither signal depends on
what the board displays or on what the search hides.

A column heading ends in `✦` when the project's repository is clean and synced;
hover it to read "Repository clean and synced as of", the local time of the
checkout scan it comes from and, when the GitHub check state is known, `; CI
passed`, `; CI pending` or `; CI failed`. The marker is green, yellow or red from
the remote default head's GitHub checks. The project's repository is found by
folder name: every served repository with a checkout folder named exactly like
the project,
with all of its clones, including those under other names. Each clone must have
no uncommitted or untracked files, no operation in progress, no index lock, no
stash and no linked worktree, hold no local branch but the default, be on it,
and have it at the commit a live check of `origin` just reported.

When the project has several repositories, any `failed` makes the marker red
whatever the others; otherwise any `pending` makes it yellow, including beside an
unknown one; it is green only when every repository is `passed`, and it has no
colour when one is `passed` and another unknown. Unknown never counts as passed.
The marker has no colour, and its words are just the time, when no checks are
known: there are no checks, the GitHub lookup is off or failed, a token cannot
read checks, the remote is not GitHub's, or a push landed between the two calls
of one scan.

The marker is the only one, so its absence is not a verdict. A column can lack it
because something is left to clean up or sync; a sibling clone holds work; no
checkout folder is named like the project; the repository has no `origin`, or
its remote check failed or was answered from a saved check; no scan is ready yet,
or the served one was made under another configuration; or something is unknown
board-wide, which removes every marker: a configured checkout folder that cannot
be read, a checkout path Nyx cannot represent, or an unreadable clone with no
remote. The marker appears on the board only, not in **Repositories**, the work
item panel or `nyx checkouts`.

Right-click a card to copy the full directory path of its work item. Nyx shows
a brief confirmation beside the card when the copy succeeds.

Each card shows its title, the name of its folder (the column and the row
already name its project and stage; hover for the whole filepath) and, as tags,
a target folder that differs from its project, its Code Status, one tag for
each **Needs attention** item that names it (except an item awaiting its merge,
which the Code Status states, and a moved base, which the baseline line draws),
and, when the checkout can be placed, a baseline line. The line is a small strip: `B`, the Baseline;
`C`, the commit checked out in the target; and `M`, the remote main head. Main's line
runs from the fork, the dot where the checkout left main, to `M`. An arm rises from
the fork to `C` and is counted by the checkout's own commits, and main's commits
since the fork are counted along main's line. The Baseline is a ring on main's line
at its place: around the fork when it is there, left of it when older, right of it
when newer and past `M` when beyond main; counts beside it say how far. No ring is drawn
when the Baseline is off main's history or its place cannot be worked out; the line's words say so.
A count that cannot be read or was not taken shows `?`, and an underlined
count comes from main's cached copy. Colour carries the meaning and no count decides it. `C` takes its colour from the
checkout against its Baseline alone: green when it is at the Baseline, yellow when it
holds commits of its own, red when it lacks the Baseline and grey when that cannot be
computed; the arm carries the same colour. `M` and the line to it
take their colour from the checkout against main: green when it is none behind, yellow when it is behind and grey
when that cannot be computed. The ring takes its colour from the Baseline against main in
the same way: green, yellow or grey, never red. With no base, main is unknown: `M` is
red and its line a dashed grey line. `C` is always a solid dot, and a check
mark in `C` a line whose `C`, `M` and `B` are all green. The base-moved item is not a
tag; it still shows in the work item panel and in **Repositories**.

The **work item panel** on the left shows the selected card in brief. A left or
right click on a card fills it; a left click on the selected card clears it,
and a right click never does. Under the title the panel shows the package path
on one line, which names the project, stage and folder. It then lists the work
item's status and program, and its target folder when that differs from the
project. Each part appears only when the specification declares it. After
those, **Needs** lists the card's outstanding prerequisites. The **Code** part
then shows what the last checkout scan says of the work item, each part only
when the scan has it: its Code Status, the target repo when the target is
not matched to a clone or worktree, its branch, the attention items that name it,
the baseline line with its words, and the other checkouts of the work item. The
**Code** part follows the same rule as the Code Status tag below and is absent
while that tag is hidden. Everything else sits in one **All fields (N)**
disclosure after **Code**, where `N` counts the rows it opens. It is closed by
default and holds every reported field, the Package ID and the Code rows the
panel does not show above: the matched target repo, the branch's remote copy,
merge verdict and pull requests, and the Baseline with how far the base has moved
past it. The closed **All fields**
disclosure ends with the baseline line's legend naming `B`, `C`, `M`, the fork, the
arm, the main count, the ring and its places, `?` and the cached underline. It is not drawn
when it would hold no row. It stays open or closed as you left it for as long as
the page is open, across selections and scans, and is not remembered afterwards.

**Needs** names exactly the selected card's outstanding prerequisites, read
from the full catalog. An entry is a link that selects the prerequisite's card
when the board displays that card, and plain text when it does not. Each entry
states its reason: "not merged", "merge state unknown", or "unresolved
target". A prerequisite in a row that **Hide terminal rows** removes adds "in
a finished row, hidden" after the merge words. The search box changes neither
the list nor whether an entry is a link. A card with nothing outstanding has no
**Needs** list.

A prerequisite whose branch was deleted reads "merge state unknown" while
[GitHub lookup](#inspect-checkouts) cannot read its merged pull request: the
workspace saved the lookup as off, `gh` is missing or not logged in, or the
repository is not on GitHub. With the lookup on and answering, Nyx reads the
merged pull request, and the word can then clear.

Keyboard focus inside the panel is kept whenever the panel is rewritten: a
relationship link stays focused and so does the **All fields** summary, and
focus otherwise returns to the panel title. **Hide details** collapses the panel
to a strip and **Details** opens it again; the choice is remembered in this
browser like the other display preferences. The panel belongs to the board and
is not shown in **Repositories**.

Nyx checks for changed information every ten seconds, and at once when you return
to the window. A changed catalog is installed at the next check, at most ten
seconds after the change, without any button. Your selection, keyboard focus,
scroll position, search and **Settings** draft are kept, and the cards that
changed are marked for a few seconds.

A card whose package has a Code Status shows a Code Status tag under its
folder name, holding the same text `nyx checkouts --json` gives for that package.
Nyx reads it from its last successful checkout scan, and it rescans about every
three minutes while a board page is open, so the line updates on its own;
**Search** covers it. While Nyx has no scan to serve, no card
shows a line and the issues panel says `Code Status unavailable`. With no scan
served, every declared prerequisite is outstanding. The board then draws every
arrow, and only a card that declares no prerequisite is teal.
The lines are
also hidden, with no message, while the board displays a configuration other
than the one the scan was made under: after a board settings save on the same
page, until that save's own checkouts read answers with a scan of the new
configuration, or until the checkouts read that a checkout folder
save on the same page requests answers with a scan of the new folders (or, when
a checkouts read was already in flight at the save, until the next ten-second
check), and, after a configuration change saved elsewhere, until the next check
installs the new catalog.

An explicit completion policy decides finished work only. It decides which cards
are finished rows, which rows **Hide terminal rows** hides, and the Code Status of
a package. It decides no prerequisite: a prerequisite is outstanding until the
board reads its target as served merged on `main`, and hiding a finished row
changes no dependency result. No stage is finished automatically because it is
called `Done`, `Cancelled`, or `Archive`, and a finished stage is a recorded
workflow assertion rather than evidence verification.

The **Hide empty rows and columns** checkbox starts checked. It compacts only
the currently displayed catalog, and its value is persisted in browser local
storage when available. If browser storage is blocked or full, Nyx keeps the
preference in memory for the current page and safely falls back to checked on a
new page. This preference never changes setup, the workspace, or the catalog.

The **Hide terminal rows** checkbox uses the same contract. It starts checked and
hides the rows for the stages the account marks as finished, and its value is
stored in the browser the same way. Unchecking it reveals those rows without
changing setup, the catalog, or the saved completion policy.

Search filters cards and their visible dependency rails without changing the
project and stage axes. Compact view does not override **Hide terminal rows**.
Each project column reserves at most eight arrow lanes.

Lane planning reads every declared relationship, merged or not, so a merged
relationship can hold a lane that an outstanding one needs. An outstanding
relationship that gets no arrow lane is drawn, dashed, while either of its
cards is selected. Cards do not print their
relationships. The work item panel's **Needs** list names every outstanding
prerequisite of the selected card.

Incomplete or unavailable dimensions remain visible with an
`incomplete / unavailable` notice; Nyx does not compact them as if they were
empty. If a refresh returns malformed data, Nyx reports the refresh failure and
retains the last valid displayed board and browser-local preference.

Choose **Light**, **Dark**, or **System** from the theme menu to suit your display.
A theme change follows other open tabs. The compact view (**Hide empty rows and
columns**), **Hide terminal rows**, and **Click empty space to deselect** apply
per tab until reload: another open tab keeps its current choice until it reloads. The chosen view, **Hide quiet repositories** and whether the work item panel is open are remembered the same way.

## Use the Repositories view

The board header has a **Board**, **Repositories** and **Deploy keys** switch. **Repositories** shows
the same checkout state that `nyx checkouts` prints, read from Nyx's last
successful checkout scan: the repositories under your configured checkout
folders, their clones, branches and linked worktrees, and the work items whose
`Target repo:` or `Branch:` names them. The view shows this state. It never
changes a repository or a specification file. The active workspace's checkout
folders and GitHub lookup are set in the **Settings** panel, not in this view.
Its **Checkout folders** section saves them and asks for a scan of the new
folders, so this view shows them without waiting for the next scan.
[Change the checkout folders](#change-the-checkout-folders) describes that
section. [Inspect checkouts](#inspect-checkouts) explains what each value means,
including the explanation of every code the view shows, which this section does
not repeat. While **Repositories** is shown, **Search** keeps the repositories
that match what you type, ignoring case, and hides the others (the field's hint
changes to match). A repository matches by its name, default branch, any clone
or linked worktree name or path, any branch name, the path of any work item it
serves and that work item's Code Status text, the availability, HEAD and tree
words of any clone row, the HEAD words of a linked worktree, and the status
words of a clone or linked worktree that could not be read. Search still matches
the availability words of a clone and the word `clean` of a clone with no
uncommitted changes, though no cell shows them any more (the Availability column
is gone and a clean checkout reads "—"). No other column is searched: the
default branch against the remote, the branch and stash counts, cleanup, merge
verdicts, remote copies, pull requests and a linked worktree's tree words do not
make a repository match. Search hides the lines that do not match and does not
open one that does. The quiet line is counted by the same words: while a search
is entered it counts only the quiet repositories that match, and it is hidden
when none match. **Hide empty rows and columns** and **Hide terminal rows** give
way to **Hide quiet repositories**. Switching views never waits for an update: the board is
always current, and every check reads the latest served scan, which Nyx renews
at most about every three minutes.

The line under the heading says how current the page is: `Local state` with the
time of the scan, `Remotes not checked yet` or `Remotes checked` with a time (or
`Last remote check failed` with its category and time), `Next check about` a
time or `Next check at the next refresh`, and whether pull request lookup is
live, recorded, off or unavailable. When the scan was made under different
settings from the board shown, the line adds `Collected under different
settings from the board shown.` Nyx checks the remotes itself at most about
every three minutes while a board page is open, which is what `Next check about`
counts toward. It reads `Checking remotes…` while the check runs. Only one check
runs at a time.

The view marks how fresh a value is only where it can be old. A comparison with a
remote says whether it is `live`, `recorded` with the time (`recorded 14:05`) of
the check it came from, or `cached`. A clone whose default branch is compared
from its cached copy of the remote says once on its row how old that copy is,
`cached, fetched 12 min ago`, or `cached, never fetched`; when the latest check
failed, the comparison adds `(latest check failed: remote unreachable)` with the
reason it gave. Local
values (HEAD, working tree, branch counts) carry no label of their own, because
every one of them was read at the scan time that the line's `Local state` gives.

Each repository is one line that opens and closes its table; repositories start
closed. The line gives the repository's name, its default branch and clone count
(`main · 3 clones`), pills and a short summary of how many clones are in use or
assigned and how many live work items it serves. A coloured left edge carries the
repository's state, and the line has no separate state mark. The edge is red when
the scan names work that exists only on this machine (commits not on the remote,
a branch never pushed, a default branch ahead of its remote, a stash, or
uncommitted changes or an unfinished git operation in a checkout), amber when
something waits on you (a finished branch not merged, something ready to clean up,
a moved base, a setup problem, or a default branch behind its remote), green when
work is active and safe (a clone is in use or assigned, or a live work item targets
the repository, and nothing is red or amber), and grey when the repository has
none of these. The edge takes the most serious state the repository has, in the
order red, amber, green, grey. A red pill is marked ✕ and an amber pill ⚠. The
pills count branches, never files, and each shows only when its count is above
zero: `✕ N branches local only`, `⚠ N branches to merge or clean up`, and three
pills without a count, `✕ changes only on this machine` (a stash, or changes on a
checkout that is on no branch, shown only when the line has no `✕ N branches local
only` pill), `⚠ worktrees to clean up` (a removable linked
worktree that names no branch) and `⚠ main behind remote`, with the repository's
own default branch name. Pressing a pill opens the repository and moves focus to
the first matching attention item, or for the behind pill to the first clone whose
default branch is behind. No part of the page is a legend: the colours and marks
are described here, and every pill and cell states its own meaning in words.

**Needs attention** comes first as a bar of pills with page totals, each shown
only when it has items: `✕ N branches local only` (or `✕ changes only on this
machine` when that count is zero), `⚠ N branches to merge or clean up`,
`⚠ worktrees to clean up` and `⚠ N repositories behind remote`. Pressing a pill
opens or closes its list below the bar. The red pill lists the `Work only on this
machine` items; either amber branch or worktree pill lists the `Finished, not
merged` and `Ready to clean up` items together; the behind pill lists each
repository whose default branch is behind, and selecting one opens that
repository and moves to its first behind clone. Items of the `Base moved` and
`Setup problems` classes stay listed below the bar under their class headings.
Each list has one sentence per item. Selecting an item moves focus to what it
names. An item that names a clone and a branch opens the repository and that
clone's **Details**, opens any folds above the branch and focuses the branch's
row. An item that names a clone only focuses that clone's **Details** button, or
its row when the clone could not be read. An item that names a linked worktree
focuses that worktree's own row under its clone (the clone's row when it is the
main worktree). An item that names a repository and a branch but no clone focuses
the branch's row in that repository's **Work item branches**, and the line when
no such row exists. An item that names work items has a **Show on board** button
for each of them whose card the board shows, which switches to the board and
selects that card. A work item in a finished row that **Hide terminal rows**
hides has none until you uncheck that box on the board and return.

Opened, a repository shows a caption line with its remote check, pull request
lookup and free clones, listed best place to start first (the ranking is in
[Inspect checkouts](#inspect-checkouts)), then the **Work item branches** table
and the clone table. The view leaves out every work item that is finished and has
nothing left to act on: a work item in a stage that counts as finished appears
only while it has a Code Status, which then names a merge still to make or a
branch or worktree still to remove. Such a work item adds no branch row, no
package name and no search text, and does not make its repository quiet. When the
remaining work items name branches of the repository, the **Work item branches**
table has one row for each branch they name. The row shows its remote copy,
merge verdict, pull requests and work items. Each work item it names has
**Show on board** while the board shows its card. A branch keeps its row when a
listed clone holds it or its remote copy reads `on the remote` or `unknown`. A
branch only the remote holds therefore keeps its row. A branch that no listed
clone holds has no row when its remote copy reads `not on the remote`. A branch
of a repository with no remote has no row either, because no copy exists. Such
a branch has no row only while every listed clone of the repository could be
read. A branch pushed since the last check appears after the next check.
The clone table has five columns:
**Checkout**, **HEAD**, `Local main vs remote main` (with the repository's own
default branch name), **Uncommitted changes** and **Branches**. A cell with
nothing to report shows a muted `—`. Coloured phrases are red for uncommitted
changes or an unfinished operation, a default branch ahead of or diverged from its
remote, `N local only` and `N stashes`; amber for a default branch behind its
remote, `N awaiting merge` and `N merged, removable`; and green for `N in
progress`, which are pushed branches of a work item that is still unfinished. Each
branch takes at most one phrase, in that order. A branch of a finished work item is
never green. Without a red or amber phrase it takes no phrase, and the **Cleanup**
column in **Details** names what blocks its removal. A merge verdict reads `merged` with the proof that decided
it (such as `tip is in main` or `pull request #7 merged`), `not merged`, or `merge
state unknown` with the reason. A `merged` verdict is green in **Work item branches**,
in **Details** and in the work item panel's **All fields**. **Details** opens a clone's row to show its
path, branches, linked worktrees and work items. The branch and linked-worktree
tables there each end with a **Cleanup** column. That column names what blocks a
branch or worktree that is not removable, such as `not merged`, `merge state
unknown` or `its worktree has changes`. A branch that another branch contains is
listed under **Folded branches**, which you open on demand.

Repositories that need nothing are quiet: one clone that can be read and is free,
its default branch equal to its remote, and no stash, linked worktree, other
branch, live work item or attention item. With **Hide quiet repositories**
checked, the quiet repositories are replaced by one line reading `N quiet
repositories hidden` with a **Show** button, which clears **Hide quiet
repositories**; clear it yourself to show each quiet repository as a line of its
own. A repository that is grey but not quiet, such as one with two idle clones,
stays shown. While **Repositories** is shown the view refreshes in place on every
scan: the repositories, folds and rows you opened stay open, and focus and scroll
position stay where they were. While the board is shown the view is not redrawn;
switching to **Repositories** draws the latest scan. At a narrow width the tables
stack, each cell labelled by its column, so the page needs no sideways scroll.

When there is nothing to read, a panel explains why instead of a list: `This
Nyx server does not serve checkout state.`; `Checkout state is unavailable:`
with the category and when it clears; or, for a scan that ran, a **Checkout
setup** panel listing a missing Git, a configured folder that does not exist,
cannot be read or is not a folder, a GitHub CLI that was not found, and the
scan's own diagnostics. With no folders configured the panel says `No checkout
folders are configured. Choose Checkout folders in Settings to add one.` and the
panel holds no control of its own. The **Settings** panel's **Checkout folders**
section is where you add one, and
[Checkout folders](workspaces.md#checkout-folders) also describes the hand edit
for use without the board.

## Use the Deploy keys view

The header switch offers **Board**, **Repositories** and **Deploy keys**.
**Deploy keys** shows the local deploy-key graph file that any tool can
produce. The switch offers the view also when no deploy-key file exists. The
view reads the file through the local server without changing it and never
contacts GitHub. The file format is described in the
[deploy-key graph format](deploy-key-graph-format.md).

Nyx looks for the file at `$XDG_STATE_HOME/deploy-key-graph/graph.json` when
`XDG_STATE_HOME` is set to an absolute path. Otherwise it reads
`~/.local/state/deploy-key-graph/graph.json` under the account's home folder.
The same rule applies on every platform, from the environment of the Nyx
process. Nyx ignores a relative `XDG_STATE_HOME` value and uses the home
default.

The view shows one of the five file states: `absent`, `unreadable`, `invalid`,
`unsupported` or `ready`. An `absent` state gives the checked path and says any
tool can produce the file. The `unreadable`, `invalid` and `unsupported` states
give the checked path and the reason or version, and the view shows no stale
graph for a broken file. A failed request shows an unavailable message, and the
next check reads the file again.

A `ready` file shows the collection date and its age. Each shown date has an age
against the current time, and an unchanged file refreshes those ages in place
every ten seconds. No age changes a row's colour or adds a warning threshold.

The view draws one box for each node and one connector for each ordered pair of
nodes. Each node id is its box label, wrapped inside the box when needed. The
connectors point from the repository that is read to the repository that reads
it. Boxes for `repository` nodes are solid, and boxes for `unknown` nodes are
dashed. A solid connector means one key, a double connector means two or more
keys, and a dashed connector means no key. A rail connector is read only, a
warning connector is read and write, and a muted dashed connector is a secret
with no key.

The legend to the right has the headings **Colour: access**, **Line style:
keys**, **Boxes** and **Arrows**. It names **Read only**, **Read and write**,
**Secret with no key**, **Solid: one key**, **Double: two or more**, **Dashed:
no key**, **Repository** and **Not identified**. It says the arrows point from
the repository that is read to the one that reads it. Hovering an edge row
dims every other connector.

Below the drawing, the edge table has one row per edge in file order. Its
columns are **Repository read**, **Read by**, **Key title**, **Access**,
**Added**, **Last used (as of collection)**, **Reader known from** and **Secret
in**. A secret-only row shows its key and no key details. The table's node ids,
key titles and key text appear as they do in the file. Access reads **Read only**
or **Read and write**. Added and Last used show a local date and its age against
now. Last used reads **Never** when the file holds no last use. Reader known
from reads **title and secret**, **secret** or **Unknown**. Secret in joins the
store names with commas, or shows a dash when the list is empty.

The view requests the file only while it is shown: on showing, on each
ten-second check, and on window focus or return. One request is in flight at a
time. While **Deploy keys** is shown, **Search**, the board-only controls and
the work item panel are hidden. The search query is kept for the other views.
Switching away and back keeps the search query and the board filter.

## Capture and review the fictional example

The checked-in images use only fictional data. Three show the complete
community-event fixture listed in the [workspace guide](workspaces.md): four
`spec.md` work items (Queue/festival, Done/permit, Needs_Fixes/cleanup, and
Under_Development/event-site), and two `.gitkeep` empty dimensions. The fourth,
`docs/images/sample-repositories.png`, adds the fictional checkout fixture
described below. Create that
disposable workspace outside the repository, configure it with
`nyx --setup <fixture-root>`, and start Nyx through
its normal local server and scanner. Do not use a private workspace for a public
example.

Use an isolated temporary account home outside the repository for every fixture
setup, start, status, and stop command and the browser session. Set
`XDG_STATE_HOME` to a folder inside that home for every fixture command and the
browser session. Then no deploy-key file of the owner's can be read. Stop the
owner's Nyx instance first, record the SHA-256 of the owner's
`.nyx/config/config.json`, and verify that `/api/workspace` reports the fixture
root before saving board settings. After visual acceptance, stop the isolated
instance, remove its temporary home, and confirm the owner's configuration hash
is unchanged.

Capture the views from the running browser at a `1600 × 1200` viewport. Use a
fresh browser context so the compact preference starts checked and **Board** is
the selected view. Before saving the
first image, open **Settings**, use the row-order editor to move **Queue**
above **Needs Fixes**, check **Counts as finished** beside `Done`, and choose
**Save**. Keep that saved account-local order and completion policy, and keep
**Hide terminal rows** checked for all three board images.

Before each capture, inspect the live `/api/catalog` response: the workspace
diagnostics in `discovery_diagnostics` must be empty. Both identity and program
coverage must be complete, and `programs` must be empty. Confirm exactly the four
work items remain in the catalog and every project and stage inventory
availability is complete, including the empty `Planning` stage
and `Community_Resources` project. Confirm the festival's completion prerequisite
still targets the permit and is served with reason `resolved`. In the actual
browser, verify there is no workspace or
refresh issues panel (`#board-issues` must be absent, not merely collapsed or
hidden). Keep **Settings** closed in every image.

1. Choose **Light**, select **Organize the neighborhood festival**, and save the
   minimal board view as `docs/images/sample-board.png`.
2. Choose **Dark** and keep **Hide empty rows and columns** checked. Focus the
   selected festival card with the keyboard and press **Enter** twice: the first
   press deselects it and the second reselects it. Save this compact view as
   `docs/images/sample-board-compact.png`.
3. Uncheck **Hide empty rows and columns** to reveal the empty `Planning` row
   and `Community_Resources` column. Save this
   expanded view as `docs/images/sample-board-expanded.png`.
4. Check **Hide empty rows and columns** again, choose **Dark** and the
   **Repositories** view, check **Hide quiet repositories**, open the
   two-clone repository and open the **Details** row of its second clone. Save
   this view as `docs/images/sample-repositories.png` (see the checkout
   fixture below).

The first image is light with the saved row order and selected festival card
showing its filepath. The second is dark with compact view checked and the same
selected card and filepath. Both omit the empty dimensions. The third remains
dark with the same selected card and filepath,
unchecks compact view, and shows the empty Planning row and Community_Resources
column. All three omit the finished Done row and permit card and have no issues
panel. Each of the four images shows the **Board**, **Repositories** and
**Deploy keys** switch in the toolbar, with the named view selected. Each board
image selects **Board**, and the fourth image selects **Repositories**.

The fourth image is dark, 1600 × 1200, with **Repositories** selected and **Hide
quiet repositories** checked. It shows the status line and the closed
**Settings** panel, the pill bar, the quiet line, and the open
repository with two clones, whose five-column clone table shows the second
clone's **Details** open.
Create its fictional fixture outside the repository, beside the workspace
fixture. Make two local bare remotes whose default branch is `trunk`,
`festival-site` and `volunteer-roster`, and clone `festival-site` twice
(`festival-site` and `festival-site-2`) and `volunteer-roster` once. In
`festival-site-2` switch to a new branch `signage` and make one commit on it
without pushing. Run `git fetch` once in each of the three clones before Nyx
starts: a fresh clone writes no `FETCH_HEAD`, and Nyx would then report it as
never fetched. Use a short, neutral fixture path such as `/tmp/nyx-capture-fixture`
(a path under your home directory would show your username).
Start the isolated instance, choose **Repositories**, and open **Settings** (see
[Change the checkout folders](#change-the-checkout-folders)): add the clones'
parent folder in its **Checkout folders** section, clear the GitHub lookup
checkbox, and choose **Save checkout folders**; a board settings save keeps that
entry. Close **Settings** before the capture so only its summary shows.
Then save the board
settings described above, which also clears the
`finished_stages_not_configured` attention item. If the owner's instance holds
the control port, run the isolated instance on another free port rather than
stopping it. Wait until the status line no longer says `Collected under
different settings from the board shown.`, which clears once the checkouts read
that follows a board settings save answers with a scan of the new settings.

Before saving the fourth image, read the live `/api/checkouts` document: git is
`available`, there is exactly one folder and its status is `ok`, `diagnostics`
is empty, `attention` is exactly one `branch_not_pushed` item for `signage`, and
there are two repositories. Reject the image if any path in it shows a username
or home directory.

Review each file directly beside the running browser in both themes. Confirm
that the selected card, package path, empty dimensions, saved row order, labels,
controls, and absence of workspace or refresh issues match the browser, and that
the Repositories image matches the browser's status line, attention item and open
clone row and shows only the fictional fixture.
Reject a capture if the catalog is incomplete, any workspace diagnostic or issues panel
is present, it contains a private path or value, was drawn by
hand, or no longer shows the named state. This procedure is intentionally a
repeatable browser session; it does not add a permanent screenshot framework.

## If something looks wrong

- **Nyx says port 8765 is already in use:** find the program using it with
  `ss -ltnp 'sport = :8765'` on Linux,
  `lsof -nP -iTCP:8765 -sTCP:LISTEN` on macOS, or
  `Get-NetTCPConnection -LocalPort 8765 -State Listen` in Windows PowerShell
  (`OwningProcess` is the process ID). Close that program, then run `nyx` again
  or choose **Retry**. Nyx never switches ports. On Windows, a conflict
  can sometimes appear only as `Nyx runtime could not start; retry`; an
  excluded or reserved port range can raise the same error with no owning
  program. List those ranges with
  `netsh interface ipv4 show excludedportrange protocol=tcp`.

- **The board is empty:** check the workspace reported by `nyx --status` on
  Linux, or the workspace chosen in the desktop application, the
  [directory layout](workspaces.md), and the **Hide terminal rows** setting.
  Uncheck it to reveal finished rows.
  If the catalog contains admitted folders but no work items, uncheck **Hide
  empty rows and columns** to inspect confirmed-empty dimensions. An incomplete
  discovery is reported separately and must not be treated as confirmation that
  a directory is empty.
- The panel's **Needs** list shows **unresolved target**, or a work item looks
  wrong: check **Workspace issues** first for an unreadable directory or specification file
  that made identity coverage incomplete. If it is empty, check that the
  prerequisite UUID and the target's `Package ID` are lowercase version 4 and
  unique, because an invalid or duplicate ID produces no Workspace-issues entry,
  then inspect the involved `spec.md` headers for a malformed field or a
  prerequisite naming a nonexistent item. Nyx keeps its conservative
  all-or-nothing resolution, so one unreadable entry makes every resolved
  relationship show **unresolved target**. Descriptor problems affect programs
  only and do not make identity coverage incomplete. The board does not list
  problems inside individual specifications; **Workspace issues** reports only
  directories, specification files, and program descriptors that could not be
  read or identified.
  The [reference](specification-reference.md) explains the expected format.
- **An edit has not appeared:** the edit appears at the next check, within ten
  seconds, or at once when you return to the window.
  If the catalog cannot be refreshed, the browser reports the problem; do not
  treat the retained view as confirmation of the latest file contents.
- **A refresh reports `producer_output_too_large`:** Nyx did not produce the
  catalog. Usually the workspace's catalog is larger than the 2 MiB catalog
  limit; reduce the number of work items and folders in the workspace, then
  refresh. The browser keeps any board it already shows. The same report also
  appears when the catalog worker writes too much diagnostic output. A worker
  that crashes reports `producer_failed`, so `producer_output_too_large` on a
  small workspace points to excess diagnostic output.
- **`nyx --status` prints `Configuration: unavailable`:** Nyx cannot read the
  account configuration, and `nyx --setup` does not repair an existing
  unreadable record. Run `nyx --stop`, then either restore
  `~/.nyx/config/config.json` from a backup or move it aside and run
  `nyx --setup <workspace>`, which discards the saved board settings and
  checkout folders.
- **Setup rejects a change:** on Linux, stop the running instance, repeat setup,
  then start it. In the desktop application, choose **Change workspace**, then
  **Retry** if the stop is incomplete.
- **The desktop application will not start:** an unexpected crash blocks the
  start until the former workers have stopped; use **Retry** once they do. If
  the operating system blocked the private build, allow it to open and try
  again.

Nyx reads specification files without modifying them. Setup and runtime commands
do write account-local configuration and runtime state. The service is intended
for use on a fixed loopback interface without caller authentication, so other local
accounts on the same host can read the catalog and workspace path, change board
settings, and change the active workspace's checkout folders and GitHub lookup.
They can also read the deploy-key file's contents and path. Shared or remote
hosting is not supported.
