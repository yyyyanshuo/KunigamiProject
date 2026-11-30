"""Milestone persistence in the character database."""

import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

MAX_MILESTONE_LENGTH = 240


def list_milestones(db_path):
    if not Path(db_path).is_file():
        return []
    with closing(sqlite3.connect(db_path)) as connection:
        if not connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'milestones'"
        ).fetchone():
            return []
        return [
            {"id": row_id, "day": day, "content": content}
            for row_id, day, content in connection.execute(
                "SELECT id, day, content FROM milestones ORDER BY day, id"
            )
        ]


def _ensure_table(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS milestones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day TEXT NOT NULL,
            content TEXT NOT NULL,
            UNIQUE (day, content)
        )
    """)


def _apply_edit(connection, action, row_id, day, content, previous=None):
    if action not in ("add", "edit", "delete"):
        raise ValueError("Invalid milestone action")
    if action != "add" and (
        type(row_id) is not int or not 0 < row_id < 2**63
        or not isinstance(previous, dict)
        or not all(isinstance(previous.get(key), str) for key in ("day", "content"))
    ):
        raise ValueError("Invalid prior milestone")
    if action != "delete" and (
        not isinstance(day, str) or date.fromisoformat(day).isoformat() != day
        or not isinstance(content, str) or not 0 < len(content.strip()) <= MAX_MILESTONE_LENGTH
    ):
        raise ValueError("Invalid milestone")
    if action == "add":
        connection.execute("INSERT INTO milestones (day, content) VALUES (?, ?)", (day, content.strip()))
        return True
    if action == "edit":
        cursor = connection.execute(
            "UPDATE milestones SET day = ?, content = ? WHERE id = ? AND day = ? AND content = ?",
            (day, content.strip(), row_id, previous["day"], previous["content"]),
        )
    else:
        cursor = connection.execute(
            "DELETE FROM milestones WHERE id = ? AND day = ? AND content = ?",
            (row_id, previous["day"], previous["content"]),
        )
    return cursor.rowcount == 1

def edit_milestone(db_path, action, row_id, day, content, previous=None):
    with closing(sqlite3.connect(db_path)) as connection, connection:
        _ensure_table(connection)
        return _apply_edit(connection, action, row_id, day, content, previous)


class MilestoneConflict(ValueError):
    pass


def edit_milestone_batch(db_path, changes):
    if not isinstance(changes, list) or not all(isinstance(change, dict) for change in changes):
        raise ValueError("Invalid milestone changes")
    with closing(sqlite3.connect(db_path)) as connection, connection:
        _ensure_table(connection)
        connection.execute("BEGIN IMMEDIATE")
        for change in changes:
            if not _apply_edit(
                connection, change.get("action"), change.get("id"), change.get("day"),
                change.get("content"), change.get("previous"),
            ):
                raise MilestoneConflict("Milestone changed")


def save_diary_milestones(connection, day, milestones):
    """Store a diary's milestones in the same transaction as its message."""
    if not milestones:
        return
    _ensure_table(connection)
    connection.execute("CREATE TABLE IF NOT EXISTS milestone_diary_days (day TEXT PRIMARY KEY)")
    receipt = connection.execute(
        "INSERT INTO milestone_diary_days (day) VALUES (?) ON CONFLICT (day) DO NOTHING", (day,)
    )
    if not receipt.rowcount:
        return
    connection.executemany(
        "INSERT INTO milestones (day, content) VALUES (?, ?) "
        "ON CONFLICT (day, content) DO NOTHING",
        ((day, content) for content in milestones),
    )
