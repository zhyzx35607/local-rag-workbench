#!/usr/bin/env python3
"""启动真实工作台，验证限定资料检索、回答范围和引用跳转。"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples" / "question_source_filters"
COLLECTION = "限定资料提问冒烟验证"
QUESTION = "差旅住宿报销上限是多少？"
VERSIONS = (("2025", "500"), ("2024", "300"))


def request(url: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    with urlopen(Request(url, data=data, headers={"Content-Type": "application/json"}), timeout=120) as response:
        return json.load(response)


def select_document(page: Page, document: dict) -> None:
    page.locator("#question-source-search").fill("")
    for checkbox in page.locator("#question-source-options input").all():
        if checkbox.is_checked():
            checkbox.uncheck()
    page.locator("#question-source-search").fill(document["title"])
    page.locator(f'#question-source-options input[value="{document["id"]}"]').check()
    expect(page.locator("#question-source-summary")).to_contain_text("仅所选 1 份资料")
    expect(page.locator(".question-source-selected-list")).to_contain_text(document["title"])


def ask(page: Page, document: dict, amount: str | None, require_model: bool) -> None:
    select_document(page, document)
    page.locator("#question").fill(QUESTION)
    with page.expect_response("**/api/ask", timeout=120_000) as pending:
        page.locator("#ask-button").click()
    response = pending.value
    assert response.ok, response.text()
    answer = response.json()
    scope = answer["source_scope"]
    assert scope["mode"] == "selected" and scope["document_ids"] == [document["id"]], scope
    assert [item["title"] for item in scope["documents"]] == [document["title"]], scope
    expect(page.locator("#answer-area .answer-source-scope")).to_contain_text(document["title"])
    if amount is None:
        assert not answer["sources"] and scope["result_count"] == 0, answer
        assert scope["matched_document_ids"] == [], scope
        expect(page.locator(".answer-source-scope-matches")).to_contain_text("未找到相关内容")
        print("通过：无关资料范围返回零结果，没有混入差旅制度。")
        return
    assert not require_model or answer["mode"] == "llm", answer
    assert scope["matched_document_ids"] == [document["id"]] and scope["result_count"] > 0, scope
    assert answer["sources"] and all(item["title"] == document["title"] for item in answer["sources"]), answer
    assert any(amount in item["excerpt"] for item in answer["sources"]), answer
    assert amount in answer["answer"] and ("300" if amount == "500" else "500") not in answer["answer"], answer
    expect(page.locator("#answer-area .answer-text")).to_contain_text(amount)
    with page.expect_popup() as popup:
        page.locator("#answer-area .source-card").first.click()
    reader = popup.value
    reader.wait_for_load_state("domcontentloaded")
    assert urlparse(reader.url).path == f'/source/{answer["sources"][0]["id"]}', reader.url
    expect(reader.locator("#annotation-source-text")).to_contain_text(amount)
    reader.close()
    print(f"通过：{document['title']} 的检索片段、回答和引用原文均指向 {amount} 元，回答模式={answer['mode']}。")


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from local_rag.answer import generation_config
    from rag_workbench.cli_i18n import ChineseArgumentParser

    parser = ChineseArgumentParser(description="导入新旧制度，通过真实浏览器验证限定资料问答。")
    parser.add_argument("--retrieval-only", action="store_true", help="使用本地提取式回答验证检索与页面，跳过真实模型要求")
    args = parser.parse_args()
    config = generation_config()
    if not args.retrieval_only:
        if config is None:
            raise RuntimeError("请先配置 LOCAL_RAG_BASE_URL、LOCAL_RAG_MODEL 和密钥，或使用 --retrieval-only。")
        interface = "Ollama 原生" if config.ollama_native else "OpenAI 兼容"
        print(f"真实模型配置：模型={config.model}，接口={interface}，密钥={'已配置' if config.api_key else '未配置'}。")
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".question-source-smoke-") as temporary:
        work = Path(temporary)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "workbench.sqlite3")
        if args.retrieval_only:
            for name in ("LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY"):
                environment.pop(name, None)
        with (work / "uvicorn.log").open("w", encoding="utf-8") as log:
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "local_rag.web:create_app", "--factory", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                for _ in range(300):
                    if server.poll() is not None:
                        raise RuntimeError((work / "uvicorn.log").read_text(encoding="utf-8"))
                    try:
                        request(f"{base}/api/status")
                        break
                    except (OSError, URLError, TimeoutError):
                        time.sleep(0.1)
                else:
                    raise RuntimeError("等待工作台启动超时。")
                request(f"{base}/api/collections", {"name": COLLECTION})
                imported = request(f"{base}/api/import", {"path": str(SAMPLES), "collection": COLLECTION})
                assert not imported.get("errors"), imported
                query = urlencode({"collection": COLLECTION})
                documents = request(f"{base}/api/documents?{query}")["documents"]
                by_title = {document["title"]: document for document in documents}
                assert len(documents) == 3, documents
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(headless=True)
                    page = browser.new_page()
                    page.goto(base, wait_until="domcontentloaded")
                    page.locator("#collection-select").select_option(label=COLLECTION)
                    expect(page.locator("#question-source-options input")).to_have_count(3, timeout=30_000)
                    for year, amount in VERSIONS:
                        document = by_title[f"差旅报销制度_{year}版.md"]
                        query = urlencode({"q": "住宿报销上限", "collection": COLLECTION, "document_ids": document["id"]})
                        result = request(f"{base}/api/search?{query}")
                        assert result["results"] and all(item["title"] == document["title"] for item in result["results"]), result
                        assert any(amount in item["excerpt"] for item in result["results"]), result
                        scope = result["source_scope"]
                        assert scope["mode"] == "selected" and scope["document_ids"] == [document["id"]], scope
                        assert [item["title"] for item in scope["documents"]] == [document["title"]], scope
                        assert scope["matched_document_ids"] == [document["id"]], scope
                        assert scope["result_count"] == len(result["results"]), scope
                        ask(page, document, amount, not args.retrieval_only)
                    unrelated = by_title["会议室使用须知.md"]
                    query = urlencode({"q": "住宿报销上限", "collection": COLLECTION, "document_ids": unrelated["id"]})
                    unrelated_search = request(f"{base}/api/search?{query}")
                    assert not unrelated_search["results"] and unrelated_search["source_scope"]["result_count"] == 0
                    assert unrelated_search["source_scope"]["matched_document_ids"] == []
                    ask(page, unrelated, None, False)
                    empty = request(f"{base}/api/ask", {"collection": COLLECTION, "question": QUESTION, "document_ids": []})
                    assert not empty["sources"] and empty["source_scope"]["document_ids"] == [], empty
                    assert empty["source_scope"]["mode"] == "selected", empty
                    assert empty["source_scope"]["documents"] == [] and empty["source_scope"]["matched_document_ids"] == [], empty
                    assert empty["source_scope"]["document_count"] == 0 and empty["source_scope"]["result_count"] == 0, empty
                    select_document(page, by_title["差旅报销制度_2025版.md"])
                    page.locator("#question-source-search").fill("2024")
                    page.locator(f'#question-source-options input[value="{by_title["差旅报销制度_2024版.md"]["id"]}"]').check()
                    expect(page.locator("#question-source-summary")).to_contain_text("仅所选 2 份资料")
                    page.locator("#question-source-search").fill("会议室")
                    expect(page.locator(".question-source-selected-list button")).to_have_count(2)
                    page.locator("#question-source-restore").click()
                    expect(page.locator("#question-source-summary")).to_contain_text("整个知识库")
                    assert page.evaluate("window.questionSourceFilters.documentIds()") is None
                    browser.close()
                    print("通过：空范围、多选、搜索保留已选资料及恢复整个知识库。")
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
    print("限定资料问答冒烟验证完成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
