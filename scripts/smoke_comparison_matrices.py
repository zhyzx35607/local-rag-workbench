#!/usr/bin/env python3
"""通过真实网页 API 验收比较表导入、出处、编辑和下载。"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "comparison_matrices"
# Keep the product documents explicit so nearby audit notes are not imported
# and treated as another comparison source.
SOURCE_FILES = tuple(
    EXAMPLES / name
    for name in ("澄海检索.md", "松竹协同.md", "星舟知识库.md")
)
COLLECTION = "matrix-smoke"
UNSUPPORTED = "未找到依据"
STARTUP_ATTEMPTS = 3
# The workbench imports DuckDB and the full FastAPI route set before it binds
# the listening socket.  Cold CI runners can take longer than a short probe
# timeout even though the server starts normally.
STARTUP_TIMEOUT_SECONDS = 90
STARTUP_LOG_LIMIT_BYTES = 64 * 1024
FAILURE_LOG_TAIL_BYTES = 4 * 1024


def model_environment() -> tuple[dict[str, str], str | None]:
    environment = os.environ.copy()
    configured = any(
        environment.get(name)
        for name in (
            "LOCAL_RAG_BASE_URL", "OPENAI_BASE_URL", "OPENAI_API_BASE",
            "LOCAL_RAG_API_KEY", "OPENAI_API_KEY",
        )
    )
    if configured:
        return environment, environment.get("LOCAL_RAG_MODEL") or environment.get("OPENAI_MODEL") or "已配置模型"

    try:
        with urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as response:
            models = json.loads(response.read().decode("utf-8")).get("models", [])
    except (OSError, URLError, TimeoutError, json.JSONDecodeError):
        return environment, None
    if not models:
        return environment, None
    name = str(models[0].get("name", "")).strip()
    if not name:
        return environment, None
    environment["LOCAL_RAG_BASE_URL"] = "http://127.0.0.1:11434"
    environment["LOCAL_RAG_MODEL"] = name
    return environment, name


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def call_api(base_url: str, route: str, method: str = "GET", payload: dict | None = None):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        urljoin(base_url, route),
        data=body,
        headers={"Accept": "application/json", "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urlopen(request, timeout=120) as response:
            return response.read(), response.headers
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"网页 API {method} {route} 返回 HTTP {error.code}：{detail}") from error


def json_api(base_url: str, route: str, method: str = "GET", payload: dict | None = None) -> dict:
    body, _ = call_api(base_url, route, method, payload)
    return json.loads(body.decode("utf-8"))


def expect_matrix_response(page, matrix_id: str, method: str, suffix: str = ""):
    expected_path = f"/api/comparison-matrices/{matrix_id}{suffix}"
    return page.expect_response(
        lambda response: response.request.method == method
        and urlsplit(response.url).path == expected_path,
        timeout=120_000,
    )


def require_success_response(response, action: str) -> None:
    if not response.ok:
        raise RuntimeError(f"{action}失败：网页 API 返回 HTTP {response.status}")


def wait_for_personal_cell_save(page, answer: str) -> None:
    page.wait_for_function(
        """(expectedAnswer) => {
          const row = document.querySelectorAll('tbody tr')[2];
          const input = row?.querySelector('.comparison-cell-input');
          const save = row?.querySelector('.comparison-cell-save');
          return input?.value === expectedAnswer
            && save?.textContent.trim() === '保存此格'
            && !save.disabled
            && Boolean(row?.querySelector('.comparison-origin-personal'));
        }""",
        arg=answer,
        timeout=120_000,
    )


def wait_for_comparison_open(page) -> None:
    page.wait_for_function(
        "document.querySelector('#compare-feedback')?.textContent.trim() === "
        "'已打开已保存的比较表，可编辑单格并保存。'",
        timeout=120_000,
    )


def log_text(log_file, limit: int | None = None) -> str:
    log_file.flush()
    log_file.seek(0, os.SEEK_END)
    size = log_file.tell()
    if limit is not None:
        log_file.seek(max(0, size - limit))
    else:
        log_file.seek(0)
    return log_file.read().decode("utf-8", errors="replace")


def stop_server(server: subprocess.Popen) -> None:
    if server.poll() is not None:
        return
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def start_server(environment: dict[str, str]):
    failures = []
    for attempt in range(1, STARTUP_ATTEMPTS + 1):
        port = available_port()
        base_url = f"http://127.0.0.1:{port}/"
        server_log = tempfile.TemporaryFile(mode="w+b")
        server = subprocess.Popen(
            [sys.executable, "-m", "local_rag.cli", "serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT,
            env=environment,
            stdout=server_log,
            stderr=subprocess.STDOUT,
        )
        expected_startup = f"Uvicorn running on http://127.0.0.1:{port}"
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        startup_identity = False
        problem = "网页工作台未报告预期的监听地址"

        while time.monotonic() < deadline:
            if server.poll() is not None:
                problem = f"网页工作台启动进程退出，退出码为 {server.returncode}"
                break
            if expected_startup in log_text(server_log, STARTUP_LOG_LIMIT_BYTES):
                startup_identity = True
                break
            time.sleep(0.1)

        if startup_identity:
            try:
                page, _ = call_api(base_url, "")
            except (OSError, URLError, TimeoutError, RuntimeError) as error:
                problem = f"已启动的网页工作台未通过页面探测：{error}"
            else:
                if b"comparison-matrix-list" in page and server.poll() is None:
                    return server, server_log, base_url
                problem = "监听地址没有返回比较表页面，或工作台进程已退出"
        elif time.monotonic() >= deadline:
            problem = f"网页工作台在 {STARTUP_TIMEOUT_SECONDS} 秒内未就绪"

        stop_server(server)
        diagnostic = log_text(server_log, FAILURE_LOG_TAIL_BYTES).strip()
        server_log.close()
        failures.append(
            f"第 {attempt} 次尝试使用端口 {port} 失败：{problem}"
            + (f"\n启动日志末尾：\n{diagnostic}" if diagnostic else "")
        )

    raise RuntimeError("网页工作台启动失败，已更换端口重试。\n" + "\n".join(failures))


def main() -> None:
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description="通过真实网页验证比较表和来源链路")
    parser.add_argument(
        "--retrieval-only",
        action="store_true",
        help="不调用配置模型，只验证检索依据、保存、出处和导出",
    )
    args = parser.parse_args()
    environment, model_name = model_environment()
    if args.retrieval_only:
        model_name = None
    missing_sources = [path.name for path in SOURCE_FILES if not path.is_file()]
    if missing_sources:
        raise RuntimeError(f"缺少比较表示例资料：{missing_sources}")
    with tempfile.TemporaryDirectory(prefix=".smoke-comparison-matrices-", dir=ROOT) as directory:
        environment["LOCAL_RAG_DB"] = str(Path(directory) / "collection.sqlite3")
        server, server_log, base_url = start_server(environment)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                page.set_default_timeout(180_000)
                page.goto(base_url, wait_until="domcontentloaded")
                page.locator("#collection-select").wait_for(state="visible")
                page.wait_for_function("!document.querySelector('#collection-select').disabled")

                page.locator("#new-collection-name").fill(COLLECTION)
                page.locator("#create-collection-form button[type=submit]").click()
                page.wait_for_function(
                    "document.querySelector('#collection-select').value === "
                    f"{json.dumps(COLLECTION)}"
                )
                for path in SOURCE_FILES:
                    page.locator("#folder-path").fill(str(path))
                    page.locator("#import-button").click()
                    page.locator("#import-feedback").wait_for(state="visible", timeout=180_000)
                    if page.locator("#import-feedback").get_attribute("data-kind") != "success":
                        raise RuntimeError(f"界面导入失败：{path.name}：{page.locator('#import-feedback').inner_text()}")

                documents = json_api(base_url, f"api/documents?collection={COLLECTION}")["documents"]
                by_title = {document["title"]: document for document in documents}
                expected_titles = {path.name for path in SOURCE_FILES}
                if set(by_title) != expected_titles or len(by_title) != len(SOURCE_FILES):
                    raise RuntimeError(f"三份方案资料没有全部导入：{sorted(by_title)}")

                dimensions = ["采购价格（人民币）", "部署方式", "服务期限"]
                for title in sorted(expected_titles):
                    option = page.locator("#compare-source-picker label").filter(has_text=title).locator("input")
                    option.check()
                page.locator(".compare-dimension-input").nth(0).fill(dimensions[0])
                page.locator("#compare-question").fill("请比较各方案的采购价格（人民币）、部署方式和服务期限。")
                if model_name:
                    page.locator("#compare-synthesize").check()
                else:
                    page.locator("#compare-synthesize").uncheck()
                page.locator("#compare-button").click()
                page.locator("#comparison-result").wait_for(state="visible", timeout=180_000)
                page.locator(".comparison-matrix-item").first.wait_for(state="visible")
                page.locator(".comparison-cell-input").nth(0).wait_for(state="visible")
                page.wait_for_function(
                    "document.querySelectorAll('.comparison-cell-input').length === 9",
                    timeout=180_000,
                )
                created = json_api(base_url, "api/comparison-matrices?collection=" + COLLECTION)["matrices"][0]
                created = json_api(
                    base_url,
                    f"api/comparison-matrices/{created['id']}?collection={COLLECTION}",
                )
                if created.get("dimensions") != dimensions:
                    raise RuntimeError(f"界面编辑的比较维度没有保存：{created.get('dimensions')}")
                if model_name and created.get("mode") != "llm":
                    raise RuntimeError(f"已配置模型“{model_name}”未完成比较生成：{created.get('notice')}")
                if not model_name and created.get("mode") != "evidence":
                    raise RuntimeError(f"检索模式未按预期生成比较表：{created.get('mode')}")
                rows = {row["dimension"]: row for row in created.get("rows", [])}
                if set(rows) != set(dimensions):
                    raise RuntimeError(f"比较表缺少维度：{sorted(rows)}")
                duration = rows["服务期限"]["cells"]
                if len(duration) != 3 or any(
                    cell["answer"] != UNSUPPORTED or cell["origin"] != "missing" or cell["sources"]
                    for cell in duration
                ):
                    raise RuntimeError(f"未披露的服务期限应明确留空：{duration}")

                cited_cells = [
                    cell
                    for dimension in dimensions[:2]
                    for cell in rows[dimension]["cells"]
                    if cell.get("sources")
                ]
                if not cited_cells:
                    raise RuntimeError("价格和部署方式没有返回原文引用")
                unsupported_claims = [
                    (dimension, cell["document_title"])
                    for dimension in dimensions[:2]
                    for cell in rows[dimension]["cells"]
                    if cell["answer"] != UNSUPPORTED and not cell.get("sources")
                ]
                if unsupported_claims:
                    raise RuntimeError(f"有结论的单元格缺少原文出处：{unsupported_claims}")
                citation_link = page.locator(".source-comparison-citations a.source-card").first
                if not citation_link.count():
                    raise RuntimeError("比较表界面没有显示可打开的原文引用")
                source = cited_cells[0]["sources"][0]
                citation_href = citation_link.get_attribute("href")
                expected_citation_href = f'{source["url"]}#annotation-source-text'
                if citation_href != expected_citation_href:
                    raise RuntimeError("界面首个来源链接与比较表中的引用记录不一致")
                with context.expect_page() as source_page_info:
                    citation_link.click()
                source_page = source_page_info.value
                source_page.wait_for_load_state("domcontentloaded")
                location = source_page.locator(".source-location")
                transcript = source_page.locator(".source-transcript")
                if not location.count() or not transcript.count():
                    raise RuntimeError("点击原文引用后，没有打开包含位置和原文片段的页面")
                excerpt_prefix = " ".join(str(source["excerpt"]).split())[:80]
                if excerpt_prefix and excerpt_prefix not in " ".join(transcript.inner_text().split()):
                    raise RuntimeError("原文定位页的摘录与比较表引用内容不一致")
                source_page.close()

                personal_document = created["rows"][2]["cells"][0]["document_id"]
                unsaved_draft = "此草稿只用于确认保存另一格时仍保留。"
                page.locator(".comparison-cell-input").nth(1).fill(unsaved_draft)
                first_personal_answer = "服务期限由我补充为 90 天。"
                personal_cell = page.locator("tbody tr").nth(2).locator(".comparison-cell-input").first
                personal_cell.fill(first_personal_answer)
                with expect_matrix_response(page, created["id"], "PATCH", "/cells") as save_response:
                    page.locator("tbody tr").nth(2).locator(".comparison-cell-save").first.click()
                require_success_response(save_response.value, "保存个人补充")
                wait_for_personal_cell_save(page, first_personal_answer)
                if page.locator(".comparison-cell-input").nth(1).input_value() != unsaved_draft:
                    raise RuntimeError("保存单格后，其他未保存的输入草稿丢失")
                with expect_matrix_response(page, created["id"], "GET") as open_response:
                    page.locator(".comparison-matrix-item").first.click()
                require_success_response(open_response.value, "重新打开比较表")
                wait_for_comparison_open(page)
                page.locator("tbody tr").nth(2).locator(".comparison-cell-input").first.wait_for(state="visible")
                page.locator("tbody tr").nth(2).locator(".comparison-origin-personal").first.wait_for(state="visible")
                if page.locator(".comparison-cell-input").nth(1).input_value() == unsaved_draft:
                    raise RuntimeError("未保存草稿在重新打开比较表后错误地保留")
                second_personal_answer = "服务期限由我再次补充为 120 天。"
                personal_cell = page.locator("tbody tr").nth(2).locator(".comparison-cell-input").first
                personal_cell.fill(second_personal_answer)
                with expect_matrix_response(page, created["id"], "PATCH", "/cells") as save_response:
                    page.locator("tbody tr").nth(2).locator(".comparison-cell-save").first.click()
                require_success_response(save_response.value, "再次保存个人补充")
                wait_for_personal_cell_save(page, second_personal_answer)
                with expect_matrix_response(page, created["id"], "GET") as open_response:
                    page.locator(".comparison-matrix-item").first.click()
                require_success_response(open_response.value, "再次打开比较表")
                wait_for_comparison_open(page)
                page.locator("tbody tr").nth(2).locator(".comparison-origin-personal").first.wait_for(state="visible")
                reopened = json_api(
                    base_url,
                    f"api/comparison-matrices/{created['id']}?collection={COLLECTION}",
                )
                personal = next(
                    cell for cell in reopened["rows"][2]["cells"]
                    if cell["document_id"] == personal_document
                )
                if (
                    personal["answer"] != second_personal_answer
                    or personal["origin"] != "personal"
                    or personal["generated_origin"] != "missing"
                ):
                    raise RuntimeError("重新打开后编辑的个人补充未能保存或保留标记")

                with page.expect_download() as markdown_download:
                    page.locator("#download-comparison-markdown").click()
                markdown_file = Path(directory) / "matrix.md"
                markdown_download.value.save_as(markdown_file)
                markdown_bytes = markdown_file.read_bytes()
                with page.expect_download() as csv_download:
                    page.locator("#download-comparison-csv").click()
                csv_file = Path(directory) / "matrix.csv"
                csv_download.value.save_as(csv_file)
                csv_bytes = csv_file.read_bytes()
                export_route = f"api/comparison-matrices/{created['id']}/export?collection={COLLECTION}"
                markdown_api_bytes, markdown_headers = call_api(
                    base_url, f"{export_route}&format=markdown"
                )
                csv_api_bytes, csv_headers = call_api(
                    base_url, f"{export_route}&format=csv"
                )
                markdown = markdown_bytes.decode("utf-8")
                csv_text = csv_bytes.decode("utf-8")
                reader = csv.DictReader(io.StringIO(csv_text, newline=""))
                csv_rows = list(reader)
                supported_csv_rows = [
                    row for row in csv_rows if row["内容来源"] in {"原文依据", "仅检索依据"}
                ]
                missing_csv_rows = [
                    row for row in csv_rows if row["比较维度"] == "服务期限" and row["内容来源"] == "未找到"
                ]
                personal_csv_rows = [
                    row for row in csv_rows if row["内容来源"].startswith("个人补充")
                ]
                if (
                    any(dimension not in markdown for dimension in dimensions)
                    or any(title not in markdown for title in expected_titles)
                    or second_personal_answer not in markdown
                    or "个人补充" not in markdown or "[1]" not in markdown
                    or markdown.count("](") < len(cited_cells)
                    or reader.fieldnames != ["比较维度", "资料", "结论", "内容来源", "来源编号", "原文位置", "原文片段", "来源链接"]
                    or {row["比较维度"] for row in csv_rows} != set(dimensions)
                    or {row["资料"] for row in csv_rows} != expected_titles
                    or len(csv_rows) != 9
                    or not supported_csv_rows
                    or any(not row["来源编号"] or not row["原文片段"] or not row["来源链接"] for row in supported_csv_rows)
                    or not any("[1]" in row["来源编号"] for row in supported_csv_rows)
                    or len(missing_csv_rows) != 2
                    or any(row["结论"] != UNSUPPORTED or row["来源编号"] or row["来源链接"] for row in missing_csv_rows)
                    or len(personal_csv_rows) != 1
                    or personal_csv_rows[0]["结论"] != second_personal_answer
                    or personal_csv_rows[0]["来源编号"]
                    or markdown_bytes != markdown_api_bytes
                    or csv_bytes != csv_api_bytes
                    or "attachment" not in markdown_headers.get("Content-Disposition", "")
                    or f'filename="comparison-matrix-{created["id"]}.md"'
                    not in markdown_headers.get("Content-Disposition", "")
                    or "attachment" not in csv_headers.get("Content-Disposition", "")
                    or f'filename="comparison-matrix-{created["id"]}.csv"'
                    not in csv_headers.get("Content-Disposition", "")
                ):
                    raise RuntimeError("Markdown 或 CSV 下载内容缺少来源编号、缺失标记或个人补充标记")
                browser.close()
        finally:
            stop_server(server)
            server_log.close()

    if model_name:
        print(f"真实网页矩阵流程通过；已使用配置模型：{model_name}。")
    else:
        print("真实网页矩阵流程通过；当前未配置模型，验证了检索依据和来源链路。")
    print("三份资料已导入，服务期限留空，个人补充重开后保留，引用页与 Markdown、CSV 下载均通过。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"比较矩阵 smoke 失败：{error}", file=sys.stderr)
        raise SystemExit(1) from error
