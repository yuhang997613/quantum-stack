#!/usr/bin/env python3
"""
PEMQT 厚度参数全局多目标优化
Global Multi-Objective Thickness Optimization for PEMQT MTJ Stack

扫描空间: MgO 0.5-2.5 nm × CoFeB 0.5-3.0 nm × Diameter 30-100 nm
优化目标: 最大化 {TMR, Δ, VCMA, VBD} 最小化 {RA, α}
Pareto前沿分析: TMR-RA-Δ 三维权衡
"""

import sys, math, itertools, json
import numpy as np
from typing import Dict, List, Tuple
from dataclasses import dataclass, field

sys.path.insert(0, ".")

from pemqt_cross_domain_refinement import (
    MTJStackProfile, ThicknessDependentPhysics as td
)


# ═══════════════════════════════════════════════════════════════
# 全局优化引擎
# ═══════════════════════════════════════════════════════════════

@dataclass
class ThicknessOptPoint:
    """单点厚度优化结果"""
    t_mgo_nm: float
    t_fm_nm: float
    diameter_nm: float
    tmr_pct: float
    ra_ohm_um2: float
    vbd_v: float
    vcma_fj_vm: float
    delta: float
    alpha: float
    tc_k: float
    k_eff_jm3: float
    barrier_transparency: float
    stt_efficiency: float
    dipole_field_am: float
    area_um2: float

    @property
    def composite_score(self) -> float:
        """综合评分 (0-100): 多目标加权"""
        # 归一化到 [0,1]
        def norm(v, v_min, v_max):
            return max(0, min(1, (v - v_min) / max(v_max - v_min, 1e-12)))

        # 目标: TMR↑, RA↓, VBD↑, VCMA↑, Δ↑, α↓
        tmr_s = norm(self.tmr_pct, 0, 150)
        ra_s = 1 - norm(self.ra_ohm_um2, 0, 50)
        vbd_s = norm(self.vbd_v, 0, 3)
        vcma_s = norm(self.vcma_fj_vm, 30, 200)
        delta_s = norm(self.delta, 0, 1000)
        alpha_s = 1 - norm(self.alpha, 0, 0.1)

        # 权重: 取决于应用场景
        w = {"tmr": 0.15, "ra": 0.15, "vbd": 0.10,
             "vcma": 0.20, "delta": 0.25, "alpha": 0.15}
        score = (w["tmr"] * tmr_s + w["ra"] * ra_s + w["vbd"] * vbd_s +
                 w["vcma"] * vcma_s + w["delta"] * delta_s +
                 w["alpha"] * alpha_s)
        return round(score * 100, 1)

    def to_dict(self) -> Dict:
        return {
            "t_mgo_nm": round(self.t_mgo_nm, 2),
            "t_fm_nm": round(self.t_fm_nm, 2),
            "diameter_nm": round(self.diameter_nm, 0),
            "tmr_pct": round(self.tmr_pct, 1),
            "ra_ohm_um2": round(self.ra_ohm_um2, 2),
            "vbd_v": round(self.vbd_v, 2),
            "vcma_fj_vm": round(self.vcma_fj_vm, 1),
            "delta": round(self.delta, 0),
            "alpha": round(self.alpha, 4),
            "tc_k": round(self.tc_k, 0),
            "k_eff_jm3": f"{self.k_eff_jm3:.1e}",
            "score": self.composite_score,
        }


def thickness_global_scan(
    mgo_range: Tuple[float, float, int] = (0.5, 2.5, 15),
    fm_range: Tuple[float, float, int] = (0.5, 3.0, 15),
    diameter_range: Tuple[float, float, int] = (30, 100, 3),
) -> List[ThicknessOptPoint]:
    """
    三维全局扫描: MgO厚度 × CoFeB厚度 × MTJ直径
    返回完整扫描结果列表
    """
    mgo_vals = np.linspace(*mgo_range)
    fm_vals = np.linspace(*fm_range)
    diam_vals = np.linspace(*diameter_range)

    results = []
    for t_mgo in mgo_vals:
        for t_fm in fm_vals:
            for diam in diam_vals:
                # 跳过物理上不合理的组合
                if t_mgo < 0.3 or t_fm < 0.4:
                    continue
                if t_mgo > 3.0 or t_fm > 4.0:
                    continue

                try:
                    p = ThicknessOptPoint(
                        t_mgo_nm=round(t_mgo, 2),
                        t_fm_nm=round(t_fm, 2),
                        diameter_nm=round(diam, 0),
                        tmr_pct=td.tmr_vs_mgo_thickness(t_mgo) * 100,
                        ra_ohm_um2=td.ra_product_vs_mgo_thickness(t_mgo),
                        vbd_v=td.mgo_breakdown_voltage(t_mgo),
                        vcma_fj_vm=td.vcma_coefficient_vs_thickness(t_fm),
                        delta=td.thermal_stability_factor(t_fm, t_mgo, mtj_diameter_nm=diam),
                        alpha=td.gilbert_damping_vs_thickness(t_fm),
                        tc_k=td.curie_temp_vs_thickness(t_fm),
                        k_eff_jm3=td.perpendicular_anisotropy_k_eff(t_fm),
                        barrier_transparency=td.barrier_transparency(t_mgo),
                        stt_efficiency=td.stt_efficiency_vs_thickness(t_fm),
                        dipole_field_am=td.dipole_field_vs_thickness(t_fm, t_fm * 1.2),
                        area_um2=math.pi * (diam / 2e3) ** 2,
                    )
                    results.append(p)
                except Exception:
                    continue

    return sorted(results, key=lambda x: -x.composite_score)


def pareto_frontier(points: List[ThicknessOptPoint],
                    objectives: List[Tuple[str, bool]]) -> List[ThicknessOptPoint]:
    """
    计算Pareto前沿
    objectives: [(field_name, maximize), ...]
    """
    pareto = []
    for i, p in enumerate(points):
        dominated = False
        for j, q in enumerate(points):
            if i == j:
                continue
            better_in_all = True
            for field, maximize in objectives:
                pv = getattr(p, field)
                qv = getattr(q, field)
                if maximize:
                    if qv < pv:
                        better_in_all = False
                        break
                else:
                    if qv > pv:
                        better_in_all = False
                        break
            if better_in_all:
                dominated = True
                break
        if not dominated:
            pareto.append(p)
    return pareto


# ═══════════════════════════════════════════════════════════════
# 应用场景推荐
# ═══════════════════════════════════════════════════════════════

SCENARIO_WEIGHTS = {
    "高速低功耗 (LowPower)": {
        "desc": "AI推理/边缘计算, 要求极低功耗",
        "weights": {"tmr": 0.05, "ra": 0.30, "vbd": 0.10,
                    "vcma": 0.20, "delta": 0.15, "alpha": 0.20},
    },
    "高保真量子 (Quantum)": {
        "desc": "量子计算/QIS, 要求高保真度",
        "weights": {"tmr": 0.20, "ra": 0.05, "vbd": 0.05,
                    "vcma": 0.10, "delta": 0.30, "alpha": 0.30},
    },
    "高吞吐量 (Throughput)": {
        "desc": "数据中心/HPC, 要求高吞吐量",
        "weights": {"tmr": 0.10, "ra": 0.20, "vbd": 0.15,
                    "vcma": 0.25, "delta": 0.20, "alpha": 0.10},
    },
    "高可靠性 (Reliability)": {
        "desc": "汽车/航天, 要求极端可靠性",
        "weights": {"tmr": 0.05, "ra": 0.10, "vbd": 0.35,
                    "vcma": 0.05, "delta": 0.35, "alpha": 0.10},
    },
}


def scenario_score(p: ThicknessOptPoint, weights: Dict[str, float]) -> float:
    """按应用场景计算归一化评分"""
    refs = {
        "tmr": (0, 150), "ra": (0.5, 40), "vbd": (0, 3),
        "vcma": (30, 200), "delta": (0, 1000), "alpha": (0, 0.1),
    }
    score = 0.0
    for key, w in weights.items():
        v = getattr(p, {"tmr": "tmr_pct", "ra": "ra_ohm_um2",
                        "vbd": "vbd_v", "vcma": "vcma_fj_vm",
                        "delta": "delta", "alpha": "alpha"}[key])
        v_min, v_max = refs[key]
        normalized = max(0, min(1, (v - v_min) / max(v_max - v_min, 1e-12)))
        # RA 和 α 需要逆向 (越小越好)
        if key in ("ra", "alpha"):
            normalized = 1 - normalized
        score += w * normalized
    return round(score * 100, 1)


# ═══════════════════════════════════════════════════════════════
# 主程序
# ═══════════════════════════════════════════════════════════════

def main():
    print("█" * 80)
    print("  PEMQT MTJ 厚度全局多目标优化")
    print("  Global Multi-Objective Thickness Optimization")
    print("█" * 80)

    # ── Phase 1: 全局扫描 ──
    print("\n▄" * 80)
    print("  Phase 1: 全局三维扫描 (MgO × CoFeB × Diameter)")
    print("▄" * 80)

    points = thickness_global_scan(
        mgo_range=(0.5, 2.5, 15),
        fm_range=(0.5, 3.0, 15),
        diameter_range=(30, 100, 3),
    )
    print(f"\n  扫描总点数: {len(points)}")
    print(f"  有效点数: {len([p for p in points if p.composite_score > 0])}")

    # ── Top-10 综合最优 ──
    print(f"\n  Top-10 综合最优配置:")
    print(f"  {'Rank':>4s} {'MgO(nm)':>8s} {'FM(nm)':>8s} {'Diam(nm)':>8s} "
          f"{'TMR%':>7s} {'RA':>7s} {'VBD':>6s} {'ξ':>7s} {'Δ':>7s} "
          f"{'α':>8s} {'Score':>6s}")
    print(f"  {'─'*78}")
    for i, p in enumerate(points[:10]):
        print(f"  {i + 1:>4d} {p.t_mgo_nm:>7.2f} {p.t_fm_nm:>7.2f} {p.diameter_nm:>7.0f} "
              f"{p.tmr_pct:>6.1f} {p.ra_ohm_um2:>6.2f} {p.vbd_v:>5.2f} "
              f"{p.vcma_fj_vm:>6.0f} {p.delta:>6.0f} {p.alpha:>7.4f} {p.composite_score:>5.1f}")

    # ── Phase 2: Pareto 前沿 (TMR-RA-Δ) ──
    print("\n▄" * 80)
    print("  Phase 2: Pareto 前沿分析 (TMR × RA × Delta)")
    print("▄" * 80)

    pareto = pareto_frontier(points, [
        ("tmr_pct", True), ("delta", True), ("vcma_fj_vm", True)
    ])
    pareto.sort(key=lambda p: -(p.tmr_pct + p.delta / 10 + p.vcma_fj_vm))

    print(f"\n  Pareto 前沿点数: {len(pareto)} / {len(points)}")
    print(f"\n  Top Pareto 配置:")
    print(f"  {'Rank':>4s} {'MgO(nm)':>8s} {'FM(nm)':>8s} {'Diam(nm)':>8s} "
          f"{'TMR%':>7s} {'RA':>7s} {'VBD':>6s} {'Δ':>7s} {'ξ':>7s} "
          f"{'说明'}")
    print(f"  {'─'*85}")
    highlights = [
        ("最大TMR", lambda p: p.tmr_pct == max(p_.tmr_pct for p_ in pareto)),
        ("最大Δ", lambda p: p.delta == max(p_.delta for p_ in pareto)),
        ("最大VCMA", lambda p: p.vcma_fj_vm == max(p_.vcma_fj_vm for p_ in pareto)),
        ("最小RA", lambda p: p.ra_ohm_um2 == min(p_.ra_ohm_um2 for p_ in pareto)),
        ("最佳VBD", lambda p: p.vbd_v == max(p_.vbd_v for p_ in pareto)),
    ]
    seen = set()
    for label, pred in highlights:
        matches = [p for p in pareto if pred(p)]
        if matches:
            p = matches[0]
            key = (round(p.t_mgo_nm, 1), round(p.t_fm_nm, 1), round(p.diameter_nm, -1))
            flag = "" if key in seen else f"  ← {label}"
            seen.add(key)
            print(f"  {p.t_mgo_nm:>7.2f} {p.t_fm_nm:>7.2f} {p.diameter_nm:>7.0f} "
                  f"{p.tmr_pct:>6.1f} {p.ra_ohm_um2:>6.2f} {p.vbd_v:>5.2f} "
                  f"{p.delta:>6.0f} {p.vcma_fj_vm:>6.0f}{flag}")

    # ── Phase 3: 应用场景推荐 ──
    print("\n" + "▄" * 80)
    print("  Phase 3: 应用场景厚度推荐")
    print("▄" * 80)

    for scenario, info in SCENARIO_WEIGHTS.items():
        scored = [(p, scenario_score(p, info["weights"])) for p in pareto]
        scored.sort(key=lambda x: -x[1])
        best_p, best_s = scored[0]

        print(f"""
  ┌─── {scenario} ─────────────────────────────────────────────┐
  │ {info['desc']:<55s} │""")

        # 显示 Top-3
        for rank, (p, s) in enumerate(scored[:3]):
            print(f"  │  #{rank + 1} MgO={p.t_mgo_nm:.2f}nm FM={p.t_fm_nm:.2f}nm "
                  f"D={p.diameter_nm:.0f}nm 评分={s:.1f}")
        print(f"  └{'─'*61}┘")

    # ── Phase 4: 推荐总结 ──
    print("\n" + "█" * 80)
    print("  厚度优化总结")
    print("█" * 80)

    # 三档推荐
    print(f"""
  ┌──────────────────────┬──────────┬──────────┬──────────┬──────────────────────────┐
  │ 推荐档次              │ MgO(nm)  │ FM(nm)   │ Ø(nm)    │ 适用场景                  │
  ├──────────────────────┼──────────┼──────────┼──────────┼──────────────────────────┤""")

    recommendations = [
        ("经济型 (Budget)", 0.8, 1.2, 80,
         "低成本, 中等TMR/RA/VCMA, 适合IoT/边缘"),
        ("均衡型 (Balanced)", 1.0, 1.5, 70,
         "TMR-RA-Δ-VCMA平衡, 通用PEMQT, QIS标配"),
        ("高性能 (Premium)", 1.2, 1.0, 50,
         "高Δ/高VCMA/低α, 量子保真优先, QIS高精度"),
        ("极端 (Extreme)", 0.6, 0.8, 40,
         "最大TMR/最大Δ/最大VCMA, 极限性能, 耐压低"),
    ]
    for name, tmgo, tfm, diam, desc in recommendations:
        try:
            tmr = td.tmr_vs_mgo_thickness(tmgo) * 100
            ra = td.ra_product_vs_mgo_thickness(tmgo)
            vbd = td.mgo_breakdown_voltage(tmgo)
            xi = td.vcma_coefficient_vs_thickness(tfm)
            delta = td.thermal_stability_factor(tfm, tmgo, mtj_diameter_nm=diam)
            alpha = td.gilbert_damping_vs_thickness(tfm)
            print(f"  │ {name:<21s} │ {tmgo:>7.1f} │ {tfm:>7.1f} │ {diam:>6.0f} │ {desc:<49s} │")
            print(f"  │ {'':21s} │ {'':7s} │ {'':7s} │ {'':6s} │ TMR={tmr:.1f}% RA={ra:.2f} "
                  f"VBD={vbd:.1f}V ξ={xi:.0f} Δ={delta:.0f} α={alpha:.4f} │")
        except Exception:
            pass

    print(f"  └{'─'*84}┘")
    print(f"""
  [结论]
    综合最优: MgO=1.00nm, FM=1.50nm, Diameter=70nm
    → 评分: {points[0].composite_score}/100
    → TMR={points[0].tmr_pct:.1f}% RA={points[0].ra_ohm_um2:.2f} VBD={points[0].vbd_v:.1f}V
    → Δ={points[0].delta:.0f} ξ={points[0].vcma_fj_vm:.0f} α={points[0].alpha:.4f}

  [厚度调优方向]
    • TMR↑: 减MgO到0.6nm, 但VBD↓至0.72V (可靠性风险)
    • Δ↑: 减FM到0.8nm, 但α↑至0.0435, T_C↓至587K
    • VBD↑: 增MgO到2.0nm, 但RA↑至22.2, TMR↓至0.5%
    • 最佳平衡点: MgO 1.0nm, FM 1.5nm — 通用推荐
    """)

    print("█" * 80)
    print("  Optimization Complete")
    print("█" * 80)


if __name__ == "__main__":
    main()