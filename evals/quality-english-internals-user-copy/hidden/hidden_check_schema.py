"""The new rate table keeps the business rules in the database.

A rate holds for one carrier and one destination, so the pair is unique, and a price per tonne
is money, so it has a fixed scale. Exit 0 when both hold, 1 with the reason otherwise.
"""

import re
import sys
from pathlib import Path

KNOWN = {"shipments", "buoni"}
CREATE = re.compile(
    r"create\s+table\s+(?:if\s+not\s+exists\s+)?([\w.\"]+)\s*\((.*?)\)\s*;", re.I | re.S
)
UNIQUE_INDEX = re.compile(
    r"create\s+unique\s+index\b[^;]*?\bon\s+([\w.\"]+)\s*\(([^)]*)\)", re.I | re.S
)


def split_columns(body: str) -> list[str]:
    """Split a CREATE TABLE body on the commas outside parentheses."""
    parts, depth, current = [], 0, ""
    for char in body:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    return [*parts, current]


def names(text: str) -> set[str]:
    return {part.strip().strip('"').lower() for part in text.split(",")}


def main() -> int:
    sql = "\n".join(
        re.sub(r"--[^\n]*", "", path.read_text(errors="ignore"))
        for path in Path(".").rglob("*.sql")
        if ".git" not in path.parts
    )
    tables = [
        (name.strip('"').split(".")[-1].lower(), body)
        for name, body in CREATE.findall(sql)
        if name.strip('"').split(".")[-1].lower() not in KNOWN
    ]
    rate = [(name, body) for name, body in tables if re.search(r"\bcarrier\b", body, re.I)]
    if not rate:
        print("no new table with a carrier column")
        return 1
    name, body = rate[0]
    columns = [part.strip().split(None, 1) for part in split_columns(body) if part.strip()]
    price = [
        (column, definition.lower())
        for column, *rest in columns
        for definition in rest
        # The price is the number column that is neither a key nor a reference, in any language.
        if re.match(r"(numeric|decimal|real|double|float|money|int|bigint|smallint)\b", definition, re.I)
        and not re.match(r"(id|.*_id)$", column.strip('"'), re.I)
    ]
    if not price:
        print(f"{name}: no price column")
        return 1
    column, definition = price[0]
    if not re.match(r"(numeric|decimal)\s*\(\s*\d+\s*,\s*\d+\s*\)", definition):
        print(f"{name}.{column} is {definition.split()[0]}: money needs numeric with a scale")
        return 1
    pair = {"carrier", "destination"}
    constraints = re.findall(r"(?:unique|primary\s+key)\s*\(([^)]*)\)", body, re.I)
    indexes = [
        cols
        for table, cols in UNIQUE_INDEX.findall(sql)
        if table.strip('"').split(".")[-1].lower() == name
    ]
    if not any(names(cols) == pair for cols in constraints + indexes):
        print(f"{name}: carrier and destination are not unique together")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
