# -*- coding: utf-8 -*-
import re


def parse_sprint_number(name: str) -> int | None:
    text = (name or "").strip()
    if not text:
        return None
    match = re.search(r"(?:sprint|s)\s*[#·.]?\s*(\d+)", text, flags=re.IGNORECASE)
    if match:
        return int(match.group(1))
    match = re.search(r"\b(\d+)\b", text)
    if match:
        return int(match.group(1))
    return None


def next_sprint_sequence(conn, project_id: str) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(sequence_number), 0) + 1 AS n FROM sprints WHERE project_id = ?",
        (project_id,),
    ).fetchone()
    return int(row["n"])