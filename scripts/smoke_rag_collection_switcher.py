#!/usr/bin/env python3
"""Exercise collection-scoped retrieval through a real local HTTP server."""

from __future__ import annotations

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
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

from playwright.sync_api import BrowserContext, Page, expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def request_json(
    url: str,
    payload: dict[str, object] | None = None,
    *,
    timeout: float = 30,
) -> dict[str, object]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    request = Request(
        url,
        data=data,
        headers=headers,
        method="GET" if payload is None else "POST",
    )
    with urlopen(request, timeout=timeout) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not isinstance(result, dict):
        raise AssertionError(f"Expected a JSON object from {url}: {result!r}")
    return result


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_for_server(base_url: str, server: subprocess.Popen[bytes], log_path: Path) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if server.poll() is not None:
            log = log_path.read_text(encoding="utf-8")
            raise RuntimeError(f"Local RAG server exited with {server.returncode}:\n{log}")
        try:
            request_json(f"{base_url}/api/status", timeout=2)
            return
        except (OSError, URLError, TimeoutError):
            time.sleep(0.2)
    log = log_path.read_text(encoding="utf-8")
    raise RuntimeError(f"Timed out waiting for Local RAG server:\n{log}")


def stop_server(server: subprocess.Popen[bytes]) -> None:
    if server.poll() is not None:
        return
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait(timeout=10)


def install_browser_monitors(
    context: BrowserContext,
    console_errors: list[str],
    page_errors: list[str],
    http_errors: list[str],
) -> None:
    def monitor_page(page: Page) -> None:
        page.on(
            "console",
            lambda message: console_errors.append(message.text)
            if message.type == "error"
            else None,
        )
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on(
            "response",
            lambda response: http_errors.append(f"{response.status} {response.url}")
            if response.status >= 400
            else None,
        )

    context.on("page", monitor_page)
    for page in context.pages:
        monitor_page(page)


def submit_browser_search(page: Page, collection_name: str, query: str) -> list[dict[str, object]]:
    page.locator("#search-query").fill(query)
    with page.expect_response(
        lambda response: "/api/search?" in response.url
        and parse_qs(urlsplit(response.url).query).get("q") == [query]
        and parse_qs(urlsplit(response.url).query).get("collection") == [collection_name]
    ) as pending_response:
        page.locator("#search-button").click()
    response = pending_response.value
    if response.status != 200:
        raise AssertionError(f"Browser search returned HTTP {response.status}: {response.url}")
    payload = response.json()
    results = payload.get("results")
    if not isinstance(results, list):
        raise AssertionError(f"Browser search returned invalid results: {payload!r}")
    if any(result.get("collection") != collection_name for result in results):
        raise AssertionError(f"Browser search crossed collection boundaries: {results}")
    return results


def assert_browser_source(
    page: Page,
    collection_name: str,
    result: dict[str, object],
    expected_excerpt: str,
) -> None:
    card = page.locator("#search-results .result-card").first
    expect(card).to_contain_text(expected_excerpt)
    source_path = f"/source/{result['id']}"
    source_href = card.get_attribute("href") or ""
    if source_path not in source_href:
        raise AssertionError(f"Search result linked to the wrong source: {source_href}")
    with page.expect_popup() as pending_popup:
        card.locator(".source-link").click()
    source_page = pending_popup.value
    source_page.wait_for_load_state("domcontentloaded")
    source_url = urlsplit(source_page.url)
    if source_url.path != source_path:
        raise AssertionError(f"Source link opened the wrong passage: {source_page.url}")
    if parse_qs(source_url.query).get("collection") != [collection_name]:
        raise AssertionError(f"Source link opened the wrong collection: {source_page.url}")
    source_text = source_page.locator("#annotation-source-text")
    expect(source_text).to_contain_text(expected_excerpt)
    if source_text.get_attribute("data-collection") != collection_name:
        raise AssertionError("Source page did not retain its collection scope.")
    expected_location = str(result.get("location", "")).strip()
    actual_location = source_page.locator(".source-location").inner_text().strip()
    if not expected_location or expected_location not in actual_location:
        raise AssertionError(
            f"Source page location does not match the search hit: "
            f"{actual_location!r} != {expected_location!r}"
        )
    source_page.close()


def run_browser_smoke(base_url: str, work: Path, documents: dict[str, tuple[str, str, str, str]]) -> None:
    temporary_environment = os.environ.copy()
    for variable in ("TMPDIR", "TMP", "TEMP"):
        temporary_environment[variable] = str(work)
    temporary_environment.update(
        {
            "HOME": str(work / "browser-home"),
            "XDG_CONFIG_HOME": str(work / "browser-config"),
            "XDG_DATA_HOME": str(work / "browser-data"),
            "XDG_CACHE_HOME": str(work / "browser-cache"),
        }
    )
    previous_environment = {
        variable: os.environ.get(variable) for variable in ("TMPDIR", "TMP", "TEMP")
    }
    os.environ.update({variable: str(work) for variable in ("TMPDIR", "TMP", "TEMP")})
    console_errors: list[str] = []
    page_errors: list[str] = []
    http_errors: list[str] = []
    try:
        with sync_playwright() as playwright:
            launch_options: dict[str, object] = {
                "headless": True,
                "env": temporary_environment,
            }
            executable = next(
                (
                    path
                    for name in ("google-chrome", "chromium", "chromium-browser")
                    if (path := shutil.which(name)) is not None
                ),
                None,
            )
            if executable is not None:
                launch_options["executable_path"] = executable
            context = playwright.chromium.launch_persistent_context(
                str(work / "p"), **launch_options
            )
            try:
                install_browser_monitors(
                    context,
                    console_errors,
                    page_errors,
                    http_errors,
                )
                page = context.new_page()
                page.goto(base_url, wait_until="domcontentloaded")
                collection_select = page.locator("#search-collection-select")
                expect(collection_select).to_be_enabled(timeout=30_000)

                alpha = "switcher-alpha"
                beta = "switcher-beta"
                alpha_query = documents[alpha][2]
                alpha_excerpt = documents[alpha][3]
                beta_query = documents[beta][2]
                beta_excerpt = documents[beta][3]

                collection_select.select_option(label=alpha)
                expect(page.locator("#collection-select")).to_have_value(alpha)
                expect(page.locator("#search-collection-hint")).to_contain_text(alpha)
                alpha_results = submit_browser_search(page, alpha, alpha_query)
                if not alpha_results:
                    raise AssertionError("Browser search found no results in switcher-alpha.")
                if any(
                    Path(str(result.get("file", ""))).name != documents[alpha][0]
                    or alpha_excerpt not in str(result.get("excerpt", ""))
                    for result in alpha_results
                ):
                    raise AssertionError(
                        f"Browser alpha results were unexpected: {alpha_results}"
                    )
                expect(page.locator("#search-results .result-card")).to_have_count(
                    len(alpha_results)
                )
                assert_browser_source(page, alpha, alpha_results[0], alpha_excerpt)

                collection_select.select_option(label=beta)
                expect(page.locator("#collection-select")).to_have_value(beta)
                expect(page.locator("#search-collection-hint")).to_contain_text(beta)
                expect(page.locator("#search-results .result-card")).to_have_count(0)
                beta_results = submit_browser_search(page, beta, beta_query)
                if not beta_results:
                    raise AssertionError("Browser search found no results in switcher-beta.")
                if any(
                    Path(str(result.get("file", ""))).name != documents[beta][0]
                    or beta_excerpt not in str(result.get("excerpt", ""))
                    for result in beta_results
                ):
                    raise AssertionError(
                        f"Browser beta results were unexpected: {beta_results}"
                    )
                expect(page.locator("#search-results .result-card")).to_have_count(
                    len(beta_results)
                )
                assert_browser_source(page, beta, beta_results[0], beta_excerpt)

                leaked_results = submit_browser_search(page, beta, alpha_query)
                if leaked_results:
                    raise AssertionError(
                        f"Alpha retrieval leaked into browser beta search: {leaked_results}"
                    )
                expect(page.locator("#search-results .result-card")).to_have_count(0)
                expect(page.locator("#search-results")).to_contain_text(
                    "当前检索范围内没有匹配的原文片段"
                )

                page.wait_for_timeout(300)
                if console_errors or page_errors or http_errors:
                    raise AssertionError(
                        "Browser diagnostics were not clean: "
                        f"console={console_errors}, page={page_errors}, "
                        f"http={http_errors}"
                    )
            finally:
                context.close()
    finally:
        for variable, value in previous_environment.items():
            if value is None:
                os.environ.pop(variable, None)
            else:
                os.environ[variable] = value


def main() -> int:
    with tempfile.TemporaryDirectory(
        prefix="",
        dir=os.environ.get("TMPDIR") or tempfile.gettempdir(),
    ) as temporary:
        work = Path(temporary)
        database_path = work / "collections.sqlite3"
        documents = {
            "switcher-alpha": (
                "alpha-policy.md",
                "# Alpha policy\n\nThe amber specimen is stored in locker 731. "
                "Its retrieval marker is quartzmeridianalpha.\n",
                "quartzmeridianalpha",
                "The amber specimen is stored in locker 731.",
            ),
            "switcher-beta": (
                "beta-policy.md",
                "# Beta policy\n\nThe violet specimen is stored in cabinet 284. "
                "Its retrieval marker is quartzmeridianbeta.\n",
                "quartzmeridianbeta",
                "The violet specimen is stored in cabinet 284.",
            ),
        }
        document_paths: dict[str, Path] = {}
        for collection_name, (filename, content, _, _) in documents.items():
            path = work / filename
            path.write_text(content, encoding="utf-8")
            document_paths[collection_name] = path

        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(database_path)
        environment["TMPDIR"] = str(work)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        for key in (
            "LOCAL_RAG_BASE_URL",
            "LOCAL_RAG_MODEL",
            "LOCAL_RAG_API_KEY",
            "OPENAI_BASE_URL",
            "OPENAI_API_BASE",
            "OPENAI_MODEL",
            "OPENAI_API_KEY",
        ):
            environment.pop(key, None)

        port = available_port()
        base_url = f"http://127.0.0.1:{port}"
        log_path = work / "server.log"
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
                wait_for_server(base_url, server, log_path)
                for collection_name in documents:
                    request_json(
                        f"{base_url}/api/collections",
                        {"name": collection_name},
                    )
                    imported = request_json(
                        f"{base_url}/api/import",
                        {
                            "path": str(document_paths[collection_name]),
                            "collection": collection_name,
                        },
                    )
                    if imported.get("imported") != 1 or imported.get("errors"):
                        raise AssertionError(
                            f"Could not ingest {collection_name}: {imported}"
                        )

                collection_name = "switcher-alpha"
                _, _, query, expected_excerpt = documents[collection_name]
                search_url = f"{base_url}/api/search?{urlencode({'q': query, 'collection': collection_name})}"
                results = request_json(search_url).get("results")
                if not isinstance(results, list) or not results:
                    raise AssertionError(f"No retrieval hits for {collection_name}: {results!r}")
                if any(result.get("collection") != collection_name for result in results):
                    raise AssertionError(f"Retrieval crossed collection boundaries: {results}")
                hit = results[0]
                expected_file = document_paths[collection_name].name
                if hit.get("collection") != collection_name:
                    raise AssertionError(f"Hit came from the wrong collection: {hit}")
                if Path(str(hit.get("file", ""))).name != expected_file:
                    raise AssertionError(f"Hit came from the wrong source file: {hit}")
                if expected_excerpt not in str(hit.get("excerpt", "")):
                    raise AssertionError(f"Hit excerpt does not contain expected text: {hit}")

                other_results = request_json(
                    f"{base_url}/api/search?{urlencode({'q': query, 'collection': 'switcher-beta'})}"
                ).get("results")
                if other_results:
                    raise AssertionError(
                        f"Alpha retrieval leaked into switcher-beta: {other_results}"
                    )
                run_browser_smoke(base_url, work, documents)
            finally:
                stop_server(server)

    print("RAG collection switcher browser smoke test passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
