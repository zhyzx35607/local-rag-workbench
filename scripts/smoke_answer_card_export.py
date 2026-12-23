#!/usr/bin/env python3
"""通过真实浏览器验证 Markdown 答案卡预览、下载及重启持久性。"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
COLLECTION = "答案卡预览下载冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
EXPECTED_LOCATION = "Heading: 退款须知 › 申请期限 · line 5"
EXPECTED_EXCERPT = "未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_server(port: int, environment: dict[str, str], log) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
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


def stop_server(server: subprocess.Popen[bytes]) -> None:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def monitor_page_errors(page, errors: list[str]) -> None:
    page.on(
        "console",
        lambda message: errors.append(f"console.error: {message.text}")
        if message.type == "error"
        else None,
    )
    page.on("pageerror", lambda error: errors.append(f"pageerror: {error}"))
    page.on(
        "response",
        lambda response: errors.append(f"HTTP {response.status}: {response.url}")
        if response.status >= 500
        else None,
    )


def wait_for_server(server: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"工作台启动失败；服务日志：{log[-4000:] or '无输出'}")
        try:
            with urlopen(f"{base_url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"等待工作台启动超时；服务日志：{log[-4000:] or '无输出'}")


def main(
    *,
    sample: Path = SAMPLE,
    collection: str = COLLECTION,
    question: str = QUESTION,
    expected_location: str = EXPECTED_LOCATION,
    expected_excerpt: str = EXPECTED_EXCERPT,
    expected_answer_fragment: str = "30 天内可申请退款",
    verify_no_citations: bool = False,
) -> int:
    if not sample.is_file():
        raise FileNotFoundError(f"找不到样例资料：{sample}")

    temp_parent = os.environ.get("TMPDIR") or None
    with tempfile.TemporaryDirectory(
        prefix="answer-card-export-smoke-",
        dir=temp_parent,
    ) as temporary_directory:
        work = Path(temporary_directory)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = work / "uvicorn.log"
        downloaded = work / "答案卡.md"
        database_path = work / "collection.sqlite3"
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

        with log_path.open("w", encoding="utf-8") as log:
            server = start_server(port, environment, log)
            try:
                wait_for_server(server, base_url, log_path)
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(headless=True)
                    try:
                        context = browser.new_context(accept_downloads=True)
                        page = context.new_page()
                        browser_errors: list[str] = []
                        monitor_page_errors(page, browser_errors)
                        page.goto(base_url, wait_until="domcontentloaded")
                        page.locator("#ask-form").wait_for(state="visible")

                        page.locator("#new-collection-name").fill(collection)
                        page.locator('#create-collection-form button[type="submit"]').click()
                        page.wait_for_function(
                            "([selector, value]) => document.querySelector(selector).value === value",
                            arg=["#collection-select", collection],
                        )
                        page.locator("#upload-file").set_input_files(str(sample))
                        page.locator("#import-button").click()
                        page.locator("#import-feedback").wait_for(state="visible", timeout=60_000)
                        feedback = page.locator("#import-feedback").inner_text()
                        assert "已添加 1 份文档" in feedback, feedback

                        page.locator("#question").fill(question)
                        page.locator("#ask-button").click()
                        page.locator(".answer-text").wait_for(state="visible", timeout=30_000)
                        page.get_by_role(
                            "button", name="预览 Markdown 答案卡", exact=True
                        ).wait_for(state="visible")
                        answer = page.locator(".answer-text").inner_text()
                        assert expected_answer_fragment in answer, (
                            f"检索问答未使用预期原文：{answer}"
                        )
                        citation_links = page.locator(".answer-text a.answer-citation-link")
                        assert citation_links.count() > 0, "答案中的来源编号不可点击"
                        citation_link = citation_links.first
                        citation_href = citation_link.get_attribute("href")
                        assert citation_href and citation_href.startswith(
                            "#answer-source-target-"
                        ), f"引用没有对应来源目标：{citation_href}"
                        citation_target = page.locator(citation_href)
                        source_search = page.locator("#answer-source-file-search")
                        source_search.fill("不存在的来源文件")
                        assert citation_target.is_hidden(), "来源筛选未隐藏不匹配引用"
                        citation_link.click()
                        assert citation_target.is_visible(), "点击引用后没有恢复对应来源"
                        assert citation_target.locator(".source-card").inner_text().find(
                            sample.name
                        ) >= 0
                        assert expected_excerpt in citation_target.locator(
                            ".source-card"
                        ).inner_text(), "引用跳转目标没有对应的命中段落"
                        assert citation_target.evaluate(
                            "element => document.activeElement === element"
                        ), "点击引用后焦点没有到达对应来源"

                        with page.expect_response("**/api/answer-preview") as preview_info:
                            page.get_by_role(
                                "button", name="预览 Markdown 答案卡", exact=True
                            ).click()
                        preview_response = preview_info.value
                        assert preview_response.ok, preview_response.text()
                        preview_markdown = preview_response.json()["markdown"]
                        preview_content = page.locator(".answer-markdown-preview-content")
                        preview_content.wait_for(state="visible")
                        assert preview_content.text_content() == preview_markdown

                        page.locator("#question").fill("尚未提交的新问题，不应改变已有答案卡。")
                        with page.expect_response("**/api/answer-export") as export_info:
                            with page.expect_download(timeout=15_000) as download_info:
                                page.get_by_role(
                                    "button", name="下载 Markdown 答案卡", exact=True
                                ).click()
                        download = download_info.value
                        assert download.suggested_filename == "answer-note.md"
                        download.save_as(downloaded)
                        export_response = export_info.value
                        assert export_response.ok, export_response.text()
                        assert "attachment" in export_response.headers["content-disposition"]
                        downloaded_bytes = downloaded.read_bytes()
                        assert downloaded_bytes == export_response.body()
                        markdown = downloaded_bytes.decode("utf-8")
                        assert markdown == preview_markdown
                        plain_answer = re.sub(
                            r"\[(\d+)\]\(<https?://[^>]+>\)", r"[\1]", markdown
                        )
                        assert question in markdown and answer in plain_answer
                        assert "尚未提交的新问题" not in markdown
                        assert f"**知识库空间：** {collection}" in markdown
                        assert sample.name in markdown
                        assert expected_answer_fragment in markdown

                        source_entries = re.findall(
                            r"^\[(\d+)\] \[([^\]]+)\]\(<(https?://[^>]+)>\) — (.+)$",
                            markdown,
                            flags=re.MULTILINE,
                        )
                        source_entry = next(
                            (
                                entry
                                for entry in source_entries
                                if entry[1] == sample.name and entry[3] == expected_location
                            ),
                            None,
                        )
                        assert source_entry, "答案卡没有将资料位置链接到预期出处"
                        citation_number, source_title, source_url, location = source_entry
                        assert (
                            f"[{citation_number}] [{source_title}](<{source_url}>) — {location}\n\n"
                            f"> {expected_excerpt}"
                        ) in markdown, "答案卡摘录与对应出处不一致或未包含完整原文"
                        parsed_source_url = urlparse(source_url)
                        assert parsed_source_url.netloc == urlparse(base_url).netloc
                        assert parse_qs(parsed_source_url.query).get("collection") == [collection]

                        source_context = browser.new_context()
                        source_page = source_context.new_page()
                        monitor_page_errors(source_page, browser_errors)
                        source_page.goto(source_url, wait_until="domcontentloaded")
                        assert source_title in source_page.title()
                        assert source_page.locator(".source-location").inner_text() == expected_location
                        assert source_page.locator(".source-transcript pre").inner_text() == expected_excerpt

                        if verify_no_citations:
                            empty_collection = f"{collection} 无引用"
                            page.locator("#new-collection-name").fill(empty_collection)
                            page.locator('#create-collection-form button[type="submit"]').click()
                            page.wait_for_function(
                                "([selector, value]) => document.querySelector(selector).value === value",
                                arg=["#collection-select", empty_collection],
                            )
                            empty_question = "无引用验收：请说明未导入资料中的火星天气。"
                            page.locator("#question").fill(empty_question)
                            page.locator("#ask-button").click()
                            empty_answer_node = page.locator(".answer-text")
                            empty_answer_node.wait_for(state="visible", timeout=30_000)
                            empty_answer = empty_answer_node.inner_text()
                            empty_notice = "未检索到可引用的原文出处；此回答没有文档来源支持。"
                            assert empty_notice in page.locator("#answer-area").inner_text()
                            assert page.locator(".source-list").count() == 0

                            with page.expect_response("**/api/answer-preview") as empty_preview_info:
                                page.get_by_role(
                                    "button", name="预览 Markdown 答案卡", exact=True
                                ).click()
                            empty_preview_response = empty_preview_info.value
                            assert empty_preview_response.ok, empty_preview_response.text()
                            empty_preview_markdown = empty_preview_response.json()["markdown"]
                            empty_preview_content = page.locator(".answer-markdown-preview-content")
                            empty_preview_content.wait_for(state="visible")
                            assert empty_preview_content.text_content() == empty_preview_markdown
                            assert empty_question in empty_preview_markdown
                            assert empty_answer in empty_preview_markdown
                            assert "本条回答未附原文出处。" in empty_preview_markdown
                            assert sample.name not in empty_preview_markdown
                            assert not re.search(r"^\[\d+\]", empty_preview_markdown, re.MULTILINE)

                            empty_downloaded = work / "无引用答案卡.md"
                            with page.expect_response("**/api/answer-export") as empty_export_info:
                                with page.expect_download(timeout=15_000) as empty_download_info:
                                    page.get_by_role(
                                        "button", name="下载 Markdown 答案卡", exact=True
                                    ).click()
                            empty_download = empty_download_info.value
                            empty_download.save_as(empty_downloaded)
                            empty_export_response = empty_export_info.value
                            assert empty_export_response.ok, empty_export_response.text()
                            assert empty_downloaded.read_bytes() == empty_export_response.body()
                            assert empty_downloaded.read_text(encoding="utf-8") == empty_preview_markdown

                        assert not browser_errors, "浏览器出现错误或 HTTP 5xx：" + "; ".join(browser_errors)
                        source_context.close()
                        browser.close()
                    finally:
                        if browser.is_connected():
                            browser.close()

                stop_server(server)
                server = start_server(port, environment, log)
                wait_for_server(server, base_url, log_path)
                status_query = urlencode({"collection": collection})
                with urlopen(
                    f"{base_url}/api/status?{status_query}",
                    timeout=5,
                ) as response:
                    assert response.status == 200
                    status = json.load(response)
                assert status["collection"] == collection
                assert status["documents"] == 1
                assert status["passages"] >= 1
                assert downloaded.read_bytes() == downloaded_bytes
                assert downloaded.read_text(encoding="utf-8") == markdown
            finally:
                stop_server(server)

        print("已通过真实页面导入、问答、预览并下载 Markdown 答案卡。")
        print("已核对预览 API 与页面内容、下载文件及出处位置和完整摘录。")
        if verify_no_citations:
            print("已验证空资料集页面明确提示无引用，预览与下载 Markdown 内容一致。")
        print("已用同一数据库重启服务，并确认资料状态和下载内容保持一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
