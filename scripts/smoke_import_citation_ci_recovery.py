#!/usr/bin/env python3
"""通过真实 CLI 与 HTTP 服务冒烟验证导入资料的引用链路。"""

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
MODEL_ENVIRONMENT_KEYS = (
    "LOCAL_RAG_BASE_URL",
    "LOCAL_RAG_MODEL",
    "LOCAL_RAG_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_API_BASE",
    "OPENAI_MODEL",
    "OPENAI_API_KEY",
)
TITLE = "引用恢复须知.txt"
TEXT = (
    "冒烟校验标记 importcitationcirecovery34k：签收后 17 天内可以申请退货；"
    "审核通过后 3 个工作日内原路退款。"
)
QUESTION = "importcitationcirecovery34k 对应的退货期限和退款到账时间是什么？"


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
            f"命令 {' '.join(arguments)} 失败（退出码 {result.returncode}）：\n"
            f"{result.stdout}\n{result.stderr}"
        )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"命令未返回有效 JSON：{result.stdout}") from error
    if not isinstance(payload, dict):
        raise RuntimeError(f"命令未返回 JSON 对象：{payload!r}")
    return payload


def request_json(
    base_url: str,
    route: str,
    payload: dict[str, object] | None = None,
    timeout: float = 30,
) -> dict[str, object]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload else None
    request = Request(
        base_url + route,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if data else "GET",
    )
    with urlopen(request, timeout=timeout) as response:
        result = json.load(response)
    if not isinstance(result, dict):
        raise RuntimeError(f"{route} 未返回 JSON 对象：{result!r}")
    return result


def verify_import(environment: dict[str, str], source_path: Path) -> None:
    result = run_json_cli(environment, "import", str(source_path))
    expected = {
        "imported": 1,
        "unchanged": 0,
        "removed": 0,
        "documents": 1,
        "passages": 1,
        "errors": [],
    }
    if any(result.get(key) != value for key, value in expected.items()):
        raise RuntimeError(f"CLI 未成功导入本次测试资料：{result}")


def verify_http_workflow(
    environment: dict[str, str], work: Path, source_path: Path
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
                        f"真实服务提前退出（退出码 {server.returncode}）：\n"
                        f"{log_path.read_text(encoding='utf-8')}"
                    )
                try:
                    status = request_json(base_url, "/api/status", timeout=2)
                    break
                except (HTTPError, URLError, OSError, TimeoutError):
                    time.sleep(0.1)
            else:
                raise RuntimeError(
                    "真实服务未在 30 秒内就绪：\n"
                    f"{log_path.read_text(encoding='utf-8')}"
                )

            if status.get("documents") != 1 or status.get("passages") != 1:
                raise RuntimeError(f"服务未从导入后的数据库恢复资料：{status}")

            answer = request_json(
                base_url,
                "/api/ask",
                {"question": QUESTION, "collection": "default"},
            )
            answer_text = answer.get("answer")
            sources = answer.get("sources")
            scope = answer.get("source_scope")
            if (
                answer.get("mode") != "extractive"
                or not isinstance(answer_text, str)
                or "17 天" not in answer_text
                or "3 个工作日" not in answer_text
                or not isinstance(scope, dict)
                or scope.get("mode") != "all"
                or scope.get("document_count") != 1
                or not isinstance(scope.get("documents"), list)
                or len(scope["documents"]) != 1
                or not isinstance(scope["documents"][0], dict)
                or scope["documents"][0].get("title") != TITLE
                or not isinstance(sources, list)
                or len(sources) != 1
                or not isinstance(sources[0], dict)
            ):
                raise RuntimeError(f"问答未返回预期资料及唯一引用：{answer}")

            source = sources[0]
            passage_id = source.get("id")
            if (
                type(passage_id) is not int
                or passage_id <= 0
                or type(source.get("document_id")) is not int
                or source.get("document_id", 0) <= 0
                or scope["documents"][0].get("id") != source.get("document_id")
                or scope.get("matched_document_ids") != [source.get("document_id")]
                or scope.get("result_count") != 1
                or source.get("title") != TITLE
                or source.get("file") != str(source_path.resolve())
                or source.get("collection") != "default"
                or source.get("excerpt") != TEXT
                or source.get("url") != f"/source/{passage_id}"
            ):
                raise RuntimeError(f"引用未准确指向本次导入资料：{source}")

            try:
                with urlopen(base_url + str(source["url"]), timeout=10) as response:
                    page = html.unescape(response.read().decode("utf-8"))
                    content_type = response.headers.get("Content-Type", "")
                    status_code = response.status
            except HTTPError as error:
                raise RuntimeError(f"引用原文页请求失败：HTTP {error.code}") from error
            if (
                status_code != 200
                or "text/html" not in content_type
                or TITLE not in page
                or TEXT not in page
                or f"data-passage-id='{passage_id}'" not in page
            ):
                raise RuntimeError("引用原文页未返回本次资料的标题和完整原文")
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"{error.url} 请求失败：HTTP {error.code}：{detail}"
            ) from error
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
        prefix="import-citation-ci-recovery-", dir=os.environ.get("TMPDIR")
    ) as temporary:
        work = Path(temporary)
        source_path = work / TITLE
        source_path.write_text(TEXT + "\n", encoding="utf-8")
        environment = os.environ.copy()
        for name in MODEL_ENVIRONMENT_KEYS:
            environment.pop(name, None)
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
        environment["PYTHONDONTWRITEBYTECODE"] = "1"

        verify_import(environment, source_path)
        verify_http_workflow(environment, work, source_path)

    print("通过：真实 CLI 导入、HTTP 问答、引用元数据及原文回看均通过；临时资源已清理。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
