#!/usr/bin/env python3
"""通过真实浏览器上传并标记示例文档，验证问答标签范围。"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / ".task-tmp"
RECORD = ROOT / "examples" / "document_tags" / "冒烟记录.md"
QUESTION = "签收后多久可以退款？退款何时到账？"
DOCUMENTS = (
    ("项目甲", "项目甲退款规则.md", ROOT / "examples/collections/项目甲/退款规则.md"),
    ("项目乙", "项目乙退款规则.md", ROOT / "examples/collections/项目乙/退款规则.md"),
)
POLICIES = {
    "项目甲": ("30 天", "5 个工作日"),
    "项目乙": ("7 天", "2 个工作日"),
}


def wait_for_server(server: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    port = int(base_url.rsplit(":", 1)[1])
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(log_path.read_text(encoding="utf-8"))
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(
        "工作台在 120 秒内未启动\n" + log_path.read_text(encoding="utf-8")
    )


def main() -> None:
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="document-tags-smoke-", dir=TEMP_ROOT))
    server: subprocess.Popen[bytes] | None = None
    results: list[dict[str, object]] = []
    try:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "knowledge.sqlite3")
        environment["PYTHONUNBUFFERED"] = "1"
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

        log_path = work / "server.log"
        with log_path.open("w", encoding="utf-8") as log:
            server = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "local_rag.cli",
                    "serve",
                    "--no-browser",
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
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(headless=True)
                    page = browser.new_page(viewport={"width": 1440, "height": 1000})
                    page_errors: list[str] = []
                    page.on("pageerror", lambda error: page_errors.append(str(error)))
                    page.goto(base_url, wait_until="domcontentloaded")
                    expect(page.locator("#collection-select")).to_be_enabled()

                    for tag, filename, sample in DOCUMENTS:
                        page.locator("#upload-file").set_input_files(
                            {
                                "name": filename,
                                "mimeType": "text/markdown",
                                "buffer": sample.read_bytes(),
                            }
                        )
                        page.locator("#import-button").click()
                        expect(page.locator("#import-feedback")).to_contain_text(
                            "已添加 1 份文档", timeout=30_000
                        )
                        expect(page.locator("#import-button")).to_be_enabled()
                        row = page.locator(".document-row").filter(has_text=filename)
                        expect(row).to_have_count(1)
                        row.locator(".document-tag-input").fill(tag)
                        row.locator(".document-tag-add").click()
                        expect(row.locator(".document-tag-chip")).to_contain_text(
                            tag, timeout=10_000
                        )

                    documents_response = page.request.get(f"{base_url}/api/documents")
                    assert documents_response.ok, documents_response.text()
                    documents = documents_response.json()["documents"]
                    stored_tags_by_title = {
                        document["title"]: document["tags"] for document in documents
                    }
                    expected_tags_by_title = {
                        filename: [tag] for tag, filename, _ in DOCUMENTS
                    }
                    assert stored_tags_by_title == expected_tags_by_title

                    for tags, matching_tags in (
                        (["项目甲"], ["项目甲"]),
                        (["项目乙"], ["项目乙"]),
                        (["项目甲", "项目乙"], ["项目甲", "项目乙"]),
                    ):
                        selected = page.locator(
                            '#filter-document-tags input[name="document-tag"]:checked'
                        )
                        for checkbox in selected.all():
                            checkbox.uncheck()
                        for tag in tags:
                            page.locator(
                                f'#filter-document-tags input[name="document-tag"][value="{tag}"]'
                            ).check()
                        page.locator("#question").fill(QUESTION)
                        with page.expect_response(
                            lambda response: response.url.endswith("/api/ask")
                            and response.request.method == "POST"
                        ) as response_info:
                            page.locator("#ask-button").click()
                        response = response_info.value
                        assert response.ok, response.text()
                        result = response.json()
                        assert result["mode"] == "extractive", result["mode"]
                        assert response.request.post_data_json["document_tags"] == tags

                        expected_titles = {
                            filename
                            for tag, filename, _ in DOCUMENTS
                            if tag in matching_tags
                        }
                        sources = result["sources"]
                        cited_titles = {source["title"] for source in sources}
                        assert sources, f"筛选 {tags} 后没有引用"
                        assert cited_titles == expected_titles, {
                            "tags": tags,
                            "expected_titles": expected_titles,
                            "cited_titles": cited_titles,
                        }
                        for tag, terms in POLICIES.items():
                            if tag in matching_tags:
                                assert all(term in result["answer"] for term in terms)
                            else:
                                assert all(term not in result["answer"] for term in terms)

                        cards = page.locator("#answer-area .source-card")
                        expect(cards).to_have_count(len(sources))
                        ui_titles = {
                            card.locator(".result-document").inner_text()
                            for card in cards.all()
                        }
                        assert ui_titles == expected_titles, ui_titles
                        results.append(
                            {
                                "tags": tags,
                                "answer": result["answer"],
                                "sources": sources,
                            }
                        )

                    assert page_errors == [], page_errors
                    browser.close()
            finally:
                if server.poll() is None:
                    server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

        RECORD.parent.mkdir(parents=True, exist_ok=True)
        RECORD.write_text(render_record(results), encoding="utf-8")
    finally:
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
        shutil.rmtree(work, ignore_errors=True)
        try:
            TEMP_ROOT.rmdir()
        except OSError:
            pass

    print(f"已通过真实网页导入、标签编辑、单标签及双标签筛选问答。记录写入 {RECORD.relative_to(ROOT)}")


def render_record(results: list[dict[str, object]]) -> str:
    entries = []
    for result in results:
        tags = result["tags"]
        answer = result["answer"]
        sources = result["sources"]
        source_lines = [
            "- {}，位置 {}，摘录：{}".format(
                source["title"], source["location"], source["excerpt"]
            )
            for source in sources
        ]
        entries.append(
            "## 标签筛选 {}\n\n实际回答：{}\n\n实际引用：\n{}".format(
                "、".join(tags), answer, "\n".join(source_lines)
            )
        )
    return (
        "# 文档标签问答浏览器冒烟记录\n\n"
        f"日期：{date.today().isoformat()}\n\n"
        "执行命令：uv run python scripts/smoke_document_tags.py。\n\n"
        "Chromium 通过工作台网页上传两份仓库示例 Markdown，并分别设置“项目甲”“项目乙”标签。"
        f"问题为“{QUESTION}”。测试运行在隔离 SQLite 数据库中，未配置外部模型服务，使用本地提取式回答。\n\n"
        + "\n\n".join(entries)
        + "\n\n单标签回答分别只引用对应文档，多标签回答引用两个文档。脚本同时核对网页提交的标签、API 返回的文档标题、页面展示的来源标题和区别性退款期限；临时数据库、锁及运行日志在脚本结束时清理。\n"
    )


if __name__ == "__main__":
    main()
