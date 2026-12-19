"""Async SQLite repository for storing aggregated Year Wrapped reports (never raw chats)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite

from tg_wrapped.models import MultiYearResult, YearWrappedReport


class ReportRepository:
    """Persists aggregated YearWrappedReport JSON per user and year."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    async def init(self) -> None:
        """Create database tables if they do not exist."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS user_reports (
                    user_id INTEGER NOT NULL,
                    year INTEGER NOT NULL,
                    report_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, year)
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS user_meta (
                    user_id INTEGER PRIMARY KEY,
                    active_year INTEGER,
                    available_years_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            await db.commit()

    async def save_multi_year(self, user_id: int, result: MultiYearResult) -> int | None:
        """Persist all reports in MultiYearResult and return the chosen active year."""
        if not result.reports:
            return None

        now = datetime.now(timezone.utc).isoformat()
        sorted_years = sorted(result.reports.keys(), reverse=True)
        active_year = sorted_years[0]
        avail_json = json.dumps(
            {str(k): v for k, v in result.available_years.items()},
            ensure_ascii=False,
        )

        async with aiosqlite.connect(self.db_path) as db:
            for year, report in result.reports.items():
                await db.execute(
                    """
                    INSERT INTO user_reports (user_id, year, report_json, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(user_id, year) DO UPDATE SET
                        report_json = excluded.report_json,
                        updated_at = excluded.updated_at
                    """,
                    (user_id, year, report.model_dump_json(), now),
                )
            await db.execute(
                """
                INSERT INTO user_meta (user_id, active_year, available_years_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    active_year = excluded.active_year,
                    available_years_json = excluded.available_years_json,
                    updated_at = excluded.updated_at
                """,
                (user_id, active_year, avail_json, now),
            )
            await db.commit()
        return active_year

    async def get_report(self, user_id: int, year: int | None = None) -> YearWrappedReport | None:
        """Load the user's report for a specific year or their active year."""
        async with aiosqlite.connect(self.db_path) as db:
            target_year = year
            if target_year is None:
                cur = await db.execute(
                    "SELECT active_year FROM user_meta WHERE user_id = ?", (user_id,)
                )
                row = await cur.fetchone()
                if row and row[0] is not None:
                    target_year = int(row[0])

            if target_year is not None:
                cur = await db.execute(
                    "SELECT report_json FROM user_reports WHERE user_id = ? AND year = ?",
                    (user_id, target_year),
                )
                row = await cur.fetchone()
                if row:
                    return YearWrappedReport.model_validate_json(row[0])

            cur = await db.execute(
                "SELECT report_json FROM user_reports WHERE user_id = ? ORDER BY year DESC LIMIT 1",
                (user_id,),
            )
            row = await cur.fetchone()
            if row:
                return YearWrappedReport.model_validate_json(row[0])
            return None

    async def set_active_year(self, user_id: int, year: int) -> None:
        """Update the user's currently selected active year."""
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE user_meta SET active_year = ?, updated_at = ? WHERE user_id = ?",
                (year, now, user_id),
            )
            await db.commit()

    async def list_years(self, user_id: int) -> list[int]:
        """List all years for which this user has generated reports (newest first)."""
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                "SELECT year FROM user_reports WHERE user_id = ? ORDER BY year DESC",
                (user_id,),
            )
            rows = await cur.fetchall()
            return [int(r[0]) for r in rows]

    async def delete_user_data(self, user_id: int) -> int:
        """Delete all stored reports and metadata for a user. Returns deleted report count."""
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute("DELETE FROM user_reports WHERE user_id = ?", (user_id,))
            deleted = cur.rowcount or 0
            await db.execute("DELETE FROM user_meta WHERE user_id = ?", (user_id,))
            await db.commit()
            return deleted
