#!/usr/bin/env python3
"""通过真实浏览器验证普通问答的连续追问、引用和新建会话。"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright
from smoke_inline_document_ask import available_port, start_server, stop_server, wait_for_server


COLLECTION = "连续追问冒烟验证"
TURNS = (
    ("哪款是首选？", "首选星河方案。"),
    ("它多久到期？", "星河方案提供晨露券，15 天内有效。"),
    ("它适用哪些订单？", "晨露券仅限官网下单使用。"),
)
FINAL_QUESTION = TURNS[-1][0]


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def watch_browser_errors(context: BrowserContext, errors: dict[str, list[str]]) -> None:
    context.on(
        "console",
        lambda message: errors["console.error"].append(message.text)
        if message.type == "error"
        else None,
    )
    context.on("weberror", lambda error: errors["pageerror"].append(str(error.error)))
    context.on(
        "response",
        lambda response: errors["HTTP 5xx"].append(f"{response.status} {response.url}")
        if response.status >= 500
        else None,
    )


def import_document(page: Page, document: Path) -> None:
    page.locator("#new-collection-name").fill(COLLECTION)
    page.locator('#create-collection-form button[type="submit"]').click()
    expect(page.locator("#collection-select")).to_have_value(COLLECTION)
    page.locator("#upload-file").set_input_files(document)
    page.locator("#import-button").click()
    expect(page.locator("#import-feedback")).to_contain_text("已添加 1 份文档", timeout=30_000)


def ask(page: Page, question: str, history: list[dict[str, str]], record: Path) -> dict:
    page.locator("#question").fill(question)
    with page.expect_response("**/api/ask") as response_info:
        page.locator("#ask-button").click()
    response = response_info.value
    request = response.request.post_data_json
    payload = response.json() if response.ok else response.text()
    write_json(record, {"request": request, "status": response.status, "response": payload})
    assert response.ok, f"提问返回 {response.status}，响应为 {payload}"
    assert response.request.method == "POST"
    assert request["question"] == question and request["collection"] == COLLECTION, request
    assert request["history"] == history, request
    assert payload["mode"] == "extractive", payload
    expect(page.locator("#answer-area .answer-mode")).to_have_attribute("data-mode", "extractive")
    expect(page.locator("#answer-area .answer-text")).to_have_text(payload["answer"])
    expect(page.locator("#answer-area a.source-card")).to_have_count(len(payload["sources"]))
    return payload


def verify_citation(page: Page, payload: dict, evidence: str, screenshot: Path) -> int:
    sources = [source for source in payload["sources"] if evidence in source["excerpt"]]
    assert len(sources) == 1, f"预期 {evidence!r} 只有一条引用，实际来源为 {payload['sources']}"
    source = sources[0]
    assert source["collection"] == COLLECTION, source
    passage_id = source["id"]
    citation = page.locator("#answer-area a.source-card").filter(has_text=evidence)
    with page.expect_popup() as popup_info:
        citation.click()
    reader = popup_info.value
    reader.wait_for_load_state("domcontentloaded")
    url = urlparse(reader.url)
    assert url.path == f"/source/{passage_id}", reader.url
    assert parse_qs(url.query)["collection"] == [COLLECTION], reader.url
    original = reader.locator("#annotation-source-text")
    expect(original).to_contain_text(evidence)
    expect(original).to_have_attribute("data-passage-id", str(passage_id))
    expect(original).to_have_attribute("data-collection", COLLECTION)
    original.screenshot(path=screenshot)
    reader.close()
    return passage_id


def verify_history(page: Page, history: list[dict[str, str]], passage_ids: list[int]) -> None:
    page.locator("#conversation-history > summary").click()
    turns = page.locator("#conversation-turns > li")
    expect(turns).to_have_count(len(history))
    for index, (turn, passage_id) in enumerate(zip(history, passage_ids, strict=True)):
        item = turns.nth(index)
        expect(item.locator(".conversation-question")).to_have_text(turn["question"])
        expect(item.locator(".conversation-answer")).to_have_text(turn["answer"])
        link = item.locator(f'.conversation-sources a[href^="/source/{passage_id}?"]')
        expect(link).to_be_visible()

    used_history = page.locator("#answer-area .answer-follow-up-history")
    used_history.locator("summary").click()
    expect(used_history.locator("li > strong")).to_have_text([turn["question"] for turn in history[:-1]])
    expect(used_history.locator("li > p")).to_have_text([turn["answer"] for turn in history[:-1]])


def verify_empty_conversation(page: Page) -> None:
    expect(page.locator("#collection-select")).to_have_value(COLLECTION)
    expect(page.locator("#question")).to_have_value("")
    expect(page.locator("#conversation-status")).to_have_attribute("data-state", "new")
    expect(page.locator("#conversation-history")).to_be_hidden()
    expect(page.locator("#conversation-turns > li")).to_have_count(0)
    expect(page.locator("#answer-area .answer-placeholder")).to_be_visible()
    expect(page.locator("#answer-area .answer-text, #answer-area a.source-card")).to_have_count(0)


def verify_standalone_question(page: Page, work: Path, label: str) -> None:
    payload = ask(page, FINAL_QUESTION, [], work / f"{label}.json")
    assert payload["sources"] == [], payload
    expect(page.locator("#answer-area .answer-follow-up-history")).to_have_count(0)
    page.locator("#answer-area").screenshot(path=work / f"{label}.png")


def run_browser(
    browser: Browser, base_url: str, document: Path, work: Path, errors: dict[str, list[str]]
) -> None:
    context = browser.new_context()
    watch_browser_errors(context, errors)
    page = context.new_page()
    page.goto(base_url, wait_until="domcontentloaded")
    import_document(page, document)
    verify_empty_conversation(page)

    history: list[dict[str, str]] = []
    passage_ids: list[int] = []
    for index, (question, evidence) in enumerate(TURNS, start=1):
        if history:
            page.locator("#answer-area .answer-follow-up").click()
            expect(page.locator("#question")).to_be_focused()
        label = f"turn-{index}"
        payload = ask(page, question, history, work / f"{label}.json")
        assert evidence in payload["answer"], payload
        passage_ids.append(verify_citation(page, payload, evidence, work / f"{label}-source.png"))
        history.append({"question": question, "answer": payload["answer"]})
        expect(page.locator("#conversation-status")).to_contain_text(f"{index} 轮问答")
        page.locator("#answer-area").screenshot(path=work / f"{label}.png")
        print(f"第 {index} 轮「{question}」通过，已打开原文片段 {passage_ids[-1]}。", flush=True)
    assert len(set(passage_ids)) == len(TURNS), passage_ids
    verify_history(page, history, passage_ids)
    page.locator("#conversation-panel").screenshot(path=work / "conversation-history.png")
    page.locator("#answer-area").screenshot(path=work / "applied-history.png")

    page.locator("#question").fill("待清除的草稿")
    page.locator("#new-conversation-button").click()
    verify_empty_conversation(page)
    page.locator("#conversation-panel").screenshot(path=work / "new-conversation.png")
    verify_standalone_question(page, work, "after-reset")

    fresh_context = browser.new_context()
    watch_browser_errors(fresh_context, errors)
    fresh_page = fresh_context.new_page()
    fresh_page.goto(base_url, wait_until="domcontentloaded")
    fresh_page.locator("#collection-select").select_option(COLLECTION)
    verify_empty_conversation(fresh_page)
    verify_standalone_question(fresh_page, work, "fresh-context")
    print("会话重置和新浏览器上下文验证通过，两次独立提问均无历史和来源。", flush=True)


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="followup-context-smoke-"))
    print(f"验证记录与截图保存在 {work}", flush=True)
    document = work / "方案说明.md"
    headings = ("推荐", "活动", "限制")
    document.write_text(
        "\n\n".join(f"## {heading}\n\n{evidence}" for heading, (_, evidence) in zip(headings, TURNS, strict=True)),
        encoding="utf-8",
    )
    port = available_port()
    base_url = f"http://127.0.0.1:{port}"
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        environment.pop(name, None)

    log_path = work / "uvicorn.log"
    errors: dict[str, list[str]] = {"console.error": [], "pageerror": [], "HTTP 5xx": []}
    with log_path.open("w", encoding="utf-8") as log:
        server = start_server(port, environment, log)
        try:
            wait_for_server(server, base_url, log_path)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    run_browser(browser, base_url, document, work, errors)
                finally:
                    browser.close()
        finally:
            stop_server(server)
            write_json(work / "browser-errors.json", errors)
    assert not any(errors.values()), errors
    print("浏览器 console.error、pageerror 和 HTTP 5xx 均为零。")


if __name__ == "__main__":
    main()
