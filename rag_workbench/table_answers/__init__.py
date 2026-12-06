"""Exact answers over CSV and Excel rows, with SQL and source-row evidence."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


class TableAnswerError(ValueError):
    """Raised when a table cannot be loaded or the requested sheet is missing."""


@dataclass
class _Table:
    path: Path
    sheet: str | None
    sheets: list[str]
    columns: list[str]
    types: dict[str, str]
    rows: list[dict[str, Any]]


@dataclass
class _Filter:
    column: str
    operator: str
    value: Any
    sql_operator: str


@dataclass
class _Plan:
    operation: str
    metric: str | None = None
    group_by: str | None = None
    filters: list[_Filter] | None = None
    top_n: int | None = None
    direction: str = "DESC"


_NUMBER = re.compile(r"^\(?\s*[-+]?\s*(?:[$€£¥]\s*)?(?:\d[\d,]*)(?:\.\d+)?\s*\)?%?$")
_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_FILTER_OPERATOR = re.compile(
    r"\s+(at least|at most|greater than|more than|less than|equal to|equals|is not|is|above|below|over|under|>=|<=|!=|<>|=|>|<)\s+",
    re.IGNORECASE,
)
_OPERATOR_SQL = {
    "is": "=", "equals": "=", "equal to": "=", "=": "=",
    "is not": "!=", "!=": "!=", "<>": "!=",
    "greater than": ">", "more than": ">", "above": ">", "over": ">", ">": ">",
    "less than": "<", "below": "<", "under": "<", "<": "<",
    "at least": ">=", ">=": ">=", "at most": "<=", "<=": "<=",
}


def parse_number(value: Any) -> int | float | None:
    """Parse common spreadsheet numeric text, including currency and separators."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip()
    if not text or not _NUMBER.fullmatch(text):
        return None
    negative = text.startswith("(") and text.endswith(")")
    cleaned = text.strip("() ").replace(",", "")
    cleaned = re.sub(r"[$€£¥%\s]", "", cleaned)
    try:
        number = float(cleaned)
    except ValueError:
        return None
    if negative:
        number = -number
    if text.endswith("%"):
        number /= 100
    if number.is_integer() and "." not in cleaned:
        return int(number)
    return number


def _header_name(value: Any, index: int) -> str:
    name = str(value).strip() if value is not None else ""
    return name or f"Column {index + 1}"


def _unique_headers(values: list[Any]) -> list[str]:
    headers: list[str] = []
    used: set[str] = set()
    for index, value in enumerate(values):
        base = _header_name(value, index)
        name = base
        suffix = 2
        while name.casefold() in used:
            name = f"{base} [{suffix}]"
            suffix += 1
        headers.append(name)
        used.add(name.casefold())
    if not headers:
        raise TableAnswerError("The selected sheet has no header row.")
    return headers


def _read_csv(path: Path) -> _Table:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        try:
            raw_headers = next(reader)
        except StopIteration as error:
            raise TableAnswerError("The CSV file is empty.") from error
        headers = _unique_headers(raw_headers)
        rows = []
        for source_row, values in enumerate(reader, start=2):
            if not any(str(value).strip() for value in values):
                continue
            row = {name: values[index] if index < len(values) else None for index, name in enumerate(headers)}
            row["__source_row"] = source_row
            rows.append(row)
    return _typed_table(path, None, [], headers, rows)


def _read_xlsx(path: Path, sheet: str | None, require_selection: bool) -> _Table:
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheets = list(workbook.sheetnames)
    if not sheets:
        raise TableAnswerError("The workbook has no worksheets.")
    selected = sheet
    if selected is None:
        if require_selection and len(sheets) > 1:
            raise TableAnswerError(f"Select a worksheet. Available sheets: {', '.join(sheets)}")
        selected = workbook.active.title
    if selected not in sheets:
        raise TableAnswerError(f"Worksheet '{selected}' was not found. Available sheets: {', '.join(sheets)}")
    worksheet = workbook[selected]
    iterator = worksheet.iter_rows(values_only=True)
    try:
        raw_headers = list(next(iterator))
    except StopIteration as error:
        raise TableAnswerError(f"Worksheet '{selected}' is empty.") from error
    headers = _unique_headers(raw_headers)
    rows = []
    for source_row, values in enumerate(iterator, start=2):
        if not any(value is not None and str(value).strip() for value in values):
            continue
        row = {name: values[index] if index < len(values) else None for index, name in enumerate(headers)}
        row["__source_row"] = source_row
        rows.append(row)
    workbook.close()
    return _typed_table(path, selected, sheets, headers, rows)


def _typed_table(path: Path, sheet: str | None, sheets: list[str], headers: list[str], rows: list[dict[str, Any]]) -> _Table:
    types: dict[str, str] = {}
    for header in headers:
        values = [row[header] for row in rows if row[header] is not None and str(row[header]).strip()]
        identifier = re.search(r"\b(id|code|zip|postal|sku)\b", header, re.IGNORECASE)
        numeric = [parse_number(value) for value in values]
        present_rows = [row for row in rows if row[header] is not None and str(row[header]).strip()]
        if values and not identifier and all(value is not None for value in numeric):
            types[header] = "NUMBER"
            for row, value in zip(present_rows, numeric):
                row[header] = value
        else:
            types[header] = "TEXT"
            for row in present_rows:
                if row[header] is not None:
                    row[header] = str(row[header]).strip()
        for row in rows:
            if row[header] is None or not str(row[header]).strip():
                row[header] = None
    return _Table(path, sheet, sheets, headers, types, rows)


def _load_table(path: str | Path, sheet: str | None = None, require_selection: bool = False) -> _Table:
    source = Path(path).expanduser()
    if not source.is_file():
        raise TableAnswerError(f"Table file does not exist: {source}")
    suffix = source.suffix.casefold()
    if suffix == ".csv":
        if sheet is not None:
            raise TableAnswerError("CSV files do not have worksheets. Clear the sheet selection.")
        return _read_csv(source)
    if suffix == ".xlsx":
        return _read_xlsx(source, sheet, require_selection)
    raise TableAnswerError("Choose a CSV or .xlsx file.")


def inspect_table(path: str | Path, sheet: str | None = None, limit: int = 10) -> dict[str, Any]:
    """Return workbook sheets, column types, row count, and a small data preview."""
    table = _load_table(path, sheet)
    return {
        "file": table.path.name,
        "format": table.path.suffix.casefold().lstrip("."),
        "sheets": table.sheets,
        "sheet": table.sheet,
        "columns": [{"name": name, "type": table.types[name]} for name in table.columns],
        "row_count": len(table.rows),
        "preview": [{name: row[name] for name in table.columns} for row in table.rows[:max(0, limit)]],
    }


def browse_table(
    path: str | Path,
    sheet: str | None = None,
    offset: int = 0,
    limit: int = 100,
) -> dict[str, Any]:
    """Return a page of source rows with their physical CSV or worksheet row numbers."""
    if offset < 0:
        raise TableAnswerError("The row offset cannot be negative.")
    if limit < 1 or limit > 1000:
        raise TableAnswerError("The page size must be between 1 and 1000 rows.")
    table = _load_table(path, sheet)
    rows = [
        {**_source_values(table, row), "source_row": int(row["__source_row"])}
        for row in table.rows[offset:offset + limit]
    ]
    return {
        "file": table.path.name,
        "format": table.path.suffix.casefold().lstrip("."),
        "sheets": table.sheets,
        "sheet": table.sheet,
        "columns": [{"name": name, "type": table.types[name]} for name in table.columns],
        "row_count": len(table.rows),
        "offset": offset,
        "limit": limit,
        "rows": rows,
    }


def source_row(path: str | Path, row: int, sheet: str | None = None) -> dict[str, Any]:
    """Resolve one physical source row and its individual cell coordinates."""
    if row < 2:
        raise TableAnswerError("Source row numbers start at row 2 because row 1 contains column names.")
    table = _load_table(path, sheet)
    values = next(
        (item for item in table.rows if int(item["__source_row"]) == row),
        None,
    )
    if values is None:
        raise TableAnswerError(f"Source row {row} was not found in '{table.path.name}'.")
    cell_values = _source_values(table, values)
    cells = [
        {
            "column": name,
            "coordinate": f"{get_column_letter(index)}{row}",
            "value": cell_values[name],
        }
        for index, name in enumerate(table.columns, start=1)
    ]
    return {
        "file": table.path.name,
        "sheet": table.sheet,
        "row": row,
        "values": cell_values,
        "cells": cells,
    }


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _norm(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _resolve_column(reference: str, table: _Table, mapping: dict[str, str]) -> str:
    phrase = _norm(reference.strip(" ?.,!;:"))
    if not phrase:
        raise TableAnswerError(f"Which column should I use? Available columns: {', '.join(table.columns)}")
    aliases = {_norm(alias): target for alias, target in mapping.items() if target in table.columns}
    exact = [name for name in table.columns if _norm(name) == phrase]
    if phrase in aliases:
        exact.append(aliases[phrase])
    candidates = set(exact)
    if not candidates:
        for name in table.columns:
            normalized = _norm(name)
            if phrase in normalized or normalized in phrase:
                candidates.add(name)
        for alias, target in aliases.items():
            if phrase in alias or alias in phrase:
                candidates.add(target)
    if len(candidates) == 1:
        return next(iter(candidates))
    if len(candidates) > 1:
        raise TableAnswerError(f"'{reference.strip()}' could mean more than one column: {', '.join(sorted(candidates))}. Please name one column.")
    raise TableAnswerError(f"I couldn't match '{reference.strip()}' to a column. Available columns: {', '.join(table.columns)}")


def _strip_value(value: str) -> str:
    return value.strip().strip("'\"“”‘’ ").rstrip("?.!,;")


def _parse_filter(query: str, table: _Table, mapping: dict[str, str]) -> tuple[list[_Filter], str]:
    pattern = re.compile(r"\b(?:where|with|for)\s+(.+?)\s+(at least|at most|greater than|more than|less than|equal to|equals|is not|is|above|below|over|under|>=|<=|!=|<>|=|>|<)\s+(.+?)(?=\s+\b(?:by|per)\b|[?.!,;]|$)", re.IGNORECASE)
    match = pattern.search(query)
    if not match:
        phrase_match = re.search(r"\b(?:for|in)\s+(.+?)(?=\s+\b(?:by|per)\b|[?.!,;]|$)", query, re.IGNORECASE)
        if not phrase_match:
            return [], query
        parts = phrase_match.group(1).split()
        choices: list[tuple[str, str]] = []
        for split_at in range(len(parts) - 1, 0, -1):
            reference = " ".join(parts[:split_at])
            value = " ".join(parts[split_at:])
            try:
                column = _resolve_column(reference, table, mapping)
            except TableAnswerError as error:
                if "could mean more than one column" in str(error):
                    raise
                continue
            choices.append((column, value))
            break
        if not choices:
            return [], query
        column, raw_value = choices[0]
        raw_value = _strip_value(raw_value)
        value = parse_number(raw_value) if table.types[column] == "NUMBER" else raw_value
        if table.types[column] == "NUMBER" and value is None:
            raise TableAnswerError(f"'{raw_value}' is not a number for column '{column}'.")
        clause = _Filter(column, "is", value, "=")
        return [clause], query[:phrase_match.start()] + query[phrase_match.end():]
    column = _resolve_column(match.group(1), table, mapping)
    operator = match.group(2).casefold()
    raw_value = _strip_value(match.group(3))
    if table.types[column] == "NUMBER":
        value = parse_number(raw_value)
        if value is None:
            raise TableAnswerError(f"'{raw_value}' is not a number for column '{column}'.")
    else:
        value = raw_value
    clause = _Filter(column, operator, value, _OPERATOR_SQL[operator])
    return [clause], query[:match.start()] + query[match.end():]


def _resolve_metric(reference: str, table: _Table, mapping: dict[str, str]) -> str:
    column = _resolve_column(reference, table, mapping)
    if table.types[column] != "NUMBER":
        raise TableAnswerError(f"Column '{column}' contains text. Choose a numeric column for this calculation.")
    return column


def _word_number(value: str) -> int | None:
    if value.isdigit():
        return int(value)
    return _WORDS.get(value.casefold())


def _parse_plan(question: str, table: _Table, mapping: dict[str, str]) -> _Plan:
    filters, query = _parse_filter(question, table, mapping)
    top_match = re.search(
        r"\btop\s+(?P<top_count>\d+|one|two|three|four|five|six|seven|eight|nine|ten)(?:\s+(?P<top_size>largest|highest|biggest|greatest|smallest|lowest|shortest))?\b"
        r"|\b(?P<count_first>\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?P<size_first>largest|highest|biggest|greatest|smallest|lowest|shortest)\b"
        r"|\b(?P<size_last>largest|highest|biggest|greatest|smallest|lowest|shortest)\s+(?P<count_last>\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b",
        query,
        re.IGNORECASE,
    )
    if top_match:
        count = _word_number(top_match.group("top_count") or top_match.group("count_first") or top_match.group("count_last") or "")
        size_word = (top_match.group("top_size") or top_match.group("size_first") or top_match.group("size_last") or "largest").casefold()
        direction = "ASC" if size_word in {"smallest", "lowest", "shortest"} else "DESC"
        by_match = re.search(r"\bby\s+(.+?)(?:[?.!,;]|$)", query, re.IGNORECASE)
        if by_match:
            metric_ref = by_match.group(1)
        else:
            metric_ref = ""
            numeric = [name for name in table.columns if table.types[name] == "NUMBER"]
            preferred = [name for name in numeric if re.search(r"\b(sale|sales|amount|total|value|revenue|price|order value)\b", name, re.IGNORECASE)]
            candidates = preferred or (numeric if len(numeric) == 1 else [])
            if len(candidates) != 1:
                raise TableAnswerError(f"Which numeric column defines the largest orders? Available numeric columns: {', '.join(numeric) or 'none'}.")
            metric_ref = candidates[0]
        metric = _resolve_metric(metric_ref, table, mapping)
        return _Plan("top_n", metric=metric, filters=filters, top_n=count, direction=direction)

    group_match = re.search(r"\b(?:grouped\s+)?(?:by|per)\s+(.+?)(?:[?.!,;]|$)", query, re.IGNORECASE)
    group_by = _resolve_column(group_match.group(1), table, mapping) if group_match else None
    if group_by and not re.search(r"\b(sum|total|average|avg|mean|count|how many|number of)\b", query, re.IGNORECASE):
        raise TableAnswerError("Grouping needs a sum, count, or average. Try a question such as 'count orders by region'.")

    operation_match = re.search(r"\b(average|avg|mean|sum|total|count|how many|number of)\b", query, re.IGNORECASE)
    if operation_match:
        word = operation_match.group(1).casefold()
        operation = "avg" if word in {"average", "avg", "mean"} else "count" if word in {"count", "how many", "number of"} else "sum"
        if operation == "count" and re.search(r"\b(orders?|rows?|records?|transactions?|items?)\b", query, re.IGNORECASE):
            return _Plan("count", group_by=group_by, filters=filters)
        start = operation_match.end()
        metric_part = query[start:]
        if operation_match.group(1).casefold() in {"how many", "number of"}:
            metric_part = query[operation_match.end():]
        metric_part = re.split(r"\b(?:by|per)\b", metric_part, maxsplit=1, flags=re.IGNORECASE)[0]
        metric_part = re.sub(r"^\s*(?:of\s+)?(?:the\s+)?", "", metric_part, flags=re.IGNORECASE).strip(" ?.,!;:")
        if operation == "count" and not metric_part:
            return _Plan("count", group_by=group_by, filters=filters)
        metric = _resolve_metric(metric_part, table, mapping)
        return _Plan(operation, metric=metric, group_by=group_by, filters=filters)
    if filters:
        return _Plan("rows", filters=filters)
    raise TableAnswerError("I can answer sums, counts, averages, grouped calculations, filters, and top-N questions. Please name a column and calculation.")


def _connection(table: _Table) -> duckdb.DuckDBPyConnection:
    connection = duckdb.connect(database=":memory:")
    definitions = [f"{_quote(name)} {'DOUBLE' if table.types[name] == 'NUMBER' else 'VARCHAR'}" for name in table.columns]
    definitions.append('"__source_row" BIGINT')
    connection.execute(f"CREATE TABLE source_rows ({', '.join(definitions)})")
    names = [*table.columns, "__source_row"]
    placeholders = ", ".join("?" for _ in names)
    insert = f"INSERT INTO source_rows VALUES ({placeholders})"
    connection.executemany(insert, [[row.get(name) for name in names] for row in table.rows])
    return connection


def _where_clause(plan: _Plan) -> tuple[str, list[Any]]:
    filters = plan.filters or []
    if not filters:
        return "", []
    pieces = []
    values = []
    for clause in filters:
        if clause.sql_operator == "IS NULL":
            pieces.append(f"{_quote(clause.column)} IS NULL")
        elif clause.sql_operator == "IS NOT NULL":
            pieces.append(f"{_quote(clause.column)} IS NOT NULL")
        elif clause.sql_operator == "CONTAINS":
            pieces.append(f"contains(lower({_quote(clause.column)}), lower(?))")
            values.append(clause.value)
        elif isinstance(clause.value, str) and clause.sql_operator in {"=", "!="}:
            pieces.append(f"lower({_quote(clause.column)}) {clause.sql_operator} lower(?)")
            values.append(clause.value)
        else:
            pieces.append(f"{_quote(clause.column)} {clause.sql_operator} ?")
            values.append(clause.value)
    return " WHERE " + " AND ".join(pieces), values


def _structured_filters(filters: list[dict[str, Any]] | None, table: _Table) -> list[_Filter]:
    supported = {
        "=": "=", "==": "=", "eq": "=", "equals": "=",
        "!=": "!=", "<>": "!=", "ne": "!=", "not equal": "!=",
        ">": ">", "gt": ">", ">=": ">=", "gte": ">=",
        "<": "<", "lt": "<", "<=": "<=", "lte": "<=",
        "contains": "CONTAINS",
        "is blank": "IS NULL", "is empty": "IS NULL", "blank": "IS NULL",
        "is not blank": "IS NOT NULL", "is not empty": "IS NOT NULL", "not blank": "IS NOT NULL",
    }
    normalized = {key.casefold(): value for key, value in supported.items()}
    result = []
    for item in filters or []:
        if not isinstance(item, dict):
            raise TableAnswerError("Each filter must name a column, operator, and value.")
        column = str(item.get("column", ""))
        if column not in table.columns:
            raise TableAnswerError(f"Column '{column}' was not found. Available columns: {', '.join(table.columns)}")
        operator = str(item.get("operator", "=")).strip().casefold()
        sql_operator = normalized.get(operator)
        if sql_operator is None:
            raise TableAnswerError(f"Filter operator '{operator}' is not supported.")
        if sql_operator in {"IS NULL", "IS NOT NULL"}:
            result.append(_Filter(column, operator, None, sql_operator))
            continue

        value = item.get("value")
        if value is None or (isinstance(value, str) and not value.strip()):
            raise TableAnswerError(f"Filter value for '{column}' cannot be blank.")
        if table.types[column] == "NUMBER":
            if sql_operator == "CONTAINS":
                raise TableAnswerError(f"Contains filters require a text column. '{column}' is numeric.")
            value = parse_number(value)
            if value is None:
                raise TableAnswerError(f"'{item.get('value')}' is not a number for column '{column}'.")
        elif sql_operator not in {"=", "!=", "CONTAINS"}:
            raise TableAnswerError(f"Numeric comparisons require a numeric column. '{column}' contains text.")
        else:
            value = str(value).strip()
        result.append(_Filter(column, operator, value, sql_operator))
    return result


def calculate_table(
    path: str | Path,
    sheet: str | None = None,
    operation: str = "sum",
    metric: str | None = None,
    group_by: str | None = None,
    filters: list[dict[str, Any]] | None = None,
    out: str | Path | None = None,
) -> dict[str, Any]:
    """Run a structured exact calculation and retain each contributing source row."""
    table = _load_table(path, sheet, require_selection=True)
    selected_operation = operation.strip().casefold()
    if selected_operation == "average":
        selected_operation = "avg"
    if selected_operation not in {"count", "sum", "avg", "rows"}:
        raise TableAnswerError("Choose rows, count, sum, or average.")
    selected_metric = metric.strip() if metric and metric.strip() else None
    if selected_operation in {"sum", "avg"} and not selected_metric:
        raise TableAnswerError(f"Choose a numeric column for {selected_operation}.")
    if selected_metric:
        if selected_metric not in table.columns:
            raise TableAnswerError(f"Column '{selected_metric}' was not found. Available columns: {', '.join(table.columns)}")
        if selected_operation in {"sum", "avg"} and table.types[selected_metric] != "NUMBER":
            raise TableAnswerError(f"Column '{selected_metric}' contains text. Choose a numeric column for this calculation.")
    selected_group = group_by.strip() if group_by and group_by.strip() else None
    if selected_group and selected_group not in table.columns:
        raise TableAnswerError(f"Column '{selected_group}' was not found. Available columns: {', '.join(table.columns)}")

    plan = _Plan(
        selected_operation,
        metric=selected_metric,
        group_by=selected_group,
        filters=_structured_filters(filters, table),
    )
    executed = _execute(table, plan)
    calculation = {
        "operation": plan.operation,
        "metric": plan.metric,
        "group_by": plan.group_by,
        "filters": [
            {"column": item.column, "operator": item.operator, "value": item.value}
            for item in plan.filters or []
        ],
        "sql": executed["sql"],
        "parameters": executed["parameters"],
    }
    result: dict[str, Any] = {
        "status": "answered",
        "answer": _answer_text(plan, executed["rows"]),
        "calculation": calculation,
        "columns": executed["columns"],
        "rows": executed["rows"],
        "source_rows": executed["source_rows"],
        "sheet": table.sheet,
        "file": table.path.name,
    }
    if out is not None:
        target = Path(out)
        if target.suffix.casefold() != ".csv":
            target.mkdir(parents=True, exist_ok=True)
            target = target / "result.csv"
        result["csv_path"] = str(write_csv(result, target))
    return result


def _source_values(table: _Table, row: dict[str, Any]) -> dict[str, Any]:
    return {name: row[name] for name in table.columns}


def _format(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return str(value)


def _execute(table: _Table, plan: _Plan) -> dict[str, Any]:
    connection = _connection(table)
    where_sql, parameters = _where_clause(plan)
    try:
        if plan.operation in {"sum", "avg", "count"}:
            if plan.operation == "count":
                aggregate = "COUNT(*)" if plan.metric is None else f"COUNT({_quote(plan.metric)})"
            else:
                aggregate = f"{plan.operation.upper()}({_quote(plan.metric)})"
            selections = []
            groups = []
            if plan.group_by:
                selections.append(_quote(plan.group_by))
                groups.append(_quote(plan.group_by))
            source_rows = 'list("__source_row" ORDER BY "__source_row")'
            if plan.metric and plan.operation in {"sum", "avg", "count"}:
                source_rows += f" FILTER (WHERE {_quote(plan.metric)} IS NOT NULL)"
            selections.extend([f"{aggregate} AS \"result\"", f'{source_rows} AS "__source_rows"'])
            sql = f"SELECT {', '.join(selections)} FROM source_rows{where_sql}"
            if groups:
                sql += f" GROUP BY {', '.join(groups)} ORDER BY {_quote(plan.group_by)}"
            records = connection.execute(sql, parameters).fetchall()
            columns = ([plan.group_by] if plan.group_by else []) + ["result"]
            rows = []
            for record in records:
                row = {name: value for name, value in zip(columns, record[:-1])}
                row["source_rows"] = record[-1] or []
                rows.append(row)
        elif plan.operation == "top_n":
            sql = f"SELECT {', '.join(_quote(name) for name in table.columns)}, \"__source_row\" FROM source_rows{where_sql} ORDER BY {_quote(plan.metric)} {plan.direction} NULLS LAST, \"__source_row\" ASC LIMIT ?"
            records = connection.execute(sql, [*parameters, plan.top_n]).fetchall()
            columns = [*table.columns, "Source row"]
            rows = []
            for record in records:
                row = {name: value for name, value in zip(table.columns, record[:-1])}
                source_row = int(record[-1])
                row["Source row"] = source_row
                row["source_rows"] = [source_row]
                rows.append(row)
        else:
            sql = f"SELECT {', '.join(_quote(name) for name in table.columns)}, \"__source_row\" FROM source_rows{where_sql} ORDER BY \"__source_row\""
            records = connection.execute(sql, parameters).fetchall()
            columns = [*table.columns, "Source row"]
            rows = []
            for record in records:
                row = {name: value for name, value in zip(table.columns, record[:-1])}
                source_row = int(record[-1])
                row["Source row"] = source_row
                row["source_row"] = source_row
                row["source_rows"] = [source_row]
                rows.append(row)
        source_ids = sorted({source_row for row in rows for source_row in row["source_rows"]})
        source_by_id = {int(row["__source_row"]): _source_values(table, row) for row in table.rows}
        sources = [{"row": row_id, "values": source_by_id[row_id]} for row_id in source_ids]
    finally:
        connection.close()
    return {"sql": sql, "parameters": parameters + ([plan.top_n] if plan.operation == "top_n" else []), "columns": columns, "rows": rows, "source_rows": sources}


def _answer_text(plan: _Plan, rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No rows matched the calculation."
    if plan.operation == "top_n":
        return f"Top {len(rows)} rows by {plan.metric}, ordered {plan.direction.lower()}."
    if plan.operation == "rows":
        return f"Found {len(rows)} matching rows."
    if plan.operation != "count" and rows[0]["result"] is None:
        return "No rows matched the calculation."
    label = {"sum": "Sum", "avg": "Average", "count": "Count"}[plan.operation]
    if plan.group_by:
        return "\n".join(f"{row[plan.group_by]}: {_format(row['result'])} (source rows {', '.join(map(str, row['source_rows']))})" for row in rows)
    row = rows[0]
    return f"{label} of {plan.metric or 'rows'}: {_format(row['result'])} (source rows {', '.join(map(str, row['source_rows']))})"


def write_csv(result: dict[str, Any], path: str | Path) -> Path:
    """Write result rows and the exact contributing source-row numbers as CSV."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    columns = list(result["columns"])
    fields = [*columns]
    if any("source_rows" in row for row in result.get("rows", [])) and "Source rows" not in fields:
        fields.append("Source rows")
    with target.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in result.get("rows", []):
            output = dict(row)
            if "source_rows" in output:
                output["Source rows"] = ", ".join(map(str, output["source_rows"]))
            writer.writerow(output)
    return target


def answer_table(
    path: str | Path,
    question: str,
    sheet: str | None = None,
    column_mapping: dict[str, str] | None = None,
    out: str | Path | None = None,
) -> dict[str, Any]:
    """Run a supported natural-language calculation over actual source rows."""
    try:
        table = _load_table(path, sheet, require_selection=True)
    except TableAnswerError as error:
        if "Select a worksheet." in str(error) or "Worksheet '" in str(error):
            message = str(error)
            return {"status": "clarification", "answer": message, "clarification": message, "sheet": sheet}
        raise
    try:
        mapping = column_mapping or {}
        for alias, target in mapping.items():
            if target not in table.columns:
                raise TableAnswerError(f"Column mapping '{alias}' points to unknown column '{target}'.")
        plan = _parse_plan(question, table, mapping)
    except TableAnswerError as error:
        return {"status": "clarification", "answer": str(error), "clarification": str(error), "sheet": table.sheet}
    executed = _execute(table, plan)
    calculation = {
        "operation": plan.operation,
        "metric": plan.metric,
        "group_by": plan.group_by,
        "filters": [{"column": item.column, "operator": item.operator, "value": item.value} for item in plan.filters or []],
        "sql": executed["sql"],
        "parameters": executed["parameters"],
    }
    result: dict[str, Any] = {
        "status": "answered",
        "answer": _answer_text(plan, executed["rows"]),
        "calculation": calculation,
        "columns": executed["columns"],
        "rows": executed["rows"],
        "source_rows": executed["source_rows"],
        "sheet": table.sheet,
        "file": table.path.name,
    }
    if out is not None:
        target = Path(out)
        if target.suffix.casefold() != ".csv":
            target.mkdir(parents=True, exist_ok=True)
            target = target / "result.csv"
        result["csv_path"] = str(write_csv(result, target))
    return result


__all__ = [
    "TableAnswerError",
    "answer_table",
    "browse_table",
    "calculate_table",
    "inspect_table",
    "parse_number",
    "source_row",
    "write_csv",
]
