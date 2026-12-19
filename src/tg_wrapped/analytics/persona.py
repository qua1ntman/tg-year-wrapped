"""Chronotype, messaging archetype, achievement badges, and book comparison logic."""

from __future__ import annotations

from tg_wrapped.models import Archetype, Badge, Chronotype, YearWrappedReport


def book_comparison(total_words: int) -> str:
    """Return a relatable Russian book-length comparison for the user's yearly word count."""
    if total_words <= 0:
        return "В этом году слов пока не накопилось — самое время начать новый чат!"
    if total_words < 5_000:
        return f"Это как {max(1, round(total_words / 250))} страниц увлекательного дневника."
    if total_words < 16_000:
        pct = round(total_words / 16_000 * 100)
        return f"Это {pct}% объёма повести «Маленький принц»."
    if total_words < 50_000:
        copies = total_words / 16_000
        return f"Это примерно {copies:.1f}× «Маленького принца»!"
    if total_words < 95_000:
        pct = round(total_words / 77_000 * 100)
        return f"Это ~{pct}% первой книги «Гарри Поттер и философский камень»."
    if total_words < 230_000:
        copies = total_words / 115_000
        return f"Это примерно {copies:.1f}× романа «Мастер и Маргарита»!"
    if total_words < 460_000:
        pct = round(total_words / 460_000 * 100)
        return f"Это ~{pct}% гигантской эпопеи «Война и мир»!"
    copies = total_words / 460_000
    return f"Это {copies:.1f}× «Войны и мира» — настоящий литературный подвиг!"


def determine_chronotype(hourly_counts: list[int]) -> Chronotype:
    """Determine user's messaging chronotype from 24-hour distribution."""
    total = sum(hourly_counts)
    if total == 0:
        return Chronotype(
            id="balanced",
            title="Загадочный инкогнито",
            icon="✨",
            description="Данных по времени суток пока немного.",
        )

    morning = sum(hourly_counts[6:12]) / total
    day = sum(hourly_counts[12:18]) / total
    evening = sum(hourly_counts[18:24]) / total
    night = sum(hourly_counts[0:6]) / total

    if night >= 0.22:
        return Chronotype(
            id="night_owl",
            title="Полуночная сова",
            icon="🦉",
            description=(
                f"{round(night * 100)}% твоих сообщений отправлены с полуночи до 5 утра — "
                "главные разговоры оживают, когда город спит."
            ),
        )
    if morning >= 0.30:
        return Chronotype(
            id="early_bird",
            title="Ранний жаворонок",
            icon="🌅",
            description=(
                f"{round(morning * 100)}% сообщений приходятся на утро (06:00–11:59) — "
                "ты заряжаешь чаты энергией с самого начала дня."
            ),
        )
    if evening >= 0.38:
        return Chronotype(
            id="evening_chatter",
            title="Вечерний собеседник",
            icon="🌆",
            description=(
                f"{round(evening * 100)}% твоей активности приходится на вечер (18:00–23:59) — "
                "идеальное время подводить итоги дня и болтать без спешки."
            ),
        )
    if day >= 0.38:
        return Chronotype(
            id="day_worker",
            title="Дневной труженик",
            icon="☀️",
            description=(
                f"{round(day * 100)}% сообщений улетают в разгар дня (12:00–17:59) — "
                "ты всегда в потоке дел и переписок."
            ),
        )
    return Chronotype(
        id="all_day",
        title="Универсальный ритм",
        icon="⚡",
        description="Ты на связи равномерно с утра до вечера без резких перекосов.",
    )


def determine_archetype(report: YearWrappedReport) -> Archetype:
    """Select one of 8 deterministic messaging archetypes based on yearly stats."""
    my = max(1, report.my_messages)
    voice_total = report.voice_count + report.video_note_count
    voice_share = voice_total / my
    sticker_share = report.stickers_count / my
    link_share = report.links_count / my
    group_share = (
        sum(c.my_messages for c in report.top_group_chats) / my
        if report.top_group_chats
        else 0.0
    )

    if report.night_messages_pct >= 20.0:
        return Archetype(
            id="night_philosopher",
            title="Ночной философ",
            subtitle="Мысли звучат громче после полуночи",
            description=(
                f"{report.night_messages_pct:.1f}% твоих сообщений написаны ночью. "
                "Пока другие спят, ты успеваешь обсудить всё самое важное."
            ),
        )
    if voice_total >= 80 or voice_share >= 0.08:
        mins = max(1, round(report.voice_total_seconds / 60))
        return Archetype(
            id="podcaster",
            title="Подкастер года",
            subtitle="Голосом быстрее и душевнее",
            description=(
                f"{voice_total:,} голосовых и кружков общей длиной {mins} мин. "
                "Твои сообщения можно выпускать отдельным сезоном подкаста."
            ).replace(",", " "),
        )
    if report.avg_burst_length >= 2.6 or (report.avg_words_per_msg < 4.5 and my >= 500):
        return Archetype(
            id="emotion_machinegun",
            title="Пулемётчик эмоций",
            subtitle="Мысль летит быстрее, чем одна строка",
            description=(
                f"В среднем ты отправляешь {report.avg_burst_length:.1f} сообщения подряд "
                f"и {report.avg_words_per_msg:.1f} слова в каждом. Реакция и живой темп — твоя стихия."
            ),
        )
    if report.avg_words_per_msg >= 14.0 or report.longest_message_chars >= 1500:
        return Archetype(
            id="chronicler",
            title="Летописец",
            subtitle="Мастер глубоких и развёрнутых текстов",
            description=(
                f"Среднее сообщение — {report.avg_words_per_msg:.1f} слов, "
                f"а рекорд длины достиг {report.longest_message_chars:,} символов. "
                "Ты умеешь раскрывать мысль целиком."
            ).replace(",", " "),
        )
    if sticker_share >= 0.12 or report.stickers_count >= 500:
        return Archetype(
            id="sticker_master",
            title="Мастер стикеров и реакций",
            subtitle="Зачем слова, если есть идеальный стикер?",
            description=(
                f"За год улетело {report.stickers_count:,} стикеров. "
                "Ты передаёшь настроение одним точным касанием."
            ).replace(",", " "),
        )
    if report.group_chats_count >= 5 and group_share >= 0.35:
        return Archetype(
            id="life_of_party",
            title="Душа компании",
            subtitle="Центр притяжения групповых чатов",
            description=(
                f"Ты активен сразу в {report.group_chats_count} групповых чатах "
                "и стабильно поддерживаешь общий движ."
            ),
        )
    if link_share >= 0.10 or report.forwarded_count >= 250 or report.links_count >= 250:
        return Archetype(
            id="content_curator",
            title="Куратор контента",
            subtitle="Главный поставщик ссылок, мемов и новостей",
            description=(
                f"{report.links_count:,} ссылок и {report.forwarded_count:,} пересылок за год. "
                "Друзья узнают всё интересное именно от тебя."
            ).replace(",", " "),
        )
    if report.top_chat_by_me and report.top_chat_by_me.my_share >= 0.30 and report.my_messages >= 200:
        return Archetype(
            id="loyal_companion",
            title="Верный собеседник",
            subtitle="Глубокая связь с главным человеком года",
            description=(
                f"Почти {round(report.top_chat_by_me.my_share * 100)}% всех твоих сообщений "
                "ушли в один главный чат — настоящая преданность диалогу."
            ),
        )
    return Archetype(
        id="balanced_master",
        title="Мастер баланса",
        subtitle="Гармония личных бесед, групп и форматов",
        description=(
            "Ты уверенно совмещаешь текст, медиа, личные разговоры и общие чаты "
            "без перекоса в одну крайность."
        ),
    )


def compute_badges(report: YearWrappedReport) -> list[Badge]:
    """Compute unlocked achievement badges with concrete user metrics."""
    badges: list[Badge] = []

    if report.max_streak_days >= 14:
        badges.append(
            Badge(
                id="marathoner",
                title="Марафонец",
                icon="🔥",
                description="Не пропускал(а) ни дня в переписках",
                metric_text=f"Стрик {report.max_streak_days} дн. подряд",
            )
        )

    if report.night_messages_count >= 100 or report.night_messages_pct >= 12.0:
        badges.append(
            Badge(
                id="night_owl",
                title="Полуночник",
                icon="🌙",
                description="Самые душевные разговоры после 00:00",
                metric_text=f"{report.night_messages_count:,} ночных сообщ.".replace(",", " "),
            )
        )

    voice_total = report.voice_count + report.video_note_count
    if voice_total >= 30:
        mins = max(1, round(report.voice_total_seconds / 60))
        badges.append(
            Badge(
                id="voice_year",
                title="Голос года",
                icon="🎙",
                description="Голосовые и кружки как стиль жизни",
                metric_text=f"{voice_total} записей • {mins} мин",
            )
        )

    if report.total_words >= 50_000:
        badges.append(
            Badge(
                id="novelist",
                title="Романист",
                icon="✍️",
                description="Написал(а) целую книгу в мессенджере",
                metric_text=f"{report.total_words:,} слов".replace(",", " "),
            )
        )

    if report.my_median_reply_sec is not None and report.my_median_reply_sec <= 240:
        sec = round(report.my_median_reply_sec)
        label = f"{sec} сек" if sec < 60 else f"{max(1, round(sec / 60))} мин"
        badges.append(
            Badge(
                id="lightning",
                title="Молниеносный",
                icon="⚡",
                description="Отвечаешь быстрее, чем остынет кофе",
                metric_text=f"Медиана ответа: {label}",
            )
        )

    if report.stickers_count >= 150:
        badges.append(
            Badge(
                id="sticker_fan",
                title="Стикер-маньяк",
                icon="🎭",
                description="Коллекция стикеров на все случаи жизни",
                metric_text=f"{report.stickers_count:,} стикеров".replace(",", " "),
            )
        )

    if report.links_count + report.forwarded_count >= 150:
        badges.append(
            Badge(
                id="content_dealer",
                title="Поставщик контента",
                icon="🔗",
                description="Делишься полезным и смешным без остановки",
                metric_text=f"{report.links_count + report.forwarded_count:,} ссылок и форвардов".replace(",", " "),
            )
        )

    if report.record_day_count >= 60:
        badges.append(
            Badge(
                id="explosive_day",
                title="Взрывной день",
                icon="💥",
                description="Рекордная активность за одни сутки",
                metric_text=f"{report.record_day_count} сообщ. ({report.record_day_date or ''})",
            )
        )

    if report.most_balanced_chat and 0.42 <= report.most_balanced_chat.my_share <= 0.58:
        pct = round(report.most_balanced_chat.my_share * 100)
        badges.append(
            Badge(
                id="ideal_match",
                title="Идеальный баланс",
                icon="⚖️",
                description="Почти 50/50 по сообщениям в личном диалоге",
                metric_text=f"{pct}% / {100 - pct}% в чате «{report.most_balanced_chat.title[:22]}»",
            )
        )

    # Guarantee at least 3 meaningful badges when user has modest data
    if len(badges) < 3 and report.my_messages > 0:
        if all(b.id != "active_year" for b in badges):
            badges.append(
                Badge(
                    id="active_year",
                    title="В ритме Telegram",
                    icon="💬",
                    description="Каждый день на связи со своими людьми",
                    metric_text=f"{report.active_days} активных дн.",
                )
            )
        if len(badges) < 3 and report.unique_words_count > 0:
            badges.append(
                Badge(
                    id="wordsmith",
                    title="Богатый словарь",
                    icon="📖",
                    description="Разнообразная живая речь весь год",
                    metric_text=f"{report.unique_words_count:,} уник. слов".replace(",", " "),
                )
            )
        if len(badges) < 3 and report.active_chats_total > 0:
            badges.append(
                Badge(
                    id="connector",
                    title="На связи",
                    icon="🌐",
                    description="Объединяешь людей и диалоги",
                    metric_text=f"{report.active_chats_total} активных чатов",
                )
            )

    return badges[:6]
