#!/usr/bin/env python3
"""通过两个隔离的 HTTP 服务验证资料集选中项迁移。"""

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
from typing import TextIO
from urllib.error import URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SOURCE_COLLECTION = "transfer-source"
DESTINATION_COLLECTION = "transfer-destination"
UNSELECTED_MARKER = "violet satellite quarantine code 9462"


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


def request_json(
    url: str, payload: dict[str, object] | None = None
) -> dict[str, object]:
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


def launch_server(
    database_path: Path,
    temporary_path: Path,
    port: int,
    log_path: Path,
) -> tuple[subprocess.Popen[bytes], TextIO]:
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(database_path)
    environment["TMPDIR"] = str(temporary_path)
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

    log = log_path.open("w", encoding="utf-8")
    try:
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
    except Exception:
        log.close()
        raise
    return server, log


def documents_for(base_url: str, collection: str) -> list[dict[str, object]]:
    url = f"{base_url}/api/documents?{urlencode({'collection': collection})}"
    documents = request_json(url).get("documents")
    if not isinstance(documents, list):
        raise AssertionError(f"文档列表格式无效：{documents}")
    return documents


def collections_for(base_url: str) -> dict[str, dict[str, object]]:
    collections = request_json(f"{base_url}/api/collections").get("collections")
    if not isinstance(collections, list):
        raise AssertionError(f"资料集列表格式无效：{collections}")
    return {str(item["name"]): item for item in collections}


def main() -> int:
    with tempfile.TemporaryDirectory(
        prefix="source-collection-transfer-smoke-", dir=tempfile.gettempdir()
    ) as temporary:
        work = Path(temporary)
        source_input = work / "orchard-policy.md"
        unselected_input = work / "unselected-policy.md"
        source_content = (
            "# Orchard policy\n\n"
            "At sunset, the brass orchard key is kept inside locker 731 "
            "in the south greenhouse.\n"
        )
        source_input.write_text(source_content, encoding="utf-8")
        unselected_input.write_text(
            f"# Unselected policy\n\n{UNSELECTED_MARKER}.\n", encoding="utf-8"
        )

        source_temporary = work / "source-tmp"
        destination_temporary = work / "destination-tmp"
        source_temporary.mkdir()
        destination_temporary.mkdir()
        source_database = work / "source" / "collections.sqlite3"
        destination_database = work / "destination" / "collections.sqlite3"
        source_database.parent.mkdir()
        destination_database.parent.mkdir()
        assert source_database != destination_database

        source_port = available_port()
        destination_port = available_port()
        source_url = f"http://127.0.0.1:{source_port}"
        destination_url = f"http://127.0.0.1:{destination_port}"
        source_log_path = work / "source.log"
        destination_log_path = work / "destination.log"
        servers: list[subprocess.Popen[bytes]] = []
        log_handles: list[TextIO] = []

        try:
            source_server, source_log = launch_server(
                source_database, source_temporary, source_port, source_log_path
            )
            servers.append(source_server)
            log_handles.append(source_log)
            destination_server, destination_log = launch_server(
                destination_database,
                destination_temporary,
                destination_port,
                destination_log_path,
            )
            servers.append(destination_server)
            log_handles.append(destination_log)
            wait_for_app(source_url, source_server, source_log_path)
            wait_for_app(destination_url, destination_server, destination_log_path)

            request_json(f"{source_url}/api/collections", {"name": SOURCE_COLLECTION})
            request_json(
                f"{destination_url}/api/collections",
                {"name": DESTINATION_COLLECTION},
            )
            for path in (source_input, unselected_input):
                imported = request_json(
                    f"{source_url}/api/import",
                    {"path": str(path), "collection": SOURCE_COLLECTION},
                )
                assert imported.get("imported") == 1, imported

            source_collections_before = collections_for(source_url)
            source_documents_before = documents_for(source_url, SOURCE_COLLECTION)
            assert source_collections_before[SOURCE_COLLECTION]["documents"] == 2
            assert source_collections_before[SOURCE_COLLECTION]["passages"] > 0
            assert len(source_documents_before) == 2, source_documents_before
            selected_documents = [
                document
                for document in source_documents_before
                if Path(str(document["path"])).name == source_input.name
            ]
            assert len(selected_documents) == 1, source_documents_before
            selected_document = selected_documents[0]
            selected_id = selected_document["id"]
            assert isinstance(selected_id, int), selected_document

            destination_collections_before = collections_for(destination_url)
            assert destination_collections_before[DESTINATION_COLLECTION]["documents"] == 0
            assert SOURCE_COLLECTION not in destination_collections_before

            archive_bytes = request_bytes(
                f"{source_url}/api/collections/{SOURCE_COLLECTION}/archive/selected",
                method="POST",
                body=json.dumps({"document_ids": [selected_id]}).encode("utf-8"),
                content_type="application/json",
            )
            archive_path = work / "selected-documents.zip"
            archive_path.write_bytes(archive_bytes)
            with zipfile.ZipFile(archive_path) as archive:
                members = archive.namelist()
                manifest = json.loads(archive.read("manifest.json"))
                assert manifest["collection"] == SOURCE_COLLECTION, manifest
                assert manifest["document_count"] == 1, manifest
                assert len(manifest["documents"]) == 1, manifest
                assert manifest["table_count"] == 0, manifest
                archived_document = manifest["documents"][0]
                assert archived_document["filename"] == source_input.name, archived_document
                assert archived_document["title"] == selected_document["title"], archived_document
                assert archived_document["imported_at"], archived_document
                assert set(members) == {"manifest.json", archived_document["file"]}, members
                assert archive.read(archived_document["file"]).decode("utf-8") == source_content
                assert all(
                    UNSELECTED_MARKER.encode("utf-8") not in archive.read(member)
                    for member in members
                ), "导出的资料档案包含未选中文档。"

            imported_archive = request_bytes(
                f"{destination_url}/api/collections/{DESTINATION_COLLECTION}/archive",
                method="POST",
                body=archive_bytes,
                content_type="application/zip",
            )
            import_result = json.loads(imported_archive.decode("utf-8"))
            assert import_result["source_collection"] == SOURCE_COLLECTION, import_result
            assert import_result["collection"] == DESTINATION_COLLECTION, import_result
            assert import_result["document_count"] == 1, import_result

            destination_documents = documents_for(destination_url, DESTINATION_COLLECTION)
            assert len(destination_documents) == 1, destination_documents
            restored_document = destination_documents[0]
            assert restored_document["title"] == archived_document["title"], restored_document
            assert restored_document["imported_at"] == archived_document["imported_at"], restored_document
            assert restored_document["file_type"] == archived_document["file_type"], restored_document
            assert restored_document["metadata"]["original_filename"] == source_input.name, restored_document

            answer = request_json(
                f"{destination_url}/api/ask",
                {
                    "collection": DESTINATION_COLLECTION,
                    "question": "Where is the brass orchard key kept?",
                },
            )
            assert answer["mode"] == "extractive", answer
            assert "notice" not in answer, answer
            assert "locker 731" in answer["answer"], answer
            assert UNSELECTED_MARKER not in answer["answer"], answer
            sources = answer["sources"]
            assert isinstance(sources, list) and sources, answer
            citation = sources[0]
            assert citation["collection"] == DESTINATION_COLLECTION, citation
            assert citation["document_id"] == restored_document["id"], citation
            assert citation["title"] == archived_document["title"], citation
            assert "locker 731" in citation["excerpt"], citation
            assert citation["url"] == restored_document["source_url"], citation

            citation_page = request_bytes(
                urljoin(destination_url, str(citation["url"]))
            ).decode("utf-8")
            assert "locker 731" in citation_page, citation_page
            assert archived_document["title"] in citation_page, citation_page
            assert UNSELECTED_MARKER not in citation_page, citation_page
            original_file_link = re.search(
                rf"href=[\"'](?P<href>/source/\d+/file\?collection={re.escape(DESTINATION_COLLECTION)})[\"']",
                citation_page,
            )
            assert original_file_link, citation_page
            original_file = request_bytes(
                urljoin(destination_url, original_file_link["href"])
            )
            assert original_file.decode("utf-8") == source_content

            source_collections_after = collections_for(source_url)
            source_documents_after = documents_for(source_url, SOURCE_COLLECTION)
            assert source_collections_after == source_collections_before
            assert source_documents_after == source_documents_before
            destination_collections_after = collections_for(destination_url)
            assert set(destination_collections_after) == set(destination_collections_before)
            assert destination_collections_after[DESTINATION_COLLECTION]["documents"] == 1
            assert destination_collections_after[DESTINATION_COLLECTION]["passages"] > 0
            assert documents_for(destination_url, SOURCE_COLLECTION) == []
        finally:
            for server in reversed(servers):
                stop_server(server)
            for log in log_handles:
                log.close()

        for log_path in (source_log_path, destination_log_path):
            server_log = log_path.read_text(encoding="utf-8")
            assert not re.search(r'HTTP/\d(?:\.\d)?"\s+5\d\d\b', server_log), server_log

    print("选中文档跨服务迁移、问答引用与原文访问烟测通过，源资料集未变化且日志无 5xx。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
