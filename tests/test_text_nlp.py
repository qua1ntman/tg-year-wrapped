"""Tests for Russian/English NLP tokenization, stemming, bigrams, emojis, and domains."""

from collections import Counter

from tg_wrapped.analytics.text_nlp import (
    detect_laugh_styles,
    extract_domains,
    extract_emojis,
    extract_sentence_bigrams,
    group_word_frequencies,
    is_meaningful_longest_candidate,
    tokenize_words,
)


def test_tokenize_strips_urls_mentions_and_code() -> None:
    text = (
        "Привет @durov посмотри https://github.com/python/cpython и `my_var_code` "
        "ещё вот этот кофе-брейк 12345!"
    )
    tokens = tokenize_words(text)
    assert "кофе-брейк" in tokens
    assert "посмотри" in tokens
    assert "durov" not in tokens
    assert "github" not in tokens
    assert "my_var_code" not in tokens


def test_group_word_frequencies_merges_russian_inflections() -> None:
    counts = Counter({"кофе": 5, "кофеек": 1, "проект": 4, "проекта": 3, "проекты": 2, "и": 100})
    grouped = dict(group_word_frequencies(counts, top_n=10))
    assert "и" not in grouped
    assert grouped["проект"] == 9


def test_extract_sentence_bigrams_respects_boundaries_and_stopwords() -> None:
    text = "крутой проект запустили. и в на да нет. горный поход классный!"
    bigrams = extract_sentence_bigrams(text)
    assert "крутой проект" in bigrams
    assert "проект запустили" in bigrams
    assert "горный поход" in bigrams
    assert all("крутой" not in b or "горный" not in b for b in bigrams)


def test_meaningful_longest_word_filters_spam_elongation() -> None:
    assert is_meaningful_longest_candidate("программирование") is True
    assert is_meaningful_longest_candidate("достопримечательность") is True
    assert is_meaningful_longest_candidate("ааааааааааааа") is False
    assert is_meaningful_longest_candidate("хахахахахахах") is False
    assert is_meaningful_longest_candidate("и") is False


def test_emojis_laugh_and_domains() -> None:
    text = "Ахахах вот это прикол 😂🔥 https://www.YouTube.com/watch?v=123 )))"
    assert set(extract_emojis(text)) >= {"😂", "🔥"}
    laugh = detect_laugh_styles(text)
    assert laugh.get("ahaha", 0) >= 1
    assert laugh.get("brackets", 0) >= 1
    assert laugh.get("emoji", 0) >= 1
    domains = extract_domains(text, ("https://habr.com/ru/articles/1/",))
    assert "youtube.com" in domains
    assert "habr.com" in domains
