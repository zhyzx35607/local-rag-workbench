"""Exercise collection catalog export through the live app and an offline browser."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import urlopen

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples" / "docs"


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="library-catalog-", dir=ROOT) as temporary:
        temp_path = Path(temporary)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(temp_path / "collection.sqlite3")
        imported = subprocess.run(
            [sys.executable, "-m", "local_rag.cli", "collection", "add", "catalog-demo", str(SAMPLES)],
            cwd=ROOT,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        assert '"imported": 1' in imported.stdout and '"errors": []' in imported.stdout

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
            for _ in range(300):
                if server.poll() is not None:
                    raise RuntimeError("工作台启动失败")
                try:
                    with urlopen(base_url, timeout=2) as response:
                        assert response.status == 200
                    break
                except URLError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("等待工作台启动超时")

            catalog_path = temp_path / "资料目录.html"
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page(accept_downloads=True)
                page.goto(base_url)
                page.locator("#collection-select").select_option("catalog-demo")
                row = page.locator("#document-list .document-row")
                row.filter(has_text="refund-policy.md").wait_for()
                assert "来源：" in row.inner_text()

                search = page.locator("#document-catalog-search")
                search.fill("no matching title")
                assert page.locator("#document-list .document-row").count() == 0
                search.fill("refund")
                assert page.locator("#document-list .document-row").count() == 1
                search.fill("")

                source_url = row.locator(".document-source-link").get_attribute("href")
                assert source_url
                source_response = page.request.get(urljoin(base_url, source_url))
                assert source_response.status == 200
                assert "Unused items" in source_response.text()

                with page.expect_download() as download_info:
                    page.locator("#export-document-catalog-button").click()
                download_info.value.save_as(catalog_path)
                assert catalog_path.is_file()

                browser.close()
                server.terminate()
                server.wait(timeout=5)

                offline = playwright.chromium.launch()
                offline_page = offline.new_page()
                offline_page.goto(catalog_path.as_uri())
                assert "refund-policy.md" in offline_page.locator("body").inner_text()
                assert "Unused items may be returned" in offline_page.locator("body").inner_text()
                source_details = offline_page.locator("details")
                source_details.locator("summary").click()
                assert "refund-policy.md" in source_details.inner_text()
                offline_search = offline_page.locator("#search")
                offline_search.fill("no matching title")
                assert offline_page.locator(".entry:visible").count() == 0
                offline_search.fill("refund")
                assert offline_page.locator(".entry:visible").count() == 1
                offline.close()

            print("资料目录冒烟通过：已从工作台筛选并下载目录，停止服务后仍可离线查看来源并筛选标题。")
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
