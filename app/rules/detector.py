"""
Advisory project-type detection (§14).

This is explicitly advisory. It exists to help a human decide which
profile to assign a new source, not to assign one automatically.
Nothing in this module writes to a Source or a Workflow — it only reads
a directory and reports an opinion.

    Detected: Django
    Assigned profile: Generic     ← remains authoritative

Callers (eventually the GUI's "create source" flow) are responsible for
surfacing `DetectionResult` as a suggestion and leaving the user's
explicit profile choice untouched.
"""

from __future__ import annotations

import glob as glob_module
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DetectionResult:
    technology: str            # human-readable label, e.g. "Django"
    suggested_profile: str | None  # a profile id from profiles/, or None
    matched_on: str            # the marker file/pattern that triggered this


# Checked in order; the first match wins. Order matters because some
# signals are more specific than others — e.g. a Next.js project also
# has a package.json, so next.config.* must be checked before the bare
# package.json fallback.
_MARKERS: list[tuple[str, str, str | None]] = [
    ("pubspec.yaml", "Flutter", "flutter"),
    ("manage.py", "Django", "django"),
]

_GLOB_MARKERS: list[tuple[str, str, str | None]] = [
    ("next.config.*", "Next.js", "nextjs"),
]

_FALLBACK_MARKER = ("package.json", "Node/JavaScript", None)


def detect_technology(path: str | Path) -> DetectionResult | None:
    """Inspect `path` for well-known marker files and return an advisory
    guess, or None if nothing recognizable was found.

    Only looks at the top level of the directory — a marker buried deep
    in a subdirectory (e.g. a nested example app's manage.py) is not
    considered representative of the source as a whole.
    """
    root = Path(path)
    if not root.is_dir():
        return None

    for glob_pattern, technology, suggested_profile in _GLOB_MARKERS:
        matches = glob_module.glob(str(root / glob_pattern))
        if matches:
            matched_on = Path(matches[0]).name
            return DetectionResult(
                technology=technology,
                suggested_profile=suggested_profile,
                matched_on=matched_on,
            )

    for marker_file, technology, suggested_profile in _MARKERS:
        if (root / marker_file).exists():
            return DetectionResult(
                technology=technology,
                suggested_profile=suggested_profile,
                matched_on=marker_file,
            )

    marker_file, technology, suggested_profile = _FALLBACK_MARKER
    if (root / marker_file).exists():
        return DetectionResult(
            technology=technology,
            suggested_profile=suggested_profile,
            matched_on=marker_file,
        )

    return None
