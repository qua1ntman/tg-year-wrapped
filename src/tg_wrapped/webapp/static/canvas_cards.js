/* Browser HTML5 Canvas generator for 5 designer 1080x1350 PNG story cards.
 * Mirrors the visual style of src/tg_wrapped/rendering/cards.py with zero server load.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.TGCanvasCards = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const CARD_W = 1080;
  const CARD_H = 1350;
  const PAD_X = 64;
  const FONT_FAMILY = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';

  const CARD_NAMES = [
    "card_1_overview.png",
    "card_2_chats.png",
    "card_3_words.png",
    "card_4_rhythm.png",
    "card_5_persona.png",
  ];

  const MONTHS_SHORT = ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"];
  const WEEKDAYS_RU = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"];

  const PALETTES = [
    {
      bgTop: "#0e1230",
      bgBottom: "#1e1248",
      glowA: "rgba(88, 101, 242, 0.36)",
      glowB: "rgba(56, 189, 248, 0.28)",
      accent: "#60a5fa",
      accentSoft: "#a78bfa",
    },
    {
      bgTop: "#092026",
      bgBottom: "#0e3042",
      glowA: "rgba(16, 185, 129, 0.34)",
      glowB: "rgba(56, 189, 248, 0.28)",
      accent: "#34d399",
      accentSoft: "#38bdf8",
    },
    {
      bgTop: "#2a0e34",
      bgBottom: "#18123e",
      glowA: "rgba(236, 72, 153, 0.35)",
      glowB: "rgba(168, 85, 247, 0.31)",
      accent: "#f472b6",
      accentSoft: "#c084fc",
    },
    {
      bgTop: "#121636",
      bgBottom: "#2e1a2c",
      glowA: "rgba(245, 158, 11, 0.32)",
      glowB: "rgba(99, 102, 241, 0.31)",
      accent: "#fbbf24",
      accentSoft: "#818cf8",
    },
    {
      bgTop: "#141426",
      bgBottom: "#302218",
      glowA: "rgba(251, 191, 36, 0.34)",
      glowB: "rgba(244, 63, 94, 0.28)",
      accent: "#facc15",
      accentSoft: "#fb923c",
    },
  ];

  function fmtNum(val) {
    if (val === null || val === undefined) return "—";
    if (typeof val === "number" && !Number.isInteger(val)) {
      return val.toFixed(1).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
    }
    return String(Math.round(Number(val))).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  }

  function cleanText(text, fallback) {
    if (!text) return fallback || "—";
    const s = String(text).replace(/\s+/g, " ").trim();
    return s || (fallback || "—");
  }

  function font(weight, size) {
    return `${weight} ${size}px ${FONT_FAMILY}`;
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.arcTo(x + w, y, x + w, y + h, rad);
    ctx.arcTo(x + w, y + h, x, y + h, rad);
    ctx.arcTo(x, y + h, x, y, rad);
    ctx.arcTo(x, y, x + w, y, rad);
    ctx.closePath();
  }

  function drawGlass(ctx, x, y, w, h, r) {
    roundRectPath(ctx, x, y, w, h, r || 28);
    ctx.fillStyle = "rgba(255, 255, 255, 0.08)";
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(255, 255, 255, 0.16)";
    ctx.stroke();
  }

  function truncate(ctx, text, maxW) {
    const safe = cleanText(text, "");
    if (!safe) return "";
    if (ctx.measureText(safe).width <= maxW) return safe;
    let lo = 0;
    let hi = safe.length;
    let best = "...";
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const cand = safe.slice(0, mid).trimEnd() + "...";
      if (ctx.measureText(cand).width <= maxW) {
        best = cand;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    return best;
  }

  function wrap(ctx, text, maxW, maxLines) {
    const safe = cleanText(text, "");
    if (!safe) return [];
    const words = safe.split(" ");
    const lines = [];
    let cur = "";
    for (const w of words) {
      const trial = cur ? `${cur} ${w}` : w;
      if (ctx.measureText(trial).width <= maxW) {
        cur = trial;
      } else {
        if (cur) {
          lines.push(cur);
          cur = w;
        } else {
          lines.push(truncate(ctx, w, maxW));
          cur = "";
        }
        if (lines.length === maxLines) break;
      }
    }
    if (cur && lines.length < maxLines) lines.push(cur);
    else if (cur && lines.length === maxLines) {
      lines[lines.length - 1] = truncate(ctx, lines[lines.length - 1] + " " + cur, maxW);
    }
    return lines;
  }

  function drawBackground(ctx, pal) {
    const grad = ctx.createLinearGradient(0, 0, 0, CARD_H);
    grad.addColorStop(0, pal.bgTop);
    grad.addColorStop(1, pal.bgBottom);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, CARD_W, CARD_H);

    const g1 = ctx.createRadialGradient(250, 260, 20, 250, 260, 480);
    g1.addColorStop(0, pal.glowA);
    g1.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g1;
    ctx.fillRect(0, 0, CARD_W, CARD_H);

    const g2 = ctx.createRadialGradient(860, 1080, 20, 860, 1080, 500);
    g2.addColorStop(0, pal.glowB);
    g2.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g2;
    ctx.fillRect(0, 0, CARD_W, CARD_H);
  }

  function drawHeader(ctx, pal, kicker, title, year) {
    ctx.textBaseline = "top";
    ctx.font = font(600, 24);
    ctx.fillStyle = pal.accent;
    ctx.fillText(kicker.toUpperCase(), PAD_X, 58);

    // Year pill
    const yrStr = String(year);
    ctx.font = font(700, 26);
    const yw = ctx.measureText(yrStr).width;
    const pillW = yw + 40;
    const pillX = CARD_W - PAD_X - pillW;
    roundRectPath(ctx, pillX, 50, pillW, 48, 20);
    ctx.lineWidth = 2;
    ctx.strokeStyle = pal.accent;
    ctx.stroke();
    ctx.fillStyle = pal.accent;
    ctx.fillText(yrStr, pillX + 20, 60);

    ctx.font = font(700, 54);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(truncate(ctx, title, CARD_W - 2 * PAD_X), PAD_X, 104);
    return 184;
  }

  function drawFooter(ctx, pal, year, pageNum) {
    ctx.textBaseline = "top";
    ctx.beginPath();
    ctx.moveTo(PAD_X, CARD_H - 96);
    ctx.lineTo(CARD_W - PAD_X, CARD_H - 96);
    ctx.strokeStyle = "rgba(255,255,255,0.16)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.font = font(600, 22);
    ctx.fillStyle = "#b8c4e0";
    ctx.fillText(`TELEGRAM WRAPPED  ${year}`, PAD_X, CARD_H - 70);

    const rightLbl = `${pageNum} / 5`;
    const rw = ctx.measureText(rightLbl).width;
    ctx.fillStyle = pal.accent;
    ctx.fillText(rightLbl, CARD_W - PAD_X - rw, CARD_H - 70);
  }

  function renderCard1(ctx, r) {
    const pal = PALETTES[0];
    drawBackground(ctx, pal);
    const y = drawHeader(ctx, pal, "Твой год в цифрах", "Главный масштаб", r.year);

    drawGlass(ctx, PAD_X, y + 12, CARD_W - 2 * PAD_X, 328, 34);
    ctx.font = font(600, 26);
    ctx.fillStyle = "#c6d2ee";
    ctx.fillText("Сообщений отправлено тобой", PAD_X + 40, y + 48);

    ctx.font = font(800, 112);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(fmtNum(r.my_messages), PAD_X + 36, y + 98);

    ctx.font = font(400, 26);
    ctx.fillStyle = pal.accent;
    ctx.fillText(
      `Всего в чатах: ${fmtNum(r.total_messages_all)}  |  Твоя доля: ${Number(r.my_share_pct || 0).toFixed(1)}%`,
      PAD_X + 40,
      y + 256
    );

    const gridY = y + 372;
    const gap = 24;
    const boxW = (CARD_W - 2 * PAD_X - gap) / 2;
    const boxH = 216;
    const cells = [
      ["Активных чатов", fmtNum(r.active_chats_total), `Личных: ${r.personal_chats_count}  |  Групп: ${r.group_chats_count}`],
      ["Слов написано", fmtNum(r.total_words), `${fmtNum(r.total_chars)} символов`],
      ["Активных дней", `${r.active_days} / ${r.total_days_in_year}`, `Охват ${Math.round((r.active_days / Math.max(1, r.total_days_in_year)) * 100)}% года`],
      ["Макс. стрик", `${r.max_streak_days} дн.`, `Детокс: ${r.longest_detox_days} дн.`],
    ];

    for (let i = 0; i < cells.length; i++) {
      const col = i % 2;
      const row = Math.floor(i / 2);
      const x0 = PAD_X + col * (boxW + gap);
      const y0 = gridY + row * (boxH + gap);
      drawGlass(ctx, x0, y0, boxW, boxH, 26);
      ctx.font = font(600, 24);
      ctx.fillStyle = "#b8c4e0";
      ctx.fillText(cells[i][0], x0 + 30, y0 + 28);
      ctx.font = font(700, 52);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(truncate(ctx, cells[i][1], boxW - 60), x0 + 30, y0 + 74);
      ctx.font = font(400, 22);
      ctx.fillStyle = pal.accentSoft;
      ctx.fillText(truncate(ctx, cells[i][2], boxW - 60), x0 + 30, y0 + 154);
    }

    const banY = gridY + 2 * boxH + 2 * gap + 8;
    drawGlass(ctx, PAD_X, banY, CARD_W - 2 * PAD_X, 180, 26);
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accent;
    ctx.fillText("ЛИТЕРАТУРНЫЙ ЭКВИВАЛЕНТ", PAD_X + 34, banY + 28);
    ctx.font = font(700, 30);
    ctx.fillStyle = "#ffffff";
    const lines = wrap(ctx, r.book_comparison, CARD_W - 2 * PAD_X - 68, 2);
    lines.forEach((ln, idx) => ctx.fillText(ln, PAD_X + 34, banY + 74 + idx * 42));

    drawFooter(ctx, pal, r.year, 1);
  }

  function renderCard2(ctx, r) {
    const pal = PALETTES[1];
    drawBackground(ctx, pal);
    const y = drawHeader(ctx, pal, "Круг общения", "Главные люди и чаты", r.year);

    drawGlass(ctx, PAD_X, y + 10, CARD_W - 2 * PAD_X, 240, 30);
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accent;
    ctx.fillText("ЧАТ #1 ПО ТВОИМ СООБЩЕНИЯМ", PAD_X + 36, y + 36);
    if (r.top_chat_by_me) {
      const c = r.top_chat_by_me;
      ctx.font = font(700, 48);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(truncate(ctx, c.title, CARD_W - 2 * PAD_X - 72), PAD_X + 36, y + 80);
      const shareAll = ((c.my_messages / Math.max(1, r.my_messages)) * 100).toFixed(1);
      ctx.font = font(400, 24);
      ctx.fillStyle = "#d0e0e8";
      ctx.fillText(
        truncate(ctx, `Твоих: ${fmtNum(c.my_messages)} (${shareAll}% от всех твоих)  |  Всего в чате: ${fmtNum(c.total_messages)}`, CARD_W - 2 * PAD_X - 72),
        PAD_X + 36,
        y + 162
      );
    } else {
      ctx.font = font(700, 38);
      ctx.fillStyle = "#ffffff";
      ctx.fillText("Пока нет данных по чатам", PAD_X + 36, y + 100);
    }

    const secY = y + 278;
    drawGlass(ctx, PAD_X, secY, CARD_W - 2 * PAD_X, 440, 28);
    ctx.font = font(600, 23);
    ctx.fillStyle = pal.accent;
    ctx.fillText("ТОП-5 ЛИЧНЫХ ПЕРЕПИСОК", PAD_X + 36, secY + 28);

    const personal = (r.top_personal_chats || []).slice(0, 5);
    const maxP = Math.max(1, ...personal.map((c) => c.my_messages));
    const barX = PAD_X + 36;
    const barW = CARD_W - 2 * PAD_X - 72;

    if (personal.length) {
      personal.forEach((chat, i) => {
        const ry = secY + 84 + i * 68;
        ctx.font = font(700, 26);
        const cntStr = fmtNum(chat.my_messages);
        const cw = ctx.measureText(cntStr).width;
        ctx.fillStyle = pal.accent;
        ctx.fillText(cntStr, barX + barW - cw, ry);

        ctx.font = font(600, 26);
        ctx.fillStyle = "#ffffff";
        ctx.fillText(truncate(ctx, `${i + 1}. ${chat.title}`, barW - cw - 20), barX, ry);

        const by = ry + 38;
        roundRectPath(ctx, barX, by, barW, 12, 6);
        ctx.fillStyle = "rgba(255,255,255,0.12)";
        ctx.fill();
        roundRectPath(ctx, barX, by, Math.max(16, barW * (chat.my_messages / maxP)), 12, 6);
        ctx.fillStyle = pal.accent;
        ctx.fill();
      });
    } else {
      ctx.font = font(500, 25);
      ctx.fillStyle = "#b8c4e0";
      ctx.fillText("Нет личных переписок за выбранный год", barX, secY + 110);
    }

    const botY = secY + 468;
    const halfW = (CARD_W - 2 * PAD_X - 24) / 2;
    drawGlass(ctx, PAD_X, botY, halfW, 275, 26);
    drawGlass(ctx, PAD_X + halfW + 24, botY, halfW, 275, 26);

    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accentSoft;
    ctx.fillText("ТОП ГРУППЫ", PAD_X + 30, botY + 26);
    const groups = (r.top_group_chats || []).slice(0, 3);
    if (groups.length) {
      groups.forEach((g, gi) => {
        const gy = botY + 76 + gi * 58;
        ctx.font = font(600, 23);
        ctx.fillStyle = "#ffffff";
        ctx.fillText(truncate(ctx, `${gi + 1}. ${g.title}`, halfW - 60), PAD_X + 30, gy);
        ctx.font = font(400, 19);
        ctx.fillStyle = "#b8c4e0";
        ctx.fillText(`${fmtNum(g.my_messages)} сообщ.`, PAD_X + 30, gy + 28);
      });
    } else {
      ctx.font = font(400, 23);
      ctx.fillStyle = "#b8c4e0";
      ctx.fillText("Групповых чатов нет", PAD_X + 30, botY + 90);
    }

    const bx = PAD_X + halfW + 24;
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accent;
    ctx.fillText("БАЛАНС 50/50", bx + 30, botY + 26);
    if (r.most_balanced_chat) {
      const bal = r.most_balanced_chat;
      const myP = Math.round(bal.my_share * 100);
      ctx.font = font(700, 30);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(truncate(ctx, bal.title, halfW - 60), bx + 30, botY + 76);
      ctx.font = font(700, 34);
      ctx.fillStyle = pal.accent;
      ctx.fillText(`${myP}% ты  /  ${100 - myP}% тебе`, bx + 30, botY + 130);
      ctx.font = font(400, 22);
      ctx.fillStyle = "#b8c4e0";
      ctx.fillText(`Всего ${fmtNum(bal.total_messages)} сообщений`, bx + 30, botY + 190);
    } else {
      ctx.font = font(400, 23);
      ctx.fillStyle = "#b8c4e0";
      ctx.fillText("Недостаточно диалогов", bx + 30, botY + 90);
    }

    drawFooter(ctx, pal, r.year, 2);
  }

  function renderCard3(ctx, r) {
    const pal = PALETTES[2];
    drawBackground(ctx, pal);
    const y = drawHeader(ctx, pal, "Словарь года", "Твои слова и фразы", r.year);

    drawGlass(ctx, PAD_X, y + 10, CARD_W - 2 * PAD_X, 240, 30);
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accent;
    ctx.fillText("СЛОВО ГОДА #1", PAD_X + 36, y + 34);
    if (r.top_word) {
      ctx.font = font(800, 68);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(truncate(ctx, r.top_word.word.toUpperCase(), CARD_W - 2 * PAD_X - 72), PAD_X + 36, y + 76);
      ctx.font = font(400, 24);
      ctx.fillStyle = "#dad2ee";
      ctx.fillText(
        `Использовано ${fmtNum(r.top_word.count)} раз  |  Уникальных слов: ${fmtNum(r.unique_words_count)}`,
        PAD_X + 36,
        y + 172
      );
    } else {
      ctx.font = font(700, 42);
      ctx.fillStyle = "#ffffff";
      ctx.fillText("Слов недостаточно", PAD_X + 36, y + 96);
    }

    const listY = y + 278;
    drawGlass(ctx, PAD_X, listY, CARD_W - 2 * PAD_X, 470, 28);
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accentSoft;
    ctx.fillText("ТОП-8 ЧАСТЫХ СЛОВ", PAD_X + 36, listY + 26);

    const words = (r.top_words || []).slice(0, 8);
    const maxW = Math.max(1, ...words.map((w) => w.count));
    words.forEach((ws, idx) => {
      const ry = listY + 76 + idx * 48;
      ctx.font = font(600, 26);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(truncate(ctx, `${idx + 1}. ${ws.word}`, 300), PAD_X + 36, ry);

      const barStart = PAD_X + 350;
      const barMax = CARD_W - PAD_X - 150 - barStart;
      roundRectPath(ctx, barStart, ry + 10, barMax, 16, 8);
      ctx.fillStyle = "rgba(255,255,255,0.11)";
      ctx.fill();
      roundRectPath(ctx, barStart, ry + 10, Math.max(14, barMax * (ws.count / maxW)), 16, 8);
      ctx.fillStyle = pal.accent;
      ctx.fill();

      ctx.font = font(700, 25);
      const cs = fmtNum(ws.count);
      const cw = ctx.measureText(cs).width;
      ctx.fillStyle = pal.accent;
      ctx.fillText(cs, CARD_W - PAD_X - 36 - cw, ry);
    });

    const botY = listY + 498;
    const halfW = (CARD_W - 2 * PAD_X - 24) / 2;
    drawGlass(ctx, PAD_X, botY, halfW, 245, 26);
    drawGlass(ctx, PAD_X + halfW + 24, botY, halfW, 245, 26);

    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accent;
    ctx.fillText("ЛЮБИМЫЕ ФРАЗЫ", PAD_X + 30, botY + 24);
    const phrases = (r.top_phrases || []).slice(0, 4);
    if (phrases.length) {
      phrases.forEach((ph, pi) => {
        ctx.font = font(400, 23);
        ctx.fillStyle = "#ffffff";
        ctx.fillText(truncate(ctx, `• ${ph.phrase} (${ph.count})`, halfW - 60), PAD_X + 30, botY + 68 + pi * 40);
      });
    } else {
      ctx.font = font(400, 22);
      ctx.fillStyle = "#b8c4e0";
      ctx.fillText("Фразы пока не выделились", PAD_X + 30, botY + 84);
    }

    const rx = PAD_X + halfW + 24;
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accentSoft;
    ctx.fillText("СТИЛЬ И СЛОВАРЬ", rx + 30, botY + 24);
    ctx.font = font(400, 20);
    ctx.fillStyle = "#b8c4e0";
    ctx.fillText("Стиль смеха:", rx + 30, botY + 70);
    ctx.font = font(700, 26);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(truncate(ctx, r.favorite_laugh_style || "Сдержанный", halfW - 60), rx + 30, botY + 96);
    ctx.font = font(400, 20);
    ctx.fillStyle = "#b8c4e0";
    ctx.fillText("Самое длинное слово:", rx + 30, botY + 146);
    ctx.font = font(700, 25);
    ctx.fillStyle = pal.accent;
    ctx.fillText(truncate(ctx, r.longest_meaningful_word || "—", halfW - 60), rx + 30, botY + 172);

    drawFooter(ctx, pal, r.year, 3);
  }

  function renderCard4(ctx, r) {
    const pal = PALETTES[3];
    drawBackground(ctx, pal);
    const y = drawHeader(ctx, pal, "Биоритмы года", "Когда ты на связи", r.year);

    drawGlass(ctx, PAD_X, y + 10, CARD_W - 2 * PAD_X, 185, 28);
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accent;
    ctx.fillText(`ТВОЙ ХРОНОТИП  |  ПИКОВЫЙ ЧАС: ${String(r.peak_hour).padStart(2, "0")}:00`, PAD_X + 36, y + 32);
    ctx.font = font(700, 46);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(truncate(ctx, (r.chronotype && r.chronotype.title) || "Дневной ритм", CARD_W - 2 * PAD_X - 72), PAD_X + 36, y + 72);
    ctx.font = font(400, 22);
    ctx.fillStyle = "#d4daee";
    ctx.fillText(
      `Ночью (00:00–05:59): ${fmtNum(r.night_messages_count)} (${Number(r.night_messages_pct || 0).toFixed(1)}%)  |  Пик дня: ${WEEKDAYS_RU[r.busiest_weekday || 0]}`,
      PAD_X + 36,
      y + 138
    );

    // 24h chart
    const hY = y + 220;
    drawGlass(ctx, PAD_X, hY, CARD_W - 2 * PAD_X, 320, 28);
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accent;
    ctx.fillText("АКТИВНОСТЬ ПО ЧАСАМ (00 – 23)", PAD_X + 36, hY + 24);

    const chartX = PAD_X + 38;
    const chartW = CARD_W - 2 * PAD_X - 76;
    const hBase = hY + 258;
    const hMax = 175;
    const hourly = r.hourly_counts || new Array(24).fill(0);
    const maxH = Math.max(1, ...hourly);
    const slotW = chartW / 24;
    const barW = Math.max(12, slotW * 0.68);
    ctx.font = font(400, 18);
    for (let hr = 0; hr < 24; hr++) {
      const cnt = hourly[hr] || 0;
      const bh = cnt > 0 ? Math.max(4, hMax * (cnt / maxH)) : 4;
      const bx = chartX + hr * slotW;
      roundRectPath(ctx, bx, hBase - bh, barW, bh, 5);
      ctx.fillStyle = hr === r.peak_hour ? pal.accent : "#94a3e0";
      ctx.fill();
      if (hr % 3 === 0) {
        ctx.fillStyle = "#b8c4e0";
        ctx.fillText(String(hr).padStart(2, "0"), bx - 2, hBase + 12);
      }
    }

    // 12m chart
    const mY = hY + 344;
    drawGlass(ctx, PAD_X, mY, CARD_W - 2 * PAD_X, 280, 28);
    const busiestM = Math.max(1, Math.min(12, r.busiest_month || 1));
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accentSoft;
    ctx.fillText(`ДИНАМИКА ПО МЕСЯЦАМ  |  ПИК: ${MONTHS_SHORT[busiestM - 1].toUpperCase()}`, PAD_X + 36, mY + 24);

    const mBase = mY + 224;
    const mMaxH = 140;
    const monthly = r.monthly_counts || new Array(12).fill(0);
    const maxM = Math.max(1, ...monthly);
    const mSlot = chartW / 12;
    const mBarW = Math.max(24, mSlot * 0.56);
    ctx.font = font(400, 18);
    for (let mi = 0; mi < 12; mi++) {
      const cnt = monthly[mi] || 0;
      const bh = cnt > 0 ? Math.max(4, mMaxH * (cnt / maxM)) : 4;
      const bx = chartX + mi * mSlot + (mSlot - mBarW) / 2;
      roundRectPath(ctx, bx, mBase - bh, mBarW, bh, 7);
      ctx.fillStyle = mi + 1 === busiestM ? pal.accentSoft : "#a7b3e0";
      ctx.fill();
      ctx.fillStyle = "#b8c4e0";
      ctx.fillText(MONTHS_SHORT[mi], bx + 2, mBase + 10);
    }

    const rY = mY + 304;
    drawGlass(ctx, PAD_X, rY, CARD_W - 2 * PAD_X, 130, 24);
    ctx.font = font(600, 20);
    ctx.fillStyle = pal.accent;
    ctx.fillText("РЕКОРДНЫЙ ДЕНЬ ГОДА (ДЕНЬ X)", PAD_X + 36, rY + 22);
    const recText = r.record_day_date
      ? `${r.record_day_date}: ${fmtNum(r.record_day_count)} твоих сообщений` +
        (r.record_day_top_chat ? `  (топ-чат: ${r.record_day_top_chat})` : "")
      : "Нет данных о рекордном дне";
    ctx.font = font(700, 28);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(truncate(ctx, recText, CARD_W - 2 * PAD_X - 72), PAD_X + 36, rY + 62);

    drawFooter(ctx, pal, r.year, 4);
  }

  function renderCard5(ctx, r) {
    const pal = PALETTES[4];
    drawBackground(ctx, pal);
    const y = drawHeader(ctx, pal, "Твой профиль года", "Архетип и ачивки", r.year);

    drawGlass(ctx, PAD_X, y + 10, CARD_W - 2 * PAD_X, 280, 32);
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accent;
    ctx.fillText("ТВОЙ АРХЕТИП В TELEGRAM", PAD_X + 38, y + 36);
    const arch = r.archetype || {};
    ctx.font = font(700, 54);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(truncate(ctx, arch.title || "Мастер баланса", CARD_W - 2 * PAD_X - 76), PAD_X + 38, y + 76);
    ctx.font = font(600, 26);
    ctx.fillStyle = pal.accentSoft;
    ctx.fillText(truncate(ctx, arch.subtitle || "", CARD_W - 2 * PAD_X - 76), PAD_X + 38, y + 148);
    ctx.font = font(400, 24);
    ctx.fillStyle = "#e0e4f0";
    wrap(ctx, arch.description || "", CARD_W - 2 * PAD_X - 76, 2).forEach((ln, li) =>
      ctx.fillText(ln, PAD_X + 38, y + 196 + li * 34)
    );

    const bY = y + 318;
    ctx.font = font(600, 22);
    ctx.fillStyle = pal.accent;
    ctx.fillText("РАЗБЛОКИРОВАННЫЕ АЧИВКИ", PAD_X, bY);
    const badges = (r.badges || []).slice(0, 6);
    const gap = 20;
    const bw = (CARD_W - 2 * PAD_X - gap) / 2;
    const bh = 136;
    badges.forEach((b, idx) => {
      const col = idx % 2;
      const row = Math.floor(idx / 2);
      const x0 = PAD_X + col * (bw + gap);
      const y0 = bY + 38 + row * (bh + gap);
      drawGlass(ctx, x0, y0, bw, bh, 22);
      ctx.font = font(700, 28);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(truncate(ctx, b.title, bw - 52), x0 + 26, y0 + 22);
      ctx.font = font(600, 22);
      ctx.fillStyle = pal.accent;
      ctx.fillText(truncate(ctx, b.metric_text, bw - 52), x0 + 26, y0 + 62);
      ctx.font = font(400, 18);
      ctx.fillStyle = "#b8c4e0";
      ctx.fillText(truncate(ctx, b.description, bw - 52), x0 + 26, y0 + 96);
    });

    const statY = bY + 38 + 3 * (bh + gap) + 12;
    drawGlass(ctx, PAD_X, statY, CARD_W - 2 * PAD_X, 126, 24);
    const voiceCnt = (r.voice_count || 0) + (r.video_note_count || 0);
    const voiceMin = Math.round((r.voice_total_seconds || 0) / 60);
    const replyTxt =
      r.my_median_reply_sec !== null && r.my_median_reply_sec !== undefined
        ? (r.my_median_reply_sec < 60
            ? `${Math.round(r.my_median_reply_sec)} сек`
            : `${Math.round(r.my_median_reply_sec / 60)} мин`)
        : "—";
    const cols = [
      ["Голосовых и кружков", `${voiceCnt} (${voiceMin} мин)`],
      ["Стикеров отправлено", fmtNum(r.stickers_count)],
      ["Медиана ответа", replyTxt],
    ];
    const colW = (CARD_W - 2 * PAD_X) / 3;
    cols.forEach(([lbl, val], ci) => {
      const cx = PAD_X + ci * colW + 26;
      ctx.font = font(400, 20);
      ctx.fillStyle = "#b8c4e0";
      ctx.fillText(lbl, cx, statY + 24);
      ctx.font = font(700, 32);
      ctx.fillStyle = pal.accent;
      ctx.fillText(truncate(ctx, val, colW - 40), cx, statY + 60);
    });

    drawFooter(ctx, pal, r.year, 5);
  }

  const RENDERERS = [renderCard1, renderCard2, renderCard3, renderCard4, renderCard5];

  function renderCardToCanvas(report, cardIndex) {
    const canvas = document.createElement("canvas");
    canvas.width = CARD_W;
    canvas.height = CARD_H;
    const ctx = canvas.getContext("2d");
    RENDERERS[cardIndex](ctx, report);
    return canvas;
  }

  function renderCardToBlob(report, cardIndex) {
    return new Promise((resolve, reject) => {
      try {
        const canvas = renderCardToCanvas(report, cardIndex);
        canvas.toBlob((blob) => {
          if (blob) resolve(blob);
          else reject(new Error("Не удалось сформировать PNG-карточку."));
        }, "image/png");
      } catch (err) {
        reject(err);
      }
    });
  }

  return {
    CARD_W,
    CARD_H,
    CARD_NAMES,
    renderCardToCanvas,
    renderCardToBlob,
  };
});
