#!/usr/bin/env python3
"""通过真实 CLI 和 HTTP 服务验证多资料导入后的问答引用恢复。"""

from __future__ import annotations

import html
import json
import os
import socket
import sqlite3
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
DOCUMENTS = {
    "青岚物流须知.txt": {
        "text": (
            "青岚物流恢复校验标记 qinglanortho19x："
            "签收后 13 天内可申请退货，审核通过后 2 个工作日内原路退款。"
        ),
        "question": "qinglanortho19x 对应的退货期限是什么？",
    },
    "赤霞设备须知.txt": {
        "text": (
            "赤霞设备恢复校验标记 chixiaviolet47q："
            "设备质保期为 29 个月，提交序列号后 4 小时内完成首次响应。"
        ),
        "question": "chixiaviolet47q 对应的设备质保期是多少？",
    },
}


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


def run_cli(environment: dict[str, str], *arguments: str) -> str:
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
    return result.stdout


def clean_environment(work: Path) -> dict[str, str]:
    environment = os.environ.copy()
    for name in MODEL_ENVIRONMENT_KEYS:
        environment.pop(name, None)
    environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


def verify_persistence(
    environment: dict[str, str], database_path: Path, source_paths: dict[str, Path]
) -> dict[str, int]:
    with sqlite3.connect(database_path) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT id, path, title FROM documents ORDER BY title, id"
        ).fetchall()
        if len(rows) != len(DOCUMENTS):
            raise RuntimeError(f"SQLite 中应有两份持久化资料，实际为 {len(rows)} 份")

        document_ids: dict[str, int] = {}
        for row in rows:
            title = row["title"]
            if title not in DOCUMENTS or row["path"] != str(source_paths[title].resolve()):
                raise RuntimeError(f"SQLite 资料记录与本次导入不匹配：{dict(row)}")
            if type(row["id"]) is not int or row["id"] <= 0:
                raise RuntimeError(f"SQLite 资料 ID 无效：{dict(row)}")
            document_ids[title] = row["id"]
            passages = connection.execute(
                "SELECT content FROM passages WHERE document_id = ? ORDER BY id",
                (row["id"],),
            ).fetchall()
            if len(passages) != 1 or passages[0]["content"].strip() != DOCUMENTS[title]["text"]:
                raise RuntimeError(f"SQLite 原文片段未与资料一致：{title}，{passages!r}")

    if len(set(document_ids.values())) != len(DOCUMENTS):
        raise RuntimeError(f"两份资料未获得互不相同的 ID：{document_ids}")

    listed = run_cli(environment, "documents")
    listed_rows = {tuple(line.split("\t", maxsplit=2)) for line in listed.splitlines()}
    expected_rows = {
        (str(document_ids[title]), title, str(path.resolve()))
        for title, path in source_paths.items()
    }
    if listed_rows != expected_rows:
        raise RuntimeError(f"CLI 未从持久化数据库恢复两份资料：{listed!r}")
    return document_ids


def request_json(base_url: str, route: str, payload: dict[str, object]) -> dict[str, object]:
    request = Request(
        base_url + route,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{route} 请求失败：HTTP {error.code}：{detail}") from error
    if not isinstance(result, dict):
        raise RuntimeError(f"{route} 未返回 JSON 对象：{result!r}")
    return result


def verify_answer(
    base_url: str,
    title: str,
    document: dict[str, str],
    document_id: int,
    all_document_ids: set[int],
    source_path: Path,
) -> int:
    result = request_json(
        base_url,
        "/api/ask",
        {"question": document["question"], "collection": "default"},
    )
    answer = result.get("answer")
    scope = result.get("source_scope")
    expected_scope_documents = {item["id"] for item in scope.get("documents", [])} if isinstance(scope, dict) else set()
    if (
        result.get("mode") != "extractive"
        or not isinstance(answer, str)
        or document["text"] not in answer
        or not isinstance(scope, dict)
        or scope.get("mode") != "all"
        or scope.get("document_count") != len(DOCUMENTS)
        or expected_scope_documents != all_document_ids
        or scope.get("matched_document_ids") != [document_id]
    ):
        raise RuntimeError(f"{title} 问答未从预期资料恢复本地摘录及检索范围：{result}")

    sources = result.get("sources")
    if not isinstance(sources, list) or len(sources) != 1 or not isinstance(sources[0], dict):
        raise RuntimeError(f"{title} 问答应只引用命中的资料：{result}")
    source = sources[0]
    passage_id = source.get("id")
    if (
        type(passage_id) is not int
        or passage_id <= 0
        or source.get("document_id") != document_id
        or source.get("title") != title
        or source.get("file") != str(source_path.resolve())
        or source.get("collection") != "default"
        or source.get("excerpt") != document["text"]
        or source.get("url") != f"/source/{passage_id}"
    ):
        raise RuntimeError(f"{title} 引用未准确指向预期资料和原文：{source}")

    try:
        with urlopen(base_url + str(source["url"]), timeout=10) as response:
            status = response.status
            content_type = response.headers.get("Content-Type", "")
            source_page = html.unescape(response.read().decode("utf-8"))
    except HTTPError as error:
        raise RuntimeError(f"{title} 引用原文回看失败：HTTP {error.code}") from error
    if (
        status != 200
        or "text/html" not in content_type
        or document["text"] not in source_page
        or title not in source_page
    ):
        raise RuntimeError(f"{title} 引用原文页面与导入资料不匹配：{source_page}")
    return passage_id


def verify_http_workflow(
    environment: dict[str, str],
    work: Path,
    source_paths: dict[str, Path],
    document_ids: dict[str, int],
) -> list[tuple[str, int]]:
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
                    f"真实 serve 未在 30 秒内就绪：\n{log_path.read_text(encoding='utf-8')}"
                )

            all_document_ids = set(document_ids.values())
            verified_sources = []
            for title, document in DOCUMENTS.items():
                passage_id = verify_answer(
                    base_url,
                    title,
                    document,
                    document_ids[title],
                    all_document_ids,
                    source_paths[title],
                )
                verified_sources.append((title, passage_id))
            return verified_sources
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
        prefix="import-citation-recovery-", dir=os.environ.get("TMPDIR")
    ) as temporary:
        work = Path(temporary)
        source_paths: dict[str, Path] = {}
        for title, document in DOCUMENTS.items():
            source_path = work / title
            source_path.write_text(document["text"] + "\n", encoding="utf-8")
            source_paths[title] = source_path

        environment = clean_environment(work)
        for index, (title, source_path) in enumerate(source_paths.items(), start=1):
            imported = run_json_cli(environment, "import", str(source_path))
            expected = {
                "imported": 1,
                "unchanged": 0,
                "removed": 0,
                "documents": index,
                "passages": 1,
                "errors": [],
            }
            if any(imported.get(name) != value for name, value in expected.items()):
                raise RuntimeError(f"真实 CLI 未成功导入 {title}：{imported}")

        document_ids = verify_persistence(
            environment, work / "collection.sqlite3", source_paths
        )
        verified_sources = verify_http_workflow(environment, work, source_paths, document_ids)
        print("通过：正式 CLI 分别导入 2 份不同中文资料，单次新增 1 份且无错误。")
        print("通过：SQLite 持久化及独立 CLI 重载一致，2 个资料 ID 互不相同。")
        for index, (title, passage_id) in enumerate(verified_sources, start=1):
            print(
                f"通过：资料{index} document_id={document_ids[title]}，source_id={passage_id}；"
                "mode=extractive，检索范围、引用归属、逐字摘录和原文页面一致。"
            )

    print("通过：临时资料库、资料正文与本地服务已清理。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
