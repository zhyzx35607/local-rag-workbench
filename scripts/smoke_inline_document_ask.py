#!/usr/bin/env python3
"""通过真实浏览器验证选段提问、追问、引用和原文选区恢复。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

from playwright.sync_api import Page, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
COLLECTION = "原文选段提问冒烟验证"
CASES = (
    {
        "search": "未拆封商品自购买之日起",
        "selection": "未拆封商品自购买之日起 30 天内可申请退款。",
        "question": "未拆封商品最晚可以在购买后多少天申请退款？",
        "expected": "30 天内可申请退款",
        "follow_up_question": "退货前需要保留什么？",
        "follow_up_expected": "退货前请保留订单号并联系客服",
    },
    {
        "search": "因质量问题退货",
        "selection": "因质量问题退货，由商家承担退货运费；其他退货由购买人承担运费。",
        "question": "因质量问题退货时，退货运费由谁承担？",
        "expected": "商家承担退货运费",
        "compare_enabled": True,
    },
)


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


def choose_text(page: Page, selection: str) -> None:
    selected = page.locator("#annotation-source-text").evaluate(
        """(root, wanted) => {
          const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
          const nodes = [];
          let full = '';
          while (walker.nextNode()) {
            const node = walker.currentNode;
            nodes.push({ node, start: full.length, end: full.length + node.textContent.length });
            full += node.textContent;
          }
          const start = full.indexOf(wanted);
          if (start < 0) throw new Error(`原文中找不到要选的片段：${wanted}`);
          const end = start + wanted.length;
          const startNode = nodes.find(item => start >= item.start && start <= item.end);
          const endNode = nodes.find(item => end >= item.start && end <= item.end);
          const range = document.createRange();
          range.setStart(startNode.node, start - startNode.start);
          range.setEnd(endNode.node, end - endNode.start);
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          return selection.toString();
        }""",
        selection,
    )
    assert selected == selection, f"浏览器实际选中文字不符：{selected!r}"
    page.locator("#source-inline-ask").wait_for(state="visible")
    assert page.locator("#source-inline-ask").is_enabled(), "选中文字后提问按钮没有启用"


def ask_about_selection(page: Page, base_url: str, case: dict[str, str]) -> None:
    page.locator("#search-query").fill(case["search"])
    page.locator("#search-button").click()
    result = page.locator("#search-results .result-card").filter(has_text=case["search"]).first
    result.wait_for(state="visible", timeout=30_000)
    with page.expect_popup() as popup_info:
        result.click()
    reader = popup_info.value
    reader.wait_for_load_state("domcontentloaded")
    source_text = reader.locator("#annotation-source-text")
    source_text.wait_for(state="visible")
    assert case["selection"] in source_text.inner_text(), "搜索引用没有打开包含选段的原文"
    passage_id = source_text.get_attribute("data-passage-id")
    assert passage_id

    handoff_urls: list[str] = []
    reader.on("request", lambda request: handoff_urls.append(request.url) if urlparse(request.url).path == "/" and "inline_ask=" in request.url else None)
    choose_text(reader, case["selection"])
    reader.locator("#source-inline-ask").click()
    reader.wait_for_function("window.location.pathname === '/'", timeout=10_000)
    assert handoff_urls, "原文没有通过一次性令牌发起提问跳转"
    handoff_query = parse_qs(urlparse(handoff_urls[-1]).query)
    assert "inline_ask" in handoff_query and "selected_text" not in handoff_query
    assert case["selection"] not in handoff_urls[-1], "选中文本不应直接暴露在跳转 URL 中"
    inline_quote = reader.locator(".inline-ask-quote")
    inline_quote.wait_for(state="visible")
    assert inline_quote.inner_text() == case["selection"]
    if case.get("compare_enabled"):
        reader.locator("#knowledge-base-compare-enabled").check()
        reader.locator("#ask-button").locator("span").filter(has_text="针对选中内容提问").wait_for(state="visible")
        assert reader.locator("#ask-button").inner_text().startswith("针对选中内容提问")
    reader.locator("#question").fill(case["question"])
    reader.locator("#ask-button").click()

    quote = reader.locator("#answer-area .answer-selection-quote")
    quote.wait_for(state="visible", timeout=30_000)
    assert quote.inner_text() == case["selection"]
    answer = reader.locator("#answer-area .answer-text")
    answer.wait_for(state="visible")
    answer_text = answer.inner_text()
    assert case["expected"] in answer_text, f"回答没有解释选中原文：{answer_text}"

    follow_up_question = case.get("follow_up_question")
    if follow_up_question:
        reader.locator("#answer-area .answer-selection-follow-up").click()
        reader.wait_for_function("document.activeElement === document.querySelector('#question')")
        reader.locator("#question").fill(follow_up_question)
        reader.locator("#ask-button").click()
        quote.wait_for(state="visible", timeout=30_000)
        assert quote.inner_text() == case["selection"]
        answer.wait_for(state="visible")
        answer_text = answer.inner_text()
        assert case["follow_up_expected"] in answer_text, f"追问没有结合文档上下文：{answer_text}"
        history = reader.locator("#answer-area .answer-follow-up-history")
        history.wait_for(state="visible")
        history.locator("summary").click()
        assert case["question"] in history.inner_text(), "追问没有保留前一轮问答"

    citation = reader.locator("#answer-area .source-card").first
    citation.wait_for(state="visible")
    citation_href = citation.get_attribute("href") or ""
    assert f"/source/{passage_id}" in citation_href, f"回答引用没有优先指向选中段落：{citation_href}"
    with reader.expect_popup() as citation_popup_info:
        citation.click()
    citation_reader = citation_popup_info.value
    citation_reader.wait_for_load_state("domcontentloaded")
    assert urlparse(citation_reader.url).path.startswith(f"/source/{passage_id}"), citation_reader.url
    citation_reader.locator("#annotation-source-text").wait_for(state="visible")
    assert case["selection"] in citation_reader.locator("#annotation-source-text").inner_text()
    citation_reader.close()

    back = reader.locator("#answer-area .answer-selection-back")
    assert back.is_visible(), "回答没有显示返回原文链接"
    back.click()
    reader.wait_for_url(f"**/source/{passage_id}**", timeout=10_000)
    source_url = urlparse(reader.url)
    assert source_url.fragment == "selection-highlight", reader.url
    source_query = parse_qs(source_url.query)
    assert "selection_start" in source_query and "selection_end" in source_query, reader.url
    original = reader.locator("#annotation-source-text")
    original.wait_for(state="visible")
    assert case["selection"] in original.inner_text()
    assert original.get_attribute("data-passage-id") == passage_id
    reader.locator("#selection-highlight").wait_for(state="visible")
    reader.wait_for_function(
        "wanted => window.getSelection()?.toString() === wanted",
        arg=case["selection"],
        timeout=10_000,
    )
    print(f"通过：{case['question']}；回答与追问含预期依据，引用、回跳和原生选区均指向片段 {passage_id}。")
    reader.close()


def main() -> int:
    if not SAMPLE.is_file():
        raise FileNotFoundError(f"找不到样例资料：{SAMPLE}")
    with tempfile.TemporaryDirectory(prefix="inline-document-ask-smoke-") as temporary_work:
        work = Path(temporary_work)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = work / "uvicorn.log"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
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
                    page = browser.new_page()
                    page.goto(base_url, wait_until="domcontentloaded")
                    page.locator("#ask-form").wait_for(state="visible")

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

                    for case in CASES:
                        ask_about_selection(page, base_url, case)
                    browser.close()
            finally:
                stop_server(server)

    print("已通过真实工作台导入资料，并完成两次原文选段提问、引用查看和原文回跳。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
