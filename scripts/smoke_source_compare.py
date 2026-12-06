#!/usr/bin/env python3
"""通过命令行导入资料、比较方案并打开每条引用。"""

from __future__ import annotations

import html
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "source_compare"
QUESTION = "请比较两份方案的费用、用户限制、存储与版本保留以及服务支持差异。"
DIMENSIONS = ["费用", "用户限制", "存储与版本保留", "服务支持"]
DOCUMENT_NAMES = {"星桥知识库方案.md", "青禾协作方案.md"}
UNSUPPORTED = "未找到依据"


def cli_command() -> list[str]:
    executable = shutil.which("rag-workbench") or shutil.which("local-rag")
    if executable:
        return [executable]
    return [sys.executable, "-m", "local_rag.cli"]


def run_cli(environment: dict[str, str], *arguments: str) -> str:
    result = subprocess.run(
        [*cli_command(), *arguments],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"命令 {' '.join(arguments)} 执行失败：{detail}")
    return result.stdout


def available_ollama_model() -> str | None:
    request = Request("http://127.0.0.1:11434/api/tags", headers={"Accept": "application/json"})
    try:
        with urlopen(request, timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, URLError, TimeoutError, json.JSONDecodeError):
        return None
    models = payload.get("models", [])
    if not models:
        return None
    return str(models[0].get("name", "")).strip() or None


def model_environment(environment: dict[str, str]) -> tuple[dict[str, str], str | None, bool]:
    selected = environment.copy()
    has_configuration = any(
        selected.get(name)
        for name in (
            "LOCAL_RAG_BASE_URL",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "LOCAL_RAG_API_KEY",
            "OPENAI_API_KEY",
        )
    )
    if has_configuration:
        model = selected.get("LOCAL_RAG_MODEL") or selected.get("OPENAI_MODEL")
        return selected, model or "已配置的模型", True

    local_model = available_ollama_model()
    if local_model:
        selected["LOCAL_RAG_BASE_URL"] = "http://127.0.0.1:11434"
        selected["LOCAL_RAG_MODEL"] = local_model
        return selected, local_model, True
    return selected, None, False


def parse_document_ids(output: str) -> dict[str, int]:
    documents: dict[str, int] = {}
    for line in output.splitlines():
        fields = line.split("\t", 2)
        if len(fields) == 3 and fields[1] in DOCUMENT_NAMES:
            documents[fields[1]] = int(fields[0])
    if set(documents) != DOCUMENT_NAMES:
        raise RuntimeError(f"无法从资料列表中找到两份示例资料：{output.strip()}")
    return documents


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def open_source_citations(
    environment: dict[str, str],
    document_ids: list[int],
) -> None:
    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"
    server = subprocess.Popen(
        [*cli_command(), "serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if server.poll() is not None:
                raise RuntimeError(f"浏览器工作台启动失败，退出码为 {server.returncode}")
            try:
                with urlopen(urljoin(base_url, "api/status?collection=plans"), timeout=2) as response:
                    if response.status == 200:
                        break
            except (OSError, URLError, TimeoutError):
                time.sleep(0.2)
        else:
            raise RuntimeError("浏览器工作台在 20 秒内未能启动")

        api_request = Request(
            urljoin(base_url, "api/source-compare"),
            data=json.dumps(
                {
                    "collection": "plans",
                    "document_ids": document_ids,
                    "question": QUESTION,
                    "dimensions": DIMENSIONS,
                    "synthesize": False,
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        with urlopen(api_request, timeout=10) as response:
            api_result = json.loads(response.read().decode("utf-8"))
        api_rows = {row["dimension"]: row for row in api_result.get("rows", [])}
        if set(api_rows) != set(DIMENSIONS):
            raise RuntimeError("浏览器 API 没有返回所有比较维度")
        api_missing_price = next(
            (
                cell
                for cell in api_rows["费用"].get("cells", [])
                if cell.get("document_title") == "青禾协作方案.md"
            ),
            None,
        )
        if not api_missing_price or api_missing_price.get("answer") != UNSUPPORTED:
            raise RuntimeError("浏览器 API 没有将缺失价格标注为“未找到依据”")
        api_sources = []
        for dimension in DIMENSIONS:
            cells = api_rows[dimension].get("cells", [])
            if len(cells) != len(document_ids):
                raise RuntimeError(f"浏览器 API 的“{dimension}”行没有覆盖所有资料")
            for cell in cells:
                for source in cell.get("sources", []):
                    api_sources.append(source)
        if not api_sources:
            raise RuntimeError("浏览器 API 没有返回可打开的原文引用")

        for source in api_sources:
            source_url = source["url"]
            with urlopen(urljoin(base_url, source_url), timeout=5) as response:
                page = response.read().decode("utf-8")
            if response.status != 200:
                raise RuntimeError(f"引用页面无法打开：{source_url}")
            excerpt = str(source["excerpt"]).removesuffix("…")
            expected_text = html.escape(excerpt)
            if (
                html.escape(str(source["title"])) not in page
                or html.escape(str(source["location"])) not in page
                or (expected_text and expected_text not in page)
            ):
                raise RuntimeError(f"引用页面没有显示对应资料、定位和原文片段：{source_url}")
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)


def main() -> None:
    environment, model_name, model_available = model_environment(os.environ)
    with tempfile.TemporaryDirectory(prefix=".smoke-source-compare-", dir=ROOT) as directory:
        database_path = Path(directory) / "collection.sqlite3"
        markdown_path = Path(directory) / "方案对照.md"
        environment["LOCAL_RAG_DB"] = str(database_path)

        imported = json.loads(
            run_cli(
                environment,
                "collection",
                "add",
                "plans",
                str(EXAMPLES),
            )
        )
        if imported.get("imported") != 2 or imported.get("errors"):
            raise RuntimeError(f"示例资料导入失败：{imported}")

        documents = parse_document_ids(
            run_cli(environment, "documents", "--collection", "plans")
        )
        command = [
            "compare-sources",
            "--collection",
            "plans",
            "--question",
            QUESTION,
            "--markdown",
            str(markdown_path),
            "--format",
            "json",
        ]
        for document_name in sorted(DOCUMENT_NAMES):
            command.extend(["--document", str(documents[document_name])])
        for dimension in DIMENSIONS:
            command.extend(["--dimension", dimension])
        comparison = json.loads(run_cli(environment, *command))

        rows = {row["dimension"]: row for row in comparison.get("rows", [])}
        if set(rows) != set(DIMENSIONS):
            raise RuntimeError(f"比较结果没有覆盖全部维度：{sorted(rows)}")
        cells_by_title: dict[tuple[str, str], dict] = {}
        all_sources: list[dict] = []
        for dimension, row in rows.items():
            if len(row.get("cells", [])) != len(DOCUMENT_NAMES):
                raise RuntimeError(f"“{dimension}”维度没有为每份资料生成单元格")
            for cell in row.get("cells", []):
                document_title = cell.get("document_title", cell.get("title"))
                if not document_title:
                    raise RuntimeError(f"比较单元格缺少资料标题：{cell}")
                cells_by_title[(dimension, document_title)] = cell
                if cell.get("has_evidence"):
                    cell_sources = cell.get("sources", [])
                    if not cell_sources:
                        raise RuntimeError(f"{document_title} 的“{dimension}”结论没有原文引用")
                    for source in cell_sources:
                        if not all(source.get(key) for key in ("id", "url", "location", "excerpt")):
                            raise RuntimeError(f"引用缺少原文片段或定位：{source}")
                        all_sources.append(source)
                elif cell.get("answer") != UNSUPPORTED:
                    raise RuntimeError(
                        f"{document_title} 的“{dimension}”没有检索到依据，却给出了结论：{cell.get('answer')}"
                    )

        missing_price = cells_by_title.get(("费用", "青禾协作方案.md"))
        if (
            not missing_price
            or missing_price.get("has_evidence")
            or missing_price.get("answer") != UNSUPPORTED
        ):
            raise RuntimeError(
                "青禾方案没有列出采购价格，但比较结果未将费用标注为“未找到依据”"
            )

        priced_option = cells_by_title.get(("费用", "星桥知识库方案.md"))
        if not priced_option or not priced_option.get("has_evidence"):
            raise RuntimeError("没有从星桥方案检索到费用原文")
        if not any("8 元" in source["excerpt"] for source in priced_option["sources"]):
            raise RuntimeError("星桥方案的费用引用没有包含原文中的 8 元单价")

        if not markdown_path.is_file():
            raise RuntimeError("CLI 没有生成 Markdown 对照文件")
        markdown = markdown_path.read_text(encoding="utf-8")
        if UNSUPPORTED not in markdown or "8 元" not in markdown or not all_sources:
            raise RuntimeError("Markdown 导出缺少未找到依据标记、费用原文或来源引用")
        for source in all_sources:
            source_url = source["url"]
            if source_url not in markdown:
                raise RuntimeError(f"Markdown 导出缺少引用链接：{source_url}")

        document_ids = [documents[name] for name in sorted(DOCUMENT_NAMES)]
        open_source_citations(environment, document_ids)

        model_completed = comparison.get("mode") == "llm"
        if model_completed:
            print(f"模型验收完成，使用模型：{model_name}")
        else:
            if model_available:
                print(f"模型验收未完成，配置的模型“{model_name}”未生成结果：{comparison.get('notice')}")
            else:
                print("模型验收未完成，未检测到已配置模型或可用的本地 Ollama 模型。")
        print("资料导入、按维度检索、缺失价格标注、引用打开和 Markdown 导出均已通过。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"对照比较 smoke 失败：{error}", file=sys.stderr)
        raise SystemExit(1) from error
