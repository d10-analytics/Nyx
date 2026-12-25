# board-web

The `system.toml` beside this file is the exact membership authority; this
README is narrative only.

## Responsibilities

- The browser board's HTML, JavaScript, styles, font and its licence, and
  logo.
- Reads the catalog, workspace and settings, and changes board settings and
  the active workspace's checkout folders and GitHub lookup, through
  `application-serving`'s HTTP routes: the board-settings `PUT` and the
  checkout settings `PUT`.
- Shows each card's title, folder name and tags. It draws an arrow only for an
  outstanding prerequisite. A prerequisite is outstanding when it is not merged
  on `main` or its merge state is unknown. It is also outstanding when its
  target is unresolved or the served checkouts document does not list that
  target. Column depth, lane planning, the eight-lane cap and card positions
  read every declared relationship, so a card does not move when a prerequisite
  merges. A card with no outstanding prerequisite takes the teal surface and the
  start text "No outstanding prerequisite." together. These two signals ignore
  what the board shows and what the search hides. Each column plans at most
  eight arrow lanes. An outstanding relationship left without one is drawn,
  dashed, while either of its cards is selected.
  Selecting a card emphasises its outstanding arrows, drawn or dashed, and
  marks only the cards at the other end of those connections.
- Installs a changed catalog itself at the next ten-second check, or at once
  when the page becomes visible or the window regains focus, with no button and
  no pending state. It keeps the reader's place across an install: the selected
  card and its panel, the position of the focused or selected card when it keeps
  its row and column, the window scroll, the search and the **Settings** draft,
  and it marks the new or changed cards for a few seconds. Keyboard focus on a
  card that still exists stays with it; focus inside the work item panel is kept
  by the panel's own rewrite on every cause (an install, a checkout scan, a
  selection), not by the board redraw: a focused relationship link or **All
  fields** summary stays focused, else focus returns to the panel title.
- Shows the work item panel beside the board, filled by a left or right click
  on a card (a right click also copies the directory path and never clears the
  selection): under the title the package path on one line, then the default
  fields (Status, Program, and Target Folder only when it differs from the
  project, each only when declared), the **Needs** list of the card's
  outstanding prerequisites, and, from the served checkout document, a Code
  section of
  Code Status, the target repo only when it is not matched to a clone or
  worktree, the branch, the attention items that name the work item, the
  baseline line with its words, and where it applies the other checkouts.
  Everything else sits in one closed **All fields
  (N)** disclosure after the Code section: every reported field, the Package ID
  and the other Code rows (remote copy, verdict, pull requests, Baseline drift
  and the baseline line's legend), not drawn when it would hold no row. Its open state is a page variable, read
  from the live element when the panel is rewritten and kept across rewrites
  and selections for the life of the page; it is not stored. The Code section
  and its rows are absent whenever the card's Code Status tag is hidden. The
  panel is written only when its markup changes, opening or closing the
  disclosure never rewrites it, and whether the panel is open is a
  browser-local preference.
- Names the card's outstanding prerequisites in the **Needs** list, read from
  the full catalog. An entry is a link when the board shows the prerequisite's
  card, and plain text otherwise. An unresolved prerequisite reads its reason
  word alone. Each entry states its reason: "not merged", "merge state unknown"
  or "unresolved target". A prerequisite in a row that **Hide terminal rows**
  removes adds "in a finished row, hidden" after the merge words. The search
  box changes neither the list nor whether an entry is a link, and a card with
  nothing outstanding has no **Needs** list.
- Reads the checkouts document those routes serve, and shows each card's
  Code Status tag, the check mark of a baseline line whose `C`, `M` and `B` are
  all green, one tag per attention item naming the card (all but an
  awaiting merge, which the Code Status states, and a moved base, which the baseline
  line draws) and a baseline line of three points, the Baseline, the checkout
  and main, joined by the fork on main's line, an arm to the checkout, the main
  count and a ring for the Baseline's place, with `?` for what cannot be
  read or counted and an underline for a cached main: the text `nyx checkouts --json` gives and the line's words, searchable
  with the card's other text and rewritten in place on each scan. The text is Nyx's last successful checkout scan, and Nyx rescans
  about every three minutes while a board page is open.
- Suffixes a column heading with `✦` when a repository of the project is found
  and every clone of it is clean and synced, with the scan's local time as the
  marker's accessible name and hover text. The marker is green, yellow or red
  from the remote default head's GitHub checks (`passed`, `pending` or
  `failed`), and its accessible name and hover text append `; CI passed`,
  `; CI pending` or `; CI failed`; with no state they keep today's text and the
  heading's own colour. Any failed repository makes it red, otherwise any
  pending makes it yellow, including beside an unknown one, and it is green
  only when every repository passed; one passed beside an unknown one stays
  uncoloured. The CI state is known only from a live remote check and a live
  lookup whose head commit matches the live answer. A project's repository is
  each served repository group holding a clone whose folder name equals the
  project name exactly, and every clone of those groups counts. A clone passes
  when it is not
  bare, is free or assigned, has no linked worktree, index lock or stash, has no
  local branch but the default, and its local default branch has the name and
  commit a live remote check reported. No column is marked while the document
  shows something unknown that could hide a clone of any project: a configured
  folder that is not `ok`, an `unrepresentable_path` diagnostic, or an
  unreadable clone with no remote. The board derives the marker from the served
  document alone, redraws it on every render and updates it in place on each
  scan; it does not enter search, sorting or column selection, and no other view
  shows it.
- Shows a line only while the served document was scanned under the configuration
  the board displays, so a board settings save on the same page hides every line
  until that save's own checkouts read answers with a scan of the new settings,
  and a configuration change
  saved elsewhere hides them until the next check installs the new catalog;
  a checkout folder save on the same page hides them only until its own
  checkouts read answers with a scan of the new folders, and the page installs
  the new catalog itself (with a checkouts read already in flight at the save,
  it sends no read of its own and the lines follow at the next tick); while no document can be served it shows no
  line and adds a `Code Status unavailable` issues-panel part, and a
  configuration mismatch adds no entry.

- Holds the header's **Settings** disclosure, whose content is bounded to a
  share of the viewport and scrolls. Its **Board** section holds the **Click
  empty space to deselect** preference, the stage row order and **Counts as
  finished**. Its **Checkout folders** section loads and saves the checkout
  settings, with the server's answer for each outcome. Each section keeps its
  own draft, status line and focus restoration. Both read the record's one
  configuration revision, so a save in one section moves the other only while
  it holds no draft. The **Checkout folders** section is shown in every state
  except one where the server serves no checkout state. Opening the panel loads
  the saved folders when no draft is held. The section offers the document's
  `folder_suggestions` once a ready document exists, and shows the folders the
  server refused beside them.
- Shows the Repositories view beside the board, chosen with a header switch whose
  choice and **Hide quiet repositories** are browser-local preferences. The view
  renders the served checkouts document: a status line, a **Needs attention**
  bar of pills with page totals whose lists open
  below it and whose items focus the branch, clone, worktree or
  **Work item branches** row they name (a branch item opens the clone's
  **Details** first) or select a work item's card, and one line per repository
  that opens and closes its tables. A line has a coloured left edge, red for work
  only on this machine, amber for something waiting on the owner, green for active
  and safe work and grey for nothing to report, and no separate state mark; it
  carries ✕ red and ⚠ amber pills that count branches (`N branches local only`,
  `N branches to merge or clean up`) and the uncounted `changes only on this
  machine`, `worktrees to clean up` and `‹trunk› behind remote`. The clone table
  has five columns (Checkout, HEAD, local against remote trunk, Uncommitted
  changes, Branches), with toned phrases and a muted `—` for nothing to report.
  With **Hide quiet repositories** checked the quiet repositories become one
  `N quiet repositories hidden` line whose **Show** button unchecks the
  preference. The page holds no legend. The shared search keeps a repository when
  its names, clone and worktree paths, branch names, work item paths and Code
  Status text, the availability, HEAD and tree words of its clone rows (including
  `clean`, which no cell shows), the HEAD words of its linked worktrees, or the
  status words of an unreadable clone or worktree match; no other column is
  searched, it hides the lines that do not match without opening a matching line,
  and the quiet line counts only the quiet repositories that match and is hidden
  when none do. A finished work item with no Code Status is not shown: it adds no
  **Work item branches** row, Package or Details entry, or search text, and
  never makes a repository count as not quiet.
  Every enumerated code the view shows and the sentence built around it come
  from one words block, so an unknown code renders raw; served failure
  categories are shown as their raw `checkouts_*` code. The view itself decides
  which repositories are quiet, each repository's colour and pill counts, which pull-request lookup state the status line
  names (the most serious one any repository reached), and composes counts with
  their plural nouns and fetch ages (`min`, `h`, `d`) outside the words block. The view is drawn only while it is shown: on
  switching to it with the latest outcome, and whenever the board re-renders
  while it is shown (a catalog change, a settings load or a terminal-row
  toggle), so a scan that settles while the board is shown does not touch the
  board; a refresh replaces only the blocks that changed, so what the reader
  opened and focused stays. A panel
  replaces the groups when the server serves no checkout state, a collection
  failed, or no folders are configured. The view changes no repository and no
  setting. A folder save in the **Settings** panel installs a fresh catalog and
  asks for a checkouts read at once. When a read is already in flight, the next
  tick shows the new folders.
- Shows the Deploy keys view beside the board, chosen with the same header
  switch, which remembers the choice as the other view preferences do. The
  switch offers **Deploy keys** in every state, also when no deploy-key file
  exists. The view reads the local deploy-key graph file through
  `application-serving`'s `GET /api/key-graph` route. It requests the file only
  while it is shown: on showing, on each ten-second check, and on window focus
  or return. One request is in flight at a time. While another view is shown,
  the page sends no key-graph request. The search field, the board-only controls
  and the work item panel are hidden, and they return with the other views.
  The view states each read outcome as text, with the checked path where it
  applies. It never shows a stale graph for a broken file. A ready file shows
  the collection date and its age, and a table of one edge per row in file
  order. The columns are Repository read, Read by, Key title, Access, Added,
  Last used (as of collection), Reader known from and Secret in. An unchanged
  ready answer refreshes only the collection line and the age texts in place.
  The table stays, so a text selection survives. Any other answer redraws. The
  table's node ids, key titles and key text appear as they do in the file.
  Access reads **Read only** or **Read and write**. Added and Last used show a
  local date and its age against now. Last used reads **Never** when the file
  holds no last use. Reader known from reads **title and secret**, **secret** or
  **Unknown**. Secret in joins the store names with commas, or shows a dash when
  the list is empty. No age changes a row's colour or adds a warning.

## Outside this boundary

- Any write other than the board-settings `PUT` and the checkout settings
  `PUT`; editing specification files.

## Collaborators

- Served by `application-serving` and bundled by `desktop`.
- Asset serving and packaging: see
  [application-serving invariants](../application-serving/README.md#cross-system-invariants).
