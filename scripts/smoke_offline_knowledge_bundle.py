"""用真实 PDF、Markdown 和收藏问答验收离线知识库阅读包。"""

from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from local_rag.ingest import import_path
from local_rag.storage import Collection, passage_json
from rag_workbench.answer_bookmarks import create_bookmark
from rag_workbench.offline_knowledge_bundle import (
    export_offline_bundle,
    preview_offline_bundle,
)


def _write_text_pdf(path: Path, pages: list[str]) -> None:
    """写入带文字层的最小 PDF，确保导出包含可定位的页码正文。"""
    writer = PdfWriter()
    for sentence in pages:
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
        content.set_data(f"BT /F1 14 Tf 72 720 Td ({sentence}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(content)
    with path.open("wb") as output:
        writer.write(output)


def _assert_static_page(
    entrypoint: Path,
    markdown_phrase: str,
    answer: str,
    pdf_passage_id: int,
    pdf_phrase: str,
) -> None:
    """关闭服务后通过 file:// 打开入口，并验证中文搜索和收藏问答可见。"""
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(entrypoint.as_uri(), wait_until="domcontentloaded")
            expect(page.locator("body")).to_contain_text("离线知识库")
            expect(page.locator("body")).to_contain_text(markdown_phrase)
            expect(page.locator("body")).to_contain_text(answer)

            bookmark_list = page.locator("#bookmark-list")
            expect(bookmark_list).to_contain_text("查看原文")
            expect(bookmark_list).to_contain_text("原文链接（需要联网）")
            expect(bookmark_list).to_contain_text("第 2 页")
            expect(page.locator("#offline-external-links")).to_contain_text(
                "https://example.com/garden"
            )

            search = page.locator("input[type='search']").first
            expect(search).to_be_visible()
            search.fill("番茄")
            results = page.locator("#search-results")
            expect(results.locator(".result-button")).to_have_count(1)
            expect(results).to_contain_text(markdown_phrase)
            # 点击搜索结果和引用按钮都应定位到静态原文，不依赖运行中的 RAG 服务。
            results.locator(".result-button").first.click()
            expect(page.locator("#document-reader")).to_contain_text(markdown_phrase)
            pdf_citation = bookmark_list.locator("button.result-button").nth(1)
            pdf_citation.click()
            expect(page.locator("#document-reader")).to_contain_text("巡检手册.pdf")
            expect(
                page.locator(f"#passage-{pdf_passage_id}")
            ).to_contain_text(pdf_phrase)
            search.fill("不存在的离线关键词")
            expect(results).to_contain_text("没有找到匹配内容")
        finally:
            browser.close()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="offline-bundle-") as temporary:
        root = Path(temporary)
        source_dir = root / "资料"
        source_dir.mkdir()
        markdown = source_dir / "花园养护.md"
        markdown_phrase = "每周为番茄深层浇水，并在清晨检查土壤湿度。"
        markdown.write_text(
            f"# 花园养护指南\n\n{markdown_phrase}\n\n"
            "外部参考：https://example.com/garden\n",
            encoding="utf-8",
        )
        pdf = source_dir / "巡检手册.pdf"
        _write_text_pdf(pdf, ["Inspection page one: CEDAR RIVER.", "Inspection page two: LANTERN QUARTZ."])

        collection = Collection(root / "collection.sqlite3", "default")
        imported = import_path(collection, source_dir)
        assert imported["imported"] == 2, imported
        assert imported["errors"] == [], imported

        markdown_document = next(item for item in collection.documents() if item["title"] == markdown.name)
        markdown_passage = collection.document_passages(int(markdown_document["id"]))[0]
        local_source = passage_json(markdown_passage)
        pdf_document = next(item for item in collection.documents() if item["title"] == pdf.name)
        pdf_passage = collection.document_passages(int(pdf_document["id"]))[1]
        pdf_source = passage_json(pdf_passage)
        pdf_passage_id = int(pdf_source["id"])
        pdf_phrase = "LANTERN QUARTZ"
        answer = "应每周给番茄深层浇水，并在清晨检查土壤湿度。"
        create_bookmark(
            collection,
            "番茄应该何时浇水？",
            answer,
            [
                local_source,
                pdf_source,
                {
                    "title": "外部园艺参考",
                    "url": "https://example.com/garden",
                    "excerpt": "外部页面仅在线可访问。",
                },
            ],
            topic="园艺",
            note="离线复习浇水频率。",
        )

        preview = preview_offline_bundle(collection)
        assert preview["document_count"] == 2, preview
        assert preview["bookmark_count"] == 1, preview
        assert "https://example.com/garden" in preview["external_links"], preview
        preview_markdown = next(item for item in preview["documents"] if item["title"] == markdown.name)
        assert any(markdown_phrase in item["content"] for item in preview_markdown["passages"])
        preview_pdf = next(item for item in preview["documents"] if item["title"] == pdf.name)
        assert {item["page"] for item in preview_pdf["passages"]} >= {1, 2}
        assert preview["bookmarks"][0]["sources"], preview

        output = root / "阅读包"
        archive = root / "阅读包.zip"
        result = export_offline_bundle(
            collection,
            output,
            title="离线知识库验收",
            archive=archive,
        )
        entrypoint = Path(result["entrypoint"])
        assert entrypoint == output / "index.html"
        assert entrypoint.is_file()
        assert archive.is_file()
        assert json.loads((output / "data" / "library.json").read_text(encoding="utf-8"))["documents"]

        with zipfile.ZipFile(archive) as package:
            names = set(package.namelist())
            assert {"index.html", "assets/offline.css", "assets/offline.js", "data/library.json"} <= names
            assert any(name.startswith("documents/") for name in names)
            assert "花园养护.md" in package.read("data/library.json").decode("utf-8")
            assert "外部园艺参考" in package.read("data/library.json").decode("utf-8")

        _assert_static_page(
            entrypoint, markdown_phrase, answer, pdf_passage_id, pdf_phrase
        )
    print("离线知识库阅读包冒烟验收通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
