from pathlib import Path

import pytest

from app.core.errors import ValidationError
from app.rules.loader import ProfileLoader

PROFILES_DIR = Path(__file__).parent.parent / "profiles"


@pytest.fixture
def loader():
    return ProfileLoader(PROFILES_DIR)


def test_all_shipped_profiles_are_present(loader):
    assert set(loader.list_profile_ids()) == {"generic", "django", "nextjs", "flutter"}


def test_generic_profile_loads(loader):
    profile = loader.load("generic")
    assert profile.id == "generic"
    assert profile.exclude  # non-empty


def test_django_profile_excludes_venv_and_pycache(loader):
    profile = loader.load("django")
    assert ".venv/" in profile.exclude
    assert "__pycache__/" in profile.exclude
    assert "*.pyc" in profile.exclude


def test_nextjs_profile_excludes_node_modules_and_next(loader):
    profile = loader.load("nextjs")
    assert "node_modules/" in profile.exclude
    assert ".next/" in profile.exclude


def test_flutter_profile_excludes_dart_tool_and_build(loader):
    profile = loader.load("flutter")
    assert ".dart_tool/" in profile.exclude
    assert "build/" in profile.exclude


def test_load_all_returns_every_profile_keyed_by_id(loader):
    profiles = loader.load_all()
    assert set(profiles.keys()) == {"generic", "django", "nextjs", "flutter"}
    for profile_id, profile in profiles.items():
        assert profile.id == profile_id


def test_loading_unknown_profile_raises(loader):
    with pytest.raises(ValidationError):
        loader.load("does-not-exist")
