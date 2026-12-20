#!/usr/bin/env python3
"""通过真实浏览器验证单份所选来源刷新。"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote, quote_plus, urlencode, urlparse
from urllib.request import urlopen

from playwright.sync_api import ConsoleMessage, Page, Response, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "所选来源刷新冒烟验证"
EVIDENCE_ENV = "SOURCE_REFRESH_EVIDENCE_DIR"
LEGACY_EVIDENCE_ENV = "REFRESH_SELECTED_SOURCE_EVIDENCE_DIR"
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
    """将验收摘要和真实 API 请求响应保存为证据。"""

    def __init__(self, output_path: Path, sanitized_paths: tuple[Path, ...]) -> None:
        self.output_path = output_path
        self.sanitized_paths = sanitized_paths
        self.lines = [
            "# 所选来源刷新真实浏览器验收记录",
            "",
            "- 资料均为本次生成的合成 Markdown 文件。",
            "- 执行入口：`scripts/smoke_source_refresh.py`。",
            "",
        ]
        self.flush()

    def add(self, message: str) -> None:
        print(message, flush=True)
        self.lines.append(f"- {message}")
        self.flush()

    def flush(self) -> None:
        self.output_path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")

    def record_response(self, label: str, response: Response) -> None:
        request = getattr(response, "request", None)
        method = getattr(request, "method", "GET")
        with (self.output_path.parent / "api-request-responses.jsonl").open(
            "a", encoding="utf-8"
        ) as stream:
            stream.write(
                json.dumps(
                    {
                        "label": label,
                        "method": method,
                        "url": sanitize(response.url, self.sanitized_paths),
                        "status": response.status,
                        "body": sanitize(response.text(), self.sanitized_paths),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )


ACTIVE_EVIDENCE: EvidenceLog | None = None


def sanitize(text: str, paths: tuple[Path, ...]) -> str:
    sanitized = text
    for path in sorted(paths, key=lambda item: len(str(item)), reverse=True):
        candidates = {
            str(path),
            str(path).replace("\\", "/"),
            quote(str(path)),
            quote(str(path), safe="/"),
            quote_plus(str(path)),
        }
        for candidate in sorted(candidates, key=len, reverse=True):
            sanitized = sanitized.replace(candidate, "<workspace>")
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
    if ACTIVE_EVIDENCE is not None:
        ACTIVE_EVIDENCE.record_response(label, response)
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


def screenshot(page: Page, filename: str, redact_paths: tuple[Path, ...] = ()) -> None:
    if redact_paths:
        page.locator("#collection-feedback").evaluate(
            """(element, paths) => {
              const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
              const nodes = [];
              while (walker.nextNode()) nodes.push(walker.currentNode);
              for (const node of nodes) {
                const text = node.nodeValue || '';
                const matches = [];
                for (const path of paths) {
                  const escaped = path.replace(/[.*+?^${}()|[\\]\\\\]/g, '\\\\$&');
                  const expression = new RegExp(escaped + "[^\\s'\\\"，。；;]*", 'g');
                  for (const match of text.matchAll(expression)) {
                    matches.push({ start: match.index, end: match.index + match[0].length });
                  }
                }
                matches.sort((left, right) => left.start - right.start);
                if (!matches.length) continue;
                const fragment = document.createDocumentFragment();
                let offset = 0;
                for (const match of matches) {
                  if (match.start < offset) continue;
                  fragment.append(document.createTextNode(text.slice(offset, match.start)));
                  const redacted = document.createElement('span');
                  redacted.className = 'source-refresh-path-redaction';
                  redacted.textContent = text.slice(match.start, match.end);
                  fragment.append(redacted);
                  offset = match.end;
                }
                fragment.append(document.createTextNode(text.slice(offset)));
                node.parentNode.replaceChild(fragment, node);
              }
            }""",
            [str(path) for path in redact_paths],
        )
    page.screenshot(
        path=str(EVIDENCE_DIR / filename),
        full_page=True,
        mask=[
            page.locator("#folder-path"),
            page.locator(".document-row .document-metadata"),
            page.locator(".source-refresh-path-redaction"),
        ],
        mask_color="#777777",
    )


def browser_executable(playwright: object) -> Path:
    expected = Path(playwright.chromium.executable_path)
    if expected.is_file():
        return expected
    browser_cache = Path(
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or Path.home() / ".cache" / "ms-playwright"
    )
    candidates = sorted(
        browser_cache.glob("chromium-*/chrome-linux64/chrome"), reverse=True
    )
    candidates.extend(
        sorted(browser_cache.glob("chromium-*/chrome-linux/chrome"), reverse=True)
    )
    candidates.extend(
        sorted(
            browser_cache.glob(
                "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"
            ),
            reverse=True,
        )
    )
    candidates.extend(
        sorted(browser_cache.glob("chromium-*/chrome-win/chrome.exe"), reverse=True)
    )
    executable = next((candidate for candidate in candidates if candidate.is_file()), None)
    if executable is None:
        configured = shutil.which("chromium") or shutil.which("chromium-browser")
        if configured:
            executable = Path(configured)
    if executable is None:
        raise RuntimeError(
            "未找到已安装的 Playwright Chromium；请先安装浏览器，冒烟脚本不会自动下载。"
        )
    return executable


def sanitize_har(path: Path, sanitized_paths: tuple[Path, ...]) -> None:
    if not path.exists():
        return

    def sanitize_value(value: object) -> object:
        if isinstance(value, str):
            return sanitize(value, sanitized_paths)
        if isinstance(value, list):
            return [sanitize_value(item) for item in value]
        if isinstance(value, dict):
            return {key: sanitize_value(item) for key, item in value.items()}
        return value

    payload = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(
        json.dumps(sanitize_value(payload), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def database_snapshot(database: Path, document_id: int) -> dict[str, object]:
    uri = f"file:{database.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        document = connection.execute(
            "SELECT * FROM documents WHERE id = ?", (document_id,)
        ).fetchone()
        if document is None:
            raise AssertionError(f"资料 {document_id} 不存在于隔离数据库。")
        passages = [
            dict(row)
            for row in connection.execute(
                "SELECT * FROM passages WHERE document_id = ? ORDER BY id", (document_id,)
            )
        ]
        tags = [
            str(row[0])
            for row in connection.execute(
                "SELECT tag FROM document_tags WHERE document_id = ? ORDER BY tag",
                (document_id,),
            )
        ]
    return {"document": dict(document), "passages": passages, "tags": tags}


def save_snapshot(name: str, snapshot: dict[str, object]) -> None:
    serialized = json.dumps(snapshot, ensure_ascii=False, indent=2, default=str)
    paths = ACTIVE_EVIDENCE.sanitized_paths if ACTIVE_EVIDENCE is not None else ()
    (EVIDENCE_DIR / name).write_text(sanitize(serialized, paths) + "\n", encoding="utf-8")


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
    database = work / "workbench.sqlite3"
    neighbor_before = database_snapshot(database, sibling_id)
    save_snapshot("neighbor-before.json", neighbor_before)
    assert {int(result["document_id"]) for result in search_api(page, base, OLD_MARKER)} == {source_id}
    assert {int(result["document_id"]) for result in search_api(page, base, SIBLING_MARKER)} == {sibling_id}
    evidence.add("初始索引核对通过：旧标记与邻居标记分别只命中各自资料。")
    search_in_browser(page, OLD_MARKER)
    expect(page.locator("#search-results")).to_contain_text(OLD_MARKER, timeout=30_000)
    screenshot(page, "before-refresh.png", evidence.sanitized_paths)
    evidence.add("刷新前页面截图已保存。")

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
    source_after_refresh = database_snapshot(database, source_id)
    neighbor_after_refresh = database_snapshot(database, sibling_id)
    save_snapshot("refreshed-source.json", source_after_refresh)
    save_snapshot("neighbor-after-refresh.json", neighbor_after_refresh)
    assert neighbor_after_refresh == neighbor_before, "刷新所选来源时邻居资料完整快照发生变化。"
    search_in_browser(page, NEW_MARKER)
    expect(page.locator("#search-results")).to_contain_text(NEW_MARKER, timeout=30_000)
    screenshot(page, "refresh-success.png", evidence.sanitized_paths)
    evidence.add(
        "修改后刷新核对通过：新标记可检索、旧标记已移除、邻居标记仍可检索，两个资料 ID 保持不变。"
    )

    page.locator("#question-source-search").fill("")
    for checkbox in page.locator("#question-source-options input").all():
        if checkbox.is_checked():
            checkbox.uncheck()
    page.locator("#question-source-search").fill(SOURCE_FILENAME)
    page.locator(f'#question-source-options input[value="{source_id}"]').check()
    expect(page.locator("#question-source-summary")).to_contain_text("仅所选 1 份资料")
    expect(page.locator(".question-source-selected-list")).to_contain_text(SOURCE_FILENAME)
    page.locator("#question").fill("What is the controller status token?")
    with page.expect_response("**/api/ask", timeout=120_000) as pending:
        page.locator("#ask-button").click()
    answer_response = pending.value
    answer = answer_response.json()
    ACTIVE_EVIDENCE.record_response("限定来源问答", answer_response)
    scope = answer["source_scope"]
    assert scope["mode"] == "selected" and scope["document_ids"] == [source_id], scope
    assert scope["matched_document_ids"] == [source_id] and scope["result_count"] > 0, scope
    assert answer["sources"] and all(int(item["document_id"]) == source_id for item in answer["sources"]), answer
    assert NEW_MARKER in answer["answer"] and OLD_MARKER not in answer["answer"], answer
    expect(page.locator("#answer-area .answer-text")).to_contain_text(NEW_MARKER)
    expect(page.locator("#answer-area .answer-source-scope")).to_contain_text(SOURCE_FILENAME)
    evidence.add("限定网页来源问答通过：仅选中设备手册，回答和真实引用包含新版标记且不含旧标记。")

    with page.expect_response("**/api/citations-preview**") as preview_info:
        page.get_by_role("button", name="预览 Markdown 引用清单", exact=True).click()
    preview_response = preview_info.value
    preview_payload = preview_response.json()
    ACTIVE_EVIDENCE.record_response("引用清单预览", preview_response)
    preview_markdown = str(preview_payload["markdown"])
    expect(page.locator(".answer-markdown-preview-content")).to_contain_text(NEW_MARKER)
    assert SOURCE_FILENAME in preview_markdown and NEW_MARKER in preview_markdown, preview_markdown
    assert OLD_MARKER not in preview_markdown, preview_markdown
    export_path = EVIDENCE_DIR / "刷新后引用清单.md"
    with page.expect_response("**/api/citations-export**") as export_info:
        with page.expect_download(timeout=15_000) as download_info:
            page.get_by_role("button", name="下载 Markdown 引用清单", exact=True).click()
    export_response = export_info.value
    download = download_info.value
    raw_export_path = work / "citations-download.md"
    download.save_as(str(raw_export_path))
    ACTIVE_EVIDENCE.record_response("引用清单下载", export_response)
    exported_markdown = raw_export_path.read_text(encoding="utf-8")
    assert download.suggested_filename.endswith(".md"), download.suggested_filename
    assert exported_markdown == preview_markdown, "下载的引用清单与真实预览内容不一致。"
    assert NEW_MARKER in exported_markdown and OLD_MARKER not in exported_markdown, exported_markdown
    export_path.write_text(
        sanitize(exported_markdown, evidence.sanitized_paths), encoding="utf-8"
    )
    evidence.add("引用预览及下载核对通过：实际下载文件与预览完全一致，仅含刷新后的新版片段。")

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
    assert database_snapshot(database, sibling_id) == neighbor_before, "再次刷新后邻居完整快照发生变化。"
    assert {int(result["document_id"]) for result in search_api(page, base, NEW_MARKER)} == {source_id}
    evidence.add("同一来源再次刷新核对通过：资料 ID、片段数和新标记检索结果均稳定，没有增加重复资料。")

    source_before_failed_refresh = database_snapshot(database, source_id)
    save_snapshot("source-before-failed-refresh.json", source_before_failed_refresh)
    source_path.write_text(THIRD_CONTENT, encoding="utf-8")
    source_path.unlink()
    failed_response = refresh_from_row(page, source_id)
    assert failed_response.status == 200, (
        failed_response.status,
        failed_response.text(),
    )
    failure = failed_response.json()
    ACTIVE_EVIDENCE.record_response("缺失源文件刷新失败", failed_response)
    assert failure.get("success") is False, failure
    assert failure.get("imported") == 0, failure
    assert "旧索引已保留" in str(failure.get("error", "")), failure
    assert "旧索引已保留" in str(failure.get("errors", [{}])[0].get("error", "")), failure
    feedback = page.locator("#collection-feedback")
    expect(feedback).to_contain_text("失败", timeout=30_000)
    expect(feedback).to_contain_text("仍可检索", timeout=30_000)
    screenshot(page, "refresh-missing-source-failure.png", evidence.sanitized_paths)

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
    source_after_failure = database_snapshot(database, source_id)
    neighbor_after_failure = database_snapshot(database, sibling_id)
    save_snapshot("source-after-failed-refresh.json", source_after_failure)
    save_snapshot("neighbor-after-failed-refresh.json", neighbor_after_failure)
    assert source_after_failure == source_before_failed_refresh, "读取失败刷新改变了已成功索引的来源快照。"
    assert neighbor_after_failure == neighbor_before, "读取失败刷新改变了邻居资料完整快照。"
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
    screenshot(page, "refresh-index-snapshot-preview.png", evidence.sanitized_paths)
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
        browser = playwright.chromium.launch(
            executable_path=str(browser_executable(playwright)), headless=True
        )
        har_path = EVIDENCE_DIR / "browser.har"
        context = browser.new_context(
            accept_downloads=True,
            record_har_path=str(har_path),
            record_har_content="embed",
            record_har_mode="full",
        )
        try:
            page = context.new_page()
            page.on("console", record_console)
            page.on("pageerror", record_page_error)
            page.on("response", record_response)
            verify_refresh(page, base, work, evidence)
        finally:
            try:
                context.close()
            finally:
                sanitize_har(har_path, evidence.sanitized_paths)
                browser.close()
    if diagnostics:
        raise AssertionError("浏览器诊断发现错误：" + "\n".join(diagnostics))
    evidence.add("浏览器诊断核对通过：没有 console.error、页面异常或 HTTP 5xx。")


def main() -> int:
    temp_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser().resolve()
    temp_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="refresh-selected-source-smoke-", dir=temp_root))
    evidence_directory_value = os.environ.get(EVIDENCE_ENV) or os.environ.get(
        LEGACY_EVIDENCE_ENV
    )
    evidence_directory = (
        Path(evidence_directory_value).expanduser().resolve()
        if evidence_directory_value
        else Path(tempfile.mkdtemp(prefix="refresh-selected-source-evidence-", dir=temp_root))
    )
    evidence_directory.mkdir(parents=True, exist_ok=True)
    global ACTIVE_EVIDENCE, EVIDENCE_DIR
    EVIDENCE_DIR = evidence_directory
    sanitized_paths = (ROOT, temp_root, work, evidence_directory)
    evidence = EvidenceLog(
        evidence_directory / "refresh-selected-source-output.md", sanitized_paths
    )
    ACTIVE_EVIDENCE = evidence
    diagnostic_records: list[str] = []
    log_path = work / "uvicorn.log"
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
            f"验收产物目录：{evidence_directory}",
            flush=True,
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
