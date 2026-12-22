#!/usr/bin/env python3
"""启动真实工作台，验证搜索来源筛选与 Markdown 导出不改动索引。"""

from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from playwright.sync_api import Page, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples" / "question_source_filters"
COLLECTION = "搜索来源筛选导出冒烟验证"
QUERY = "住宿报销上限"
FILTERED_TITLE = "差旅报销制度_2025版.md"
UNFILTERED_TITLE = "差旅报销制度_2024版.md"
SCOPE_COLLECTION = "限定检索摘录导出冒烟验证"
SCOPE_QUERY = "项目归档核验"
SCOPE_EMPTY_QUERY = "未选专属玉髓校验词"
SCOPE_SELECTED_TITLE = "已选资料_蓝宝石归档.md"
SCOPE_UNSELECTED_TITLE = "未选资料_翡翠归档.md"
INDEX_TABLES = ("documents", "passages", "passages_fts")
MARKDOWN_SPECIAL_CHARACTERS = re.compile(r"([\\`*_{}\[\]()#+\-.!|>~])")


def request_json(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(url, data=body, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=120) as response:
        result = json.load(response)
    if not isinstance(result, dict):
        raise RuntimeError(f"接口未返回 JSON 对象：{url}")
    return result


def wait_for_server(server: subprocess.Popen[bytes], base: str, log_path: Path) -> None:
    for _ in range(300):
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"本地工作台启动失败：{log[-4000:] or '无输出'}")
        try:
            request_json(f"{base}/api/status")
            return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError("等待本地工作台启动超时。")


def database_snapshot(database_path: Path) -> dict[str, tuple[tuple[object, ...], ...]]:
    with sqlite3.connect(database_path) as connection:
        return {
            table: tuple(
                tuple(row)
                for row in connection.execute(f"SELECT * FROM {table} ORDER BY rowid")
            )
            for table in INDEX_TABLES
        }


def search_api(base: str) -> dict[str, object]:
    params = urlencode({"q": QUERY, "collection": COLLECTION})
    return request_json(f"{base}/api/search?{params}")


def scoped_search_api(base: str, query: str, document_ids: list[int] | None = None) -> dict[str, object]:
    params: list[tuple[str, str]] = [("q", query), ("collection", SCOPE_COLLECTION)]
    if document_ids is not None:
        params.extend(("document_ids", str(document_id)) for document_id in document_ids)
    return request_json(f"{base}/api/search?{urlencode(params)}")


def escape_markdown_text(value: object) -> str:
    text = re.sub(r"[\r\n]+", " ", str(value or "")).strip()
    return MARKDOWN_SPECIAL_CHARACTERS.sub(r"\\\1", text) or "原文片段"


def format_location(location: object) -> str:
    if not location:
        return "原文片段"
    if isinstance(location, str):
        return location
    if isinstance(location, dict):
        if "page" in location:
            return f"第 {location['page']} 页"
        for key in ("heading", "section", "label"):
            if location.get(key):
                return str(location[key])
    return "原文片段"


def verify_search_and_export(page: Page, base: str, baseline: dict[str, object], export_path: Path) -> None:
    results = baseline.get("results")
    if not isinstance(results, list):
        raise AssertionError(f"搜索 API 结果格式无效：{baseline}")
    titles = [str(item.get("title") or "") for item in results if isinstance(item, dict)]
    assert FILTERED_TITLE in titles and UNFILTERED_TITLE in titles, baseline
    assert all("会议室使用须知" not in title for title in titles), baseline
    expected_count = len(results)
    assert expected_count >= 2, baseline
    expected_filtered_count = sum(FILTERED_TITLE in title for title in titles)
    assert 0 < expected_filtered_count < expected_count, baseline

    page.goto(base, wait_until="domcontentloaded")
    page.locator("#collection-select").select_option(label=COLLECTION)
    page.locator("#search-query").fill(QUERY)
    with page.expect_response("**/api/search?**", timeout=30_000) as pending:
        page.locator("#search-form").locator('button[type="submit"]').click()
    assert pending.value.ok, pending.value.text()

    rows = page.locator("#search-results .search-result-item")
    expect(rows).to_have_count(expected_count, timeout=30_000)
    count = page.locator("#search-result-count")
    expect(count).to_contain_text(f"显示 {expected_count} / {expected_count} 条片段")
    assert page.locator("#search-results .search-result-item").all_text_contents()

    source_filter = page.locator("#search-source-filter")
    source_filter.fill("差旅报销制度_2025版")
    visible_rows = page.locator("#search-results .search-result-item:visible")
    expect(visible_rows).to_have_count(expected_filtered_count)
    filtered_rows = rows.filter(has_text=FILTERED_TITLE)
    expect(filtered_rows).to_have_count(expected_filtered_count)
    expect(filtered_rows.first).to_be_visible()
    expect(count).to_contain_text(f"显示 {expected_filtered_count} / {expected_count} 条片段")

    source_filter.fill("绝对不存在的来源名称")
    expect(visible_rows).to_have_count(0)
    expect(page.locator("#search-results .search-filter-empty")).to_be_visible()
    expect(count).to_contain_text(f"显示 0 / {expected_count} 条片段")

    source_filter.fill("")
    expect(visible_rows).to_have_count(expected_count)
    expect(page.locator("#search-results .search-filter-empty")).to_be_hidden()
    expect(count).to_contain_text(f"显示 {expected_count} / {expected_count} 条片段")

    filtered_row = rows.filter(has_text=FILTERED_TITLE).first
    checkbox = filtered_row.locator(".search-result-checkbox")
    checkbox.check()
    expect(count).to_contain_text("当前筛选下已选 1 条")
    export_button = page.locator("#search-export-button")
    expect(export_button).to_be_enabled()

    selected_result = next(
        item for item in results
        if isinstance(item, dict) and item.get("title") == FILTERED_TITLE
    )
    preview_params = urlencode({"collection": COLLECTION})
    preview = request_json(
        f"{base}/api/source-preview/{selected_result['id']}?{preview_params}"
    )
    full_text = preview.get("hit", {}).get("text")
    location = preview.get("hit", {}).get("location")
    assert isinstance(full_text, str) and full_text, preview

    with page.expect_download(timeout=30_000) as download:
        export_button.click()
    artifact = download.value
    assert artifact.suggested_filename == "搜索片段.md", artifact.suggested_filename
    artifact.save_as(export_path)
    markdown = export_path.read_text(encoding="utf-8")

    expected_heading = f"## 1. {escape_markdown_text(FILTERED_TITLE)}"
    expected_location = f"- 位置：{escape_markdown_text(format_location(location))}"
    assert markdown.startswith("# 搜索片段导出\n"), markdown
    assert expected_heading in markdown, markdown
    assert expected_location in markdown, markdown
    assert full_text in markdown, {"markdown": markdown, "full_text": full_text}
    assert escape_markdown_text(UNFILTERED_TITLE) not in markdown, markdown
    expect(page.locator("#search-export-status")).to_contain_text(
        "已导出 1 个搜索片段（含来源、位置与文本状态）。"
    )


def verify_selected_scope_export(
    page: Page,
    base: str,
    selected_document: dict[str, object],
    unselected_document: dict[str, object],
    export_path: Path,
) -> None:
    selected_id = int(selected_document["id"])
    unselected_id = int(unselected_document["id"])
    all_scope = scoped_search_api(base, SCOPE_QUERY)
    all_results = all_scope.get("results")
    assert isinstance(all_results, list) and all_results, all_scope
    assert all_scope["source_scope"]["mode"] == "all", all_scope
    assert all_scope["source_scope"]["document_ids"] is None, all_scope
    assert all_scope["source_scope"]["result_count"] == len(all_results), all_scope
    assert {result["document_id"] for result in all_results} == {selected_id, unselected_id}, all_scope

    page.goto(base, wait_until="domcontentloaded")
    page.locator("#collection-select").select_option(label=SCOPE_COLLECTION)
    choices = page.locator("#question-source-options input")
    expect(choices).to_have_count(2, timeout=30_000)
    selected_choice = page.locator(f'#question-source-options input[value="{selected_id}"]')
    selected_choice.check()
    expect(page.locator("#question-source-summary")).to_contain_text("仅所选 1 份资料")
    expect(page.locator(".question-source-selected-list")).to_contain_text(SCOPE_SELECTED_TITLE)

    page.locator("#search-query").fill(SCOPE_QUERY)
    with page.expect_response("**/api/search?**", timeout=30_000) as pending:
        page.locator("#search-form").locator('button[type="submit"]').click()
    response = pending.value
    assert response.ok, response.text()
    assert parse_qs(urlparse(response.url).query).get("document_ids") == [str(selected_id)], response.url
    scoped_results = response.json()
    results = scoped_results.get("results")
    scope = scoped_results.get("source_scope")
    assert isinstance(results, list) and results, scoped_results
    assert isinstance(scope, dict), scoped_results
    assert scope["mode"] == "selected" and scope["document_ids"] == [selected_id], scoped_results
    assert scope["documents"] == [{"id": selected_id, "title": SCOPE_SELECTED_TITLE}], scoped_results
    assert scope["document_count"] == 1, scoped_results
    assert scope["matched_document_ids"] == [selected_id], scoped_results
    assert scope["result_count"] == len(results), scoped_results
    assert all(result["document_id"] == selected_id for result in results), scoped_results
    assert all(result["title"] == SCOPE_SELECTED_TITLE for result in results), scoped_results
    assert unselected_id not in scope["matched_document_ids"], scoped_results
    expect(page.locator("#search-scope .answer-source-scope")).to_contain_text(SCOPE_SELECTED_TITLE)
    expect(page.locator("#search-results .search-result-item")).to_have_count(len(results))

    row = page.locator("#search-results .search-result-item").first
    row.locator(".search-result-checkbox").check()
    export_button = page.locator("#search-export-button")
    expect(export_button).to_be_enabled()
    result_id = int(results[0]["id"])
    preview = request_json(
        f"{base}/api/source-preview/{result_id}?{urlencode({'collection': SCOPE_COLLECTION})}"
    )
    source = preview.get("source") or {}
    hit = preview.get("hit") or {}
    full_text = hit.get("text")
    location = hit.get("location")
    assert source.get("title") == SCOPE_SELECTED_TITLE, preview
    assert isinstance(full_text, str) and "蓝宝石清单" in full_text, preview

    with page.expect_download(timeout=30_000) as download:
        export_button.click()
    artifact = download.value
    assert artifact.suggested_filename == "搜索片段.md", artifact.suggested_filename
    artifact.save_as(export_path)
    markdown = export_path.read_text(encoding="utf-8")
    expected_location = f"- 位置：{escape_markdown_text(format_location(location))}"
    expected_scope_document = (
        f"- 范围资料：{escape_markdown_text(SCOPE_SELECTED_TITLE)}（ID：{selected_id}）"
    )
    expected_scope_matches = f"- 命中：1 份资料，{len(results)} 个片段"
    assert markdown.startswith("# 搜索片段导出\n"), markdown
    assert "## 检索范围" in markdown, markdown
    assert "- 范围：仅所选 1 份资料" in markdown, markdown
    assert expected_scope_document in markdown, markdown
    assert expected_scope_matches in markdown, markdown
    assert f"- 来源：{escape_markdown_text(SCOPE_SELECTED_TITLE)}" in markdown, markdown
    assert expected_location in markdown, markdown
    assert full_text in markdown, {"markdown": markdown, "full_text": full_text}
    assert SCOPE_UNSELECTED_TITLE not in markdown, markdown
    assert "翡翠清单" not in markdown and "未选正文" not in markdown, markdown

    page.locator("#search-query").fill(SCOPE_EMPTY_QUERY)
    with page.expect_response("**/api/search?**", timeout=30_000) as empty_pending:
        page.locator("#search-form").locator('button[type="submit"]').click()
    empty_response = empty_pending.value
    assert empty_response.ok, empty_response.text()
    assert parse_qs(urlparse(empty_response.url).query).get("document_ids") == [str(selected_id)]
    empty_search = empty_response.json()
    empty_scope = empty_search.get("source_scope")
    assert empty_search.get("results") == [], empty_search
    assert empty_scope["mode"] == "selected" and empty_scope["document_ids"] == [selected_id], empty_search
    assert empty_scope["documents"] == [{"id": selected_id, "title": SCOPE_SELECTED_TITLE}], empty_search
    assert empty_scope["matched_document_ids"] == [] and empty_scope["result_count"] == 0, empty_search
    expect(page.locator("#search-results .empty-state")).to_contain_text(
        "当前检索范围内没有匹配的原文片段"
    )
    expect(page.locator("#search-scope .answer-source-scope")).to_contain_text(SCOPE_SELECTED_TITLE)
    expect(page.locator("#search-export-button")).to_be_disabled()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="smoke-source-filter-export-") as temporary:
        work = Path(temporary)
        database_path = work / "workbench.sqlite3"
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(database_path)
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
                request_json(f"{base}/api/collections", {"name": COLLECTION})
                imported = request_json(
                    f"{base}/api/import",
                    {"path": str(SAMPLES), "collection": COLLECTION},
                )
                assert not imported.get("errors"), imported

                scope_source_dir = work / "限定范围资料"
                scope_source_dir.mkdir()
                (scope_source_dir / SCOPE_SELECTED_TITLE).write_text(
                    "# 蓝宝石归档流程\n项目归档核验采用蓝宝石清单，并在云杉节点保存已选正文。\n",
                    encoding="utf-8",
                )
                (scope_source_dir / SCOPE_UNSELECTED_TITLE).write_text(
                    "# 翡翠归档流程\n项目归档核验采用翡翠清单，并在白桦节点保存未选正文。\n"
                    f"未选专属玉髓校验词。\n",
                    encoding="utf-8",
                )
                request_json(f"{base}/api/collections", {"name": SCOPE_COLLECTION})
                scoped_import = request_json(
                    f"{base}/api/import",
                    {"path": str(scope_source_dir), "collection": SCOPE_COLLECTION, "ocr": False},
                )
                assert not scoped_import.get("errors"), scoped_import
                documents_response = request_json(
                    f"{base}/api/documents?{urlencode({'collection': SCOPE_COLLECTION})}"
                )
                scope_documents = {
                    document["title"]: document
                    for document in documents_response["documents"]
                }
                assert set(scope_documents) == {SCOPE_SELECTED_TITLE, SCOPE_UNSELECTED_TITLE}, documents_response

                before = database_snapshot(database_path)
                api_before = search_api(base)
                markdown_path = work / "原文片段.md"
                scoped_markdown_path = work / "限定范围原文片段.md"
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(headless=True)
                    try:
                        context = browser.new_context(accept_downloads=True)
                        page = context.new_page()
                        browser_errors: list[str] = []
                        page.on(
                            "console",
                            lambda message: browser_errors.append(f"console.error: {message.text}")
                            if message.type == "error" else None,
                        )
                        page.on("pageerror", lambda error: browser_errors.append(f"pageerror: {error}"))
                        page.on(
                            "response",
                            lambda response: browser_errors.append(
                                f"HTTP {response.status}: {response.url}"
                            ) if response.status >= 500 else None,
                        )
                        verify_search_and_export(page, base, api_before, markdown_path)
                        verify_selected_scope_export(
                            page,
                            base,
                            scope_documents[SCOPE_SELECTED_TITLE],
                            scope_documents[SCOPE_UNSELECTED_TITLE],
                            scoped_markdown_path,
                        )
                        assert not browser_errors, browser_errors
                    finally:
                        browser.close()

                api_after = search_api(base)
                after = database_snapshot(database_path)
                assert api_after == api_before, {
                    "before": api_before,
                    "after": api_after,
                }
                assert after == before, {
                    table: {"before": before[table], "after": after[table]}
                    for table in INDEX_TABLES
                    if before[table] != after[table]
                }
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

    print("通过：真实浏览器验证导入检索、来源筛选、限定范围与空结果 Markdown 导出；搜索 API 与 SQLite 索引保持不变。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
