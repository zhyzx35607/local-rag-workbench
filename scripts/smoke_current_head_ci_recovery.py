#!/usr/bin/env python3
"""通过真实 CLI 导入资料，并经 HTTP API 提问和回看引用原文。"""

from __future__ import annotations

import html
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
ORIGINAL_TEXT = (
    "现行入口恢复标记 currentheadcirecoverymarker 的退款期限为签收后 17 天，"
    "审核通过后 3 个工作日原路退款。"
)


def run_json_cli(environment: dict[str, str], *arguments: str) -> dict[str, object]:
    result = subprocess.run(
        [sys.executable, "-m", "local_rag.cli", *arguments],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"命令 {' '.join(arguments)} 执行失败（退出码 {result.returncode}）：\n"
            f"{result.stdout}\n{result.stderr}"
        )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"命令未返回有效 JSON：{result.stdout}") from error
    if not isinstance(payload, dict):
        raise RuntimeError(f"命令未返回 JSON 对象：{payload!r}")
    return payload


def verify_answer(base_url: str, document: Path) -> dict[str, object]:
    http_request = Request(
        base_url + "/api/ask",
        data=json.dumps(
            {
                "question": "currentheadcirecoverymarker 的退款期限和退款到账时间是多少？",
                "collection": "default",
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(http_request, timeout=30) as response:
            result = json.load(response)
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"问答 API 请求失败：HTTP {error.code}：{detail}") from error
    if not isinstance(result, dict):
        raise RuntimeError(f"问答 API 未返回 JSON 对象：{result!r}")
    answer = result.get("answer")
    scope = result.get("source_scope")
    if (
        result.get("mode") != "extractive"
        or not isinstance(scope, dict)
        or scope.get("mode") != "all"
        or scope.get("document_count") != 1
        or scope.get("documents") != [{"id": 1, "title": document.name}]
        or not isinstance(answer, str)
        or ORIGINAL_TEXT not in answer
    ):
        raise RuntimeError(f"问答未返回本次资料中的完整退款规定：{result}")
    sources = result.get("sources")
    if not isinstance(sources, list) or len(sources) != 1:
        raise RuntimeError(f"问答应只引用本次导入的一份资料：{result}")
    source = sources[0]
    if not isinstance(source, dict):
        raise RuntimeError(f"引用不是有效对象：{source!r}")
    passage_id = source.get("id")
    document_id = source.get("document_id")
    if (
        type(passage_id) is not int
        or passage_id <= 0
        or type(document_id) is not int
        or document_id <= 0
        or source.get("file") != str(document.resolve())
        or source.get("title") != document.name
        or source.get("collection") != "default"
        or source.get("excerpt") != ORIGINAL_TEXT
        or source.get("url") != f"/source/{passage_id}"
    ):
        raise RuntimeError(f"引用未准确指向本次资料及原文：{source}")
    return source


def verify_http_workflow(
    environment: dict[str, str], work: Path, document: Path
) -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    log_path = work / "serve.log"
    with log_path.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "local_rag.cli",
                "serve",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=ROOT,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(
                        f"真实 serve 提前退出（退出码 {server.returncode}）：\n"
                        f"{log_path.read_text(encoding='utf-8')}"
                    )
                try:
                    with urlopen(base_url + "/api/status", timeout=2):
                        break
                except (URLError, OSError, TimeoutError):
                    time.sleep(0.1)
            else:
                raise RuntimeError(
                    "真实 serve 未在 30 秒内就绪：\n"
                    f"{log_path.read_text(encoding='utf-8')}"
                )

            source = verify_answer(base_url, document)
            try:
                with urlopen(base_url + str(source["url"]), timeout=10) as response:
                    status = response.status
                    content_type = response.headers.get("Content-Type", "")
                    body = response.read().decode("utf-8")
            except HTTPError as error:
                raise RuntimeError(f"引用原文 HTTP 请求失败：{error}") from error
            if (
                status != 200
                or "text/html" not in content_type
                or ORIGINAL_TEXT not in html.unescape(body)
                or str(source["title"]) not in html.unescape(body)
                or f"data-passage-id='{source['id']}'" not in body
            ):
                raise RuntimeError(f"引用 HTTP 回看未返回对应片段和完整原文：{body}")
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=10)


def main() -> int:
    with tempfile.TemporaryDirectory(
        prefix="current-head-ci-recovery-", dir=os.environ.get("TMPDIR")
    ) as temporary:
        work = Path(temporary)
        document = work / "退款须知.txt"
        document.write_text(ORIGINAL_TEXT + "\n", encoding="utf-8")
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        for name in (
            "LOCAL_RAG_BASE_URL",
            "LOCAL_RAG_MODEL",
            "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "OPENAI_MODEL",
            "OPENAI_API_KEY",
        ):
            environment.pop(name, None)
        imported = run_json_cli(environment, "import", str(document))
        expected = {
            "imported": 1,
            "unchanged": 0,
            "removed": 0,
            "documents": 1,
            "passages": 1,
            "errors": [],
        }
        if any(imported.get(name) != value for name, value in expected.items()):
            raise RuntimeError(f"真实 CLI 未成功导入唯一测试资料：{imported}")
        verify_http_workflow(environment, work, document)
    print("通过：真实 CLI 导入、HTTP 问答和引用原文回看均与本次资料一致，临时服务及资料已清理。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
