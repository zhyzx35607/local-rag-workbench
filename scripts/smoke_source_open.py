#!/usr/bin/env python3
"""通过真实工作台验证引用打开原文及缺失来源提示。"""

from __future__ import annotations

import html
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.request import Request, urlopen

from playwright.sync_api import Page, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "source-open-smoke"
DOCUMENT_NAME = "maintenance-interval.md"
QUESTION = "How often must lanterncore be recalibrated?"
SOURCE_FRAGMENT = (
    'Equipment tagged "lanterncore" must be recalibrated every 18 months. '
    "Store the completed calibration log in cabinet 4."
)
DOCUMENT_TEXT = f"# Maintenance interval\n\n{SOURCE_FRAGMENT}\n"
MISSING_SOURCE_MESSAGE = "找不到这条引用对应的原文片段。该来源可能已从资料集中移除。"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def http_request(
    url: str,
    payload: dict[str, object] | None = None,
) -> tuple[int, str, str]:
    data = None
    headers: dict[str, str] = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(url, data=data, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8", errors="replace")
            return response.status, response.headers.get("Content-Type", ""), body
    except HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        return error.code, error.headers.get("Content-Type", ""), body


def request_json(base_url: str, path: str, payload: dict[str, object]) -> dict[str, object]:
    status, content_type, body = http_request(urljoin(base_url, path), payload)
    if status != 200 or "application/json" not in content_type:
        raise RuntimeError(f"{path} 请求失败：HTTP {status}，{body[:1000]}")
    result = json.loads(body)
    if not isinstance(result, dict):
        raise RuntimeError(f"{path} 未返回 JSON 对象：{result!r}")
    return result


def wait_for_server(server: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"工作台启动失败：\n{log[-4000:] or '无输出'}")
        try:
            status, _, _ = http_request(f"{base_url}/api/status")
            if status == 200:
                return
        except (OSError, URLError, TimeoutError):
            pass
        time.sleep(0.1)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"等待工作台启动超时：\n{log[-4000:] or '无输出'}")


def stop_server(server: subprocess.Popen[bytes]) -> None:
    if server.poll() is not None:
        return
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def configure_environment(database_path: Path) -> dict[str, str]:
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(database_path)
    for name in (
        "LOCAL_RAG_BASE_URL",
        "LOCAL_RAG_MODEL",
        "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "OPENAI_MODEL",
        "OPENAI_API_KEY",
    ):
        environment.pop(name, None)
    return environment


def ask_in_browser(base_url: str) -> dict[str, object]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            browser_errors: list[str] = []
            invalid_url = f"{base_url}/source/2147483647?collection={COLLECTION}"

            def monitor_page(page: Page) -> None:
                def record_console(message) -> None:
                    if message.type != "error":
                        return
                    if (
                        page.url == invalid_url
                        and message.text.startswith("Failed to load resource:")
                        and "status of 404" in message.text
                    ):
                        return
                    browser_errors.append(
                        f"console error on {page.url}: {message.text}"
                    )

                page.on("console", record_console)
                page.on(
                    "pageerror",
                    lambda error: browser_errors.append(
                        f"page error on {page.url}: {error}"
                    ),
                )
                page.on(
                    "response",
                    lambda response: browser_errors.append(
                        f"HTTP {response.status} from {response.url}"
                    )
                    if response.status >= 500
                    else None,
                )

            context = browser.new_context()
            context.on("page", monitor_page)
            page = context.new_page()
            page.goto(base_url, wait_until="domcontentloaded")
            page.locator("#ask-form").wait_for(state="visible")
            page.locator("#collection-select").select_option(COLLECTION)
            page.locator("#question").fill(QUESTION)

            with page.expect_response("**/api/ask", timeout=120_000) as pending:
                page.locator("#ask-button").click()
            response = pending.value
            assert response.ok, response.text()
            answer = response.json()
            sources = answer.get("sources")
            assert isinstance(sources, list) and sources, answer
            assert "18 months" in answer.get("answer", ""), answer
            source = sources[0]
            assert isinstance(source, dict), source
            assert source.get("title") == DOCUMENT_NAME, source
            assert SOURCE_FRAGMENT in source.get("excerpt", ""), source

            expect(page.locator("#answer-area .answer-text")).to_contain_text("18 months")
            citation = page.locator("#answer-area .source-card").first
            expect(citation).to_contain_text(SOURCE_FRAGMENT)
            citation_href = citation.get_attribute("href")
            assert citation_href, "回答中的引用卡片缺少链接"
            citation_url = urlparse(citation_href)
            source_url = urlparse(str(source["url"]))
            assert citation_url.path == source_url.path, citation_href
            citation_query = parse_qs(citation_url.query)
            source_query = parse_qs(source_url.query)
            assert all(
                citation_query.get(key) == value
                for key, value in source_query.items()
            ), citation_href
            assert citation_query.get("content_sha256") == [source.get("content_sha256")], citation_href
            assert citation_url.fragment == "annotation-source-text", citation_href

            with page.expect_popup() as popup:
                citation.click()
            reader = popup.value
            reader.wait_for_load_state("domcontentloaded")
            assert urlparse(reader.url).path == source_url.path, reader.url
            expect(reader.locator("#annotation-source-text")).to_contain_text(SOURCE_FRAGMENT)
            reader.close()

            missing_page = context.new_page()
            missing_response = missing_page.goto(
                invalid_url, wait_until="domcontentloaded"
            )
            assert missing_response is not None and missing_response.status == 404
            expect(missing_page).to_have_title("原文不可用")
            expect(missing_page.locator("h1")).to_have_text("原文不可用")
            expect(missing_page.locator("main")).to_contain_text(MISSING_SOURCE_MESSAGE)
            back_link = missing_page.locator("main a")
            assert back_link.get_attribute("href") == f"/?collection={COLLECTION}"
            missing_page.close()
            expect(page.locator("#answer-area .answer-text")).to_contain_text("18 months")
            with page.expect_popup() as popup:
                citation.click()
            reader = popup.value
            reader.wait_for_load_state("domcontentloaded")
            expect(reader.locator("#annotation-source-text")).to_contain_text(
                SOURCE_FRAGMENT
            )
            reader.close()
            assert not browser_errors, (
                "未预期的浏览器错误或 HTTP 5xx：\n" + "\n".join(browser_errors)
            )
            return source
        finally:
            browser.close()


def verify_http_still_works(base_url: str, original_source: dict[str, object]) -> None:
    answer = request_json(
        base_url,
        "/api/ask",
        {"collection": COLLECTION, "question": QUESTION},
    )
    sources = answer.get("sources")
    assert "18 months" in answer.get("answer", ""), answer
    assert isinstance(sources, list) and sources, answer
    source = next(
        (item for item in sources if isinstance(item, dict) and item.get("id") == original_source.get("id")),
        None,
    )
    assert isinstance(source, dict), answer
    assert source.get("url") == original_source.get("url"), source

    status, content_type, body = http_request(urljoin(base_url, str(source["url"])))
    assert status == 200, f"有效引用 HTTP 状态应为 200，实际为 {status}：{body[:1000]}"
    assert "text/html" in content_type, content_type
    assert SOURCE_FRAGMENT in html.unescape(body), "有效引用页没有显示对应原文片段"


def main() -> int:
    temp_parent = os.environ.get("TMPDIR") or None
    with tempfile.TemporaryDirectory(
        prefix="source-open-smoke-",
        dir=temp_parent,
    ) as temporary_directory:
        work = Path(temporary_directory)
        fixture_dir = work / "fixtures"
        fixture_dir.mkdir()
        document = fixture_dir / DOCUMENT_NAME
        document.write_text(DOCUMENT_TEXT, encoding="utf-8")

        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = work / "uvicorn.log"
        environment = configure_environment(work / "collection.sqlite3")
        with log_path.open("w", encoding="utf-8") as log:
            server = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "local_rag.web:create_app",
                    "--factory",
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
            try:
                wait_for_server(server, base_url, log_path)
                request_json(base_url, "/api/collections", {"name": COLLECTION})
                imported = request_json(
                    base_url,
                    "/api/import",
                    {"path": str(document), "collection": COLLECTION, "ocr": False},
                )
                assert imported.get("imported") == 1, imported
                source = ask_in_browser(base_url)
                verify_http_still_works(base_url, source)
            finally:
                stop_server(server)

    print("已通过真实工作台验证回答引用跳转、缺失来源提示，以及无效来源访问后的有效问答和原文链接。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
