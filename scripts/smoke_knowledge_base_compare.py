#!/usr/bin/env python3
"""通过真实网页导入两个知识库、比较回答并逐条打开原文。"""

from __future__ import annotations

import json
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

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".task-tmp" / "knowledge-base-compare-smoke"
QUESTION = "签收后多久可以退款？退款何时到账？"
POLICIES = {"项目甲": ("30 天", "5 个工作日"), "项目乙": ("7 天", "2 个工作日")}
EMPTY = "空白资料库"


def main() -> None:
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(WORK / "collection.sqlite3")
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        environment.pop(name, None)

    log_path = WORK / "server.log"
    with log_path.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "local_rag.cli", "serve", "--no-browser",
             "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(log_path.read_text(encoding="utf-8"))
                try:
                    with urlopen(f"{base_url}/api/status", timeout=2):
                        break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("工作台在 30 秒内未启动")

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": 1440, "height": 1000})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base_url, wait_until="domcontentloaded")
                expect(page.locator("#collection-select")).to_be_enabled()

                for name in (*POLICIES, EMPTY):
                    page.locator("#new-collection-name").fill(name)
                    page.locator('#create-collection-form button[type="submit"]').click()
                    expect(page.locator("#collection-select")).to_have_value(name)
                    expect(page.locator('#create-collection-form button')).to_be_enabled()
                    if name in POLICIES:
                        page.locator("#folder-path").fill(str(ROOT / "examples" / "collections" / name))
                        page.locator("#import-button").click()
                        expect(page.locator("#import-feedback")).to_contain_text("已添加 1 份文档", timeout=30_000)
                        expect(page.locator("#import-button")).to_be_enabled()

                page.locator("#show-knowledge-base-compare-view").click()
                expect(page.locator("#knowledge-base-compare-enabled")).to_be_checked()
                options = page.locator('#knowledge-base-compare-options input[type="checkbox"]')
                for option in options.all():
                    option.uncheck()
                for name in POLICIES:
                    page.locator(f'#knowledge-base-compare-options input[value="{name}"]').check()
                page.locator("#question").fill(QUESTION)
                with page.expect_response("**/api/knowledge-base-compare") as response_info:
                    page.locator("#ask-button").click()
                response = response_info.value
                assert response.ok, response.text()
                result = response.json()
                assert [item["collection"] for item in result["results"]] == list(POLICIES)
                cards = page.locator(".knowledge-base-answer-card")
                expect(cards).to_have_count(2)
                boxes = [card.bounding_box() for card in cards.all()]
                assert all(boxes) and boxes[1]["x"] > boxes[0]["x"] + 100, "桌面答案未并排展示"
                assert abs(boxes[1]["y"] - boxes[0]["y"]) < 10, "桌面答案未处于同一行"

                opened = 0
                for item in result["results"]:
                    name = item["collection"]
                    card = page.locator(f'.knowledge-base-answer-card[data-collection="{name}"]')
                    text = card.locator(".answer-text").inner_text()
                    assert all(term in text for term in POLICIES[name]), text
                    other_name = next(other for other in POLICIES if other != name)
                    assert all(term not in text for term in POLICIES[other_name]), text
                    links = card.locator("a.source-card")
                    expect(links).to_have_count(len(item["sources"]))
                    assert links.count() > 0, f"{name}缺少来源链接"
                    for index, source in enumerate(item["sources"]):
                        assert source["collection"] == name
                        with page.expect_popup() as popup_info:
                            links.nth(index).click()
                        popup = popup_info.value
                        popup.wait_for_load_state("domcontentloaded")
                        assert parse_qs(urlparse(popup.url).query)["collection"] == [name]
                        expect(popup.locator(".source-location")).to_have_text(source["location"])
                        transcript = popup.locator(".source-transcript pre").inner_text()
                        assert all(term in transcript for term in POLICIES[name]), transcript
                        expect(popup.locator("#annotation-source-text")).to_have_attribute(
                            "data-passage-id", str(source["id"])
                        )
                        popup.get_by_role("link", name="← 返回资料工作台").click()
                        expect(popup.locator("#collection-select")).to_have_value(name)
                        popup.close()
                        opened += 1

                page.locator("#answer-area").screenshot(path=str(WORK / "双库并排回答.png"))
                page.locator(f'#knowledge-base-compare-options input[value="{EMPTY}"]').check()
                with page.expect_response("**/api/knowledge-base-compare") as response_info:
                    page.locator("#ask-button").click()
                empty_result = response_info.value.json()
                expect(cards).to_have_count(3)
                empty_card = page.locator(f'.knowledge-base-answer-card[data-collection="{EMPTY}"]')
                expect(empty_card.locator("a.source-card")).to_have_count(0)
                empty_answer = next(item for item in empty_result["results"] if item["collection"] == EMPTY)
                assert empty_answer["sources"] == []
                assert all(term not in empty_answer["answer"] for values in POLICIES.values() for term in values)
                page.locator("#answer-area").screenshot(path=str(WORK / "含空库的比较回答.png"))
                page.set_viewport_size({"width": 390, "height": 844})
                expect(cards.first).to_be_visible()
                page.locator("#answer-area").screenshot(path=str(WORK / "移动端比较回答.png"))

                page.locator("#knowledge-base-compare-enabled").uncheck()
                page.locator("#collection-select").select_option("项目甲")
                page.locator("#question").fill(QUESTION)
                with page.expect_response("**/api/ask") as response_info:
                    page.locator("#ask-button").click()
                assert response_info.value.ok
                expect(page.locator("#answer-area .answer-text")).to_contain_text("30 天")
                expect(cards).to_have_count(0)
                assert errors == [], errors
                browser.close()

                (WORK / "result.json").write_text(
                    json.dumps({"comparison": result, "with_empty": empty_result,
                                "opened_citations": opened}, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    print(f"已通过网页建库、导入、双库并排比较、空库与移动端展示、{opened} 条原文定位及单库回归。")
    print(f"验证记录与截图保存在 {WORK.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
