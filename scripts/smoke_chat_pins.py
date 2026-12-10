#!/usr/bin/env python3
"""通过真实浏览器验证知识库问答收藏、回看和来源定位。"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
WORK = ROOT / ".tmp" / "chat-pins-smoke"
COLLECTION = "问答收藏冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
EXPECTED_EXCERPT = "未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。"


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
                try:
                    page = browser.new_page()
                    page.goto(base_url, wait_until="domcontentloaded")
                    page.locator("#ask-form").wait_for(state="visible")

                    # 通过工作台的真实上传入口建立本地知识库并导入样例文档。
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

                    # 发起真实检索问答，并将回答加入首页收藏区。
                    page.locator("#question").fill(QUESTION)
                    page.locator("#ask-button").click()
                    page.locator(".answer-text").wait_for(state="visible", timeout=30_000)
                    answer = page.locator(".answer-text").inner_text()
                    assert "30 天内可申请退款" in answer, f"回答未使用预期原文：{answer}"
                    pin_toggle = page.locator("#chat-pin-toggle-button")
                    pin_toggle.click()
                    pin_toggle.filter(has_text="取消收藏").wait_for()

                    home_pins = page.locator("#chat-pins-home-list")
                    card = home_pins.locator(".chat-pin-card").filter(has_text=QUESTION)
                    card.wait_for(state="visible")

                    # 首页收藏项可打开完整回答和引用，引用继续定位到原文位置。
                    card.locator(".chat-pin-open-button").click()
                    opened_answer = page.locator("#chat-pin-open-answer")
                    opened_answer.wait_for(state="visible")
                    assert answer in opened_answer.inner_text()
                    source_link = opened_answer.locator(".chat-pin-source-link").first
                    source_url = source_link.get_attribute("href")
                    assert source_url, "收藏回答没有来源链接"
                    source_link.click()
                    page.wait_for_url("**/source/**")
                    assert SAMPLE.name in page.title()
                    assert page.locator(".source-transcript pre").inner_text() == EXPECTED_EXCERPT
                    location = page.locator(".source-location")
                    location.wait_for(state="visible")
                    location_text = location.inner_text()
                    assert "申请期限" in location_text or "段" in location_text, location_text
                    assert parse_qs(urlparse(page.url).query).get("collection") == [COLLECTION]

                    # 返回原回答后取消收藏，核实原回答仍然存在且首页收藏已清空。
                    page.go_back(wait_until="domcontentloaded")
                    if not opened_answer.is_visible():
                        card = home_pins.locator(".chat-pin-card").filter(has_text=QUESTION)
                        card.wait_for(state="visible")
                        card.locator(".chat-pin-open-button").click()
                    opened_answer.wait_for(state="visible")
                    assert answer in opened_answer.inner_text()
                    pin_toggle.click()
                    pin_toggle.filter(has_text="收藏问答").wait_for()
                    assert home_pins.locator(".chat-pin-card").count() == 0
                    assert answer in opened_answer.inner_text()
                finally:
                    browser.close()
        finally:
            stop_server(server)

    print("已通过真实页面完成提问、收藏、打开回答、来源定位和取消收藏。")
    print(f"来源文档：{SAMPLE.name}；位置：{location_text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
