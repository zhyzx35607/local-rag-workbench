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
                    # 通过元素子节点边界选中真实原文，随后走阅读器的新增入口。
                    reader.locator("#annotation-source-text").evaluate(
                        """(element, quote) => {
                          const text = element.textContent;
                          const start = text.indexOf(quote);
                          if (start < 0) throw new Error('原文摘录中没有目标文字');
                          const selectionText = document.createElement('span');
                          selectionText.textContent = quote;
                          element.replaceChildren(
                            document.createTextNode(text.slice(0, start)),
                            selectionText,
                            document.createTextNode(text.slice(start + quote.length)),
                          );
                          const range = document.createRange();
                          range.setStart(selectionText, 0);
                          range.setEnd(selectionText, selectionText.childNodes.length);
                          const selection = window.getSelection();
                          selection.removeAllRanges();
                          selection.addRange(range);
                        }""",
                        QUOTE,
                    )
                    reader.locator("#annotation-add-selection").click()
                    reader.locator("textarea[name=annotation-note]").fill(NOTE)
                    reader.locator("#annotation-save").click()
                    expect(reader.locator(".annotation-item .annotation-note")).to_have_text(NOTE)
                    reader.locator(".annotation-edit").click()
                    reader.locator("textarea[name=annotation-note]").fill(EDITED_NOTE)
                    reader.locator("#annotation-save").click()
                    expect(reader.locator(".annotation-item .annotation-note")).to_have_text(EDITED_NOTE)

                    page.locator("#question").fill("What is the refund policy for 30 days of purchase?")
                    page.locator("#ask-button").click()
                    expect(page.locator(".source-card-annotations .annotation-note").first).to_have_text(EDITED_NOTE)
                    with context.expect_page() as cited:
                        page.locator(".source-card-annotations a.annotation-jump").first.click()
                    cited_reader = cited.value
                    expect(cited_reader.locator(".annotation-highlight")).to_have_text(QUOTE)
                    cited_reader.close()
                    page.locator("#show-annotations-view").click()
                    expect(page.locator("#annotation-browser .annotation-item")).to_have_count(1)
                    page.locator("#annotation-search").fill("不存在的批注词")
                    expect(page.locator("#annotation-browser .annotation-item")).to_have_count(0)
                    page.locator("#annotation-search").fill("保留收据")
                    expect(page.locator("#annotation-browser .annotation-item")).to_have_count(1)
                    document = context.request.get(f"{base_url}/api/documents").json()["documents"][0]
                    page.locator("#annotation-document-filter").select_option(str(document["id"]))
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
