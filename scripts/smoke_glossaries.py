#!/usr/bin/env python3
"""Exercise uploaded-source glossary extraction, editing, source links, and exports."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "glossary-smoke"
SENTENCE = (
    "Source mapping is defined as linking each glossary entry to its original passage."
)


def make_pdf(path: Path) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    fonts = DictionaryObject({NameObject("/F1"): writer._add_object(font)})
    page[NameObject("/Resources")] = writer._add_object(
        DictionaryObject({NameObject("/Font"): fonts})
    )
    content = DecodedStreamObject()
    content.set_data(f"BT /F1 12 Tf 72 720 Td ({SENTENCE}) Tj ET".encode())
    page[NameObject("/Contents")] = writer._add_object(content)
    with path.open("wb") as output:
        writer.write(output)


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def run_cli(arguments: list[str], environment: dict[str, str]) -> None:
    subprocess.run(
        [sys.executable, "-m", "local_rag.cli", *arguments],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )


def wait_for_server(base_url: str, server: subprocess.Popen) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"工作台已退出，状态码为 {server.returncode}")
        try:
            with urlopen(f"{base_url}api/status?collection={COLLECTION}", timeout=2):
                return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    raise RuntimeError("工作台未能在 20 秒内启动")


def stop_server(server: subprocess.Popen) -> None:
    if server.poll() is not None:
        return
    server.terminate()
    try:
        server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=5)


def verify_browser(base_url: str, pdf_path: Path, output: Path) -> None:
    try:
        from playwright.sync_api import expect, sync_playwright
    except ImportError as error:
        raise RuntimeError("浏览器冒烟需要 Playwright 和已安装的 Chromium") from error

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(accept_downloads=True)
        page.goto(base_url, wait_until="domcontentloaded")
        collection = page.locator("#collection-select")
        collection.locator(f'option[value="{COLLECTION}"]').wait_for(state="attached")
        collection.select_option(COLLECTION)
        page.locator("#ocr-enabled").uncheck()
        page.locator("#upload-file").set_input_files(str(pdf_path))
        page.locator("#import-button").click()
        feedback = page.locator("#import-feedback")
        expect(feedback).to_contain_text("已添加 1 份文档", timeout=30_000)
        expect(feedback).to_have_attribute("data-kind", "success")

        page.locator("#show-glossaries-view").click()
        document = page.locator(".glossary-document-option")
        expect(document).to_have_count(1, timeout=20_000)
        document.locator('input[type="checkbox"]').check()
        page.locator("#glossary-extract-button").click()
        candidate = page.locator('.glossary-candidate[data-term="Source mapping"]')
        expect(candidate).to_be_visible(timeout=20_000)
        expect(candidate).to_contain_text("linking each glossary entry")
        for checkbox in page.locator(".glossary-candidate input").all():
            checkbox.uncheck()
        candidate.locator("input").check()
        page.locator("#glossary-new-title").fill("Smoke glossary")
        page.locator("#glossary-create-button").click()

        entry = page.locator(".glossary-entry").filter(has_text="Source mapping")
        expect(entry).to_be_visible(timeout=20_000)
        expect(entry.locator(".glossary-entry-source-definition")).to_contain_text(
            "linking each glossary entry"
        )
        explanation = "A manually reviewed link from a term to its passage."
        entry.locator('textarea[name="explanation"]').fill(explanation)
        entry.get_by_role("button", name="保存修改").click()
        expect(page.locator("#glossary-entries-feedback")).to_contain_text("修改已保存", timeout=20_000)
        expect(page.locator('.glossary-entry textarea[name="explanation"]')).to_have_value(explanation)

        with page.expect_download() as markdown_download:
            page.locator("#glossary-export-markdown").click()
        markdown_path = output / "glossary.md"
        markdown_download.value.save_as(markdown_path)
        with page.expect_download() as csv_download:
            page.locator("#glossary-export-csv").click()
        csv_path = output / "glossary.csv"
        csv_download.value.save_as(csv_path)
        for exported in (markdown_path, csv_path):
            if explanation not in exported.read_text(encoding="utf-8-sig"):
                raise AssertionError(f"导出文件没有包含已修改解释：{exported.name}")

        source_link = entry.locator(".glossary-source-link").first
        with page.expect_popup() as popup:
            source_link.click()
        source = popup.value
        expect(source.locator(".source-page-section")).to_be_visible()
        source.locator('button[data-source-view="text"]').click()
        original = source.locator(".source-transcript pre").first
        expect(original).to_be_visible()
        expect(original).to_contain_text(SENTENCE)
        browser.close()


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="glossary-smoke-") as temporary:
        work = Path(temporary)
        pdf_path = work / "source-mapping.pdf"
        make_pdf(pdf_path)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(work / "collection.sqlite3")
        run_cli(["collection", "create", COLLECTION], environment)
        port = available_port()
        base_url = f"http://127.0.0.1:{port}/"
        server = subprocess.Popen(
            [sys.executable, "-m", "local_rag.cli", "serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            wait_for_server(base_url, server)
            verify_browser(base_url, pdf_path, work)
        finally:
            stop_server(server)
    print("真实浏览器术语表冒烟通过：上传、整理、编辑、来源跳转和 Markdown/CSV 导出。")


if __name__ == "__main__":
    main()
