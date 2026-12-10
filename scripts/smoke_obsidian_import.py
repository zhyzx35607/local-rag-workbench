#!/usr/bin/env python3
"""启动真实工作台，验收 Obsidian 笔记库预览、导入、检索与原文跳转。"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "Obsidian 冒烟验收"
UI_COLLECTION = "Obsidian 浏览器验收"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request(base_url: str, path: str, payload: dict[str, object] | None = None) -> bytes:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    outgoing = Request(
        base_url + path,
        data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        with urlopen(outgoing, timeout=30) as response:
            return response.read()
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {error.code} {path}: {detail}") from error


def json_request(base_url: str, path: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    return json.loads(request(base_url, path, payload))


def wait_for_server(server: subprocess.Popen[bytes], base_url: str) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"工作台启动失败，退出码：{server.returncode}")
        try:
            with urlopen(base_url + "/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError("等待工作台启动超时。")


def stop_server(server: subprocess.Popen[bytes]) -> None:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def create_sample_vault(root: Path) -> Path:
    vault = root / "示例笔记库"
    note = vault / "专题" / "巡护" / "暴雨后的海岸巡护.md"
    note.parent.mkdir(parents=True)
    note.write_text(
        "---\n"
        "tags:\n"
        "  - 巡护/暴雨\n"
        "  - 应急\n"
        "---\n"
        "# 暴雨后的海岸巡护\n\n"
        "台风过境后，巡护员应等待潮位恢复，再开放滨海步道；暴雨后至少关闭 3 小时。 #海岸/安全\n",
        encoding="utf-8",
    )
    (vault / "物资清单.md").write_text(
        "# 物资清单\n\n巡护包需要配备头灯、急救毯和备用电池。 #装备\n",
        encoding="utf-8",
    )
    (vault / ".obsidian").mkdir()
    (vault / ".obsidian" / "workspace.md").write_text("不应导入", encoding="utf-8")
    return vault


def assert_original_page(base_url: str, source: dict[str, object]) -> None:
    source_url = source.get("url")
    if not isinstance(source_url, str) or not source_url.startswith("/source/"):
        raise RuntimeError(f"引用没有指向应用内原文阅读器：{source}")
    source_path = urlsplit(source_url)
    original = request(base_url, source_path.path + (f"?{source_path.query}" if source_path.query else ""))
    source_html = original.decode("utf-8", errors="replace")
    if "source-original" not in source_html or "巡护/暴雨" not in source_html or "潮位恢复" not in source_html:
        raise RuntimeError("引用没有打开包含标签与正文的完整原始 Markdown 笔记。")


def verify_browser_flow(base_url: str, vault: Path) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(f"{base_url}/?{urlencode({'collection': UI_COLLECTION})}", wait_until="domcontentloaded")
            page.locator("#obsidian-vault-path").wait_for(state="visible")
            page.wait_for_function(
                "collection => document.querySelector('#collection-select').value === collection",
                arg=UI_COLLECTION,
            )
            page.locator("#obsidian-vault-path").fill(str(vault))
            page.locator("#obsidian-preview-button").click()
            preview = page.locator("#obsidian-preview")
            preview.wait_for(state="visible")
            preview_text = preview.inner_text()
            if "专题/巡护" not in preview_text or "#巡护/暴雨" not in preview_text or "#海岸/安全" not in preview_text:
                raise RuntimeError(f"浏览器预览没有显示文件夹与标签对应关系：{preview_text}")

            page.on("dialog", lambda dialog: dialog.accept())
            page.locator("#obsidian-import-button").click()
            page.wait_for_function(
                "() => document.querySelector('#obsidian-feedback').textContent.includes('导入完成')",
            )
            document_row = page.locator("#document-list .document-row").filter(has_text="暴雨后的海岸巡护")
            document_row.wait_for(state="visible")
            document_text = document_row.inner_text()
            if "文件夹：专题/巡护" not in document_text or "#巡护/暴雨" not in document_text:
                raise RuntimeError(f"文档列表没有保留导入的 Obsidian 元数据：{document_text}")

            with page.expect_popup() as source_popup:
                document_row.locator("a.document-source-link").click()
            source_page = source_popup.value
            source_page.wait_for_load_state("domcontentloaded")
            if "source-original" not in source_page.content() or "潮位恢复" not in source_page.locator("body").inner_text():
                raise RuntimeError("文档列表中的来源链接没有打开对应原文。")
            source_page.close()

            page.locator("#search-query").fill("潮位恢复")
            page.locator("#search-button").click()
            search_result = page.locator("#search-results a.result-card").filter(has_text="暴雨后的海岸巡护")
            search_result.wait_for(state="visible")

            page.locator("#question").fill("暴雨后多久可以重新开放滨海步道？")
            page.locator("#ask-button").click()
            answer_source = page.locator("#answer-area a.source-card").filter(has_text="暴雨后的海岸巡护").first
            answer_source.wait_for(state="visible")
            with page.expect_popup() as answer_popup:
                answer_source.click()
            answer_page = answer_popup.value
            answer_page.wait_for_load_state("domcontentloaded")
            if "source-original" not in answer_page.content() or "潮位恢复" not in answer_page.locator("body").inner_text():
                raise RuntimeError("问答引用没有打开对应原文。")
            answer_page.close()
            print("浏览器流程通过：预览、确认导入、文档元数据、搜索及问答引用原文均可用。")
        finally:
            browser.close()


def main() -> None:
    port = available_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix=".obsidian-import-smoke-", dir=ROOT) as directory:
        work = Path(directory)
        temporary_files = work / "tmp"
        temporary_files.mkdir()
        vault = create_sample_vault(work)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "验收.sqlite3")
        environment["TMPDIR"] = str(temporary_files)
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
                "--log-level",
                "error",
            ],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            wait_for_server(server, base_url)
            json_request(base_url, "/api/collections", {"name": COLLECTION})

            query = urlencode({"path": str(vault), "collection": COLLECTION})
            preview = json_request(base_url, f"/api/obsidian/preview?{query}")
            files = preview.get("files", [])
            note = next((item for item in files if item.get("path") == "专题/巡护/暴雨后的海岸巡护.md"), None)
            if not note or note.get("folder") != "专题/巡护":
                raise RuntimeError(f"预览未保留笔记文件夹层级：{preview}")
            if not {"巡护/暴雨", "应急", "海岸/安全"}.issubset(set(note.get("tags", []))):
                raise RuntimeError(f"预览未识别 YAML 与正文标签：{note}")
            if preview.get("counts", {}).get("files") != 2:
                raise RuntimeError(f"预览文件数量或隐藏目录过滤不正确：{preview}")
            print("导入预览通过：识别到嵌套文件夹、YAML/正文标签，并忽略 .obsidian。")

            imported = json_request(
                base_url,
                "/api/obsidian/import",
                {"path": str(vault), "collection": COLLECTION},
            )
            if imported.get("imported") != 2 or imported.get("errors"):
                raise RuntimeError(f"笔记库导入失败：{imported}")

            search_query = urlencode({"q": "潮位恢复", "collection": COLLECTION})
            search = json_request(base_url, f"/api/search?{search_query}")
            citation = next(
                (item for item in search.get("results", []) if item.get("title") == "暴雨后的海岸巡护"),
                None,
            )
            if not citation or not citation.get("url", "").startswith("/source/"):
                raise RuntimeError(f"导入笔记未能检索或没有原文引用链接：{search}")

            assert_original_page(base_url, citation)
            answer = json_request(
                base_url,
                "/api/ask",
                {"question": "暴雨后多久可以重新开放滨海步道？", "collection": COLLECTION},
            )
            answer_citation = next(
                (item for item in answer.get("sources", []) if item.get("title") == "暴雨后的海岸巡护"),
                None,
            )
            if not answer.get("answer") or not answer_citation:
                raise RuntimeError(f"导入笔记没有出现在真实问答回答与引用中：{answer}")
            assert_original_page(base_url, answer_citation)
            print(f"导入与检索通过：{imported['imported']} 篇笔记已导入，搜索与问答引用均可打开原文。")

            json_request(base_url, "/api/collections", {"name": UI_COLLECTION})
            verify_browser_flow(base_url, vault)
        finally:
            stop_server(server)


if __name__ == "__main__":
    main()
