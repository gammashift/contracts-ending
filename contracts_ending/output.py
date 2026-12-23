"""The list of contracts as a table for reading, as CSV for a spreadsheet, or as JSON for a program."""
from __future__ import annotations

import csv
import io
import json
from typing import Any, Dict, List, Optional

from .ted import COLUMNS, Result

ESTIMATE_MARK = "~"


def _rows(result: Result, limit: Optional[int]) -> List[Dict[str, Any]]:
    return result.contracts if limit is None else result.contracts[:max(0, limit)]


def to_json(result: Result, limit: Optional[int] = None) -> str:
    """Everything, with the source and with how much of TED was read."""
    rows = _rows(result, limit)
    return json.dumps({
        "source": result.source,
        "generated": result.today,
        "until": result.until,
        "query": result.query,
        "notices_matching": result.notices_matching,
        "notices_read": result.notices_read,
        "notices_with_end": result.notices_with_end,
        "complete": result.complete,
        "count": len(rows),
        "contracts": rows,
    }, ensure_ascii=False, indent=2) + "\n"


def _cell(value: Any) -> Any:
    """A CSV cell. Text comes from the notices: keep a spreadsheet from reading it as a formula."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return int(value) if value == int(value) else value
    if isinstance(value, (list, tuple)):
        value = "; ".join(str(item) for item in value)
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_csv(result: Result, limit: Optional[int] = None) -> str:
    """One line per contract, with a header line. Lists are joined with '; '."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for row in _rows(result, limit):
        writer.writerow([_cell(row.get(column)) for column in COLUMNS])
    return out.getvalue()


def _cut(text: str, width: int) -> str:
    return text if len(text) <= width else text[:width - 1].rstrip() + "…"


def _contractor(row: Dict[str, Any]) -> str:
    names = row.get("contractors") or []
    more = len(names) - 1 + int(row.get("contractors_not_named") or 0)
    if not names:
        return "not named" if more >= 0 else "-"
    return names[0] if more <= 0 else "%s +%d" % (names[0], more)


def _value(row: Dict[str, Any]) -> str:
    if row.get("value") is None:
        return "-"
    return "{:,.0f} {}".format(row["value"], row.get("currency") or "").strip()


def to_table(result: Result, limit: Optional[int] = None) -> str:
    """A table of fixed width for the terminal, followed by what was read and where it comes from."""
    rows = _rows(result, limit)
    widths = [("Ends", 11), ("Buyer", 26), ("Subject", 40), ("Contractor", 26), ("Value", 14), ("Notice", 11)]
    lines = []
    if rows:
        lines.append("  ".join(name.ljust(width) for name, width in widths).rstrip())
        lines.append("  ".join("-" * width for _, width in widths))
    for row in rows:
        cells = [(ESTIMATE_MARK if row.get("end_is_estimate") else "") + str(row.get("end") or ""),
                 row.get("buyer") or "", row.get("subject") or "", _contractor(row), _value(row),
                 row.get("publication_number") or ""]
        lines.append("  ".join(_cut(cell, width).rjust(width) if name == "Value" else _cut(cell, width).ljust(width)
                               for cell, (name, width) in zip(cells, widths)).rstrip())
    if rows:
        lines.append("")
    total = len(result.contracts)
    shown = "" if len(rows) == total else " (first %d shown)" % len(rows)
    lines.append("%s contract%s end%s between %s and %s%s." % (
        "{:,}".format(total), "" if total == 1 else "s", "s" if total == 1 else "", result.today, result.until, shown))
    lines.append("Read: %s of %s matching award notices; %s of them state an end date or a duration." % (
        "{:,}".format(result.notices_read), "{:,}".format(result.notices_matching),
        "{:,}".format(result.notices_with_end)))
    if any(row.get("end_is_estimate") for row in rows):
        lines.append("%s = end date estimated from the stated duration." % ESTIMATE_MARK)
    lines.append("Source: %s." % result.source)
    return "\n".join(lines) + "\n"
