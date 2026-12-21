"""Tests for Telegram Mini App initData validation, aiohttp server, and WebApp buttons."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import time
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import urlencode

import aiohttp
from aiohttp.test_utils import TestClient, TestServer
import pytest

from tg_wrapped.bot.keyboards import export_help_keyboard, main_menu_keyboard, webapp_reply_keyboard
from tg_wrapped.config import Settings
from tg_wrapped.storage.repository import ReportRepository
from tg_wrapped.webapp.auth import WebAppAuthError, validate_init_data
from tg_wrapped.webapp.server import create_webapp


def _sign_init_data(
    bot_token: str,
    user: dict,
    *,
    auth_date: int | None = None,
    tamper_hash: bool = False,
) -> str:
    ts = int(time.time()) if auth_date is None else auth_date
    pairs = {
        "auth_date": str(ts),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps(user, ensure_ascii=False, separators=(",", ":")),
    }
    data_check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    digest = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if tamper_hash:
        digest = ("0" if digest[0] != "0" else "1") + digest[1:]
    pairs["hash"] = digest
    return urlencode(pairs)


def _make_export_zip_bytes(year: int = 2026) -> bytes:
    payload = {
        "personal_information": {"user_id": 555, "first_name": "Мария", "last_name": "Соколова"},
        "chats": {
            "list": [
                {
                    "name": "Алексей",
                    "type": "personal_chat",
                    "id": 777,
                    "messages": [
                        {
                            "id": 1,
                            "type": "message",
                            "date": f"{year}-06-15T20:10:00",
                            "from": "Мария Соколова",
                            "from_id": "user555",
                            "text": "Привет! Погнали пить кофе вечером",
                        },
                        {
                            "id": 2,
                            "type": "message",
                            "date": f"{year}-06-15T20:12:00",
                            "from": "Алексей",
                            "from_id": "user777",
                            "text": "Отличная идея, кофе звучит супер!",
                        },
                    ],
                }
            ]
        },
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("result.json", json.dumps(payload, ensure_ascii=False))
    return buf.getvalue()


def test_validate_init_data_cases() -> None:
    token = "123456:ABC-DEF_test_token"
    user_obj = {"id": 555, "first_name": "Мария", "last_name": "С.", "username": "maria_s"}
    now = 1_760_000_000

    valid = _sign_init_data(token, user_obj, auth_date=now - 10)
    parsed = validate_init_data(valid, token, now_ts=now)
    assert parsed.id == 555
    assert parsed.first_name == "Мария"
    assert parsed.full_name == "Мария С."

    bad_sig = _sign_init_data(token, user_obj, auth_date=now - 10, tamper_hash=True)
    with pytest.raises(WebAppAuthError):
        validate_init_data(bad_sig, token, now_ts=now)

    expired = _sign_init_data(token, user_obj, auth_date=now - 90_000)
    with pytest.raises(WebAppAuthError):
        validate_init_data(expired, token, max_age_seconds=86400, now_ts=now)

    with pytest.raises(WebAppAuthError):
        validate_init_data("auth_date=123", token, now_ts=now)


def test_main_menu_keyboard_webapp_https_guard() -> None:
    https_url = "https://example.trycloudflare.com"
    http_url = "http://127.0.0.1:8088"

    # Main inline menu no longer renders inline Mini App or browser URL buttons
    kb_https = main_menu_keyboard(
        mtproto_enabled=False,
        has_report=False,
        webapp_url=https_url,
    )
    for row in kb_https.inline_keyboard:
        for btn in row:
            assert btn.web_app is None
            assert btn.url is None

    # Reply keyboard and export-help keyboard enforce HTTPS
    rkb_https = webapp_reply_keyboard(https_url)
    assert rkb_https is not None
    assert rkb_https.keyboard[0][0].web_app is not None
    assert rkb_https.keyboard[0][0].web_app.url == https_url
    assert webapp_reply_keyboard(http_url) is None

    ekb_https = export_help_keyboard(https_url)
    assert ekb_https is not None
    assert ekb_https.inline_keyboard[0][0].web_app is not None
    assert ekb_https.inline_keyboard[0][0].web_app.url == https_url
    assert export_help_keyboard(http_url) is None


async def test_webapp_server_routes_and_upload(tmp_path: Path) -> None:
    token = "987654:TEST-BOT-TOKEN"
    settings = Settings(bot_token=token, data_dir=tmp_path, default_year=2026)
    settings.ensure_dirs()
    repo = ReportRepository(settings.db_path)
    await repo.init()

    fake_bot = MagicMock()
    fake_bot.send_message = AsyncMock()

    app = create_webapp(settings, repo, bot=fake_bot)
    async with TestClient(TestServer(app)) as client:
        res_index = await client.get("/")
        assert res_index.status == 200
        html = await res_index.text()
        assert "export_processor.js" in html

        res_js = await client.get("/static/export_processor.js")
        assert res_js.status == 200
        assert "TGExportProcessor" in await res_js.text()

        res_health = await client.get("/api/health")
        assert res_health.status == 200
        health_json = await res_health.json()
        assert health_json["ok"] is True
        assert health_json["default_year"] == 2026
        assert health_json["bot_connected"] is True

        # Missing initData -> 401
        zip_bytes = _make_export_zip_bytes(2026)
        form_unauth = aiohttp.FormData()
        form_unauth.add_field("file", zip_bytes, filename="wrapped_2026.zip", content_type="application/zip")
        res_401 = await client.post("/api/upload", data=form_unauth)
        assert res_401.status == 401

        # Valid initData -> 200, report saved, bot notified, temp file cleaned
        init_data = _sign_init_data(token, {"id": 555, "first_name": "Мария"})
        form_ok = aiohttp.FormData()
        form_ok.add_field("initData", init_data)
        form_ok.add_field("year", "2026")
        form_ok.add_field("file", zip_bytes, filename="wrapped_2026.zip", content_type="application/zip")

        res_ok = await client.post("/api/upload", data=form_ok)
        assert res_ok.status == 200
        body = await res_ok.json()
        assert body["ok"] is True
        assert body["year"] == 2026
        assert body["sent_to_chat"] is True
        assert body["summary"]["my_messages"] == 1
        assert body["summary"]["top_chat"] == "Алексей"

        fake_bot.send_message.assert_awaited_once()
        saved = await repo.get_report(555, year=2026)
        assert saved is not None
        assert saved.my_messages == 1
        assert list(settings.temp_dir.iterdir()) == []


async def test_webapp_chunked_upload_and_job_polling(tmp_path: Path) -> None:
    token = "987654:TEST-BOT-TOKEN"
    settings = Settings(bot_token=token, data_dir=tmp_path, default_year=2026)
    settings.ensure_dirs()
    repo = ReportRepository(settings.db_path)
    await repo.init()

    fake_bot = MagicMock()
    fake_bot.send_message = AsyncMock()

    app = create_webapp(settings, repo, bot=fake_bot)
    zip_bytes = _make_export_zip_bytes(2026)
    # Split into 3 chunks
    c_len = max(1, len(zip_bytes) // 3)
    chunks = [zip_bytes[:c_len], zip_bytes[c_len : c_len * 2], zip_bytes[c_len * 2 :]]
    init_data = _sign_init_data(token, {"id": 555, "first_name": "Мария"})

    async with TestClient(TestServer(app)) as client:
        res_init = await client.post(
            "/api/upload/init",
            json={
                "initData": init_data,
                "filename": "telegram_wrapped_2026.zip",
                "total_size": len(zip_bytes),
                "year": 2026,
            },
        )
        assert res_init.status == 200
        init_body = await res_init.json()
        assert init_body["ok"] is True
        upload_id = init_body["upload_id"]
        upload_token = init_body["upload_token"]

        for idx, chunk in enumerate(chunks):
            res_ch = await client.post(
                "/api/upload/chunk",
                data=chunk,
                headers={
                    "Content-Type": "application/octet-stream",
                    "X-Upload-Id": upload_id,
                    "X-Upload-Token": upload_token,
                    "X-Chunk-Index": str(idx),
                },
            )
            assert res_ch.status == 200
            ch_body = await res_ch.json()
            assert ch_body["ok"] is True

        res_fin = await client.post(
            "/api/upload/finish",
            json={"upload_id": upload_id},
            headers={"X-Upload-Token": upload_token},
        )
        body = await res_fin.json()
        if res_fin.status == 202:
            job_id = body["job_id"]
            job_token = body["job_token"]
            for _ in range(30):
                poll = await client.get(
                    f"/api/jobs/{job_id}",
                    headers={"X-Job-Token": job_token},
                )
                body = await poll.json()
                if body.get("status") != "processing":
                    assert poll.status == 200
                    break
        else:
            assert res_fin.status == 200

        assert body["ok"] is True
        assert body["year"] == 2026
        assert body["sent_to_chat"] is True
        assert body["summary"]["my_messages"] == 1
        fake_bot.send_message.assert_awaited_once()
        assert list(settings.temp_dir.iterdir()) == []


async def test_webapp_chunked_upload_auth_and_limits(tmp_path: Path) -> None:
    token = "987654:TEST-BOT-TOKEN"
    settings = Settings(bot_token=token, data_dir=tmp_path, default_year=2026, webapp_max_upload_mb=1)
    settings.ensure_dirs()
    repo = ReportRepository(settings.db_path)
    await repo.init()

    app = create_webapp(settings, repo, bot=MagicMock())
    init_data = _sign_init_data(token, {"id": 555, "first_name": "Мария"})

    async with TestClient(TestServer(app)) as client:
        # Exceeds 1 MB limit at init
        res_big = await client.post(
            "/api/upload/init",
            json={
                "initData": init_data,
                "filename": "big.zip",
                "total_size": 2 * 1024 * 1024,
                "year": 2026,
            },
        )
        assert res_big.status == 413

        res_init = await client.post(
            "/api/upload/init",
            json={
                "initData": init_data,
                "filename": "ok.zip",
                "total_size": 100,
                "year": 2026,
            },
        )
        assert res_init.status == 200
        init_body = await res_init.json()
        upload_id = init_body["upload_id"]
        upload_token = init_body["upload_token"]

        # Bad token -> 401
        res_bad_tok = await client.post(
            "/api/upload/chunk",
            data=b"abc",
            headers={
                "Content-Type": "application/octet-stream",
                "X-Upload-Id": upload_id,
                "X-Upload-Token": "wrong-token",
                "X-Chunk-Index": "0",
            },
        )
        assert res_bad_tok.status == 401

        # Wrong chunk index -> 400
        res_bad_idx = await client.post(
            "/api/upload/chunk",
            data=b"abc",
            headers={
                "Content-Type": "application/octet-stream",
                "X-Upload-Id": upload_id,
                "X-Upload-Token": upload_token,
                "X-Chunk-Index": "2",
            },
        )
        assert res_bad_idx.status == 400


async def test_webapp_api_json_error_middleware(tmp_path: Path) -> None:
    settings = Settings(bot_token="123:TEST", data_dir=tmp_path)
    repo = ReportRepository(settings.db_path)
    await repo.init()

    app = create_webapp(settings, repo, bot=MagicMock())
    async with TestClient(TestServer(app)) as client:
        res = await client.get("/api/nonexistent")
        assert res.status == 404
        assert "application/json" in res.headers.get("Content-Type", "")
        body = await res.json()
        assert body["ok"] is False
        assert "error" in body


async def test_webapp_report_endpoint_cors_and_static_routes(tmp_path: Path) -> None:
    from tg_wrapped.analytics.engine import analyze_stream
    from tg_wrapped.sources.demo import iter_demo_chats

    token = "987654:TEST-BOT-TOKEN"
    settings = Settings(
        bot_token=token,
        data_dir=tmp_path,
        default_year=2026,
        webapp_allowed_origins="https://user.github.io",
    )
    repo = ReportRepository(settings.db_path)
    await repo.init()
    fake_bot = MagicMock()
    fake_bot.send_message = AsyncMock()

    demo_rep = analyze_stream(iter_demo_chats(year=2026, seed=3), target_year=2026).reports[2026]
    init_data = _sign_init_data(token, {"id": 555, "first_name": "Мария"})

    app = create_webapp(settings, repo, bot=fake_bot)
    async with TestClient(TestServer(app)) as client:
        # Root-level relative static routes
        for route in ("/style.css", "/analytics_engine.js", "/canvas_cards.js", "/config.js"):
            r_static = await client.get(route)
            assert r_static.status == 200, f"Expected 200 for {route}"

        # CORS preflight
        preflight = await client.options(
            "/api/report",
            headers={"Origin": "https://user.github.io"},
        )
        assert preflight.status == 204
        assert preflight.headers.get("Access-Control-Allow-Origin") == "https://user.github.io"

        # Unauthorized -> 401
        r_401 = await client.post("/api/report", json={"report": demo_rep.model_dump()})
        assert r_401.status == 401

        # Invalid report schema -> 400
        r_400 = await client.post(
            "/api/report",
            json={"initData": init_data, "report": {"broken": True}},
        )
        assert r_400.status == 400

        # Oversize payload (>512 KB) -> 413
        r_413 = await client.post(
            "/api/report",
            data=b"{" + b" " * (600 * 1024) + b"}",
            headers={"Content-Type": "application/json"},
        )
        assert r_413.status == 413

        # Valid precomputed client report -> 200, saved to SQLite, delivered via bot
        r_ok = await client.post(
            "/api/report",
            json={
                "initData": init_data,
                "active_year": 2026,
                "report": demo_rep.model_dump(),
            },
            headers={"Origin": "https://user.github.io"},
        )
        assert r_ok.status == 200
        assert r_ok.headers.get("Access-Control-Allow-Origin") == "https://user.github.io"
        body = await r_ok.json()
        assert body["ok"] is True
        assert body["sent_to_chat"] is True
        assert body["summary"]["my_messages"] == demo_rep.my_messages

        saved = await repo.get_report(555, year=2026)
        assert saved is not None
        assert saved.source_kind == "webapp_client"
        fake_bot.send_message.assert_awaited_once()


def test_cli_export_pages_bundle(tmp_path: Path) -> None:
    from tg_wrapped.cli import main

    out_dir = tmp_path / "pages"
    rc = main(
        [
            "export-pages",
            "--output",
            str(out_dir),
            "--api-url",
            "https://api.example.com/",
            "--year",
            "2026",
        ]
    )
    assert rc == 0
    for name in (
        "index.html",
        "style.css",
        "export_processor.js",
        "analytics_engine.js",
        "canvas_cards.js",
        "app.js",
        "config.js",
        ".nojekyll",
    ):
        assert (out_dir / name).is_file(), f"Missing {name}"

    html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "/static/" not in html
    assert "./analytics_engine.js" in html
    assert "./canvas_cards.js" in html

    cfg_js = (out_dir / "config.js").read_text(encoding="utf-8")
    assert "https://api.example.com" in cfg_js
