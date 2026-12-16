#!/usr/bin/env python3
"""Run a real web-server smoke test for isolated knowledge-base spaces."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote, urlencode, urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "collections"


def request(
    base_url: str,
    path: str,
    payload: dict[str, object] | None = None,
    method: str | None = None,
) -> tuple[object, str]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    outgoing = Request(
        quote(urljoin(base_url, path), safe=":/?&=%"),
        data=data,
        headers=headers,
        method=method or ("POST" if payload is not None else "GET"),
    )
    with urlopen(outgoing, timeout=10) as response:
        body = response.read().decode("utf-8")
        content_type = response.headers.get("Content-Type", "")
    if "json" in content_type and body:
        return json.loads(body), content_type
    return body, content_type


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def start_server(environment: dict[str, str], base_url: str, port: int) -> subprocess.Popen:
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
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"网页服务启动失败，退出码为 {server.returncode}")
        try:
            request(base_url, "/api/status")
            return server
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    server.terminate()
    server.wait(timeout=5)
    raise RuntimeError("网页服务在 60 秒内未能启动")


def stop_server(server: subprocess.Popen) -> None:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def expect_policy(answer: dict[str, object], collection_name: str, days: str, return_time: str) -> None:
    text = str(answer["answer"])
    sources = answer["sources"]
    if not isinstance(sources, list) or not sources:
        raise AssertionError(f"空间“{collection_name}”的回答缺少出处：{answer}")
    if days not in text:
        raise AssertionError(f"空间“{collection_name}”回答未包含本空间退款期限：{answer}")
    if any(source.get("collection") != collection_name for source in sources):
        raise AssertionError(f"回答混入其他空间的出处：{answer}")
    excerpts = [str(source.get("excerpt", "")) for source in sources]
    if not any(days in excerpt and return_time in excerpt for excerpt in excerpts):
        raise AssertionError(f"空间“{collection_name}”的出处摘录未支持完整政策：{answer}")


def check_citation(base_url: str, answer: dict[str, object], expected: tuple[str, ...]) -> None:
    source = answer["sources"][0]
    passage, content_type = request(base_url, str(source["url"]))
    if "text/html" not in content_type or not all(term in str(passage) for term in expected):
        raise AssertionError(f"出处链接未打开预期原文：{expected}")


def main() -> None:
    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"
    runtime_dir = Path(os.environ.get("TMPDIR", "/tmp"))
    runtime_dir.mkdir(parents=True, exist_ok=True)
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="rag-collections-", dir=runtime_dir) as temporary_directory:
        database_path = Path(temporary_directory) / "collections.sqlite3"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(database_path)
        for key in (
            "LOCAL_RAG_BASE_URL",
            "LOCAL_RAG_MODEL",
            "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "OPENAI_MODEL",
            "OPENAI_API_KEY",
        ):
            environment.pop(key, None)

        server = start_server(environment, base_url, port)
        try:
            page, content_type = request(base_url, "/")
            if "text/html" not in content_type or "browser interface is not installed" in str(page).lower():
                raise AssertionError("浏览器工作台未能加载")

            for name in ("项目甲", "项目乙", "空空间", "临时空间待改名"):
                request(base_url, "/api/collections", {"name": name})
            request(
                base_url,
                "/api/collections/临时空间待改名",
                {"new_name": "临时空间"},
                "PATCH",
            )
            request(base_url, "/api/collections/临时空间", method="DELETE")

            for name in ("项目甲", "项目乙"):
                imported, _ = request(
                    base_url,
                    "/api/import",
                    {"path": str(EXAMPLES / name), "collection": name},
                )
                if imported.get("errors"):
                    raise AssertionError(f"导入{name}资料失败：{imported}")

            for name in ("项目甲", "项目乙"):
                status, _ = request(base_url, f"/api/status?collection={name}")
                if status["documents"] != 1:
                    raise AssertionError(f"空间“{name}”资料数量应为 1：{status}")
            empty_documents, _ = request(base_url, "/api/documents?collection=空空间")
            empty_status, _ = request(base_url, "/api/status?collection=空空间")
            if empty_documents["documents"] or empty_status["documents"] != 0:
                raise AssertionError(f"空空间应显示 0 份资料：{empty_documents}, {empty_status}")

            answer_a, _ = request(
                base_url,
                "/api/ask",
                {"question": "退款的 30 天资格和 5 个工作日退回具体是什么？", "collection": "项目甲"},
            )
            answer_b, _ = request(
                base_url,
                "/api/ask",
                {"question": "退款的 7 天资格和 2 个工作日退回具体是什么？", "collection": "项目乙"},
            )
            expect_policy(answer_a, "项目甲", "30 天", "5 个工作日")
            expect_policy(answer_b, "项目乙", "7 天", "2 个工作日")
            if "7 天" in answer_a["answer"] or "2 个工作日" in answer_a["answer"]:
                raise AssertionError(f"项目甲回答混入项目乙政策：{answer_a}")
            if "30 天" in answer_b["answer"] or "5 个工作日" in answer_b["answer"]:
                raise AssertionError(f"项目乙回答混入项目甲政策：{answer_b}")
            check_citation(base_url, answer_a, ("30 天", "5 个工作日"))
            check_citation(base_url, answer_b, ("7 天", "2 个工作日"))

            empty_answer, _ = request(
                base_url,
                "/api/ask",
                {"question": "退款期限和处理时间是什么？", "collection": "空空间"},
            )
            if empty_answer["sources"]:
                raise AssertionError(f"空空间不应返回其他空间出处：{empty_answer}")

            moved, _ = request(
                base_url,
                "/api/documents/move",
                {
                    "path": answer_a["sources"][0]["file"],
                    "collection": "项目甲",
                    "destination_collection": "空空间",
                },
            )
            if moved.get("collection") != "空空间":
                raise AssertionError(f"资料迁移未进入目标空间：{moved}")
            source_count, _ = request(base_url, "/api/status?collection=项目甲")
            destination_count, _ = request(base_url, "/api/status?collection=空空间")
            if source_count["documents"] != 0 or destination_count["documents"] != 1:
                raise AssertionError("资料迁移后空间文档数不正确")
        finally:
            stop_server(server)

        server = start_server(environment, base_url, port)
        try:
            collections, _ = request(base_url, "/api/collections")
            names = {item["name"] for item in collections["collections"]}
            if not {"项目甲", "项目乙", "空空间"}.issubset(names) or "临时空间" in names:
                raise AssertionError(f"重启后知识库空间未正确恢复：{collections}")
            for name, count in (("项目甲", 0), ("项目乙", 1), ("空空间", 1)):
                status, _ = request(base_url, f"/api/status?collection={name}")
                if status["documents"] != count:
                    raise AssertionError(f"重启后空间“{name}”资料数量不正确：{status}")
            persisted_answer, _ = request(
                base_url,
                "/api/ask",
                {"question": "退款期限和处理时间是什么？", "collection": "空空间"},
            )
            expect_policy(persisted_answer, "空空间", "30 天", "5 个工作日")
            check_citation(base_url, persisted_answer, ("30 天", "5 个工作日"))
            default_documents, _ = request(base_url, "/api/documents")
            if default_documents["documents"]:
                raise AssertionError("旧版默认单库入口受到其他空间资料影响")
            removed, _ = request(
                base_url,
                "/api/documents?" + urlencode(
                    {"collection": "项目乙", "path": answer_b["sources"][0]["file"]}
                ),
                method="DELETE",
            )
            if removed.get("removed") != 1:
                raise AssertionError(f"未能从项目乙移除资料：{removed}")
            removed_documents, _ = request(base_url, "/api/documents?collection=项目乙")
            removed_status, _ = request(base_url, "/api/status?collection=项目乙")
            if removed_documents["documents"] or removed_status["documents"] != 0:
                raise AssertionError("移除资料后项目乙仍显示文档")
        finally:
            stop_server(server)

    print("知识库空间冒烟测试通过：空间管理、资料导入、迁移与移除、隔离问答、出处链接、空空间和重启恢复。")


if __name__ == "__main__":
    main()
