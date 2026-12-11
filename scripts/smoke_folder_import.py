#!/usr/bin/env python3
"""通过真实目录选择、OCR 和离线问答验收文件夹导入。需要 Chromium 与 OCR 依赖。"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from playwright.async_api import Page, Route, async_playwright, expect


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "文件夹导入冒烟验证"
SAMPLES = {
    "退款须知.md": ROOT / "examples/answer_export/退款须知.md",
    "trail-guide.txt": ROOT / "examples/batch_answers/demo/trail-guide.txt",
    "手册/scanned-manual.pdf": ROOT / "examples/ocr_ingest/scanned-manual.pdf",
}
CASES = (
    ("未拆封商品最晚可以在购买后多少天申请退款？", "30 天内可申请退款", "退款须知.md"),
    ("How much water should each person carry for a day hike?", "two liters of water per person", "trail-guide.txt"),
    ("What is the replacement filter part number?", "RF-2084", "手册/scanned-manual.pdf"),
)


def wait_for_server(server: subprocess.Popen, base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and server.poll() is None:
        try:
            with urlopen(f"{base_url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError(f"服务未就绪：{log_path.read_text(encoding='utf-8')[-4000:]}")


async def file_rows(page: Page) -> dict[str, list[str]]:
    return await page.locator("#folder-import-files tr").evaluate_all(
        """rows => Object.fromEntries(rows.map(row => {
          const cells = [...row.cells].map(cell => cell.textContent.trim());
          return [cells[0], cells.slice(1)];
        }))"""
    )


async def check_scan_race(page: Page, folder: Path) -> None:
    # 仅延迟真实响应的交付，不替换扫描数据或索引、问答服务。
    pending: asyncio.Queue = asyncio.Queue()

    async def hold_response(route: Route) -> None:
        response = await route.fetch()
        release = asyncio.Event()
        await pending.put(release)
        await release.wait()
        await route.fulfill(response=response)

    await page.route("**/api/folder-import/preview", hold_response)
    try:
        await page.locator("#folder-path").fill(str(folder))
        await page.locator("#import-button").click()
        old_scan = await asyncio.wait_for(pending.get(), timeout=20)
        await expect(page.locator("#import-button")).to_be_disabled()
        await page.locator("#folder-path").fill(str(folder / "手册"))
        await expect(page.locator("#import-button")).to_be_enabled()
        await page.locator("#import-button").click()
        new_scan = await asyncio.wait_for(pending.get(), timeout=20)
        async with page.expect_event(
            "requestfinished",
            predicate=lambda request: request.url.endswith("/api/folder-import/preview")
            and request.post_data_json["path"] == str(folder),
        ):
            old_scan.set()
        await page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        await expect(page.locator("#import-button")).to_be_disabled()
        await expect(page.locator("#folder-import-summary")).to_have_text("正在扫描文件夹…")
        new_scan.set()
        await expect(page.locator("#import-button")).to_be_enabled()
        assert set(await file_rows(page)) == {"scanned-manual.pdf"}
    finally:
        await page.unroute_all(behavior="ignoreErrors")
    print("扫描竞态通过：改路径立即恢复按钮；旧响应未覆盖预览或解锁新扫描。", flush=True)


async def ask_and_check_source(page: Page, question: str, expected: str, relative_path: str) -> None:
    await page.locator("#question").fill(question)
    async with page.expect_response("**/api/ask") as response_info:
        await page.locator("#ask-button").click()
    response = await response_info.value
    assert response.ok, f"提问失败：HTTP {response.status}"
    result = await response.json()
    assert result["mode"] == "extractive", result
    answer = page.locator("#answer-area .answer-text")
    await expect(answer).to_contain_text(expected)
    source = next(
        item for item in result["sources"]
        if item["file"].replace("\\", "/").endswith(relative_path)
        and expected in item["excerpt"]
    )
    if relative_path.endswith(".pdf"):
        assert source["page"] == 2, source
    citation = page.locator(f'#answer-area .source-card[href^="/source/{source["id"]}?"]')
    await expect(citation).to_be_visible()
    async with page.expect_popup() as popup_info:
        await citation.click()
    reader = await popup_info.value
    await expect(reader.locator("#annotation-source-text")).to_contain_text(expected)
    await reader.close()
    print(json.dumps({
        "question": question,
        "answer": await answer.inner_text(),
        "mode": result["mode"],
        "source": relative_path,
        "location": source["location"],
        "excerpt": source["excerpt"],
        "citation_opened": True,
    }, ensure_ascii=False), flush=True)


async def browser_smoke(base_url: str, folder: Path) -> None:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.goto(base_url, wait_until="domcontentloaded")
            await page.locator("#new-collection-name").fill(COLLECTION)
            await page.locator('#create-collection-form button[type="submit"]').click()
            await expect(page.locator("#collection-select")).to_have_value(COLLECTION)
            await page.locator("#import-kind").select_option("folder")
            await check_scan_race(page, folder)

            async with page.expect_file_chooser() as chooser_info:
                await page.locator("#folder-upload-label").click()
            await (await chooser_info.value).set_files(str(folder))
            await expect(page.locator("#folder-import-summary")).to_contain_text("5 个文件")
            rows = await file_rows(page)
            assert set(rows) == {*SAMPLES, "损坏.pdf", "不支持.csv"}, rows
            for path, (kind, size, status, reason) in rows.items():
                assert kind == Path(path).suffix[1:].upper(), (path, kind)
                assert size not in ("", "—", "0 B"), (path, size)
                assert status == ("不支持" if path.endswith(".csv") else "待导入"), (path, status)
            await expect(page.locator("#folder-path")).to_have_value("")
            await expect(page.locator("#ocr-enabled")).to_be_checked()
            print("真实目录选择与递归预览：" + json.dumps(rows, ensure_ascii=False), flush=True)

            await page.locator("#folder-import-confirm").click()
            await expect(page.locator("#folder-import-summary")).to_have_text(
                "导入完成 · 成功 3 个 · 跳过 1 个 · 失败 1 个", timeout=120_000
            )
            rows = await file_rows(page)
            assert set(rows) == {*SAMPLES, "损坏.pdf", "不支持.csv"}, rows
            for path, (_, _, status, reason) in rows.items():
                wanted = "已索引" if path in SAMPLES else "失败" if path.endswith(".pdf") else "已跳过"
                assert status == wanted, (path, status, reason)
                if status != "已索引":
                    assert reason, (path, status)
            await expect(page.locator("#folder-import-confirm")).to_be_disabled()
            print("逐文件索引结果：" + json.dumps(rows, ensure_ascii=False), flush=True)
            await page.locator("#folder-import-ask").click()
            for case in CASES:
                await ask_and_check_source(page, *case)
        finally:
            await browser.close()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="folder-import-smoke-") as temporary:
        work = Path(temporary)
        folder = work / "混合资料"
        for relative_path, source in SAMPLES.items():
            destination = folder / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        (folder / "损坏.pdf").write_bytes(b"not a valid PDF")
        (folder / "不支持.csv").write_text("item,value\nexample,1\n", encoding="utf-8")
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
        for name in (
            "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
        ):
            environment.pop(name, None)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base_url = f"http://127.0.0.1:{port}"
        log_path = work / "uvicorn.log"
        with log_path.open("w", encoding="utf-8") as log:
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "local_rag.web:create_app", "--factory",
                 "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                wait_for_server(server, base_url, log_path)
                asyncio.run(browser_smoke(base_url, folder))
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
    print("通过：真实文件夹导入、逐文件结果、三种资料的实际离线问答与引用原文。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
