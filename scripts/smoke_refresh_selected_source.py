#!/usr/bin/env python3
"""Verify refreshing one selected source through the real browser workspace."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode, urlparse
from urllib.request import urlopen

from playwright.sync_api import ConsoleMessage, Page, Response, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "所选来源刷新冒烟验证"
EVIDENCE_ENV = "REFRESH_SELECTED_SOURCE_EVIDENCE_DIR"
SOURCE_FILENAME = "设备手册.md"
SIBLING_FILENAME = "锅炉手册.md"
OLD_MARKER = "ORBITOLD7391"
NEW_MARKER = "ORBITNEW4826"
THIRD_MARKER = "ORBITLATER6137"
SIBLING_MARKER = "NEIGHBOR5842"
UPDATED_CONTENT = (
    f"# 设备手册\n\n## 状态\n\nThe controller status token is {NEW_MARKER}.\n\n"
    "## 维护\n\nThe controller inspection interval is 30 days.\n\n"
    "## 复核\n\nRecord the inspection result before restarting.\n"
)
THIRD_CONTENT = (
    f"# 设备手册\n\nThe staged but unindexed controller token is {THIRD_MARKER}.\n"
)


class EvidenceLog:
    """Persist a concise acceptance record alongside browser artifacts."""

    def __init__(self, output_path: Path) -> None:
        self.output_path = output_path
        self.lines = [
            "# 所选来源刷新真实浏览器验收记录",
            "",
            "- 资料均为本次生成的合成 Markdown 文件。",
            "- 执行命令：`uv run --no-sync python scripts/smoke_refresh_selected_source.py`。",
            "",
        ]
        self.flush()

    def add(self, message: str) -> None:
        print(message, flush=True)
        self.lines.append(f"- {message}")
        self.flush()

    def flush(self) -> None:
        self.output_path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def sanitize(text: str, paths: tuple[Path, ...]) -> str:
    sanitized = text
    for path in paths:
        sanitized = sanitized.replace(str(path), "<workspace>")
    return sanitized


def wait_for_server(server: subprocess.Popen[bytes], base: str) -> None:
    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError("真实应用进程在启动完成前退出。")
        try:
            with urlopen(f"{base}/api/status", timeout=1) as response:
                if response.status == 200:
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


def import_through_workspace(page: Page, path: Path, evidence: EvidenceLog) -> None:
    page.locator("#import-kind").select_option("documents")
    page.locator("#folder-path").fill(str(path))
    with page.expect_response(
        lambda response: urlparse(response.url).path == "/api/import"
        and response.request.method == "POST",
        timeout=120_000,
    ) as pending:
        page.locator("#import-button").click()
    payload = response_json(pending.value, f"导入 {path.name}")
    if payload.get("imported") != 1 or payload.get("errors"):
        raise AssertionError(f"导入 {path.name} 未成功：{payload}")
    feedback = page.locator("#import-feedback")
    expect(feedback).to_have_attribute("data-kind", "success", timeout=30_000)
    expect(feedback).to_contain_text("已添加 1 份文档", timeout=30_000)
    evidence.add(f"网页本地路径导入成功：{path.name}。")


def documents_for(page: Page, base: str) -> list[dict[str, object]]:
    query = urlencode({"collection": COLLECTION})
    payload = response_json(
        page.request.get(f"{base}/api/documents?{query}"), "读取资料列表"
    )
    documents = payload.get("documents")
    if not isinstance(documents, list):
        raise RuntimeError(f"资料列表格式无效：{payload}")
    return documents


def search_api(page: Page, base: str, marker: str) -> list[dict[str, object]]:
    query = urlencode({"q": marker, "collection": COLLECTION})
    payload = response_json(
        page.request.get(f"{base}/api/search?{query}"), f"检索 {marker}"
    )
    results = payload.get("results")
    if not isinstance(results, list):
        raise RuntimeError(f"检索结果格式无效：{payload}")
    return results


def search_in_browser(page: Page, marker: str) -> None:
    page.locator("#search-query").fill(marker)
    with page.expect_response("**/api/search?**", timeout=30_000):
        page.locator("#search-button").click()


def sanitize_screenshot(page: Page, feedback: str | None = None) -> None:
    page.locator("#folder-path").evaluate(
        "element => { element.value = '本地验收路径（已脱敏）'; }"
    )
    page.locator(".document-row .document-metadata").evaluate_all(
        "elements => elements.forEach(element => { element.textContent = '本地验收资料路径（已脱敏）'; })"
    )
    if feedback is not None:
        page.locator("#collection-feedback").evaluate(
            "(element, message) => { element.textContent = message; }", feedback
        )


def refresh_from_row(page: Page, document_id: int) -> Response:
    row = page.locator(f'.document-row[data-document-id="{document_id}"]')
    expect(row).to_be_visible(timeout=30_000)
    with page.expect_response(
        lambda response: f"/api/documents/{document_id}/reindex" in response.url
        and response.request.method == "POST",
        timeout=120_000,
    ) as pending:
        row.locator(".document-reindex").click(timeout=30_000)
    return pending.value


def verify_refresh(page: Page, base: str, work: Path, evidence: EvidenceLog) -> None:
    page.goto(base, wait_until="domcontentloaded")
    page.locator("#new-collection-name").fill(COLLECTION)
    page.locator('#create-collection-form button[type="submit"]').click()
    expect(page.locator("#collection-select")).to_have_value(COLLECTION, timeout=30_000)
    evidence.add(f"已创建隔离资料集“{COLLECTION}”。")

    fixtures = work / "fixtures"
    fixtures.mkdir()
    source_path = fixtures / SOURCE_FILENAME
    sibling_path = fixtures / SIBLING_FILENAME
    source_path.write_text(
        f"# 设备手册\n\n## 状态\n\nThe controller status token is {OLD_MARKER}.\n\n"
        "## 维护\n\nThe controller inspection interval is 90 days.\n",
        encoding="utf-8",
    )
    sibling_path.write_text(
        f"# 锅炉手册\n\nThe boiler status token is {SIBLING_MARKER}.\n",
        encoding="utf-8",
    )
    import_through_workspace(page, source_path, evidence)
    import_through_workspace(page, sibling_path, evidence)

    initial = documents_for(page, base)
    initial_by_title = {str(document["title"]): document for document in initial}
    assert set(initial_by_title) == {SOURCE_FILENAME, SIBLING_FILENAME}, initial
    source_id = int(initial_by_title[SOURCE_FILENAME]["id"])
    sibling_id = int(initial_by_title[SIBLING_FILENAME]["id"])
    assert source_id != sibling_id
    assert {int(result["document_id"]) for result in search_api(page, base, OLD_MARKER)} == {source_id}
    assert {int(result["document_id"]) for result in search_api(page, base, SIBLING_MARKER)} == {sibling_id}
    evidence.add("初始索引核对通过：旧标记与邻居标记分别只命中各自资料。")

    source_path.write_text(UPDATED_CONTENT, encoding="utf-8")
    first_response = refresh_from_row(page, source_id)
    first = response_json(first_response, "通过资料行刷新所选来源")
    assert first.get("imported") == 1 and first.get("unchanged") == 0, first
    assert int(first.get("document_id", -1)) == source_id, first
    assert int(first.get("document", {}).get("id", -1)) == source_id, first
    assert int(first.get("chunks", -1)) == 3, first
    expect(page.locator("#collection-feedback")).to_contain_text("已刷新来源", timeout=30_000)

    updated_docs = documents_for(page, base)
    assert len(updated_docs) == 2, updated_docs
    updated_by_id = {int(document["id"]): document for document in updated_docs}
    assert set(updated_by_id) == {source_id, sibling_id}, updated_docs
    assert int(updated_by_id[source_id]["passages"]) == 3, updated_by_id[source_id]
    assert {int(result["document_id"]) for result in search_api(page, base, NEW_MARKER)} == {source_id}
    assert search_api(page, base, OLD_MARKER) == []
    assert {int(result["document_id"]) for result in search_api(page, base, SIBLING_MARKER)} == {sibling_id}
    search_in_browser(page, NEW_MARKER)
    expect(page.locator("#search-results")).to_contain_text(NEW_MARKER, timeout=30_000)
    sanitize_screenshot(page)
    page.screenshot(path=str(EVIDENCE_DIR / "refresh-success.png"), full_page=True)
    evidence.add(
        "修改后刷新核对通过：新标记可检索、旧标记已移除、邻居标记仍可检索，两个资料 ID 保持不变。"
    )

    unchanged_response = refresh_from_row(page, source_id)
    unchanged = response_json(unchanged_response, "再次刷新未变更来源")
    assert unchanged.get("imported") == 1 and unchanged.get("unchanged") == 0, unchanged
    assert int(unchanged.get("document_id", -1)) == source_id, unchanged
    assert int(unchanged.get("chunks", -1)) == 3, unchanged
    unchanged_docs = documents_for(page, base)
    assert len(unchanged_docs) == 2, unchanged_docs
    unchanged_by_id = {int(document["id"]): document for document in unchanged_docs}
    assert set(unchanged_by_id) == {source_id, sibling_id}, unchanged_docs
    assert int(unchanged_by_id[source_id]["passages"]) == 3, unchanged_by_id[source_id]
    assert {int(result["document_id"]) for result in search_api(page, base, NEW_MARKER)} == {source_id}
    evidence.add("同一来源再次刷新核对通过：资料 ID、片段数和新标记检索结果均稳定，没有增加重复资料。")

    source_path.write_text(THIRD_CONTENT, encoding="utf-8")
    source_path.unlink()
    failed_response = refresh_from_row(page, source_id)
    assert failed_response.status == 200, (
        failed_response.status,
        failed_response.text(),
    )
    failure = failed_response.json()
    assert failure.get("success") is False, failure
    assert failure.get("imported") == 0, failure
    assert "旧索引已保留" in str(failure.get("error", "")), failure
    assert "旧索引已保留" in str(failure.get("errors", [{}])[0].get("error", "")), failure
    feedback = page.locator("#collection-feedback")
    expect(feedback).to_contain_text("失败", timeout=30_000)
    expect(feedback).to_contain_text("仍可检索", timeout=30_000)
    sanitize_screenshot(page, "刷新失败；旧索引仍可检索（本地路径已脱敏）。")
    page.screenshot(path=str(EVIDENCE_DIR / "refresh-missing-source-failure.png"), full_page=True)

    assert {int(result["document_id"]) for result in search_api(page, base, NEW_MARKER)} == {source_id}
    assert search_api(page, base, THIRD_MARKER) == []
    assert {int(result["document_id"]) for result in search_api(page, base, SIBLING_MARKER)} == {sibling_id}
    prior_results = search_api(page, base, NEW_MARKER)
    preview_query = urlencode({"collection": COLLECTION})
    preview_response = page.request.get(
        f"{base}/api/source-preview/{prior_results[0]['id']}?{preview_query}"
    )
    preview = response_json(preview_response, "读取失败刷新后的索引快照")
    assert preview.get("text_origin") == "index", preview
    assert NEW_MARKER in str(preview.get("hit", {}).get("text", "")), preview
    evidence.add("缺失源文件刷新返回明确的业务错误；之前已索引的新标记仍可检索，未索引的第三标记不存在。")
    evidence.add("来源预览核对通过：text_origin 为 index，命中内容保留上次成功刷新的文本。")

    search_in_browser(page, NEW_MARKER)
    expect(page.locator("#search-results")).to_contain_text(NEW_MARKER, timeout=30_000)
    preview_button = page.locator("#search-results .source-preview-button").first
    with page.expect_response(
        lambda response: f"/api/source-preview/{prior_results[0]['id']}?" in response.url,
        timeout=30_000,
    ):
        preview_button.click()
    dialog = page.locator(".source-preview-dialog")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".source-preview-section").nth(2).locator("h3")).to_have_text(
        "命中段落（索引快照，非原文）"
    )
    expect(dialog.locator(".source-preview-section").nth(2).locator(".source-preview-text")).to_contain_text(
        NEW_MARKER
    )
    sanitize_screenshot(page)
    page.screenshot(path=str(EVIDENCE_DIR / "refresh-index-snapshot-preview.png"), full_page=True)
    evidence.add("浏览器来源预览核对通过：缺失原文时显示索引快照标识及保留的命中段落。")


EVIDENCE_DIR = Path(tempfile.gettempdir())


def verify_browser(
    base: str,
    work: Path,
    evidence: EvidenceLog,
    diagnostics: list[str],
) -> None:

    def record_console(message: ConsoleMessage) -> None:
        if message.type == "error":
            diagnostics.append(f"console.error {message.text}")

    def record_page_error(error: Exception) -> None:
        diagnostics.append(f"pageerror {error}")

    def record_response(response: Response) -> None:
        if response.status >= 500:
            diagnostics.append(f"HTTP {response.status} {response.url}")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.on("console", record_console)
            page.on("pageerror", record_page_error)
            page.on("response", record_response)
            verify_refresh(page, base, work, evidence)
        finally:
            browser.close()
    if diagnostics:
        raise AssertionError("浏览器诊断发现错误：" + "\n".join(diagnostics))
    evidence.add("浏览器诊断核对通过：没有 console.error、页面异常或 HTTP 5xx。")


def main() -> int:
    temp_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser().resolve()
    temp_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="refresh-selected-source-smoke-", dir=temp_root))
    evidence_directory_value = os.environ.get(EVIDENCE_ENV)
    evidence_directory = (
        Path(evidence_directory_value).expanduser().resolve()
        if evidence_directory_value
        else Path(tempfile.mkdtemp(prefix="refresh-selected-source-evidence-", dir=temp_root))
    )
    evidence_directory.mkdir(parents=True, exist_ok=True)
    global EVIDENCE_DIR
    EVIDENCE_DIR = evidence_directory
    evidence = EvidenceLog(evidence_directory / "refresh-selected-source-output.md")
    diagnostic_records: list[str] = []
    log_path = work / "uvicorn.log"
    sanitized_paths = (ROOT, work, evidence_directory)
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

    server: subprocess.Popen[bytes] | None = None
    exit_code = 1
    failure_reason: str | None = None
    try:
        evidence.add("启动真实 FastAPI/Uvicorn 应用并使用隔离的临时 SQLite 数据库。")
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
                wait_for_server(server, base)
                evidence.add("真实应用状态接口返回 HTTP 200。")
                verify_browser(base, work, evidence, diagnostic_records)
                evidence.add("所选来源刷新冒烟验证完成。")
                exit_code = 0
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)
    except Exception as error:
        failure_reason = sanitize(f"{type(error).__name__}: {error}", sanitized_paths)
        evidence.add(f"所选来源刷新冒烟验证失败：{failure_reason}")
    finally:
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
        diagnostics_path = evidence_directory / "browser-diagnostics.json"
        diagnostics_path.write_text(
            json.dumps(
                {
                    "console_or_page_or_http_errors": [
                        sanitize(item, sanitized_paths) for item in diagnostic_records
                    ],
                    "passed": exit_code == 0,
                    "failure": failure_reason,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        if log_path.exists():
            raw_log = log_path.read_text(encoding="utf-8", errors="replace")
            sanitized_log = sanitize(raw_log, sanitized_paths)
            (evidence_directory / "uvicorn-sanitized.log").write_text(
                sanitized_log, encoding="utf-8"
            )
        evidence.flush()
        print(
            f"验收产物目录：{sanitize(str(evidence_directory), sanitized_paths)}",
            flush=True,
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
