import os
from pathlib import Path

import pytest

from app.rules.matcher import scan_source


def _touch(path: Path, content: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


@pytest.fixture
def django_project(tmp_path):
    root = tmp_path / "backend"
    _touch(root / "manage.py")
    _touch(root / "config" / "settings.py")
    _touch(root / "api" / "views.py")
    _touch(root / "api" / "models.py")
    _touch(root / "api" / "__pycache__" / "views.cpython-312.pyc")
    _touch(root / ".venv" / "lib" / "site-packages" / "django" / "__init__.py")
    _touch(root / ".venv" / "pyvenv.cfg")
    _touch(root / ".coverage")
    _touch(root / "db.sqlite3")
    _touch(root / ".git" / "HEAD")
    return root


@pytest.fixture
def nextjs_project(tmp_path):
    root = tmp_path / "web"
    _touch(root / "package.json")
    _touch(root / "next.config.js")
    _touch(root / "app" / "page.tsx")
    _touch(root / "app" / "layout.tsx")
    _touch(root / "node_modules" / "react" / "index.js")
    _touch(root / "node_modules" / "next" / "dist" / "compiled.js")
    _touch(root / ".next" / "cache" / "webpack" / "blob.bin")
    return root


@pytest.fixture
def flutter_project(tmp_path):
    root = tmp_path / "mobile"
    _touch(root / "pubspec.yaml")
    _touch(root / "lib" / "main.dart")
    _touch(root / ".dart_tool" / "package_config.json")
    _touch(root / "build" / "app" / "outputs" / "apk" / "app.apk")
    _touch(root / "android" / "app" / "src" / "main" / "AndroidManifest.xml")
    _touch(root / "android" / ".gradle" / "caches" / "some.bin")
    return root


DJANGO_RULES = [
    ".venv/",
    "venv/",
    "env/",
    "__pycache__/",
    "*.pyc",
    ".pytest_cache/",
    ".mypy_cache/",
    ".coverage",
    "*.sqlite3",
    "staticfiles/",
    "media/",
    ".git/",
    ".DS_Store",
    "*.log",
]

NEXTJS_RULES = [
    "node_modules/",
    ".next/",
    "out/",
    "dist/",
    ".turbo/",
    "coverage/",
    ".vercel/",
    ".git/",
    ".DS_Store",
    "*.log",
]

FLUTTER_RULES = [
    ".dart_tool/",
    "build/",
    ".flutter-plugins",
    ".flutter-plugins-dependencies",
    ".packages",
    "android/.gradle/",
    "ios/Pods/",
    ".git/",
    ".DS_Store",
    "*.log",
]


def test_django_scan_excludes_venv_and_pycache_and_includes_source(django_project):
    included = set(scan_source(django_project, DJANGO_RULES))
    assert "manage.py" in included
    assert "config/settings.py" in included
    assert "api/views.py" in included
    assert "api/models.py" in included

    assert "api/__pycache__/views.cpython-312.pyc" not in included
    assert not any(p.startswith(".venv/") for p in included)
    assert ".coverage" not in included
    assert "db.sqlite3" not in included
    assert not any(p.startswith(".git/") for p in included)


def test_nextjs_scan_excludes_node_modules_and_next_and_includes_source(nextjs_project):
    included = set(scan_source(nextjs_project, NEXTJS_RULES))
    assert "package.json" in included
    assert "next.config.js" in included
    assert "app/page.tsx" in included
    assert "app/layout.tsx" in included

    assert not any(p.startswith("node_modules/") for p in included)
    assert not any(p.startswith(".next/") for p in included)


def test_flutter_scan_excludes_dart_tool_and_build_but_keeps_android_source(flutter_project):
    included = set(scan_source(flutter_project, FLUTTER_RULES))
    assert "pubspec.yaml" in included
    assert "lib/main.dart" in included
    assert "android/app/src/main/AndroidManifest.xml" in included

    assert not any(p.startswith(".dart_tool/") for p in included)
    assert not any(p.startswith("build/") for p in included)
    # The anchored rule "android/.gradle/" must only exclude that exact
    # nested path, not the sibling android/app/ source tree.
    assert not any(p.startswith("android/.gradle/") for p in included)
    assert any(p.startswith("android/app/") for p in included)


def test_scan_prunes_excluded_directories_without_descending(tmp_path, monkeypatch):
    """Verify pruning actually happens (not just correct output) by planting
    a file inside an excluded directory that would be unreadable if the
    walk tried to enter it, and confirming no error is raised."""
    root = tmp_path / "project"
    _touch(root / "main.py")
    trap_dir = root / "node_modules" / "pkg"
    _touch(trap_dir / "index.js")

    # Make the excluded directory unreadable to prove os.walk never
    # attempts to list it. Skipped on platforms/runners where chmod
    # doesn't restrict root (permissions are frequently a no-op for uid 0).
    excluded_dir = root / "node_modules"
    os.chmod(excluded_dir, 0o000)
    try:
        if os.access(excluded_dir, os.R_OK):
            pytest.skip("Cannot restrict directory read access in this environment")
        included = list(scan_source(root, ["node_modules/"]))
        assert included == ["main.py"]
    finally:
        os.chmod(excluded_dir, 0o755)


def test_scan_returns_deterministic_order_across_repeated_runs(tmp_path):
    # scan_source promises deterministic order *per directory* (files and
    # subdirectories are sorted before being walked), not a single global
    # lexicographic sort of the flattened result — os.walk yields a
    # directory's own entries before descending into its subdirectories,
    # so "sub/beta.py" legitimately comes after a root-level "zebra.py".
    # What must hold is that repeated scans of the same tree always
    # produce the exact same order, which is what makes PACK's output
    # reproducible.
    root = tmp_path / "project"
    _touch(root / "zebra.py")
    _touch(root / "alpha.py")
    _touch(root / "sub" / "beta.py")
    first = list(scan_source(root, []))
    second = list(scan_source(root, []))
    assert first == second
    assert first == ["alpha.py", "zebra.py", "sub/beta.py"]


def test_scan_sorts_entries_within_each_directory(tmp_path):
    root = tmp_path / "project"
    _touch(root / "sub" / "zebra.py")
    _touch(root / "sub" / "alpha.py")
    included = list(scan_source(root, []))
    assert included == ["sub/alpha.py", "sub/zebra.py"]


def test_scan_empty_rules_includes_everything(tmp_path):
    root = tmp_path / "project"
    _touch(root / "a.py")
    _touch(root / "sub" / "b.py")
    included = set(scan_source(root, []))
    assert included == {"a.py", "sub/b.py"}


def test_scan_custom_rules_layer_on_top_of_profile_rules(django_project):
    _touch(django_project / "local.settings.json")
    rules = DJANGO_RULES + ["local.settings.json"]
    included = set(scan_source(django_project, rules))
    assert "local.settings.json" not in included
    assert "manage.py" in included
