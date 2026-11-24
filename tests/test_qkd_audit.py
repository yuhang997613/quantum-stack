"""tests — scripts/qkd_audit.py（说明书第 32 篇）。

验证点:
  * audit() 返回完整结构（decision/gates/attacks/gaps）
  * 无窃听 QBER 接近 0
  * 有窃听 QBER 能被检出（样本取足够大，降低统计涨落）
  * ReplayGuard 拒绝重放
  * gaps 非空（诚实边界必须保留）
  * CLI 入口能写出报告文件
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

AUDIT_PATH = os.path.join(ROOT, "scripts", "qkd_audit.py")


def _load_audit():
    spec = importlib.util.spec_from_file_location("qkd_audit_test", AUDIT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def audit_mod():
    try:
        import numpy  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        pytest.skip("numpy 不可用: %s" % exc)
    return _load_audit()


def test_audit_structure_and_gates(audit_mod):
    report = audit_mod.audit(n_bits=1500, seed=7)
    assert report["decision"] in ("GO", "NO-GO")
    assert report["claim"] == "measured"
    assert report["gates"]["qber_baseline_ok"] is True
    assert report["gates"]["qber_eve_detected"] is True
    assert report["gates"]["replay_guard_blocks_replay"] is True
    assert report["baseline"]["qber"] <= 0.02
    assert 0.15 <= report["eve"]["qber"] <= 0.35
    keys = {a["key"] for a in report["attacks"]}
    assert {"A1", "A2", "A3", "A4", "A5"} <= keys
    assert report["gaps"]  # 缺口必须显式保留，不允许被美化掉


def test_cli_writes_report(audit_mod, tmp_path):
    out = tmp_path / "audit.json"
    code = audit_mod.main(["--bits", "600", "--seed", "3", "--out", str(out)])
    assert code in (0, 1)
    body = json.loads(out.read_text(encoding="utf-8"))
    assert body["decision"] in ("GO", "NO-GO")
    assert "gates" in body and "gaps" in body
