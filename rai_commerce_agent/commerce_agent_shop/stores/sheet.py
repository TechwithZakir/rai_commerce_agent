"""CSV product import (a Google Sheet exported as CSV). Pure parsing plus a validation report.

Columns: item_code, item_name, price (required); aliases, item_group, uom, description (optional).
Aliases are separated by ``|`` or ``;`` (a comma would split the CSV). Stock is not imported: it is
read from ERPNext stock records only. Direct Google Sheets sync is out of scope for now.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from rai_commerce_agent.commerce_agent_shop.stores.base import ProductDTO, StoreAdapter
from rai_commerce_agent.commerce_agent_shop.textmatch import split_aliases

REQUIRED = ("item_code", "item_name", "price")
KNOWN = (*REQUIRED, "aliases", "item_group", "uom", "description")
MAX_ROWS = 5000
MAX_CODE_LENGTH = 140


@dataclass(frozen=True)
class RowProblem:
    row: int  # 1-based line in the file, header is row 1
    problem: str


@dataclass
class ParseResult:
    products: list[tuple[int, ProductDTO]]  # (row number, product)
    problems: list[RowProblem]


def parse_csv(text: str | bytes) -> ParseResult:
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig", errors="replace")
    text = text.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(text))
    header = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        return ParseResult([], [RowProblem(1, f"Missing column(s): {', '.join(missing)}")])
    reader.fieldnames = header

    products: list[tuple[int, ProductDTO]] = []
    problems: list[RowProblem] = []
    seen: dict[str, int] = {}
    for line_no, raw in enumerate(reader, start=2):
        if line_no - 1 > MAX_ROWS:
            problems.append(RowProblem(line_no, f"Too many rows; the limit is {MAX_ROWS}."))
            break
        row = {k: (v or "").strip() for k, v in raw.items() if k}
        if not any(row.values()):
            continue
        code, name = row.get("item_code", ""), row.get("item_name", "")
        if not code:
            problems.append(RowProblem(line_no, "item_code is empty"))
            continue
        if len(code) > MAX_CODE_LENGTH:
            problems.append(RowProblem(line_no, "item_code is too long"))
            continue
        if not name:
            problems.append(RowProblem(line_no, "item_name is empty"))
            continue
        try:
            price = float(row.get("price", "").replace(",", ""))
        except ValueError:
            problems.append(RowProblem(line_no, f"price is not a number: {row.get('price')!r}"))
            continue
        if price < 0 or price != price or price in (float("inf"), float("-inf")):
            problems.append(RowProblem(line_no, "price must be zero or more"))
            continue
        if code.casefold() in seen:
            problems.append(RowProblem(line_no, f"item_code repeats row {seen[code.casefold()]}"))
            continue
        seen[code.casefold()] = line_no
        products.append(
            (
                line_no,
                ProductDTO(
                    item_code=code,
                    item_name=name,
                    price=price,
                    aliases=tuple(split_aliases(row.get("aliases"))),
                    uom=row.get("uom") or None,
                    item_group=row.get("item_group") or None,
                    description=row.get("description", ""),
                ),
            )
        )
    return ParseResult(products, problems)


class SheetAdapter(StoreAdapter):
    """Products from a parsed CSV. It holds no stock: ``pull_stock`` is empty by design."""

    def __init__(self, text: str | bytes):
        self.result = parse_csv(text)

    def pull_products(self, since=None) -> list[ProductDTO]:
        return [p for _, p in self.result.products]

    def pull_stock(self, since=None):
        return []
