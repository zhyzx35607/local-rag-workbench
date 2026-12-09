"""通过真实工作台和浏览器验收资料目录及离线打开。"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from html import unescape
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, quote, urljoin, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples"
CURRENT_COLLECTION = "目录验收 & 项目甲"
OTHER_COLLECTION = "项目乙"


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _import_samples(environment: dict[str, str], name: str, path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "local_rag.cli", "collection", "add", name, str(path)],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    imported = json.loads(result.stdout)
    assert imported["imported"] == 1 and imported["errors"] == []


def _assert_source_page(page, source_url: str, included: str, excluded: str) -> None:
    response = page.request.get(source_url)
    assert response.status == 200
    body = response.text()
    assert included in body and excluded not in body


def _assert_server_stopped(port: int) -> None:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            raise AssertionError("工作台在离线验收时仍可连接")
    except OSError:
        pass


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="library-catalog-", dir=ROOT) as temporary:
        temp_path = Path(temporary)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(temp_path / "collection.sqlite3")
        policy_source = temp_path / "退款规则.md"
        policy_source.write_text(
            (SAMPLES / "collections" / "项目甲" / "退款规则.md")
            .read_text(encoding="utf-8")
            .strip()
            .replace("\n\n", "\n")
            + "\n资料说明 # "
            + "知识库资料可以整理为独立目录供离线分享。" * 50,
            encoding="utf-8",
        )
        _import_samples(environment, CURRENT_COLLECTION, SAMPLES / "docs")
        _import_samples(environment, CURRENT_COLLECTION, policy_source)
        _import_samples(environment, OTHER_COLLECTION, SAMPLES / "collections" / "项目乙")

        port = _port()
        base_url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "local_rag.web:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )
        try:
            startup_deadline = time.monotonic() + 60
            while time.monotonic() < startup_deadline:
                if server.poll() is not None:
                    raise RuntimeError("工作台启动失败")
                try:
                    with urlopen(base_url, timeout=3) as response:
                        assert response.status == 200
                    break
                except (URLError, TimeoutError):
                    time.sleep(0.1)
            else:
                raise RuntimeError("等待工作台启动超时")

            catalog_path = temp_path / "资料目录.html"
            source_urls: list[str] = []
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page(accept_downloads=True)
                page.goto(base_url)
                page.locator("#collection-select").select_option(CURRENT_COLLECTION)

                count = page.locator("#document-catalog-count")
                expect(count).to_have_text("共 2 份资料", timeout=30_000)
                rows = page.locator("#document-list .document-row")
                expect(rows).to_have_count(2)
                policy_row = rows.filter(has_text="退款规则.md")
                expect(policy_row).to_have_count(1)
                expect(policy_row.locator(".document-summary")).to_contain_text("30 天")
                policy_summary = policy_row.locator(".document-summary").inner_text()
                assert len(policy_summary) == 801 and policy_summary.endswith("…")
                assert "知识库资料可以整理为独立目录供离线分享。" in policy_summary

                search = page.locator("#document-catalog-search")
                search.fill("退款规则")
                expect(rows).to_have_count(1)
                expect(rows.first.locator(".document-title")).to_have_text("退款规则.md")
                search.fill("5 个工作日")
                expect(rows).to_have_count(0)
                search.fill("refund")
                expect(rows).to_have_count(1)
                expect(rows.first.locator(".document-title")).to_have_text("refund-policy.md")
                search.fill("REFUND")
                expect(rows).to_have_count(1)
                search.fill("")

                policy_link = policy_row.locator(".document-source-link")
                policy_url = urljoin(base_url, policy_link.get_attribute("href"))
                _assert_source_page(page, policy_url, "30 天内", "7 天内")
                with page.expect_popup() as source_popup:
                    policy_link.click()
                source_page = source_popup.value
                source_page.wait_for_load_state("domcontentloaded")
                assert "30 天内" in source_page.locator("body").inner_text()
                assert "7 天内" not in source_page.locator("body").inner_text()
                source_page.close()

                page.locator("#collection-select").select_option(OTHER_COLLECTION)
                expect(count).to_have_text("共 1 份资料")
                expect(rows).to_have_count(1)
                other_row = rows.filter(has_text="退款规则.md")
                expect(other_row.locator(".document-summary")).to_contain_text("7 天")
                other_url = urljoin(
                    base_url, other_row.locator(".document-source-link").get_attribute("href")
                )
                _assert_source_page(page, other_url, "7 天内", "30 天内")

                page.locator("#collection-select").select_option(CURRENT_COLLECTION)
                expect(count).to_have_text("共 2 份资料")
                expect(rows).to_have_count(2)
                search.fill("refund")
                expect(rows).to_have_count(1)
                with page.expect_download() as download_info:
                    page.locator("#export-document-catalog-button").click()
                download = download_info.value
                assert download.suggested_filename.endswith(".html")
                download.save_as(catalog_path)
                assert catalog_path.is_file()

                export_url = (
                    "/api/documents/catalog/export?collection="
                    f"{quote(CURRENT_COLLECTION, safe='')}"
                )
                export_response = page.request.get(urljoin(base_url, export_url))
                assert export_response.status == 200
                assert "attachment" in export_response.headers["content-disposition"]
                assert catalog_path.read_bytes() == export_response.body()

                exported_html = catalog_path.read_text(encoding="utf-8")
                assert "refund-policy.md" in exported_html
                assert "退款规则.md" in exported_html
                assert "Unused items may be returned" in exported_html
                assert "项目甲的商品" in exported_html and "30 天内" in exported_html
                assert "项目乙" not in exported_html and "7 天内" not in exported_html
                assert str(ROOT) not in exported_html and str(temp_path) not in exported_html
                source_urls = [
                    unescape(link)
                    for link in re.findall(r'<a href="([^"]+)"', exported_html)
                ]
                assert len(source_urls) == 2
                for source_url in source_urls:
                    parsed = urlsplit(source_url)
                    assert (parsed.scheme, parsed.netloc) == ("http", f"127.0.0.1:{port}")
                    assert parse_qs(parsed.query) == {"collection": [CURRENT_COLLECTION]}
                    assert "source" in parsed.path
                _assert_source_page(page, source_urls[0], "Unused items", "7 天内")
                _assert_source_page(page, source_urls[1], "30 天内", "7 天内")
                browser.close()

                server.terminate()
                server.wait(timeout=5)
                _assert_server_stopped(port)
                try:
                    with urlopen(source_urls[0], timeout=1):
                        raise AssertionError("工作台来源链接在服务停止后仍可访问")
                except URLError:
                    pass

                offline_browser = playwright.chromium.launch()
                context = offline_browser.new_context(offline=True)
                network_requests: list[str] = []
                context.on(
                    "request",
                    lambda request: network_requests.append(request.url)
                    if request.url.startswith(("http://", "https://"))
                    else None,
                )
                offline_page = context.new_page()
                offline_page.goto(catalog_path.as_uri())
                entries = offline_page.locator(".entry")
                expect(entries).to_have_count(2)
                expect(offline_page.locator("#count")).to_have_text("2")
                expect(offline_page.locator("body")).to_contain_text("项目甲的商品")
                expect(offline_page.locator("body")).to_contain_text("Unused items may be returned")
                expect(entries.filter(has_text="退款规则.md").locator("p")).to_have_text(
                    policy_summary
                )
                for entry in entries.all():
                    details = entry.locator("details")
                    details.locator("summary").click()
                    expect(details.locator("a")).to_have_count(1)
                    expect(details.locator("code")).to_have_text(
                        entry.locator("h2").inner_text()
                    )
                    source_href = details.locator("a").get_attribute("href")
                    assert source_href
                    assert parse_qs(urlsplit(source_href).query) == {
                        "collection": [CURRENT_COLLECTION]
                    }

                offline_search = offline_page.locator("#search")
                offline_search.fill("退款规则")
                expect(offline_page.locator("#count")).to_have_text("1")
                expect(offline_page.locator(".entry:visible")).to_have_count(1)
                offline_search.fill("no matching title")
                expect(offline_page.locator("#count")).to_have_text("0")
                expect(offline_page.locator(".entry:visible")).to_have_count(0)
                expect(offline_page.locator("#no-results")).to_be_visible()
                offline_search.fill("refund")
                expect(offline_page.locator("#count")).to_have_text("1")
                expect(offline_page.locator("#no-results")).to_be_hidden()
                offline_search.fill("REFUND")
                expect(offline_page.locator("#count")).to_have_text("1")
                offline_search.fill("")
                expect(offline_page.locator("#count")).to_have_text("2")
                assert not network_requests
                context.close()
                offline_browser.close()

            print("列表验收通过：当前空间 2 份资料，标题筛选有效，来源页归属正确。")
            print("下载验收通过：实际下载与附件 API 一致，目录仅含当前空间且未泄露本机路径。")
            print("离线验收通过：停止工作台后 file:// 目录仍可读、可看来源信息并筛选，无网络请求。")
            return 0
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
