#!/usr/bin/env python3
"""通过正式 CLI 和真实浏览器验证搜索的所选资料范围。"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

if TYPE_CHECKING:
    from playwright.sync_api import Page, Playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "所选资料搜索冒烟验证"
QUERY = "国内公务出差住宿报销上限"
TRAVEL_TITLES = ("星桥科技差旅住宿制度.md", "云岭制造差旅住宿制度.md")
MEETING_TITLE = "会议室使用须知.md"
NO_MATCH = "仅在所选资料中检索，没有匹配的原文片段。"
FIXTURES = (
    ROOT / "examples" / "document_scope" / TRAVEL_TITLES[0],
    ROOT / "examples" / "document_scope" / TRAVEL_TITLES[1],
    ROOT / "examples" / "question_source_filters" / MEETING_TITLE,
)


def run_in_temporary_environment(temporary_root: Path, evidence: Path) -> int:
    with tempfile.TemporaryDirectory(prefix="rag-selected-documents-environment-", dir=temporary_root) as temporary:
        work = Path(temporary)
        virtual_environment = work / "venv"
        cache = work / "cache"
        cache.mkdir()
        environment = os.environ.copy()
        if not environment.get("PLAYWRIGHT_BROWSERS_PATH") and sys.platform.startswith("linux"):
            browser_cache = Path(environment.get("XDG_CACHE_HOME") or Path.home() / ".cache")
            environment["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_cache / "ms-playwright")
        environment.update({
            "UV_PROJECT_ENVIRONMENT": str(virtual_environment),
            "UV_CACHE_DIR": str(cache / "uv"),
            "UV_PYTHON_INSTALL_DIR": str(cache / "python"),
            "XDG_CACHE_HOME": str(cache),
            "PYTHONPYCACHEPREFIX": str(cache / "pycache"),
            "PYTHONUNBUFFERED": "1",
            "TMPDIR": str(temporary_root), "TMP": str(temporary_root), "TEMP": str(temporary_root),
            "RAG_SELECTED_DOCUMENTS_EVIDENCE_DIR": str(evidence),
            "_RAG_SELECTED_DOCUMENTS_VENV": str(virtual_environment),
        })
        command = ["uv", "sync", "--dev", "--locked", "--no-editable", "--python", sys.executable]
        log_path = evidence / "install.log"
        print(f"安装当前检出：{shlex.join(command)}\n安装日志：{log_path}", flush=True)
        with log_path.open("w", encoding="utf-8") as log:
            log.write(f"$ {shlex.join(command)}\n")
            log.flush()
            installed = subprocess.run(
                command, cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT, timeout=600,
            )
        if installed.returncode:
            raise RuntimeError(f"临时环境安装失败：\n{log_path.read_text(encoding='utf-8')}")
        binary_directory = virtual_environment / ("Scripts" if os.name == "nt" else "bin")
        python = binary_directory / ("python.exe" if os.name == "nt" else "python")
        return subprocess.run(
            [str(python), str(Path(__file__).resolve())], cwd=ROOT, env=environment,
        ).returncode


def evidence_directory(temporary_root: Path) -> Path:
    configured = os.environ.get("RAG_SELECTED_DOCUMENTS_EVIDENCE_DIR")
    if configured:
        directory = Path(configured).expanduser()
        if not directory.is_absolute():
            directory = temporary_root / directory
        directory = directory.resolve()
        if not directory.is_relative_to(temporary_root):
            raise ValueError("RAG_SELECTED_DOCUMENTS_EVIDENCE_DIR 必须位于 TMPDIR 下。")
        directory.mkdir(parents=True, exist_ok=True)
        return directory
    return Path(tempfile.mkdtemp(prefix="rag-selected-documents-evidence-", dir=temporary_root))


def run_cli(cli: Path, arguments: list[str], environment: dict[str, str], evidence: Path) -> str:
    command = [str(cli), *arguments]
    result = subprocess.run(
        command, cwd=ROOT, env=environment, capture_output=True,
        text=True, encoding="utf-8", timeout=120,
    )
    with (evidence / "cli.log").open("a", encoding="utf-8") as log:
        log.write(f"$ {shlex.join(command)}\n{result.stdout}")
        if result.stderr:
            log.write(f"stderr:\n{result.stderr}")
        log.write(f"exit={result.returncode}\n\n")
    if result.returncode:
        raise RuntimeError(f"CLI 执行失败：{shlex.join(command)}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def verify_cli(
    cli: Path, fixtures: Path, environment: dict[str, str], evidence: Path,
) -> dict[str, int]:
    run_cli(cli, ["collection", "create", COLLECTION], environment, evidence)
    imported = json.loads(run_cli(
        cli, ["collection", "add", COLLECTION, str(fixtures)], environment, evidence,
    ))
    assert imported.get("imported") == 3 and not imported.get("errors"), imported
    listed = run_cli(cli, ["documents", "--collection", COLLECTION], environment, evidence)
    documents: dict[str, int] = {}
    for line in listed.splitlines():
        document_id, title, path = line.split("\t", 2)
        assert int(document_id) > 0 and title not in documents, line
        assert Path(path).resolve() == (fixtures / title).resolve(), line
        documents[title] = int(document_id)
    assert set(documents) == {fixture.name for fixture in FIXTURES}, documents

    arguments = ["search", QUERY, "--collection", COLLECTION]
    full = run_cli(cli, arguments, environment, evidence)
    assert all(amount in full for amount in ("500 元", "300 元")), full
    assert all(title in full for title in TRAVEL_TITLES), full
    assert MEETING_TITLE not in full, full
    single = run_cli(cli, [*arguments, "--source", TRAVEL_TITLES[0]], environment, evidence)
    assert f"检索范围：仅所选 1 份资料（{TRAVEL_TITLES[0]}）" in single, single
    assert "500 元" in single and "300 元" not in single, single
    assert TRAVEL_TITLES[0] in single and TRAVEL_TITLES[1] not in single, single
    multiple = run_cli(
        cli, [*arguments, "--source", TRAVEL_TITLES[0], "--source", TRAVEL_TITLES[1]],
        environment, evidence,
    )
    assert all(amount in multiple for amount in ("500 元", "300 元")), multiple
    expected_multiple_scope = f"检索范围：仅所选 2 份资料（{'、'.join(TRAVEL_TITLES)}）"
    assert expected_multiple_scope in multiple, multiple
    assert all(title in multiple for title in TRAVEL_TITLES), multiple
    assert MEETING_TITLE not in multiple, multiple
    unrelated = run_cli(cli, [*arguments, "--source", MEETING_TITLE], environment, evidence)
    assert f"检索范围：仅所选 1 份资料（{MEETING_TITLE}）" in unrelated, unrelated
    assert NO_MATCH in unrelated, unrelated
    assert all(value not in unrelated for value in (*TRAVEL_TITLES, "500 元", "300 元")), unrelated
    print("通过：CLI 全库、单选、多选及无关资料零命中，documents 输出可解析。", flush=True)
    return documents


def browser_executable(playwright: Playwright) -> Path:
    expected = Path(playwright.chromium.executable_path)
    if expected.is_file():
        return expected
    cache = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or Path.home() / ".cache" / "ms-playwright")
    patterns = (
        "chromium-*/chrome-linux64/chrome",
        "chromium-*/chrome-linux/chrome",
        "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
        "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
        "chromium-*/chrome-win/chrome.exe",
    )
    for pattern in patterns:
        for candidate in sorted(cache.glob(pattern), reverse=True):
            if candidate.is_file():
                return candidate
    configured = shutil.which("chromium") or shutil.which("chromium-browser")
    if configured:
        return Path(configured)
    raise RuntimeError("未找到已安装的 Chromium；本脚本不会下载浏览器。")


def wait_for_server(server: subprocess.Popen[bytes], base: str, log: Path) -> None:
    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError(f"工作台启动失败：\n{log.read_text(encoding='utf-8')}")
        try:
            with urlopen(f"{base}/api/status", timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError(f"等待工作台启动超时；服务日志：{log}")


def select_documents(page: Page, titles: tuple[str, ...], documents: dict[str, int]) -> None:
    from playwright.sync_api import expect

    page.locator("#question-source-search").fill("")
    for checkbox in page.locator("#question-source-options input").all():
        if checkbox.is_checked():
            checkbox.uncheck()
    for title in titles:
        page.locator("#question-source-search").fill(title)
        page.locator(f'#question-source-options input[value="{documents[title]}"]').check()
    page.locator("#question-source-search").fill("")
    expect(page.locator("#question-source-summary")).to_have_text(f"当前范围：仅所选 {len(titles)} 份资料")
    expect(page.locator(".question-source-selected-list button")).to_have_count(len(titles))
    for title in titles:
        expect(page.locator(f'#question-source-options input[value="{documents[title]}"]')).to_be_checked()
    actual_ids = page.evaluate("() => window.questionSourceFilters.documentIds()")
    expected_ids = sorted(documents[title] for title in titles)
    assert actual_ids is not None and sorted(actual_ids) == expected_ids, actual_ids


def search_in_browser(
    page: Page, selected: tuple[str, ...] | None, documents: dict[str, int], evidence: Path, name: str,
) -> None:
    from playwright.sync_api import expect

    page.locator("#search-query").fill(QUERY)
    with page.expect_response(
        lambda response: urlparse(response.url).path == "/api/search"
        and response.request.method == "GET",
        timeout=30_000,
    ) as pending:
        page.locator("#search-button").click()
    response = pending.value
    assert response.ok, f"HTTP {response.status}: {response.text()}"
    payload = response.json()
    (evidence / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    scope = payload["source_scope"]
    titles = set(documents) if selected is None else set(selected)
    assert scope["mode"] == ("all" if selected is None else "selected"), scope
    assert {item["title"] for item in scope["documents"]} == titles, scope
    assert scope["document_count"] == len(titles), scope
    if selected is None:
        assert scope["document_ids"] is None, scope
    else:
        assert set(scope["document_ids"]) == {documents[title] for title in selected}, scope
    results = payload["results"]
    assert all(result["title"] in titles for result in results), payload
    assert scope["result_count"] == len(results), scope
    assert set(scope["matched_document_ids"]) == {result["document_id"] for result in results}, scope
    expect(page.locator("#search-button")).to_be_enabled()
    actual_scope = page.locator("#search-scope")
    expect(actual_scope).to_be_visible()
    expect(actual_scope).to_contain_text("整个知识库" if selected is None else f"仅所选 {len(selected)} 份资料")
    for title in titles:
        expect(actual_scope).to_contain_text(title)
    rendered = page.locator("#search-results")
    if selected == (MEETING_TITLE,):
        assert not results and not scope["matched_document_ids"], payload
        expect(rendered).to_contain_text("当前检索范围内没有匹配的原文片段")
        expect(rendered).to_contain_text("不会自动搜索范围外的资料")
        expect(rendered.locator(".result-card")).to_have_count(0)
        expect(rendered).not_to_contain_text("500 元")
        expect(rendered).not_to_contain_text("300 元")
    else:
        expected_titles = set(TRAVEL_TITLES) & titles
        assert {result["title"] for result in results} == expected_titles, payload
        expect(rendered.locator(".result-card")).to_have_count(len(results))
        for title, amount in zip(TRAVEL_TITLES, ("500 元", "300 元")):
            if title in expected_titles:
                expect(rendered).to_contain_text(title)
                expect(rendered).to_contain_text(amount)
            else:
                expect(rendered).not_to_contain_text(title)
                expect(rendered).not_to_contain_text(amount)
    page.locator(".search-panel").screenshot(path=str(evidence / f"{name}.png"))


def verify_browser(base: str, documents: dict[str, int], environment: dict[str, str], evidence: Path) -> None:
    from playwright.sync_api import expect, sync_playwright

    errors: dict[str, list[str]] = {"console_errors": [], "page_errors": [], "http_5xx": []}

    def watch_page(page: Page) -> None:
        page.on("console", lambda message: errors["console_errors"].append(message.text) if message.type == "error" else None)
        page.on("pageerror", lambda error: errors["page_errors"].append(str(error)))

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, executable_path=str(browser_executable(playwright)), env=environment,
            )
            try:
                context = browser.new_context(viewport={"width": 1440, "height": 1100})
                context.on("page", watch_page)
                context.on("response", lambda response: errors["http_5xx"].append(f"{response.status} {response.url}") if response.status >= 500 else None)
                context.route("**/favicon.ico", lambda route: route.fulfill(status=204, body=""))
                page = context.new_page()
                page.goto(base, wait_until="domcontentloaded")
                page.locator("#collection-select").select_option(label=COLLECTION)
                expect(page.locator("#question-source-options input")).to_have_count(3, timeout=30_000)
                expect(page.locator("#question-source-summary")).to_have_text("当前范围：整个知识库 · 共 3 份资料")
                expect(page.locator("#question-source-restore")).to_be_disabled()
                assert page.evaluate("() => window.questionSourceFilters.documentIds()") is None
                search_in_browser(page, None, documents, evidence, "01-all-documents")
                select_documents(page, (TRAVEL_TITLES[0],), documents)
                search_in_browser(page, (TRAVEL_TITLES[0],), documents, evidence, "02-single-document")
                select_documents(page, TRAVEL_TITLES, documents)
                search_in_browser(page, TRAVEL_TITLES, documents, evidence, "03-multiple-documents")
                select_documents(page, (MEETING_TITLE,), documents)
                search_in_browser(page, (MEETING_TITLE,), documents, evidence, "04-unrelated-document")

                select_documents(page, (TRAVEL_TITLES[0],), documents)
                search_in_browser(page, (TRAVEL_TITLES[0],), documents, evidence, "05-source-search")
                result = page.locator("#search-results .result-card").filter(has_text=TRAVEL_TITLES[0]).first
                with page.expect_popup() as pending:
                    result.click()
                reader = pending.value
                reader.wait_for_load_state("domcontentloaded")
                source_url = urlparse(reader.url)
                assert re.fullmatch(r"/source/[1-9]\d*", source_url.path), reader.url
                assert parse_qs(source_url.query).get("collection") == [COLLECTION], reader.url
                expect(reader.locator("#annotation-source-text")).to_contain_text("500 元")
                original = reader.get_by_role("link", name="打开原始文件")
                expect(original).to_be_visible()
                original_url = urlparse(original.get_attribute("href") or "")
                assert original_url.path == f"{source_url.path}/file", original_url
                assert parse_qs(original_url.query).get("collection") == [COLLECTION], original_url
                reader.screenshot(path=str(evidence / "06-source-reader.png"), full_page=True)
                reader.close()

                page.locator("#question-source-restore").click()
                expect(page.locator("#question-source-summary")).to_have_text("当前范围：整个知识库 · 共 3 份资料")
                expect(page.locator("#question-source-restore")).to_be_disabled()
                expect(page.locator("#question-source-options input:checked")).to_have_count(0)
                assert page.evaluate("() => window.questionSourceFilters.documentIds()") is None
                search_in_browser(page, None, documents, evidence, "07-restored-all-documents")
                context.close()
            finally:
                browser.close()
    finally:
        (evidence / "browser-errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=2), encoding="utf-8")
    assert not any(errors.values()), errors
    print("通过：浏览器单选、多选、零命中不越界、原文与原始文件入口、恢复全库；无浏览器错误或 HTTP 5xx。", flush=True)


def main() -> int:
    temporary_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser().resolve()
    temporary_root.mkdir(parents=True, exist_ok=True)
    evidence = evidence_directory(temporary_root)
    if os.environ.get("_RAG_SELECTED_DOCUMENTS_VENV") != sys.prefix:
        return run_in_temporary_environment(temporary_root, evidence)
    cli = Path(sys.executable).with_name("rag-workbench.exe" if os.name == "nt" else "rag-workbench")
    print(f"CLI：{cli}\n证据目录：{evidence}", flush=True)
    with tempfile.TemporaryDirectory(prefix="rag-selected-documents-", dir=temporary_root) as temporary:
        work = Path(temporary)
        fixtures = work / "fixtures"
        fixtures.mkdir()
        for fixture in FIXTURES:
            shutil.copy2(fixture, fixtures / fixture.name)
        cache = work / "cache"
        cache.mkdir()
        environment = os.environ.copy()
        environment.update({
            "LOCAL_RAG_DB": str(work / "workbench.sqlite3"),
            "XDG_CACHE_HOME": str(cache),
            "PYTHONPYCACHEPREFIX": str(cache / "pycache"),
            "PYTHONUNBUFFERED": "1",
            "TMPDIR": str(temporary_root), "TMP": str(temporary_root), "TEMP": str(temporary_root),
        })
        documents = verify_cli(cli, fixtures, environment, evidence)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        log_path = evidence / "server.log"
        with log_path.open("w", encoding="utf-8") as log:
            server = subprocess.Popen(
                [str(cli), "serve", "--host", "127.0.0.1", "--port", str(port), "--no-browser"],
                cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                wait_for_server(server, base, log_path)
                verify_browser(base, documents, environment, evidence)
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=10)
    print(f"所选资料搜索冒烟验证完成；截图和日志保留在 {evidence}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
