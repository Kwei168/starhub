# -*- coding: utf-8 -*-
"""回归：Phase 1 模型返回顶层数组（或其它的非对象 JSON）时，必须按"解析失败"兜底，
不能把 list 当 dict 用。12-06 20:00Z 场实证：'list' object has no attribute 'get'
→ 洞察 HTML 缺件 → Pages 守卫拒发 → 整场变红。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import build_daily_insight as B

B.NOW_BJ = B._now_bj()


class _MockLLM:
    def __init__(self, payload):
        self._p = payload

    def complete(self, messages, temperature=0.3, max_tokens=2000):
        return self._p


def _clusters(n=2):
    return [{"label": "原标%d" % i, "summary": "", "score": 5.0,
             "items": [{"title": "t%d" % i, "text": "素材" * 30,
                        "source_type": "rss", "url": "https://x/%d" % i}],
             "source_types": ["rss"]} for i in range(n)]


def test_top_level_list_falls_back_to_none():
    payload = '[{"event_num": 1, "label": "x", "summary": "s", "significance": "y"}]'
    assert B._llm_phase1(_MockLLM(payload), _clusters()) is None


def test_top_level_string_falls_back_to_none():
    assert B._llm_phase1(_MockLLM('"just a string"'), _clusters()) is None