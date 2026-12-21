import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from urllib.parse import quote, quote_plus


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "smoke_source_passage_preview.py"
MODULE_SPEC = spec_from_file_location("smoke_source_passage_preview", MODULE_PATH)
if MODULE_SPEC is None or MODULE_SPEC.loader is None:
    raise ImportError(f"Could not load {MODULE_PATH}")
MODULE = module_from_spec(MODULE_SPEC)
MODULE_SPEC.loader.exec_module(MODULE)
EvidenceLog = MODULE.EvidenceLog


def test_evidence_redacts_paths_and_secrets_without_losing_traceback(tmp_path, monkeypatch):
    secret = "fixture-only-value"
    monkeypatch.setenv("SOURCE_PREVIEW_API_TOKEN", secret)
    work = Path("/private-fixture/验收 文档/工作区")
    evidence = EvidenceLog(tmp_path / "output.md", (work,))
    evidence.write(
        "exception-traceback.txt",
        'Traceback (most recent call last):\n  File "/external-fixture/runtime.py", line 42, in verify\n'
        f'    upload("{work}/示例.md")\nRuntimeError: {secret}\n'
        f"{quote(str(work))}\n{quote_plus(str(work))}\n",
    )

    text = (tmp_path / "exception-traceback.txt").read_text(encoding="utf-8")
    assert all(value not in text for value in (secret, str(work), quote(str(work)), quote_plus(str(work))))
    assert 'File "<运行环境>", line 42, in verify' in text
    assert 'upload("<工作目录>/示例.md")' in text
    assert "RuntimeError: <已脱敏>" in text


def test_browser_event_redacts_before_json_encoding(tmp_path, monkeypatch):
    monkeypatch.setenv("SOURCE_PREVIEW_API_TOKEN", 'fixture-"quoted"-value')
    evidence = EvidenceLog(tmp_path / "output.md", ())
    evidence.event(
        "pageerror",
        text='File "/external-fixture/runtime.py", line 42\nfixture-"quoted"-value',
        status=500,
    )

    record = json.loads((tmp_path / "browser-events.jsonl").read_text(encoding="utf-8"))
    assert record == {
        "event": "pageerror",
        "text": 'File "<运行环境>", line 42\n<已脱敏>',
        "status": 500,
    }
