"""qis_perf 单元测试

测试:
  1. PerfResult 数据类
  2. FamilyStats 占比计算
  3. Hotspot 排序
  4. 空闲检测 (修复 qis_debugger)
  5. 基线对比 / 回归检测
  6. 均衡性诊断
  7. 优化建议生成
  8. Markdown / JSON 报告格式
  9. 完整 pipeline (加载 → 仿真 → 报告)
"""
import os
import sys
import json
import pytest
import tempfile
from pathlib import Path

_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))

from qis_perf import (
    QISPerfAnalyzer,
    PerfResult,
    FamilyStats,
    Hotspot,
    __version__,
)
from qis_perf.report import render_markdown, render_json, write_report
from qis_perf.baseline import compare_baseline, BaselineKind, compare_all
from qis_perf.hotspot import (
    detect_hotspots,
    diagnose_unbalance,
    recommend,
    HotspotKind,
)


# ============================================================
# 1. 数据类
# ============================================================
class TestPerfResult:
    def test_summary_line(self):
        r = PerfResult(
            source_file="x.qis2", total_instructions=10, total_cycles=20,
            inst_retired=10, ipc=0.5, stall_cycles=2, barrier_count=1,
            bubble_count=2, sim_time_ms=1.0,
        )
        s = r.summary_line()
        assert "inst=10" in s
        assert "cycles=20" in s
        assert "IPC=0.500" in s
        assert "stall=2" in s
        assert "barriers=1" in s


class TestFamilyStats:
    def test_finalize_zero(self):
        s = FamilyStats("QOP")
        s.finalize(0)
        assert s.avg_latency == 0.0
        assert s.pct_of_total == 0.0

    def test_finalize_nonzero(self):
        s = FamilyStats("WOP", count=2, total_cycles=8)
        s.finalize(10)
        assert s.avg_latency == 4.0
        assert abs(s.pct_of_total - 80.0) < 1e-9


class TestHotspot:
    def test_avg_cycles(self):
        h = Hotspot(addr=0, op_name="WCONV", disasm="wconv", cycles=8, count=2, pct_of_total=50)
        assert h.cycles_avg == 4.0


# ============================================================
# 2. 分析器 (使用真实 .qis2 文件)
# ============================================================
def _find_qis2():
    """找到一个测试用 .qis2 文件"""
    candidates = [
        _ROOT / "test_hello_wave.qis2",
        _ROOT / "qslc" / "demo.qis2",
        _ROOT / "hello_wave.qis2" if (_ROOT / "hello_wave.qis2").exists() else None,
    ]
    for c in candidates:
        if c and c.exists():
            return str(c)
    pytest.skip("未找到 .qis2 测试文件")


class TestAnalyzer:
    def test_load(self):
        path = _find_qis2()
        a = QISPerfAnalyzer(path)
        assert a.insts is not None
        assert len(a.insts) > 0

    def test_run_small(self):
        path = _find_qis2()
        result = QISPerfAnalyzer(path).run(max_cycles=1000)
        assert result.total_instructions > 0
        assert result.total_cycles > 0
        assert 0.0 <= result.ipc <= 1.0
        assert result.sim_time_ms >= 0

    def test_idle_detection(self):
        """验证空闲检测: 实际周期应 << max_cycles"""
        path = _find_qis2()
        result = QISPerfAnalyzer(path).run(max_cycles=100000)
        # 5 条指令的工作负载应在大约 10-20 周期完成, 远小于 100000
        assert result.total_cycles < 1000, \
            f"空闲检测失败: cycles={result.total_cycles} (期望 < 1000)"

    def test_family_stats_sum(self):
        """所有族的占比之和应接近 100%"""
        path = _find_qis2()
        result = QISPerfAnalyzer(path).run(max_cycles=1000)
        total_pct = sum(s.pct_of_total for s in result.family_stats.values())
        assert abs(total_pct - 100.0) < 1e-6, f"占比之和不等于 100%: {total_pct}"

    def test_hotspots_sorted(self):
        """热点应按 cycles 降序"""
        path = _find_qis2()
        result = QISPerfAnalyzer(path).run(max_cycles=1000)
        if len(result.hotspots) > 1:
            for i in range(len(result.hotspots) - 1):
                assert result.hotspots[i].cycles >= result.hotspots[i + 1].cycles


# ============================================================
# 3. 基线对比
# ============================================================
class TestBaseline:
    def _make_result(self, ipc):
        return type("R", (), {
            "ipc": ipc, "stall_cycles": 0, "barrier_count": 0,
            "total_cycles": 100, "family_stats": {},
        })()

    def test_riscv_faster(self):
        bl = compare_baseline(self._make_result(0.8), BaselineKind.RISCV)
        assert not bl.regression
        assert bl.speedup == 1.6

    def test_ideal_regression(self):
        bl = compare_baseline(self._make_result(0.8), BaselineKind.IDEAL)
        assert bl.regression
        assert bl.speedup == 0.8

    def test_compare_all(self):
        report = compare_all(self._make_result(0.7))
        assert "riscv" in report
        assert "gpu" in report
        assert "ideal" in report


# ============================================================
# 4. 均衡性诊断
# ============================================================
class TestUnbalance:
    def test_balanced(self):
        stats = {
            "QOP": FamilyStats("QOP", count=3, total_cycles=15, avg_latency=5, pct_of_total=33),
            "WOP": FamilyStats("WOP", count=3, total_cycles=15, avg_latency=5, pct_of_total=33),
            "MOP": FamilyStats("MOP", count=3, total_cycles=15, avg_latency=5, pct_of_total=34),
        }
        r = type("R", (), {"family_stats": stats})()
        diag = diagnose_unbalance(r)
        assert diag["entropy_norm"] > 0.95
        assert diag["dominance"] < 0.5

    def test_unbalanced(self):
        stats = {
            "MOP": FamilyStats("MOP", count=100, total_cycles=500, avg_latency=5, pct_of_total=90),
            "WOP": FamilyStats("WOP", count=10, total_cycles=40, avg_latency=4, pct_of_total=10),
        }
        r = type("R", (), {"family_stats": stats})()
        diag = diagnose_unbalance(r)
        assert diag["dominant_family"] == "MOP"
        assert diag["dominance"] > 0.8
        assert diag["entropy_norm"] < 0.5

    def test_empty(self):
        r = type("R", (), {"family_stats": {}})()
        diag = diagnose_unbalance(r)
        assert diag["entropy_norm"] == 0.0


# ============================================================
# 5. 优化建议
# ============================================================
class TestRecommend:
    def test_low_ipc(self):
        r = type("R", (), {
            "ipc": 0.1, "barrier_count": 0, "bubble_count": 0,
            "total_cycles": 100, "family_stats": {},
        })()
        recs = recommend(r)
        assert any("IPC" in x for x in recs)

    def test_too_many_barriers(self):
        r = type("R", (), {
            "ipc": 0.5, "barrier_count": 30, "bubble_count": 0,
            "total_cycles": 100, "family_stats": {},
        })()
        recs = recommend(r)
        assert any("屏障" in x for x in recs)

    def test_too_many_bubbles(self):
        r = type("R", (), {
            "ipc": 0.5, "barrier_count": 0, "bubble_count": 30,
            "total_cycles": 100, "family_stats": {},
        })()
        recs = recommend(r)
        assert any("气泡" in x for x in recs)

    def test_ok(self):
        r = type("R", (), {
            "ipc": 0.8, "barrier_count": 1, "bubble_count": 1,
            "total_cycles": 100, "family_stats": {
                "WOP": FamilyStats("WOP", count=10, total_cycles=40, avg_latency=4, pct_of_total=40),
            },
        })()
        recs = recommend(r)
        assert any("OK" in x for x in recs)


# ============================================================
# 6. 报告渲染
# ============================================================
class TestReport:
    def _make_result(self):
        return PerfResult(
            source_file="test.qis2", total_instructions=10, total_cycles=20,
            inst_retired=10, ipc=0.5, stall_cycles=2, barrier_count=1,
            bubble_count=2, sim_time_ms=1.0,
            family_stats={
                "WOP": FamilyStats("WOP", count=8, total_cycles=32, avg_latency=4, pct_of_total=80),
                "SYS": FamilyStats("SYS", count=2, total_cycles=2, avg_latency=1, pct_of_total=20),
            },
            hotspots=[
                Hotspot(addr=0, op_name="WCONV", disasm="wconv r0,r0,r0",
                        cycles=16, count=4, pct_of_total=80),
            ],
            warnings=["test warning"],
        )

    def test_markdown_contains_header(self):
        md = render_markdown(self._make_result())
        assert "# QIS 性能分析报告" in md
        assert "test.qis2" in md
        assert "0.500" in md
        assert "WOP" in md
        assert "test warning" in md

    def test_json_parseable(self):
        js = render_json(self._make_result())
        data = json.loads(js)
        assert data["source_file"] == "test.qis2"
        assert data["ipc"] == 0.5
        assert "WOP" in data["family_stats"]
        assert len(data["hotspots"]) == 1

    def test_write_report(self):
        r = self._make_result()
        with tempfile.TemporaryDirectory() as tmp:
            md_path = os.path.join(tmp, "r.md")
            json_path = os.path.join(tmp, "r.json")
            write_report(r, md_path, "md")
            write_report(r, json_path, "json")
            assert os.path.exists(md_path)
            assert os.path.exists(json_path)
            assert "QIS 性能分析报告" in open(md_path, encoding="utf-8").read()


# ============================================================
# 7. 端到端 Pipeline
# ============================================================
class TestEndToEnd:
    def test_full_pipeline(self):
        path = _find_qis2()
        analyzer = QISPerfAnalyzer(path)
        result = analyzer.run(max_cycles=1000)

        # Markdown
        md = render_markdown(result, top_n=5)
        assert "# QIS 性能分析报告" in md
        assert "指令族分布" in md

        # JSON
        js = render_json(result)
        data = json.loads(js)
        assert data["total_instructions"] == result.total_instructions

        # Baseline
        bl = compare_baseline(result, BaselineKind.RISCV)
        assert bl.actual_ipc == result.ipc

        # Diagnostics
        diag = diagnose_unbalance(result)
        assert "entropy_norm" in diag

        # Recommendations
        recs = recommend(result)
        assert len(recs) > 0


# ============================================================
# 8. CLI 测试
# ============================================================
class TestCLI:
    def test_version(self):
        from qis_perf.__main__ import main
        import io
        from contextlib import redirect_stdout

        # --version 应正常退出
        old_argv = sys.argv
        try:
            sys.argv = ["qis_perf", "--version"]
            with pytest.raises(SystemExit) as exc:
                main()
            assert exc.value.code == 0
        finally:
            sys.argv = old_argv

    def test_builtin_test(self):
        from qis_perf.__main__ import _run_builtin_test
        rc = _run_builtin_test()
        assert rc == 0

    def test_run_with_real_file(self):
        path = _find_qis2()
        from qis_perf.__main__ import main
        old_argv = sys.argv
        try:
            sys.argv = ["qis_perf", path, "--format", "json", "--top", "3"]
            rc = main()
            assert rc == 0
        finally:
            sys.argv = old_argv

    def test_run_with_nonexistent_file(self):
        from qis_perf.__main__ import main
        old_argv = sys.argv
        try:
            sys.argv = ["qis_perf", "/nonexistent.qis2"]
            rc = main()
            assert rc == 1
        finally:
            sys.argv = old_argv


# ============================================================
# 9. 错误处理
# ============================================================
class TestErrorHandling:
    def test_invalid_file(self):
        with pytest.raises(RuntimeError):
            QISPerfAnalyzer("/nonexistent.qis2")

    def test_empty_result(self):
        r = PerfResult(
            source_file="empty", total_instructions=0, total_cycles=0,
            inst_retired=0, ipc=0.0, stall_cycles=0, barrier_count=0,
            bubble_count=0, sim_time_ms=0.0,
            warnings=["empty"],
        )
        md = render_markdown(r)
        assert "empty" in md.lower() or "指令" in md


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
