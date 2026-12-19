"""Streaming multi-year Year Wrapped analytics engine."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import median

from tg_wrapped.analytics.persona import (
    book_comparison,
    compute_badges,
    determine_archetype,
    determine_chronotype,
)
from tg_wrapped.analytics.text_nlp import (
    detect_laugh_styles,
    extract_domains,
    extract_emojis,
    extract_sentence_bigrams,
    group_word_frequencies,
    is_meaningful_longest_candidate,
    is_stop_word,
    tokenize_words,
)
from tg_wrapped.models import (
    ChatMeta,
    ChatSummary,
    ChatType,
    DomainStat,
    EmojiStat,
    MediaType,
    MultiYearResult,
    NormalizedMessage,
    PhraseStat,
    WordStat,
    YearWrappedReport,
)

INITIATION_GAP_SECONDS = 4 * 3600  # 4 hours
MAX_REPLY_GAP_SECONDS = 8 * 3600  # 8 hours (ignore sleep gaps)
BURST_GAP_SECONDS = 120  # 2 minutes


def _is_leap_year(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _compute_streaks_and_detox(year: int, active_dates: set[date]) -> tuple[int, int, str | None]:
    """Compute max consecutive active days and longest zero-message gap within the year."""
    if not active_dates:
        return 0, 0, None

    sorted_dates = sorted(active_dates)
    max_streak = 1
    cur_streak = 1
    for i in range(1, len(sorted_dates)):
        if (sorted_dates[i] - sorted_dates[i - 1]).days == 1:
            cur_streak += 1
            if cur_streak > max_streak:
                max_streak = cur_streak
        else:
            cur_streak = 1

    longest_gap = 0
    gap_range: str | None = None
    for i in range(1, len(sorted_dates)):
        delta = (sorted_dates[i] - sorted_dates[i - 1]).days - 1
        if delta > longest_gap:
            longest_gap = delta
            start_d = sorted_dates[i - 1] + timedelta(days=1)
            end_d = sorted_dates[i] - timedelta(days=1)
            gap_range = f"{start_d.strftime('%d.%m')}–{end_d.strftime('%d.%m')}"

    return max_streak, longest_gap, gap_range


@dataclass(slots=True)
class _ChatAccumulator:
    meta: ChatMeta
    my_messages: int = 0
    other_messages: int = 0
    total_messages: int = 0
    night_messages: int = 0
    initiated_by_me: int = 0
    initiated_by_other: int = 0
    voice_seconds: int = 0
    media_count: int = 0
    monthly_my: list[int] = field(default_factory=lambda: [0] * 12)
    word_counts: Counter[str] = field(default_factory=Counter)
    my_reply_deltas: list[float] = field(default_factory=list)
    other_reply_deltas: list[float] = field(default_factory=list)


class YearAggregator:
    """Single-year streaming aggregator that collects metrics chat-by-chat."""

    def __init__(self, year: int, source_kind: str = "export") -> None:
        self.year = year
        self.source_kind = source_kind

        self.total_messages_all = 0
        self.my_messages = 0
        self.incoming_messages = 0
        self.saved_messages_count = 0
        self.channel_messages_skipped = 0
        self.bot_messages_skipped = 0

        self.total_words = 0
        self.total_chars = 0
        self.longest_meaningful_word: str | None = None
        self.longest_message_chars = 0
        self.longest_message_words = 0
        self.longest_message_chat: str | None = None

        self.question_messages_count = 0
        self.exclamation_messages_count = 0
        self.replies_count = 0
        self.edited_count = 0
        self.forwarded_count = 0
        self.links_count = 0

        self.voice_count = 0
        self.video_note_count = 0
        self.voice_total_seconds = 0
        self.max_voice_seconds = 0
        self.calls_count = 0
        self.calls_total_seconds = 0
        self.stickers_count = 0

        self.hourly_counts = [0] * 24
        self.weekday_counts = [0] * 7
        self.monthly_counts = [0] * 12
        self.daily_counts: dict[str, int] = defaultdict(int)
        self.daily_chat_counts: dict[str, Counter[str]] = defaultdict(Counter)
        self.active_dates: set[date] = set()

        self.word_counts: Counter[str] = Counter()
        self.bigram_counts: Counter[str] = Counter()
        self.emoji_counts: Counter[str] = Counter()
        self.reaction_counts: Counter[str] = Counter()
        self.sticker_emoji_counts: Counter[str] = Counter()
        self.domain_counts: Counter[str] = Counter()
        self.laugh_counts: Counter[str] = Counter()
        self.media_counts: Counter[str] = Counter()

        self.burst_lengths: list[int] = []
        self.all_my_reply_deltas: list[float] = []
        self.chats: dict[str, _ChatAccumulator] = {}

    def add_chat_messages(
        self,
        meta: ChatMeta,
        messages: Iterable[NormalizedMessage],
    ) -> None:
        """Process all messages of a single chat for this year."""
        msg_list = list(messages)
        if not msg_list:
            return

        if meta.chat_type == ChatType.CHANNEL:
            self.channel_messages_skipped += len(msg_list)
            return
        if meta.chat_type == ChatType.BOT:
            self.bot_messages_skipped += len(msg_list)
            return

        # Ensure chronological order within the chat (handles both Desktop asc & Telethon desc)
        if len(msg_list) > 1:
            is_sorted = all(
                msg_list[i].timestamp <= msg_list[i + 1].timestamp
                for i in range(len(msg_list) - 1)
            )
            if not is_sorted:
                msg_list.sort(key=lambda m: m.timestamp)

        acc = self.chats.get(meta.chat_id)
        if acc is None:
            acc = _ChatAccumulator(meta=meta)
            self.chats[meta.chat_id] = acc

        prev_any_ts: datetime | None = None
        prev_any_owner: bool | None = None
        prev_my_ts: datetime | None = None
        cur_burst = 0

        for msg in msg_list:
            if msg.is_service_call:
                if msg.is_from_owner or meta.chat_type == ChatType.PERSONAL:
                    self.calls_count += 1
                    self.calls_total_seconds += max(0, msg.duration_seconds)
                continue

            acc.total_messages += 1
            self.total_messages_all += 1

            # Reactions from all participants in user's chats
            for rx_emoji, rx_cnt in msg.reactions:
                if rx_emoji and rx_cnt > 0:
                    self.reaction_counts[rx_emoji] += rx_cnt

            if not msg.is_from_owner:
                acc.other_messages += 1
                self.incoming_messages += 1

                if meta.chat_type == ChatType.PERSONAL and prev_any_ts is not None:
                    gap = (msg.timestamp - prev_any_ts).total_seconds()
                    if gap >= INITIATION_GAP_SECONDS:
                        acc.initiated_by_other += 1
                    if prev_any_owner is True and 0 < gap <= MAX_REPLY_GAP_SECONDS:
                        acc.other_reply_deltas.append(gap)
                elif meta.chat_type == ChatType.PERSONAL and prev_any_ts is None:
                    acc.initiated_by_other += 1

                prev_any_ts = msg.timestamp
                prev_any_owner = False
                continue

            # Owner's outgoing message
            acc.my_messages += 1
            self.my_messages += 1

            if meta.chat_type == ChatType.SAVED:
                self.saved_messages_count += 1

            # Personal chat initiation & reply speed
            if meta.chat_type == ChatType.PERSONAL:
                if prev_any_ts is None:
                    acc.initiated_by_me += 1
                else:
                    gap = (msg.timestamp - prev_any_ts).total_seconds()
                    if gap >= INITIATION_GAP_SECONDS:
                        acc.initiated_by_me += 1
                    if prev_any_owner is False and 0 < gap <= MAX_REPLY_GAP_SECONDS:
                        acc.my_reply_deltas.append(gap)
                        self.all_my_reply_deltas.append(gap)

            # Burst tracking for owner's consecutive messages
            if prev_my_ts is not None and (msg.timestamp - prev_my_ts).total_seconds() <= BURST_GAP_SECONDS:
                cur_burst += 1
            else:
                if cur_burst > 0:
                    self.burst_lengths.append(cur_burst)
                cur_burst = 1
            prev_my_ts = msg.timestamp
            prev_any_ts = msg.timestamp
            prev_any_owner = True

            # Temporal distributions
            ts = msg.timestamp
            self.hourly_counts[ts.hour] += 1
            self.weekday_counts[ts.weekday()] += 1
            self.monthly_counts[ts.month - 1] += 1
            acc.monthly_my[ts.month - 1] += 1
            if ts.hour < 6:
                acc.night_messages += 1

            d = ts.date()
            self.active_dates.add(d)
            d_str = d.isoformat()
            self.daily_counts[d_str] += 1
            self.daily_chat_counts[d_str][meta.title] += 1

            # Flags
            if msg.is_forwarded:
                self.forwarded_count += 1
            if msg.is_reply:
                self.replies_count += 1
            if msg.is_edited:
                self.edited_count += 1

            # Media breakdown
            mtype = msg.media_type
            if mtype == MediaType.NONE:
                self.media_counts["text"] += 1
            else:
                self.media_counts[mtype.value] += 1
                acc.media_count += 1

            if mtype == MediaType.VOICE:
                self.voice_count += 1
                dur = max(0, msg.duration_seconds)
                self.voice_total_seconds += dur
                acc.voice_seconds += dur
                if dur > self.max_voice_seconds:
                    self.max_voice_seconds = dur
            elif mtype == MediaType.VIDEO_NOTE:
                self.video_note_count += 1
                dur = max(0, msg.duration_seconds)
                self.voice_total_seconds += dur
                acc.voice_seconds += dur
                if dur > self.max_voice_seconds:
                    self.max_voice_seconds = dur
            elif mtype == MediaType.STICKER:
                self.stickers_count += 1
                if msg.sticker_emoji:
                    self.sticker_emoji_counts[msg.sticker_emoji] += 1

            # Text & NLP
            text = msg.text or ""
            if text:
                text_len = len(text)
                self.total_chars += text_len
                if "?" in text:
                    self.question_messages_count += 1
                if "!" in text:
                    self.exclamation_messages_count += 1

                tokens = tokenize_words(text)
                word_cnt = len(tokens)
                self.total_words += word_cnt

                if text_len > self.longest_message_chars:
                    self.longest_message_chars = text_len
                    self.longest_message_words = word_cnt
                    self.longest_message_chat = meta.title

                for tok in tokens:
                    self.word_counts[tok] += 1
                    if not is_stop_word(tok):
                        acc.word_counts[tok] += 1
                    if is_meaningful_longest_candidate(tok):
                        if (
                            self.longest_meaningful_word is None
                            or len(tok) > len(self.longest_meaningful_word)
                        ):
                            self.longest_meaningful_word = tok

                for bg in extract_sentence_bigrams(text):
                    self.bigram_counts[bg] += 1

                for em in extract_emojis(text):
                    self.emoji_counts[em] += 1

                for style, cnt in detect_laugh_styles(text).items():
                    self.laugh_counts[style] += cnt

            domains = extract_domains(text, msg.links)
            if domains:
                self.links_count += len(domains)
                for dom in domains:
                    self.domain_counts[dom] += 1

        if cur_burst > 0:
            self.burst_lengths.append(cur_burst)

    def build_report(self, owner_name: str | None = None) -> YearWrappedReport:
        """Finalize and return the complete YearWrappedReport."""
        total_days_in_year = 366 if _is_leap_year(self.year) else 365
        my_share_pct = (
            round(self.my_messages / self.total_messages_all * 100, 1)
            if self.total_messages_all > 0
            else 0.0
        )
        max_streak, longest_detox, detox_range = _compute_streaks_and_detox(
            self.year, self.active_dates
        )

        # Build per-chat summaries
        all_summaries: list[ChatSummary] = []
        personal_count = 0
        group_count = 0
        active_chats_total = 0

        for acc in self.chats.values():
            if acc.total_messages == 0:
                continue
            active_chats_total += 1
            if acc.meta.chat_type == ChatType.PERSONAL:
                personal_count += 1
            elif acc.meta.chat_type == ChatType.GROUP:
                group_count += 1

            top_chat_word = None
            if acc.word_counts:
                grouped_chat_words = group_word_frequencies(acc.word_counts, top_n=1)
                if grouped_chat_words:
                    top_chat_word = grouped_chat_words[0][0]

            peak_m = (
                max(range(12), key=lambda m: acc.monthly_my[m]) + 1
                if sum(acc.monthly_my) > 0
                else None
            )

            all_summaries.append(
                ChatSummary(
                    chat_id=acc.meta.chat_id,
                    title=acc.meta.title,
                    chat_type=acc.meta.chat_type,
                    my_messages=acc.my_messages,
                    other_messages=acc.other_messages,
                    total_messages=acc.total_messages,
                    my_share=(
                        round(acc.my_messages / acc.total_messages, 4)
                        if acc.total_messages > 0
                        else 0.0
                    ),
                    top_word=top_chat_word,
                    peak_month=peak_m,
                    night_messages=acc.night_messages,
                    initiated_by_me=acc.initiated_by_me,
                    initiated_by_other=acc.initiated_by_other,
                    my_median_reply_sec=(
                        round(median(acc.my_reply_deltas), 1)
                        if acc.my_reply_deltas
                        else None
                    ),
                    other_median_reply_sec=(
                        round(median(acc.other_reply_deltas), 1)
                        if acc.other_reply_deltas
                        else None
                    ),
                    voice_seconds=acc.voice_seconds,
                    media_count=acc.media_count,
                )
            )

        by_me = sorted(
            [c for c in all_summaries if c.my_messages > 0],
            key=lambda c: (-c.my_messages, -c.total_messages, c.title),
        )
        by_total = sorted(
            all_summaries,
            key=lambda c: (-c.total_messages, -c.my_messages, c.title),
        )
        personal_chats = [c for c in by_me if c.chat_type == ChatType.PERSONAL]
        group_chats = [c for c in by_me if c.chat_type == ChatType.GROUP]

        # Most balanced personal chat (closest to 50/50)
        balanced_candidates = [c for c in personal_chats if c.total_messages >= 50]
        if not balanced_candidates:
            balanced_candidates = [c for c in personal_chats if c.total_messages >= 10]
        most_balanced = (
            min(balanced_candidates, key=lambda c: (abs(c.my_share - 0.5), -c.total_messages))
            if balanced_candidates
            else None
        )

        # Initiators
        init_me_candidates = [c for c in personal_chats if c.initiated_by_me > 0]
        most_init_me = (
            max(init_me_candidates, key=lambda c: (c.initiated_by_me, c.my_messages))
            if init_me_candidates
            else None
        )
        init_other_candidates = [c for c in personal_chats if c.initiated_by_other > 0]
        most_init_other = (
            max(init_other_candidates, key=lambda c: (c.initiated_by_other, c.other_messages))
            if init_other_candidates
            else None
        )

        # Night companion
        night_candidates = [
            c for c in by_me if c.chat_type != ChatType.SAVED and c.night_messages > 0
        ]
        night_companion = (
            max(night_candidates, key=lambda c: (c.night_messages, c.my_messages))
            if night_candidates
            else None
        )

        # Fastest responder to owner
        responder_candidates = [
            c
            for c in personal_chats
            if c.other_median_reply_sec is not None
            and len(self.chats[c.chat_id].other_reply_deltas) >= 10
        ]
        if not responder_candidates:
            responder_candidates = [
                c for c in personal_chats if c.other_median_reply_sec is not None
            ]
        fastest_responder = (
            min(responder_candidates, key=lambda c: (c.other_median_reply_sec or 1e9, -c.total_messages))
            if responder_candidates
            else None
        )

        # Vocabulary
        grouped_words = group_word_frequencies(self.word_counts, top_n=15)
        top_words = [WordStat(word=w, count=c) for w, c in grouped_words]
        top_word = top_words[0] if top_words else None
        top_phrases = [
            PhraseStat(phrase=p, count=c) for p, c in self.bigram_counts.most_common(5)
        ]
        unique_words = len(self.word_counts)
        lex_div = (
            round(unique_words / (self.total_words / 1000), 1)
            if self.total_words >= 50
            else float(unique_words)
        )

        laugh_labels = {
            "ahaha": "«ахах / хаха»",
            "lol": "«лол / кек / ору»",
            "brackets": "Скобочки ))))",
            "emoji": "Эмодзи 😂🤣",
        }
        favorite_laugh = None
        if self.laugh_counts:
            top_laugh_key, _ = self.laugh_counts.most_common(1)[0]
            favorite_laugh = laugh_labels.get(top_laugh_key, top_laugh_key)

        top_emojis = [EmojiStat(emoji=e, count=c) for e, c in self.emoji_counts.most_common(6)]
        top_reactions = [
            EmojiStat(emoji=e, count=c) for e, c in self.reaction_counts.most_common(6)
        ]
        top_sticker_emojis = [
            EmojiStat(emoji=e, count=c) for e, c in self.sticker_emoji_counts.most_common(5)
        ]
        top_domains = [
            DomainStat(domain=d, count=c) for d, c in self.domain_counts.most_common(5)
        ]

        # Biorhythms
        peak_hour = (
            max(range(24), key=lambda h: self.hourly_counts[h])
            if sum(self.hourly_counts) > 0
            else 12
        )
        night_count = sum(self.hourly_counts[0:6])
        night_pct = round(night_count / self.my_messages * 100, 1) if self.my_messages else 0.0
        busiest_wd = (
            max(range(7), key=lambda d: self.weekday_counts[d])
            if sum(self.weekday_counts) > 0
            else 0
        )
        quietest_wd = (
            min(range(7), key=lambda d: self.weekday_counts[d])
            if sum(self.weekday_counts) > 0
            else 0
        )
        weekend_msgs = self.weekday_counts[5] + self.weekday_counts[6]
        weekend_pct = round(weekend_msgs / self.my_messages * 100, 1) if self.my_messages else 0.0

        busiest_m = (
            max(range(12), key=lambda m: self.monthly_counts[m]) + 1
            if sum(self.monthly_counts) > 0
            else 1
        )
        quietest_m = (
            min(range(12), key=lambda m: self.monthly_counts[m]) + 1
            if sum(self.monthly_counts) > 0
            else 1
        )

        record_date: str | None = None
        record_cnt = 0
        record_chat: str | None = None
        if self.daily_counts:
            record_date, record_cnt = max(
                self.daily_counts.items(), key=lambda item: (item[1], item[0])
            )
            day_chats = self.daily_chat_counts.get(record_date)
            if day_chats:
                record_chat = day_chats.most_common(1)[0][0]

        # Style & bursts
        avg_words = round(self.total_words / self.my_messages, 1) if self.my_messages else 0.0
        avg_chars = round(self.total_chars / self.my_messages, 1) if self.my_messages else 0.0
        avg_burst = round(sum(self.burst_lengths) / len(self.burst_lengths), 2) if self.burst_lengths else 1.0
        max_burst = max(self.burst_lengths) if self.burst_lengths else 1

        if avg_burst >= 2.5 or avg_words < 5.0:
            style_label = "Пулемётчик (короткие быстрые реплики)"
        elif avg_words >= 13.0:
            style_label = "Писатель лонгридов"
        else:
            style_label = "Сбалансированный"

        my_median_reply = (
            round(median(self.all_my_reply_deltas), 1)
            if self.all_my_reply_deltas
            else None
        )

        report = YearWrappedReport(
            year=self.year,
            owner_name=owner_name,
            source_kind=self.source_kind,
            total_messages_all=self.total_messages_all,
            my_messages=self.my_messages,
            incoming_messages=self.incoming_messages,
            my_share_pct=my_share_pct,
            active_chats_total=active_chats_total,
            personal_chats_count=personal_count,
            group_chats_count=group_count,
            saved_messages_count=self.saved_messages_count,
            channel_messages_skipped=self.channel_messages_skipped,
            bot_messages_skipped=self.bot_messages_skipped,
            total_words=self.total_words,
            total_chars=self.total_chars,
            book_comparison=book_comparison(self.total_words),
            active_days=len(self.active_dates),
            total_days_in_year=total_days_in_year,
            max_streak_days=max_streak,
            longest_detox_days=longest_detox,
            longest_detox_range=detox_range,
            top_chat_by_me=by_me[0] if by_me else None,
            top_chat_by_total=by_total[0] if by_total else None,
            top_personal_chats=personal_chats[:5],
            top_group_chats=group_chats[:5],
            top_chats_all=by_me[:15],
            most_balanced_chat=most_balanced,
            most_initiated_by_me=most_init_me,
            most_initiated_by_other=most_init_other,
            night_companion_chat=night_companion,
            top_word=top_word,
            top_words=top_words[:10],
            top_phrases=top_phrases,
            unique_words_count=unique_words,
            lexical_diversity_per_1k=lex_div,
            longest_meaningful_word=self.longest_meaningful_word,
            laugh_counts=dict(self.laugh_counts),
            favorite_laugh_style=favorite_laugh,
            top_emojis=top_emojis,
            top_reactions=top_reactions,
            peak_hour=peak_hour,
            chronotype=determine_chronotype(self.hourly_counts),
            hourly_counts=list(self.hourly_counts),
            night_messages_count=night_count,
            night_messages_pct=night_pct,
            weekday_counts=list(self.weekday_counts),
            busiest_weekday=busiest_wd,
            quietest_weekday=quietest_wd,
            weekend_share_pct=weekend_pct,
            monthly_counts=list(self.monthly_counts),
            busiest_month=busiest_m,
            quietest_month=quietest_m,
            record_day_date=record_date,
            record_day_count=record_cnt,
            record_day_top_chat=record_chat,
            daily_counts=dict(self.daily_counts),
            media_counts=dict(self.media_counts),
            voice_count=self.voice_count,
            video_note_count=self.video_note_count,
            voice_total_seconds=self.voice_total_seconds,
            max_voice_seconds=self.max_voice_seconds,
            calls_count=self.calls_count,
            calls_total_seconds=self.calls_total_seconds,
            stickers_count=self.stickers_count,
            top_sticker_emojis=top_sticker_emojis,
            avg_words_per_msg=avg_words,
            avg_chars_per_msg=avg_chars,
            messaging_style_label=style_label,
            longest_message_chars=self.longest_message_chars,
            longest_message_words=self.longest_message_words,
            longest_message_chat=self.longest_message_chat,
            question_messages_count=self.question_messages_count,
            exclamation_messages_count=self.exclamation_messages_count,
            replies_count=self.replies_count,
            edited_count=self.edited_count,
            my_median_reply_sec=my_median_reply,
            fastest_responder_chat=fastest_responder,
            avg_burst_length=avg_burst,
            max_burst_length=max_burst,
            forwarded_count=self.forwarded_count,
            links_count=self.links_count,
            top_domains=top_domains,
        )

        report.archetype = determine_archetype(report)
        report.badges = compute_badges(report)
        return report


class MultiYearAnalyzer:
    """Partitions incoming chat message streams into per-year aggregators in a single pass."""

    def __init__(
        self,
        target_year: int | None = None,
        max_years: int = 5,
        source_kind: str = "export",
    ) -> None:
        self.target_year = target_year
        self.max_years = max_years
        self.source_kind = source_kind
        self.aggregators: dict[int, YearAggregator] = {}
        self.year_message_counts: Counter[int] = Counter()

    def process_chat(self, meta: ChatMeta, messages: Iterable[NormalizedMessage]) -> None:
        """Partition one chat's messages by year and feed the corresponding YearAggregator."""
        by_year: dict[int, list[NormalizedMessage]] = defaultdict(list)
        for msg in messages:
            y = msg.timestamp.year
            if y < 2013 or y > 2100:
                continue
            if self.target_year is not None and y != self.target_year:
                if not msg.is_service_call and meta.chat_type not in (ChatType.CHANNEL, ChatType.BOT):
                    self.year_message_counts[y] += 1
                continue
            by_year[y].append(msg)
            if not msg.is_service_call and meta.chat_type not in (ChatType.CHANNEL, ChatType.BOT):
                self.year_message_counts[y] += 1

        for y, year_msgs in by_year.items():
            agg = self.aggregators.get(y)
            if agg is None:
                # Keep memory bounded if export spans > max_years
                if len(self.aggregators) >= self.max_years:
                    oldest = min(self.aggregators)
                    if y > oldest:
                        del self.aggregators[oldest]
                    else:
                        continue
                agg = YearAggregator(year=y, source_kind=self.source_kind)
                self.aggregators[y] = agg
            agg.add_chat_messages(meta, year_msgs)

    def finalize(
        self,
        owner_id: str | None = None,
        owner_name: str | None = None,
    ) -> MultiYearResult:
        """Build final reports for all aggregated years."""
        reports: dict[int, YearWrappedReport] = {}
        for y in sorted(self.aggregators, reverse=True):
            agg = self.aggregators[y]
            if agg.total_messages_all > 0 or agg.my_messages > 0 or agg.calls_count > 0:
                reports[y] = agg.build_report(owner_name=owner_name)
        return MultiYearResult(
            reports=reports,
            available_years=dict(sorted(self.year_message_counts.items(), reverse=True)),
            owner_id=owner_id,
            owner_name=owner_name,
            source_kind=self.source_kind,
        )


def analyze_stream(
    chats: Iterable[tuple[ChatMeta, Iterable[NormalizedMessage]]],
    *,
    target_year: int | None = None,
    max_years: int = 5,
    owner_id: str | None = None,
    owner_name: str | None = None,
    source_kind: str = "export",
) -> MultiYearResult:
    """Convenience helper to analyze an entire stream of (ChatMeta, messages)."""
    analyzer = MultiYearAnalyzer(
        target_year=target_year,
        max_years=max_years,
        source_kind=source_kind,
    )
    for meta, msgs in chats:
        analyzer.process_chat(meta, msgs)
    return analyzer.finalize(owner_id=owner_id, owner_name=owner_name)
