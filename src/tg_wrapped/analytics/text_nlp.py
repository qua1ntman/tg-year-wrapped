"""Text NLP utilities: tokenization, RU/EN stop words, stem/lemma grouping, bigrams, emojis, links."""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from urllib.parse import urlparse

import emoji
import snowballstemmer

RU_STOP_WORDS: frozenset[str] = frozenset({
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
    "конечно", "всю", "между", "это", "этих", "этим", "того", "такое", "такие", "такая",
    "какие", "какое", "какая", "который", "которая", "которые", "которого", "которой",
    "очень", "просто", "вообще", "прям", "короче", "типа", "кстати", "вроде", "наверное",
    "могу", "можешь", "можем", "буду", "будешь", "будем", "будут", "были", "быть", "было",
    "свой", "свои", "своя", "своё", "свое", "твой", "твоя", "твои", "твоё", "твое", "наш",
    "наша", "наши", "наше", "ваш", "ваша", "ваши", "ваше", "или", "либо", "пока", "давай",
    "давайте", "ладно", "ок", "окей", "ага", "угу", "хм", "ой", "эй", "ну", "блин", "кст",
    "спс", "пж", "ща", "щас", "эт", "че", "чё", "чо", "как-то", "что-то", "кто-то", "где-то",
    "почему", "зачем", "откуда", "сколько", "поэтому", "причём", "причем", "однако", "зато",
    "значит", "пусть", "пускай", "весь", "вся", "всё", "всякий", "каждый", "любой", "сам",
    "сама", "само", "сами", "самый", "самая", "самое", "самые", "тут", "там", "сюда", "туда",
    "оттуда", "отсюда", "вместе", "рядом", "около", "вокруг", "внутри", "снаружи", "сразу",
    "скоро", "давно", "недавно", "рано", "поздно", "сегодня", "вчера", "завтра", "утром",
    "днем", "днём", "вечером", "ночью", "норм", "нормально", "понятно", "ясно", "точно",
    "реально", "действительно", "видимо", "скорее", "пожалуй", "возможно", "кажется",
    "думаю", "знаю", "хочу", "надо", "нужно", "должен", "должна", "должны", "бы", "ли",
    "бывает", "стал", "стала", "стало", "стали", "делать", "сделать", "будет", "имеет",
    "есть", "нет", "неа", "нету", "ток", "тока", "те", "тебе", "мной", "тобой", "нами",
    "вами", "ими", "нём", "нем", "ней", "них", "ею", "ною", "всем", "всём", "всеми",
    "привет", "здравствуйте", "спасибо", "пожалуйста",
})

EN_STOP_WORDS: frozenset[str] = frozenset({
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
    "very", "much", "more", "really", "actually", "here", "where", "why", "how",
})

STOP_WORDS: frozenset[str] = RU_STOP_WORDS | EN_STOP_WORDS

_CODE_BLOCK_RE = re.compile(r"```.*?```|`[^`\n]+`", re.DOTALL)
_URL_RE = re.compile(r"(?:https?://|t\.me/|www\.)[^\s<>\"'()\[\]]+", re.IGNORECASE)
_MENTION_RE = re.compile(r"@[A-Za-z0-9_]{3,}")
_SENTENCE_SPLIT_RE = re.compile(r"[.!?\n;]+")
_WORD_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ]+(?:-[a-zA-Zа-яА-ЯёЁ]+)*")
_REPEAT_CHAR_RE = re.compile(r"(.)\1{3,}")
_AHAHA_RE = re.compile(r"(?:[ах]{4,}|хах[а-я]*|ахах[а-я]*|пхах[а-я]*|хых[а-я]*|bwaha+|haha+)", re.IGNORECASE)
_LOL_RE = re.compile(r"(?<![а-яa-z])(?:лол|кек|ор|ору|ахаха|lol|lmao|rofl)(?![а-яa-z])", re.IGNORECASE)
_BRACKETS_LAUGH_RE = re.compile(r"\){2,}")
_LAUGH_EMOJI_CHARS = frozenset({"😂", "🤣", "😆", "😹", "🤭"})

_RU_STEMMER = snowballstemmer.stemmer("russian")
_EN_STEMMER = snowballstemmer.stemmer("english")

_CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]")

_MORPH_ANALYZER: object | None = None
_MORPH_CHECKED = False


def _get_morph_analyzer() -> object | None:
    """Optionally load pymorphy3 MorphAnalyzer if installed and compatible."""
    global _MORPH_ANALYZER, _MORPH_CHECKED
    if _MORPH_CHECKED:
        return _MORPH_ANALYZER
    _MORPH_CHECKED = True
    try:
        import pymorphy3  # type: ignore

        _MORPH_ANALYZER = pymorphy3.MorphAnalyzer()
    except Exception:
        _MORPH_ANALYZER = None
    return _MORPH_ANALYZER


@lru_cache(maxsize=50_000)
def normalize_word_key(word: str) -> str:
    """Compute canonical grouping key (lemma or stem) for a single lowercase word."""
    cleaned = word.lower().replace("ё", "е")
    morph = _get_morph_analyzer()
    if morph is not None and _CYRILLIC_RE.search(cleaned):
        try:
            parses = morph.parse(cleaned)  # type: ignore[attr-defined]
            if parses:
                return str(parses[0].normal_form).replace("ё", "е")
        except Exception:
            pass
    if _CYRILLIC_RE.search(cleaned):
        return str(_RU_STEMMER.stemWord(cleaned))
    return str(_EN_STEMMER.stemWord(cleaned))


def strip_noise(text: str) -> str:
    """Remove code blocks, URLs, and @mentions before tokenization."""
    if not text:
        return ""
    cleaned = _CODE_BLOCK_RE.sub(" ", text)
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = _MENTION_RE.sub(" ", cleaned)
    return cleaned


def tokenize_words(text: str) -> list[str]:
    """Extract lowercase lexical tokens of length >= 2 (preserving hyphenated words)."""
    cleaned = strip_noise(text)
    if not cleaned:
        return []
    tokens: list[str] = []
    for match in _WORD_RE.finditer(cleaned):
        token = match.group(0).lower().strip("-")
        if len(token) >= 2:
            tokens.append(token)
    return tokens


def is_stop_word(word: str) -> bool:
    """Check whether a lowercase word is a stop word (handles ё/е variants)."""
    if word in STOP_WORDS:
        return True
    return word.replace("ё", "е") in STOP_WORDS


def is_meaningful_longest_candidate(word: str) -> bool:
    """Filter out gibberish/elongated words like 'ааааааааа' for longest-word stat."""
    if len(word) < 4 or len(word) > 35:
        return False
    if is_stop_word(word):
        return False
    if _REPEAT_CHAR_RE.search(word):
        return False
    if len(set(word.replace("-", ""))) < 3:
        return False
    return True


def extract_sentence_bigrams(text: str) -> list[str]:
    """Extract meaningful adjacent 2-word bigrams within sentence boundaries."""
    cleaned = strip_noise(text)
    if not cleaned:
        return []
    bigrams: list[str] = []
    for sentence in _SENTENCE_SPLIT_RE.split(cleaned):
        tokens = [m.group(0).lower().strip("-") for m in _WORD_RE.finditer(sentence)]
        tokens = [t for t in tokens if len(t) >= 2]
        for i in range(len(tokens) - 1):
            w1, w2 = tokens[i], tokens[i + 1]
            if w1 == w2:
                continue
            if is_stop_word(w1) or is_stop_word(w2):
                continue
            if _REPEAT_CHAR_RE.search(w1) or _REPEAT_CHAR_RE.search(w2):
                continue
            bigrams.append(f"{w1} {w2}")
    return bigrams


def extract_emojis(text: str) -> list[str]:
    """Extract emoji graphemes from text using emoji library."""
    if not text:
        return []
    return [item["emoji"] for item in emoji.emoji_list(text)]


def detect_laugh_styles(text: str) -> dict[str, int]:
    """Count occurrences of different laugh styles in text."""
    if not text:
        return {}
    counts: dict[str, int] = {}
    ahaha = len(_AHAHA_RE.findall(text))
    if ahaha:
        counts["ahaha"] = ahaha
    lol = len(_LOL_RE.findall(text))
    if lol:
        counts["lol"] = lol
    brackets = len(_BRACKETS_LAUGH_RE.findall(text))
    if brackets:
        counts["brackets"] = brackets
    laugh_emoji = sum(1 for ch in text if ch in _LAUGH_EMOJI_CHARS)
    if laugh_emoji:
        counts["emoji"] = laugh_emoji
    return counts


def extract_domains(text: str, explicit_links: tuple[str, ...] = ()) -> list[str]:
    """Extract normalized domains from message text and explicit link entities."""
    urls = list(explicit_links)
    if text:
        urls.extend(_URL_RE.findall(text))
    domains: list[str] = []
    for raw in urls:
        candidate = raw.strip(".,;:!?()[]<>\"'")
        if not candidate:
            continue
        if not re.match(r"^[a-zA-Z]+://", candidate):
            candidate = "https://" + candidate
        try:
            parsed = urlparse(candidate)
            host = (parsed.hostname or "").lower()
        except ValueError:
            continue
        if host.startswith("www."):
            host = host[4:]
        if not host or "." not in host:
            continue
        if len(host) > 80:
            continue
        domains.append(host)
    return domains


def group_word_frequencies(
    raw_word_counts: Counter[str],
    top_n: int = 15,
) -> list[tuple[str, int]]:
    """Group surface word counts by stem/lemma and return top N representative forms.

    Runs in O(U) over unique words rather than O(N) over all tokens.
    For each canonical stem/lemma group, picks the most frequent surface word as label.
    """
    groups: dict[str, Counter[str]] = {}
    for word, cnt in raw_word_counts.items():
        if cnt <= 0 or is_stop_word(word):
            continue
        if _REPEAT_CHAR_RE.search(word):
            continue
        key = normalize_word_key(word)
        bucket = groups.get(key)
        if bucket is None:
            bucket = Counter()
            groups[key] = bucket
        bucket[word] += cnt

    merged: list[tuple[str, int]] = []
    for bucket in groups.values():
        total = sum(bucket.values())
        best_surface, _ = bucket.most_common(1)[0]
        merged.append((best_surface, total))

    merged.sort(key=lambda item: (-item[1], item[0]))
    return merged[:top_n]
