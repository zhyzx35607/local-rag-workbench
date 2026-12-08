"""Editable, source-linked comparison matrices."""

from .core import (
    create_matrix,
    export_csv,
    export_markdown,
    get_matrix,
    list_matrices,
    update_cell,
)

__all__ = [
    "create_matrix",
    "export_csv",
    "export_markdown",
    "get_matrix",
    "list_matrices",
    "update_cell",
]
