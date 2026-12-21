"""Compact JSON codec for transferring client-computed YearWrappedReport via Telegram WebApp.sendData().

Telegram limits `WebApp.sendData()` payloads to 4096 UTF-8 bytes. This module decodes the
compact wire format (<= 3900 bytes) produced by `analytics_engine.js:encodeCompactReport`
back into a full `YearWrappedReport` and recomputes deterministic persona/badges/comparison fields.
"""

from __future__ import annotations

import json
from typing import Any

from tg_wrapped.analytics.persona import (
    book_comparison,
    compute_badges,
    determine_archetype,
    determine_chronotype,
)
from tg_wrapped.models import (
    ChatSummary,
    ChatType,
    DomainStat,
    EmojiStat,
    PhraseStat,
    WordStat,
    YearWrappedReport,
)


class CompactReportError(ValueError):
    """Raised when a compact WebApp sendData payload is invalid or unsupported."""


_TYPE_MAP: dict[str, ChatType] = {
    "p": ChatType.PERSONAL,
    "g": ChatType.GROUP,
    "s": ChatType.SAVED,
}

_LAUGH_LABELS: dict[str, str] = {
    "ahaha": "«ахах / хаха»",
    "lol": "«лол / кек / ору»",
    "brackets": "Скобочки ))))",
    "emoji": "Эмодзи 😂🤣",
}


def _int_val(val: Any, default: int = 0) -> int:
    try:
        return max(0, int(val))
    except (TypeError, ValueError):
        return default


def _float_val(val: Any, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _int_list(raw: Any, length: int) -> list[int]:
    if not isinstance(raw, list):
        return [0] * length
    out = [_int_val(x) for x in raw[:length]]
    if len(out) < length:
        out.extend([0] * (length - len(out)))
    return out


def _is_leap_year(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _decode_chat(idx: int, raw: Any) -> ChatSummary | None:
    if not isinstance(raw, list) or len(raw) < 5:
        return None
    title = str(raw[0] or "Чат")
    tcode = str(raw[1] or "p")
    chat_type = _TYPE_MAP.get(tcode, ChatType.PERSONAL)
    my_m = _int_val(raw[2])
    other_m = _int_val(raw[3])
    total_m = _int_val(raw[4], my_m + other_m)
    share = round(my_m / total_m, 4) if total_m > 0 else 0.0
    top_word = str(raw[5]) if len(raw) > 5 and raw[5] else None
    peak_month = int(raw[6]) if len(raw) > 6 and isinstance(raw[6], (int, float)) and 1 <= int(raw[6]) <= 12 else None
    night_m = _int_val(raw[7]) if len(raw) > 7 else 0
    init_me = _int_val(raw[8]) if len(raw) > 8 else 0
    init_other = _int_val(raw[9]) if len(raw) > 9 else 0
    my_med = round(float(raw[10]), 1) if len(raw) > 10 and isinstance(raw[10], (int, float)) else None
    oth_med = round(float(raw[11]), 1) if len(raw) > 11 and isinstance(raw[11], (int, float)) else None

    return ChatSummary(
        chat_id=f"c_{idx}",
        title=title,
        chat_type=chat_type,
        my_messages=my_m,
        other_messages=other_m,
        total_messages=total_m,
        my_share=share,
        top_word=top_word,
        peak_month=peak_month,
        night_messages=night_m,
        initiated_by_me=init_me,
        initiated_by_other=init_other,
        my_median_reply_sec=my_med,
        other_median_reply_sec=oth_med,
    )


def decode_compact_webapp_report(
    raw_data: str,
    fallback_owner_name: str | None = None,
) -> YearWrappedReport:
    """Decode compact JSON string from Telegram WebApp.sendData() into YearWrappedReport."""
    if not raw_data or not raw_data.strip():
        raise CompactReportError("Пустой пакет данных от Mini App.")

    try:
        d = json.loads(raw_data)
    except json.JSONDecodeError as exc:
        raise CompactReportError("Не удалось разобрать JSON-данные от Mini App.") from exc

    if not isinstance(d, dict) or d.get("v") != 1:
        raise CompactReportError("Неподдерживаемый формат данных от Mini App.")

    year = _int_val(d.get("y"))
    if year < 2013 or year > 2100:
        raise CompactReportError("Некорректный год в отчёте Mini App.")

    my_msgs = _int_val(d.get("mm"))
    total_all = _int_val(d.get("ta"), my_msgs)
    incoming = _int_val(d.get("im"), max(0, total_all - my_msgs))
    my_share_pct = round(my_msgs / total_all * 100, 1) if total_all > 0 else 0.0

    hourly = _int_list(d.get("h"), 24)
    weekday = _int_list(d.get("wd"), 7)
    monthly = _int_list(d.get("mo"), 12)

    total_words = _int_val(d.get("tw"))
    total_chars = _int_val(d.get("tc"))
    avg_words = round(total_words / my_msgs, 1) if my_msgs else 0.0
    avg_chars = round(total_chars / my_msgs, 1) if my_msgs else 0.0
    avg_burst = round(_float_val(d.get("ab"), 1.0), 2)
    max_burst = max(1, _int_val(d.get("mb"), 1))

    if avg_burst >= 2.5 or avg_words < 5.0:
        style_label = "Пулемётчик (короткие быстрые реплики)"
    elif avg_words >= 13.0:
        style_label = "Писатель лонгридов"
    else:
        style_label = "Сбалансированный"

    top_words = [
        WordStat(word=str(item[0]), count=_int_val(item[1]))
        for item in (d.get("w") or [])
        if isinstance(item, list) and len(item) >= 2 and item[0]
    ]
    top_phrases = [
        PhraseStat(phrase=str(item[0]), count=_int_val(item[1]))
        for item in (d.get("ph") or [])
        if isinstance(item, list) and len(item) >= 2 and item[0]
    ]
    top_emojis = [
        EmojiStat(emoji=str(item[0]), count=_int_val(item[1]))
        for item in (d.get("em") or [])
        if isinstance(item, list) and len(item) >= 2 and item[0]
    ]
    top_reactions = [
        EmojiStat(emoji=str(item[0]), count=_int_val(item[1]))
        for item in (d.get("rx") or [])
        if isinstance(item, list) and len(item) >= 2 and item[0]
    ]
    top_sticker_emojis = [
        EmojiStat(emoji=str(item[0]), count=_int_val(item[1]))
        for item in (d.get("se") or [])
        if isinstance(item, list) and len(item) >= 2 and item[0]
    ]
    top_domains = [
        DomainStat(domain=str(item[0]), count=_int_val(item[1]))
        for item in (d.get("dm") or [])
        if isinstance(item, list) and len(item) >= 2 and item[0]
    ]

    chats: list[ChatSummary] = []
    for idx, raw_ch in enumerate(d.get("ch") or []):
        parsed = _decode_chat(idx, raw_ch)
        if parsed is not None:
            chats.append(parsed)

    by_me = sorted(
        [c for c in chats if c.my_messages > 0],
        key=lambda c: (-c.my_messages, -c.total_messages, c.title),
    )
    by_total = sorted(
        chats,
        key=lambda c: (-c.total_messages, -c.my_messages, c.title),
    )
    personal = [c for c in by_me if c.chat_type == ChatType.PERSONAL]
    groups = [c for c in by_me if c.chat_type == ChatType.GROUP]

    bal_cands = [c for c in personal if c.total_messages >= 50] or [c for c in personal if c.total_messages >= 10]
    most_balanced = (
        min(bal_cands, key=lambda c: (abs(c.my_share - 0.5), -c.total_messages))
        if bal_cands
        else None
    )
    init_me_cands = [c for c in personal if c.initiated_by_me > 0]
    most_init_me = max(init_me_cands, key=lambda c: (c.initiated_by_me, c.my_messages)) if init_me_cands else None
    init_oth_cands = [c for c in personal if c.initiated_by_other > 0]
    most_init_other = max(init_oth_cands, key=lambda c: (c.initiated_by_other, c.other_messages)) if init_oth_cands else None
    night_cands = [c for c in by_me if c.chat_type != ChatType.SAVED and c.night_messages > 0]
    night_comp = max(night_cands, key=lambda c: (c.night_messages, c.my_messages)) if night_cands else None
    resp_cands = [c for c in personal if c.other_median_reply_sec is not None]
    fastest_resp = min(resp_cands, key=lambda c: (c.other_median_reply_sec or 1e9, -c.total_messages)) if resp_cands else None

    peak_hour = max(range(24), key=lambda h: hourly[h]) if any(hourly) else 12
    night_cnt = sum(hourly[0:6])
    night_pct = round(night_cnt / my_msgs * 100, 1) if my_msgs else 0.0
    busiest_wd = max(range(7), key=lambda i: weekday[i]) if any(weekday) else 0
    quietest_wd = min(range(7), key=lambda i: weekday[i]) if any(weekday) else 0
    weekend_pct = round((weekday[5] + weekday[6]) / my_msgs * 100, 1) if my_msgs else 0.0
    busiest_m = max(range(12), key=lambda i: monthly[i]) + 1 if any(monthly) else 1
    quietest_m = min(range(12), key=lambda i: monthly[i]) + 1 if any(monthly) else 1

    laugh_code = str(d.get("ls") or "")
    favorite_laugh = _LAUGH_LABELS.get(laugh_code) if laugh_code else None

    raw_media = d.get("mc")
    media_counts = {str(k): _int_val(v) for k, v in raw_media.items()} if isinstance(raw_media, dict) else {}

    owner_name = str(d.get("n") or "").strip() or fallback_owner_name
    my_med_raw = d.get("mr")
    my_med_sec = round(float(my_med_raw), 1) if isinstance(my_med_raw, (int, float)) else None

    rec_date = str(d["rd"]) if d.get("rd") else None
    rec_cnt = _int_val(d.get("rc"))
    rec_chat = str(d["rt"]) if d.get("rt") else None

    daily_counts = {rec_date: rec_cnt} if rec_date and rec_cnt > 0 else {}

    report = YearWrappedReport(
        year=year,
        owner_name=owner_name,
        source_kind="webapp_send_data",
        total_messages_all=total_all,
        my_messages=my_msgs,
        incoming_messages=incoming,
        my_share_pct=my_share_pct,
        active_chats_total=_int_val(d.get("ac"), len(chats)),
        personal_chats_count=_int_val(d.get("pc"), len(personal)),
        group_chats_count=_int_val(d.get("gc"), len(groups)),
        saved_messages_count=_int_val(d.get("sc")),
        channel_messages_skipped=_int_val(d.get("cs")),
        bot_messages_skipped=_int_val(d.get("bs")),
        total_words=total_words,
        total_chars=total_chars,
        book_comparison=book_comparison(total_words),
        active_days=_int_val(d.get("ad")),
        total_days_in_year=366 if _is_leap_year(year) else 365,
        max_streak_days=_int_val(d.get("ms")),
        longest_detox_days=_int_val(d.get("ld")),
        longest_detox_range=str(d["dr"]) if d.get("dr") else None,
        top_chat_by_me=by_me[0] if by_me else None,
        top_chat_by_total=by_total[0] if by_total else None,
        top_personal_chats=personal[:5],
        top_group_chats=groups[:5],
        top_chats_all=by_me[:15],
        most_balanced_chat=most_balanced,
        most_initiated_by_me=most_init_me,
        most_initiated_by_other=most_init_other,
        night_companion_chat=night_comp,
        top_word=top_words[0] if top_words else None,
        top_words=top_words[:10],
        top_phrases=top_phrases[:5],
        unique_words_count=_int_val(d.get("uw")),
        lexical_diversity_per_1k=round(_float_val(d.get("lx")), 1),
        longest_meaningful_word=str(d["lw"]) if d.get("lw") else None,
        favorite_laugh_style=favorite_laugh,
        top_emojis=top_emojis[:6],
        top_reactions=top_reactions[:6],
        peak_hour=peak_hour,
        chronotype=determine_chronotype(hourly),
        hourly_counts=hourly,
        night_messages_count=night_cnt,
        night_messages_pct=night_pct,
        weekday_counts=weekday,
        busiest_weekday=busiest_wd,
        quietest_weekday=quietest_wd,
        weekend_share_pct=weekend_pct,
        monthly_counts=monthly,
        busiest_month=busiest_m,
        quietest_month=quietest_m,
        record_day_date=rec_date,
        record_day_count=rec_cnt,
        record_day_top_chat=rec_chat,
        daily_counts=daily_counts,
        media_counts=media_counts,
        voice_count=_int_val(d.get("vc")),
        video_note_count=_int_val(d.get("vn")),
        voice_total_seconds=_int_val(d.get("vs")),
        max_voice_seconds=_int_val(d.get("mv")),
        calls_count=_int_val(d.get("cc")),
        calls_total_seconds=_int_val(d.get("ct")),
        stickers_count=_int_val(d.get("st")),
        top_sticker_emojis=top_sticker_emojis[:5],
        avg_words_per_msg=avg_words,
        avg_chars_per_msg=avg_chars,
        messaging_style_label=style_label,
        longest_message_chars=_int_val(d.get("lmc")),
        longest_message_words=_int_val(d.get("lmw")),
        longest_message_chat=str(d["lmt"]) if d.get("lmt") else None,
        question_messages_count=_int_val(d.get("qm")),
        exclamation_messages_count=_int_val(d.get("xm")),
        replies_count=_int_val(d.get("rp")),
        edited_count=_int_val(d.get("ed")),
        my_median_reply_sec=my_med_sec,
        fastest_responder_chat=fastest_resp,
        avg_burst_length=avg_burst,
        max_burst_length=max_burst,
        forwarded_count=_int_val(d.get("fw")),
        links_count=_int_val(d.get("ln")),
        top_domains=top_domains[:5],
    )
    report.archetype = determine_archetype(report)
    report.badges = compute_badges(report)
    return report
