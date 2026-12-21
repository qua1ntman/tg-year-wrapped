"""Donation handlers: Telegram Stars (XTR) invoices and optional external link."""

from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from tg_wrapped.bot.keyboards import donate_keyboard
from tg_wrapped.config import Settings
from tg_wrapped.storage.repository import ReportRepository

logger = logging.getLogger(__name__)

router = Router(name="donate")

_ALLOWED_STAR_AMOUNTS: tuple[int, ...] = (25, 50, 150, 500)
_DONATE_PREFIX = "donate_xtr:"


def _render_donate_text(settings: Settings, total_stars: int) -> str:
    """Build Russian HTML text for the donation screen."""
    lines = [
        "💛 <b>Поддержать проект «Итоги года в Telegram»</b>",
        "",
        "Бот полностью бесплатный и бережёт приватность: расчёт в Mini App идёт прямо на твоём "
        "устройстве, а тексты сообщений нигде не сохраняются.",
        "Если отчёт тебе понравился — можно поддержать развитие проекта, хостинг и новые фичи.",
    ]

    methods: list[str] = []
    if settings.donate_stars_enabled:
        methods.append("• <b>Telegram Stars (⭐)</b> — оплата в пару тапов прямо внутри Telegram.")
    if settings.donate_url_valid:
        methods.append("• <b>Внешняя ссылка</b> — картой или удобным сервисом по кнопке ниже.")

    lines.append("")
    if methods:
        lines.extend(methods)
    else:
        lines.append("Сейчас способы доната временно отключены, но спасибо за желание поддержать!")

    if total_stars > 0:
        lines.append("")
        lines.append(f"🙏 <i>Ты уже поддержал(а) проект на {total_stars} ⭐ — огромное спасибо!</i>")

    return "\n".join(lines)


@router.message(Command("donate"))
async def cmd_donate(
    message: Message,
    settings: Settings,
    repo: ReportRepository,
) -> None:
    total_stars = (
        await repo.get_user_donations_total(message.from_user.id)
        if message.from_user is not None
        else 0
    )
    await message.answer(
        _render_donate_text(settings, total_stars),
        reply_markup=donate_keyboard(
            stars_enabled=settings.donate_stars_enabled,
            donate_url=settings.donate_url,
        ),
    )


@router.callback_query(F.data == "act:donate")
async def cb_donate(
    callback: CallbackQuery,
    settings: Settings,
    repo: ReportRepository,
) -> None:
    await callback.answer()
    if callback.message is None:
        return
    total_stars = await repo.get_user_donations_total(callback.from_user.id)
    await callback.message.answer(
        _render_donate_text(settings, total_stars),
        reply_markup=donate_keyboard(
            stars_enabled=settings.donate_stars_enabled,
            donate_url=settings.donate_url,
        ),
    )


@router.callback_query(F.data.startswith("don:xtr:"))
async def cb_donate_stars(callback: CallbackQuery, settings: Settings) -> None:
    if not settings.donate_stars_enabled:
        await callback.answer("Донаты через Telegram Stars сейчас отключены.", show_alert=True)
        return

    raw_amount = (callback.data or "").removeprefix("don:xtr:")
    try:
        amount = int(raw_amount)
    except ValueError:
        await callback.answer("Некорректная сумма.", show_alert=True)
        return

    if amount not in _ALLOWED_STAR_AMOUNTS:
        await callback.answer("Некорректная сумма.", show_alert=True)
        return

    await callback.answer()
    if callback.message is None:
        return

    try:
        await callback.message.answer_invoice(
            title="Поддержка Telegram Year Wrapped",
            description=(
                f"Добровольная поддержка развития бота ({amount} ⭐). "
                "Спасибо, что помогаешь проекту оставаться бесплатным!"
            ),
            payload=f"{_DONATE_PREFIX}{amount}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=f"Поддержка проекта ({amount} ⭐)", amount=amount)],
        )
    except TelegramBadRequest as exc:
        logger.warning("Failed to send Stars invoice (%s XTR): %s", amount, exc)
        await callback.message.answer(
            "😔 Не удалось создать счёт в Telegram Stars. "
            "Попробуй позже или воспользуйся ссылкой в разделе /donate."
        )


@router.pre_checkout_query()
async def on_pre_checkout(pre_checkout_query: PreCheckoutQuery) -> None:
    if pre_checkout_query.invoice_payload.startswith(_DONATE_PREFIX):
        await pre_checkout_query.answer(ok=True)
    else:
        await pre_checkout_query.answer(ok=False, error_message="Неизвестный тип платежа.")


@router.message(F.successful_payment)
async def on_successful_payment(message: Message, repo: ReportRepository) -> None:
    if message.successful_payment is None or message.from_user is None:
        return

    sp = message.successful_payment
    await repo.record_donation(
        user_id=message.from_user.id,
        amount=sp.total_amount,
        currency=sp.currency,
        charge_id=sp.telegram_payment_charge_id,
        payload=sp.invoice_payload,
    )
    total_stars = await repo.get_user_donations_total(message.from_user.id)

    lines = [
        f"🎉 <b>Спасибо за поддержку на {sp.total_amount} ⭐!</b>",
        "",
        "Твой вклад помогает развивать «Итоги года в Telegram» и держать бота бесплатным и без рекламы.",
    ]
    if total_stars > sp.total_amount:
        lines.append(f"Всего с твоей помощью: <b>{total_stars} ⭐</b>.")
    lines.append("")
    lines.append("Если возникнут вопросы по платежу — команда /paysupport.")

    await message.answer("\n".join(lines))


@router.message(Command("paysupport"))
async def cmd_paysupport(message: Message, settings: Settings) -> None:
    lines = [
        "🛟 <b>Поддержка по платежам (Telegram Stars)</b>",
        "",
        "Все платежи в этом боте — добровольные донаты в Telegram Stars на развитие проекта "
        "«Итоги года в Telegram».",
    ]
    if settings.donate_support_contact:
        lines.append(f"По любым вопросам или возврату напиши: {settings.donate_support_contact}")
    else:
        lines.append("По любым вопросам или возврату свяжись с автором бота через его профиль.")
    await message.answer("\n".join(lines))
