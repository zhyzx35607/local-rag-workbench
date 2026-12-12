"""通过真实浏览器验证术语表上传、编辑、来源跳转与导出流程。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "glossaries" / "检索与来源定位技术说明.md"
TERMS = ("RAG", "Chunking", "Embedding")
EDITED_EXPLANATION = "用户整理：此术语用于本地回溯检索证据的流程说明。"


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _wait_for_server(server: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    from urllib.error import URLError
    from urllib.request import urlopen

    for _ in range(300):
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"工作台启动失败；服务日志：{log[-4000:] or '无输出'}")
        try:
            with urlopen(base_url, timeout=2) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError):
            time.sleep(0.1)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"等待工作台启动超时；服务日志：{log[-4000:] or '无输出'}")


def _entry(page, term: str):
    for article in page.locator(".glossary-entry").all():
        if article.locator(".glossary-entry-title strong").inner_text() == term:
            return article
    raise AssertionError(f"页面中没有找到词条：{term}")


def main() -> int:
    if not SAMPLE.is_file():
        raise FileNotFoundError(f"找不到原创样例资料：{SAMPLE}")

    with tempfile.TemporaryDirectory(
        prefix="glossary-browser-", dir=os.environ.get("TMPDIR")
    ) as temporary:
        temp_path = Path(temporary)
        port = _port()
        base_url = f"http://127.0.0.1:{port}"
        server_log = temp_path / "uvicorn.log"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(temp_path / "collection.sqlite3")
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
            stdout=server_log.open("w", encoding="utf-8"),
            stderr=subprocess.STDOUT,
        )
        try:
            _wait_for_server(server, base_url, server_log)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                # Workspace polling keeps the network busy, so wait on page state directly.
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#page-title").wait_for(state="visible")
                page.locator("#import-button").wait_for(state="visible")

                # 通过界面上传仓库内的原创中英混合资料。
                page.locator("#upload-file").set_input_files(str(SAMPLE))
                page.locator("#import-button").click()
                page.locator("#import-feedback").wait_for(state="visible", timeout=60_000)
                feedback = page.locator("#import-feedback").inner_text()
                assert "已添加 1 份文档" in feedback, feedback

                page.locator("#show-glossaries-view").click()
                page.locator("#glossaries-view").wait_for(state="visible")
                document_checkbox = page.locator(
                    ".glossary-document-option input[type='checkbox']"
                )
                document_checkbox.wait_for(state="visible")
                assert page.locator(".glossary-document-option").count() == 1
                # Verify that extraction respects the explicit source selection.
                document_checkbox.uncheck()
                page.locator("#glossary-extract-button").click()
                assert "请先选择至少一份资料" in page.locator("#glossary-feedback").inner_text()
                document_checkbox.check()
                page.locator("#glossary-extract-button").click()
                page.locator(".glossary-candidate").first.wait_for(state="visible")
                for term in TERMS:
                    # 以 DOM 中保存的完整术语精确匹配，避免命中复合术语。
                    candidate = page.locator(
                        f'.glossary-candidate[data-term="{term}"]'
                    )
                    assert candidate.count() == 1, f"没有抽取到候选术语：{term}"
                    assert "原文明确定义" in candidate.inner_text()
                    candidate.locator('input[type="checkbox"]').check()

                # 保留三个代表词条，实际保存到持久化数据库。
                for candidate in page.locator(".glossary-candidate").all():
                    if candidate.get_attribute("data-term") not in TERMS:
                        candidate.locator('input[type="checkbox"]').uncheck()
                page.locator("#glossary-new-title").fill("检索与来源定位术语表")
                page.locator("#glossary-create-button").click()
                for term in TERMS:
                    page.locator(".glossary-entry").filter(
                        has=page.locator(".glossary-entry-title strong", has_text=term)
                    ).first.wait_for(state="visible")
                assert page.locator(".glossary-entry").count() == len(TERMS)

                rag = _entry(page, "RAG")
                rag.locator('textarea[name="explanation"]').fill(EDITED_EXPLANATION)
                rag.get_by_role("button", name="保存修改").click()
                page.get_by_text("的修改已保存。", exact=False).wait_for(state="visible")

                # 刷新页面并重新打开术语表，确认用户解释确实已持久化。
                page.reload(wait_until="domcontentloaded")
                page.locator("#show-glossaries-view").click()
                page.locator("#glossary-select").wait_for(state="visible")
                page.wait_for_function(
                    """() => {
                        const terms = Array.from(
                            document.querySelectorAll('.glossary-entry-title strong'),
                            (element) => element.textContent.trim(),
                        );
                        return terms.length === 3 && ['RAG', 'Chunking', 'Embedding']
                            .every((term) => terms.includes(term));
                    }"""
                )
                reopened_rag = _entry(page, "RAG")
                assert reopened_rag.locator('textarea[name="explanation"]').input_value() == EDITED_EXPLANATION
                assert reopened_rag.locator(".glossary-entry-origin").get_attribute("data-origin") == "source"
                assert "原文明确定义" in reopened_rag.inner_text()
                assert "用户补充解释" in reopened_rag.inner_text()

                # 通过网页端手动新增两个重复 BM25，并核对补充来源标记。
                add_form = page.locator("#glossary-add-form")
                add_form.locator('input[name="term"]').fill("BM25")
                add_form.locator('input[name="aliases"]').fill("Okapi BM25")
                add_form.locator('textarea[name="explanation"]').fill(
                    "按词项统计与逆文档频率估计检索相关度的用户补充说明。"
                )
                add_form.get_by_role("button", name="新增词条").click()
                page.get_by_text("已新增词条", exact=False).wait_for(state="visible")
                page.wait_for_function(
                    "document.querySelectorAll('.glossary-entry').length === 4"
                )

                add_form.locator('input[name="term"]').fill("BM25")
                add_form.locator('input[name="aliases"]').fill("Alternative BM25")
                add_form.locator('textarea[name="explanation"]').fill(
                    "这是第二条重复 BM25 的用户补充解释。"
                )
                add_form.get_by_role("button", name="新增词条").click()
                page.get_by_text("已新增词条", exact=False).wait_for(state="visible")
                page.wait_for_function(
                    "document.querySelectorAll('.glossary-entry').length === 5"
                )

                search = page.locator("#glossary-search")
                search.fill("BM25")
                page.wait_for_function(
                    "document.querySelectorAll('.glossary-entry').length === 2"
                )
                duplicate_entries = page.locator(".glossary-entry")
                for index in range(2):
                    duplicate = duplicate_entries.nth(index)
                    assert duplicate.locator(".glossary-entry-title strong").inner_text() == "BM25"
                    assert duplicate.locator(".glossary-entry-origin").get_attribute("data-origin") == "supplement"
                    assert "原文未明确定义" in duplicate.inner_text()
                    assert "用户补充解释" in duplicate.inner_text()
                    assert duplicate.locator(".glossary-source-link").count() == 0

                duplicate_entries.nth(0).locator(".glossary-entry-select").check()
                duplicate_entries.nth(1).locator(".glossary-entry-select").check()
                page.locator(".glossary-merge-button").click()
                page.get_by_text("已合并所选词条", exact=False).wait_for(state="visible")
                page.wait_for_function(
                    "document.querySelectorAll('.glossary-entry').length === 1"
                )
                merged_bm25 = page.locator(".glossary-entry").first
                merged_aliases = merged_bm25.locator('input[name="aliases"]').input_value()
                assert "Alternative BM25" in merged_aliases
                assert "Okapi BM25" in merged_aliases

                # 搜索合并后带入的别名，确认搜索结果仍指向保留词条。
                search.fill("Alternative BM25")
                page.wait_for_function(
                    "document.querySelectorAll('.glossary-entry').length === 1"
                )
                assert page.locator(".glossary-entry-title strong").inner_text() == "BM25"
                search.fill("")
                page.wait_for_function(
                    "document.querySelectorAll('.glossary-entry').length === 4"
                )

                # 点击三个词条的网页来源，在新标签中逐一核对标题、位置和原文摘句。
                page_snapshots: dict[str, tuple[str, str, str, str]] = {}
                for term in TERMS:
                    article = _entry(page, term)
                    excerpt = article.locator(".glossary-entry-excerpt").inner_text()
                    source_link = article.locator(".glossary-source-link").first
                    link_label = source_link.locator("strong").inner_text()
                    expected_title, expected_location = link_label.split(" · ", 1)
                    with context.expect_page() as opened:
                        source_link.click()
                    source_page = opened.value
                    source_page.wait_for_load_state("domcontentloaded")
                    assert source_page.locator("h1").inner_text() == expected_title
                    location = source_page.locator(".source-location").inner_text()
                    original = source_page.locator(".source-transcript pre").inner_text()
                    assert expected_location in location, (expected_location, location)
                    assert excerpt in original, f"{term} 摘句未出现在来源原文中"
                    page_snapshots[term] = (excerpt, expected_title, expected_location, location)
                    source_page.close()

                # 真实点击两种导出按钮，并与当前页面内容及来源字段对照。
                with page.expect_download() as markdown_event:
                    page.locator("#glossary-export-markdown").click()
                markdown_download = markdown_event.value
                markdown_path = temp_path / "glossary.md"
                markdown_download.save_as(markdown_path)
                markdown = markdown_path.read_text(encoding="utf-8")

                with page.expect_download() as csv_event:
                    page.locator("#glossary-export-csv").click()
                csv_download = csv_event.value
                csv_path = temp_path / "glossary.csv"
                csv_download.save_as(csv_path)
                csv_text = csv_path.read_text(encoding="utf-8-sig")

                assert EDITED_EXPLANATION in markdown and EDITED_EXPLANATION in csv_text
                for term, (excerpt, title, expected_location, _location) in page_snapshots.items():
                    assert f"## {term}" in markdown
                    assert excerpt in markdown and excerpt in csv_text
                    assert title in markdown and title in csv_text
                    assert expected_location in markdown and expected_location in csv_text
                    assert _entry(page, term).locator(".glossary-entry-excerpt").inner_text() == excerpt
                assert "用户补充" in markdown
                assert "用户整理" in csv_text

                browser.close()

        except PlaywrightTimeoutError as error:
            raise RuntimeError("浏览器冒烟流程等待页面状态超时") from error
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    print("术语表浏览器冒烟通过：上传、资料选择、候选勾选、解释编辑与来源区分、手动新增、搜索、重复词条合并、来源跳转及 Markdown/CSV 导出均已核对。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
