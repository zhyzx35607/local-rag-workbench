"""通过正式入口验证资料问答、真实模型 HTTP 传输和来源链路。"""

from __future__ import annotations

import hashlib
import html
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TextIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from rag_workbench.cli_i18n import ChineseArgumentParser


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "资料链路验证"
QUESTION = "差旅住宿每日报销上限是多少？"
MODEL = "local-http-transport-test"
DOCUMENTS = {
    "差旅制度_示例甲.md": "# 差旅制度示例甲\n差旅住宿每日报销上限为 500 元。\n",
    "差旅制度_示例乙.md": "# 差旅制度示例乙\n差旅住宿每日报销上限为 300 元。\n",
}


def record(log: TextIO, event: str, **details: object) -> None:
    payload = {"时间": datetime.now(timezone.utc).isoformat(), "事件": event, **details}
    log.write(json.dumps(payload, ensure_ascii=False) + "\n")
    log.flush()


def require(condition: object, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


class Client:
    def __init__(self, base_url: str, log: TextIO):
        self.base_url = base_url
        self.log = log
        self.opener = build_opener(ProxyHandler({}))

    def request(
        self,
        path: str,
        body: dict | bytes | None = None,
        timeout: float = 30,
        content_type: str | None = None,
    ) -> bytes:
        require(
            path.startswith("/") and not urlsplit(path).netloc,
            "仅允许访问本地工作台路径。",
        )
        if isinstance(body, bytes):
            data = body
            headers = {
                "Content-Type": content_type or "application/octet-stream"
            }
            logged_body = body.decode("utf-8", errors="replace")
        else:
            data = (
                None
                if body is None
                else json.dumps(body, ensure_ascii=False).encode("utf-8")
            )
            headers = {} if body is None else {"Content-Type": "application/json"}
            logged_body = body
        request = Request(self.base_url + path, data=data, headers=headers)
        details = {
            "方法": request.get_method(),
            "地址": request.full_url,
            "请求": logged_body,
        }
        try:
            with self.opener.open(request, timeout=timeout) as response:
                content = response.read()
                record(
                    self.log,
                    "工作台 HTTP",
                    **details,
                    状态=response.status,
                    响应头=dict(response.headers),
                    响应=content.decode("utf-8"),
                )
                return content
        except HTTPError as error:
            record(
                self.log,
                "工作台 HTTP 失败",
                **details,
                状态=error.code,
                响应=error.read().decode("utf-8", errors="replace"),
            )
            raise RuntimeError(
                f"工作台 HTTP 请求失败，状态码为 {error.code}。"
            ) from error
        except (URLError, TimeoutError) as error:
            record(self.log, "工作台连接失败", **details, 错误=str(error))
            raise

    def json(self, path: str, body: dict | None = None) -> dict:
        return json.loads(self.request(path, body))


@contextmanager
def model_test_service(log: TextIO):
    """启动可控的本地测试服务，不替换工作台内部模块，也不验证回答质量。"""
    exchanges: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            request_body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            response_status = 200
            try:
                payload = json.loads(request_body)
                require(self.path == "/v1/chat/completions", "测试服务收到非预期路径。")
                require(
                    not self.headers.get("Authorization"), "本地测试服务不应接收凭据。"
                )
                require(payload.get("model") == MODEL, "测试服务收到非预期模型名称。")
                require(
                    isinstance(payload.get("messages"), list), "模型请求缺少消息列表。"
                )
                digest = hashlib.sha256(request_body).hexdigest()
                answer = (
                    f"本地可控模型测试服务已收到 HTTP 请求，校验标记为 {digest}。[1] "
                    "此响应只验证传输，不代表回答质量。"
                )
                response_body = {
                    "id": f"http-test-{digest}",
                    "object": "chat.completion",
                    "model": MODEL,
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": answer},
                            "finish_reason": "stop",
                        }
                    ],
                }
            except Exception as error:
                response_status = 400
                response_body = {"error": str(error)}
            exchange = {
                "路径": self.path,
                "请求": request_body.decode("utf-8", errors="replace"),
                "状态": response_status,
                "响应": response_body,
                "请求头": {
                    name: self.headers.get(name)
                    for name in ("Content-Type", "User-Agent")
                },
            }
            exchanges.append(exchange)
            record(log, "本地可控模型测试 HTTP", **exchange)
            content = json.dumps(response_body, ensure_ascii=False).encode("utf-8")
            self.send_response(response_status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, format: str, *args: object) -> None:
            record(log, "本地测试服务访问", 消息=format % args)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(
        target=server.serve_forever, name="本地模型测试服务", daemon=True
    )
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}/v1"
    record(log, "测试服务启动", 地址=base_url, 回答质量验收=False)
    try:
        yield base_url, exchanges
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        require(not thread.is_alive(), "本地模型测试服务未能停止。")
        record(log, "测试服务已停止")


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def check_process(server: subprocess.Popen) -> None:
    returncode = server.poll()
    if returncode is not None:
        if returncode:
            raise subprocess.CalledProcessError(returncode, server.args)
        raise RuntimeError("工作台在验证完成前提前退出。")


def verify(
    client: Client, server: subprocess.Popen, work: Path, exchanges: list[dict]
) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        check_process(server)
        try:
            client.request("/api/status", timeout=1)
            break
        except (URLError, TimeoutError):
            time.sleep(0.1)
    else:
        raise RuntimeError("等待工作台启动超时。")

    index = client.request("/").decode("utf-8")
    require("资料" in index, "工作台首页未返回预期内容。")
    client.json("/api/collections", {"name": COLLECTION})
    for title, content in DOCUMENTS.items():
        upload_path = "/api/upload?" + urlencode(
            {"filename": title, "collection": COLLECTION, "ocr": "false"}
        )
        result = json.loads(
            client.request(
                upload_path,
                content.encode("utf-8"),
                content_type="text/markdown; charset=utf-8",
            )
        )
        require(
            result.get("imported") == 1 and not result.get("errors"),
            "脱敏示例资料导入失败。",
        )

    query = urlencode({"collection": COLLECTION})
    documents = client.json(f"/api/documents?{query}")["documents"]
    by_title = {document["title"]: document for document in documents}
    require(set(by_title) == set(DOCUMENTS), "工作台返回的资料清单不匹配。")
    for title, content in DOCUMENTS.items():
        document = by_title[title]
        request_count = len(exchanges)
        answer = client.json(
            "/api/ask",
            {
                "collection": COLLECTION,
                "question": QUESTION,
                "document_ids": [document["id"]],
            },
        )
        require(
            answer.get("mode") == "llm" and not answer.get("notice"),
            "模型传输未完成，或已降级为摘录回答。",
        )
        require(
            len(exchanges) == request_count + 1,
            "未观察到本次问答的真实模型 HTTP 请求。",
        )
        exchange = exchanges[-1]
        require(exchange["状态"] == 200, "本地模型测试服务拒绝了请求。")
        payload = json.loads(exchange["请求"])
        messages = payload["messages"]
        prompt = "\n".join(
            str(message.get("content", ""))
            for message in messages
            if isinstance(message, dict)
        )
        selected_text = next(
            line.strip()
            for line in content.splitlines()
            if line.strip() and not line.startswith("# ")
        )
        require(
            QUESTION in prompt and title in prompt and selected_text in prompt,
            "模型请求未包含问题及选定原文。",
        )
        other_title = next(other for other in DOCUMENTS if other != title)
        other_text = next(
            line.strip()
            for line in DOCUMENTS[other_title].splitlines()
            if line.strip() and not line.startswith("# ")
        )
        require(
            other_title not in prompt and other_text not in prompt,
            "模型请求混入了未选资料。",
        )
        expected_answer = exchange["响应"]["choices"][0]["message"]["content"]
        require(
            answer.get("answer") == expected_answer,
            "模型 HTTP 响应未完整传回问答接口。",
        )
        scope = answer.get("source_scope", {})
        require(
            scope.get("mode") == "selected"
            and scope.get("document_ids") == [document["id"]],
            "问答没有限定到所选资料。",
        )
        require(
            scope.get("matched_document_ids") == [document["id"]],
            "问答命中了错误的资料。",
        )
        sources = answer.get("sources", [])
        require(
            sources and scope.get("result_count") == len(sources),
            "问答没有返回可核对的来源。",
        )
        for source in sources:
            require(
                source.get("document_id") == document["id"]
                and source.get("title") == title,
                "问答来源不属于选定资料。",
            )
            require(
                content.strip() in source.get("excerpt", ""),
                "来源摘录与导入的原文不一致。",
            )
            source_url = source.get("url", "")
            require(source_url.startswith("/source/"), "问答没有返回正式来源入口。")
            page = html.unescape(client.request(source_url).decode("utf-8"))
            require(
                title in page and content.strip() in page,
                "实际打开的来源页与所选原文不一致。",
            )
        check_process(server)
    require(len(exchanges) == len(DOCUMENTS), "模型请求数量与实际问答次数不符。")


def run(work: Path, log: TextIO) -> int:
    exit_code = 0
    server = None
    with (
        (work / "http.jsonl").open("w", encoding="utf-8") as http_log,
        (work / "model.jsonl").open("w", encoding="utf-8") as model_log,
        (work / "app.log").open("w", encoding="utf-8") as app_log,
    ):
        try:
            with model_test_service(model_log) as (model_url, exchanges):
                environment = os.environ.copy()
                for name in (
                    "LOCAL_RAG_BASE_URL",
                    "LOCAL_RAG_API_KEY",
                    "LOCAL_RAG_MODEL",
                    "OPENAI_BASE_URL",
                    "OPENAI_API_BASE",
                    "OPENAI_API_KEY",
                    "OPENAI_MODEL",
                    "HTTP_PROXY",
                    "HTTPS_PROXY",
                    "ALL_PROXY",
                    "http_proxy",
                    "https_proxy",
                    "all_proxy",
                ):
                    environment.pop(name, None)
                environment.update(
                    {
                        "LOCAL_RAG_DB": str(work / "knowledge.sqlite3"),
                        "LOCAL_RAG_BASE_URL": model_url,
                        "LOCAL_RAG_MODEL": MODEL,
                        "PYTHONDONTWRITEBYTECODE": "1",
                        "TMPDIR": str(work),
                        "TMP": str(work),
                        "TEMP": str(work),
                        "SQLITE_TMPDIR": str(work),
                        "NO_PROXY": "127.0.0.1,localhost",
                        "no_proxy": "127.0.0.1,localhost",
                    }
                )
                port = available_port()
                executable = shutil.which("rag-workbench")
                require(
                    executable is not None,
                    "当前环境找不到已安装的 rag-workbench 可执行入口。",
                )
                command = [
                    executable,
                    "serve",
                    "--no-browser",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ]
                record(
                    log,
                    "正式应用启动",
                    命令=command,
                    资料库=environment["LOCAL_RAG_DB"],
                )
                server = subprocess.Popen(
                    command,
                    cwd=work,
                    env=environment,
                    stdout=app_log,
                    stderr=subprocess.STDOUT,
                )
                try:
                    verify(
                        Client(f"http://127.0.0.1:{port}", http_log),
                        server,
                        work,
                        exchanges,
                    )
                    record(
                        log,
                        "链路验证通过",
                        导入资料数=2,
                        限定问答数=2,
                        实际模型请求数=len(exchanges),
                        来源页已打开=True,
                        回答质量验收=False,
                    )
                finally:
                    returncode = server.poll()
                    if returncode is None:
                        server.terminate()
                        try:
                            server.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            server.kill()
                            server.wait(timeout=5)
                    else:
                        exit_code = (
                            returncode
                            if returncode > 0
                            else 128 - returncode
                            if returncode
                            else 1
                        )
                    record(log, "正式应用已停止", 退出码=server.returncode)
        except KeyboardInterrupt:
            exit_code = 130
            record(log, "验证被中断", 详情=traceback.format_exc())
        except Exception as error:
            if isinstance(error, subprocess.CalledProcessError):
                exit_code = (
                    error.returncode if error.returncode > 0 else 128 - error.returncode
                )
            exit_code = exit_code or 1
            record(log, "验证失败", 详情=traceback.format_exc())
    return exit_code


def main() -> int:
    parser = ChineseArgumentParser(
        description="启动真实工作台及本地可控模型测试服务，验证导入、限定问答与来源 HTTP 链路。",
        epilog="测试响应只用于核对传输，不代表真实模型回答质量。所有临时资料及完整日志均保留在 TMPDIR 内。",
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        metavar="日志目录",
        help="指定 TMPDIR 内尚不存在的日志目录，默认自动创建",
    )
    args = parser.parse_args()
    temporary = os.environ.get("TMPDIR")
    if not temporary or not Path(temporary).is_dir():
        parser.error("请先将 TMPDIR 设置为已存在的可写临时目录。")
    temporary_root = Path(temporary).resolve()
    if args.log_dir is None:
        work = Path(
            tempfile.mkdtemp(prefix="current-lint-recovery-", dir=temporary_root)
        )
    else:
        work = args.log_dir.expanduser().resolve()
        if temporary_root not in work.parents:
            parser.error("日志目录必须位于 TMPDIR 内。")
        if work.exists():
            parser.error("日志目录已经存在，请选择新目录以保留既有记录。")
        work.mkdir(parents=True)
    print(
        "使用本地可控模型测试服务：只验证 HTTP 传输和来源，不验证回答质量。", flush=True
    )
    print(f"完整运行日志：{work}", flush=True)
    with (work / "run.jsonl").open("w", encoding="utf-8") as log:
        record(
            log,
            "冒烟开始",
            日志目录=str(work),
            资料说明="两份原创虚构脱敏示例，不含真实个人或机构信息。",
        )
        exit_code = run(work, log)
        record(log, "冒烟结束", 退出码=exit_code)
    if exit_code:
        print(
            f"冒烟未通过，退出码为 {exit_code}；请检查完整运行日志。", file=sys.stderr
        )
    else:
        print(
            "冒烟通过：两份资料已导入，限定问答已完成，真实模型 HTTP 传输及对应来源页已核对。"
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
