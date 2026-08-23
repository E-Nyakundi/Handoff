"""
Custom exception hierarchy for Handoff.

Every engine-raised error inherits from HandoffError so callers (CLI, GUI)
can catch broadly when needed and narrowly when it matters.
"""

from __future__ import annotations


class HandoffError(Exception):
    """Base class for all Handoff engine errors."""


class ValidationError(HandoffError):
    """Raised when a model or configuration fails validation."""


class WorkflowNotFoundError(HandoffError):
    """Raised when a workflow ID does not exist in local storage."""


class WorkflowAlreadyExistsError(HandoffError):
    """Raised when attempting to create a workflow with a duplicate ID."""


class DuplicateIdError(ValidationError):
    """Raised when two sources or artifacts within a workflow share an ID."""


class InvalidIdError(ValidationError):
    """Raised when an ID does not conform to the required ID format."""


class ManifestError(HandoffError):
    """Raised when a manifest is missing, malformed, or invalid."""


class PackageError(HandoffError):
    """Raised for package-level failures (structure, archives, etc.)."""


class SourceMissingError(HandoffError):
    """Raised when a source's configured local path does not exist."""


class UnsafeArchivePathError(PackageError):
    """Raised when an archive entry would extract outside its target directory."""


class WorkflowMismatchError(HandoffError):
    """Raised when a package's workflow identity does not match the local workflow."""


class FingerprintMismatchError(HandoffError):
    """Raised when a package's fingerprint differs from the local workflow's fingerprint."""


class UnpackError(HandoffError):
    """Raised for UNPACK-level failures not covered by a more specific error."""
