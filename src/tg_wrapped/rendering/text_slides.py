"""Telegram HTML text slide formatters (8 slides + per-chat detail + share summary)."""

from __future__ import annotations

import html

from tg_wrapped.models import ChatSummary, ChatType, YearWrappedReport

TOTAL_SLIDES = 8

SLIDE_TITLES: tuple[str, ...] = (
    "Твой год в цифрах",
    "Круг общения",
    "Словарь года",
    "Биоритмы года",
    "Форматы и стиль",
    "Скорость и привычки",
    "Архетип и ачивки",
    "Итоги и экспорт",
)

_WEEKDAYS_FULL = [
    "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"
]
_MONTHS_NOM = [
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
]


def _e(value: object) -> str:
    return html.escape(str(value or ""), quote=False)


def _num(val: int | float) -> str:
    if isinstance(val, float):
        return f"{val:,.1f}".replace(",", " ")
    return f"{val:,}".replace(",", " ")


def _fmt_duration(seconds: int | float | None) -> str:
    if seconds is None:
        return "—"
    sec = int(round(seconds))
    if sec < 60:
        return f"{sec} сек"
    mins, rem = divmod(sec, 60)
    if mins < 60:
        return f"{mins} мин {rem} сек" if rem and mins < 5 else f"{mins} мин"
    hours, rem_m = divmod(mins, 60)
    return f"{hours} ч {rem_m} мин"


def _slide_1(r: YearWrappedReport) -> str:
    owner = f" • {_e(r.owner_name)}" if r.owner_name else ""
    lines = [
        f"✨ <b>Твой {r.year} год в Telegram{owner}</b>",
        "<i>Слайд 1/8 — Год в цифрах</i>",
        "",
        f"💬 Всего сообщений в чатах: <b>{_num(r.total_messages_all)}</b>",
        f"📤 Отправлено тобой: <b>{_num(r.my_messages)}</b> ({r.my_share_pct:.1f}%)",
        f"📥 Входящих: <b>{_num(r.incoming_messages)}</b>",
        "",
        f"👥 Активных чатов: <b>{r.active_chats_total}</b> "
        f"(личных: {r.personal_chats_count}, групп: {r.group_chats_count})",
        f"🔖 В «Избранном»: <b>{_num(r.saved_messages_count)}</b> сообщ.",
        "",
        f"✍️ Написано слов: <b>{_num(r.total_words)}</b> ({_num(r.total_chars)} символов)",
        f"📚 <i>{_e(r.book_comparison)}</i>",
        "",
        f"📅 Активных дней: <b>{r.active_days} из {r.total_days_in_year}</b>",
        f"🔥 Макс. стрик без перерыва: <b>{r.max_streak_days} дн.</b>",
    ]
    if r.longest_detox_days > 0:
        rng = f" ({_e(r.longest_detox_range)})" if r.longest_detox_range else ""
        lines.append(f"🧘 Самый долгий детокс: <b>{r.longest_detox_days} дн.</b>{rng}")
    if r.channel_messages_skipped or r.bot_messages_skipped:
        lines.append(
            f"\n<i>Каналы ({_num(r.channel_messages_skipped)}) и боты ({_num(r.bot_messages_skipped)}) "
            "исключены, чтобы не искажать личную статистику.</i>"
        )
    return "\n".join(lines)


def _slide_2(r: YearWrappedReport) -> str:
    lines = [
        f"👥 <b>Круг общения в {r.year}</b>",
        "<i>Слайд 2/8 — Люди и чаты</i>",
        "",
    ]
    if r.top_chat_by_me:
        c = r.top_chat_by_me
        pct = round(c.my_messages / max(1, r.my_messages) * 100, 1)
        lines.append(
            f"🥇 <b>Чат №1 по твоим сообщениям:</b> {_e(c.title)} — "
            f"<b>{_num(c.my_messages)}</b> ({pct}% всех твоих)"
        )
    if r.top_chat_by_total and (not r.top_chat_by_me or r.top_chat_by_total.chat_id != r.top_chat_by_me.chat_id):
        ct = r.top_chat_by_total
        lines.append(
            f"🔊 <b>Самый оживлённый чат:</b> {_e(ct.title)} — <b>{_num(ct.total_messages)}</b> всего"
        )

    if r.top_personal_chats:
        lines.append("\n<b>Топ-5 личных переписок (твои / всего):</b>")
        for i, c in enumerate(r.top_personal_chats[:5], 1):
            lines.append(f"{i}. {_e(c.title)} — <b>{_num(c.my_messages)}</b> / {_num(c.total_messages)}")

    if r.top_group_chats:
        lines.append("\n<b>Топ-5 групповых чатов (твои / всего):</b>")
        for i, c in enumerate(r.top_group_chats[:5], 1):
            lines.append(f"{i}. {_e(c.title)} — <b>{_num(c.my_messages)}</b> / {_num(c.total_messages)}")

    lines.append("")
    if r.most_balanced_chat:
        b = r.most_balanced_chat
        mp = round(b.my_share * 100)
        lines.append(f"⚖️ <b>Баланс 50/50:</b> {_e(b.title)} ({mp}% ты / {100 - mp}% тебе)")
    if r.most_initiated_by_me:
        im = r.most_initiated_by_me
        lines.append(f"🚀 <b>Чаще всего пишешь первым:</b> {_e(im.title)} ({im.initiated_by_me} раз)")
    if r.most_initiated_by_other:
        io_c = r.most_initiated_by_other
        lines.append(f"💌 <b>Чаще пишет тебе первым:</b> {_e(io_c.title)} ({io_c.initiated_by_other} раз)")
    if r.night_companion_chat:
        nc = r.night_companion_chat
        lines.append(f"🌙 <b>Ночной собеседник:</b> {_e(nc.title)} ({nc.night_messages} ночных)")

    return "\n".join(lines)


def _slide_3(r: YearWrappedReport) -> str:
    lines = [
        f"🗣 <b>Словарь {r.year} года</b>",
        "<i>Слайд 3/8 — Слова, фразы и эмоции</i>",
        "",
    ]
    if r.top_word:
        lines.append(
            f"🏆 <b>Слово года №1:</b> «<b>{_e(r.top_word.word)}</b>» — {_num(r.top_word.count)} раз"
        )
    if r.top_words:
        lines.append("\n<b>Топ-10 слов года:</b>")
        for i, w in enumerate(r.top_words[:10], 1):
            lines.append(f"{i}. <code>{_e(w.word)}</code> — {_num(w.count)}")

    if r.top_phrases:
        lines.append("\n<b>Любимые фразы (биграммы):</b>")
        for ph in r.top_phrases[:5]:
            lines.append(f"• «{_e(ph.phrase)}» — {_num(ph.count)}")

    lines.append("")
    lines.append(
        f"📖 Уникальных слов: <b>{_num(r.unique_words_count)}</b> "
        f"(разнообразие: {r.lexical_diversity_per_1k:.1f} на 1000 слов)"
    )
    if r.longest_meaningful_word:
        lines.append(
            f"🔤 Самое длинное слово: <b>{_e(r.longest_meaningful_word)}</b> "
            f"({len(r.longest_meaningful_word)} букв)"
        )
    if r.favorite_laugh_style:
        lines.append(f"😂 Любимый стиль смеха: <b>{_e(r.favorite_laugh_style)}</b>")
    if r.top_emojis:
        em_str = "  ".join(f"{_e(e.emoji)} ×{_num(e.count)}" for e in r.top_emojis[:5])
        lines.append(f"✨ Топ эмодзи: {em_str}")
    if r.top_reactions:
        rx_str = "  ".join(f"{_e(e.emoji)} ×{_num(e.count)}" for e in r.top_reactions[:5])
        lines.append(f"❤️ Топ реакций: {rx_str}")

    return "\n".join(lines)


def _slide_4(r: YearWrappedReport) -> str:
    lines = [
        f"⏰ <b>Биоритмы {r.year} года</b>",
        "<i>Слайд 4/8 — Время и календарь активности</i>",
        "",
        f"{_e(r.chronotype.icon)} <b>Хронотип: {_e(r.chronotype.title)}</b>",
        f"<i>{_e(r.chronotype.description)}</i>",
        "",
        f"⚡ Пиковый час: <b>{r.peak_hour:02d}:00–{r.peak_hour:02d}:59</b> "
        f"({_num(r.hourly_counts[r.peak_hour])} сообщ.)",
        f"🌙 Ночные (00:00–05:59): <b>{_num(r.night_messages_count)}</b> ({r.night_messages_pct:.1f}%)",
        "",
        f"📆 Самый болтливый день: <b>{_WEEKDAYS_FULL[r.busiest_weekday]}</b>",
        f"🤫 Самый тихий день: <b>{_WEEKDAYS_FULL[r.quietest_weekday]}</b>",
        f"🏖 Доля выходных (Сб–Вс): <b>{r.weekend_share_pct:.1f}%</b>",
        "",
        f"📈 Активный месяц: <b>{_MONTHS_NOM[r.busiest_month - 1]}</b> "
        f"({_num(r.monthly_counts[r.busiest_month - 1])} сообщ.)",
        f"📉 Спокойный месяц: <b>{_MONTHS_NOM[r.quietest_month - 1]}</b> "
        f"({_num(r.monthly_counts[r.quietest_month - 1])} сообщ.)",
    ]
    if r.record_day_date:
        top_c = f" (главный чат: {_e(r.record_day_top_chat)})" if r.record_day_top_chat else ""
        lines.append(
            f"\n💥 <b>Рекордный «День Х»:</b> {r.record_day_date} — "
            f"<b>{_num(r.record_day_count)}</b> твоих сообщений{top_c}"
        )
    return "\n".join(lines)


def _slide_5(r: YearWrappedReport) -> str:
    voice_total = r.voice_count + r.video_note_count
    lines = [
        f"🎙 <b>Форматы и стиль речи в {r.year}</b>",
        "<i>Слайд 5/8 — Медиа, войсы и длина текстов</i>",
        "",
        f"📝 Текстовых сообщений: <b>{_num(r.media_counts.get('text', 0))}</b>",
        f"🖼 Фото: <b>{_num(r.media_counts.get('photo', 0))}</b>  |  "
        f"🎬 Видео/GIF: <b>{_num(r.media_counts.get('video', 0) + r.media_counts.get('animation', 0))}</b>",
        f"📁 Документов: <b>{_num(r.media_counts.get('document', 0))}</b>  |  "
        f"📊 Опросов: <b>{_num(r.media_counts.get('poll', 0))}</b>",
        "",
        f"🎙 <b>Подкастер года:</b> {r.voice_count} голосовых + {r.video_note_count} кружков = "
        f"<b>{_num(voice_total)}</b>",
        f"⏱ Суммарная длительность: <b>{_fmt_duration(r.voice_total_seconds)}</b> "
        f"(рекорд одного: {_fmt_duration(r.max_voice_seconds)})",
    ]
    if r.calls_count > 0:
        lines.append(
            f"📞 Звонков: <b>{r.calls_count}</b> ({_fmt_duration(r.calls_total_seconds)})"
        )

    sticker_top = " ".join(_e(s.emoji) for s in r.top_sticker_emojis[:3])
    sticker_suffix = f" (любимые: {sticker_top})" if sticker_top else ""
    lines.extend([
        f"🎭 <b>Стикеров отправлено:</b> {_num(r.stickers_count)}{sticker_suffix}",
        "",
        f"📏 Среднее сообщение: <b>{r.avg_words_per_msg:.1f}</b> сл. / <b>{r.avg_chars_per_msg:.0f}</b> симв.",
        f"🖋 Стиль письма: <b>{_e(r.messaging_style_label)}</b>",
    ])
    if r.longest_message_chars > 0:
        where = f" в чате «{_e(r.longest_message_chat)}»" if r.longest_message_chat else ""
        lines.append(
            f"📜 Рекордный лонгрид: <b>{_num(r.longest_message_chars)}</b> симв. "
            f"({_num(r.longest_message_words)} слов){where}"
        )
    lines.append(
        f"❓ Вопросов: <b>{_num(r.question_messages_count)}</b>  |  "
        f"❗ Восклицаний: <b>{_num(r.exclamation_messages_count)}</b>  |  "
        f"↩️ Ответов: <b>{_num(r.replies_count)}</b>  |  ✏️ Редакт.: <b>{_num(r.edited_count)}</b>"
    )
    return "\n".join(lines)


def _slide_6(r: YearWrappedReport) -> str:
    lines = [
        f"⚡ <b>Скорость и привычки в {r.year}</b>",
        "<i>Слайд 6/8 — Темп, очереди и ссылки</i>",
        "",
        f"⏱ <b>Твоя медиана ответа</b> в личных чатах: <b>{_fmt_duration(r.my_median_reply_sec)}</b>",
    ]
    if r.fastest_responder_chat:
        fc = r.fastest_responder_chat
        lines.append(
            f"🏎 <b>Быстрее всех отвечает тебе:</b> {_e(fc.title)} "
            f"(медиана {_fmt_duration(fc.other_median_reply_sec)})"
        )
    lines.extend([
        "",
        f"💥 Средняя «очередь» (сообщений подряд): <b>{r.avg_burst_length:.2f}</b>",
        f"🔥 Рекордная пулемётная серия: <b>{r.max_burst_length}</b> сообщ. подряд",
        "",
        f"↪️ Переслано сообщений (форвардов): <b>{_num(r.forwarded_count)}</b>",
        f"🔗 Отправлено ссылок: <b>{_num(r.links_count)}</b>",
    ])
    if r.top_domains:
        lines.append("\n<b>Топ-5 сайтов, которыми ты делился:</b>")
        for i, d in enumerate(r.top_domains[:5], 1):
            lines.append(f"{i}. <code>{_e(d.domain)}</code> — {_num(d.count)}")
    return "\n".join(lines)


def _slide_7(r: YearWrappedReport) -> str:
    lines = [
        f"🏅 <b>Твой архетип и ачивки {r.year}</b>",
        "<i>Слайд 7/8 — Персональный профиль</i>",
        "",
        f"🎭 <b>{_e(r.archetype.title)}</b>",
        f"<i>{_e(r.archetype.subtitle)}</i>",
        _e(r.archetype.description),
        "",
        "<b>Разблокированные ачивки:</b>",
    ]
    for b in r.badges:
        lines.append(
            f"{_e(b.icon)} <b>{_e(b.title)}</b> — {_e(b.metric_text)}\n"
            f"   <i>{_e(b.description)}</i>"
        )
    return "\n".join(lines)


def _slide_8(r: YearWrappedReport) -> str:
    lines = [
        f"🎁 <b>Итоги {r.year} готовы к сохранению!</b>",
        "<i>Слайд 8/8 — Экспорт и детали</i>",
        "",
        "Что можно сделать прямо сейчас:",
        "• 🖼 Скачать <b>5 PNG-карточек</b> (1080×1350) для Stories или пересылки",
        "• 🌐 Открыть <b>интерактивный HTML-отчёт</b> с календарём на весь год и поиском",
        "• 🔍 Посмотреть <b>мини-итоги по каждому из Топ-чатов</b>",
        "• 🗑 Полностью удалить сохранённую сводку командой /delete_data",
        "",
        "<b>Короткая открытка для друзей:</b>",
        "<blockquote>" + render_share_summary(r) + "</blockquote>",
    ]
    return "\n".join(lines)


def render_share_summary(r: YearWrappedReport) -> str:
    """Short shareable summary snippet (HTML-safe)."""
    top_chat = _e(r.top_chat_by_me.title) if r.top_chat_by_me else "—"
    top_word = _e(r.top_word.word) if r.top_word else "—"
    return (
        f"📊 Мой {r.year} в Telegram:\n"
        f"• Сообщений отправлено: {_num(r.my_messages)} (в {r.active_chats_total} чатах)\n"
        f"• Чат года: {top_chat}\n"
        f"• Слово года: «{top_word}»\n"
        f"• Макс. стрик: {r.max_streak_days} дн.\n"
        f"• Архетип: {_e(r.archetype.title)}"
    )


def render_chat_detail(r: YearWrappedReport, chat_index: int) -> str:
    """Render detailed per-chat mini-wrapped card in HTML."""
    if chat_index < 0 or chat_index >= len(r.top_chats_all):
        return "Чат не найден в отчёте."
    c: ChatSummary = r.top_chats_all[chat_index]
    type_labels = {
        ChatType.PERSONAL: "Личный диалог",
        ChatType.GROUP: "Групповой чат",
        ChatType.SAVED: "Избранное",
    }
    my_pct = round(c.my_share * 100, 1)
    other_pct = round(100 - my_pct, 1)
    lines = [
        f"🔍 <b>Детализация по чату: {_e(c.title)}</b> ({r.year})",
        f"<i>{type_labels.get(c.chat_type, 'Чат')}</i>",
        "",
        f"💬 Всего сообщений: <b>{_num(c.total_messages)}</b>",
        f"📤 Отправлено тобой: <b>{_num(c.my_messages)}</b> ({my_pct}%)",
        f"📥 От собеседника/участников: <b>{_num(c.other_messages)}</b> ({other_pct}%)",
    ]
    if c.top_word:
        lines.append(f"🗣 Твоё слово года в этом чате: «<b>{_e(c.top_word)}</b>»")
    if c.peak_month:
        lines.append(f"📈 Самый активный месяц: <b>{_MONTHS_NOM[c.peak_month - 1]}</b>")
    if c.night_messages > 0:
        lines.append(f"🌙 Ночных сообщений (00:00–05:59): <b>{_num(c.night_messages)}</b>")
    if c.chat_type == ChatType.PERSONAL:
        lines.append(
            f"🚀 Начинали диалог после паузы: ты <b>{c.initiated_by_me}</b> раз(а), "
            f"тебе <b>{c.initiated_by_other}</b> раз(а)"
        )
        if c.my_median_reply_sec is not None:
            lines.append(f"⏱ Твоя медиана ответа: <b>{_fmt_duration(c.my_median_reply_sec)}</b>")
        if c.other_median_reply_sec is not None:
            lines.append(f"⚡ Медиана ответа собеседника: <b>{_fmt_duration(c.other_median_reply_sec)}</b>")
    if c.voice_seconds > 0 or c.media_count > 0:
        lines.append(
            f"📎 Твоих медиафайлов: <b>{c.media_count}</b>  |  "
            f"Голосовых/кружков: <b>{_fmt_duration(c.voice_seconds)}</b>"
        )
    return "\n".join(lines)


_SLIDE_FUNCS = (
    _slide_1,
    _slide_2,
    _slide_3,
    _slide_4,
    _slide_5,
    _slide_6,
    _slide_7,
    _slide_8,
)


def render_slide(report: YearWrappedReport, slide_idx: int) -> str:
    """Render one of the 8 Telegram HTML slides safely (guaranteed < 4096 chars)."""
    idx = max(0, min(TOTAL_SLIDES - 1, slide_idx))
    text = _SLIDE_FUNCS[idx](report)
    if len(text) > 3950:
        text = text[:3940] + "\n…"
    return text
