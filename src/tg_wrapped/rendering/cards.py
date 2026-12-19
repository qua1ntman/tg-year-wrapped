"""Designer Pillow PNG story cards (1080x1350) for Telegram Year Wrapped."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFilter

from tg_wrapped.models import YearWrappedReport
from tg_wrapped.rendering.fonts import get_font, sanitize_for_card, text_width, truncate_text, wrap_text

CARD_W = 1080
CARD_H = 1350
PAD_X = 64

CARD_NAMES: tuple[str, ...] = (
    "card_1_overview.png",
    "card_2_chats.png",
    "card_3_words.png",
    "card_4_rhythm.png",
    "card_5_persona.png",
)

_MONTHS_SHORT = [
    "Янв", "Фев", "Мар", "Апр", "Май", "Июн",
    "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек",
]
_WEEKDAYS_RU = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]


@dataclass(frozen=True)
class _Palette:
    bg_top: tuple[int, int, int]
    bg_bottom: tuple[int, int, int]
    glow_a: tuple[int, int, int, int]
    glow_b: tuple[int, int, int, int]
    accent: tuple[int, int, int]
    accent_soft: tuple[int, int, int]
    card_bg: tuple[int, int, int, int]
    card_border: tuple[int, int, int, int]


_PALETTES: dict[int, _Palette] = {
    0: _Palette(
        bg_top=(14, 18, 48),
        bg_bottom=(30, 18, 72),
        glow_a=(88, 101, 242, 90),
        glow_b=(56, 189, 248, 70),
        accent=(96, 165, 250),
        accent_soft=(167, 139, 250),
        card_bg=(255, 255, 255, 20),
        card_border=(255, 255, 255, 42),
    ),
    1: _Palette(
        bg_top=(9, 32, 38),
        bg_bottom=(14, 48, 66),
        glow_a=(16, 185, 129, 85),
        glow_b=(56, 189, 248, 70),
        accent=(52, 211, 153),
        accent_soft=(56, 189, 248),
        card_bg=(255, 255, 255, 20),
        card_border=(255, 255, 255, 40),
    ),
    2: _Palette(
        bg_top=(42, 14, 52),
        bg_bottom=(24, 18, 62),
        glow_a=(236, 72, 153, 88),
        glow_b=(168, 85, 247, 78),
        accent=(244, 114, 182),
        accent_soft=(192, 132, 252),
        card_bg=(255, 255, 255, 20),
        card_border=(255, 255, 255, 42),
    ),
    3: _Palette(
        bg_top=(18, 22, 54),
        bg_bottom=(46, 26, 44),
        glow_a=(245, 158, 11, 82),
        glow_b=(99, 102, 241, 78),
        accent=(251, 191, 36),
        accent_soft=(129, 140, 248),
        card_bg=(255, 255, 255, 20),
        card_border=(255, 255, 255, 42),
    ),
    4: _Palette(
        bg_top=(20, 20, 38),
        bg_bottom=(48, 34, 24),
        glow_a=(251, 191, 36, 85),
        glow_b=(244, 63, 94, 70),
        accent=(250, 204, 21),
        accent_soft=(251, 146, 60),
        card_bg=(255, 255, 255, 20),
        card_border=(255, 255, 255, 46),
    ),
}


def _fmt_num(val: int | float) -> str:
    if isinstance(val, float):
        return f"{val:,.1f}".replace(",", " ")
    return f"{val:,}".replace(",", " ")


def _create_base_canvas(palette: _Palette) -> Image.Image:
    """Create a smooth vertical gradient background with soft blurred glow orbs."""
    grad = Image.new("RGBA", (1, CARD_H))
    gdraw = ImageDraw.Draw(grad)
    for y in range(CARD_H):
        t = y / (CARD_H - 1)
        r = int(palette.bg_top[0] * (1 - t) + palette.bg_bottom[0] * t)
        g = int(palette.bg_top[1] * (1 - t) + palette.bg_bottom[1] * t)
        b = int(palette.bg_top[2] * (1 - t) + palette.bg_bottom[2] * t)
        gdraw.point((0, y), fill=(r, g, b, 255))
    bg = grad.resize((CARD_W, CARD_H), resample=Image.Resampling.BILINEAR)

    glow_layer = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(glow_layer)
    odraw.ellipse((-120, -80, 620, 660), fill=palette.glow_a)
    odraw.ellipse((500, 720, 1220, 1440), fill=palette.glow_b)
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=95))

    return Image.alpha_composite(bg, glow_layer)


def _draw_glass_panel(
    canvas: Image.Image,
    xy: tuple[int, int, int, int],
    palette: _Palette,
    radius: int = 28,
    fill_override: tuple[int, int, int, int] | None = None,
) -> None:
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.rounded_rectangle(
        xy,
        radius=radius,
        fill=fill_override or palette.card_bg,
        outline=palette.card_border,
        width=2,
    )
    composited = Image.alpha_composite(canvas, overlay)
    canvas.paste(composited)


def _draw_header(
    draw: ImageDraw.ImageDraw,
    palette: _Palette,
    kicker: str,
    title: str,
    year: int,
) -> int:
    f_kicker = get_font("semibold", 24)
    f_title = get_font("bold", 54)
    f_year = get_font("bold", 26)

    draw.text((PAD_X, 58), sanitize_for_card(kicker).upper(), font=f_kicker, fill=palette.accent)
    # Year pill top-right
    yr_str = str(year)
    yr_w = text_width(draw, yr_str, f_year)
    pill_w = int(yr_w + 40)
    pill_x0 = CARD_W - PAD_X - pill_w
    draw.rounded_rectangle((pill_x0, 52, CARD_W - PAD_X, 98), radius=20, outline=palette.accent, width=2)
    draw.text((pill_x0 + 20, 59), yr_str, font=f_year, fill=palette.accent)

    draw.text((PAD_X, 102), truncate_text(draw, title, f_title, CARD_W - 2 * PAD_X), font=f_title, fill=(255, 255, 255))
    return 184


def _draw_footer(draw: ImageDraw.ImageDraw, palette: _Palette, year: int, page_num: int) -> None:
    f_foot = get_font("semibold", 22)
    draw.line((PAD_X, CARD_H - 96, CARD_W - PAD_X, CARD_H - 96), fill=(255, 255, 255, 40), width=1)
    draw.text((PAD_X, CARD_H - 72), f"TELEGRAM WRAPPED  {year}", font=f_foot, fill=(184, 196, 224))
    right_lbl = f"{page_num} / 5"
    rw = text_width(draw, right_lbl, f_foot)
    draw.text((CARD_W - PAD_X - rw, CARD_H - 72), right_lbl, font=f_foot, fill=palette.accent)


def _render_card_1(report: YearWrappedReport) -> Image.Image:
    pal = _PALETTES[0]
    img = _create_base_canvas(pal)
    draw = ImageDraw.Draw(img)

    y = _draw_header(draw, pal, "ТВОЙ ГОД В ЦИФРАХ", "Главный масштаб", report.year)

    # Hero card
    _draw_glass_panel(img, (PAD_X, y + 12, CARD_W - PAD_X, y + 340), pal, radius=34)
    draw = ImageDraw.Draw(img)
    f_label = get_font("semibold", 26)
    f_hero = get_font("bold", 112)
    f_sub = get_font("regular", 26)

    draw.text((PAD_X + 40, y + 46), "Сообщений отправлено тобой", font=f_label, fill=(198, 210, 238))
    hero_val = _fmt_num(report.my_messages)
    draw.text((PAD_X + 36, y + 96), hero_val, font=f_hero, fill=(255, 255, 255))
    sub_line = (
        f"Всего в чатах: {_fmt_num(report.total_messages_all)}  |  "
        f"Твоя доля: {report.my_share_pct:.1f}%"
    )
    draw.text((PAD_X + 40, y + 252), sub_line, font=f_sub, fill=pal.accent)

    # 2x2 grid
    grid_y = y + 372
    gap = 24
    box_w = (CARD_W - 2 * PAD_X - gap) // 2
    box_h = 216
    cells = [
        ("Активных чатов", _fmt_num(report.active_chats_total), f"Личных: {report.personal_chats_count}  |  Групп: {report.group_chats_count}"),
        ("Слов написано", _fmt_num(report.total_words), f"{_fmt_num(report.total_chars)} символов"),
        ("Активных дней", f"{report.active_days} / {report.total_days_in_year}", f"Охват {round(report.active_days / max(1, report.total_days_in_year) * 100)}% года"),
        ("Макс. стрик", f"{report.max_streak_days} дн.", f"Детокс: {report.longest_detox_days} дн."),
    ]
    f_cell_lbl = get_font("semibold", 24)
    f_cell_val = get_font("bold", 54)
    f_cell_sub = get_font("regular", 22)

    for idx, (lbl, val, sub) in enumerate(cells):
        col = idx % 2
        row = idx // 2
        x0 = PAD_X + col * (box_w + gap)
        y0 = grid_y + row * (box_h + gap)
        _draw_glass_panel(img, (x0, y0, x0 + box_w, y0 + box_h), pal, radius=26)
        draw = ImageDraw.Draw(img)
        draw.text((x0 + 30, y0 + 28), lbl, font=f_cell_lbl, fill=(184, 196, 224))
        draw.text((x0 + 30, y0 + 72), truncate_text(draw, val, f_cell_val, box_w - 60), font=f_cell_val, fill=(255, 255, 255))
        draw.text((x0 + 30, y0 + 154), truncate_text(draw, sub, f_cell_sub, box_w - 60), font=f_cell_sub, fill=pal.accent_soft)

    # Book comparison bottom banner
    ban_y = grid_y + 2 * box_h + 2 * gap + 8
    _draw_glass_panel(img, (PAD_X, ban_y, CARD_W - PAD_X, ban_y + 180), pal, radius=26)
    draw = ImageDraw.Draw(img)
    draw.text((PAD_X + 34, ban_y + 26), "ЛИТЕРАТУРНЫЙ ЭКВИВАЛЕНТ", font=get_font("semibold", 22), fill=pal.accent)
    f_book = get_font("bold", 30)
    lines = wrap_text(draw, report.book_comparison, f_book, CARD_W - 2 * PAD_X - 68, max_lines=2)
    for li, line in enumerate(lines):
        draw.text((PAD_X + 34, ban_y + 72 + li * 42), line, font=f_book, fill=(255, 255, 255))

    _draw_footer(draw, pal, report.year, 1)
    return img.convert("RGB")


def _render_card_2(report: YearWrappedReport) -> Image.Image:
    pal = _PALETTES[1]
    img = _create_base_canvas(pal)
    draw = ImageDraw.Draw(img)

    y = _draw_header(draw, pal, "КРУГ ОБЩЕНИЯ", "Главные люди и чаты", report.year)

    # Top #1 chat highlight
    _draw_glass_panel(img, (PAD_X, y + 10, CARD_W - PAD_X, y + 250), pal, radius=30)
    draw = ImageDraw.Draw(img)
    top1 = report.top_chat_by_me
    draw.text((PAD_X + 36, y + 34), "ЧАТ #1 ПО ТВОИМ СООБЩЕНИЯМ", font=get_font("semibold", 22), fill=pal.accent)
    if top1:
        f_top_name = get_font("bold", 48)
        draw.text(
            (PAD_X + 36, y + 78),
            truncate_text(draw, top1.title, f_top_name, CARD_W - 2 * PAD_X - 72),
            font=f_top_name,
            fill=(255, 255, 255),
        )
        share_all = round(top1.my_messages / max(1, report.my_messages) * 100, 1)
        sub = (
            f"Твоих: {_fmt_num(top1.my_messages)} ({share_all}% от всех твоих)  |  "
            f"Всего в чате: {_fmt_num(top1.total_messages)}"
        )
        draw.text((PAD_X + 36, y + 160), truncate_text(draw, sub, get_font("regular", 24), CARD_W - 2 * PAD_X - 72), font=get_font("regular", 24), fill=(208, 224, 232))
    else:
        draw.text((PAD_X + 36, y + 96), "Пока нет данных по чатам", font=get_font("bold", 38), fill=(255, 255, 255))

    # Top 5 personal chats bar chart
    sec_y = y + 278
    _draw_glass_panel(img, (PAD_X, sec_y, CARD_W - PAD_X, sec_y + 440), pal, radius=28)
    draw = ImageDraw.Draw(img)
    draw.text((PAD_X + 36, sec_y + 28), "ТОП-5 ЛИЧНЫХ ПЕРЕПИСОК", font=get_font("semibold", 23), fill=pal.accent)

    personal = report.top_personal_chats[:5]
    max_p = max((c.my_messages for c in personal), default=1)
    f_row = get_font("semibold", 26)
    f_cnt = get_font("bold", 26)
    bar_x0 = PAD_X + 36
    bar_max_w = CARD_W - 2 * PAD_X - 72

    if personal:
        for i, chat in enumerate(personal):
            ry = sec_y + 84 + i * 68
            label = f"{i + 1}. {sanitize_for_card(chat.title)}"
            cnt_str = _fmt_num(chat.my_messages)
            cw = text_width(draw, cnt_str, f_cnt)
            draw.text(
                (bar_x0, ry),
                truncate_text(draw, label, f_row, bar_max_w - cw - 20),
                font=f_row,
                fill=(255, 255, 255),
            )
            draw.text((bar_x0 + bar_max_w - cw, ry), cnt_str, font=f_cnt, fill=pal.accent)
            # Track & fill bar
            by = ry + 38
            draw.rounded_rectangle((bar_x0, by, bar_x0 + bar_max_w, by + 12), radius=6, fill=(255, 255, 255, 30))
            fill_w = max(16, int(bar_max_w * (chat.my_messages / max_p)))
            draw.rounded_rectangle((bar_x0, by, bar_x0 + fill_w, by + 12), radius=6, fill=pal.accent)
    else:
        draw.text((bar_x0, sec_y + 110), "Нет личных переписок за выбранный год", font=f_row, fill=(184, 196, 224))

    # Bottom two cards: Top 3 Groups + Balance 50/50
    bot_y = sec_y + 468
    half_w = (CARD_W - 2 * PAD_X - 24) // 2
    _draw_glass_panel(img, (PAD_X, bot_y, PAD_X + half_w, bot_y + 275), pal, radius=26)
    _draw_glass_panel(img, (PAD_X + half_w + 24, bot_y, CARD_W - PAD_X, bot_y + 275), pal, radius=26)
    draw = ImageDraw.Draw(img)

    draw.text((PAD_X + 30, bot_y + 26), "ТОП ГРУППЫ", font=get_font("semibold", 22), fill=pal.accent_soft)
    groups = report.top_group_chats[:3]
    if groups:
        for gi, g in enumerate(groups):
            gy = bot_y + 76 + gi * 58
            g_lbl = f"{gi + 1}. {sanitize_for_card(g.title)}"
            draw.text((PAD_X + 30, gy), truncate_text(draw, g_lbl, get_font("semibold", 23), half_w - 60), font=get_font("semibold", 23), fill=(255, 255, 255))
            draw.text((PAD_X + 30, gy + 28), f"{_fmt_num(g.my_messages)} сообщ.", font=get_font("regular", 19), fill=(184, 196, 224))
    else:
        draw.text((PAD_X + 30, bot_y + 90), "Групповых чатов нет", font=get_font("regular", 23), fill=(184, 196, 224))

    bx = PAD_X + half_w + 24
    draw.text((bx + 30, bot_y + 26), "БАЛАНС 50/50", font=get_font("semibold", 22), fill=pal.accent)
    bal = report.most_balanced_chat
    if bal:
        my_p = round(bal.my_share * 100)
        draw.text((bx + 30, bot_y + 76), truncate_text(draw, bal.title, get_font("bold", 30), half_w - 60), font=get_font("bold", 30), fill=(255, 255, 255))
        draw.text((bx + 30, bot_y + 130), f"{my_p}% ты  /  {100 - my_p}% тебе", font=get_font("bold", 34), fill=pal.accent)
        draw.text((bx + 30, bot_y + 190), f"Всего {_fmt_num(bal.total_messages)} сообщений", font=get_font("regular", 22), fill=(184, 196, 224))
    else:
        draw.text((bx + 30, bot_y + 90), "Недостаточно диалогов", font=get_font("regular", 23), fill=(184, 196, 224))

    _draw_footer(draw, pal, report.year, 2)
    return img.convert("RGB")


def _render_card_3(report: YearWrappedReport) -> Image.Image:
    pal = _PALETTES[2]
    img = _create_base_canvas(pal)
    draw = ImageDraw.Draw(img)

    y = _draw_header(draw, pal, "СЛОВАРЬ ГОДА", "Твои слова и фразы", report.year)

    # Word of the year hero
    _draw_glass_panel(img, (PAD_X, y + 10, CARD_W - PAD_X, y + 250), pal, radius=30)
    draw = ImageDraw.Draw(img)
    draw.text((PAD_X + 36, y + 34), "СЛОВО ГОДА #1", font=get_font("semibold", 22), fill=pal.accent)
    if report.top_word:
        f_w1 = get_font("bold", 68)
        draw.text(
            (PAD_X + 36, y + 74),
            truncate_text(draw, report.top_word.word.upper(), f_w1, CARD_W - 2 * PAD_X - 72),
            font=f_w1,
            fill=(255, 255, 255),
        )
        draw.text(
            (PAD_X + 36, y + 170),
            f"Использовано {_fmt_num(report.top_word.count)} раз  |  Уникальных слов: {_fmt_num(report.unique_words_count)}",
            font=get_font("regular", 24),
            fill=(218, 210, 238),
        )
    else:
        draw.text((PAD_X + 36, y + 96), "Слов недостаточно", font=get_font("bold", 42), fill=(255, 255, 255))

    # Top 8 words bar list
    list_y = y + 278
    _draw_glass_panel(img, (PAD_X, list_y, CARD_W - PAD_X, list_y + 470), pal, radius=28)
    draw = ImageDraw.Draw(img)
    draw.text((PAD_X + 36, list_y + 26), "ТОП-8 ЧАСТЫХ СЛОВ", font=get_font("semibold", 22), fill=pal.accent_soft)

    words = report.top_words[:8]
    max_w_cnt = max((w.count for w in words), default=1)
    f_w = get_font("semibold", 26)
    f_wc = get_font("bold", 25)
    for idx, ws in enumerate(words):
        ry = list_y + 76 + idx * 48
        label = f"{idx + 1}. {sanitize_for_card(ws.word)}"
        draw.text((PAD_X + 36, ry), truncate_text(draw, label, f_w, 300), font=f_w, fill=(255, 255, 255))
        bar_start = PAD_X + 350
        bar_max = CARD_W - PAD_X - 150 - bar_start
        draw.rounded_rectangle((bar_start, ry + 10, bar_start + bar_max, ry + 26), radius=8, fill=(255, 255, 255, 28))
        fw = max(14, int(bar_max * (ws.count / max_w_cnt)))
        draw.rounded_rectangle((bar_start, ry + 10, bar_start + fw, ry + 26), radius=8, fill=pal.accent)
        cnt_s = _fmt_num(ws.count)
        cw = text_width(draw, cnt_s, f_wc)
        draw.text((CARD_W - PAD_X - 36 - cw, ry), cnt_s, font=f_wc, fill=pal.accent)

    # Bottom row: Phrases + Laugh & Longest word
    bot_y = list_y + 498
    half_w = (CARD_W - 2 * PAD_X - 24) // 2
    _draw_glass_panel(img, (PAD_X, bot_y, PAD_X + half_w, bot_y + 245), pal, radius=26)
    _draw_glass_panel(img, (PAD_X + half_w + 24, bot_y, CARD_W - PAD_X, bot_y + 245), pal, radius=26)
    draw = ImageDraw.Draw(img)

    draw.text((PAD_X + 30, bot_y + 24), "ЛЮБИМЫЕ ФРАЗЫ", font=get_font("semibold", 22), fill=pal.accent)
    phrases = report.top_phrases[:4]
    if phrases:
        for pi, ph in enumerate(phrases):
            py = bot_y + 68 + pi * 40
            line = f"• {sanitize_for_card(ph.phrase)} ({ph.count})"
            draw.text((PAD_X + 30, py), truncate_text(draw, line, get_font("regular", 23), half_w - 60), font=get_font("regular", 23), fill=(255, 255, 255))
    else:
        draw.text((PAD_X + 30, bot_y + 84), "Фразы пока не выделились", font=get_font("regular", 22), fill=(184, 196, 224))

    rx = PAD_X + half_w + 24
    draw.text((rx + 30, bot_y + 24), "СТИЛЬ И СЛОВАРЬ", font=get_font("semibold", 22), fill=pal.accent_soft)
    laugh_txt = sanitize_for_card(report.favorite_laugh_style or "Сдержанный")
    longest_txt = sanitize_for_card(report.longest_meaningful_word or "—")
    draw.text((rx + 30, bot_y + 70), "Стиль смеха:", font=get_font("regular", 20), fill=(184, 196, 224))
    draw.text((rx + 30, bot_y + 96), truncate_text(draw, laugh_txt, get_font("bold", 26), half_w - 60), font=get_font("bold", 26), fill=(255, 255, 255))
    draw.text((rx + 30, bot_y + 146), "Самое длинное слово:", font=get_font("regular", 20), fill=(184, 196, 224))
    draw.text((rx + 30, bot_y + 172), truncate_text(draw, longest_txt, get_font("bold", 25), half_w - 60), font=get_font("bold", 25), fill=pal.accent)

    _draw_footer(draw, pal, report.year, 3)
    return img.convert("RGB")


def _render_card_4(report: YearWrappedReport) -> Image.Image:
    pal = _PALETTES[3]
    img = _create_base_canvas(pal)
    draw = ImageDraw.Draw(img)

    y = _draw_header(draw, pal, "БИОРИТМЫ ГОДА", "Когда ты на связи", report.year)

    # Chronotype banner
    _draw_glass_panel(img, (PAD_X, y + 10, CARD_W - PAD_X, y + 195), pal, radius=28)
    draw = ImageDraw.Draw(img)
    draw.text((PAD_X + 36, y + 32), f"ТВОЙ ХРОНОТИП  |  ПИКОВЫЙ ЧАС: {report.peak_hour:02d}:00", font=get_font("semibold", 22), fill=pal.accent)
    draw.text((PAD_X + 36, y + 70), truncate_text(draw, report.chronotype.title, get_font("bold", 46), CARD_W - 2 * PAD_X - 72), font=get_font("bold", 46), fill=(255, 255, 255))
    draw.text((PAD_X + 36, y + 136), f"Ночью (00:00-05:59): {_fmt_num(report.night_messages_count)} сообщ. ({report.night_messages_pct:.1f}%)  |  Пик дня: {_WEEKDAYS_RU[report.busiest_weekday]}", font=get_font("regular", 22), fill=(212, 218, 238))

    # 24h bar chart
    h_y = y + 220
    _draw_glass_panel(img, (PAD_X, h_y, CARD_W - PAD_X, h_y + 320), pal, radius=28)
    draw = ImageDraw.Draw(img)
    draw.text((PAD_X + 36, h_y + 24), "АКТИВНОСТЬ ПО ЧАСАМ (00 - 23)", font=get_font("semibold", 22), fill=pal.accent)

    chart_x0 = PAD_X + 38
    chart_w = CARD_W - 2 * PAD_X - 76
    chart_base = h_y + 258
    chart_max_h = 175
    max_h = max(report.hourly_counts) if any(report.hourly_counts) else 1
    slot_w = chart_w / 24
    bar_w = max(12, int(slot_w * 0.68))

    f_axis = get_font("regular", 18)
    for hr in range(24):
        cnt = report.hourly_counts[hr]
        bh = max(4, int(chart_max_h * (cnt / max_h))) if cnt > 0 else 4
        bx = int(chart_x0 + hr * slot_w)
        col = pal.accent if hr == report.peak_hour else (148, 163, 224)
        draw.rounded_rectangle((bx, chart_base - bh, bx + bar_w, chart_base), radius=5, fill=col)
        if hr % 3 == 0:
            draw.text((bx - 2, chart_base + 12), f"{hr:02d}", font=f_axis, fill=(184, 196, 224))

    # 12-month bar chart
    m_y = h_y + 344
    _draw_glass_panel(img, (PAD_X, m_y, CARD_W - PAD_X, m_y + 280), pal, radius=28)
    draw = ImageDraw.Draw(img)
    draw.text((PAD_X + 36, m_y + 24), f"ДИНАМИКА ПО МЕСЯЦАМ  |  ПИК: {_MONTHS_SHORT[report.busiest_month - 1].upper()}", font=get_font("semibold", 22), fill=pal.accent_soft)

    m_base = m_y + 224
    m_max_h = 140
    max_m = max(report.monthly_counts) if any(report.monthly_counts) else 1
    m_slot = chart_w / 12
    m_bar_w = max(24, int(m_slot * 0.56))
    for mi in range(12):
        cnt = report.monthly_counts[mi]
        bh = max(4, int(m_max_h * (cnt / max_m))) if cnt > 0 else 4
        bx = int(chart_x0 + mi * m_slot + (m_slot - m_bar_w) / 2)
        col = pal.accent_soft if (mi + 1) == report.busiest_month else (167, 179, 224)
        draw.rounded_rectangle((bx, m_base - bh, bx + m_bar_w, m_base), radius=7, fill=col)
        draw.text((bx + 2, m_base + 10), _MONTHS_SHORT[mi], font=f_axis, fill=(184, 196, 224))

    # Record day bottom pill
    r_y = m_y + 304
    _draw_glass_panel(img, (PAD_X, r_y, CARD_W - PAD_X, r_y + 130), pal, radius=24)
    draw = ImageDraw.Draw(img)
    draw.text((PAD_X + 36, r_y + 22), "РЕКОРДНЫЙ ДЕНЬ ГОДА (ДЕНЬ X)", font=get_font("semibold", 20), fill=pal.accent)
    rec_text = (
        f"{report.record_day_date}: {_fmt_num(report.record_day_count)} твоих сообщений"
        + (f"  (топ-чат: {sanitize_for_card(report.record_day_top_chat)})" if report.record_day_top_chat else "")
        if report.record_day_date
        else "Нет данных о рекордном дне"
    )
    draw.text((PAD_X + 36, r_y + 62), truncate_text(draw, rec_text, get_font("bold", 28), CARD_W - 2 * PAD_X - 72), font=get_font("bold", 28), fill=(255, 255, 255))

    _draw_footer(draw, pal, report.year, 4)
    return img.convert("RGB")


def _render_card_5(report: YearWrappedReport) -> Image.Image:
    pal = _PALETTES[4]
    img = _create_base_canvas(pal)
    draw = ImageDraw.Draw(img)

    y = _draw_header(draw, pal, "ТВОЙ ПРОФИЛЬ ГОДА", "Архетип и ачивки", report.year)

    # Archetype hero box
    _draw_glass_panel(img, (PAD_X, y + 10, CARD_W - PAD_X, y + 290), pal, radius=32)
    draw = ImageDraw.Draw(img)
    draw.text((PAD_X + 38, y + 36), "ТВОЙ АРХЕТИП В TELEGRAM", font=get_font("semibold", 22), fill=pal.accent)
    draw.text(
        (PAD_X + 38, y + 76),
        truncate_text(draw, report.archetype.title, get_font("bold", 54), CARD_W - 2 * PAD_X - 76),
        font=get_font("bold", 54),
        fill=(255, 255, 255),
    )
    draw.text(
        (PAD_X + 38, y + 146),
        truncate_text(draw, report.archetype.subtitle, get_font("semibold", 26), CARD_W - 2 * PAD_X - 76),
        font=get_font("semibold", 26),
        fill=pal.accent_soft,
    )
    desc_lines = wrap_text(draw, report.archetype.description, get_font("regular", 24), CARD_W - 2 * PAD_X - 76, max_lines=2)
    for li, line in enumerate(desc_lines):
        draw.text((PAD_X + 38, y + 194 + li * 34), line, font=get_font("regular", 24), fill=(224, 228, 240))

    # Badges 2-column grid (up to 6 badges)
    b_y = y + 318
    draw.text((PAD_X, b_y), "РАЗБЛОКИРОВАННЫЕ АЧИВКИ", font=get_font("semibold", 22), fill=pal.accent)
    badges = report.badges[:6]
    gap = 20
    bw = (CARD_W - 2 * PAD_X - gap) // 2
    bh = 136
    for idx, badge in enumerate(badges):
        col = idx % 2
        row = idx // 2
        x0 = PAD_X + col * (bw + gap)
        y0 = b_y + 38 + row * (bh + gap)
        _draw_glass_panel(img, (x0, y0, x0 + bw, y0 + bh), pal, radius=22)
        draw = ImageDraw.Draw(img)
        draw.text((x0 + 26, y0 + 22), truncate_text(draw, badge.title, get_font("bold", 28), bw - 52), font=get_font("bold", 28), fill=(255, 255, 255))
        draw.text((x0 + 26, y0 + 62), truncate_text(draw, badge.metric_text, get_font("semibold", 22), bw - 52), font=get_font("semibold", 22), fill=pal.accent)
        draw.text((x0 + 26, y0 + 94), truncate_text(draw, badge.description, get_font("regular", 18), bw - 52), font=get_font("regular", 18), fill=(184, 196, 224))

    # Bottom mini-metrics bar
    stat_y = b_y + 38 + 3 * (bh + gap) + 12
    _draw_glass_panel(img, (PAD_X, stat_y, CARD_W - PAD_X, stat_y + 126), pal, radius=24)
    draw = ImageDraw.Draw(img)
    voice_cnt = report.voice_count + report.video_note_count
    voice_min = round(report.voice_total_seconds / 60)
    reply_txt = (
        f"{round(report.my_median_reply_sec)} сек"
        if report.my_median_reply_sec is not None and report.my_median_reply_sec < 60
        else (f"{round(report.my_median_reply_sec / 60)} мин" if report.my_median_reply_sec is not None else "—")
    )
    cols = [
        ("Голосовых и кружков", f"{voice_cnt} ({voice_min} мин)"),
        ("Стикеров отправлено", _fmt_num(report.stickers_count)),
        ("Медиана ответа", reply_txt),
    ]
    col_w = (CARD_W - 2 * PAD_X) // 3
    for ci, (clbl, cval) in enumerate(cols):
        cx = PAD_X + ci * col_w + 26
        draw.text((cx, stat_y + 24), clbl, font=get_font("regular", 20), fill=(184, 196, 224))
        draw.text((cx, stat_y + 60), truncate_text(draw, cval, get_font("bold", 32), col_w - 40), font=get_font("bold", 32), fill=pal.accent)

    _draw_footer(draw, pal, report.year, 5)
    return img.convert("RGB")


_CARD_RENDERERS = (
    _render_card_1,
    _render_card_2,
    _render_card_3,
    _render_card_4,
    _render_card_5,
)


def render_card_bytes(report: YearWrappedReport, card_index: int) -> bytes:
    """Render one PNG story card (0..4) to PNG bytes."""
    renderer = _CARD_RENDERERS[card_index]
    img = renderer(report)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_all_cards(report: YearWrappedReport) -> list[tuple[str, bytes]]:
    """Render all 5 PNG story cards as (filename, png_bytes)."""
    return [(CARD_NAMES[i], render_card_bytes(report, i)) for i in range(len(_CARD_RENDERERS))]
