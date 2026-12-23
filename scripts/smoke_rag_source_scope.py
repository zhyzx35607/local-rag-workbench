#!/usr/bin/env python3
"""通过真实浏览器验收指定来源问答、范围恢复和 Markdown 原文引用。"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

if TYPE_CHECKING:
    from playwright.sync_api import Page, Playwright


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIRECTORY = ROOT / "examples" / "source_scoped_questions"
COLLECTION = "指定来源问答范围冒烟验证"
CHENXING = "晨星项目上线规则.md"
YUANFAN = "远帆项目上线规则.md"
JIGUANG = "极光项目演练须知.md"
APPROVAL_QUESTION = "上线审批需要提前几个工作日提交？"
EXERCISE_QUESTION = "极光演练的集合口令是什么？"
MODEL_ENVIRONMENT_KEYS = (
    "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
    "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
)
SOURCE_ENTRY = re.compile(
    r"^\[(\d+)\] \[([^\]]+)\]\(<(https?://[^>]+)>\) — (.+)$",
    re.MULTILINE,
)


def api_request(url: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(url, data=data, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=120) as response:
        return json.load(response)


def save_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def evidence_directory(temporary_root: Path, configured: str | None) -> Path:
    if configured:
        directory = Path(configured).expanduser()
        if not directory.is_absolute():
            directory = temporary_root / directory
        directory = directory.resolve()
        if not directory.is_relative_to(temporary_root):
            raise ValueError("RAG_SOURCE_SCOPE_EVIDENCE_DIR 必须位于 TMPDIR 下。")
        directory.mkdir(parents=True, exist_ok=True)
        return directory
    return Path(tempfile.mkdtemp(prefix="rag-source-scope-evidence-", dir=temporary_root))


def browser_executable(playwright: Playwright) -> Path:
    expected = Path(playwright.chromium.executable_path)
    if expected.is_file():
        return expected
    cache = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or Path.home() / ".cache" / "ms-playwright")
    for pattern in (
        "chromium-*/chrome-linux64/chrome",
        "chromium-*/chrome-linux/chrome",
        "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
        "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
        "chromium-*/chrome-win/chrome.exe",
    ):
        for candidate in sorted(cache.glob(pattern), reverse=True):
            if candidate.is_file():
                return candidate
    configured = shutil.which("chromium") or shutil.which("chromium-browser")
    if configured:
        return Path(configured)
    raise RuntimeError("未找到已安装的 Chromium；本脚本不会下载浏览器。")


def wait_for_server(server: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError(f"工作台启动失败：\n{log_path.read_text(encoding='utf-8')}")
        try:
            with urlopen(f"{base_url}/api/status", timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError(f"等待工作台启动超时；服务日志：{log_path}")


def select_documents(page: Page, titles: tuple[str, ...], document_ids: dict[str, int]) -> None:
    from playwright.sync_api import expect

    page.locator("#question-source-search").fill("")
    for checkbox in page.locator("#question-source-options input").all():
        if checkbox.is_checked():
            checkbox.uncheck()
    for title in titles:
        page.locator("#question-source-search").fill(title)
        page.locator(f'#question-source-options input[value="{document_ids[title]}"]').check()
    page.locator("#question-source-search").fill("")
    expected_summary = f"当前范围：仅所选 {len(titles)} 份资料"
    expect(page.locator("#question-source-summary")).to_have_text(expected_summary)
    expect(page.locator(".question-source-selected-list button")).to_have_count(len(titles))
    actual_ids = page.evaluate("() => window.questionSourceFilters.documentIds()")
    assert actual_ids is not None and set(actual_ids) == {document_ids[title] for title in titles}, actual_ids


def inspect_source_readers(page: Page, answer: dict[str, object], base_url: str, evidence: Path, name: str) -> None:
    from playwright.sync_api import expect

    sources = answer["sources"]
    assert isinstance(sources, list)
    cards = page.locator("#answer-area .source-card")
    expect(cards).to_have_count(len(sources))
    for index, source in enumerate(sources):
        assert isinstance(source, dict)
        with page.expect_popup() as pending:
            cards.nth(index).click()
        reader = pending.value
        try:
            reader.wait_for_load_state("domcontentloaded")
            parsed = urlparse(reader.url)
            expected_path = f"/source/{source['id']}"
            assert parsed.path == expected_path, reader.url
            assert parse_qs(parsed.query).get("collection") == [COLLECTION], reader.url
            expect(reader.locator("#annotation-source-text")).to_contain_text(source["excerpt"])
            original_link = reader.get_by_role("link", name="打开原始文件")
            expect(original_link).to_be_visible()
            original_path = urlparse(original_link.get_attribute("href") or "").path
            assert original_path == f"{expected_path}/file", original_link.get_attribute("href")
            reader.screenshot(path=str(evidence / f"{name}-reader-{index + 1}.png"), full_page=True)
        finally:
            reader.close()


def inspect_answer_card(
    page: Page,
    question: str,
    answer: dict[str, object],
    base_url: str,
    evidence: Path,
    name: str,
) -> None:
    from playwright.sync_api import expect

    sources = answer["sources"]
    assert isinstance(sources, list)
    with page.expect_response("**/api/answer-preview") as preview_pending:
        page.get_by_role("button", name="预览 Markdown 答案卡", exact=True).click()
    preview_response = preview_pending.value
    assert preview_response.ok, preview_response.text()
    preview_payload = preview_response.json()
    markdown = preview_payload["markdown"]
    assert isinstance(markdown, str)
    preview = page.locator(".answer-markdown-preview-content")
    expect(preview).to_be_visible()
    assert preview.text_content() == markdown
    save_json(evidence / f"{name}-preview.json", preview_payload)
    (evidence / f"{name}.md").write_text(markdown, encoding="utf-8")

    entries = SOURCE_ENTRY.findall(markdown)
    assert len(entries) == len(sources), (entries, sources)
    cited_ids: list[int] = []
    for number, title, source_url, location in entries:
        parsed = urlparse(source_url)
        assert parsed.netloc == urlparse(base_url).netloc, source_url
        assert parse_qs(parsed.query).get("collection") == [COLLECTION], source_url
        match = re.fullmatch(r"/source/([1-9]\d*)", parsed.path)
        assert match, source_url
        source_id = int(match.group(1))
        source = next((item for item in sources if item["id"] == source_id), None)
        assert source is not None, (source_id, sources)
        assert title == source["title"] and location == source["location"], (title, location, source)
        assert int(number) == len(cited_ids) + 1
        cited_ids.append(source_id)
        source_content = str(source.get("content") or source.get("excerpt") or "")
        quoted_markdown = re.sub(r"(?m)^> ?", "", markdown)
        assert source_content and source_content in quoted_markdown, (source_id, source_content)
    assert cited_ids == [source["id"] for source in sources], (cited_ids, sources)
    if not sources:
        assert "本条回答未附原文出处。" in markdown, markdown

    request_payload = {
        "question": question,
        "answer": answer.get("answer", ""),
        "mode": answer.get("mode", "extractive"),
        "sources": sources,
        "collection": COLLECTION,
    }
    save_json(evidence / f"{name}-export-request.json", request_payload)
    with page.expect_response("**/api/answer-export") as export_pending:
        with page.expect_download(timeout=15_000) as download_pending:
            page.get_by_role("button", name="下载 Markdown 答案卡", exact=True).click()
    export_response = export_pending.value
    download = download_pending.value
    assert export_response.ok, export_response.text()
    assert download.suggested_filename == "answer-note.md", download.suggested_filename
    assert "attachment" in export_response.headers.get("content-disposition", "").lower()
    downloaded = evidence / f"{name}-download.md"
    download.save_as(str(downloaded))
    downloaded_bytes = downloaded.read_bytes()
    assert downloaded_bytes == export_response.body()
    assert downloaded_bytes.decode("utf-8") == markdown


def ask_and_verify(
    page: Page,
    question: str,
    selected_titles: tuple[str, ...] | None,
    expected_titles: tuple[str, ...],
    expected_phrases: tuple[str, ...],
    forbidden_phrases: tuple[str, ...],
    document_ids: dict[str, int],
    base_url: str,
    evidence: Path,
    name: str,
) -> dict[str, object]:
    from playwright.sync_api import expect

    if selected_titles is not None:
        select_documents(page, selected_titles, document_ids)
    page.locator("#question").fill(question)
    with page.expect_response("**/api/ask", timeout=30_000) as pending:
        page.locator("#ask-button").click()
    response = pending.value
    assert response.ok, response.text()
    request_payload = response.request.post_data_json
    answer = response.json()
    save_json(evidence / f"{name}-request.json", request_payload)
    save_json(evidence / f"{name}-answer.json", answer)

    expected_ids = None if selected_titles is None else sorted(document_ids[title] for title in selected_titles)
    sent_ids = request_payload.get("document_ids")
    assert sent_ids is None if expected_ids is None else sorted(sent_ids) == expected_ids, request_payload
    assert request_payload.get("collection") == COLLECTION, request_payload
    assert request_payload.get("question") == question, request_payload
    assert request_payload.get("history") == [], request_payload
    scope = answer["source_scope"]
    expected_mode = "all" if selected_titles is None else "selected"
    expected_scope_titles = set(document_ids) if selected_titles is None else set(selected_titles)
    assert scope["mode"] == expected_mode, scope
    assert scope["document_ids"] == (None if expected_ids is None else expected_ids), scope
    assert {item["title"] for item in scope["documents"]} == expected_scope_titles, scope
    assert scope["document_count"] == len(expected_scope_titles), scope
    sources = answer["sources"]
    assert {source["title"] for source in sources} == set(expected_titles), answer
    source_document_ids = {source["document_id"] for source in sources}
    assert source_document_ids <= {item["id"] for item in scope["documents"]}, answer
    matched_ids = list(dict.fromkeys(source["document_id"] for source in sources))
    assert scope["matched_document_ids"] == matched_ids, scope
    assert scope["result_count"] == len(sources), scope
    assert answer["mode"] == "extractive", answer
    full_text = str(answer.get("answer", "")) + "\n" + json.dumps(sources, ensure_ascii=False)
    for phrase in expected_phrases:
        assert phrase in full_text, (phrase, answer)
    for phrase in forbidden_phrases:
        assert phrase not in full_text, (phrase, answer)

    answer_text = str(answer.get("answer", ""))
    if answer_text:
        expect(page.locator("#answer-area .answer-text")).to_contain_text(answer_text)
    rendered_scope = page.locator("#answer-area .answer-source-scope")
    expect(rendered_scope).to_be_visible()
    expect(rendered_scope.locator(".answer-source-scope-summary")).to_contain_text(
        "整个知识库" if selected_titles is None else f"仅所选 {len(selected_titles)} 份资料"
    )
    rendered_scope_titles = set(rendered_scope.locator(".answer-source-scope-documents li").all_text_contents())
    assert rendered_scope_titles == expected_scope_titles, rendered_scope_titles
    cards = page.locator("#answer-area .source-card")
    expect(cards).to_have_count(len(sources))
    rendered_titles = set(page.locator("#answer-area .source-card .result-document").all_text_contents())
    assert rendered_titles == set(expected_titles), rendered_titles
    rendered_content = "\n".join(page.locator(
        "#answer-area .answer-text, "
        "#answer-area .source-card .result-document, "
        "#answer-area .source-card .result-excerpt"
    ).all_text_contents())
    for phrase in expected_phrases:
        assert phrase in rendered_content, rendered_content
    for phrase in forbidden_phrases:
        assert phrase not in rendered_content, rendered_content
    page.screenshot(path=str(evidence / f"{name}.png"), full_page=True)
    inspect_source_readers(page, answer, base_url, evidence, name)
    inspect_answer_card(page, question, answer, base_url, evidence, name)
    return answer


def verify_browser(base_url: str, document_ids: dict[str, int], environment: dict[str, str], evidence: Path) -> None:
    from playwright.sync_api import expect, sync_playwright

    errors: dict[str, list[str]] = {"console_errors": [], "page_errors": [], "http_5xx": []}

    def watch_page(page: Page) -> None:
        page.on("console", lambda message: errors["console_errors"].append(message.text) if message.type == "error" else None)
        page.on("pageerror", lambda error: errors["page_errors"].append(str(error)))

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, executable_path=str(browser_executable(playwright)), env=environment,
            )
            try:
                context = browser.new_context(viewport={"width": 1440, "height": 1100}, accept_downloads=True)
                context.on("page", watch_page)
                context.on(
                    "response",
                    lambda response: errors["http_5xx"].append(f"{response.status} {response.url}")
                    if response.status >= 500 else None,
                )
                context.route("**/favicon.ico", lambda route: route.fulfill(status=204, body=""))
                page = context.new_page()
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#collection-select").select_option(label=COLLECTION)
                expect(page.locator("#question-source-options input")).to_have_count(3, timeout=30_000)
                expect(page.locator("#question-source-summary")).to_have_text("当前范围：整个知识库 · 共 3 份资料")
                expect(page.locator("#question-source-restore")).to_be_disabled()
                assert page.evaluate("() => window.questionSourceFilters.documentIds()") is None

                chenxing_id = document_ids[CHENXING]
                yuanfan_id = document_ids[YUANFAN]
                jiguang_id = document_ids[JIGUANG]
                ask_and_verify(
                    page, APPROVAL_QUESTION, (CHENXING,), (CHENXING,), ("5 个工作日",),
                    ("10 个工作日", YUANFAN, "松林灯塔"), document_ids, base_url, evidence, "01-single-chenxing",
                )
                ask_and_verify(
                    page, APPROVAL_QUESTION, (CHENXING, YUANFAN), (CHENXING, YUANFAN),
                    ("5 个工作日", "10 个工作日"), ("松林灯塔",), document_ids, base_url, evidence, "02-multiple",
                )
                ask_and_verify(
                    page, APPROVAL_QUESTION, (YUANFAN,), (YUANFAN,), ("10 个工作日",),
                    ("5 个工作日", CHENXING, "松林灯塔"), document_ids, base_url, evidence, "03-single-yuanfan",
                )
                no_match = ask_and_verify(
                    page, EXERCISE_QUESTION, (CHENXING,), (), (),
                    ("松林灯塔", "10 个工作日", "5 个工作日", YUANFAN),
                    document_ids, base_url, evidence, "04-selected-no-match",
                )
                no_match_scope = no_match["source_scope"]
                assert no_match_scope["matched_document_ids"] == [] and no_match_scope["result_count"] == 0, no_match_scope
                expect(page.locator(".answer-source-scope-matches")).to_have_text("本次范围内未找到相关内容。")
                expect(page.locator(".answer-source-scope-recovery-hint")).to_contain_text("不会自动扩大范围")
                reselect = page.get_by_role("button", name="重新选择资料", exact=True)
                reselect.click()
                assert page.evaluate("() => document.activeElement.id") == "question-source-search"
                assert page.evaluate("() => window.questionSourceFilters.documentIds()") == [chenxing_id]
                page.get_by_role("region", name="本次实际检索范围").get_by_role(
                    "button", name="清除选择（恢复整个知识库）", exact=True,
                ).click()
                expect(page.locator("#question-source-summary")).to_have_text("当前范围：整个知识库 · 共 3 份资料")
                assert page.evaluate("() => window.questionSourceFilters.documentIds()") is None
                ask_and_verify(
                    page, EXERCISE_QUESTION, None, (JIGUANG,), ("松林灯塔",),
                    ("5 个工作日", "10 个工作日", CHENXING, YUANFAN),
                    document_ids, base_url, evidence, "05-restored-all",
                )

                empty_payload = {
                    "collection": COLLECTION,
                    "question": EXERCISE_QUESTION,
                    "document_ids": [],
                    "history": [],
                }
                empty = api_request(f"{base_url}/api/ask", empty_payload)
                save_json(evidence / "06-empty-selection-request.json", empty_payload)
                save_json(evidence / "06-empty-selection-answer.json", empty)
                empty_scope = empty["source_scope"]
                assert empty["sources"] == [], empty
                assert empty_scope["mode"] == "selected" and empty_scope["document_ids"] == [], empty_scope
                assert empty_scope["documents"] == [] and empty_scope["matched_document_ids"] == [], empty_scope
                assert empty_scope["document_count"] == 0 and empty_scope["result_count"] == 0, empty_scope
                assert "松林灯塔" not in json.dumps(empty, ensure_ascii=False), empty
                save_json(evidence / "summary.json", {
                    "collection": COLLECTION,
                    "documents": document_ids,
                    "scenarios": [
                        "单选晨星项目", "晨星与远帆多选", "切换至远帆项目", "选定范围零命中与恢复操作",
                        "恢复全库后命中极光项目", "API 显式空选择不扩大为全库",
                    ],
                })
            finally:
                browser.close()
    finally:
        save_json(evidence / "browser-errors.json", errors)
    assert not any(errors.values()), errors


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from rag_workbench.cli_i18n import ChineseArgumentParser

    parser = ChineseArgumentParser(description="验收指定来源问答范围隔离、恢复操作与答案卡引用。")
    parser.add_argument(
        "--evidence-dir", help="验收产物目录，默认在 TMPDIR 下创建；也可用 RAG_SOURCE_SCOPE_EVIDENCE_DIR 指定。",
    )
    args = parser.parse_args()
    temporary_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser().resolve()
    temporary_root.mkdir(parents=True, exist_ok=True)
    evidence = evidence_directory(temporary_root, args.evidence_dir or os.environ.get("RAG_SOURCE_SCOPE_EVIDENCE_DIR"))
    evidence.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    for key in MODEL_ENVIRONMENT_KEYS:
        environment.pop(key, None)
    environment.update({
        "PYTHONPYCACHEPREFIX": str(temporary_root / "rag-source-scope-pycache"),
        "TMPDIR": str(temporary_root),
        "TMP": str(temporary_root),
        "TEMP": str(temporary_root),
        "XDG_CACHE_HOME": str(temporary_root / "rag-source-scope-cache"),
        "PYTHONUNBUFFERED": "1",
    })
    if not environment.get("PLAYWRIGHT_BROWSERS_PATH") and sys.platform.startswith("linux"):
        environment["PLAYWRIGHT_BROWSERS_PATH"] = str(Path.home() / ".cache" / "ms-playwright")

    server: subprocess.Popen[bytes] | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="rag-source-scope-work-", dir=temporary_root) as temporary:
            work = Path(temporary)
            fixtures = work / "fixtures"
            shutil.copytree(FIXTURE_DIRECTORY, fixtures)
            environment["LOCAL_RAG_DB"] = str(work / "workbench.sqlite3")
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            base_url = f"http://127.0.0.1:{port}"
            log_path = evidence / "uvicorn.log"
            with log_path.open("w", encoding="utf-8") as log:
                server = subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "local_rag.web:create_app", "--factory", "--host", "127.0.0.1", "--port", str(port)],
                    cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT,
                )
                wait_for_server(server, base_url, log_path)
                api_request(f"{base_url}/api/collections", {"name": COLLECTION})
                imported = api_request(
                    f"{base_url}/api/import", {"path": str(fixtures), "collection": COLLECTION},
                )
                assert not imported.get("errors"), imported
                listed = api_request(f"{base_url}/api/documents?{urlencode({'collection': COLLECTION})}")
                documents = listed["documents"]
                document_ids = {document["title"]: document["id"] for document in documents}
                assert set(document_ids) == {CHENXING, YUANFAN, JIGUANG}, documents
                assert all(isinstance(identifier, int) and identifier > 0 for identifier in document_ids.values())
                verify_browser(base_url, document_ids, environment, evidence)
    except Exception:
        save_json(evidence / "failure.json", {"traceback": traceback.format_exc()})
        print(f"失败：验收产物保留在 {evidence}", file=sys.stderr, flush=True)
        raise
    finally:
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
    print(f"通过：指定来源问答范围与原文引用验收完成，产物保留在 {evidence}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
