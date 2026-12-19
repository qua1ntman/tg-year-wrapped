"""Standalone single-file interactive HTML report generator (zero external dependencies)."""

from __future__ import annotations

import html
import json
from datetime import date, timedelta

from tg_wrapped.models import ChatType, YearWrappedReport

_MONTHS_SHORT = [
    "Янв", "Фев", "Мар", "Апр", "Май", "Июн",
    "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек",
]
_WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def _e(val: object) -> str:
    return html.escape(str(val or ""), quote=True)


def _num(val: int | float) -> str:
    if isinstance(val, float):
        return f"{val:,.1f}".replace(",", " ")
    return f"{val:,}".replace(",", " ")


def _safe_json_for_script(data: object) -> str:
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def _build_heatmap_svg(report: YearWrappedReport) -> str:
    """Generate a 53-week GitHub-style activity heatmap SVG for the whole year."""
    start = date(report.year, 1, 1)
    end = date(report.year, 12, 31)
    counts = report.daily_counts
    max_val = max(counts.values()) if counts else 1

    # Shift to Monday of the first week
    grid_start = start - timedelta(days=start.weekday())
    cell = 13
    gap = 3
    step = cell + gap
    offset_x = 28
    offset_y = 22

    rects: list[str] = []
    month_labels: list[str] = []
    seen_months: set[int] = set()

    cur = grid_start
    col = 0
    while cur <= end:
        for row in range(7):
            d = cur + timedelta(days=row)
            if d.year != report.year:
                continue
            if d.day <= 7 and d.month not in seen_months and row == 0:
                seen_months.add(d.month)
                mx = offset_x + col * step
                month_labels.append(
                    f'<text x="{mx}" y="14" class="hm-lbl">{_MONTHS_SHORT[d.month - 1]}</text>'
                )
            d_str = d.isoformat()
            cnt = counts.get(d_str, 0)
            if cnt == 0:
                color = "#1e293b"
            else:
                ratio = cnt / max_val
                if ratio < 0.25:
                    color = "#1e40af"
                elif ratio < 0.5:
                    color = "#3b82f6"
                elif ratio < 0.75:
                    color = "#8b5cf6"
                else:
                    color = "#ec4899"
            rx = offset_x + col * step
            ry = offset_y + row * step
            rects.append(
                f'<rect x="{rx}" y="{ry}" width="{cell}" height="{cell}" rx="3" fill="{color}">'
                f'<title>{d_str}: {cnt} сообщ.</title></rect>'
            )
        cur += timedelta(days=7)
        col += 1

    wd_labels = [
        f'<text x="4" y="{offset_y + i * step + 10}" class="hm-lbl">{_WEEKDAYS_SHORT[i]}</text>'
        for i in (0, 2, 4, 6)
    ]
    total_w = offset_x + col * step + 12
    total_h = offset_y + 7 * step + 10
    return (
        f'<svg viewBox="0 0 {total_w} {total_h}" class="heatmap-svg" role="img" '
        f'aria-label="Календарь активности за {report.year} год">'
        + "".join(wd_labels)
        + "".join(month_labels)
        + "".join(rects)
        + "</svg>"
    )


def _build_bars_svg(values: list[int], labels: list[str], highlight_idx: int, color: str, accent: str) -> str:
    w = 720
    h = 220
    pad_l, pad_r, pad_t, pad_b = 14, 14, 18, 28
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    n = max(1, len(values))
    max_v = max(values) if any(values) else 1
    slot = plot_w / n
    bw = max(8, slot * 0.66)

    parts = [f'<svg viewBox="0 0 {w} {h}" class="chart-svg">']
    for i, val in enumerate(values):
        bh = max(3, int(plot_h * (val / max_v))) if val > 0 else 3
        x = pad_l + i * slot + (slot - bw) / 2
        y = pad_t + plot_h - bh
        fill = accent if i == highlight_idx else color
        lbl = labels[i] if i < len(labels) else str(i)
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh}" rx="4" fill="{fill}">'
            f'<title>{_e(lbl)}: {val}</title></rect>'
        )
        if i < len(labels) and labels[i]:
            parts.append(
                f'<text x="{x + bw / 2:.1f}" y="{h - 8}" text-anchor="middle" class="axis-lbl">{_e(labels[i])}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


def render_html_report(report: YearWrappedReport) -> str:
    """Render a fully self-contained interactive HTML Year Wrapped report."""
    heatmap_svg = _build_heatmap_svg(report)
    hour_labels = [f"{h:02d}" if h % 2 == 0 else "" for h in range(24)]
    hours_svg = _build_bars_svg(report.hourly_counts, hour_labels, report.peak_hour, "#6366f1", "#f59e0b")
    months_svg = _build_bars_svg(
        report.monthly_counts,
        _MONTHS_SHORT,
        report.busiest_month - 1,
        "#10b981",
        "#ec4899",
    )

    chat_rows = [
        {
            "title": c.title,
            "type": c.chat_type.value,
            "typeLabel": (
                "Личный"
                if c.chat_type == ChatType.PERSONAL
                else ("Группа" if c.chat_type == ChatType.GROUP else "Избранное")
            ),
            "my": c.my_messages,
            "other": c.other_messages,
            "total": c.total_messages,
            "share": round(c.my_share * 100, 1),
            "topWord": c.top_word or "—",
            "night": c.night_messages,
        }
        for c in report.top_chats_all
    ]

    top_words_html = "".join(
        f'<div class="pill"><span>{_e(w.word)}</span><b>{_num(w.count)}</b></div>'
        for w in report.top_words
    ) or '<p class="muted">Словарь пока пуст</p>'

    phrases_html = "".join(
        f'<div class="pill"><span>«{_e(p.phrase)}»</span><b>{_num(p.count)}</b></div>'
        for p in report.top_phrases
    ) or '<p class="muted">Недостаточно повторяющихся фраз</p>'

    badges_html = "".join(
        f'<div class="badge-card"><div class="b-title">{_e(b.icon)} {_e(b.title)}</div>'
        f'<div class="b-metric">{_e(b.metric_text)}</div>'
        f'<div class="b-desc">{_e(b.description)}</div></div>'
        for b in report.badges
    )

    domains_html = "".join(
        f'<li><span>{_e(d.domain)}</span><b>{_num(d.count)}</b></li>'
        for d in report.top_domains
    ) or '<li class="muted">Ссылок не обнаружено</li>'

    owner_sub = f" • {_e(report.owner_name)}" if report.owner_name else ""
    reply_txt = (
        f"{round(report.my_median_reply_sec)} сек"
        if report.my_median_reply_sec is not None and report.my_median_reply_sec < 60
        else (f"{round(report.my_median_reply_sec / 60)} мин" if report.my_median_reply_sec is not None else "—")
    )

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Telegram Wrapped {report.year}{owner_sub}</title>
  <style>
    :root {{
      --bg: #0b1020;
      --surface: #131a31;
      --surface-2: #19223f;
      --border: rgba(255,255,255,0.09);
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #60a5fa;
      --pink: #ec4899;
      --emerald: #34d399;
      --amber: #fbbf24;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
      background: radial-gradient(circle at 15% 10%, #1e1b4b 0%, var(--bg) 45%);
      color: var(--text);
      line-height: 1.5;
    }}
    .wrap {{ max-width: 1120px; margin: 0 auto; padding: 28px 20px 64px; }}
    header {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      gap: 16px; padding: 28px; border-radius: 24px;
      background: linear-gradient(135deg, rgba(99,102,241,0.22), rgba(236,72,153,0.16));
      border: 1px solid var(--border); margin-bottom: 24px;
    }}
    .kicker {{ color: var(--accent); font-weight: 700; letter-spacing: 0.08em; font-size: 13px; text-transform: uppercase; }}
    h1 {{ margin: 4px 0 6px; font-size: clamp(26px, 4vw, 40px); }}
    .sub {{ color: var(--muted); margin: 0; }}
    .archetype-pill {{
      background: rgba(255,255,255,0.08); border: 1px solid var(--border);
      padding: 14px 20px; border-radius: 18px; max-width: 360px;
    }}
    .grid-4 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 18px; margin-bottom: 24px; }}
    .card {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 20px; padding: 22px;
    }}
    .stat-label {{ color: var(--muted); font-size: 14px; }}
    .stat-value {{ font-size: 34px; font-weight: 800; margin: 6px 0 4px; }}
    .stat-note {{ color: var(--accent); font-size: 13px; }}
    h2 {{ margin: 0 0 14px; font-size: 20px; }}
    .heatmap-wrap {{ overflow-x: auto; padding-bottom: 6px; }}
    .heatmap-svg {{ width: 100%; min-width: 720px; height: auto; display: block; }}
    .chart-svg {{ width: 100%; height: auto; display: block; }}
    .hm-lbl, .axis-lbl {{ fill: var(--muted); font-size: 10px; font-family: inherit; }}
    .pills {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .pill {{
      background: var(--surface-2); border: 1px solid var(--border);
      border-radius: 999px; padding: 8px 14px; display: inline-flex; gap: 10px; align-items: center;
    }}
    .pill b {{ color: var(--pink); }}
    .badges {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 14px; }}
    .badge-card {{
      background: var(--surface-2); border: 1px solid var(--border);
      border-radius: 16px; padding: 16px;
    }}
    .b-title {{ font-weight: 700; font-size: 16px; margin-bottom: 4px; }}
    .b-metric {{ color: var(--amber); font-weight: 700; font-size: 14px; margin-bottom: 4px; }}
    .b-desc {{ color: var(--muted); font-size: 13px; }}
    .controls {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; }}
    input[type="search"], select {{
      background: var(--surface-2); color: var(--text); border: 1px solid var(--border);
      border-radius: 10px; padding: 9px 12px; font-size: 14px;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
    th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); }}
    th {{ color: var(--muted); font-weight: 600; }}
    .domain-list {{ list-style: none; padding: 0; margin: 0; }}
    .domain-list li {{ display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid var(--border); }}
    .muted {{ color: var(--muted); }}
    footer {{ text-align: center; color: var(--muted); margin-top: 28px; font-size: 13px; }}
  </style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <div class="kicker">TELEGRAM YEAR WRAPPED</div>
      <h1>Твой {report.year} год{owner_sub}</h1>
      <p class="sub">{_e(report.book_comparison)}</p>
    </div>
    <div class="archetype-pill">
      <div class="kicker">АРХЕТИП ГОДА</div>
      <div style="font-size:20px;font-weight:800;margin:4px 0;">{_e(report.archetype.title)}</div>
      <div class="muted" style="font-size:13px;">{_e(report.archetype.description)}</div>
    </div>
  </header>

  <section class="grid-4">
    <div class="card">
      <div class="stat-label">Отправлено тобой</div>
      <div class="stat-value">{_num(report.my_messages)}</div>
      <div class="stat-note">Всего в чатах: {_num(report.total_messages_all)} ({report.my_share_pct:.1f}%)</div>
    </div>
    <div class="card">
      <div class="stat-label">Слов написано</div>
      <div class="stat-value">{_num(report.total_words)}</div>
      <div class="stat-note">Уникальных слов: {_num(report.unique_words_count)}</div>
    </div>
    <div class="card">
      <div class="stat-label">Активных дней и стрик</div>
      <div class="stat-value">{report.active_days} / {report.total_days_in_year}</div>
      <div class="stat-note">Макс. стрик: {report.max_streak_days} дн. • Детокс: {report.longest_detox_days} дн.</div>
    </div>
    <div class="card">
      <div class="stat-label">Медиана ответа и войсы</div>
      <div class="stat-value">{_e(reply_txt)}</div>
      <div class="stat-note">Войсов/кружков: {report.voice_count + report.video_note_count} • Стикеров: {_num(report.stickers_count)}</div>
    </div>
  </section>

  <section class="card" style="margin-bottom:24px;">
    <h2>📅 Календарь активности за {report.year} год</h2>
    <p class="muted" style="margin-top:-6px;">
      Рекордный «День Х»: <b>{_e(report.record_day_date or '—')}</b> ({_num(report.record_day_count)} сообщ.) •
      Хронотип: <b>{_e(report.chronotype.title)}</b> (пик в {report.peak_hour:02d}:00)
    </p>
    <div class="heatmap-wrap">{heatmap_svg}</div>
  </section>

  <section class="grid-2">
    <div class="card">
      <h2>🕒 Активность по часам (00–23)</h2>
      {hours_svg}
    </div>
    <div class="card">
      <h2>📈 Активность по месяцам</h2>
      {months_svg}
    </div>
  </section>

  <section class="grid-2">
    <div class="card">
      <h2>🗣 Топ слов года</h2>
      <div class="pills">{top_words_html}</div>
      <h2 style="margin-top:20px;">💬 Любимые фразы</h2>
      <div class="pills">{phrases_html}</div>
    </div>
    <div class="card">
      <h2>🔗 Привычки и популярные сайты</h2>
      <p class="muted">
        Средняя очередь подряд: <b>{report.avg_burst_length:.2f}</b> (макс. {report.max_burst_length}) •
        Форвардов: <b>{_num(report.forwarded_count)}</b> • Ссылок: <b>{_num(report.links_count)}</b>
      </p>
      <ul class="domain-list">{domains_html}</ul>
    </div>
  </section>

  <section class="card" style="margin-bottom:24px;">
    <h2>🏅 Ачивки года</h2>
    <div class="badges">{badges_html}</div>
  </section>

  <section class="card">
    <h2>👥 Топ чатов и переписок</h2>
    <div class="controls">
      <input id="chatSearch" type="search" placeholder="Поиск по названию чата..." />
      <select id="chatTypeFilter">
        <option value="all">Все типы</option>
        <option value="personal">Только личные</option>
        <option value="group">Только группы</option>
        <option value="saved">Избранное</option>
      </select>
    </div>
    <div style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>Чат</th>
            <th>Тип</th>
            <th>Твои</th>
            <th>Всего</th>
            <th>Твоя доля</th>
            <th>Слово года</th>
          </tr>
        </thead>
        <tbody id="chatsBody"></tbody>
      </table>
    </div>
  </section>

  <footer>Сформировано локально в Telegram Year Wrapped • Сырые переписки не сохранялись</footer>
</div>
<script>
const CHATS = {_safe_json_for_script(chat_rows)};
const searchEl = document.getElementById('chatSearch');
const filterEl = document.getElementById('chatTypeFilter');
const tbody = document.getElementById('chatsBody');

function escapeHtml(s) {{
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}

function renderTable() {{
  const q = searchEl.value.trim().toLowerCase();
  const t = filterEl.value;
  const rows = CHATS.filter(c => {{
    if (t !== 'all' && c.type !== t) return false;
    if (q && !c.title.toLowerCase().includes(q)) return false;
    return true;
  }});
  if (!rows.length) {{
    tbody.innerHTML = '<tr><td colspan="6" class="muted">Ничего не найдено</td></tr>';
    return;
  }}
  tbody.innerHTML = rows.map(c => `
    <tr>
      <td><b>${{escapeHtml(c.title)}}</b></td>
      <td>${{escapeHtml(c.typeLabel)}}</td>
      <td>${{c.my.toLocaleString('ru-RU')}}</td>
      <td>${{c.total.toLocaleString('ru-RU')}}</td>
      <td>${{c.share}}%</td>
      <td>${{escapeHtml(c.topWord)}}</td>
    </tr>
  `).join('');
}}
searchEl.addEventListener('input', renderTable);
filterEl.addEventListener('change', renderTable);
renderTable();
</script>
</body>
</html>
"""
