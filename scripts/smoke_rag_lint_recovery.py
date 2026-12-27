#!/usr/bin/env python3
"""通过正式 CLI 和 HTTP 服务验收本地检索、摘录问答及引用原文。"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from smoke_import_citation_recovery import (
    DOCUMENTS,
    ROOT,
    clean_environment,
    run_cli,
    run_json_cli,
    verify_answer,
    verify_persistence,
)


def verify_http_workflow(
    environment: dict[str, str],
    work: Path,
    source_paths: dict[str, Path],
    document_ids: dict[str, int],
) -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    log_path = work / "serve.log"
    with log_path.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "local_rag.cli",
                "serve",
                "--no-browser",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=ROOT,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError(
                        f"真实工作台提前退出，退出码为 {server.returncode}。"
                    )
                try:
                    with urlopen(base_url + "/api/status", timeout=2):
                        break
                except HTTPError as error:
                    detail = error.read().decode("utf-8", errors="replace")
                    raise RuntimeError(
                        f"服务状态检查失败：HTTP {error.code}：{detail}"
                    ) from error
                except (URLError, OSError, TimeoutError):
                    time.sleep(0.1)
            else:
                raise RuntimeError("真实工作台未在 120 秒内就绪。")

            print(f"通过：真实工作台已在本机临时端口 {port} 启动。", flush=True)
            all_document_ids = set(document_ids.values())
            for title, document in DOCUMENTS.items():
                passage_id = verify_answer(
                    base_url,
                    title,
                    document,
                    document_ids[title],
                    all_document_ids,
                    source_paths[title],
                )
                print(
                    f"通过：{title} 的 /api/ask 返回 mode=extractive，"
                    f"引用 {passage_id} 的文件、摘录和原文页面一致。",
                    flush=True,
                )
            if server.poll() is not None:
                raise RuntimeError("真实工作台在 HTTP 验收结束前意外退出。")
        except Exception as error:
            log.flush()
            raise RuntimeError(
                f"真实 HTTP 验收失败：{error}\n服务日志：\n"
                f"{log_path.read_text(encoding='utf-8', errors='replace')}"
            ) from error
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=10)

    http_errors = [
        line
        for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if re.search(r'HTTP/\d(?:\.\d)?"\s+5\d\d\b', line)
    ]
    if http_errors:
        raise RuntimeError("工作台出现 HTTP 5xx 响应：\n" + "\n".join(http_errors))
    print("通过：HTTP 验收未出现 5xx，真实服务已关闭。", flush=True)


def main() -> int:
    print(
        "本验收仅检查本地检索与摘录问答，清除外部模型配置，"
        "不伪造模型响应；通过不代表真实模型生成已验收。",
        flush=True,
    )
    with tempfile.TemporaryDirectory(
        prefix="rag-lint-recovery-", dir=os.environ.get("TMPDIR")
    ) as temporary:
        work = Path(temporary)
        environment = clean_environment(work)
        source_paths: dict[str, Path] = {}
        for index, (title, document) in enumerate(DOCUMENTS.items(), start=1):
            source = work / title
            source.write_text(document["text"] + "\n", encoding="utf-8")
            source_paths[title] = source
            imported = run_json_cli(environment, "import", str(source))
            expected = {
                "imported": 1,
                "unchanged": 0,
                "removed": 0,
                "documents": index,
                "passages": 1,
                "errors": [],
            }
            if any(imported.get(name) != value for name, value in expected.items()):
                raise RuntimeError(f"正式 CLI 未成功导入脱敏资料 {title}：{imported}")

        document_ids = verify_persistence(
            environment, work / "collection.sqlite3", source_paths
        )
        print("通过：正式 CLI 导入两份合成中文资料，SQLite 持久化与重载一致。", flush=True)
        for title, document in DOCUMENTS.items():
            output = run_cli(environment, "search", document["question"])
            if (
                title not in output
                or document["text"] not in output
                or any(other_title in output for other_title in DOCUMENTS if other_title != title)
            ):
                raise RuntimeError(f"原文检索未准确命中 {title}：{output}")
        print("通过：CLI search 分别命中对应原文；此步骤未生成回答。", flush=True)
        verify_http_workflow(environment, work, source_paths, document_ids)

    print("通过：本地检索、摘录问答与来源回放完成，临时资料和数据库已清理。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
