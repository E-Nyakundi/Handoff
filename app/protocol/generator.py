"""
Protocol document generation (§18, Phase 3 scope).

`Protocol` (app/core/models.py) is just a versioned identity — name,
version, optional description. This module turns that identity into the
actual document that ships inside a package's `protocol/` directory
(§17) and tells the receiving agent (Claude, or another coding agent,
per §3) how to read and respond to a Handoff package.

The document is generated, not hand-maintained, so that:

    Protocol(name="handoff", version="1.0")

always produces byte-identical instructions for a given protocol
identity — there is exactly one source of truth for what "handoff/1.0"
means, and it lives in code, not in a markdown file that could drift
from the version number embedded in packages.

This module only *generates text*. It does not decide the manifest
schema (app/core/models.py) or the response-application logic (Phase 5).
It exists purely to answer, in agent-readable prose, the questions §18
requires the protocol to establish.
"""

from __future__ import annotations

from app.core.errors import ValidationError
from app.core.models import DEFAULT_PROTOCOL, Protocol

# Registry of protocol versions this build of Handoff knows how to
# generate a document for. UNPACK (Phase 5) will use a similar registry
# to decide whether it can safely process a given package's protocol
# version at all, versus refusing with "unsupported protocol version"
# rather than guessing.
_SUPPORTED_VERSIONS = {"1.0"}


def generate_protocol_document(protocol: Protocol = DEFAULT_PROTOCOL) -> str:
    """Render the full HANDOFF_PROTOCOL.md content for `protocol`.

    Raises ValidationError for a protocol name/version this generator
    doesn't know how to produce a document for — better to fail loudly
    at PACK time than ship a package whose protocol/ directory silently
    doesn't match its manifest.protocol reference.
    """
    if protocol.name != "handoff":
        raise ValidationError(
            f"generate_protocol_document does not know protocol {protocol.name!r}; "
            "only 'handoff' is currently supported."
        )
    if protocol.version not in _SUPPORTED_VERSIONS:
        raise ValidationError(
            f"generate_protocol_document does not know handoff protocol version "
            f"{protocol.version!r}; supported versions: {sorted(_SUPPORTED_VERSIONS)}."
        )
    return _HANDOFF_1_0_TEMPLATE.format(
        version=protocol.version,
        description=protocol.description or DEFAULT_PROTOCOL.description,
    )


# The body deliberately covers every bullet point in §18, in the same
# order, so the doc can be checked against the build plan section by
# section rather than by prose-matching.
_HANDOFF_1_0_TEMPLATE = """\
# Handoff Protocol v{version}

{description}

This file is the exchange contract for a Handoff package. It travels
inside every package's `protocol/` directory and tells you — the agent
receiving this package — how to read it and how to structure your
response.

## What this is

This is a **Handoff exchange**: a snapshot of one or more local source
repositories, packaged together with supporting context, so you can work
on them and hand your changes back in a form Handoff can apply to the
original local projects automatically.

## Repository identity

Every repository in this package is identified by a stable **source
ID**, not by its local folder name or path. Source IDs are listed in
`manifest.json` under `sources[]`, alongside the archive each one was
packed into (e.g. `sources/backend.zip`).

**Repository boundaries must be preserved.** Do not merge, rename, or
restructure the top level of a source's contents — everything inside a
source's archive is relative to that repository's own root.

## File identity

Every file is identified as:

    source_id + relative_path

For example, `backend/api/views.py` means the file at `api/views.py`
inside the source whose ID is `backend`. When you return changes,
address every file this way so Handoff knows which local repository
each change belongs to.

## What not to return

Do not return generated or derived files (build output, dependency
directories, caches, compiled artifacts) unless explicitly asked to.
These were already excluded from the package you received for exactly
this reason — returning them back defeats the exclusion and risks
overwriting a fresher local build artifact with a stale one.

## Preserving existing structure

Preserve existing file paths for anything you didn't intentionally move
or rename. If you rename or move a file, represent that explicitly
(old path removed, new path added) rather than leaving Handoff to infer
a move from a delete-plus-add pair it can't distinguish from an
unrelated coincidence.

## New files

Every new file you add must be associated with a source ID — a file
with no identifiable source cannot be placed, since Handoff never
guesses a destination (see the manifest's destination-safety guarantee:
manifests and packages never carry local filesystem paths).

## Deleted files

Files you intend to delete must be **explicitly represented** as
deletions in your response, not simply omitted. Omission is
indistinguishable from "unchanged" and Handoff will not infer a
deletion from a file's absence.

## Response structure

Your response must follow the Handoff response structure so it can be
applied automatically:

- organize your response by source ID, matching the sources listed in
  this package's manifest;
- within each source, represent the complete set of changes (new,
  modified, and deleted files) for that source;
- do not include files from a source you made no changes to.

Handoff v{version} uses archive-based responses. Package your response
the same way you received it — one archive per changed source — so the
same source-boundary-preserving logic applies in both directions.
"""
