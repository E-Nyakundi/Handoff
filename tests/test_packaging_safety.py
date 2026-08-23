import pytest

from app.core.errors import UnsafeArchivePathError
from app.packaging.safety import assert_safe_archive_members, is_safe_archive_member


def test_normal_relative_path_is_safe():
    assert is_safe_archive_member("sources/backend.zip")
    assert is_safe_archive_member("context/build-plan.md")
    assert is_safe_archive_member("manifest.json")


def test_rejects_leading_slash():
    assert not is_safe_archive_member("/etc/passwd")


def test_rejects_windows_drive_letter():
    assert not is_safe_archive_member("C:/Users/dev/secrets.txt")
    assert not is_safe_archive_member("C:\\Users\\dev\\secrets.txt")


def test_rejects_parent_traversal():
    assert not is_safe_archive_member("../../etc/passwd")
    assert not is_safe_archive_member("sources/../../etc/passwd")
    assert not is_safe_archive_member("a/b/../../../c")


def test_rejects_empty_name():
    assert not is_safe_archive_member("")


def test_allows_dotfiles_that_are_not_traversal():
    assert is_safe_archive_member(".gitignore")
    assert is_safe_archive_member("sources/.env")


def test_assert_safe_archive_members_passes_for_clean_list():
    assert_safe_archive_members(["manifest.json", "protocol/HANDOFF_PROTOCOL.md"])


def test_assert_safe_archive_members_raises_on_first_bad_entry():
    with pytest.raises(UnsafeArchivePathError):
        assert_safe_archive_members(["manifest.json", "../../etc/passwd"])
