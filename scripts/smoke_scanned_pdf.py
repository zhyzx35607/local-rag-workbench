#!/usr/bin/env python3
"""启动真实工作台，验收扫描 PDF 的 OCR、检索、问答引用和原页定位。"""

from __future__ import annotations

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

from rag_workbench.cli_i18n import ChineseArgumentParser

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples/scanned_pdf/双语扫描样例.pdf"
QUERY = "归航物资请送至青竹仓库"
ENGLISH_QUERY = "LANTERN-QUARTZ-742"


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
    timeout: int = 30,
) -> tuple[bytes, str]:
    headers = {"Content-Type": content_type} if content_type else {}
    outgoing = Request(base_url + path, data=data, headers=headers)
    with urlopen(outgoing, timeout=timeout) as response:
        return response.read(), response.headers.get("Content-Type", "")


def json_request(
    base_url: str,
    path: str,
    payload: dict[str, object] | None = None,
) -> dict[str, object]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    body, _ = request(
        base_url,
        path,
        data=data,
        content_type="application/json" if data is not None else None,
    )
    return json.loads(body)


def check_sample_has_no_text_layer() -> None:
    from pypdf import PdfReader

    pages = PdfReader(SAMPLE).pages
    if len(pages) != 2 or any((page.extract_text() or "").strip() for page in pages):
        raise RuntimeError("验收样例必须恰有两页，且页面均不含预写文字层。")


def main() -> None:
    parser = ChineseArgumentParser(
        description="启动工作台，验收扫描 PDF 的本地 OCR、中文检索、问答引用和原页定位。",
    )
    parser.add_argument(
        "--require-llm",
        action="store_true",
        help="要求问答由已配置的真实模型生成，否则以失败结束。",
    )
    arguments = parser.parse_args()

    if shutil.which("tesseract") is None:
        raise SystemExit("未找到 Tesseract，请先安装 Tesseract 及 chi_sim、eng 语言包。")
    check_sample_has_no_text_layer()

    port = available_port()
    base_url = f"http://127.0.0.1:{port}"
    server_environment = os.environ.copy()
    with tempfile.TemporaryDirectory(prefix="扫描 PDF 冒烟-") as directory:
        server_environment["LOCAL_RAG_DB"] = str(Path(directory) / "验收.sqlite3")
        server_code = (
            "import uvicorn; from local_rag.web import create_app; "
            f"uvicorn.run(create_app(), host='127.0.0.1', port={port}, log_level='error')"
        )
        server = subprocess.Popen(
            [sys.executable, "-c", server_code],
            cwd=ROOT,
            env=server_environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"工作台启动失败，退出码：{server.returncode}")
                try:
                    status = json_request(base_url, "/api/status")
                    break
                except (OSError, URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("工作台未能在 90 秒内启动。")

            if not status.get("ocr", {}).get("available"):
                raise RuntimeError(f"本机 OCR 运行环境不可用：{status.get('ocr')}")

            collection = "扫描验收"
            json_request(base_url, "/api/collections", {"name": collection})
            upload_result: list[dict[str, object]] = []
            upload_errors: list[Exception] = []

            def upload() -> None:
                try:
                    body, _ = request(
                        base_url,
                        "/api/upload?" + urlencode(
                            {"filename": SAMPLE.name, "collection": collection, "ocr": "true"}
                        ),
                        data=SAMPLE.read_bytes(),
                        content_type="application/pdf",
                        timeout=1250,
                    )
                    upload_result.append(json.loads(body))
                except (OSError, HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
                    upload_errors.append(error)

            thread = threading.Thread(target=upload, daemon=True)
            thread.start()
            saw_page_progress = False
            deadline = time.monotonic() + 1200
            last_page = 0
            while thread.is_alive() and time.monotonic() < deadline:
                progress = json_request(
                    base_url,
                    "/api/status?" + urlencode({"collection": collection}),
                )["progress"]
                if progress.get("page_total"):
                    saw_page_progress = True
                    page = int(progress.get("page", 0))
                    if page != last_page:
                        last_page = page
                        print(
                            f"识别进度：第 {page}/{progress['page_total']} 页，"
                            f"可搜索 {progress.get('searchable_pages', 0)} 页，"
                            f"已识别 {progress.get('ocr_pages', 0)} 页。",
                            flush=True,
                        )
                time.sleep(0.5)
            thread.join(timeout=1)
            if thread.is_alive():
                raise RuntimeError("扫描 PDF OCR 超过 15 分钟，验收未完成。")
            if upload_errors:
                raise upload_errors[0]
            if not upload_result or not saw_page_progress:
                raise RuntimeError("上传未完成，或工作台没有报告逐页 OCR 进度。")
            imported = upload_result[0]
            if imported.get("imported") != 1 or imported.get("errors"):
                raise RuntimeError(f"扫描样例导入失败：{imported}")
            preview_documents = imported.get("preview_documents", [])
            preview_document = next(
                (
                    document
                    for document in preview_documents
                    if document.get("title") == SAMPLE.name
                ),
                None,
            )
            if not preview_document or (
                preview_document.get("page_count"), preview_document.get("ocr_pages")
            ) != (2, 2):
                raise RuntimeError(f"导入结果没有提供完整的扫描 PDF 预览信息：{preview_documents}")
            document_id = int(preview_document["document_id"])

            status = json_request(
                base_url,
                "/api/status?" + urlencode({"collection": collection}),
            )
            progress = status["progress"]
            if (
                progress.get("active"),
                progress.get("page"),
                progress.get("page_total"),
                progress.get("searchable_pages"),
                progress.get("ocr_pages"),
            ) != (False, 2, 2, 2, 2):
                raise RuntimeError(f"最终逐页识别统计不正确：{progress}")

            search = json_request(
                base_url,
                "/api/search?" + urlencode({"q": QUERY, "collection": collection}),
            )
            citation = next(
                (
                    hit
                    for hit in search.get("results", [])
                    if hit.get("page") == 2 and "青竹仓库" in hit.get("excerpt", "")
                ),
                None,
            )
            if not citation:
                raise RuntimeError(f"中文短语没有检索到第二页 OCR 原文：{search}")
            print(f"中文检索通过：第 {citation['page']} 页，{citation['excerpt']}")

            english_search = json_request(
                base_url,
                "/api/search?" + urlencode({"q": ENGLISH_QUERY, "collection": collection}),
            )
            english_citation = next(
                (
                    hit
                    for hit in english_search.get("results", [])
                    if hit.get("page") == 2 and ENGLISH_QUERY in hit.get("excerpt", "")
                ),
                None,
            )
            if not english_citation:
                raise RuntimeError(f"英文短语没有检索到第二页 OCR 原文：{english_search}")
            print(f"英文检索通过：第 {english_citation['page']} 页，{english_citation['excerpt']}")

            preview_page = json_request(
                base_url,
                f"/api/documents/{document_id}/pages/2?"
                + urlencode({"collection": collection}),
            )
            if (
                preview_page.get("document_id") != document_id
                or preview_page.get("page") != 2
                or "青竹仓库" not in preview_page.get("text", "")
            ):
                raise RuntimeError(f"导入页面预览没有显示第二页 OCR 文字：{preview_page}")
            preview_image, preview_image_type = request(
                base_url,
                f"/api/documents/{document_id}/pages/2/image.png?"
                + urlencode({"collection": collection}),
            )
            original_pdf, original_pdf_type = request(
                base_url,
                f"/api/documents/{document_id}/file.pdf?"
                + urlencode({"collection": collection}),
            )
            if preview_image_type != "image/png" or not preview_image.startswith(b"\x89PNG\r\n\x1a\n"):
                raise RuntimeError("导入页面预览没有返回第二页扫描图。")
            if "application/pdf" not in original_pdf_type or not original_pdf.startswith(b"%PDF-"):
                raise RuntimeError("导入页面预览无法打开原始 PDF。")
            print("导入预览通过：第二页识别文字、扫描图和原始 PDF 均可读取。")

            source, source_type = request(base_url, citation["url"])
            source_html = source.decode("utf-8")
            if "text/html" not in source_type or "扫描页 2" not in source_html or "识别文字" not in source_html:
                raise RuntimeError("问答来源页没有显示扫描页及对应 OCR 文字。")
            image, image_type = request(
                base_url,
                f"/source/{citation['id']}/page.png?" + urlencode({"collection": collection}),
            )
            pdf, pdf_type = request(
                base_url,
                f"/source/{citation['id']}/pdf?" + urlencode({"collection": collection}),
            )
            if image_type != "image/png" or not image.startswith(b"\x89PNG\r\n\x1a\n"):
                raise RuntimeError("原页预览没有返回扫描页图像。")
            if "application/pdf" not in pdf_type or not pdf.startswith(b"%PDF-") or f"#page={citation['page']}" not in source_html:
                raise RuntimeError("引用没有链接到原始 PDF 的命中页。")
            print(f"原页定位通过：第 {citation['page']} 页，扫描图 {len(image)} 字节，原始 PDF 可打开。")

            answer = json_request(
                base_url,
                "/api/ask",
                {"question": "归航物资应该送到哪里？", "collection": collection},
            )
            answer_citation = next(
                (
                    (index, source)
                    for index, source in enumerate(answer.get("sources", []), start=1)
                    if source.get("page") == 2 and "青竹仓库" in source.get("excerpt", "")
                ),
                None,
            )
            if not answer_citation:
                raise RuntimeError(f"问答结果没有保留扫描页码引用：{answer}")
            source_index, answer_source = answer_citation
            if answer_source.get("url") != citation.get("url"):
                raise RuntimeError("问答引用与检索命中的扫描页不是同一页来源。")
            print(f"回答引用页码：{answer_source['title']} · {answer_source['location']}")
            if answer.get("mode") == "llm":
                answer_text = str(answer.get("answer", ""))
                if "青竹仓库" not in answer_text or f"[{source_index}]" not in answer_text:
                    raise RuntimeError(
                        f"模型回答没有说明青竹仓库并引用对应的第 {answer_source['page']} 页来源：{answer_text}"
                    )
                print(f"模型问答通过：回答包含青竹仓库及第 {answer_source['page']} 页引用。")
            else:
                if answer.get("notice"):
                    print("模型问答验收未完成：模型服务已配置，但本次未能生成模型回答。")
                else:
                    print("模型问答验收未完成：没有配置可用模型，本次仅验证检索式回答与页码引用。")
                if arguments.require_llm:
                    raise RuntimeError("已要求真实模型问答，但本次没有获得带正确页码引用的模型回答。")
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
