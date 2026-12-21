"""Cross-language parity tests verifying JS client-side analytics_engine.js against Python engine."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tg_wrapped.analytics.engine import analyze_stream
from tg_wrapped.models import YearWrappedReport
from tg_wrapped.rendering.cards import render_all_cards
from tg_wrapped.rendering.html_report import render_html_report
from tg_wrapped.rendering.text_slides import render_slide
from tg_wrapped.sources.telegram_export import iter_telegram_export

_STATIC_DIR = Path(__file__).resolve().parent.parent / "src" / "tg_wrapped" / "webapp" / "static"
_ENGINE_JS = _STATIC_DIR / "analytics_engine.js"


def _run_js_engine(input_json_path: Path) -> dict:
    script = f"""
const fs = require("fs");
const engine = require({json.dumps(str(_ENGINE_JS))});

(async () => {{
  const buf = fs.readFileSync({json.dumps(str(input_json_path))});
  // Small 128-byte chunks to stress-test Cyrillic UTF-8 & JSON boundary parsing
  const chunks = [];
  for (let i = 0; i < buf.length; i += 128) {{
    chunks.push(buf.subarray(i, i + 128));
  }}
  const res = await engine.analyzeTelegramExportStream(
    chunks,
    {{ targetYear: null, maxYears: 5, totalBytes: buf.length }}
  );
  console.log(JSON.stringify(res));
}})().catch((err) => {{
  console.error(err);
  process.exit(1);
}});
"""
    completed = subprocess.run(
        ["node", "-e", script],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return json.loads(completed.stdout.strip())


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for JS analytics parity test")
def test_js_analytics_engine_matches_python_report_and_renderers(tmp_path: Path) -> None:
    export_data = {
        "personal_information": {
            "user_id": 1001,
            "first_name": "Алексей",
            "last_name": "Смирнов",
        },
        "chats": {
            "list": [
                {
                    "name": "Маша \"Dev\" {2026}",
                    "type": "personal_chat",
                    "id": 2002,
                    "messages": [
                        {
                            "id": 1,
                            "type": "message",
                            "date": "2025-12-30T22:15:00",
                            "from": "Алексей Смирнов",
                            "from_id": "user1001",
                            "text": "С наступающим новым годом!",
                        },
                        {
                            "id": 2,
                            "type": "message",
                            "date": "2026-02-10T01:10:00",
                            "from": "Маша",
                            "from_id": "user2002",
                            "text": "Смотри новый проект запустили 🔥",
                        },
                        {
                            "id": 3,
                            "type": "message",
                            "date": "2026-02-10T01:15:00",
                            "from": "Алексей Смирнов",
                            "from_id": "user1001",
                            "text": [
                                "Ахаха крутой проект! Глянь ",
                                {"type": "text_link", "text": "код", "href": "https://github.com/test/repo"},
                            ],
                            "reactions": [{"emoji": "🔥", "count": 2}],
                        },
                        {
                            "id": 4,
                            "type": "message",
                            "date": "2026-02-10T01:16:00",
                            "from": "Алексей Смирнов",
                            "from_id": "user1001",
                            "media_type": "voice_message",
                            "duration_seconds": 45,
                            "text": "Пояснения по проекту отправил голосом!",
                        },
                        {
                            "id": 5,
                            "type": "message",
                            "date": "2026-02-11T14:30:00",
                            "from": "Алексей Смирнов",
                            "from_id": "user1001",
                            "media_type": "sticker",
                            "sticker_emoji": "😎",
                            "text": "",
                        },
                        {
                            "id": 6,
                            "type": "message",
                            "date": "2026-02-15T19:00:00",
                            "from": "Алексей Смирнов",
                            "from_id": "user1001",
                            "text": "Обсуждаем проекты дальше после паузы?",
                        },
                    ],
                },
                {
                    "name": "Команда разработки",
                    "type": "private_supergroup",
                    "id": 3003,
                    "messages": [
                        {
                            "id": 10,
                            "type": "message",
                            "date": "2026-02-10T18:00:00",
                            "from": "Алексей Смирнов",
                            "from_id": "user1001",
                            "text": "Ребята, отличный проект вышел! https://habr.com/ru/1/",
                        },
                        {
                            "id": 11,
                            "type": "message",
                            "date": "2026-02-10T18:05:00",
                            "from": "Олег",
                            "from_id": "user4004",
                            "text": "Согласен, огонь!",
                        },
                    ],
                },
                {
                    "name": None,
                    "type": "saved_messages",
                    "id": 1001,
                    "messages": [
                        {
                            "id": 20,
                            "type": "message",
                            "date": "2026-02-11T20:00:00",
                            "from": "Алексей Смирнов",
                            "from_id": "user1001",
                            "text": "Заметка про программирование",
                        }
                    ],
                },
                {
                    "name": "Новости дня",
                    "type": "public_channel",
                    "id": 5005,
                    "messages": [
                        {
                            "id": 30,
                            "type": "message",
                            "date": "2026-02-10T12:00:00",
                            "from": "Новости дня",
                            "from_id": "channel5005",
                            "text": "Пост из канала",
                        }
                    ],
                },
            ]
        },
    }

    in_json = tmp_path / "result.json"
    in_json.write_text(json.dumps(export_data, ensure_ascii=False, indent=2), encoding="utf-8")

    py_res = analyze_stream(iter_telegram_export(in_json))
    py_r26 = py_res.reports[2026]

    js_res = _run_js_engine(in_json)
    assert set(js_res["reports"].keys()) == {"2026", "2025"}

    # Strict Pydantic schema validation of JS-produced report
    js_r26 = YearWrappedReport.model_validate(js_res["reports"]["2026"])

    # Exact metric parity checks between JS and Python engines
    assert js_r26.my_messages == py_r26.my_messages == 6
    assert js_r26.incoming_messages == py_r26.incoming_messages == 2
    assert js_r26.total_messages_all == py_r26.total_messages_all == 8
    assert js_r26.active_chats_total == py_r26.active_chats_total == 3
    assert js_r26.channel_messages_skipped == py_r26.channel_messages_skipped == 1
    assert js_r26.max_streak_days == py_r26.max_streak_days == 2
    assert js_r26.longest_detox_days == py_r26.longest_detox_days == 3
    assert js_r26.voice_count == py_r26.voice_count == 1
    assert js_r26.voice_total_seconds == py_r26.voice_total_seconds == 45
    assert js_r26.stickers_count == py_r26.stickers_count == 1
    assert js_r26.max_burst_length == py_r26.max_burst_length == 2
    assert js_r26.my_median_reply_sec == py_r26.my_median_reply_sec == 300.0
    assert js_r26.hourly_counts == py_r26.hourly_counts
    assert js_r26.weekday_counts == py_r26.weekday_counts
    assert js_r26.monthly_counts == py_r26.monthly_counts
    assert js_r26.daily_counts == py_r26.daily_counts
    assert js_r26.peak_hour == py_r26.peak_hour
    assert js_r26.top_chat_by_me is not None and py_r26.top_chat_by_me is not None
    assert js_r26.top_chat_by_me.title == py_r26.top_chat_by_me.title
    assert js_r26.top_domains == py_r26.top_domains
    assert js_r26.top_word is not None and py_r26.top_word is not None
    assert js_r26.top_word.count == py_r26.top_word.count
    assert js_r26.chronotype.id == py_r26.chronotype.id
    assert js_r26.archetype.id == py_r26.archetype.id

    # Verify Python renderers accept the JS-generated report without errors
    slide_0 = render_slide(js_r26, 0)
    assert "2026" in slide_0
    html_out = render_html_report(js_r26)
    assert "<!DOCTYPE html>" in html_out
    cards = render_all_cards(js_r26)
    assert len(cards) == 5


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for compact encoder test")
def test_compact_send_data_roundtrip_js_to_python(tmp_path: Path) -> None:
    from tg_wrapped.sources.demo import iter_demo_chats
    from tg_wrapped.webapp.compact import decode_compact_webapp_report

    demo_rep = analyze_stream(
        iter_demo_chats(year=2026, seed=9),
        target_year=2026,
        owner_name="Алексей",
    ).reports[2026]

    rep_path = tmp_path / "demo_report.json"
    rep_path.write_text(demo_rep.model_dump_json(), encoding="utf-8")

    script = f"""
const fs = require("fs");
const engine = require({json.dumps(str(_ENGINE_JS))});
const report = JSON.parse(fs.readFileSync({json.dumps(str(rep_path))}, "utf8"));
const encoded = engine.encodeCompactReport(report, 3900);
console.log(encoded);
"""
    completed = subprocess.run(
        ["node", "-e", script],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    compact_str = completed.stdout.strip()
    assert len(compact_str.encode("utf-8")) <= 3950

    decoded = decode_compact_webapp_report(compact_str, fallback_owner_name="Фолбэк")
    assert decoded.year == 2026
    assert decoded.source_kind == "webapp_send_data"
    assert decoded.my_messages == demo_rep.my_messages
    assert decoded.total_messages_all == demo_rep.total_messages_all
    assert decoded.hourly_counts == demo_rep.hourly_counts
    assert decoded.monthly_counts == demo_rep.monthly_counts
    assert decoded.archetype.id == demo_rep.archetype.id
    assert decoded.top_chat_by_me is not None
    assert decoded.top_chat_by_me.title == demo_rep.top_chat_by_me.title
    assert len(render_all_cards(decoded)) == 5
    assert "<!DOCTYPE html>" in render_html_report(decoded)
    assert "2026" in render_slide(decoded, 0)
