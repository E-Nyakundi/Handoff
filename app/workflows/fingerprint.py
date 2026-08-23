"""
Workflow fingerprinting (§8).

The fingerprint is a stable hash over the *package-relevant* parts of a
workflow's configuration: source identities/profiles/custom rules and
artifact identities. It is used at UNPACK time to detect whether the local
workflow configuration still matches the configuration that produced a
given package.

Deliberately excluded from the fingerprint:
    - source.path / artifact.path — these are local destination concerns
      (§11), not package-identity concerns. Relocating a repository on
      disk should not invalidate previously-issued packages.
    - workflow.last_sequence — sequence numbers change on every successful
      PACK by design and must not affect identity.
    - workflow.name / workflow.description — cosmetic; renaming a workflow
      shouldn't orphan its packages.

Included:
    - workflow.id
    - each source's id, name, profile, and (sorted) custom exclude rules
    - each artifact's id, name, and category

The canonical representation is deterministic (sorted keys, sorted lists)
so the same configuration always produces the same fingerprint regardless
of in-memory ordering.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.core.models import Workflow

FINGERPRINT_ALGORITHM = "sha256"


def _canonical_representation(workflow: Workflow) -> dict[str, Any]:
    sources = sorted(
        (source.identity_fields() for source in workflow.sources),
        key=lambda s: s["id"],
    )
    artifacts = sorted(
        (artifact.identity_fields() for artifact in workflow.artifacts),
        key=lambda a: a["id"],
    )
    return {
        "workflow_id": workflow.id,
        "sources": sources,
        "artifacts": artifacts,
    }


def compute_fingerprint(workflow: Workflow) -> str:
    """Compute a stable fingerprint string for `workflow`.

    Format: "sha256:<hex digest>" so the algorithm is self-describing and
    can be changed later without breaking old packages' ability to at
    least report "unknown fingerprint format" instead of silently
    miscomparing.
    """
    canonical = _canonical_representation(workflow)
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    return f"{FINGERPRINT_ALGORITHM}:{digest}"


def fingerprint_matches(workflow: Workflow, fingerprint: str) -> bool:
    """Convenience wrapper: does `workflow`'s current fingerprint equal `fingerprint`?"""
    return compute_fingerprint(workflow) == fingerprint
