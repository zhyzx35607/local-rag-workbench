#!/usr/bin/env python3
"""Launch the real workspace and verify indexed source-passage previews."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from playwright.sync_api import ConsoleMessage, Page, Response, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "来源段落预览冒烟验证"
ALPHA_FILENAME = "甲方采购政策.md"
BETA_FILENAME = "乙方报销政策.md"
ALPHA_PREVIOUS = "甲方资料的前置背景：青松项目于春季启动，归档编号为 QINGSONG-731。"
ALPHA_HIT = "甲方采购政策：签收青松设备前必须核对编号 QINGSONG-731。"
ALPHA_NEXT = "甲方资料的后续说明：青松设备应存放在一号库房。"
BETA_PREVIOUS = "乙方资料的前置背景：兰花团队在秋季完成差旅登记，编号为 LANHUA-284。"
BETA_HIT = "乙方报销政策：提交兰花差旅票据前必须核对编号 LANHUA-284。"
BETA_NEXT = "乙方资料的后续说明：兰花差旅记录由三号窗口归档。"
SEARCH_QUERY = "政策"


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


def upload_through_workspace(page: Page, path: Path) -> None:
    page.locator("#upload-file").set_input_files(str(path))
    with page.expect_response(
        lambda response: "/api/upload?" in response.url,
        timeout=120_000,
    ) as pending:
        page.locator("#import-button").click()
    response = pending.value
    if not response.ok:
        raise RuntimeError(f"上传 {path.name}失败（HTTP {response.status}）")
    feedback = page.locator("#import-feedback")
    expect(feedback).to_contain_text("已添加 1 份文档", timeout=30_000)
    expect(feedback).to_have_attribute("data-kind", "success")


def documents_for(page: Page, base: str) -> list[dict[str, object]]:
    query = urlencode({"collection": COLLECTION})
    response = page.request.get(f"{base}/api/documents?{query}")
    payload = response_json(response, "读取资料列表")
    documents = payload.get("documents")
    if not isinstance(documents, list):
        raise RuntimeError(f"资料列表格式无效：{payload}")
    return documents


def search_api(page: Page, base: str) -> dict[str, object]:
    query = urlencode({"q": SEARCH_QUERY, "collection": COLLECTION})
    return response_json(page.request.get(f"{base}/api/search?{query}"), f"检索 {SEARCH_QUERY}")


def preview_api(page: Page, base: str, passage_id: int) -> dict[str, object]:
    query = urlencode({"collection": COLLECTION})
    return response_json(
        page.request.get(f"{base}/api/source-preview/{passage_id}?{query}"),
        "读取段落预览",
    )


def verify_preview(page: Page, base: str, screenshot_path: Path) -> None:
    page.goto(base, wait_until="domcontentloaded")
    page.locator("#new-collection-name").fill(COLLECTION)
    page.locator('#create-collection-form button[type="submit"]').click()
    expect(page.locator("#collection-select")).to_have_value(COLLECTION, timeout=30_000)

    fixtures = screenshot_path.parent / "资料"
    fixtures.mkdir()
    alpha_path = fixtures / ALPHA_FILENAME
    beta_path = fixtures / BETA_FILENAME
    alpha_path.write_text(
        f"# 甲方采购政策说明\n\n## 前置背景\n\n{ALPHA_PREVIOUS}\n\n"
        f"## 命中政策\n\n{ALPHA_HIT}\n\n## 后续说明\n\n{ALPHA_NEXT}\n",
        encoding="utf-8",
    )
    beta_path.write_text(
        f"# 乙方报销政策说明\n\n## 前置背景\n\n{BETA_PREVIOUS}\n\n"
        f"## 命中政策\n\n{BETA_HIT}\n\n## 后续说明\n\n{BETA_NEXT}\n",
        encoding="utf-8",
    )

    upload_through_workspace(page, alpha_path)
    upload_through_workspace(page, beta_path)
    documents = documents_for(page, base)
    documents_by_title = {str(document["title"]): document for document in documents}
    assert set(documents_by_title) == {ALPHA_FILENAME, BETA_FILENAME}, documents

    api_search = search_api(page, base)
    api_results = api_search.get("results")
    if not isinstance(api_results, list):
        raise AssertionError(f"检索结果格式无效：{api_search}")
    results_by_title = {str(result["title"]): result for result in api_results}
    assert set(results_by_title) == {ALPHA_FILENAME, BETA_FILENAME}, api_search
    for title, result in results_by_title.items():
        assert result["document_id"] == documents_by_title[title]["id"], result
        assert SEARCH_QUERY in str(result["excerpt"]), result

    alpha_result = results_by_title[ALPHA_FILENAME]
    alpha_preview = preview_api(page, base, int(alpha_result["id"]))
    assert alpha_preview["text_origin"] == "original", alpha_preview
    assert alpha_preview["source_verified"] is True, alpha_preview
    assert alpha_preview["source"]["title"] == ALPHA_FILENAME, alpha_preview
    assert alpha_preview["hit"]["text"] == ALPHA_HIT, alpha_preview
    assert alpha_preview["previous"]["text"] == ALPHA_PREVIOUS, alpha_preview
    assert alpha_preview["next"]["text"] == ALPHA_NEXT, alpha_preview

    page.locator("#search-query").fill(SEARCH_QUERY)
    with page.expect_response("**/api/search?**", timeout=30_000):
        page.locator("#search-button").click()
    cards = page.locator("#search-results .source-card-with-annotations")
    expect(cards).to_have_count(2, timeout=30_000)
    ui_order_before = page.locator("#search-results .result-document").all_text_contents()
    api_order = [str(result["title"]) for result in api_results]
    assert ui_order_before == api_order, {"api": api_order, "ui": ui_order_before}

    alpha_card = cards.filter(
        has=page.locator(".result-document", has_text=ALPHA_FILENAME)
    )
    expect(alpha_card).to_have_count(1)
    page.locator("#search-results").scroll_into_view_if_needed()
    scroll_before = page.evaluate("window.scrollY")
    preview_url = f"/api/source-preview/{alpha_result['id']}?"
    with page.expect_response(
        lambda response: preview_url in response.url,
        timeout=30_000,
    ) as preview_response:
        alpha_card.locator(".source-preview-button").click()
    browser_preview = response_json(preview_response.value, "界面加载段落预览")
    assert browser_preview == alpha_preview, {
        "api_preview": alpha_preview,
        "browser_preview": browser_preview,
    }

    dialog = page.locator(".source-preview-dialog")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".source-preview-document")).to_have_text(ALPHA_FILENAME)
    hit_section = dialog.locator(".source-preview-section").nth(2)
    expect(hit_section.locator("h3")).to_have_text("命中段落（已核对原文）")
    expect(hit_section.locator(".source-preview-text")).to_have_text(ALPHA_HIT)
    expect(hit_section).to_contain_text("原始资料校验成功")
    context = dialog.locator(".source-preview-context-item")
    expect(context).to_have_count(3)
    assert [
        context.nth(index).locator(".source-preview-text").inner_text()
        for index in range(3)
    ] == [ALPHA_PREVIOUS, ALPHA_HIT, ALPHA_NEXT]
    page.screenshot(path=str(screenshot_path), full_page=True)

    dialog.locator(".source-preview-close").click()
    expect(dialog).not_to_be_visible()
    assert page.locator("#search-query").input_value() == SEARCH_QUERY
    ui_order_after = page.locator("#search-results .result-document").all_text_contents()
    scroll_after = page.evaluate("window.scrollY")
    assert ui_order_after == ui_order_before, {
        "before": ui_order_before,
        "after": ui_order_after,
    }
    assert scroll_after == scroll_before, {
        "before": scroll_before,
        "after": scroll_after,
    }

    page.locator("#search-query").fill("LANHUA-284")
    with page.expect_response("**/api/search?**", timeout=30_000):
        page.locator("#search-button").click()
    beta_cards = page.locator("#search-results .source-card-with-annotations")
    expect(beta_cards.first).to_be_visible()
    beta_titles = page.locator("#search-results .result-document").all_text_contents()
    beta_excerpts = page.locator("#search-results .result-excerpt").all_text_contents()
    assert beta_titles and set(beta_titles) == {BETA_FILENAME}, beta_titles
    assert any("LANHUA-284" in excerpt for excerpt in beta_excerpts), beta_excerpts

    print(
        "通过：中文检索命中两份独立资料；预览逐字核对原文及相邻段落，关闭后保留检索词、结果顺序与滚动位置，并可继续检索。",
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
            verify_preview(page, base, screenshot_path)
        finally:
            browser.close()
    assert not errors, "\n".join(errors)


def main() -> int:
    temp_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser().resolve()
    temp_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="source-passage-preview-smoke-", dir=temp_root))
    screenshot_path = work / "source-passage-preview.png"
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
