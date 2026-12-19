"""Tests for streaming Telegram Desktop JSON and ZIP export parser."""

import json
import zipfile
from pathlib import Path

import pytest

from tg_wrapped.models import ChatType, MediaType
from tg_wrapped.sources.telegram_export import (
    ExportValidationError,
    inspect_export_metadata,
    iter_telegram_export,
)


def _sample_full_export() -> dict:
    return {
        "personal_information": {"user_id": 111, "first_name": "Иван", "last_name": "Петров"},
        "chats": {
            "list": [
                {
                    "name": "Мария",
                    "type": "personal_chat",
                    "id": 222,
                    "messages": [
                        {
                            "id": 1,
                            "type": "message",
                            "date": "2026-03-10T10:00:00",
                            "from": "Иван Петров",
                            "from_id": "user111",
                            "text": [
                                "Глянь ",
                                {"type": "text_link", "text": "статью", "href": "https://habr.com/ru/1/"},
                            ],
                        },
                        {
                            "id": 2,
                            "type": "message",
                            "date_unixtime": "1773137100",
                            "from": "Мария",
                            "from_id": "user222",
                            "media_type": "voice_message",
                            "duration_seconds": 42,
                            "text": "",
                            "reactions": [{"emoji": "❤️", "count": 1}],
                        },
                    ],
                },
                {
                    "name": None,
                    "type": "saved_messages",
                    "id": 111,
                    "messages": [
                        {
                            "id": 3,
                            "type": "message",
                            "date": "2026-03-11T12:00:00",
                            "from": "Иван Петров",
                            "from_id": "user111",
                            "text": "Заметка в избранное",
                        }
                    ],
                },
            ]
        },
    }


def test_full_json_and_zip_export_parsing(tmp_path: Path) -> None:
    json_path = tmp_path / "result.json"
    json_path.write_text(json.dumps(_sample_full_export(), ensure_ascii=False), encoding="utf-8")

    preview = inspect_export_metadata(json_path)
    assert preview.is_full_export is True
    assert preview.owner_id == "user111"
    assert preview.owner_name == "Иван Петров"

    zip_path = tmp_path / "export.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(json_path, arcname="ChatExport/result.json")

    chats = [(meta, list(msgs)) for meta, msgs in iter_telegram_export(zip_path)]
    assert len(chats) == 2
    assert chats[0][0].chat_type == ChatType.PERSONAL
    assert chats[0][1][0].is_from_owner is True
    assert chats[0][1][0].links == ("https://habr.com/ru/1/",)
    assert chats[0][1][1].media_type == MediaType.VOICE
    assert chats[0][1][1].duration_seconds == 42
    assert chats[0][1][1].reactions == (("❤️", 1),)
    assert chats[1][0].chat_type == ChatType.SAVED
    assert chats[1][0].title == "Избранное"


def test_single_chat_export_preview_candidates(tmp_path: Path) -> None:
    single = {
        "name": "Дима",
        "type": "personal_chat",
        "id": 999,
        "messages": [
            {"id": 1, "type": "message", "date": "2026-01-01T12:00:00", "from": "Дима", "from_id": "user999", "text": "ку"},
            {"id": 2, "type": "message", "date": "2026-01-01T12:01:00", "from": "Оля", "from_id": "user555", "text": "привет"},
        ],
    }
    p = tmp_path / "single.json"
    p.write_text(json.dumps(single, ensure_ascii=False), encoding="utf-8")

    preview = inspect_export_metadata(p)
    assert preview.is_full_export is False
    assert preview.owner_id is None
    assert len(preview.candidate_senders) == 2

    chats = [(m, list(msgs)) for m, msgs in iter_telegram_export(p, owner_id="user555", owner_name="Оля")]
    assert len(chats) == 1
    assert chats[0][1][0].is_from_owner is False
    assert chats[0][1][1].is_from_owner is True


def test_zip_path_traversal_rejected(tmp_path: Path) -> None:
    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../evil.json", "{}")
    with pytest.raises(ExportValidationError):
        inspect_export_metadata(bad_zip)
