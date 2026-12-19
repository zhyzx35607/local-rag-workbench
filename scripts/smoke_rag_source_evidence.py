"""通过真实服务和浏览器验证引用原文、失效来源与离线预览，不输出资料内容。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
RECOVERY_HINT = (
    "原文件已移动、删除或当前不可访问。"
    "请恢复文件，或从新位置重新导入后再查看原文。"
)
OFFLINE_HINT = "原文件不可用，使用已索引正文"


@contextmanager
def serve(environment: dict[str, str], port: int):
    server = subprocess.Popen(
        [
            sys.executable, "-m", "local_rag.cli", "serve", "--no-browser",
            "--host", "127.0.0.1", "--port", str(port),
        ],
        cwd=ROOT, env=environment,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            if server.poll() is not None:
                raise RuntimeError("CLI service unavailable")
            try:
                with urlopen(f"http://127.0.0.1:{port}/api/status", timeout=2):
                    break
            except (OSError, URLError, TimeoutError):
                time.sleep(0.2)
        else:
            raise RuntimeError("CLI service unavailable")
        yield
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)


def write_document(path: Path, marker: str, answer: str) -> tuple[str, ...]:
    filler = "资料管理员需要依照固定顺序完成登记、核对和归档，并保留完整的复核记录。" * 23
    repeated = "共同说明：本段重复出现，不记载任何专属核验代码。" + filler
    paragraphs = (
        repeated,
        "前文核验：下一段记载该资料的独立代码，请先核对交接记录。" + filler,
        f"{marker} 的专属核验代码是{answer}。" + filler,
        "后文复核：完成上一段代码的核对以后，应继续登记复核结果。" + filler,
        repeated,
    )
    assert all(600 < len(paragraph) < 1200 for paragraph in paragraphs)
    path.write_text("\n\n".join(paragraphs) + "\n", encoding="utf-8")
    return paragraphs


def ask_and_open(page, path: Path, marker: str, answer: str, paragraphs: tuple[str, ...]):
    question = f"{marker} 的专属核验代码是什么？"
    page.locator("#question").fill(question)
    with page.expect_response("**/api/ask") as pending:
        page.locator("#ask-button").click()
    response = pending.value
    assert response.status == 200
    request = response.request.post_data_json
    assert request["question"] == question and request["collection"] == "default"
    assert request["history"] == []
    payload = response.json()
    assert payload["mode"] == "extractive"
    assert f"{marker} 的专属核验代码是{answer}。" in payload["answer"]
    source = payload["sources"][0]
    assert source["title"] == path.name and Path(source["file"]) == path
    assert source["collection"] == "default" and source["location"] == "Line 5"
    assert marker in source["excerpt"] and answer in source["excerpt"]
    expect(page.locator("#answer-area .answer-text")).to_have_text(payload["answer"])
    expect(page.locator("#answer-area .answer-mode")).to_have_attribute("data-mode", "extractive")
    citation = page.locator(f'#answer-area a.source-card[href^="/source/{source["id"]}?"]')
    expect(citation).to_have_count(1)
    expect(citation.locator(".result-document")).to_have_text(path.name)
    expect(citation.locator(".result-location")).to_have_text("Line 5")
    expect(citation.locator(".source-open")).to_have_text("打开引用原文")
    expect(citation).to_have_attribute("target", "_blank")
    citation.scroll_into_view_if_needed()
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    workspace_url = page.url
    answer_snapshot = page.locator("#answer-area").inner_html()
    citation_href = citation.get_attribute("href")
    scroll_position = page.evaluate("[window.scrollX, window.scrollY]")
    with page.expect_popup() as opened:
        citation.click()
    reader = opened.value
    try:
        reader.wait_for_load_state("domcontentloaded")
        address = urlsplit(reader.url)
        assert address.path == f'/source/{source["id"]}'
        assert parse_qs(address.query).get("collection") == ["default"]
        expect(reader.locator("h1")).to_have_text(path.name)
        expect(reader.locator(".source-location")).to_have_text("Line 5")
        current = reader.locator("#annotation-source-text")
        expect(current).to_have_attribute("data-passage-id", str(source["id"]))
        expect(current).to_have_attribute("data-collection", "default")
        assert current.text_content() == paragraphs[2]
        context_items = reader.locator(".source-context-item")
        expect(context_items).to_have_count(3)
        for index, label in enumerate(("前一处 · Line 3", "命中片段 · Line 5", "后一处 · Line 7")):
            expect(context_items.nth(index).locator("small")).to_have_text(label)
            assert context_items.nth(index).locator("pre").text_content() == paragraphs[index + 1]
        expect(reader.locator(".source-context-item.is-current")).to_have_count(1)
    finally:
        reader.close()
    page.bring_to_front()
    expect(page).to_have_url(workspace_url)
    assert page.locator("#answer-area").inner_html() == answer_snapshot
    assert citation.get_attribute("href") == citation_href
    assert page.evaluate("[window.scrollX, window.scrollY]") == scroll_position
    return source


def save_redacted_screenshot(target, artifact_dir: Path, name: str, masks: list):
    path = artifact_dir / name
    target.screenshot(path=str(path), mask=masks, mask_color="#405348")
    print(f"SCREENSHOT: {path.name}", flush=True)


def search_duplicate_passages(page, path: Path, paragraphs: tuple[str, ...], artifact_dir: Path):
    query = "共同说明"
    page.locator("#search-query").fill(query)
    with page.expect_response("**/api/search?*") as pending:
        page.locator("#search-button").click()
    response = pending.value
    assert response.status == 200
    search_url = urlsplit(response.url)
    assert parse_qs(search_url.query).get("q") == [query]
    assert parse_qs(search_url.query).get("collection") == ["default"]
    matches = [item for item in response.json()["results"] if item["title"] == path.name]
    assert [item["location"] for item in matches] == ["Line 1", "Line 9"]
    assert len({item["id"] for item in matches}) == 2
    assert len({item["document_id"] for item in matches}) == 1
    assert all(query in item["excerpt"] for item in matches)

    cards = page.locator("#search-results a.result-card")
    expect(cards).to_have_count(4)
    panel = page.locator(".search-panel")
    for item, index, line in ((matches[0], 0, "Line 1"), (matches[1], 4, "Line 9")):
        card = page.locator(f'a.result-card[href^="/source/{item["id"]}?"]')
        expect(card).to_have_count(1)
        expect(card.locator(".result-location")).to_have_text(line)
        card.scroll_into_view_if_needed()
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        search_html = page.locator("#search-results").inner_html()
        search_scroll = page.evaluate("[window.scrollX, window.scrollY]")
        with page.expect_popup() as opened:
            card.click()
        reader = opened.value
        try:
            reader.wait_for_load_state("domcontentloaded")
            expect(reader.locator("h1")).to_have_text(path.name)
            expect(reader.locator(".source-location")).to_have_text(line)
            current = reader.locator("#annotation-source-text")
            expect(current).to_have_attribute("data-passage-id", str(item["id"]))
            assert current.text_content() == paragraphs[index]
            current_context = reader.locator(".source-context-item.is-current")
            expect(current_context.locator("small")).to_have_text(f"命中片段 · {line}")
            assert current_context.locator("pre").text_content() == paragraphs[index]
            expect(reader.locator(".source-transcript pre")).to_have_count(1)
            assert reader.locator(".source-transcript pre").text_content() == paragraphs[index]
            save_redacted_screenshot(
                reader.locator(".source-page-workspace"), artifact_dir,
                f"source-{line.lower().replace(' ', '-')}-redacted.png",
                [reader.locator("h1, code, .source-context-item pre")],
            )
        finally:
            reader.close()
        page.bring_to_front()
        expect(page.locator("#search-query")).to_have_value(query)
        expect(page.locator("#search-results a.result-card")).to_have_count(4)
        assert page.locator("#search-results").inner_html() == search_html
        assert page.evaluate("[window.scrollX, window.scrollY]") == search_scroll

    save_redacted_screenshot(
        panel, artifact_dir, "duplicate-search-return-state-redacted.png",
        [panel.locator(".result-document, .result-excerpt")],
    )


def search_and_open_remaining_result(page, source: dict, marker: str, artifact_dir: Path):
    page.locator("#search-query").fill(marker)
    with page.expect_response("**/api/search?*") as pending:
        page.locator("#search-button").click()
    response = pending.value
    assert response.status == 200
    matches = [item for item in response.json()["results"] if item["id"] == source["id"]]
    assert len(matches) == 1 and matches[0]["location"] == "Line 5"
    card = page.locator(f'a.result-card[href^="/source/{source["id"]}?"]')
    expect(card).to_have_count(1)
    expect(card.locator(".result-location")).to_have_text("Line 5")
    with page.expect_popup() as opened:
        card.click()
    reader = opened.value
    try:
        reader.wait_for_load_state("domcontentloaded")
        expect(reader.locator(".source-location")).to_have_text("Line 5")
        expect(reader.locator("#annotation-source-text")).to_contain_text(marker)
    finally:
        reader.close()
    page.bring_to_front()
    expect(page.locator("#search-query")).to_have_value(marker)
    expect(page.locator("#search-results a.result-card")).to_have_count(1)
    save_redacted_screenshot(
        page.locator(".search-panel"), artifact_dir, "remaining-result-redacted.png",
        [page.locator(".search-panel .result-document, .search-panel .result-excerpt")],
    )


def main() -> int:
    phase = "runtime setup"
    try:
        expect.set_options(timeout=30_000)
        artifact_dir = Path(os.environ.get("RAG_SOURCE_EVIDENCE_ARTIFACT_DIR") or tempfile.mkdtemp(
            prefix="rag-source-evidence-",
        ))
        artifact_dir.mkdir(parents=True, exist_ok=True)
        print("ARTIFACTS: real-browser evidence; screenshots mask source text and document labels.", flush=True)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base_url = f"http://127.0.0.1:{port}"
        with tempfile.TemporaryDirectory(prefix="rag-source-runtime-") as temporary:
            runtime = Path(temporary)
            folder = runtime / "synthetic-documents"
            folder.mkdir()
            first = folder / "甲项核验说明.txt"
            second = folder / "乙项核验说明.txt"
            first_paragraphs = write_document(first, "CEDARVERIFY", "琥珀灯塔")
            second_paragraphs = write_document(second, "MAPLEVERIFY", "碧玉风铃")
            environment = os.environ.copy()
            environment["LOCAL_RAG_DB"] = str(runtime / "collection.sqlite3")
            for key in (
                "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
                "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
            ):
                environment.pop(key, None)
            phase = "real CLI startup"
            with serve(environment, port), sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    context = browser.new_context(viewport={"width": 1280, "height": 900})
                    page = context.new_page()
                    page.set_default_timeout(30_000)
                    page.goto(base_url, wait_until="domcontentloaded")
                    page.add_style_tag(content="* { scroll-behavior: auto !important; }")
                    expect(page.locator("#collection-select")).to_have_value("default")
                    print("PASS: isolated real CLI service; model generation disabled.", flush=True)

                    phase = "browser folder scan and import"
                    page.locator("#import-kind").select_option("folder")
                    page.locator("#folder-path").fill(str(folder))
                    page.locator("#directory-sync-enabled").uncheck()
                    page.locator("#ocr-enabled").uncheck()
                    with page.expect_response("**/api/folder-import/preview") as pending:
                        page.locator("#import-button").click()
                    scan = pending.value
                    assert scan.status == 200
                    assert scan.request.post_data_json == {
                        "path": str(folder), "collection": "default", "ocr": False, "sync": False,
                    }
                    assert {item["relative_path"] for item in scan.json()["files"]} == {first.name, second.name}
                    expect(page.locator("#folder-import-files tr")).to_have_count(2)
                    with page.expect_response("**/api/folder-import/import") as pending:
                        page.locator("#folder-import-confirm").click()
                    imported = pending.value
                    assert imported.status == 200
                    import_request = imported.request.post_data_json
                    assert import_request["path"] == str(folder)
                    assert import_request["collection"] == "default" and import_request["ocr"] is False
                    assert set(import_request["files"]) == {first.name, second.name}
                    assert imported.json()["imported"] == 2 and imported.json()["failed"] == 0
                    expect(page.locator("#folder-import-summary")).to_contain_text("成功 2 个")
                    expect(page.locator("#folder-import-summary")).to_contain_text("失败 0 个")
                    page.locator("#folder-import-ask").click()
                    print("PASS: browser folder scan and confirmation imported 2 synthetic documents.", flush=True)

                    phase = "duplicate Chinese search results and source positions"
                    search_duplicate_passages(page, first, first_paragraphs, artifact_dir)
                    print(
                        "PASS: Chinese duplicate search returned distinct passage IDs at Line 1 and Line 9.",
                        flush=True,
                    )
                    print(
                        "PASS: both result links opened the exact matching source text and position; "
                        "query, results and scroll position were preserved.",
                        flush=True,
                    )

                    phase = "first answer, citation, context and return position"
                    first_source = ask_and_open(page, first, "CEDARVERIFY", "琥珀灯塔", first_paragraphs)
                    print("PASS: extractive answer, exact citation identity/location and adjacent passages.", flush=True)
                    print("PASS: popup close preserved answer, citation and workspace scroll.", flush=True)

                    phase = "moved-source recovery"
                    first.rename(runtime / "moved-source.txt")
                    missing_query = "CEDARVERIFY"
                    page.locator("#search-query").fill(missing_query)
                    with page.expect_response("**/api/search?*") as pending:
                        page.locator("#search-button").click()
                    assert pending.value.status == 200
                    missing_card = page.locator(f'a.result-card[href^="/source/{first_source["id"]}?"]')
                    expect(missing_card).to_have_count(1)
                    missing_card.scroll_into_view_if_needed()
                    missing_search_html = page.locator("#search-results").inner_html()
                    missing_search_scroll = page.evaluate("[window.scrollX, window.scrollY]")
                    missing_url = f'{base_url}/source/{first_source["id"]}?collection=default'
                    with context.expect_event("response", predicate=lambda response: response.url == missing_url) as pending:
                        with page.expect_popup() as opened:
                            missing_card.click()
                    missing_reader = opened.value
                    try:
                        missing_reader.wait_for_load_state("domcontentloaded")
                        assert pending.value.status == 410
                        expect(missing_reader.locator("[role=status]")).to_have_text(RECOVERY_HINT)
                        expect(missing_reader.get_by_role("link", name="← 返回资料工作台")).to_have_attribute(
                            "href", "/?collection=default",
                        )
                        expect(missing_reader.locator("#annotation-source-text")).to_have_count(0)
                        save_redacted_screenshot(
                            missing_reader, artifact_dir, "unavailable-source-redacted.png",
                            [missing_reader.locator("h1")],
                        )
                    finally:
                        missing_reader.close()
                    page.bring_to_front()
                    expect(page.locator("#search-query")).to_have_value(missing_query)
                    assert page.locator("#search-results").inner_html() == missing_search_html
                    assert page.evaluate("[window.scrollX, window.scrollY]") == missing_search_scroll
                    missing_file = context.request.get(f'{base_url}/source/{first_source["id"]}/file?collection=default')
                    assert missing_file.status == 404
                    assert missing_file.json() == {"detail": "原始资料已不可用。"}
                    print("PASS: moved source reader HTTP 410 with recovery hint; original file HTTP 404.", flush=True)
                    print(f"PASS: Simplified Chinese recovery hint: {RECOVERY_HINT}", flush=True)
                    print("PASS: unavailable search result preserved query, results and scroll after closing reader.", flush=True)

                    phase = "remaining source availability"
                    page.locator("#new-conversation-button").click()
                    second_source = ask_and_open(page, second, "MAPLEVERIFY", "碧玉风铃", second_paragraphs)
                    search_and_open_remaining_result(page, second_source, "MAPLEVERIFY", artifact_dir)
                    print("PASS: second source remained queryable and readable.", flush=True)

                    phase = "collection access boundaries"
                    assert context.request.post(f"{base_url}/api/collections", data={"name": "boundary"}).status == 200
                    for source in (first_source, second_source):
                        for suffix in ("", "/file"):
                            denied = context.request.get(f'{base_url}/source/{source["id"]}{suffix}?collection=boundary')
                            assert denied.status == 404
                    for suffix in ("", "/file"):
                        available = context.request.get(f'{base_url}/source/{second_source["id"]}{suffix}?collection=default')
                        assert available.status == 200
                    print("PASS: cross-collection reader/file access denied; original collection retained access.", flush=True)

                    phase = "offline preview and redacted screenshot"
                    with page.expect_response("**/api/collections/default/offline-bundle/preview") as pending:
                        page.locator("#offline-bundle-preview-button").click()
                    preview_response = pending.value
                    assert preview_response.status == 200
                    preview = preview_response.json()
                    assert len(preview["documents"]) == 2
                    for source, paragraphs, available in (
                        (first_source, first_paragraphs, False),
                        (second_source, second_paragraphs, True),
                    ):
                        document = next(item for item in preview["documents"] if item["id"] == source["document_id"])
                        assert document["source_available"] is available
                        assert [item["content"] for item in document["passages"]] == list(paragraphs)
                        assert [item["location"] for item in document["passages"]] == ["Line 1", "Line 3", "Line 5", "Line 7", "Line 9"]
                    panel = page.locator("#offline-bundle-preview")
                    expect(panel).to_be_visible()
                    rows = panel.locator(".offline-bundle-preview-item")
                    expect(rows).to_have_count(2)
                    expect(rows.filter(has_text=first.name).locator("span")).to_contain_text(OFFLINE_HINT)
                    assert OFFLINE_HINT not in rows.filter(has_text=second.name).inner_text()
                    save_redacted_screenshot(
                        panel, artifact_dir, "offline-preview-redacted.png",
                        [panel.locator(".offline-bundle-preview-item strong")],
                    )
                    print("PASS: offline preview marked moved source unavailable and retained indexed passages.", flush=True)
                finally:
                    browser.close()
        print("PASS: source-evidence browser smoke complete.", flush=True)
        return 0
    except Exception:
        Path("/tmp/rag-source-smoke-traceback.log").write_text(traceback.format_exc(), encoding="utf-8")
        print(f"FAIL: {phase}; details suppressed to protect source evidence.", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
