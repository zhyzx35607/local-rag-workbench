#!/usr/bin/env python3
"""通过真实浏览器验证问答收藏、重启后搜索、原文回看和删除。"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
WORK = ROOT / ".tmp" / "answer-bookmarks-smoke"
COLLECTION = "问答收藏冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
EXPECTED_EXCERPT = "未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。"
TOPIC = "售后复习"
NOTE = "复习时确认申请期限和退货运费承担方。"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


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


def start_server(port: int, environment: dict[str, str], log) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "local_rag.web:create_app",
            "--factory", "--host", "127.0.0.1", "--port", str(port),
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


def main() -> int:
    if not SAMPLE.is_file():
        raise FileNotFoundError(f"找不到样例资料：{SAMPLE}")

    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    port = available_port()
    base_url = f"http://127.0.0.1:{port}"
    log_path = WORK / "uvicorn.log"
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(WORK / "collection.sqlite3")
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        environment.pop(name, None)

    with log_path.open("w", encoding="utf-8") as log:
        server = start_server(port, environment, log)
        try:
            wait_for_server(server, base_url, log_path)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#ask-form").wait_for(state="visible")

                # 使用真实空间选择器和上传界面导入仓库中的样例资料。
                page.locator("#new-collection-name").fill(COLLECTION)
                page.locator('#create-collection-form button[type="submit"]').click()
                page.wait_for_function(
                    "([selector, value]) => document.querySelector(selector).value === value",
                    arg=["#collection-select", COLLECTION],
                )
                page.locator("#upload-file").set_input_files(str(SAMPLE))
                page.locator("#import-button").click()
                page.locator("#import-feedback").wait_for(state="visible", timeout=60_000)
                feedback = page.locator("#import-feedback").inner_text()
                assert "已添加 1 份文档" in feedback, feedback

                # 实际向检索工作台提问，并收藏其回答和来源。
                page.locator("#question").fill(QUESTION)
                page.locator("#ask-button").click()
                page.locator(".answer-text").wait_for(state="visible", timeout=30_000)
                answer = page.locator(".answer-text").inner_text()
                assert "30 天内可申请退款" in answer, f"问答未使用预期原文：{answer}"
                with page.expect_response(
                    lambda response: response.url.endswith("/api/answer-bookmarks")
                    and response.request.method == "POST"
                ) as save_response:
                    page.locator(".answer-bookmark-button").click()
                saved_bookmark = save_response.value.json()["bookmark"]
                bookmark_id = saved_bookmark["id"]
                assert saved_bookmark["question"] == QUESTION
                assert saved_bookmark["answer"] == answer
                assert saved_bookmark["collection"] == COLLECTION
                assert saved_bookmark["sources"][0]["excerpt"] == EXPECTED_EXCERPT
                assert saved_bookmark["created_at"]
                saved_button = page.locator(".answer-bookmark-button").filter(has_text="已收藏为笔记")
                saved_button.wait_for()
                assert saved_button.is_disabled(), "已收藏的回答仍可重复点击收藏"

                # 从保存反馈直接打开对应回答，再整理主题和个人笔记。
                page.get_by_role("button", name="查看笔记", exact=True).click()
                card = page.locator(".answer-bookmark-card").filter(has_text=QUESTION)
                card.wait_for(state="visible")
                card.locator(".answer-bookmark-detail").wait_for(state="visible")
                assert answer in card.locator(".answer-bookmark-answer").inner_text()
                source_link = card.locator(".answer-bookmark-sources a").first
                source_url = source_link.evaluate("link => link.href")
                assert source_url
                assert parse_qs(urlparse(source_url).query).get("collection") == [COLLECTION]
                card.get_by_role("button", name="编辑", exact=True).click()
                topic_input = card.locator('input[type="text"]')
                topic_input.fill(TOPIC)
                card.locator("textarea").fill(NOTE)
                card.get_by_role("button", name="保存修改").click()
                page.get_by_text("笔记已更新", exact=True).wait_for()
                page.locator("#answer-bookmarks-topic-filter").select_option(TOPIC)
                card = page.locator(".answer-bookmark-card").filter(has_text=QUESTION)
                card.wait_for(state="visible")
                if not card.locator(".answer-bookmark-detail").is_visible():
                    card.get_by_role("button", name="打开回答", exact=True).click()
                assert card.locator("textarea").input_value() == NOTE
                assert card.locator(".answer-bookmark-answer").inner_text() == answer

                metadata = card.locator(".answer-bookmark-meta").inner_text()
                assert COLLECTION in metadata and "收藏时间：" in metadata

                # 停止进程并用同一数据库重新启动，使用新浏览器会话核对持久化。
                context.close()
                stop_server(server)
                server = start_server(port, environment, log)
                wait_for_server(server, base_url, log_path)
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                page.goto(f"{base_url}/?collection={quote(COLLECTION)}", wait_until="domcontentloaded")
                page.locator("#show-answer-bookmarks-view").click()
                restored_response = page.request.get(
                    f"{base_url}/api/answer-bookmarks/{bookmark_id}",
                    params={"collection": COLLECTION},
                )
                assert restored_response.ok, (
                    f"重启后无法读取收藏笔记：HTTP {restored_response.status}"
                )
                restored_bookmark = restored_response.json()["bookmark"]
                for field in ("question", "answer", "sources", "collection", "created_at"):
                    assert restored_bookmark[field] == saved_bookmark[field], (
                        f"重启后问答笔记字段未保留：{field}"
                    )
                search = page.locator("#answer-bookmarks-search")
                search.fill("不存在的收藏关键词")
                page.get_by_text("没有找到匹配的问答笔记", exact=True).wait_for()
                search.fill("多少天内可以申请")
                card = page.locator(".answer-bookmark-card").filter(has_text=QUESTION)
                card.wait_for(state="visible")
                assert search.input_value() == "多少天内可以申请"
                search.fill("不存在的收藏关键词")
                page.get_by_text("没有找到匹配的问答笔记", exact=True).wait_for()
                search.fill("退款")
                card = page.locator(".answer-bookmark-card").filter(has_text=QUESTION)
                card.wait_for(state="visible")
                assert not card.locator(".answer-bookmark-detail").is_visible()
                card.get_by_role("button", name="打开回答", exact=True).click()
                card.locator(".answer-bookmark-detail").wait_for(state="visible")
                assert card.locator(".answer-bookmark-answer").inner_text() == answer
                assert card.locator(".answer-bookmark-note").inner_text() == NOTE
                assert card.locator(".answer-bookmark-meta").inner_text() == metadata

                # 深链接可在新会话中定位并展开指定笔记。
                context.close()
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                page.goto(
                    f"{base_url}/?view=answer-bookmarks&collection={quote(COLLECTION)}"
                    f"&query={quote('退款')}&bookmark={bookmark_id}",
                    wait_until="domcontentloaded",
                )
                search = page.locator("#answer-bookmarks-search")
                search.wait_for(state="visible")
                assert search.input_value() == "退款"
                card = page.locator(".answer-bookmark-card").filter(has_text=QUESTION)
                card.wait_for(state="visible")
                card.locator(".answer-bookmark-detail").wait_for(state="visible")
                assert card.locator(".answer-bookmark-answer").inner_text() == answer

                # 搜索结果中的引用仍能打开真实资料的对应段落。
                with page.expect_popup() as source_popup:
                    card.locator(".answer-bookmark-sources a").first.click()
                source_page = source_popup.value
                source_page.wait_for_url("**/source/**")
                assert SAMPLE.name in source_page.title()
                assert source_page.locator(".source-transcript pre").inner_text() == EXPECTED_EXCERPT
                assert source_page.locator(".source-location").is_visible()
                assert parse_qs(urlparse(source_page.url).query).get("collection") == [COLLECTION]
                source_page.close()
                assert search.input_value() == "退款"
                assert card.locator(".answer-bookmark-detail").is_visible()

                # 导出保存的回答，确认笔记内容和可返回原文的链接。
                with page.expect_download(timeout=15_000) as download_info:
                    card.get_by_role("button", name="导出 Markdown", exact=True).click()
                downloaded = WORK / "收藏笔记.md"
                download = download_info.value
                download.save_as(downloaded)
                markdown = downloaded.read_text(encoding="utf-8")
                assert f"**主题：** {TOPIC}" in markdown
                assert QUESTION in markdown and answer in markdown
                assert NOTE in markdown and SAMPLE.name in markdown
                assert EXPECTED_EXCERPT in markdown
                assert source_url in markdown, "Markdown 中没有可打开的知识库原文链接"
                exported_source_url = next(
                    line.split("](<", 1)[1].split(">)", 1)[0]
                    for line in markdown.splitlines()
                    if f"[{SAMPLE.name}](<" in line
                )
                assert urlparse(exported_source_url).fragment == "annotation-source-text", (
                    "Markdown 原文链接没有定位到引用片段"
                )
                assert COLLECTION in markdown

                card.get_by_role("button", name="删除", exact=True).click()
                page.get_by_text("笔记已删除", exact=True).wait_for()
                page.get_by_text("没有找到匹配的问答笔记", exact=True).wait_for()
                assert page.locator(".answer-bookmark-card").count() == 0

                browser.close()
        finally:
            stop_server(server)

    print(f"已通过真实页面完成提问、收藏、重启后搜索、笔记导出和删除：{downloaded}")
    print(f"已从收藏打开原文出处：{source_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
