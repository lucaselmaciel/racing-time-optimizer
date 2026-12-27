"""Números e tabelas em pt-BR para os relatórios em Markdown."""
from __future__ import annotations


def number(value: float, digits: int = 1, sign: bool = False) -> str:
    return f"{value:{'+' if sign else ''}.{digits}f}".replace(".", ",").replace("-", "−")


def percent(ratio: float) -> str:
    return number(100.0 * ratio, 1, sign=True) + "%"


def table(header: list[str], rows: list[list[str]], text_columns: tuple[int, ...] = (0,)) -> str:
    align = ["---" if i in text_columns else "---:" for i in range(len(header))]
    return "\n".join("| " + " | ".join(row) + " |" for row in [header, align, *rows])
