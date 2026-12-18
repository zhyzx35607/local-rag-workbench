#!/usr/bin/env python3
"""Exercise saved shared-answer citations using isolated, real UI imports."""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
COLLECTION = "分享双原文引用冒烟验证"
QUESTION = "未拆封商品的退款期限是多久，质量问题退货的运费由谁承担？"
DOCUMENTS = (
    {
        "filename": "退款期限说明.md",
        "heading": "退款期限说明",
        "excerpt": "未拆封商品购买后 30 天内可以申请退款。申请退款时必须保留订单号并联系客服。",
        "answer_fragment": "30 天内可以申请退款",
    },
    {
        "filename": "退货运费说明.md",
        "heading": "退货运费说明",
        "excerpt": "质量问题退货由商家承担退货运费。申请退款时应先联系客服并提供质量照片。",
        "answer_fragment": "质量问题退货由商家承担退货运费",
    },
)
DATABASE_NAME = re.compile(r"\.(?:sqlite3?|db|duckdb)(?:-(?:wal|shm|journal)|\.wal)?$", re.I)


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_server(server: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"工作台启动失败：{log[-4000:] or '无输出'}")
        try:
            with urlopen(f"{base_url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.1)
    raise RuntimeError("等待隔离工作台启动超时")


def safe_url(url: str) -> str:
    parsed = urlsplit(url)
    path = re.sub(r"(/s/)[^/]+", r"\1[redacted]", parsed.path)
    query = urlencode([
        (name, "[redacted]" if "token" in name.lower() else value)
        for name, value in parse_qsl(parsed.query, keep_blank_values=True)
    ])
    return urlunsplit((parsed.scheme, parsed.netloc, path, query, parsed.fragment))


def redact(value: object, secrets: list[str]) -> object:
    if isinstance(value, dict):
        return {key: redact(item, secrets) for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item, secrets) for item in value]
    if isinstance(value, str):
        value = re.sub(r"(/s/)[A-Za-z0-9_-]+", r"\1[redacted]", value)
        value = re.sub(r"((?:share_)?token=)[^&#\s\"'<>]+", r"\1[redacted]", value)
        for secret in secrets:
            value = value.replace(secret, "[redacted]")
    return value


def write_json(path: Path, value: object, secrets: list[str]) -> None:
    path.write_text(
        json.dumps(redact(value, secrets), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def file_state(path: Path) -> dict[str, object]:
    if not path.exists():
        return {"exists": False}
    checksum = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            checksum.update(block)
    stat = path.stat()
    return {
        "exists": True,
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "sha256": checksum.hexdigest(),
    }


def database_state() -> dict[str, object]:
    production_paths = {Path.home() / ".local/share/local-rag/collection.sqlite3"}
    if os.environ.get("LOCAL_RAG_DB"):
        production_paths.add(Path(os.environ["LOCAL_RAG_DB"]).expanduser().resolve())
    production = {}
    for database in sorted(production_paths):
        for suffix in ("", "-wal", "-shm", "-journal", ".wal"):
            path = Path(f"{database}{suffix}")
            production[str(path)] = file_state(path)
    repository = {}
    excluded = {".git", ".tmp", ".venv", "__pycache__", "node_modules", ".pytest_cache"}
    for directory, directories, filenames in os.walk(ROOT):
        directories[:] = sorted(name for name in directories if name not in excluded)
        for filename in sorted(filenames):
            if DATABASE_NAME.search(filename):
                path = Path(directory) / filename
                repository[str(path.relative_to(ROOT))] = file_state(path)
    return {"production": production, "repository": repository, "excluded_directories": sorted(excluded)}


def upload_through_workspace(page, document: Path) -> None:
    page.locator("#upload-file").set_input_files(str(document))
    with page.expect_response("**/api/upload?**", timeout=120_000) as pending:
        page.locator("#import-button").click()
    assert pending.value.ok, f"导入资料失败：HTTP {pending.value.status}"
    expect(page.locator("#import-feedback")).to_contain_text("已添加 1 份文档", timeout=60_000)
    expect(page.locator("#import-button")).to_be_enabled()


def main() -> int:
    temporary_root = Path(os.environ.get("TMPDIR") or tempfile.gettempdir()).expanduser().resolve()
    if temporary_root == ROOT or ROOT in temporary_root.parents:
        raise RuntimeError("请将 TMPDIR 设为仓库外的临时目录；冒烟不会向仓库写入资料或数据库。")
    temporary_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="localrag-shared-answer-citations-", dir=temporary_root))
    document_directory = work / "documents"
    database_directory = work / "database"
    document_directory.mkdir()
    database_directory.mkdir()
    log_path = work / "uvicorn.log"
    secrets: list[str] = []
    steps: list[dict[str, object]] = []
    navigation_responses: dict[str, int] = {}
    expected_stale_targets: set[str] = set()
    browser_errors: dict[str, list[object]] = {
        "console_errors": [], "page_errors": [], "http_5xx": [], "expected_http_410_diagnostics": [],
    }
    result: dict[str, object] = {"passed": False, "artifact_directory": str(work)}
    before = database_state()
    write_json(work / "database-before.json", before, secrets)
    server: subprocess.Popen[bytes] | None = None

    def record(step: str, **details: object) -> None:
        steps.append({"step": step, **details})
        write_json(work / "navigation.json", steps, secrets)

    def screenshot(page, name: str) -> str:
        page.screenshot(path=str(work / name), full_page=True)
        return name

    def without_fragment(url: str) -> str:
        parsed = urlsplit(url)
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))

    def watch_page(page) -> None:
        def on_console(message) -> None:
            if message.type != "error":
                return
            entry = {"text": message.text, "location": message.location, "page": safe_url(page.url)}
            location = str(message.location.get("url") or page.url)
            expected_410 = (
                "Failed to load resource:" in message.text
                and "410" in message.text
                and without_fragment(location) in expected_stale_targets
            )
            browser_errors["expected_http_410_diagnostics" if expected_410 else "console_errors"].append(entry)

        page.on("console", on_console)
        page.on("pageerror", lambda error: browser_errors["page_errors"].append(str(error)))

    def on_response(response) -> None:
        if response.status >= 500:
            browser_errors["http_5xx"].append({"url": safe_url(response.url), "status": response.status})
        if response.request.is_navigation_request():
            navigation_responses[without_fragment(response.url)] = response.status

    try:
        for document in DOCUMENTS:
            (document_directory / document["filename"]).write_text(
                f"# {document['heading']}\n\n{document['excerpt']}\n", encoding="utf-8",
            )
        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(database_directory / "collection.sqlite3")
        for name in (
            "LOCAL_RAG_BASE_URL", "LOCAL_RAG_MODEL", "LOCAL_RAG_API_KEY", "OPENAI_BASE_URL",
            "OPENAI_API_BASE", "OPENAI_MODEL", "OPENAI_API_KEY",
        ):
            environment.pop(name, None)
        with log_path.open("w", encoding="utf-8") as log:
            server = subprocess.Popen(
                [
                    sys.executable, "-m", "uvicorn", "local_rag.web:create_app", "--factory",
                    "--host", "127.0.0.1", "--port", str(port), "--no-access-log",
                ],
                cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT,
            )
            wait_for_server(server, base_url, log_path)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
                context.on("page", watch_page)
                context.on("response", on_response)
                page = context.new_page()
                workspace_response = page.goto(base_url, wait_until="domcontentloaded")
                assert workspace_response is not None and workspace_response.ok
                page.locator("#ask-form").wait_for(state="visible")
                page.locator("#new-collection-name").fill(COLLECTION)
                page.locator('#create-collection-form button[type="submit"]').click()
                page.wait_for_function(
                    "value => document.querySelector('#collection-select').value === value", arg=COLLECTION,
                )
                for document in DOCUMENTS:
                    upload_through_workspace(page, document_directory / document["filename"])
                    record("import_document_through_ui", filename=document["filename"], excerpt=document["excerpt"])

                page.locator("#question").fill(QUESTION)
                with page.expect_response("**/api/ask", timeout=60_000) as ask_response:
                    page.locator("#ask-button").click()
                assert ask_response.value.ok
                answer_payload = ask_response.value.json()
                assert answer_payload["mode"] == "extractive", "冒烟必须使用真实离线检索问答"
                answer_element = page.locator("#answer-area .answer-text").first
                expect(answer_element).to_be_visible(timeout=30_000)
                for document in DOCUMENTS:
                    expect(answer_element).to_contain_text(document["answer_fragment"])
                answer = answer_element.inner_text()
                expect(page.locator("#answer-source-filter-results .source-card")).to_have_count(2)
                record(
                    "ask_real_question", question=QUESTION, answer=answer, mode=answer_payload["mode"],
                    screenshot=screenshot(page, "01-workspace-answer.png"),
                )

                page.locator("#chat-pin-toggle-button").click()
                page.locator(".chat-pin-open-button").click()
                detail = page.locator("#chat-pin-detail")
                expect(detail.locator(".answer-text")).to_have_text(answer)
                controls = detail.locator(".answer-share-row")
                with page.expect_response("**/api/answer-shares") as create_response:
                    controls.locator(".answer-share-create-button").click()
                assert create_response.value.ok
                share = create_response.value.json()["share"]
                secrets.append(share["token"])
                assert share["question"] == QUESTION and share["answer"] == answer
                assert share["collection"] == COLLECTION and share["mode"] == "extractive"
                assert len(share["sources"]) == len(DOCUMENTS)
                share_url = urljoin(base_url, share["url"])
                specifications = []
                for index, source in enumerate(share["sources"], start=1):
                    matches = [document for document in DOCUMENTS if document["filename"] == source["title"]]
                    assert len(matches) == 1, "分享引用未对应本次真实导入的资料"
                    document = matches[0]
                    assert source["excerpt"] == document["excerpt"]
                    assert source["location"] == f"Heading: {document['heading']} · line 3"
                    content_hash = hashlib.sha256(document["excerpt"].encode("utf-8")).hexdigest()
                    assert source["content_sha256"] == content_hash
                    assert Path(source["file"]).is_relative_to(database_directory)
                    specifications.append({
                        **source, "number": source.get("citation_number", index), "hash": content_hash,
                    })
                assert len({source["id"] for source in specifications}) == 2
                assert len({source["file"] for source in specifications}) == 2
                record("save_answer_and_publish_share", url=safe_url(share_url), source_count=2)

                page.reload(wait_until="domcontentloaded")
                page.locator(".chat-pin-open-button").click()
                expect(detail.locator(".answer-text")).to_have_text(answer)
                expect(controls.locator(".answer-share-open-button")).to_be_visible()
                with page.expect_popup() as share_popup:
                    controls.locator(".answer-share-open-button").click()
                shared_page = share_popup.value
                shared_page.wait_for_load_state("domcontentloaded")
                expect(shared_page.locator("#answer .answer")).to_contain_text(answer)
                for source in specifications:
                    expect(shared_page.locator(f"#source-{source['number']} .excerpt")).to_have_text(source["excerpt"])
                record(
                    "reopen_persisted_shared_answer", url=safe_url(shared_page.url),
                    screenshot=screenshot(shared_page, "02-published-share.png"),
                )

                with shared_page.expect_download() as download_info:
                    shared_page.locator("#save-share").click()
                saved_html = work / "saved-shared-answer.html"
                download_info.value.save_as(saved_html)
                saved_page = context.new_page()
                saved_response = saved_page.goto(saved_html.as_uri(), wait_until="domcontentloaded")
                assert saved_response is not None and saved_response.ok
                expect(saved_page.locator("#answer .answer")).to_contain_text(answer)
                record(
                    "save_html_and_open_saved_page", url=safe_url(saved_page.url),
                    screenshot=screenshot(saved_page, "03-saved-html-opened.png"),
                )

                def follow_citation(answer_page, source, stage: str, *, return_to_answer: bool = True):
                    number = source["number"]
                    fragment = f"source-{number}"
                    citation = answer_page.locator(f'a[href="#{fragment}"]').filter(has_text=f"[{number}]").first
                    expect(citation).to_be_visible()
                    citation.click()
                    assert urlsplit(answer_page.url).fragment == fragment
                    card = answer_page.locator(f"article#{fragment}")
                    expect(card).to_be_visible()
                    assert card.evaluate("element => element.matches(':target')")
                    card_background = card.evaluate("element => getComputedStyle(element).backgroundColor")
                    assert card_background not in {"transparent", "rgba(0, 0, 0, 0)"}
                    expect(card.locator(".excerpt")).to_have_text(source["excerpt"])
                    link = card.locator("a.source-precise-link")
                    expect(link).to_be_visible()
                    href = link.get_attribute("href")
                    assert href
                    target = urljoin(answer_page.url, href)
                    parsed_target = urlsplit(target)
                    query = parse_qs(parsed_target.query)
                    assert parsed_target.path == f"/source/{source['id']}"
                    assert query.get("collection") == [COLLECTION]
                    assert query.get("content_sha256") == [source["hash"]]
                    assert query.get("selection_start") == ["0"]
                    assert query.get("selection_end") == [str(len(source["excerpt"]))]
                    assert query.get("share_token") == [share["token"]]
                    assert query.get("source_number", query.get("citation_number")) == [str(number)]
                    with answer_page.expect_popup() as source_popup:
                        link.click()
                    original = source_popup.value
                    original.wait_for_load_state("domcontentloaded")
                    assert original.url == target
                    assert navigation_responses.get(without_fragment(original.url)) == 200
                    expect(original.locator("h1")).to_have_text(source["title"])
                    expect(original.locator(".source-location")).to_have_text(source["location"])
                    expect(original.locator("#annotation-source-text")).to_have_text(source["excerpt"])
                    highlight = original.locator("mark#selection-highlight")
                    expect(highlight).to_have_text(source["excerpt"])
                    expect(highlight).to_be_visible()
                    highlight_background = highlight.evaluate("element => getComputedStyle(element).backgroundColor")
                    assert highlight_background not in {"transparent", "rgba(0, 0, 0, 0)"}
                    back = original.get_by_role("link", name=re.compile("返回分享回答"))
                    return_target = urljoin(original.url, back.get_attribute("href") or "")
                    assert return_target == f"{share_url}#{fragment}"
                    record(
                        f"{stage}_citation_to_original", citation_number=number, title=source["title"],
                        document_id=source.get("document_id"), passage_id=source["id"],
                        clicked_target=safe_url(target), actual_target=safe_url(original.url), http_status=200,
                        excerpt=source["excerpt"], location=source["location"], content_sha256=source["hash"],
                        selection_start=0, selection_end=len(source["excerpt"]),
                        source_card_highlight=card_background, excerpt_highlight=highlight_background,
                        return_target=safe_url(return_target),
                        screenshot=screenshot(original, f"{stage}-source-{number}.png"),
                    )
                    if not return_to_answer:
                        return original
                    with original.expect_navigation(wait_until="domcontentloaded") as returned:
                        back.click()
                    assert returned.value is not None and returned.value.ok
                    assert original.url == return_target
                    expect(original.locator("#answer .answer")).to_contain_text(answer)
                    assert original.locator(f"#{fragment}").evaluate("element => element.matches(':target')")
                    record(
                        f"{stage}_return_to_corresponding_answer", citation_number=number,
                        actual_target=safe_url(original.url), http_status=returned.value.status,
                        screenshot=screenshot(original, f"{stage}-returned-{number}.png"),
                    )
                    original.close()
                    return None

                for source in specifications:
                    follow_citation(shared_page, source, "published")
                    follow_citation(saved_page, source, "saved-html")
                saved_page.close()

                changed_source = next(source for source in specifications if source["title"] == DOCUMENTS[0]["filename"])
                healthy_source = next(source for source in specifications if source["title"] == DOCUMENTS[1]["filename"])
                stale_page = follow_citation(shared_page, changed_source, "before-replacement", return_to_answer=False)
                expected_stale_targets.add(without_fragment(stale_page.url))
                revision_directory = document_directory / "revision"
                revision_directory.mkdir()
                replacement = revision_directory / DOCUMENTS[0]["filename"]
                replacement.write_text(
                    f"# {DOCUMENTS[0]['heading']}\n\n未拆封商品购买后 45 天内可以申请退款。申请退款时请提供新订单号。\n",
                    encoding="utf-8",
                )
                upload_through_workspace(page, replacement)
                stale_response = stale_page.reload(wait_until="domcontentloaded")
                assert stale_response is not None and stale_response.status == 410
                expect(stale_page.locator("body")).to_contain_text("原文已更新")
                expect(stale_page.locator("body")).to_contain_text("引用快照")
                back = stale_page.get_by_role("link", name=re.compile("返回分享回答"))
                stale_return_target = urljoin(stale_page.url, back.get_attribute("href") or "")
                assert stale_return_target == f"{share_url}#source-{changed_source['number']}"
                record(
                    "stale_open_original_http_410", actual_target=safe_url(stale_page.url), http_status=410,
                    notice=stale_page.locator("body").inner_text(), return_target=safe_url(stale_return_target),
                    screenshot=screenshot(stale_page, "04-stale-original-410.png"),
                )
                with stale_page.expect_navigation(wait_until="domcontentloaded") as stale_return:
                    back.click()
                assert stale_return.value is not None and stale_return.value.ok
                assert stale_page.url == stale_return_target
                expect(stale_page.locator("#answer .answer")).to_contain_text(answer)
                record("stale_original_return_to_answer", actual_target=safe_url(stale_page.url), http_status=200)
                stale_page.close()

                share_response = shared_page.reload(wait_until="domcontentloaded")
                assert share_response is not None and share_response.ok
                expect(shared_page.locator("#answer .answer")).to_contain_text(answer)
                stale_card = shared_page.locator(f"#source-{changed_source['number']}")
                expect(stale_card.locator(".excerpt")).to_have_text(changed_source["excerpt"])
                expect(stale_card.locator("a.source-link")).to_have_count(0)
                expect(stale_card.locator("a.source-precise-link")).to_have_count(0)
                expect(stale_card).to_contain_text(re.compile("已更新|已失效|不可用"))
                expect(shared_page.locator("body")).not_to_contain_text("45 天内可以申请退款")
                record(
                    "share_reload_disables_only_stale_source", actual_target=safe_url(shared_page.url),
                    http_status=share_response.status, snapshot_preserved=True, stale_source_links=0,
                    notice=stale_card.inner_text(), screenshot=screenshot(shared_page, "05-share-stale-source-notice.png"),
                )
                follow_citation(shared_page, healthy_source, "healthy-after-replacement")
                result["checks"] = {
                    "real_ui_imported_documents": len(DOCUMENTS), "retrieval_only_answer": True,
                    "saved_answer_reopened": True, "saved_html_opened": True,
                    "distinct_originals_verified": 2, "exact_excerpts_and_highlights": True,
                    "corresponding_answer_returns": True, "stale_source_notice_and_snapshot": True,
                    "stale_original_410_and_return": True, "healthy_source_still_navigable": True,
                }
            finally:
                browser.close()
        assert not browser_errors["console_errors"], "浏览器出现非预期 console.error，见 browser-errors.json"
        assert not browser_errors["page_errors"], "浏览器出现 pageerror，见 browser-errors.json"
        assert not browser_errors["http_5xx"], "浏览器出现 HTTP 5xx，见 browser-errors.json"
        result["passed"] = True
    except Exception:
        result["error"] = traceback.format_exc()
        print(str(redact(traceback.format_exc(), secrets)), file=sys.stderr, flush=True)
    finally:
        if server is not None:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
            result["server_stopped"] = server.poll() is not None
        after = database_state()
        write_json(work / "database-after.json", after, secrets)
        unchanged = before == after
        result["database_isolation"] = {
            "database": str(database_directory / "collection.sqlite3"),
            "documents": str(document_directory), "temporary_root": str(temporary_root),
            "production_and_repository_unchanged": unchanged,
            "new_repository_database_files": sorted(set(after["repository"]) - set(before["repository"])),
        }
        if not unchanged:
            result["passed"] = False
            print("失败：正式或仓库数据库状态发生变化，见 database-before/after.json。", file=sys.stderr)
        if log_path.exists():
            log_path.write_text(str(redact(log_path.read_text(encoding="utf-8", errors="replace"), secrets)), encoding="utf-8")
        write_json(work / "browser-errors.json", browser_errors, secrets)
        write_json(work / "navigation.json", steps, secrets)
        write_json(work / "results.json", result, secrets)
        print(f"冒烟验证产物保存在：{work}", flush=True)
    if result["passed"]:
        print("通过：双原文引用、编号定位、高亮与回链、网页保存、失效提示、HTTP 410 及数据库隔离。")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
