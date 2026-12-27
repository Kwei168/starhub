# -*- coding: utf-8 -*-
"""洞察历史页兜底：每日洞察失败时也必须交得出 daily-insight-history.html。

2026-12-27（UTC）三场连红（run 52030447610 / 52035083921 / 52041456430）：
每日洞察因 embedding 维度崩溃没写这个页面，而页面 HTML 已退出 git ⇒ 工作树没有兜底副本
⇒ Stage 必检清单缺件 ⇒ Upload/Deploy Pages 双双跳过、整站那一小时不发布。
与首页兜底同构：缺件才补，先取线上上一版，取不到写占位页（宁可不美，不可缺件）。
"""
import ast
import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPEC = importlib.util.spec_from_file_location("fab", os.path.join(ROOT, "fetch_and_build.py"))
fab = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fab)

MARK = "<!DOCTYPE html>"


def _real_history(n=6000):
    return (MARK + '\n<html lang="zh-CN"><head><title>每日深度洞察 · 历史</title></head>'
            '<body>' + ("x" * n) + '</body></html>')


def test_fallback_uses_the_live_page_when_it_is_real(tmp_path, monkeypatch):
    got = {}

    def fake_fetch(url):
        got["url"] = url
        return _real_history()
    monkeypatch.setattr(fab, "fetch_live_insight_history", fake_fetch)
    src = fab.write_insight_history_fallback(out_dir=str(tmp_path))
    assert src == "live", "线上有合格洞察历史页却走了占位 ⇒ 用户看到空页"
    body = (tmp_path / "daily-insight-history.html").read_text(encoding="utf-8")
    assert body.startswith(MARK) and "每日深度洞察" in body
    assert "github.io" in got["url"] and "daily-insight-history.html" in got["url"], \
        "兜底要从 Pages 域取该页，实得 %s" % got["url"]


def test_fallback_refuses_error_page_and_ships_placeholder(tmp_path, monkeypatch):
    """反向控制：404/错误页/半截页不能当"上一版历史页"发出去，但必须有件。"""
    bads = ("", "<html><body>404</body></html>",
            MARK + "<html><title>Page not found · GitHub Pages</title></html>",
            _real_history(100))
    for bad in bads:
        monkeypatch.setattr(fab, "fetch_live_insight_history", lambda url, _b=bad: _b)
        src = fab.write_insight_history_fallback(out_dir=str(tmp_path))
        assert src != "live", "不合格响应被当成上一版洞察历史页收下（长度 %d）" % len(bad)
    body = (tmp_path / "daily-insight-history.html").read_text(encoding="utf-8")
    assert body.startswith(MARK) and "每日深度洞察" in body
    assert "index.html" in body and "ai-daily.html" in body and "rss-aggregator.html" in body, \
        "占位页必须留回去其余栏目的路：%r" % body[:200]


def test_fallback_does_not_overwrite_a_good_generated_page(tmp_path):
    keep = _real_history(9000)
    (tmp_path / "daily-insight-history.html").write_text(keep, encoding="utf-8")
    assert fab.write_insight_history_fallback(out_dir=str(tmp_path)) is None, \
        "已生成合格历史页时不许碰它 —— 兜底只在缺件时生效"
    assert (tmp_path / "daily-insight-history.html").read_text(encoding="utf-8") == keep


def test_fallback_call_sits_outside_the_stars_ok_branch():
    tree = ast.parse(open(os.path.join(ROOT, "fetch_and_build.py"), encoding="utf-8").read())
    calls = [n for n in ast.walk(tree)
             if isinstance(n, ast.Call)
             and getattr(n.func, "id", "") == "write_insight_history_fallback"]
    assert calls, "fetch_and_build.py 里没有 write_insight_history_fallback() 调用 ⇒ 兜底没接上"
    gated = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.If) and getattr(n.test, "id", None) == "stars_ok":
            for m in ast.walk(n):
                if hasattr(m, "lineno"):
                    gated.add(m.lineno)
    assert all(c.lineno not in gated for c in calls), \
        "兜底被挂在 if stars_ok: 下面 ⇒ 星标成功而洞察失败的那场正好执行不到"
