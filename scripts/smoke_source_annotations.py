"""通过真实 CLI 服务和浏览器验证原文批注、来源回看与重启恢复。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples/docs/refund-policy.md"
QUOTE = "30 days of purchase"
NOTE = "购买后核对退款期限"
EDITED_NOTE = "保留收据，并在购买后 30 天内申请退款"
OVERLAPPING_QUOTE = "days of purchase"
OVERLAPPING_NOTE = "关注退款期限的起算日期"


def select_quote(reader, quote: str) -> None:
    selected = reader.locator("#annotation-source-text").evaluate(
        """(element, quote) => {
          const start = element.textContent.indexOf(quote);
          if (start < 0) throw new Error('原文摘录中没有目标文字');
          const end = start + quote.length;
          const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
          const range = document.createRange();
          let offset = 0;
          let started = false;
          let textNode;
          while ((textNode = walker.nextNode())) {
            const next = offset + textNode.length;
            if (!started && start >= offset && start < next) {
              range.setStart(textNode, start - offset);
              started = true;
            }
            if (started && end <= next) {
              range.setEnd(textNode, end - offset);
              break;
            }
            offset = next;
          }
          const selection = window.getSelection();
          selection.removeAllRanges();
          selection.addRange(range);
          return selection.toString();
        }""",
        quote,
    )
    assert selected == quote


def highlighted_quote(reader, annotation_id: str) -> str:
    marks = reader.locator(f'.annotation-highlight[data-annotation-ids~="{annotation_id}"]')
    return "".join(marks.all_text_contents())


@contextmanager
def serve(environment: dict[str, str], port: int, log_path: Path):
    with log_path.open("a", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                sys.executable, "-m", "local_rag.cli", "serve", "--no-browser",
                "--host", "127.0.0.1", "--port", str(port),
            ],
            cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(log_path.read_text(encoding="utf-8"))
                try:
                    with urlopen(f"http://127.0.0.1:{port}/api/status", timeout=2):
                        break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                log = log_path.read_text(encoding="utf-8")
                raise RuntimeError(f"真实 CLI 服务启动超时\n{log}")
            yield
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


def main() -> None:
    expect.set_options(timeout=30_000)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(
        prefix="source-annotations-", dir=os.environ.get("TMPDIR")
    ) as temporary:
        runtime = Path(temporary)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(runtime / "collection.sqlite3")
        for key in (
            "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
        ):
            environment.pop(key, None)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            try:
                with serve(environment, port, runtime / "server.log"):
                    page.goto(base_url, wait_until="domcontentloaded")
                    page.locator("#upload-file").set_input_files(str(SAMPLE))
                    page.locator("#import-button").click()
                    expect(page.locator("#import-feedback")).to_contain_text("已添加 1 份文档")
                    with context.expect_page() as opened:
                        page.locator(".document-source-link").click()
                    reader = opened.value
                    reader.locator("#annotation-source-text").wait_for()
                    # 使用现有 DOM 文本节点建立选区，随后走阅读器的新增入口。
                    select_quote(reader, QUOTE)
                    reader.locator("#annotation-add-selection").click()
                    reader.locator("textarea[name=annotation-note]").fill(NOTE)
                    reader.locator("#annotation-save").click()
                    expect(reader.locator(".annotation-item .annotation-note")).to_have_text(NOTE)
                    assert reader.evaluate("window.getSelection().isCollapsed")
                    first_id = reader.locator(".annotation-item").get_attribute("data-annotation-id")
                    reader.evaluate("window.getSelection().removeAllRanges()")
                    reader.locator("#annotation-add-selection").click()
                    expect(reader.locator("#annotation-feedback")).to_contain_text("请先在原文摘录中选择")
                    expect(reader.locator(".annotation-editor")).to_be_hidden()
                    reader.locator(".annotation-edit").click()
                    reader.locator("textarea[name=annotation-note]").fill(EDITED_NOTE)
                    reader.locator("#annotation-save").click()
                    expect(reader.locator(".annotation-item .annotation-note")).to_have_text(EDITED_NOTE)

                    # 从选区回看链接进入后，改选已有高亮内的另一段创建重叠批注。
                    selection_url = reader.locator("#annotation-source-text").evaluate(
                        """(element, quote) => {
                          const start = element.textContent.indexOf(quote);
                          const url = new URL(window.location.href);
                          url.searchParams.set('selection_start', start);
                          url.searchParams.set('selection_end', start + quote.length);
                          url.hash = 'selection-highlight';
                          return url.href;
                        }""",
                        QUOTE,
                    )
                    reader.goto(selection_url, wait_until="domcontentloaded")
                    reader.wait_for_function(
                        "quote => window.getSelection().toString() === quote", arg=QUOTE
                    )
                    select_quote(reader, OVERLAPPING_QUOTE)
                    reader.locator("#annotation-add-selection").click()
                    expect(reader.locator("textarea[name=annotation-note]")).to_be_empty()
                    reader.locator("textarea[name=annotation-note]").fill(OVERLAPPING_NOTE)
                    reader.locator("#annotation-save").click()
                    expect(reader.locator(".annotation-item")).to_have_count(2)
                    first_item = reader.locator(f'.annotation-item[data-annotation-id="{first_id}"]')
                    expect(first_item.locator(".annotation-note")).to_have_text(EDITED_NOTE)
                    second_item = reader.locator(".annotation-item").filter(has_text=OVERLAPPING_NOTE)
                    expect(second_item.locator(".annotation-quote")).to_have_text(OVERLAPPING_QUOTE)
                    second_id = second_item.get_attribute("data-annotation-id")
                    assert first_id != second_id
                    assert highlighted_quote(reader, first_id) == QUOTE
                    assert highlighted_quote(reader, second_id) == OVERLAPPING_QUOTE
                    assert reader.evaluate("window.getSelection().isCollapsed")
                    assert "selection_start=" not in reader.url
                    assert "selection_end=" not in reader.url
                    expect(reader.locator("#selection-highlight")).to_have_count(0)
                    reader.locator("#annotation-add-selection").click()
                    expect(reader.locator("#annotation-feedback")).to_contain_text("请先在原文摘录中选择")
                    expect(reader.locator(".annotation-editor")).to_be_hidden()

                    page_count = len(context.pages)
                    for item, annotation_id in (
                        (first_item, first_id), (second_item, second_id), (first_item, first_id),
                    ):
                        href = item.locator(".annotation-jump").get_attribute("href")
                        item.locator(".annotation-jump").click()
                        expect(reader).to_have_url(f"{base_url}{href}")
                        expect(reader.locator(f'[id="annotation-{annotation_id}"]')).to_have_count(1)
                        assert len(context.pages) == page_count
                    reader.once("dialog", lambda dialog: dialog.accept())
                    second_item.locator(".annotation-delete").click()
                    expect(reader.locator(".annotation-item")).to_have_count(1)
                    assert highlighted_quote(reader, first_id) == QUOTE

                    page.locator("#question").fill("What is the refund policy for 30 days of purchase?")
                    page.locator("#ask-button").click()
                    expect(page.locator(".source-card-annotations .annotation-note").first).to_have_text(EDITED_NOTE)
                    with context.expect_page() as cited:
                        page.locator(".source-card-annotations a.annotation-jump").first.click()
                    cited_reader = cited.value
                    expect(cited_reader.locator(".annotation-highlight")).to_have_text(QUOTE)
                    cited_reader.close()
                    document = context.request.get(f"{base_url}/api/documents").json()["documents"][0]
                    page.locator(".source-annotations-browse").first.click()
                    expect(page.locator("#annotation-browser")).to_be_visible()
                    expect(page.locator("#annotation-document-filter")).to_have_value(str(document["id"]))
                    expect(page.locator("#annotation-browser .annotation-item")).to_have_count(1)
                    page.locator("#annotation-search").fill("不存在的批注词")
                    expect(page.locator("#annotation-browser .annotation-item")).to_have_count(0)
                    page.locator("#annotation-search").fill("保留收据")
                    expect(page.locator("#annotation-browser .annotation-item")).to_have_count(1)
                    reader.close()

                # 停止真实进程后使用同一 SQLite 文件重新启动。
                with serve(environment, port, runtime / "server.log"):
                    page.goto(base_url, wait_until="domcontentloaded")
                    page.locator("#show-annotations-view").click()
                    expect(page.locator("#annotation-browser .annotation-note")).to_have_text(EDITED_NOTE)
                    with context.expect_page() as reopened:
                        page.locator("#annotation-browser a.annotation-jump").click()
                    reader = reopened.value
                    expect(reader.locator(".annotation-highlight")).to_have_text(QUOTE)
                    assert "annotation=" in reader.url

                    # 移动后批注跟随资料进入目标空间，定位链接仍能打开。
                    created_collection = context.request.post(
                        f"{base_url}/api/collections", data={"name": "阅读归档"}
                    )
                    assert created_collection.ok, created_collection.text()
                    moved = context.request.post(
                        f"{base_url}/api/documents/move",
                        data={
                            "path": document["path"], "collection": "default",
                            "destination_collection": "阅读归档",
                        },
                    )
                    assert moved.ok, moved.text()
                    page.goto(f"{base_url}/?collection=阅读归档", wait_until="domcontentloaded")
                    page.locator("#show-annotations-view").click()
                    expect(page.locator("#annotation-browser .annotation-note")).to_have_text(EDITED_NOTE)
                    with context.expect_page() as moved_page:
                        page.locator("#annotation-browser a.annotation-jump").click()
                    moved_reader = moved_page.value
                    expect(moved_reader.locator(".annotation-highlight")).to_have_text(QUOTE)
                    moved_reader.on("dialog", lambda dialog: dialog.accept())
                    moved_reader.locator(".annotation-delete").click()
                    expect(moved_reader.locator(".annotation-item")).to_have_count(0)
                    page.reload(wait_until="domcontentloaded")
                    page.locator("#show-annotations-view").click()
                    expect(page.locator("#annotation-browser .annotation-item")).to_have_count(0)
            finally:
                browser.close()
    print("原文批注冒烟通过，已验证真实上传、选文新增、编辑删除、搜索筛选、问答来源、重启定位和跨资料集移动。")


if __name__ == "__main__":
    main()
