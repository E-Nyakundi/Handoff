"""
Resolve the effective exclusion rule list for a Source.

Sits between app/rules/loader.py (loads RuleProfile objects) and
app/rules/matcher.py (compiles + matches rule strings). This is the
function PACK will call once per source before scanning it.
"""

from __future__ import annotations

from app.core.errors import ValidationError
from app.core.models import RuleProfile, Source
from app.rules.matcher import merge_rules


def resolve_source_rules(source: Source, profiles: dict[str, RuleProfile]) -> list[str]:
    """Return the merged (profile + custom) exclusion rule list for `source`.

    `profiles` is a dict of profile id -> RuleProfile, as returned by
    ProfileLoader.load_all(). Raises ValidationError if the source's
    assigned profile isn't among them — this should never happen for a
    validated workflow, but a source's profile field could in principle
    reference a profile that was since deleted from profiles/.
    """
    profile = profiles.get(source.profile)
    if profile is None:
        raise ValidationError(
            f"Source {source.id!r} is assigned profile {source.profile!r}, "
            "which was not found among the loaded rule profiles."
        )
    return merge_rules(profile.exclude, source.exclude)
