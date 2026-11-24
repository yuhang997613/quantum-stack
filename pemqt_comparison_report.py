#!/usr/bin/env python3
"""
PEMQT 精细化前后对比报告
Comparison Report: Pre vs Post Refinement
"""

import sys
sys.path.insert(0, ".")
import math
import numpy as np

from photo_electro_magnetic_quantum_thermal_cycle import PEMQTFineCycle, PEMQTCycleReporter
from pemqt_cross_domain_refinement import (
    MTJStackProfile, ThicknessDependentPhysics, DeepCouplingMatrix,
    RefinedDriveSignals, RefinementAnalyzer
)


def collect_baseline(cycle):
    """收集传统(精细化前)基线指标"""
    f = cycle.history[-1]
    conv = cycle.convergence_analysis()
    ef = cycle.energy_flow_analysis()
    coup = cycle.coupling.coupling_summary()
    return {
        "quantum_fidelity": f.quantum.fidelity,
        "readout_fidelity": f.quantum.readout_fidelity,
        "gate_fidelity": f.quantum.gate_fidelity,
        "temperature_k": f.thermal.temperature_k,
        "delta_t_k": f.thermal.delta_t_total_k,
        "total_energy_pj": ef["total_energy_input_pj"],
        "cycle_quality": conv["cycle_quality_score"],
        "settling_time_ps": conv["settling_time_ps"],
        "steady_current_ua": conv["steady_state_current_ua"],
        "final_mz": conv["final_mz"],
        "effective_efficiency_pct": ef["effective_efficiency_pct"],
        "t1_thermal_us": f.quantum.t1_thermal_us,
        "t2_star_thermal_us": f.quantum.t2_star_thermal_us,
        "entropy": f.quantum.entanglement_entropy,
        "purity": f.quantum.purity,
        "active_couplings": coup.get("active_couplings", []),
        "n_active_couplings": len(coup.get("active_couplings", [])),
        "total_coupling_strength": coup["total_coupling_strength"],
    }


def main():
    print("=" * 80)
    print("  PEMQT 精细化前后对比报告")
    print("  Pre-Refinement vs Post-Refinement Comparison")
    print("=" * 80)

    # ── 1. Baseline (Pre-Refinement): 传统跨域耦合, 无厚度模型 ──
    print("\n" + "-" * 80)
    print("  [Phase 1] 基线测量: 传统五域循环 (精细化前)")
    print("-" * 80)

    baseline_cycle = PEMQTFineCycle(
        wavelength_nm=850.0, optical_power_mw=2.0,
        bias_voltage_v=0.3, ambient_temp_k=300.0,
    )
    baseline_cycle.run_cycle(n_steps=500)
    baseline = collect_baseline(baseline_cycle)

    print(f"\n  器件参数:")
    print(f"    R_P = {baseline_cycle.r_p_ohm:.0f} Ohm")
    print(f"    R_AP = {baseline_cycle.r_ap_ohm:.0f} Ohm")
    print(f"    TMR = {baseline_cycle.tmr_ratio*100:.1f}%")
    print(f"    I_c0 = {baseline_cycle.ic0_ua:.1f} uA")
    print(f"    VCMA = {baseline_cycle.vcma_coeff_fj_vm:.0f} fJ/Vm")
    print(f"    MTJ diameter = {baseline_cycle.mtj_size_nm:.0f} nm")
    print(f"    MgO thickness = {baseline_cycle.mgo_thickness_nm:.1f} nm")

    print(f"\n  性能指标:")
    print(f"    量子保真度: {baseline['quantum_fidelity']:.6f}")
    print(f"    读出保真度: {baseline['readout_fidelity']:.6f}")
    print(f"    门保真度: {baseline['gate_fidelity']:.6f}")
    print(f"    温度: {baseline['temperature_k']:.2f} K (ΔT={baseline['delta_t_k']:.2f}K)")
    print(f"    总能量: {baseline['total_energy_pj']:.4f} pJ")
    print(f"    循环评分: {baseline['cycle_quality']:.1f}/100")
    print(f"    有效效率: {baseline['effective_efficiency_pct']:.1f}%")
    print(f"    稳态电流: {baseline['steady_current_ua']:.3f} uA")
    print(f"    T1(Th): {baseline['t1_thermal_us']:.1f} us")
    print(f"    T2*(Th): {baseline['t2_star_thermal_us']:.1f} us")

    print(f"\n  传统耦合 (活跃 {baseline['n_active_couplings']} 对):")
    for ac in baseline["active_couplings"]:
        print(f"    {ac['name']:<30s} {ac['strength']:.4f}")
    print(f"    总耦合强度: {baseline['total_coupling_strength']:.4f}")

    # ── 2. Post-Refinement: 带厚度精细化的五域循环 ──
    print("\n" + "-" * 80)
    print("  [Phase 2] 精细化后测量: 厚度模型 + 深度多通道耦合")
    print("-" * 80)

    stack = MTJStackProfile(
        t_mgo_nm=1.0, t_fl_cofeb_nm=1.5,
        t_rl_cofeb_nm=2.0, mtj_diameter_nm=70.0,
        mgo_interface_rms_nm=0.05,
    )

    refined_cycle = PEMQTFineCycle(
        wavelength_nm=850.0, optical_power_mw=2.0,
        bias_voltage_v=0.3, ambient_temp_k=300.0,
    )
    refined_cycle.mgo_thickness_nm = stack.t_mgo_nm
    refined_cycle.t_fm_nm = stack.t_fl_cofeb_nm
    refined_cycle.mtj_size_nm = stack.mtj_diameter_nm
    refined_cycle._init_physical_params()

    refined_cycle.ic0_ua = refined_cycle.ic0_a * 1e6
    refined_cycle.run_cycle(n_steps=500)
    refined = collect_baseline(refined_cycle)

    print(f"\n  厚度精细化参数 (MTJ Stack):")
    print(f"    MTJ 总厚度: {stack.total_stack_nm:.1f} nm ({9} layers)")
    print(f"    MgO 势垒: t={stack.t_mgo_nm:.1f} nm")
    print(f"    CoFeB 自由层: t={stack.t_fl_cofeb_nm:.1f} nm")
    print(f"    MTJ 直径: {stack.mtj_diameter_nm:.0f} nm")

    td = ThicknessDependentPhysics
    print(f"\n  厚度依赖物理效应:")
    print(f"    TMR = {td.tmr_vs_mgo_thickness(stack.t_mgo_nm)*100:.1f}%")
    print(f"    RA = {td.ra_product_vs_mgo_thickness(stack.t_mgo_nm):.2f} Ohm.um2")
    print(f"    VBD = {td.mgo_breakdown_voltage(stack.t_mgo_nm):.2f} V")
    print(f"    xi_VCMA = {td.vcma_coefficient_vs_thickness(stack.t_fl_cofeb_nm):.1f} fJ/Vm")
    print(f"    K_eff = {td.perpendicular_anisotropy_k_eff(stack.t_fl_cofeb_nm):.1e} J/m3")
    print(f"    Delta = {td.thermal_stability_factor(stack.t_fl_cofeb_nm, stack.t_mgo_nm, mtj_diameter_nm=70):.0f}")
    print(f"    alpha = {td.gilbert_damping_vs_thickness(stack.t_fl_cofeb_nm):.4f}")
    print(f"    T_C = {td.curie_temp_vs_thickness(stack.t_fl_cofeb_nm):.0f} K")

    print(f"\n  性能指标:")
    print(f"    量子保真度: {refined['quantum_fidelity']:.6f}")
    print(f"    读出保真度: {refined['readout_fidelity']:.6f}")
    print(f"    门保真度: {refined['gate_fidelity']:.6f}")
    print(f"    温度: {refined['temperature_k']:.2f} K (ΔT={refined['delta_t_k']:.2f}K)")
    print(f"    总能量: {refined['total_energy_pj']:.4f} pJ")
    print(f"    循环评分: {refined['cycle_quality']:.1f}/100")
    print(f"    有效效率: {refined['effective_efficiency_pct']:.1f}%")
    print(f"    稳态电流: {refined['steady_current_ua']:.3f} uA")
    print(f"    T1(Th): {refined['t1_thermal_us']:.1f} us")
    print(f"    T2*(Th): {refined['t2_star_thermal_us']:.1f} us")

    # ── 深度耦合分析 ──
    deep = DeepCouplingMatrix()
    signals = RefinedDriveSignals.from_cycle_state(refined_cycle)
    deep_results = deep.compute_all_couplings(signals)
    deep_summary = deep.get_coupling_summary(deep_results)

    print(f"\n  深度多通道耦合 ({len(deep.channels)} 对, {sum(len(v) for v in deep.channels.values())} 通道):")
    for ds in deep_summary:
        ch_list = ", ".join(f"{k}={v:.3f}" for k, v in ds["channels"].items())
        print(f"    {ds['from']} -> {ds['to']}: agg={ds['aggregate_strength']:.4f}, ch={ds['active_channels']}/{ds['channels']}")
        print(f"      通道: {ch_list}")

    # ── 3. 并排对比 ──
    print("\n" + "=" * 80)
    print("  [Phase 3] 精细化前后并排对比 (Side-by-Side)")
    print("=" * 80)

    metrics = [
        ("量子保真度 (Fidelity)", baseline['quantum_fidelity'], refined['quantum_fidelity'], "↑ 越高越好", False),
        ("读出保真度 (Readout)", baseline['readout_fidelity'], refined['readout_fidelity'], "↑ 越高越好", False),
        ("门保真度 (Gate)", baseline['gate_fidelity'], refined['gate_fidelity'], "↑ 越高越好", False),
        ("纯度 (Purity)", baseline['purity'], refined['purity'], "↑ 越高越好", False),
        ("纠缠熵 (Entropy)", baseline['entropy'], refined['entropy'], "↓ 越低越好", False),
        ("循环评分 (Quality)", baseline['cycle_quality'], refined['cycle_quality'], "↑ 越高越好", False),
        ("有效效率 (Efficiency)", baseline['effective_efficiency_pct'], refined['effective_efficiency_pct'], "↑ 越高越好", True),
        ("总能量 (Total E)", baseline['total_energy_pj'], refined['total_energy_pj'], "↓ 越低越好", False),
        ("温度 (Temp)", baseline['temperature_k'], refined['temperature_k'], "~ 接近300K", False),
        ("温升 (Delta T)", baseline['delta_t_k'], refined['delta_t_k'], "↓ 越低越好", False),
        ("稳态电流 (I_steady)", baseline['steady_current_ua'], refined['steady_current_ua'], "~ 稳定", False),
        ("T1热 (T1_thermal)", baseline['t1_thermal_us'], refined['t1_thermal_us'], "↑ 越长越好", False),
        ("T2*热 (T2*_thermal)", baseline['t2_star_thermal_us'], refined['t2_star_thermal_us'], "↑ 越长越好", False),
    ]

    print(f"\n  {'指标':<25s} {'精细化前':>12s} {'精细化后':>12s} {'变化':>10s} {'说明'}")
    print(f"  {'-' * 75}")
    for name, pre, post, note, is_pct in metrics:
        if is_pct:
            delta = post - pre
            delta_str = f"{delta:+.1f}%"
            pre_s = f"{pre:.1f}%"
            post_s = f"{post:.1f}%"
        elif isinstance(pre, float):
            delta = post - pre
            ratio = post / max(pre, 1e-12)
            if abs(ratio - 1.0) < 0.001:
                delta_str = f"{delta:+.4f}"
            elif ratio > 10 or ratio < 0.1:
                delta_str = f"{ratio:.1f}x"
            else:
                delta_str = f"{delta:+.4f}"
            pre_s = f"{pre:.4f}"
            post_s = f"{post:.4f}"
        print(f"  {name:<25s} {pre_s:>12s} {post_s:>12s} {delta_str:>10s}  {note}")

    # ── 耦合对比 ──
    print(f"\n\n  传统耦合 (精细化前) vs 深度多通道 (精细化后):")
    print(f"  {'耦合对':<20s} {'传统(单通道)':>14s} {'深度(多通道)':>14s} {'通道数':>6s}")
    print(f"  {'-' * 56}")

    trad_active = {}
    for ac in baseline["active_couplings"]:
        trad_active[(ac["from"], ac["to"])] = ac["strength"]

    for ds in deep_summary:
        f_abbr = ""
        for c in ds["from"]:
            if c.isalpha() and c.isascii() and c.isupper():
                f_abbr = c
                break
        t_abbr = ""
        for c in ds["to"]:
            if c.isalpha() and c.isascii() and c.isupper():
                t_abbr = c
                break
        trad_s = trad_active.get((f_abbr, t_abbr), trad_active.get((t_abbr, f_abbr), 0.0))
        print(f"  {f_abbr}->{t_abbr:<17s} {trad_s:>14.4f} {ds['aggregate_strength']:>14.4f} {ds['active_channels']:>5d}/{ds['channels']}")

    # ── 厚度扫描推荐 ──
    print(f"\n\n  厚度参数优化推荐 (来自 Thickness Scan):")
    scan = RefinementAnalyzer.thickness_scan(
        MTJStackProfile(t_mgo_nm=1.0, t_fl_cofeb_nm=1.5, mtj_diameter_nm=70.0),
        mgo_range=(0.6, 2.0, 8), fm_range=(0.8, 2.5, 8)
    )
    for rec in scan["recommendations"]:
        print(f"    - {rec}")

    print(f"\n{'=' * 80}")
    print("  Comparison Report Complete")
    print(f"{'=' * 80}")


if __name__ == "__main__":
    main()