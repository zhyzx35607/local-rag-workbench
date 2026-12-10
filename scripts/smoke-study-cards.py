#!/usr/bin/env python3
"""Create, reopen, navigate, and export a source-linked study deck."""

from __future__ import annotations

import argparse
import csv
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
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from local_rag.answer import generation_config  # noqa: E402 — 直接运行脚本时先加入仓库路径
from local_rag.storage import Collection  # noqa: E402 — 同上

SAMPLE = ROOT / "examples" / "study_cards" / "water_cycle.md"


def cli_command() -> list[str]:
    executable = shutil.which("rag-workbench") or shutil.which("local-rag")
    return [executable] if executable else [sys.executable, "-m", "local_rag.cli"]


def run_cli(args: list[str], environment: dict[str, str], input_text: str | None = None) -> str:
    result = subprocess.run(
        [*cli_command(), *args],
        check=False,
        capture_output=True,
        text=True,
        input=input_text,
        env=environment,
        timeout=120,
    )
    if result.returncode:
        stderr = result.stderr.strip()
        for variable in ("LOCAL_RAG_API_KEY", "OPENAI_API_KEY"):
            secret = environment.get(variable)
            if secret:
                stderr = stderr.replace(secret, "[已隐藏]")
        raise RuntimeError(f"CLI 命令失败（{result.returncode}）：{stderr}")
    return result.stdout


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request(
    base_url: str,
    path: str,
    payload: dict | None = None,
    *,
    method: str | None = None,
    timeout: int = 10,
) -> tuple[object, str]:
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    outgoing = Request(urljoin(base_url, path), data=data, headers=headers, method=method)
    with urlopen(outgoing, timeout=timeout) as response:
        body = response.read().decode("utf-8")
        content_type = response.headers.get("Content-Type", "")
    if "json" in content_type and body:
        return json.loads(body), content_type
    return body, content_type


def verify_browser(base_url: str, deck: dict) -> bool:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(base_url, wait_until="networkidle")
        collection_select = page.locator("#collection-select")
        if collection_select.is_disabled():
            raise AssertionError("Workspace did not load its collections")
        collection_select.select_option(deck["collection"])
        page.get_by_role("button", name="学习卡片").click()
        page.locator(".study-deck-open").filter(has_text=deck["topic"]).click()
        cards = page.locator(".study-card")
        if not cards.count():
            raise AssertionError("Saved deck did not open in the study-card screen")
        first_card = cards.first
        first_card.get_by_role("button", name="显示答案").click()
        answer = first_card.locator("textarea").input_value()
        if not answer.strip():
            raise AssertionError("Opened deck displayed an empty answer")
        source = first_card.locator(".study-card-source-link").first
        if not source.count():
            raise AssertionError("Revealed answer has no supporting source link")
        source_url = urljoin(base_url, source.get_attribute("href"))
        source_page = browser.new_page()
        source_page.goto(source_url, wait_until="domcontentloaded")
        if not source_page.locator(".source-transcript pre").inner_text().strip():
            raise AssertionError("Source link opened without its supporting passage")

        pending_count = sum(card["status"] != "known" for card in deck["cards"])
        page.locator("#study-card-filter").select_option("review")
        if page.locator("#study-card-list .study-card").count() != pending_count:
            raise AssertionError("Review filter did not show exactly the pending cards")
        page.locator("#study-card-start-practice").click()
        page.locator("#study-card-practice-card").get_by_role("button", name="显示答案").click()
        page.locator("#study-card-practice-card").get_by_role("button", name="已掌握").click()
        page.locator("#study-card-practice-complete").wait_for()
        page.locator("#study-card-edit-deck").click()
        if page.locator("#study-card-list .study-card").count():
            raise AssertionError("A mastered card remained in the review filter")
        browser.close()
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="使用真实模型端点验证学习卡片生成、出处与复习流程")
    parser.parse_args()
    configured_model = generation_config()
    if configured_model is None:
        parser.error(
            "请先配置可用的 LOCAL_RAG_BASE_URL 和 LOCAL_RAG_MODEL（或 OPENAI_BASE_URL 和 OPENAI_MODEL）；本冒烟验证不使用固定响应代替模型生成。"
        )
    environment = os.environ.copy()
    with tempfile.TemporaryDirectory(prefix="study-cards-smoke-", dir=ROOT) as temporary:
        temporary_path = Path(temporary)
        database = temporary_path / "study-cards.sqlite3"
        tsv_path = temporary_path / "water-cycle.tsv"
        markdown_path = temporary_path / "water-cycle.md"
        environment["LOCAL_RAG_DB"] = str(database)
        run_cli(["collection", "create", "study-smoke"], environment)
        run_cli(["collection", "add", "study-smoke", str(SAMPLE)], environment)
        indexed = Collection(database, "study-smoke").documents()
        if len(indexed) != 1 or indexed[0]["title"] != SAMPLE.name:
            raise AssertionError(f"Sample document was not ingested: {indexed}")

        create_command = [
            "study", "create", "--collection", "study-smoke", "--source", SAMPLE.name,
            "--topic", "water cycle evaporation condensation", "--count", "4",
        ]
        created = json.loads(run_cli(create_command, environment))
        deck_id = created["id"]
        card_count = len(created["cards"])
        if not card_count:
            raise AssertionError("模型未生成任何学习卡片")
        for card in created["cards"]:
            if not card["question"].strip() or not card["answer"].strip() or not card["sources"]:
                raise AssertionError("模型生成的卡片缺少问题、答案或原文出处")
        run_cli([
            "study", "export", deck_id, "--collection", "study-smoke",
            "--format", "tsv", "--out", str(tsv_path),
        ], environment)
        run_cli([
            "study", "export", deck_id, "--collection", "study-smoke",
            "--format", "markdown", "--out", str(markdown_path),
        ], environment)
        if not tsv_path.is_file() or not markdown_path.is_file():
            raise AssertionError("CLI did not write both deck exports")
        with tsv_path.open(encoding="utf-8", newline="") as exported:
            tsv_rows = list(csv.reader(exported, delimiter="\t"))
        if len(tsv_rows) != card_count or any(len(row) != 2 for row in tsv_rows):
            raise AssertionError(f"Anki TSV rows do not match the saved deck: {tsv_rows}")
        if not all("The Water Cycle" in row[1] for row in tsv_rows):
            raise AssertionError("Anki records are missing their source references")
        markdown = markdown_path.read_text(encoding="utf-8")
        if "The Water Cycle" not in markdown or "/source/" not in markdown:
            raise AssertionError("Markdown export is missing source citations")

        port = available_port()
        base_url = f"http://127.0.0.1:{port}/"
        server = subprocess.Popen(
            [*cli_command(), "serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=environment,
        )
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"Workspace exited with status {server.returncode}")
                try:
                    request(base_url, "/api/status?collection=study-smoke")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("Workspace did not become ready")

            page, content_type = request(base_url, "/")
            if "text/html" not in content_type or "show-study-cards-view" not in page:
                raise AssertionError("Study-card navigation is missing from the workspace")
            reopened, _ = request(base_url, f"/api/study-cards/{deck_id}?{urlencode({'collection': 'study-smoke'})}")
            if len(reopened["cards"]) != card_count:
                raise AssertionError("Deck did not reopen with the saved card records")
            first_card = reopened["cards"][0]
            reopened, _ = request(
                base_url,
                f"/api/study-cards/{deck_id}/cards/{first_card['id']}?{urlencode({'collection': 'study-smoke'})}",
                {
                    "question": first_card["question"] + " (reviewed)",
                    "answer": first_card["answer"],
                    "status": "kept",
                },
                method="PUT",
            )
            if not reopened["cards"][0]["question"].endswith("(reviewed)"):
                raise AssertionError("Edited question was not saved")
            practice_input = "".join("\nk\n" for _ in reopened["cards"])
            run_cli(
                ["study", "practice", deck_id, "--collection", "study-smoke"],
                environment,
                input_text=practice_input,
            )
            practiced, _ = request(
                base_url,
                f"/api/study-cards/{deck_id}?{urlencode({'collection': 'study-smoke'})}",
            )
            if any(card["status"] != "known" for card in practiced["cards"]):
                raise AssertionError("Terminal practice did not persist known-card marks")
            run_cli([
                "study", "export", deck_id, "--collection", "study-smoke",
                "--format", "tsv", "--out", str(tsv_path),
            ], environment)
            with tsv_path.open(encoding="utf-8", newline="") as exported:
                tsv_rows = list(csv.reader(exported, delimiter="\t"))
            if not tsv_rows or not tsv_rows[0][0].endswith("(reviewed)"):
                raise AssertionError("CLI export did not include the saved card edit")
            for card in reopened["cards"]:
                if not card["answer"].strip() or not card["sources"]:
                    raise AssertionError(f"Card has no answer or supporting passage: {card}")
                source, source_type = request(base_url, card["sources"][0]["url"])
                if "text/html" not in source_type or card["sources"][0]["title"] not in source:
                    raise AssertionError("Saved source link did not open its original passage")
            browser_checked = verify_browser(base_url, reopened)
            if not browser_checked:
                print("未安装 Playwright；已通过 HTTP 实际检查运行中的界面、API 和出处页面。")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
    print("真实模型学习卡片冒烟验证通过：已导入资料、生成卡片、打开出处、保存编辑与掌握状态，并核对 UTF-8 导出。")


if __name__ == "__main__":
    main()
