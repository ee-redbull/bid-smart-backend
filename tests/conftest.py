"""测试 fixtures — 公用的 sample 数据和 db 连接。"""
from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def sample_title() -> str:
    return "九江市第一人民医院活水院区电梯维护保养项目"


@pytest.fixture
def sample_purchaser() -> str:
    return "九江市第一人民医院"


@pytest.fixture
def db_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "medprocure.db"
