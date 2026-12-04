import csv
from pathlib import Path

import pytest
from openpyxl import Workbook

from rag_workbench.table_answers import (
    answer_table,
    browse_table,
    calculate_table,
    inspect_table,
    parse_number,
    source_row,
)

EXAMPLES = Path(__file__).parents[3] / "examples" / "table_answers"


def test_grouped_total_has_calculation_row_references_and_csv(tmp_path):
    result = answer_table(
        EXAMPLES / "orders.xlsx",
        "What is total sales by region?",
        sheet="Orders",
        out=tmp_path / "result",
    )

    totals = {row["Region"]: row["result"] for row in result["rows"]}
    assert totals == {"East": 3090.0, "North": 1875.5, "South": 2100.0, "West": 2100.25}
    assert result["calculation"]["operation"] == "sum"
    assert result["calculation"]["sql"].startswith("SELECT")
    assert result["rows"][0]["source_rows"]
    assert {source["row"] for source in result["source_rows"]} == set(range(2, 10))
    with Path(result["csv_path"]).open(encoding="utf-8-sig", newline="") as file:
        exported = list(csv.DictReader(file))
    assert exported[0]["Source rows"] == "4, 8"


def test_top_n_filter_and_count_use_matching_source_rows():
    largest = answer_table(EXAMPLES / "orders.csv", "What are the five largest orders?")
    assert [row["Order ID"] for row in largest["rows"]] == ["1003", "1008", "1006", "1001", "1007"]
    assert [item["row"] for item in largest["source_rows"]] == [2, 4, 7, 8, 9]
    assert answer_table(EXAMPLES / "orders.csv", "Show top 3 by sales")["rows"][0]["Order ID"] == "1003"

    filtered = answer_table(EXAMPLES / "orders.csv", "What is average sales where Region is East?")
    assert filtered["rows"][0]["result"] == 1545
    assert [item["row"] for item in filtered["source_rows"]] == [4, 8]

    counted = answer_table(EXAMPLES / "orders.csv", "How many orders by region?")
    assert {row["Region"]: row["result"] for row in counted["rows"]} == {
        "East": 2, "North": 2, "South": 2, "West": 2,
    }


def test_sheet_selection_preview_and_numeric_parsing(tmp_path):
    preview = inspect_table(EXAMPLES / "orders.xlsx", sheet="Orders", limit=1)
    assert preview["sheets"] == ["About", "Orders"]
    assert preview["preview"][0]["Order ID"] == "1001"

    assert parse_number("$1,250.50") == 1250.5
    assert parse_number("(2,000)") == -2000
    assert parse_number("not a number") is None

    sparse = tmp_path / "sparse.csv"
    sparse.write_text("Amount,Region\n10,East\n,West\n20,East\n", encoding="utf-8")
    assert answer_table(sparse, "What is total amount?")["rows"][0]["result"] == 30


def test_structured_browse_calculation_and_source_cells():
    page = browse_table(EXAMPLES / "orders.xlsx", sheet="Orders", offset=2, limit=2)
    assert page["row_count"] == 8
    assert [row["source_row"] for row in page["rows"]] == [4, 5]

    result = calculate_table(
        EXAMPLES / "orders.xlsx",
        sheet="Orders",
        operation="sum",
        metric="Sales",
        group_by="Region",
        filters=[{"column": "Region", "operator": "!=", "value": "North"}],
    )
    totals = {row["Region"]: row["result"] for row in result["rows"]}
    assert totals == {"East": 3090.0, "South": 2100.0, "West": 2100.25}
    assert {source["row"] for source in result["source_rows"]} == {3, 4, 5, 7, 8, 9}
    assert result["calculation"]["sql"].startswith("SELECT")
    average = calculate_table(
        EXAMPLES / "orders.xlsx",
        sheet="Orders",
        operation="average",
        metric="Sales",
        filters=[{"column": "Region", "operator": "=", "value": "East"}],
    )
    assert average["rows"][0]["result"] == 1545

    source = source_row(EXAMPLES / "orders.xlsx", 4, sheet="Orders")
    sales = next(cell for cell in source["cells"] if cell["column"] == "Sales")
    assert source["sheet"] == "Orders"
    assert sales["coordinate"] == "C4"
    assert sales["value"] == 2100


def test_structured_rows_and_numeric_calculations_keep_blank_cells(tmp_path):
    path = tmp_path / "sparse.csv"
    path.write_text("Amount,Region\n10,East\n,West\n20,East\n", encoding="utf-8")

    rows = calculate_table(
        path,
        operation="rows",
        filters=[{"column": "Amount", "operator": "is blank"}],
    )
    assert rows["rows"][0]["source_rows"] == [3]
    filled = calculate_table(
        path,
        operation="rows",
        filters=[{"column": "Amount", "operator": "is not blank"}],
    )
    assert [row["source_row"] for row in filled["rows"]] == [2, 4]
    east = calculate_table(
        path,
        operation="rows",
        filters=[{"column": "Region", "operator": "contains", "value": "east"}],
    )
    assert [row["source_row"] for row in east["rows"]] == [2, 4]
    west = calculate_table(
        path,
        operation="rows",
        filters=[{"column": "Region", "operator": "=", "value": "West"}],
        out=tmp_path / "rows.csv",
    )
    assert [(row["source_row"], row["Amount"]) for row in browse_table(path)["rows"]] == [
        (2, 10), (3, None), (4, 20),
    ]
    assert west["rows"][0]["source_rows"] == [3]
    assert Path(west["csv_path"]).is_file()

    total = calculate_table(path, operation="sum", metric="Amount")
    assert total["rows"][0]["result"] == 30
    assert {source["row"] for source in total["source_rows"]} == {2, 4}
    count = calculate_table(path, operation="count", metric="Amount")
    assert count["rows"][0]["result"] == 2
    assert {source["row"] for source in count["source_rows"]} == {2, 4}
    record_count = calculate_table(path, operation="count")
    assert record_count["rows"][0]["result"] == 3
    with pytest.raises(ValueError, match="contains text"):
        calculate_table(path, operation="sum", metric="Region")
    with pytest.raises(ValueError, match="not a number"):
        calculate_table(
            path,
            operation="rows",
            filters=[{"column": "Amount", "operator": ">", "value": "unknown"}],
        )


def test_ambiguous_column_reference_asks_for_clarification(tmp_path):
    path = tmp_path / "ambiguous.csv"
    path.write_text("Region,Gross Sales,Net Sales\nEast,10,9\n", encoding="utf-8")
    result = answer_table(path, "What is total sales by region?")
    assert result["status"] == "clarification"
    assert "Gross Sales" in result["clarification"]
    assert "Net Sales" in result["clarification"]
    mapped = answer_table(path, "What is total sales by region?", column_mapping={"sales": "Gross Sales"})
    assert mapped["status"] == "answered"
    assert mapped["rows"][0]["result"] == 10


def test_multiple_workbook_sheets_require_an_explicit_choice(tmp_path):
    path = tmp_path / "sheets.xlsx"
    workbook = Workbook()
    workbook.active.title = "First"
    workbook.active.append(["Amount"])
    workbook.create_sheet("Second").append(["Amount"])
    workbook.save(path)

    result = answer_table(path, "What is total amount?")
    assert result["status"] == "clarification"
    assert "First, Second" in result["clarification"]


def test_workspace_cli_runs_table_mode(capsys, tmp_path):
    from local_rag.cli import main

    main([
        "table", "ask", str(EXAMPLES / "orders.xlsx"),
        "--sheet", "Orders", "--question", "What is total sales by region?",
        "--out", str(tmp_path),
    ])

    output = capsys.readouterr().out
    assert "East: 3,090 (source rows 4, 8)" in output
    assert "Source rows: 2, 3, 4, 5, 6, 7, 8, 9" in output
    assert (tmp_path / "result.csv").is_file()
