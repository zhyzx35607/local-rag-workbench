#!/usr/bin/env python3
"""通过真实工作台上传双语扫描 PDF，验收本地 OCR、搜索与原页引用。"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples/scanned_pdf/双语扫描样例.pdf"
ENGLISH_PHRASE = "LANTERN-QUARTZ-742"
CHINESE_QUERY = "校验短语"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request(
    base_url: str,
    path: str,
    *,
    data: bytes | None = None,
    content_type: str | None = None,
    timeout: int = 600,
):
    headers = {}
    if content_type:
        headers["Content-Type"] = content_type
    outgoing = Request(base_url + path, data=data, headers=headers)
    with urlopen(outgoing, timeout=timeout) as response:
        return response.read(), response.headers.get("Content-Type", "")


def json_request(base_url: str, path: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    body, _ = request(
        base_url,
        path,
        data=data,
        content_type="application/json" if data is not None else None,
    )
    return json.loads(body)


def has_model_configuration(environment: dict[str, str]) -> bool:
    return any(
        environment.get(name)
        for name in (
            "LOCAL_RAG_BASE_URL",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "LOCAL_RAG_API_KEY",
            "OPENAI_API_KEY",
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="验收扫描版 PDF 的 OCR、问答与原页引用。")
    parser.add_argument(
        "--require-llm",
        action="store_true",
        help="要求本次问答由配置的真实模型生成，否则验收失败。",
    )
    arguments = parser.parse_args()
    if shutil.which("tesseract") is None:
        raise SystemExit("未找到 Tesseract，请按 examples/scanned_pdf/README.md 安装免费 OCR 依赖。")
    help_result = subprocess.run(
        [sys.executable, "-m", "rag_workbench.ocr_ingest", "--help"],
        capture_output=True,
        check=False,
        text=True,
    )
    if help_result.returncode != 0 or "使用本地 Tesseract OCR 导入 PDF" not in help_result.stdout:
        raise RuntimeError(f"OCR 命令帮助没有显示简体中文：{help_result.stdout}{help_result.stderr}")
    from pypdf import PdfReader

    pages = PdfReader(SAMPLE).pages
    if len(pages) != 2 or any((page.extract_text() or "").strip() for page in pages):
        raise RuntimeError("验收样例必须恰有两页，且页面均不含预写文字层。")

    port = available_port()
    base_url = f"http://127.0.0.1:{port}"
    server_environment = os.environ.copy()
    has_model = has_model_configuration(server_environment)
    with tempfile.TemporaryDirectory(prefix=".scanned-pdf-acceptance-", dir=ROOT) as directory:
        server_environment["LOCAL_RAG_DB"] = str(Path(directory) / "collection.sqlite3")
        server_command = (
            "import uvicorn; from local_rag.web import create_app; "
            f"uvicorn.run(create_app(), host='127.0.0.1', port={port}, log_level='error')"
        )
        server = subprocess.Popen(
            [sys.executable, "-c", server_command],
            cwd=ROOT,
            env=server_environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"工作台启动失败，退出码：{server.returncode}")
                try:
                    status = json_request(base_url, "/api/status")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("工作台未能在 30 秒内启动。")

            page, content_type = request(base_url, "/")
            page_html = page.decode("utf-8")
            if (
                "text/html" not in content_type
                or 'id="ocr-enabled"' not in page_html
                or 'id="import-page-progress"' not in page_html
                or "使用本地 OCR 识别扫描版 PDF 页面" not in page_html
            ):
                raise RuntimeError("浏览器工作台未显示扫描 PDF 的 OCR 上传入口。")
            if not status.get("ocr", {}).get("available"):
                raise RuntimeError(f"本机 OCR 运行环境不可用：{status.get('ocr')}")

            json_request(base_url, "/api/collections", {"name": "扫描验收"})
            upload_thread_error: list[Exception] = []
            upload_result: list[dict[str, object]] = []

            def upload() -> None:
                try:
                    encoded_name = "双语扫描样例.pdf"
                    body, _ = request(
                        base_url,
                        "/api/upload?" + urlencode(
                            {"filename": encoded_name, "collection": "扫描验收", "ocr": "true"}
                        ),
                        data=SAMPLE.read_bytes(),
                        content_type="application/pdf",
                    )
                    upload_result.append(json.loads(body))
                except (OSError, HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
                    upload_thread_error.append(error)

            import_thread = threading.Thread(target=upload, daemon=True)
            import_thread.start()
            saw_file_progress = False
            saw_page_progress = False
            last_reported_page = 0
            while import_thread.is_alive():
                current_status = json_request(
                    base_url, "/api/status?" + urlencode({"collection": "扫描验收"})
                )
                progress = current_status["progress"]
                saw_file_progress |= bool(progress.get("active") and progress.get("total"))
                saw_page_progress |= bool(progress.get("page_total"))
                if progress.get("page") != last_reported_page and progress.get("page_total"):
                    last_reported_page = int(progress["page"])
                    print(
                        f"正在识别第 {last_reported_page}/{progress['page_total']} 页："
                        f"可搜索 {progress.get('searchable_pages', 0)} 页，"
                        f"已运行 OCR {progress.get('ocr_pages', 0)} 页……",
                        flush=True,
                    )
                time.sleep(0.2)
            import_thread.join()
            if upload_thread_error:
                raise upload_thread_error[0]
            if not upload_result or not saw_file_progress or not saw_page_progress:
                raise RuntimeError("上传没有报告文件进度和逐页 OCR 进度。")
            imported = upload_result[0]
            if imported.get("imported") != 1 or imported.get("errors"):
                raise RuntimeError(f"两页扫描样例未能导入：{imported}")

            final_status = json_request(
                base_url, "/api/status?" + urlencode({"collection": "扫描验收"})
            )
            final_progress = final_status["progress"]
            if final_progress.get("active") or (
                final_progress.get("page"),
                final_progress.get("page_total"),
                final_progress.get("searchable_pages"),
                final_progress.get("ocr_pages"),
            ) != (2, 2, 2, 2):
                raise RuntimeError(f"上传完成后的逐页处理进度不完整：{final_progress}")
            documents = json_request(
                base_url, "/api/documents?" + urlencode({"collection": "扫描验收"})
            ).get("documents", [])
            document = next((item for item in documents if item.get("title") == "双语扫描样例.pdf"), None)
            if not document or (
                document.get("page_count"), document.get("searchable_pages"), document.get("ocr_pages")
            ) != (2, 2, 2):
                raise RuntimeError(f"资料页数或 OCR 统计不正确：{document}")

            result, _ = request(
                base_url,
                "/api/search?" + urlencode({"q": ENGLISH_PHRASE, "collection": "扫描验收"}),
            )
            search = json.loads(result)
            passage = next(
                (item for item in search.get("results", []) if ENGLISH_PHRASE in item.get("excerpt", "")),
                None,
            )
            if not passage or passage.get("page") != 2 or "OCR" not in passage.get("location", ""):
                raise RuntimeError(f"英文唯一短语没有搜索回真实索引的第 2 页 OCR 原文：{search}")

            chinese_result = json_request(
                base_url, "/api/search?" + urlencode({"q": CHINESE_QUERY, "collection": "扫描验收"})
            )
            if not any(item.get("page") == 2 and CHINESE_QUERY in item.get("excerpt", "") for item in chinese_result.get("results", [])):
                raise RuntimeError(f"中文查询没有搜索到第 2 页 OCR 原文：{chinese_result}")

            answer = json_request(
                base_url,
                "/api/ask",
                {"question": "What is the return phrase recorded on page two?", "collection": "扫描验收"},
            )
            if arguments.require_llm and answer.get("mode") != "llm":
                raise RuntimeError(
                    f"要求真实模型问答，但工作台返回 {answer.get('mode')}：{answer.get('notice', '')}"
                )
            citation = next(
                (
                    source for source in answer.get("sources", [])
                    if source.get("page") == 2 and ENGLISH_PHRASE in source.get("excerpt", "")
                ),
                None,
            )
            if not citation:
                raise RuntimeError(f"问答没有返回指向扫描第 2 页的原文引用：{answer}")
            if answer.get("mode") == "llm" and ENGLISH_PHRASE not in answer.get("answer", ""):
                raise RuntimeError(f"模型问答没有依据扫描原文回答独特短语：{answer}")

            source_body, source_type = request(base_url, citation["url"])
            source_html = source_body.decode("utf-8")
            if (
                "text/html" not in source_type
                or "扫描页 2" not in source_html
                or ENGLISH_PHRASE not in source_html
                or f"#page={citation['page']}" not in source_html
            ):
                raise RuntimeError("引用页面没有显示正确扫描页及其识别原文。")
            if not all(
                marker in source_html
                for marker in (
                    "data-source-view='page' aria-pressed='true'",
                    "data-source-view='text' aria-pressed='false'",
                    "id='source-page-view'",
                    "id='source-text-view' aria-label='页面识别文字' hidden",
                    "document.querySelector('#source-page-view').hidden=text",
                    "document.querySelector('#source-text-view').hidden=!text",
                )
            ):
                raise RuntimeError("引用页面没有提供扫描预览和识别文字切换。")

            image, image_type = request(
                base_url, f"/source/{citation['id']}/page.png?collection=%E6%89%AB%E6%8F%8F%E9%AA%8C%E6%94%B6"
            )
            pdf, pdf_type = request(
                base_url, f"/source/{citation['id']}/pdf?collection=%E6%89%AB%E6%8F%8F%E9%AA%8C%E6%94%B6"
            )
            if image_type != "image/png" or not image.startswith(b"\x89PNG\r\n\x1a\n"):
                raise RuntimeError("扫描页预览没有返回正确的第 2 页图像。")
            if "application/pdf" not in pdf_type or not pdf.startswith(b"%PDF-"):
                raise RuntimeError("原始 PDF 第 2 页链接无法打开。")

            print("通过：真实工作台上传两页纯图像 PDF、逐页进度、本地 OCR、英文和中文搜索、原页图像与文字引用。")
            print("处理进度：文件导入已完成；扫描页 2/2、可搜索 2 页、OCR 识别 2 页。")
            print(f"引用定位：{citation['title']} · {citation['location']}")
            print(f"问答模式：{answer.get('mode')}")
            if has_model and answer.get("mode") == "llm":
                print(f"模型回答：{answer.get('answer')}")
                print("已使用当前模型配置执行提问并确认引用指向扫描原页。")
            elif has_model:
                print("问答模型验收未完成：已尝试当前模型配置，但没有取得模型回答；提取式问答引用及扫描原页定位已通过。")
            else:
                print("问答模型验收未完成：当前没有模型配置；OCR、索引、搜索、提取式回答来源及原页定位已通过。")
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
