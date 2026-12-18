from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "smoke_comparison_ci_recovery.py"
MODULE_SPEC = spec_from_file_location("smoke_comparison_ci_recovery", MODULE_PATH)
if MODULE_SPEC is None or MODULE_SPEC.loader is None:
    raise ImportError(f"Could not load {MODULE_PATH}")
MODULE = module_from_spec(MODULE_SPEC)
MODULE_SPEC.loader.exec_module(MODULE)
close_browser_session = MODULE.close_browser_session


class RecordingResource:
    def __init__(self, name: str, events: list[str], error: Exception | None = None):
        self.name = name
        self.events = events
        self.error = error

    def close(self) -> None:
        self.events.append(self.name)
        if self.error is not None:
            raise self.error


def test_close_browser_session_closes_context_before_browser():
    events: list[str] = []
    context = RecordingResource("context", events)
    browser = RecordingResource("browser", events)

    close_browser_session(context, browser)

    assert events == ["context", "browser"]


def test_close_browser_session_closes_browser_when_context_close_fails():
    events: list[str] = []
    context = RecordingResource("context", events, RuntimeError("context close failed"))
    browser = RecordingResource("browser", events)

    with pytest.raises(RuntimeError, match="context close failed"):
        close_browser_session(context, browser)

    assert events == ["context", "browser"]
