"""测试 — Cleaner（标题清洗 + 关键词提取）。"""
from __future__ import annotations

from src.core.cleaner import clean_title_for_match, extract_item_keywords


def test_clean_title_removes_purchaser(sample_title, sample_purchaser):
    """清洗后应只保留项目类型词。"""
    result = clean_title_for_match(sample_title, sample_purchaser)
    assert "电梯维护保养" in result
    assert "人民医院" not in result


def test_clean_title_empty_on_none():
    assert clean_title_for_match(None, None) == ""


def test_extract_keywords_returns_ngrams(sample_title, sample_purchaser):
    cleaned = clean_title_for_match(sample_title, sample_purchaser)
    kws = extract_item_keywords(cleaned, limit=5)
    assert len(kws) > 0
    assert all(len(w) >= 2 for w in kws)


def test_extract_keywords_empty_on_short_text():
    assert extract_item_keywords("") == []
    assert extract_item_keywords("a") == []
