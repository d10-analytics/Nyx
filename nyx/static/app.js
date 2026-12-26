(() => {
  "use strict";

  const BOARD_ROWS = [
    ["under_development", "Under Development"],
    ["queue", "Queue"],
    ["in_progress", "In Progress"],
    ["needs_fixes", "Needs Fixes"],
    ["awaiting_retrospective", "Awaiting Retrospective"],
    ["awaiting_closeout", "Awaiting Closeout"],
    ["done", "Done"],
    ["archive", "Archive"],
  ];
  const BOARD_LABELS = new Map(BOARD_ROWS);
  const BOARD_STAGES = new Map([
    ["Under_Development", "under_development"], ["Queue", "queue"],
    ["In_Progress", "in_progress"], ["Needs_Fixes", "needs_fixes"],
    ["Awaiting_Retrospective", "awaiting_retrospective"],
    ["Awaiting_Closeout", "awaiting_closeout"], ["Done", "done"],
    ["Archive", "archive"],
  ]);
  // These fields are indexed for search. Only the title and target project
  // are displayed.
  const DECLARED_FIELDS = ["title", "target_project", "status"];
  const REPORTED_FIELD_KEYS = ["name", "value"];
  const MAX_REPORTED_FIELDS = 64;
  const SCHEMA_VERSION = 9;
  const SAFE_CATEGORIES = [
    "producer_unavailable", "producer_timeout", "producer_failed",
    "producer_output_too_large", "producer_protocol_error",
    "checkouts_unavailable", "checkouts_timeout", "checkouts_failed",
    "checkouts_output_too_large", "checkouts_cancelled",
    "checkouts_protocol_error",
  ];
  const SVG_NS = "http://www.w3.org/2000/svg";
  const RAIL_PITCH = 14;
  const RAIL_INSET = 20;
  const RAIL_LANE_CAP = 8;
  const POLL_INTERVAL = 10000;
  // How long the cards an automatic install changed stay marked.
  const CHANGE_MARK_MS = 4000;
  const CATALOG_ROUTE = "/api/catalog";
  const CHECKOUTS_ROUTE = "/api/checkouts";
  const KEY_GRAPH_ROUTE = "/api/key-graph";
  // The card reads the checkout facts document at exactly this schema, and the
  // digest covers every top-level key except the digest and its observation
  // instant, so a document the collector wrote authenticates unchanged.
  const CHECKOUTS_SCHEMA_VERSION = 14;
  const CHECKOUTS_DIGEST_OMITTED = ["checkouts_digest", "observed_at"];
  const CHECKOUTS_KEYS = [
    "schema_version", "checkouts_digest", "observed_at", "configuration_revision",
    "git", "remote_checks", "github_lookup", "folders", "repositories",
    "diagnostics", "package_scan", "folder_suggestions", "packages", "attention",
  ];
  const CHECKOUTS_PACKAGE_KEYS = [
    "package_path", "package_id", "finished", "superseded", "target", "branch",
    "baseline", "code_status", "merged_on_main",
  ];
  const PREREQUISITE_MAIN_FACTS = ["merged", "not_merged", "unknown"];
  const CHECKOUTS_CODE_STATUS_KEYS = [
    "state", "text", "pull_request", "push", "unpushed", "cleanup",
    "checked_out_elsewhere",
  ];
  const SETTINGS_ROUTE = "/api/settings";
  const WORKSPACE_ROUTE = "/api/workspace";
  const CHECKOUT_SETTINGS_ROUTE = "/api/checkout-settings";
  const VIEW_BOARD = "board";
  const VIEW_CHECKOUTS = "checkouts";
  const VIEW_KEYS = "keys";
  const COMPACT_STORAGE_KEY = "spec-tracker-compact-view";
  // The terminal-row preference mirrors the compact-view preference: it is a
  // browser-local display choice applied to the catalog already fetched.  It
  // never changes setup, the workspace, or the catalog.  Unchecking the box
  // makes finished stages eligible for display again.
  const TERMINAL_STORAGE_KEY = "spec-tracker-hide-terminal-rows";
  const DESELECT_STORAGE_KEY = "spec-tracker-deselect-on-empty-click";
  // The shown view is a browser-local display choice stored like the other
  // preferences: a fixed Board default, read and written in try/catch, and an
  // unknown stored value falls back to Board.
  const VIEW_STORAGE_KEY = "spec-tracker-view";
  const QUIET_CHECKOUTS_STORAGE_KEY = "spec-tracker-hide-quiet-checkouts";
  // Whether the work item panel beside the board is open is a browser-local
  // display choice stored like the other preferences; it starts open.
  const PANEL_STORAGE_KEY = "spec-tracker-work-item-panel";

  // The words of the checkouts view.  Every enumerated value the view shows and
  // the sentence built around it is read from this one block, so a value a newer
  // collector serves before this page learns its words still renders its raw
  // code instead of throwing.  Counted nouns (plural), the cleanup count and
  // fetch ages (ageWords) are composed in their helpers instead.  The block is
  // JSON so a browserless test can read it between its markers and compare it
  // with the collector's enumerations.
  // checkout words: begin
  const WORDS = {
    "attentionClass": {
      "unique_work": "Work only on this machine",
      "awaiting_merge": "Finished, not merged",
      "cleanup_ready": "Ready to clean up",
      "base_moved": "Base moved",
      "configuration": "Setup problems"
    },
    "attentionCode": {
      "branch_unpushed": "{branch} in {clone} has {count} commits not on the remote",
      "branch_not_pushed": "{branch} in {clone} has never been pushed",
      "default_branch_ahead": "default branch {branch} in {clone} has {count} commits not on the remote",
      "stash": "{clone} has {count} stashes",
      "uncommitted_changes": "{worktree} has {count} uncommitted changes",
      "awaiting_merge": "{branch} is finished but not merged",
      "removable": "{clone} has {count} branches or worktrees ready to remove",
      "base_moved": "the base of {workItem} moved {count} commits past its Baseline",
      "target_repo_missing": "{workItem} names a Target repo that does not exist",
      "target_repo_not_git": "{workItem} names a Target repo that is not a git checkout",
      "branch_invalid": "{workItem} names a Branch that is not a branch name",
      "upstream_mismatch": "{branch} in {clone} does not track the same-named branch of origin",
      "never_fetched": "{clone} has never fetched",
      "no_origin_remote": "{clone} has no origin remote",
      "checkout_unavailable": "{clone} could not be read",
      "finished_stages_not_configured": "No stage counts as finished; choose one under Counts as finished in Settings",
      "package_scan_incomplete": "Some work items could not be read",
      "package_scan_unavailable": "Work items could not be read"
    },
    "attentionCodeOne": {
      "branch_unpushed": "{branch} in {clone} has {count} commit not on the remote",
      "default_branch_ahead": "default branch {branch} in {clone} has {count} commit not on the remote",
      "stash": "{clone} has {count} stash",
      "uncommitted_changes": "{worktree} has {count} uncommitted change",
      "removable": "{clone} has {count} branch or worktree ready to remove",
      "base_moved": "the base of {workItem} moved {count} commit past its Baseline"
    },
    "availabilityState": {
      "free": "Free",
      "assigned": "Assigned",
      "occupied": "In use",
      "unknown": "Unknown"
    },
    "availabilityReason": {
      "not_on_default_branch": "not on the default branch",
      "detached_head": "detached HEAD",
      "linked_worktrees": "has linked worktrees",
      "uncommitted_changes": "uncommitted changes",
      "operation_in_progress": "git operation in progress"
    },
    "assignmentBasis": {
      "target_repo": "Target repo",
      "target_repo_worktree": "Target repo worktree"
    },
    "status": {
      "ok": "",
      "unsafe_ownership": "git refused it: ownership",
      "failed": "could not be read",
      "timed_out": "git did not answer in time",
      "too_many_branches": "more than 100 local branches; not examined"
    },
    "comparisonRelation": {
      "equal": "up to date",
      "ahead": "{a} ahead",
      "behind": "{b} behind",
      "diverged": "{a} ahead, {b} behind",
      "differs": "differs (not counted)",
      "absent": "not on the remote",
      "unknown": "unknown"
    },
    "comparisonBasis": {
      "live": "live",
      "recorded": "recorded {time}",
      "cached": "cached"
    },
    "verdictState": {
      "merged": "merged",
      "not_merged": "not merged",
      "unknown": "merge state unknown"
    },
    "verdictRung": {
      "ancestor": "tip is in {default}",
      "pull_request": "pull request #{n} merged",
      "patch_equivalent": "every change is in {default}",
      "squash_equivalent": "squash-merged into {default}",
      "tree_equal": "{default} has the same files",
      "none": ""
    },
    "verdictReason": {
      "no_base": "no default branch to compare",
      "incomplete_clone": "shallow or partial clone",
      "git_too_old": "git too old for this check",
      "history_limit": "history too long to check",
      "deadline": "ran out of time",
      "failed": "a git call failed",
      "objects_missing": "no clone holds its commits",
      "ambiguous_tip": "its history is ambiguous"
    },
    "branchBlocker": {
      "not_merged": "not merged",
      "verdict_unknown": "merge state unknown",
      "checked_out_in_main_worktree": "checked out in the main worktree",
      "worktree_not_clean": "its worktree has changes",
      "worktree_locked": "its worktree is locked"
    },
    "worktreeBlocker": {
      "not_merged": "not merged",
      "verdict_unknown": "merge state unknown",
      "not_clean": "has changes",
      "locked": "locked"
    },
    "operation": {
      "am": "applying patches",
      "bisect": "bisect",
      "cherry_pick": "cherry-pick",
      "merge": "merge",
      "rebase": "rebase",
      "revert": "revert"
    },
    "changeKind": {
      "staged": "staged",
      "unstaged": "unstaged",
      "untracked": "untracked",
      "conflicted": "conflicted"
    },
    "folderStatus": {
      "ok": "",
      "missing": "does not exist",
      "unreadable": "cannot be read",
      "not_directory": "is not a folder"
    },
    "gitStatus": {
      "available": "",
      "missing": "Git was not found, so Nyx cannot read checkouts. Install Git and make sure it is on the PATH Nyx runs with (on macOS, the Command Line Tools).",
      "too_old": "Git {version} is older than Nyx supports (2.36)",
      "tooOldUnread": "Git is older than Nyx supports (2.36), or its version could not be read"
    },
    "checkStatus": {
      "live": "checked live",
      "recorded": "recorded {time}",
      "failed": "check failed",
      "off": "remote checks off"
    },
    "checkReason": {
      "unreachable": "remote unreachable",
      "not_found": "remote repository not found",
      "authentication_failed": "authentication failed",
      "timed_out": "timed out",
      "failed": "failed",
      "remote_checks_off": "remote checks are off"
    },
    "lookupStatus": {
      "live": "pull requests live",
      "recorded": "pull requests recorded {time}",
      "off": "pull request lookup off",
      "unavailable": "pull requests unavailable: {reason}"
    },
    "lookupReason": {
      "gh_missing": "the GitHub CLI (gh) was not found",
      "not_authenticated": "gh is not signed in",
      "not_found": "not found on GitHub",
      "rate_limited": "GitHub rate limit reached",
      "timed_out": "timed out",
      "failed": "failed",
      "setting_off": "lookup is off for this workspace",
      "not_github": "not a GitHub repository",
      "remote_checks_off": "remote checks are off"
    },
    "remoteCopy": {
      "present": "on the remote ({basis})",
      "absent": "not on the remote",
      "unknown": "unknown"
    },
    "pullRequestState": {
      "open": "open",
      "merged": "merged",
      "closed": "closed",
      "differentHead": "(different head)"
    },
    "packageTargetStatus": {
      "clone": "{clone}",
      "worktree": "{worktree}, a worktree of {clone}",
      "missing": "does not exist",
      "not_git": "not a git checkout",
      "outside_folders": "outside the checkout folders",
      "invalid": "not a usable path",
      "absent": "not declared",
      "unchecked": "not checked: git is unavailable"
    },
    "packageBranchStatus": {
      "declared": "{name}",
      "default_branch": "the default branch",
      "not_applicable": "not applicable",
      "invalid": "not a branch name",
      "absent": "not declared"
    },
    "baselineStatus": {
      "declared": "{sha}",
      "invalid": "not a commit id",
      "absent": "not declared"
    },
    "baselineDrift": {
      "equal": "the base has not moved",
      "behind": "the base moved {b} commits past it"
    },
    "cardBadge": {
      "target_repo_missing": "Target repo missing",
      "target_repo_not_git": "Target repo not a git checkout",
      "branch_invalid": "Branch name invalid"
    },
    "branchPackageBasis": {
      "target_clone": "Target repo",
      "sibling_clone": "same branch in another clone",
      "contained": "folded into this branch"
    },
    "containment": {
      "complete": "",
      "deadline": "ran out of time",
      "failed": "failed",
      "no_base": "no default branch",
      "incomplete": "shallow or partial clone",
      "git_too_old": "git too old"
    },
    "worktreeFlag": {
      "prunable": "directory is gone",
      "locked": "locked"
    },
    "diagnostic": {
      "not_a_repository": "{path} has a .git entry but is not the top of its repository",
      "unrepresentable_path": "a checkout under {path} (or under a configured folder) has a path that cannot be shown",
      "checkout_cache_unreadable": "the saved verdict cache {path} could not be used and was treated as empty",
      "checkout_cache_write_failed": "the saved verdict cache {path} could not be updated"
    },
    "clearing": {
      "checkouts_unavailable": "It clears once Nyx serves checkout state again.",
      "checkouts_cancelled": "It clears when Nyx starts again.",
      "checkouts_failed": "It clears when a later collection publishes a document.",
      "checkouts_timeout": "It clears when a later collection finishes in time.",
      "checkouts_output_too_large": "It clears when a later collection's document fits.",
      "checkouts_protocol_error": "It clears when a later collection returns a valid document."
    },
    "column": {
      "checkout": "Checkout",
      "head": "HEAD",
      "default": "Local {trunk} vs remote {trunk}",
      "tree": "Uncommitted changes",
      "branches": "Branches",
      "cleanup": "Cleanup",
      "status": "Status",
      "branch": "Branch",
      "remoteCopy": "Remote copy",
      "verdict": "Verdict",
      "pullRequests": "Pull requests",
      "workItems": "Work items",
      "checkedOutIn": "Checked out in",
      "tip": "Tip",
      "remoteState": "Remote"
    },
    "text": {
      "localState": "Local state {time}",
      "remotesNotChecked": "Remotes not checked yet",
      "remotesChecked": "Remotes checked {time}",
      "remoteCheckFailedAt": "Last remote check failed ({outcome}) at {time}",
      "checkingRemotes": "Checking remotes…",
      "nextCheckAbout": "Next check about {time}",
      "nextCheckAtRefresh": "Next check at the next refresh",
      "lookupLive": "Pull requests live",
      "lookupRecorded": "Pull requests recorded {time}",
      "lookupOff": "Pull request lookup off",
      "lookupUnavailable": "Pull requests unavailable: {reason}",
      "notOffered": "This Nyx server does not serve checkout state.",
      "unavailable": "Checkout state is unavailable: {category}.",
      "clearsDefault": "It clears when a later collection succeeds.",
      "noOriginRemote": "no origin remote",
      "noFolders": "No checkout folders are configured. Choose Checkout folders in Settings to add one.",
      "ghMissing": "The GitHub CLI (gh) was not found; pull request states are not shown.",
      "setupHeading": "Checkout setup",
      "quietLine": "{count} quiet repositories hidden",
      "quietLineOne": "1 quiet repository hidden",
      "quietShow": "Show",
      "freeClones": "Free clones: {clones}",
      "lineTrunkClones": "{branch} · {clones}",
      "lineClones": "{clones}",
      "lineInUse": "{n} of {m} in use",
      "lineWorkItems": " · {items}",
      "pillLocalOnly": "\u2715\uFE0E {branches} local only",
      "pillChangesOnlyHere": "\u2715\uFE0E changes only on this machine",
      "pillToMerge": "\u26A0\uFE0E {branches} to merge or clean up",
      "pillWorktrees": "\u26A0\uFE0E worktrees to clean up",
      "branchLocalOnly": "{n} local only",
      "branchAwaitingMerge": "{n} awaiting merge",
      "branchRemovable": "{n} merged, removable",
      "branchInProgress": "{n} in progress",
      "pillBehind": "\u26A0\uFE0E {trunk} behind remote",
      "barBehind": "\u26A0\uFE0E {repositories} behind remote",
      "barBehindHeading": "Repositories behind remote",
      "defaultBranchFallback": "default branch",
      "workItemBranches": "Work item branches",
      "attentionHeading": "Needs attention",
      "detailsToggle": "Details",
      "detailsToggleLabel": "Details of {clone}",
      "clonePath": "Path",
      "branchesHeading": "Branches",
      "worktreesHeading": "Linked worktrees",
      "workItemsHeading": "Work items",
      "foldedBranches": "Folded branches ({count})",
      "panelCodeHeading": "Code",
      "panelCodeStatus": "Code Status",
      "panelAttention": "Needs attention",
      "panelTarget": "Target repo",
      "panelBaseline": "Baseline",
      "panelBaselineLine": "Baseline line",
      "panelBaselineLegend": "Baseline line legend",
      "panelAllFields": "All fields ({count})",
      "panelPackageId": "Package ID",
      "panelElsewhere": "Also checked out in",
      "showOnBoard": "Show on board",
      "uncommittedOperation": "{worktree} has an unfinished git operation",
      "awaitingMergePullRequest": "(pull request #{n})",
      "settingsDiffer": "Collected under different settings from the board shown.",
      "shallow": "shallow",
      "partial": "partial",
      "neverFetched": "cached, never fetched",
      "fetchedAgo": "cached, fetched {age} ago",
      "latestCheckFailed": "(latest check failed: {reason})",
      "clean": "clean",
      "operationInProgress": "{operation} in progress",
      "indexLock": "index lock present",
      "bareRepository": "bare repository",
      "noWorkingTree": "no working tree",
      "detachedAt": "detached at {sha}",
      "unborn": "unborn {branch}",
      "assignedPrefix": "Assigned",
      "removable": "Removable",
      "foldingNotChecked": "Branches were not checked for folding: {reason}",
      "folderProblem": "{path} — {problem}",
      "unknownPath": "unknown path",
      "foldersLoading": "Loading checkout folders…",
      "foldersLoaded": "Current checkout folders loaded.",
      "foldersLoadFailed": "Could not load checkout folders: {code}",
      "foldersDraftChanged": "Unsaved checkout folder changes.",
      "foldersDraftCancelled": "Unsaved checkout folder changes cancelled.",
      "foldersDraftMatches": "The checkout folders match the saved list.",
      "foldersSaving": "Saving checkout folders…",
      "foldersSaved": "Checkout folders saved.",
      "foldersLookupOff": "With no folders the pull-request lookup setting is not kept.",
      "foldersInvalid": "The checkout folders were not saved. Fix the marked folders and save again.",
      "foldersConflict": "Save not applied: the checkout folders changed elsewhere. Reload checkout folders to replace this unsaved draft and try again.",
      "foldersChangedElsewhere": "The checkout folders changed elsewhere. Reload checkout folders to replace this unsaved draft.",
      "foldersReloadNeeded": "Save not applied: the saved checkout folders are not available to compare. Reload checkout folders to replace this unsaved draft and try again.",
      "foldersFailure": "Save failed: the checkout folders were not saved.",
      "foldersSaveError": "Save failed: {code}"
    },
    "prerequisiteMain": {
      "merged": "merged on main",
      "not_merged": "not merged",
      "unknown": "merge state unknown",
      "unresolved": "unresolved target",
      "hidden": "in a finished row, hidden"
    },
    "folderReason": {
      "invalid_path": "This is not a usable path.",
      "not_absolute": "This path is not absolute.",
      "missing": "This folder does not exist.",
      "unreadable": "This folder cannot be read.",
      "not_directory": "This path is not a folder."
    }
  };
  // checkout words: end

  const board = document.querySelector("#board");
  const toolbar = document.querySelector(".toolbar");
  const filter = document.querySelector("#filter");
  const filterLabel = document.querySelector('label[for="filter"]');
  const compactControl = document.querySelector("#compact-view");
  const terminalControl = document.querySelector("#hide-terminal-rows");
  const deselectControl = document.querySelector("#deselect-on-empty-click");
  const quietCheckoutsControl = document.querySelector("#hide-quiet-checkouts");
  const quietCheckoutsLabel = quietCheckoutsControl.closest("label");
  const viewBoardButton = document.querySelector("#view-board");
  const viewCheckoutsButton = document.querySelector("#view-checkouts");
  const viewKeysButton = document.querySelector("#view-keys");
  const keyGraphView = document.querySelector("#key-graph");
  const keyGraphBody = document.querySelector("#key-graph-body");
  const checkoutsView = document.querySelector("#checkouts");
  const checkoutsStatusLine = document.querySelector("#checkouts-status-line");
  const checkoutsBody = document.querySelector("#checkouts-body");
  const checkoutsHeading = document.querySelector("#checkouts-heading");
  // The view's own heading is the last place focus can go when everything it
  // stood on has left.
  checkoutsHeading.setAttribute("tabindex", "-1");
  const foldersEditor = document.querySelector("#checkout-folders-editor");
  const foldersList = document.querySelector("#checkout-folders-list");
  const foldersLookup = document.querySelector("#checkout-folders-github");
  const foldersReload = document.querySelector("#checkout-folders-reload");
  const foldersStatus = document.querySelector("#checkout-folders-status");
  const foldersPath = document.querySelector("#checkout-folders-path");
  const foldersAdd = document.querySelector("#checkout-folders-add");
  const foldersSuggestions = document.querySelector("#checkout-folders-suggestions");
  const foldersSave = document.querySelector("#checkout-folders-save");
  const foldersCancel = document.querySelector("#checkout-folders-cancel");

  const copyStatus = document.querySelector("#copy-status");
  const workItemPanel = document.querySelector("#work-item-panel");
  const workItemPanelToggle = document.querySelector("#work-item-panel-toggle");
  const workItemPanelBody = document.querySelector("#work-item-panel-body");
  // The Settings panel holds one section per editor; each editor's controls and
  // focus restoration stay inside its own section.
  const stageOrderPanel = document.querySelector("#stage-order-editor");
  const stageOrderHeading = document.querySelector("#stage-order-heading");
  const stageOrderSection = document.querySelector("#stage-order-section");
  const stageOrderControls = document.querySelector("#stage-order-controls");
  const stageOrderList = document.querySelector("#stage-order-list");
  const stageOrderSave = document.querySelector("#stage-order-save");
  const stageOrderCancel = document.querySelector("#stage-order-cancel");
  const stageOrderReset = document.querySelector("#stage-order-reset");
  const stageOrderReload = document.querySelector("#stage-order-reload");
  const stageOrderStatus = document.querySelector("#stage-order-status");

  let displayed = null;
  let busy = false;
  let queued = null;
  let selectedPath = null;
  let panelOpen = true;
  // At a narrow width an open panel lies over the board, so it opens only when
  // asked to on this page and the stored choice is left alone.
  const narrowPanel = window.matchMedia("(max-width: 700px)");
  let narrowPanelOpen = false;
  // The panel markup last written, so a refresh that changes nothing the panel
  // shows leaves its focus and scroll position alone.
  let panelMarkup = null;
  // Whether the reader left the All fields disclosure open; kept for the life
  // of the page and never stored.
  let allFieldsOpen = false;
  // The interactive index of the rendered board, kept for the panel's Needs
  // links: a prerequisite is a link exactly when this index holds its card.
  let boardById = new Map();
  // Every displayed entry, with the finished rows Hide terminal rows removes,
  // so a prerequisite in one of them still resolves to its own merge fact and
  // its own catalog title.
  let catalogById = new Map();
  let cardAttention = new Map();
  // The facts markup each rendered card holds, by path, so a settled outcome
  // rewrites only the cards whose facts changed.
  let cardFactsMarkup = new Map();
  let workspace = null;
  let workspaceRequest = 0;
  let copyAttempt = 0;
  let copyStatusTimer = null;
  let railPlan = new Map();
  let railColumns = [];
  let railEdges = [];
  let compactView = true;
  let hideTerminalRows = true;
  let deselectOnEmptyClick = false;
  let refreshFailure = null;
  let shownView = VIEW_BOARD;
  let hideQuietCheckouts = true;
  let savedStageOrder = [];
  let savedCompletedStages = [];
  let editorStageOrder = [];
  let editorCompletedStages = [];
  let settingsRevision = null;
  let settingsAvailable = false;
  let settingsReloadAvailable = false;
  let settingsBusy = false;
  let settingsRequestSerial = 0;
  let queuedSettingsRefresh = null;
  // The checkout folders editor.  The saved state is what the last load
  // served; a draft is null until the reader changes something, and an open
  // with a draft held shows it instead of loading.  The auto-open is page
  // memory only.
  // Before the first read the editor shows the lookup setting of a workspace
  // with no saved checkout settings; it equals `DEFAULT_CHECKOUT_GITHUB_LOOKUP`
  // in `nyx/state.py`.
  const DEFAULT_GITHUB_LOOKUP = true;
  let foldersSaved = {folders: [], github_lookup: DEFAULT_GITHUB_LOOKUP};
  let foldersDraft = null;
  let foldersReloadAvailable = false;
  let foldersRequestSerial = 0;
  // The serial of the load in flight, until its answer or a later request
  // supersedes it; the controls refuse edits while it is current, since a
  // draft must start from the saved folders.
  let foldersLoadSerial = null;
  // The revision the last served read or save answered; a save sends it back.
  let foldersRevision = null;
  let foldersBusy = false;
  // The refused folders of the last save, by their submitted index.
  let foldersProblems = new Map();
  // What the editor last drew from the served document, so a tick that
  // settles the same suggestions leaves the editor untouched.
  let foldersSuggestionKey = null;
  // The last checkouts outcome: "idle", "not_offered", "ready" with its
  // envelope, or "failed" with its category.  "failed" adds a Code Status part
  // to the issues panel, and every settled outcome rewrites the cards' lines.
  let checkoutsOutcome = {state: "idle", envelope: null, failure: null};
  let checkoutsBusy = false;
  // The last settled key-graph answer, the one in-flight guard, and the graph
  // document the view currently draws (null when an error state is shown).
  let keyGraphOutcome = null;
  let keyGraphBusy = false;
  let renderedKeyGraph = null;
  // The Code Status line of each rendered card, and the entry it was rendered
  // from, so the in-place update rewrites exactly the line and the search text.
  let cardCodeStatus = new Map();
  // The served merge fact of every package, by path; null while no document is
  // served, when every declared prerequisite counts as outstanding.
  let cardMergedOnMain = null;
  // The baseline of each rendered card whose served package has a checkout.
  let cardBaseline = new Map();
  let renderedEntries = new Map();
  // What the reader opened in the checkouts view.  It lives here rather than in
  // the markup because a refresh replaces blocks: opened clone rows, unfolded
  // branch lists are restored onto what is rendered,
  // and survive a failed outcome until a ready one returns.
  const openClones = new Set();
  const openRepositories = new Set();
  const openAttentionLists = new Set();
  const openFolds = new Set();

  function text(value) {
    const raw = value === null || value === undefined || value === "" ? "Unknown" : String(value);
    return raw.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;").replaceAll("'", "&#39;");
  }

  // The words of one enumerated value.  An unknown code renders as itself, so a
  // value this page has no words for is still shown rather than thrown away.
  function codeWords(table, code) {
    const words = WORDS[table];
    if (words === undefined || words === null) return String(code);
    const found = words[code];
    return found === undefined ? String(code) : found;
  }

  // One word entry with its placeholders filled; every value is escaped for
  // markup unless the caller passes markup it built itself.
  function fillWords(template, values, escape) {
    return String(template).replace(/\{(\w+)\}/g, (match, key) => {
      const value = values[key];
      if (value === undefined || value === null) return "";
      return escape(String(value));
    });
  }

  function wordText(table, code, values = {}) {
    return fillWords(codeWords(table, code), values, text);
  }

  function wordHtml(table, code, values = {}) {
    return fillWords(codeWords(table, code), values, (value) => value);
  }

  function titleOf(entry) {
    return entry.declared.title || entry.package_path;
  }

  function columnKeyOf(entry) {
    return entry.project || "";
  }

  function projectOf(entry) {
    return entry.project || "";
  }

  function indexByPackageId(entries) {
    const index = new Map();
    entries.forEach((entry) => {
      if (!entry.package_id) return;
      index.set(entry.package_id, index.has(entry.package_id) ? null : entry);
    });
    return index;
  }

  // Every declared prerequisite of one card, as the edge and its target entry,
  // or an unresolved target.  Resolution reads the served reason alone: only a
  // resolved edge names a card to look up.  The target is looked up in the full
  // catalog index, which holds the finished rows Hide terminal rows removes, so
  // a prerequisite in a hidden row still resolves to its entry.
  function prerequisiteTargets(entry, byId) {
    const targets = new Map();
    (entry.relationship.prerequisites || []).forEach((edge) => {
      const key = edge.target_package_id || "";
      const target = prerequisiteTarget(edge, byId);
      const previous = targets.get(key);
      // An invalid declaration must not hide a valid relationship to the same item.
      if (!previous || (!previous.target && target)) targets.set(key, {edge, target});
    });
    return [...targets.values()];
  }

  // One card's outstanding prerequisites: each resolved target, unless its own
  // served merge fact says it merged, and each unresolved edge.  The arrows, the
  // ready signal and the panel's Needs all read this one filter, so neither the
  // search nor Hide terminal rows decides whether a prerequisite is
  // outstanding, and the board and the panel never disagree.  While no checkouts
  // document is served every declared prerequisite is outstanding.
  function outstandingPrerequisites(entry) {
    const mergeFacts = cardMergedOnMain;
    return prerequisiteTargets(entry, catalogById).filter(({target}) =>
      !(target && mergeFacts !== null &&
        mergeFacts.get(target.package_path) === "merged"));
  }

  function depthForColumn(columnEntries, edges) {
    const ids = new Set(columnEntries.map((entry) => entry.package_id).filter(Boolean));
    const dependents = new Map([...ids].map((id) => [id, new Set()]));
    const prerequisites = new Map([...ids].map((id) => [id, new Set()]));
    // Ordering and arrows share the same globally unambiguous connections.
    edges.forEach(({ source, dependent }) => {
      if (!ids.has(source) || !ids.has(dependent)) return;
      dependents.get(source).add(dependent);
      prerequisites.get(dependent).add(source);
    });

    // Collapse strongly connected packages before assigning dependency depth.
    // Iterative traversals also accommodate chains beyond the browser's call-stack limit.
    const visited = new Set();
    const finished = [];
    ids.forEach((root) => {
      if (visited.has(root)) return;
      visited.add(root);
      const stack = [[root, dependents.get(root).values()]];
      while (stack.length) {
        const [id, children] = stack[stack.length - 1];
        const next = children.next();
        if (next.done) {
          finished.push(id);
          stack.pop();
        } else if (!visited.has(next.value)) {
          visited.add(next.value);
          stack.push([next.value, dependents.get(next.value).values()]);
        }
      }
    });
    const componentOf = new Map();
    let componentCount = 0;
    finished.reverse().forEach((root) => {
      if (componentOf.has(root)) return;
      const component = componentCount++;
      componentOf.set(root, component);
      const stack = [root];
      while (stack.length) {
        prerequisites.get(stack.pop()).forEach((id) => {
          if (componentOf.has(id)) return;
          componentOf.set(id, component);
          stack.push(id);
        });
      }
    });

    const outgoing = Array.from({ length: componentCount }, () => new Set());
    const indegree = Array(componentCount).fill(0);
    dependents.forEach((children, source) => {
      const from = componentOf.get(source);
      children.forEach((dependent) => {
        const to = componentOf.get(dependent);
        if (from === to || outgoing[from].has(to)) return;
        outgoing[from].add(to);
        indegree[to] += 1;
      });
    });
    const depth = Array(componentCount).fill(0);
    const queue = [...outgoing.keys()].filter((component) => indegree[component] === 0);
    for (let cursor = 0; cursor < queue.length; cursor += 1) {
      const component = queue[cursor];
      outgoing[component].forEach((dependent) => {
        depth[dependent] = Math.max(depth[dependent], depth[component] + 1);
        indegree[dependent] -= 1;
        if (indegree[dependent] === 0) queue.push(dependent);
      });
    }
    return new Map([...ids].map((id) => [id, depth[componentOf.get(id)]]));
  }

  function prerequisiteTarget(edge, byId) {
    if (edge.reason !== "resolved") return null;
    return byId.get(edge.target_package_id) || null;
  }

  function stageKeyOf(stage) {
    return stage;
  }

  function rowDataKeyOf(stage) {
    return stage;
  }

  function stageLabelOf(stage) {
    return BOARD_LABELS.get(BOARD_STAGES.get(stage)) || stage;
  }

  function inventoryStageNames(snapshot = displayed) {
    if (!snapshot) return [];
    const names = [];
    const seen = new Set();
    (snapshot.inventory.stages || []).forEach((record) => {
      if (seen.has(record.stage)) return;
      seen.add(record.stage);
      names.push(record.stage);
    });
    return names;
  }

  function projectedStageNames(snapshot = displayed) {
    const eligible = inventoryStageNames(snapshot);
    const available = new Set(eligible);
    const result = [];
    const seen = new Set();
    savedStageOrder.forEach((stage) => {
      if (!available.has(stage) || seen.has(stage)) return;
      seen.add(stage);
      result.push(stage);
    });
    eligible.forEach((stage) => {
      if (seen.has(stage)) return;
      seen.add(stage);
      result.push(stage);
    });
    return result;
  }

  function editorNames(snapshot = displayed) {
    const result = [];
    const seen = new Set();
    [...savedStageOrder, ...savedCompletedStages, ...inventoryStageNames(snapshot)].forEach((stage) => {
      if (seen.has(stage)) return;
      seen.add(stage);
      result.push(stage);
    });
    return result;
  }

  function hasUnsavedStageOrder() {
    return JSON.stringify(editorStageOrder) !== JSON.stringify(editorNames()) ||
      JSON.stringify([...editorCompletedStages].sort(scalarCompare)) !==
        JSON.stringify([...savedCompletedStages].sort(scalarCompare));
  }

  function renderStageOrderEditor() {
    const controls = () => [...stageOrderSection.querySelectorAll("input, button, select")];
    const focused = document.activeElement;
    const priorControls = controls();
    const priorIndex = priorControls.indexOf(focused);
    const keyOf = (control) => {
      const item = control.closest(".stage-order-item");
      return item ? [item.dataset.stage, control.dataset.stageMove || "completed"] : [control.id];
    };
    const priorKey = priorIndex >= 0 ? keyOf(focused) : null;
    const restoreFocus = () => {
      if (!priorKey) return;
      const current = controls();
      const operable = (control) => control?.isConnected && !control.disabled &&
        !control.closest("[hidden]");
      const same = current.find((control) =>
        JSON.stringify(keyOf(control)) === JSON.stringify(priorKey) && operable(control));
      const siblings = priorKey.length === 2 ? current.filter((control) => {
        const key = keyOf(control);
        return key.length === 2 && key[0] === priorKey[0] && operable(control);
      }) : [];
      const successor = same || siblings.find((control) => control.dataset.stageMove) ||
        siblings[0] || current.slice(priorIndex + 1).find(operable) ||
        current.slice(0, priorIndex).reverse().find(operable) ||
        stageOrderHeading;
      successor.focus();
    };
    stageOrderControls.hidden = !settingsAvailable && !settingsReloadAvailable;
    if (stageOrderControls.hidden) {
      restoreFocus();
      return;
    }
    if (settingsAvailable && !editorStageOrder.length) editorStageOrder = editorNames();
    const controlsDisabled = !settingsAvailable;
    const unavailable = (disabled) => disabled ? " disabled" :
      settingsBusy ? ' aria-disabled="true"' : "";
    stageOrderList.innerHTML = editorStageOrder.map((stage, index) => {
      const label = stageLabelOf(stage);
      const dormant = inventoryStageNames().includes(stage) ? "" :
        '<span class="stage-order-dormant">(not currently available)</span>';
      const completed = editorCompletedStages.includes(stage);
      return `<li class="stage-order-item" data-stage="${text(stage)}">` +
        `<span class="stage-order-name">${text(label)}${dormant}</span>` +
        `<label class="stage-completed"><input type="checkbox" class="stage-completed-toggle" ` +
        `aria-label="Counts as finished: ${text(label)}" data-stage="${text(stage)}"` +
        `${completed ? " checked" : ""}${unavailable(controlsDisabled)}>` +
        `Counts as finished</label>` +
        `<button type="button" class="stage-order-move" data-stage-move="up" ` +
        `aria-label="Move ${text(label)} up"${unavailable(controlsDisabled || index === 0)}>Move up</button>` +
        `<button type="button" class="stage-order-move" data-stage-move="down" ` +
        `aria-label="Move ${text(label)} down"${unavailable(controlsDisabled || index === editorStageOrder.length - 1)}>Move down</button>` +
        `</li>`;
    }).join("");
    stageOrderSave.disabled = controlsDisabled || !hasUnsavedStageOrder();
    stageOrderCancel.disabled = controlsDisabled || !hasUnsavedStageOrder();
    stageOrderReset.disabled = controlsDisabled;
    stageOrderReload.hidden = !settingsReloadAvailable;
    stageOrderReload.disabled = false;
    [stageOrderSave, stageOrderCancel, stageOrderReset, stageOrderReload].forEach((control) => {
      if (settingsBusy && !control.disabled) control.setAttribute("aria-disabled", "true");
      else control.removeAttribute("aria-disabled");
    });
    restoreFocus();
  }

  // One arrow per unambiguous prerequisite/dependent pair, however many rows name it.
  function planEdges(entries, byId) {
    const seen = new Set();
    const edges = [];
    entries.forEach((entry) => {
      if (byId.get(entry.package_id) !== entry) return;
      (entry.relationship.prerequisites || []).forEach((edge) => {
        const source = prerequisiteTarget(edge, byId);
        if (!source || source.package_id === entry.package_id) return;
        const key = `${source.package_id}>${entry.package_id}`;
        if (seen.has(key)) return;
        seen.add(key);
        edges.push({
          source: source.package_id, dependent: entry.package_id,
          sourceColumn: columnKeyOf(source), dependentColumn: columnKeyOf(entry),
          row: rowDataKeyOf(source.stage),
        });
      });
    });
    edges.sort((a, b) => a.source.localeCompare(b.source) || a.dependent.localeCompare(b.dependent));
    return edges;
  }

  function orderCell(cell, depth) {
    return [...cell].sort((a, b) => {
      const depthA = a.package_id ? depth.get(a.package_id) ?? 0 : 0;
      const depthB = b.package_id ? depth.get(b.package_id) ?? 0 : 0;
      if (depthA !== depthB) return depthA - depthB;
      return titleOf(a).localeCompare(titleOf(b));
    });
  }

  // The checkouts document the board reads: null unless the last outcome is
  // "ready" and its document was scanned under the configuration the board is
  // showing.  A fact computed under another configuration is wrong rather than
  // late, so it is hidden; a null catalog revision never matches.
  function servedCheckoutsDocument() {
    const revision = displayed?.configuration_revision;
    if (!revision || checkoutsOutcome.state !== "ready") return null;
    const document = checkoutsOutcome.envelope.checkouts;
    return document.configuration_revision === revision ? document : null;
  }

  // The Code Status every card reads, by work item path.
  function codeStatusLineMap() {
    const lines = new Map();
    const document = servedCheckoutsDocument();
    if (document === null) return lines;
    document.packages.forEach((item) => {
      if (item.code_status) lines.set(item.package_path, item.code_status);
    });
    return lines;
  }

  // The served merge fact of every package, by work item path, as Code Status
  // is read.  It belongs to the prerequisite alone, so the board looks up each
  // prerequisite's own fact; null means no document is served, and then every
  // declared prerequisite is outstanding.
  function mergedOnMainMap() {
    const document = servedCheckoutsDocument();
    if (document === null) return null;
    const facts = new Map();
    document.packages.forEach((item) => facts.set(item.package_path, item.merged_on_main));
    return facts;
  }

  // Whether two merge-fact maps say the same thing for every package, so a
  // settled document that rewrites no fact leaves the board alone.
  function sameMergeFacts(first, second) {
    if (first === null || second === null) return first === second;
    if (first.size !== second.size) return false;
    for (const [path, fact] of first) {
      if (second.get(path) !== fact) return false;
    }
    return true;
  }

  // The served baseline of every work item whose checkout can be placed.
  function baselineMap() {
    const baselines = new Map();
    const document = servedCheckoutsDocument();
    if (document === null) return baselines;
    document.packages.forEach((item) => {
      if (item.baseline && item.baseline.checkout) baselines.set(item.package_path, item.baseline);
    });
    return baselines;
  }

  // The one place the colours of the baseline line are decided, and no commit
  // count decides any of them.  The checkout against its Baseline is green when
  // equal, yellow when it holds commits of its own, red when it lacks the
  // Baseline and grey when that cannot be told.  The checkout and the Baseline
  // against main are green at none behind, yellow behind and grey when
  // unknown, never red; with main unknown M is red and the line to it dashed
  // grey.  Positions are ordinal slots of the strip and no count ever moves a
  // point.  The check mark is the three tones alone.
  function baselineLineModel(baseline) {
    const checkout = baseline && baseline.checkout;
    if (!checkout) return null;
    const versus = checkout.vs_baseline;
    const against = checkout.vs_base;
    const drift = baseline.drift;
    const baselineTone = {
      equal: "green", ahead: "yellow", behind: "red", diverged: "red", differs: "red",
    }[versus.relation] || "grey";
    const mainTone = (comparison) => ({
      equal: "green", ahead: "green", behind: "yellow", diverged: "yellow",
    }[comparison.relation]) || "grey";
    const mainUnknown = against.relation === "absent";
    const tones = {
      checkout: baselineTone,
      main: mainUnknown ? "red" : mainTone(against),
      baseline: mainTone(drift),
    };
    // The same facts in words, decided from the served relations alone (the
    // case of the Baseline's place, tested in order) so that the card, the
    // tooltip, the panel and the search can never disagree.  A cached main
    // basis, that of vs_base and drift, ends every phrase they feed; only a
    // line with no verdict base is never marked.
    const counted = (comparison) => ["equal", "ahead", "behind", "diverged"].includes(comparison.relation);
    const named = against.basis === "cached" ? ` (${basisWords(null, "cached")})` : "";
    const mark = (phrase) => phrase + named;
    const commits = (count, subject) => count === 0 ? `${subject} has no commits of its own`
      : `${subject} ${count} ${count === 1 ? "commit" : "commits"} of its own`;
    const own = counted(against) ? against.ahead : null;
    const main = counted(against) ? against.behind : null;
    const gap = counted(against) && counted(drift) ? drift.behind - against.behind : null;
    const sideOfMain = drift.relation === "equal" || drift.relation === "behind";
    let baselineWords;
    let kind;
    if (sideOfMain && counted(versus) && counted(against) && versus.behind === 0 && gap === 0) {
      baselineWords = "Baseline at the fork";
      kind = "same";
    } else if (sideOfMain && counted(versus) && counted(against) && versus.behind === 0 && gap > 0) {
      baselineWords = `Baseline ${gap} behind the fork`;
      kind = "older";
    } else if (sideOfMain && counted(versus) && versus.behind > 0) {
      baselineWords = drift.behind === 0
        ? `Baseline ${versus.behind} ahead of the fork, at main`
        : `Baseline ${versus.behind} ahead of the fork and ${drift.behind} behind main`;
      kind = drift.behind === 0 ? "newer-at-main" : "newer";
    } else if (drift.relation === "ahead") {
      baselineWords = `Baseline ${drift.ahead} ahead of main`;
      kind = "beyond";
    } else if (drift.relation === "diverged") {
      baselineWords = "Baseline not on main's history";
      kind = "off";
    } else if (drift.relation === "differs") {
      baselineWords = "Baseline differs from main (not counted)";
      kind = "off";
    } else {
      baselineWords = sideOfMain ? `Baseline ${drift.behind} behind main, place unknown`
        : "Baseline place unknown";
      kind = "unknown";
    }
    const words = mainUnknown ? ["Main unknown"] : [
      mark(counted(against) ? commits(own, "Checkout")
        : against.relation === "differs" ? "Checkout differs from main (not counted)"
          : "Checkout unknown against main"),
      mark(counted(against) ? (main === 0 ? "main at the fork" : `main ${main} ahead of the fork`)
        : "Main unknown"),
      mark(baselineWords),
    ];
    // What the strip draws, from the same served relations: every count is read
    // from the one comparison D-03 names, and a count that cannot be read draws
    // a mark.  A cached main basis marks the counts taken against main, never
    // the first count of a Baseline ahead of the fork, and nothing without a base.
    const cached = !mainUnknown && against.basis === "cached";
    const count = (slot, value, underlined) => ({
      slot, text: `+${value}`, mark: false, cached: underlined,
    });
    const unread = (slot, underlined) => ({slot, text: "?", mark: true, cached: underlined});
    const mainCount = !counted(against) ? unread("main", cached)
      : main > 0 ? count("main", main, cached) : null;
    const counts = [];
    if (own !== 0) counts.push(own === null ? unread("arm", cached) : count("arm", own, cached));
    if (mainUnknown) {
      kind = "no-main";
    } else if (kind === "older") {
      counts.push(count("gap", gap, cached), mainCount);
    } else if (kind === "newer" || kind === "newer-at-main") {
      counts.push(count("first", versus.behind, false));
      if (drift.behind > 0) counts.push(count("second", drift.behind, cached));
    } else if (kind === "beyond") {
      counts.push(mainCount, count("beyond", drift.ahead, cached));
    } else if (kind === "off" || kind === "unknown") {
      counts.push(mainCount);
    } else {
      counts.push(mainCount);
    }
    return {
      tones,
      words,
      layout: {kind, arm: own !== 0, counts: counts.filter((entry) => entry !== null)},
      link: mainUnknown ? {tone: "grey", dashed: true} : {tone: tones.main, dashed: false},
      check: tones.checkout === "green" && tones.main === "green" && tones.baseline === "green",
    };
  }

  // The strip is drawn from custom properties in CSS: the model names the case
  // and each count's segment, and CSS holds every slot, radius and offset.  The
  // case rides on a data attribute so a poll that changes it never changes the
  // tag's class list.  Painting order is the order below: lines, rings, the fork
  // dot, M, then C, so C and its check mark are never covered; the counts are
  // for the eye only, the words are the image's name.
  function baselineLineHtml(baseline) {
    const model = baselineLineModel(baseline);
    if (model === null) return "";
    const {layout} = model;
    const point = (name, tone, extra, inner) =>
      `<span class="baseline-point" data-point="${name}" data-tone="${tone}"${extra}>${inner}</span>`;
    const link = (name, tone, extra) =>
      `<span class="baseline-link" data-link="${name}" data-tone="${tone}"${extra}></span>`;
    // The arm runs from the fork dot up to C as an anti-aliased stroke.
    const arm = `<span class="baseline-link" data-link="arm" data-tone="${model.tones.checkout}">` +
      '<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">' +
      '<line x1="0" y1="100" x2="100" y2="0" vector-effect="non-scaling-stroke"/></svg></span>';
    const countHtml = (entry) =>
      `<span class="baseline-count" data-slot="${entry.slot}"` +
      `${entry.mark ? " data-mark" : ""}${entry.cached ? " data-cached" : ""} ` +
      `aria-hidden="true">${text(entry.text)}</span>`;
    const offLine = ["off", "unknown", "no-main"].includes(layout.kind);
    const words = text(model.words.join(", "));
    return `<span class="card-baseline" data-case="${layout.kind}" role="img" ` +
      `aria-label="${words}" title="${words}">` +
      link("main", model.link.tone, model.link.dashed ? ' data-line="dashed"' : "") +
      (layout.arm ? arm : "") +
      layout.counts.map(countHtml).join("") +
      (offLine ? "" : point("B", model.tones.baseline, "", "")) +
      '<span class="baseline-point" data-point="fork"></span>' +
      point("M", model.tones.main, "", "") +
      point("C", model.tones.checkout, ` data-at="${layout.arm ? "arm" : "fork"}"`,
        model.check ? '<span class="baseline-check">&#10003;</span>' : "") +
      "</span>";
  }

  // The attention items that name each work item.  An item awaiting its merge
  // is left out: the Code Status of its card already says so.  A moved base is
  // left out too: the baseline line of the card draws it.
  function cardAttentionMap() {
    const items = new Map();
    const document = servedCheckoutsDocument();
    if (document === null) return items;
    document.attention.forEach((item) => {
      if (item.class === "awaiting_merge" || item.code === "base_moved") return;
      item.packages.forEach((path) => {
        if (!items.has(path)) items.set(path, []);
        items.get(path).push(item);
      });
    });
    return items;
  }

  function codeStatusPillHtml(status) {
    return `<span class="card-code-status" data-state="${text(status.state)}" ` +
      `aria-label="${text(`Code Status: ${status.text}`)}">${text(status.text)}</span>`;
  }

  function attentionBadgeHtml(item) {
    const words = codeWords("cardBadge", item.code) === item.code
      ? text(codeWords("attentionClass", item.class))
      : wordText("cardBadge", item.code, {count: item.count});
    return `<span class="card-attention" data-code="${text(item.code)}" ` +
      `title="${attentionWords(item)}">${words}</span>`;
  }

  // The checkout facts a card carries: its Code Status and one badge per
  // attention item that names it.
  function cardFactsHtml(path) {
    const status = cardCodeStatus.get(path);
    return (status === undefined ? "" : codeStatusPillHtml(status)) +
      (cardAttention.get(path) || []).map(attentionBadgeHtml).join("") +
      baselineLineHtml(cardBaseline.get(path));
  }

  // The one search text of a card: its work item's fields, its Code Status and
  // the words of its baseline line.  Both render paths read it from here.
  function cardSearchText(entry) {
    const model = baselineLineModel(cardBaseline.get(entry.package_path));
    return searchText(entry, [
      cardCodeStatus.get(entry.package_path)?.text,
      ...(model === null ? [] : model.words),
    ].filter((value) => value !== null && value !== undefined).join(" "));
  }

  function searchText(entry, line) {
    return [
      entry.package_path, entry.package_id, entry.stage, entry.relationship.program.title,
      ...DECLARED_FIELDS.map((field) => entry.declared[field]),
      ...entry.reported_fields.map((field) => field.value),
      line,
    ].filter((value) => value !== null && value !== undefined).join(" ").toLowerCase();
  }

  // The folder name is what tells one card's path from its neighbours': the
  // column and the row already name the project and the stage.
  function folderNameOf(path) {
    const parts = String(path).split("/");
    return parts[parts.length - 1] || String(path);
  }

  // Cards an automatic install changed.  A mark is keyed by the card's identity
  // (its unique Package ID, else its folder path) so a later redraw or a stage
  // move keeps it; only the timer empties the set.
  const changeMarks = new Set();
  let changeMarkTimer = null;
  let markIndexCatalog = null;
  let markIndex = null;

  function markKeyOf(entry, ids) {
    return entry.package_id && ids.get(entry.package_id)
      ? `id:${entry.package_id}` : `path:${entry.package_path}`;
  }

  function markKeyInDisplayed(entry) {
    if (markIndexCatalog !== displayed) {
      markIndexCatalog = displayed;
      markIndex = indexByPackageId(displayed.entries);
    }
    return markKeyOf(entry, markIndex);
  }

  function changeMarksBetween(from, to) {
    const before = indexByPackageId(from.entries);
    const after = indexByPackageId(to.entries);
    const byPath = new Map(from.entries.map((entry) => [entry.package_path, entry]));
    const keys = [];
    to.entries.forEach((entry) => {
      const unique = entry.package_id && before.get(entry.package_id) && after.get(entry.package_id);
      const prior = unique ? before.get(entry.package_id) : byPath.get(entry.package_path);
      const changed = !prior || prior.stage !== entry.stage || prior.project !== entry.project ||
        prior.declared.title !== entry.declared.title ||
        prior.declared.status !== entry.declared.status;
      if (changed) keys.push(markKeyOf(entry, after));
    });
    return keys;
  }

  function readerIsPresent() {
    return document.visibilityState === "visible" && document.hasFocus();
  }

  function stopChangeMarkTimer() {
    if (changeMarkTimer === null) return;
    window.clearTimeout(changeMarkTimer);
    changeMarkTimer = null;
  }

  function startChangeMarkTimer() {
    stopChangeMarkTimer();
    changeMarkTimer = window.setTimeout(() => {
      changeMarkTimer = null;
      changeMarks.clear();
      board.querySelectorAll(".card.changed").forEach((card) => card.classList.remove("changed"));
    }, CHANGE_MARK_MS);
  }

  // The reader coming back starts the clock for marks made while they were away.
  function resumeChangeMarkTimer() {
    if (changeMarks.size && changeMarkTimer === null && readerIsPresent()) startChangeMarkTimer();
  }

  // The declared target folder when it differs from the project, else "".
  function differingTargetFolder(entry) {
    return entry.declared.target_project &&
      entry.declared.target_project !== entry.project ? entry.declared.target_project : "";
  }

  // The card's start text names the ready signal for a screen reader, and the
  // panel's Needs is the one text list of the outstanding prerequisites, so the
  // card writes none of them.
  function cardHtml(entry) {
    const selected = selectedPath === entry.package_path;
    const changed = changeMarks.has(markKeyInDisplayed(entry));
    const idAttribute = entry.package_id
      ? ` data-package-id="${text(entry.package_id)}"` : "";
    const targetProject = differingTargetFolder(entry);
    const facts = cardFactsHtml(entry.package_path);
    cardFactsMarkup.set(entry.package_path, facts);
    return `<button class="card${selected ? " selected" : ""}${changed ? " changed" : ""}" ` +
      'type="button" ' +
      `aria-pressed="${selected}" data-package-path="${text(entry.package_path)}"` +
      `${idAttribute} data-search="${text(cardSearchText(entry))}">` +
      `<span class="card-title">${text(titleOf(entry))}</span>` +
      `<span class="card-filepath" title="${text(entry.package_path)}" ` +
      `aria-label="${text(`Filepath: ${entry.package_path}`)}">${text(folderNameOf(entry.package_path))}</span>` +
      '<span class="card-tags">' +
      (targetProject ? `<span class="card-project" ` +
        `aria-label="${text(`Target Folder: ${targetProject}`)}">${text(targetProject)}</span>` : "") +
      `<span class="card-facts">${facts}</span></span>` +
      '<span class="visually-hidden card-start-text"></span>' +
      "</button>";
  }

  function cellHtml(cell, gutter) {
    const padding = gutter ? ` style="padding-left:${gutter}px"` : "";
    if (!cell.length) return `<div class="cell vacant"${padding}><span class="empty">—</span></div>`;
    return `<div class="cell"${padding}>` +
      cell.map((entry) => cardHtml(entry)).join("") + "</div>";
  }

  // Finished ("terminal") stages the reader has chosen to hide right now.  The
  // set is recomputed on every render because the completion policy can change
  // when board settings are saved.  When the box is unchecked the set is empty,
  // so finished rows are treated like any other row.
  function gatedTerminalStages() {
    if (!hideTerminalRows) return new Set();
    return new Set(displayed?.terminal_stages || []);
  }

  function inventoryAxes(entries) {
    // Terminal gating is purely a browser display choice: it removes finished
    // rows from this render and touches neither the catalog nor the saved
    // completion policy.  Unchecking the control restores those rows.
    const gatedStages = gatedTerminalStages();
    const inventory = displayed?.inventory || { projects: [], stages: [] };
    const eligibleStages = [];
    const stages = [];
    const stageByKey = new Map();
    inventory.stages.forEach((record) => {
      const key = stageKeyOf(record.stage);
      let dimension = stageByKey.get(key);
      if (!dimension) {
        dimension = { key, stage: record.stage, availability: record.availability };
        stageByKey.set(key, dimension);
        eligibleStages.push(dimension);
      } else if (record.availability === "incomplete") {
        dimension.availability = "incomplete";
      }
    });
    eligibleStages.forEach((dimension) => {
      if (gatedStages.has(dimension.stage)) return;
      stages.push(dimension);
    });

    const entryProjects = new Set(entries.map((entry) => entry.project));
    const hasEligibleStages = eligibleStages.length > 0;
    // Explain hidden finished work even when empty unfinished rows remain.
    const terminalHidden = (hasEligibleStages && stages.length === 0) ||
      (hideTerminalRows && displayed?.entries.length > 0 && entries.length === 0);
    const projects = [];
    inventory.projects.forEach((record) => {
      const projectStages = inventory.stages.filter((stage) => stage.project === record.name);
      const incompleteStage = projectStages.some((stage) =>
        stage.availability === "incomplete");
      const dimension = {
        key: record.name,
        project: record.name,
        availability: record.availability,
        incompleteStage,
      };
      if (!compactView || dimension.availability === "incomplete" || incompleteStage || entryProjects.has(record.name)) {
        projects.push(dimension);
      }
    });

    const populatedStages = new Set();
    const populatedProjects = new Set();
    entries.forEach((entry) => {
      const stage = stageKeyOf(entry.stage);
      if (stageByKey.has(stage)) populatedStages.add(stage);
      populatedProjects.add(entry.project);
    });
    const visibleStages = compactView
      ? stages.filter((stage) => stage.availability === "incomplete" || populatedStages.has(stage.key))
      : stages;
    const order = new Map(projectedStageNames().map((stage, index) => [stage, index]));
    visibleStages.sort((first, second) =>
      (order.get(first.key) ?? Number.MAX_SAFE_INTEGER) -
      (order.get(second.key) ?? Number.MAX_SAFE_INTEGER));
    const visibleProjects = compactView
      ? projects.filter((project) =>
        project.availability === "incomplete" || project.incompleteStage ||
          populatedProjects.has(project.key))
      : projects;
    return { stages: visibleStages, projects: visibleProjects, hasEligibleStages, terminalHidden };
  }

  function dimensionNotice(dimension) {
    return dimension.availability === "incomplete"
      ? '<span class="dimension-incomplete" title="Discovery is incomplete; this dimension may contain undiscovered work items">' +
        "incomplete / unavailable</span>"
      : "";
  }

  // Whether the document holds something unknown that could hide a clone of
  // any project, so that no column can be called clean.
  function holdsUnattributedUnknown(document) {
    return document.folders.some((folder) => folder.status !== "ok") ||
      document.diagnostics.some((item) => item.code === "unrepresentable_path") ||
      document.repositories.some((group) => group.remote === null &&
        group.clones.some((clone) => clone.status !== "ok"));
  }

  // Whether one clone holds no local work and its default branch is the one a
  // live remote check just reported.
  function isCleanSyncedClone(group, clone) {
    if (group.remote === null || group.remote.check.status !== "live") return false;
    const {name, sha} = group.default_branch;
    return !clone.bare && cloneHoldsNoLocalWork(clone) &&
      !clone.worktrees.some((worktree) => worktree.index_lock) &&
      name !== null && sha !== null &&
      clone.local_default?.name === name && clone.local_default.sha === sha;
  }

  // The colour state of a project's repositories: any failed wins, else any
  // pending, and passed only when every one passed.
  function combinedCiState(groups) {
    const states = groups.map((group) => group.default_branch.ci);
    if (states.includes("failed")) return "failed";
    if (states.includes("pending")) return "pending";
    if (states.length && states.every((state) => state === "passed")) return "passed";
    return null;
  }

  // The marker of a column whose project has a repository with every clone clean
  // and synced; "" when it does not, or when that cannot be told.
  function cleanMarkerHtml(project) {
    const served = servedCheckoutsDocument();
    if (served === null || holdsUnattributedUnknown(served)) return "";
    const groups = served.repositories.filter((group) =>
      group.clones.some((clone) => checkoutName(clone.path) === project));
    if (!groups.length || !groups.every((group) =>
      group.clones.every((clone) => isCleanSyncedClone(group, clone)))) return "";
    const ci = combinedCiState(groups);
    const words = ci === null ? "" : `; CI ${ci}`;
    const tone = ci === null ? "" : ` ci-${ci}`;
    const label = text("Repository clean and synced as of " +
      clockText(utcDate(served.observed_at), false) + words);
    return `<span class="clean-marker${tone}" role="img" aria-label="${label}" title="${label}"> ✦</span>`;
  }

  function columnHeadHtml(project) {
    return `<h2 class="column-head">${text(project.project)}${cleanMarkerHtml(project.project)}` +
      `${dimensionNotice(project)}</h2>`;
  }

  function workspaceDiagnostics(snapshot) {
    if (!snapshot) return [];
    const diagnostics = [...(snapshot.discovery_diagnostics || [])];
    [snapshot.identity_coverage, snapshot.program_coverage].forEach((coverage) => {
      diagnostics.push(...(coverage?.diagnostics || []));
    });
    return diagnostics;
  }

  function syncBoardIssues(panel = board.querySelector("#board-issues")) {
    const diagnostics = workspaceDiagnostics(displayed);
    // A checkouts failure is a card-scoped part beside the catalog's refresh
    // issue: it never changes the catalog, focus or selection, and it never reaches the live region.
    const checkoutsFailure = checkoutsOutcome.state === "failed"
      ? checkoutsOutcome.failure : null;
    if (!diagnostics.length && !refreshFailure && !checkoutsFailure) {
      panel?.remove();
      return;
    }
    // Each part is its own element so one issue stays addressable when both
    // kinds are present; the separator keeps the summary text unchanged.
    const summary = [
      diagnostics.length
        ? `<span class="workspace-issue-summary">${text(`Workspace issues: ${
          diagnostics.map((item) => item.code).join(", ")} (${diagnostics.length})`)}</span>` : "",
      refreshFailure
        ? `<span class="refresh-issue-summary">${text(`Latest refresh issue: ${refreshFailure}`)}</span>` : "",
      checkoutsFailure
        ? `<span class="checkouts-issue-summary">${text(`Code Status unavailable: ${checkoutsFailure}`)}</span>` : "",
    ].filter(Boolean).join(" · ");
    const issueItems = diagnostics.map((item) =>
      `<li><code>${text(item.code)}</code> ${text(item.message)}</li>`).join("");
    const refreshItem = refreshFailure
      ? `<li><code>refresh</code> ${text(refreshFailure)}</li>` : "";
    const checkoutsItem = checkoutsFailure
      ? `<li><code>checkouts</code> ${text(`Code Status unavailable: ${checkoutsFailure}`)}</li>` : "";
    if (!panel) {
      panel = document.createElement("details");
      panel.id = "board-issues";
      panel.className = "board-issues";
      panel.innerHTML = '<summary></summary><ul class="diagnostics"></ul>';
    }
    panel.querySelector("summary").innerHTML = summary;
    panel.querySelector("ul").innerHTML = issueItems + refreshItem + checkoutsItem;
    if (board.firstElementChild !== panel) board.prepend(panel);
  }

  function terminalHiddenHtml() {
    return '<p class="empty board-empty terminal-hidden">Finished rows are hidden. ' +
      'Uncheck “Hide terminal rows” to show them.</p>';
  }

  function emptyBoardHtml(axes, entries) {
    if (!displayed) return '<p class="empty board-empty">No work items in the catalog.</p>';
    if (!displayed.entries.length && !displayed.inventory.projects.length && !displayed.inventory.stages.length) {
      return '<p class="empty board-empty">No work items in the catalog.</p>';
    }
    // Name hidden finished rows before the generic empty-board explanations.
    if (axes.terminalHidden) {
      return terminalHiddenHtml();
    }
    const incomplete = displayed.inventory.projects.some((project) => project.availability === "incomplete") ||
      displayed.inventory.stages.some((stage) =>
        stage.availability === "incomplete");
    if (incomplete && !axes.stages.length) {
      return '<p class="empty board-empty incomplete-empty">Discovery is incomplete; unavailable dimensions remain hidden until they can be confirmed.</p>';
    }
    if (!axes.hasEligibleStages) {
      if (!compactView && displayed.inventory.projects.length) {
        return '<p class="empty board-empty no-eligible-stages">No eligible stage directories were found.</p>';
      }
      return '<p class="empty board-empty compact-hidden">Empty folders are hidden. Uncheck “Hide empty rows and columns” to show them.</p>';
    }
    if (compactView && !axes.stages.length && !axes.projects.length) {
      return '<p class="empty board-empty compact-hidden">Empty folders are hidden. Uncheck “Hide empty rows and columns” to show them.</p>';
    }
    if (!entries.length) {
      return '<p class="empty board-empty admitted-empty">The catalog contains admitted folders but no work items.</p>';
    }
    return '<p class="empty board-empty">No work items match the current board.</p>';
  }

  // The catalog the board on screen was drawn from: a card's identity across a
  // redraw is judged between it and the catalog about to be drawn.
  let renderedCatalog = null;

  // The path a card follows to in the catalog being drawn.  Its Package ID
  // identifies it when exactly one entry carries that ID in both catalogs, so a
  // card that changed stage is still the same card; otherwise its folder path
  // does, and a path no longer present identifies nothing.
  function followedPath(path, from, to) {
    if (!from || !to) return null;
    const source = from.entries.find((entry) => entry.package_path === path);
    if (!source) return null;
    if (source.package_id) {
      const before = indexByPackageId(from.entries).get(source.package_id);
      const after = indexByPackageId(to.entries).get(source.package_id);
      if (before && after) return after.package_path;
    }
    return to.entries.some((entry) => entry.package_path === path) ? path : null;
  }

  // What a redraw must hand back to the reader: the card the window position is
  // held to (the focused card, else the selected one), the focus it holds, and
  // the window scroll.  Nothing is kept while another view is shown, whose
  // own rows stay put and whose scroll and focus an install must not touch.
  function captureReaderPlace() {
    if (shownView !== VIEW_BOARD) return null;
    const active = document.activeElement;
    const place = {
      scrollX: window.scrollX,
      scrollY: window.scrollY,
      issuesFocus: board.querySelector("#board-issues")?.contains(active) ? active : null,
      anchor: null,
    };
    const focused = active instanceof Element ? active.closest(".card") : null;
    const card = board.contains(focused) ? focused : board.querySelector(".card.selected");
    const entry = card ? renderedEntries.get(card.dataset.packagePath) : null;
    if (card && entry) {
      place.anchor = {
        path: followedPath(card.dataset.packagePath, renderedCatalog, displayed),
        focused: card === focused,
        stage: entry.stage,
        column: columnKeyOf(entry),
        rect: card.getBoundingClientRect(),
      };
    }
    return place;
  }

  function restoreReaderPlace(place) {
    if (place === null) return;
    const anchor = place.anchor;
    const card = anchor && anchor.path !== null
      ? [...board.querySelectorAll(".card")].find((item) =>
        item.dataset.packagePath === anchor.path) : null;
    const entry = card ? renderedEntries.get(anchor.path) : null;
    const shown = Boolean(card) && !card.hidden && Boolean(entry);
    if (shown && anchor.focused) card.focus({preventScroll: true});
    if (place.issuesFocus?.isConnected) place.issuesFocus.focus({preventScroll: true});
    if (shown && entry.stage === anchor.stage && columnKeyOf(entry) === anchor.column) {
      const rect = card.getBoundingClientRect();
      window.scrollBy({left: rect.left - anchor.rect.left, top: rect.top - anchor.rect.top,
        behavior: "instant"});
    } else {
      window.scrollTo({left: place.scrollX, top: place.scrollY, behavior: "instant"});
    }
  }

  function renderBoard() {
    const place = captureReaderPlace();
    renderBoardGrid();
    renderWorkItemPanel();
    restoreReaderPlace(place);
    renderedCatalog = displayed;
    // Every board change rebuilds the rendered entry set, and the Repositories
    // view's buttons follow it, so the writer redraws that view in the same step
    // instead of leaving it to the next checkouts settle.  Nothing is captured or
    // restored for the reader's place here: the view keeps its own on redraw, and
    // captureReaderPlace ignores the board while this view is shown.
    if (shownView === VIEW_CHECKOUTS && checkoutsOutcome.state === "ready") renderCheckouts();
  }

  function renderBoardGrid() {
    // Finished rows the reader is hiding are removed from the working entry set
    // (not just from the axes) so dependency edges, rail planning, and column
    // depths treat them as absent, exactly like an entry outside the board.
    const gatedStages = gatedTerminalStages();
    const catalogEntries = displayed ? displayed.entries : [];
    const entries = catalogEntries.filter((entry) => !gatedStages.has(entry.stage));
    const byId = indexByPackageId(entries);
    // The board's own index holds the unique displayed cards the panel links
    // read; the catalog's holds every displayed entry, so the readiness pass and
    // the panel's Needs still find a prerequisite in a hidden finished row.
    catalogById = indexByPackageId(catalogEntries);
    boardById = byId;
    // A render shows the current lines for the snapshot it is given, so a
    // catalog change and the checkouts outcome never disagree about them.
    renderedEntries = new Map(entries.map((entry) => [entry.package_path, entry]));
    cardCodeStatus = codeStatusLineMap();
    cardBaseline = baselineMap();
    cardAttention = cardAttentionMap();
    cardMergedOnMain = mergedOnMainMap();
    cardFactsMarkup = new Map();
    const axes = inventoryAxes(entries);
    const issues = board.querySelector("#board-issues");
    issues?.remove();
    const columns = axes.projects.map((project) => [project.key, project.project]);
    railColumns = columns.map(([key]) => key);
    railPlan = new Map();
    railEdges = [];
    const setBoardColumns = (gutters) => {
      const widths = gutters.map((gutter) => `calc(var(--card-min-width) + ${gutter}px)`);
      board.style.setProperty("--column-tracks", widths.map((width) =>
        `minmax(${width}, 1fr)`).join(" "));
      board.style.setProperty("--board-min-width", widths.length
        ? `calc(var(--label-min-width) + ${widths.join(" + ")} + ` +
          `${columns.length * .9}rem + var(--board-horizontal-padding))`
        : "100vw");
    };
    if (!axes.stages.length && axes.projects.length && !axes.terminalHidden) {
      setBoardColumns(columns.map(() => 0));
      board.innerHTML = '<h2 class="board-corner" aria-hidden="true"></h2>' +
        axes.projects.map(columnHeadHtml).join("") +
        '<p class="empty board-empty no-eligible-stages">No eligible stage directories were found.</p>';
      syncBoardIssues(issues);
      return;
    }
    if (!axes.stages.length || !axes.projects.length) {
      setBoardColumns([]);
      board.innerHTML = emptyBoardHtml(axes, entries);
      syncBoardIssues(issues);
      return;
    }
    railEdges = planEdges(entries, byId);
    const plans = new Map(columns.map(([key]) => {
      const columnEntries = entries.filter((entry) => columnKeyOf(entry) === key);
      const depth = depthForColumn(columnEntries, railEdges);
      const cells = new Map();
      const positions = new Map();
      const bandSlots = new Map();
      let position = 0;
      axes.stages.forEach((stage) => {
        bandSlots.set(rowDataKeyOf(stage.stage), position++);
        const ordered = orderCell(columnEntries.filter((entry) =>
          stageKeyOf(entry.stage) === stage.key), depth);
        cells.set(stage.key, ordered);
        ordered.forEach((entry) => positions.set(entry.package_id, position++));
      });
      const intervals = railEdges.filter((edge) =>
        edge.sourceColumn === key || edge.dependentColumn === key).map((edge) => {
        const local = edge.sourceColumn === edge.dependentColumn;
        const first = local ? positions.get(edge.source) : bandSlots.get(edge.row);
        const last = positions.get(edge.dependentColumn === key ? edge.dependent : edge.source);
        return {edge, start: Math.min(first, last), end: Math.max(first, last)};
      });
      intervals.sort((a, b) => a.start - b.start || a.end - b.end ||
        a.edge.source.localeCompare(b.edge.source) || a.edge.dependent.localeCompare(b.edge.dependent));
      const ends = [];
      const lanes = new Map();
      intervals.forEach(({edge, start, end}) => {
        // Closed intervals sharing a card or band position cannot share a lane.
        let lane = ends.findIndex((lastEnd) => lastEnd < start);
        if (lane < 0) {
          if (ends.length === RAIL_LANE_CAP) return;
          lane = ends.length;
        }
        ends[lane] = end;
        lanes.set(`${edge.source}>${edge.dependent}`, lane);
      });
      railPlan.set(key, {lanes});
      return [key, {cells, reserved: ends.length}];
    }));
    const bands = new Map();
    railEdges.forEach((edge) => {
      const pair = `${edge.source}>${edge.dependent}`;
      edge.drawn = railPlan.get(edge.sourceColumn).lanes.has(pair) &&
        railPlan.get(edge.dependentColumn).lanes.has(pair);
      if (!edge.drawn || edge.sourceColumn === edge.dependentColumn) return;
      edge.bandLane = bands.get(edge.row) || 0;
      bands.set(edge.row, edge.bandLane + 1);
    });
    setBoardColumns(columns.map(([key]) => {
      const reserved = plans.get(key).reserved;
      return reserved ? reserved * RAIL_PITCH + RAIL_INSET : 0;
    }));
    let html = (!entries.length
      ? (axes.terminalHidden ? terminalHiddenHtml()
        : `<p class="empty board-empty admitted-empty">${axes.stages.some((stage) => stage.availability === "incomplete")
        ? "The catalog has incomplete dimensions; no work items are currently available."
        : "The catalog contains admitted folders but no work items."}</p>`) : "") +
      '<h2 class="board-corner" aria-hidden="true"></h2>' +
      axes.projects.map(columnHeadHtml).join("");
    axes.stages.forEach((stage) => {
      const key = stage.key;
      const rowKey = rowDataKeyOf(stage.stage);
      const cells = columns.map(([columnKey]) => {
        const { cells: orderedCells, reserved } = plans.get(columnKey);
        const gutter = reserved ? reserved * RAIL_PITCH + RAIL_INSET : 0;
        return cellHtml(orderedCells.get(key), gutter);
      }).join("");
      const band = bands.has(rowKey)
        ? `<span class="connection-band" aria-hidden="true" ` +
          `style="height:${bands.get(rowKey) * RAIL_PITCH + RAIL_INSET}px"></span>` : "";
      html += `<section class="board-row" data-lifecycle="${text(rowDataKeyOf(stage.stage))}">${band}` +
        `<h2 class="row-head">${text(stageLabelOf(stage.stage))}${dimensionNotice(stage)}</h2>${cells}</section>`;
    });
    board.innerHTML = html;
    syncBoardIssues(issues);
    applyFilter();
  }

  function applyFilter() {
    // The Deploy keys view hides the shared search; its query is kept for the
    // views that show it.
    if (shownView === VIEW_KEYS) return;
    const query = filter.value.trim().toLowerCase();
    // The one query applies to the shown view: a checkouts group stays while
    // its served names, branches or work items match, and is hidden otherwise.
    if (shownView === VIEW_CHECKOUTS) {
      checkoutsBody.querySelectorAll(".checkouts-group").forEach((group) => {
        const search = group.dataset.search || "";
        const hide = Boolean(query) && !search.includes(query);
        // An attribute write is a change even when it repeats the value, so an
        // unchanged refresh writes nothing.
        if (group.hidden !== hide) group.hidden = hide;
      });
      filterQuietRow(query);
      return;
    }
    board.querySelectorAll(".card").forEach((card) => {
      card.hidden = Boolean(query) && !card.dataset.search.includes(query);
    });
    board.querySelectorAll(".cell").forEach((cell) => {
      const cards = [...cell.querySelectorAll(".card")];
      cell.classList.toggle("filtered-empty", cards.length > 0 && cards.every((card) => card.hidden));
    });
    drawRails();
  }

  // The quiet line counts the quiet repositories the search matches, using
  // the same text a line of that repository would be searched by.  With no
  // query it counts them all; when none match it is hidden.
  function quietLineWords(count) {
    return count === 1
      ? wordText("text", "quietLineOne", {})
      : wordText("text", "quietLine", {count});
  }

  function filterQuietRow(query) {
    const line = checkoutsBody.querySelector(".checkouts-quiet-line");
    if (line === null) return;
    const searches = JSON.parse(line.dataset.searches);
    const matching = query
      ? searches.filter((search) => search.includes(query)).length
      : searches.length;
    const hide = matching === 0;
    if (line.hidden !== hide) line.hidden = hide;
    const count = line.querySelector(".checkouts-quiet-count");
    const words = quietLineWords(matching);
    if (count.textContent !== words) count.textContent = words;
  }

  // A card's tags are rewritten in place while the new facts have the same
  // tags in the same order, so a tag whose words change stays the same element;
  // only a tag that appears or goes replaces the row.
  function rewriteCardFacts(facts, html) {
    const holder = document.createElement("template");
    holder.innerHTML = html;
    const next = [...holder.content.children];
    const current = [...facts.children];
    const sameTags = next.length === current.length && next.every((tag, index) =>
      tag.className === current[index].className &&
      tag.dataset.code === current[index].dataset.code);
    if (!sameTags) {
      facts.replaceChildren(...next);
      return;
    }
    next.forEach((tag, index) => {
      const shown = current[index];
      if (tag.classList.contains("card-baseline")) {
        if (shown.outerHTML !== tag.outerHTML) shown.replaceWith(tag);
        return;
      }
      [...tag.attributes].forEach((attribute) => {
        if (shown.getAttribute(attribute.name) !== attribute.value) {
          shown.setAttribute(attribute.name, attribute.value);
        }
      });
      if (shown.textContent !== tag.textContent) shown.textContent = tag.textContent;
    });
  }

  // Every settled checkouts outcome reaches the rendered board directly: only
  // each column heading's marker and each card's checkout facts (its Code Status
  // and attention badges) and search text change, so keyboard focus, selection,
  // the issues panel's open state and the scroll position stay, and one filter
  // pass redraws the rails.
  // A changed merge fact is its own reason for that pass: a prerequisite that
  // merges in a hidden row rewrites no displayed card, so nothing else would
  // redraw the arrows and the ready signal.  Rebuilding the board here would
  // lose all four, and a fact that no card's path holds is simply absent.  The
  // work item panel follows the same outcome.
  function updateCardCodeStatus() {
    const mergeFacts = mergedOnMainMap();
    const mergeFactsChanged = !sameMergeFacts(cardMergedOnMain, mergeFacts);
    cardMergedOnMain = mergeFacts;
    cardCodeStatus = codeStatusLineMap();
    cardBaseline = baselineMap();
    cardAttention = cardAttentionMap();
    let changed = false;
    // A marker can change how a heading wraps, which moves the rails.
    board.querySelectorAll(".column-head").forEach((head) => {
      const shown = head.querySelector(".clean-marker");
      const html = cleanMarkerHtml(head.firstChild.textContent);
      if ((shown?.outerHTML ?? "") === html) return;
      shown?.remove();
      head.firstChild.after(document.createRange().createContextualFragment(html));
      changed = true;
    });
    board.querySelectorAll(".card[data-package-path]").forEach((card) => {
      const path = card.dataset.packagePath;
      const html = cardFactsHtml(path);
      if (cardFactsMarkup.get(path) !== html) {
        cardFactsMarkup.set(path, html);
        rewriteCardFacts(card.querySelector(".card-facts"), html);
        changed = true;
      }
      const entry = renderedEntries.get(path);
      if (entry) {
        const search = cardSearchText(entry);
        if (card.dataset.search !== search) {
          card.dataset.search = search;
          changed = true;
        }
      }
    });
    if (changed || mergeFactsChanged) applyFilter();
    renderWorkItemPanel();
  }

  function drawRails() {
    board.querySelector(".rail-layer")?.remove();
    if (!displayed) return;
    const heads = [...board.querySelectorAll(".column-head")];
    const boardRect = board.getBoundingClientRect();
    const cards = new Map();
    board.querySelectorAll(".card[data-package-id]").forEach((card) => {
      if (!card.hidden) cards.set(card.dataset.packageId, card);
    });
    // The one readiness pass, run after the visible-card map and before any
    // connection is chosen: a prerequisite is outstanding unless its own served
    // merge fact says it merged, read through the full catalog, so neither the
    // search box nor Hide terminal rows decides that.  While no document is
    // served every declared prerequisite is outstanding.  The outstanding pairs
    // are the only connections the board draws, and they decide the ready
    // signal of every rendered card below.
    const open = new Map();
    const outstandingPairs = new Set();
    board.querySelectorAll(".card[data-package-path]").forEach((card) => {
      const entry = renderedEntries.get(card.dataset.packagePath);
      const outstanding = entry === undefined ? [] : outstandingPrerequisites(entry);
      open.set(card, {outstanding});
      outstanding.forEach(({target}) => {
        if (target) outstandingPairs.add(`${target.package_id}>${entry.package_id}`);
      });
    });
    const visibleEdges = railEdges.filter((edge) =>
      cards.has(edge.source) && cards.has(edge.dependent) &&
      outstandingPairs.has(`${edge.source}>${edge.dependent}`));
    open.forEach(({outstanding}, card) => {
      const ready = outstanding.length === 0;
      card.classList.toggle("no-incoming-arrow", ready);
      card.querySelector(".card-start-text").textContent =
        ready ? "No outstanding prerequisite." : "";
    });
    const selected = [...cards.values()].find((card) => card.dataset.packagePath === selectedPath);
    const selectedId = selected?.dataset.packageId;
    const related = (edge) => edge.source === selectedId || edge.dependent === selectedId;
    // The cards at the other end of the selected card's outstanding
    // connections are marked, whether or not a lane was free to draw one;
    // nothing waits on a merged prerequisite, so its card is not marked.
    const relatedIds = new Set();
    if (selectedId) {
      visibleEdges.filter(related).forEach((edge) =>
        relatedIds.add(edge.source === selectedId ? edge.dependent : edge.source));
    }
    board.querySelectorAll(".card").forEach((card) => {
      card.classList.toggle("related", !card.hidden && relatedIds.has(card.dataset.packageId));
    });
    // A connection that found no free lane is drawn only while one of its cards
    // is selected, over the lanes the gutter already has, so the selected card
    // always shows every outstanding connection it has.
    const overflowEdges = selectedId
      ? visibleEdges.filter((edge) => !edge.drawn && related(edge)) : [];
    const drawnEdges = [...visibleEdges.filter((edge) => edge.drawn), ...overflowEdges];
    if (!drawnEdges.length) return;
    const bands = new Map([...board.querySelectorAll(".board-row")].map((row) =>
      [row.dataset.lifecycle, row.querySelector(".connection-band")]));
    const rowHeads = new Map([...board.querySelectorAll(".board-row")].map((row) =>
      [row.dataset.lifecycle, row.querySelector(".row-head")]));
    // A column that gave the connection no lane has every lane in use, so the
    // overflow connection borrows one of them by its own index.
    const laneX = (key, edge) => {
      const columnLeft = heads[railColumns.indexOf(key)].offsetLeft;
      const planned = railPlan.get(key).lanes.get(`${edge.source}>${edge.dependent}`);
      const lane = planned === undefined
        ? overflowEdges.indexOf(edge) % RAIL_LANE_CAP : planned;
      return columnLeft + (lane + .5) * RAIL_PITCH;
    };
    // The height a connection crosses columns at: its lane in the row's band,
    // or, for an overflow connection, the band's first lane or the row's top.
    const bandYOf = (edge) => {
      const band = bands.get(edge.row);
      if (band) {
        return band.getBoundingClientRect().top - boardRect.top +
          RAIL_INSET / 2 + ((edge.bandLane ?? 0) + .5) * RAIL_PITCH;
      }
      return rowHeads.get(edge.row).getBoundingClientRect().top - boardRect.top - 3;
    };
    const port = (id, edge) => {
      const rect = cards.get(id).getBoundingClientRect();
      const incident = drawnEdges.filter((item) => item.source === id || item.dependent === id);
      return {
        x: rect.left - boardRect.left,
        y: rect.top - boardRect.top + 12 +
          (rect.height - 24) * (incident.indexOf(edge) + 1) / (incident.length + 1),
      };
    };
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "rail-layer");
    svg.setAttribute("aria-hidden", "true");
    const width = Math.max(board.scrollWidth, boardRect.width);
    const height = Math.max(board.scrollHeight, boardRect.height);
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.style.width = `${width}px`;
    svg.style.height = `${height}px`;
    svg.innerHTML = '<defs>' + ["normal", "emphasized"].map((kind) =>
      `<marker id="rail-arrow-${kind}" viewBox="0 0 10 10" refX="10" refY="5" ` +
      'markerWidth="10" markerHeight="10" markerUnits="userSpaceOnUse" orient="auto">' +
      `<path class="arrow-${kind}" d="M0 0L10 5L0 10Z"></path></marker>`).join("") + '</defs>';
    // Draw emphasized connections last so their crossings remain easy to follow.
    [...drawnEdges].sort((a, b) => Number(related(a)) - Number(related(b))).forEach((edge) => {
      const start = port(edge.source, edge);
      const end = port(edge.dependent, edge);
      const sourceX = laneX(edge.sourceColumn, edge);
      const dependentX = laneX(edge.dependentColumn, edge);
      let route = `M ${start.x - 1} ${start.y} H ${sourceX}`;
      if (edge.sourceColumn !== edge.dependentColumn) {
        route += ` V ${bandYOf(edge)} H ${dependentX}`;
      }
      route += ` V ${end.y} H ${end.x - 5}`;
      const emphasized = selectedId && related(edge);
      const group = document.createElementNS(SVG_NS, "g");
      group.setAttribute("class", "connection" +
        (selectedId ? emphasized ? " emphasized" : " muted" : "") +
        (edge.drawn ? "" : " overflow"));
      group.dataset.source = edge.source;
      group.dataset.dependent = edge.dependent;
      const halo = document.createElementNS(SVG_NS, "path");
      halo.setAttribute("class", "rail-halo");
      halo.setAttribute("d", route);
      const path = document.createElementNS(SVG_NS, "path");
      path.setAttribute("class", "rail");
      path.setAttribute("d", route);
      path.setAttribute("marker-end", `url(#rail-arrow-${emphasized ? "emphasized" : "normal"})`);
      group.append(halo, path);
      svg.append(group);
    });
    board.append(svg);
  }

  // The one place the selection changes: a path selects it and null clears it.
  // A card click toggles through select; Show on board never does.
  function setSelection(path) {
    selectedPath = path;
    board.querySelectorAll(".card").forEach((card) => {
      const selected = card.dataset.packagePath === selectedPath;
      card.classList.toggle("selected", selected);
      card.setAttribute("aria-pressed", String(selected));
    });
    drawRails();
    renderWorkItemPanel();
  }

  // ---------------------------------------------------------------------
  // The work item panel: the selected card's declared fields, relationships
  // and checkout facts, beside the board
  // ---------------------------------------------------------------------

  function panelRowHtml(label, value, cls = "") {
    return `<div class="panel-row${cls === "" ? "" : ` ${cls}`}"><dt>${text(label)}</dt><dd>${value}</dd></div>`;
  }

  // One Needs entry names a prerequisite card: a card the board displays is the
  // same kind of link the rest of the panel uses and selects it, while one in a
  // finished row Hide terminal rows removes stays plain text with its catalog
  // title.
  function needsTitleHtml(entry, target) {
    const linked = boardById.get(target.package_id) === target;
    const title = linked
      ? `<button type="button" class="panel-link" data-select-path="${text(target.package_path)}">` +
        `${text(titleOf(target))}</button>`
      : `<span class="panel-needs-title">${text(titleOf(target))}</span>`;
    return title + (columnKeyOf(target) === columnKeyOf(entry) ? ""
      : ` <span class="panel-link-project">${text(projectOf(target))}</span>`);
  }

  // Why one prerequisite is outstanding: its own served merge fact, and, for a
  // prerequisite whose card a finished row hides, where that card went.  A
  // target the scan does not list, and no document served at all, read as an
  // unknown merge fact, which is the reading the arrows use.
  function needsReasonWords(target, hiddenStages) {
    const fact = cardMergedOnMain === null ? undefined
      : cardMergedOnMain.get(target.package_path);
    const words = [wordText("prerequisiteMain",
      PREREQUISITE_MAIN_FACTS.includes(fact) ? fact : "unknown")];
    if (hiddenStages.has(target.stage)) words.push(codeWords("prerequisiteMain", "hidden"));
    return words.join(", ");
  }

  // The one text list of a card's outstanding prerequisites.  It reads the same
  // resolver and merge facts as the arrows, so it names the unresolved, the
  // undrawn and the hidden ones, and the search box never removes an entry.
  function panelNeedsHtml(entry) {
    const needs = outstandingPrerequisites(entry);
    if (!needs.length) return "";
    const hiddenStages = gatedTerminalStages();
    const items = needs.map(({target}) => {
      if (target === null) {
        return '<li><span class="link unresolved">' +
          `${text(codeWords("prerequisiteMain", "unresolved"))}</span></li>`;
      }
      return `<li>${needsTitleHtml(entry, target)} ` +
        `<span class="panel-needs-reason">${text(needsReasonWords(target, hiddenStages))}</span></li>`;
    }).join("");
    return '<section class="panel-section panel-links" data-relation="needs">' +
      `<h3>Needs</h3><ul>${items}</ul></section>`;
  }

  function packageTargetWords(target) {
    return wordText("packageTargetStatus", target.status, {
      clone: target.clone === null || target.clone === undefined ? "" : checkoutName(target.clone),
      worktree: target.worktree === null || target.worktree === undefined
        ? "" : checkoutName(target.worktree),
    });
  }

  // The drift is counted against the target clone's verdict base, so a recorded
  // count is dated by that repository's remote check.
  function baselineWords(document, item) {
    const baseline = item.baseline;
    const words = wordText("baselineStatus", baseline.status, {
      sha: baseline.sha === null || baseline.sha === undefined ? "" : String(baseline.sha).slice(0, 7),
    });
    const drift = baseline.drift;
    if (drift === null || drift === undefined) return words;
    const moved = codeWords("baselineDrift", drift.relation) === drift.relation
      ? comparisonWords(drift)
      : wordText("baselineDrift", drift.relation, {a: drift.ahead, b: drift.behind});
    const group = document.repositories.find((candidate) =>
      candidate.clones.some((clone) => clone.path === item.target.clone));
    const check = group === undefined || group.remote === null ? null : group.remote.check;
    const checkedAt = check === null || check === undefined ? null : check.checked_at;
    const basis = drift.basis === "recorded" && (checkedAt === null || checkedAt === undefined)
      ? "" : ` <span class="checkouts-basis">${basisWords(document, drift.basis, checkedAt)}</span>`;
    return `${words} · <span class="checkouts-relation">${moved}</span>${basis}`;
  }

  // The repository and work item branch entry that name one work item.
  function packageBranchOf(document, path) {
    for (const group of document.repositories) {
      const entry = (group.package_branches || []).find((candidate) =>
        candidate.packages.includes(path));
      if (entry !== undefined) return {group, entry};
    }
    return null;
  }

  // The legend of the baseline line, one entry per convention the strip uses.
  const BASELINE_LEGEND = [
    ["B", "the Baseline"],
    ["C", "the commit checked out in the target"],
    ["M", "the remote main head"],
    ["fork", "the dot on main's line where the checkout left main"],
    ["arm", "the checkout's own commits, counted, from the fork up to C"],
    ["main", "main's commits since the fork, counted along main's line to M"],
    ["ring", "the Baseline's place: around the fork when it is there, left of the fork when " +
      "older, right of it when newer and past M when beyond main; no ring is drawn when " +
      "it is off main's history or its place cannot be worked out"],
    ["?", "a count or place that cannot be read"],
    ["cached", "an underlined count or mark comes from main's cached copy"],
  ];

  // The baseline line of one work item as the card draws it, with its words;
  // nothing when the checkout cannot be placed.
  function panelBaselineLineHtml(item) {
    const model = baselineLineModel(item.baseline);
    if (model === null) return "";
    return `${baselineLineHtml(item.baseline)}` +
      `<span class="panel-baseline-words">${text(model.words.join(", "))}</span>`;
  }

  // The legend of the baseline line, one entry per convention the strip uses;
  // nothing when the checkout cannot be placed.
  function panelBaselineLegendHtml(item) {
    if (baselineLineModel(item.baseline) === null) return "";
    const legend = BASELINE_LEGEND.map(([name, meaning]) =>
      `<li><b>${text(name)}</b> ${text(meaning)}</li>`).join("");
    return `<ul class="panel-baseline-legend">${legend}</ul>`;
  }

  // The checkout facts of one work item, read from the served document as the
  // Repositories view reads them: the visible Code section and the rows folded
  // under All fields.  Both are empty while no document can be shown.
  function panelCodeHtml(entry) {
    const none = {section: "", folded: []};
    const document = servedCheckoutsDocument();
    if (document === null) return none;
    const item = document.packages.find((candidate) =>
      candidate.package_path === entry.package_path);
    if (item === undefined) return none;
    const rows = [];
    const folded = [];
    if (item.code_status !== null && item.code_status !== undefined) {
      rows.push(panelRowHtml(codeWords("text", "panelCodeStatus"),
        codeStatusPillHtml(item.code_status), "panel-code-status"));
    }
    const targetRow = panelRowHtml(codeWords("text", "panelTarget"), packageTargetWords(item.target),
      "panel-target");
    if (item.target.status === "clone" || item.target.status === "worktree") {
      folded.push(targetRow);
    } else {
      rows.push(targetRow);
    }
    rows.push(panelRowHtml(codeWords("column", "branch"),
      wordText("packageBranchStatus", item.branch.status, {name: item.branch.name}), "panel-branch"));
    const attention = document.attention.filter((candidate) =>
      candidate.packages.includes(entry.package_path));
    if (attention.length) {
      rows.push(panelRowHtml(codeWords("text", "panelAttention"),
        attention.map((candidate) =>
          `<span class="panel-attention" data-code="${text(candidate.code)}">${attentionWords(candidate)}</span>`)
          .join("<br>"), "panel-attention-row"));
    }
    const lineHtml = panelBaselineLineHtml(item);
    if (lineHtml !== "") {
      rows.push(panelRowHtml(codeWords("text", "panelBaselineLine"), lineHtml,
        "panel-baseline-line"));
    }
    const elsewhere = item.code_status === null || item.code_status === undefined
      ? [] : item.code_status.checked_out_elsewhere;
    if (elsewhere.length) {
      rows.push(panelRowHtml(codeWords("text", "panelElsewhere"),
        elsewhere.map((path) => text(checkoutName(path))).join(" · "), "panel-elsewhere"));
    }
    // The folded rows keep the order the disclosure shows them in.
    const served = packageBranchOf(document, entry.package_path);
    if (served !== null) {
      folded.push(panelRowHtml(codeWords("column", "remoteCopy"),
        remoteCopyWords(document, served.group, served.entry.remote), "panel-remote-copy"));
      folded.push(panelRowHtml(codeWords("column", "verdict"),
        verdictWords(document, served.group, served.entry), "panel-verdict"));
      folded.push(panelRowHtml(codeWords("column", "pullRequests"),
        pullRequestsWords(document, served.group, served.entry), "panel-pulls"));
    }
    folded.push(panelRowHtml(codeWords("text", "panelBaseline"),
      baselineWords(document, item), "panel-baseline"));
    const legendHtml = panelBaselineLegendHtml(item);
    if (legendHtml !== "") {
      folded.push(panelRowHtml(codeWords("text", "panelBaselineLegend"), legendHtml,
        "panel-baseline-legend-row"));
    }
    return {
      section: '<section class="panel-section panel-code">' +
        `<h3>${text(codeWords("text", "panelCodeHeading"))}</h3><dl>${rows.join("")}</dl></section>`,
      folded,
    };
  }

  function panelHtml(entry) {
    const rows = [];
    const targetFolder = differingTargetFolder(entry);
    if (targetFolder) rows.push(panelRowHtml("Target Folder", text(targetFolder), "panel-project"));
    if (entry.declared.status) rows.push(panelRowHtml("Status", text(entry.declared.status)));
    if (entry.relationship.program.title) {
      rows.push(panelRowHtml("Program", text(entry.relationship.program.title)));
    }
    const code = panelCodeHtml(entry);
    const all = entry.reported_fields.map((field) =>
      panelRowHtml(field.name, text(field.value), "panel-reported"));
    if (entry.package_id) {
      all.push(panelRowHtml(codeWords("text", "panelPackageId"),
        `<span class="panel-path">${text(entry.package_id)}</span>`));
    }
    all.push(...code.folded);
    // The open state is never written here: a toggle must not rewrite the panel.
    const disclosure = all.length
      ? '<details class="panel-all-fields"><summary>' +
        `${text(codeWords("text", "panelAllFields").replace("{count}", String(all.length)))}` +
        `</summary><dl>${all.join("")}</dl></details>` : "";
    return `<h2 id="work-item-panel-heading" class="panel-title" tabindex="-1">${text(titleOf(entry))}</h2>` +
      `<p class="panel-path-line">${text(entry.package_path)}</p>` +
      (rows.length ? `<dl class="panel-section panel-fields">${rows.join("")}</dl>` : "") +
      panelNeedsHtml(entry) +
      code.section + disclosure;
  }

  // The panel shows the selected card, or says how to fill it.  It is written
  // only when its markup changes.
  function renderWorkItemPanel() {
    const entry = selectedPath === null ? undefined : renderedEntries.get(selectedPath);
    const html = entry === undefined
      ? '<p id="work-item-panel-heading" class="panel-empty">Click a work item to show its details here.</p>'
      : panelHtml(entry);
    if (html === panelMarkup) return;
    const live = workItemPanelBody.querySelector("details.panel-all-fields");
    if (live !== null) allFieldsOpen = live.open;
    // Focus inside the panel survives its rewrite, whatever caused it: the
    // relationship link it was on (followed to its new path), else the new
    // All fields summary when that was focused, else the panel's heading.
    const active = document.activeElement;
    let focusLinkPath;
    let focusSummary = false;
    if (workItemPanelBody.contains(active)) {
      const link = active.closest("[data-select-path]");
      focusLinkPath = link ? followedPath(link.dataset.selectPath, renderedCatalog, displayed) : null;
      focusSummary = active.matches("details.panel-all-fields > summary");
    }
    panelMarkup = html;
    workItemPanelBody.innerHTML = html;
    const drawn = workItemPanelBody.querySelector("details.panel-all-fields");
    if (drawn !== null) drawn.open = allFieldsOpen;
    if (focusLinkPath === undefined) return;
    const link = focusLinkPath === null ? undefined
      : [...workItemPanelBody.querySelectorAll("[data-select-path]")].find((item) =>
        item.dataset.selectPath === focusLinkPath);
    const target = link ?? (focusSummary ? drawn?.querySelector("summary") : null)
      ?? workItemPanelBody.querySelector("#work-item-panel-heading");
    target?.focus({preventScroll: true});
  }

  // The panel belongs to the board: it is shown with it, and the board keeps
  // clear of the width the panel takes, open or collapsed.
  function workItemPanelOpen() {
    return narrowPanel.matches ? narrowPanelOpen : panelOpen;
  }

  function applyWorkItemPanel() {
    const shown = shownView === VIEW_BOARD;
    const open = workItemPanelOpen();
    workItemPanel.hidden = !shown;
    document.body.classList.toggle("panel-open", shown && open);
    document.body.classList.toggle("panel-collapsed", shown && !open);
    workItemPanelBody.hidden = !open;
    workItemPanelToggle.setAttribute("aria-expanded", String(open));
    workItemPanelToggle.textContent = open ? "Hide details" : "Details";
  }

  function readPanelPreference() {
    panelOpen = true;
    try {
      if (window.localStorage.getItem(PANEL_STORAGE_KEY) === "collapsed") panelOpen = false;
    } catch (_) {
      // An open panel is the fallback when browser storage is unavailable.
    }
  }

  function setPanelOpen(value) {
    if (narrowPanel.matches) {
      narrowPanelOpen = value;
    } else {
      panelOpen = value;
      try { window.localStorage.setItem(PANEL_STORAGE_KEY, value ? "open" : "collapsed"); } catch (_) { /* fallback is in-memory */ }
    }
    applyWorkItemPanel();
    // The board's width follows the panel, so its cards and connections move.
    drawRails();
  }

  function select(path) {
    setSelection(selectedPath === path ? null : path);
  }

  function digestOf(snapshot) {
    return snapshot && typeof snapshot.catalog_digest === "string" ? snapshot.catalog_digest : "";
  }

  function exactKeys(value, expected) {
    return value && typeof value === "object" && !Array.isArray(value) &&
      Object.keys(value).sort().join("\u0000") === expected.slice().sort().join("\u0000");
  }

  function protocol(condition) {
    if (!condition) throw new Error("producer_protocol_error");
  }

  // Python compares Unicode strings by scalar value; JavaScript relational
  // operators compare UTF-16 code units. Protocol order must use one scalar
  // comparator for every producer-canonical string sequence.
  function scalarCompare(first, second) {
    const left = [...first];
    const right = [...second];
    const length = Math.min(left.length, right.length);
    for (let index = 0; index < length; index += 1) {
      const leftCode = left[index].codePointAt(0);
      const rightCode = right[index].codePointAt(0);
      if (leftCode !== rightCode) return leftCode - rightCode;
    }
    return left.length - right.length;
  }

  function scalarDiagnosticCompare(first, second) {
    return scalarCompare(first.code, second.code) || scalarCompare(first.message, second.message);
  }

  function safeText(value, nullable = false) {
    return (nullable && value === null) ||
      (typeof value === "string" && value.length > 0 && value.length <= 1024 &&
        ![...value].some((character) => {
          const code = character.codePointAt(0);
          return code < 32 || code === 127 || (code >= 0xd800 && code <= 0xdfff);
        }));
  }

  function component(value) {
    return safeText(value) && value !== "." && value !== ".." &&
      !value.includes("/") && !value.includes("\\");
  }

  function declaredText(value) {
    return value === null || (typeof value === "string" &&
      (value === "" || safeText(value)));
  }

  function diagnostics(value) {
    protocol(Array.isArray(value));
    value.forEach((item) => {
      protocol(exactKeys(item, ["code", "message"]) && safeText(item.code) && safeText(item.message));
    });
    protocol(value.every((item, index) => index === 0 ||
      scalarDiagnosticCompare(item, value[index - 1]) >= 0));
  }

  function uuid(value, nullable = false) {
    protocol((nullable && value === null) ||
      (typeof value === "string" &&
        /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(value)));
  }

  function relationship(value) {
    protocol(exactKeys(value, ["prerequisites", "program"]));
    protocol(Array.isArray(value.prerequisites));
    value.prerequisites.forEach((edge) => {
      protocol(exactKeys(edge, ["reason", "target_package_id"]));
      uuid(edge.target_package_id, true);
      protocol(["resolved", "unresolved"].includes(edge.reason));
    });
    protocol(exactKeys(value.program, ["program_id", "resolution", "title"]));
    uuid(value.program.program_id, true);
    protocol(["not_declared", "resolved", "unknown"].includes(value.program.resolution));
    protocol(value.program.title === null || safeText(value.program.title));
  }

  function asciiString(value) {
    return JSON.stringify(value).replace(/[^\x00-\x7f]/g,
      (character) => `\\u${character.charCodeAt(0).toString(16).padStart(4, "0")}`);
  }

  function canonicalJson(value) {
    if (typeof value === "string") return asciiString(value);
    if (value === null || typeof value === "number" || typeof value === "boolean") {
      return JSON.stringify(value);
    }
    if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
    return `{${Object.keys(value).sort().map((key) => `${asciiString(key)}:${canonicalJson(value[key])}`).join(",")}}`;
  }

  async function authenticate(snapshot, digestKey, omitted) {
    const unsigned = {...snapshot};
    omitted.forEach((key) => delete unsigned[key]);
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(canonicalJson(unsigned)));
    const actual = [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
    protocol(actual === snapshot[digestKey]);
    return snapshot;
  }

  // The one relative-package-path rule both documents use: bounded text of the
  // same shape as the producer's normalized relative POSIX path.
  function relativePackagePath(path) {
    return safeText(path) &&
      !(path.startsWith("/") || path.includes("\\") ||
        path.split("/").some((part) => !part || part === "." || part === ".."));
  }

  function validateSnapshot(snapshot) {
    const top = ["catalog_digest", "configuration_revision", "discovery_diagnostics", "entries", "identity_coverage",
      "inventory", "program_coverage", "programs", "schema_version", "terminal_stages"];
    protocol(exactKeys(snapshot, top) && snapshot.schema_version === SCHEMA_VERSION &&
      /^[0-9a-f]{64}$/.test(snapshot.catalog_digest) && Array.isArray(snapshot.entries) &&
      Array.isArray(snapshot.programs));
    protocol(snapshot.configuration_revision === null || safeText(snapshot.configuration_revision));
    protocol(exactKeys(snapshot.inventory, ["projects", "stages"]) &&
      Array.isArray(snapshot.inventory.projects) && Array.isArray(snapshot.inventory.stages));
    const inventoryProjects = new Set();
    snapshot.inventory.projects.forEach((project) => {
      protocol(exactKeys(project, ["availability", "name"]) && component(project.name) &&
        ["complete", "incomplete"].includes(project.availability) &&
        !inventoryProjects.has(project.name));
      inventoryProjects.add(project.name);
    });
    protocol(snapshot.inventory.projects.every((project, index) => index === 0 ||
      scalarCompare(project.name, snapshot.inventory.projects[index - 1].name) > 0));
    const inventoryStages = new Set();
    snapshot.inventory.stages.forEach((stage) => {
      const key = `${stage.project}\u0000${stage.stage}`;
      protocol(exactKeys(stage, ["availability", "project", "stage"]) &&
        component(stage.project) && component(stage.stage) && inventoryProjects.has(stage.project) &&
        ["complete", "incomplete"].includes(stage.availability) && !inventoryStages.has(key));
      inventoryStages.add(key);
    });
    protocol(snapshot.inventory.stages.every((stage, index) => index === 0 ||
      scalarCompare(stage.project, snapshot.inventory.stages[index - 1].project) > 0 ||
      (stage.project === snapshot.inventory.stages[index - 1].project &&
        scalarCompare(stage.stage, snapshot.inventory.stages[index - 1].stage) > 0)));
    protocol(Array.isArray(snapshot.terminal_stages));
    // Terminal stages are the account's completion policy, carried for the
    // reversible "Hide terminal rows" grouping.
    snapshot.terminal_stages.forEach((stage) => protocol(component(stage)));
    protocol(snapshot.terminal_stages.every((stage, index) =>
      index === 0 || scalarCompare(stage, snapshot.terminal_stages[index - 1]) > 0));
    diagnostics(snapshot.discovery_diagnostics);
    [snapshot.identity_coverage, snapshot.program_coverage].forEach((coverage) => {
      protocol(exactKeys(coverage, ["diagnostics", "state"]) && ["complete", "incomplete"].includes(coverage.state));
      diagnostics(coverage.diagnostics);
    });
    snapshot.programs.forEach((program) => {
      protocol(exactKeys(program, ["member_package_ids", "program_id", "title"]));
      uuid(program.program_id);
      protocol(safeText(program.title));
      protocol(Array.isArray(program.member_package_ids));
      program.member_package_ids.forEach((member) => uuid(member));
    });
    const paths = [];
    snapshot.entries.forEach((entry) => {
      protocol(exactKeys(entry, ["declared", "reported_fields", "package_id", "package_path",
        "project", "relationship", "stage"]));
      uuid(entry.package_id, true);
      protocol(component(entry.project) && component(entry.stage) &&
        inventoryStages.has(`${entry.project}\u0000${entry.stage}`) &&
        relativePackagePath(entry.package_path) &&
        (entry.package_path === `${entry.project}/${entry.stage}` ||
          entry.package_path.startsWith(`${entry.project}/${entry.stage}/`)));
      protocol(exactKeys(entry.declared, DECLARED_FIELDS));
      Object.values(entry.declared).forEach((value) => protocol(declaredText(value)));
      protocol(Array.isArray(entry.reported_fields) && entry.reported_fields.length <= MAX_REPORTED_FIELDS);
      const reportedNames = new Set();
      entry.reported_fields.forEach((field, index) => {
        protocol(exactKeys(field, REPORTED_FIELD_KEYS) && safeText(field.name) && safeText(field.value));
        const folded = field.name.replace(/[A-Z]/g, (character) => character.toLowerCase());
        protocol(!reportedNames.has(folded) && (index === 0 ||
          scalarCompare(field.name, entry.reported_fields[index - 1].name) > 0));
        reportedNames.add(folded);
      });
      relationship(entry.relationship);

      paths.push(entry.package_path);
    });
    protocol(paths.every((path, index) => index === 0 ||
      scalarCompare(path, paths[index - 1]) >= 0) &&
      new Set(paths).size === paths.length);
    return authenticate(snapshot, "catalog_digest", ["catalog_digest"]);
  }

  function readViewPreference() {
    shownView = VIEW_BOARD;
    try {
      const value = window.localStorage.getItem(VIEW_STORAGE_KEY);
      if (value === VIEW_BOARD || value === VIEW_CHECKOUTS || value === VIEW_KEYS) {
        shownView = value;
      }
    } catch (_) {
      // Board is the safe fallback when browser storage is unavailable.
    }
  }

  function syncViewLabels() {
    viewBoardButton.textContent = "Board";
    viewBoardButton.setAttribute("aria-pressed", String(shownView === VIEW_BOARD));
    viewCheckoutsButton.setAttribute("aria-pressed", String(shownView === VIEW_CHECKOUTS));
    viewKeysButton.setAttribute("aria-pressed", String(shownView === VIEW_KEYS));
  }

  // Exactly one view is shown.  Switching keeps focus on the pressed switch
  // button.  Entering Deploy keys reads its file; the catalog and checkouts
  // reads keep their own schedule in every view.
  function applyView() {
    const checkoutsShown = shownView === VIEW_CHECKOUTS;
    const keysShown = shownView === VIEW_KEYS;
    board.hidden = checkoutsShown || keysShown;
    checkoutsView.hidden = !checkoutsShown;
    keyGraphView.hidden = !keysShown;
    compactControl.closest("label").hidden = checkoutsShown || keysShown;
    terminalControl.closest("label").hidden = checkoutsShown || keysShown;
    quietCheckoutsLabel.hidden = !checkoutsShown;
    // The search is hidden in Deploy keys and its query is never cleared.
    filter.hidden = keysShown;
    filterLabel.hidden = keysShown;
    filter.placeholder = checkoutsShown
      ? "Find a repository, checkout, branch, or work item…"
      : "Find a work item, project, or program…";
    syncViewLabels();
    applyWorkItemPanel();
    // Each view shows its own controls, so the toolbar can change height here;
    // the sticky heads below it follow at once rather than a frame later, when
    // a caller such as Show on board has already measured them.
    syncToolbarHeight();
    // The board and Repositories apply the shared query; switching views re-runs
    // it.  The other views also draw their latest outcomes, which their settles
    // skipped while they were hidden.
    if (checkoutsShown) {
      renderCheckouts();
    } else if (keysShown) {
      renderKeyGraph();
      requestKeyGraph();
    } else {
      applyFilter();
    }
  }

  function syncToolbarHeight() {
    document.documentElement.style.setProperty(
      "--toolbar-height", `${toolbar.getBoundingClientRect().height}px`);
  }

  function setShownView(value) {
    shownView = value;
    try { window.localStorage.setItem(VIEW_STORAGE_KEY, value); } catch (_) { /* fallback is in-memory */ }
    applyView();
  }

  function readQuietCheckoutsPreference() {
    hideQuietCheckouts = true;
    try {
      const value = window.localStorage.getItem(QUIET_CHECKOUTS_STORAGE_KEY);
      if (value === "true") hideQuietCheckouts = true;
      if (value === "false") hideQuietCheckouts = false;
    } catch (_) {
      // A checked box is the safe fallback when browser storage is unavailable.
    }
    quietCheckoutsControl.checked = hideQuietCheckouts;
  }

  function setQuietCheckoutsPreference(value) {
    hideQuietCheckouts = value;
    try { window.localStorage.setItem(QUIET_CHECKOUTS_STORAGE_KEY, String(value)); } catch (_) { /* fallback is in-memory */ }
    quietCheckoutsControl.checked = hideQuietCheckouts;
    // The preference changes which groups the view shows, so the view follows
    // it at once without waiting for the next tick.
    renderCheckouts();
  }

  function settingsErrorMessage(error) {
    return error instanceof Error && error.message ? error.message : "settings_unavailable";
  }

  function parseSettings(payload, allowOutcome = false) {
    protocol(payload && typeof payload === "object" && !Array.isArray(payload));
    const expected = allowOutcome
      ? ["completed", "order", "outcome", "revision"]
      : ["completed", "order", "revision"];
    protocol(exactKeys(payload, expected));
    protocol(Array.isArray(payload.order) && payload.order.every((stage) => component(stage)));
    protocol(new Set(payload.order).size === payload.order.length);
    protocol(Array.isArray(payload.completed) && payload.completed.every((stage) => component(stage)));
    protocol(new Set(payload.completed).size === payload.completed.length);
    protocol((allowOutcome && payload.revision === null) ||
      (typeof payload.revision === "string" && payload.revision.length > 0));
    if (allowOutcome) {
      protocol(["success", "conflict", "failure", "reload-needed"].includes(payload.outcome));
    }
    return payload;
  }

  function settingsStatus(message, isError = false) {
    stageOrderStatus.textContent = message;
    stageOrderStatus.classList.toggle("error", isError);
  }

  function loadSettings({refreshCatalog = false} = {}) {
    const serial = ++settingsRequestSerial;
    settingsBusy = true;
    settingsAvailable = false;
    settingsRevision = null;
    renderStageOrderEditor();
    fetch(SETTINGS_ROUTE, {cache: "no-store"})
      .then(async (response) => {
        let payload = null;
        try { payload = await response.json(); } catch (_) { /* handled below */ }
        if (response.status === 404) return null;
        if (!response.ok || !payload || payload.error) {
          throw new Error((payload && payload.error) || "settings_unavailable");
        }
        return parseSettings(payload);
      })
      .then((payload) => {
        if (serial !== settingsRequestSerial) return;
        if (!payload) {
          settingsAvailable = false;
          settingsReloadAvailable = false;
          settingsRevision = null;
          renderStageOrderEditor();
          return;
        }
        settingsAvailable = true;
        settingsReloadAvailable = false;
        savedStageOrder = [...payload.order];
        savedCompletedStages = [...payload.completed];
        settingsRevision = payload.revision;
        editorStageOrder = editorNames();
        editorCompletedStages = [...savedCompletedStages];
        settingsStatus("Current board settings loaded.");
        renderStageOrderEditor();
        if (displayed) renderBoard();
        if (refreshCatalog) request("manual");
      })
      .catch((error) => {
        if (serial !== settingsRequestSerial) return;
        settingsAvailable = false;
        settingsReloadAvailable = true;
        settingsRevision = null;
        settingsStatus(`Could not load board settings: ${settingsErrorMessage(error)}`, true);
        renderStageOrderEditor();
      }).finally(() => {
        if (serial !== settingsRequestSerial) return;
        settingsBusy = false;
        renderStageOrderEditor();
      });
  }

  // Sends one settings PUT and returns its parsed outcome, or throws the error
  // code. `parse(payload, true)` is the caller's exact-key parser; `inspect`
  // sees the status and body before the outcome is classified.
  async function putSettings(route, body, parse, inspect = null) {
    const response = await fetch(route, {
      method: "PUT",
      cache: "no-store",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body),
    });
    let payload = null;
    try { payload = await response.json(); } catch (_) { /* handled below */ }
    if (inspect) inspect(response.status, payload);
    if (!payload || payload.error) {
      throw new Error((payload && payload.error) || "settings_unavailable");
    }
    const outcome = parse(payload, true);
    if (!response.ok && !["conflict", "failure", "reload-needed"].includes(outcome.outcome)) {
      throw new Error("settings_unavailable");
    }
    return outcome;
  }

  function saveStageOrder(order, completed) {
    if (!settingsAvailable || !settingsRevision || settingsBusy) return;
    settingsBusy = true;
    settingsStatus("Saving board settings…");
    renderStageOrderEditor();
    const sentRevision = settingsRevision;
    putSettings(SETTINGS_ROUTE, {revision: sentRevision, order, completed}, parseSettings)
    .then((payload) => {
      if (payload.outcome !== "success") {
        const message = payload.outcome === "conflict" || payload.outcome === "reload-needed"
          ? `Save not applied: ${payload.outcome}. Reload board settings to replace this unsaved draft and try again.`
          : "Save failed: the board settings were not persisted.";
        if (payload.outcome === "conflict" || payload.outcome === "reload-needed") {
          settingsAvailable = false;
          settingsReloadAvailable = true;
          settingsRevision = null;
        }
        settingsStatus(message, true);
        return;
      }
      advanceEditorRevisions(sentRevision, payload.revision);
      savedStageOrder = [...payload.order];
      savedCompletedStages = [...payload.completed];
      settingsRevision = payload.revision;
      editorStageOrder = editorNames();
      editorCompletedStages = [...savedCompletedStages];
      settingsStatus("Board settings saved.");
      renderStageOrderEditor();
      request("settings", payload.revision);
      // The board settings are new, so the cards' code status follows the read
      // this save requests, not the next tick's.
      requestCheckouts();
    }).catch((error) => {
      settingsStatus(`Save failed: ${settingsErrorMessage(error)}`, true);
      renderStageOrderEditor();
    }).finally(() => {
      settingsBusy = false;
      renderStageOrderEditor();
    });
  }

  function foldersEditorStatus(message, isError = false) {
    foldersStatus.textContent = message;
    foldersStatus.classList.toggle("error", isError);
  }

  function foldersShown() {
    return foldersDraft === null ? foldersSaved : foldersDraft;
  }

  // The unconfigured parents the shown ready document offers.
  function foldersSuggestionList() {
    if (checkoutsOutcome.state !== "ready") return [];
    return checkoutsOutcome.envelope.checkouts.folder_suggestions;
  }

  function foldersDirty() {
    return foldersDraft !== null;
  }

  // With no revision and a reload offered (a refused save, a changed-elsewhere
  // flag or a failed load) a draft could never be saved, so the editing
  // controls refuse input until the reader reloads or cancels.
  function foldersAwaitsReload() {
    return foldersRevision === null && foldersReloadAvailable;
  }

  // A save or a load in flight, or a reload the reader must take, holds every
  // editing control.
  function foldersHeld() {
    return foldersBusy || foldersLoadSerial === foldersRequestSerial || foldersAwaitsReload();
  }

  // A draft that equals the saved state is no draft.
  function setFoldersDraft(draft) {
    const same = draft.github_lookup === foldersSaved.github_lookup &&
      JSON.stringify(draft.folders) === JSON.stringify(foldersSaved.folders);
    foldersDraft = same ? null : draft;
  }

  function editedFolders() {
    const shown = foldersShown();
    return {folders: [...shown.folders], github_lookup: shown.github_lookup};
  }

  function renderFoldersEditor() {
    const controls = () => [...foldersEditor.querySelectorAll("input, button")];
    const focused = document.activeElement;
    const prior = controls();
    const priorIndex = prior.indexOf(focused);
    const keyOf = (control) => control.dataset.folder !== undefined
      ? [control.dataset.role, control.dataset.folder] : [control.id];
    const priorKey = priorIndex >= 0 ? keyOf(focused) : null;
    const roleList = (list, role) => list.filter((control) => control.dataset.role === role);
    const priorRoleIndex = priorKey && priorKey.length === 2
      ? roleList(prior, priorKey[0]).indexOf(focused) : -1;
    const shown = foldersShown();
    const present = new Set(shown.folders);
    foldersList.replaceChildren(...shown.folders.map((path, index) => {
      const item = document.createElement("li");
      item.className = "checkout-folders-item";
      const name = document.createElement("span");
      name.className = "checkout-folders-path";
      name.textContent = path;
      // Marks belong to the draft that was refused, never to the saved list.
      if (foldersDraft !== null && foldersProblems.has(index)) {
        const problem = document.createElement("span");
        problem.className = "checkout-folders-problem";
        problem.id = `checkout-folders-problem-${index}`;
        problem.textContent = codeWords("folderReason", foldersProblems.get(index));
        name.setAttribute("aria-invalid", "true");
        name.setAttribute("aria-describedby", problem.id);
        item.append(name, problem);
      } else {
        item.append(name);
      }
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "checkout-folders-remove";
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", `Remove checkout folder ${path}`);
      remove.dataset.role = "remove";
      remove.dataset.folder = path;
      item.append(remove);
      return item;
    }));
    const offered = foldersSuggestionList().filter((entry) => !present.has(entry.path));
    foldersSuggestions.replaceChildren(...offered.map((entry) => {
      const item = document.createElement("li");
      const add = document.createElement("button");
      add.type = "button";
      add.className = "checkout-folders-suggestion";
      add.textContent = `Add ${entry.path} (${plural(entry.package_count, "work item")})`;
      add.dataset.role = "suggest";
      add.dataset.folder = entry.path;
      item.append(add);
      return item;
    }));
    foldersSuggestions.hidden = offered.length === 0;
    foldersSuggestionKey = checkoutsOutcome.state === "ready"
      ? JSON.stringify(foldersSuggestionList()) : null;
    foldersLookup.checked = shown.github_lookup;
    foldersSave.disabled = !foldersDirty() || foldersRevision === null;
    foldersCancel.disabled = !foldersDirty();
    foldersReload.hidden = !foldersReloadAvailable;
    // A request in flight dims every control without removing it from the tab
    // order, so focus stays where the reader put it.
    controls().forEach((control) => {
      // Cancel and Reload are the way out of a reload hold, so it leaves them operable.
      const exit = control === foldersCancel || control === foldersReload;
      const held = foldersHeld() && !(exit && !foldersBusy &&
        foldersLoadSerial !== foldersRequestSerial);
      if (held && !control.disabled) control.setAttribute("aria-disabled", "true");
      else control.removeAttribute("aria-disabled");
    });
    if (!priorKey) return;
    // Focus goes back to the same control; a removed folder or a taken
    // suggestion hands it to the next of its kind, else the previous, else the
    // path input; any other control that stopped being operable hands it to the
    // next operable control, else the previous, else the panel's summary.
    const current = controls();
    const operable = (control) => control?.isConnected && !control.disabled &&
      !control.closest("[hidden]");
    const same = current.find((control) =>
      JSON.stringify(keyOf(control)) === JSON.stringify(priorKey) && operable(control));
    let successor = same;
    if (!successor && priorRoleIndex >= 0) {
      const peers = roleList(current, priorKey[0]).filter(operable);
      successor = peers[priorRoleIndex] || peers[priorRoleIndex - 1] || foldersPath;
    }
    successor = successor || current.slice(priorIndex + 1).find(operable) ||
      current.slice(0, priorIndex).reverse().find(operable) ||
      stageOrderHeading;
    successor.focus();
  }

  function foldersEdited(draft) {
    // The marks name submitted positions, which an edit moves.
    foldersProblems = new Map();
    setFoldersDraft(draft);
    foldersEditorStatus(codeWords("text", foldersDirty() ? "foldersDraftChanged" : "foldersDraftMatches"));
    renderFoldersEditor();
  }

  // The only client checks are an empty entry and an exact repeat; the
  // server's rule is the authority on everything else.
  function addFolder(path) {
    if (foldersHeld()) return false;
    const draft = editedFolders();
    if (path === "" || draft.folders.includes(path)) return false;
    draft.folders.push(path);
    foldersEdited(draft);
    return true;
  }

  // A read carries `{folders, github_lookup, revision}` with a non-empty
  // revision.  A save answer adds the outcome, and only an answer with an
  // outcome may carry a null revision: `reload-needed` is the null state.
  function parseFolderSettings(payload, allowOutcome = false) {
    protocol(exactKeys(payload, allowOutcome
      ? ["folders", "github_lookup", "outcome", "revision"]
      : ["folders", "github_lookup", "revision"]));
    protocol(Array.isArray(payload.folders) &&
      payload.folders.every((path) => typeof path === "string"));
    protocol(typeof payload.github_lookup === "boolean");
    protocol((allowOutcome && payload.revision === null) ||
      (typeof payload.revision === "string" && payload.revision.length > 0));
    if (allowOutcome) {
      protocol(["success", "conflict", "failure", "reload-needed"].includes(payload.outcome));
    }
    return payload;
  }

  // The 400 answer that names each refused folder by its submitted index.
  function refusedFolders(status, payload) {
    if (status !== 400 || !payload || payload.error !== "invalid_checkout_folders") return;
    protocol(exactKeys(payload, ["error", "problems"]) && Array.isArray(payload.problems) &&
      payload.problems.every((problem) => exactKeys(problem, ["index", "reason"]) &&
        Number.isInteger(problem.index) && problem.index >= 0 &&
        typeof problem.reason === "string"));
    const error = new Error("invalid_checkout_folders");
    error.problems = payload.problems;
    throw error;
  }

  function saveFolders() {
    if (foldersBusy || !foldersDirty() || foldersRevision === null) return;
    const body = {
      revision: foldersRevision,
      folders: [...foldersDraft.folders],
      github_lookup: foldersDraft.github_lookup,
    };
    foldersBusy = true;
    foldersEditorStatus(codeWords("text", "foldersSaving"));
    renderFoldersEditor();
    putSettings(CHECKOUT_SETTINGS_ROUTE, body, parseFolderSettings, refusedFolders)
      .then((answer) => {
        if (answer.outcome === "success") {
          advanceEditorRevisions(body.revision, answer.revision);
          foldersRequestSerial += 1;
          foldersSaved = {folders: [...answer.folders], github_lookup: answer.github_lookup};
          foldersRevision = answer.revision;
          foldersDraft = null;
          foldersProblems = new Map();
          foldersReloadAvailable = false;
          const saved = codeWords("text", "foldersSaved");
          foldersEditorStatus(answer.github_lookup === body.github_lookup ? saved
            : `${saved} ${codeWords("text", "foldersLookupOff")}`);
          // The view follows the save now, not at the next tick: a fresh catalog
          // installs the new revision, and the one checkouts read (skipped when
          // one is in flight) shows the new folders.
          request("manual");
          requestCheckouts();
        } else if (answer.outcome === "failure") {
          foldersEditorStatus(codeWords("text", "foldersFailure"), true);
        } else {
          // Neither answer is the record's state to adopt; the draft stays and
          // a reload replaces it with what is served.
          foldersRevision = null;
          foldersReloadAvailable = true;
          foldersEditorStatus(codeWords("text",
            answer.outcome === "conflict" ? "foldersConflict" : "foldersReloadNeeded"), true);
        }
      })
      .catch((error) => {
        if (error.problems) {
          foldersProblems = new Map(error.problems.map((problem) => [problem.index, problem.reason]));
          foldersEditorStatus(codeWords("text", "foldersInvalid"), true);
          return;
        }
        foldersEditorStatus(fillWords(codeWords("text", "foldersSaveError"),
          {code: settingsErrorMessage(error)}, (value) => value), true);
      })
      .finally(() => {
        foldersBusy = false;
        renderFoldersEditor();
      });
  }

  // Each open with no draft asks for the saved folders; an answer that arrives
  // after a later open's request is discarded.
  function loadFolders() {
    const serial = ++foldersRequestSerial;
    foldersLoadSerial = serial;
    foldersReloadAvailable = false;
    foldersEditorStatus(codeWords("text", "foldersLoading"));
    renderFoldersEditor();
    fetch(CHECKOUT_SETTINGS_ROUTE, {cache: "no-store"})
      .then(async (response) => {
        let payload = null;
        try { payload = await response.json(); } catch (_) { /* handled below */ }
        if (!response.ok || !payload || payload.error) {
          throw new Error((payload && payload.error) || "settings_unavailable");
        }
        return parseFolderSettings(payload);
      })
      .then((payload) => {
        if (serial !== foldersRequestSerial) return;
        foldersLoadSerial = null;
        foldersSaved = {folders: [...payload.folders], github_lookup: payload.github_lookup};
        foldersRevision = payload.revision;
        foldersProblems = new Map();
        foldersReloadAvailable = false;
        foldersEditorStatus(codeWords("text", "foldersLoaded"));
        renderFoldersEditor();
      })
      .catch((error) => {
        if (serial !== foldersRequestSerial) return;
        foldersLoadSerial = null;
        foldersReloadAvailable = true;
        foldersEditorStatus(fillWords(
          codeWords("text", "foldersLoadFailed"),
          {code: settingsErrorMessage(error)}, (value) => value,
        ), true);
        renderFoldersEditor();
      });
  }

  // The editor is shown for every outcome except one that offers no checkout
  // state at all.  The attribute is written only when it changes, so a tick that
  // settles the same outcome leaves the editor alone.
  function syncFoldersEditor() {
    const available = checkoutsOutcome.state !== "not_offered";
    if (foldersEditor.hidden === available) foldersEditor.hidden = !available;
    const key = checkoutsOutcome.state === "ready"
      ? JSON.stringify(foldersSuggestionList()) : null;
    if (available && key !== foldersSuggestionKey) renderFoldersEditor();
  }

  // Both editors read and write the record's one revision, and each save leaves
  // the other editor's fields unchanged, so a successful save moves every
  // editor still on the revision it sent.  A conflict or failure calls nothing.
  function advanceEditorRevisions(sentRevision, nextRevision) {
    if (settingsRevision === sentRevision) settingsRevision = nextRevision;
    if (foldersRevision === sentRevision) foldersRevision = nextRevision;
  }

  // An installed catalog whose revision differs from an editor's: with no draft
  // the editor reloads quietly, with a draft it keeps the draft and says so.
  function reconcileEditorRevisions(snapshot, retainStageDraft) {
    const revision = snapshot.configuration_revision;
    if (revision === null) return;
    if (foldersRevision !== null && !foldersBusy && revision !== foldersRevision) {
      if (foldersDirty()) {
        foldersRevision = null;
        foldersReloadAvailable = true;
        foldersEditorStatus(codeWords("text", "foldersChangedElsewhere"), true);
        renderFoldersEditor();
      } else {
        loadFolders();
      }
    }
    if (settingsRevision === null || settingsBusy || revision === settingsRevision) return;
    if (!retainStageDraft) {
      loadSettings();
      return;
    }
    settingsAvailable = false;
    settingsReloadAvailable = true;
    settingsRevision = null;
    settingsStatus("Board settings changed elsewhere. Reload board settings to replace this unsaved draft.", true);
    renderStageOrderEditor();
  }

  function apply(snapshot, markChanges = false) {
    if (markChanges && displayed) {
      const keys = changeMarksBetween(displayed, snapshot);
      if (keys.length) {
        keys.forEach((key) => changeMarks.add(key));
        if (readerIsPresent()) startChangeMarkTimer();
        else stopChangeMarkTimer();
      }
    }
    const priorEditor = editorStageOrder.length ? [...editorStageOrder] : [];
    const retainDraft = priorEditor.length > 0 && hasUnsavedStageOrder();
    displayed = snapshot;
    refreshFailure = null;
    document.querySelector("#refresh-status").textContent = "";
    editorStageOrder = [...new Set([
      ...(retainDraft ? priorEditor : editorNames(snapshot)),
      ...inventoryStageNames(snapshot),
    ])];
    if (!retainDraft) editorCompletedStages = [...savedCompletedStages];
    if (selectedPath) selectedPath = followedPath(selectedPath, renderedCatalog, snapshot);
    renderBoard();
    // The status line names how the scan and the board's settings differ, so a
    // newly applied catalog re-renders it.
    renderCheckoutsStatusLine();
    renderStageOrderEditor();
    if (!workspace || workspace.revision !== snapshot.configuration_revision) loadWorkspace();
    // Settings saved from another page change the catalog revision; an unsaved
    // draft is kept and must be replaced explicitly rather than discarded.
    reconcileEditorRevisions(snapshot, retainDraft);
  }

  function loadWorkspace() {
    const serial = ++workspaceRequest;
    workspace = null;
    fetch(WORKSPACE_ROUTE, {cache: "no-store"})
      .then((response) => response.ok ? response.json() : null)
      .then((value) => {
        if (serial !== workspaceRequest || !value ||
          !exactKeys(value, ["root", "revision"]) ||
          typeof value.root !== "string" || !value.root ||
          typeof value.revision !== "string" || !value.revision) return;
        workspace = value;
      }).catch(() => { /* Copy feedback is shown when requested. */ });
  }

  function fullDirectoryPath(root, relative) {
    const windows = /^[A-Za-z]:[\\/]/.test(root) || root.startsWith("\\\\");
    const separator = windows ? "\\" : "/";
    return root + (root.endsWith("/") || root.endsWith("\\") ? "" : separator) +
      (windows ? relative.replaceAll("/", "\\") : relative);
  }

  function showCopyStatus(message, anchor, isError = false) {
    if (copyStatusTimer !== null) window.clearTimeout(copyStatusTimer);
    copyStatus.textContent = message;
    copyStatus.classList.toggle("error", isError);
    copyStatus.classList.add("visible");
    const bubble = copyStatus.getBoundingClientRect();
    const margin = 8;
    const gap = 10;
    const right = anchor.right + gap;
    const left = anchor.left - bubble.width - gap;
    const x = right + bubble.width <= window.innerWidth - margin ? right
      : left >= margin ? left
        : Math.max(margin, Math.min(anchor.left, window.innerWidth - bubble.width - margin));
    const y = Math.max(margin, Math.min(anchor.top + margin,
      window.innerHeight - bubble.height - margin));
    copyStatus.style.left = `${x}px`;
    copyStatus.style.top = `${y}px`;
    copyStatusTimer = window.setTimeout(() => {
      copyStatus.classList.remove("visible");
      copyStatusTimer = null;
    }, isError ? 4000 : 2000);
  }

  function readCompactPreference() {
    compactView = true;
    try {
      const value = window.localStorage.getItem(COMPACT_STORAGE_KEY);
      if (value === "true") compactView = true;
      if (value === "false") compactView = false;
    } catch (_) {
      // A checked checkbox is the safe fallback when browser storage is unavailable.
    }
    compactControl.checked = compactView;
  }

  function setCompactPreference(value) {
    compactView = value;
    try { window.localStorage.setItem(COMPACT_STORAGE_KEY, String(value)); } catch (_) { /* fallback is in-memory */ }
    compactControl.checked = compactView;
    if (displayed) {
      renderBoard();
    }
  }

  // Terminal-row preference: same contract as the compact preference.  It is
  // stored per browser, never sent to the server, and defaults to checked so
  // finished rows start hidden.  Storage failures fall back to the in-memory
  // value for this page and back to checked on a fresh page.
  function readTerminalPreference() {
    hideTerminalRows = true;
    try {
      const value = window.localStorage.getItem(TERMINAL_STORAGE_KEY);
      if (value === "true") hideTerminalRows = true;
      if (value === "false") hideTerminalRows = false;
    } catch (_) {
      // A checked checkbox is the safe fallback when browser storage is unavailable.
    }
    terminalControl.checked = hideTerminalRows;
  }

  function setTerminalPreference(value) {
    hideTerminalRows = value;
    try { window.localStorage.setItem(TERMINAL_STORAGE_KEY, String(value)); } catch (_) { /* fallback is in-memory */ }
    terminalControl.checked = hideTerminalRows;
    if (displayed) {
      renderBoard();
    }
  }

  function readDeselectPreference() {
    deselectOnEmptyClick = false;
    try {
      deselectOnEmptyClick = window.localStorage.getItem(DESELECT_STORAGE_KEY) === "true";
    } catch (_) { /* unchecked is the fallback when storage is unavailable */ }
    deselectControl.checked = deselectOnEmptyClick;
  }

  function setDeselectPreference(value) {
    deselectOnEmptyClick = value;
    try { window.localStorage.setItem(DESELECT_STORAGE_KEY, String(value)); } catch (_) { /* fallback is in-memory */ }
  }

  // Only the surface's own prefix is accepted, so one provider's failure can
  // never be displayed as the other's.
  function safeCategory(error, prefix, fallback) {
    const code = error && typeof error.message === "string" ? error.message : "";
    return SAFE_CATEGORIES.includes(code) && code.startsWith(prefix) ? code : fallback;
  }

  // A UTC timestamp in the one shape the collector and the runtime write.
  function utcTimestamp(value) {
    if (typeof value !== "string" ||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(value)) return false;
    const parsed = new Date(value);
    return !Number.isNaN(parsed.getTime()) && parsed.toISOString() === `${value.slice(0, 19)}.000Z`;
  }

  // The schedule the status line reads: the check state, its interval, when the
  // next check is due, and the last run's times, outcome and repositories.
  function validateRemoteChecks(value) {
    protocol(exactKeys(value, ["state", "interval_seconds", "next_due_at", "last"]));
    protocol(["idle", "running"].includes(value.state));
    protocol(typeof value.interval_seconds === "number" &&
      Number.isFinite(value.interval_seconds) && value.interval_seconds > 0);
    protocol(value.next_due_at === null || utcTimestamp(value.next_due_at));
    protocol(value.last === null || exactKeys(value.last,
      ["started_at", "finished_at", "outcome", "repositories"]));
    if (value.last !== null) {
      protocol(utcTimestamp(value.last.started_at) && utcTimestamp(value.last.finished_at));
      protocol(value.last.outcome === "completed" ||
        (typeof value.last.outcome === "string" &&
          value.last.outcome.startsWith("checkouts_") &&
          SAFE_CATEGORIES.includes(value.last.outcome)));
      protocol(Array.isArray(value.last.repositories));
    }
  }

  // The view reads the envelope shape, the document's identity, the package
  // paths, Code Status text and merge fact, and the remote-check schedule;
  // every other subtree stays the server's, which parsed the whole document
  // before serving it.
  async function validateCheckouts(payload) {
    protocol(exactKeys(payload, ["checkouts", "remote_checks"]));
    validateRemoteChecks(payload.remote_checks);
    const document = payload.checkouts;
    protocol(exactKeys(document, CHECKOUTS_KEYS) &&
      document.schema_version === CHECKOUTS_SCHEMA_VERSION &&
      /^[0-9a-f]{64}$/.test(document.checkouts_digest));
    protocol(document.configuration_revision === null ||
      (typeof document.configuration_revision === "string" &&
        /^[0-9a-f]{64}$/.test(document.configuration_revision)));
    protocol(Array.isArray(document.packages));
    const paths = new Set();
    document.packages.forEach((item) => {
      protocol(exactKeys(item, CHECKOUTS_PACKAGE_KEYS) &&
        relativePackagePath(item.package_path) && !paths.has(item.package_path));
      paths.add(item.package_path);
      const status = item.code_status;
      protocol(status === null ||
        (exactKeys(status, CHECKOUTS_CODE_STATUS_KEYS) && safeText(status.text)));
      protocol(PREREQUISITE_MAIN_FACTS.includes(item.merged_on_main));
    });
    await authenticate(document, "checkouts_digest", CHECKOUTS_DIGEST_OMITTED);
    return payload;
  }

  // The document's own settings record, so the status line can name the lookup
  // state without re-deriving the collector's decisions.
  function lookupReasonWords(reason) {
    return codeWords("lookupReason", reason);
  }

  function utcDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function pad(value) {
    return String(value).padStart(2, "0");
  }

  function localDateKey(date) {
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  }

  function clockText(date, seconds) {
    return `${pad(date.getHours())}:${pad(date.getMinutes())}` +
      (seconds ? `:${pad(date.getSeconds())}` : "");
  }

  // A local time in a time element; the date is named when the value falls on
  // another local day than the observation it belongs to.
  function localTimeHtml(value, referenceValue, seconds = true) {
    const date = utcDate(value);
    if (date === null) return text(String(value));
    const reference = utcDate(referenceValue);
    const day = reference === null ? "" :
      localDateKey(date) === localDateKey(reference) ? "" : `${localDateKey(date)} `;
    return `<time datetime="${text(String(value))}">${text(day + clockText(date, seconds))}</time>`;
  }

  // The pull-request lookup state of the document: the settings record, then
  // the most serious state any repository reached.
  function lookupWords(document) {
    if (document.github_lookup === "off") return codeWords("text", "lookupOff");
    const lookups = document.repositories
      .map((repository) => repository.pr_lookup)
      .filter((lookup) => lookup !== null && lookup !== undefined);
    const unavailable = lookups.find((lookup) => lookup.status === "unavailable");
    if (unavailable) {
      return wordText("text", "lookupUnavailable", {
        reason: lookupReasonWords(unavailable.reason),
      });
    }
    const recorded = lookups
      .filter((lookup) => lookup.status === "recorded")
      .sort((first, second) => String(second.checked_at).localeCompare(String(first.checked_at)))[0];
    if (recorded) {
      return wordHtml("text", "lookupRecorded", {
        time: localTimeHtml(recorded.checked_at, document.observed_at, false),
      });
    }
    if (lookups.some((lookup) => lookup.status === "live")) return codeWords("text", "lookupLive");
    const off = lookups.find((lookup) => lookup.reason && lookup.reason !== "setting_off");
    if (off) {
      return wordText("text", "lookupUnavailable", {reason: lookupReasonWords(off.reason)});
    }
    return codeWords("text", "lookupOff");
  }

  function nextCheckWords(envelope) {
    const next = envelope.remote_checks.next_due_at;
    return next === null
      ? codeWords("text", "nextCheckAtRefresh")
      : wordHtml("text", "nextCheckAbout", {
        time: localTimeHtml(next, envelope.checkouts.observed_at),
      });
  }

  function remoteCheckWords(envelope) {
    if (envelope.remote_checks.state === "running") {
      return codeWords("text", "checkingRemotes");
    }
    const last = envelope.remote_checks.last;
    if (last === null) return codeWords("text", "remotesNotChecked");
    const when = localTimeHtml(last.finished_at, envelope.checkouts.observed_at);
    return last.outcome === "completed"
      ? wordHtml("text", "remotesChecked", {time: when})
      : wordHtml("text", "remoteCheckFailedAt", {
        outcome: text(last.outcome), time: when,
      });
  }

  // The scan is its own dated answer, so a document collected under other
  // settings than the board shown says so once instead of hiding a value.
  function settingsSentence(document) {
    const catalogRevision = displayed === null ? null : displayed.configuration_revision;
    return catalogRevision === document.configuration_revision
      ? "" : codeWords("text", "settingsDiffer");
  }

  function renderCheckoutsStatusLine() {
    const envelope = checkoutsOutcome.state === "ready" ? checkoutsOutcome.envelope : null;
    if (envelope === null) {
      checkoutsStatusLine.innerHTML = "";
      return;
    }
    const observed = envelope.checkouts.observed_at;
    checkoutsStatusLine.innerHTML = [
      wordHtml("text", "localState", {time: localTimeHtml(observed, observed)}),
      remoteCheckWords(envelope),
      nextCheckWords(envelope),
      lookupWords(envelope.checkouts),
      settingsSentence(envelope.checkouts),
    ].filter(Boolean).join(" · ");
  }

  // One panel per unavailable state, before the groups.  A ready document
  // shows no panel, and its own setup problems belong to the setup panel.
  function checkoutsPanelHtml() {
    if (checkoutsOutcome.state === "not_offered") {
      return `<section class="checkouts-panel" data-key="${text(keyOf("panel"))}"><p>` +
        `${text(codeWords("text", "notOffered"))}</p></section>`;
    }
    if (checkoutsOutcome.state === "failed") {
      const category = checkoutsOutcome.failure;
      // What the next successful collection does for this category, when the
      // words know it.
      const clearing = (WORDS.clearing || {})[category] ||
        codeWords("text", "clearsDefault");
      return `<section class="checkouts-panel" data-key="${text(keyOf("panel"))}"><p>` +
        `${wordText("text", "unavailable", {category})} ${text(clearing)}` +
        "</p></section>";
    }
    return "";
  }

  // ---------------------------------------------------------------------
  // The ready view: the setup panel, the repository lines, the quiet line and their tables
  // ---------------------------------------------------------------------

  const CHECK_FAILURE_REASONS = [
    "unreachable", "not_found", "authentication_failed", "timed_out", "failed",
  ];
  const CHANGE_KINDS = ["staged", "unstaged", "untracked", "conflicted"];
  const CLONE_COLUMNS = [
    "checkout", "head", "default", "tree", "branches",
  ];
  const PACKAGE_COLUMNS = ["branch", "remoteCopy", "verdict", "pullRequests", "workItems"];

  function checkFailed(reason) {
    return CHECK_FAILURE_REASONS.includes(reason);
  }

  // A block's identity across refreshes: one JSON array of the served values
  // that name it.  A control inside a block carries the block's key and its own
  // control name, so focus is restored to the same control of the same block.
  function keyOf(...parts) {
    return JSON.stringify(parts);
  }

  function blockAttrs(key) {
    return `data-key="${text(key)}" data-block`;
  }

  function controlAttrs(key, control) {
    return `data-key="${text(key)}" data-control="${text(control)}"`;
  }

  // The column name each cell carries for the stacked layout; the table's own
  // column header names it at wider widths, where the label is not shown.
  function cellLabelHtml(key, values = {}) {
    return `<span class="cell-label">${wordText("column", key, values)}</span>`;
  }

  // Every table keeps its table semantics under explicit roles: the stacked
  // layout changes how cells are displayed, and a browser drops the implicit
  // roles of a table whose display changes.
  function tableHtml(cls, caption, columns, rows, values = {}) {
    const head = columns.map((key) =>
      `<th scope="col" role="columnheader">${wordText("column", key, values)}</th>`).join("");
    return `<table class="${cls}" role="table">` +
      (caption === "" ? "" : `<caption>${caption}</caption>`) +
      `<thead role="rowgroup"><tr role="row">${head}</tr></thead>` +
      `<tbody role="rowgroup">${rows}</tbody></table>`;
  }

  function dashHtml() {
    return '<span class="checkouts-empty">—</span>';
  }

  function checkoutName(path) {
    const parts = String(path).split(/[\\/]/);
    const last = parts[parts.length - 1];
    return last === "" ? String(path) : last;
  }

  // The count and its noun in the plural: "es" after a sibilant, "ies" after a
  // consonant and "y", else "s".  Every noun the view counts goes through here,
  // so "stash" reads "2 stashes" and "branch" "2 branches".
  function plural(count, noun) {
    if (count === 1) return `1 ${noun}`;
    if (/[^aeiou]y$/.test(noun)) return `${count} ${noun.slice(0, -1)}ies`;
    if (/(s|x|z|ch|sh)$/.test(noun)) return `${count} ${noun}es`;
    return `${count} ${noun}s`;
  }

  // A whole unit rounded down against the document's own observation instant,
  // so two collections of one state show the same age.
  function ageWords(value, observedAt) {
    const moment = utcDate(value);
    const observed = utcDate(observedAt);
    if (moment === null || observed === null) return "";
    const minutes = Math.floor(Math.max(0, observed.getTime() - moment.getTime()) / 60000);
    if (minutes < 1) return "<1 min";
    if (minutes < 60) return `${minutes} min`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return `${hours} h`;
    return `${Math.floor(hours / 24)} d`;
  }

  // The comparison a clone's default branch carries: the live or recorded
  // answer, else the cached one.
  function defaultDistance(clone) {
    const local = clone.local_default;
    if (local === null || local === undefined) return null;
    return local.vs_remote || local.vs_cached || null;
  }

  function defaultBranchName(clone) {
    if (clone.verdict_base !== null && clone.verdict_base !== undefined) {
      return clone.verdict_base.name;
    }
    if (clone.local_default !== null && clone.local_default !== undefined) {
      return clone.local_default.name;
    }
    return null;
  }

  function comparisonWords(comparison) {
    if (comparison === null || comparison === undefined) {
      return codeWords("comparisonRelation", "unknown");
    }
    return wordText("comparisonRelation", comparison.relation, {
      a: comparison.ahead === null ? "" : comparison.ahead,
      b: comparison.behind === null ? "" : comparison.behind,
    });
  }

  // A recorded value is dated by the answer it was recorded from; pull-request
  // values are dated by the lookup, remote values by the remote check.
  function basisWords(document, basis, checkedAt) {
    if (basis !== "recorded") return text(codeWords("comparisonBasis", basis));
    if (checkedAt === null || checkedAt === undefined || checkedAt === "") {
      return text(codeWords("comparisonBasis", "recorded"));
    }
    return wordHtml("comparisonBasis", "recorded", {
      time: localTimeHtml(checkedAt, document.observed_at, false),
    });
  }

  function remoteName(group) {
    return group.remote === null ? codeWords("text", "noOriginRemote") : group.remote.display;
  }

  function checkWords(document, group) {
    const check = group.remote === null ? null : group.remote.check;
    if (check === null || check === undefined) return "";
    if (check.status === "recorded") {
      const words = wordHtml("checkStatus", "recorded", {
        time: localTimeHtml(check.checked_at, document.observed_at, false),
      });
      return checkFailed(check.reason)
        ? `${words} (${text(codeWords("checkReason", check.reason))})` : words;
    }
    if (check.status === "failed") {
      return `${text(codeWords("checkStatus", "failed"))} ` +
        `(${text(codeWords("checkReason", check.reason))})`;
    }
    return text(codeWords("checkStatus", check.status));
  }

  function groupLookupWords(document, group) {
    const lookup = group.pr_lookup;
    if (lookup === null || lookup === undefined) return "";
    if (lookup.status === "unavailable") {
      return wordText("lookupStatus", "unavailable", {
        reason: lookupReasonWords(lookup.reason || "failed"),
      });
    }
    if (lookup.status === "recorded") {
      return wordHtml("lookupStatus", "recorded", {
        time: localTimeHtml(lookup.checked_at, document.observed_at, false),
      });
    }
    return text(codeWords("lookupStatus", lookup.status));
  }

  function freeClonesHtml(document, group) {
    const parts = (group.free_clones || []).map((path) => {
      const clone = group.clones.find((item) => item.path === path);
      const distance = clone === undefined ? null : defaultDistance(clone);
      return `<span class="checkouts-free-clone">${text(checkoutName(path))}` +
        ` <span class="checkouts-relation">${comparisonWords(distance)}</span></span>`;
    });
    return parts.join('<span class="checkouts-separator"> · </span>');
  }

  // The repository line: the name, its default branch and clone count, the
  // pills, and the activity summary.  The tone is an attribute a refresh
  // updates, never part of a key.  Its caption (remote check, pull request
  // lookup, free clones) sits beneath it.
  function pillHtml(group, code, tone, words) {
    const key = keyOf("pill", groupKey(group), code);
    return `<button type="button" class="checkouts-pill" data-pill="${code}" ` +
      `data-tone="${tone}" ${controlAttrs(key, "pill")}>${words}</button>`;
  }

  function pillsHtml(group, signals) {
    const pills = [];
    if (signals.red.size > 0) {
      pills.push(pillHtml(group, "red-branches", "red", wordText("text", "pillLocalOnly",
        {branches: plural(signals.red.size, "branch")})));
    } else if (signals.uncountedRed) {
      pills.push(pillHtml(group, "red-changes", "red",
        wordText("text", "pillChangesOnlyHere")));
    }
    if (signals.amber.size > 0) {
      pills.push(pillHtml(group, "amber-branches", "amber", wordText("text", "pillToMerge",
        {branches: plural(signals.amber.size, "branch")})));
    }
    if (signals.worktrees.length > 0) {
      pills.push(pillHtml(group, "amber-worktrees", "amber",
        wordText("text", "pillWorktrees")));
    }
    if (signals.behind.length > 0) {
      pills.push(pillHtml(group, "amber-behind", "amber", wordText("text", "pillBehind",
        {trunk: signals.trunk === null ? codeWords("text", "defaultBranchFallback")
          : signals.trunk})));
    }
    return pills.join("");
  }

  function lineActivityHtml(signals) {
    const inUse = wordText("text", "lineInUse", {n: signals.inUse, m: signals.cloneCount});
    const items = signals.workItems > 0
      ? wordText("text", "lineWorkItems", {items: plural(signals.workItems, "work item")}) : "";
    return '<span class="checkouts-line-activity">' +
      `<span class="checkouts-line-inuse"${signals.tone === "green" ? ' data-tone="green"' : ""}>` +
      `${inUse}</span>${items}</span>`;
  }

  function groupHeaderHtml(document, group) {
    const signals = repositorySignals(document, group);
    const defaultBranch = group.default_branch === null ? null : group.default_branch.name;
    const clones = plural(group.clones.length, "clone");
    const trunkWords = defaultBranch === null
      ? wordText("text", "lineClones", {clones})
      : wordText("text", "lineTrunkClones", {branch: defaultBranch, clones});
    const key = keyOf("head", groupKey(group));
    return `<h2 class="checkouts-line" tabindex="-1" data-tone="${signals.tone}" ` +
      `data-key="${text(key)}" data-parts>` +
      `<button type="button" class="checkouts-line-toggle" aria-expanded="false" ` +
      `${controlAttrs(key, "toggle")}>` +
      `<span class="checkouts-line-name">${text(remoteName(group))}</span>` +
      `<span class="checkouts-line-trunk">${trunkWords}</span></button>` +
      `<span class="checkouts-line-pills" data-parts>${pillsHtml(group, signals)}</span>` +
      `${lineActivityHtml(signals)}</h2>`;
  }

  function groupCaptionHtml(document, group) {
    const free = freeClonesHtml(document, group);
    return '<p class="checkouts-group-caption">' +
      `<span class="checkouts-group-check">${checkWords(document, group)}</span>` +
      `<span class="checkouts-group-lookup">${groupLookupWords(document, group)}</span>` +
      (free === "" ? "" : `<span class="checkouts-group-free">` +
        `${wordHtml("text", "freeClones", {clones: free})}</span>`) +
      "</p>";
  }

  // A work item the view still has something to say about: one that is not
  // finished, or a finished one whose Code Status names work that is left (a
  // merge to make, a branch or worktree to remove).  Every other finished work
  // item is left out of the branch rows, the Package cells, the Details list
  // and the search, and never keeps a repository out of the quiet row.
  function isLivePackage(item) {
    return !item.finished || (item.code_status !== null && item.code_status !== undefined);
  }

  const livePathsByDocument = new WeakMap();

  function livePackagePaths(document) {
    let paths = livePathsByDocument.get(document);
    if (paths === undefined) {
      paths = new Set(document.packages.filter(isLivePackage).map((item) => item.package_path));
      livePathsByDocument.set(document, paths);
    }
    return paths;
  }

  // The work item branches a repository still shows: those naming a live work
  // item that exists somewhere the view can read it.  A branch exists when a
  // readable listed clone holds it, when its served remote copy is `present` or
  // `unknown`, or when some listed clone could not be read, so what it holds is
  // unknown.  A branch that exists nowhere has no row; the table, the search
  // text and the served work items all read this one list, while the panel keeps
  // the full served list on purpose.
  function livePackageBranches(document, group) {
    const live = livePackagePaths(document);
    const unreadable = group.clones.some((clone) => clone.status !== "ok");
    return (group.package_branches || []).filter((entry) =>
      entry.packages.some((path) => live.has(path)) &&
      (unreadable ||
        localBranchOf(group, entry.name) !== null ||
        (entry.remote !== null && entry.remote !== undefined &&
          (entry.remote.state === "present" || entry.remote.state === "unknown"))));
  }

  // Whether a clone is free or assigned, has no stash and no linked worktree,
  // and has no branch but the default.
  function cloneHoldsNoLocalWork(clone) {
    const state = clone.availability?.state;
    if (state !== "free" && state !== "assigned") return false;
    if (clone.stash_count !== 0) return false;
    if (clone.worktrees.some((worktree) => !worktree.main)) return false;
    const base = defaultBranchName(clone);
    return clone.branches.every((branch) => branch.name === base);
  }

  // A repository is quiet when its served facts say nothing about it needs a
  // person.  Equality needs a served comparison: two null comparisons prove
  // nothing, so such a repository is shown.
  function isQuietRepository(document, group) {
    if (group.clones.length !== 1) return false;
    const clone = group.clones[0];
    if (clone.status !== "ok") return false;
    if (clone.availability === null || clone.availability === undefined ||
      clone.availability.state !== "free") return false;
    const distance = defaultDistance(clone);
    if (distance === null || distance.relation !== "equal") return false;
    if (!cloneHoldsNoLocalWork(clone)) return false;
    if (livePackageBranches(document, group).length) return false;
    if (document.packages.some((item) => isLivePackage(item) &&
      item.target !== null && item.target !== undefined && item.target.clone === clone.path)) {
      return false;
    }
    const key = group.remote === null ? null : group.remote.key;
    return !document.attention.some((item) => item.clone === clone.path ||
      (key !== null && item.repository === key));
  }

  // ---------------------------------------------------------------------
  // The signal rules: the one owner of every repository's tone, pill and
  // activity figure, read from the served document alone
  // ---------------------------------------------------------------------

  const UNIQUE_WORK_BRANCH_CODES = new Set(
    ["branch_unpushed", "branch_not_pushed", "default_branch_ahead"]);
  const AMBER_CLASSES = new Set(["awaiting_merge", "cleanup_ready", "base_moved", "configuration"]);
  const signalsByDocument = new WeakMap();

  // The branch a worktree is on: its own head's when readable (null when
  // detached), else the one that lists it as checked out there.  Mirrors the
  // collector's own reading.
  function worktreeBranch(clone, worktree) {
    if (worktree.status === "ok") return worktree.head.branch;
    const listed = clone.branches.find((branch) => branch.checked_out_in.includes(worktree.path));
    return listed === undefined ? null : listed.name;
  }

  // The branches an unfinished work item holds in one clone, so removing them
  // is not offered.  Mirrors the collector's own count.
  function heldBranches(document, clone) {
    const unfinished = new Set(document.packages
      .filter((item) => !item.finished).map((item) => item.package_path));
    return new Set(clone.branches.filter((branch) => (branch.packages || []).some((reference) =>
      (reference.basis === "target_clone" || reference.basis === "sibling_clone") &&
      unfinished.has(reference.package_path))).map((branch) => branch.name));
  }

  function cloneIsInUse(clone) {
    const availability = clone.availability;
    return availability !== null && availability !== undefined &&
      (availability.state === "occupied" || availability.state === "assigned");
  }

  function computeSignals(document, group) {
    const key = group.remote === null ? null : group.remote.key;
    const clonePaths = new Set(group.clones.map((clone) => clone.path));
    const items = document.attention.filter((item) =>
      (item.clone !== null && item.clone !== undefined && clonePaths.has(item.clone)) ||
      (key !== null && item.repository === key));
    const red = new Set();
    const amber = new Set();
    const perClone = new Map();
    const worktrees = [];
    const behind = [];
    let trunk = group.default_branch === null ? null : group.default_branch.name;
    group.clones.forEach((clone) => {
      const own = {
        red: new Set(), amber: new Set(), awaiting: new Set(), removable: new Set(),
        behind: false, tone: "grey",
      };
      perClone.set(clone.path, own);
      if (clone.status !== "ok") return;
      const distance = defaultDistance(clone);
      own.behind = distance !== null && distance.relation === "behind";
      if (own.behind) {
        behind.push(clone.path);
        if (trunk === null) trunk = defaultBranchName(clone);
      }
      const held = heldBranches(document, clone);
      clone.branches.forEach((branch) => {
        if (branch.removable !== null && branch.removable !== undefined &&
          branch.removable.removable && !held.has(branch.name)) {
          own.amber.add(branch.name);
          own.removable.add(branch.name);
          amber.add(branch.name);
        }
      });
    });
    items.forEach((item) => {
      const clone = group.clones.find((candidate) => candidate.path === item.clone);
      if (item.class === "awaiting_merge" && item.branch !== null) {
        // The item names a branch of the repository and no clone: the line
        // counts the branch once, and every readable clone holding a branch of
        // that name takes the phrase, so it is taken before the green one.
        amber.add(item.branch);
        group.clones.forEach((candidate) => {
          if (candidate.status !== "ok" ||
            !candidate.branches.some((entry) => entry.name === item.branch)) return;
          perClone.get(candidate.path).amber.add(item.branch);
          perClone.get(candidate.path).awaiting.add(item.branch);
        });
      }
      if (item.class !== "unique_work" || clone === undefined) return;
      let branch = null;
      if (UNIQUE_WORK_BRANCH_CODES.has(item.code)) {
        branch = item.branch;
      } else if (item.code === "uncommitted_changes") {
        const path = item.worktree === null || item.worktree === undefined
          ? clone.path : item.worktree;
        const worktree = (clone.worktrees || []).find((candidate) => candidate.path === path);
        branch = worktree === undefined ? null : worktreeBranch(clone, worktree);
      }
      if (branch !== null) {
        red.add(branch);
        perClone.get(clone.path).red.add(branch);
      }
    });
    group.clones.forEach((clone) => {
      if (clone.status !== "ok") return;
      const held = heldBranches(document, clone);
      (clone.worktrees || []).forEach((worktree) => {
        if (worktree.main || worktree.removable === null || worktree.removable === undefined ||
          !worktree.removable.removable) return;
        const branch = worktreeBranch(clone, worktree);
        if (branch !== null && (held.has(branch) || amber.has(branch))) return;
        worktrees.push({clone: clone.path, path: worktree.path});
      });
    });
    const unique = items.filter((item) => item.class === "unique_work");
    const served = servedWorkItems(document, group);
    const inUse = group.clones.filter(cloneIsInUse).length;
    let tone = "grey";
    if (unique.length) tone = "red";
    else if (items.some((item) => AMBER_CLASSES.has(item.class)) || behind.length) tone = "amber";
    else if (inUse > 0 || served.size > 0) tone = "green";
    group.clones.forEach((clone) => {
      const own = perClone.get(clone.path);
      const mine = items.filter((item) => item.clone === clone.path);
      if (mine.some((item) => item.class === "unique_work")) own.tone = "red";
      else if (own.behind || mine.some((item) => AMBER_CLASSES.has(item.class))) own.tone = "amber";
      else if (cloneIsInUse(clone)) own.tone = "green";
    });
    const first = (classes) => items.find((item) => classes.includes(item.class));
    const keyOfItem = (item) => item === undefined ? null : attentionKey(item);
    return {
      tone,
      red,
      amber,
      uncountedRed: unique.length > 0 && red.size === 0,
      worktrees,
      behind,
      trunk,
      perClone,
      inUse,
      cloneCount: group.clones.length,
      workItems: served.size,
      destinations: {
        red: keyOfItem(first(["unique_work"])),
        amber: keyOfItem(first(["awaiting_merge", "cleanup_ready"])),
        worktrees: keyOfItem(first(["cleanup_ready"])),
        behind: behind.length ? behind[0] : null,
      },
    };
  }

  // Cached per document and repository, as the live work item paths are.
  function repositorySignals(document, group) {
    let byGroup = signalsByDocument.get(document);
    if (byGroup === undefined) {
      byGroup = new Map();
      signalsByDocument.set(document, byGroup);
    }
    const id = groupKey(group);
    let signals = byGroup.get(id);
    if (signals === undefined) {
      signals = computeSignals(document, group);
      byGroup.set(id, signals);
    }
    return signals;
  }

  function quietLineHtml(document, quiet) {
    const searches = JSON.stringify(quiet.map((group) => groupSearchText(document, group)));
    const key = keyOf("quiet");
    return `<p class="checkouts-quiet-line" data-searches="${text(searches)}" ` +
      `${blockAttrs(key)}><span class="checkouts-quiet-count">` +
      `${quietLineWords(quiet.length)}</span> ` +
      `<button type="button" class="checkouts-quiet-show" ` +
      `${controlAttrs(key, "show")}>${wordText("text", "quietShow", {})}</button></p>`;
  }

  function folderProblemWords(folder) {
    return wordText("text", "folderProblem", {
      path: folder.path, problem: codeWords("folderStatus", folder.status),
    });
  }

  function gitProblemWords(git) {
    if (git === null || git === undefined) return "";
    if (git.status === "missing") return text(codeWords("gitStatus", "missing"));
    if (git.status !== "too_old") return "";
    return git.version === null || git.version === undefined
      ? text(codeWords("gitStatus", "tooOldUnread"))
      : wordText("gitStatus", "too_old", {version: git.version});
  }

  function lookupMissing(document) {
    return document.github_lookup === "on" && document.repositories.some((group) =>
      group.pr_lookup !== null && group.pr_lookup !== undefined &&
      group.pr_lookup.reason === "gh_missing");
  }

  function diagnosticWords(diagnostic) {
    const path = diagnostic.path === null || diagnostic.path === undefined
      ? codeWords("text", "unknownPath") : diagnostic.path;
    return wordText("diagnostic", diagnostic.code, {path});
  }

  // One setup panel for a ready document, in one order; a folder problem never
  // suppresses a group, and the panel is neither a live region nor a focus
  // target.
  function checkoutSetupHtml(document) {
    const items = [];
    const git = gitProblemWords(document.git);
    if (git !== "") items.push(["git", git, ""]);
    if (!document.folders.length) {
      items.push(["folders", text(codeWords("text", "noFolders")), ""]);
    }
    document.folders.forEach((folder) => {
      if (folder.status === "ok") return;
      items.push(["folder", folderProblemWords(folder), folder.path]);
    });
    if (lookupMissing(document)) {
      items.push(["gh", text(codeWords("text", "ghMissing")), ""]);
    }
    document.diagnostics.forEach((diagnostic) => {
      items.push(["diagnostic", diagnosticWords(diagnostic),
        `${diagnostic.code} ${diagnostic.path === null ? "" : diagnostic.path}`]);
    });
    if (!items.length) return "";
    return `<section class="checkouts-panel checkouts-setup" data-key="${text(keyOf("setup"))}">` +
      `<h2>${text(codeWords("text", "setupHeading"))}</h2><ul>` +
      items.map(([kind, html, id]) =>
        `<li class="checkouts-setup-item" data-setup="${kind}" ` +
        `${blockAttrs(keyOf("setup", kind, id))}>${html}</li>`).join("") +
      "</ul></section>";
  }

  function localBranchOf(group, name) {
    for (const clone of group.clones) {
      if (clone.status !== "ok") continue;
      const found = clone.branches.find((branch) => branch.name === name);
      if (found !== undefined) return {clone, branch: found};
    }
    return null;
  }

  function firstReadableClone(group) {
    return group.clones.find((clone) => clone.status === "ok") || null;
  }

  // A merge verdict carries the basis its verdict base was compared against.
  function verdictBasisHtml(document, group, clone) {
    if (clone === null || clone.verdict_base === null || clone.verdict_base === undefined) {
      return "";
    }
    const check = group.remote === null ? null : group.remote.check;
    const basis = basisWords(document, clone.verdict_base.basis,
      check === null || check === undefined ? null : check.checked_at);
    return ` <span class="checkouts-basis">${basis}</span>`;
  }

  // One merge verdict with its proof and the basis its verdict base was
  // compared against.
  function verdictHtml(document, group, verdict, clone) {
    if (verdict === null || verdict === undefined) return dashHtml();
    const state = text(codeWords("verdictState", verdict.state));
    const base = group.default_branch === null || group.default_branch.name === null
      ? "" : group.default_branch.name;
    const basis = verdictBasisHtml(document, group, clone);
    let words = state;
    if (verdict.state === "merged" && verdict.rung !== null && verdict.rung !== undefined) {
      const rung = wordText("verdictRung", verdict.rung, {
        default: base,
        n: verdict.pull_request === null || verdict.pull_request === undefined
          ? "" : verdict.pull_request,
      });
      if (rung !== "") words = `${state} — ${rung}`;
    } else if (verdict.state === "unknown" &&
      verdict.reason !== null && verdict.reason !== undefined) {
      words = `${state} — ${text(codeWords("verdictReason", verdict.reason))}`;
    }
    // Only a merged verdict reads green; every other state keeps the cell's
    // colour.
    const tone = verdict.state === "merged" ? ' data-tone="green"' : "";
    return `<span class="checkouts-verdict-words"${tone}>${words}</span>${basis}`;
  }

  function verdictWords(document, group, entry) {
    const remoteVerdict = entry.remote_verdict;
    const local = localBranchOf(group, entry.name);
    const verdict = remoteVerdict !== null && remoteVerdict !== undefined
      ? remoteVerdict
      : (local === null ? null : local.branch.verdict);
    return verdictHtml(document, group, verdict,
      local === null ? firstReadableClone(group) : local.clone);
  }

  function remoteCopyWords(document, group, copy) {
    if (copy === null || copy === undefined) return dashHtml();
    if (copy.state !== "present") return text(codeWords("remoteCopy", copy.state));
    const check = group.remote === null ? null : group.remote.check;
    const basis = basisWords(document, copy.basis,
      check === null || check === undefined ? null : check.checked_at);
    return wordHtml("remoteCopy", "present", {basis});
  }

  function pullRequestsWords(document, group, entry) {
    const local = localBranchOf(group, entry.name);
    const pulls = local === null ? null : local.branch.pull_requests;
    if (pulls === null || pulls === undefined || !pulls.length) {
      return dashHtml();
    }
    return pulls.map((pull) =>
      `<span class="checkouts-pull">#${text(pull.number)} ` +
      `${text(codeWords("pullRequestState", pull.state))}` +
      (pull.head_matches ? "" :
        ` ${text(codeWords("pullRequestState", "differentHead"))}`) +
      "</span>").join(" · ");
  }

  // How the group's clones serve one work item: the basis each branch reference
  // in the group carries for it.
  function workItemBases(group, path) {
    const bases = new Set();
    group.clones.forEach((clone) => {
      if (clone.status !== "ok") return;
      (clone.branches || []).forEach((branch) => {
        (branch.packages || []).forEach((reference) => {
          if (reference.package_path === path) bases.add(reference.basis);
        });
      });
    });
    return [...bases].sort();
  }

  // Whether the board renders this work item's card right now.  The rendered
  // entry set is the board's own truth: it already leaves out the finished rows
  // the reader is hiding, so one predicate serves every Show on board button.
  function boardShowsWorkItem(path) {
    return renderedEntries.has(path);
  }

  // A work item the board does not show keeps its listing and loses the button.
  function showOnBoardButtonHtml(path, key) {
    if (!boardShowsWorkItem(path)) return "";
    return '<button type="button" class="checkouts-show-on-board" ' +
      `data-show-on-board="${text(path)}" ${controlAttrs(key, `show:${path}`)}>` +
      `${text(codeWords("text", "showOnBoard"))}</button>`;
  }

  // Each work item names how the group serves it and its own board action.
  function workItemsHtml(document, group, entry, key) {
    const live = livePackagePaths(document);
    return entry.packages.filter((path) => live.has(path)).map((path) => {
      const bases = workItemBases(group, path);
      const suffix = bases.length
        ? ` <span class="checkouts-basis">(${text(bases.map((basis) =>
          codeWords("branchPackageBasis", basis)).join(", "))})</span>`
        : "";
      return '<span class="checkouts-work-item">' +
        `<span class="checkouts-package-path">${text(path)}</span>${suffix} ` +
        `${showOnBoardButtonHtml(path, key)}</span>`;
    }).join(" · ");
  }

  function packageBranchesHtml(document, group) {
    const entries = livePackageBranches(document, group);
    if (!entries.length) return "";
    const rows = entries.map((entry) => {
      const key = keyOf("package-branch", groupKey(group), entry.name);
      return `<tr class="checkouts-branch" data-branch="${text(entry.name)}" tabindex="-1" ` +
        `role="row" ${blockAttrs(key)}>` +
        `<th scope="row" role="rowheader">${cellLabelHtml("branch")}${text(entry.name)}</th>` +
        `<td class="checkouts-remote-copy" role="cell">${cellLabelHtml("remoteCopy")}` +
        `${remoteCopyWords(document, group, entry.remote)}</td>` +
        `<td class="checkouts-verdict" role="cell">${cellLabelHtml("verdict")}` +
        `${verdictWords(document, group, entry)}</td>` +
        `<td class="checkouts-pulls" role="cell">${cellLabelHtml("pullRequests")}` +
        `${pullRequestsWords(document, group, entry)}</td>` +
        `<td class="checkouts-work-items" role="cell">${cellLabelHtml("workItems")}` +
        `${workItemsHtml(document, group, entry, key)}</td></tr>`;
    }).join("");
    return tableHtml("checkouts-package-branches", text(codeWords("text", "workItemBranches")),
      PACKAGE_COLUMNS, rows);
  }

  function cloneFlagsHtml(document, clone) {
    const flags = [];
    if (clone.shallow) flags.push(text(codeWords("text", "shallow")));
    if (clone.partial_clone) flags.push(text(codeWords("text", "partial")));
    return flags.length
      ? `<span class="checkouts-flags">${flags.join(", ")}</span>` : "";
  }

  // Once on the clone row: the fetch age a cached value was read from.
  function freshnessHtml(document, clone) {
    const distance = defaultDistance(clone);
    if (distance === null || distance.basis !== "cached") return "";
    const cached = clone.cached_default;
    if (cached === null || cached === undefined) return "";
    if (cached.fetched_since_clone === false ||
      cached.last_fetched_at === null || cached.last_fetched_at === undefined) {
      return `<span class="checkouts-freshness">${text(codeWords("text", "neverFetched"))}</span>`;
    }
    return `<span class="checkouts-freshness">` +
      `${wordText("text", "fetchedAgo", {age: ageWords(cached.last_fetched_at, document.observed_at)})}` +
      "</span>";
  }

  // A readable clone opens into its detail row; one that could not be read has
  // no facts to open and so no toggle.
  function cloneToggleHtml(clone) {
    if (clone.status !== "ok") return "";
    return '<button type="button" class="checkouts-toggle" aria-expanded="false" ' +
      `${controlAttrs(keyOf("clone", clone.path), "toggle")} ` +
      `aria-label="${wordText("text", "detailsToggleLabel", {clone: checkoutName(clone.path)})}">` +
      `${text(codeWords("text", "detailsToggle"))}</button>`;
  }

  function checkoutCellHtml(document, clone) {
    return '<th scope="row" class="checkouts-checkout" role="rowheader">' +
      `${cellLabelHtml("checkout")}<span class="checkouts-name">${text(checkoutName(clone.path))}</span>` +
      cloneFlagsHtml(document, clone) + freshnessHtml(document, clone) +
      cloneToggleHtml(clone) +
      "</th>";
  }

  function availabilityCellHtml(clone) {
    if (clone.status !== "ok") return text(codeWords("availabilityState", "unknown"));
    const availability = clone.availability || {state: "unknown", reasons: [], assigned_to: []};
    const parts = [text(codeWords("availabilityState", availability.state))];
    const reasons = (availability.reasons || []).map((reason) =>
      text(codeWords("availabilityReason", reason)));
    if (reasons.length) parts.push(`(${reasons.join(", ")})`);
    const assigned = (availability.assigned_to || []).map((item) =>
      `<span class="checkouts-assigned">${text(item.package_path)} ` +
      `(${text(codeWords("assignmentBasis", item.basis))})</span>`).join(" · ");
    if (assigned !== "") {
      parts.push(`${text(codeWords("text", "assignedPrefix"))}: ${assigned}`);
    }
    return parts.join(" · ");
  }

  function headCellHtml(worktree) {
    if (worktree === null || worktree.status !== "ok" || worktree.head === null) {
      return dashHtml();
    }
    const head = worktree.head;
    if (head.branch !== null && (head.sha === null || head.sha === undefined)) {
      return wordText("text", "unborn", {branch: head.branch});
    }
    if (head.branch !== null) return text(head.branch);
    return wordText("text", "detachedAt", {sha: String(head.sha).slice(0, 7)});
  }

  function treeCellHtml(worktree) {
    if (worktree === null) return dashHtml();
    if (worktree.status !== "ok") return text(codeWords("status", worktree.status));
    const parts = [];
    CHANGE_KINDS.forEach((kind) => {
      const count = (worktree.changes || {})[kind];
      if (!count) return;
      parts.push(`${count} ${text(codeWords("changeKind", kind))}`);
    });
    if (!parts.length) parts.push(text(codeWords("text", "clean")));
    (worktree.operations || []).forEach((operation) => {
      parts.push(wordText("text", "operationInProgress", {
        operation: codeWords("operation", operation),
      }));
    });
    if (worktree.index_lock) parts.push(text(codeWords("text", "indexLock")));
    return parts.join(" · ");
  }

  function tonedHtml(tone, html, names = null) {
    return tone === "" ? html : `<span class="checkouts-phrase" data-tone="${tone}"` +
      (names === null ? "" : ` data-branches="${text(JSON.stringify(names))}"`) +
      `>${html}</span>`;
  }

  // The Uncommitted changes cell: today's words, red when a change or an
  // operation is present (an index lock alone is untoned) and a muted dash for
  // a checkout with nothing to report.
  function uncommittedCellHtml(worktree) {
    if (worktree.status !== "ok") return treeCellHtml(worktree);
    const changed = CHANGE_KINDS.some((kind) => (worktree.changes || {})[kind]) ||
      (worktree.operations || []).length > 0;
    if (changed) return tonedHtml("red", treeCellHtml(worktree));
    return worktree.index_lock ? treeCellHtml(worktree) : dashHtml();
  }

  function cloneUncommittedHtml(clone) {
    if (clone.bare) return text(codeWords("text", "noWorkingTree"));
    const main = cloneMainWorktree(clone);
    if (main !== null && main.status === "ok") return uncommittedCellHtml(main);
    return main === null ? "" : text(codeWords("status", main.status));
  }

  const RELATION_TONES = {ahead: "red", diverged: "red", behind: "amber"};

  function defaultCellHtml(document, group, clone) {
    const distance = defaultDistance(clone);
    const check = group.remote === null ? null : group.remote.check;
    const basis = distance === null ? "" : basisWords(document, distance.basis,
      check === null || check === undefined ? null : check.checked_at);
    const failed = checkFailed(check === null || check === undefined ? null : check.reason);
    const tone = distance === null ? "" : RELATION_TONES[distance.relation] || "";
    return '<td class="checkouts-default" role="cell">' +
      cellLabelHtml("default", {trunk: trunkName(group, clone)}) +
      `<span class="checkouts-relation"${tone === "" ? "" : ` data-tone="${tone}"`}>` +
      `${comparisonWords(distance)}</span>` +
      (basis === "" ? "" : ` <span class="checkouts-basis">${basis}</span>`) +
      (failed ? ` <span class="checkouts-note">${wordText("text", "latestCheckFailed", {
        reason: codeWords("checkReason", check.reason),
      })}</span>` : "") +
      "</td>";
  }

  // Each branch of a clone takes one phrase, in the order red local only,
  // amber awaiting merge, amber merged and removable, green in progress; the
  // sets come from the signal rules, so a row and its line's pills agree.  Only
  // a branch of a work item still being worked on is in progress: a finished
  // one takes an amber phrase when the rules give it one, and otherwise names
  // no phrase, its cleanup blocker sitting in the clone's Details.
  function branchPhrases(document, group, clone) {
    const own = repositorySignals(document, group).perClone.get(clone.path);
    const taken = new Set();
    const take = (names) => {
      const fresh = [...names].filter((name) => !taken.has(name));
      fresh.forEach((name) => taken.add(name));
      return fresh;
    };
    const unfinished = new Set(document.packages
      .filter((item) => !item.finished).map((item) => item.package_path));
    const phrases = [];
    const add = (tone, code, names) => {
      if (names.length > 0) {
        phrases.push(tonedHtml(tone, wordText("text", code, {n: names.length}), names));
      }
    };
    add("red", "branchLocalOnly", take(own.red));
    add("amber", "branchAwaitingMerge", take(own.awaiting));
    add("amber", "branchRemovable", take(own.removable));
    add("green", "branchInProgress", take(clone.branches.filter((branch) =>
      (branch.packages || []).some((reference) => unfinished.has(reference.package_path)) &&
      branch.vs_remote !== null && branch.vs_remote !== undefined &&
      ["equal", "behind"].includes(branch.vs_remote.relation)).map((branch) => branch.name)));
    return phrases;
  }

  function branchesCellHtml(document, group, clone) {
    const parts = [plural(clone.branches.length, "branch")];
    parts.push(...branchPhrases(document, group, clone));
    if (clone.stash_count > 0) {
      parts.push(tonedHtml("red", plural(clone.stash_count, "stash")));
    }
    if (clone.containment !== null && clone.containment !== undefined &&
      clone.containment !== "complete") {
      parts.push(`<span class="checkouts-caption">` +
        `${wordText("text", "foldingNotChecked", {
          reason: codeWords("containment", clone.containment),
        })}</span>`);
    }
    return parts.join(" · ");
  }

  function blockersHtml(blockers, table) {
    return blockers.map((code) => text(codeWords(table, code))).join(", ");
  }

  // ---------------------------------------------------------------------
  // The expanded clone row: path, branches with their folds, cleanup of linked
  // worktrees and the work items the clone serves
  // ---------------------------------------------------------------------

  const BRANCH_COLUMNS = ["branch", "checkedOutIn", "tip", "remoteState", "verdict", "cleanup"];

  function comparisonCellHtml(document, group, comparison) {
    if (comparison === null || comparison === undefined) return dashHtml();
    const check = group.remote === null ? null : group.remote.check;
    const basis = basisWords(document, comparison.basis,
      check === null || check === undefined ? null : check.checked_at);
    return `<span class="checkouts-relation">${comparisonWords(comparison)}</span>` +
      (basis === "" ? "" : ` <span class="checkouts-basis">${basis}</span>`);
  }

  function removableWordsHtml(removable, table) {
    if (removable === null || removable === undefined) return dashHtml();
    if (removable.removable) return text(codeWords("text", "removable"));
    return blockersHtml(removable.blockers, table);
  }

  function branchRowHtml(document, group, clone, branch, parent, depth, folded) {
    const key = keyOf("branch", clone.path, branch.name);
    const fold = folded > 0
      ? '<button type="button" class="checkouts-fold-toggle" aria-expanded="false" ' +
        `${controlAttrs(key, "fold")} data-fold="${text(branch.name)}">` +
        `${wordText("text", "foldedBranches", {count: folded})}</button>`
      : "";
    return '<tr class="checkouts-clone-branch" tabindex="-1" role="row" ' +
      `${blockAttrs(key)} data-branch="${text(branch.name)}" data-depth="${depth}"` +
      (parent === null ? "" : ` data-parent="${text(parent)}" hidden`) + ">" +
      `<th scope="row" class="checkouts-branch-name" role="rowheader">${cellLabelHtml("branch")}` +
      `${text(branch.name)}${fold}</th>` +
      `<td role="cell">${cellLabelHtml("checkedOutIn")}${branch.checked_out_in === null ||
        branch.checked_out_in === undefined || branch.checked_out_in.length === 0
        ? dashHtml() : branch.checked_out_in.map((path) => text(checkoutName(path))).join(" · ")}</td>` +
      `<td class="checkouts-tip" role="cell">${cellLabelHtml("tip")}` +
      `${text(String(branch.sha).slice(0, 7))}</td>` +
      `<td class="checkouts-remote-state" role="cell">${cellLabelHtml("remoteState")}` +
      `${comparisonCellHtml(document, group, branch.vs_remote)}</td>` +
      `<td class="checkouts-verdict" role="cell">${cellLabelHtml("verdict")}` +
      `${verdictHtml(document, group, branch.verdict, clone)}</td>` +
      `<td class="checkouts-branch-cleanup" role="cell">${cellLabelHtml("cleanup")}` +
      `${removableWordsHtml(branch.removable, "branchBlocker")}</td>` +
      "</tr>";
  }

  // Branches follow the document's order; one whose tip another branch holds
  // sits under that branch, behind its fold.
  function branchTableHtml(document, group, clone) {
    if (!clone.branches.length) return "";
    const names = new Set(clone.branches.map((branch) => branch.name));
    const children = new Map();
    clone.branches.forEach((branch) => {
      const parent = branch.contained_in !== null && branch.contained_in !== undefined &&
        names.has(branch.contained_in) ? branch.contained_in : null;
      if (!children.has(parent)) children.set(parent, []);
      children.get(parent).push(branch);
    });
    const rows = [];
    const walk = (parent, depth) => {
      (children.get(parent) || []).forEach((branch) => {
        rows.push(branchRowHtml(document, group, clone, branch, parent, depth,
          (children.get(branch.name) || []).length));
        walk(branch.name, depth + 1);
      });
    };
    walk(null, 0);
    return tableHtml("checkouts-branch-table", text(codeWords("text", "branchesHeading")),
      BRANCH_COLUMNS, rows.join(""));
  }

  function linkedWorktreesHtml(clone) {
    const linked = clone.worktrees.filter((worktree) => !worktree.main);
    if (!linked.length) return "";
    const rows = linked.map((worktree) => {
      const status = text(codeWords("status", worktree.status));
      return `<tr class="checkouts-detail-worktree" data-worktree="${text(checkoutName(worktree.path))}" ` +
        `role="row" ${blockAttrs(keyOf("linked", clone.path, worktree.path))}>` +
        `<th scope="row" role="rowheader">${cellLabelHtml("checkout")}` +
        `${text(checkoutName(worktree.path))}</th>` +
        `<td role="cell">${cellLabelHtml("head")}` +
        `${worktree.status === "ok" ? headCellHtml(worktree) : status}</td>` +
        `<td class="checkouts-worktree-cleanup" role="cell">${cellLabelHtml("cleanup")}` +
        `${worktree.status === "ok" ? worktreeCleanupHtml(worktree) : status}</td></tr>`;
    }).join("");
    return tableHtml("checkouts-detail-worktrees", text(codeWords("text", "worktreesHeading")),
      ["checkout", "head", "cleanup"], rows);
  }

  // Every work item the clone serves: the packages a branch of it names and
  // the packages that target it, each with how it matched.
  function cloneWorkItems(document, clone) {
    const bases = new Map();
    const note = (path, words) => {
      if (!bases.has(path)) bases.set(path, new Set());
      bases.get(path).add(words);
    };
    clone.branches.forEach((branch) => {
      (branch.packages || []).forEach((reference) => {
        note(reference.package_path, codeWords("branchPackageBasis", reference.basis));
      });
    });
    document.packages.forEach((item) => {
      const target = item.target;
      if (target === null || target === undefined || target.clone !== clone.path) return;
      note(item.package_path, codeWords("assignmentBasis",
        target.worktree === null || target.worktree === undefined
          ? "target_repo" : "target_repo_worktree"));
    });
    return document.packages
      .filter((item) => isLivePackage(item) && bases.has(item.package_path))
      .map((item) => ({item, bases: [...bases.get(item.package_path)]}));
  }

  function cloneWorkItemsHtml(document, clone) {
    const served = cloneWorkItems(document, clone);
    if (!served.length) return "";
    const rows = served.map(({item, bases}) => {
      const status = item.code_status === null || item.code_status === undefined
        ? "" : `<span class="checkouts-code-status">${text(item.code_status.text)}</span>`;
      const key = keyOf("clone-package", clone.path, item.package_path);
      return `<li class="checkouts-clone-work-item" data-package="${text(item.package_path)}" ` +
        `${blockAttrs(key)}>` +
        `<span class="checkouts-package-path">${text(item.package_path)}</span> ` +
        `<span class="checkouts-basis">(${text(bases.join(", "))})</span>` +
        (status === "" ? "" : ` ${status}`) + ` ${showOnBoardButtonHtml(item.package_path, key)}</li>`;
    }).join("");
    return '<section class="checkouts-detail-work-items">' +
      `<h3>${text(codeWords("text", "workItemsHeading"))}</h3><ul>${rows}</ul></section>`;
  }

  function cloneDetailHtml(document, group, clone) {
    return `<tr class="checkouts-detail" data-detail-for="${text(clone.path)}" role="row" ` +
      `data-key="${text(keyOf("detail", clone.path))}" hidden>` +
      `<td colspan="${CLONE_COLUMNS.length}" role="cell">` +
      '<p class="checkouts-clone-path">' +
      `<span class="checkouts-clone-path-label">${text(codeWords("text", "clonePath"))}</span> ` +
      `<span class="checkouts-clone-path-value">${text(clone.path)}</span></p>` +
      branchTableHtml(document, group, clone) + linkedWorktreesHtml(clone) +
      cloneWorkItemsHtml(document, clone) + "</td></tr>";
  }

  // A main worktree that could not be read shows its own status words in the
  // HEAD and tree cells; it is never a nested row of its own.
  function cloneMainWorktree(clone) {
    return clone.worktrees.find((worktree) => worktree.main) || null;
  }

  function cloneHeadHtml(clone) {
    if (clone.bare) return text(codeWords("text", "bareRepository"));
    const main = cloneMainWorktree(clone);
    if (main !== null && main.status === "ok") return headCellHtml(main);
    return main === null ? "" : text(codeWords("status", main.status));
  }

  function cloneTreeHtml(clone) {
    if (clone.bare) return text(codeWords("text", "noWorkingTree"));
    const main = cloneMainWorktree(clone);
    if (main !== null && main.status === "ok") return treeCellHtml(main);
    return main === null ? "" : text(codeWords("status", main.status));
  }

  function cloneRowHtml(document, group, clone) {
    const name = checkoutName(clone.path);
    const cells = [checkoutCellHtml(document, clone)];
    if (clone.status !== "ok") {
      // A clone that could not be read has no toggle; one cell spans the
      // columns its facts would have filled.
      cells.push(`<td class="checkouts-status" colspan="4" role="cell">` +
        `${cellLabelHtml("status")}${text(codeWords("status", clone.status))}</td>`);
      return `<tr class="checkouts-clone" data-clone="${text(name)}" ` +
        `data-clone-path="${text(clone.path)}" tabindex="-1" role="row" ` +
        `${blockAttrs(keyOf("clone", clone.path))}>${cells.join("")}</tr>`;
    }
    cells.push(`<td class="checkouts-head" role="cell">${cellLabelHtml("head")}` +
      `${cloneHeadHtml(clone)}</td>`);
    cells.push(defaultCellHtml(document, group, clone));
    cells.push(`<td class="checkouts-tree" role="cell">${cellLabelHtml("tree")}` +
      `${cloneUncommittedHtml(clone)}</td>`);
    cells.push(`<td class="checkouts-branches" role="cell">${cellLabelHtml("branches")}` +
      `${branchesCellHtml(document, group, clone)}</td>`);
    return `<tr class="checkouts-clone" data-clone="${text(name)}" ` +
      `data-clone-path="${text(clone.path)}" tabindex="-1" role="row" ` +
      `${blockAttrs(keyOf("clone", clone.path))}>${cells.join("")}</tr>` +
      cloneDetailHtml(document, group, clone);
  }

  function worktreeCleanupHtml(worktree) {
    if (worktree.removable === null || worktree.removable === undefined) return dashHtml();
    if (worktree.removable.removable) return text(codeWords("text", "removable"));
    return blockersHtml(worktree.removable.blockers, "worktreeBlocker");
  }

  function worktreeRowHtml(document, group, clone, worktree) {
    const name = checkoutName(worktree.path);
    const flags = [];
    if (worktree.prunable) flags.push(`<span class="checkouts-flag">` +
      `${text(codeWords("worktreeFlag", "prunable"))}</span>`);
    if (worktree.locked) flags.push(`<span class="checkouts-flag">` +
      `${text(codeWords("worktreeFlag", "locked"))}</span>`);
    const status = text(codeWords("status", worktree.status));
    const cells = [
      '<th scope="row" class="checkouts-checkout checkouts-worktree-name" role="rowheader">' +
        `${cellLabelHtml("checkout")}<span class="checkouts-name">${text(name)}</span>` +
        (flags.length ? `<span class="checkouts-flags">${flags.join(", ")}</span>` : "") +
        "</th>",
      `<td class="checkouts-head" role="cell">${cellLabelHtml("head")}` +
        `${worktree.status === "ok" ? headCellHtml(worktree) : status}</td>`,
      `<td class="checkouts-default" role="cell">` +
        `${cellLabelHtml("default", {trunk: trunkName(group, clone)})}${dashHtml()}</td>`,
      `<td class="checkouts-tree" role="cell">${cellLabelHtml("tree")}` +
        `${worktree.status === "ok" ? uncommittedCellHtml(worktree) : status}</td>`,
      `<td class="checkouts-branches" role="cell">${cellLabelHtml("branches")}${dashHtml()}</td>`,
    ];
    return `<tr class="checkouts-worktree" data-worktree="${text(name)}" ` +
      `data-worktree-path="${text(worktree.path)}" tabindex="-1" role="row" ` +
      `${blockAttrs(keyOf("worktree", worktree.path))}>${cells.join("")}</tr>`;
  }

  // The repository's default branch name, as each clone names it when the
  // repository itself does not.
  function trunkName(group, clone) {
    if (group.default_branch !== null && group.default_branch.name !== null) {
      return group.default_branch.name;
    }
    const own = clone === undefined ? null : defaultBranchName(clone);
    if (own !== null) return own;
    for (const candidate of group.clones) {
      if (candidate.status !== "ok") continue;
      const name = defaultBranchName(candidate);
      if (name !== null) return name;
    }
    return codeWords("text", "defaultBranchFallback");
  }

  function cloneTableHtml(document, group) {
    const rows = [];
    group.clones.forEach((clone) => {
      rows.push(cloneRowHtml(document, group, clone));
      if (clone.status !== "ok") return;
      clone.worktrees.forEach((worktree) => {
        if (!worktree.main) rows.push(worktreeRowHtml(document, group, clone, worktree));
      });
    });
    return tableHtml("checkouts-clones", "", CLONE_COLUMNS, rows.join(""),
      {trunk: trunkName(group)});
  }

  // The words a cell shows, without its markup, so the search matches what the
  // reader sees.
  function wordsOf(html) {
    const holder = document.createElement("template");
    holder.innerHTML = html;
    return holder.content.textContent;
  }

  // Every live work item a repository serves, by path: those its clones' branches
  // name, those targeting its clones, and those its work item branches name.
  // Search and the signal rules read the one set.
  function servedWorkItems(document, group) {
    const served = new Map();
    const notePackage = (item) => served.set(item.package_path, item);
    group.clones.forEach((clone) => {
      if (clone.status === "ok") {
        cloneWorkItems(document, clone).forEach(({item}) => notePackage(item));
      }
    });
    const clonePaths = new Set(group.clones.map((clone) => clone.path));
    document.packages.forEach((item) => {
      if (isLivePackage(item) && item.target !== null && item.target !== undefined &&
        clonePaths.has(item.target.clone)) notePackage(item);
    });
    const live = livePackagePaths(document);
    livePackageBranches(document, group).forEach((entry) => {
      entry.packages.filter((path) => live.has(path)).forEach((path) => {
        const item = document.packages.find((candidate) => candidate.package_path === path);
        if (item !== undefined) notePackage(item);
      });
    });
    return served;
  }

  // Search reads today's words: the availability words (`availabilityCellHtml`)
  // and the tree words (`cloneTreeHtml`, including `clean`), though no cell
  // shows them any more: the Availability column is gone and a clean
  // checkout's Uncommitted changes cell is a dash.
  function groupSearchText(document, group) {
    const values = [remoteName(group)];
    if (group.default_branch !== null && group.default_branch.name !== null) {
      values.push(group.default_branch.name);
    }
    const served = servedWorkItems(document, group);
    group.clones.forEach((clone) => {
      values.push(checkoutName(clone.path), clone.path);
      values.push(wordsOf(availabilityCellHtml(clone)));
      if (clone.status === "ok") {
        values.push(wordsOf(cloneHeadHtml(clone)), wordsOf(cloneTreeHtml(clone)));
      } else {
        values.push(wordsOf(text(codeWords("status", clone.status))));
      }
      (clone.worktrees || []).forEach((worktree) => {
        values.push(checkoutName(worktree.path), worktree.path);
        values.push(wordsOf(worktree.status === "ok"
          ? headCellHtml(worktree) : text(codeWords("status", worktree.status))));
      });
      (clone.branches || []).forEach((branch) => values.push(branch.name));
    });
    livePackageBranches(document, group).forEach((entry) => values.push(entry.name));
    served.forEach((item, path) => {
      values.push(path);
      if (item.code_status !== null && item.code_status !== undefined) {
        values.push(item.code_status.text);
      }
    });
    return values
      .filter((value) => value !== null && value !== undefined && value !== "" &&
        value !== "—")
      .join(" ").toLowerCase();
  }

  function groupKey(group) {
    return group.remote === null ? group.clones[0].path : group.remote.key;
  }

  function groupHtml(document, group) {
    return `<section class="checkouts-group" data-checkouts-group="${text(groupKey(group))}" ` +
      `data-key="${text(keyOf("group", groupKey(group)))}" ` +
      `data-search="${text(groupSearchText(document, group))}">` +
      groupHeaderHtml(document, group) +
      `<div class="checkouts-group-body" data-key="${text(keyOf("body", groupKey(group)))}" hidden>` +
      groupCaptionHtml(document, group) +
      packageBranchesHtml(document, group) +
      cloneTableHtml(document, group) +
      "</div></section>";
  }

  // ---------------------------------------------------------------------
  // Needs attention: the document's items in its order, each in words
  // ---------------------------------------------------------------------

  function attentionWords(item) {
    const values = {
      branch: item.branch,
      clone: item.clone === null ? "" : checkoutName(item.clone),
      worktree: item.worktree === null ? "" : checkoutName(item.worktree),
      count: item.count,
      workItem: item.packages.length ? item.packages[0] : "",
    };
    let words = item.code === "uncommitted_changes" && item.count === 0
      ? wordText("text", "uncommittedOperation", values)
      : wordText(item.count === 1 && codeWords("attentionCodeOne", item.code) !== item.code
        ? "attentionCodeOne" : "attentionCode", item.code, values);
    if (item.code === "awaiting_merge" &&
      item.pull_request !== null && item.pull_request !== undefined) {
      words += ` ${wordText("text", "awaitingMergePullRequest", {n: item.pull_request})}`;
    }
    return words;
  }

  // The first destination an item names: a clone and branch, a clone and
  // worktree, a clone, a repository and branch, work items, nothing.
  function attentionKind(item) {
    if (item.clone !== null && item.branch !== null) return "branch";
    if (item.clone !== null && item.worktree !== null) return "worktree";
    if (item.clone !== null) return "clone";
    if (item.repository !== null && item.branch !== null) return "package-branch";
    if (item.packages.length) return "work-items";
    return "text";
  }

  // A count or pull request number changes the words, never the identity, so a
  // changed count keeps the focus on the item.
  function attentionKey(item) {
    return keyOf("attention", item.class, item.code, item.repository, item.clone,
      item.worktree, item.branch, item.packages);
  }

  function attentionItemHtml(item) {
    const kind = attentionKind(item);
    const words = attentionWords(item);
    const key = attentionKey(item);
    const head = '<li class="checkouts-attention-item" ' +
      `data-code="${text(item.code)}" data-attention-kind="${kind}" ${blockAttrs(key)}>`;
    if (kind === "text") return `${head}<span class="checkouts-attention-words">${words}</span></li>`;
    if (kind === "work-items") {
      const buttons = item.packages
        .filter((path) => boardShowsWorkItem(path))
        .map((path) => showOnBoardButtonHtml(path, key)).join(" ");
      return `${head}<span class="checkouts-attention-words">${words}</span>` +
        (buttons === "" ? "" : ` ${buttons}`) + "</li>";
    }
    return `${head}<button type="button" class="checkouts-attention-go" ` +
      `${controlAttrs(key, "go")}>${words}</button></li>`;
  }

  // The classes the bar's lists hold; every other class stays listed below the
  // bar under its heading.
  const BAR_LIST_CLASSES = {
    red: ["unique_work"],
    amber: ["awaiting_merge", "cleanup_ready"],
  };

  // The bar's pills and the repositories behind: totals are the sums of the
  // repository lines' own counts, so the bar and the lines never disagree.
  function attentionBarModel(document) {
    let red = 0;
    let amber = 0;
    let worktrees = false;
    const behind = [];
    document.repositories.forEach((group) => {
      const signals = repositorySignals(document, group);
      red += signals.red.size;
      amber += signals.amber.size;
      if (signals.worktrees.length > 0) worktrees = true;
      if (signals.behind.length > 0) behind.push(group);
    });
    const has = (classes) => document.attention.some((item) => classes.includes(item.class));
    const pills = [];
    if (red > 0) {
      pills.push({code: "red-branches", list: "red", tone: "red",
        words: wordText("text", "pillLocalOnly", {branches: plural(red, "branch")})});
    } else if (has(BAR_LIST_CLASSES.red)) {
      pills.push({code: "red-changes", list: "red", tone: "red",
        words: wordText("text", "pillChangesOnlyHere")});
    }
    if (amber > 0) {
      pills.push({code: "amber-branches", list: "amber", tone: "amber",
        words: wordText("text", "pillToMerge", {branches: plural(amber, "branch")})});
    }
    if (worktrees) {
      pills.push({code: "amber-worktrees", list: "amber", tone: "amber",
        words: wordText("text", "pillWorktrees")});
    }
    if (behind.length > 0) {
      pills.push({code: "amber-behind", list: "behind", tone: "amber",
        words: wordText("text", "barBehind",
          {repositories: plural(behind.length, "repository")})});
    }
    return {pills, behind};
  }

  function barPillHtml(pill) {
    const key = keyOf("barpill", pill.code);
    return `<button type="button" class="checkouts-bar-pill" data-bar-pill="${pill.code}" ` +
      `data-list="${pill.list}" data-tone="${pill.tone}" aria-expanded="false" ` +
      `${controlAttrs(key, "barpill")}>${pill.words}</button>`;
  }

  function attentionListHtml(name, itemsHtml, label) {
    return `<div class="checkouts-attention-listbox" data-list="${name}" ` +
      `data-key="${text(keyOf("attentionlist", name))}" data-parts hidden>` +
      `<ul class="checkouts-attention-list" aria-label="${text(label)}">${itemsHtml}</ul></div>`;
  }

  function behindItemHtml(group) {
    const key = keyOf("behind", groupKey(group));
    return `<li class="checkouts-attention-item" data-behind="${text(groupKey(group))}" ` +
      `${blockAttrs(key)}><button type="button" class="checkouts-attention-go" ` +
      `${controlAttrs(key, "behind")}>${text(remoteName(group))}</button></li>`;
  }

  function attentionHtml(document) {
    const bar = attentionBarModel(document);
    if (!document.attention.length && !bar.pills.length) return "";
    const parts = [];
    if (bar.pills.length) {
      parts.push('<div class="checkouts-attention-bar" data-parts>' +
        `${bar.pills.map(barPillHtml).join("")}</div>`);
    }
    ["red", "amber"].forEach((name) => {
      const items = document.attention.filter((item) =>
        BAR_LIST_CLASSES[name].includes(item.class));
      if (items.length) {
        parts.push(attentionListHtml(name, items.map(attentionItemHtml).join(""),
          codeWords("attentionClass", BAR_LIST_CLASSES[name][0])));
      }
    });
    if (bar.behind.length) {
      parts.push(attentionListHtml("behind", bar.behind.map(behindItemHtml).join(""),
        wordText("text", "barBehindHeading")));
    }
    const listed = new Set([...BAR_LIST_CLASSES.red, ...BAR_LIST_CLASSES.amber]);
    let current = null;
    document.attention.forEach((item) => {
      if (listed.has(item.class)) return;
      if (item.class !== current) {
        if (current !== null) parts.push("</ul>");
        current = item.class;
        parts.push('<h3 class="checkouts-attention-class" ' +
          `data-class="${text(item.class)}">${text(codeWords("attentionClass", item.class))}</h3>` +
          '<ul class="checkouts-attention-list">');
      }
      parts.push(attentionItemHtml(item));
    });
    if (current !== null) parts.push("</ul>");
    return `<section class="checkouts-attention" data-key="${text(keyOf("attention"))}">` +
      `<h2>${text(codeWords("text", "attentionHeading"))}</h2>${parts.join("")}</section>`;
  }

  function paintAttentionLists() {
    checkoutsBody.querySelectorAll(".checkouts-attention-listbox").forEach((box) => {
      const open = openAttentionLists.has(box.dataset.list);
      if (box.hidden === open) box.hidden = !open;
    });
    checkoutsBody.querySelectorAll(".checkouts-bar-pill").forEach((pill) => {
      setAttributeOnce(pill, "aria-expanded", String(openAttentionLists.has(pill.dataset.list)));
    });
  }

  function toggleAttentionList(pill) {
    const name = pill.dataset.list;
    if (openAttentionLists.has(name)) openAttentionLists.delete(name);
    else openAttentionLists.add(name);
    paintAttentionLists();
  }

  function cloneRowFor(path) {
    return [...checkoutsBody.querySelectorAll("tr.checkouts-clone")]
      .find((row) => row.dataset.clonePath === path) || null;
  }

  // A destination the search hides clears the search first.
  // A destination in a closed repository opens it.
  function revealDestination(element) {
    const group = element.closest(".checkouts-group");
    if (group === null) return;
    if (group.hidden) {
      filter.value = "";
      applyFilter();
    }
    setRepositoryOpen(group, true);
  }

  function focusDestination(element) {
    element.scrollIntoView({block: "nearest"});
    element.focus({preventScroll: true});
  }

  function setAttributeOnce(element, name, value) {
    if (element.getAttribute(name) !== value) element.setAttribute(name, value);
  }

  function paintCloneOpen(row, open) {
    const toggle = row.querySelector(".checkouts-toggle");
    const detail = row.nextElementSibling;
    if (toggle === null || detail === null || !detail.classList.contains("checkouts-detail")) {
      return null;
    }
    setAttributeOnce(toggle, "aria-expanded", String(open));
    if (detail.hidden === open) detail.hidden = !open;
    return detail;
  }

  function paintRepositoryOpen(group, open) {
    const toggle = group.querySelector(".checkouts-line-toggle");
    const body = group.querySelector(".checkouts-group-body");
    if (toggle === null || body === null) return;
    setAttributeOnce(toggle, "aria-expanded", String(open));
    if (body.hidden === open) body.hidden = !open;
  }

  function setRepositoryOpen(group, open) {
    if (group.querySelector(".checkouts-group-body") === null) return;
    if (open) openRepositories.add(group.dataset.checkoutsGroup);
    else openRepositories.delete(group.dataset.checkoutsGroup);
    paintRepositoryOpen(group, open);
  }

  function setCloneOpen(row, open) {
    const detail = paintCloneOpen(row, open);
    if (detail === null) return null;
    if (open) openClones.add(row.dataset.clonePath);
    else openClones.delete(row.dataset.clonePath);
    return detail;
  }

  function foldKeyOf(toggle) {
    const row = toggle.closest("tr.checkouts-clone-branch");
    return JSON.stringify([row.closest("tr.checkouts-detail").dataset.detailFor,
      row.dataset.branch]);
  }

  function setFoldOpen(toggle, open) {
    setAttributeOnce(toggle, "aria-expanded", String(open));
    if (open) openFolds.add(foldKeyOf(toggle));
    else openFolds.delete(foldKeyOf(toggle));
  }

  // A folded row shows only while every fold above it is open.
  function applyFolds(detail) {
    const shown = new Map();
    detail.querySelectorAll("tr.checkouts-clone-branch").forEach((row) => {
      const parent = row.dataset.parent;
      let visible = true;
      if (parent !== undefined) {
        const holder = shown.get(parent);
        const toggle = detail.querySelector(
          `tr.checkouts-clone-branch[data-branch="${CSS.escape(parent)}"] .checkouts-fold-toggle`);
        visible = holder !== false && toggle !== null &&
          toggle.getAttribute("aria-expanded") === "true";
      }
      shown.set(row.dataset.branch, visible);
      if (row.hidden === visible) row.hidden = !visible;
    });
  }

  // The item a control names by key, so a refresh that moves items never sends
  // a press to the wrong destination.
  function goToAttention(key) {
    if (checkoutsOutcome.state !== "ready") return;
    const item = checkoutsOutcome.envelope.checkouts.attention
      .find((candidate) => attentionKey(candidate) === key);
    if (item === undefined) return;
    const kind = attentionKind(item);
    if (kind === "package-branch") {
      const group = [...checkoutsBody.querySelectorAll(".checkouts-group")]
        .find((section) => section.dataset.checkoutsGroup === item.repository);
      if (group === undefined) return;
      revealDestination(group);
      const row = [...group.querySelectorAll("table.checkouts-package-branches tr[data-branch]")]
        .find((candidate) => candidate.dataset.branch === item.branch);
      focusDestination(row === undefined ? group.querySelector(".checkouts-line-toggle") : row);
      return;
    }
    const cloneRow = cloneRowFor(item.clone);
    if (cloneRow === null) return;
    revealDestination(cloneRow);
    if (kind === "worktree") {
      const nested = item.worktree === item.clone ? cloneRow
        : [...checkoutsBody.querySelectorAll("tr.checkouts-worktree")]
          .find((row) => row.dataset.worktreePath === item.worktree) || cloneRow;
      focusDestination(nested);
      return;
    }
    const toggle = cloneRow.querySelector(".checkouts-toggle");
    if (kind === "branch" && toggle !== null) {
      const detail = setCloneOpen(cloneRow, true);
      const row = [...detail.querySelectorAll("tr.checkouts-clone-branch")]
        .find((candidate) => candidate.dataset.branch === item.branch);
      if (row !== undefined) {
        // Every fold above the branch opens so its row is shown.
        let parent = row.dataset.parent;
        while (parent !== undefined) {
          const above = detail.querySelector(
            `tr.checkouts-clone-branch[data-branch="${CSS.escape(parent)}"]`);
          setFoldOpen(above.querySelector(".checkouts-fold-toggle"), true);
          parent = above.dataset.parent;
        }
        applyFolds(detail);
        focusDestination(row);
        return;
      }
    }
    focusDestination(toggle === null ? cloneRow : toggle);
  }

  // A line pill resolves its destination against the document current at the
  // press, so a refresh that changed the first item sends the same pill to the
  // new one; a pill whose signal the refresh removed does nothing.
  const PILL_DESTINATIONS = {
    "red-branches": "red",
    "red-changes": "red",
    "amber-branches": "amber",
    "amber-worktrees": "worktrees",
    "amber-behind": "behind",
  };

  function goToPill(pill) {
    if (checkoutsOutcome.state !== "ready" || !checkoutsBody.contains(pill)) return;
    const section = pill.closest(".checkouts-group");
    const name = PILL_DESTINATIONS[pill.getAttribute("data-pill")];
    if (section === null || name === undefined) return;
    const current = checkoutsOutcome.envelope.checkouts;
    const group = current.repositories.find((candidate) =>
      groupKey(candidate) === section.dataset.checkoutsGroup);
    if (group === undefined) return;
    const destination = repositorySignals(current, group).destinations[name];
    if (destination === null || destination === undefined) return;
    if (name !== "behind") {
      goToAttention(destination);
      return;
    }
    focusBehindClone(destination);
  }

  function focusBehindClone(path) {
    const row = cloneRowFor(path);
    if (row === null) return;
    revealDestination(row);
    focusDestination(row);
  }

  // A behind-list entry resolves its repository's first behind clone against
  // the document current at the press.
  function goToBehind(key) {
    if (checkoutsOutcome.state !== "ready") return;
    const current = checkoutsOutcome.envelope.checkouts;
    const group = current.repositories.find((candidate) =>
      keyOf("behind", groupKey(candidate)) === key);
    if (group === undefined) return;
    const destination = repositorySignals(current, group).destinations.behind;
    if (destination !== null && destination !== undefined) focusBehindClone(destination);
  }

  function checkoutsGroupsHtml(document) {
    const quiet = document.repositories.filter((group) =>
      isQuietRepository(document, group));
    const shown = hideQuietCheckouts
      ? document.repositories.filter((group) => !isQuietRepository(document, group))
      : document.repositories;
    return checkoutSetupHtml(document) + attentionHtml(document) +
      shown.map((group) => groupHtml(document, group)).join("") +
      (hideQuietCheckouts && quiet.length ? quietLineHtml(document, quiet) : "");
  }

  // ---------------------------------------------------------------------
  // In-place refresh: every render builds the whole view's markup and replaces
  // only the blocks whose markup changed
  // ---------------------------------------------------------------------

  // Attributes the reader's own actions or the search own; a refresh never
  // copies them from the new markup onto a block that stays.
  const STATE_ATTRIBUTES = new Set(["hidden", "open", "aria-expanded"]);

  function isBlock(element) {
    if (element.hasAttribute("data-parts")) return false;
    return element.hasAttribute("data-block") || element.querySelector("[data-block]") === null;
  }

  // A child's identity among its siblings: its key, else its tag and class.
  // A repeated identity is told apart by its place among the repeats.
  function childIdentities(parent) {
    const seen = new Map();
    return [...parent.children].map((child) => {
      const base = child.hasAttribute("data-pill") || child.hasAttribute("data-bar-pill")
        ? `${child.getAttribute("data-key")}|pill`
        : child.hasAttribute("data-key") && !child.hasAttribute("data-control")
        ? child.getAttribute("data-key")
        : `~${child.tagName}.${child.getAttribute("class") || ""}`;
      const count = seen.get(base) || 0;
      seen.set(base, count + 1);
      return {element: child, identity: `${base}#${count}`};
    });
  }

  // What a block was last built from, so an unchanged block is left alone.
  function stampBlock(element, markup) {
    element.nyxMarkup = markup;
    if (isBlock(element)) return;
    [...element.children].forEach((child) => stampBlock(child, child.outerHTML));
  }

  // A block that enters the view takes the state the reader left it in.
  function adoptBlock(element) {
    stampBlock(element, element.outerHTML);
  }

  function syncAttributes(live, fresh) {
    [...fresh.attributes].forEach((attribute) => {
      if (!STATE_ATTRIBUTES.has(attribute.name)) {
        setAttributeOnce(live, attribute.name, attribute.value);
      }
    });
    [...live.attributes].forEach((attribute) => {
      if (!STATE_ATTRIBUTES.has(attribute.name) && !fresh.hasAttribute(attribute.name)) {
        live.removeAttribute(attribute.name);
      }
    });
  }

  function reconcileChildren(live, fresh) {
    const liveChildren = new Map(childIdentities(live).map((item) => [item.identity, item.element]));
    const freshChildren = childIdentities(fresh);
    const keep = new Set(freshChildren.map((item) => item.identity));
    liveChildren.forEach((element, identity) => {
      if (!keep.has(identity)) element.remove();
    });
    let cursor = live.firstElementChild;
    freshChildren.forEach(({element, identity}) => {
      const existing = liveChildren.get(identity);
      if (existing === undefined) {
        live.insertBefore(element, cursor);
        adoptBlock(element);
        return;
      }
      if (existing === cursor) cursor = cursor.nextElementSibling;
      else live.insertBefore(existing, cursor);
      const markup = element.outerHTML;
      if (existing.nyxMarkup === markup) return;
      // The control the reader is on keeps its element, so its words and
      // attributes change under focus instead of the focus being replaced.
      if (existing === document.activeElement && element.hasAttribute("data-control") &&
        isBlock(element)) {
        syncAttributes(existing, element);
        if (existing.innerHTML !== element.innerHTML) existing.innerHTML = element.innerHTML;
        existing.nyxMarkup = markup;
        return;
      }
      if (isBlock(element)) {
        existing.replaceWith(element);
        adoptBlock(element);
        return;
      }
      syncAttributes(existing, element);
      reconcileChildren(existing, element);
      existing.nyxMarkup = markup;
    });
  }

  // The reader's opened rows and folds are kept only while the document still
  // has them; a failed outcome keeps them all for the ready one that follows.
  function pruneCheckoutsState(fresh) {
    const clones = new Set([...fresh.querySelectorAll("tr.checkouts-clone")]
      .filter((row) => row.querySelector(".checkouts-toggle") !== null)
      .map((row) => row.dataset.clonePath));
    openClones.forEach((path) => {
      if (!clones.has(path)) openClones.delete(path);
    });
    const repositories = new Set([...fresh.querySelectorAll(".checkouts-group")]
      .map((group) => group.dataset.checkoutsGroup));
    openRepositories.forEach((key) => {
      if (!repositories.has(key)) openRepositories.delete(key);
    });
    const lists = new Set([...fresh.querySelectorAll(".checkouts-bar-pill")]
      .map((pill) => pill.dataset.list));
    openAttentionLists.forEach((name) => {
      if (!lists.has(name)) openAttentionLists.delete(name);
    });
    const folds = new Set([...fresh.querySelectorAll(".checkouts-fold-toggle")]
      .map((toggle) => foldKeyOf(toggle)));
    openFolds.forEach((key) => {
      if (!folds.has(key)) openFolds.delete(key);
    });
  }

  function applyCheckoutsState() {
    paintAttentionLists();
    checkoutsBody.querySelectorAll(".checkouts-group").forEach((group) => {
      paintRepositoryOpen(group, openRepositories.has(group.dataset.checkoutsGroup));
    });
    checkoutsBody.querySelectorAll("tr.checkouts-clone").forEach((row) => {
      paintCloneOpen(row, openClones.has(row.dataset.clonePath));
    });
    checkoutsBody.querySelectorAll("tr.checkouts-detail").forEach((detail) => {
      detail.querySelectorAll(".checkouts-fold-toggle").forEach((toggle) => {
        setAttributeOnce(toggle, "aria-expanded", String(openFolds.has(foldKeyOf(toggle))));
      });
      applyFolds(detail);
    });
  }

  function findByKey(root, key, control) {
    return [...root.querySelectorAll("[data-key]")].find((element) =>
      element.getAttribute("data-key") === key &&
      (control === null ? !element.hasAttribute("data-control")
        : element.getAttribute("data-control") === control)) || null;
  }

  // Where focus stands before a render, and the controls it would move to if
  // its own block goes: the toggles of the rows after it in its group.
  function captureCheckoutsFocus() {
    const active = document.activeElement;
    if (active === null || active === document.body || !checkoutsBody.contains(active) ||
      !active.hasAttribute("data-key")) {
      return null;
    }
    const group = active.closest(".checkouts-group");
    const next = group === null ? [] : [...group.querySelectorAll("button.checkouts-toggle")]
      .filter((toggle) => toggle !== active && toggle.closest(".checkouts-group-body").hidden === false &&
        Boolean(active.compareDocumentPosition(toggle) & Node.DOCUMENT_POSITION_FOLLOWING))
      .map((toggle) => ({key: toggle.getAttribute("data-key"),
        control: toggle.getAttribute("data-control")}));
    return {
      element: active,
      key: active.getAttribute("data-key"),
      control: active.getAttribute("data-control"),
      group: group === null ? null : group.getAttribute("data-key"),
      next,
    };
  }

  // The control it was on, else its block, else the next row's toggle in its
  // group, else the repository line's toggle, else the view's heading.
  function restoreCheckoutsFocus(focus) {
    if (focus === null || document.activeElement === focus.element) return;
    let target = findByKey(checkoutsBody, focus.key, focus.control);
    if (target === null && focus.control !== null) {
      target = findByKey(checkoutsBody, focus.key, null);
    }
    for (let index = 0; target === null && index < focus.next.length; index += 1) {
      target = findByKey(checkoutsBody, focus.next[index].key, focus.next[index].control);
    }
    if (target === null && focus.group !== null) {
      const group = findByKey(checkoutsBody, focus.group, null);
      target = group === null ? null : group.querySelector(".checkouts-line-toggle");
    }
    if (target === null) target = checkoutsHeading;
    target.focus({preventScroll: true});
  }

  function renderCheckouts() {
    renderCheckoutsStatusLine();
    const fresh = document.createElement("template");
    fresh.innerHTML = checkoutsPanelHtml() +
      (checkoutsOutcome.state === "ready"
        ? checkoutsGroupsHtml(checkoutsOutcome.envelope.checkouts) : "");
    if (checkoutsOutcome.state === "ready") pruneCheckoutsState(fresh.content);
    const focus = captureCheckoutsFocus();
    reconcileChildren(checkoutsBody, fresh.content);
    applyCheckoutsState();
    applyFilter();
    // The scroll position stays because the view takes no part in scroll
    // anchoring (style.css) and focus moves without scrolling.
    if (shownView === VIEW_CHECKOUTS) restoreCheckoutsFocus(focus);
  }

  // ---------------------------------------------------------------------
  // The Deploy keys view: the served read outcome, its states and edge table
  // ---------------------------------------------------------------------

  // The table columns, in the order the file's edges read.
  const KEY_GRAPH_COLUMNS = [
    "Repository read", "Read by", "Key title", "Access", "Added",
    "Last used (as of collection)", "Reader known from", "Secret in",
  ];

  // A timestamp rendered as the local date the rest of the page shows.
  function keyGraphDateHtml(value) {
    const date = utcDate(value);
    if (date === null) return text(String(value));
    return `<time datetime="${text(String(value))}">${text(localDateKey(date))}</time>`;
  }

  // Every age the view shows carries its timestamp, so an in-place refresh
  // recomputes it against the page's current time without touching its cell.
  function keyGraphAgeHtml(value) {
    return `<span class="key-graph-age" data-key-graph-age ` +
      `data-key-graph-age-at="${text(String(value))}">` +
      `${text(ageWords(value, Date.now()))}</span>`;
  }

  function keyGraphMomentHtml(value) {
    return `${keyGraphDateHtml(value)} (${keyGraphAgeHtml(value)} ago)`;
  }

  function keyGraphCollectedHtml(graphDoc) {
    const collectedAt = graphDoc.graph.collected_at;
    return `<p class="key-graph-collected">Collected ${keyGraphDateHtml(collectedAt)}, ` +
      `${keyGraphAgeHtml(collectedAt)} ago</p>`;
  }

  // The reader basis wording: the served code stays stable, this is its text.
  function keyGraphBasisWords(basis) {
    if (basis === null) return "Unknown";
    if (basis === "title+secret") return "title and secret";
    if (basis === "secret") return "secret";
    return String(basis);
  }

  // The title may be empty, so its cell keeps the empty string instead of
  // turning it into the page's unknown placeholder.
  function keyGraphCellText(value) {
    if (value === null || value === undefined || value === "") return "";
    return text(String(value));
  }

  function keyGraphRowHtml(edge) {
    const source = text(edge.source);
    const target = text(edge.target);
    const pairAttrs = ` data-key-graph-source="${source}" data-key-graph-target="${target}"`;
    if (edge.kind === "secret_only") {
      return `<tr class="key-graph-row" data-key-graph-kind="secret_only"${pairAttrs}>` +
        `<td>${source}</td><td>${target}</td>` +
        `<td><span class="key-graph-secret-only">Secret with no matching key</span> ` +
        `<span class="key-graph-key">${text(edge.key)}</span></td>` +
        `<td>${dashHtml()}</td><td>${dashHtml()}</td><td>${dashHtml()}</td>` +
        `<td>${dashHtml()}</td><td>${dashHtml()}</td></tr>`;
    }
    const readOnly = edge.read_only;
    return `<tr class="key-graph-row" data-key-graph-kind="key"${pairAttrs}>` +
      `<td>${source}</td><td>${target}</td>` +
      `<td>${keyGraphCellText(edge.title)}</td>` +
      `<td><span class="key-graph-access" data-access="${readOnly ? "read" : "write"}">` +
      `${readOnly ? "Read only" : "Read and write"}</span></td>` +
      `<td>${keyGraphMomentHtml(edge.created_at)}</td>` +
      `<td>${edge.last_used === null ? "Never" : keyGraphMomentHtml(edge.last_used)}</td>` +
      `<td>${text(keyGraphBasisWords(edge.reader_basis))}</td>` +
      `<td>${edge.secret_stores.length === 0 ? dashHtml() : text(edge.secret_stores.join(", "))}</td>` +
      `</tr>`;
  }

  function keyGraphTableHtml(graphDoc) {
    const head = KEY_GRAPH_COLUMNS.map((column) =>
      `<th scope="col" role="columnheader">${text(column)}</th>`).join("");
    const rows = graphDoc.edges.map((edge) => keyGraphRowHtml(edge)).join("");
    return `<table class="key-graph-table" role="table">` +
      `<thead role="rowgroup"><tr role="row">${head}</tr></thead>` +
      `<tbody role="rowgroup">${rows}</tbody></table>`;
  }

  function keyGraphReadyHtml(graphDoc) {
    if (graphDoc.edges.length === 0) {
      const collectedAt = graphDoc.graph.collected_at;
      return keyGraphCollectedHtml(graphDoc) +
        `<section class="key-graph-panel key-graph-state">` +
        `<h2>No deploy keys or secrets</h2>` +
        `<p>There are no deploy keys or secrets in this file as of the collection of ` +
        `${keyGraphDateHtml(collectedAt)}.</p></section>`;
    }
    return keyGraphCollectedHtml(graphDoc) +
      `<section class="key-graph-panel key-graph-drawing-panel">` +
      `<div class="key-graph-drawing" data-key-graph-drawing></div></section>` +
      `<section class="key-graph-panel key-graph-table-panel">` +
      `${keyGraphTableHtml(graphDoc)}</section>`;
  }

  // The deterministic drawing geometry.  Every box has one width and grows in
  // height to show its whole id, wrapped onto lines.  A connector between
  // neighbouring columns stays in the gap between them; every other connector
  // leaves its box sideways onto a vertical track of its own in a column gap
  // and a horizontal lane of its own above (return arcs) or below
  // (column-skipping connectors) every box.  No connector therefore crosses a
  // box it does not join, and no two connectors share a stretch of line.
  const KEY_GRAPH_NODE_WIDTH = 220;
  const KEY_GRAPH_NODE_MIN_HEIGHT = 46;
  const KEY_GRAPH_LABEL_PAD = 12;
  const KEY_GRAPH_LINE_HEIGHT = 16;
  const KEY_GRAPH_LINE_UNITS = 24;
  const KEY_GRAPH_PORT_GAP = 16;
  const KEY_GRAPH_COLUMN_GAP = 140;
  const KEY_GRAPH_ROW_GAP = 64;
  const KEY_GRAPH_PADDING = 24;
  const KEY_GRAPH_TRACK_GAP = 12;
  const KEY_GRAPH_TRACK_MARGIN = 18;
  const KEY_GRAPH_LANE_GAP = 12;
  const KEY_GRAPH_LANE_MARGIN = 18;
  const KEY_GRAPH_LOOP_HEIGHT = 34;
  const KEY_GRAPH_CORNER = 6;
  const KEY_GRAPH_BREAK_AFTER = new Set(["/", "-", "_", ":", ".", "@", " "]);
  const KEY_GRAPH_ARROW_COLOURS = ["rail", "warning", "muted"];

  function keyGraphSvgElement(name, attributes) {
    const element = document.createElementNS(SVG_NS, name);
    Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, String(value)));
    return element;
  }

  function keyGraphPairKey(source, target) {
    return JSON.stringify([source, target]);
  }

  // One connector per ordered pair: the colour and style come from the key
  // edges of the pair alone, so parallel keys collapse into one line.
  function keyGraphPairModels(graphDoc) {
    const pairs = new Map();
    graphDoc.edges.forEach((edge) => {
      const key = keyGraphPairKey(edge.source, edge.target);
      let pair = pairs.get(key);
      if (pair === undefined) {
        pair = {source: edge.source, target: edge.target, keyEdges: 0, writable: false};
        pairs.set(key, pair);
      }
      if (edge.kind !== "key") return;
      pair.keyEdges += 1;
      if (!edge.read_only) pair.writable = true;
    });
    return [...pairs.values()].sort((first, second) =>
      scalarCompare(first.source, second.source) || scalarCompare(first.target, second.target));
  }

  // The cycle-closing pairs of a depth-first search rooted in sorted-id order,
  // whose outgoing edges are also walked in sorted-id order.  Self-loops are
  // drawn as loops rather than return arcs.
  function keyGraphBackPairs(graphDoc, sortedIds) {
    const outgoing = new Map(sortedIds.map((id) => [id, new Set()]));
    graphDoc.edges.forEach((edge) => {
      if (edge.source !== edge.target) outgoing.get(edge.source).add(edge.target);
    });
    const neighbours = new Map();
    sortedIds.forEach((id) => neighbours.set(id, [...outgoing.get(id)].sort(scalarCompare)));
    const state = new Map();
    const back = new Set();
    sortedIds.forEach((root) => {
      if (state.has(root)) return;
      state.set(root, 1);
      const stack = [[root, 0]];
      while (stack.length > 0) {
        const frame = stack[stack.length - 1];
        const targets = neighbours.get(frame[0]);
        if (frame[1] >= targets.length) {
          state.set(frame[0], 2);
          stack.pop();
          continue;
        }
        const target = targets[frame[1]];
        frame[1] += 1;
        if (state.get(target) === 1) {
          back.add(keyGraphPairKey(frame[0], target));
        } else if (!state.has(target)) {
          state.set(target, 1);
          stack.push([target, 0]);
        }
      }
    });
    return back;
  }

  // Each node's column is the longest path from the nodes no incoming edge
  // reaches once the cycle-closing pairs are removed.  Every column keeps its
  // nodes in sorted-id order.
  function keyGraphColumns(graphDoc, pairs, backPairs, sortedIds) {
    const incoming = new Map(sortedIds.map((id) => [id, 0]));
    const forward = new Map(sortedIds.map((id) => [id, []]));
    pairs.forEach((pair) => {
      if (pair.source === pair.target ||
          backPairs.has(keyGraphPairKey(pair.source, pair.target))) return;
      forward.get(pair.source).push(pair.target);
      incoming.set(pair.target, incoming.get(pair.target) + 1);
    });
    const depth = new Map(sortedIds.map((id) => [id, 0]));
    const queue = sortedIds.filter((id) => incoming.get(id) === 0);
    for (let cursor = 0; cursor < queue.length; cursor += 1) {
      const id = queue[cursor];
      forward.get(id).forEach((target) => {
        depth.set(target, Math.max(depth.get(target), depth.get(id) + 1));
        incoming.set(target, incoming.get(target) - 1);
        if (incoming.get(target) === 0) queue.push(target);
      });
    }
    return depth;
  }

  function keyGraphPoint(point) {
    return `${Math.round(point[0] * 10) / 10} ${Math.round(point[1] * 10) / 10}`;
  }

  // A label character takes one unit of the monospace face and a wide (East
  // Asian or pictographic) one two, so a line of KEY_GRAPH_LINE_UNITS units
  // fits inside the box.  A line prefers to end after a separator in its
  // second half; the lines together hold the whole id.
  function keyGraphCharacterUnits(character) {
    return character.codePointAt(0) >= 0x1100 ? 2 : 1;
  }

  function keyGraphLabelLines(id) {
    const characters = [...id];
    const lines = [];
    let start = 0;
    while (start < characters.length) {
      let end = start;
      let units = 0;
      while (end < characters.length &&
          units + keyGraphCharacterUnits(characters[end]) <= KEY_GRAPH_LINE_UNITS) {
        units += keyGraphCharacterUnits(characters[end]);
        end += 1;
      }
      if (end < characters.length) {
        for (let index = end - 1; index > start + (end - start) / 2; index -= 1) {
          if (KEY_GRAPH_BREAK_AFTER.has(characters[index])) {
            end = index + 1;
            break;
          }
        }
      }
      lines.push(characters.slice(start, end).join(""));
      start = end;
    }
    return lines.length > 0 ? lines : [""];
  }

  // The gap path of a double line ends just short of the arrow so the marker
  // stays visible, as the mock-up's double line does.
  function keyGraphShortenedEnd(control, end) {
    const dx = end[0] - control[0];
    const dy = end[1] - control[1];
    const length = Math.hypot(dx, dy);
    if (length <= 12) return end;
    return [end[0] - (dx / length) * 12, end[1] - (dy / length) * 12];
  }

  // A curve is one cubic segment; a routed line is a polyline whose corners
  // are rounded.  `trimEnd` stops the line short of its arrow.
  function keyGraphRoutePath(route, trimEnd) {
    const points = route.points.slice();
    const last = points.length - 1;
    if (trimEnd) points[last] = keyGraphShortenedEnd(points[last - 1], points[last]);
    if (route.curve) {
      return `M${keyGraphPoint(points[0])}C${keyGraphPoint(points[1])},` +
        `${keyGraphPoint(points[2])},${keyGraphPoint(points[3])}`;
    }
    let path = `M${keyGraphPoint(points[0])}`;
    for (let index = 1; index < last; index += 1) {
      const previous = points[index - 1];
      const corner = points[index];
      const next = points[index + 1];
      const fullNext = route.points[index + 1];
      const before = Math.hypot(corner[0] - previous[0], corner[1] - previous[1]);
      const after = Math.hypot(next[0] - corner[0], next[1] - corner[1]);
      const fullAfter = Math.hypot(fullNext[0] - corner[0], fullNext[1] - corner[1]);
      const radius = Math.min(KEY_GRAPH_CORNER, before / 2, fullAfter / 2, after);
      if (radius <= 0) {
        path += `L${keyGraphPoint(corner)}`;
        continue;
      }
      const into = [
        corner[0] - ((corner[0] - previous[0]) / before) * radius,
        corner[1] - ((corner[1] - previous[1]) / before) * radius,
      ];
      const out = [
        corner[0] + ((next[0] - corner[0]) / after) * radius,
        corner[1] + ((next[1] - corner[1]) / after) * radius,
      ];
      path += `L${keyGraphPoint(into)}Q${keyGraphPoint(corner)},${keyGraphPoint(out)}`;
    }
    return `${path}L${keyGraphPoint(points[last])}`;
  }

  function keyGraphLegendLine(colour, style, double) {
    const swatch = keyGraphSvgElement("svg", {
      class: "key-graph-legend-swatch",
      viewBox: "0 0 44 16",
      "aria-hidden": "true",
      "data-key-graph-colour": colour,
      "data-key-graph-style": style,
    });
    swatch.append(keyGraphSvgElement("path", {
      class: "key-graph-legend-line",
      d: "M0 8H44",
    }));
    if (double) {
      swatch.append(keyGraphSvgElement("path", {
        class: "key-graph-legend-gap",
        d: "M0 8H44",
      }));
    }
    return swatch;
  }

  function keyGraphLegendBox(kind) {
    const swatch = keyGraphSvgElement("svg", {
      class: "key-graph-legend-swatch",
      viewBox: "0 0 44 16",
      "aria-hidden": "true",
    });
    swatch.append(keyGraphSvgElement("rect", {
      class: "key-graph-legend-box",
      "data-key-graph-kind": kind,
      x: 2,
      y: 1,
      width: 40,
      height: 14,
      rx: 3,
    }));
    return swatch;
  }

  function keyGraphLegend() {
    const legend = document.createElement("aside");
    legend.className = "key-graph-legend";
    const addHeading = (label) => {
      const heading = document.createElement("h3");
      heading.append(document.createTextNode(label));
      legend.append(heading);
    };
    const addEntry = (swatch, label) => {
      const row = document.createElement("div");
      row.className = "key-graph-legend-entry";
      row.append(swatch, document.createTextNode(label));
      legend.append(row);
    };
    addHeading("Colour: access");
    addEntry(keyGraphLegendLine("rail", "solid", false), "Read only");
    addEntry(keyGraphLegendLine("warning", "solid", false), "Read and write");
    addEntry(keyGraphLegendLine("muted", "dashed", false), "Secret with no key");
    addHeading("Line style: keys");
    addEntry(keyGraphLegendLine("rail", "solid", false), "Solid: one key");
    addEntry(keyGraphLegendLine("rail", "double", true), "Double: two or more");
    addEntry(keyGraphLegendLine("muted", "dashed", false), "Dashed: no key");
    addHeading("Boxes");
    addEntry(keyGraphLegendBox("repository"), "Repository");
    addEntry(keyGraphLegendBox("unknown"), "Not identified");
    addHeading("Arrows");
    const arrows = document.createElement("p");
    arrows.append(document.createTextNode(
      "Point from the repository that is read to the one that reads it."));
    legend.append(arrows);
    return legend;
  }

  // The graph is built with DOM nodes and text nodes, so every file value is
  // text and its escaped form is never parsed as markup.  The table is its
  // text form, which is why the SVG is hidden from assistive technology.
  function drawKeyGraph(graphDoc) {
    const container = keyGraphBody.querySelector("[data-key-graph-drawing]");
    if (container === null) return;
    const sortedIds = graphDoc.nodes.map((node) => node.id).sort(scalarCompare);
    const nodesById = new Map(graphDoc.nodes.map((node) => [node.id, node]));
    const pairs = keyGraphPairModels(graphDoc);
    const backPairs = keyGraphBackPairs(graphDoc, sortedIds);
    const depth = keyGraphColumns(graphDoc, pairs, backPairs, sortedIds);
    const columns = [];
    const rows = new Map();
    sortedIds.forEach((id) => {
      const column = depth.get(id);
      while (columns.length <= column) columns.push([]);
      rows.set(id, columns[column].length);
      columns[column].push(id);
    });

    // A forward pair between neighbouring columns is a curve; a return arc
    // or a column-skipping pair is routed round the boxes on its own lane.
    const connectors = pairs.map((pair) => {
      const back = backPairs.has(keyGraphPairKey(pair.source, pair.target));
      const span = depth.get(pair.target) - depth.get(pair.source);
      let route = back ? "return" : span === 1 ? "curve" : "skip";
      if (pair.source === pair.target) route = "loop";
      return {
        source: pair.source,
        target: pair.target,
        colour: pair.writable ? "warning" : pair.keyEdges > 0 ? "rail" : "muted",
        style: pair.keyEdges === 0 ? "dashed" : pair.keyEdges === 1 ? "solid" : "double",
        shape: route === "loop" ? "loop" : route === "return" ? "return" : "forward",
        route,
      };
    });
    const spanOf = (connector) =>
      Math.abs(depth.get(connector.target) - depth.get(connector.source));
    // Shorter spans take the lanes nearest the boxes, so wider lanes nest
    // around them; the sort is stable, so equal spans keep pair order.
    const laned = (route) => connectors
      .filter((connector) => connector.route === route)
      .sort((first, second) => spanOf(first) - spanOf(second));
    const returns = laned("return");
    const skips = laned("skip");
    returns.forEach((connector, lane) => { connector.lane = lane; });
    skips.forEach((connector, lane) => { connector.lane = lane; });

    const sides = new Map(sortedIds.map((id) => [id, {out: [], in: []}]));
    connectors.forEach((connector) => {
      if (connector.route === "loop") return;
      sides.get(connector.source).out.push(connector);
      sides.get(connector.target).in.push(connector);
    });
    const labels = new Map(sortedIds.map((id) => [id, keyGraphLabelLines(id)]));
    const heights = new Map(sortedIds.map((id) => {
      const side = sides.get(id);
      return [id, Math.max(
        KEY_GRAPH_NODE_MIN_HEIGHT,
        labels.get(id).length * KEY_GRAPH_LINE_HEIGHT + 2 * KEY_GRAPH_LABEL_PAD,
        (Math.max(side.out.length, side.in.length) + 1) * KEY_GRAPH_PORT_GAP,
      )];
    }));

    const leaving = columns.map(() => 0);
    const entering = columns.map(() => 0);
    [...returns, ...skips].forEach((connector) => {
      leaving[depth.get(connector.source)] += 1;
      entering[depth.get(connector.target)] += 1;
    });
    const trackSpan = (count) =>
      count > 0 ? KEY_GRAPH_TRACK_MARGIN + (count - 1) * KEY_GRAPH_TRACK_GAP : 0;
    let gap = KEY_GRAPH_COLUMN_GAP;
    for (let column = 0; column + 1 < columns.length; column += 1) {
      gap = Math.max(gap, trackSpan(leaving[column]) + trackSpan(entering[column + 1]) +
        2 * KEY_GRAPH_TRACK_MARGIN);
    }
    const columnX = columns.map((ids, column) => KEY_GRAPH_PADDING + trackSpan(entering[0]) +
      column * (KEY_GRAPH_NODE_WIDTH + gap));
    const lastColumn = columns.length - 1;
    const width = columnX[lastColumn] + KEY_GRAPH_NODE_WIDTH + trackSpan(leaving[lastColumn]) +
      KEY_GRAPH_PADDING;

    const topLoop = connectors.some((connector) =>
      connector.route === "loop" && rows.get(connector.source) === 0);
    const boxesTop = KEY_GRAPH_PADDING +
      (returns.length > 0 ? (returns.length - 1) * KEY_GRAPH_LANE_GAP + KEY_GRAPH_LANE_MARGIN : 0) +
      (topLoop ? KEY_GRAPH_LOOP_HEIGHT : 0);
    const positions = new Map();
    let boxesBottom = boxesTop;
    columns.forEach((ids, column) => {
      let y = boxesTop;
      ids.forEach((id) => {
        positions.set(id, {x: columnX[column], y, height: heights.get(id)});
        boxesBottom = Math.max(boxesBottom, y + heights.get(id));
        y += heights.get(id) + KEY_GRAPH_ROW_GAP;
      });
    });
    const height = boxesBottom + KEY_GRAPH_PADDING +
      (skips.length > 0 ? KEY_GRAPH_LANE_MARGIN + (skips.length - 1) * KEY_GRAPH_LANE_GAP : 0);
    const laneY = (connector) => (connector.route === "return"
      ? KEY_GRAPH_PADDING + (returns.length - 1 - connector.lane) * KEY_GRAPH_LANE_GAP
      : boxesBottom + KEY_GRAPH_LANE_MARGIN + connector.lane * KEY_GRAPH_LANE_GAP);

    // Each connector has its own port on a box side: return arcs at the top,
    // curves in the order of the boxes they join, skipping lines at the bottom.
    const centreY = (id) => positions.get(id).y + positions.get(id).height / 2;
    const routeRank = {return: 0, curve: 1, skip: 2};
    const sideOrder = (other) => (first, second) =>
      routeRank[first.route] - routeRank[second.route] ||
      (first.route === "curve"
        ? centreY(other(first)) - centreY(other(second))
        : first.lane - second.lane);
    sortedIds.forEach((id) => {
      const side = sides.get(id);
      const box = positions.get(id);
      side.out.sort(sideOrder((connector) => connector.target));
      side.in.sort(sideOrder((connector) => connector.source));
      side.out.forEach((connector, index) => {
        connector.startY = box.y + (box.height * (index + 1)) / (side.out.length + 1);
      });
      side.in.forEach((connector, index) => {
        connector.endY = box.y + (box.height * (index + 1)) / (side.in.length + 1);
      });
    });
    // Each routed connector has its own vertical track in the gap beside its
    // source and beside its target; the tracks nearest a box serve its
    // highest return arcs and its lowest skipping lines, so the short
    // horizontal runs onto the tracks do not cross other tracks.
    const routed = [...returns, ...skips];
    const byStart = (direction) => (first, second) => direction * (first.startY - second.startY);
    const byEnd = (direction) => (first, second) => direction * (first.endY - second.endY);
    columns.forEach((ids, column) => {
      const from = (route) => routed.filter((connector) =>
        connector.route === route && depth.get(connector.source) === column);
      const into = (route) => routed.filter((connector) =>
        connector.route === route && depth.get(connector.target) === column);
      [...from("return").sort(byStart(1)), ...from("skip").sort(byStart(-1))]
        .forEach((connector, index) => {
          connector.leaveX = columnX[column] + KEY_GRAPH_NODE_WIDTH + KEY_GRAPH_TRACK_MARGIN +
            index * KEY_GRAPH_TRACK_GAP;
        });
      [...into("return").sort(byEnd(1)), ...into("skip").sort(byEnd(-1))]
        .forEach((connector, index) => {
          connector.enterX = columnX[column] - KEY_GRAPH_TRACK_MARGIN -
            index * KEY_GRAPH_TRACK_GAP;
        });
    });

    const svg = keyGraphSvgElement("svg", {
      class: "key-graph-svg",
      "aria-hidden": "true",
      width,
      height,
      viewBox: `0 0 ${width} ${height}`,
    });
    const defs = keyGraphSvgElement("defs", {});
    KEY_GRAPH_ARROW_COLOURS.forEach((colour) => {
      const marker = keyGraphSvgElement("marker", {
        id: `key-graph-arrow-${colour}`,
        viewBox: "0 0 10 10",
        refX: 9,
        refY: 5,
        markerUnits: "userSpaceOnUse",
        markerWidth: 11,
        markerHeight: 11,
        orient: "auto",
      });
      marker.append(keyGraphSvgElement("path", {
        class: `key-graph-arrow key-graph-arrow-${colour}`,
        d: "M0 0L10 5L0 10z",
      }));
      defs.append(marker);
    });
    svg.append(defs);
    connectors.forEach((connector) => {
      const source = positions.get(connector.source);
      const target = positions.get(connector.target);
      const right = source.x + KEY_GRAPH_NODE_WIDTH;
      let route;
      if (connector.route === "loop") {
        const top = source.y;
        route = {curve: true, points: [
          [right - 56, top],
          [right - 56, top - KEY_GRAPH_LOOP_HEIGHT],
          [right - 14, top - KEY_GRAPH_LOOP_HEIGHT],
          [right - 14, top],
        ]};
      } else if (connector.route === "curve") {
        const reach = (target.x - right) / 2;
        route = {curve: true, points: [
          [right, connector.startY],
          [right + reach, connector.startY],
          [target.x - reach, connector.endY],
          [target.x, connector.endY],
        ]};
      } else {
        const lane = laneY(connector);
        route = {curve: false, points: [
          [right, connector.startY],
          [connector.leaveX, connector.startY],
          [connector.leaveX, lane],
          [connector.enterX, lane],
          [connector.enterX, connector.endY],
          [target.x, connector.endY],
        ]};
      }
      const group = keyGraphSvgElement("g", {
        class: "key-graph-edge",
        "data-key-graph-source": connector.source,
        "data-key-graph-target": connector.target,
        "data-key-graph-colour": connector.colour,
        "data-key-graph-style": connector.style,
        "data-key-graph-shape": connector.shape,
      });
      group.append(keyGraphSvgElement("path", {
        class: "key-graph-edge-line",
        d: keyGraphRoutePath(route, false),
        "marker-end": `url(#key-graph-arrow-${connector.colour})`,
      }));
      if (connector.style === "double") {
        group.append(keyGraphSvgElement("path", {
          class: "key-graph-edge-gap",
          d: keyGraphRoutePath(route, true),
        }));
      }
      svg.append(group);
    });
    sortedIds.forEach((id) => {
      const node = nodesById.get(id);
      const position = positions.get(id);
      const group = keyGraphSvgElement("g", {
        class: "key-graph-node-group",
        "data-key-graph-node": id,
        "data-key-graph-kind": node.kind,
      });
      group.append(keyGraphSvgElement("rect", {
        class: "key-graph-node",
        "data-key-graph-kind": node.kind,
        x: position.x,
        y: position.y,
        width: KEY_GRAPH_NODE_WIDTH,
        height: position.height,
        rx: 8,
      }));
      const label = keyGraphSvgElement("text", {
        class: "key-graph-node-label",
        "text-anchor": "middle",
      });
      const lines = labels.get(id);
      const blockTop = position.y + (position.height - lines.length * KEY_GRAPH_LINE_HEIGHT) / 2;
      lines.forEach((line, index) => {
        const span = keyGraphSvgElement("tspan", {
          x: position.x + KEY_GRAPH_NODE_WIDTH / 2,
          y: blockTop + index * KEY_GRAPH_LINE_HEIGHT + 12,
        });
        span.append(document.createTextNode(line));
        label.append(span);
      });
      group.append(label);
      svg.append(group);
    });
    container.append(svg, keyGraphLegend());
  }

  function keyGraphSetDimmed(source, target) {
    keyGraphBody.querySelectorAll("g.key-graph-edge").forEach((group) => {
      const active = source !== null &&
        group.getAttribute("data-key-graph-source") === source &&
        group.getAttribute("data-key-graph-target") === target;
      group.classList.toggle("dim", source !== null && !active);
    });
  }

  function bindKeyGraphHover() {
    keyGraphBody.querySelectorAll("tr[data-key-graph-source]").forEach((row) => {
      row.addEventListener("mouseenter", () => {
        keyGraphSetDimmed(
          row.getAttribute("data-key-graph-source"),
          row.getAttribute("data-key-graph-target"));
      });
      row.addEventListener("mouseleave", () => keyGraphSetDimmed(null, null));
    });
  }

  function keyGraphPathHtml(path) {
    return `<p>Nyx looked here:</p><p><code class="key-graph-path">${text(path)}</code></p>`;
  }

  function keyGraphStateHtml(outcome) {
    if (outcome.state === "absent") {
      return `<section class="key-graph-panel key-graph-state">` +
        `<h2>No deploy-key file</h2>` +
        keyGraphPathHtml(outcome.path) +
        `<p class="key-graph-muted">Any tool can produce this file. ` +
        `The format is described in the deploy-key graph format document ` +
        `(<code>docs/deploy-key-graph-format.md</code>).</p></section>`;
    }
    if (outcome.state === "unreadable" || outcome.state === "invalid" ||
        outcome.state === "unsupported") {
      let detail;
      if (outcome.state === "unsupported") {
        const version = typeof outcome.version_text === "string" &&
          outcome.version_text !== ""
          ? outcome.version_text
          : String(outcome.version);
        detail = `The file version is unsupported: version ${text(version)}. ` +
          `Nyx reads version 1.`;
      } else if (outcome.state === "unreadable") {
        detail = `The file is unreadable: ${text(outcome.reason)}`;
      } else {
        detail = `The file is invalid: ${text(outcome.reason)}`;
      }
      return `<section class="key-graph-panel key-graph-state key-graph-error">` +
        `<h2>This file cannot be shown</h2>` +
        `<p>${detail}</p>` +
        `<p>Checked path: <code class="key-graph-path">${text(outcome.path)}</code></p>` +
        `</section>`;
    }
    return `<section class="key-graph-panel key-graph-state key-graph-error">` +
      `<h2>Nyx could not read the deploy-key state</h2>` +
      `<p>The next check reads the file again.</p></section>`;
  }

  // Each age span keeps its one text node.  Updating the node's data leaves a
  // selection inside the age text in place, and an unchanged age mutates nothing.
  function updateKeyGraphAges() {
    const now = Date.now();
    keyGraphBody.querySelectorAll("[data-key-graph-age]").forEach((element) => {
      const words = ageWords(element.getAttribute("data-key-graph-age-at"), now);
      const node = element.firstChild;
      if (node !== null && node === element.lastChild && node.nodeType === Node.TEXT_NODE) {
        if (node.data !== words) node.data = words;
        return;
      }
      element.textContent = words;
    });
  }

  function sameKeyGraph(first, second) {
    return JSON.stringify(first) === JSON.stringify(second);
  }

  function renderKeyGraph() {
    if (keyGraphOutcome === null) return;
    const outcome = keyGraphOutcome;
    if (outcome.state === "ready" && renderedKeyGraph !== null &&
        sameKeyGraph(outcome.graph, renderedKeyGraph)) {
      updateKeyGraphAges();
      return;
    }
    if (outcome.state === "ready") {
      renderedKeyGraph = outcome.graph;
      keyGraphBody.innerHTML = keyGraphReadyHtml(outcome.graph);
      if (outcome.graph.edges.length > 0) {
        drawKeyGraph(outcome.graph);
        bindKeyGraphHover();
      }
      return;
    }
    renderedKeyGraph = null;
    keyGraphBody.innerHTML = keyGraphStateHtml(outcome);
  }

  // One key-graph read at most is in flight, and only while the view is shown:
  // a tick or return that finds one running sends none.
  function requestKeyGraph() {
    if (keyGraphBusy || shownView !== VIEW_KEYS) return;
    keyGraphBusy = true;
    fetch(KEY_GRAPH_ROUTE, {cache: "no-store"})
      .then(async (response) => {
        if (!response.ok) return {state: "unavailable"};
        let payload = null;
        try {
          payload = JSON.parse(await response.text());
        } catch (_) {
          return {state: "unavailable"};
        }
        if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
          return {state: "unavailable"};
        }
        if (!["absent", "unreadable", "invalid", "unsupported", "ready"]
          .includes(payload.state) || typeof payload.path !== "string") {
          return {state: "unavailable"};
        }
        if (payload.state === "ready" &&
            (!payload.graph || typeof payload.graph !== "object")) {
          return {state: "unavailable"};
        }
        return payload;
      })
      .catch(() => ({state: "unavailable"}))
      .then((outcome) => {
        keyGraphBusy = false;
        keyGraphOutcome = outcome;
        if (shownView === VIEW_KEYS) renderKeyGraph();
      });
  }

  // Show one work item on the board: the selection moves to it and is never
  // toggled off, and a search that hides its card is cleared first.  The button
  // is drawn only beside a card the board shows, so the path is one of them.
  function showOnBoard(path) {
    const card = [...board.querySelectorAll(".card")]
      .find((item) => item.dataset.packagePath === path);
    // The reader's search survives the jump unless it is what hides the card;
    // the card's own search text decides that, so a query matching it stays.
    const query = filter.value.trim().toLowerCase();
    if (query !== "" && card !== undefined && !(card.dataset.search || "").includes(query)) {
      filter.value = "";
      applyFilter();
    }
    setShownView(VIEW_BOARD);
    setSelection(path);
    if (card === undefined) return;
    revealCard(card);
    card.focus({preventScroll: true});
  }

  // The board area a revealed card is read against.  It starts where the sticky
  // heads come to rest once they stick, so the reader's current scroll cannot
  // change it, and ends at the window's visible lower and right edges.  The row
  // labels begin at the space the work item panel reserves and the strip painted
  // after them masks the cards beside the labels, so the area's left start
  // clears both; the column heads and the corner settle below the toolbar.  A
  // panel that lies over the board instead of reserving width moves neither
  // bound, because only the reserved space reaches the labels.
  function boardCardArea() {
    const corner = board.querySelector(".board-corner");
    const rowHead = board.querySelector(".row-head");
    const labels = [rowHead, corner].filter((head) => head !== null);
    const heads = [corner, ...board.querySelectorAll(".column-head")]
      .filter((head) => head !== null);
    const stuckLeft = Math.max(0, ...labels.map((head) =>
      parseFloat(getComputedStyle(head).left) || 0));
    const labelsWidth = Math.max(0, ...labels.map((head) => head.offsetWidth));
    const strip = rowHead === null ? 0 : (() => {
      const after = getComputedStyle(rowHead, "::after");
      return (parseFloat(after.width) || 0) + (parseFloat(after.borderRightWidth) || 0);
    })();
    const headHeight = Math.max(0, ...heads.map((head) => head.offsetHeight));
    const toolbarHeight = parseFloat(getComputedStyle(document.documentElement)
      .getPropertyValue("--toolbar-height")) || 0;
    return {
      left: stuckLeft + labelsWidth + strip,
      top: Math.max(toolbar.getBoundingClientRect().bottom, toolbarHeight + headHeight),
      right: document.documentElement.clientWidth,
      bottom: document.documentElement.clientHeight,
    };
  }

  // Bring the card into the middle of that area with one instant scroll, so the
  // focus and the scroll settle together.  On an axis where the card is larger
  // than the area its start edge takes the area's start plus the clearance
  // margin instead, an axis whose difference is under a pixel does not move, and
  // the browser clamps a target past either end of the page.
  function revealCard(card) {
    const area = boardCardArea();
    const rect = card.getBoundingClientRect();
    const margin = 8;
    const offset = (start, size, areaStart, areaEnd) => size > areaEnd - areaStart
      ? start - areaStart - margin
      : start + size / 2 - (areaStart + areaEnd) / 2;
    let left = offset(rect.left, rect.width, area.left, area.right);
    let top = offset(rect.top, rect.height, area.top, area.bottom);
    if (Math.abs(left) < 1) left = 0;
    if (Math.abs(top) < 1) top = 0;
    if (left === 0 && top === 0) return;
    window.scrollBy({left, top, behavior: "instant"});
  }

  checkoutsBody.addEventListener("click", (event) => {
    const button = event.target.closest("[data-show-on-board]");
    if (button !== null) {
      showOnBoard(button.dataset.showOnBoard);
      return;
    }
    const attention = event.target.closest('[data-control="go"]');
    if (attention !== null) {
      goToAttention(attention.getAttribute("data-key"));
      return;
    }
    const behind = event.target.closest('[data-control="behind"]');
    if (behind !== null) {
      goToBehind(behind.getAttribute("data-key"));
      return;
    }
    if (event.target.closest(".checkouts-quiet-show") !== null) {
      setQuietCheckoutsPreference(false);
      quietCheckoutsControl.focus();
      return;
    }
    const barPill = event.target.closest(".checkouts-bar-pill");
    if (barPill !== null) {
      toggleAttentionList(barPill);
      return;
    }
    const pill = event.target.closest(".checkouts-pill");
    if (pill !== null) {
      goToPill(pill);
      return;
    }
    const line = event.target.closest(".checkouts-line-toggle");
    if (line !== null) {
      setRepositoryOpen(line.closest(".checkouts-group"),
        line.getAttribute("aria-expanded") !== "true");
      return;
    }
    const toggle = event.target.closest(".checkouts-toggle");
    if (toggle !== null) {
      const row = toggle.closest("tr.checkouts-clone");
      setCloneOpen(row, toggle.getAttribute("aria-expanded") !== "true");
      return;
    }
    const fold = event.target.closest(".checkouts-fold-toggle");
    if (fold !== null) {
      setFoldOpen(fold, fold.getAttribute("aria-expanded") !== "true");
      applyFolds(fold.closest("tr.checkouts-detail"));
    }
  });

  // One checkouts request at most is in flight: a tick or return check that
  // finds one running is skipped rather than queued, because the server answers
  // every request with the document it has and starts a collection only when
  // its one refresh interval has passed.
  function requestCheckouts() {
    if (checkoutsBusy) return;
    checkoutsBusy = true;
    fetch(CHECKOUTS_ROUTE, {cache: "no-store"})
      .then(async (response) => {
        if (response.status === 404) {
          // A 404 means this server does not serve checkout state at all.
          return {state: "not_offered", envelope: null, failure: null};
        }
        let payload = null;
        try {
          payload = JSON.parse(await response.text());
        } catch (_) {
          return {state: "failed", envelope: null, failure: "checkouts_protocol_error"};
        }
        if (!response.ok) {
          const body = payload && typeof payload === "object" && !Array.isArray(payload);
          const code = body && typeof payload.error === "string" ? payload.error : "";
          return {
            state: "failed", envelope: null,
            failure: safeCategory(new Error(code), "checkouts_", "checkouts_unavailable"),
          };
        }
        try {
          return {state: "ready", envelope: await validateCheckouts(payload), failure: null};
        } catch (_) {
          // Validation and digest failures are their own category and never a
          // mapped server code.
          return {state: "failed", envelope: null, failure: "checkouts_protocol_error"};
        }
      })
      .catch(() => ({state: "failed", envelope: null, failure: "checkouts_unavailable"}))
      .then((outcome) => {
        checkoutsBusy = false;
        const changed = outcome.state !== checkoutsOutcome.state ||
          outcome.failure !== checkoutsOutcome.failure;
        checkoutsOutcome = outcome;
        // The cards follow every settled outcome, including one that only
        // rewrites the text they already show.
        updateCardCodeStatus();
        if (changed) syncBoardIssues();
        syncFoldersEditor();
        // Only the shown view is drawn; switching to Checkouts draws the latest
        // outcome, so a tick while the board is shown leaves the board alone.
        if (shownView === VIEW_CHECKOUTS) renderCheckouts();
      });
  }

  function request(kind, expectedRevision = null) {
    if (busy) {
      if (kind === "manual") queued = "manual";
      if (kind === "settings") queuedSettingsRefresh = expectedRevision;
      return;
    }
    busy = true;
    fetch(CATALOG_ROUTE, { cache: "no-store" })
      .then(async (response) => {
        let payload;
        try { payload = await response.json(); }
        catch (_) { throw new Error("producer_protocol_error"); }
        if (!response.ok || !payload || payload.error) {
          throw new Error((payload && payload.error) || "producer_protocol_error");
        }
        return validateSnapshot(payload);
      })
      .then((snapshot) => {
        if (kind !== "settings") return snapshot;
        if (snapshot.configuration_revision !== expectedRevision) {
          throw new Error("settings_refresh_mismatch");
        }
        return fetch(SETTINGS_ROUTE, {cache: "no-store"})
          .then(async (response) => {
            let payload = null;
            try { payload = await response.json(); } catch (_) { /* handled below */ }
            if (!response.ok || !payload || payload.error) {
              throw new Error((payload && payload.error) || "settings_unavailable");
            }
            return parseSettings(payload);
          })
          .then((settings) => {
            if (settings.revision !== expectedRevision) {
              throw new Error("settings_refresh_mismatch");
            }
            return snapshot;
          });
      })
      .then((snapshot) => {
        const hadRefreshFailure = Boolean(refreshFailure);
        refreshFailure = null;
        if (kind === "manual" || kind === "settings" || !displayed) {
          apply(snapshot);
        } else {
          if (digestOf(snapshot) !== digestOf(displayed)) apply(snapshot, kind === "poll");
          if (hadRefreshFailure) {
            syncBoardIssues();
            drawRails();
          }
        }
        if (hadRefreshFailure) {
          document.querySelector("#refresh-status").textContent = "Refresh issue resolved.";
        }
      })
      .catch((error) => {
        if (kind === "settings") {
          settingsAvailable = false;
          settingsReloadAvailable = true;
          settingsRevision = null;
          settingsStatus("Saved board settings could not be matched to a fresh catalog; reloading current settings.", true);
          renderStageOrderEditor();
          loadSettings({refreshCatalog: true});
          return;
        }
        const failure = safeCategory(error, "producer_", "producer_unavailable");
        const changed = failure !== refreshFailure;
        refreshFailure = failure;
        syncBoardIssues();
        drawRails();
        if (changed) {
          document.querySelector("#refresh-status").textContent = `Latest refresh issue: ${failure}`;
        }
      })
      .finally(() => {
        busy = false;
        const next = queued;
        queued = null;
        if (next) request(next);
        else if (queuedSettingsRefresh) {
          const revision = queuedSettingsRefresh;
          queuedSettingsRefresh = null;
          request("settings", revision);
        }
      });
  }

  board.addEventListener("click", (event) => {
    const card = event.target.closest("[data-package-path]");
    if (card) select(card.dataset.packagePath);
    else if (deselectOnEmptyClick && selectedPath && !event.target.closest(".board-issues")) select(null);
  });
  workItemPanelToggle.addEventListener("click", () => setPanelOpen(!workItemPanelOpen()));
  narrowPanel.addEventListener("change", () => {
    applyWorkItemPanel();
    drawRails();
  });
  // A relationship in the panel selects the card it names and brings it into
  // view; focus stays in the panel, on the new heading.
  workItemPanelBody.addEventListener("click", (event) => {
    const link = event.target.closest("[data-select-path]");
    if (link === null) return;
    const path = link.dataset.selectPath;
    setSelection(path);
    const card = [...board.querySelectorAll(".card")]
      .find((item) => item.dataset.packagePath === path);
    if (card !== undefined && !card.hidden) revealCard(card);
    workItemPanelBody.querySelector("#work-item-panel-heading")?.focus({preventScroll: true});
  });
  board.addEventListener("contextmenu", (event) => {
    const card = event.target.closest(".card[data-package-path]");
    if (!card) return;
    event.preventDefault();
    // A right click fills the panel like a left click, and never clears it.
    if (selectedPath !== card.dataset.packagePath) setSelection(card.dataset.packagePath);
    const attempt = ++copyAttempt;
    const anchor = card.getBoundingClientRect();
    if (copyStatusTimer !== null) window.clearTimeout(copyStatusTimer);
    copyStatusTimer = null;
    copyStatus.classList.remove("visible");
    copyStatus.textContent = "";
    if (!displayed || !workspace ||
      workspace.revision !== displayed.configuration_revision) {
      if (displayed) loadWorkspace();
      showCopyStatus("Full directory path is unavailable. Try again in a moment.", anchor, true);
      return;
    }
    if (!navigator.clipboard || !navigator.clipboard.writeText) {
      showCopyStatus("Clipboard access is unavailable in this browser.", anchor, true);
      return;
    }
    const path = fullDirectoryPath(workspace.root, card.dataset.packagePath);
    navigator.clipboard.writeText(path).then(() => {
      if (attempt === copyAttempt) showCopyStatus("Full directory path copied.", anchor);
    }).catch(() => {
      if (attempt === copyAttempt) {
        showCopyStatus("Clipboard access was denied; directory path was not copied.", anchor, true);
      }
    });
  });
  viewBoardButton.addEventListener("click", () => {
    if (shownView !== VIEW_BOARD) setShownView(VIEW_BOARD);
  });
  viewCheckoutsButton.addEventListener("click", () => {
    if (shownView !== VIEW_CHECKOUTS) setShownView(VIEW_CHECKOUTS);
  });
  viewKeysButton.addEventListener("click", () => {
    if (shownView !== VIEW_KEYS) setShownView(VIEW_KEYS);
  });
  stageOrderList.addEventListener("click", (event) => {
    if (settingsBusy && event.target.closest(".stage-completed-toggle")) {
      event.preventDefault();
      return;
    }
    const move = event.target.closest("[data-stage-move]");
    const item = event.target.closest("[data-stage]");
    if (!settingsAvailable || settingsBusy || !move || !item) return;
    const stage = item.dataset.stage;
    const index = editorStageOrder.indexOf(stage);
    const target = move.dataset.stageMove === "up" ? index - 1 : index + 1;
    if (index < 0 || target < 0 || target >= editorStageOrder.length) return;
    [editorStageOrder[index], editorStageOrder[target]] =
      [editorStageOrder[target], editorStageOrder[index]];
    renderStageOrderEditor();
    settingsStatus("Unsaved board row order changes.");
  });
  stageOrderList.addEventListener("change", (event) => {
    const checkbox = event.target.closest(".stage-completed-toggle");
    if (!settingsAvailable || settingsBusy || !checkbox) return;
    const stage = checkbox.dataset.stage;
    const selected = new Set(editorCompletedStages);
    if (checkbox.checked) selected.add(stage);
    else selected.delete(stage);
    editorCompletedStages = editorStageOrder.filter((name) => selected.has(name));
    settingsStatus("Unsaved board settings changes.");
    renderStageOrderEditor();
  });
  stageOrderSave.addEventListener("click", () =>
    saveStageOrder([...editorStageOrder], [...editorCompletedStages].sort(scalarCompare)));
  stageOrderCancel.addEventListener("click", () => {
    if (settingsBusy) return;
    editorStageOrder = editorNames();
    editorCompletedStages = [...savedCompletedStages];
    settingsStatus("Unsaved board settings changes cancelled.");
    renderStageOrderEditor();
  });
  stageOrderReset.addEventListener("click", () => saveStageOrder([], []));
  stageOrderReload.addEventListener("click", () => {
    if (!settingsBusy) loadSettings();
  });
  // Opening the panel is what loads the saved folders; a draft in hand is
  // redrawn instead, and a hidden section asks for nothing.
  stageOrderPanel.addEventListener("toggle", () => {
    if (!stageOrderPanel.open || foldersEditor.hidden) return;
    if (foldersDraft === null) loadFolders();
    else renderFoldersEditor();
  });
  foldersAdd.addEventListener("click", () => {
    if (addFolder(foldersPath.value)) foldersPath.value = "";
  });
  foldersPath.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    if (addFolder(foldersPath.value)) foldersPath.value = "";
  });
  foldersList.addEventListener("click", (event) => {
    const remove = event.target.closest(".checkout-folders-remove");
    if (!remove || foldersHeld()) return;
    const draft = editedFolders();
    draft.folders = draft.folders.filter((path) => path !== remove.dataset.folder);
    foldersEdited(draft);
  });
  foldersSuggestions.addEventListener("click", (event) => {
    const add = event.target.closest(".checkout-folders-suggestion");
    if (add) addFolder(add.dataset.folder);
  });
  foldersLookup.addEventListener("change", () => {
    if (foldersHeld()) {
      renderFoldersEditor();
      return;
    }
    const draft = editedFolders();
    draft.github_lookup = foldersLookup.checked;
    foldersEdited(draft);
  });
  foldersSave.addEventListener("click", saveFolders);
  foldersCancel.addEventListener("click", () => {
    if (foldersBusy || !foldersDirty()) return;
    foldersDraft = null;
    foldersProblems = new Map();
    foldersEditorStatus(codeWords("text", "foldersDraftCancelled"));
    renderFoldersEditor();
  });
  foldersReload.addEventListener("click", () => {
    if (foldersBusy) return;
    foldersDraft = null;
    foldersProblems = new Map();
    loadFolders();
  });
  filter.addEventListener("input", applyFilter);
  compactControl.addEventListener("change", () => setCompactPreference(compactControl.checked));
  terminalControl.addEventListener("change", () => setTerminalPreference(terminalControl.checked));
  deselectControl.addEventListener("change", () => setDeselectPreference(deselectControl.checked));
  quietCheckoutsControl.addEventListener("change", () =>
    setQuietCheckoutsPreference(quietCheckoutsControl.checked));
  if (typeof ResizeObserver === "function") {
    syncToolbarHeight();
    new ResizeObserver(syncToolbarHeight).observe(toolbar);
    let resizeFrame = null;
    new ResizeObserver(() => {
      if (resizeFrame !== null) window.cancelAnimationFrame(resizeFrame);
      resizeFrame = window.requestAnimationFrame(() => {
        resizeFrame = null;
        drawRails();
      });
    }).observe(board);
  }

  readCompactPreference();
  readTerminalPreference();
  readDeselectPreference();
  readPanelPreference();
  readViewPreference();
  readQuietCheckoutsPreference();
  applyView();
  loadSettings();
  request("manual");
  requestCheckouts();
  function checkNow() {
    request("poll");
    requestCheckouts();
    requestKeyGraph();
  }
  window.setInterval(checkNow, POLL_INTERVAL);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      resumeChangeMarkTimer();
      checkNow();
    }
  });
  window.addEventListener("focus", (event) => {
    if (event.target === window) {
      resumeChangeMarkTimer();
      checkNow();
    }
  });
})();
