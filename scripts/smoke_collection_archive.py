#!/usr/bin/env python3
"""通过真实 HTTP 服务验证资料档案的导出隔离、恢复和问答引用。"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SOURCE_COLLECTION = "archive-source"
UNRELATED_COLLECTION = "archive-unrelated"
RESTORED_COLLECTION = "archive-restored"
UNRELATED_MARKER = "violet satellite quarantine code 9462"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request_bytes(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    content_type: str | None = None,
    timeout: float = 120,
) -> bytes:
    headers = {"Content-Type": content_type} if content_type else {}
    request = Request(url, data=body, headers=headers, method=method)
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def request_json(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    response = request_bytes(
        url,
        method="GET" if payload is None else "POST",
        body=body,
        content_type="application/json" if payload is not None else None,
    )
    result = json.loads(response.decode("utf-8"))
    if not isinstance(result, dict):
        raise AssertionError(f"API 返回值不是 JSON 对象：{url}")
    return result


def wait_for_app(
    base_url: str,
    server: subprocess.Popen[bytes],
    log_path: Path,
) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8")
            raise RuntimeError(f"工作台启动失败，状态码 {server.returncode}：\n{log}")
        try:
            request_bytes(f"{base_url}/api/status", timeout=2)
            return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    log = log_path.read_text(encoding="utf-8")
    raise RuntimeError(f"等待工作台启动超时：\n{log}")


def stop_server(server: subprocess.Popen[bytes]) -> None:
    if server.poll() is not None:
        return
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=10)


def main() -> int:
    with tempfile.TemporaryDirectory(
        prefix="collection-archive-smoke-", dir=tempfile.gettempdir()
    ) as temporary:
        work = Path(temporary)
        source_path = work / "orchard-policy.md"
        unrelated_path = work / "unrelated-policy.md"
        source_content = (
            "# Orchard policy\n\n"
            "At sunset, the brass orchard key is kept inside locker 731 "
            "in the south greenhouse.\n"
        )
        source_path.write_text(source_content, encoding="utf-8")
        unrelated_path.write_text(
            f"# Unrelated policy\n\n{UNRELATED_MARKER}.\n", encoding="utf-8"
        )

        process_temporary = work / "service-tmp"
        process_temporary.mkdir()
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collections.sqlite3")
        environment["TMPDIR"] = str(process_temporary)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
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

        app_port = available_port()
        base_url = f"http://127.0.0.1:{app_port}"
        log_path = work / "workbench.log"
        with log_path.open("w", encoding="utf-8") as log:
            app_server = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "local_rag.cli",
                    "serve",
                    "--no-browser",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(app_port),
                ],
                cwd=ROOT,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                wait_for_app(base_url, app_server, log_path)

                for name in (
                    SOURCE_COLLECTION,
                    UNRELATED_COLLECTION,
                    RESTORED_COLLECTION,
                ):
                    request_json(f"{base_url}/api/collections", {"name": name})

                imported_source = request_json(
                    f"{base_url}/api/import",
                    {"path": str(source_path), "collection": SOURCE_COLLECTION},
                )
                assert imported_source.get("imported") == 1, imported_source
                imported_unrelated = request_json(
                    f"{base_url}/api/import",
                    {"path": str(unrelated_path), "collection": UNRELATED_COLLECTION},
                )
                assert imported_unrelated.get("imported") == 1, imported_unrelated

                collections_before = {
                    entry["name"]: entry
                    for entry in request_json(f"{base_url}/api/collections")["collections"]
                }
                for name in (SOURCE_COLLECTION, UNRELATED_COLLECTION):
                    assert collections_before[name]["documents"] == 1, collections_before
                    assert collections_before[name]["passages"] > 0, collections_before
                assert collections_before[RESTORED_COLLECTION]["documents"] == 0, collections_before
                unrelated_documents_url = (
                    f"{base_url}/api/documents?"
                    f"{urlencode({'collection': UNRELATED_COLLECTION})}"
                )
                unrelated_documents = request_json(unrelated_documents_url)

                archive_bytes = request_bytes(
                    f"{base_url}/api/collections/{SOURCE_COLLECTION}/archive"
                )
                archive_path = work / "source-collection.zip"
                archive_path.write_bytes(archive_bytes)
                with zipfile.ZipFile(archive_path) as archive:
                    members = archive.namelist()
                    manifest = json.loads(archive.read("manifest.json"))
                    assert manifest["collection"] == SOURCE_COLLECTION, manifest
                    assert manifest["document_count"] == 1, manifest
                    assert len(manifest["documents"]) == 1, manifest
                    assert manifest["table_count"] == 0, manifest
                    archived_document = manifest["documents"][0]
                    assert archived_document["filename"] == source_path.name, archived_document
                    assert archived_document["imported_at"], archived_document
                    assert set(members) == {"manifest.json", archived_document["file"]}, members
                    assert archive.read(archived_document["file"]).decode("utf-8") == source_content
                    assert all(
                        UNRELATED_MARKER.encode("utf-8") not in archive.read(member)
                        for member in members
                    ), "导出的档案包含其他资料集的内容。"

                source_path.unlink()
                restored = request_bytes(
                    f"{base_url}/api/collections/{RESTORED_COLLECTION}/archive",
                    method="POST",
                    body=archive_bytes,
                    content_type="application/zip",
                )
                restored_result = json.loads(restored.decode("utf-8"))
                assert restored_result["source_collection"] == SOURCE_COLLECTION, restored_result
                assert restored_result["collection"] == RESTORED_COLLECTION, restored_result
                assert restored_result["document_count"] == 1, restored_result

                documents_url = (
                    f"{base_url}/api/documents?"
                    f"{urlencode({'collection': RESTORED_COLLECTION})}"
                )
                documents = request_json(documents_url)["documents"]
                assert isinstance(documents, list) and len(documents) == 1, documents
                restored_document = documents[0]
                assert restored_document["title"] == archived_document["title"], restored_document
                assert restored_document["imported_at"] == archived_document["imported_at"], restored_document
                assert restored_document["file_type"] == archived_document["file_type"], restored_document
                expected_metadata = {
                    **archived_document["metadata"],
                    "source_path": archived_document["source_path"],
                    "original_filename": archived_document["filename"],
                }
                assert restored_document["metadata"] == expected_metadata, restored_document
                restored_path = Path(restored_document["path"])
                assert restored_path.is_file(), restored_document
                assert restored_path.read_text(encoding="utf-8") == source_content

                answer = request_json(
                    f"{base_url}/api/ask",
                    {
                        "collection": RESTORED_COLLECTION,
                        "question": "Where is the brass orchard key kept?",
                    },
                )
                assert answer["mode"] == "extractive", answer
                assert "notice" not in answer, answer
                assert source_content.split("\n\n", 1)[1].strip() in answer["answer"], answer
                assert UNRELATED_MARKER not in answer["answer"], answer
                sources = answer["sources"]
                assert isinstance(sources, list) and sources, answer
                assert sources[0]["collection"] == RESTORED_COLLECTION, sources
                assert sources[0]["document_id"] == restored_document["id"], sources
                assert sources[0]["title"] == archived_document["title"], sources
                assert "locker 731" in sources[0]["excerpt"], sources
                assert sources[0]["url"] == restored_document["source_url"], sources
                source_page = request_bytes(
                    urljoin(base_url, sources[0]["url"])
                ).decode("utf-8")
                assert "locker 731" in source_page, source_page
                assert archived_document["title"] in source_page, source_page
                assert UNRELATED_MARKER not in source_page, source_page
                original_file_link = re.search(
                    r"href=[\"'](?P<href>/source/\d+/file\?collection=archive-restored)[\"']",
                    source_page,
                )
                assert original_file_link, source_page
                original_file = request_bytes(
                    urljoin(base_url, original_file_link["href"])
                )
                assert original_file.decode("utf-8") == source_content

                collections_after = {
                    entry["name"]: entry
                    for entry in request_json(f"{base_url}/api/collections")["collections"]
                }
                assert set(collections_after) == set(collections_before), collections_after
                assert collections_after[SOURCE_COLLECTION] == collections_before[SOURCE_COLLECTION]
                assert collections_after[UNRELATED_COLLECTION] == collections_before[UNRELATED_COLLECTION]
                assert collections_after[RESTORED_COLLECTION]["documents"] == 1, collections_after
                assert collections_after[RESTORED_COLLECTION]["passages"] > 0, collections_after
                assert request_json(unrelated_documents_url) == unrelated_documents
                assert UNRELATED_MARKER in unrelated_path.read_text(encoding="utf-8")
            finally:
                stop_server(app_server)
        server_log = log_path.read_text(encoding="utf-8")
        assert not re.search(r'HTTP/\d(?:\.\d)?"\s+5\d\d\b', server_log), server_log

    print("资料档案导出隔离、恢复、集合与文档列表、本地问答及引用访问烟测通过，服务日志无 5xx。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
