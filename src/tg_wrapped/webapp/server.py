"""Embedded aiohttp server for the Telegram Mini App export shrinker & uploader."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import secrets
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aiohttp import web
from aiogram import Bot
from pydantic import ValidationError

from tg_wrapped.analytics.engine import analyze_stream
from tg_wrapped.bot.keyboards import slide_keyboard
from tg_wrapped.config import Settings
from tg_wrapped.models import MultiYearResult, YearWrappedReport
from tg_wrapped.rendering.text_slides import render_slide
from tg_wrapped.sources.telegram_export import (
    ExportValidationError,
    inspect_export_metadata,
    iter_telegram_export,
)
from tg_wrapped.storage.repository import ReportRepository
from tg_wrapped.webapp.auth import WebAppAuthError, WebAppUser, validate_init_data

logger = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).resolve().parent / "static"
_ALLOWED_STATIC: dict[str, str] = {
    "export_processor.js": "application/javascript; charset=utf-8",
    "analytics_engine.js": "application/javascript; charset=utf-8",
    "canvas_cards.js": "application/javascript; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8",
    "style.css": "text/css; charset=utf-8",
}

_MAX_REPORT_BODY_BYTES = 512 * 1024  # 512 KB cap for precomputed JSON report payloads

_DEFAULT_CHUNK_SIZE = 400 * 1024  # 400 KB — safe for SSH tunnels and strict reverse proxies
_SESSION_TTL_SECONDS = 15 * 60    # 15 minutes
_SYNC_WAIT_SECONDS = 2.0          # Return 202 promptly if analysis takes longer


@dataclass(slots=True)
class _PendingUpload:
    upload_id: str
    token: str
    tg_user: WebAppUser
    temp_path: Path
    target_year: int | None
    owner_id_override: str | None
    owner_name_override: str | None
    total_size: int
    next_chunk_index: int = 0
    received_bytes: int = 0
    created_at: float = field(default_factory=time.monotonic)


@dataclass(slots=True)
class _AnalysisJob:
    job_id: str
    token: str
    task: asyncio.Task[tuple[int, dict[str, Any]]]
    created_at: float = field(default_factory=time.monotonic)


_SETTINGS_KEY = web.AppKey("settings", Settings)
_REPO_KEY = web.AppKey("repo", ReportRepository)
_BOT_KEY = web.AppKey("bot", Bot | None)
_UPLOADS_KEY = web.AppKey("pending_uploads", dict[str, _PendingUpload])
_JOBS_KEY = web.AppKey("analysis_jobs", dict[str, _AnalysisJob])


def _run_export_analysis(
    file_path: Path,
    owner_id: str | None,
    owner_name: str | None,
    target_year: int | None,
    settings: Settings,
) -> MultiYearResult:
    chats = iter_telegram_export(
        file_path,
        owner_id=owner_id,
        owner_name=owner_name,
        max_uncompressed_bytes=settings.max_uncompressed_bytes,
    )
    return analyze_stream(
        chats,
        target_year=target_year,
        max_years=settings.max_years_per_import,
        owner_id=owner_id,
        owner_name=owner_name,
        source_kind="webapp",
    )


def _parse_target_year(raw_year: Any) -> int | None:
    if raw_year in (None, ""):
        return None
    try:
        parsed_y = int(str(raw_year).strip())
        if 2013 <= parsed_y <= 2100:
            return parsed_y
    except ValueError:
        pass
    return None


def _cleanup_expired(app: web.Application) -> None:
    now = time.monotonic()
    uploads = app[_UPLOADS_KEY]
    expired_uploads = [
        uid for uid, item in uploads.items() if (now - item.created_at) > _SESSION_TTL_SECONDS
    ]
    for uid in expired_uploads:
        item = uploads.pop(uid, None)
        if item is not None:
            item.temp_path.unlink(missing_ok=True)

    jobs = app[_JOBS_KEY]
    expired_jobs = [
        jid
        for jid, job in jobs.items()
        if (now - job.created_at) > _SESSION_TTL_SECONDS and job.task.done()
    ]
    for jid in expired_jobs:
        jobs.pop(jid, None)


async def _on_app_cleanup(app: web.Application) -> None:
    uploads = app[_UPLOADS_KEY]
    for item in list(uploads.values()):
        item.temp_path.unlink(missing_ok=True)
    uploads.clear()

    jobs = app[_JOBS_KEY]
    for job in list(jobs.values()):
        if not job.task.done():
            job.task.cancel()
    jobs.clear()


def _resolve_cors_origin(request: web.Request, allowed_raw: str) -> str | None:
    allowed = [o.strip() for o in allowed_raw.split(",") if o.strip()]
    if not allowed:
        return None
    if "*" in allowed:
        return "*"
    req_origin = request.headers.get("Origin", "").strip()
    if req_origin and req_origin in allowed:
        return req_origin
    return None


@web.middleware
async def _cors_middleware(
    request: web.Request,
    handler: web.StreamRequestHandler,
) -> web.StreamResponse:
    if not request.path.startswith("/api/"):
        return await handler(request)
    settings = request.app[_SETTINGS_KEY]
    origin = _resolve_cors_origin(request, settings.webapp_allowed_origins)

    if request.method == "OPTIONS":
        resp = web.Response(status=204)
    else:
        resp = await handler(request)

    if origin:
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        resp.headers["Access-Control-Allow-Headers"] = (
            "Content-Type, Accept, X-Upload-Id, X-Upload-Token, X-Chunk-Index, "
            "X-Job-Token, X-Pinggy-No-Screen, ngrok-skip-browser-warning"
        )
        resp.headers["Access-Control-Max-Age"] = "86400"
    return resp


@web.middleware
async def _json_error_middleware(
    request: web.Request,
    handler: web.StreamRequestHandler,
) -> web.StreamResponse:
    if not request.path.startswith("/api/"):
        return await handler(request)
    try:
        return await handler(request)
    except web.HTTPException as exc:
        msg = exc.reason or f"HTTP {exc.status}"
        if exc.text and exc.text.strip() and not exc.text.lstrip().startswith("<"):
            msg = exc.text.strip()
        return web.json_response({"ok": False, "error": msg}, status=exc.status)
    except Exception:
        logger.exception("Unhandled error in Mini App API route %s", request.path)
        return web.json_response(
            {"ok": False, "error": "Внутренняя ошибка сервера при обработке запроса."},
            status=500,
        )


async def _process_uploaded_file_job(
    *,
    temp_path: Path,
    tg_user: WebAppUser,
    target_year: int | None,
    owner_id_override: str | None,
    owner_name_override: str | None,
    settings: Settings,
    repo: ReportRepository,
    bot: Bot | None,
) -> tuple[int, dict[str, Any]]:
    """Run export inspection, analytics, persistence, and Telegram delivery; always delete temp file."""
    try:
        try:
            preview = await asyncio.to_thread(
                inspect_export_metadata,
                temp_path,
                settings.max_uncompressed_bytes,
            )
        except ExportValidationError as exc:
            return 400, {"ok": False, "error": str(exc)}

        eff_owner_id = owner_id_override or preview.owner_id
        eff_owner_name = owner_name_override or preview.owner_name
        auto_tried_tg_user = False

        if eff_owner_id is None and preview.candidate_senders:
            eff_owner_id = f"user{tg_user.id}"
            eff_owner_name = eff_owner_name or tg_user.full_name
            auto_tried_tg_user = True

        try:
            result = await asyncio.to_thread(
                _run_export_analysis,
                temp_path,
                eff_owner_id,
                eff_owner_name,
                target_year,
                settings,
            )
        except ExportValidationError as exc:
            return 400, {"ok": False, "error": str(exc)}

        if auto_tried_tg_user and preview.candidate_senders:
            has_owner_msgs = any(r.my_messages > 0 for r in result.reports.values())
            if not has_owner_msgs:
                return 200, {
                    "ok": False,
                    "need_owner": True,
                    "candidates": [
                        {"id": sid, "name": sname, "count": cnt}
                        for sid, sname, cnt in preview.candidate_senders
                    ],
                }

        if not result.reports:
            return 400, {
                "ok": False,
                "error": "В файле не найдено сообщений в личных или групповых чатах за выбранный год.",
            }

        active_year = await repo.save_multi_year(tg_user.id, result)
        assert active_year is not None
        if target_year is not None and target_year in result.reports:
            active_year = target_year
            await repo.set_active_year(tg_user.id, active_year)

        report = result.reports[active_year]
        years = await repo.list_years(tg_user.id)

        sent_to_chat = False
        if bot is not None:
            try:
                await bot.send_message(
                    chat_id=tg_user.id,
                    text=render_slide(report, 0),
                    reply_markup=slide_keyboard(report, 0, years),
                )
                sent_to_chat = True
            except Exception as exc:
                logger.warning("Failed to deliver Mini App report to user %s: %s", tg_user.id, exc)

        return 200, {
            "ok": True,
            "status": "done",
            "year": report.year,
            "sent_to_chat": sent_to_chat,
            "summary": {
                "my_messages": report.my_messages,
                "total_messages_all": report.total_messages_all,
                "active_chats": report.active_chats_total,
                "top_chat": report.top_chat_by_me.title if report.top_chat_by_me else None,
                "top_word": report.top_word.word if report.top_word else None,
                "archetype": report.archetype.title,
                "max_streak_days": report.max_streak_days,
            },
        }
    except Exception:
        logger.exception("Failed processing Mini App export for user %s", tg_user.id)
        return 500, {
            "ok": False,
            "error": "Не удалось проанализировать архив. Попробуй скачать .zip и отправить его в чат бота.",
        }
    finally:
        temp_path.unlink(missing_ok=True)


async def _handle_index(_request: web.Request) -> web.Response:
    index_path = _STATIC_DIR / "index.html"
    return web.FileResponse(
        path=index_path,
        headers={"Cache-Control": "no-store"},
    )


async def _handle_static(request: web.Request) -> web.Response:
    name = request.match_info.get("name", "")
    content_type = _ALLOWED_STATIC.get(name)
    if content_type is None:
        return web.Response(status=404, text="Not found")
    file_path = _STATIC_DIR / name
    if not file_path.is_file():
        return web.Response(status=404, text="Not found")
    return web.FileResponse(
        path=file_path,
        headers={
            "Content-Type": content_type,
            "Cache-Control": "no-store",
        },
    )


async def _handle_health(request: web.Request) -> web.Response:
    settings = request.app[_SETTINGS_KEY]
    bot = request.app[_BOT_KEY]
    return web.json_response(
        {
            "ok": True,
            "default_year": settings.default_year,
            "bot_connected": bot is not None,
            "chunk_size": _DEFAULT_CHUNK_SIZE,
        }
    )


async def _handle_upload_init(request: web.Request) -> web.Response:
    _cleanup_expired(request.app)
    settings = request.app[_SETTINGS_KEY]
    bot = request.app[_BOT_KEY]

    if bot is None and not settings.bot_token.strip():
        return web.json_response(
            {"ok": False, "error": "Сервер запущен в автономном режиме без BOT_TOKEN."},
            status=503,
        )

    try:
        payload = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Ожидался корректный JSON-запрос."}, status=400)

    if not isinstance(payload, dict):
        return web.json_response({"ok": False, "error": "Неверный формат запроса."}, status=400)

    init_data = str(payload.get("initData") or "").strip()
    try:
        tg_user = validate_init_data(init_data, settings.bot_token)
    except WebAppAuthError as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=401)

    filename = str(payload.get("filename") or "result.zip").lower()
    if not (filename.endswith(".zip") or filename.endswith(".json")):
        return web.json_response(
            {"ok": False, "error": "Поддерживаются только файлы .zip и .json."},
            status=400,
        )

    try:
        total_size = int(payload.get("total_size") or 0)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "error": "Некорректный размер файла."}, status=400)

    if total_size <= 0:
        return web.json_response({"ok": False, "error": "Пустой файл экспорта."}, status=400)

    if total_size > settings.webapp_max_upload_bytes:
        return web.json_response(
            {"ok": False, "error": f"Файл превышает лимит {settings.webapp_max_upload_mb} МБ."},
            status=413,
        )

    settings.ensure_dirs()
    suffix = ".zip" if filename.endswith(".zip") else ".json"
    upload_id = secrets.token_urlsafe(18)
    upload_token = secrets.token_urlsafe(24)
    temp_path = settings.temp_dir / f"chunked_{uuid.uuid4().hex}{suffix}"
    temp_path.touch()

    raw_owner_id = str(payload.get("owner_id") or "").strip() or None
    raw_owner_name = str(payload.get("owner_name") or "").strip() or None

    request.app[_UPLOADS_KEY][upload_id] = _PendingUpload(
        upload_id=upload_id,
        token=upload_token,
        tg_user=tg_user,
        temp_path=temp_path,
        target_year=_parse_target_year(payload.get("year")),
        owner_id_override=raw_owner_id,
        owner_name_override=raw_owner_name,
        total_size=total_size,
    )

    return web.json_response(
        {
            "ok": True,
            "upload_id": upload_id,
            "upload_token": upload_token,
            "chunk_size": _DEFAULT_CHUNK_SIZE,
        }
    )


async def _handle_upload_chunk(request: web.Request) -> web.Response:
    _cleanup_expired(request.app)
    settings = request.app[_SETTINGS_KEY]
    uploads = request.app[_UPLOADS_KEY]

    upload_id = (request.headers.get("X-Upload-Id") or "").strip()
    token = (request.headers.get("X-Upload-Token") or "").strip()
    raw_index = (request.headers.get("X-Chunk-Index") or "").strip()

    item = uploads.get(upload_id)
    if item is None or not token or not hmac.compare_digest(item.token, token):
        return web.json_response(
            {"ok": False, "error": "Сессия загрузки не найдена или неверный токен."},
            status=401,
        )

    try:
        chunk_index = int(raw_index)
    except ValueError:
        return web.json_response({"ok": False, "error": "Некорректный индекс чанка."}, status=400)

    if chunk_index != item.next_chunk_index:
        return web.json_response(
            {
                "ok": False,
                "error": f"Ожидался чанк {item.next_chunk_index}, получен {chunk_index}.",
            },
            status=400,
        )

    data = await request.read()
    if not data:
        return web.json_response({"ok": False, "error": "Получен пустой чанк."}, status=400)

    if item.received_bytes + len(data) > settings.webapp_max_upload_bytes:
        uploads.pop(upload_id, None)
        item.temp_path.unlink(missing_ok=True)
        return web.json_response(
            {"ok": False, "error": f"Файл превышает лимит {settings.webapp_max_upload_mb} МБ."},
            status=413,
        )

    with item.temp_path.open("ab") as fh:
        fh.write(data)

    item.received_bytes += len(data)
    item.next_chunk_index += 1
    item.created_at = time.monotonic()

    return web.json_response({"ok": True, "received_bytes": item.received_bytes})


async def _handle_upload_finish(request: web.Request) -> web.Response:
    _cleanup_expired(request.app)
    settings = request.app[_SETTINGS_KEY]
    repo = request.app[_REPO_KEY]
    bot = request.app[_BOT_KEY]
    uploads = request.app[_UPLOADS_KEY]
    jobs = request.app[_JOBS_KEY]

    token = (request.headers.get("X-Upload-Token") or "").strip()
    try:
        payload = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Ожидался корректный JSON-запрос."}, status=400)

    if not isinstance(payload, dict):
        return web.json_response({"ok": False, "error": "Неверный формат запроса."}, status=400)

    upload_id = str(payload.get("upload_id") or "").strip()
    item = uploads.get(upload_id)
    if item is None or not token or not hmac.compare_digest(item.token, token):
        return web.json_response(
            {"ok": False, "error": "Сессия загрузки не найдена или неверный токен."},
            status=401,
        )

    uploads.pop(upload_id, None)
    if item.received_bytes <= 0:
        item.temp_path.unlink(missing_ok=True)
        return web.json_response({"ok": False, "error": "Архив не содержит данных."}, status=400)

    task = asyncio.create_task(
        _process_uploaded_file_job(
            temp_path=item.temp_path,
            tg_user=item.tg_user,
            target_year=item.target_year,
            owner_id_override=item.owner_id_override,
            owner_name_override=item.owner_name_override,
            settings=settings,
            repo=repo,
            bot=bot,
        )
    )

    try:
        status_code, body = await asyncio.wait_for(
            asyncio.shield(task),
            timeout=_SYNC_WAIT_SECONDS,
        )
        return web.json_response(body, status=status_code)
    except asyncio.TimeoutError:
        job_id = secrets.token_urlsafe(18)
        job_token = secrets.token_urlsafe(24)
        jobs[job_id] = _AnalysisJob(job_id=job_id, token=job_token, task=task)
        return web.json_response(
            {
                "ok": True,
                "status": "processing",
                "job_id": job_id,
                "job_token": job_token,
            },
            status=202,
        )


async def _handle_job_status(request: web.Request) -> web.Response:
    _cleanup_expired(request.app)
    jobs = request.app[_JOBS_KEY]
    job_id = (request.match_info.get("job_id") or "").strip()
    token = (request.headers.get("X-Job-Token") or "").strip()

    job = jobs.get(job_id)
    if job is None or not token or not hmac.compare_digest(job.token, token):
        return web.json_response(
            {"ok": False, "error": "Задача не найдена или неверный токен."},
            status=401,
        )

    if not job.task.done():
        return web.json_response({"ok": True, "status": "processing"})

    jobs.pop(job_id, None)
    status_code, body = job.task.result()
    return web.json_response(body, status=status_code)


async def _handle_upload(request: web.Request) -> web.Response:
    """Legacy single-request multipart upload endpoint (kept for compatibility)."""
    settings = request.app[_SETTINGS_KEY]
    repo = request.app[_REPO_KEY]
    bot = request.app[_BOT_KEY]

    if bot is None and not settings.bot_token.strip():
        return web.json_response(
            {"ok": False, "error": "Сервер запущен в автономном режиме без BOT_TOKEN."},
            status=503,
        )

    init_data = ""
    raw_year = ""
    owner_id_override: str | None = None
    owner_name_override: str | None = None
    temp_path: Path | None = None
    file_received = False

    settings.ensure_dirs()
    max_bytes = settings.webapp_max_upload_bytes
    handed_off = False

    try:
        reader = await request.multipart()
        while True:
            part = await reader.next()
            if part is None:
                break
            field_name = part.name or ""
            if field_name == "initData":
                init_data = (await part.text()).strip()
            elif field_name == "year":
                raw_year = (await part.text()).strip()
            elif field_name == "owner_id":
                val = (await part.text()).strip()
                owner_id_override = val or None
            elif field_name == "owner_name":
                val = (await part.text()).strip()
                owner_name_override = val or None
            elif field_name == "file":
                filename = (part.filename or "result.zip").lower()
                if not (filename.endswith(".zip") or filename.endswith(".json")):
                    return web.json_response(
                        {"ok": False, "error": "Поддерживаются только файлы .zip и .json."},
                        status=400,
                    )
                suffix = ".zip" if filename.endswith(".zip") else ".json"
                temp_path = settings.temp_dir / f"webapp_{uuid.uuid4().hex}{suffix}"
                written = 0
                with temp_path.open("wb") as fh:
                    while True:
                        chunk = await part.read_chunk(65536)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > max_bytes:
                            return web.json_response(
                                {
                                    "ok": False,
                                    "error": f"Файл превышает лимит {settings.webapp_max_upload_mb} МБ.",
                                },
                                status=413,
                            )
                        fh.write(chunk)
                file_received = written > 0

        try:
            tg_user = validate_init_data(init_data, settings.bot_token)
        except WebAppAuthError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=401)

        if not file_received or temp_path is None:
            return web.json_response(
                {"ok": False, "error": "Не получен файл экспорта."},
                status=400,
            )

        handed_off = True
        status_code, body = await _process_uploaded_file_job(
            temp_path=temp_path,
            tg_user=tg_user,
            target_year=_parse_target_year(raw_year),
            owner_id_override=owner_id_override,
            owner_name_override=owner_name_override,
            settings=settings,
            repo=repo,
            bot=bot,
        )
        return web.json_response(body, status=status_code)
    finally:
        if temp_path is not None and not handed_off:
            temp_path.unlink(missing_ok=True)


async def _handle_config_js(request: web.Request) -> web.Response:
    settings = request.app[_SETTINGS_KEY]
    cfg = {
        "apiBaseUrl": settings.webapp_api_url or "",
        "defaultYear": settings.default_year,
    }
    js = f"window.TG_WRAPPED_CONFIG = {json.dumps(cfg, ensure_ascii=False)};\n"
    return web.Response(
        text=js,
        headers={
            "Content-Type": "application/javascript; charset=utf-8",
            "Cache-Control": "no-store",
        },
    )


async def _handle_report(request: web.Request) -> web.Response:
    """Accept a lightweight precomputed YearWrappedReport JSON computed on the client (~20 KB)."""
    settings = request.app[_SETTINGS_KEY]
    repo = request.app[_REPO_KEY]
    bot = request.app[_BOT_KEY]

    if bot is None and not settings.bot_token.strip():
        return web.json_response(
            {"ok": False, "error": "Сервер запущен в автономном режиме без BOT_TOKEN."},
            status=503,
        )

    chunks: list[bytes] = []
    total_read = 0
    while True:
        chunk = await request.content.read(65536)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > _MAX_REPORT_BODY_BYTES:
            return web.json_response(
                {"ok": False, "error": "Размер JSON-отчёта превышает допустимый лимит (512 КБ)."},
                status=413,
            )
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)

    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except Exception:
        return web.json_response({"ok": False, "error": "Некорректный JSON-отчёт."}, status=400)

    if not isinstance(payload, dict):
        return web.json_response({"ok": False, "error": "Ожидался JSON-объект."}, status=400)

    init_data = str(payload.get("initData") or "").strip()
    try:
        tg_user = validate_init_data(init_data, settings.bot_token)
    except WebAppAuthError as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=401)

    parsed_reports: dict[int, YearWrappedReport] = {}
    raw_reports_map = payload.get("reports")
    if isinstance(raw_reports_map, dict) and raw_reports_map:
        items = list(raw_reports_map.items())[: settings.max_years_per_import]
        for y_key, raw_rep in items:
            try:
                rep = YearWrappedReport.model_validate(raw_rep)
                rep.source_kind = "webapp_client"
                y_int = int(y_key)
                if 2013 <= y_int <= 2100:
                    parsed_reports[y_int] = rep
            except (ValidationError, ValueError, TypeError) as exc:
                return web.json_response(
                    {"ok": False, "error": f"Некорректная структура отчёта за {y_key}: {exc}"},
                    status=400,
                )

    raw_single = payload.get("report")
    if raw_single is not None and not parsed_reports:
        try:
            rep = YearWrappedReport.model_validate(raw_single)
            rep.source_kind = "webapp_client"
            parsed_reports[rep.year] = rep
        except ValidationError as exc:
            return web.json_response(
                {"ok": False, "error": f"Некорректная структура отчёта: {exc}"},
                status=400,
            )

    if not parsed_reports:
        return web.json_response(
            {"ok": False, "error": "В запросе отсутствует корректный отчёт."},
            status=400,
        )

    avail_years: dict[int, int] = {}
    raw_avail = payload.get("available_years")
    if isinstance(raw_avail, dict):
        for k, v in raw_avail.items():
            try:
                avail_years[int(k)] = int(v)
            except (ValueError, TypeError):
                pass
    if not avail_years:
        avail_years = {y: r.total_messages_all for y, r in parsed_reports.items()}

    multi = MultiYearResult(
        reports=parsed_reports,
        available_years=avail_years,
        owner_id=f"user{tg_user.id}",
        owner_name=tg_user.full_name,
        source_kind="webapp_client",
    )
    active_year = await repo.save_multi_year(tg_user.id, multi)
    assert active_year is not None

    req_active = _parse_target_year(payload.get("active_year"))
    if req_active is not None and req_active in parsed_reports:
        active_year = req_active
        await repo.set_active_year(tg_user.id, active_year)

    report = parsed_reports[active_year]
    years = await repo.list_years(tg_user.id)

    sent_to_chat = False
    if bot is not None:
        try:
            await bot.send_message(
                chat_id=tg_user.id,
                text=render_slide(report, 0),
                reply_markup=slide_keyboard(report, 0, years),
            )
            sent_to_chat = True
        except Exception as exc:
            logger.warning("Failed to deliver client report to user %s: %s", tg_user.id, exc)

    return web.json_response(
        {
            "ok": True,
            "year": report.year,
            "sent_to_chat": sent_to_chat,
            "summary": {
                "my_messages": report.my_messages,
                "total_messages_all": report.total_messages_all,
                "active_chats": report.active_chats_total,
                "top_chat": report.top_chat_by_me.title if report.top_chat_by_me else None,
                "top_word": report.top_word.word if report.top_word else None,
                "archetype": report.archetype.title,
                "max_streak_days": report.max_streak_days,
            },
        }
    )


def create_webapp(
    settings: Settings,
    repo: ReportRepository,
    bot: Bot | None = None,
) -> web.Application:
    """Create the aiohttp Application serving the Mini App and upload API."""
    max_body = max(settings.webapp_max_upload_mb, 30) * 1024 * 1024
    app = web.Application(
        client_max_size=max_body,
        middlewares=[_cors_middleware, _json_error_middleware],
    )
    app[_SETTINGS_KEY] = settings
    app[_REPO_KEY] = repo
    app[_BOT_KEY] = bot
    app[_UPLOADS_KEY] = {}
    app[_JOBS_KEY] = {}
    app.on_cleanup.append(_on_app_cleanup)

    app.router.add_get("/", _handle_index)
    app.router.add_get("/app", _handle_index)
    app.router.add_get("/config.js", _handle_config_js)
    app.router.add_get("/static/config.js", _handle_config_js)
    app.router.add_get("/static/{name}", _handle_static)
    app.router.add_get("/api/health", _handle_health)
    app.router.add_post("/api/report", _handle_report)
    app.router.add_post("/api/upload", _handle_upload)
    app.router.add_post("/api/upload/init", _handle_upload_init)
    app.router.add_post("/api/upload/chunk", _handle_upload_chunk)
    app.router.add_post("/api/upload/finish", _handle_upload_finish)
    app.router.add_get("/api/jobs/{job_id}", _handle_job_status)
    # Whitelisted root-level static files so relative paths (./style.css, ./app.js) work everywhere
    app.router.add_get("/{name}", _handle_static)
    return app


async def start_webapp_runner(
    settings: Settings,
    repo: ReportRepository,
    bot: Bot | None = None,
    *,
    host: str | None = None,
    port: int | None = None,
) -> web.AppRunner:
    """Start the aiohttp Mini App server and return its AppRunner for graceful shutdown."""
    app = create_webapp(settings, repo, bot=bot)
    runner = web.AppRunner(app)
    await runner.setup()
    bind_host = host or settings.webapp_host
    bind_port = port if port is not None else settings.webapp_port
    site = web.TCPSite(runner, bind_host, bind_port)
    await site.start()
    logger.info("Mini App server listening on http://%s:%s", bind_host, bind_port)
    return runner
