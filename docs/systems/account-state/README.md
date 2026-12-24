# account-state

The `system.toml` beside this file is the exact membership authority; this
README is narrative only.

## Responsibilities

- The per-account `~/.nyx` tree, the configuration schema, and admission.
- Atomic replacement of the configuration file.
- `save_configuration_owned` and `validate_configuration_candidate` take
  `checkout_folders` and `github_lookup` for the active workspace, omitted by
  default so a save of any other setting carries the stored entry forward. A
  non-empty folder list requires a boolean switch and stores canonical absolute
  folders in sorted order with no duplicates; an empty list removes the active
  workspace's entry, and every other workspace's entry survives either save. A
  workspace with no entry has no folders and the lookup default,
  `DEFAULT_CHECKOUT_GITHUB_LOOKUP` (on); a saved entry always carries its own
  explicit value.

## Outside this boundary

- Lifecycle ownership (`lifecycle-control`).

## Collaborators

- Depends on `lifecycle-control` lazily, to delegate setup.
- Used by `catalog`, `checkouts`, `lifecycle-control`, `application-serving`,
  and `desktop`.

## Cross-system invariants

- Only `state` writes the configuration file, by atomic replacement. A caller
  without the lifecycle claims saves through `runtime.setup`; a caller holding
  them uses `save_configuration_owned`. Members: `lifecycle-control`,
  `application-serving`, `desktop`.
- `is_reparse_or_link` is the single link/reparse test, except for the files
  in the runtime directory. `lifecycle-control` checks the lock files and the
  readiness record itself. Members: `catalog`, `checkouts`,
  `lifecycle-control`.
- `atomic_replace` is the single file-replacement engine for the configuration
  file, the checkout cache and the readiness record. Members:
  `lifecycle-control`.
