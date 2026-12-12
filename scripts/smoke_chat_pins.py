#!/usr/bin/env python3
"""用隔离的知识库副本，通过浏览器验证问答收藏和引用定位。"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
WORK_PARENT = ROOT / ".tmp"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        help="已有知识库 SQLite 文件（默认使用仓库样例；也可由 LOCAL_RAG_DB 指定）",
    )
    parser.add_argument(
        "--collection",
        default="default",
        help="已有知识库名称；省略时使用 default",
    )
    parser.add_argument(
        "--question",
        help="可选的检索问题；省略时从所选知识库的首条原文构造本地摘录问题",
    )
    return parser.parse_args()


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def snapshot_database(
    source: Path | None,
    destination: Path,
    collection_name: str,
    supplied_question: str | None,
) -> tuple[str, str, int, str, int, int]:
    """创建测试库副本并返回安全的问答种子。"""
    from local_rag.storage import Collection

    if source is None:
        if not SAMPLE.is_file():
            raise RuntimeError(f"找不到冒烟测试样例资料：{SAMPLE}")
        root_collection = Collection(destination)
        if collection_name != "default":
            root_collection.create_collection(collection_name)
        selected = root_collection.for_collection(collection_name)
        from local_rag.ingest import import_path

        imported = import_path(selected, SAMPLE)
        if imported["errors"] or not imported["imported"]:
            raise RuntimeError("无法将内置样例资料导入临时知识库。")
    else:
        if not source.is_file():
            raise RuntimeError(f"找不到已有知识库数据库：{source}")

        source_uri = f"{source.resolve().as_uri()}?mode=ro"
        try:
            with sqlite3.connect(source_uri, uri=True) as original:
                with sqlite3.connect(destination) as snapshot:
                    original.backup(snapshot)
        except sqlite3.Error as error:
            raise RuntimeError(f"无法读取知识库数据库：{error}") from error

        root_collection = Collection(destination)
        try:
            selected = root_collection.for_collection(collection_name)
        except (KeyError, ValueError) as error:
            raise RuntimeError(f"副本中找不到知识库：{collection_name}") from error

    counts = selected.counts()
    if not counts["documents"] or not counts["passages"]:
        raise RuntimeError(f"知识库“{collection_name}”没有可检索的文档和原文段落。")
    with selected._connect() as connection:
        row = connection.execute(
            """SELECT p.id, p.content, p.location FROM passages p
               JOIN documents d ON d.id=p.document_id
               WHERE d.collection_id=? ORDER BY p.id LIMIT 1""",
            (selected._collection_id(connection),),
        ).fetchone()
    if row is None or not str(row["content"]).strip():
        raise RuntimeError(f"知识库“{collection_name}”没有可检索的原文段落。")
    seed = str(row["content"]).strip()
    question = supplied_question or f"请根据资料回答：{seed[:1200]}"
    return (
        question,
        seed[:480],
        int(row["id"]),
        str(row["location"]),
        counts["documents"],
        counts["passages"],
    )


def wait_for_server(server: subprocess.Popen[bytes], base_url: str) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("隔离的本地工作台启动失败。")
        try:
            with urlopen(f"{base_url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError("等待隔离的本地工作台启动超时。")


def start_server(port: int, environment: dict[str, str]) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [
            sys.executable, "-m", "uvicorn", "local_rag.web:create_app",
            "--factory", "--host", "127.0.0.1", "--port", str(port),
        ],
        cwd=ROOT,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def stop_server(server: subprocess.Popen[bytes]) -> None:
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def main() -> int:
    args = parse_args()
    WORK_PARENT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="chat-pins-smoke-", dir=WORK_PARENT))
    snapshot = work / "collection.sqlite3"
    server: subprocess.Popen[bytes] | None = None
    try:
        source = args.db or (
            Path(os.environ["LOCAL_RAG_DB"]).expanduser()
            if os.environ.get("LOCAL_RAG_DB")
            else None
        )
        (
            question,
            expected_excerpt,
            expected_passage_id,
            expected_location,
            document_count,
            passage_count,
        ) = snapshot_database(
            source, snapshot, args.collection, args.question
        )
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(snapshot)
        for name in (
            "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
        ):
            environment.pop(name, None)

        server = start_server(port, environment)
        wait_for_server(server, base_url)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#ask-form").wait_for(state="visible")
                page.locator("#collection-select").select_option(args.collection)

                page.locator("#question").fill(question)
                page.locator("#ask-button").click()
                page.locator(".answer-text").wait_for(state="visible", timeout=30_000)
                answer = page.locator(".answer-text").inner_text()
                assert answer.strip(), "知识库没有返回回答"
                assert expected_excerpt, "无法从知识库取得引用摘录"

                pin_toggle = page.locator("#chat-pin-toggle-button")
                pin_toggle.click()
                pin_toggle.filter(has_text="取消收藏").wait_for()

                home_pins = page.locator("#chat-pins-home-list")
                card = home_pins.locator(".chat-pin-card").filter(has_text=question)
                card.wait_for(state="visible")
                card.locator(".chat-pin-open-button").click()
                opened_answer = page.locator("#chat-pin-open-answer")
                opened_answer.wait_for(state="visible")
                assert answer in opened_answer.inner_text(), "收藏项未还原原回答"

                source_links = opened_answer.locator(".chat-pin-source-link")
                expected_source_path = f"/source/{expected_passage_id}"
                source_link = None
                for index in range(source_links.count()):
                    candidate = source_links.nth(index)
                    candidate_url = candidate.get_attribute("href") or ""
                    if urlparse(candidate_url).path == expected_source_path:
                        source_link = candidate
                        break
                assert source_link is not None, "收藏引用未指向本次提问命中的原文段落"
                source_url = source_link.get_attribute("href")
                assert source_url, "收藏回答没有来源链接"
                source_link.click()
                page.wait_for_url("**/source/**")
                location = page.locator(".source-location")
                location.wait_for(state="visible")
                assert location.inner_text() == expected_location, "引用未定位到预期原文位置"
                assert expected_excerpt in page.locator(".source-transcript pre").inner_text(), (
                    "引用未定位到所收藏回答对应的原文段落"
                )
                assert urlparse(page.url).path == urlparse(source_url).path
                assert urlparse(page.url).path == expected_source_path
                assert parse_qs(urlparse(page.url).query).get("collection") == [args.collection], (
                    "引用打开时未保留知识库范围"
                )

                page.go_back(wait_until="domcontentloaded")
                if not opened_answer.is_visible():
                    card = home_pins.locator(".chat-pin-card").filter(has_text=question)
                    card.wait_for(state="visible")
                    card.locator(".chat-pin-open-button").click()
                opened_answer.wait_for(state="visible")
                assert answer in opened_answer.inner_text(), "返回收藏项后原回答不可用"
                card.locator(".chat-pin-remove-button").click()
                card.wait_for(state="detached")
                assert home_pins.locator(".chat-pin-card").count() == 0, "取消收藏后首页仍显示收藏项"
                opened_answer = page.locator("#chat-pin-open-answer")
                opened_answer.wait_for(state="visible")
                assert answer in opened_answer.inner_text(), "取消收藏删除了当前原回答"
                remaining_sources = opened_answer.locator(".chat-pin-source-link")
                remaining_source = None
                for index in range(remaining_sources.count()):
                    candidate = remaining_sources.nth(index)
                    candidate_url = candidate.get_attribute("href") or ""
                    if urlparse(candidate_url).path == expected_source_path:
                        remaining_source = candidate
                        break
                assert remaining_source is not None, "取消收藏后原回答的来源链接不可用"
                remaining_source.click()
                page.wait_for_url("**/source/**")
                assert page.locator(".source-location").inner_text() == expected_location
                assert expected_excerpt in page.locator(".source-transcript pre").inner_text(), (
                    "取消收藏后来源文档不可访问"
                )
            finally:
                browser.close()

        print(
            "通过：已在隔离知识库副本中完成提问、收藏回看、引用定位、"
            "取消收藏后原回答与来源仍可访问。"
        )
        print(
            f"验证范围：{document_count} 份文档、{passage_count} 个段落；"
            "仅输出计数与状态，不输出库名或原文。"
        )
        return 0
    finally:
        if server is not None:
            stop_server(server)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
