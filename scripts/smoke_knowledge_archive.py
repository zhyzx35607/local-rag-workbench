#!/usr/bin/env python3
"""通过真实网页验收资料档案导出、换库导入、检索及来源定位。"""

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
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
TABLE_EXAMPLE = ROOT / "examples" / "table_explorer" / "expenses.xlsx"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def main() -> int:
    for example in (EXAMPLE, TABLE_EXAMPLE):
        if not example.is_file():
            raise FileNotFoundError(f"找不到真实验收资料：{example}")

    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"
    temporary_root = ROOT / ".tasktmp"
    temporary_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="knowledge-archive-smoke-", dir=temporary_root) as temporary:
        temporary_path = Path(temporary)
        source_path = temporary_path / EXAMPLE.name
        shutil.copyfile(EXAMPLE, source_path)
        table_path = temporary_path / TABLE_EXAMPLE.name
        shutil.copyfile(TABLE_EXAMPLE, table_path)
        process_temporary = temporary_path / "tmp"
        process_temporary.mkdir()
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(temporary_path / "collections.sqlite3")
        environment["TMPDIR"] = str(process_temporary)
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
                    with urlopen(urljoin(base_url, "/api/status"), timeout=2):
                        pass
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("真实应用未能在 60 秒内启动")

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, env=environment)
                page = browser.new_page(viewport={"width": 1440, "height": 1000})
                page.set_default_timeout(30_000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base_url, wait_until="domcontentloaded")
                expect(page.locator("#collection-select")).to_be_enabled()

                page.locator("#new-collection-name").fill("档案来源库")
                page.locator('#create-collection-form button[type="submit"]').click()
                expect(page.locator("#collection-select")).to_have_value(
                    "档案来源库", timeout=30_000
                )
                page.locator("#folder-path").fill(str(source_path))
                page.locator("#import-button").click()
                expect(page.locator("#import-feedback")).to_contain_text("已添加 1 份文档")
                expect(page.locator("#knowledge-archive-export-button")).to_be_enabled()
                table_response = page.request.post(
                    f"{base_url}api/collections/档案来源库/tables?filename={TABLE_EXAMPLE.name}",
                    data=table_path.read_bytes(),
                    headers={"Content-Type": "application/octet-stream"},
                )
                assert table_response.ok, table_response.text()

                with page.expect_download() as download_info:
                    page.locator("#knowledge-archive-export-button").click()
                archive_path = temporary_path / "资料档案.zip"
                download_info.value.save_as(archive_path)
                with zipfile.ZipFile(archive_path) as archive:
                    manifest = json.loads(archive.read("manifest.json"))
                    assert manifest["collection"] == "档案来源库"
                    assert len(manifest["documents"]) == 1
                    document = manifest["documents"][0]
                    required_fields = {"filename", "title", "source_url", "source_path", "imported_at"}
                    assert required_fields.issubset(document), document
                    assert document["filename"] == EXAMPLE.name
                    assert document["title"] == EXAMPLE.name
                    assert document["source_path"] == str(source_path)
                    assert document["imported_at"], "档案未保留文档导入时间"
                    assert archive.read(document["file"]) == EXAMPLE.read_bytes()
                    assert manifest["table_count"] == 1
                    table = manifest["tables"][0]
                    assert table["filename"] == TABLE_EXAMPLE.name
                    assert table["format"] == "xlsx"
                    table_source_path = Path(table["source_path"])
                    table_store = temporary_path / "collections.sqlite3.tables" / "files"
                    assert table_source_path.is_relative_to(table_store.resolve())
                    assert table_source_path.read_bytes() == TABLE_EXAMPLE.read_bytes()
                    assert table["imported_at"], "档案未保留表格导入时间"
                    assert archive.read(table["file"]) == TABLE_EXAMPLE.read_bytes()

                source_path.unlink()
                table_source_path.unlink()
                page.locator("#new-collection-name").fill("档案迁移新库")
                page.locator('#create-collection-form button[type="submit"]').click()
                expect(page.locator("#collection-select")).to_have_value(
                    "档案迁移新库", timeout=30_000
                )
                expect(page.locator("#knowledge-archive-target")).to_have_text("档案迁移新库")
                page.locator("#knowledge-archive-file").set_input_files(archive_path)
                page.locator("#knowledge-archive-import-button").click()
                expect(page.locator("#knowledge-archive-feedback")).to_contain_text("恢复 1 份文档")
                expect(page.locator(".document-title")).to_have_text(EXAMPLE.name)
                expect(page.locator(".document-source-link")).to_be_visible()
                page.locator("#show-tables-view").click()
                expect(page.locator("#tables-view")).to_be_visible()
                table_item = page.locator(".table-library-item").filter(has_text=TABLE_EXAMPLE.name)
                expect(table_item).to_be_visible()
                expect(page.locator("#table-summary")).to_contain_text(TABLE_EXAMPLE.name)
                page.locator("#table-sheet").select_option("Expenses")
                expect(page.locator("#table-preview")).to_contain_text("125.5")
                table_source = page.locator(".table-source-link").first
                expect(table_source).to_be_visible()
                with page.expect_popup() as table_popup_info:
                    table_source.click()
                table_popup = table_popup_info.value
                table_popup.wait_for_load_state("domcontentloaded")
                expect(table_popup.locator("main")).to_contain_text(TABLE_EXAMPLE.name)
                expect(table_popup.locator("main")).to_contain_text("Source row")
                expect(table_popup.locator("main")).to_contain_text("Sales")
                expect(table_popup.locator("main")).to_contain_text("Travel")
                expect(table_popup.locator("main")).to_contain_text("125.5")
                expect(table_popup.locator("main")).to_contain_text(table["source_path"])
                expect(table_popup.locator("main")).to_contain_text(table["imported_at"])
                table_file_link = table_popup.get_by_role("link", name="打开原始文件", exact=True)
                table_original = page.request.get(urljoin(table_popup.url, table_file_link.get_attribute("href")))
                assert table_original.ok
                assert table_original.body() == TABLE_EXAMPLE.read_bytes()
                table_popup.close()
                page.locator("#show-workspace-view").click()

                page.locator("#search-query").fill("未拆封商品自购买之日起")
                page.locator("#search-button").click()
                result = page.locator(".result-card").filter(has_text=EXAMPLE.name).first
                expect(result).to_be_visible()
                expected = "未拆封商品自购买之日起 30 天内可申请退款"
                for link in (page.locator(".document-source-link"), result):
                    with page.expect_popup() as popup_info:
                        link.click()
                    popup = popup_info.value
                    popup.wait_for_load_state("domcontentloaded")
                    assert parse_qs(urlparse(popup.url).query)["collection"] == ["档案迁移新库"]
                    expect(popup.locator("h1")).to_have_text(EXAMPLE.name)
                    expect(popup.locator(".source-transcript pre")).to_contain_text(expected)
                    expect(popup.locator("main")).to_contain_text(str(source_path))
                    expect(popup.locator("main")).to_contain_text(document["imported_at"])
                    original_link = popup.get_by_role("link", name="打开原始文件", exact=True)
                    original = page.request.get(urljoin(popup.url, original_link.get_attribute("href")))
                    assert original.ok
                    assert original.body() == EXAMPLE.read_bytes()
                    popup.close()

                with page.expect_download() as download_info:
                    page.locator("#knowledge-archive-export-button").click()
                restored_archive_path = temporary_path / "迁移后档案.zip"
                download_info.value.save_as(restored_archive_path)
                with zipfile.ZipFile(restored_archive_path) as archive:
                    restored_manifest = json.loads(archive.read("manifest.json"))
                    restored_document = restored_manifest["documents"][0]
                    restored_table = restored_manifest["tables"][0]
                    for field in required_fields:
                        assert restored_document[field] == document[field], field
                    assert archive.read(restored_document["file"]) == EXAMPLE.read_bytes()
                    assert restored_manifest["table_count"] == 1
                    assert restored_table["filename"] == table["filename"]
                    assert restored_table["format"] == table["format"]
                    assert restored_table["source_path"] == table["source_path"]
                    assert restored_table["imported_at"] == table["imported_at"]
                    assert archive.read(restored_table["file"]) == TABLE_EXAMPLE.read_bytes()
                assert errors == [], errors
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    print("真实网页文档与表格档案导出、换库恢复、检索和来源定位验收通过，原文件与元数据已核对。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
