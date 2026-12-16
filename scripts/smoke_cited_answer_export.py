#!/usr/bin/env python3
"""通过真实浏览器验证 Markdown 答案卡下载及原文出处回跳。"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "answer_export" / "退款须知.md"
MODEL_FIXTURE = ROOT / "examples" / "answer_export" / "local-model-fixture" / "model.json"
COLLECTION = "答案卡冒烟验证"
QUESTION = "未拆封商品购买后多少天内可以申请退款？"
EXPECTED_LOCATION = "Heading: 退款须知 › 申请期限 · line 5"
EXPECTED_EXCERPT = "未拆封商品自购买之日起 30 天内可申请退款。退货前请保留订单号并联系客服。"

def load_model_fixture() -> dict[str, str]:
    fixture = json.loads(MODEL_FIXTURE.read_text(encoding="utf-8"))
    if not all(isinstance(fixture.get(key), str) for key in ("model", "answer_template")):
        raise ValueError(f"本地模型替身配置无效：{MODEL_FIXTURE}")
    return fixture


@contextmanager
def fixture_model_server(fixture: dict[str, str]):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.path != "/v1/chat/completions":
                self.send_error(404)
                return

            request_body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if request_body.get("model") != fixture["model"]:
                self.send_error(400, "Unexpected fixture model")
                return
            user_prompt = next(
                (
                    message.get("content", "")
                    for message in request_body.get("messages", [])
                    if message.get("role") == "user"
                ),
                "",
            )
            source_pattern = re.compile(
                r"(?m)^\[(\d+)\] ([^\n]+)\n([^\n]+)"
            )
            source = next(
                (
                    match
                    for match in source_pattern.finditer(user_prompt)
                    if EXPECTED_LOCATION in match.group(2)
                    and EXPECTED_EXCERPT in match.group(3)
                ),
                None,
            )
            if QUESTION not in user_prompt or source is None:
                self.send_error(400, "Expected the question and refund source evidence in the prompt")
                return

            citation_number = source.group(1)
            content = fixture["answer_template"].format(citation=citation_number)
            response = json.dumps(
                {"choices": [{"message": {"content": content}}]},
                ensure_ascii=False,
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, _format: str, *_args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_server(server: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"工作台启动失败；服务日志：{log[-4000:] or '无输出'}")
        try:
            with urlopen(f"{base_url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    raise RuntimeError(f"等待工作台启动超时；服务日志：{log[-4000:] or '无输出'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="通过真实浏览器验证带引用答案的 Markdown 导出和原文回跳")
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        help="将临时资料、数据库、日志、截图、下载文件和结果 JSON 保存在此目录",
    )
    arguments = parser.parse_args()

    from playwright.sync_api import sync_playwright

    if not SAMPLE.is_file():
        raise FileNotFoundError(f"找不到样例资料：{SAMPLE}")

    fixture = load_model_fixture()
    if arguments.evidence_dir:
        work = arguments.evidence_dir.resolve()
        work.mkdir(parents=True, exist_ok=True)
        existing_results = [
            work / "验收结果.json",
            work / "答案卡.md",
            work / "回答页面.png",
        ]
        if any(path.exists() for path in existing_results):
            raise FileExistsError(f"验收证据目录已有结果文件：{work}")
    else:
        work = Path(tempfile.mkdtemp(prefix="answer-export-smoke-"))
    document = work / SAMPLE.name
    document.write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    port = available_port()
    base_url = f"http://127.0.0.1:{port}"
    log_path = work / "uvicorn.log"
    environment = os.environ.copy()
    environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
    for name in (
        "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY",
        "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
    ):
        environment.pop(name, None)
    environment["LOCAL_RAG_BASE_URL"] = ""
    environment["LOCAL_RAG_MODEL"] = fixture["model"]

    with fixture_model_server(fixture) as model_url:
        environment["LOCAL_RAG_BASE_URL"] = model_url
        with log_path.open("w", encoding="utf-8") as log:
            server = subprocess.Popen(
                [
                    sys.executable, "-m", "uvicorn", "local_rag.web:create_app",
                    "--factory", "--host", "127.0.0.1", "--port", str(port),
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
                    context = browser.new_context(accept_downloads=True)
                    page = context.new_page()
                    page.goto(base_url, wait_until="domcontentloaded")
                    page.locator("#ask-form").wait_for(state="visible")

                    # 使用真实空间选择器和上传界面导入临时 UTF-8 中文资料。
                    page.locator("#new-collection-name").fill(COLLECTION)
                    page.locator('#create-collection-form button[type="submit"]').click()
                    page.locator("#collection-select").wait_for(state="visible")
                    page.wait_for_function(
                        "([selector, value]) => document.querySelector(selector).value === value",
                        arg=["#collection-select", COLLECTION],
                    )
                    page.locator("#upload-file").set_input_files(str(document))
                    page.locator("#import-button").click()
                    page.locator("#import-feedback").wait_for(state="visible", timeout=60_000)
                    feedback = page.locator("#import-feedback").inner_text()
                    assert "已添加 1 份文档" in feedback, feedback

                    page.locator("#question").fill(QUESTION)
                    with page.expect_response("**/api/ask") as ask_response:
                        page.locator("#ask-button").click()
                    answer_payload = ask_response.value.json()
                    assert answer_payload["mode"] == "llm", answer_payload
                    page.locator(".answer-text").wait_for(state="visible", timeout=30_000)
                    page.locator(".answer-export-button").first.wait_for(state="visible")
                    answer = page.locator(".answer-text").inner_text()
                    assert "【模拟模型回答】" in answer and "30 天内" in answer, answer
                    source_title = page.locator(".source-card .result-document").first.inner_text()

                    # 点击问答卡片的导出入口，并核对实际下载文件。
                    page.locator("#question").fill("尚未提交的新问题，不应改变已有回答的答案卡。")
                    with page.expect_response("**/api/answer-export") as response_info:
                        with page.expect_download(timeout=15_000) as download_info:
                            page.get_by_role("button", name="下载 Markdown 答案卡", exact=True).click()
                    downloaded = work / "答案卡.md"
                    download = download_info.value
                    assert download.suggested_filename == "answer-note.md"
                    download.save_as(downloaded)
                    export_response = response_info.value
                    assert export_response.ok
                    assert "attachment" in export_response.headers["content-disposition"]
                    assert downloaded.read_bytes() == export_response.body()
                    markdown = downloaded.read_text(encoding="utf-8")
                    plain_answer = re.sub(r"\[(\d+)\]\(<https?://[^>]+>\)", r"[\1]", markdown)
                    assert QUESTION in markdown and answer in plain_answer
                    assert "尚未提交的新问题" not in markdown
                    assert f"知识库空间：** {COLLECTION}" in markdown
                    assert source_title == document.name
                    assert source_title in markdown and EXPECTED_EXCERPT in markdown

                    source_entries = re.findall(
                        r"^\[(\d+)\] \[([^\]]+)\]\(<(https?://[^>]+)>\) — (.+)$",
                        markdown,
                        flags=re.MULTILINE,
                    )
                    source_entry = next(
                        (
                            entry for entry in source_entries
                            if entry[1] == source_title and entry[3] == EXPECTED_LOCATION
                        ),
                        None,
                    )
                    assert source_entry, "答案卡没有将资料位置链接到预期出处"
                    citation_number, _, source_url, location = source_entry
                    inline_citations = re.findall(
                        r"\[(\d+)\]\(<(https?://[^>]+)>\)", markdown
                    )
                    assert inline_citations == [(citation_number, source_url)], (
                        "答案中的引用链接与出处列表没有指向同一资料片段"
                    )
                    assert (
                        f"[{citation_number}] [{source_title}](<{source_url}>) — {location}\n\n"
                        f"> {EXPECTED_EXCERPT}"
                    ) in markdown, "答案卡摘录与对应出处不一致或未包含完整原文"
                    parsed = urlparse(source_url)
                    assert parsed.netloc == urlparse(base_url).netloc
                    assert parse_qs(parsed.query).get("collection") == [COLLECTION]

                    # 用全新浏览器会话打开出处，并从原文页返回同一知识库空间。
                    source_context = browser.new_context()
                    source_page = source_context.new_page()
                    source_page.goto(source_url, wait_until="domcontentloaded")
                    assert source_title in source_page.title()
                    assert source_page.locator(".source-location").inner_text() == EXPECTED_LOCATION
                    assert source_page.locator(".source-transcript pre").inner_text() == EXPECTED_EXCERPT
                    assert COLLECTION in source_page.locator("body").inner_text()
                    source_page.get_by_role("link", name="← 返回资料工作台").click()
                    source_page.locator("#collection-select").wait_for(state="visible")
                    source_page.wait_for_function(
                        "([selector, value]) => document.querySelector(selector).value === value",
                        arg=["#collection-select", COLLECTION],
                    )
                    source_context.close()

                    # 默认空间不含该资料，错误空间参数也不能读取导入空间的引用。
                    default_status = page.request.get(f"{base_url}/api/status?collection=default")
                    assert default_status.ok and default_status.json()["passages"] == 0
                    wrong_space_url = parsed._replace(query=urlencode({"collection": "default"})).geturl()
                    assert page.request.get(wrong_space_url).status == 404

                    page.screenshot(path=str(work / "回答页面.png"), full_page=True)
                    page.locator("#collection-select").select_option("default")
                    page.wait_for_function(
                        "document.querySelectorAll('.answer-text, .answer-export-button').length === 0"
                    )

                    browser.close()
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)

    result = {
        "result": "通过",
        "application_entry": "python -m uvicorn local_rag.web:create_app --factory",
        "model_fixture_directory": str(MODEL_FIXTURE.parent.relative_to(ROOT)),
        "model": fixture["model"],
        "source": document.name,
        "question": QUESTION,
        "answer_mode": answer_payload["mode"],
        "download": downloaded.name,
        "download_bytes": downloaded.stat().st_size,
        "source_location": EXPECTED_LOCATION,
        "source_url": source_url,
        "collection_isolation": "通过",
        "answer_cleared_on_collection_switch": True,
    }
    (work / "验收结果.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"已通过真实页面导入、提问并下载 Markdown 答案卡：{downloaded}")
    print(f"已打开并核对同一资料空间的出处：{source_url}")
    print("已核对切换资料空间后清除旧回答及其导出入口。")
    print(f"已保留验收证据：{work}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
