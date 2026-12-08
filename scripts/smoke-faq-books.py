#!/usr/bin/env python3
"""Exercise real retrieval, editable FAQ books, exports, and browser navigation."""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from local_rag.answer import generation_config  # noqa: E402 — 直接运行脚本时先加入仓库路径


QUESTIONS = [
    "未使用商品可以在购买后多少天内申请全额退款？",
    "退款审核通过后需要几个工作日到账？",
]
SAMPLE_TEXT = """# 售后政策

未使用商品可在购买之日起三十日内申请全额退款。客服审核通过后，退款会在五个工作日内到账。

# 配送政策

标准配送服务通常需要四个工作日。偏远地区可能需要更长时间。
"""


def cli_command(arguments: list[str], environment: dict[str, str]) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "local_rag.cli", *arguments],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(f"命令执行失败：{result.stderr.strip()}")
    return result.stdout


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request(base_url: str, path: str, payload: dict | None = None, method: str | None = None):
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    outgoing = Request(urljoin(base_url, path), data=data, headers=headers, method=method)
    with urlopen(outgoing, timeout=120) as response:
        body = response.read().decode("utf-8")
        content_type = response.headers.get("Content-Type", "")
    return (json.loads(body) if "json" in content_type else body), content_type


def wait_for_server(base_url: str, server: subprocess.Popen) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"工作台退出，状态码为 {server.returncode}")
        try:
            request(base_url, "/api/status?collection=faq-smoke")
            return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    raise RuntimeError("工作台未能在 20 秒内启动")


def stop_server(server: subprocess.Popen) -> None:
    if server.poll() is not None:
        return
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def assert_answer(answer: dict, require_model: bool) -> None:
    if not answer.get("answer") or not answer.get("sources"):
        raise AssertionError(f"检索问答没有返回答案及原文引用：{answer}")
    if require_model and answer.get("mode") != "llm":
        raise AssertionError("已要求使用真实模型，但问答没有通过配置的模型服务生成")


def ask_api(base_url: str, question: str, require_model: bool) -> dict:
    answer, _ = request(base_url, "/api/ask", {"collection": "faq-smoke", "question": question})
    assert_answer(answer, require_model)
    return answer


def verify_api_flow(base_url: str, output_directory: Path, require_model: bool) -> Path:
    answers = [ask_api(base_url, question, require_model) for question in QUESTIONS]
    book, _ = request(base_url, "/api/faq-books", {
        "collection": "faq-smoke", "title": "售后服务手册",
    })
    book_id = book["id"]
    item_ids = []
    for question, answer in zip(QUESTIONS, answers):
        book, _ = request(base_url, f"/api/faq-books/{book_id}/items", {
            "collection": "faq-smoke", "question": question,
            "answer": answer["answer"], "sources": answer["sources"],
        })
        item_ids.append(book["items"][-1]["id"])

    edited_answer = f"{book['items'][0]['answer']}\n（已人工核对）"
    book, _ = request(base_url, f"/api/faq-books/{book_id}/items/{item_ids[0]}", {
        "collection": "faq-smoke", "question": QUESTIONS[0], "answer": edited_answer,
    }, method="PATCH")
    book, _ = request(base_url, f"/api/faq-books/{book_id}/order", {
        "collection": "faq-smoke", "item_ids": list(reversed(item_ids)),
    }, method="PUT")

    reopened, _ = request(base_url, f"/api/faq-books/{book_id}?collection=faq-smoke")
    if reopened["items"][0]["question"] != QUESTIONS[1]:
        raise AssertionError("手册调整顺序后没有按新顺序保存")
    if reopened["items"][1]["answer"] != edited_answer:
        raise AssertionError("手册编辑后的答案没有保存")
    citation = reopened["items"][1]["sources"][0]
    if citation["excerpt"] not in SAMPLE_TEXT or not citation["url"].startswith("/source/"):
        raise AssertionError("手册没有保留引用摘录或来源阅读器位置")
    source_page, content_type = request(base_url, citation["url"])
    if "text/html" not in content_type or citation["excerpt"] not in source_page:
        raise AssertionError("应用内来源链接没有打开对应原文")

    markdown, markdown_type = request(
        base_url, f"/api/faq-books/{book_id}/export?collection=faq-smoke&format=markdown"
    )
    if "text/markdown" not in markdown_type or citation["excerpt"] not in markdown:
        raise AssertionError("Markdown 导出没有包含原文摘录")
    html_request = Request(
        urljoin(base_url, f"/api/faq-books/{book_id}/export?collection=faq-smoke&format=html"),
        headers={"Accept": "text/html"},
    )
    with urlopen(html_request, timeout=10) as response:
        standalone = response.read().decode("utf-8")
    if '<html lang="zh-CN">' not in standalone or citation["excerpt"] not in standalone:
        raise AssertionError("HTML 导出没有包含离线阅读所需的引用摘录")
    markdown_path = output_directory / "售后服务手册.md"
    html_path = output_directory / "售后服务手册.html"
    markdown_path.write_text(markdown, encoding="utf-8")
    html_path.write_text(standalone, encoding="utf-8")
    return html_path


def verify_browser_flow(
    base_url: str,
    output_directory: Path,
    require_model: bool,
    server: subprocess.Popen,
) -> Path:
    try:
        from playwright.sync_api import expect, sync_playwright
    except ImportError as error:
        raise RuntimeError("浏览器冒烟需要 Playwright，可运行 `uv pip install playwright` 并安装 Chromium") from error

    markdown_path = output_directory / "售后服务手册.md"
    html_path = output_directory / "售后服务手册.html"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(accept_downloads=True)
        page.goto(base_url, wait_until="domcontentloaded")
        collection = page.locator("#collection-select")
        collection.locator('option[value="faq-smoke"]').wait_for(state="attached")
        collection.select_option("faq-smoke")

        for index, question in enumerate(QUESTIONS):
            page.locator("#question").fill(question)
            page.locator("#ask-form button[type=submit]").click()
            answer = page.locator(".answer-text")
            answer.wait_for(state="visible", timeout=120_000)
            if not answer.inner_text().strip():
                raise AssertionError("真实问答入口返回了空答案")
            if not page.locator(".source-card").count():
                raise AssertionError("真实问答入口没有显示来源原文")
            answer_mode = page.locator("#answer-area .answer-mode[data-mode]")
            if require_model and answer_mode.get_attribute("data-mode") != "llm":
                raise AssertionError("已要求使用真实模型，但问答没有通过配置的模型服务生成")
            add_button = page.get_by_role("button", name="加入手册")
            add_button.click()
            if index == 0:
                dialog = page.locator("#faq-book-add-dialog")
                dialog.wait_for(state="visible")
                page.locator("#faq-book-dialog-title-input").fill("售后服务手册")
                page.locator("#faq-book-dialog-create-form button[type=submit]").click()
            page.get_by_role("button", name="已加入手册").wait_for(state="visible", timeout=20_000)

        page.get_by_role("button", name="常见问题手册").click()
        entries = page.locator(".faq-book-entry")
        entries.nth(1).wait_for(state="visible")
        first_answer = entries.nth(0).locator('textarea[name="answer"]')
        edited_answer = f"{first_answer.input_value()}\n（已人工核对）"
        first_answer.fill(edited_answer)
        entries.nth(0).get_by_role("button", name="保存修改").click()
        page.get_by_text("已保存条目修改。", exact=True).wait_for()
        page.locator(".faq-book-entry").nth(1).get_by_role("button", name="上移").click()
        expect(page.locator('.faq-book-entry textarea[name="question"]').first).to_have_value(
            QUESTIONS[1], timeout=20_000
        )

        page.reload(wait_until="domcontentloaded")
        page.get_by_role("button", name="常见问题手册").click()
        page.locator(".faq-book-entry").nth(1).wait_for()
        expect(page.locator('.faq-book-entry textarea[name="answer"]').nth(1)).to_have_value(
            edited_answer, timeout=20_000
        )
        expect(page.locator('.faq-book-entry textarea[name="question"]').first).to_have_value(
            QUESTIONS[1], timeout=20_000
        )

        with page.expect_download() as markdown_download:
            page.locator("#faq-book-export-markdown").click()
        markdown_download.value.save_as(markdown_path)
        with page.expect_download() as html_download:
            page.locator("#faq-book-export-html").click()
        html_download.value.save_as(html_path)
        markdown = markdown_path.read_text(encoding="utf-8")
        standalone = html_path.read_text(encoding="utf-8")
        if "## 目录" not in markdown or "目录" not in standalone:
            raise AssertionError("导出文件没有包含手册目录")

        source_link = page.locator(".faq-book-entry").first.locator(".faq-book-source a").first
        excerpt = page.locator(".faq-book-entry").first.locator(".faq-book-source p").first.inner_text()
        with page.expect_popup() as source_popup:
            source_link.click()
        source_page = source_popup.value
        source_page.wait_for_load_state("domcontentloaded")
        source_text = source_page.locator(".source-transcript pre").inner_text()
        if excerpt not in source_text:
            raise AssertionError("手册来源链接未能定位到引用原文")

        stop_server(server)
        offline_page = browser.new_page()
        offline_page.goto(html_path.resolve().as_uri(), wait_until="domcontentloaded")
        if not offline_page.locator(".evidence blockquote").count():
            raise AssertionError("断开工作台后，离线 HTML 中没有可读的原文摘录")
        if excerpt not in offline_page.locator(".evidence blockquote").first.inner_text():
            raise AssertionError("离线 HTML 中的引用摘录与手册来源不一致")
        offline_page.close()
        source_page.close()
        browser.close()
    return html_path


def main() -> None:
    parser = argparse.ArgumentParser(description="验证真实问答、手册编辑、来源定位和导出")
    parser.add_argument("--require-configured-model", action="store_true", help="要求两次问答均由已配置模型服务生成")
    parser.add_argument("--require-browser", action="store_true", help="要求使用 Playwright 启动真实浏览器完成界面流程")
    parser.add_argument("--http-only", action="store_true", help="只运行真实问答 API 和手册 HTTP 流程")
    arguments = parser.parse_args()
    if arguments.require_browser and arguments.http_only:
        parser.error("--require-browser 与 --http-only 不能同时使用")
    model_configured = generation_config() is not None
    if arguments.require_configured_model and not model_configured:
        parser.error("此冒烟要求真实模型服务，请先配置 LOCAL_RAG_BASE_URL 和 LOCAL_RAG_MODEL")

    temporary_root = ROOT / ".tmp"
    temporary_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="faq-books-smoke-", dir=temporary_root) as temporary:
        work = Path(temporary)
        sample = work / "售后政策.md"
        sample.write_text(SAMPLE_TEXT, encoding="utf-8")
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
        cli_command(["collection", "create", "faq-smoke"], environment)
        cli_command(["collection", "add", "faq-smoke", str(sample)], environment)

        port = available_port()
        base_url = f"http://127.0.0.1:{port}/"
        server = subprocess.Popen(
            [
                sys.executable, "-m", "local_rag.cli", "serve", "--no-browser",
                "--host", "127.0.0.1", "--port", str(port),
            ],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            wait_for_server(base_url, server)
            if arguments.require_browser:
                html_path = verify_browser_flow(base_url, work, arguments.require_configured_model, server)
                mode = "真实浏览器"
            elif arguments.http_only:
                html_path = verify_api_flow(base_url, work, arguments.require_configured_model)
                mode = "HTTP 冒烟"
            else:
                try:
                    from playwright.sync_api import sync_playwright  # noqa: F401
                except ImportError:
                    html_path = verify_api_flow(base_url, work, arguments.require_configured_model)
                    mode = "HTTP 冒烟"
                else:
                    html_path = verify_browser_flow(base_url, work, arguments.require_configured_model, server)
                    mode = "真实浏览器"
            if server.poll() is None:
                stop_server(server)
            offline_html = html_path.read_text(encoding="utf-8")
            if "三十日" not in offline_html or "五个工作日" not in offline_html:
                raise AssertionError("导出的离线 HTML 缺少样例文档中的原文依据")
            answer_label = "配置模型生成" if arguments.require_configured_model else "真实检索"
            print(f"{mode}通过：两次{answer_label}问答、手册编辑与排序持久化、来源定位、Markdown 和离线 HTML 导出。")
        finally:
            stop_server(server)


if __name__ == "__main__":
    main()
