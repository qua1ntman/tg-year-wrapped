"""Tests for async SQLite ReportRepository."""

from pathlib import Path

from tg_wrapped.analytics.engine import analyze_stream
from tg_wrapped.sources.demo import iter_demo_chats
from tg_wrapped.storage.repository import ReportRepository


async def test_repository_save_load_switch_and_delete(tmp_path: Path) -> None:
    repo = ReportRepository(tmp_path / "test.db")
    await repo.init()

    res = analyze_stream(iter_demo_chats(year=2026, seed=1), target_year=2026, owner_name="Tester")
    active = await repo.save_multi_year(42, res)
    assert active == 2026

    loaded = await repo.get_report(42)
    assert loaded is not None
    assert loaded.year == 2026
    assert loaded.my_messages == res.reports[2026].my_messages

    years = await repo.list_years(42)
    assert years == [2026]

    deleted = await repo.delete_user_data(42)
    assert deleted == 1
    assert await repo.get_report(42) is None
