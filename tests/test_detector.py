from pathlib import Path

from app.rules.detector import detect_technology


def _touch(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")


def test_detects_django_from_manage_py(tmp_path):
    _touch(tmp_path / "manage.py")
    result = detect_technology(tmp_path)
    assert result is not None
    assert result.technology == "Django"
    assert result.suggested_profile == "django"
    assert result.matched_on == "manage.py"


def test_detects_flutter_from_pubspec(tmp_path):
    _touch(tmp_path / "pubspec.yaml")
    result = detect_technology(tmp_path)
    assert result.technology == "Flutter"
    assert result.suggested_profile == "flutter"


def test_detects_nextjs_over_bare_package_json(tmp_path):
    _touch(tmp_path / "package.json")
    _touch(tmp_path / "next.config.js")
    result = detect_technology(tmp_path)
    assert result.technology == "Next.js"
    assert result.suggested_profile == "nextjs"


def test_detects_nextjs_with_ts_config_variant(tmp_path):
    _touch(tmp_path / "package.json")
    _touch(tmp_path / "next.config.mjs")
    result = detect_technology(tmp_path)
    assert result.technology == "Next.js"


def test_falls_back_to_generic_node_without_next_config(tmp_path):
    _touch(tmp_path / "package.json")
    result = detect_technology(tmp_path)
    assert result.technology == "Node/JavaScript"
    assert result.suggested_profile is None  # no shipped "node" profile


def test_returns_none_for_unrecognized_directory(tmp_path):
    _touch(tmp_path / "README.md")
    assert detect_technology(tmp_path) is None


def test_returns_none_for_nonexistent_path(tmp_path):
    assert detect_technology(tmp_path / "does-not-exist") is None


def test_ignores_nested_marker_files(tmp_path):
    # A manage.py buried in a subdirectory (e.g. a bundled example app)
    # should not cause the top-level source to be detected as Django.
    _touch(tmp_path / "examples" / "demo" / "manage.py")
    assert detect_technology(tmp_path) is None


def test_detection_is_purely_advisory_and_side_effect_free(tmp_path):
    _touch(tmp_path / "manage.py")
    before = sorted(p.name for p in tmp_path.iterdir())
    detect_technology(tmp_path)
    after = sorted(p.name for p in tmp_path.iterdir())
    assert before == after  # detection never writes anything
