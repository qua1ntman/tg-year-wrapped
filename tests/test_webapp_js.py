"""Cross-language tests verifying client-side JS streaming filter and ZIP builder via Node.js."""

from __future__ import annotations

import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from tg_wrapped.analytics.engine import analyze_stream
from tg_wrapped.sources.telegram_export import inspect_export_metadata, iter_telegram_export

_JS_MODULE = Path(__file__).resolve().parent.parent / "src" / "tg_wrapped" / "webapp" / "static" / "export_processor.js"


def _run_node_processor(input_json_path: Path, output_zip_path: Path, target_year: int | None) -> dict:
    script = f"""
const fs = require("fs");
const proc = require({json.dumps(str(_JS_MODULE))});

(async () => {{
  const buf = fs.readFileSync({json.dumps(str(input_json_path))});
  // Feed in tiny 64-byte chunks to stress-test UTF-8 Cyrillic & JSON token boundary splitting
  const chunks = [];
  for (let i = 0; i < buf.length; i += 64) {{
    chunks.push(buf.subarray(i, i + 64));
  }}
  const {{ filteredJson, stats }} = await proc.filterTelegramExportStream(
    chunks,
    {{
      targetYear: {json.dumps(target_year)},
      excludeChannelsBots: true,
      slimMode: true,
      totalBytes: buf.length,
    }}
  );
  const jsonBytes = new TextEncoder().encode(filteredJson);
  const {{ zipBytes, method }} = await proc.buildZipArchive("result.json", jsonBytes);
  fs.writeFileSync({json.dumps(str(output_zip_path))}, Buffer.from(zipBytes));
  console.log(JSON.stringify({{ stats, method }}));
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


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for JS processor tests")
def test_js_streaming_filter_and_zip_roundtrip_full_export(tmp_path: Path) -> None:
    raw_export = {
        "about": "Telegram Desktop export with extra metadata",
        "personal_information": {
            "user_id": 1001,
            "first_name": "Иван",
            "last_name": "Иванов",
        },
        "chats": {
            "about": "List of chats",
            "list": [
                {
                    "name": "Катя \"Про\" {тест}",
                    "type": "personal_chat",
                    "id": 2002,
                    "messages": [
                        {
                            "id": 1,
                            "type": "message",
                            "date": "2024-05-01T10:00:00",
                            "from": "Иван Иванов",
                            "from_id": "user1001",
                            "text": "Старое сообщение за 2024 год",
                        },
                        {
                            "id": 2,
                            "type": "message",
                            "date": "2025-09-12T18:30:00",
                            "from": "Катя",
                            "from_id": "user2002",
                            "text": "Сообщение за 2025 год",
                        },
                        {
                            "id": 3,
                            "type": "message",
                            "date": "2026-03-14T21:15:00",
                            "from": "Иван Иванов",
                            "from_id": "user1001",
                            "text": "Проверка \"кавычек\" и скобок {a: 1, b: [2, 3]} с кофе!",
                            "width": 1920,
                            "height": 1080,
                            "thumbnail": "heavy_unused_field",
                        },
                        {
                            "id": 4,
                            "type": "message",
                            "date": "2026-03-14T21:17:00",
                            "from": "Катя",
                            "from_id": "user2002",
                            "media_type": "voice_message",
                            "duration_seconds": 55,
                            "text": ["Слушай ", {"type": "text_link", "text": "ссылку", "href": "https://habr.com/ru/1/"}],
                            "reactions": [{"emoji": "🔥", "count": 2}],
                        },
                    ],
                },
                {
                    "name": "Новостной канал",
                    "type": "public_channel",
                    "id": 3003,
                    "messages": [
                        {
                            "id": 10,
                            "type": "message",
                            "date": "2026-04-01T12:00:00",
                            "from": "Новостной канал",
                            "from_id": "channel3003",
                            "text": "Пост из канала — должен быть исключён",
                        }
                    ],
                },
                {
                    "name": None,
                    "type": "personal_chat",
                    "id": 4004,
                    "messages": [
                        {
                            "id": 20,
                            "type": "message",
                            "date": "2024-01-01T00:00:00",
                            "from": None,
                            "from_id": "user4004",
                            "text": "Только старый год — чат не должен попасть",
                        }
                    ],
                },
            ],
        },
        "contacts": {"list": [{"first_name": "Should be skipped"}]},
    }

    in_json = tmp_path / "result.json"
    out_zip = tmp_path / "filtered_2026.zip"
    in_json.write_text(json.dumps(raw_export, ensure_ascii=False, indent=2), encoding="utf-8")

    js_res = _run_node_processor(in_json, out_zip, target_year=2026)
    stats = js_res["stats"]
    assert stats["isFullExport"] is True
    assert stats["chatsKept"] == 1
    assert stats["messagesKept"] == 2
    assert stats["yearCounts"]["2024"] == 2
    assert stats["yearCounts"]["2025"] == 1
    assert stats["yearCounts"]["2026"] == 2

    # Verify ZIP integrity in Python
    with zipfile.ZipFile(out_zip, "r") as zf:
        assert zf.testzip() is None
        assert zf.namelist() == ["result.json"]
        parsed_inner = json.loads(zf.read("result.json").decode("utf-8"))
        # Slim mode stripped heavy unused keys
        first_msg = parsed_inner["chats"]["list"][0]["messages"][0]
        assert "thumbnail" not in first_msg
        assert "width" not in first_msg

    # Verify full Python pipeline compatibility
    preview = inspect_export_metadata(out_zip)
    assert preview.is_full_export is True
    assert preview.owner_id == "user1001"
    assert preview.owner_name == "Иван Иванов"

    report_res = analyze_stream(iter_telegram_export(out_zip))
    assert list(report_res.reports.keys()) == [2026]
    r26 = report_res.reports[2026]
    assert r26.my_messages == 1
    assert r26.incoming_messages == 1
    assert r26.channel_messages_skipped == 0
    assert r26.top_chat_by_me is not None
    assert r26.top_chat_by_me.title == 'Катя "Про" {тест}'


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for JS processor tests")
def test_js_streaming_filter_single_chat_and_candidates(tmp_path: Path) -> None:
    single_export = {
        "name": "Дима",
        "type": "personal_chat",
        "id": 999,
        "messages": [
            {"id": 1, "type": "message", "date": "2025-11-01T12:00:00", "from": "Дима", "from_id": "user999", "text": "старое"},
            {"id": 2, "type": "message", "date": "2026-02-01T12:00:00", "from": "Дима", "from_id": "user999", "text": "привет"},
            {"id": 3, "type": "message", "date": "2026-02-01T12:01:00", "from": "Оля", "from_id": "user555", "text": "привет, как дела?"},
            {"id": 4, "type": "message", "date": "2026-02-01T12:02:00", "from": "Оля", "from_id": "user555", "text": "погнали в кино"},
        ],
    }

    in_json = tmp_path / "single.json"
    out_zip = tmp_path / "single_2026.zip"
    in_json.write_text(json.dumps(single_export, ensure_ascii=False), encoding="utf-8")

    js_res = _run_node_processor(in_json, out_zip, target_year=2026)
    stats = js_res["stats"]
    assert stats["isFullExport"] is False
    assert stats["messagesKept"] == 3
    assert stats["candidateSenders"][0]["id"] == "user555"
    assert stats["candidateSenders"][0]["count"] == 2

    with zipfile.ZipFile(out_zip, "r") as zf:
        assert zf.testzip() is None
    preview = inspect_export_metadata(out_zip)
    assert preview.is_full_export is False
    assert preview.chat_title == "Дима"
