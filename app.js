(function () {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const initData = tg && typeof tg.initData === "string" ? tg.initData : "";
  const isMiniApp = Boolean(initData);
  const isTelegramWebView = Boolean(
    tg && (initData || (typeof tg.platform === "string" && tg.platform !== "unknown" && tg.platform !== ""))
  );
  const canUseSendData = Boolean(
    isTelegramWebView && !initData && tg && typeof tg.sendData === "function"
  );
  const tgUserId =
    tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.id
      ? `user${tg.initDataUnsafe.user.id}`
      : null;

  if (tg) {
    try {
      tg.ready();
      tg.expand();
    } catch (_err) {
      // ignore outside Telegram
    }
  }

  // Determine optional API base URL (?api=... > window.TG_WRAPPED_CONFIG.apiBaseUrl > same origin)
  const urlParams = new URLSearchParams(window.location.search);
  const cfg = window.TG_WRAPPED_CONFIG || {};
  const explicitApi = urlParams.get("api") || cfg.apiBaseUrl || "";
  const apiBase = explicitApi ? explicitApi.replace(/\/+$/, "") : "";

  const MONTHS_SHORT = ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"];
  const MONTHS_NOM = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"];
  const WEEKDAYS_FULL = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"];
  const WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
  const TOTAL_SLIDES = 8;

  // DOM refs
  const modeBadge = document.getElementById("modeBadge");
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("fileInput");
  const dropTitle = document.getElementById("dropTitle");
  const dropHint = document.getElementById("dropHint");
  const yearSelect = document.getElementById("yearSelect");
  const analyzeBtn = document.getElementById("analyzeBtn");
  const progressWrap = document.getElementById("progressWrap");
  const progressFill = document.getElementById("progressFill");
  const progressText = document.getElementById("progressText");
  const errorBox = document.getElementById("errorBox");

  const ownerCard = document.getElementById("ownerCard");
  const ownerSelect = document.getElementById("ownerSelect");
  const recalcOwnerBtn = document.getElementById("recalcOwnerBtn");

  const resultsSection = document.getElementById("resultsSection");
  const resTitle = document.getElementById("resTitle");
  const activeYearSelect = document.getElementById("activeYearSelect");
  const emptyYearBox = document.getElementById("emptyYearBox");
  const sendReportBtn = document.getElementById("sendReportBtn");
  const closeAppBtn = document.getElementById("closeAppBtn");
  const successBox = document.getElementById("successBox");

  const prevSlideBtn = document.getElementById("prevSlideBtn");
  const nextSlideBtn = document.getElementById("nextSlideBtn");
  const slideCounter = document.getElementById("slideCounter");
  const slideContent = document.getElementById("slideContent");
  const heatmapContainer = document.getElementById("heatmapContainer");
  const hoursChartContainer = document.getElementById("hoursChartContainer");
  const monthsChartContainer = document.getElementById("monthsChartContainer");

  const downloadAllCardsBtn = document.getElementById("downloadAllCardsBtn");
  const cardsStatus = document.getElementById("cardsStatus");
  const cardsPreviewList = document.getElementById("cardsPreviewList");
  const chatSearchInput = document.getElementById("chatSearchInput");
  const chatTypeFilter = document.getElementById("chatTypeFilter");
  const chatsTableWrap = document.getElementById("chatsTableWrap");

  const downloadJsonBtn = document.getElementById("downloadJsonBtn");
  const copyJsonBtn = document.getElementById("copyJsonBtn");
  const shrinkZipBtn = document.getElementById("shrinkZipBtn");
  const openBrowserBtn = document.getElementById("openBrowserBtn");
  const openBrowserTopBtn = document.getElementById("openBrowserTopBtn");
  const zipStatus = document.getElementById("zipStatus");

  let selectedFile = null;
  let analysisResult = null;
  let activeYear = null;
  let currentSlide = 0;
  let botConnected = false;
  let cardsRenderedForYear = null;
  let readyZip = null; // { blob, filename, year, ratio, origBytes, zipBytesLen }

  if (isTelegramWebView) {
    modeBadge.textContent = "Mini App • 100% локально";
    openBrowserBtn.classList.remove("hidden");
    if (openBrowserTopBtn) openBrowserTopBtn.classList.remove("hidden");
  }

  window.addEventListener("error", (ev) => {
    const msg = ev && ev.message ? ev.message : "Неизвестная ошибка скрипта.";
    showError(`Ошибка интерфейса: ${msg}`);
  });
  window.addEventListener("unhandledrejection", (ev) => {
    const reason = ev && ev.reason;
    const msg = reason && reason.message ? reason.message : String(reason || "Неизвестная ошибка.");
    showError(`Ошибка обработки: ${msg}`);
  });

  function escapeHtml(val) {
    return String(val === null || val === undefined ? "" : val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtNum(val) {
    if (val === null || val === undefined) return "—";
    if (typeof val === "number" && !Number.isInteger(val)) {
      return val.toFixed(1).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
    }
    return String(Math.round(Number(val))).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  }

  function fmtBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes <= 0) return "0 Б";
    if (bytes < 1024) return `${bytes} Б`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} КБ`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} МБ`;
  }

  function fmtDuration(sec) {
    if (sec === null || sec === undefined) return "—";
    const s = Math.round(Number(sec));
    if (s < 60) return `${s} сек`;
    const m = Math.floor(s / 60);
    const rem = s % 60;
    if (m < 60) return rem && m < 5 ? `${m} мин ${rem} сек` : `${m} мин`;
    return `${Math.floor(m / 60)} ч ${m % 60} мин`;
  }

  function showError(msg) {
    errorBox.textContent = msg;
    errorBox.classList.remove("hidden");
  }

  function hideError() {
    errorBox.classList.add("hidden");
    errorBox.textContent = "";
  }

  function getFilePickerTypes(filename, mimeType) {
    const lower = String(filename || "").toLowerCase();
    if (lower.endsWith(".png")) {
      return [{ description: "PNG image", accept: { "image/png": [".png"] } }];
    }
    if (lower.endsWith(".zip")) {
      return [{ description: "ZIP archive", accept: { "application/zip": [".zip"] } }];
    }
    if (lower.endsWith(".json")) {
      return [{ description: "JSON file", accept: { "application/json": [".json"] } }];
    }
    return [{ description: "File", accept: { [mimeType || "application/octet-stream"]: [] } }];
  }

  function triggerAnchorDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }

  async function saveFileBlob(blob, filename, options) {
    const opts = options || {};
    const mime = blob.type || "application/octet-stream";

    // 1. Inside Telegram WebView (or when requested), prefer native Save dialog
    if (
      opts.preferPicker !== false &&
      typeof window !== "undefined" &&
      typeof window.showSaveFilePicker === "function"
    ) {
      if (isTelegramWebView || opts.forcePicker) {
        try {
          const handle = await window.showSaveFilePicker({
            suggestedName: filename,
            types: getFilePickerTypes(filename, mime),
          });
          const writable = await handle.createWritable();
          await writable.write(blob);
          await writable.close();
          return { status: "saved", method: "picker" };
        } catch (err) {
          if (err && err.name === "AbortError") {
            return { status: "cancelled", method: "picker" };
          }
          // Fall through to share / anchor if SecurityError (e.g. lost user gesture)
          if (opts.stopOnPickerFail) {
            return { status: "gesture_lost", method: "picker" };
          }
        }
      }
    }

    // 2. Native mobile Share Sheet (works great in iOS/Android Telegram WebView)
    if (
      isTelegramWebView &&
      opts.allowShare !== false &&
      typeof File !== "undefined" &&
      typeof navigator !== "undefined" &&
      typeof navigator.share === "function" &&
      typeof navigator.canShare === "function"
    ) {
      try {
        const fileObj = new File([blob], filename, { type: mime });
        if (navigator.canShare({ files: [fileObj] })) {
          await navigator.share({ files: [fileObj], title: filename });
          return { status: "saved", method: "share" };
        }
      } catch (err) {
        if (err && err.name === "AbortError") {
          return { status: "cancelled", method: "share" };
        }
      }
    }

    // 3. Standard browser download link
    triggerAnchorDownload(blob, filename);
    if (isTelegramWebView) {
      return { status: "fallback_webview", method: "anchor" };
    }
    return { status: "saved", method: "anchor" };
  }

  function showWebViewSaveHint(targetEl, extraText) {
    if (!targetEl) return;
    targetEl.textContent =
      extraText ||
      "Если Telegram не показал загрузку файла — нажми «📋 Копировать», сохрани картинку правой кнопкой мыши или нажми «🌐 Открыть в браузере».";
  }

  async function fetchJson(url, options) {
    const opts = options ? Object.assign({}, options) : {};
    const headers = new Headers(opts.headers || {});
    if (!headers.has("Accept")) headers.set("Accept", "application/json");
    if (!headers.has("X-Pinggy-No-Screen")) headers.set("X-Pinggy-No-Screen", "1");
    if (!headers.has("ngrok-skip-browser-warning")) headers.set("ngrok-skip-browser-warning", "true");
    opts.headers = headers;

    const res = await fetch(url, opts);
    const raw = await res.text();
    let data = null;
    try {
      data = raw ? JSON.parse(raw) : {};
    } catch (_err) {
      throw new Error(`Сервер/прокси вернул HTML вместо JSON (HTTP ${res.status}).`);
    }
    return { res, data };
  }

  // Probe optional backend API silently (pure static GitHub Pages returns 404 -> static mode)
  if (cfg.defaultYear) {
    const yStr = String(cfg.defaultYear);
    if (Array.from(yearSelect.options).some((o) => o.value === yStr)) {
      yearSelect.value = yStr;
    }
  }
  const isStaticPagesHost =
    !apiBase &&
    typeof window !== "undefined" &&
    window.location &&
    /\.github\.io$/i.test(window.location.hostname || "");
  if (!isStaticPagesHost) {
    const healthUrl = `${apiBase}/api/health`;
    fetchJson(healthUrl)
      .then(({ res, data }) => {
        if (res.ok && data && data.ok) {
          botConnected = Boolean(data.bot_connected);
          if (data.default_year) {
            const yStr = String(data.default_year);
            if (Array.from(yearSelect.options).some((o) => o.value === yStr)) {
              yearSelect.value = yStr;
            }
          }
          if (botConnected && isMiniApp && analysisResult) {
            sendReportBtn.classList.remove("hidden");
          }
        }
      })
      .catch(() => {
        botConnected = false;
      });
  }

  // Dropzone
  function setSelectedFile(file) {
    hideError();
    ownerCard.classList.add("hidden");
    resultsSection.classList.add("hidden");
    analysisResult = null;
    activeYear = null;
    cardsRenderedForYear = null;
    readyZip = null;
    if (shrinkZipBtn) shrinkZipBtn.textContent = "📦 Сжать выбранный год в .zip";
    if (!file) {
      selectedFile = null;
      analyzeBtn.disabled = true;
      return;
    }
    if (!file.name.toLowerCase().endsWith(".json")) {
      showError("Выбери файл формата .json (обычно result.json из Telegram Desktop).");
      return;
    }
    selectedFile = file;
    dropTitle.textContent = file.name;
    dropHint.textContent = `Размер: ${fmtBytes(file.size)} • Нажми, чтобы заменить`;
    analyzeBtn.disabled = false;
  }

  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
  fileInput.addEventListener("click", () => {
    fileInput.value = "";
  });
  fileInput.addEventListener("change", () => {
    if (fileInput.files && fileInput.files[0]) setSelectedFile(fileInput.files[0]);
  });
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) setSelectedFile(file);
  });

  // --- SVG Charts ---
  function renderHeatmapSvg(r) {
    const counts = r.daily_counts || {};
    const vals = Object.values(counts);
    const maxVal = vals.length ? Math.max(...vals) : 1;
    const startMs = Date.UTC(r.year, 0, 1);
    const endMs = Date.UTC(r.year, 11, 31);
    const startDow = (new Date(startMs).getUTCDay() + 6) % 7; // Mon=0
    const DAY_MS = 86400 * 1000;
    const cell = 12;
    const gap = 3;
    const step = cell + gap;
    const ox = 24;
    const oy = 18;

    const rects = [];
    const mLabels = [];
    const seenM = new Set();
    let cur = startMs - startDow * DAY_MS;
    let col = 0;

    while (cur <= endMs) {
      for (let row = 0; row < 7; row++) {
        const dt = new Date(cur + row * DAY_MS);
        if (dt.getUTCFullYear() !== r.year) continue;
        const m = dt.getUTCMonth();
        if (dt.getUTCDate() <= 7 && !seenM.has(m) && row === 0) {
          seenM.add(m);
          mLabels.push(`<text x="${ox + col * step}" y="11" class="hm-lbl">${MONTHS_SHORT[m]}</text>`);
        }
        const ds = `${r.year}-${String(m + 1).padStart(2, "0")}-${String(dt.getUTCDate()).padStart(2, "0")}`;
        const cnt = counts[ds] || 0;
        let fill = "#1e293b";
        if (cnt > 0) {
          const ratio = cnt / maxVal;
          fill = ratio < 0.25 ? "#1e40af" : ratio < 0.5 ? "#3b82f6" : ratio < 0.75 ? "#8b5cf6" : "#ec4899";
        }
        rects.push(`<rect x="${ox + col * step}" y="${oy + row * step}" width="${cell}" height="${cell}" rx="2" fill="${fill}"><title>${ds}: ${cnt}</title></rect>`);
      }
      cur += 7 * DAY_MS;
      col++;
    }
    const wdLabels = [0, 2, 4, 6].map((i) => `<text x="2" y="${oy + i * step + 9}" class="hm-lbl">${WEEKDAYS_SHORT[i]}</text>`).join("");
    const totalW = ox + col * step + 8;
    const totalH = oy + 7 * step + 6;
    return `<svg viewBox="0 0 ${totalW} ${totalH}" class="heatmap-svg">${wdLabels}${mLabels.join("")}${rects.join("")}</svg>`;
  }

  function renderBarsSvg(values, labels, highlightIdx, color, accent) {
    const w = 520;
    const h = 160;
    const padL = 8, padR = 8, padT = 12, padB = 22;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const n = Math.max(1, values.length);
    const maxV = Math.max(1, ...values);
    const slot = plotW / n;
    const bw = Math.max(6, slot * 0.66);
    const parts = [`<svg viewBox="0 0 ${w} ${h}" class="chart-svg">`];
    for (let i = 0; i < n; i++) {
      const val = values[i] || 0;
      const bh = val > 0 ? Math.max(3, plotH * (val / maxV)) : 3;
      const x = padL + i * slot + (slot - bw) / 2;
      const y = padT + plotH - bh;
      const fill = i === highlightIdx ? accent : color;
      parts.push(`<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="3" fill="${fill}"><title>${escapeHtml(labels[i] || i)}: ${val}</title></rect>`);
      if (labels[i]) {
        parts.push(`<text x="${(x + bw / 2).toFixed(1)}" y="${h - 6}" text-anchor="middle" class="axis-lbl">${escapeHtml(labels[i])}</text>`);
      }
    }
    parts.push("</svg>");
    return parts.join("");
  }

  function renderSlideHtml(r, idx) {
    if (idx === 0) {
      return `
        <h3>✨ Твой ${r.year} год в цифрах</h3>
        <div class="slide-kv">
          <div class="kv-box"><div class="kv-label">Отправлено тобой</div><div class="kv-val">${fmtNum(r.my_messages)}</div></div>
          <div class="kv-box"><div class="kv-label">Всего в чатах</div><div class="kv-val">${fmtNum(r.total_messages_all)}</div></div>
          <div class="kv-box"><div class="kv-label">Активных чатов</div><div class="kv-val">${r.active_chats_total}</div></div>
          <div class="kv-box"><div class="kv-label">Слов написано</div><div class="kv-val">${fmtNum(r.total_words)}</div></div>
          <div class="kv-box"><div class="kv-label">Активных дней</div><div class="kv-val">${r.active_days} / ${r.total_days_in_year}</div></div>
          <div class="kv-box"><div class="kv-label">Макс. стрик</div><div class="kv-val">${r.max_streak_days} дн.</div></div>
        </div>
        <p class="muted small">📚 ${escapeHtml(r.book_comparison)}</p>
        ${r.longest_detox_days ? `<p class="small">🧘 Самый долгий детокс: <b>${r.longest_detox_days} дн.</b> (${escapeHtml(r.longest_detox_range || "")})</p>` : ""}
      `;
    }
    if (idx === 1) {
      const top1 = r.top_chat_by_me ? `🥇 <b>${escapeHtml(r.top_chat_by_me.title)}</b> — ${fmtNum(r.top_chat_by_me.my_messages)} сообщ.` : "—";
      const list = (r.top_personal_chats || []).map((c, i) => `<li><span>${i + 1}. ${escapeHtml(c.title)}</span><b>${fmtNum(c.my_messages)} / ${fmtNum(c.total_messages)}</b></li>`).join("");
      const bal = r.most_balanced_chat ? `<p class="small">⚖️ Баланс 50/50: <b>${escapeHtml(r.most_balanced_chat.title)}</b> (${Math.round(r.most_balanced_chat.my_share * 100)}% / ${100 - Math.round(r.most_balanced_chat.my_share * 100)}%)</p>` : "";
      return `<h3>👥 Круг общения</h3><p class="small">${top1}</p><ul class="slide-list">${list || '<li class="muted">Личных чатов нет</li>'}</ul>${bal}`;
    }
    if (idx === 2) {
      const w1 = r.top_word ? `🏆 «<b>${escapeHtml(r.top_word.word)}</b>» (${fmtNum(r.top_word.count)} раз)` : "—";
      const list = (r.top_words || []).slice(0, 8).map((w, i) => `<li><span>${i + 1}. ${escapeHtml(w.word)}</span><b>${fmtNum(w.count)}</b></li>`).join("");
      const phr = (r.top_phrases || []).slice(0, 3).map((p) => `«${escapeHtml(p.phrase)}»`).join(", ");
      return `<h3>🗣 Словарь года</h3><p class="small">${w1}</p><ul class="slide-list">${list}</ul>${phr ? `<p class="small muted">Фразы: ${phr}</p>` : ""}${r.longest_meaningful_word ? `<p class="small">🔤 Самое длинное слово: <b>${escapeHtml(r.longest_meaningful_word)}</b></p>` : ""}`;
    }
    if (idx === 3) {
      return `
        <h3>⏰ Биоритмы года</h3>
        <div class="slide-kv">
          <div class="kv-box"><div class="kv-label">Хронотип</div><div class="kv-val">${escapeHtml(r.chronotype.icon)} ${escapeHtml(r.chronotype.title)}</div></div>
          <div class="kv-box"><div class="kv-label">Пиковый час</div><div class="kv-val">${String(r.peak_hour).padStart(2, "0")}:00</div></div>
          <div class="kv-box"><div class="kv-label">Ночных сообщ.</div><div class="kv-val">${fmtNum(r.night_messages_count)} (${r.night_messages_pct}%)</div></div>
          <div class="kv-box"><div class="kv-label">Пик недели</div><div class="kv-val">${WEEKDAYS_FULL[r.busiest_weekday || 0]}</div></div>
        </div>
        <p class="small">📈 Активный месяц: <b>${MONTHS_NOM[(r.busiest_month || 1) - 1]}</b> • Выходные: <b>${r.weekend_share_pct}%</b></p>
        ${r.record_day_date ? `<p class="small">💥 День Х: <b>${r.record_day_date}</b> (${fmtNum(r.record_day_count)} сообщ.${r.record_day_top_chat ? `, топ-чат: ${escapeHtml(r.record_day_top_chat)}` : ""})</p>` : ""}
      `;
    }
    if (idx === 4) {
      const m = r.media_counts || {};
      return `
        <h3>🎙 Форматы и стиль</h3>
        <div class="slide-kv">
          <div class="kv-box"><div class="kv-label">Текст</div><div class="kv-val">${fmtNum(m.text || 0)}</div></div>
          <div class="kv-box"><div class="kv-label">Фото</div><div class="kv-val">${fmtNum(m.photo || 0)}</div></div>
          <div class="kv-box"><div class="kv-label">Войсы и кружки</div><div class="kv-val">${r.voice_count + r.video_note_count} (${fmtDuration(r.voice_total_seconds)})</div></div>
          <div class="kv-box"><div class="kv-label">Стикеры</div><div class="kv-val">${fmtNum(r.stickers_count)}</div></div>
        </div>
        <p class="small">📏 Среднее сообщение: <b>${r.avg_words_per_msg}</b> сл. / <b>${Math.round(r.avg_chars_per_msg)}</b> симв. (${escapeHtml(r.messaging_style_label)})</p>
        <p class="small">❓ ${fmtNum(r.question_messages_count)} вопросов • ❗ ${fmtNum(r.exclamation_messages_count)} воскл. • ↩️ ${fmtNum(r.replies_count)} ответов</p>
      `;
    }
    if (idx === 5) {
      const doms = (r.top_domains || []).map((d) => `<li><span>${escapeHtml(d.domain)}</span><b>${fmtNum(d.count)}</b></li>`).join("");
      return `
        <h3>⚡ Скорость и привычки</h3>
        <div class="slide-kv">
          <div class="kv-box"><div class="kv-label">Медиана ответа</div><div class="kv-val">${fmtDuration(r.my_median_reply_sec)}</div></div>
          <div class="kv-box"><div class="kv-label">Очередь (burst)</div><div class="kv-val">${r.avg_burst_length} (макс ${r.max_burst_length})</div></div>
          <div class="kv-box"><div class="kv-label">Форвардов</div><div class="kv-val">${fmtNum(r.forwarded_count)}</div></div>
          <div class="kv-box"><div class="kv-label">Ссылок</div><div class="kv-val">${fmtNum(r.links_count)}</div></div>
        </div>
        <ul class="slide-list">${doms || '<li class="muted">Ссылок не обнаружено</li>'}</ul>
      `;
    }
    if (idx === 6) {
      const badges = (r.badges || []).map((b) => `<div class="badge-item"><b>${escapeHtml(b.icon)} ${escapeHtml(b.title)}</b> — ${escapeHtml(b.metric_text)}<div class="muted small">${escapeHtml(b.description)}</div></div>`).join("");
      return `
        <h3>🏅 ${escapeHtml(r.archetype.title)}</h3>
        <p class="small muted" style="margin-top:-4px;">${escapeHtml(r.archetype.subtitle)}</p>
        <p class="small">${escapeHtml(r.archetype.description)}</p>
        <div class="badge-grid">${badges}</div>
      `;
    }
    return `
      <h3>🎁 Всё готово к сохранению</h3>
      <p class="small">Перейди на вкладку <b>«Карточки (5)»</b>, чтобы скачать 5 PNG-картинок для Stories (1080×1350), или нажми <b>«Отправить итоги в чат с ботом»</b>, чтобы получить слайды и HTML-отчёт прямо в переписке.</p>
      <p class="muted small">🔒 На сервер уходят только агрегированные цифры (~20 КБ), тексты сообщений остаются на твоём устройстве.</p>
    `;
  }

  function renderChatsTable() {
    if (!analysisResult || !activeYear) return;
    const r = analysisResult.reports[String(activeYear)];
    if (!r) return;
    const q = chatSearchInput.value.trim().toLowerCase();
    const filter = chatTypeFilter.value;
    const rows = (r.top_chats_all || []).filter((c) => {
      if (filter !== "all" && c.chat_type !== filter) return false;
      if (q && !c.title.toLowerCase().includes(q)) return false;
      return true;
    });
    if (!rows.length) {
      chatsTableWrap.innerHTML = '<p class="muted small">Ничего не найдено</p>';
      return;
    }
    const typeLbl = { personal: "Личный", group: "Группа", saved: "Избранное" };
    chatsTableWrap.innerHTML = `
      <table>
        <thead><tr><th>Чат</th><th>Тип</th><th>Твои</th><th>Всего</th><th>Слово</th></tr></thead>
        <tbody>
          ${rows.map((c) => `
            <tr>
              <td><b>${escapeHtml(c.title)}</b></td>
              <td>${escapeHtml(typeLbl[c.chat_type] || c.chat_type)}</td>
              <td>${fmtNum(c.my_messages)}</td>
              <td>${fmtNum(c.total_messages)}</td>
              <td>${escapeHtml(c.top_word || "—")}</td>
            </tr>`).join("")}
        </tbody>
      </table>`;
  }

  function renderCardsTabIfNeeded() {
    if (!analysisResult || !activeYear || cardsRenderedForYear === activeYear) return;
    const r = analysisResult.reports[String(activeYear)];
    if (!r || !window.TGCanvasCards) return;

    cardsPreviewList.innerHTML = "";
    if (cardsStatus) cardsStatus.textContent = "";

    for (let i = 0; i < window.TGCanvasCards.CARD_NAMES.length; i++) {
      const cardFilename = `${r.year}_${window.TGCanvasCards.CARD_NAMES[i]}`;
      const wrap = document.createElement("div");
      wrap.className = "card-preview";
      const canvas = window.TGCanvasCards.renderCardToCanvas(r, i);

      // Use real <img> so right-click "Save image" / mobile long-press works even inside Telegram WebView
      let previewEl = canvas;
      if (typeof canvas.toDataURL === "function") {
        const img = document.createElement("img");
        img.src = canvas.toDataURL("image/png");
        img.alt = `Карточка ${i + 1}/5`;
        previewEl = img;
      }
      wrap.appendChild(previewEl);

      const btnRow = document.createElement("div");
      btnRow.className = "card-btn-row";

      const dlBtn = document.createElement("button");
      dlBtn.type = "button";
      dlBtn.className = "btn btn-secondary";
      dlBtn.textContent = `💾 Скачать ${i + 1}/5`;
      dlBtn.addEventListener("click", async () => {
        try {
          const blob = await window.TGCanvasCards.renderCardToBlob(r, i);
          const res = await saveFileBlob(blob, cardFilename);
          if (res.status === "saved") {
            if (cardsStatus) cardsStatus.textContent = `✅ Карточка ${i + 1}/5 сохранена: ${cardFilename}`;
          } else if (res.status === "fallback_webview") {
            showWebViewSaveHint(
              cardsStatus,
              `Отправлено на скачивание (${cardFilename}). Если Telegram заблокировал сохранение — нажми «📋 Копировать» (потом Ctrl+V в чат), ПКМ → «Сохранить картинку» или «🌐 Открыть в браузере».`
            );
          }
        } catch (err) {
          if (cardsStatus) cardsStatus.textContent = err && err.message ? err.message : "Ошибка сохранения карточки.";
        }
      });

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn btn-secondary";
      copyBtn.textContent = "📋 Копировать";
      copyBtn.addEventListener("click", async () => {
        try {
          if (
            typeof navigator === "undefined" ||
            !navigator.clipboard ||
            typeof navigator.clipboard.write !== "function" ||
            typeof ClipboardItem === "undefined"
          ) {
            throw new Error("Буфер обмена для изображений недоступен в этом WebView — нажми ПКМ по картинке → «Копировать/Сохранить».");
          }
          const blob = await window.TGCanvasCards.renderCardToBlob(r, i);
          await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
          if (cardsStatus) cardsStatus.textContent = `✅ Карточка ${i + 1}/5 скопирована! Вставь её (Ctrl+V) в любой чат Telegram.`;
        } catch (err) {
          if (cardsStatus) cardsStatus.textContent = err && err.message ? err.message : "Не удалось скопировать картинку.";
        }
      });

      btnRow.appendChild(dlBtn);
      btnRow.appendChild(copyBtn);
      wrap.appendChild(btnRow);
      cardsPreviewList.appendChild(wrap);
    }
    cardsRenderedForYear = activeYear;
  }

  function renderActiveReport() {
    if (!analysisResult || !activeYear) return;
    const r = analysisResult.reports[String(activeYear)];
    if (!r) return;

    resTitle.textContent = `Итоги ${r.year}${r.owner_name ? ` • ${r.owner_name}` : ""}`;
    slideCounter.textContent = `${currentSlide + 1} / ${TOTAL_SLIDES}`;
    slideContent.innerHTML = renderSlideHtml(r, currentSlide);

    heatmapContainer.innerHTML = renderHeatmapSvg(r);
    const hLabels = Array.from({ length: 24 }, (_, h) => (h % 3 === 0 ? String(h).padStart(2, "0") : ""));
    hoursChartContainer.innerHTML = renderBarsSvg(r.hourly_counts || [], hLabels, r.peak_hour, "#6366f1", "#f59e0b");
    monthsChartContainer.innerHTML = renderBarsSvg(r.monthly_counts || [], MONTHS_SHORT, (r.busiest_month || 1) - 1, "#10b981", "#ec4899");

    renderChatsTable();
    if (!document.getElementById("panel-cards").classList.contains("hidden")) {
      renderCardsTabIfNeeded();
    }

    if (botConnected && isMiniApp) {
      sendReportBtn.textContent = "🚀 Отправить итоги в чат с ботом (~20 КБ)";
      sendReportBtn.classList.remove("hidden");
    } else if (canUseSendData) {
      sendReportBtn.textContent = "🚀 Отправить итоги в чат бота (получить 5 PNG + HTML)";
      sendReportBtn.classList.remove("hidden");
    }
  }

  // Tabs
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
      btn.classList.add("active");
      const tab = btn.dataset.tab;
      document.getElementById(`panel-${tab}`).classList.remove("hidden");
      if (tab === "cards") renderCardsTabIfNeeded();
    });
  });

  prevSlideBtn.addEventListener("click", () => {
    currentSlide = (currentSlide - 1 + TOTAL_SLIDES) % TOTAL_SLIDES;
    renderActiveReport();
  });
  nextSlideBtn.addEventListener("click", () => {
    currentSlide = (currentSlide + 1) % TOTAL_SLIDES;
    renderActiveReport();
  });
  chatSearchInput.addEventListener("input", renderChatsTable);
  chatTypeFilter.addEventListener("change", renderChatsTable);
  activeYearSelect.addEventListener("change", () => {
    activeYear = Number(activeYearSelect.value);
    cardsRenderedForYear = null;
    readyZip = null;
    if (shrinkZipBtn) shrinkZipBtn.textContent = "📦 Сжать выбранный год в .zip";
    currentSlide = 0;
    renderActiveReport();
  });

  async function runAnalysis(ownerOverride) {
    if (!selectedFile) return;
    hideError();
    ownerCard.classList.add("hidden");
    resultsSection.classList.add("hidden");
    successBox.classList.add("hidden");
    closeAppBtn.classList.add("hidden");
    emptyYearBox.classList.add("hidden");
    zipStatus.textContent = "";

    analyzeBtn.disabled = true;
    progressWrap.classList.remove("hidden");
    progressFill.style.width = "0%";
    progressText.textContent = "Читаю result.json локально...";

    try {
      const requestedYear = yearSelect.value ? Number.parseInt(yearSelect.value, 10) : null;
      const res = await window.TGAnalyticsEngine.analyzeExportFile(
        selectedFile,
        {
          targetYear: null, // parse up to 5 latest years in ONE streaming pass!
          maxYears: 5,
          ownerId: ownerOverride ? ownerOverride.id : tgUserId,
          ownerName: ownerOverride ? ownerOverride.name : null,
          sourceKind: "webapp_client",
        },
        (p) => {
          progressFill.style.width = `${p.percent}%`;
          progressText.textContent = `${p.percent}% • ${fmtBytes(p.bytesProcessed)} / ${fmtBytes(p.totalBytes)} • чатов: ${p.chatsScanned}, сообщ.: ${fmtNum(p.messagesScanned)}`;
        }
      );

      // Single-chat owner disambiguation
      const reportYears = Object.keys(res.reports).sort((a, b) => Number(b) - Number(a));
      const hasAnyMyMsgs = reportYears.some((y) => res.reports[y].my_messages > 0);
      if (!res.isFullExport && !hasAnyMyMsgs && res.candidateSenders.length > 0 && !ownerOverride) {
        ownerSelect.innerHTML = "";
        for (const c of res.candidateSenders) {
          const opt = document.createElement("option");
          opt.value = JSON.stringify({ id: c.id, name: c.name });
          opt.textContent = `${c.name} (${fmtNum(c.count)} сообщ.)`;
          ownerSelect.appendChild(opt);
        }
        ownerCard.classList.remove("hidden");
        return;
      }

      if (reportYears.length === 0) {
        throw new Error("В файле не найдено сообщений в личных или групповых чатах.");
      }

      analysisResult = res;
      cardsRenderedForYear = null;
      currentSlide = 0;

      // Pick requested year if present, otherwise newest available
      if (requestedYear && res.reports[String(requestedYear)]) {
        activeYear = requestedYear;
      } else {
        activeYear = Number(reportYears[0]);
        if (requestedYear) {
          emptyYearBox.textContent = `За ${requestedYear} год сообщений не найдено — показан ${activeYear} год.`;
          emptyYearBox.classList.remove("hidden");
        }
      }

      activeYearSelect.innerHTML = "";
      for (const y of reportYears) {
        const opt = document.createElement("option");
        opt.value = y;
        opt.textContent = `${y} год`;
        if (Number(y) === activeYear) opt.selected = true;
        activeYearSelect.appendChild(opt);
      }
      if (reportYears.length > 1) activeYearSelect.classList.remove("hidden");
      else activeYearSelect.classList.add("hidden");

      renderActiveReport();
      resultsSection.classList.remove("hidden");
    } catch (err) {
      showError(err && err.message ? err.message : "Не удалось проанализировать файл.");
    } finally {
      analyzeBtn.disabled = !selectedFile;
    }
  }

  analyzeBtn.addEventListener("click", () => runAnalysis(null));
  recalcOwnerBtn.addEventListener("click", () => {
    if (!ownerSelect.value) return;
    runAnalysis(JSON.parse(ownerSelect.value));
  });

  downloadAllCardsBtn.addEventListener("click", async () => {
    if (!analysisResult || !activeYear || !window.TGCanvasCards) return;
    const r = analysisResult.reports[String(activeYear)];
    downloadAllCardsBtn.disabled = true;
    try {
      const blobs = [];
      const files = [];
      for (let i = 0; i < window.TGCanvasCards.CARD_NAMES.length; i++) {
        const fname = `${r.year}_${window.TGCanvasCards.CARD_NAMES[i]}`;
        const blob = await window.TGCanvasCards.renderCardToBlob(r, i);
        blobs.push({ blob, fname });
        if (typeof File !== "undefined") {
          files.push(new File([blob], fname, { type: "image/png" }));
        }
      }

      // 1. Mobile WebView / modern browsers: share all 5 cards at once
      if (
        isTelegramWebView &&
        files.length === 5 &&
        typeof navigator !== "undefined" &&
        typeof navigator.share === "function" &&
        typeof navigator.canShare === "function" &&
        navigator.canShare({ files })
      ) {
        try {
          await navigator.share({ files, title: `Telegram Wrapped ${r.year}` });
          if (cardsStatus) cardsStatus.textContent = "✅ Все 5 карточек переданы в меню сохранения.";
          return;
        } catch (err) {
          if (err && err.name === "AbortError") return;
        }
      }

      // 2. Desktop Telegram WebView cannot reliably save 5 blob links automatically
      if (isTelegramWebView) {
        if (canUseSendData) {
          if (cardsStatus) {
            cardsStatus.textContent =
              "Внутри WebView Telegram блокирует пакетное скачивание. Нажми «🚀 Отправить итоги в чат бота» наверху — бот пришлёт все 5 PNG прямо в чат! Либо сохраняй карточки по одной / через «🌐 Открыть в браузере».";
          }
        } else {
          showWebViewSaveHint(
            cardsStatus,
            "Внутри WebView Telegram блокирует пакетное скачивание. Сохраняй карточки по одной кнопкой ниже, нажимай «📋 Копировать» (Ctrl+V в чат) или открой страницу в браузере кнопкой «🌐 Открыть в браузере»."
          );
        }
        return;
      }

      // 3. Regular browser: trigger all 5 downloads sequentially
      for (const item of blobs) {
        triggerAnchorDownload(item.blob, item.fname);
        await new Promise((res) => setTimeout(res, 250));
      }
      if (cardsStatus) cardsStatus.textContent = "✅ Все 5 карточек отправлены в «Загрузки».";
    } catch (err) {
      if (cardsStatus) cardsStatus.textContent = err && err.message ? err.message : "Ошибка сохранения карточек.";
    } finally {
      downloadAllCardsBtn.disabled = false;
    }
  });

  downloadJsonBtn.addEventListener("click", async () => {
    if (!analysisResult || !activeYear) return;
    const r = analysisResult.reports[String(activeYear)];
    const fname = `wrapped_${r.year}.json`;
    const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json;charset=utf-8" });
    const res = await saveFileBlob(blob, fname);
    if (res.status === "saved") {
      zipStatus.textContent = `✅ Файл ${fname} сохранён.`;
    } else if (res.status === "fallback_webview") {
      showWebViewSaveHint(
        zipStatus,
        `Попытка сохранить ${fname}. Если Telegram заблокировал скачивание — нажми «📋 Скопировать JSON-отчёт» или «🌐 Открыть в браузере».`
      );
    }
  });

  if (copyJsonBtn) {
    copyJsonBtn.addEventListener("click", async () => {
      if (!analysisResult || !activeYear) return;
      const r = analysisResult.reports[String(activeYear)];
      const text = JSON.stringify(r, null, 2);
      try {
        if (typeof navigator !== "undefined" && navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(text);
          zipStatus.textContent = "✅ JSON-отчёт скопирован в буфер обмена!";
        } else {
          throw new Error("Буфер обмена недоступен в этом WebView.");
        }
      } catch (err) {
        zipStatus.textContent = err && err.message ? err.message : "Не удалось скопировать JSON.";
      }
    });
  }

  shrinkZipBtn.addEventListener("click", async () => {
    if (!selectedFile || !activeYear) return;

    // If ZIP is already packed for this year (e.g. after async gesture expiration), save immediately
    if (readyZip && readyZip.year === activeYear) {
      const res = await saveFileBlob(readyZip.blob, readyZip.filename);
      if (res.status === "saved") {
        zipStatus.textContent = `✅ Архив ${readyZip.filename} сохранён (${fmtBytes(readyZip.origBytes)} → ${fmtBytes(readyZip.zipBytesLen)}).`;
      } else if (res.status === "fallback_webview") {
        showWebViewSaveHint(
          zipStatus,
          `Попытка сохранить ${readyZip.filename}. Если Telegram блокирует скачивание .zip — нажми «🌐 Открыть в браузере», там скачивается в 1 клик.`
        );
      }
      return;
    }

    shrinkZipBtn.disabled = true;
    zipStatus.textContent = `Упаковываю ${activeYear} год в .zip...`;
    try {
      const res = await window.TGExportProcessor.processExportFile(selectedFile, {
        targetYear: activeYear,
        excludeChannelsBots: true,
        slimMode: true,
      });
      const blob = new Blob([res.zipBytes], { type: "application/zip" });
      readyZip = {
        blob,
        filename: res.zipFilename,
        year: activeYear,
        ratio: res.stats.compressionRatio,
        origBytes: res.stats.originalBytes,
        zipBytesLen: res.stats.zipBytesLen,
      };
      shrinkZipBtn.textContent = `💾 Сохранить готовый ${res.zipFilename}`;
      const saveRes = await saveFileBlob(blob, res.zipFilename, { stopOnPickerFail: true });
      if (saveRes.status === "saved") {
        zipStatus.textContent = `✅ Готово: ${fmtBytes(res.stats.originalBytes)} → ${fmtBytes(res.stats.zipBytesLen)} (в ${res.stats.compressionRatio}× меньше).`;
      } else if (saveRes.status === "gesture_lost") {
        zipStatus.textContent = `✅ Архив ${res.zipFilename} готов (${fmtBytes(res.stats.zipBytesLen)}). Нажми «💾 Сохранить готовый ${res.zipFilename}» ещё раз, чтобы открыть диалог сохранения.`;
      } else if (saveRes.status === "fallback_webview") {
        showWebViewSaveHint(
          zipStatus,
          `Архив ${res.zipFilename} готов (${fmtBytes(res.stats.originalBytes)} → ${fmtBytes(res.stats.zipBytesLen)}). Если Telegram блокирует скачивание — нажми «🌐 Открыть в браузере».`
        );
      }
    } catch (err) {
      zipStatus.textContent = err && err.message ? err.message : "Ошибка упаковки в ZIP.";
    } finally {
      shrinkZipBtn.disabled = false;
    }
  });

  sendReportBtn.addEventListener("click", async () => {
    if (!analysisResult || !activeYear) return;
    hideError();
    successBox.classList.add("hidden");

    // Mode 1: Direct zero-server send via Telegram.WebApp.sendData() (from Reply keyboard button)
    if (canUseSendData) {
      try {
        const rep = analysisResult.reports[String(activeYear)];
        const compact = window.TGAnalyticsEngine.encodeCompactReport(rep, 3900);
        tg.sendData(compact);
        successBox.textContent = "✅ Итоги переданы боту!";
        successBox.classList.remove("hidden");
      } catch (err) {
        showError(err && err.message ? err.message : "Не удалось передать итоги боту.");
      }
      return;
    }

    // Mode 2: Hybrid API backend (POST /api/report)
    if (!isMiniApp) return;
    sendReportBtn.disabled = true;
    const prev = sendReportBtn.textContent;
    sendReportBtn.textContent = "⏳ Отправляю готовые итоги (~20 КБ)...";

    try {
      const payload = {
        initData,
        active_year: activeYear,
        report: analysisResult.reports[String(activeYear)],
        reports: analysisResult.reports,
        available_years: analysisResult.availableYears,
      };
      const { res, data } = await fetchJson(`${apiBase}/api/report`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok || !data.ok) {
        throw new Error(data.error || `Ошибка сервера (HTTP ${res.status})`);
      }
      successBox.textContent = data.sent_to_chat
        ? "✅ Итоги сохранены и уже отправлены тебе в чат с ботом!"
        : "✅ Итоги сохранены! Открой /report в чате с ботом.";
      successBox.classList.remove("hidden");
      closeAppBtn.classList.remove("hidden");
    } catch (err) {
      showError(err && err.message ? err.message : "Не удалось отправить итоги.");
    } finally {
      sendReportBtn.disabled = false;
      sendReportBtn.textContent = prev;
    }
  });

  closeAppBtn.addEventListener("click", () => {
    if (tg && typeof tg.close === "function") tg.close();
  });

  function openInExternalBrowser() {
    if (tg && typeof tg.openLink === "function") {
      tg.openLink(window.location.href);
    } else {
      window.open(window.location.href, "_blank");
    }
  }

  openBrowserBtn.addEventListener("click", openInExternalBrowser);
  if (openBrowserTopBtn) {
    openBrowserTopBtn.addEventListener("click", openInExternalBrowser);
  }
})();
