import pytest

from app.core.errors import ValidationError
from app.core.models import RuleProfile, Source
from app.rules.loader import ProfileLoader
from app.rules.resolver import resolve_source_rules


@pytest.fixture
def loaded_profiles():
    from pathlib import Path

    profiles_dir = Path(__file__).parent.parent / "profiles"
    return ProfileLoader(profiles_dir).load_all()


def test_resolve_merges_profile_and_custom_rules(loaded_profiles):
    source = Source(
        id="backend",
        name="Backend",
        path="/tmp/backend",
        profile="django",
        exclude=["local.settings.json"],
    )
    rules = resolve_source_rules(source, loaded_profiles)
    assert ".venv/" in rules
    assert "__pycache__/" in rules
    assert "local.settings.json" in rules


def test_resolve_with_no_custom_rules_returns_just_the_profile(loaded_profiles):
    source = Source(id="web", name="Web", path="/tmp/web", profile="nextjs")
    rules = resolve_source_rules(source, loaded_profiles)
    assert rules == loaded_profiles["nextjs"].exclude


def test_resolve_raises_on_unknown_profile(loaded_profiles):
    source = Source(id="mystery", name="Mystery", path="/tmp/mystery", profile="cobol")
    with pytest.raises(ValidationError):
        resolve_source_rules(source, loaded_profiles)


def test_resolve_works_against_a_minimal_manually_built_profile_dict():
    profiles = {
        "generic": RuleProfile(id="generic", name="Generic", exclude=[".git/"]),
    }
    source = Source(id="s", name="S", path="/tmp/s", profile="generic", exclude=["*.bak"])
    rules = resolve_source_rules(source, profiles)
    assert rules == [".git/", "*.bak"]
