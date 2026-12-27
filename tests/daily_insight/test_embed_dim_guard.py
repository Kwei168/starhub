# -*- coding: utf-8 -*-
"""embedding 回退维度护栏：本地回退模型 512 维不得混进 1024 维向量缓存。

2026-12-27（UTC）三场连红（run 52030447610 / 52035083921 / 52041456430）：
  硅基流动 embed 超时 → 回退本地 fastembed `BAAI/bge-small-zh-v1.5`（512 维），
  缓存里却是主模型 `BAAI/bge-m3` 的 1024 维 → `_np.vstack` 抛
  ValueError: all the input array dimensions ... size 1024 ... size 512
  ⇒ 每日洞察整体失败 ⇒ daily-insight-history.html 缺件 ⇒ Pages 整场不发布。

修法：新增向量与旧缓存维度不一致时弃用本轮新向量、降级旧缓存（新增条目按既有
"无向量出局"规则离开），洞察仍能照常产出；不再让一个向量拼接把整页拖死。
"""
import ast
import os
import sys

import numpy as np
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, ROOT)
import build_daily_insight as B

SRC_PATH = os.path.join(ROOT, "build_daily_insight.py")


def _src():
    with open(SRC_PATH, encoding="utf-8") as fh:
        return fh.read()


class TestDimMismatchGuard:
    def test_helper_exists_and_is_called_in_main(self):
        assert hasattr(B, "_compatible_new_vectors"), \
            "维度护栏不是可测函数（或还没实现）"
        tree = ast.parse(_src())
        calls = [n for n in ast.walk(tree)
                 if isinstance(n, ast.Call)
                 and getattr(n.func, "id", "") == "_compatible_new_vectors"]
        assert calls, "护栏函数只有定义没有调用点 ⇒ 判据锁的是死代码"

    def test_mismatch_drops_new_vectors_and_keeps_old_cache(self):
        """故障原形：旧缓存 1024 维 + 回退新向量 512 维。"""
        old = np.ones((2, 1024), dtype=np.float32)
        new = [[0.5] * 512, [0.5] * 512]
        accepted, model = B._compatible_new_vectors(
            old, "siliconflow/BAAI/bge-m3", new, "BAAI/bge-small-zh-v1.5")
        assert accepted == [], "维度不一致的新向量仍被收下 ⇒ 下一步 vstack 必炸"
        assert model == "siliconflow/BAAI/bge-m3", \
            "降级旧缓存后 embed_model 应保持旧模型，实得 %r" % (model,)

    def test_match_accepts_new_vectors_and_new_model(self):
        old = np.ones((2, 1024), dtype=np.float32)
        new = [[0.5] * 1024]
        accepted, model = B._compatible_new_vectors(
            old, "siliconflow/BAAI/bge-m3", new, "siliconflow/BAAI/bge-m3")
        assert len(accepted) == 1, "维度一致却被拒 ⇒ 正常增量 embedding 被挡死"
        assert model == "siliconflow/BAAI/bge-m3"

    def test_cold_start_without_old_cache_accepts_fallback(self):
        """无旧缓存（老维度无从比较）时回退模型可用，不误伤冷启动。"""
        accepted, model = B._compatible_new_vectors(
            None, "", [[0.5] * 512], "BAAI/bge-small-zh-v1.5")
        assert len(accepted) == 1
        assert model == "BAAI/bge-small-zh-v1.5"

    def test_assembly_does_not_raise_after_guard(self):
        """过护栏后按 main 的拼装方式 vstack：不再 ValueError。"""
        old = np.ones((2, 1024), dtype=np.float32)
        new = [[0.5] * 512]
        accepted, _ = B._compatible_new_vectors(
            old, "siliconflow/BAAI/bge-m3", new, "BAAI/bge-small-zh-v1.5")
        rows = [old[0], old[1]] + [np.array(v, dtype=np.float32) for v in accepted]
        mat = np.vstack(rows)
        assert mat.shape == (2, 1024)


class TestLocalFallbackModels:
    def test_fallback_models_are_supported_by_fastembed_text_embedding(self):
        models = getattr(B, "LOCAL_FALLBACK_MODELS", [])
        assert models, "本地回退模型清单为空 ⇒ fastembed 回退路径整个死掉"
        assert not any("multilingual-e5-small" in m for m in models), \
            "fastembed 0.10.0 的 TextEmbedding 不支持 multilingual-e5-small（实测 CI 每次都先报这条再落到 bge-small-zh）"
        fastembed = pytest.importorskip("fastembed")
        supported = {m["model"] for m in fastembed.TextEmbedding.list_supported_models()}
        missing = [m for m in models if m not in supported]
        assert not missing, "回退模型不在当前 fastembed TextEmbedding 支持列表里：%s" % missing

    def test_embed_chunks_iterates_the_constant(self):
        tree = ast.parse(_src())
        fn = next((n for n in tree.body
                   if isinstance(n, ast.FunctionDef) and n.name == "_embed_chunks"), None)
        assert fn is not None, "_embed_chunks 不见了"
        names = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}
        assert "LOCAL_FALLBACK_MODELS" in names, \
            "_embed_chunks 没读 LOCAL_FALLBACK_MODELS（仍写死内联清单）⇒ 上面那条判据锁不到真实路径"
