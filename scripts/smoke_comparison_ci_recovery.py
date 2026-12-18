#!/usr/bin/env python3
"""Exercise comparison creation, citations, and exports in an isolated browser run."""

from __future__ import annotations

import csv
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "comparison-ci-recovery"
STARTUP_TIMEOUT_SECONDS = 90
REQUEST_TIMEOUT_SECONDS = 180
MODEL_ENVIRONMENT_KEYS = (
    "LOCAL_RAG_BASE_URL",
    "LOCAL_RAG_MODEL",
    "LOCAL_RAG_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_API_BASE",
    "OPENAI_MODEL",
    "OPENAI_API_KEY",
)
SOURCES = {
    "北辰方案.md": "# 北辰方案\n\n## 年度费用\n北辰方案每用户每年收费 140 美元。\n\n## 部署方式\n北辰方案部署在客户自有机房。\n",
    "青禾方案.md": "# 青禾方案\n\n## 年度费用\n青禾方案每用户每年收费 95 美元。\n\n## 部署方式\n青禾方案部署在供应商托管云端。\n",
}
DIMENSIONS = ("年度费用", "部署方式")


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
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return response.read(), response.headers
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"API {method} {route} returned HTTP {error.code}: {detail}") from error


def json_api(base_url: str, route: str, method: str = "GET", payload: dict | None = None) -> dict:
    body, _ = call_api(base_url, route, method, payload)
    value = json.loads(body.decode("utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"API {method} {route} did not return a JSON object")
    return value


def clean_environment(work: Path) -> dict[str, str]:
    environment = os.environ.copy()
    for name in MODEL_ENVIRONMENT_KEYS:
        environment.pop(name, None)
    environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


def start_server(work: Path, environment: dict[str, str]):
    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"
    log_file = (work / "serve.log").open("wb")
    server = None
    try:
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "local_rag.cli",
                "serve",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=ROOT,
            env=environment,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        last_error = ""
        while time.monotonic() < deadline:
            if server.poll() is not None:
                log_file.flush()
                raise RuntimeError(
                    f"工作台启动时退出（退出码 {server.returncode}）："
                    f"{(work / 'serve.log').read_text(encoding='utf-8', errors='replace')}"
                )
            try:
                with urlopen(base_url, timeout=2) as response:
                    page = response.read()
                if b"comparison-matrix-list" in page:
                    return server, log_file, base_url
                last_error = "服务未返回比较工作台页面"
            except (OSError, URLError, TimeoutError) as error:
                last_error = str(error)
            time.sleep(0.1)
        raise RuntimeError(f"工作台未在 {STARTUP_TIMEOUT_SECONDS} 秒内启动：{last_error}")
    except BaseException:
        stop_server(server)
        log_file.close()
        raise


def stop_server(server: subprocess.Popen | None) -> None:
    if server is None or server.poll() is not None:
        return
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=10)


def write_diagnostics(
    work: Path,
    state: dict,
    exit_code: int,
    error: BaseException | None = None,
) -> None:
    failure_traceback = "".join(traceback.format_exception(error)) if error is not None else None
    if failure_traceback is not None:
        (work / "traceback.log").write_text(failure_traceback, encoding="utf-8")
    log_path = work / "serve.log"
    if log_path.is_file():
        state["serve_log_tail"] = log_path.read_text(encoding="utf-8", errors="replace")[-12000:]
    diagnostic = {
        "result": "失败" if error is not None else "通过",
        "exit_code": exit_code,
        "command": "uv run --no-sync python scripts/smoke_comparison_ci_recovery.py",
        "process_argv": [sys.executable, *sys.argv],
        "failure": f"{type(error).__name__}: {error}" if error is not None else None,
        "traceback": failure_traceback,
        "console_errors": state.get("console_errors", []),
        "page_errors": state.get("page_errors", []),
        "http_5xx": state.get("http_5xx", []),
        "page_url": state.get("page_url"),
        "screenshot": state.get("screenshot"),
        "screenshot_error": state.get("screenshot_error"),
        "serve_log_tail": state.get("serve_log_tail", ""),
    }
    (work / "diagnostics.json").write_text(
        json.dumps(diagnostic, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def compare_response(response, action: str) -> None:
    if not response.ok:
        body = response.text()
        raise RuntimeError(f"{action} failed (HTTP {response.status}): {body[:1000]}")


def close_browser_session(context, browser) -> None:
    if context is not None:
        try:
            context.close()
        finally:
            if browser is not None:
                browser.close()
    elif browser is not None:
        browser.close()


def run_browser_flow(work: Path, base_url: str, state: dict) -> dict:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = None
        context = None
        page = None
        try:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)

            def record_page(page) -> None:
                page.on(
                    "console",
                    lambda message: state["console_errors"].append(message.text)
                    if message.type == "error"
                    else None,
                )
                page.on("pageerror", lambda error: state["page_errors"].append(str(error)))
                page.on(
                    "response",
                    lambda response: state["http_5xx"].append(
                        {"status": response.status, "url": response.url}
                    )
                    if response.status >= 500
                    else None,
                )

            context.on("page", record_page)
            page = context.new_page()
            page.set_default_timeout(REQUEST_TIMEOUT_SECONDS * 1000)
            page.goto(base_url, wait_until="domcontentloaded")
            page.locator("#collection-select").wait_for(state="visible")
            page.wait_for_function("!document.querySelector('#collection-select').disabled")

            page.locator("#new-collection-name").fill(COLLECTION)
            page.locator("#create-collection-form button[type=submit]").click()
            page.wait_for_function(
                "document.querySelector('#collection-select').value === "
                f"{json.dumps(COLLECTION)}"
            )

            for filename in SOURCES:
                page.locator("#folder-path").fill(str(work / filename))
                with page.expect_response(
                    lambda response: response.request.method == "POST"
                    and urlsplit(response.url).path == "/api/import",
                    timeout=REQUEST_TIMEOUT_SECONDS * 1000,
                ) as import_response:
                    page.locator("#import-button").click()
                compare_response(import_response.value, f"Import {filename}")
                page.wait_for_function(
                    "document.querySelector('#import-feedback')?.dataset.kind === 'success'"
                )

            documents = json_api(
                base_url, f"api/documents?{urlencode({'collection': COLLECTION})}"
            ).get("documents", [])
            by_title = {document.get("title"): document for document in documents}
            if set(by_title) != set(SOURCES) or len(documents) != len(SOURCES):
                raise RuntimeError(f"Expected two imported Markdown documents, got {sorted(by_title)}")

            for title in SOURCES:
                option = (
                    page.locator("#compare-source-picker label")
                    .filter(has_text=title)
                    .locator("input")
                )
                option.check()
            page.locator("#compare-question").fill("比较两份方案的年度费用和部署方式。")
            dimensions = page.locator(".compare-dimension-input")
            dimensions.nth(0).fill(DIMENSIONS[0])
            dimensions.nth(1).fill(DIMENSIONS[1])
            while dimensions.count() > len(DIMENSIONS):
                page.locator(".compare-dimension-row").last.locator("button").click()
            page.locator("#compare-synthesize").uncheck()

            with page.expect_response(
                lambda response: response.request.method == "POST"
                and urlsplit(response.url).path == "/api/comparison-matrices",
                timeout=REQUEST_TIMEOUT_SECONDS * 1000,
            ) as create_response:
                page.locator("#compare-button").click()
            compare_response(create_response.value, "Create evidence comparison")
            page.locator("#comparison-result").wait_for(state="visible")
            page.wait_for_function(
                "document.querySelectorAll('.comparison-cell-input').length === 4",
                timeout=REQUEST_TIMEOUT_SECONDS * 1000,
            )
            state["page_url"] = page.url
            state["screenshot"] = "comparison-table.png"
            page.screenshot(path=str(work / state["screenshot"]), full_page=True)

            created = create_response.value.json()
            matrix_id = created.get("id")
            if not matrix_id:
                raise RuntimeError(f"Comparison response did not contain an ID: {created}")
            detail = json_api(
                base_url,
                f"api/comparison-matrices/{matrix_id}?{urlencode({'collection': COLLECTION})}",
            )
            if detail.get("mode") != "evidence" or detail.get("dimensions") != list(DIMENSIONS):
                raise RuntimeError(
                    f"Comparison did not use the expected evidence mode and dimensions: "
                    f"mode={detail.get('mode')}, dimensions={detail.get('dimensions')}"
                )
            if {item.get("title") for item in detail.get("documents", [])} != set(SOURCES):
                raise RuntimeError("Saved comparison does not contain both imported documents")
            displayed_table = page.locator(".source-comparison-grid").evaluate(
                """table => ({
                  documents: [...table.tHead.rows[0].cells].slice(1).map(cell => cell.textContent.trim()),
                  rows: [...table.tBodies[0].rows].map(row => ({
                    dimension: row.querySelector('th').textContent.trim(),
                    answers: [...row.querySelectorAll('.comparison-cell-input')].map(input => input.value),
                  })),
                })"""
            )
            expected_documents = [item["title"] for item in detail["documents"]]
            expected_rows = [
                {
                    "dimension": row["dimension"],
                    "answers": [cell["answer"] for cell in row["cells"]],
                }
                for row in detail["rows"]
            ]
            (work / "comparison.json").write_text(
                json.dumps(detail, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            (work / "displayed-table.json").write_text(
                json.dumps(displayed_table, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            if displayed_table != {"documents": expected_documents, "rows": expected_rows}:
                raise RuntimeError("网页比较表与已保存的数据不一致")
            cited_cells = [
                cell
                for row in detail.get("rows", [])
                for cell in row.get("cells", [])
                if cell.get("sources")
            ]
            if not cited_cells:
                raise RuntimeError("Evidence comparison did not return any source citations")
            for document in detail["documents"]:
                document_cells = [
                    cell for cell in cited_cells if cell["document_id"] == document["id"]
                ]
                if not document_cells:
                    raise RuntimeError(f"比较表缺少资料来源：{document['title']}")
                citation = document_cells[0]["sources"][0]
                link = page.locator(".source-comparison-citations a.source-card").filter(
                    has=page.locator(".result-document", has_text=document["title"])
                ).first
                link.wait_for(state="visible")
                if link.get_attribute("href") != citation.get("url"):
                    raise RuntimeError("网页引用地址与已保存的证据不一致")
                with context.expect_page() as source_page_info:
                    link.click()
                source_page = source_page_info.value
                source_page.wait_for_load_state("domcontentloaded")
                location = source_page.locator(".source-location")
                transcript = source_page.locator(".source-transcript")
                if not location.count() or not transcript.count():
                    raise RuntimeError("引用未打开对应的来源位置和原文")
                excerpt_prefix = " ".join(str(citation.get("excerpt", "")).split())[:60]
                if excerpt_prefix and excerpt_prefix not in " ".join(transcript.inner_text().split()):
                    raise RuntimeError("打开的来源原文与引用摘录不一致")
                source_page.close()

            markdown_path = work / "comparison.md"
            csv_path = work / "comparison.csv"
            with page.expect_download() as markdown_download:
                page.locator("#download-comparison-markdown").click()
            markdown_download.value.save_as(markdown_path)
            with page.expect_download() as csv_download:
                page.locator("#download-comparison-csv").click()
            csv_download.value.save_as(csv_path)

            export_route = f"api/comparison-matrices/{matrix_id}/export"
            markdown_api, _ = call_api(
                base_url,
                f"{export_route}?{urlencode({'collection': COLLECTION, 'format': 'markdown'})}",
            )
            csv_api, _ = call_api(
                base_url,
                f"{export_route}?{urlencode({'collection': COLLECTION, 'format': 'csv'})}",
            )
            markdown_bytes = markdown_path.read_bytes()
            csv_bytes = csv_path.read_bytes()
            (work / "export-api.md").write_bytes(markdown_api)
            (work / "export-api.csv").write_bytes(csv_api)
            if not markdown_bytes or markdown_bytes != markdown_api:
                raise RuntimeError("Browser Markdown download differs from its export API response")
            if not csv_bytes or csv_bytes != csv_api:
                raise RuntimeError("Browser CSV download differs from its export API response")
            markdown = markdown_bytes.decode("utf-8")
            csv_rows = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8"), newline="")))
            expected_exports = {
                (row["dimension"], title, answer)
                for row in displayed_table["rows"]
                for title, answer in zip(expected_documents, row["answers"], strict=True)
            }
            exported_rows = {
                (row["比较维度"], row["资料"], row["结论"])
                for row in csv_rows
            }
            if exported_rows != expected_exports or len(csv_rows) != len(expected_exports):
                raise RuntimeError("CSV 导出内容与网页比较表不一致")
            visible_text = [*expected_documents]
            for row in displayed_table["rows"]:
                visible_text.append(row["dimension"])
                visible_text.extend(row["answers"])
            if any(value and value not in markdown for value in visible_text):
                raise RuntimeError("Markdown 导出内容与网页比较表不一致")
            return detail
        except Exception:
            if page is not None:
                try:
                    state["page_url"] = page.url
                    page.screenshot(path=str(work / "failure.png"), full_page=True)
                    state["screenshot"] = "failure.png"
                except Exception as screenshot_error:
                    state["screenshot_error"] = str(screenshot_error)
            raise
        finally:
            close_browser_session(context, browser)


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="smoke-comparison-ci-recovery-"))
    for filename, content in SOURCES.items():
        (work / filename).write_text(content, encoding="utf-8")
    state = {"console_errors": [], "page_errors": [], "http_5xx": []}
    server = None
    server_log = None
    failure = None
    try:
        environment = clean_environment(work)
        server, server_log, base_url = start_server(work, environment)
        matrix = run_browser_flow(work, base_url, state)
        if state["console_errors"] or state["page_errors"] or state["http_5xx"]:
            raise RuntimeError(
                "Browser diagnostics detected console errors, page errors, or HTTP 5xx responses"
            )
        print(
            "通过：真实浏览器完成资料集创建、资料导入、证据比较、来源定位及 Markdown/CSV 下载。"
        )
        print(f"比较表 ID：{matrix['id']}；使用证据模式，未调用模型。")
    except Exception as error:
        failure = error
    finally:
        stop_server(server)
        if server_log is not None:
            server_log.flush()
            server_log.close()
            state["serve_log_tail"] = (work / "serve.log").read_text(
                encoding="utf-8", errors="replace"
            )[-12000:]
        exit_code = 1 if failure is not None else 0
        write_diagnostics(work, state, exit_code, failure)
        print(f"验收产物已保留：{work}")

    if failure is not None:
        print(f"比较 CI 恢复冒烟失败：{failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
