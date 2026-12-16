#!/usr/bin/env python3
"""Launch the real workspace and verify replacing one indexed source document."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from urllib.parse import urlencode

from playwright.sync_api import ConsoleMessage, Page, Response, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "替换资料来源冒烟验证"
SOURCE_FILENAME = "项目操作手册.md"
INDEPENDENT_FILENAME = "独立参考资料.md"
OLD_FACT = "sapphire river 4821"
NEW_FACT = "cobalt meadow 9364"
INDEPENDENT_FACT = "harbor lantern 2057"


def wait_for_server(server: subprocess.Popen[bytes], base: str, log_path: Path) -> None:
    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError(log_path.read_text(encoding="utf-8"))
        try:
            with urlopen(f"{base}/api/status", timeout=1):
                return
        except (URLError, TimeoutError, OSError):
            time.sleep(0.1)
    raise RuntimeError("等待本地工作台启动超时。")


def response_json(response: Response, label: str) -> dict[str, object]:
    body = response.text()
    if not response.ok:
        raise RuntimeError(f"{label}失败（HTTP {response.status}）：{body}")
    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError(f"{label}未返回 JSON 对象：{payload!r}")
    return payload


def documents_for(page: Page, base: str) -> list[dict[str, object]]:
    query = urlencode({"collection": COLLECTION})
    payload = response_json(page.request.get(f"{base}/api/documents?{query}"), "读取资料列表")
    documents = payload.get("documents")
    if not isinstance(documents, list):
        raise RuntimeError(f"资料列表格式无效：{payload}")
    return documents


def upload_through_workspace(page: Page, path: Path) -> None:
    page.locator("#upload-file").set_input_files(str(path))
    with page.expect_response(
        lambda response: "/api/upload?" in response.url,
        timeout=120_000,
    ) as pending:
        page.locator("#import-button").click()
    payload = response_json(pending.value, f"上传 {path.name}")
    if payload.get("imported") != 1 or payload.get("errors"):
        raise AssertionError(f"上传 {path.name} 未成功导入：{payload}")
    expect(page.locator("#import-feedback")).to_contain_text("已添加 1 份文档", timeout=30_000)


def search(page: Page, base: str, query: str, document_id: int) -> dict[str, object]:
    params = urlencode(
        {
            "q": query,
            "collection": COLLECTION,
            "document_ids": str(document_id),
        }
    )
    return response_json(page.request.get(f"{base}/api/search?{params}"), f"检索 {query}")


def verify_replacement(page: Page, base: str, screenshot_path: Path) -> None:
    page.goto(base, wait_until="domcontentloaded")
    page.locator("#new-collection-name").fill(COLLECTION)
    page.locator('#create-collection-form button[type="submit"]').click()
    expect(page.locator("#collection-select")).to_have_value(COLLECTION, timeout=30_000)

    with tempfile.TemporaryDirectory(prefix="replace-source-fixtures-") as fixture_dir:
        fixtures = Path(fixture_dir)
        source_path = fixtures / SOURCE_FILENAME
        independent_path = fixtures / INDEPENDENT_FILENAME
        source_path.write_text(
            f"# 项目操作手册\n\nThe retired access phrase is {OLD_FACT}.\n",
            encoding="utf-8",
        )
        independent_path.write_text(
            f"# 独立参考资料\n\nThe independent reference phrase is {INDEPENDENT_FACT}.\n",
            encoding="utf-8",
        )

        upload_through_workspace(page, source_path)
        upload_through_workspace(page, independent_path)
        documents = documents_for(page, base)
        by_title = {str(document["title"]): document for document in documents}
        assert set(by_title) == {SOURCE_FILENAME, INDEPENDENT_FILENAME}, documents
        source = by_title[SOURCE_FILENAME]
        independent = by_title[INDEPENDENT_FILENAME]
        source_id = int(source["id"])
        independent_id = int(independent["id"])

        replacement_path = fixtures / "项目操作手册-修订版.md"
        replacement_path.write_text(
            f"# 项目操作手册\n\nThe replacement access phrase is {NEW_FACT}.\n",
            encoding="utf-8",
        )
        replace_url = f"{base}/api/documents/{source_id}/replace?{urlencode({'collection': COLLECTION})}"
        replacement_response = page.request.post(
            replace_url,
            multipart={
                "file": {
                    "name": replacement_path.name,
                    "mimeType": "text/markdown",
                    "buffer": replacement_path.read_bytes(),
                }
            },
            timeout=120_000,
        )
        response_json(replacement_response, "替换来源资料")

        page.reload(wait_until="domcontentloaded")
        page.locator("#collection-select").select_option(label=COLLECTION)
        page.locator("#search-query").fill(NEW_FACT)
        with page.expect_response("**/api/search?**", timeout=30_000):
            page.locator("#search-button").click()
        expect(page.locator("#search-results")).to_contain_text(NEW_FACT, timeout=30_000)
        page.screenshot(path=str(screenshot_path), full_page=True)

        replaced = search(page, base, NEW_FACT, source_id)
        assert replaced["results"], replaced
        assert all(result["document_id"] == source_id for result in replaced["results"]), replaced
        assert any(NEW_FACT in result["excerpt"] for result in replaced["results"]), replaced
        scope = replaced["source_scope"]
        assert scope["mode"] == "selected" and scope["document_ids"] == [source_id], scope

        retired = search(page, base, OLD_FACT, source_id)
        assert retired["results"] == [], retired
        assert retired["source_scope"]["result_count"] == 0, retired

        unaffected = search(page, base, INDEPENDENT_FACT, independent_id)
        assert unaffected["results"], unaffected
        assert all(result["document_id"] == independent_id for result in unaffected["results"]), unaffected
        assert any(INDEPENDENT_FACT in result["excerpt"] for result in unaffected["results"]), unaffected

        after = documents_for(page, base)
        after_by_id = {int(document["id"]): document for document in after}
        assert set(after_by_id) == {source_id, independent_id}, after
        assert after_by_id[independent_id]["title"] == INDEPENDENT_FILENAME, after_by_id
        print(
            "通过：替换后的原文可检索、旧事实已移除，且独立资料保持可检索。",
            flush=True,
        )


def verify_browser(base: str, screenshot_path: Path) -> None:
    errors: list[str] = []

    def record_console(message: ConsoleMessage) -> None:
        if message.type == "error":
            errors.append(f"console.error {message.text}")

    def record_page_error(error: Exception) -> None:
        errors.append(f"pageerror {error}")

    def record_response(response: Response) -> None:
        if response.status >= 500:
            errors.append(f"HTTP {response.status} {response.url}")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.on("console", record_console)
            page.on("pageerror", record_page_error)
            page.on("response", record_response)
            verify_replacement(page, base, screenshot_path)
        finally:
            browser.close()
    assert not errors, "\n".join(errors)


def main() -> int:
    temp_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser().resolve()
    temp_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="replace-source-document-smoke-", dir=temp_root))
    screenshot_path = work / "replacement-search-results.png"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(work / "workbench.sqlite3")
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        environment.pop(name, None)

    log_path = work / "uvicorn.log"
    with log_path.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                sys.executable, "-m", "uvicorn", "local_rag.web:create_app",
                "--factory", "--host", "127.0.0.1", "--port", str(port),
            ],
            cwd=ROOT,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            wait_for_server(server, base, log_path)
            verify_browser(base, screenshot_path)
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    print(f"冒烟验证完成。截图保存在：{screenshot_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
