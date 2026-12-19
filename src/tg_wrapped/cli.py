"""Command-line interface for tg-year-wrapped (bot, analyze, demo)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from tg_wrapped.analytics.engine import analyze_stream
from tg_wrapped.config import load_settings
from tg_wrapped.models import MultiYearResult, YearWrappedReport
from tg_wrapped.rendering.cards import render_all_cards
from tg_wrapped.rendering.html_report import render_html_report
from tg_wrapped.sources.demo import iter_demo_chats
from tg_wrapped.sources.telegram_export import (
    ExportValidationError,
    inspect_export_metadata,
    iter_telegram_export,
)


def _write_report_artifacts(report: YearWrappedReport, output_dir: Path) -> list[Path]:
    """Write JSON, HTML, and 5 PNG story cards for a report into output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    json_path = output_dir / f"wrapped_{report.year}.json"
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    written.append(json_path)

    html_path = output_dir / f"wrapped_{report.year}.html"
    html_path.write_text(render_html_report(report), encoding="utf-8")
    written.append(html_path)

    for fname, png_bytes in render_all_cards(report):
        card_path = output_dir / fname
        card_path.write_bytes(png_bytes)
        written.append(card_path)

    return written


def _print_console_summary(report: YearWrappedReport, output_dir: Path) -> None:
    top_chat = report.top_chat_by_me.title if report.top_chat_by_me else "—"
    top_word = f"{report.top_word.word} ({report.top_word.count})" if report.top_word else "—"
    print(f"\n=== Telegram Year Wrapped {report.year} ===")
    print(f"Всего сообщений в чатах: {report.total_messages_all:,}".replace(",", " "))
    print(f"Отправлено тобой:        {report.my_messages:,} ({report.my_share_pct:.1f}%)".replace(",", " "))
    print(f"Активных чатов:          {report.active_chats_total} (личных: {report.personal_chats_count}, групп: {report.group_chats_count})")
    print(f"Чат года #1:             {top_chat}")
    print(f"Слово года #1:           {top_word}")
    print(f"Архетип:                 {report.archetype.title}")
    print(f"Хронотип:                {report.chronotype.title} (пик {report.peak_hour:02d}:00)")
    print(f"Макс. стрик:             {report.max_streak_days} дн.")
    print(f"Файлы сохранены в:       {output_dir.resolve()}\n")


def _cmd_bot() -> int:
    settings = load_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    if not settings.bot_token.strip():
        print(
            "Ошибка: не задан BOT_TOKEN.\n"
            "1. Скопируй .env.example в .env\n"
            "2. Получи токен у @BotFather в Telegram и укажи его в BOT_TOKEN=...\n"
            "3. Повтори запуск: tg-wrapped bot",
            file=sys.stderr,
        )
        return 1

    from tg_wrapped.bot.app import run_bot

    try:
        asyncio.run(run_bot(settings))
    except KeyboardInterrupt:
        print("\nБот остановлен.")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    settings = load_settings()
    path = Path(args.path)
    if not path.exists():
        print(f"Файл не найден: {path}", file=sys.stderr)
        return 1

    try:
        preview = inspect_export_metadata(path, max_uncompressed_bytes=settings.max_uncompressed_bytes)
        eff_owner_id = args.user_id or preview.owner_id
        eff_owner_name = args.user_name or preview.owner_name
        if eff_owner_id is None and eff_owner_name is None and preview.candidate_senders:
            print(
                "Предупреждение: в экспорте не найден personal_information.user_id.\n"
                "Укажите --user-id или --user-name. Найденные отправители:"
            )
            for sid, sname, cnt in preview.candidate_senders:
                print(f"  --user-id {sid}  ({sname}, {cnt} сообщ.)")
            return 1

        chats = iter_telegram_export(
            path,
            owner_id=eff_owner_id,
            owner_name=eff_owner_name,
            max_uncompressed_bytes=settings.max_uncompressed_bytes,
        )
        result: MultiYearResult = analyze_stream(
            chats,
            target_year=args.year,
            max_years=settings.max_years_per_import,
            owner_id=eff_owner_id,
            owner_name=eff_owner_name,
            source_kind="cli_export",
        )
    except ExportValidationError as exc:
        print(f"Ошибка валидации экспорта: {exc}", file=sys.stderr)
        return 1

    if not result.reports:
        print("Сообщения за указанный период не найдены.", file=sys.stderr)
        return 1

    target_year = args.year if args.year in result.reports else max(result.reports)
    report = result.reports[target_year]
    out_dir = Path(args.output)
    _write_report_artifacts(report, out_dir)
    _print_console_summary(report, out_dir)
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    year = args.year
    result = analyze_stream(
        iter_demo_chats(year=year),
        target_year=year,
        max_years=1,
        owner_id="user100001",
        owner_name="Алексей (Демо)",
        source_kind="demo",
    )
    report = result.reports[year]
    out_dir = Path(args.output)
    _write_report_artifacts(report, out_dir)
    _print_console_summary(report, out_dir)
    return 0


def _cmd_webapp(args: argparse.Namespace) -> int:
    settings = load_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    host = args.host or settings.webapp_host
    port = args.port if args.port is not None else settings.webapp_port

    async def _run_standalone() -> None:
        from tg_wrapped.storage.repository import ReportRepository
        from tg_wrapped.webapp.server import start_webapp_runner

        settings.ensure_dirs()
        repo = ReportRepository(settings.db_path)
        await repo.init()
        runner = await start_webapp_runner(settings, repo, bot=None, host=host, port=port)
        print(
            f"Mini App запущен: http://{host}:{port}\n"
            "Открой эту ссылку в браузере, чтобы локально отфильтровать result.json и скачать .zip.\n"
            "Для остановки нажми Ctrl+C."
        )
        try:
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()

    try:
        asyncio.run(_run_standalone())
    except KeyboardInterrupt:
        print("\nСервер Mini App остановлен.")
    return 0


def _cmd_export_pages(args: argparse.Namespace) -> int:
    import json
    import shutil

    settings = load_settings()
    static_dir = Path(__file__).resolve().parent / "webapp" / "static"
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    files_to_copy = [
        "index.html",
        "style.css",
        "export_processor.js",
        "analytics_engine.js",
        "canvas_cards.js",
        "app.js",
    ]
    for fname in files_to_copy:
        src = static_dir / fname
        if not src.is_file():
            print(f"Не найден статический файл: {src}", file=sys.stderr)
            return 1
        shutil.copy2(src, out_dir / fname)

    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    api_url = (args.api_url if args.api_url is not None else (settings.webapp_api_url or "")).strip().rstrip("/")
    default_year = args.year if args.year is not None else settings.default_year
    cfg = {"apiBaseUrl": api_url, "defaultYear": default_year}
    (out_dir / "config.js").write_text(
        f"window.TG_WRAPPED_CONFIG = {json.dumps(cfg, ensure_ascii=False)};\n",
        encoding="utf-8",
    )

    print(f"\nГотовая статика для GitHub / Cloudflare Pages собрана в: {out_dir.resolve()}")
    print(f"  Файлов: {len(files_to_copy)} + .nojekyll + config.js (apiBaseUrl={api_url or '<не задан, автономный режим>'})")
    print("\nКак опубликовать бесплатно (0 ₽, встроенный HTTPS):")
    print("  1. Залей содержимое этой папки в репозиторий GitHub (ветка gh-pages или docs/).")
    print("  2. В Settings -> Pages включи публикацию.")
    print("  3. Пропиши полученный HTTPS URL в WEBAPP_URL=... в .env и перезапусти бота.\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tg-wrapped",
        description="Итоги года в Telegram: Telegram-бот и локальный CLI-анализатор",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("bot", help="Запустить Telegram-бота (вместе с Mini App сервером)")

    p_webapp = sub.add_parser("webapp", help="Запустить Mini App сервер отдельно (для браузера или туннеля)")
    p_webapp.add_argument("--host", default=None, help="Адрес привязки (по умолчанию WEBAPP_HOST / 127.0.0.1)")
    p_webapp.add_argument("--port", type=int, default=None, help="Порт (по умолчанию WEBAPP_PORT / 8088)")

    p_pages = sub.add_parser(
        "export-pages",
        help="Собрать статический бандл Mini App для бесплатного хостинга (GitHub/Cloudflare Pages)",
    )
    p_pages.add_argument("--output", default="gh-pages", help="Папка для сборки статики")
    p_pages.add_argument(
        "--api-url",
        default=None,
        help="HTTPS-адрес лёгкого API-бэкенда для приёма готового JSON-отчёта (POST /api/report)",
    )
    p_pages.add_argument("--year", type=int, default=None, help="Год по умолчанию в UI")

    p_analyze = sub.add_parser("analyze", help="Локально проанализировать result.json или .zip")
    p_analyze.add_argument("path", help="Путь к файлу result.json или .zip")
    p_analyze.add_argument("--year", type=int, default=None, help="Год для отчёта (по умолчанию последний в файле)")
    p_analyze.add_argument("--user-id", default=None, help="ID владельца (например, user12345)")
    p_analyze.add_argument("--user-name", default=None, help="Имя владельца в экспорте")
    p_analyze.add_argument("--output", default="output", help="Папка для сохранения карточек, HTML и JSON")

    p_demo = sub.add_parser("demo", help="Сгенерировать демонстрационные итоги года")
    p_demo.add_argument("--year", type=int, default=2026, help="Год для демо-отчёта")
    p_demo.add_argument("--output", default="sample_output", help="Папка для демо-артефактов")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "bot":
        return _cmd_bot()
    if args.command == "webapp":
        return _cmd_webapp(args)
    if args.command == "export-pages":
        return _cmd_export_pages(args)
    if args.command == "analyze":
        return _cmd_analyze(args)
    if args.command == "demo":
        return _cmd_demo(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
