# Handoff — Build Plan

**Version:** 1.9
**Status:** Phase 1 + Phase 2 + Phase 3 + Phase 4 + Phase 5 + Phase 6 + Phase 7 + Phase 8 implemented and tested · Phase 9 next
**Primary use case:** Local development ↔ Claude handoff
**Initial platform:** Windows desktop
**Initial stack:** Python + PySide6 + standard library
**Architecture principle:** Local-first, engine-first, GUI-thin

This supersedes all earlier versions of the plan. It reflects the
protocol/manifest/payload split adopted in v1.0 and records what has
actually been built against it.

---

## 0. Where We Are Right Now

**Phase 1 (Core Domain), Phase 2 (Rule Engine), Phase 3 (Protocol +
Manifest), Phase 4 (PACK), Phase 5 (UNPACK), Phase 6 (CLI), Phase 7
(GUI), and Phase 8 (Workflow Editor) are implemented and fully
tested.** 199 tests passing (1 environment-dependent skip — a
chmod-based unreadable-directory check that can't be enforced when the
suite runs as root), zero known gaps against Phase 1–8 scope.

Built:

- `app/core/models.py` — `Source`, `Artifact`, `RuleProfile`, `Workflow`,
  `Protocol`, `Manifest` (+ nested `ManifestProtocolRef`,
  `ManifestWorkflowRef`, `ManifestPackageInfo`, `ManifestSourceEntry`,
  `ManifestContextEntry`), `Package`. All dataclasses, all with
  `to_dict()`/`from_dict()`, all structurally self-validating.
- `app/core/errors.py` — the exception hierarchy every later phase raises
  against.
- `app/core/validation.py` — filesystem-contextual checks kept separate
  from model construction (`validate_source_paths`, `validate_artifact_paths`).
- `app/workflows/fingerprint.py` — deterministic workflow fingerprinting.
- `app/workflows/loader.py` — atomic (temp-file + `os.replace`) workflow
  JSON persistence.
- `app/workflows/manager.py` — `WorkflowManager`, including the
  reserve/commit sequence contract (`peek_next_sequence` /
  `commit_sequence`) that guarantees §11's "failed PACK never consumes a
  sequence number" rule at the code level, not just by convention.
- `app/rules/loader.py` + `profiles/{generic,django,nextjs,flutter}.json`
  — profile loading.
- `app/rules/matcher.py` — rule compilation/matching and `scan_source()`,
  which walks a real directory tree and prunes excluded subdirectories
  in place.
- `app/rules/detector.py` — advisory-only project-type detection (§14).
- `app/rules/resolver.py` — `resolve_source_rules()`, merging a source's
  profile + custom rules.
- `app/protocol/generator.py` — `generate_protocol_document()`, which
  renders the `HANDOFF_PROTOCOL.md` text (§18) from a `Protocol`
  identity. Generated, not hand-maintained, and version-gated (raises
  for an unrecognized protocol name/version rather than guessing).
- `app/manifests/builder.py` — `build_manifest()` (pure) and
  `build_manifest_for_workflow()` (wired to a real `WorkflowManager`):
  turns a persisted `Workflow` into a real `Manifest`, computing its
  fingerprint and peeking (never committing) its next sequence number.
  Also owns the in-package naming convention (`sources/{id}.zip`,
  `context/{id}{original-extension}`) that Phase 4's PACK reuses.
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
  `workflow.last_sequence` untouched. Original source directories and
  artifact files are never written to.
- `app/packaging/unpack.py` — `unpack_package()` (§20): reads the
  manifest from a returned package, validates package structure,
  resolves the local workflow, verifies every manifest source id still
  exists locally and that the workflow's fingerprint still matches
  (`FingerprintMismatchError` unless explicitly overridden), resolves
  destinations from local config only, backs up every affected source
  before touching it, applies via full replace, and rolls back from
  backup on any failure during apply.
- `app/cli/main.py` — the §32 CLI: `workflow validate`, `pack`,
  `inspect`, `unpack`. Every subcommand calls straight into the same
  engine functions the earlier phases already built and tested; no
  packaging logic is duplicated here. `main.py` at the repo root
  dispatches into it when given arguments.
- `app/ui/main_window.py` — the §33 PySide6 GUI: `WorkflowListWindow`
  (list + "+ Create Workflow" / Edit opening the §34 editor) and
  `WorkflowDetailWindow` (sources/context status display, an "Edit
  Workflow" button, PACK, UNPACK RETURNED PACKAGE). Every PACK/UNPACK
  button calls straight into `pack_workflow`, `unpack_package`,
  `read_manifest`, `WorkflowManager` — no packaging logic lives in the
  GUI. Source and context checkmarks are disabled/read-only, since
  PACK has no partial-selection concept in the engine for a GUI-only
  toggle to honor.
- `app/ui/workflow_editor.py` — the §34 workflow editor
  (`WorkflowEditorWindow` plus its `_SourceDialog` / `_ArtifactDialog`
  modals). Handles both "+ Create Workflow" and editing an existing
  workflow's name/description and its list of sources and context
  items, each with a browse button and (for sources) a profile
  dropdown populated from `ProfileLoader.list_profile_ids()`. No new
  engine logic: builds a `Workflow` in memory, persists it with
  `WorkflowManager.create()` / `.save()` — the exact calls a
  hand-edited `workflows/*.json` file would already go through.
  `last_sequence` is re-read from disk and preserved across an edit
  rather than reset, and nothing is written until Save, so a cancelled
  editor never touches disk.
- `tests/` — 199 tests across models, fingerprinting, sequence
  integrity, profile loading, rule compilation/matching, filesystem
  scanning, advisory detection, protocol document generation, manifest
  building, archive path safety, the full PACK flow, the full UNPACK
  flow, the CLI (all four subcommands, success and error paths), the
  GUI (list/detail rendering, PACK, UNPACK including the
  workflow-mismatch guard and malformed-package error path), and the
  workflow editor (create, edit-preserves-sequence, add/remove
  source/context, cancel-does-not-persist, duplicate/invalid-id error
  paths) — exercised via real `WorkflowManager`/`ProfileLoader`
  instances, the real shipped profiles, and a real offscreen
  `QApplication` via pytest-qt.

Not yet built: real-world validation (Phase 9).

**Next up: Phase 9, real-world validation.**

---

## 1. What Handoff Is

**Handoff is a workflow-aware development state exchange tool.**

Its immediate purpose is simple:

```text
LOCAL PROJECT
     │
     │ PACK
     ▼
HANDOFF PACKAGE
     │
     ▼
CLAUDE
     │
     │ Development
     ▼
HANDOFF RESPONSE
     │
     │ UNPACK
     ▼
LOCAL PROJECT
     │
     ▼
TEST
```

The deeper abstraction is not ZIP files. It is:

> **A repeatable protocol for transferring development context and
> project state between a developer's environment and an AI coding
> agent.**

The filesystem packaging mechanism is the first implementation of that
idea, not the idea itself.

---

## 2. The Three Layers

```text
                    HANDOFF EXCHANGE
                          │
          ┌───────────────┼───────────────┐
          │               │               │
       PROTOCOL         MANIFEST        PAYLOAD
          │               │               │
    How we interact   What this      Actual project
                     exchange        contents
                     contains
```

- **Protocol** — how developer and AI agent communicate through Handoff.
  Provider-neutral by design; Claude is the first target, not the
  definition. (§3, §18)
- **Manifest** — what a specific package contains: `manifest.json`. (§4)
- **Payload** — the actual repositories and context files: `sources/`,
  `context/`.

This distinction is load-bearing for the architecture: it's why
`Manifest` embeds a `ManifestProtocolRef` (a *reference*) rather than the
protocol document itself, and why `Protocol` is modeled as its own object
in Phase 1 rather than folded into the manifest.

**Implementation status:** Protocol and Manifest are both modeled and
tested (Phase 1). The protocol *document* — the actual text instructing
Claude how to read/return a package — is not yet generated; that's
Phase 3.

---

## 3. Handoff Protocol

The protocol establishes the contract with Claude. It tells the AI:

- what a Handoff exchange is;
- how repositories are identified;
- how files are identified;
- how repository boundaries are preserved;
- what files it should return;
- how new/changed/deleted files are represented;
- how paths should be preserved;
- what it must not return;
- what constitutes a Handoff-compatible response.

```text
Handoff Protocol v1
        │
        ▼
"This is how we exchange development state."
```

Provider-neutral. Future possibilities:

```text
Handoff ↔ Claude
Handoff ↔ GPT/Codex
Handoff ↔ Gemini
Handoff ↔ other coding agents
```

**Implementation status:** `Protocol` model exists (`name`, `version`,
`description`), with `DEFAULT_PROTOCOL = handoff/1.0` shipped.
`app/protocol/generator.py`'s `generate_protocol_document()` now
generates the actual `HANDOFF_PROTOCOL.md` text for it (§18).

---

## 4. Exchange Manifest

`manifest.json` describes the specific exchange:

```json
{
  "format": "handoff",
  "format_version": 1,

  "protocol": {
    "name": "handoff",
    "version": "1.0"
  },

  "workflow": {
    "id": "vontran-claude",
    "name": "Vontran → Claude",
    "fingerprint": "sha256:..."
  },

  "package": {
    "type": "development_handoff",
    "sequence": 17,
    "created_at": "2026-08-22T10:00:00Z"
  },

  "sources": [
    { "id": "backend", "name": "Backend", "archive": "sources/backend.zip" }
  ],

  "context": [
    { "id": "build-plan", "name": "Build Plan", "path": "context/build-plan.md" }
  ]
}
```

The manifest answers *"what exactly am I looking at?"* The protocol
answers *"how are we supposed to interact?"*

**Implementation status:** `Manifest` and all nested entry types are
implemented, validated, and round-trip tested against this exact shape
(verified against a real `to_dict()` output during the protocol-layer
revision).

---

## 5. Workflow Is the Core Domain Object

Handoff is built around **workflows**, not projects. A workflow
represents a repeatable development exchange:

```text
Vontran → Claude

Sources
├── Backend
├── Web
└── Mobile

Context
├── Build Plan
└── Previous Claude Session

Rules
└── Exclusions

Protocol
└── Handoff v1
```

Once configured, the developer never re-makes these decisions.

**Implementation status:** `Workflow` implemented and persisted as JSON.
Note: `Workflow` does not currently carry a per-workflow protocol
assignment — every workflow implicitly uses `DEFAULT_PROTOCOL` until
Phase 3 needs otherwise. This was a deliberate deferral, not an
oversight: nothing in the domain yet requires per-workflow protocol
pinning, and adding the field speculatively risked guessing wrong about
Phase 3's actual needs.

---

## 6. Workflow Model

```text
Workflow
├── id
├── name
├── description
├── sources[]
├── artifacts[]
├── packaging configuration
├── last_sequence
└── fingerprint            (derived, not stored)
```

Persisted as:

```text
workflows/
    vontran-claude.json
```

**Implementation status:** Done, including `add_source`/`add_artifact`
with duplicate-ID rejection, and `get_source`/`get_artifact` lookups.

---

## 7. Source Model

```text
Source
├── id
├── name
├── path
├── profile
└── custom rules
```

Example:

```text
backend → C:\Projects\vontran-backend → Django
web     → C:\Projects\vontran-web     → Next.js
mobile  → C:\Projects\vontran-mobile  → Flutter
```

Git is not required. A source is simply a local directory.

**Implementation status:** Done. ID format restricted to
`^[a-z0-9][a-z0-9-_]*$` since IDs double as filenames, archive member
names, and JSON keys.

---

## 8. Source Identity

Source IDs are protocol-relevant, not just internal bookkeeping. Files
are conceptually identified as:

```text
source_id + relative_path
```

e.g. `backend/api/views.py`, `web/app/page.tsx`, `mobile/lib/main.dart`.
This is how Handoff and the AI agent preserve repository boundaries
across the exchange.

**Implementation status:** ID scheme implemented and validated. The
actual `source_id + relative_path` addressing scheme is exercised for
real once PACK (Phase 4) builds archives.

---

## 9. Local Destination Mapping

Local paths belong to the workflow, not the package:

```text
backend → C:\Projects\vontran-backend
web     → C:\Projects\vontran-web
mobile  → C:\Projects\vontran-mobile
```

A package must never dictate its own extraction destination. This keeps
machine-specific paths out of portable packages and prevents a malicious
or corrupted package from controlling where files land.

**Implementation status:** Enforced structurally — `ManifestSourceEntry`
has exactly three fields (`id`, `name`, `archive`); there is no field to
carry a destination path even by accident. Covered by
`test_manifest_never_contains_absolute_destination_paths_by_construction`.

---

## 10. Workflow Fingerprint

Every workflow has a fingerprint over its package-relevant configuration:
source IDs, per-source profile + custom exclusion rules, and artifact
IDs/categories.

Deliberately **excluded** from the fingerprint: source/artifact `path`
(a destination concern, not an identity concern — see §9), and
`workflow.name` / `last_sequence` (cosmetic / expected to change every
PACK).

At UNPACK:

```text
Package workflow ID + Package fingerprint  →  compare to local workflow
```

| Outcome | Behavior |
|---|---|
| Match | Proceed normally |
| Unknown workflow | Refuse automatic destination resolution |
| Fingerprint mismatch | Warn; require explicit user decision |

Handoff must never silently guess a destination.

**Implementation status:** Done. `compute_fingerprint()` is deterministic
and order-independent (list order doesn't affect the hash), and is
format-tagged (`sha256:<hex>`) so a future algorithm change is
self-describing rather than a silent mismatch. Ten tests cover
determinism, order-independence, path-exclusion, and sensitivity to every
package-relevant change (profile change, added source, changed custom
rule, added artifact).

---

## 11. Sequence Numbers

Each workflow owns its own counter:

```json
{ "last_sequence": 16 }
```

A successful PACK produces `17`, and that exact value appears in three
places that must never diverge:

```text
workflow.last_sequence
manifest.package.sequence
output filename            (vontran-claude-017.zip)
```

**Critical rule:** a failed PACK does not consume a sequence number.

```text
Successful:  16 → 17
Failed:      16 → 16
```

The workflow JSON file is the single source of truth.

**Implementation status:** Done, via a reserve/commit split rather than a
single mutating call:

- `peek_next_sequence(workflow_id)` — read-only, tells a prospective PACK
  what number it would build with. Safe to call repeatedly; no side
  effects.
- `commit_sequence(workflow_id, sequence)` — only advances
  `last_sequence` if `sequence == last_sequence + 1` exactly, and raises
  otherwise. This makes it structurally impossible to skip a number
  (e.g. from a stale peek) or commit twice for one PACK.

Six tests cover this directly, including the exact `16 → 17` / `16 → 16`
scenario from the spec and a three-PACK-in-a-row sequence integrity
check.

---

## 12. Technology Profiles

Rules are externalized into `profiles/*.json`, not hardcoded into the
packaging engine:

```text
profiles/
├── generic.json
├── django.json
├── nextjs.json
└── flutter.json
```

| Profile | Representative exclusions |
|---|---|
| Django | `.venv/`, `venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.mypy_cache/`, `.coverage` |
| Next.js | `node_modules/`, `.next/`, `out/`, `dist/`, `.turbo/`, `coverage/` |
| Flutter | `.dart_tool/`, `build/`, `.flutter-plugins`, `.flutter-plugins-dependencies` |
| Generic | Conservative, technology-agnostic baseline |

**Implementation status:** All four profiles shipped and loadable via
`ProfileLoader`. Recursive matching against a real directory tree is
done — `app/rules/matcher.py`'s `scan_source()` walks a source root,
pruning excluded directories in place rather than filtering after the
fact, and is tested against synthetic Django/Next.js/Flutter trees
built from these exact profiles.

---

## 13. Custom Rules

Sources can layer exclusions on top of their assigned profile:

```text
*.tmp
local.settings.json
generated/
```

**Implementation status:** `Source.exclude` field exists, is validated
(non-empty strings), and is included in the fingerprint (§10) — so
adding a custom rule correctly invalidates old packages' fingerprints.
`app/rules/resolver.py`'s `resolve_source_rules()` now merges it with
the assigned profile's rules (profile rules first, then custom, exact
duplicates dropped) into the list `scan_source()` consumes.

---

## 14. Project Detection

Handoff may advise on likely technology:

```text
manage.py       → looks like Django
pubspec.yaml    → looks like Flutter
next.config.*   → looks like Next.js
package.json    → looks like Node/JavaScript
```

Detection is **advisory only** and cannot override an explicitly assigned
profile:

```text
Detected: Django
Assigned profile: Generic     ← remains authoritative
```

**Implementation status:** Built — `app/rules/detector.py`'s
`detect_technology()`. Checks are ordered so a more specific signal wins
(`next.config.*` before the bare `package.json` fallback), only inspects
the top level of a directory (a marker buried in a nested example app
doesn't count), and is purely read-only — it never writes to a `Source`
or `Workflow`. Wiring the suggestion into an actual "create source" flow
is GUI scope (Phase 7).

---

## 15. Context Artifacts

Supporting files packaged alongside source repositories:

```text
build-plan.md
previous-session.pdf
architecture.md
requirements.pdf
current-task.md
```

Handoff does not need to understand their contents in V1.

**Implementation status:** `Artifact` model done (`id`, `name`, `path`,
`category`), included in the fingerprint by identity (not path — see
§10), validated for existence via `validate_artifact_paths`.

---

## 16. PACK

Non-destructive by design:

```text
Load workflow
      ↓
Validate workflow
      ↓
Validate sources
      ↓
Create temporary workspace
      ↓
Filter/copy sources
      ↓
Copy context
      ↓
Generate protocol
      ↓
Generate manifest
      ↓
Create source archives
      ↓
Create parent archive
      ↓
Validate package
      ↓
Commit sequence
      ↓
Return package
```

Original project directories are never modified.

**Implementation status:** ✅ Built — `app/packaging/pack.py`,
`pack_workflow()`. Follows this flow exactly, using a
`tempfile.TemporaryDirectory` for the workspace. `commit_sequence()` is
called only after the package is written to its final location AND
independently re-opened and validated against its own manifest
(`validate_package()`); any exception at any earlier step deletes the
partial output file and leaves `last_sequence` untouched. Verified by
tests that force a failure (unknown profile, missing source path) and
assert both the sequence counter and the packages directory are
unaffected, plus tests that hash the source tree and artifact file
before/after packing to confirm neither is ever touched.

---

## 17. Package Structure

```text
handoff.zip
│
├── protocol/
│   └── HANDOFF_PROTOCOL.md
│
├── manifest.json
│
├── sources/
│   ├── backend.zip
│   ├── web.zip
│   └── mobile.zip
│
└── context/
    ├── build-plan.md
    └── previous-session.pdf
```

The exact protocol-packaging strategy can evolve, but the
protocol/manifest/payload separation must remain conceptually clear at
every step.

**Implementation status:** ✅ Built — `pack_workflow()` produces exactly
this shape. Verified end-to-end against the real shipped `django.json`
profile (`.venv/` correctly excluded from `sources/backend.zip`) as well
as by dedicated tests asserting each top-level member's presence and, in
the no-artifacts case, the absence of `context/` entirely.

---

## 18. Handoff Protocol Contents

The bundled protocol document should establish:

- this is a Handoff exchange;
- repositories are identified by stable source IDs;
- repository boundaries must be preserved;
- files are identified by `source_id + relative_path`;
- generated dependencies should not be returned unless explicitly
  requested;
- existing paths should be preserved;
- new files must be associated with a source;
- deleted files must be explicitly represented;
- the response must follow the Handoff response structure.

This is the exchange contract — not a build plan, not a project README.

**Implementation status:** Built — `app/protocol/generator.py`'s
`generate_protocol_document()` covers every bullet above, in the same
order, as a checkable section of the generated document. Version-gated:
raises `ValidationError` for a protocol name/version this build doesn't
recognize rather than shipping a package whose `protocol/` directory
silently doesn't match its `manifest.protocol` reference.

---

## 19. Handoff Response

The protocol must define a machine-understandable return structure so
Handoff can determine which source changed, which files are new, which
are deleted, and where they belong:

```text
Claude
   │
   │ Handoff-compatible response
   ▼
Handoff
```

V1 can use archive-based responses. The protocol should be designed so a
future version can support richer response formats without breaking the
core concept.

**Implementation status:** Design constraint captured in the generated
protocol document's "Response structure" section (§18) — organize by
source ID, represent the complete change set per source, archive-based
for v1. Actually *applying* a returned response is Phase 5 (UNPACK)
scope; Phase 3 only had to specify the contract in agent-readable prose.

---

## 20. UNPACK

```text
Select returned package
        ↓
Read manifest
        ↓
Read protocol/version
        ↓
Validate package
        ↓
Resolve workflow
        ↓
Verify fingerprint
        ↓
Resolve local destinations
        ↓
Calculate affected files
        ↓
Create backup
        ↓
Apply changes
        ↓
Verify
```

**Implementation status:** ✅ Built — `app/packaging/unpack.py`,
`unpack_package()`. Follows this flow exactly. `fingerprint_matches` is
used to compare the local workflow's current fingerprint against
`manifest.workflow.fingerprint`; a mismatch raises
`FingerprintMismatchError` unless the caller passes
`allow_fingerprint_mismatch=True`. Verified by tests covering a full
apply round trip, unknown-workflow and removed-source guards, and a
simulated apply failure that confirms rollback leaves local sources
byte-for-byte as they were.

---

## 21. Package Safety

Handoff must never trust arbitrary package paths. Reject:

```text
../../file
```

or equivalent traversal attempts. Never allow a manifest to dictate
`C:\Users\...` or `D:\Projects\...` as an extraction destination.
Destinations always come from local workflow configuration.

**Implementation status:** ✅ Built — `app/packaging/safety.py`'s
`is_safe_archive_member()` / `assert_safe_archive_members()` reject
absolute paths, Windows drive letters, and any `..` traversal
component. Used defensively today by PACK's `validate_package()` (the
package Handoff just wrote should never contain an unsafe name), and
will be the same check UNPACK (Phase 5) runs against untrusted incoming
packages before extracting anything. Destinations always come from
local workflow configuration, never from the manifest — there's no
field to carry one (§9's note still applies).

---

## 22. Backup + Replace

V1 deliberately avoids intelligent merging:

```text
Local state → Backup → Replace/apply
```

If application fails: `Restore backup`. Simpler than Git on purpose —
reliability before sophistication.

**Implementation status:** ✅ Built — `unpack_package()` backs up every
affected source's current contents to a timestamped directory under the
caller-supplied `backup_root` before applying anything, then fully
clears and re-extracts each source from its archive (replace, not
merge). If applying any source raises, every source is restored from
that backup before `UnpackError` propagates. Verified by a test that
monkeypatches the apply step to fail and asserts local source contents
are byte-for-byte unchanged afterward.

---

## 23. Overwrite Confirmation

Before applying, Handoff identifies files that will be replaced:

```text
Backend: 18 affected
Web:      7 affected
Mobile:  12 affected
```

User confirmation is required.

**Implementation status:** Partially built. `unpack_package()` reports
per-source `files_written` counts in its `UnpackResult` once applied,
but this is a post-apply summary, not a pre-apply confirmation gate —
the engine does not pause for approval before writing. An actual
pre-apply "N files will be replaced, continue?" prompt needs a
dry-run/diff step ahead of `_apply_sources()` and is deferred to Phase 6
(CLI) / Phase 7 (GUI presentation), where a confirmation UX actually
exists to answer.

---

## 24. Archive Structure

Each source stays independently identifiable:

```text
sources/
    backend.zip
        manage.py
        config/
        api/
```

Repository boundaries remain intact.

**Implementation status:** Not built. Phase 4.

---

## 25. Core Architecture

```text
handoff/
│
├── app/
│   ├── core/
│   │   ├── models.py        ✅ done
│   │   ├── errors.py        ✅ done
│   │   └── validation.py    ✅ done
│   │
│   ├── workflows/
│   │   ├── loader.py        ✅ done
│   │   ├── manager.py       ✅ done
│   │   └── fingerprint.py   ✅ done
│   │
│   ├── rules/
│   │   ├── loader.py        ✅ done
│   │   └── matcher.py       ⬜ Phase 2
│   │
│   ├── protocol/
│   │   ├── protocol.py      ⬜ Phase 3
│   │   └── generator.py     ⬜ Phase 3
│   │
│   ├── manifests/
│   │   └── manifest.py      ⬜ Phase 3 (model already in core/models.py)
│   │
│   ├── packaging/
│   │   ├── pack.py          ⬜ Phase 4
│   │   ├── unpack.py        ⬜ Phase 5
│   │   ├── archive.py       ⬜ Phase 4
│   │   └── workspace.py     ⬜ Phase 4
│   │
│   └── ui/
│       ├── main_window.py   ⬜ Phase 7
│       ├── workflow_view.py ⬜ Phase 7
│       ├── pack_view.py     ⬜ Phase 7
│       └── unpack_view.py   ⬜ Phase 7
│
├── profiles/                ✅ done (generic, django, nextjs, flutter)
├── workflows/                (user data — empty until a workflow is created)
├── tests/                    ✅ 55 tests, Phase 1 scope
├── main.py                   ✅ stub; real CLI is Phase 6
└── README.md                ✅ done, kept in sync with this plan
```

---

## 26. Technology

```text
Python
PySide6
pathlib
shutil
zipfile
json
tempfile
hashlib
pytest
```

No database. No server. No cloud dependency. No network requirement.

---

## 27. Phase 1 — Core Domain ✅ DONE

Implemented:

```text
Workflow      ✅
Source        ✅
Artifact      ✅
RuleProfile   ✅
Manifest      ✅  (now includes the protocol reference block)
Package       ✅
Protocol      ✅
```

Delivered:

- JSON serialization / deserialization for every model;
- structural validation baked into `__post_init__` (invalid models can't
  be constructed);
- stable, restricted ID format (`^[a-z0-9][a-z0-9-_]*$`);
- atomic workflow persistence (temp-file + `os.replace`, `fsync`'d);
- sequence handling with a reserve/commit split that makes the
  "16→17 success / 16→16 failure" rule structurally enforced, not just
  documented;
- deterministic, order-independent, path-excluding fingerprinting;
- protocol identity modeling (`Protocol`, `ManifestProtocolRef`,
  `DEFAULT_PROTOCOL`).

No GUI. 55 tests, all passing.

---

## 28. Phase 2 — Rule Engine ✅ DONE

Implemented:

```text
CompiledRule / RuleMatcher   ✅  (app/rules/matcher.py)
scan_source()                ✅  (app/rules/matcher.py)
merge_rules()                 ✅  (app/rules/matcher.py)
detect_technology()          ✅  (app/rules/detector.py)
resolve_source_rules()        ✅  (app/rules/resolver.py)
```

Delivered:

- profile-rule matching (directory names, filenames, glob patterns,
  relative anchored paths) against a real filesystem tree, with a
  documented anywhere-vs-anchored distinction (an interior `/` anchors a
  rule to the source root instead of matching that suffix at every
  depth — this is what keeps a source-relative rule like
  `public/generated/` from also excluding `vendor/public/generated/`
  three levels down);
- recursive traversal (`scan_source`) that prunes excluded directories
  in place so `os.walk` never descends into them — verified by planting
  a file inside a chmod'd-unreadable excluded directory and confirming
  no error is raised;
- `merge_rules()` layering a source's custom `exclude` list on top of
  its assigned profile's rules, order preserved, exact duplicates
  dropped;
- advisory project-type detection (`manage.py` → Django, `pubspec.yaml`
  → Flutter, `next.config.*` → Next.js checked before the bare
  `package.json` fallback) per §14, explicitly non-authoritative over an
  assigned profile and read-only;
- `resolve_source_rules()` tying `Source.profile` + `Source.exclude`
  together into the merged list `scan_source` consumes — this is the
  exact function PACK (Phase 4) will call once per source.

Tested against synthetic project trees (Django/Next.js/Flutter), not
real repositories, so tests stay fast and hermetic. 96 tests total (up
from 55), all passing except one environment-dependent skip (the
unreadable-directory check can't be enforced when the suite runs as
root, where `chmod` is frequently a no-op).

**Note recorded during implementation:** `scan_source`'s docstring
promises deterministic order *per directory*, not a single global
lexicographic sort of the flattened result — root-level entries
legitimately precede subdirectory entries even where they'd otherwise
sort later, since `os.walk` yields a directory's own sorted entries
before descending into its sorted subdirectories. The original Phase 2
test suite asserted full global sort, which was a stricter guarantee
than the implementation actually makes (or needs to make — PACK only
needs *reproducibility*, not lexicographic order). The test was
corrected to check for run-to-run determinism instead.

---

## 29. Phase 3 — Protocol + Manifest ✅ DONE

Built the actual Handoff exchange layer on top of the Phase 1 models:

```text
Protocol specification        ✅  (Protocol model, Phase 1)
        ↓
Protocol generator/loader     ✅  (app/protocol/generator.py)
        ↓
Manifest generation           ✅  (app/manifests/builder.py)
        ↓
Package metadata               ✅  (ManifestPackageInfo, wired for real)
```

Delivered:

- `generate_protocol_document()` — renders `HANDOFF_PROTOCOL.md` from a
  `Protocol` identity, covering every §18 requirement (exchange
  identity, source-ID addressing, `source_id + relative_path` file
  identity, excluded generated files, preserved paths, new-file source
  association, explicit deletions, response structure). Version-gated
  against a small registry of protocol versions this build actually
  knows how to generate text for, rather than rendering something
  generic for an unrecognized version.
- `build_manifest()` — pure function: `Workflow` + explicit `sequence` +
  `Protocol` → `Manifest`. No filesystem access, no side effects.
- `build_manifest_for_workflow()` — the function Phase 4's PACK will
  actually call: reloads the workflow fresh from a `WorkflowManager`
  (so the fingerprint reflects what's persisted, not a possibly-stale
  in-memory copy), peeks — never commits — the next sequence number, and
  builds the manifest from both.
- The in-package naming convention PACK will reuse:
  `sources/{source.id}.zip`, `context/{artifact.id}{original-extension}`.

Verified against the exact §4 example shape end-to-end (`Workflow` →
`build_manifest_for_workflow` → `manifest.to_dict()` matches field-for-
field, including `sources/backend.zip` and `context/build-plan.md`).
`manifest.protocol` matches the workflow's (currently implicit, per §5)
assigned protocol by construction — `build_manifest` defaults to
`DEFAULT_PROTOCOL` and only produces a different reference if the caller
explicitly passes one. `manifest.package.sequence` is verified to match
what `WorkflowManager.commit_sequence()` will actually record when
called with that same value. 31 new tests (protocol generator + manifest
builder), 127 total.

---

## 30. Phase 4 — PACK ✅ DONE

```text
Workflow → Filtered workspace → Protocol → Manifest → Source ZIPs → Context → Parent ZIP
```

Tested: exclusions actually exclude (profile + layered custom rules);
repository structure survives zipping; context files land correctly (and
are correctly omitted when there are no artifacts); manifest + protocol
are present and valid (`manifest.json` round-trips to an equal
`Manifest`, protocol doc starts correctly); package is structurally
valid (`validate_package()` exercised both via a real PACK run and
standalone against hand-built bogus archives); sequence is only
committed after full success — exercising `WorkflowManager.commit_sequence`
for real, with dedicated tests forcing a missing-source-path and an
unknown-profile failure and asserting `last_sequence` stays at 0 and no
partial package file is left behind; original source directories and
artifact files are provably untouched (hash-compare before/after). 26
new tests (`test_packaging_safety.py` + `test_pack.py`), 153 total.

---

## 31. Phase 5 — UNPACK ✅ DONE

```text
Package → Protocol validation → Manifest validation → Workflow validation
        → Fingerprint validation → Destination resolution → Backup → Apply
```

Tested: matching workflows apply cleanly end-to-end; mismatched
fingerprints raise `FingerprintMismatchError` and touch nothing, with an
explicit `allow_fingerprint_mismatch=True` override path also tested;
unknown workflows and manifest sources no longer present locally raise
`WorkflowMismatchError`; malformed packages (missing manifest) and
**archive path traversal** (the `../../file` case from §21, both at
manifest-read time and inside a source's inner archive) are rejected
before any write; backup creation and rollback-on-simulated-failure
(local contents provably byte-for-byte unchanged after a forced apply
failure); replace-not-merge is exercised directly — a file present
locally but absent from the returned archive is confirmed deleted after
apply, matching §22. Full manifest-declared new/changed/deleted-per-file
tracking (§19's richer response format) remains future scope; V1
correctly treats the returned archive as authoritative for the whole
source, per §22's "replace, not merge" decision. 10 new tests
(`test_unpack.py`), 163 total.

---

## 32. Phase 6 — CLI ✅ DONE

```text
handoff workflow validate
handoff pack <workflow>
handoff inspect <package>
handoff unpack <package>
```

Must call the exact same engine functions the GUI (Phase 7) calls —
no parallel packaging logic.

**Implementation status:** ✅ Built — `app/cli/main.py`. `workflow
validate` calls `validate_workflow` / `validate_source_paths` /
`validate_artifact_paths` directly; `pack` calls `pack_workflow`;
`inspect` calls the newly-public `read_manifest()` (factored out of
UNPACK's internals so inspection doesn't require resolving a local
workflow at all); `unpack` calls `unpack_package`, including
`--allow-fingerprint-mismatch` as a pass-through flag for the existing
override parameter. `HandoffError` and subclasses are caught once at
the top level and printed to stderr with exit code 1; nothing below the
CLI layer needed a try/except added for CLI purposes. Verified against
the real shipped rule profiles (not test doubles) and a real
`WorkflowManager`-backed workflow store for every subcommand's success
and error paths, including a full pack → simulate-Claude-edit → unpack
round trip run through `main()` end-to-end. 13 new tests
(`test_cli.py`), 176 total.

---

## 33. Phase 7 — PySide6 GUI ✅ DONE

Intentionally thin — a presentation layer over Phases 1–6, nothing more:

```text
Workflows
  Vontran → Claude
  BizYangu → Claude
  [+ Create Workflow]
```

```text
Vontran → Claude

Sources          Context
✓ Backend        ✓ Build Plan
✓ Web            ✓ Previous Session
✓ Mobile

     [ PACK ]
     [ UNPACK RETURNED PACKAGE ]
```

No dashboard, no analytics, no productivity chrome.

**Implementation status:** ✅ Built — `app/ui/main_window.py`:
`WorkflowListWindow` (workflow list + Open + Create Workflow) and
`WorkflowDetailWindow` (sources/context status display + PACK / UNPACK
RETURNED PACKAGE), matching the two screens above exactly. Every
PACK/UNPACK button calls straight into the same `pack_workflow` /
`unpack_package` / `read_manifest` / `WorkflowManager` functions the
CLI (Phase 6) already calls — no packaging logic lives in the GUI. The
source/context checkmarks are disabled, not interactive: PACK has no
partial-selection concept anywhere in the engine, and the build plan
explicitly forbids a GUI-only "parallel packaging logic" path, so the
checkboxes communicate configured status only. "+ Create Workflow" was
a stub pointing at hand-editing `workflows/*.json` when this phase
shipped; §34 replaced that stub with a real guided editor. Verified
against the real shipped profiles and a real `WorkflowManager`-backed
workflow store, including a full PACK → UNPACK round trip driven
through the actual widget tree (not mocked), with only the modal
`QFileDialog` stubbed since it can't be driven headlessly.
`tests/conftest.py` sets `QT_QPA_PLATFORM=offscreen` automatically
when no display is available, without touching an explicit value on a
real desktop run. 12 new tests (`test_ui_main_window.py`), 188 total.

---

## 34. Phase 8 — Workflow Editor (Create & Edit) ✅ DONE

§33 shipped with "+ Create Workflow" as a stub pointing at hand-editing
JSON files under `workflows/`. This phase replaces that stub with a
real guided editor, reachable two ways:

```text
Workflows
  Vontran → Claude
  BizYangu → Claude
  [+ Create Workflow]     ← opens the editor, blank
```

```text
Vontran → Claude
...
     [ Edit Workflow ]    ← opens the editor, pre-filled
     [ PACK ]
     [ UNPACK RETURNED PACKAGE ]
```

The editor screen itself:

```text
Create Workflow                    (or: Edit — Vontran → Claude)

ID:            [ vontran        ]  (locked once created)
Name:          [ Vontran → Claude ]
Description:   [                ]

Sources                    Context
  Backend  (/path)           Build Plan  (/path)
  Web      (/path)
  [+ Add]  [Remove]          [+ Add]  [Remove]

     [ Save ]  [ Cancel ]
```

Adding/editing a source or context item opens a small modal: name,
path (with a Browse… folder/file picker), and — for sources — a
profile dropdown populated from the real shipped `profiles/*.json`
files.

**No new engine logic.** `WorkflowManager.create()` and `.save()`
already existed (Phase 1); this phase is a form in front of them.
Edits are held on an in-memory `Workflow` copy and only written to
disk on Save, so closing the editor without saving never touches
`workflows/*.json`. Editing preserves `last_sequence` by re-reading it
from the stored workflow rather than trusting the in-memory copy —
the sequence counter is a PACK-integrity concern (§9), not something a
naming/sources form should ever reset. IDs are immutable once created,
same as the underlying model's identity semantics.

**Implementation status:** ✅ Built —
`app/ui/workflow_editor.py`: `WorkflowEditorWindow` (create-or-edit
form, add/edit/remove lists for sources and context) plus its
`_SourceDialog` / `_ArtifactDialog` modal helpers. Wired into
`app/ui/main_window.py` — "+ Create Workflow" and a new "Edit
Workflow" button on the detail screen both open it. Verified against a
real `WorkflowManager`, including a full create → PACK → edit
(rename + add source) → PACK again → UNPACK round trip run end-to-end
outside the test suite, confirming `last_sequence` advances correctly
across an edit and the second package picks up the newly added source.
11 new tests (`test_workflow_editor.py`), 199 total.

**Addendum — per-workflow PACK destination:** originally PACK always
wrote to the repo's own `packages/` folder, hardcoded in both the CLI
(`DEFAULT_PACKAGES_DIR`, overridable only via `--output-dir`) and the
GUI (`DEFAULT_PACKAGES_DIR`, not overridable at all from the GUI). Per
user feedback, the editor now has a "Pack to:" field (with a Browse…
picker) that sets `Workflow.package_dir` — a local destination concern,
same category as `source.path`, deliberately excluded from the
fingerprint (`app/workflows/fingerprint.py`) and never written into a
package's manifest. Precedence, identical on both surfaces: an
explicit CLI `--output-dir` wins, then `workflow.package_dir` if set,
then the existing repo-root default — so workflows created before this
addendum (`package_dir` absent from their JSON, loaded as `None`) keep
packing to exactly the same place they always did. 8 new tests across
`test_models.py`, `test_workflow_editor.py`, `test_ui_main_window.py`,
and `test_cli.py`; 212 total. Verified end-to-end outside the test
suite: created a workflow with a custom `package_dir` via the GUI,
packed it via the CLI with no `--output-dir` flag, confirmed the
package landed in the chosen folder and the repo's default `packages/`
was never even created.

---

## 35. Phase 9 — Real-World Validation ⬅ NEXT

Run the full cycle against Vontran (or another real multi-repo project):

```text
PACK → Claude → modify project → return Handoff package → UNPACK → run/test
```

Success criterion: not "did the ZIP work" but **"did the developer stop
manually moving files around."**

---

## 36. Implementation Order — Locked

```text
1. Core Models          ✅ DONE
2. Rule Engine           ⬅ NEXT
3. Protocol + Manifest
4. PACK
5. UNPACK
6. CLI
7. PySide6 GUI
8. Real-world validation
```

Engine first. GUI last. Do not reorder to chase a demo.

---

## 37. Testing Priorities

**Sequence integrity** (done): `16 → 17` on success, `16 → 16` on
failure, no double-commit, no skipped numbers.

**Fingerprint integrity** (done): same configuration → same fingerprint;
any package-relevant change → different fingerprint; irrelevant changes
(path, name, sequence) → unchanged fingerprint.

**Package safety** (pending Phase 4/5): valid package accepted;
malformed package rejected; path traversal rejected; unknown workflow
blocked; mismatch warned, never silently resolved.

**Round trip** (pending Phase 4/5): `PROJECT → PACK → UNPACK → EXPECTED
STATE`, verified by direct filesystem comparison, not just "no exception
was raised."

---

## 38. V1 Safety Contract

Handoff MUST:

1. Never modify source files during PACK.
2. Never silently overwrite.
3. Never trust package-provided destination paths.
4. Reject unsafe archive paths.
5. Validate before extraction.
6. Verify workflow identity.
7. Verify fingerprint.
8. Back up before replacement.
9. Support rollback after failed application.
10. Never silently guess an ambiguous destination.

Items 1, 3, and (structurally) 6/7 are already enforced by Phase 1 code
and tests. The rest activate as Phases 2–5 land.

---

## 39. Future: Workflow Tracking

Beyond individual exchanges, a project could eventually track:

```text
Project
├── Workflow
├── Objectives
├── Development Sessions
├── Handoffs
├── Project States
├── Decisions
├── Changes
└── Milestones
```

An individual exchange becomes:

```text
Handoff #017
Before State → Context → Task → Claude Session → Response → After State
```

Turning Handoff from a packaging utility into a development
workflow/state system. **Not V1.** The V1 data model should simply avoid
foreclosing it — which is part of why `Workflow`/`Package` were kept as
independent, composable dataclasses rather than one monolithic object.

---

## 40. Future: Handoff API

```text
Vontran → Task/objective/context → Handoff API → Development state + protocol
   → AI Agent → Result → Handoff API → Updated state → Vontran
```

Vontran asks *"what am I trying to accomplish?"*; Handoff answers
*"what development state needs to go to the agent, and how do we safely
bring the result back?"* **Future architecture, not V1 scope.**

---

## 41. Future: Provider Independence

```text
Agent
├── Claude
├── GPT
├── Gemini
└── Other
```

The generated protocol may optimize for Claude's practical workflow
first, but the underlying Handoff specification stays provider-neutral.
This is already reflected in Phase 1: `Protocol` has no Claude-specific
fields.

---

## 42. What We Are NOT Building Yet

Claude API integration · automatic Claude sessions · Git merge engine ·
project timeline/analytics · Vontran integration · cloud sync · remote
agents · autonomous development · distributed Handoff nodes ·
collaboration · AI conflict resolution.

These are consequences of a successful core product, not prerequisites
for it.

---

## 43. Definition of Done (V1)

The developer configures a workflow once, then:

**PACK** produces `handoff.zip` containing `protocol/`, `manifest.json`,
`sources/`, `context/` — Claude can understand what kind of exchange it's
receiving and how to return it.

**UNPACK**, given a Handoff-compatible response, identifies the
workflow, verifies protocol + manifest + fingerprint, identifies affected
sources/files, resolves local destinations, backs up, applies, and can
roll back on failure.

The developer no longer performs the manual filesystem choreography this
project set out to eliminate.

---

## 44. The Actual Product Loop

```text
PLAN → PACK → CLAUDE → UNPACK → TEST → (repeat)
```

Handoff removes everything that used to sit *between* those five
meaningful activities.

---

## 45. Long-Term Product Direction

> **Handoff becomes a protocol and state layer for moving development
> work between humans, AI agents, tools, and eventually organizational
> systems.**

The first version is simply: *"Pack my project. Give it to Claude. Bring
it back safely."* We are building the smallest useful implementation of
the underlying idea, while keeping the architecture from foreclosing the
larger one.

---

## Canonical Product Definition

**Handoff** is a local-first, workflow-aware development handoff system
that establishes a structured protocol for exchanging project state,
context, and changes between a developer's local environment and AI
coding agents.

**V1:** filesystem handoff, protocol-aware.
**Built so far:** the domain model everything else stands on.
**Next:** teaching it to actually read a directory tree.
**Future:** development workflow/state infrastructure.
