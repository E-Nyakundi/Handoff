# Handoff

Local-first, workflow-aware development handoff automation for AI coding
workflows. Packs multiple local repositories + supporting documents into a
single Claude-ready archive, and safely applies a returned package back to
the correct local projects.

See the full build plan for product rationale and phase breakdown. This
README covers what's implemented so far.

## Status: Phase 8 — Workflow Editor ✅ DONE

Implemented:

- `app/core/models.py` — `Source`, `Artifact`, `RuleProfile`, `Workflow`,
  `Protocol`, `Manifest` (+ nested `ManifestProtocolRef` /
  `ManifestWorkflowRef` / `ManifestPackageInfo` / `ManifestSourceEntry` /
  `ManifestContextEntry`), `Package`. All plain dataclasses with
  `to_dict()` / `from_dict()` and structural validation in
  `__post_init__`.

  **Schema note (protocol layer):** the build plan draws a hard line
  between three concepts (§2-4): *protocol* ("how we interact"),
  *manifest* ("what this package contains"), and *payload* (the actual
  files). `Protocol` is a versioned identity (`name`, `version`,
  `description`); `DEFAULT_PROTOCOL` is the `handoff/1.0` protocol
  Handoff ships with today. Every `Manifest` now embeds a
  `ManifestProtocolRef` (`name` + `version` only — no description) so
  UNPACK can tell which protocol version a package was built against.
  The actual protocol *document* (the text that tells Claude how to
  read/return a package) is Phase 3 scope and isn't generated yet — this
  phase only defines the identity it will be referenced by.
- `app/core/errors.py` — exception hierarchy.
- `app/core/validation.py` — contextual/filesystem validation that can't
  live in a dataclass constructor (e.g. "does this source's path exist").
- `app/workflows/fingerprint.py` — deterministic workflow fingerprinting
  (§8) used later to detect stale/mismatched packages at UNPACK time.
- `app/workflows/loader.py` — atomic JSON load/save for a single workflow
  file (write-to-temp + `os.replace`, so a crash mid-write never corrupts
  or half-commits a workflow).
- `app/workflows/manager.py` — `WorkflowManager`: directory-level CRUD
  over `workflows/*.json`, plus the sequence-commit contract from §9
  (`peek_next_sequence` / `commit_sequence`) that Phase 3's PACK engine
  will use to guarantee `last_sequence` only advances on full success.
- `app/rules/loader.py` — loads `profiles/*.json` into `RuleProfile`
  instances.
- `profiles/generic.json`, `django.json`, `nextjs.json`, `flutter.json` —
  the four starter rule profiles from §13.
- `app/rules/matcher.py` — `CompiledRule` (classifies a raw rule string
  as anywhere/anchored, directory-only, glob or not),
  `RuleMatcher.is_excluded()`, `merge_rules()` (profile + custom, order
  preserved, exact duplicates dropped), and `scan_source()` — walks a
  real directory tree, pruning excluded directories in place (`os.walk`
  never descends into them) rather than filtering after the fact. Files
  and subdirectories are sorted before being walked, so repeated scans
  of the same tree are byte-for-byte reproducible — this is what makes
  PACK's output deterministic, not a single global lexicographic sort of
  the flattened result (root-level entries legitimately precede
  subdirectory entries even where they'd otherwise sort later).
- `app/rules/detector.py` — advisory-only project-type detection (§14):
  `manage.py` → Django, `pubspec.yaml` → Flutter, `next.config.*` →
  Next.js (checked before the bare `package.json` fallback), plain
  `package.json` → Node/JavaScript with no suggested profile. Only looks
  at the top level of a directory — a marker buried in a nested example
  app doesn't count — and never writes anything.
- `app/rules/resolver.py` — `resolve_source_rules()`, the function PACK
  (Phase 4) will call once per source: looks up the source's assigned
  profile in the loaded profile set and merges it with the source's
  custom `exclude` list.
- `app/protocol/generator.py` — `generate_protocol_document()` renders
  the `HANDOFF_PROTOCOL.md` text that ships in every package's
  `protocol/` directory, covering every point §18 requires (source
  identity, file addressing, boundary preservation, excluded generated
  files, explicit deletions, response structure). Generated from a
  `Protocol` identity, not hand-maintained, so "handoff/1.0" always
  means exactly one document. Raises for a protocol name/version this
  build doesn't recognize rather than guessing.
- `app/manifests/builder.py` — `build_manifest()` (pure) and
  `build_manifest_for_workflow()` (wired to a real `WorkflowManager`):
  turns a persisted `Workflow` into an actual `Manifest` instance,
  computing its fingerprint and peeking (never committing) its next
  sequence number. Also owns the in-package naming convention
  (`sources/{id}.zip`, `context/{id}{original-extension}`) so Phase 4's
  PACK doesn't have to reinvent it.
- `app/packaging/safety.py` — `is_safe_archive_member()` /
  `assert_safe_archive_members()` (§21): rejects absolute paths, drive
  letters, and `..` traversal in an archive member name. Shared between
  PACK (defensive — Handoff should never *produce* an unsafe archive)
  and UNPACK (Phase 5, load-bearing — a returned package is untrusted
  input).
- `app/packaging/pack.py` — `pack_workflow()`, the full §16 flow: load →
  validate workflow/sources/artifacts → peek sequence → build manifest →
  generate protocol document → assemble a temp workspace (source
  archives via `scan_source`, context files, `manifest.json`, the
  protocol doc) → zip it into the final package → re-open and
  independently validate the package against its own manifest
  (`validate_package()`) → **only then** commit the sequence. Any
  failure at any step removes the partial output file and leaves
  `workflow.last_sequence` untouched — verified by tests that force a
  failure (unknown profile, missing source path) and assert both the
  sequence and the packages directory are unchanged. Original source
  directories and artifact files are read-only throughout; verified by
  hashing the source tree before/after packing.
- `app/packaging/unpack.py` — `unpack_package()`, the full §20 flow:
  read manifest from the returned archive → validate package structure
  (`validate_package()`) → resolve the local workflow by id → verify
  every manifest source id still exists locally → verify the workflow's
  current fingerprint matches the one the package was built against
  (raises `FingerprintMismatchError` unless the caller explicitly opts
  in via `allow_fingerprint_mismatch=True`) → resolve each source's
  local destination path from local workflow config, never from the
  package (§21) → back up every affected source's current contents to a
  timestamped directory → apply (§22: replace, not merge — each
  source's local directory is fully cleared and the archive is
  re-extracted into it as the sole source of truth) → on any failure
  during apply, roll every source back from the backup and raise
  `UnpackError` rather than leave a partially-applied source on disk.
  Because replace fully clears the destination first, anything a rule
  profile excluded going out (`.venv/`, `node_modules/`, etc.) is
  removed coming back too — there's no exclusion list in the package for
  UNPACK to respect selectively, so a full backup is taken unconditionally
  before every apply.
- `app/cli/main.py` — `handoff workflow validate <id>` /
  `handoff pack <id>` / `handoff inspect <package>` /
  `handoff unpack <package>` (§32). Every subcommand is a thin
  argument-parsing/printing wrapper around the exact same engine
  functions Phase 4/5 already built (`pack_workflow`, `read_manifest`,
  `unpack_package`, `validate_workflow` + friends) — no parallel
  packaging logic. `main.py` at the repo root dispatches into this
  module whenever it's called with arguments; with none, it keeps its
  earlier "list configured workflows" behavior.

- `app/ui/main_window.py` — the §33 PySide6 GUI (`WorkflowListWindow`,
  `WorkflowDetailWindow`). Intentionally thin: no dashboard, no
  analytics, no packaging logic of its own. PACK and UNPACK buttons
  call the exact same `pack_workflow` / `unpack_package` /
  `read_manifest` engine functions the CLI already calls. The
  source/context checkmarks on the detail screen are a read-only
  status display, not a selector — PACK always includes every
  configured source and artifact, since the engine has no
  partial-pack concept for a GUI-only layer to invent.
- `app/ui/workflow_editor.py` — the §34 workflow editor
  (`WorkflowEditorWindow`). Used for both "+ Create Workflow" and the
  detail screen's "Edit Workflow" button: name/description fields, a
  "Pack to:" field (with a folder browse button) for the workflow's
  PACK destination, plus add/edit/remove lists for sources and context
  items, each backed by a small modal form with a folder/file browse
  button. No new engine logic — it builds a `Workflow` in memory and
  persists it via the same `WorkflowManager.create()` / `.save()`
  calls a hand-edited `workflows/*.json` file would go through. Edits
  are held in memory until Save, so a closed-without-saving editor
  never touches disk, and `last_sequence` is read back from the stored
  workflow and preserved across an edit rather than reset.
- **Per-workflow PACK destination:** `Workflow.package_dir` (set via
  the "Pack to:" field above) lets each workflow pack to its own
  chosen folder instead of always landing in the repo's `packages/`
  directory. Precedence is the same on the CLI and the GUI: an
  explicit CLI `--output-dir` flag wins, then the workflow's own
  `package_dir` if set, then the repo's default `packages/` folder.
  Excluded from the fingerprint, same as `source.path` — moving your
  chosen output folder never invalidates an already-issued package.

Not yet implemented (later phase, per the build plan's locked phase
order in §42): real-world validation (Phase 9).

## Running the tests

```bash
pip install pytest PySide6 pytest-qt --break-system-packages
cd handoff
python -m pytest -v
```

GUI tests (`tests/test_ui_main_window.py`, `tests/test_workflow_editor.py`)
run against a real offscreen `QApplication` via pytest-qt.
`tests/conftest.py` sets `QT_QPA_PLATFORM=offscreen` automatically when
no display is detected (headless CI, sandboxes), and leaves an explicit
value alone on a real desktop.

## Using the CLI

```bash
python main.py workflow validate <workflow_id>
python main.py pack <workflow_id> [--output-dir DIR]
python main.py inspect <package.zip>
python main.py unpack <package.zip> [--backup-dir DIR] [--allow-fingerprint-mismatch]
```

`--output-dir` is optional: if omitted, `pack` uses the workflow's own
`package_dir` (set in the GUI's Edit Workflow form) when present,
otherwise the repo's default `packages/` folder.

`--workflows-dir` and `--profiles-dir` override the default
`workflows/` and `profiles/` locations if needed.

## Using the GUI

```bash
python -m app.ui.main_window
```

Opens the workflow list. "+ Create Workflow" and each workflow's "Edit
Workflow" button open the same editor screen for naming the workflow
and adding/removing sources and context items (each with a folder/file
browse button and a profile picker for sources). Double-click (or
select + Open) a workflow to reach its detail screen with PACK and
UNPACK RETURNED PACKAGE. Requires PySide6 and a display (or
`QT_QPA_PLATFORM=offscreen` for headless smoke-testing).

## Layout

```
handoff/
├── app/
│   ├── core/         # models, errors, validation — no filesystem writes
│   ├── workflows/     # persistence, fingerprinting
│   ├── rules/         # profile loading, matching, scanning, detection
│   ├── protocol/       # protocol document generation
│   ├── manifests/     # manifest generation (builder.py)
│   ├── packaging/      # PACK (pack.py) + UNPACK (unpack.py) + archive path safety (safety.py)
│   ├── cli/            # command-line interface (main.py)
│   └── ui/            # PySide6 GUI (main_window.py)
├── profiles/          # generic.json, django.json, nextjs.json, flutter.json
├── workflows/          # your workflow-config JSON files live here
├── tests/
└── main.py
```

## Design notes worth remembering

- **Workflow fingerprints exclude local paths.** Moving a repo on disk or
  renaming a workflow doesn't invalidate previously-issued packages.
  Only source id/profile/custom-rules and artifact id/category feed the
  fingerprint (see the docstring in `app/workflows/fingerprint.py`).
- **Sequence numbers are reserve-then-commit.** `peek_next_sequence()`
  tells the PACK engine what number to build with; `commit_sequence()`
  only advances `last_sequence` if the number matches
  `last_sequence + 1` exactly, so a failed or concurrent PACK can never
  leave the counter in a skipped or rewound state.
- **IDs are restricted** to `^[a-z0-9][a-z0-9-_]*$` since they're reused
  as JSON keys, archive member names, and filenames.
