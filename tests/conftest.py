"""
Shared pytest configuration.

If no display server is available (headless CI, this sandbox, etc.) and
QT_QPA_PLATFORM hasn't already been set, default Qt to the "offscreen"
platform plugin so `tests/test_ui_main_window.py` can construct real
QApplication/QWidget instances without a display. This only fills in a
default -- an explicit QT_QPA_PLATFORM in the environment (e.g. a real
desktop test run) is left alone.
"""

from __future__ import annotations

import os


def _headless() -> bool:
    if os.name == "nt" or sys_platform_is_darwin():
        return False
    return not os.environ.get("DISPLAY")


def sys_platform_is_darwin() -> bool:
    import sys

    return sys.platform == "darwin"


if "QT_QPA_PLATFORM" not in os.environ and _headless():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
