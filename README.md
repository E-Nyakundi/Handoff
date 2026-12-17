
# Handoff

Handoff is a local-first Python application for packaging development work into a structured handoff and applying a returned package back to local repositories. It models a handoff as three connected layers:

- a versioned protocol describing how an AI coding agent should read and return work;
- a JSON manifest describing the workflow, package sequence, source archives, and context files; and
- the source/context payload stored in ZIP archives.

The initial implementation provides a command-line interface and a PySide6 desktop interface. It supports workflow configuration, exclusion-aware source scanning, deterministic package manifests, sequence tracking, archive safety checks, fingerprint verification, pre-apply backups, and rollback on failed unpack operations.

This repository contains a working V1 engine and GUI for the core packaging loop. Real-world agent integration and the proposed workflow-tracking/API layers have not been implemented.

## Executive overview

Handoff does not connect directly to an AI provider, store work in a database, or run a remote service. It operates on local workflow JSON files and local source directories.

The main loop is:

```text
Configure workflow
        |
        v
      PACK
        |
        v
handoff ZIP + manifest + protocol
        |
        v
AI coding agent
        |
        v
returned package
        |
        v
     UNPACK
        |
        v
local source replacement
```

PACK is non-destructive with respect to the original sources: it scans a source, applies exclusion rules, writes filtered files into temporary/source ZIP files, and builds a parent ZIP. UNPACK validates the returned package, resolves destinations from the local workflow, creates a backup, then replaces each destination directory with the package's source archive.

## Problem statement and motivation

Moving development context between a local project and an AI coding agent often requires manual archive creation, file selection, path mapping, and restoration. Handoff addresses that boundary with a repeatable workflow format and a package contract.

The implemented goal is narrower than a general source-control or merge system:

- package the same configured sources repeatedly;
- exclude generated and temporary directories according to technology profiles;
- attach supporting context files;
- identify repositories by stable source IDs rather than machine-specific paths;
- prevent a package from writing to paths supplied inside the archive;
- detect workflow configuration drift;
- back up local sources before a destructive replace.

## Intended users and use cases

Handoff is intended for developers who:

- maintain multiple repositories that participate in one task;
- routinely send project context to an AI coding agent;
- need context files and repository boundaries preserved;
- want a local, auditable workflow and package sequence;
- are comfortable with ZIP-based transfer and full-directory replacement.

Example workflow:

1. Create or edit a workflow.
2. Add backend, web, mobile, or brand source directories.
3. Assign technology-specific exclusion profiles.
4. Add build plans, session notes, or other context files.
5. PACK all configured sources into a numbered ZIP.
6. Provide the package and its bundled protocol document to a coding agent.
7. Inspect or apply the returned package with UNPACK.

## Features and capabilities

### Implemented

- Workflow create, edit, list, load, validate, and save operations.
- Sources and context artifacts identified by stable, lowercase-compatible IDs.
- Technology profiles for generic, Django/Python, Next.js/Node, and Flutter projects.
- Profile exclusions plus source-specific exclusions.
- Advisory project-type detection for Flutter, Django, Next.js, and generic Node/JavaScript marker files.
- Deterministic source walking and file ordering.
- Nested and ZIP-safe source payload generation.
- JSON package manifests and generated `HANDOFF_PROTOCOL.md`.
- Monotonically increasing per-workflow package sequences.
- Atomic workflow JSON writes and sequence commits.
- CLI commands for validation, packing, manifest inspection, and unpacking.
- PySide6 workflow list, detail, and workflow editor windows.
- Package archive safety checks.
- Local workflow resolution and fingerprint mismatch protection.
- Timestamped backups for all affected source directories.
- Rollback of source directories after a failed apply.

### Not implemented

- Direct Claude/OpenAI/Gemini/API integration or automatic AI sessions.
- Parsing a custom “new/modified/deleted file” response and applying only a diff.
- Git-aware merge or conflict resolution.
- Automatic overwrite confirmation before UNPACK.
- A database, HTTP server, cloud synchronization, or remote agent transport.
- Workflow tracking, objectives, session history, or milestone management.
- Packaging or release metadata such as `pyproject.toml`, `setup.py`, or `requirements.txt`.

The build plan describes several of these as future work. They should be distinguished from the implemented V1 behavior.

## Current implementation status

The repository implements build-plan phases 1–8:

| Area | Status |
|---|---|
| Core models and validation | Implemented |
| Rule profiles and scanning | Implemented |
| Project-type detection | Implemented as advisory only |
| Protocol and manifest generation | Implemented |
| PACK | Implemented |
| UNPACK | Implemented with replace semantics |
| CLI | Implemented |
| PySide6 GUI | Implemented |
| Workflow editor | Implemented |
| Real-world validation | Outstanding |

The test suite is currently the primary evidence of implementation completeness. A full offscreen run reports **212 passed and 1 skipped**.

One build-plan item is only partially implemented: UNPACK has a post-apply source/file count summary, but no pre-apply confirmation prompt. It also does not implement the change-set response format described by the generated protocol as a parser or diff engine.

## Technology stack

| Component | Technology |
|---|---|
| Language | Python |
| Desktop UI | PySide6/Qt |
| Archive format | Python `zipfile` with DEFLATE |
| Workflow/configuration storage | JSON files |
| Filesystem operations | `pathlib`, `shutil`, `tempfile`, `os` |
| Fingerprinting | SHA-256 |
| Testing | pytest, pytest-qt |
| External services | None |
| Database | None |

The repository does not declare an exact supported Python version or pinned dependencies in a package manifest. The test environment used for verification was Python 3.12.3.

## Architecture and system design

```mermaid
flowchart TD
    CLI["CLI\napp/cli/main.py"]
    GUI["PySide6 GUI\napp/ui"]
    WM["WorkflowManager\nworkflows/*.json"]
    WL["ProfileLoader\nprofiles/*.json"]
    PACK["PACK engine\napp/packaging/pack.py"]
    UNPACK["UNPACK engine\napp/packaging/unpack.py"]
    MF["Manifest builder"]
    SG["Source scanner"]
    ZIP["Handoff ZIP"]
    FP["SHA-256 workflow fingerprint"]

    CLI --> WM
    CLI --> WL
    GUI --> WM
    GUI --> WL
    WM --> PACK
    WL --> SG
    SG --> PACK
    FP --> MF
    MF --> PACK
    PACK --> ZIP
    ZIP --> UNPACK
    UNPACK --> WM
```

The engine is destination-oriented in memory and I/O-boundary-oriented on disk:

- dataclasses validate the domain model;
- `WorkflowManager` owns workflow JSON and the sequence counter;
- profile loading and rule matching are separate from source scanning;
- manifest construction is pure apart from reading the workflow fingerprint input;
- PACK assembles temporary files and only creates the final package;
- UNPACK validates before writing and then performs backup/replace/rollback;
- CLI and GUI both call the same engine functions.

This separation keeps packaging logic out of the presentation layers and gives both interfaces the same sequence and safety behavior.

## Repository structure

```text
.
├── app/
│   ├── cli/main.py             # CLI argument parsing and command output
│   ├── core/                   # Dataclasses, exceptions, validation
│   ├── manifests/builder.py    # Manifest and package-name construction
│   ├── packaging/
│   │   ├── pack.py             # Parent ZIP assembly and post-build validation
│   │   ├── safety.py           # Archive-member path safety
│   │   └── unpack.py           # Package inspection, backup, replace, rollback
│   ├── protocol/generator.py   # Generates HANDOFF_PROTOCOL.md
│   ├── rules/                  # Profile loading, matching, resolution, detection
│   ├── ui/                     # PySide6 list/detail/editor windows
│   └── workflows/              # JSON persistence, fingerprint, sequence manager
├── profiles/
│   ├── generic.json
│   ├── django.json
│   ├── nextjs.json
│   └── flutter.json
├── workflows/
│   └── *.json                  # Local workflow definitions
├── tests/                      # pytest and pytest-qt coverage
├── backups/                    # Runtime/default backup location and repository sample data
├── HANDOFF_BUILD_PLAN.md       # Detailed implementation/build-plan record
├── main.py                     # No-argument workflow summary or CLI dispatch
└── README.md
```

There is no `packages/` directory in the repository snapshot. It is created at runtime when a package is written to the default package destination.

## Workflow data model

The primary persistent object is `Workflow`.

```text
Workflow
├── id
├── name
├── description
├── last_sequence
├── package_dir
├── sources[]
│   ├── id
│   ├── name
│   ├── path
│   ├── profile
│   └── exclude[]
└── artifacts[]
    ├── id
    ├── name
    ├── path
    └── category
```

Workflow IDs, source IDs, artifact IDs, and profile IDs are restricted to lowercase letters, digits, hyphens, and underscores. An ID must begin with a lowercase letter or digit. Source and artifact IDs must be unique within a workflow.

Paths are local configuration data. Source and artifact paths are not included in package manifests or workflow fingerprints.

## Exclusion rules

Profiles are JSON files containing ordered exclusion strings. Profiles are merged with source-specific exclusions, preserving profile order and removing exact duplicates.

Rule behavior:

- `node_modules/` excludes a directory and descendants at any depth.
- `*.pyc` excludes matching basenames at any depth.
- `.flutter-plugins` excludes a matching basename at any depth.
- `android/.gradle/` is anchored at the source root.
- Rules containing an interior slash are rooted at the source directory.
- Matching is case-sensitive across platforms.

The scan prunes excluded directories during `os.walk()` instead of descending into them. The final source archive contains relative POSIX paths, without the absolute source root.

The shipped profiles cover:

- `.git/`, `.DS_Store`, temporary/log files, and secret-like environment files in the generic profile;
- Python virtual environments, caches, bytecode, SQLite, static files, and media in Django;
- Node dependencies, framework/build output, coverage, and deployment caches in Next.js;
- Flutter/Dart tool caches and generated build/platform directories.

The environment-file exclusions are packaging rules; Handoff does not inspect, validate, or report whether a source contains credentials.

## Package format

A package is a parent ZIP named:

```text
<workflow-id>-<three-digit-sequence>.zip
```

For example:

```text
vontran-006.zip
```

The package layout is:

```text
handoff.zip
├── manifest.json
├── protocol/
│   └── HANDOFF_PROTOCOL.md
├── sources/
│   └── <source-id>.zip
└── context/
    └── <artifact-id><original-extension>
```

Context and source directories are omitted when there are no corresponding entries.

### Manifest

`manifest.json` contains:

- format and format version;
- protocol name and version;
- workflow ID, name, and SHA-256 fingerprint;
- package type, sequence, and UTC creation timestamp;
- source ID/name/archive mappings;
- context ID/name/package-path mappings.

The manifest intentionally carries no absolute local source or destination paths.

## Workflow fingerprint

The fingerprint is SHA-256 over a canonical JSON representation containing:

- workflow ID;
- source ID, name, profile, and custom exclusion rules;
- artifact ID, name, and category.

The fingerprint is stable across source ordering and custom rule ordering. It deliberately excludes:

- source or artifact local paths;
- workflow name and description;
- `last_sequence`;
- package destination.

UNPACK compares the package fingerprint with the current local workflow. A mismatch raises `FingerprintMismatchError` unless the caller explicitly provides `--allow-fingerprint-mismatch` in the CLI. The GUI does not expose that override.

## PACK flow

```mermaid
sequenceDiagram
    participant User
    participant Engine
    participant Workflow as Workflow JSON
    participant Temp as Temporary workspace
    participant ZIP as Output package

    User->>Engine: pack(workflow_id)
    Engine->>Workflow: Load and validate
    Engine->>Workflow: Peek next sequence
    Engine->>Temp: Generate protocol document
    Engine->>Temp: Scan sources and create source ZIPs
    Engine->>Temp: Copy context files
    Engine->>Temp: Write manifest
    Engine->>ZIP: Build parent ZIP
    Engine->>ZIP: Re-open and validate structure
    Engine->>Workflow: Commit sequence only after success
```

PACK validates source directories and context files before assembly. A failed package build removes the partial output file and leaves `last_sequence` unchanged. Sequence changes happen only after the final package has been reopened and validated against its manifest.

## UNPACK flow

UNPACK reads the manifest, validates the outer and inner archives, resolves the local workflow, verifies the workflow fingerprint, resolves destinations from local workflow JSON, creates backups, and replaces each source.

```mermaid
flowchart TD
    A[Read manifest] --> B[Validate package structure]
    B --> C{Local workflow exists?}
    C -->|No| X[Workflow mismatch]
    C -->|Yes| D{Fingerprint matches?}
    D -->|No| Y[Fingerprint mismatch\nor explicit override]
    D -->|Yes| E[Resolve local source paths]
    E --> F[Back up every affected source]
    F --> G[Clear and extract source archive]
    G --> H{Apply succeeded?}
    H -->|Yes| I[Return source counts]
    H -->|No| J[Restore every source from backup]
```

UNPACK applies full source archives as replace operations. It clears an entire local destination and extracts the archive into it; it does not merge file-level changes or preserve excluded directories as a separate merge step.

Before applying:

- backup directory: `<backup_root>/<workflow-id>-<sequence>-<timestamp>/<source-id>/`;
- every manifest source must correspond to a source in the local workflow;
- local destinations always come from local configuration;
- the package cannot supply absolute or traversal-based destinations.

If extraction fails, every destination is restored from that backup and `UnpackError` describes the rollback.

## APIs and integrations

Handoff has no network APIs or external provider integrations in V1.

Internal Python entry points include:

- `app.cli.main.main(argv)`
- `app.ui.main_window.main(argv)`
- `pack_workflow(...)`
- `read_manifest(...)`
- `unpack_package(...)`
- `WorkflowManager`
- `ProfileLoader`

The package protocol is provider-neutral, but no provider SDK is implemented. The generated protocol document discusses Claude and coding-agent responses but does not communicate with Claude itself.

## Security and reliability considerations

**Archive traversal protection:** every outer archive member is checked for absolute paths, Windows drive prefixes, and `..` path components. The same check is applied to source archives before extraction.

**Destination trust:** package manifests do not contain local destination paths. UNPACK maps source IDs to the configured local workflow only.

**Workflow identity:** packages must reference an existing local workflow ID and cannot be silently applied to a different workflow.

**Package structure:** PACK reopens its output and validates required manifest, protocol, source, and context members. UNPACK validates the package again before applying it.

**Sequence integrity:** a successful PACK commits `last_sequence`; a failed PACK leaves it unchanged and removes partial output.

**Atomic workflow persistence:** workflow JSON is written to a temporary file in the target directory and atomically renamed.

**Backup and rollback:** sources are copied before replacement and restored when apply fails.

**Replace semantics:** UNPACK intentionally clears destinations completely. This can remove generated directories that are not contained in the package. That is why backups and use against regenerable content are important safety expectations.

**Known security gap:** the repository has no explicit encrypted storage, credential handling, signature, or package authenticity mechanism. It validates structure and paths but cannot prove who created a package or whether a trusted artifact was modified after transfer.

## Installation and setup

The repository is Python-only and has no checked-in dependency manifest or console-script setup.

From the repository root:

```bash
python -m venv .venv

# Linux/macOS
source .venv/bin/activate

# Windows PowerShell
# .venv\Scripts\Activate.ps1

python -m pip install pytest pytest-qt PySide6
```

The runtime engine also uses Python standard-library modules. PySide6 is required to launch the GUI. The test dependencies are pytest and pytest-qt.

Because dependency versions are not pinned, there is no repository-defined lock or supported-version matrix.

## Configuration

Handoff reads configuration from:

- `<repo>/workflows/*.json`;
- `<repo>/profiles/*.json`.

Important paths and names are configurable through CLI arguments or workflow fields:

| Setting or option | Purpose |
|---|---|
| `--workflows-dir` | Override the workflow JSON directory |
| `--profiles-dir` | Override the rule-profile directory |
| `--output-dir` | Override the package output directory for one PACK |
| `--backup-dir` | Override the UNPACK backup directory |
| `workflow.package_dir` | Workflow-specific package destination |
| `workflow.sources[].path` | Local source directory |
| `workflow.sources[].profile` | Profile ID |
| `workflow.sources[].exclude` | Source-specific exclusion rules |
| `workflow.artifacts[].path` | Local context file |

If neither `--output-dir` nor `workflow.package_dir` is set, the CLI uses `<repo>/packages`. The GUI uses `<repo>/packages` or the workflow-specific `package_dir`.

The GUI uses `<repo>/backups` as its backup root. The CLI defaults to that same directory but accepts `--backup-dir`.

No environment variables are currently required by the application. `QT_QPA_PLATFORM=offscreen` is a test/headless Qt setting used by the test suite and not a runtime application configuration option.

## Usage

List the workflow summary:

```bash
python main.py
```

Show CLI help:

```bash
python main.py --help
```

Validate a workflow:

```bash
python main.py workflow validate <workflow-id>
```

PACK a workflow:

```bash
python main.py pack <workflow-id>
```

PACK to a specific directory:

```bash
python main.py pack <workflow-id> --output-dir /path/to/packages
```

Inspect a package manifest:

```bash
python main.py inspect /path/to/package.zip
```

UNPACK a returned package:

```bash
python main.py unpack /path/to/package.zip
```

UNPACK with a custom backup directory:

```bash
python main.py unpack /path/to/package.zip --backup-dir /path/to/backups
```

Explicitly allow a workflow fingerprint mismatch:

```bash
python main.py unpack /path/to/package.zip --allow-fingerprint-mismatch
```

Override workflow/profile directories:

```bash
python main.py \
  --workflows-dir /path/to/workflows \
  --profiles-dir /path/to/profiles \
  workflow validate <workflow-id>
```

Launch the GUI:

```bash
python -m app.ui.main_window
```

The GUI can list and open workflows, create/edit workflows, add/remove sources and context items, select an output destination, PACK, and UNPACK a selected ZIP.

## Testing and validation

Run the complete suite with the Qt platform set to offscreen for headless environments:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

The suite covers:

- dataclass and ID validation;
- workflow JSON load/save and sequence integrity;
- fingerprint stability;
- profile loading and resolution;
- exclusion compilation and source walking;
- advisory project detection;
- manifest construction;
- archive traversal protection;
- full PACK and package validation;
- full UNPACK, mismatch rejection, and rollback;
- CLI success and error paths;
- PySide6 workflows and workflow editor;
- package output precedence.

The tests include an environment-dependent skip for unreadable-directory checks when the suite runs as a privileged user.

## Deployment and infrastructure

There is no server deployment configuration, Docker setup, CI workflow, database migration, or cloud infrastructure in the repository snapshot.

The current supported deployment model is a local Python installation on the machine that owns the source directories. The desktop GUI requires a graphical Qt environment, though tests can run with `QT_QPA_PLATFORM=offscreen`.

## Screenshots and demonstrations

No application screenshots or recorded demonstrations are included.

The build plan contains text diagrams of the workflow list, detail screen, and workflow editor. The actual UI implementation is in `app/ui/main_window.py` and `app/ui/workflow_editor.py`.

## Engineering decisions and trade-offs

**Engine-first architecture:** CLI and GUI share direct engine calls rather than duplicating PACK/UNPACK behavior.

**Local JSON workflow storage:** one JSON file per workflow is easy to inspect and edit but provides no concurrent transaction system or database-level locking.

**Stable source IDs:** manifests remain independent of machine-specific absolute paths. Local workflow configuration provides the actual destinations.

**Replace instead of merge:** full replacement is simpler and avoids guessing a partial merge from excluded or generated directories, but it can remove local files absent from the package. Backup and rollback mitigate application failure, not an intentionally successful replacement.

**Fingerprinting workflow configuration:** package identity is linked to source/profile/context configuration while ignoring local destinations and cosmetic workflow metadata.

**Sequence reserved only after success:** `last_sequence` increases only after the package is complete and independently validated.

**Archive-based exchange:** source archives preserve repository boundaries and are easy to inspect, but the protocol's described change-set response format is not yet parsed or applied.

**No direct AI integration:** provider-neutral protocol work can proceed without coupling the packaging engine to an API or account.

## Known limitations

- No real-world PACK/AI/UNPACK validation is recorded in the repository.
- No pre-apply file count or overwrite confirmation prompt exists in the engine or GUI.
- UNPACK is whole-source replacement, not diff application.
- The protocol response structure is documented but not implemented as a machine-readable response parser.
- GUI UNPACK does not expose the fingerprint-mismatch override.
- Source IDs are immutable after creation in the editor.
- No package signatures or authenticity checks exist.
- No dependency manifest or pinned Python version exists.
- No package output directory is created until needed.
- The existing workflow data may contain machine-specific absolute paths and should be treated as local configuration.
- Backup directories are not automatically pruned.
- Concurrent PACK operations are guarded by sequence revalidation but may fail rather than coordinate.
- Symlinks and special filesystem entries are not modeled explicitly in the source scanner or archive validation.

## Future development

The repository build plan identifies these as outside the completed V1 scope:

- pre-apply confirmation and dry-run/diff reporting;
- structured add/modify/delete response parsing;
- Git-aware merge and conflict handling;
- real-world Claude/provider integration;
- workflow/session/objective tracking;
- remote or API-based transport;
- package signing and authenticity;
- reusable release/dependency metadata;
- lifecycle management for backups;
- richer project discovery and profile authoring.

## Author and contributions

The repository's commit history identifies the primary author as **Lewis Nyakundi** (`E-Nyakundi`).

The repository does not include a license file, contributor guide, code of conduct, issue template, or established contribution workflow. Contributions should not be made as a GitHub operation until these repository-level policies are confirmed.

## Outstanding questions for the author

- What Python versions and dependency ranges should be officially supported?
- Should the repository gain a `pyproject.toml`, `requirements.txt`, or other dependency manifest?
- What license should govern use and contributions?
- What exact “returned package” format should UNPACK accept: the full Handoff package layout or an archive containing source-level changes?
- Is full-source replace intended to remain the V1 application policy, or should UNPACK move to file-level changes?
- When workflow configuration changes, should mismatch override remain an explicit exception or become a pre-apply diff decision?
- Should the GUI and CLI require overwrite confirmation before any source is replaced?
- Is the bundled build plan sample data intended to remain in `backups/` and `workflows/`, or should those paths contain only templates?
- Which real project and operating system should define the next real-world validation milestone?

