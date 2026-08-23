"""
Rule pattern matching (Phase 2, §9-§10 of the build plan's rule model,
§28 phase scope).

A rule string, as authored in a profile.json or a source's custom
`exclude` list, is one of:

    "node_modules/"       bare directory name, matches at any depth,
                           excludes the directory and everything under it
    "*.pyc"                glob, matches basename at any depth
    ".flutter-plugins"     bare filename, matches at any depth
    "android/.gradle/"     contains an interior slash -> anchored to the
                           source root, matches that exact relative path
                           (and everything under it, since it ends in "/")
    "local.settings.json"  bare filename (no slash) -> basename match

The distinguishing signal is whether the rule contains a "/" *other than*
a single trailing one. No interior slash -> match by component name
anywhere in the tree ("anywhere" rule). Interior slash present -> match
is anchored to the source root ("anchored" rule) rather than matching
that suffix at every depth, which matters: a source-relative custom rule
like "public/generated/" should not also exclude
"vendor/public/generated/" three levels down.

Matching is deliberately case-sensitive on every platform. Rule
authors write patterns like "*.pyc" expecting them to behave
identically on Linux, macOS, and Windows; folding case on Windows only
would make the same profile.json behave differently on different
developer machines, which is exactly the kind of "one more decision to
make" this tool exists to remove.
"""

from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

_GLOB_CHARS = set("*?[]")


@dataclass(frozen=True)
class CompiledRule:
    raw: str
    pattern: str          # the rule with any trailing "/" stripped
    directory_only: bool  # rule ended with "/"
    anchored: bool        # rule has an interior "/" -> matched from source root
    has_glob: bool

    @classmethod
    def compile(cls, raw: str) -> "CompiledRule":
        rule = raw.strip()
        if not rule:
            raise ValueError("Exclusion rule must not be empty")
        # Normalize backslashes and a leading "./" so rules authored on
        # Windows or copy-pasted from a shell prompt behave the same as
        # ones typed by hand.
        rule = rule.replace("\\", "/")
        if rule.startswith("./"):
            rule = rule[2:]

        directory_only = rule.endswith("/")
        pattern = rule[:-1] if directory_only else rule
        if not pattern:
            raise ValueError(f"Exclusion rule {raw!r} has no content after stripping '/'")

        anchored = "/" in pattern
        has_glob = any(ch in _GLOB_CHARS for ch in pattern)

        return cls(
            raw=raw,
            pattern=pattern,
            directory_only=directory_only,
            anchored=anchored,
            has_glob=has_glob,
        )


def compile_rules(rules: list[str]) -> list[CompiledRule]:
    return [CompiledRule.compile(rule) for rule in rules]


def merge_rules(profile_rules: list[str], custom_rules: list[str]) -> list[str]:
    """Combine a profile's exclusions with a source's custom exclusions.

    Order is preserved (profile rules first, then custom) and exact
    duplicates are dropped, so a source that happens to re-list a rule
    its profile already has doesn't create redundant compiled rules.
    """
    merged: list[str] = []
    seen: set[str] = set()
    for rule in [*profile_rules, *custom_rules]:
        if rule not in seen:
            merged.append(rule)
            seen.add(rule)
    return merged


def _rule_matches(relative_path: str, rule: CompiledRule) -> bool:
    """Does `relative_path` (posix-style, no leading '/') match `rule`?

    For directory_only rules, this matches both the directory itself
    (relative_path == pattern) and anything underneath it
    (relative_path starts with "pattern/"). The caller is expected to
    have already excluded descending into a matched directory during a
    real traversal (see scan_source) — this function is also correct on
    its own for callers that only have a flat list of paths.
    """
    if rule.anchored:
        if rule.has_glob:
            if fnmatch.fnmatchcase(relative_path, rule.pattern):
                return True
            if rule.directory_only:
                # Check whether relative_path is nested under some
                # ancestor path that matches the glob pattern.
                parts = relative_path.split("/")
                for i in range(1, len(parts)):
                    ancestor = "/".join(parts[:i])
                    if fnmatch.fnmatchcase(ancestor, rule.pattern):
                        return True
            return False
        else:
            if relative_path == rule.pattern:
                return True
            if rule.directory_only and relative_path.startswith(rule.pattern + "/"):
                return True
            return False
    else:
        # "Anywhere" rule: match against each path component.
        for part in relative_path.split("/"):
            if rule.has_glob:
                if fnmatch.fnmatchcase(part, rule.pattern):
                    return True
            elif part == rule.pattern:
                return True
        return False


class RuleMatcher:
    """A compiled, reusable set of exclusion rules for one source."""

    def __init__(self, rules: list[str]):
        self._compiled = compile_rules(rules)

    def is_excluded(self, relative_path: str) -> bool:
        """relative_path uses forward slashes, relative to the source root,
        with no leading slash (e.g. "app/api/__pycache__" or
        "app/main.py"). Works for both files and directories."""
        posix_path = relative_path.replace("\\", "/").strip("/")
        return any(_rule_matches(posix_path, rule) for rule in self._compiled)


def scan_source(source_root: str | Path, rules: list[str]) -> Iterator[str]:
    """Walk `source_root` and yield the relative (posix-style) path of
    every *included* file, in deterministic (sorted) order per directory.

    Excluded directories are pruned during the walk — os.walk never
    descends into them — rather than being filtered out after the fact.
    This matters for both correctness (a directory rule like
    "node_modules/" should never require reading node_modules's
    contents) and safety (an excluded directory might contain broken
    symlinks, permission-denied entries, or simply be enormous).
    """
    root = Path(source_root)
    matcher = RuleMatcher(rules)

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        filenames.sort()
        current_dir = Path(dirpath)
        rel_dir = current_dir.relative_to(root)

        # Prune excluded subdirectories in place so os.walk skips them.
        kept_dirnames = []
        for dirname in dirnames:
            rel_subdir = (rel_dir / dirname).as_posix() if str(rel_dir) != "." else dirname
            if matcher.is_excluded(rel_subdir):
                continue
            kept_dirnames.append(dirname)
        dirnames[:] = kept_dirnames

        for filename in filenames:
            rel_file = (rel_dir / filename).as_posix() if str(rel_dir) != "." else filename
            if matcher.is_excluded(rel_file):
                continue
            yield rel_file
