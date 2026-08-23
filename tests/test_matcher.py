import pytest

from app.rules.matcher import CompiledRule, RuleMatcher, merge_rules


# --- CompiledRule classification --------------------------------------------


def test_compile_bare_directory_rule():
    rule = CompiledRule.compile("node_modules/")
    assert rule.pattern == "node_modules"
    assert rule.directory_only is True
    assert rule.anchored is False
    assert rule.has_glob is False


def test_compile_nested_anchored_directory_rule():
    rule = CompiledRule.compile("android/.gradle/")
    assert rule.pattern == "android/.gradle"
    assert rule.directory_only is True
    assert rule.anchored is True


def test_compile_glob_file_rule():
    rule = CompiledRule.compile("*.pyc")
    assert rule.pattern == "*.pyc"
    assert rule.directory_only is False
    assert rule.anchored is False
    assert rule.has_glob is True


def test_compile_bare_filename_rule():
    rule = CompiledRule.compile(".flutter-plugins")
    assert rule.pattern == ".flutter-plugins"
    assert rule.directory_only is False
    assert rule.anchored is False
    assert rule.has_glob is False


def test_compile_normalizes_backslashes():
    rule = CompiledRule.compile("android\\.gradle\\")
    assert rule.pattern == "android/.gradle"
    assert rule.anchored is True
    assert rule.directory_only is True


def test_compile_strips_leading_dot_slash():
    rule = CompiledRule.compile("./local.settings.json")
    assert rule.pattern == "local.settings.json"


def test_compile_rejects_empty_rule():
    with pytest.raises(ValueError):
        CompiledRule.compile("")


def test_compile_rejects_bare_slash():
    with pytest.raises(ValueError):
        CompiledRule.compile("/")


# --- RuleMatcher: "anywhere" rules -------------------------------------------


def test_bare_directory_rule_matches_at_any_depth():
    matcher = RuleMatcher(["node_modules/"])
    assert matcher.is_excluded("node_modules")
    assert matcher.is_excluded("web/node_modules")
    assert matcher.is_excluded("web/node_modules/some/nested/file.js")


def test_bare_directory_rule_does_not_match_partial_name():
    matcher = RuleMatcher(["build/"])
    assert not matcher.is_excluded("rebuild")
    assert not matcher.is_excluded("builder/file.txt")


def test_bare_filename_rule_matches_at_any_depth():
    matcher = RuleMatcher([".DS_Store"])
    assert matcher.is_excluded(".DS_Store")
    assert matcher.is_excluded("web/src/.DS_Store")


def test_glob_rule_matches_basename_at_any_depth():
    matcher = RuleMatcher(["*.pyc"])
    assert matcher.is_excluded("main.pyc")
    assert matcher.is_excluded("app/models.pyc")
    assert not matcher.is_excluded("main.py")


def test_glob_rule_does_not_match_directories_by_content():
    matcher = RuleMatcher(["*.pyc"])
    # A directory literally named "foo.pyc" would still match — that's
    # expected basename-glob behavior — but a file *inside* an unrelated
    # directory must not falsely match due to a differently-named parent.
    assert not matcher.is_excluded("app/pyc/main.py")


# --- RuleMatcher: anchored rules ---------------------------------------------


def test_anchored_directory_rule_matches_exact_and_nested():
    matcher = RuleMatcher(["android/.gradle/"])
    assert matcher.is_excluded("android/.gradle")
    assert matcher.is_excluded("android/.gradle/caches/build.bin")


def test_anchored_directory_rule_does_not_match_elsewhere_in_tree():
    matcher = RuleMatcher(["android/.gradle/"])
    # A same-named directory nested somewhere else must NOT match — this
    # is exactly why anchored rules exist.
    assert not matcher.is_excluded("vendor/android/.gradle/file.bin")
    assert not matcher.is_excluded("mobile/android/.gradle")


def test_anchored_file_rule_matches_only_exact_path():
    matcher = RuleMatcher(["public/generated/manifest.json"])
    assert matcher.is_excluded("public/generated/manifest.json")
    assert not matcher.is_excluded("web/public/generated/manifest.json")
    assert not matcher.is_excluded("public/generated/other.json")


def test_anchored_glob_rule():
    matcher = RuleMatcher(["public/generated/*.tmp"])
    assert matcher.is_excluded("public/generated/scratch.tmp")
    assert not matcher.is_excluded("public/other/scratch.tmp")


# --- RuleMatcher: multiple rules combined ------------------------------------


def test_matcher_combines_multiple_rules():
    matcher = RuleMatcher([".venv/", "__pycache__/", "*.pyc", ".coverage"])
    assert matcher.is_excluded(".venv/lib/site-packages/x.py")
    assert matcher.is_excluded("app/__pycache__/x.cpython-312.pyc")
    assert matcher.is_excluded("standalone.pyc")
    assert matcher.is_excluded(".coverage")
    assert not matcher.is_excluded("app/views.py")
    assert not matcher.is_excluded("manage.py")


def test_matcher_backslash_paths_are_normalized():
    matcher = RuleMatcher(["node_modules/"])
    assert matcher.is_excluded("web\\node_modules\\pkg\\index.js")


# --- merge_rules --------------------------------------------------------------


def test_merge_rules_preserves_order_profile_then_custom():
    merged = merge_rules([".venv/", "__pycache__/"], ["local.settings.json"])
    assert merged == [".venv/", "__pycache__/", "local.settings.json"]


def test_merge_rules_drops_exact_duplicates():
    merged = merge_rules([".venv/", "*.pyc"], ["*.pyc", "local.settings.json"])
    assert merged == [".venv/", "*.pyc", "local.settings.json"]
