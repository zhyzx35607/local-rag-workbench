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
from urllib.parse import parse_qs, urlparse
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
FOLLOWUP_CASES = (
    CASES[0],
    ("那退货运费由谁承担？", "商家承担退货运费", "退款须知.md"),
    ("那还有什么要注意？", "退货前请保留订单号并联系客服", "退款须知.md"),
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


async def check_collection_switch(page: Page, folder: Path) -> None:
    folder.mkdir()
    shutil.copyfile(SAMPLES["退款须知.md"], folder / "退款须知.md")
    scan = page.locator("#import-button")
    confirm = page.locator("#folder-import-confirm")
    await page.locator("#folder-path").fill(str(folder))
    await scan.click()
    await expect(confirm).to_be_enabled()
    ready, release = asyncio.Event(), asyncio.Event()

    async def delay_documents(route: Route) -> None:
        response = await route.fetch()
        ready.set()
        await release.wait()
        await route.fulfill(response=response)

    await page.route("**/api/documents?collection=*", delay_documents, times=1)
    try:
        await confirm.click()
        await asyncio.wait_for(ready.wait(), timeout=30)
        await page.locator("#collection-select").select_option("default")
    finally:
        release.set()
    await expect(scan).to_be_enabled()
    await expect(page.locator("#folder-import-preview")).to_be_hidden()
    await expect(page.locator("#folder-import-ask")).to_be_hidden()
    await page.locator("#directory-sync-enabled").uncheck()
    await scan.click()
    await expect(confirm).to_have_text("确认并建立索引")
    await expect(confirm).to_be_enabled()
    await confirm.click()
    await expect(page.locator("#folder-import-summary")).to_contain_text("成功 1 个", timeout=30_000)
    print("切库验证通过：旧结果未显示，新知识库可重新扫描并建立索引。", flush=True)


def write_evidence(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


async def ask(
    page: Page,
    question: str,
    history: list[dict[str, str]],
    evidence_dir: Path,
    label: str,
) -> dict:
    await page.locator("#question").fill(question)
    async with page.expect_response("**/api/ask") as response_info:
        await page.locator("#ask-button").click()
    response = await response_info.value
    result = await response.json() if response.ok else await response.text()
    request = response.request.post_data_json
    write_evidence(evidence_dir / f"{label}.json", {
        "request": request,
        "status": response.status,
        "response": result,
    })
    assert response.ok, f"提问失败：HTTP {response.status}"
    assert request["question"] == question and request["collection"] == COLLECTION, request
    assert request["history"] == history, request
    assert result["mode"] == "extractive", result
    await expect(page.locator("#answer-area .answer-text")).to_have_text(result["answer"])
    await expect(page.locator("#answer-area a.source-card")).to_have_count(len(result["sources"]))
    return result


async def ask_and_check_source(
    page: Page,
    question: str,
    expected: str,
    relative_path: str,
    history: list[dict[str, str]],
    evidence_dir: Path,
    label: str,
) -> dict[str, str]:
    result = await ask(page, question, history, evidence_dir, label)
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
    reader_url = urlparse(reader.url)
    assert reader_url.path == f"/source/{source['id']}", reader.url
    assert parse_qs(reader_url.query).get("collection") == [COLLECTION], reader.url
    source_text = reader.locator("#annotation-source-text")
    await expect(source_text).to_have_attribute("data-passage-id", str(source["id"]))
    await expect(source_text).to_have_attribute("data-collection", COLLECTION)
    await expect(source_text).to_contain_text(expected)
    await expect(source_text).to_have_text(source["excerpt"])
    if relative_path.endswith(".pdf"):
        await reader.locator('[data-source-view="text"]').click()
    await expect(source_text).to_be_visible()
    await source_text.screenshot(
        path=evidence_dir / f"{label}-citation.png"
    )
    await reader.close()
    await page.locator("#answer-area").screenshot(path=evidence_dir / f"{label}-answer.png")
    print(json.dumps({
        "request_history_turns": len(history),
        "question": question,
        "answer": await answer.inner_text(),
        "mode": result["mode"],
        "source": relative_path,
        "location": source["location"],
        "excerpt": source["excerpt"],
        "citation_opened": True,
    }, ensure_ascii=False), flush=True)
    return {"question": question, "answer": result["answer"]}


async def verify_empty_conversation(page: Page) -> None:
    await expect(page.locator("#collection-select")).to_have_value(COLLECTION)
    await expect(page.locator("#question")).to_have_value("")
    await expect(page.locator("#conversation-status")).to_have_attribute("data-state", "new")
    await expect(page.locator("#conversation-history")).to_be_hidden()
    await expect(page.locator("#conversation-turns > li")).to_have_count(0)
    await expect(page.locator("#answer-area .answer-placeholder")).to_be_visible()
    await expect(page.locator("#answer-area .answer-text, #answer-area a.source-card")).to_have_count(0)


async def check_followups_and_reset(page: Page, evidence_dir: Path) -> None:
    await page.locator("#new-conversation-button").click()
    await verify_empty_conversation(page)
    history: list[dict[str, str]] = []
    for index, case in enumerate(FOLLOWUP_CASES, start=1):
        if history:
            await page.locator("#answer-area .answer-follow-up").click()
            await expect(page.locator("#question")).to_be_focused()
        history.append(await ask_and_check_source(
            page, *case, history, evidence_dir, f"followup-{index}"
        ))
        await expect(page.locator("#conversation-status")).to_contain_text(f"{index} 轮问答")
    await page.locator("#conversation-history > summary").click()
    await expect(page.locator("#conversation-turns .conversation-question")).to_have_text(
        [turn["question"] for turn in history]
    )
    await expect(page.locator("#conversation-turns .conversation-answer")).to_have_text(
        [turn["answer"] for turn in history]
    )
    await page.locator("#conversation-panel").screenshot(path=evidence_dir / "conversation-history.png")
    await page.locator("#question").fill("待清除的草稿")
    await page.locator("#new-conversation-button").click()
    await verify_empty_conversation(page)
    await page.screenshot(path=evidence_dir / "new-conversation.png", full_page=True)
    result = await ask(page, FOLLOWUP_CASES[-1][0], [], evidence_dir, "after-reset")
    assert result["sources"] == [], result
    assert not any(term in result["answer"] for term in ("退款", "运费", "订单号")), result
    await expect(page.locator("#answer-area .answer-follow-up-history")).to_have_count(0)
    await page.locator("#answer-area").screenshot(path=evidence_dir / "after-reset-answer.png")
    print("两轮追问及新会话通过：草稿、旧问答和引用均清空；同一含糊问题以空 history 提交且无旧答案或来源。", flush=True)


async def browser_smoke(base_url: str, folder: Path, evidence_dir: Path) -> None:
    browser_errors: list[str] = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            context = await browser.new_context()
            context.on("weberror", lambda event: browser_errors.append(f"pageerror: {event.error}"))
            context.on(
                "console",
                lambda message: browser_errors.append(f"console.error: {message.text}")
                if message.type == "error" else None,
            )
            context.on(
                "response",
                lambda response: browser_errors.append(f"HTTP {response.status}: {response.url}")
                if response.status >= 500 else None,
            )
            page = await context.new_page()
            await page.goto(base_url, wait_until="domcontentloaded")
            await page.locator("#new-collection-name").fill(COLLECTION)
            await page.locator('#create-collection-form button[type="submit"]').click()
            await expect(page.locator("#collection-select")).to_have_value(COLLECTION)

            await page.locator("#upload-file").set_input_files(
                ROOT / "examples/question_source_filters/会议室使用须知.md"
            )
            await page.locator("#import-button").click()
            await expect(page.locator("#import-feedback")).to_contain_text(
                "已添加 1 份文档", timeout=30_000
            )
            await expect(page.locator("#import-button")).to_be_enabled()
            await ask_and_check_source(
                page,
                "会议室单次预约最长可以预约多久？",
                "两小时",
                "会议室使用须知.md",
                [],
                evidence_dir,
                "uploaded-meeting-room",
            )
            await page.locator("#new-conversation-button").click()
            await verify_empty_conversation(page)
            old_document = page.locator(".document-row").filter(has_text="会议室使用须知.md")
            await old_document.locator(".document-tag-input").fill("旧资料")
            await old_document.locator(".document-tag-add").click()
            await expect(old_document.locator(".document-tag-chip")).to_contain_text("旧资料")
            await page.locator("#question-source-search").fill("会议室")
            await page.locator("#question-source-options input").check()
            await page.locator("#filter-file").select_option(label="会议室使用须知.md")
            await page.locator("#filter-type").select_option("md")
            await page.locator("#filter-after").fill("2999-12-31")
            await page.locator("#filter-before").fill("2000-01-01")
            await page.locator('#filter-document-tags input[name="document-tag"]').check()
            await expect(page.locator("#question-source-summary")).to_contain_text(
                "仅所选 1 份资料"
            )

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
            write_evidence(evidence_dir / "folder-preview.json", rows)
            await page.locator("#folder-import-preview").screenshot(path=evidence_dir / "folder-preview.png")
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
            write_evidence(evidence_dir / "folder-results.json", rows)
            await page.locator("#folder-import-preview").screenshot(path=evidence_dir / "folder-results.png")
            print("逐文件索引结果：" + json.dumps(rows, ensure_ascii=False), flush=True)
            await expect(page.locator("#question-source-summary")).to_contain_text(
                "仅所选 1 份资料"
            )
            await page.locator("#folder-import-ask").click()
            await expect(page.locator("#question-source-summary")).to_have_text(
                "当前范围：整个知识库 · 共 4 份资料"
            )
            for selector in (
                "#question-source-search", "#filter-file", "#filter-type", "#filter-after", "#filter-before",
            ):
                await expect(page.locator(selector)).to_have_value("")
            await expect(page.locator('#filter-document-tags input:checked')).to_have_count(0)
            history: list[dict[str, str]] = []
            for index, case in enumerate(CASES, start=1):
                history.append(await ask_and_check_source(
                    page, *case, history, evidence_dir, f"new-document-{index}"
                ))
            await check_followups_and_reset(page, evidence_dir)
            await check_collection_switch(page, folder.parent / "切库验证")
            assert not browser_errors, browser_errors
            print("浏览器错误监测：" + json.dumps(browser_errors, ensure_ascii=False), flush=True)
        finally:
            write_evidence(evidence_dir / "browser-errors.json", browser_errors)
            await browser.close()


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="folder-import-smoke-"))
    print(f"验证记录与截图保存在 {work}", flush=True)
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
            asyncio.run(browser_smoke(base_url, folder, work))
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
    print("通过：真实文件夹导入、逐文件结果、三种资料的离线问答与原文、两轮追问和新会话隔离。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
