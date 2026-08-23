"""
Phase 1 — Core Models.

Plain dataclasses with JSON (de)serialization for the objects that make up
a Handoff workflow: Source, Artifact, RuleProfile, Manifest (+ its nested
pieces), Workflow, and Package.

No filesystem side effects live here beyond simple id/format validation.
Actual disk I/O (loading/saving workflow JSON files) lives in
app/workflows/loader.py and app/workflows/manager.py, which build on top
of these models.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Any

from app.core.errors import DuplicateIdError, InvalidIdError, ValidationError

# IDs are used as filenames, JSON keys, and archive member names, so they
# are restricted to a conservative, filesystem-and-URL-safe character set.
_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-_]*$")


def validate_id(value: str, *, field_name: str = "id") -> str:
    """Validate that `value` is a well-formed Handoff ID.

    Returns the value unchanged so this can be used inline during
    dataclass construction.
    """
    if not isinstance(value, str) or not value:
        raise InvalidIdError(f"{field_name} must be a non-empty string, got {value!r}")
    if not _ID_PATTERN.match(value):
        raise InvalidIdError(
            f"{field_name} {value!r} is invalid. IDs must start with a lowercase "
            "letter or digit and contain only lowercase letters, digits, "
            "hyphens, and underscores."
        )
    return value


def _require_non_empty(value: str, *, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string")
    return value


# ---------------------------------------------------------------------------
# RuleProfile
# ---------------------------------------------------------------------------


@dataclass
class RuleProfile:
    """A reusable, technology-specific set of exclusion rules.

    Loaded from profiles/*.json. The packaging engine treats every rule as
    an opaque pattern string (directory name, filename, or glob) — no
    technology-specific logic lives in the engine itself (see §9/§13 of the
    build plan).
    """

    id: str
    name: str
    description: str = ""
    exclude: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        validate_id(self.id, field_name="profile.id")
        _require_non_empty(self.name, field_name="profile.name")
        if not isinstance(self.exclude, list) or not all(
            isinstance(rule, str) and rule for rule in self.exclude
        ):
            raise ValidationError("profile.exclude must be a list of non-empty strings")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RuleProfile":
        return cls(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            exclude=list(data.get("exclude", [])),
        )


# ---------------------------------------------------------------------------
# Source
# ---------------------------------------------------------------------------


@dataclass
class Source:
    """One local project/repository participating in a workflow."""

    id: str
    name: str
    path: str
    profile: str = "generic"
    exclude: list[str] = field(default_factory=list)  # custom rules, on top of profile

    def __post_init__(self) -> None:
        validate_id(self.id, field_name="source.id")
        _require_non_empty(self.name, field_name="source.name")
        _require_non_empty(self.path, field_name="source.path")
        validate_id(self.profile, field_name="source.profile")
        if not isinstance(self.exclude, list) or not all(
            isinstance(rule, str) and rule for rule in self.exclude
        ):
            raise ValidationError("source.exclude must be a list of non-empty strings")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Source":
        return cls(
            id=data["id"],
            name=data["name"],
            path=data["path"],
            profile=data.get("profile", "generic"),
            exclude=list(data.get("exclude", [])),
        )

    def identity_fields(self) -> dict[str, Any]:
        """Fields that matter for fingerprinting (see app/workflows/fingerprint.py).

        Deliberately excludes `path`: a source's local path is a destination
        concern (§11), not a package-identity concern. Moving a repository
        on disk should not, by itself, invalidate a package fingerprint.
        """
        return {
            "id": self.id,
            "name": self.name,
            "profile": self.profile,
            "exclude": sorted(self.exclude),
        }


# ---------------------------------------------------------------------------
# Artifact
# ---------------------------------------------------------------------------


@dataclass
class Artifact:
    """A supporting context document (build plan, previous session, etc.)."""

    id: str
    name: str
    path: str
    category: str = "context"

    def __post_init__(self) -> None:
        validate_id(self.id, field_name="artifact.id")
        _require_non_empty(self.name, field_name="artifact.name")
        _require_non_empty(self.path, field_name="artifact.path")
        _require_non_empty(self.category, field_name="artifact.category")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Artifact":
        return cls(
            id=data["id"],
            name=data["name"],
            path=data["path"],
            category=data.get("category", "context"),
        )

    def identity_fields(self) -> dict[str, Any]:
        """Fields that matter for fingerprinting. Excludes `path` for the
        same reason as Source.identity_fields."""
        return {"id": self.id, "name": self.name, "category": self.category}


# ---------------------------------------------------------------------------
# Workflow
# ---------------------------------------------------------------------------


@dataclass
class Workflow:
    """The primary, persistent, user-facing abstraction (§5/§6).

    `last_sequence` is the single source of truth for package numbering
    (§9) and MUST only be advanced after a PACK operation has fully
    succeeded — see app/workflows/manager.py for the atomic commit logic
    that enforces this.
    """

    id: str
    name: str
    description: str = ""
    sources: list[Source] = field(default_factory=list)
    artifacts: list[Artifact] = field(default_factory=list)
    last_sequence: int = 0
    package_dir: str | None = None
    """Where PACK should write this workflow's packages.

    A local destination concern, same category as source.path /
    artifact.path (§11): excluded from fingerprinting (see
    app/workflows/fingerprint.py) and never round-trips through a
    package's manifest. None means "use the caller's default" — the
    CLI's --output-dir flag or the GUI's DEFAULT_PACKAGES_DIR — so
    existing workflows with no package_dir set behave exactly as
    before this field existed.
    """

    def __post_init__(self) -> None:
        validate_id(self.id, field_name="workflow.id")
        _require_non_empty(self.name, field_name="workflow.name")
        if not isinstance(self.last_sequence, int) or self.last_sequence < 0:
            raise ValidationError("workflow.last_sequence must be a non-negative integer")
        if self.package_dir is not None:
            _require_non_empty(self.package_dir, field_name="workflow.package_dir")
        self._check_duplicate_ids(self.sources, kind="source")
        self._check_duplicate_ids(self.artifacts, kind="artifact")

    @staticmethod
    def _check_duplicate_ids(items: list[Any], *, kind: str) -> None:
        seen: set[str] = set()
        for item in items:
            if item.id in seen:
                raise DuplicateIdError(f"Duplicate {kind} id within workflow: {item.id!r}")
            seen.add(item.id)

    def get_source(self, source_id: str) -> Source:
        for source in self.sources:
            if source.id == source_id:
                return source
        raise ValidationError(f"No source with id {source_id!r} in workflow {self.id!r}")

    def get_artifact(self, artifact_id: str) -> Artifact:
        for artifact in self.artifacts:
            if artifact.id == artifact_id:
                return artifact
        raise ValidationError(f"No artifact with id {artifact_id!r} in workflow {self.id!r}")

    def add_source(self, source: Source) -> None:
        if any(existing.id == source.id for existing in self.sources):
            raise DuplicateIdError(f"Duplicate source id: {source.id!r}")
        self.sources.append(source)

    def add_artifact(self, artifact: Artifact) -> None:
        if any(existing.id == artifact.id for existing in self.artifacts):
            raise DuplicateIdError(f"Duplicate artifact id: {artifact.id!r}")
        self.artifacts.append(artifact)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "last_sequence": self.last_sequence,
            "package_dir": self.package_dir,
            "sources": [s.to_dict() for s in self.sources],
            "artifacts": [a.to_dict() for a in self.artifacts],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Workflow":
        return cls(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            sources=[Source.from_dict(s) for s in data.get("sources", [])],
            artifacts=[Artifact.from_dict(a) for a in data.get("artifacts", [])],
            last_sequence=data.get("last_sequence", 0),
            package_dir=data.get("package_dir"),
        )


# ---------------------------------------------------------------------------
# Protocol — the exchange contract, distinct from the manifest (§2-4, §18)
# ---------------------------------------------------------------------------


@dataclass
class Protocol:
    """Identity of the Handoff exchange protocol itself.

    The build plan draws a hard line between three concepts (§2):
    protocol ("how we interact"), manifest ("what this package contains"),
    and payload (the actual project files). This model is the *protocol*
    side of that line.

    Phase 1 scope is deliberately narrow: just a stable, versioned
    identity (name + version) plus an optional human-readable
    description. The actual generated protocol document — the
    HANDOFF_PROTOCOL.md text that tells Claude how source IDs map to
    files, how to represent new/changed/deleted files, etc. (§18) — is
    Phase 3 scope (app/protocol/generator.py) and is intentionally not
    implemented here. Phase 1 just needs a model that a Manifest can
    reference.

    This mirrors how Workflow (full model) relates to ManifestWorkflowRef
    (id/name/fingerprint summary embedded in a manifest): Protocol is the
    full spec identity, ManifestProtocolRef is what gets embedded.
    """

    name: str
    version: str
    description: str = ""

    def __post_init__(self) -> None:
        _require_non_empty(self.name, field_name="protocol.name")
        _require_non_empty(self.version, field_name="protocol.version")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Protocol":
        return cls(
            name=data["name"],
            version=data["version"],
            description=data.get("description", ""),
        )

    def as_manifest_ref(self) -> "ManifestProtocolRef":
        """Build the (name, version) reference embedded in a Manifest."""
        return ManifestProtocolRef(name=self.name, version=self.version)


# The protocol Handoff ships with today. Phase 3's manifest/protocol
# generator uses this by default; later versions can introduce new
# Protocol instances without breaking packages built against this one,
# since a package always embeds the exact (name, version) it was built
# with via ManifestProtocolRef.
DEFAULT_PROTOCOL = Protocol(
    name="handoff",
    version="1.0",
    description="Handoff exchange protocol v1: repository-boundary-preserving, "
    "source-id-addressed file exchange.",
)


# ---------------------------------------------------------------------------
# Manifest (nested pieces + container) — §18
# ---------------------------------------------------------------------------


@dataclass
class ManifestProtocolRef:
    """The protocol identity embedded in a manifest (§4).

    Deliberately just (name, version) — no description, no protocol
    document content. The manifest says *which* protocol this exchange
    follows; the protocol document itself (§18) ships alongside it in
    the package's protocol/ directory (§17), not inside the manifest.
    """

    name: str
    version: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ManifestProtocolRef":
        return cls(name=data["name"], version=data["version"])


@dataclass
class ManifestWorkflowRef:
    id: str
    name: str
    fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ManifestWorkflowRef":
        return cls(id=data["id"], name=data["name"], fingerprint=data["fingerprint"])


@dataclass
class ManifestPackageInfo:
    type: str
    sequence: int
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ManifestPackageInfo":
        return cls(
            type=data["type"],
            sequence=data["sequence"],
            created_at=data["created_at"],
        )


@dataclass
class ManifestSourceEntry:
    id: str
    name: str
    archive: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ManifestSourceEntry":
        return cls(id=data["id"], name=data["name"], archive=data["archive"])


@dataclass
class ManifestContextEntry:
    id: str
    name: str
    path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ManifestContextEntry":
        return cls(id=data["id"], name=data["name"], path=data["path"])


@dataclass
class Manifest:
    """The machine-readable contract between PACK and UNPACK (§18).

    §2-4 establish three distinct layers of a Handoff exchange: protocol
    ("how we interact"), manifest ("what this package contains"), and
    payload (the actual files). This class is the manifest layer. It
    embeds a *reference* to the protocol it was built under
    (`protocol`), but not the protocol document itself — that lives
    separately in the package's protocol/ directory (§17).

    Deliberately contains no absolute local destination paths — see
    app/core/errors.py:UnsafeArchivePathError and §21 for why destination
    resolution must always happen locally, never from package contents.
    """

    format: str
    format_version: int
    protocol: ManifestProtocolRef
    workflow: ManifestWorkflowRef
    package: ManifestPackageInfo
    sources: list[ManifestSourceEntry] = field(default_factory=list)
    context: list[ManifestContextEntry] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.format != "handoff":
            raise ValidationError(f"Unsupported manifest format: {self.format!r}")
        if self.format_version != 1:
            raise ValidationError(f"Unsupported manifest format_version: {self.format_version!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": self.format,
            "format_version": self.format_version,
            "protocol": self.protocol.to_dict(),
            "workflow": self.workflow.to_dict(),
            "package": self.package.to_dict(),
            "sources": [s.to_dict() for s in self.sources],
            "context": [c.to_dict() for c in self.context],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Manifest":
        try:
            return cls(
                format=data["format"],
                format_version=data["format_version"],
                protocol=ManifestProtocolRef.from_dict(data["protocol"]),
                workflow=ManifestWorkflowRef.from_dict(data["workflow"]),
                package=ManifestPackageInfo.from_dict(data["package"]),
                sources=[ManifestSourceEntry.from_dict(s) for s in data.get("sources", [])],
                context=[ManifestContextEntry.from_dict(c) for c in data.get("context", [])],
            )
        except KeyError as exc:
            raise ValidationError(f"Manifest missing required field: {exc}") from exc


# ---------------------------------------------------------------------------
# Package — the result of a successful PACK operation
# ---------------------------------------------------------------------------


@dataclass
class Package:
    """Describes a built package on disk (result of PACK, input to UNPACK).

    This is intentionally thin in Phase 1: it just ties a manifest to the
    archive file that contains it. The packaging engine (Phase 3/4) is
    responsible for actually producing/reading these.
    """

    path: str
    manifest: Manifest

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "manifest": self.manifest.to_dict()}
