"""
Rule profile loading.

Phase 1 scope: load profiles/*.json into RuleProfile model instances and
look them up by id. Actual exclusion matching against a filesystem tree is
Phase 2 (app/rules/matcher.py) and is intentionally not implemented here.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.core.errors import ValidationError
from app.core.models import RuleProfile


class ProfileLoader:
    def __init__(self, profiles_dir: str | Path):
        self.profiles_dir = Path(profiles_dir)

    def list_profile_ids(self) -> list[str]:
        return sorted(p.stem for p in self.profiles_dir.glob("*.json"))

    def load(self, profile_id: str) -> RuleProfile:
        path = self.profiles_dir / f"{profile_id}.json"
        if not path.exists():
            raise ValidationError(f"No rule profile with id {profile_id!r} at {path}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValidationError(f"Rule profile is not valid JSON: {path} ({exc})") from exc
        return RuleProfile.from_dict(data)

    def load_all(self) -> dict[str, RuleProfile]:
        return {pid: self.load(pid) for pid in self.list_profile_ids()}
