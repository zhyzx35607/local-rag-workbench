#!/usr/bin/env python3
"""Exercise table import, exact calculations, source links, and CSV downloads."""

from __future__ import annotations

import csv
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
WORKBOOK = ROOT / "examples" / "table_explorer" / "expenses.xlsx"


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request(base_url: str, path: str, data: bytes | None = None, content_type: str | None = None):
    headers = {"Accept": "application/json"}
    if content_type:
        headers["Content-Type"] = content_type
    outgoing = Request(urljoin(base_url, path), data=data, headers=headers)
    with urlopen(outgoing, timeout=5) as response:
        body = response.read()
        response_type = response.headers.get("Content-Type", "")
    if "json" in response_type:
        return json.loads(body.decode("utf-8"))
    return body.decode("utf-8-sig")


def expected_values() -> tuple[float, dict[str, float], float, int]:
    workbook = load_workbook(WORKBOOK, read_only=True, data_only=True)
    sheet = workbook["Expenses"]
    headers = [cell.value for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
    positions = {name: headers.index(name) for name in headers}
    travel_total = 0.0
    grouped: dict[str, float] = {}
    amounts = []
    blank_row = 0
    for row_number, values in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        if not any(value is not None for value in values):
            continue
        amount = values[positions["Amount"]]
        department = values[positions["Department"]]
        if amount is None:
            blank_row = row_number
            continue
        amounts.append(float(amount))
        grouped[department] = grouped.get(department, 0.0) + float(amount)
        if values[positions["Category"]] == "Travel":
            travel_total += float(amount)
    workbook.close()
    return travel_total, grouped, sum(amounts) / len(amounts), blank_row


def main() -> None:
    executable = shutil.which("rag-workbench")
    if not executable:
        raise SystemExit("Install the project so the rag-workbench command is available, then rerun this smoke script.")

    travel_total, grouped_totals, expected_average, blank_row = expected_values()
    port = available_port()
    base_url = f"http://127.0.0.1:{port}/"

    with tempfile.TemporaryDirectory(prefix="table-explorer-") as temporary_directory:
        temporary = Path(temporary_directory)
        environment = os.environ.copy()
        environment["LOCAL_RAG_DB"] = str(temporary / "collections.sqlite3")
        output_path = temporary / "cli-result.csv"
        cli = subprocess.run(
            [
                executable,
                "table-query",
                str(WORKBOOK),
                "--sheet",
                "Expenses",
                "--operation",
                "sum",
                "--metric",
                "Amount",
                "--filter",
                "Category=Travel",
                "--out",
                str(output_path),
                "--format",
                "json",
            ],
            cwd=ROOT,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        cli_result = json.loads(cli.stdout)
        assert round(float(cli_result["rows"][0]["result"]), 2) == round(travel_total, 2)
        assert output_path.is_file()

        subprocess.run(
            [executable, "collection", "create", "table-smoke"],
            cwd=ROOT,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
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
                "--log-level",
                "warning",
            ],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(300):
                if server.poll() is not None:
                    raise RuntimeError("The Local RAG web app exited before becoming ready")
                try:
                    request(base_url, "api/status?collection=table-smoke")
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("The Local RAG web app did not become ready")

            uploaded = request(
                base_url,
                f"api/collections/table-smoke/tables?filename={WORKBOOK.name}",
                WORKBOOK.read_bytes(),
                "application/octet-stream",
            )
            table_id = uploaded["table_id"]
            assert uploaded["sheets"] == ["Overview", "Expenses", "Categories"]
            expenses_sheet = request(base_url, f"api/tables/{table_id}/preview?sheet=Expenses")
            amount_column = next(column for column in expenses_sheet["columns"] if column["name"] == "Amount")
            assert amount_column["type"] == "NUMBER"

            alternate_sheet = request(base_url, f"api/tables/{table_id}/preview?sheet=Categories")
            assert alternate_sheet["sheet"] == "Categories"
            assert [column["name"] for column in alternate_sheet["columns"]] == ["Category", "Budget"]

            page = request(base_url, f"api/tables/{table_id}/rows?sheet=Expenses&offset=0&limit=100")
            blank = next(row for row in page["rows"] if row["source_row"] == blank_row)
            assert blank["Amount"] is None
            assert "Amount" in blank["cell_urls"]

            filtered = request(
                base_url,
                "api/tables/calculate",
                json.dumps({
                    "table_id": table_id,
                    "sheet": "Expenses",
                    "operation": "sum",
                    "metric": "Amount",
                    "filters": [{"column": "Category", "operator": "=", "value": "Travel"}],
                }).encode("utf-8"),
                "application/json",
            )
            assert round(float(filtered["rows"][0]["result"]), 2) == round(travel_total, 2)
            assert filtered["calculation"]["sql"].startswith("SELECT")

            grouped = request(
                base_url,
                "api/tables/calculate",
                json.dumps({
                    "table_id": table_id,
                    "sheet": "Expenses",
                    "operation": "sum",
                    "metric": "Amount",
                    "group_by": "Department",
                }).encode("utf-8"),
                "application/json",
            )
            actual_groups = {row["Department"]: float(row["result"]) for row in grouped["rows"]}
            assert {key: round(value, 2) for key, value in actual_groups.items()} == {
                key: round(value, 2) for key, value in grouped_totals.items()
            }

            average = request(
                base_url,
                "api/tables/calculate",
                json.dumps({
                    "table_id": table_id,
                    "sheet": "Expenses",
                    "operation": "avg",
                    "metric": "Amount",
                }).encode("utf-8"),
                "application/json",
            )
            assert round(float(average["rows"][0]["result"]), 5) == round(expected_average, 5)

            blank_rows = request(
                base_url,
                "api/tables/calculate",
                json.dumps({
                    "table_id": table_id,
                    "sheet": "Expenses",
                    "operation": "rows",
                    "filters": [{"column": "Amount", "operator": "is blank", "value": None}],
                }).encode("utf-8"),
                "application/json",
            )
            assert [source["row"] for source in blank_rows["source_rows"]] == [blank_row]

            source = filtered["source_rows"][0]
            assert source["title"] == WORKBOOK.name
            assert source["location"].endswith(f"Row {source['row']}")
            assert "Amount" in source["cells"]
            source_page = request(base_url, source["cell_urls"]["Amount"])
            assert "source-cell-selected" in source_page
            assert f"Source row {source['row']} · Cell Amount" in source_page
            assert "D2" in source_page
            assert "Travel" in source_page

            csv_text = request(base_url, filtered["csv_url"])
            exported = list(csv.DictReader(csv_text.splitlines()))
            assert round(float(exported[0]["result"]), 2) == round(travel_total, 2)

            grouped_csv = request(base_url, grouped["csv_url"])
            exported_groups = {
                row["Department"]: round(float(row["result"]), 2)
                for row in csv.DictReader(grouped_csv.splitlines())
            }
            assert exported_groups == {key: round(value, 2) for key, value in grouped_totals.items()}

            listed = request(base_url, "api/collections/table-smoke/tables")
            assert [item["filename"] for item in listed["tables"]] == [WORKBOOK.name]
            print(
                "Table explorer smoke passed. "
                f"Travel total {travel_total:.2f}, grouped totals {grouped_totals}, "
                "average, blank filtering, source-cell navigation, and result CSVs verified."
            )
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
