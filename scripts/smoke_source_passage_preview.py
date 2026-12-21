#!/usr/bin/env python3
"""Launch the real workspace and verify indexed source-passage previews."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, quote, quote_plus, urlencode, urlsplit
from urllib.request import urlopen

from playwright.sync_api import ConsoleMessage, Page, Request, Response, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples" / "source_passage_preview"
COLLECTION = "来源段落预览冒烟验证"
EVIDENCE_ENV = "SOURCE_PASSAGE_PREVIEW_EVIDENCE_DIR"
ALPHA_FILENAME = "甲方采购政策.md"
BETA_FILENAME = "乙方报销政策.md"
ALPHA_PREVIOUS = "甲方资料的前置背景：青松项目于春季启动，归档编号为 QINGSONG-731。"
ALPHA_HIT = "甲方采购政策：签收青松设备前必须核对编号 QINGSONG-731。"
ALPHA_NEXT = "甲方资料的后续说明：青松设备应存放在一号库房。"
BETA_PREVIOUS = "乙方资料的前置背景：兰花团队在秋季完成差旅登记，编号为 LANHUA-284。"
BETA_HIT = "乙方报销政策：提交兰花差旅票据前必须核对编号 LANHUA-284。"
BETA_NEXT = "乙方资料的后续说明：兰花差旅记录由三号窗口归档。"
SEARCH_QUERY = "政策"


class EvidenceLog:
    """Print and persist a sanitized, path-free acceptance log."""

    def __init__(self, output_path: Path, sanitized_paths: tuple[Path, ...]) -> None:
        self.output_path = output_path
        self.sanitized_paths = sanitized_paths
        self.secrets = tuple(
            value for name, value in os.environ.items()
            if re.search(r"(?:KEY|TOKEN|PASSWORD|SECRET|CREDENTIAL)(?:_|$)", name, re.I)
            and len(value) >= 8
        )
        self.lines = [
            "# 来源段落预览真实实跑输出",
            "",
            "- 本记录只包含合成验收资料、页面状态和核对结果，不包含用户资料、密钥或绝对路径。",
            "- 执行命令：`uv run --no-sync python scripts/smoke_source_passage_preview.py`。",
            "",
        ]
        self.flush()

    def add(self, message: str) -> None:
        message = self.sanitize(message)
        print(message, flush=True)
        self.lines.append(f"- {message}")
        self.flush()

    def flush(self) -> None:
        self.output_path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")

    def sanitize(self, text: str) -> str:
        for secret in sorted(self.secrets, key=len, reverse=True):
            text = text.replace(secret, "<已脱敏>")
        replacements = {
            candidate
            for path in self.sanitized_paths
            for candidate in (str(path), quote(str(path)), quote_plus(str(path)))
        }
        for candidate in sorted(replacements, key=len, reverse=True):
            text = text.replace(candidate, "<工作目录>")
        return re.sub(r'File "(/[^"\n]+)"', 'File "<运行环境>"', text)

    def write(self, filename: str, text: str) -> None:
        (self.output_path.parent / filename).write_text(self.sanitize(text), encoding="utf-8")

    def event(self, kind: str, **details: object) -> None:
        record = {
            name: self.sanitize(value) if isinstance(value, str) else value
            for name, value in {"event": kind, **details}.items()
        }
        with (self.output_path.parent / "browser-events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")


def wait_for_server(server: subprocess.Popen[bytes], base: str, evidence: EvidenceLog) -> None:
    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError("真实应用进程提前退出。")
        try:
            with urlopen(f"{base}/api/status", timeout=1) as response:
                if response.status != 200:
                    raise RuntimeError("真实应用状态接口没有返回 HTTP 200。")
                payload = json.loads(response.read().decode("utf-8"))
                if not isinstance(payload, dict) or payload.get("collection") != "default":
                    raise RuntimeError("真实应用状态接口返回内容无效。")
                evidence.add(
                    "真实应用已启动：GET /api/status 返回 HTTP 200，默认资料集状态有效。"
                )
                return
        except (URLError, TimeoutError, OSError):
            time.sleep(0.1)
    raise RuntimeError("等待真实应用启动超时。")


def response_json(response: Response, label: str) -> dict[str, object]:
    body = response.text()
    if not response.ok:
        raise RuntimeError(f"{label}失败（HTTP {response.status}）：{body}")
    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError(f"{label}未返回 JSON 对象：{payload!r}")
    return payload


def upload_through_workspace(page: Page, path: Path, marker: str, evidence: EvidenceLog) -> None:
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
    evidence.add(f"网页上传成功：{path.name}；差异标记 {marker}。")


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


def verify_preview(
    page: Page,
    base: str,
    evidence: EvidenceLog,
) -> None:
    page.goto(base, wait_until="domcontentloaded")
    page.locator("#new-collection-name").fill(COLLECTION)
    page.locator('#create-collection-form button[type="submit"]').click()
    expect(page.locator("#collection-select")).to_have_value(COLLECTION, timeout=30_000)
    evidence.add(f"创建隔离资料集：{COLLECTION}。")

    alpha_path = FIXTURES / ALPHA_FILENAME
    beta_path = FIXTURES / BETA_FILENAME
    evidence.add(
        f"读取 examples/source_passage_preview/ 中的两份正式中文合成示例：{ALPHA_FILENAME}（QINGSONG-731）和 "
        f"{BETA_FILENAME}（LANHUA-284）。"
    )

    upload_through_workspace(page, alpha_path, "QINGSONG-731", evidence)
    upload_through_workspace(page, beta_path, "LANHUA-284", evidence)
    documents = documents_for(page, base)
    documents_by_title = {str(document["title"]): document for document in documents}
    assert set(documents_by_title) == {ALPHA_FILENAME, BETA_FILENAME}, documents
    evidence.add("资料列表核对通过：网页导入后可见上述两份中文资料。")

    api_search = search_api(page, base)
    api_results = api_search.get("results")
    if not isinstance(api_results, list):
        raise AssertionError(f"检索结果格式无效：{api_search}")
    results_by_title = {str(result["title"]): result for result in api_results}
    assert set(results_by_title) == {ALPHA_FILENAME, BETA_FILENAME}, api_search
    for title, result in results_by_title.items():
        assert result["document_id"] == documents_by_title[title]["id"], result
        assert SEARCH_QUERY in str(result["excerpt"]), result
    evidence.add(
        "真实检索核对通过：GET /api/search?q=政策 返回两条结果，且每条结果均对应正确来源文档和政策摘录。"
    )

    alpha_result = results_by_title[ALPHA_FILENAME]
    alpha_preview = preview_api(page, base, int(alpha_result["id"]))
    beta_result = results_by_title[BETA_FILENAME]
    beta_preview = preview_api(page, base, int(beta_result["id"]))
    for title, preview, previous, hit, next_passage in (
        (ALPHA_FILENAME, alpha_preview, ALPHA_PREVIOUS, ALPHA_HIT, ALPHA_NEXT),
        (BETA_FILENAME, beta_preview, BETA_PREVIOUS, BETA_HIT, BETA_NEXT),
    ):
        assert preview["text_origin"] == "original", preview
        assert preview["source_verified"] is True, preview
        assert preview["source"]["title"] == title, preview
        assert preview["hit"]["text"] == hit, preview
        assert preview["previous"]["text"] == previous, preview
        assert preview["next"]["text"] == next_passage, preview
        evidence.add(
            f"来源段落 API 核对通过：{title}；前一段={previous}；命中段落={hit}；后一段={next_passage}。"
        )

    page.locator("#search-query").fill(SEARCH_QUERY)
    with page.expect_response("**/api/search?**", timeout=30_000):
        page.locator("#search-button").click()
    cards = page.locator("#search-results .source-card-with-annotations")
    expect(cards).to_have_count(2, timeout=30_000)
    ui_order_before = page.locator("#search-results .result-document").all_text_contents()
    api_order = [str(result["title"]) for result in api_results]
    assert ui_order_before == api_order, {"api": api_order, "ui": ui_order_before}
    evidence.add(
        f"浏览器真实检索核对通过：界面显示两张结果卡，顺序与 API 一致（{'、'.join(ui_order_before)}）。"
    )

    alpha_card = cards.filter(
        has=page.locator(".result-document", has_text=ALPHA_FILENAME)
    )
    expect(alpha_card).to_have_count(1)
    source_url = alpha_card.locator("a.result-card").get_attribute("href")
    assert source_url and urlsplit(source_url).path == f"/source/{alpha_result['id']}", source_url
    assert parse_qs(urlsplit(source_url).query)["collection"] == [COLLECTION], source_url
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
    dialog.locator(".source-preview-copy-button").click()
    copy_status = dialog.locator(".source-preview-copy-status")
    expect(copy_status).to_have_text("已复制引用，可直接粘贴。")
    expect(copy_status).to_have_attribute("data-state", "success")
    copied = page.evaluate("navigator.clipboard.readText()")
    assert copied == (
        f"{ALPHA_HIT}\n\n来源：{ALPHA_FILENAME}\n"
        f"位置：{alpha_preview['hit']['location']}\n来源链接：{source_url}"
    ), copied
    assert all(text not in copied for text in (ALPHA_PREVIOUS, ALPHA_NEXT, "LANHUA-284")), copied
    evidence.write("copied-citation.txt", copied + "\n")
    page.screenshot(
        path=str(evidence.output_path.parent / "source-passage-preview.png"),
        full_page=True,
        mask=[page.locator("#collection-feedback"), page.locator(".document-metadata")],
    )
    evidence.add(
        "来源段落预览弹窗核对通过：显示甲方来源文档、已核对命中段落、前一段和后一段；"
        "已保存脱敏截图 source-passage-preview.png。"
    )
    evidence.add(
        "真实剪贴板复制核对通过：点击“复制引用”后读取 navigator.clipboard.readText()，"
        "逐字核对命中正文、来源标题、位置和来源链接；不混入前后段或乙方资料，已保存 copied-citation.txt。"
    )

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
    evidence.add(
        f"关闭弹窗后状态核对通过：检索词仍为“{SEARCH_QUERY}”，结果顺序保留，滚动位置 {scroll_before}px -> "
        f"{scroll_after}px。"
    )

    with page.expect_popup() as pending_popup:
        alpha_card.locator("a.result-card").click()
    source_page = pending_popup.value
    try:
        source_page.wait_for_load_state("domcontentloaded")
        assert source_page.url == f"{base}{source_url}", source_page.url
        expect(source_page.locator("h1")).to_have_text(ALPHA_FILENAME)
        expect(source_page.locator(".source-location")).to_have_text(alpha_preview["hit"]["location"])
        expect(source_page.locator("#annotation-source-text")).to_have_attribute(
            "data-passage-id", str(alpha_result["id"])
        )
        expect(source_page.locator(".source-transcript pre")).to_have_text(ALPHA_HIT)
        source_page.screenshot(
            path=str(evidence.output_path.parent / "source-location.png"),
            full_page=True,
            mask=[source_page.locator(".source-page-workspace > p code")],
        )
        evidence.add(
            f"真实原文定位核对通过：点击来源卡打开 {source_url}；"
            "新页标题、位置、data-passage-id 和引用片段全部一致，已保存 source-location.png。"
        )
    finally:
        source_page.close()

    page.locator("#search-query").fill("LANHUA-284")
    with page.expect_response("**/api/search?**", timeout=30_000):
        page.locator("#search-button").click()
    beta_cards = page.locator("#search-results .source-card-with-annotations")
    expect(beta_cards.first).to_be_visible()
    beta_titles = page.locator("#search-results .result-document").all_text_contents()
    beta_excerpts = page.locator("#search-results .result-excerpt").all_text_contents()
    assert beta_titles and set(beta_titles) == {BETA_FILENAME}, beta_titles
    assert any("LANHUA-284" in excerpt for excerpt in beta_excerpts), beta_excerpts
    evidence.add(
        "后续真实检索核对通过：输入 LANHUA-284 后仅命中乙方报销政策.md，结果摘录包含 LANHUA-284。"
    )


def verify_browser(base: str, evidence: EvidenceLog) -> None:
    errors: list[str] = []

    def record_console(message: ConsoleMessage) -> None:
        evidence.event("console", level=message.type, text=message.text)
        if message.type == "error":
            errors.append(f"console.error {message.text}")

    def record_page_error(error: Exception) -> None:
        evidence.event("pageerror", text=str(error))
        errors.append(f"pageerror {error}")

    def record_response(response: Response) -> None:
        evidence.event("response", status=response.status, url=response.url)
        if response.status >= 400:
            errors.append(f"HTTP {response.status} {response.url}")

    def record_request_failure(request: Request) -> None:
        evidence.event("requestfailed", url=request.url, failure=request.failure)
        errors.append(f"requestfailed {request.url} {request.failure}")

    def observe_page(page: Page) -> None:
        evidence.event("page-open")
        page.on("console", record_console)
        page.on("pageerror", record_page_error)
        page.on("response", record_response)
        page.on("requestfailed", record_request_failure)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            context = browser.new_context(
                viewport={"width": 1440, "height": 1000},
                permissions=["clipboard-read", "clipboard-write"],
            )
            context.on("page", observe_page)
            try:
                page = context.new_page()
                verify_preview(page, base, evidence)
            finally:
                context.close()
        finally:
            browser.close()
    assert not errors, "\n".join(errors)
    evidence.add("浏览器诊断通过：主页面及原文新页均无 console.error、pageerror、失败请求或 HTTP 4xx/5xx。")


def main() -> int:
    temp_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser().resolve()
    temp_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="source-passage-preview-smoke-", dir=temp_root))
    evidence_directory = Path(os.environ.get(EVIDENCE_ENV) or work)
    evidence_directory.mkdir(parents=True, exist_ok=True)
    evidence = EvidenceLog(
        evidence_directory / "source-passage-preview-output.md",
        (work, ROOT, Path(sys.prefix), Path.home(), temp_root),
    )
    evidence.write("browser-events.jsonl", "")
    evidence.write("exception-traceback.txt", "本次执行无异常 traceback。\n")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    evidence.add("启动真实应用：uvicorn local_rag.web:create_app --factory（仅监听本机）。")
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(work / "workbench.sqlite3")
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        environment.pop(name, None)

    stdout_path = work / "uvicorn-stdout.log"
    stderr_path = work / "uvicorn-stderr.log"
    server: subprocess.Popen[bytes] | None = None
    try:
        with stdout_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
            server = subprocess.Popen(
                [
                    sys.executable, "-m", "uvicorn", "local_rag.web:create_app",
                    "--factory", "--host", "127.0.0.1", "--port", str(port),
                ],
                cwd=ROOT,
                env=environment,
                stdout=stdout,
                stderr=stderr,
            )
            wait_for_server(server, base, evidence)
            verify_browser(base, evidence)
        evidence.add("冒烟验证完成：正式示例网页导入及索引、真实检索、段落展开、相邻上下文、剪贴板复制和原文定位均通过。")
        return 0
    except Exception as error:
        evidence.write("exception-traceback.txt", traceback.format_exc())
        evidence.add(f"冒烟验证失败：{type(error).__name__}。")
        return 1
    finally:
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
        for path in (stdout_path, stderr_path):
            evidence.write(path.name, path.read_text(encoding="utf-8", errors="replace") if path.exists() else "")
        evidence.write(
            "uvicorn-sanitized.log",
            "=== stdout ===\n" + (evidence_directory / stdout_path.name).read_text(encoding="utf-8")
            + "\n=== stderr ===\n" + (evidence_directory / stderr_path.name).read_text(encoding="utf-8"),
        )
        evidence.add("诊断证据已保存：browser-events.jsonl、脱敏后的 uvicorn stdout/stderr 和合并日志、exception-traceback.txt。")
        evidence.flush()


if __name__ == "__main__":
    raise SystemExit(main())
