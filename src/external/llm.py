"""LLM Provider — 封装 DeepSeek API 调用（兼容 OpenAI 协议）。"""
from __future__ import annotations

import asyncio
import json
from typing import Optional

from openai import OpenAI

from src.conf.settings import settings
from src.core.ports import LLMProvider
from src.external.prompts import SYSTEM_PROMPT, USER_TEMPLATE


class DeepSeekProvider(LLMProvider):
    """DeepSeek LLM Provider — 通过 OpenAI SDK 调用，延迟初始化。"""

    def __init__(self):
        self._client: Optional[OpenAI] = None

    @property
    def client(self) -> OpenAI:
        if self._client is None:
            self._client = OpenAI(
                base_url=settings.llm_base_url,
                api_key=settings.llm_api_key,
            )
        return self._client

    def analyze(
        self,
        announcement,
        stats: dict,
        top_winners: list[dict],
        match_summary: dict,
    ) -> tuple[Optional[dict], Optional[str]]:
        user_msg = _build_user_message(announcement, stats, top_winners, match_summary)
        try:
            resp = self.client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                max_tokens=2000,
                temperature=settings.llm_temperature,
            )
            text = resp.choices[0].message.content.strip()
            data = _parse_llm_response(text)
            return data, None
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

    async def analyze_async(
        self,
        announcement,
        stats: dict,
        top_winners: list[dict],
        match_summary: dict,
    ) -> tuple[Optional[dict], Optional[str]]:
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.analyze, announcement, stats, top_winners, match_summary
        )


def _build_user_message(ann, stats: dict, top_winners: list[dict], match_summary: dict) -> str:
    def _get(obj, attr, default="未知"):
        if isinstance(obj, dict):
            return obj.get(attr, default)
        return getattr(obj, attr, default)

    return USER_TEMPLATE.format(
        ann_id=_get(ann, "id"),
        title=_get(ann, "title"),
        purchaser=_get(ann, "purchaser") or "未知",
        city=_get(ann, "city") or "未知",
        industry=_get(ann, "industry"),
        category=_get(ann, "category") or "未知",
        project_no=_get(ann, "project_no") or "未知",
        amount=_get(ann, "amount") or "未知",
        publish_date=_get(ann, "publish_date") or "未知",
        priority=match_summary.get("priority", "unknown"),
        match_summary=json.dumps(match_summary, ensure_ascii=False),
        n=stats.get("data_source_count", 0),
        stats=json.dumps(stats, ensure_ascii=False, indent=2),
        top_winners=json.dumps(top_winners, ensure_ascii=False, indent=2),
    )


def _parse_llm_response(text: str) -> dict:
    """解析 LLM 响应中的 JSON。"""
    if "</think>" in text:
        text = text.split("</think>", 1)[1].strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:])
        if "```" in text:
            text = text.rsplit("```", 1)[0]
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1:
        text = text[start : end + 1]
    return json.loads(text)


def create_llm_provider() -> DeepSeekProvider:
    return DeepSeekProvider()
