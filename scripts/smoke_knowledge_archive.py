#!/usr/bin/env python3
"""用真实资料和浏览器 API 验收资料档案迁移、检索及来源定位。"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote, urlencode, urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"


def cli_command() -> list[str]:
    executable = shutil.which("rag-workbench") or shutil.which("local-rag")
    if executable:
        return [executable]
    return [sys.executable, "-m", "local_rag.cli"]


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request(
    base_url: str,
    path: str,
    *,
    payload: dict[str, object] | bytes | None = None,
    content_type: str | None = None,
    method: str | None = None,
) -> tuple[object, str]:
    headers = {"Accept": "application/json"}
    data: bytes | None = None
    if isinstance(payload, bytes):
        data = payload
        headers["Content-Type"] = content_type or "application/octet-stream"
    elif payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    outgoing = Request(
        urljoin(base_url, quote(path, safe="/%?=&:")),
        data=data,
        headers=headers,
        method=method or ("POST" if data is not None else "GET"),
    )
    with urlopen(outgoing, timeout=10) as response:
        body = response.read()
        response_type = response.headers.get("Content-Type", "")
    if "json" in response_type and body:
        return json.loads(body.decode("utf-8")), response_type
    if response_type.startswith("text/"):
        return body.decode("utf-8"), response_type
    return body, response_type


def main() -> int:
    if not EXAMPLE.is_file():
        raise FileNotFoundError(f"找不到真实验收资料：{EXAMPLE}")

    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"
    with tempfile.TemporaryDirectory(prefix="knowledge-archive-smoke-") as temporary:
        temporary_path = Path(temporary)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(temporary_path / "collections.sqlite3")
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

        server = subprocess.Popen(
            [
                *cli_command(),
                "serve",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=environment,
            cwd=ROOT,
        )
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"真实应用提前退出，状态码 {server.returncode}")
                try:
                    request(base_url, "/api/status")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("真实应用未能在 60 秒内启动")

            request(base_url, "/api/collections", payload={"name": "档案来源库"})
            imported, _ = request(
                base_url,
                "/api/import",
                payload={"path": str(EXAMPLE), "collection": "档案来源库"},
            )
            if imported.get("errors") or imported.get("imported") != 1:
                raise AssertionError(f"真实示例文档未能入库：{imported}")

            archive_bytes, media_type = request(
                base_url, "/api/collections/档案来源库/archive"
            )
            if not isinstance(archive_bytes, bytes) or "zip" not in media_type:
                raise AssertionError(f"档案导出没有返回 ZIP：{media_type}")
            archive_path = temporary_path / "资料档案.zip"
            archive_path.write_bytes(archive_bytes)
            with zipfile.ZipFile(archive_path) as archive:
                manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
                documents = manifest["documents"]
                if len(documents) != 1:
                    raise AssertionError(f"档案中的文档数量不符：{documents}")
                document = documents[0]
                required_fields = {"filename", "title", "source_url", "imported_at"}
                if not required_fields.issubset(document):
                    raise AssertionError(f"档案清单缺少可读元数据：{document}")
                if document["filename"] != EXAMPLE.name or document["title"] != EXAMPLE.name:
                    raise AssertionError(f"档案未保留原始文件标题：{document}")
                if not document["imported_at"]:
                    raise AssertionError("档案未保留文档导入时间")
                if EXAMPLE.read_bytes() != archive.read(document["file"]):
                    raise AssertionError("档案中的原文件内容与示例文件不一致")

            request(base_url, "/api/collections", payload={"name": "档案迁移新库"})
            restored, _ = request(
                base_url,
                "/api/collections/档案迁移新库/archive",
                payload=archive_bytes,
                content_type="application/zip",
            )
            if restored.get("document_count") != 1:
                raise AssertionError(f"资料档案未导入新知识库：{restored}")

            documents_result, _ = request(
                base_url, "/api/documents?collection=%E6%A1%A3%E6%A1%88%E8%BF%81%E7%A7%BB%E6%96%B0%E5%BA%93"
            )
            listed = documents_result.get("documents", [])
            if len(listed) != 1 or listed[0]["title"] != EXAMPLE.name:
                raise AssertionError(f"新知识库文档列表未保留原文标题：{documents_result}")

            query = urlencode({"q": "未拆封商品自购买之日起", "collection": "档案迁移新库"})
            search_result, _ = request(base_url, f"/api/search?{query}")
            hits = search_result.get("results", [])
            if not hits or not any(item["title"] == EXAMPLE.name for item in hits):
                raise AssertionError(f"迁移后的知识库未命中真实示例文档：{search_result}")

            source_url = next(item["url"] for item in hits if item["title"] == EXAMPLE.name)
            source_page, source_type = request(base_url, source_url)
            expected = "未拆封商品自购买之日起 30 天内可申请退款"
            if "text/html" not in source_type or expected not in source_page:
                raise AssertionError("命中来源页未显示原文及命中内容")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    print("资料档案迁移、检索及来源定位冒烟验收通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
