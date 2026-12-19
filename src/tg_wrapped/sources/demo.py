"""Deterministic realistic Russian-language demo dataset generator."""

from __future__ import annotations

import random
from collections.abc import Iterator
from datetime import datetime, timedelta

from tg_wrapped.models import ChatMeta, ChatType, MediaType, NormalizedMessage

_OWNER_ID = "user100001"
_OWNER_NAME = "Алексей"

_TOPICS_PERSONAL = [
    "кстати видел новый релиз питона сегодня на работе тестили весь день",
    "давай созвонимся вечером обсудим поездку на выходные и билеты",
    "ахахах это вообще легендарный мем скинь ещё пожалуйста",
    "кофе уже заварил, бегу на созвон, напишу через полчаса",
    "слушай а ты посмотрел тот выпуск подкаста про архитектуру",
    "супер идея, давай закинем в задачи на понедельник и сделаем прототип",
    "дома уже, устал дико но настроение отличное ахаха",
    "скинь пожалуйста ссылку на репозиторий, хочу код посмотреть",
    "может в пятницу в настолки соберёмся всей компанией",
    "кстати прочитал книгу которую ты советовал, финал просто космос",
    "ок погнали, главное не забыть про дедлайн в четверг",
    "привет! как день прошёл? у нас сегодня такой деплой весёлый был",
    "лол серьезно?? я думал проект ещё на прошлой неделе закрыли",
    "держись там, завтра точно будет проще, обнимаю",
]

_TOPICS_GROUP = [
    "ребята кто сегодня идёт на ужин в восемь вечера?",
    "ахахаха кто опять сломал прод перед выходными признавайтесь",
    "скидываю фотки с поездки, получилось прям атмосферно",
    "плюсую за субботу, погода обещает быть отличной",
    "кстати новый сезон сериала вышел, спойлеры под запретом!",
    "коллеги, созвон перенесли на 15:30, ссылка та же",
    "лол, отличная шутка, сохраняю в избранное",
    "надо собрать список покупок на шашлыки и выезд",
]

_TOPICS_SAVED = [
    "идея для пет-проекта: телеграм бот для итогов года с красивыми карточками",
    "список книг на осень: Дюна, Солярис, Проектирование систем",
    "не забыть продлить домен и оплатить сервер до 15 числа",
    "рецепт пасты с песто и томатами черри на вечер",
    "ссылка на полезный гайд по оптимизации SQLite запросов",
]

_SAMPLE_DOMAINS = [
    "https://github.com/python/cpython",
    "https://youtube.com/watch?v=dQw4w9WgXcQ",
    "https://habr.com/ru/articles/800123/",
    "https://t.me/python_daily",
    "https://docs.python.org/3/library/asyncio.html",
    "https://music.yandex.ru/album/12345",
]

_SAMPLE_EMOJIS = ["🔥", "😂", "❤️", "🚀", "👀", "✨", "🎉", "☕", "👍"]
_STICKER_EMOJIS = ["😂", "🔥", "😎", "🥳", "❤️"]


def iter_demo_chats(year: int = 2026, seed: int = 42) -> Iterator[tuple[ChatMeta, Iterator[NormalizedMessage]]]:
    """Yield realistic Russian chat streams for instant /demo showcase."""
    rng = random.Random(seed)
    start_dt = datetime(year, 1, 1, 9, 0, 0)
    is_leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    days_count = 366 if is_leap else 365

    chat_specs: list[tuple[ChatMeta, int, float, list[str], bool]] = [
        # (meta, target_msgs, owner_ratio, topics, night_bias)
        (ChatMeta("user201", "Маша", ChatType.PERSONAL), 2150, 0.50, _TOPICS_PERSONAL, True),
        (ChatMeta("user202", "Дима (Бро)", ChatType.PERSONAL), 1480, 0.53, _TOPICS_PERSONAL, True),
        (ChatMeta("user203", "Катя Коллега", ChatType.PERSONAL), 890, 0.47, _TOPICS_PERSONAL, False),
        (ChatMeta("user204", "Мама", ChatType.PERSONAL), 640, 0.44, _TOPICS_PERSONAL, False),
        (ChatMeta("user205", "Артём Дизайн", ChatType.PERSONAL), 510, 0.56, _TOPICS_PERSONAL, False),
        (ChatMeta("user206", "Лена (ночные беседы)", ChatType.PERSONAL), 420, 0.51, _TOPICS_PERSONAL, True),
        (ChatMeta("chat301", "Бэкенд-команда", ChatType.GROUP), 1240, 0.34, _TOPICS_GROUP, False),
        (ChatMeta("chat302", "Поездка в горы 2026", ChatType.GROUP), 780, 0.31, _TOPICS_GROUP, False),
        (ChatMeta("chat303", "Книжный клуб", ChatType.GROUP), 390, 0.28, _TOPICS_GROUP, True),
        (ChatMeta("chat304", "Настолки по пятницам", ChatType.GROUP), 340, 0.36, _TOPICS_GROUP, False),
        (ChatMeta(_OWNER_ID, "Избранное", ChatType.SAVED), 185, 1.0, _TOPICS_SAVED, False),
        # Skipped from main stats by engine (realistic export noise)
        (ChatMeta("chan401", "Новости технологий", ChatType.CHANNEL), 450, 0.0, _TOPICS_GROUP, False),
        (ChatMeta("bot501", "Напоминалка Бот", ChatType.BOT), 90, 0.5, _TOPICS_SAVED, False),
    ]

    # Monthly seasonal weights (busier in autumn & December)
    month_weights = [0.75, 0.80, 0.90, 0.95, 1.0, 0.85, 0.72, 0.88, 1.05, 1.15, 1.25, 1.35]
    # Hour weights (peak around 21:00 + noticeable late-night tail)
    hour_weights = [
        4.5, 2.8, 1.5, 0.7, 0.4, 0.3,
        0.8, 2.1, 4.2, 5.8, 6.4, 6.8,
        7.0, 6.9, 7.1, 6.8, 7.2, 7.8,
        8.6, 9.2, 9.8, 10.5, 9.1, 6.8,
    ]
    hours_list = list(range(24))

    msg_counter = 1000
    # Digital detox window: 5 days in mid-July where owner sends nothing in personal/group
    detox_start = datetime(year, 7, 14).date()
    detox_end = datetime(year, 7, 18).date()
    record_day = datetime(year, 11, 20)

    for meta, target_count, owner_ratio, topics, night_bias in chat_specs:
        messages: list[NormalizedMessage] = []
        for i in range(target_count):
            msg_counter += 1
            # Pick day
            if i < 95 and meta.chat_id == "user201":
                # Record day spike
                day_dt = record_day
            else:
                day_offset = rng.randrange(days_count)
                day_dt = start_dt + timedelta(days=day_offset)
                # Apply monthly weight rejection sampling
                if rng.random() > month_weights[day_dt.month - 1] / 1.35:
                    day_offset = rng.randrange(days_count)
                    day_dt = start_dt + timedelta(days=day_offset)

            if detox_start <= day_dt.date() <= detox_end and meta.chat_type in (ChatType.PERSONAL, ChatType.GROUP):
                day_dt = day_dt + timedelta(days=7)

            if night_bias and rng.random() < 0.25:
                hour = rng.choice([0, 1, 2, 23])
            else:
                hour = rng.choices(hours_list, weights=hour_weights, k=1)[0]
            minute = rng.randrange(60)
            second = rng.randrange(60)
            ts = datetime(day_dt.year, day_dt.month, day_dt.day, hour, minute, second)

            is_owner = rng.random() < owner_ratio
            sender_id = _OWNER_ID if is_owner else f"peer_{meta.chat_id}"
            sender_name = _OWNER_NAME if is_owner else meta.title

            # Choose media type
            roll = rng.random()
            media_type = MediaType.NONE
            duration = 0
            sticker_emoji = None
            text = ""
            links: tuple[str, ...] = ()

            if roll < 0.055:
                media_type = MediaType.STICKER
                sticker_emoji = rng.choice(_STICKER_EMOJIS)
            elif roll < 0.095:
                media_type = MediaType.VOICE
                duration = rng.randint(8, 75)
                if rng.random() < 0.05:
                    duration = rng.randint(95, 210)
            elif roll < 0.115:
                media_type = MediaType.VIDEO_NOTE
                duration = rng.randint(10, 48)
            elif roll < 0.175:
                media_type = MediaType.PHOTO
                if rng.random() < 0.45:
                    text = rng.choice(topics)
            elif roll < 0.195:
                media_type = MediaType.ANIMATION
            else:
                base_phrase = rng.choice(topics)
                extra = ""
                if rng.random() < 0.35:
                    extra = " " + rng.choice(_SAMPLE_EMOJIS)
                if rng.random() < 0.14:
                    extra += " ?" if rng.random() < 0.6 else " !"
                if rng.random() < 0.12:
                    extra += " )))"
                if rng.random() < 0.08:
                    url = rng.choice(_SAMPLE_DOMAINS)
                    extra += f" {url}"
                    links = (url,)
                text = base_phrase + extra

            # Occasional long message
            if i == 10 and meta.chat_id == "user201" and is_owner:
                text = (
                    "Хотел спокойно расписать наши планы на весь следующий год: "
                    "весной поедем в горы на две недели, летом обязательно устроим большой выезд "
                    "с друзьями на озеро, а осенью запустим совместный проект и наконец-то доделаем "
                    "все идеи из Избранного. Очень рад, что этот год получился таким живым и тёплым! "
                ) * 3

            reactions: tuple[tuple[str, int], ...] = ()
            if rng.random() < 0.08:
                reactions = ((rng.choice(["❤️", "🔥", "👍", "😂"]), 1),)

            messages.append(
                NormalizedMessage(
                    msg_id=msg_counter,
                    timestamp=ts,
                    sender_id=sender_id,
                    sender_name=sender_name,
                    is_from_owner=is_owner,
                    text=text,
                    links=links,
                    media_type=media_type,
                    duration_seconds=duration,
                    sticker_emoji=sticker_emoji,
                    is_forwarded=rng.random() < 0.04,
                    is_reply=rng.random() < 0.22,
                    is_edited=rng.random() < 0.03,
                    reactions=reactions,
                )
            )

        # Add a few quick replies & bursts for realistic response-time and burst metrics
        if meta.chat_type == ChatType.PERSONAL:
            base = datetime(year, 5, 10, 19, 0, 0)
            for j in range(18):
                msg_counter += 1
                messages.append(
                    NormalizedMessage(
                        msg_id=msg_counter,
                        timestamp=base + timedelta(minutes=j * 2),
                        sender_id=f"peer_{meta.chat_id}" if j % 2 == 0 else _OWNER_ID,
                        sender_name=meta.title if j % 2 == 0 else _OWNER_NAME,
                        is_from_owner=(j % 2 == 1),
                        text="давай проверим вечером после работы 🔥",
                    )
                )

        messages.sort(key=lambda m: m.timestamp)
        yield meta, iter(messages)
