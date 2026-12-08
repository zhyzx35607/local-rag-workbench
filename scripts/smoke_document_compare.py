"""Start the real web app and smoke-test chapter comparison over HTTP."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples" / "document_compare"


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _request(base_url: str, path: str, body: dict[str, object] | None = None) -> tuple[bytes, dict[str, str]]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    request = Request(f"{base_url}{path}", data=data, headers=headers)
    with urlopen(request, timeout=20) as response:
        return response.read(), dict(response.headers.items())


def _json(base_url: str, path: str, body: dict[str, object] | None = None) -> dict[str, object]:
    payload, _ = _request(base_url, path, body)
    return json.loads(payload)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="document-compare-", dir=os.environ.get("TMPDIR")) as temporary:
        temp_path = Path(temporary)
        port = _port()
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(temp_path / "collection.sqlite3")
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
                    index, _ = _request(base_url, "/")
                    break
                except URLError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("等待工作台启动超时")

            assert "比较文档版本" in index.decode("utf-8")
            app_js, _ = _request(base_url, "/static/app.js")
            assert b"new Blob([currentVersionComparisonMarkdown]" in app_js
            _json(base_url, "/api/collections", {"name": "version-demo"})
            imported = _json(
                base_url,
                "/api/import",
                {"path": str(SAMPLES), "collection": "version-demo"},
            )
            assert imported["imported"] == 2 and not imported["errors"]
            documents = _json(base_url, "/api/documents?collection=version-demo")["documents"]
            by_title = {document["title"]: document for document in documents}
            old = by_title["青禾设备巡检平台产品说明_1.2.md"]
            new = by_title["青禾设备巡检平台产品说明_1.3.md"]

            result = _json(
                base_url,
                "/api/document-compare",
                {"collection": "version-demo", "document_a_id": old["id"], "document_b_id": new["id"]},
            )
            sections = {section["title"].split(" › ")[-1]: section for section in result["sections"]}
            assert sections["人工巡检表归档"]["status"] == "removed"
            assert sections["移动端提醒"]["status"] == "added"
            assert sections["告警阈值与通知"]["status"] == "changed"
            assert sections["数据导出"]["status"] == "unchanged"
            alert_change = sections["告警阈值与通知"]["changes"][0]
            before, _ = _request(base_url, alert_change["before_url"])
            after, _ = _request(base_url, alert_change["after_url"])
            assert "3 次".encode("utf-8") in before and "2 次".encode("utf-8") in after

            markdown_path = temp_path / "document-changes.md"
            markdown_path.write_text(result["markdown"], encoding="utf-8")
            markdown = markdown_path.read_text(encoding="utf-8")
            assert "青禾设备巡检平台产品说明_1.2.md" in markdown
            assert "青禾设备巡检平台产品说明_1.3.md" in markdown
            assert "移动端提醒" in markdown and "人工巡检表归档" in markdown

            identical = _json(
                base_url,
                "/api/document-compare",
                {"collection": "version-demo", "document_a_id": new["id"], "document_b_id": new["id"]},
            )
            assert identical["has_changes"] is False
            assert "未发现文本变化" in identical["markdown"]
            print("版本比较冒烟通过：两版样例已导入，三类变化、来源跳转、Markdown 清单和同文无变化均已核对。")
            return 0
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
