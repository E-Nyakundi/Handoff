"""
Command-line interface (§32, Phase 6).

```text
handoff workflow validate <workflow_id>
handoff pack <workflow_id>
handoff inspect <package>
handoff unpack <package>
```

**Calls the exact same engine functions the GUI (Phase 7) calls —
no parallel packaging logic.** Every subcommand here is a thin
argument-parsing / printing wrapper around:

    workflow validate  -> app.core.validation.validate_workflow /
                           validate_source_paths / validate_artifact_paths
    pack               -> app.packaging.pack.pack_workflow
    inspect            -> app.packaging.unpack.read_manifest
    unpack             -> app.packaging.unpack.unpack_package

None of those functions are reimplemented or special-cased for the CLI.
If a bug exists here, it exists identically in any future GUI built on
the same engine calls.

Paths (workflows dir, profiles dir, packages output dir, backups dir)
default to the same layout `main.py` already assumes
(`<repo>/workflows`, `<repo>/profiles`) but can be overridden with
`--workflows-dir` / `--profiles-dir` for testing or multi-project setups.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.core.errors import HandoffError
from app.core.validation import validate_artifact_paths, validate_source_paths, validate_workflow
from app.packaging.pack import pack_workflow
from app.packaging.unpack import read_manifest, unpack_package
from app.rules.loader import ProfileLoader
from app.workflows.manager import WorkflowManager

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_WORKFLOWS_DIR = REPO_ROOT / "workflows"
DEFAULT_PROFILES_DIR = REPO_ROOT / "profiles"
DEFAULT_PACKAGES_DIR = REPO_ROOT / "packages"
DEFAULT_BACKUPS_DIR = REPO_ROOT / "backups"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="handoff", description="Local-first handoff automation.")
    parser.add_argument(
        "--workflows-dir", default=str(DEFAULT_WORKFLOWS_DIR), help="Directory of workflow JSON files."
    )
    parser.add_argument(
        "--profiles-dir", default=str(DEFAULT_PROFILES_DIR), help="Directory of rule profile JSON files."
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    workflow_parser = subparsers.add_parser("workflow", help="Workflow operations.")
    workflow_sub = workflow_parser.add_subparsers(dest="workflow_command", required=True)
    validate_parser = workflow_sub.add_parser("validate", help="Validate a workflow.")
    validate_parser.add_argument("workflow_id")

    pack_parser = subparsers.add_parser("pack", help="Pack a workflow into a package.")
    pack_parser.add_argument("workflow_id")
    pack_parser.add_argument(
        "--output-dir",
        default=None,
        help=(
            "Where to write the package. Overrides the workflow's own "
            "package_dir (set via the GUI's Edit Workflow form) if any; "
            f"falls back to {DEFAULT_PACKAGES_DIR} if neither is set."
        ),
    )

    inspect_parser = subparsers.add_parser("inspect", help="Show a package's manifest summary.")
    inspect_parser.add_argument("package_path")

    unpack_parser = subparsers.add_parser("unpack", help="Apply a returned package.")
    unpack_parser.add_argument("package_path")
    unpack_parser.add_argument(
        "--backup-dir", default=str(DEFAULT_BACKUPS_DIR), help="Where to store the pre-apply backup."
    )
    unpack_parser.add_argument(
        "--allow-fingerprint-mismatch",
        action="store_true",
        help="Apply even if the local workflow configuration has changed since packing.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "workflow" and args.workflow_command == "validate":
            return _cmd_workflow_validate(args)
        if args.command == "pack":
            return _cmd_pack(args)
        if args.command == "inspect":
            return _cmd_inspect(args)
        if args.command == "unpack":
            return _cmd_unpack(args)
    except HandoffError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    parser.print_help()
    return 1


# --- subcommands -------------------------------------------------------


def _cmd_workflow_validate(args: argparse.Namespace) -> int:
    manager = WorkflowManager(args.workflows_dir)
    workflow = manager.load(args.workflow_id)

    validate_workflow(workflow)
    validate_source_paths(workflow)
    validate_artifact_paths(workflow)

    print(f"Workflow {workflow.id!r} is valid.")
    print(f"  {len(workflow.sources)} source(s), {len(workflow.artifacts)} artifact(s)")
    print(f"  last_sequence={workflow.last_sequence}")
    return 0


def _cmd_pack(args: argparse.Namespace) -> int:
    manager = WorkflowManager(args.workflows_dir)
    profiles = ProfileLoader(args.profiles_dir).load_all()

    # Precedence: explicit --output-dir > workflow.package_dir > default.
    # Same rule the GUI's PACK button applies, so both surfaces agree on
    # where a given workflow's packages land.
    output_dir = args.output_dir
    if output_dir is None:
        workflow = manager.load(args.workflow_id)
        output_dir = workflow.package_dir or str(DEFAULT_PACKAGES_DIR)

    package = pack_workflow(args.workflow_id, manager, profiles, output_dir)

    print(f"Packed workflow {args.workflow_id!r} -> {package.path}")
    print(f"  sequence={package.manifest.package.sequence}")
    print(f"  sources: {', '.join(s.id for s in package.manifest.sources) or '(none)'}")
    print(f"  context: {', '.join(c.id for c in package.manifest.context) or '(none)'}")
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    manifest = read_manifest(args.package_path)

    print(f"Package: {args.package_path}")
    print(f"  format: {manifest.format} v{manifest.format_version}")
    print(f"  protocol: {manifest.protocol.name}/{manifest.protocol.version}")
    print(f"  workflow: {manifest.workflow.id} ({manifest.workflow.name})")
    print(f"  fingerprint: {manifest.workflow.fingerprint}")
    print(f"  package type: {manifest.package.type}")
    print(f"  sequence: {manifest.package.sequence}")
    print(f"  created_at: {manifest.package.created_at}")
    print(f"  sources ({len(manifest.sources)}):")
    for entry in manifest.sources:
        print(f"    - {entry.id}  ({entry.name})  -> {entry.archive}")
    print(f"  context ({len(manifest.context)}):")
    for entry in manifest.context:
        print(f"    - {entry.id}  ({entry.name})  -> {entry.path}")
    return 0


def _cmd_unpack(args: argparse.Namespace) -> int:
    manager = WorkflowManager(args.workflows_dir)

    result = unpack_package(
        args.package_path,
        manager,
        args.backup_dir,
        allow_fingerprint_mismatch=args.allow_fingerprint_mismatch,
    )

    print(f"Unpacked {args.package_path} -> workflow {result.workflow_id!r}")
    print(f"  backup: {result.backup_dir}")
    for source_result in result.sources:
        print(
            f"  {source_result.source_id}: {source_result.files_written} file(s) "
            f"-> {source_result.destination}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
