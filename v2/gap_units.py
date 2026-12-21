"""Empty and error download units listed in gaps.md."""

from __future__ import annotations

from v2 import config


def unit_lines(con) -> list[str]:
    """A table of the latest empty or error unit of each download job."""
    rows = con.execute(config.GAP_UNITS_SQL.read_text(encoding="utf-8")).fetchall()
    if not rows:
        return ["No empty or error units."]
    headers = ("Job", "Unit", "Status", "Note")
    head = "| " + " | ".join(headers) + " |"
    rule = "| " + " | ".join(["---"] * len(headers)) + " |"
    body = []
    for job, args, status, note in rows:
        body.append(
            "| "
            + " | ".join(
                [
                    str(job),
                    str(args),
                    str(status),
                    "" if note is None else str(note),
                ]
            )
            + " |"
        )
    return [head, rule, *body]
