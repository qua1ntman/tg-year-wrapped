"""Smoke tests for bot dispatcher, keyboards, and handlers."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from aiogram.types import CallbackQuery, User

from tg_wrapped.bot.app import create_dispatcher
from tg_wrapped.bot.handlers.upload import cb_demo
from tg_wrapped.config import Settings
from tg_wrapped.storage.repository import ReportRepository


def test_create_dispatcher_registers_all_routers(tmp_path: Path) -> None:
    settings = Settings(bot_token="123456:TEST", data_dir=tmp_path)
    repo = ReportRepository(tmp_path / "bot.db")
    dp = create_dispatcher(settings, repo)
    router_names = [r.name for r in dp.sub_routers]
    assert router_names == ["start", "upload", "report", "mtproto", "donate"]


async def test_demo_callback_generates_and_saves_report(tmp_path: Path) -> None:
    settings = Settings(bot_token="123456:TEST", data_dir=tmp_path, default_year=2026)
    repo = ReportRepository(tmp_path / "demo.db")
    await repo.init()

    status_msg = MagicMock()
    status_msg.edit_text = AsyncMock()

    callback = MagicMock(spec=CallbackQuery)
    callback.from_user = MagicMock(spec=User)
    callback.from_user.id = 777
    callback.answer = AsyncMock()
    callback.message = MagicMock()
    callback.message.answer = AsyncMock(return_value=status_msg)

    await cb_demo(callback, settings, repo)

    callback.answer.assert_awaited_once()
    status_msg.edit_text.assert_awaited_once()
    saved = await repo.get_report(777, year=2026)
    assert saved is not None
    assert saved.my_messages > 1000


def test_webapp_reply_and_browser_url_keyboards() -> None:
    from tg_wrapped.bot.keyboards import main_menu_keyboard, webapp_reply_keyboard

    url = "https://qua1ntman.github.io/tg-year-wrapped/"
    kb = main_menu_keyboard(mtproto_enabled=False, has_report=False, webapp_url=url)
    all_buttons = [btn for row in kb.inline_keyboard for btn in row]
    assert all(btn.web_app is None for btn in all_buttons)
    assert all(btn.url is None for btn in all_buttons)
    assert any(btn.callback_data == "act:donate" for btn in all_buttons)

    kb_no_donate = main_menu_keyboard(
        mtproto_enabled=False,
        has_report=False,
        webapp_url=url,
        donate_enabled=False,
    )
    all_no_donate = [btn for row in kb_no_donate.inline_keyboard for btn in row]
    assert all(btn.callback_data != "act:donate" for btn in all_no_donate)

    rkb = webapp_reply_keyboard(url)
    assert rkb is not None
    assert rkb.keyboard[0][0].web_app is not None
    assert rkb.keyboard[0][0].web_app.url == url
    assert webapp_reply_keyboard("http://127.0.0.1:8088") is None


def test_donate_keyboard_variants() -> None:
    from tg_wrapped.bot.keyboards import donate_keyboard

    kb = donate_keyboard(stars_enabled=True, donate_url="https://boosty.to/example")
    buttons = [btn for row in kb.inline_keyboard for btn in row]
    cb_data = [btn.callback_data for btn in buttons if btn.callback_data]
    assert "don:xtr:25" in cb_data
    assert "don:xtr:50" in cb_data
    assert "don:xtr:150" in cb_data
    assert "don:xtr:500" in cb_data
    assert "act:home" in cb_data
    assert any(btn.url == "https://boosty.to/example" for btn in buttons)

    kb_http = donate_keyboard(stars_enabled=False, donate_url="http://insecure.example")
    buttons_http = [btn for row in kb_http.inline_keyboard for btn in row]
    assert all(btn.url is None for btn in buttons_http)
    assert [btn.callback_data for btn in buttons_http] == ["act:home"]


async def test_donate_stars_invoice_and_payment_flow(tmp_path: Path) -> None:
    from aiogram.types import LabeledPrice, Message, PreCheckoutQuery, SuccessfulPayment

    from tg_wrapped.bot.handlers.donate import (
        cb_donate,
        cb_donate_stars,
        on_pre_checkout,
        on_successful_payment,
    )

    settings = Settings(
        bot_token="123456:TEST",
        data_dir=tmp_path,
        donate_stars_enabled=True,
        donate_url="https://boosty.to/example",
    )
    repo = ReportRepository(tmp_path / "donate.db")
    await repo.init()

    cb = MagicMock(spec=CallbackQuery)
    cb.from_user = MagicMock(spec=User)
    cb.from_user.id = 900
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.answer_invoice = AsyncMock()

    await cb_donate(cb, settings, repo)
    cb.answer.assert_awaited_once()
    cb.message.answer.assert_awaited_once()
    sent_markup = cb.message.answer.await_args.kwargs["reply_markup"]
    sent_btns = [btn for row in sent_markup.inline_keyboard for btn in row]
    assert any(btn.callback_data == "don:xtr:50" for btn in sent_btns)
    assert any(btn.url == "https://boosty.to/example" for btn in sent_btns)

    cb.answer.reset_mock()
    cb.data = "don:xtr:50"
    await cb_donate_stars(cb, settings)
    cb.answer.assert_awaited_once()
    cb.message.answer_invoice.assert_awaited_once()
    inv_kwargs = cb.message.answer_invoice.await_args.kwargs
    assert inv_kwargs["currency"] == "XTR"
    assert inv_kwargs["provider_token"] == ""
    assert inv_kwargs["payload"] == "donate_xtr:50"
    assert inv_kwargs["prices"] == [LabeledPrice(label="Поддержка проекта (50 ⭐)", amount=50)]

    pcq_ok = MagicMock(spec=PreCheckoutQuery)
    pcq_ok.invoice_payload = "donate_xtr:50"
    pcq_ok.answer = AsyncMock()
    await on_pre_checkout(pcq_ok)
    pcq_ok.answer.assert_awaited_once_with(ok=True)

    pcq_bad = MagicMock(spec=PreCheckoutQuery)
    pcq_bad.invoice_payload = "other:10"
    pcq_bad.answer = AsyncMock()
    await on_pre_checkout(pcq_bad)
    pcq_bad.answer.assert_awaited_once_with(ok=False, error_message="Неизвестный тип платежа.")

    pay_msg = MagicMock(spec=Message)
    pay_msg.from_user = MagicMock(spec=User)
    pay_msg.from_user.id = 900
    pay_msg.successful_payment = MagicMock(spec=SuccessfulPayment)
    pay_msg.successful_payment.total_amount = 50
    pay_msg.successful_payment.currency = "XTR"
    pay_msg.successful_payment.telegram_payment_charge_id = "tg_charge_123"
    pay_msg.successful_payment.invoice_payload = "donate_xtr:50"
    pay_msg.answer = AsyncMock()

    await on_successful_payment(pay_msg, repo)
    pay_msg.answer.assert_awaited_once()
    assert await repo.get_user_donations_total(900) == 50


async def test_configure_bot_menu_and_description_resets_menu_and_sets_commands(tmp_path: Path) -> None:
    from aiogram.types import MenuButtonCommands

    from tg_wrapped.bot.app import configure_bot_menu_and_description

    settings = Settings(
        bot_token="123456:TEST",
        data_dir=tmp_path,
        webapp_url="https://qua1ntman.github.io/tg-year-wrapped/",
    )
    bot = MagicMock()
    bot.set_my_commands = AsyncMock()
    bot.set_chat_menu_button = AsyncMock()
    bot.set_my_description = AsyncMock()

    await configure_bot_menu_and_description(bot, settings)

    bot.set_chat_menu_button.assert_awaited_once_with(menu_button=MenuButtonCommands())
    bot.set_my_commands.assert_awaited_once()
    cmds = [c.command for c in bot.set_my_commands.await_args.args[0]]
    for expected in ("start", "demo", "report", "export_help", "donate", "privacy", "delete_data"):
        assert expected in cmds
    assert "logout" not in cmds

    bot.set_my_description.assert_awaited_once()
    desc = bot.set_my_description.await_args.kwargs["description"]
    assert "Доступные команды:" in desc
    assert "/start" in desc
    assert "/demo" in desc
    assert "/donate" in desc
    assert len(desc) <= 512


async def test_cmd_start_shows_commands_list(tmp_path: Path) -> None:
    from aiogram.types import Message

    from tg_wrapped.bot.handlers.start import cmd_start

    settings = Settings(
        bot_token="123456:TEST",
        data_dir=tmp_path,
        webapp_url="https://qua1ntman.github.io/tg-year-wrapped/",
    )
    repo = ReportRepository(tmp_path / "start.db")
    await repo.init()

    state = MagicMock()
    state.clear = AsyncMock()
    msg = MagicMock(spec=Message)
    msg.from_user = MagicMock(spec=User)
    msg.from_user.id = 101
    msg.answer = AsyncMock()

    await cmd_start(msg, state, settings, repo)

    state.clear.assert_awaited_once()
    first_text = msg.answer.await_args_list[0].args[0]
    for needle in (
        "Доступные команды:",
        "/start",
        "/demo",
        "/report",
        "/export_help",
        "/donate",
        "/privacy",
        "/delete_data",
    ):
        assert needle in first_text


async def test_export_help_uses_reply_keyboard_and_bottom_pointer(tmp_path: Path) -> None:
    from aiogram.types import Message, ReplyKeyboardMarkup

    from tg_wrapped.bot.handlers.start import cb_export_help, cmd_export_help

    url = "https://qua1ntman.github.io/tg-year-wrapped/"
    settings = Settings(bot_token="123456:TEST", data_dir=tmp_path, webapp_url=url)

    msg = MagicMock(spec=Message)
    msg.answer = AsyncMock()
    await cmd_export_help(msg, settings)

    msg.answer.assert_awaited_once()
    cmd_text = msg.answer.await_args.args[0]
    cmd_markup = msg.answer.await_args.kwargs["reply_markup"]
    assert "👇" in cmd_text
    assert "✨ Посчитать итоги (Mini App)" in cmd_text
    assert "кнопка ниже" not in cmd_text
    assert isinstance(cmd_markup, ReplyKeyboardMarkup)
    assert cmd_markup.keyboard[0][0].web_app is not None
    assert cmd_markup.keyboard[0][0].web_app.url == url

    cb = MagicMock(spec=CallbackQuery)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    await cb_export_help(cb, settings)

    cb.answer.assert_awaited_once()
    cb.message.answer.assert_awaited_once()
    cb_text = cb.message.answer.await_args.args[0]
    cb_markup = cb.message.answer.await_args.kwargs["reply_markup"]
    assert "👇" in cb_text
    assert "✨ Посчитать итоги (Mini App)" in cb_text
    assert "кнопка ниже" not in cb_text
    assert isinstance(cb_markup, ReplyKeyboardMarkup)
    assert cb_markup.keyboard[0][0].web_app is not None
    assert cb_markup.keyboard[0][0].web_app.url == url


async def test_handle_web_app_data_saves_and_replies_slide(tmp_path: Path) -> None:
    import json
    from aiogram.types import Message, WebAppData
    from tg_wrapped.bot.handlers.upload import handle_web_app_data

    repo = ReportRepository(tmp_path / "wad.db")
    await repo.init()

    compact = json.dumps(
        {
            "v": 1,
            "y": 2026,
            "ta": 120,
            "mm": 65,
            "im": 55,
            "ac": 2,
            "pc": 2,
            "tw": 480,
            "tc": 2600,
            "ad": 30,
            "ms": 10,
            "h": [0] * 20 + [20, 25, 15, 5],
            "wd": [10, 10, 10, 10, 10, 8, 7],
            "mo": [5] * 11 + [10],
            "w": [["кофе", 12]],
            "ch": [["Маша", "p", 40, 35, 75, "кофе", 12, 5, 3, 2, 120, 90]],
        },
        ensure_ascii=False,
    )

    msg = MagicMock(spec=Message)
    msg.from_user = MagicMock(spec=User)
    msg.from_user.id = 888
    msg.from_user.full_name = "Тест Пользователь"
    msg.from_user.username = "test_user"
    msg.web_app_data = MagicMock(spec=WebAppData)
    msg.web_app_data.data = compact
    msg.answer = AsyncMock()

    await handle_web_app_data(msg, repo)

    msg.answer.assert_awaited_once()
    saved = await repo.get_report(888, year=2026)
    assert saved is not None
    assert saved.source_kind == "webapp_send_data"
    assert saved.my_messages == 65
    assert saved.top_chat_by_me is not None
    assert saved.top_chat_by_me.title == "Маша"


def test_slide_keyboard_minimal_buttons_and_removed_report_handlers() -> None:
    from tg_wrapped.analytics.engine import analyze_stream
    from tg_wrapped.bot.handlers import report as report_handlers
    from tg_wrapped.bot.keyboards import slide_keyboard
    from tg_wrapped.sources.demo import iter_demo_chats

    report = analyze_stream(iter_demo_chats(year=2026, seed=1), target_year=2026).reports[2026]

    kb_single = slide_keyboard(report, 0, [2026])
    btns_single = [btn for row in kb_single.inline_keyboard for btn in row]
    texts_single = [btn.text for btn in btns_single]
    assert texts_single == [
        "⬅️ Назад",
        "📄 1/8",
        "Вперёд ➡️",
        "🖼 Карточки (5 PNG)",
        "💛 Поддержать",
        "🗑 Удалить данные",
    ]

    kb_multi = slide_keyboard(report, 0, [2026, 2025])
    btns_multi = [btn for row in kb_multi.inline_keyboard for btn in row]
    texts_multi = [btn.text for btn in btns_multi]
    assert "📅 Год: 2026" in texts_multi

    removed_labels = (
        "Цифры",
        "Чаты",
        "Слова",
        "Ритм",
        "Стиль",
        "Темп",
        "Ачивки",
        "Экспорт",
        "Детали по чатам",
        "HTML-отчёт",
    )
    for label in removed_labels:
        assert all(label not in t for t in texts_multi)

    removed_prefixes = ("act:html:", "ch_list:", "ch:")
    for btn in btns_multi:
        cb = btn.callback_data or ""
        assert not cb.startswith(removed_prefixes)

    assert not hasattr(report_handlers, "cb_chat_list")
    assert not hasattr(report_handlers, "cb_chat_detail")
    assert not hasattr(report_handlers, "cb_send_html")
