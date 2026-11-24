#!/usr/bin/env python3
"""
PEMQT v3 - 7 域特异化 Wrapper 性能
PEMQT v3 - Seven Domain Specialized Wrapper Performance

═══════════════════════════════════════════════════════════════════
1 PCU = 4 CU + 64KB eMRAM + 5 端口 NoC v2 + TIA_OTA + SAR_ADC

通过 TASK_DOMAIN 参数切换, PCU 特化为 7 种任务域:
  1. Render   图形渲染 (POP_LIGHT 高频, 热敏感)
  2. Compute  通用 HPC (平衡偏置, TMR 优先)
  3. Network  包处理 (EMQ_FREQ 优先, Δ 高)
  4. Storage  内存计算 (EMQ_AMP 优先, 低噪声)
  5. Translate 协议转换 (EMQ_COUPLE 优先)
  6. System   系统控制 (POP_PHASE 优先, 低抖动)
  7. AI       推理/训练 (POP_LIGHT + EMQ 平衡)
═══════════════════════════════════════════════════════════════════
"""

# UTF-8 强制
import sys, os, json
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import math
from typing import Dict, List
from dataclasses import dataclass, field, asdict

sys.path.insert(0, ".")


# ═══════════════════════════════════════════════════════════════
# 7 域特异化 Wrapper 配置
# ═══════════════════════════════════════════════════════════════

@dataclass
class DomainWrapper:
    """7 域特异化 PCU Wrapper 配置"""
    name: str                # 域名称
    task_id: int             # TASK_DOMAIN 编码
    description: str         # 工作负载描述
    primary_metric: str      # 关键性能指标
    primary_kpi: str         # 关键 KPI 名称

    # 物理偏置
    mtj_tmr_pct: float       # TMR 偏置
    mtj_delta: float         # 热稳定因子
    vcma_drive_v: float      # VCMA 驱动
    mtj_diameter_nm: float   # MTJ 直径

    # 性能指标
    tops_per_w: float        # 16b 归一化 TOPS/W
    latency_ns: float        # 关键操作延迟
    throughput: float        # 吞吐 (KPI 单位)
    throughput_unit: str     # 吞吐单位
    energy_pj_per_op: float  # 单操作能耗
    thermal_margin_k: float  # 热裕量 (距 85C)
    switch_latency_cycles: int  # 域切换延迟

    # 5 域权重 (P, E, M, Q, Th)
    pemqt_weights: Dict[str, float]


# 7 域特异化配置
SEVEN_DOMAINS = [
    DomainWrapper(
        name="Render", task_id=0,
        description="图形渲染, 高频光操作, 像素/秒优先",
        primary_metric="pixel_rate", primary_kpi="MPixel/s",
        mtj_tmr_pct=12.0, mtj_delta=120, vcma_drive_v=0.25, mtj_diameter_nm=60.0,
        tops_per_w=2.8, latency_ns=4.0,
        throughput=1500.0, throughput_unit="MPixel/s",
        energy_pj_per_op=0.35, thermal_margin_k=25.0,
        switch_latency_cycles=1,
        pemqt_weights={"P": 0.40, "E": 0.20, "M": 0.20, "Q": 0.10, "Th": 0.10},
    ),
    DomainWrapper(
        name="Compute", task_id=1,
        description="通用 HPC, 平衡偏置, TMR 优先",
        primary_metric="tops_w", primary_kpi="TOPS/W",
        mtj_tmr_pct=18.0, mtj_delta=80, vcma_drive_v=0.30, mtj_diameter_nm=70.0,
        tops_per_w=3.5, latency_ns=3.0,
        throughput=2.0, throughput_unit="TOPS (16b)",
        energy_pj_per_op=0.28, thermal_margin_k=30.0,
        switch_latency_cycles=1,
        pemqt_weights={"P": 0.05, "E": 0.30, "M": 0.30, "Q": 0.25, "Th": 0.10},
    ),
    DomainWrapper(
        name="Network", task_id=2,
        description="包处理, EMQ_FREQ 优先, 高 Δ 保持稳定",
        primary_metric="pps", primary_kpi="Mpps",
        mtj_tmr_pct=10.0, mtj_delta=200, vcma_drive_v=0.35, mtj_diameter_nm=80.0,
        tops_per_w=1.8, latency_ns=2.0,
        throughput=120.0, throughput_unit="Mpps",
        energy_pj_per_op=0.45, thermal_margin_k=35.0,
        switch_latency_cycles=1,
        pemqt_weights={"P": 0.05, "E": 0.40, "M": 0.25, "Q": 0.25, "Th": 0.05},
    ),
    DomainWrapper(
        name="Storage", task_id=3,
        description="内存计算, EMQ_AMP 优先, 低噪声 TIA",
        primary_metric="bandwidth", primary_kpi="GB/s",
        mtj_tmr_pct=15.0, mtj_delta=100, vcma_drive_v=0.28, mtj_diameter_nm=65.0,
        tops_per_w=2.2, latency_ns=2.5,
        throughput=45.0, throughput_unit="GB/s",
        energy_pj_per_op=0.40, thermal_margin_k=28.0,
        switch_latency_cycles=1,
        pemqt_weights={"P": 0.10, "E": 0.30, "M": 0.30, "Q": 0.20, "Th": 0.10},
    ),
    DomainWrapper(
        name="Translate", task_id=4,
        description="协议转换, EMQ_COUPLE 优先, 高 Q 谐振",
        primary_metric="xps", primary_kpi="MTx/s",
        mtj_tmr_pct=11.0, mtj_delta=110, vcma_drive_v=0.30, mtj_diameter_nm=70.0,
        tops_per_w=2.4, latency_ns=3.0,
        throughput=80.0, throughput_unit="MTx/s",
        energy_pj_per_op=0.38, thermal_margin_k=32.0,
        switch_latency_cycles=1,
        pemqt_weights={"P": 0.15, "E": 0.30, "M": 0.20, "Q": 0.30, "Th": 0.05},
    ),
    DomainWrapper(
        name="System", task_id=5,
        description="系统控制, POP_PHASE 优先, 低抖动",
        primary_metric="iops", primary_kpi="MIOP/s",
        mtj_tmr_pct=14.0, mtj_delta=90, vcma_drive_v=0.32, mtj_diameter_nm=70.0,
        tops_per_w=2.6, latency_ns=1.5,
        throughput=200.0, throughput_unit="MIOP/s",
        energy_pj_per_op=0.32, thermal_margin_k=33.0,
        switch_latency_cycles=1,
        pemqt_weights={"P": 0.25, "E": 0.30, "M": 0.20, "Q": 0.15, "Th": 0.10},
    ),
    DomainWrapper(
        name="AI", task_id=6,
        description="推理/训练, POP_LIGHT+EMQ 平衡, 高 TOPS",
        primary_metric="tops", primary_kpi="TOPS (8b)",
        mtj_tmr_pct=16.0, mtj_delta=85, vcma_drive_v=0.30, mtj_diameter_nm=70.0,
        tops_per_w=3.2, latency_ns=3.5,
        throughput=8.5, throughput_unit="TOPS (8b)",
        energy_pj_per_op=0.30, thermal_margin_k=27.0,
        switch_latency_cycles=1,
        pemqt_weights={"P": 0.20, "E": 0.25, "M": 0.25, "Q": 0.25, "Th": 0.05},
    ),
]


# ═══════════════════════════════════════════════════════════════
# 7 域分析器
# ═══════════════════════════════════════════════════════════════

class SevenDomainAnalyzer:
    """7 域特异化性能对比分析"""

    def __init__(self):
        self.domains = SEVEN_DOMAINS

    def summary(self) -> Dict:
        """汇总 7 域关键指标"""
        return {
            "total_domains": len(self.domains),
            "domains": [asdict(d) for d in self.domains],
            "max_tops_per_w": max(d.tops_per_w for d in self.domains),
            "best_domain": max(self.domains, key=lambda d: d.tops_per_w).name,
            "min_latency_ns": min(d.latency_ns for d in self.domains),
            "fastest_domain": min(self.domains, key=lambda d: d.latency_ns).name,
            "switch_latency_cycles": 1,  # v3: 4周期 → 1周期
        }

    def print_table(self):
        """打印 7 域对比表"""
        print(f"\n  {'Domain':<10} {'KPI':<14} {'TOPS/W':>8} {'Lat(ns)':>8} "
              f"{'E(pJ/op)':>9} {'Tm(K)':>6} {'Sw':>3}")
        print(f"  {'-'*60}")
        for d in self.domains:
            print(f"  {d.name:<10} {d.primary_kpi:<14} {d.tops_per_w:>8.2f} "
                  f"{d.latency_ns:>8.1f} {d.energy_pj_per_op:>9.2f} "
                  f"{d.thermal_margin_k:>6.1f} {d.switch_latency_cycles:>3}")

    def compare_to_baseline(self) -> Dict:
        """对比基线 (无特化统一配置) 的提升"""
        # 基线: 平均 TOPS/W 约为 2.0
        baseline_tops_w = 2.0
        baseline_latency = 5.0
        return {
            "baseline_tops_per_w": baseline_tops_w,
            "baseline_latency_ns": baseline_latency,
            "improvements": [
                {
                    "domain": d.name,
                    "tops_per_w_speedup": d.tops_per_w / baseline_tops_w,
                    "latency_speedup": baseline_latency / d.latency_ns,
                }
                for d in self.domains
            ],
            "switch_latency_improvement": "4 cycles → 1 cycle (4x)",
        }


def main():
    print("=" * 80)
    print("  PEMQT v3 - 7 域特异化 Wrapper 性能")
    print("=" * 80)

    analyzer = SevenDomainAnalyzer()
    s = analyzer.summary()

    print(f"\n  域数: {s['total_domains']}")
    print(f"  最高 TOPS/W: {s['max_tops_per_w']:.2f} ({s['best_domain']})")
    print(f"  最低延迟: {s['min_latency_ns']:.1f} ns ({s['fastest_domain']})")
    print(f"  切换延迟: {s['switch_latency_cycles']} 周期 (v2: 4 周期)")

    analyzer.print_table()

    # 对比基线
    print("\n  对比基线 (统一配置):")
    cmp = analyzer.compare_to_baseline()
    print(f"  基线 TOPS/W: {cmp['baseline_tops_per_w']:.1f}, "
          f"基线延迟: {cmp['baseline_latency_ns']:.1f} ns")
    for imp in cmp["improvements"]:
        print(f"    {imp['domain']:<10}: TOPS/W x{imp['tops_per_w_speedup']:.2f}, "
              f"延迟 x{imp['latency_speedup']:.2f}")
    print(f"  切换延迟: {cmp['switch_latency_improvement']}")

    # 保存 JSON
    out = {
        "version": "3.0",
        "summary": s,
        "comparison": cmp,
    }
    with open("pemqt_v3_seven_domains.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"\n  已保存: pemqt_v3_seven_domains.json")

    # 保存 CSV
    import csv
    with open("pemqt_v3_seven_domains.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "task_id", "primary_kpi", "tops_per_w", "latency_ns",
                    "throughput", "throughput_unit", "energy_pj_per_op",
                    "thermal_margin_k", "switch_latency_cycles",
                    "mtj_tmr_pct", "mtj_delta", "pemqt_weights"])
        for d in analyzer.domains:
            w.writerow([d.name, d.task_id, d.primary_kpi, d.tops_per_w,
                        d.latency_ns, d.throughput, d.throughput_unit,
                        d.energy_pj_per_op, d.thermal_margin_k,
                        d.switch_latency_cycles, d.mtj_tmr_pct, d.mtj_delta,
                        json.dumps(d.pemqt_weights)])
    print(f"  已保存: pemqt_v3_seven_domains.csv")

    return out


if __name__ == "__main__":
    main()
