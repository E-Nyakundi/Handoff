"""
Archive member path safety (§21).

Shared between PACK (Phase 4, defensive — Handoff should never produce
an unsafe archive in the first place) and UNPACK (Phase 5, load-bearing
— a returned package is untrusted input and every member name must be
checked before anything is extracted from it).

A "safe" archive member name is a relative, forward-slash path with no
`..` traversal component and no drive letter / leading slash that could
escape the extraction root. This module only judges *names*; it never
touches the filesystem.
"""

from __future__ import annotations

import re

from app.core.errors import UnsafeArchivePathError

_DRIVE_LETTER_PATTERN = re.compile(r"^[A-Za-z]:")


def is_safe_archive_member(name: str) -> bool:
    """Is `name` safe to extract relative to an archive's target directory?"""
    if not name:
        return False
    normalized = name.replace("\\", "/")
    if normalized.startswith("/"):
        return False
    if _DRIVE_LETTER_PATTERN.match(normalized):
        return False
    parts = normalized.split("/")
    if any(part == ".." for part in parts):
        return False
    return True


def assert_safe_archive_members(names: list[str]) -> None:
    """Raise UnsafeArchivePathError on the first unsafe name found."""
    for name in names:
        if not is_safe_archive_member(name):
            raise UnsafeArchivePathError(
                f"Archive contains an unsafe member path: {name!r}. Refusing to "
                "process an archive that could write outside its target directory."
            )
