#!/usr/bin/env python3
"""通过真实网页 API 验收比较表导入、出处、编辑和下载。"""

from __future__ import annotations

import csv
import html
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
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "comparison_matrices"
COLLECTION = "matrix-smoke"
DIMENSIONS = ["采购价格", "部署方式", "服务期限"]
UNSUPPORTED = "未找到依据"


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


def main() -> None:
    environment, model_name = model_environment()
    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"
    with tempfile.TemporaryDirectory(prefix=".smoke-comparison-matrices-", dir=ROOT) as directory:
        environment["LOCAL_RAG_DB"] = str(Path(directory) / "collection.sqlite3")
        server = subprocess.Popen(
            [sys.executable, "-m", "local_rag.cli", "serve", "--no-browser", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(f"网页工作台启动失败，退出码为 {server.returncode}")
                try:
                    page, _ = call_api(base_url, "")
                    if b"comparison-matrix-list" in page:
                        break
                except (OSError, URLError, TimeoutError, RuntimeError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("网页工作台未能及时启动比较表页面")

            json_api(base_url, "api/collections", "POST", {"name": COLLECTION})
            for path in sorted(EXAMPLES.glob("*.md")):
                json_api(
                    base_url,
                    "api/import",
                    "POST",
                    {"path": str(path), "collection": COLLECTION},
                )
            documents = json_api(base_url, f"api/documents?collection={COLLECTION}")["documents"]
            by_title = {document["title"]: document for document in documents}
            expected_titles = {path.name for path in EXAMPLES.glob("*.md")}
            if set(by_title) != expected_titles or len(by_title) != 3:
                raise RuntimeError(f"三份示例资料没有全部导入：{sorted(by_title)}")

            created = json_api(
                base_url,
                "api/comparison-matrices",
                "POST",
                {
                    "collection": COLLECTION,
                    "document_ids": [by_title[name]["id"] for name in sorted(expected_titles)],
                    "question": "请比较各方案的采购价格、部署方式和服务期限。",
                    "dimensions": DIMENSIONS,
                },
            )
            if model_name and created.get("mode") != "llm":
                raise RuntimeError(f"已配置模型“{model_name}”未完成比较生成：{created.get('notice')}")
            rows = {row["dimension"]: row for row in created.get("rows", [])}
            if set(rows) != set(DIMENSIONS):
                raise RuntimeError(f"比较表缺少维度：{sorted(rows)}")
            duration = rows["服务期限"]["cells"]
            if len(duration) != 3 or any(
                cell["answer"] != UNSUPPORTED or cell["origin"] != "missing" or cell["sources"]
                for cell in duration
            ):
                raise RuntimeError(f"未披露的服务期限应明确留空：{duration}")

            cited_cells = [
                cell
                for dimension in DIMENSIONS[:2]
                for cell in rows[dimension]["cells"]
                if cell.get("sources")
            ]
            if not cited_cells:
                raise RuntimeError("价格和部署方式没有返回原文引用")
            for cell in cited_cells:
                for source in cell["sources"]:
                    source_url = urlsplit(urljoin(base_url, source["url"]))
                    source_query = parse_qs(source_url.query)
                    source_query["collection"] = [COLLECTION]
                    body, _ = call_api(
                        base_url,
                        urlunsplit(
                            (
                                "",
                                "",
                                source_url.path,
                                urlencode(source_query, doseq=True),
                                source_url.fragment,
                            )
                        ),
                    )
                    page = body.decode("utf-8")
                    excerpt = str(source["excerpt"]).removesuffix("…")
                    if any(
                        value and html.escape(value) not in page
                        for value in (source["title"], source["location"], excerpt)
                    ):
                        raise RuntimeError(f"引用页没有对应标题、位置或原文片段：{source['url']}")

            personal_document = by_title[sorted(expected_titles)[0]]["id"]
            edited = json_api(
                base_url,
                f"api/comparison-matrices/{created['id']}/cells",
                "PATCH",
                {
                    "collection": COLLECTION,
                    "dimension_index": DIMENSIONS.index("服务期限"),
                    "document_id": personal_document,
                    "value": "服务期限由我补充为 90 天。",
                },
            )
            reopened = json_api(
                base_url,
                f"api/comparison-matrices/{created['id']}?collection={COLLECTION}",
            )
            personal = next(
                cell for cell in reopened["rows"][2]["cells"]
                if cell["document_id"] == personal_document
            )
            if (
                edited["id"] != created["id"]
                or personal["answer"] != "服务期限由我补充为 90 天。"
                or personal["origin"] != "personal"
                or personal["generated_origin"] != "missing"
            ):
                raise RuntimeError("个人补充未能保存或重开后未保留标记")

            query = urlencode({"collection": COLLECTION})
            markdown_bytes, markdown_headers = call_api(
                base_url,
                f"api/comparison-matrices/{created['id']}/export?format=markdown&{query}",
            )
            csv_bytes, csv_headers = call_api(
                base_url,
                f"api/comparison-matrices/{created['id']}/export?format=csv&{query}",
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
                any(dimension not in markdown for dimension in DIMENSIONS)
                or any(title not in markdown for title in expected_titles)
                or "个人补充" not in markdown or "[1]" not in markdown
                or markdown.count("](") < len(cited_cells)
                or reader.fieldnames != ["比较维度", "资料", "结论", "内容来源", "来源编号", "原文位置", "原文片段", "来源链接"]
                or {row["比较维度"] for row in csv_rows} != set(DIMENSIONS)
                or {row["资料"] for row in csv_rows} != expected_titles
                or len(csv_rows) != 9
                or not supported_csv_rows
                or any(not row["来源编号"] or not row["原文片段"] or not row["来源链接"] for row in supported_csv_rows)
                or not any("[1]" in row["来源编号"] for row in supported_csv_rows)
                or len(missing_csv_rows) != 2
                or any(row["结论"] != UNSUPPORTED or row["来源编号"] or row["来源链接"] for row in missing_csv_rows)
                or len(personal_csv_rows) != 1
                or personal_csv_rows[0]["结论"] != "服务期限由我补充为 90 天。"
                or personal_csv_rows[0]["来源编号"]
                or "attachment" not in markdown_headers.get("Content-Disposition", "")
                or "attachment" not in csv_headers.get("Content-Disposition", "")
            ):
                raise RuntimeError("Markdown 或 CSV 下载内容缺少来源编号、缺失标记或个人补充标记")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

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
