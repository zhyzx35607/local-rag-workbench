#!/usr/bin/env python3
"""验证本地模型配置切换以及 429、真实 HTTP 超时后的原文降级。"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
EXPECTED_ANSWER = "30 天内"


def main() -> int:
    parser = argparse.ArgumentParser(description="验证本地模型切换、429 和超时降级")
    parser.add_argument("--evidence-dir", type=Path, help="保留临时资料、SQLite 和结果 JSON")
    arguments = parser.parse_args()

    from fastapi.testclient import TestClient

    from local_rag import answer as answer_module
    from local_rag.web import create_app

    if arguments.evidence_dir:
        evidence_dir = arguments.evidence_dir.resolve()
        evidence_dir.mkdir(parents=True, exist_ok=True)
        if (evidence_dir / "验收结果.json").exists():
            raise FileExistsError(f"验收证据目录已有结果文件：{evidence_dir}")
    else:
        evidence_dir = Path(tempfile.mkdtemp(prefix="local-model-fallback-"))
    if not SAMPLE.is_file():
        raise FileNotFoundError(f"找不到临时中文资料样本：{SAMPLE}")

    source = evidence_dir / SAMPLE.name
    source.write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    database = evidence_dir / "collection.sqlite3"
    fake_api_key = f"fixture-{secrets.token_hex(16)}"
    received_models: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            request_body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            model = request_body.get("model")
            received_models.append(model)
            if model == "fixture-rate-limit":
                body = json.dumps({"error": f"rate limit; echoed credential: {self.headers.get('Authorization', '')}"})
                self._send(429, body)
                return
            if model == "fixture-timeout":
                time.sleep(0.3)
            messages = request_body.get("messages", [])
            prompt = "\n".join(message.get("content", "") for message in messages)
            if QUESTION not in prompt or "30 天内可申请退款" not in prompt:
                self._send(400, json.dumps({"error": "expected Chinese source context"}))
                return
            response = json.dumps(
                {"choices": [{"message": {"content": f"【本地替身 {model}】根据资料可在 30 天内申请退款。[1]"}}]},
                ensure_ascii=False,
            )
            self._send(200, response)

        def _send(self, status: int, body: str) -> None:
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, _format: str, *_args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}/v1"
    environment_names = (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    )
    previous_environment = {name: os.environ.get(name) for name in environment_names}
    os.environ.update({
        "LOCAL_RAG_BASE_URL": base_url,
        "LOCAL_RAG_API_KEY": fake_api_key,
        "OPENAI_MODEL": "openai-model-must-not-win",
    })
    for name in ("OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_API_KEY"):
        os.environ.pop(name, None)

    answer_result: dict[str, object] = {}
    original_urlopen = urllib.request.urlopen
    try:
        with TestClient(create_app(database)) as client:
            uploaded = client.post(
                f"/api/upload?{urlencode({'filename': source.name, 'collection': 'default', 'ocr': 'false'})}",
                content=source.read_bytes(),
                headers={"Content-Type": "text/markdown; charset=utf-8"},
            )
            uploaded.raise_for_status()

            switched_answers = []
            for model in ("fixture-model-a", "fixture-model-b"):
                os.environ["LOCAL_RAG_MODEL"] = model
                response = client.post("/api/ask", json={"question": QUESTION, "collection": "default"})
                response.raise_for_status()
                result = response.json()
                assert result["mode"] == "llm", result
                assert model in result["answer"], result
                switched_answers.append(result)
            assert received_models[:2] == ["fixture-model-a", "fixture-model-b"], received_models

            os.environ["LOCAL_RAG_MODEL"] = "fixture-rate-limit"
            rate_response = client.post("/api/ask", json={"question": QUESTION, "collection": "default"})
            rate_response.raise_for_status()
            rate_result = rate_response.json()
            assert rate_result["mode"] == "extractive", rate_result
            assert EXPECTED_ANSWER in rate_result["answer"], rate_result
            assert "HTTP 429" in rate_result["notice"], rate_result
            assert fake_api_key not in json.dumps(rate_result, ensure_ascii=False)

            def short_timeout_urlopen(request, timeout=90):
                return original_urlopen(request, timeout=min(timeout, 0.05))

            answer_module.urllib.request.urlopen = short_timeout_urlopen
            os.environ["LOCAL_RAG_MODEL"] = "fixture-timeout"
            timeout_response = client.post("/api/ask", json={"question": QUESTION, "collection": "default"})
            timeout_response.raise_for_status()
            timeout_result = timeout_response.json()
            assert timeout_result["mode"] == "extractive", timeout_result
            assert EXPECTED_ANSWER in timeout_result["answer"], timeout_result
            assert "timed out" in timeout_result["notice"].lower(), timeout_result
            assert fake_api_key not in json.dumps(timeout_result, ensure_ascii=False)

        answer_result = {
            "result": "通过",
            "application_entry": "FastAPI create_app via /api/upload and /api/ask",
            "local_model_fixture": "127.0.0.1 OpenAI-compatible HTTP substitute",
            "source": source.name,
            "source_is_temporary_copy": True,
            "model_precedence": "LOCAL_RAG_MODEL overrides OPENAI_MODEL",
            "model_switch": {
                "requested": received_models[:2],
                "answers_mode": [result["mode"] for result in switched_answers],
            },
            "http_429_fallback": {
                "mode": rate_result["mode"],
                "answer_contains_source_fact": EXPECTED_ANSWER in rate_result["answer"],
                "notice": rate_result["notice"],
                "echoed_credential_absent": fake_api_key not in json.dumps(rate_result, ensure_ascii=False),
            },
            "http_timeout_fallback": {
                "client_timeout_seconds": 0.05,
                "mode": timeout_result["mode"],
                "answer_contains_source_fact": EXPECTED_ANSWER in timeout_result["answer"],
                "notice": timeout_result["notice"],
                "echoed_credential_absent": fake_api_key not in json.dumps(timeout_result, ensure_ascii=False),
            },
            "received_models": received_models,
            "secrets_saved": False,
        }
        (evidence_dir / "验收结果.json").write_text(
            json.dumps(answer_result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    finally:
        answer_module.urllib.request.urlopen = original_urlopen
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        for name, value in previous_environment.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    print(f"模型切换、429/超时原文降级及脱敏回放均通过：{evidence_dir / '验收结果.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
