/* Client-side Telegram Year Wrapped analytics engine (100% browser / Node.js).
 * Ports text_nlp.py, persona.py, telegram_export.py normalization, and engine.py
 * with exact YearWrappedReport JSON schema parity.
 */
(function (root, factory) {
  let processor = null;
  if (typeof module === "object" && module.exports) {
    try {
      processor = require("./export_processor.js");
    } catch (_err) {
      processor = null;
    }
  } else if (root && root.TGExportProcessor) {
    processor = root.TGExportProcessor;
  }
  const api = factory(processor);
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.TGAnalyticsEngine = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function (TGExportProcessor) {
  "use strict";

  const INITIATION_GAP_SECONDS = 4 * 3600;
  const MAX_REPLY_GAP_SECONDS = 8 * 3600;
  const BURST_GAP_SECONDS = 120;

  // --- Stop words (RU + EN parity with src/tg_wrapped/analytics/text_nlp.py) ---
  const STOP_WORDS = new Set([
    // RU
    "и", "в", "во", "не", "что", "он", "на", "я", "с", "со", "как", "а", "то", "все", "всё",
    "она", "так", "его", "но", "да", "ты", "к", "у", "же", "вы", "за", "бы", "по", "только",
    "ее", "её", "мне", "было", "вот", "от", "меня", "еще", "ещё", "нет", "о", "из", "ему",
    "теперь", "когда", "даже", "ну", "вдруг", "ли", "если", "уже", "или", "ни", "быть", "был",
    "него", "до", "вас", "нибудь", "опять", "уж", "вам", "ведь", "там", "потом", "себя",
    "ничего", "ей", "может", "они", "тут", "где", "есть", "надо", "ней", "для", "мы", "тебя",
    "их", "чем", "была", "сам", "чтоб", "без", "будто", "чего", "раз", "тоже", "себе", "под",
    "будет", "ж", "тогда", "кто", "этот", "того", "потому", "этого", "какой", "совсем", "ним",
    "здесь", "этом", "один", "почти", "мой", "тем", "чтобы", "нее", "неё", "сейчас", "были",
    "куда", "зачем", "всех", "никогда", "можно", "при", "наконец", "два", "об", "другой",
    "хоть", "после", "над", "больше", "тот", "через", "эти", "нас", "про", "всего", "них",
    "какая", "много", "разве", "три", "эту", "моя", "впрочем", "хорошо", "свою", "этой",
    "перед", "иногда", "лучше", "чуть", "том", "нельзя", "такой", "им", "более", "всегда",
    "конечно", "всю", "между", "это", "этих", "этим", "такое", "такие", "такая",
    "какие", "какое", "который", "которая", "которые", "которого", "которой",
    "очень", "просто", "вообще", "прям", "короче", "типа", "кстати", "вроде", "наверное",
    "могу", "можешь", "можем", "буду", "будешь", "будем", "будут",
    "свой", "свои", "своя", "своё", "свое", "твой", "твоя", "твои", "твоё", "твое",
    "наш", "наша", "наши", "наше", "ваш", "ваша", "ваши", "ваше", "либо", "пока", "давай",
    "давайте", "ладно", "ок", "окей", "ага", "угу", "хм", "ой", "эй", "блин", "кст",
    "спс", "пж", "ща", "щас", "эт", "че", "чё", "чо", "как-то", "что-то", "кто-то", "где-то",
    "почему", "откуда", "сколько", "поэтому", "причём", "причем", "однако", "зато",
    "значит", "пусть", "пускай", "весь", "вся", "всякий", "каждый", "любой",
    "сама", "само", "сами", "самый", "самая", "самое", "самые", "сюда", "туда",
    "оттуда", "отсюда", "вместе", "рядом", "около", "вокруг", "внутри", "снаружи", "сразу",
    "скоро", "давно", "недавно", "рано", "поздно", "сегодня", "вчера", "завтра", "утром",
    "днем", "днём", "вечером", "ночью", "норм", "нормально", "понятно", "ясно", "точно",
    "реально", "действительно", "видимо", "скорее", "пожалуй", "возможно", "кажется",
    "думаю", "знаю", "хочу", "нужно", "должен", "должна", "должны",
    "бывает", "стал", "стала", "стало", "стали", "делать", "сделать", "имеет",
    "неа", "нету", "ток", "тока", "те", "тебе", "мной", "тобой", "нами",
    "вами", "ими", "нём", "нем", "ею", "ною", "всем", "всём", "всеми",
    "привет", "здравствуйте", "спасибо", "пожалуйста",
    // EN
    "the", "be", "to", "of", "and", "a", "in", "that", "have", "i", "it", "for", "not",
    "on", "with", "he", "as", "you", "do", "at", "this", "but", "his", "by", "from",
    "they", "we", "say", "her", "she", "or", "an", "will", "my", "one", "all", "would",
    "there", "their", "what", "so", "up", "out", "if", "about", "who", "get", "which",
    "go", "me", "when", "make", "can", "like", "time", "no", "just", "him", "know", "take",
    "people", "into", "year", "your", "good", "some", "could", "them", "see", "other",
    "than", "then", "now", "look", "only", "come", "its", "over", "think", "also", "back",
    "after", "use", "two", "how", "our", "work", "first", "well", "way", "even", "new",
    "want", "because", "any", "these", "give", "day", "most", "us", "is", "are", "was",
    "were", "been", "being", "has", "had", "did", "does", "doing", "am", "im", "i'm",
    "ok", "okay", "yes", "yeah", "yep", "nope", "lol", "lmao", "omg", "idk", "btw",
    "very", "much", "more", "really", "actually", "here", "where", "why",
  ]);

  // --- Russian Snowball / Porter stemmer ---
  const RU_PERFECTIVE_GROUND = /(ив|ивши|ившись|ыв|ывши|ывшись)$|(?<=[ая])(в|вши|вшись)$/;
  const RU_REFLEXIVE = /(с[яь])$/;
  const RU_ADJECTIVE = /(ее|ие|ые|ое|ими|ыми|ей|ий|ый|ой|ем|им|ым|ом|его|ого|ему|ому|их|ых|ую|юю|ая|яя|ою|ею)$/;
  const RU_PARTICIPLE = /(ивш|ывш|ующ)$|(?<=[ая])(ем|нн|вш|ющ|щ)$/;
  const RU_VERB = /(ила|ыла|ена|ейте|уйте|ите|или|ыли|ей|уй|ил|ыл|им|ым|ен|ило|ыло|ено|ят|ует|уют|ит|ыт|ены|ить|ыть|ишь|ую|ю)$|(?<=[ая])(ла|на|ете|йте|ли|й|л|ем|н|ло|но|ет|ют|ны|ть|ешь|нно)$/;
  const RU_NOUN = /(а|ев|ов|ие|ье|е|иями|ями|ами|еи|ии|и|ией|ей|ой|ий|й|иям|ям|ием|ем|ам|ом|о|у|ах|иях|ях|ы|ь|ию|ью|ю|ия|ья|я)$/;
  const RU_RVRE = /^(.*?[аеиоуыэюя])(.*)$/;
  const RU_DERIVATIONAL = /.*[^аеиоуыэюя]+[аеиоуыэюя].*ость?$/;
  const RU_DER = /ость?$/;
  const RU_SUPERLATIVE = /(ейше|ейш)$/;
  const RU_I = /и$/;
  const RU_P = /ь$/;
  const RU_NN = /нн$/;

  function stemRussian(word) {
    let w = word.toLowerCase().replace(/ё/g, "е");
    const m = RU_RVRE.exec(w);
    if (!m) return w;
    const start = m[1];
    let rv = m[2];
    if (!rv) return w;

    let temp = rv.replace(RU_PERFECTIVE_GROUND, "");
    if (temp === rv) {
      rv = rv.replace(RU_REFLEXIVE, "");
      temp = rv.replace(RU_ADJECTIVE, "");
      if (temp !== rv) {
        rv = temp.replace(RU_PARTICIPLE, "");
      } else {
        temp = rv.replace(RU_VERB, "");
        rv = temp === rv ? rv.replace(RU_NOUN, "") : temp;
      }
    } else {
      rv = temp;
    }

    rv = rv.replace(RU_I, "");
    if (RU_DERIVATIONAL.test(rv)) {
      rv = rv.replace(RU_DER, "");
    }
    temp = rv.replace(RU_P, "");
    if (temp === rv) {
      rv = rv.replace(RU_SUPERLATIVE, "").replace(RU_NN, "н");
    } else {
      rv = temp;
    }
    return start + rv;
  }

  function stemEnglish(word) {
    let w = word.toLowerCase();
    if (w.length < 4) return w;
    if (w.endsWith("ies") && w.length > 4) return w.slice(0, -3) + "y";
    if (w.endsWith("ing") && w.length > 5) return w.slice(0, -3);
    if (w.endsWith("ed") && w.length > 4) return w.slice(0, -2);
    if (w.endsWith("es") && w.length > 4) return w.slice(0, -2);
    if (w.endsWith("s") && !w.endsWith("ss") && w.length > 3) return w.slice(0, -1);
    return w;
  }

  const CYRILLIC_RE = /[а-яА-ЯёЁ]/;
  const stemCache = new Map();

  function normalizeWordKey(word) {
    const cleaned = word.toLowerCase().replace(/ё/g, "е");
    if (stemCache.has(cleaned)) return stemCache.get(cleaned);
    let key;
    try {
      key = CYRILLIC_RE.test(cleaned) ? stemRussian(cleaned) : stemEnglish(cleaned);
    } catch (_err) {
      key = cleaned;
    }
    if (stemCache.size < 50000) stemCache.set(cleaned, key);
    return key;
  }

  const CODE_BLOCK_RE = /```[\s\S]*?```|`[^`\n]+`/g;
  const URL_RE = /(?:https?:\/\/|t\.me\/|www\.)[^\s<>"'()[\]]+/gi;
  const MENTION_RE = /@[A-Za-z0-9_]{3,}/g;
  const SENTENCE_SPLIT_RE = /[.!?\n;]+/;
  const WORD_RE = /[a-zA-Zа-яА-ЯёЁ]+(?:-[a-zA-Zа-яА-ЯёЁ]+)*/g;
  const REPEAT_CHAR_RE = /(.)\1{3,}/;
  const AHAHA_RE = /(?:[ах]{4,}|хах[а-я]*|ахах[а-я]*|пхах[а-я]*|хых[а-я]*|bwaha+|haha+)/gi;
  const LOL_RE = /(^|[^а-яa-zё])(?:лол|кек|ор|ору|ахаха|lol|lmao|rofl)(?=$|[^а-яa-zё])/gi;
  const BRACKETS_LAUGH_RE = /\){2,}/g;
  const LAUGH_EMOJI_SET = new Set(["😂", "🤣", "😆", "😹", "🤭"]);
  let EMOJI_RE = null;
  try {
    EMOJI_RE = /\p{Extended_Pictographic}(?:\uFE0F|\u200D\p{Extended_Pictographic})*/gu;
  } catch (_err) {
    EMOJI_RE = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu;
  }

  function isStopWord(word) {
    return STOP_WORDS.has(word) || STOP_WORDS.has(word.replace(/ё/g, "е"));
  }

  function stripNoise(text) {
    if (!text) return "";
    return text.replace(CODE_BLOCK_RE, " ").replace(URL_RE, " ").replace(MENTION_RE, " ");
  }

  function tokenizeWords(text) {
    const cleaned = stripNoise(text);
    if (!cleaned) return [];
    const tokens = [];
    WORD_RE.lastIndex = 0;
    let m;
    while ((m = WORD_RE.exec(cleaned)) !== null) {
      const tok = m[0].toLowerCase().replace(/^-+|-+$/g, "");
      if (tok.length >= 2) tokens.push(tok);
    }
    return tokens;
  }

  function isMeaningfulLongestCandidate(word) {
    if (word.length < 4 || word.length > 35) return false;
    if (isStopWord(word)) return false;
    if (REPEAT_CHAR_RE.test(word)) return false;
    const uniq = new Set(word.replace(/-/g, ""));
    return uniq.size >= 3;
  }

  function extractSentenceBigrams(text) {
    const cleaned = stripNoise(text);
    if (!cleaned) return [];
    const bigrams = [];
    const sentences = cleaned.split(SENTENCE_SPLIT_RE);
    for (let s = 0; s < sentences.length; s++) {
      const sent = sentences[s];
      const tokens = [];
      WORD_RE.lastIndex = 0;
      let m;
      while ((m = WORD_RE.exec(sent)) !== null) {
        const tok = m[0].toLowerCase().replace(/^-+|-+$/g, "");
        if (tok.length >= 2) tokens.push(tok);
      }
      for (let i = 0; i < tokens.length - 1; i++) {
        const w1 = tokens[i];
        const w2 = tokens[i + 1];
        if (w1 === w2) continue;
        if (isStopWord(w1) || isStopWord(w2)) continue;
        if (REPEAT_CHAR_RE.test(w1) || REPEAT_CHAR_RE.test(w2)) continue;
        bigrams.push(`${w1} ${w2}`);
      }
    }
    return bigrams;
  }

  function extractEmojis(text) {
    if (!text) return [];
    const res = text.match(EMOJI_RE);
    return res || [];
  }

  function detectLaughStyles(text) {
    if (!text) return null;
    let out = null;
    const ahaha = text.match(AHAHA_RE);
    if (ahaha && ahaha.length) {
      out = out || {};
      out.ahaha = ahaha.length;
    }
    const lol = text.match(LOL_RE);
    if (lol && lol.length) {
      out = out || {};
      out.lol = lol.length;
    }
    const br = text.match(BRACKETS_LAUGH_RE);
    if (br && br.length) {
      out = out || {};
      out.brackets = br.length;
    }
    let emoCnt = 0;
    for (const ch of text) {
      if (LAUGH_EMOJI_SET.has(ch)) emoCnt++;
    }
    if (emoCnt > 0) {
      out = out || {};
      out.emoji = emoCnt;
    }
    return out;
  }

  function extractDomains(text, explicitLinks) {
    const urls = explicitLinks && explicitLinks.length ? explicitLinks.slice() : [];
    if (text) {
      const found = text.match(URL_RE);
      if (found) {
        for (const u of found) urls.push(u);
      }
    }
    const domains = [];
    for (const raw of urls) {
      let cand = String(raw || "").replace(/^[.,;:!?()[\]<>"']+|[.,;:!?()[\]<>"']+$/g, "");
      if (!cand) continue;
      if (!/^[a-zA-Z]+:\/\//.test(cand)) cand = "https://" + cand;
      let host = "";
      try {
        host = new URL(cand).hostname.toLowerCase();
      } catch (_err) {
        continue;
      }
      if (host.startsWith("www.")) host = host.slice(4);
      if (!host || !host.includes(".") || host.length > 80) continue;
      domains.push(host);
    }
    return domains;
  }

  function incMap(map, key, delta) {
    map.set(key, (map.get(key) || 0) + (delta === undefined ? 1 : delta));
  }

  function topFromMap(map, limit) {
    const arr = Array.from(map.entries());
    arr.sort((a, b) => (b[1] - a[1]) || (a[0] < b[0] ? -1 : (a[0] > b[0] ? 1 : 0)));
    return arr.slice(0, limit);
  }

  function groupWordFrequencies(rawWordCounts, topN) {
    const groups = new Map();
    for (const [word, cnt] of rawWordCounts.entries()) {
      if (cnt <= 0 || isStopWord(word) || REPEAT_CHAR_RE.test(word)) continue;
      const key = normalizeWordKey(word);
      let bucket = groups.get(key);
      if (!bucket) {
        bucket = new Map();
        groups.set(key, bucket);
      }
      incMap(bucket, word, cnt);
    }

    const merged = [];
    for (const bucket of groups.values()) {
      let total = 0;
      let bestSurface = "";
      let bestCnt = -1;
      for (const [surf, c] of bucket.entries()) {
        total += c;
        if (c > bestCnt || (c === bestCnt && surf < bestSurface)) {
          bestCnt = c;
          bestSurface = surf;
        }
      }
      merged.push({ word: bestSurface, count: total });
    }
    merged.sort((a, b) => (b.count - a.count) || (a.word < b.word ? -1 : (a.word > b.word ? 1 : 0)));
    return merged.slice(0, topN || 15);
  }

  // --- Formatting & math helpers ---
  function fmtSpaceInt(val) {
    return Math.round(val).toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  }

  function round1(val) {
    return Math.round(val * 10) / 10;
  }

  function round2(val) {
    return Math.round(val * 100) / 100;
  }

  function round4(val) {
    return Math.round(val * 10000) / 10000;
  }

  function calcMedian(arr) {
    if (!arr || arr.length === 0) return null;
    const sorted = arr.slice().sort((a, b) => a - b);
    const mid = sorted.length >> 1;
    if (sorted.length % 2 === 1) return sorted[mid];
    return (sorted[mid - 1] + sorted[mid]) / 2;
  }

  function isLeapYear(year) {
    return year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  }

  function pad2(n) {
    return n < 10 ? "0" + n : String(n);
  }

  function computeStreaksAndDetox(activeDateSet) {
    if (!activeDateSet || activeDateSet.size === 0) {
      return { maxStreak: 0, longestDetox: 0, detoxRange: null };
    }
    const sorted = Array.from(activeDateSet).sort();
    const toMs = (s) => Date.UTC(Number(s.slice(0, 4)), Number(s.slice(5, 7)) - 1, Number(s.slice(8, 10)));
    const DAY_MS = 86400 * 1000;

    let maxStreak = 1;
    let curStreak = 1;
    let longestGap = 0;
    let gapRange = null;

    for (let i = 1; i < sorted.length; i++) {
      const diffDays = Math.round((toMs(sorted[i]) - toMs(sorted[i - 1])) / DAY_MS);
      if (diffDays === 1) {
        curStreak++;
        if (curStreak > maxStreak) maxStreak = curStreak;
      } else {
        curStreak = 1;
        const gap = diffDays - 1;
        if (gap > longestGap) {
          longestGap = gap;
          const startD = new Date(toMs(sorted[i - 1]) + DAY_MS);
          const endD = new Date(toMs(sorted[i]) - DAY_MS);
          gapRange =
            `${pad2(startD.getUTCDate())}.${pad2(startD.getUTCMonth() + 1)}` +
            `–${pad2(endD.getUTCDate())}.${pad2(endD.getUTCMonth() + 1)}`;
        }
      }
    }
    return { maxStreak, longestDetox: longestGap, detoxRange: gapRange };
  }

  // --- Persona / Archetypes / Badges (parity with src/tg_wrapped/analytics/persona.py) ---
  function bookComparison(totalWords) {
    if (totalWords <= 0) return "В этом году слов пока не накопилось — самое время начать новый чат!";
    if (totalWords < 5000) return `Это как ${Math.max(1, Math.round(totalWords / 250))} страниц увлекательного дневника.`;
    if (totalWords < 16000) return `Это ${Math.round((totalWords / 16000) * 100)}% объёма повести «Маленький принц».`;
    if (totalWords < 50000) return `Это примерно ${(totalWords / 16000).toFixed(1)}× «Маленького принца»!`;
    if (totalWords < 95000) return `Это ~${Math.round((totalWords / 77000) * 100)}% первой книги «Гарри Поттер и философский камень».`;
    if (totalWords < 230000) return `Это примерно ${(totalWords / 115000).toFixed(1)}× романа «Мастер и Маргарита»!`;
    if (totalWords < 460000) return `Это ~${Math.round((totalWords / 460000) * 100)}% гигантской эпопеи «Война и мир»!`;
    return `Это ${(totalWords / 460000).toFixed(1)}× «Войны и мира» — настоящий литературный подвиг!`;
  }

  function determineChronotype(hourlyCounts) {
    const total = hourlyCounts.reduce((a, b) => a + b, 0);
    if (total === 0) {
      return {
        id: "balanced",
        title: "Загадочный инкогнито",
        icon: "✨",
        description: "Данных по времени суток пока немного.",
      };
    }
    const sumRange = (a, b) => hourlyCounts.slice(a, b).reduce((s, x) => s + x, 0) / total;
    const night = sumRange(0, 6);
    const morning = sumRange(6, 12);
    const day = sumRange(12, 18);
    const evening = sumRange(18, 24);

    if (night >= 0.22) {
      return {
        id: "night_owl",
        title: "Полуночная сова",
        icon: "🦉",
        description: `${Math.round(night * 100)}% твоих сообщений отправлены с полуночи до 5 утра — главные разговоры оживают, когда город спит.`,
      };
    }
    if (morning >= 0.30) {
      return {
        id: "early_bird",
        title: "Ранний жаворонок",
        icon: "🌅",
        description: `${Math.round(morning * 100)}% сообщений приходятся на утро (06:00–11:59) — ты заряжаешь чаты энергией с самого начала дня.`,
      };
    }
    if (evening >= 0.38) {
      return {
        id: "evening_chatter",
        title: "Вечерний собеседник",
        icon: "🌆",
        description: `${Math.round(evening * 100)}% твоей активности приходится на вечер (18:00–23:59) — идеальное время подводить итоги дня и болтать без спешки.`,
      };
    }
    if (day >= 0.38) {
      return {
        id: "day_worker",
        title: "Дневной труженик",
        icon: "☀️",
        description: `${Math.round(day * 100)}% сообщений улетают в разгар дня (12:00–17:59) — ты всегда в потоке дел и переписок.`,
      };
    }
    return {
      id: "all_day",
      title: "Универсальный ритм",
      icon: "⚡",
      description: "Ты на связи равномерно с утра до вечера без резких перекосов.",
    };
  }

  function determineArchetype(report) {
    const my = Math.max(1, report.my_messages);
    const voiceTotal = report.voice_count + report.video_note_count;
    const voiceShare = voiceTotal / my;
    const stickerShare = report.stickers_count / my;
    const linkShare = report.links_count / my;
    const groupShare = report.top_group_chats.reduce((s, c) => s + c.my_messages, 0) / my;

    if (report.night_messages_pct >= 20.0) {
      return {
        id: "night_philosopher",
        title: "Ночной философ",
        subtitle: "Мысли звучат громче после полуночи",
        description: `${report.night_messages_pct.toFixed(1)}% твоих сообщений написаны ночью. Пока другие спят, ты успеваешь обсудить всё самое важное.`,
      };
    }
    if (voiceTotal >= 80 || voiceShare >= 0.08) {
      const mins = Math.max(1, Math.round(report.voice_total_seconds / 60));
      return {
        id: "podcaster",
        title: "Подкастер года",
        subtitle: "Голосом быстрее и душевнее",
        description: `${fmtSpaceInt(voiceTotal)} голосовых и кружков общей длиной ${mins} мин. Твои сообщения можно выпускать отдельным сезоном подкаста.`,
      };
    }
    if (report.avg_burst_length >= 2.6 || (report.avg_words_per_msg < 4.5 && my >= 500)) {
      return {
        id: "emotion_machinegun",
        title: "Пулемётчик эмоций",
        subtitle: "Мысль летит быстрее, чем одна строка",
        description: `В среднем ты отправляешь ${report.avg_burst_length.toFixed(1)} сообщения подряд и ${report.avg_words_per_msg.toFixed(1)} слова в каждом. Реакция и живой темп — твоя стихия.`,
      };
    }
    if (report.avg_words_per_msg >= 14.0 || report.longest_message_chars >= 1500) {
      return {
        id: "chronicler",
        title: "Летописец",
        subtitle: "Мастер глубоких и развёрнутых текстов",
        description: `Среднее сообщение — ${report.avg_words_per_msg.toFixed(1)} слов, а рекорд длины достиг ${fmtSpaceInt(report.longest_message_chars)} символов. Ты умеешь раскрывать мысль целиком.`,
      };
    }
    if (stickerShare >= 0.12 || report.stickers_count >= 500) {
      return {
        id: "sticker_master",
        title: "Мастер стикеров и реакций",
        subtitle: "Зачем слова, если есть идеальный стикер?",
        description: `За год улетело ${fmtSpaceInt(report.stickers_count)} стикеров. Ты передаёшь настроение одним точным касанием.`,
      };
    }
    if (report.group_chats_count >= 5 && groupShare >= 0.35) {
      return {
        id: "life_of_party",
        title: "Душа компании",
        subtitle: "Центр притяжения групповых чатов",
        description: `Ты активен сразу в ${report.group_chats_count} групповых чатах и стабильно поддерживаешь общий движ.`,
      };
    }
    if (linkShare >= 0.10 || report.forwarded_count >= 250 || report.links_count >= 250) {
      return {
        id: "content_curator",
        title: "Куратор контента",
        subtitle: "Главный поставщик ссылок, мемов и новостей",
        description: `${fmtSpaceInt(report.links_count)} ссылок и ${fmtSpaceInt(report.forwarded_count)} пересылок за год. Друзья узнают всё интересное именно от тебя.`,
      };
    }
    if (report.top_chat_by_me && report.top_chat_by_me.my_share >= 0.30 && report.my_messages >= 200) {
      return {
        id: "loyal_companion",
        title: "Верный собеседник",
        subtitle: "Глубокая связь с главным человеком года",
        description: `Почти ${Math.round(report.top_chat_by_me.my_share * 100)}% всех твоих сообщений ушли в один главный чат — настоящая преданность диалогу.`,
      };
    }
    return {
      id: "balanced_master",
      title: "Мастер баланса",
      subtitle: "Гармония личных бесед, групп и форматов",
      description: "Ты уверенно совмещаешь текст, медиа, личные разговоры и общие чаты без перекоса в одну крайность.",
    };
  }

  function computeBadges(report) {
    const badges = [];
    if (report.max_streak_days >= 14) {
      badges.push({
        id: "marathoner",
        title: "Марафонец",
        icon: "🔥",
        description: "Не пропускал(а) ни дня в переписках",
        metric_text: `Стрик ${report.max_streak_days} дн. подряд`,
      });
    }
    if (report.night_messages_count >= 100 || report.night_messages_pct >= 12.0) {
      badges.push({
        id: "night_owl",
        title: "Полуночник",
        icon: "🌙",
        description: "Самые душевные разговоры после 00:00",
        metric_text: `${fmtSpaceInt(report.night_messages_count)} ночных сообщ.`,
      });
    }
    const voiceTotal = report.voice_count + report.video_note_count;
    if (voiceTotal >= 30) {
      const mins = Math.max(1, Math.round(report.voice_total_seconds / 60));
      badges.push({
        id: "voice_year",
        title: "Голос года",
        icon: "🎙",
        description: "Голосовые и кружки как стиль жизни",
        metric_text: `${voiceTotal} записей • ${mins} мин`,
      });
    }
    if (report.total_words >= 50000) {
      badges.push({
        id: "novelist",
        title: "Романист",
        icon: "✍️",
        description: "Написал(а) целую книгу в мессенджере",
        metric_text: `${fmtSpaceInt(report.total_words)} слов`,
      });
    }
    if (report.my_median_reply_sec !== null && report.my_median_reply_sec <= 240) {
      const sec = Math.round(report.my_median_reply_sec);
      const label = sec < 60 ? `${sec} сек` : `${Math.max(1, Math.round(sec / 60))} мин`;
      badges.push({
        id: "lightning",
        title: "Молниеносный",
        icon: "⚡",
        description: "Отвечаешь быстрее, чем остынет кофе",
        metric_text: `Медиана ответа: ${label}`,
      });
    }
    if (report.stickers_count >= 150) {
      badges.push({
        id: "sticker_fan",
        title: "Стикер-маньяк",
        icon: "🎭",
        description: "Коллекция стикеров на все случаи жизни",
        metric_text: `${fmtSpaceInt(report.stickers_count)} стикеров`,
      });
    }
    if (report.links_count + report.forwarded_count >= 150) {
      badges.push({
        id: "content_dealer",
        title: "Поставщик контента",
        icon: "🔗",
        description: "Делишься полезным и смешным без остановки",
        metric_text: `${fmtSpaceInt(report.links_count + report.forwarded_count)} ссылок и форвардов`,
      });
    }
    if (report.record_day_count >= 60) {
      badges.push({
        id: "explosive_day",
        title: "Взрывной день",
        icon: "💥",
        description: "Рекордная активность за одни сутки",
        metric_text: `${report.record_day_count} сообщ. (${report.record_day_date || ""})`,
      });
    }
    if (report.most_balanced_chat && report.most_balanced_chat.my_share >= 0.42 && report.most_balanced_chat.my_share <= 0.58) {
      const pct = Math.round(report.most_balanced_chat.my_share * 100);
      badges.push({
        id: "ideal_match",
        title: "Идеальный баланс",
        icon: "⚖️",
        description: "Почти 50/50 по сообщениям в личном диалоге",
        metric_text: `${pct}% / ${100 - pct}% в чате «${report.most_balanced_chat.title.slice(0, 22)}»`,
      });
    }

    if (badges.length < 3 && report.my_messages > 0) {
      if (!badges.some((b) => b.id === "active_year")) {
        badges.push({
          id: "active_year",
          title: "В ритме Telegram",
          icon: "💬",
          description: "Каждый день на связи со своими людьми",
          metric_text: `${report.active_days} активных дн.`,
        });
      }
      if (badges.length < 3 && report.unique_words_count > 0) {
        badges.push({
          id: "wordsmith",
          title: "Богатый словарь",
          icon: "📖",
          description: "Разнообразная живая речь весь год",
          metric_text: `${fmtSpaceInt(report.unique_words_count)} уник. слов`,
        });
      }
      if (badges.length < 3 && report.active_chats_total > 0) {
        badges.push({
          id: "connector",
          title: "На связи",
          icon: "🌐",
          description: "Объединяешь людей и диалоги",
          metric_text: `${report.active_chats_total} активных чатов`,
        });
      }
    }
    return badges.slice(0, 6);
  }

  // --- Raw message & chat normalization (parity with telegram_export.py) ---
  function normalizeActorId(raw) {
    if (raw === undefined || raw === null) return null;
    if (typeof raw === "number") return `user${raw}`;
    const s = String(raw).trim();
    if (!s) return null;
    return /^\d+$/.test(s) ? `user${s}` : s;
  }

  function detectChatType(rawType, chatId, ownerId, title) {
    const t = String(rawType || "").toLowerCase();
    if (t === "saved_messages" || (ownerId && chatId === ownerId)) return "saved";
    if (t === "personal_chat") return "personal";
    if (t === "private_group" || t === "private_supergroup" || t === "public_supergroup" || t === "basic_group" || t === "group") {
      return "group";
    }
    if (t === "private_channel" || t === "public_channel" || t === "channel") return "channel";
    if (t === "bot_chat" || t === "bot") return "bot";
    const tl = String(title || "").toLowerCase();
    if (tl.includes("saved messages") || tl.includes("избранное")) return "saved";
    return "unknown";
  }

  function parseTimestampParts(rawMsg) {
    const dateStr = rawMsg.date;
    if (typeof dateStr === "string" && dateStr.length >= 10) {
      const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}):(\d{2}))?/.exec(dateStr);
      if (m) {
        const y = Number(m[1]);
        const mo = Number(m[2]);
        const d = Number(m[3]);
        const h = m[4] ? Number(m[4]) : 0;
        const mi = m[5] ? Number(m[5]) : 0;
        const s = m[6] ? Number(m[6]) : 0;
        const ms = Date.UTC(y, mo - 1, d, h, mi, s);
        const dt = new Date(ms);
        return {
          ms,
          year: y,
          month: mo, // 1..12
          hour: h,
          weekday: (dt.getUTCDay() + 6) % 7, // Mon=0 .. Sun=6
          dateStr: `${m[1]}-${m[2]}-${m[3]}`,
        };
      }
    }
    const unixRaw = rawMsg.date_unixtime;
    if (unixRaw !== undefined && unixRaw !== null) {
      const sec = Number.parseInt(String(unixRaw), 10);
      if (Number.isFinite(sec) && sec > 0) {
        const ms = sec * 1000;
        const dt = new Date(ms);
        const y = dt.getUTCFullYear();
        const mo = dt.getUTCMonth() + 1;
        const d = dt.getUTCDate();
        return {
          ms,
          year: y,
          month: mo,
          hour: dt.getUTCHours(),
          weekday: (dt.getUTCDay() + 6) % 7,
          dateStr: `${y}-${pad2(mo)}-${pad2(d)}`,
        };
      }
    }
    return null;
  }

  function extractTextAndLinks(rawText, rawEntities) {
    const linksSet = new Set();
    let text = "";
    if (typeof rawText === "string") {
      text = rawText;
    } else if (Array.isArray(rawText)) {
      const parts = [];
      for (const item of rawText) {
        if (typeof item === "string") {
          parts.push(item);
        } else if (item && typeof item === "object") {
          if (typeof item.text === "string") parts.push(item.text);
          if (item.type === "text_link" && typeof item.href === "string" && item.href) {
            linksSet.add(item.href);
          } else if (item.type === "link" && typeof item.text === "string" && item.text) {
            linksSet.add(item.text);
          }
        }
      }
      text = parts.join("");
    }
    if (Array.isArray(rawEntities)) {
      for (const ent of rawEntities) {
        if (ent && typeof ent === "object") {
          if (ent.type === "text_link" && typeof ent.href === "string" && ent.href) {
            linksSet.add(ent.href);
          } else if (ent.type === "link" && typeof ent.text === "string" && ent.text) {
            linksSet.add(ent.text);
          }
        }
      }
    }
    return { text, links: Array.from(linksSet) };
  }

  function detectMediaType(rawMsg) {
    if (rawMsg.poll !== undefined && rawMsg.poll !== null) return "poll";
    const rm = String(rawMsg.media_type || "").toLowerCase();
    if (rm === "voice_message") return "voice";
    if (rm === "video_message") return "video_note";
    if (rm === "sticker") return "sticker";
    if (rm === "animation") return "animation";
    if (rm === "video_file") return "video";
    if (rm === "audio_file") return "audio";
    if (rawMsg.photo) return "photo";
    if (rawMsg.file) {
      const mime = String(rawMsg.mime_type || "").toLowerCase();
      if (mime.startsWith("video/")) return "video";
      if (mime.startsWith("audio/")) return "audio";
      return "document";
    }
    return "none";
  }

  function convertRawMessage(rawMsg, ownerId, ownerName, chatType) {
    const mtype = rawMsg.type;
    if (mtype !== "message" && mtype !== "service") return null;
    const ts = parseTimestampParts(rawMsg);
    if (!ts) return null;

    let isServiceCall = false;
    if (mtype === "service") {
      if (rawMsg.action === "phone_call") isServiceCall = true;
      else return null;
    }

    const senderId = normalizeActorId(rawMsg.from_id || rawMsg.actor_id);
    const rawSender = rawMsg.from || rawMsg.actor;
    const senderName = rawSender ? String(rawSender) : "Удалённый аккаунт";

    let isOwner = false;
    if (chatType === "saved") {
      isOwner = true;
    } else if (ownerId && senderId) {
      isOwner = senderId === ownerId;
    } else if (ownerName && rawSender) {
      isOwner = String(rawSender).trim().toLowerCase() === ownerName.trim().toLowerCase();
    }

    const { text, links } = extractTextAndLinks(rawMsg.text, rawMsg.text_entities);
    const mediaType = isServiceCall ? "none" : detectMediaType(rawMsg);
    const dur = Number.parseInt(String(rawMsg.duration_seconds || 0), 10) || 0;
    const reactions = [];
    if (Array.isArray(rawMsg.reactions)) {
      for (const r of rawMsg.reactions) {
        if (r && typeof r === "object" && typeof r.emoji === "string" && r.emoji && Number(r.count) > 0) {
          reactions.push([r.emoji, Number(r.count)]);
        }
      }
    }

    return {
      ts,
      senderId,
      senderName,
      isFromOwner: isOwner,
      text,
      links,
      mediaType,
      durationSeconds: Math.max(0, dur),
      stickerEmoji: rawMsg.sticker_emoji !== undefined && rawMsg.sticker_emoji !== null ? String(rawMsg.sticker_emoji) : null,
      isForwarded: Boolean(rawMsg.forwarded_from),
      isReply: rawMsg.reply_to_message_id !== undefined && rawMsg.reply_to_message_id !== null,
      isEdited: Boolean(rawMsg.edited || rawMsg.edited_unixtime),
      isServiceCall,
      reactions,
    };
  }

  // --- Single-year Aggregator (parity with src/tg_wrapped/analytics/engine.py) ---
  class YearAggregator {
    constructor(year, sourceKind) {
      this.year = year;
      this.sourceKind = sourceKind || "webapp_client";

      this.totalMessagesAll = 0;
      this.myMessages = 0;
      this.incomingMessages = 0;
      this.savedMessagesCount = 0;
      this.channelMessagesSkipped = 0;
      this.botMessagesSkipped = 0;

      this.totalWords = 0;
      this.totalChars = 0;
      this.longestMeaningfulWord = null;
      this.longestMessageChars = 0;
      this.longestMessageWords = 0;
      this.longestMessageChat = null;

      this.questionMessagesCount = 0;
      this.exclamationMessagesCount = 0;
      this.repliesCount = 0;
      this.editedCount = 0;
      this.forwardedCount = 0;
      this.linksCount = 0;

      this.voiceCount = 0;
      this.videoNoteCount = 0;
      this.voiceTotalSeconds = 0;
      this.maxVoiceSeconds = 0;
      this.callsCount = 0;
      this.callsTotalSeconds = 0;
      this.stickersCount = 0;

      this.hourlyCounts = new Array(24).fill(0);
      this.weekdayCounts = new Array(7).fill(0);
      this.monthlyCounts = new Array(12).fill(0);
      this.dailyCounts = new Map();
      this.dailyChatCounts = new Map();
      this.activeDates = new Set();

      this.wordCounts = new Map();
      this.bigramCounts = new Map();
      this.emojiCounts = new Map();
      this.reactionCounts = new Map();
      this.stickerEmojiCounts = new Map();
      this.domainCounts = new Map();
      this.laughCounts = new Map();
      this.mediaCounts = new Map();

      this.burstLengths = [];
      this.allMyReplyDeltas = [];
      this.chats = new Map();
    }

    addChatMessages(meta, msgList) {
      if (!msgList || msgList.length === 0) return;

      if (meta.chatType === "channel") {
        this.channelMessagesSkipped += msgList.length;
        return;
      }
      if (meta.chatType === "bot") {
        this.botMessagesSkipped += msgList.length;
        return;
      }

      let sorted = true;
      for (let i = 0; i < msgList.length - 1; i++) {
        if (msgList[i].ts.ms > msgList[i + 1].ts.ms) {
          sorted = false;
          break;
        }
      }
      if (!sorted) {
        msgList.sort((a, b) => a.ts.ms - b.ts.ms);
      }

      let acc = this.chats.get(meta.chatId);
      if (!acc) {
        acc = {
          meta,
          myMessages: 0,
          otherMessages: 0,
          totalMessages: 0,
          nightMessages: 0,
          initiatedByMe: 0,
          initiatedByOther: 0,
          voiceSeconds: 0,
          mediaCount: 0,
          monthlyMy: new Array(12).fill(0),
          wordCounts: new Map(),
          myReplyDeltas: [],
          otherReplyDeltas: [],
        };
        this.chats.set(meta.chatId, acc);
      }

      let prevAnyMs = null;
      let prevAnyOwner = null;
      let prevMyMs = null;
      let curBurst = 0;

      for (let i = 0; i < msgList.length; i++) {
        const msg = msgList[i];
        if (msg.isServiceCall) {
          if (msg.isFromOwner || meta.chatType === "personal") {
            this.callsCount++;
            this.callsTotalSeconds += msg.durationSeconds;
          }
          continue;
        }

        acc.totalMessages++;
        this.totalMessagesAll++;

        for (const [rxEmo, rxCnt] of msg.reactions) {
          incMap(this.reactionCounts, rxEmo, rxCnt);
        }

        if (!msg.isFromOwner) {
          acc.otherMessages++;
          this.incomingMessages++;
          if (meta.chatType === "personal") {
            if (prevAnyMs === null) {
              acc.initiatedByOther++;
            } else {
              const gapSec = (msg.ts.ms - prevAnyMs) / 1000;
              if (gapSec >= INITIATION_GAP_SECONDS) acc.initiatedByOther++;
              if (prevAnyOwner === true && gapSec > 0 && gapSec <= MAX_REPLY_GAP_SECONDS) {
                acc.otherReplyDeltas.push(gapSec);
              }
            }
          }
          prevAnyMs = msg.ts.ms;
          prevAnyOwner = false;
          continue;
        }

        // Owner's message
        acc.myMessages++;
        this.myMessages++;
        if (meta.chatType === "saved") this.savedMessagesCount++;

        if (meta.chatType === "personal") {
          if (prevAnyMs === null) {
            acc.initiatedByMe++;
          } else {
            const gapSec = (msg.ts.ms - prevAnyMs) / 1000;
            if (gapSec >= INITIATION_GAP_SECONDS) acc.initiatedByMe++;
            if (prevAnyOwner === false && gapSec > 0 && gapSec <= MAX_REPLY_GAP_SECONDS) {
              acc.myReplyDeltas.push(gapSec);
              this.allMyReplyDeltas.push(gapSec);
            }
          }
        }

        if (prevMyMs !== null && (msg.ts.ms - prevMyMs) / 1000 <= BURST_GAP_SECONDS) {
          curBurst++;
        } else {
          if (curBurst > 0) this.burstLengths.push(curBurst);
          curBurst = 1;
        }
        prevMyMs = msg.ts.ms;
        prevAnyMs = msg.ts.ms;
        prevAnyOwner = true;

        const ts = msg.ts;
        this.hourlyCounts[ts.hour]++;
        this.weekdayCounts[ts.weekday]++;
        this.monthlyCounts[ts.month - 1]++;
        acc.monthlyMy[ts.month - 1]++;
        if (ts.hour < 6) acc.nightMessages++;

        this.activeDates.add(ts.dateStr);
        incMap(this.dailyCounts, ts.dateStr, 1);
        let dChatMap = this.dailyChatCounts.get(ts.dateStr);
        if (!dChatMap) {
          dChatMap = new Map();
          this.dailyChatCounts.set(ts.dateStr, dChatMap);
        }
        incMap(dChatMap, meta.title, 1);

        if (msg.isForwarded) this.forwardedCount++;
        if (msg.isReply) this.repliesCount++;
        if (msg.isEdited) this.editedCount++;

        const mtype = msg.mediaType;
        if (mtype === "none") {
          incMap(this.mediaCounts, "text", 1);
        } else {
          incMap(this.mediaCounts, mtype, 1);
          acc.mediaCount++;
        }

        if (mtype === "voice" || mtype === "video_note") {
          if (mtype === "voice") this.voiceCount++;
          else this.videoNoteCount++;
          this.voiceTotalSeconds += msg.durationSeconds;
          acc.voiceSeconds += msg.durationSeconds;
          if (msg.durationSeconds > this.maxVoiceSeconds) this.maxVoiceSeconds = msg.durationSeconds;
        } else if (mtype === "sticker") {
          this.stickersCount++;
          if (msg.stickerEmoji) incMap(this.stickerEmojiCounts, msg.stickerEmoji, 1);
        }

        const text = msg.text || "";
        if (text) {
          if (text.length > this.longestMessageChars) {
            this.longestMessageChars = text.length;
            this.longestMessageChat = meta.title;
            this.longestMessageWords = tokenizeWords(text).length;
          }
          this.totalChars += text.length;
          if (text.includes("?")) this.questionMessagesCount++;
          if (text.includes("!")) this.exclamationMessagesCount++;

          const tokens = tokenizeWords(text);
          this.totalWords += tokens.length;
          for (const tok of tokens) {
            incMap(this.wordCounts, tok, 1);
            if (!isStopWord(tok)) incMap(acc.wordCounts, tok, 1);
            if (isMeaningfulLongestCandidate(tok)) {
              if (this.longestMeaningfulWord === null || tok.length > this.longestMeaningfulWord.length) {
                this.longestMeaningfulWord = tok;
              }
            }
          }
          for (const bg of extractSentenceBigrams(text)) {
            incMap(this.bigramCounts, bg, 1);
          }
          for (const em of extractEmojis(text)) {
            incMap(this.emojiCounts, em, 1);
          }
          const laugh = detectLaughStyles(text);
          if (laugh) {
            for (const [k, v] of Object.entries(laugh)) incMap(this.laughCounts, k, v);
          }
        }

        const domains = extractDomains(text, msg.links);
        if (domains.length > 0) {
          this.linksCount += domains.length;
          for (const d of domains) incMap(this.domainCounts, d, 1);
        }
      }
      if (curBurst > 0) this.burstLengths.push(curBurst);
    }

    buildReport(ownerName) {
      const totalDaysInYear = isLeapYear(this.year) ? 366 : 365;
      const mySharePct = this.totalMessagesAll > 0 ? round1((this.myMessages / this.totalMessagesAll) * 100) : 0.0;
      const { maxStreak, longestDetox, detoxRange } = computeStreaksAndDetox(this.activeDates);

      const allSummaries = [];
      let personalCount = 0;
      let groupCount = 0;
      let activeChatsTotal = 0;

      for (const acc of this.chats.values()) {
        if (acc.totalMessages === 0) continue;
        activeChatsTotal++;
        if (acc.meta.chatType === "personal") personalCount++;
        else if (acc.meta.chatType === "group") groupCount++;

        let topChatWord = null;
        if (acc.wordCounts.size > 0) {
          const gw = groupWordFrequencies(acc.wordCounts, 1);
          if (gw.length > 0) topChatWord = gw[0].word;
        }

        const monthlySum = acc.monthlyMy.reduce((a, b) => a + b, 0);
        let peakMonth = null;
        if (monthlySum > 0) {
          let bestM = 0;
          for (let m = 1; m < 12; m++) {
            if (acc.monthlyMy[m] > acc.monthlyMy[bestM]) bestM = m;
          }
          peakMonth = bestM + 1;
        }

        const myMed = calcMedian(acc.myReplyDeltas);
        const othMed = calcMedian(acc.otherReplyDeltas);

        allSummaries.push({
          chat_id: acc.meta.chatId,
          title: acc.meta.title,
          chat_type: acc.meta.chatType,
          my_messages: acc.myMessages,
          other_messages: acc.otherMessages,
          total_messages: acc.totalMessages,
          my_share: acc.totalMessages > 0 ? round4(acc.myMessages / acc.totalMessages) : 0.0,
          top_word: topChatWord,
          peak_month: peakMonth,
          night_messages: acc.nightMessages,
          initiated_by_me: acc.initiatedByMe,
          initiated_by_other: acc.initiatedByOther,
          my_median_reply_sec: myMed !== null ? round1(myMed) : null,
          other_median_reply_sec: othMed !== null ? round1(othMed) : null,
          voice_seconds: acc.voiceSeconds,
          media_count: acc.mediaCount,
        });
      }

      const byMe = allSummaries
        .filter((c) => c.my_messages > 0)
        .sort((a, b) => (b.my_messages - a.my_messages) || (b.total_messages - a.total_messages) || a.title.localeCompare(b.title));
      const byTotal = allSummaries
        .slice()
        .sort((a, b) => (b.total_messages - a.total_messages) || (b.my_messages - a.my_messages) || a.title.localeCompare(b.title));
      const personalChats = byMe.filter((c) => c.chat_type === "personal");
      const groupChats = byMe.filter((c) => c.chat_type === "group");

      let balCands = personalChats.filter((c) => c.total_messages >= 50);
      if (balCands.length === 0) balCands = personalChats.filter((c) => c.total_messages >= 10);
      let mostBalanced = null;
      if (balCands.length > 0) {
        mostBalanced = balCands.slice().sort(
          (a, b) => (Math.abs(a.my_share - 0.5) - Math.abs(b.my_share - 0.5)) || (b.total_messages - a.total_messages)
        )[0];
      }

      const initMeCands = personalChats.filter((c) => c.initiated_by_me > 0);
      const mostInitMe = initMeCands.length
        ? initMeCands.slice().sort((a, b) => (b.initiated_by_me - a.initiated_by_me) || (b.my_messages - a.my_messages))[0]
        : null;

      const initOtherCands = personalChats.filter((c) => c.initiated_by_other > 0);
      const mostInitOther = initOtherCands.length
        ? initOtherCands.slice().sort((a, b) => (b.initiated_by_other - a.initiated_by_other) || (b.other_messages - a.other_messages))[0]
        : null;

      const nightCands = byMe.filter((c) => c.chat_type !== "saved" && c.night_messages > 0);
      const nightCompanion = nightCands.length
        ? nightCands.slice().sort((a, b) => (b.night_messages - a.night_messages) || (b.my_messages - a.my_messages))[0]
        : null;

      let respCands = personalChats.filter((c) => {
        const acc = this.chats.get(c.chat_id);
        return c.other_median_reply_sec !== null && acc && acc.otherReplyDeltas.length >= 10;
      });
      if (respCands.length === 0) respCands = personalChats.filter((c) => c.other_median_reply_sec !== null);
      const fastestResponder = respCands.length
        ? respCands.slice().sort((a, b) => (a.other_median_reply_sec - b.other_median_reply_sec) || (b.total_messages - a.total_messages))[0]
        : null;

      const topWords = groupWordFrequencies(this.wordCounts, 10);
      const topWord = topWords.length > 0 ? topWords[0] : null;
      const topPhrases = topFromMap(this.bigramCounts, 5).map(([phrase, count]) => ({ phrase, count }));
      const uniqueWords = this.wordCounts.size;
      const lexDiv = this.totalWords >= 50 ? round1(uniqueWords / (this.totalWords / 1000)) : uniqueWords;

      const laughLabels = {
        ahaha: "«ахах / хаха»",
        lol: "«лол / кек / ору»",
        brackets: "Скобочки ))))",
        emoji: "Эмодзи 😂🤣",
      };
      let favoriteLaugh = null;
      if (this.laughCounts.size > 0) {
        const [lk] = topFromMap(this.laughCounts, 1)[0];
        favoriteLaugh = laughLabels[lk] || lk;
      }

      const topEmojis = topFromMap(this.emojiCounts, 6).map(([emoji, count]) => ({ emoji, count }));
      const topReactions = topFromMap(this.reactionCounts, 6).map(([emoji, count]) => ({ emoji, count }));
      const topStickerEmojis = topFromMap(this.stickerEmojiCounts, 5).map(([emoji, count]) => ({ emoji, count }));
      const topDomains = topFromMap(this.domainCounts, 5).map(([domain, count]) => ({ domain, count }));

      const hourlySum = this.hourlyCounts.reduce((a, b) => a + b, 0);
      let peakHour = 12;
      if (hourlySum > 0) {
        peakHour = 0;
        for (let h = 1; h < 24; h++) {
          if (this.hourlyCounts[h] > this.hourlyCounts[peakHour]) peakHour = h;
        }
      }
      const nightCount = this.hourlyCounts.slice(0, 6).reduce((a, b) => a + b, 0);
      const nightPct = this.myMessages > 0 ? round1((nightCount / this.myMessages) * 100) : 0.0;

      let busiestWd = 0;
      let quietestWd = 0;
      if (this.weekdayCounts.some((x) => x > 0)) {
        for (let d = 1; d < 7; d++) {
          if (this.weekdayCounts[d] > this.weekdayCounts[busiestWd]) busiestWd = d;
          if (this.weekdayCounts[d] < this.weekdayCounts[quietestWd]) quietestWd = d;
        }
      }
      const weekendMsgs = this.weekdayCounts[5] + this.weekdayCounts[6];
      const weekendPct = this.myMessages > 0 ? round1((weekendMsgs / this.myMessages) * 100) : 0.0;

      let busiestM = 1;
      let quietestM = 1;
      if (this.monthlyCounts.some((x) => x > 0)) {
        let bIdx = 0;
        let qIdx = 0;
        for (let m = 1; m < 12; m++) {
          if (this.monthlyCounts[m] > this.monthlyCounts[bIdx]) bIdx = m;
          if (this.monthlyCounts[m] < this.monthlyCounts[qIdx]) qIdx = m;
        }
        busiestM = bIdx + 1;
        quietestM = qIdx + 1;
      }

      let recordDate = null;
      let recordCnt = 0;
      let recordChat = null;
      for (const [dStr, cnt] of this.dailyCounts.entries()) {
        if (cnt > recordCnt || (cnt === recordCnt && (recordDate === null || dStr > recordDate))) {
          recordCnt = cnt;
          recordDate = dStr;
        }
      }
      if (recordDate && this.dailyChatCounts.has(recordDate)) {
        const dc = topFromMap(this.dailyChatCounts.get(recordDate), 1);
        if (dc.length > 0) recordChat = dc[0][0];
      }

      const avgWords = this.myMessages > 0 ? round1(this.totalWords / this.myMessages) : 0.0;
      const avgChars = this.myMessages > 0 ? round1(this.totalChars / this.myMessages) : 0.0;
      const avgBurst = this.burstLengths.length
        ? round2(this.burstLengths.reduce((a, b) => a + b, 0) / this.burstLengths.length)
        : 1.0;
      const maxBurst = this.burstLengths.length ? Math.max(...this.burstLengths) : 1;

      let styleLabel = "Сбалансированный";
      if (avgBurst >= 2.5 || avgWords < 5.0) styleLabel = "Пулемётчик (короткие быстрые реплики)";
      else if (avgWords >= 13.0) styleLabel = "Писатель лонгридов";

      const myMedReply = calcMedian(this.allMyReplyDeltas);

      const dailyCountsObj = {};
      for (const [k, v] of this.dailyCounts.entries()) dailyCountsObj[k] = v;
      const laughCountsObj = {};
      for (const [k, v] of this.laughCounts.entries()) laughCountsObj[k] = v;
      const mediaCountsObj = {};
      for (const [k, v] of this.mediaCounts.entries()) mediaCountsObj[k] = v;

      const report = {
        year: this.year,
        owner_name: ownerName || null,
        source_kind: this.sourceKind,
        total_messages_all: this.totalMessagesAll,
        my_messages: this.myMessages,
        incoming_messages: this.incomingMessages,
        my_share_pct: mySharePct,
        active_chats_total: activeChatsTotal,
        personal_chats_count: personalCount,
        group_chats_count: groupCount,
        saved_messages_count: this.savedMessagesCount,
        channel_messages_skipped: this.channelMessagesSkipped,
        bot_messages_skipped: this.botMessagesSkipped,
        total_words: this.totalWords,
        total_chars: this.totalChars,
        book_comparison: bookComparison(this.totalWords),
        active_days: this.activeDates.size,
        total_days_in_year: totalDaysInYear,
        max_streak_days: maxStreak,
        longest_detox_days: longestDetox,
        longest_detox_range: detoxRange,
        top_chat_by_me: byMe[0] || null,
        top_chat_by_total: byTotal[0] || null,
        top_personal_chats: personalChats.slice(0, 5),
        top_group_chats: groupChats.slice(0, 5),
        top_chats_all: byMe.slice(0, 15),
        most_balanced_chat: mostBalanced,
        most_initiated_by_me: mostInitMe,
        most_initiated_by_other: mostInitOther,
        night_companion_chat: nightCompanion,
        top_word: topWord,
        top_words: topWords,
        top_phrases: topPhrases,
        unique_words_count: uniqueWords,
        lexical_diversity_per_1k: lexDiv,
        longest_meaningful_word: this.longestMeaningfulWord,
        laugh_counts: laughCountsObj,
        favorite_laugh_style: favoriteLaugh,
        top_emojis: topEmojis,
        top_reactions: topReactions,
        peak_hour: peakHour,
        chronotype: determineChronotype(this.hourlyCounts),
        hourly_counts: this.hourlyCounts.slice(),
        night_messages_count: nightCount,
        night_messages_pct: nightPct,
        weekday_counts: this.weekdayCounts.slice(),
        busiest_weekday: busiestWd,
        quietest_weekday: quietestWd,
        weekend_share_pct: weekendPct,
        monthly_counts: this.monthlyCounts.slice(),
        busiest_month: busiestM,
        quietest_month: quietestM,
        record_day_date: recordDate,
        record_day_count: recordCnt,
        record_day_top_chat: recordChat,
        daily_counts: dailyCountsObj,
        media_counts: mediaCountsObj,
        voice_count: this.voiceCount,
        video_note_count: this.videoNoteCount,
        voice_total_seconds: this.voiceTotalSeconds,
        max_voice_seconds: this.maxVoiceSeconds,
        calls_count: this.callsCount,
        calls_total_seconds: this.callsTotalSeconds,
        stickers_count: this.stickersCount,
        top_sticker_emojis: topStickerEmojis,
        avg_words_per_msg: avgWords,
        avg_chars_per_msg: avgChars,
        messaging_style_label: styleLabel,
        longest_message_chars: this.longestMessageChars,
        longest_message_words: this.longestMessageWords,
        longest_message_chat: this.longestMessageChat,
        question_messages_count: this.questionMessagesCount,
        exclamation_messages_count: this.exclamationMessagesCount,
        replies_count: this.repliesCount,
        edited_count: this.editedCount,
        my_median_reply_sec: myMedReply !== null ? round1(myMedReply) : null,
        fastest_responder_chat: fastestResponder,
        avg_burst_length: avgBurst,
        max_burst_length: maxBurst,
        forwarded_count: this.forwardedCount,
        links_count: this.linksCount,
        top_domains: topDomains,
        archetype: null,
        badges: [],
      };
      report.archetype = determineArchetype(report);
      report.badges = computeBadges(report);
      return report;
    }
  }

  /**
   * Stream-analyze a Telegram Desktop JSON export entirely on the client.
   * Returns { reports, availableYears, ownerId, ownerName, isFullExport, candidateSenders, bytesProcessed, chatsScanned, messagesScanned }.
   */
  async function analyzeTelegramExportStream(source, options, onProgress) {
    if (!TGExportProcessor || typeof TGExportProcessor.streamTelegramExportChats !== "function") {
      throw new Error("Не загружен модуль export_processor.js");
    }
    const opts = options || {};
    const targetYear =
      opts.targetYear === null || opts.targetYear === undefined || opts.targetYear === ""
        ? null
        : Number.parseInt(String(opts.targetYear), 10);
    const maxYears = Number(opts.maxYears || 5);
    const sourceKind = opts.sourceKind || "webapp_client";

    let ownerId = normalizeActorId(opts.ownerId);
    let ownerName = opts.ownerName || null;

    const aggregators = new Map();
    const yearMessageCounts = new Map();
    const senderCounts = new Map();
    let isFullExport = false;

    const streamStats = await TGExportProcessor.streamTelegramExportChats(
      source,
      { totalBytes: opts.totalBytes || 0, excludeChannelsBots: false },
      {
        onPersonalInfo(info) {
          if (!ownerId && info && info.user_id !== undefined && info.user_id !== null) {
            ownerId = normalizeActorId(info.user_id);
          }
          if (!ownerName && info) {
            const first = String(info.first_name || "").trim();
            const last = String(info.last_name || "").trim();
            ownerName = `${first} ${last}`.trim() || null;
          }
        },
        onChat(rawMeta, rawMessages, isSingleChat) {
          isFullExport = !isSingleChat;
          const chatId = normalizeActorId(rawMeta.id) || "chat_0";
          const title = rawMeta.name ? String(rawMeta.name) : "Удалённый аккаунт";
          let chatType = detectChatType(rawMeta.type, chatId, ownerId, title);
          let finalTitle = title;
          if (chatType === "saved" && !rawMeta.name) finalTitle = "Избранное";
          if (isSingleChat && chatType === "unknown") chatType = "personal";

          const meta = { chatId, title: finalTitle, chatType };
          const byYear = new Map();

          for (let i = 0; i < rawMessages.length; i++) {
            const rm = rawMessages[i];
            if (isSingleChat) {
              const sid = normalizeActorId(rm.from_id || rm.actor_id);
              if (sid) {
                const sname = String(rm.from || rm.actor || sid);
                const prev = senderCounts.get(sid);
                if (prev) prev.count++;
                else senderCounts.set(sid, { id: sid, name: sname, count: 1 });
              }
            }
            const nm = convertRawMessage(rm, ownerId, ownerName, chatType);
            if (!nm) continue;
            const y = nm.ts.year;
            if (y < 2013 || y > 2100) continue;

            if (!nm.isServiceCall && chatType !== "channel" && chatType !== "bot") {
              incMap(yearMessageCounts, y, 1);
            }
            if (targetYear !== null && y !== targetYear) continue;

            let arr = byYear.get(y);
            if (!arr) {
              arr = [];
              byYear.set(y, arr);
            }
            arr.push(nm);
          }

          for (const [y, msgs] of byYear.entries()) {
            let agg = aggregators.get(y);
            if (!agg) {
              if (aggregators.size >= maxYears) {
                const oldest = Math.min(...aggregators.keys());
                if (y > oldest) aggregators.delete(oldest);
                else continue;
              }
              agg = new YearAggregator(y, sourceKind);
              aggregators.set(y, agg);
            }
            agg.addChatMessages(meta, msgs);
          }
        },
        onProgress,
      }
    );

    const reports = {};
    const yearsDesc = Array.from(aggregators.keys()).sort((a, b) => b - a);
    for (const y of yearsDesc) {
      const agg = aggregators.get(y);
      if (agg.totalMessagesAll > 0 || agg.myMessages > 0 || agg.callsCount > 0) {
        reports[String(y)] = agg.buildReport(ownerName);
      }
    }

    const availableYears = {};
    for (const [y, cnt] of Array.from(yearMessageCounts.entries()).sort((a, b) => b[0] - a[0])) {
      availableYears[String(y)] = cnt;
    }

    const candidateSenders = Array.from(senderCounts.values())
      .sort((a, b) => b.count - a.count)
      .slice(0, 6);

    return {
      reports,
      availableYears,
      ownerId,
      ownerName,
      isFullExport: streamStats.isFullExport,
      candidateSenders,
      bytesProcessed: streamStats.bytesProcessed,
      chatsScanned: streamStats.chatsScanned,
      messagesScanned: streamStats.messagesScanned,
    };
  }

  async function analyzeExportFile(file, options, onProgress) {
    const opts = Object.assign({ totalBytes: file.size }, options || {});
    const source =
      TGExportProcessor && typeof TGExportProcessor.fileToChunkIterable === "function"
        ? TGExportProcessor.fileToChunkIterable(file, 1024 * 1024)
        : file.stream();
    return analyzeTelegramExportStream(source, opts, onProgress);
  }

  /**
   * Encode YearWrappedReport into compact JSON (<= maxBytes UTF-8, default 3900)
   * suitable for Telegram.WebApp.sendData() (hard platform limit is 4096 UTF-8 bytes).
   */
  function encodeCompactReport(report, maxBytes) {
    const limit = Number(maxBytes || 3900);
    const enc = new TextEncoder();
    const byteLen = (s) => enc.encode(s).byteLength;

    const laughRev = {
      "«ахах / хаха»": "ahaha",
      "«лол / кек / ору»": "lol",
      "Скобочки ))))": "brackets",
      "Эмодзи 😂🤣": "emoji",
    };
    const typeCode = (t) => (t === "group" ? "g" : t === "saved" ? "s" : "p");
    const clip = (s, n) => (s ? String(s).slice(0, n) : "");

    const buildPayload = (chatLim, titleLim, wordLim, phraseLim, emoLim, domLim, includeExtras) => {
      const obj = {
        v: 1,
        y: report.year,
        n: clip(report.owner_name, 28) || undefined,
        ta: report.total_messages_all || 0,
        mm: report.my_messages || 0,
        im: report.incoming_messages || 0,
        ac: report.active_chats_total || 0,
        pc: report.personal_chats_count || 0,
        gc: report.group_chats_count || 0,
        sc: report.saved_messages_count || 0,
        cs: report.channel_messages_skipped || 0,
        bs: report.bot_messages_skipped || 0,
        tw: report.total_words || 0,
        tc: report.total_chars || 0,
        ad: report.active_days || 0,
        ms: report.max_streak_days || 0,
        ld: report.longest_detox_days || 0,
        dr: report.longest_detox_range || undefined,
        uw: report.unique_words_count || 0,
        lx: report.lexical_diversity_per_1k || 0,
        lw: clip(report.longest_meaningful_word, 35) || undefined,
        ls: laughRev[report.favorite_laugh_style] || undefined,
        h: (report.hourly_counts || []).slice(0, 24),
        wd: (report.weekday_counts || []).slice(0, 7),
        mo: (report.monthly_counts || []).slice(0, 12),
        rd: report.record_day_date || undefined,
        rc: report.record_day_count || 0,
        rt: clip(report.record_day_top_chat, titleLim) || undefined,
        vc: report.voice_count || 0,
        vn: report.video_note_count || 0,
        vs: report.voice_total_seconds || 0,
        mv: report.max_voice_seconds || 0,
        cc: report.calls_count || 0,
        ct: report.calls_total_seconds || 0,
        st: report.stickers_count || 0,
        lmc: report.longest_message_chars || 0,
        lmw: report.longest_message_words || 0,
        lmt: includeExtras ? clip(report.longest_message_chat, titleLim) || undefined : undefined,
        qm: report.question_messages_count || 0,
        xm: report.exclamation_messages_count || 0,
        rp: report.replies_count || 0,
        ed: report.edited_count || 0,
        mr: report.my_median_reply_sec !== null && report.my_median_reply_sec !== undefined ? report.my_median_reply_sec : undefined,
        ab: report.avg_burst_length || 1,
        mb: report.max_burst_length || 1,
        fw: report.forwarded_count || 0,
        ln: report.links_count || 0,
        mc: report.media_counts || {},
        w: (report.top_words || []).slice(0, wordLim).map((x) => [clip(x.word, 24), x.count]),
        ph: (report.top_phrases || []).slice(0, phraseLim).map((x) => [clip(x.phrase, 32), x.count]),
        em: (report.top_emojis || []).slice(0, emoLim).map((x) => [x.emoji, x.count]),
        rx: includeExtras ? (report.top_reactions || []).slice(0, emoLim).map((x) => [x.emoji, x.count]) : [],
        se: includeExtras ? (report.top_sticker_emojis || []).slice(0, Math.min(3, emoLim)).map((x) => [x.emoji, x.count]) : [],
        dm: (report.top_domains || []).slice(0, domLim).map((x) => [clip(x.domain, 30), x.count]),
        ch: (report.top_chats_all || []).slice(0, chatLim).map((c) => {
          const row = [
            clip(c.title, titleLim),
            typeCode(c.chat_type),
            c.my_messages || 0,
            c.other_messages || 0,
            c.total_messages || 0,
            includeExtras ? (clip(c.top_word, 20) || "") : "",
            c.peak_month || 0,
            c.night_messages || 0,
            c.initiated_by_me || 0,
            c.initiated_by_other || 0,
          ];
          if (includeExtras) {
            row.push(c.my_median_reply_sec !== null && c.my_median_reply_sec !== undefined ? c.my_median_reply_sec : null);
            row.push(c.other_median_reply_sec !== null && c.other_median_reply_sec !== undefined ? c.other_median_reply_sec : null);
          }
          return row;
        }),
      };
      return JSON.stringify(obj);
    };

    const tiers = [
      [10, 26, 10, 5, 5, 5, true],
      [8, 22, 10, 4, 4, 5, true],
      [6, 18, 8, 3, 3, 4, true],
      [5, 16, 6, 2, 3, 3, false],
      [3, 14, 5, 0, 2, 2, false],
      [2, 12, 3, 0, 0, 1, false],
      [1, 10, 1, 0, 0, 0, false],
    ];
    for (const args of tiers) {
      const json = buildPayload(...args);
      if (byteLen(json) <= limit) return json;
    }
    return buildPayload(1, 10, 1, 0, 0, 0, false);
  }

  return {
    stemRussian,
    stemEnglish,
    tokenizeWords,
    extractSentenceBigrams,
    extractEmojis,
    detectLaughStyles,
    extractDomains,
    groupWordFrequencies,
    bookComparison,
    determineChronotype,
    determineArchetype,
    computeBadges,
    encodeCompactReport,
    YearAggregator,
    analyzeTelegramExportStream,
    analyzeExportFile,
  };
});
