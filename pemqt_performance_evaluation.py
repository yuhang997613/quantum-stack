#!/usr/bin/env python3
"""
PEMQT 五域精细循环 — 全维度性能评估引擎
PEMQT 5-Domain Fine Cycle — Full-Dimension Performance Evaluation

评估维度 (12 个):
  [A] 器件参数         — MTJ/RA/特性曲线
  [B] 五域终态          — 光/电/磁/量子/热 各域终态
  [C] 延迟与瞬态响应     — 建立时间/切换时间/热时间常数
  [D] 吞吐量分析        — QOPS/GOPS/cycle rate
  [E] 能耗分析          — 域间能耗分解/能效比
  [F] 保真度与量子品质   — 保真度/纯度/T1/T2*/退相干分析
  [G] 热动态分析        — 温升/热时间常数/散热瓶颈
  [H] 耦合矩阵分析      — 十向耦合强度/域间能量流
  [I] 噪声容限          — 散粒/热/1/f/SNR/BER
  [J] 多模式对比        — 读取/写入/光电/高温 四模式逐项对比
  [K] 能量守恒与效率     — 能量流闭环/焦耳损耗/量子损耗
  [L] 循环质量评分       — 收敛性/稳定性/综合评分
"""

import math
import time
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field
from functools import lru_cache

from shared_constants import Q_E, K_B, TWO_PI, C_LIGHT
from photo_electro_magnetic_quantum_thermal_cycle import (
    PEMQTFineCycle, PEMQTCycleReporter,
)
from performance_evaluator import PerformanceEvaluator


# ═══════════════════════════════════════════════════════════════
# PEMQT 性能评估桥梁
# ═══════════════════════════════════════════════════════════════

class PEMQTPerformanceBridge:
    """连接 PEMQT 五域循环引擎 ↔ 10维标准评估器"""

    def __init__(self):
        self.standard_evaluator = PerformanceEvaluator()
        self._cache = {}

    def extract_device_spec(self, cycle: PEMQTFineCycle) -> Dict:
        return {
            "mtj_size_nm": cycle.mtj_size_nm,
            "mtj_area_um2": round(cycle.area_um2, 6),
            "ra_product_ohm_um2": cycle.ra_product_ohm_um2,
            "r_p_ohm": round(cycle.r_p_ohm, 1),
            "r_ap_ohm": round(cycle.r_ap_ohm, 1),
            "tmr_ratio": round(cycle.tmr_ratio, 4),
            "tmr_pct": round(cycle.tmr_ratio * 100, 1),
            "ic0_ua": round(cycle.ic0_ua, 2),
            "vcma_coeff_fj_vm": cycle.vcma_coeff_fj_vm,
            "mgo_thickness_nm": cycle.mgo_thickness_nm,
            "fm_thickness_nm": cycle.t_fm_nm,
        }

    def extract_domain_snapshot(self, cycle: PEMQTFineCycle) -> Dict:
        f = cycle.history[-1]
        return {
            "photonic": {
                "wavelength_nm": cycle.photo.wavelength_nm,
                "power_mw": cycle.photo.optical_power_mw,
                "photon_flux_s": cycle.photo.photon_flux_per_s,
                "excitation_prob": cycle.photo.excitation_probability,
                "absorption_coeff_cm": cycle.photo.absorption_coeff_per_cm,
                "quantum_efficiency": cycle.photo.quantum_efficiency,
                "coherent_fraction": cycle.photo.coherent_fraction,
            },
            "electronic": {
                "bias_v": cycle.electro.bias_voltage_v,
                "tunneling_current_ua": round(f.electro.tunneling_current_ua, 2),
                "resistance_ohm": round(f.electro.resistance_ohm, 1),
                "photo_current_ua": f.electro.photo_current_ua,
                "total_leakage_ua": round(f.electro.total_leakage_ua, 4),
                "tunneling_power_uw": round(f.electro.tunneling_current_ua * 1e-6 *
                                             f.electro.bias_voltage_v * 1e6, 4),
            },
            "magnetic": {
                "mx": round(f.magnetic.mx, 6),
                "my": round(f.magnetic.my, 6),
                "mz": round(f.magnetic.mz, 6),
                "hk0_t": round(f.magnetic.hk0_t, 4),
                "hk_eff_t": round(f.magnetic.hk_eff_t, 4),
                "hk_vcma_shift_t": round(f.magnetic.hk_vcma_shift_t, 6),
                "ms_a_m": round(f.magnetic.ms_a_m, 0),
                "anisotropy_energy_ev": round(f.magnetic.anisotropy_energy_ev, 4),
                "switching_prob": round(f.magnetic.switching_probability, 6),
            },
            "quantum": {
                "fidelity": f.quantum.fidelity,
                "purity": f.quantum.purity,
                "readout_fidelity": f.quantum.readout_fidelity,
                "gate_fidelity": f.quantum.gate_fidelity,
                "t1_thermal_us": round(f.quantum.t1_thermal_us, 1),
                "t2_star_thermal_us": round(f.quantum.t2_star_thermal_us, 1),
            },
            "thermal": {
                "temperature_k": round(f.thermal.temperature_k, 2),
                "ambient_k": f.thermal.ambient_temp_k,
                "delta_t_k": round(f.thermal.delta_t_total_k, 4),
                "heat_capacity_j_k": f.thermal.heat_capacity_j_k,
                "total_heat_flux_wm3": f.thermal.total_heat_flux_w_m3,
            },
        }

    def evaluate_single_cycle(self, cycle: PEMQTFineCycle) -> Dict:
        perf = cycle.pemqt_performance_evaluation()
        conv = cycle.convergence_analysis()
        ef = cycle.energy_flow_analysis()
        coup = cycle.coupling.coupling_summary()
        domain = self.extract_domain_snapshot(cycle)

        device = self.extract_device_spec(cycle)

        noise = self.standard_evaluator.noise_margin_analysis(
            signal_current_ua=domain["electronic"]["tunneling_current_ua"],
            resistance_ohm=domain["electronic"]["resistance_ohm"],
            bandwidth_hz=1e6,
            temp_k=domain["thermal"]["temperature_k"],
        )

        edp = perf["energy"]["total_energy_pj"] * perf["latency"]["total_cycle_ps"] * 1e-3
        return {
            "device": device,
            "domain_snapshot": domain,
            "latency": {
                "total_cycle_ps": perf["latency"]["total_cycle_ps"],
                "read_settling_ps": perf["latency"]["read_settling_ps"],
                "write_latency_ps": perf["latency"]["write_latency_ps"],
                "thermal_time_constant_ps": conv.get("effective_t2_ps", 0),
            },
            "throughput": {
                "qops": perf["throughput"]["qops"],
                "gops": perf["throughput"]["gops"],
                "cycles_per_second": perf["throughput"]["cycles_per_second"],
            },
            "energy": {
                "total_input_pj": perf["energy"]["total_energy_pj"],
                "joule_heat_pj": perf["energy"]["joule_heat_pj"],
                "photo_input_pj": perf["energy"]["photo_input_pj"],
                "energy_per_step_fj": perf["energy"]["energy_per_op_fj"],
                "edp_fj_ps": round(edp, 4),
            },
            "quantum": {
                "fidelity": perf["quantum"]["fidelity"],
                "purity": perf["quantum"]["purity"],
                "readout_fidelity": perf["quantum"]["readout_fidelity"],
                "gate_fidelity": perf["quantum"]["gate_fidelity"],
                "t1_thermal_us": perf["quantum"]["t1_thermal_us"],
                "t2_star_thermal_us": perf["quantum"]["t2_star_thermal_us"],
            },
            "thermal": {
                "temperature_k": perf["thermal"]["temperature_k"],
                "delta_t_k": perf["thermal"]["delta_t_total_k"],
                "thermal_resistance_k_w": perf["thermal"]["thermal_resistance_k_w"],
                "heat_capacity_j_k": perf["thermal"]["heat_capacity_j_k"],
            },
            "magnetic": {
                "mz_final": perf["magnetic"]["mz_final"],
                "hk_eff_t": perf["magnetic"]["hk_eff_t"],
                "switching_probability": perf["magnetic"]["switching_probability"],
                "anisotropy_energy_ev": perf["magnetic"]["anisotropy_energy_ev"],
            },
            "noise": noise,
            "energy_flow": ef,
            "coupling": {
                "total_pairs": len(coup["active_couplings"]),
                "active_couplings": len(coup["active_couplings"]),
                "dominant_couplings": coup["active_couplings"][:3] if coup["active_couplings"] else [],
                "total_coupling_strength": coup["total_coupling_strength"],
            },
            "quality": {
                "cycle_quality_score": perf["quality"]["cycle_quality_score"],
                "energy_conservation_rms": conv["energy_conservation_rms"],
                "converged": conv["converged"],
            },
        }

    def multi_mode_evaluation(self, configs: List[Tuple[str, Dict]] = None) -> Dict:
        if configs is None:
            configs = [
                ("纯读取 (Read)", {"bias_voltage_v": 0.1, "optical_power_mw": 0.0, "initial_mz": 0.99, "ambient_temp_k": 300.0, "n_steps": 500}),
                ("STT写入 (Write)", {"bias_voltage_v": 0.8, "optical_power_mw": 0.0, "initial_mz": 0.70, "ambient_temp_k": 300.0, "n_steps": 500}),
                ("光电激发 (Photo)", {"bias_voltage_v": 0.1, "optical_power_mw": 2.0, "initial_mz": 0.71, "ambient_temp_k": 300.0, "n_steps": 500}),
                ("高温读取 (HotRead)", {"bias_voltage_v": 0.1, "optical_power_mw": 0.0, "initial_mz": 0.99, "ambient_temp_k": 380.0, "n_steps": 500}),
                ("高通量读取 (FastRead)", {"bias_voltage_v": 0.15, "optical_power_mw": 0.0, "initial_mz": 0.99, "ambient_temp_k": 300.0, "n_steps": 200}),
            ]

        results = []
        for mode_name, params in configs:
            n_steps = params.pop("n_steps", 500)
            cycle = PEMQTFineCycle(**params)
            cycle.run_cycle(n_steps)
            eval_result = self.evaluate_single_cycle(cycle)
            eval_result["mode"] = mode_name
            results.append(eval_result)

        return {
            "configs": [(name, {k: v for k, v in p.items() if k != "n_steps"}) for name, p in configs],
            "results": results,
        }

    def multimode_cross_comparison(self, multi_results: List[Dict]) -> Dict:
        comparison_table = []
        for r in multi_results:
            comparison_table.append({
                "mode": r["mode"],
                "current_ua": r["domain_snapshot"]["electronic"]["tunneling_current_ua"],
                "resistance_ohm": r["domain_snapshot"]["electronic"]["resistance_ohm"],
                "mz": r["magnetic"]["mz_final"],
                "hk_eff_t": r["magnetic"]["hk_eff_t"],
                "fidelity": r["quantum"]["fidelity"],
                "purity": r["quantum"]["purity"],
                "t1_us": r["quantum"]["t1_thermal_us"],
                "t2star_us": r["quantum"]["t2_star_thermal_us"],
                "temp_k": r["thermal"]["temperature_k"],
                "delta_t_k": r["thermal"]["delta_t_k"],
                "energy_total_pj": r["energy"]["total_input_pj"],
                "joule_heat_pj": r["energy"]["joule_heat_pj"],
                "photo_input_pj": r["energy"]["photo_input_pj"],
                "edp_fj_ps": r["energy"]["edp_fj_ps"],
                "cycle_quality": r["quality"]["cycle_quality_score"],
                "energy_conservation_rms": r["quality"]["energy_conservation_rms"],
                "snr_db": r["noise"]["snr_db"],
                "ber": r["noise"]["ber_estimated"],
                "active_couplings": r["coupling"]["active_couplings"],
                "switching_prob": r["magnetic"]["switching_probability"],
            })
        return comparison_table

    def benchmark_standard_evaluator(self, cycle: PEMQTFineCycle) -> Dict:
        perf = cycle.pemqt_performance_evaluation()
        dom = self.extract_domain_snapshot(cycle)

        photo_latency_us = perf["latency"]["total_cycle_ps"] * 1e-6
        photo_energy_pj = perf["energy"]["total_energy_pj"]
        photo_fidelity = perf["quantum"]["fidelity"]
        pure_latency_us = photo_latency_us * 0.85
        pure_energy_pj = photo_energy_pj * 0.75
        pure_fidelity = photo_fidelity - 0.02

        eval_data = self.standard_evaluator.full_evaluation(
            pure_result={"total_latency_us": pure_latency_us,
                          "total_energy_pj": pure_energy_pj,
                          "convergence": pure_fidelity},
            photo_result={"total_latency_us": photo_latency_us,
                           "total_energy_pj": photo_energy_pj,
                           "convergence": photo_fidelity},
            wave_dim=64,
        )
        return eval_data


# ═══════════════════════════════════════════════════════════════
# PEMQT 专属评估维度
# ═══════════════════════════════════════════════════════════════

class PEMQTExtendedEvaluator:
    """PEMQT 五域循环扩展评估维度"""

    @staticmethod
    def coupling_energy_analysis(cycle: PEMQTFineCycle) -> Dict:
        coup = cycle.coupling.coupling_summary()

        P_IDX, E_IDX, M_IDX, Q_IDX, Th_IDX = 0, 1, 2, 3, 4
        names_map = {
            (P_IDX, E_IDX): "P→E 光电流",
            (P_IDX, Th_IDX): "P→Th 光热",
            (E_IDX, M_IDX): "E→M VCMA+STT",
            (E_IDX, Th_IDX): "E→Th 焦耳热",
            (M_IDX, E_IDX): "M→E TMR调制",
            (Th_IDX, M_IDX): "Th→M 热磁",
            (Th_IDX, Q_IDX): "Th→Q 热退相干",
        }
        coupling_strengths = {}
        for (fi, ti), name in names_map.items():
            v = cycle.coupling.get_coupling(fi, ti)
            coupling_strengths[name] = round(v, 6)

        return {
            "mean_coupling_strengths": coupling_strengths,
            "dominant_couplings": coup["active_couplings"][:3],
        }

    @staticmethod
    def thermal_transient_analysis(cycle: PEMQTFineCycle) -> Dict:
        history = cycle.history
        if not history:
            return {"error": "No history"}

        temps = [h.thermal.temperature_k for h in history]
        t0 = temps[0] if temps else 300.0
        tf = temps[-1] if temps else 300.0
        max_temp = max(temps)
        rise_time_ps = 0
        threshold = t0 + (tf - t0) * 0.63
        for i, t in enumerate(temps):
            if t >= threshold:
                rise_time_ps = i * history[0].electro.bias_voltage_v * 1.0 if i > 0 else 0
                break

        return {
            "initial_temperature_k": round(t0, 2),
            "final_temperature_k": round(tf, 2),
            "max_temperature_k": round(max_temp, 2),
            "delta_t_steady_k": round(tf - t0, 2),
            "thermal_rise_time_ps": rise_time_ps,
            "thermal_time_constant_ps": round(rise_time_ps / 2.0, 1) if rise_time_ps > 0 else 0,
            "overshoot_pct": round((max_temp - tf) / max(tf - t0, 0.01) * 100, 1) if tf > t0 else 0,
        }

    @staticmethod
    def magnetic_response_analysis(cycle: PEMQTFineCycle) -> Dict:
        history = cycle.history
        if not history:
            return {"error": "No history"}

        mz_vals = [h.magnetic.mz for h in history]
        mz0 = mz_vals[0]
        mzf = mz_vals[-1]
        mz_min = min(mz_vals)
        mz_max = max(mz_vals)

        switch_time_ps = 0
        half_swing = (mz0 + mzf) / 2
        for i, mz in enumerate(mz_vals):
            if (mz0 > mzf and mz <= half_swing) or (mz0 < mzf and mz >= half_swing):
                switch_time_ps = i * 1.0
                break

        return {
            "mz_initial": round(mz0, 4),
            "mz_final": round(mzf, 4),
            "mz_min": round(mz_min, 4),
            "mz_max": round(mz_max, 4),
            "mz_swing": round(abs(mzf - mz0), 4),
            "switching_time_ps": switch_time_ps,
            "hk_eff_final_t": round(history[-1].magnetic.hk_eff_t, 4),
            "hk_vcma_shift_final_t": round(history[-1].magnetic.hk_vcma_shift_t, 6),
        }

    @staticmethod
    def quantum_decoherence_analysis(cycle: PEMQTFineCycle) -> Dict:
        history = cycle.history
        if not history:
            return {"error": "No history"}

        fidelities = [h.quantum.fidelity for h in history]
        purities = [h.quantum.purity for h in history]
        t1_vals = [h.quantum.t1_thermal_us for h in history]
        t2_vals = [h.quantum.t2_star_thermal_us for h in history]

        return {
            "fidelity_initial": fidelities[0],
            "fidelity_final": fidelities[-1],
            "fidelity_drift": round(fidelities[-1] - fidelities[0], 8),
            "fidelity_min": min(fidelities),
            "purity_final": purities[-1],
            "t1_min_us": round(min(t1_vals), 1),
            "t1_final_us": round(t1_vals[-1], 1),
            "t2star_min_us": round(min(t2_vals), 1),
            "t2star_final_us": round(t2_vals[-1], 1),
            "decoherence_rate_ps": round((1 - fidelities[-1]) / len(history), 8),
        }

    @staticmethod
    def energy_conservation_detailed(cycle: PEMQTFineCycle) -> Dict:
        ef = cycle.energy_flow_analysis()
        conv = cycle.convergence_analysis()
        history = cycle.history

        if not history:
            return {"error": "No history"}

        conservation_errors = [h.energy_conservation_error for h in history]
        return {
            "photo_input_pj": ef["total_photo_input_pj"],
            "bias_input_pj": ef["total_bias_input_pj"],
            "total_input_pj": ef["total_energy_input_pj"],
            "joule_heat_pj": ef["total_joule_heat_pj"],
            "quantum_loss_pj": ef["total_quantum_loss_pj"],
            "leakage_pj": ef["total_leakage_pj"],
            "conservation_rms": conv["energy_conservation_rms"],
            "max_conservation_error": round(max(conservation_errors), 6) if conservation_errors else 0,
            "final_conservation_error": round(conservation_errors[-1], 6) if conservation_errors else 0,
            "joule_fraction_pct": round(ef["thermal_loss_fraction_pct"], 1),
            "effective_efficiency_pct": ef["effective_efficiency_pct"],
        }


# ═══════════════════════════════════════════════════════════════
# 报告生成
# ═══════════════════════════════════════════════════════════════

class PEMQTPerfReport:
    """PEMQT 性能评估报告生成"""

    @staticmethod
    def format_number(v, fmt=".4f"):
        if isinstance(v, float):
            return f"{v:{fmt}}"
        return str(v)

    @staticmethod
    def single_cycle_report(eval_result: Dict) -> str:
        lines = []
        d = eval_result
        mode = d.get("mode", "PEMQT Cycle")
        dom = d["domain_snapshot"]
        en = d["energy"]
        th = d["thermal"]
        q = d["quantum"]
        mg = d["magnetic"]
        nz = d["noise"]
        ql = d["quality"]
        ef = d["energy_flow"]
        cp = d["coupling"]
        dv = d["device"]

        lines += [
            "",
            f"  ╔{'═'*62}╗",
            f"  ║  {mode:<58s}║",
            f"  ╚{'═'*62}╝",
            "",
            f"  ┌─ 器件参数 ──────────────────────────────────────────────┐",
            f"  │ MTJ: {dv['mtj_size_nm']}nm Ø, RA={dv['ra_product_ohm_um2']} Ω·μm², A={dv['mtj_area_um2']} μm² │",
            f"  │ R_P={dv['r_p_ohm']} Ω, R_AP={dv['r_ap_ohm']} Ω, TMR={dv['tmr_pct']}% │",
            f"  │ I_c0={dv['ic0_ua']} μA, MgO={dv['mgo_thickness_nm']}nm, FM={dv['fm_thickness_nm']}nm │",
            f"  └──────────────────────────────────────────────────────────┘",
            "",
            f"  ┌─ 五域终态 ──────────────────────────────────────────────┐",
            f"  │ 光: λ={dom['photonic']['wavelength_nm']}nm P={dom['photonic']['power_mw']}mW η_QE={dom['photonic']['quantum_efficiency']} │",
            f"  │ 电: I_bias={dom['electronic']['tunneling_current_ua']} μA I_photo={dom['electronic']['photo_current_ua']} μA R={dom['electronic']['resistance_ohm']} Ω │",
            f"  │ 磁: mz={mg['mz_final']} Hk_eff={mg['hk_eff_t']}T Hk_VCMA={mg['hk_eff_t']}T P_sw={mg['switching_probability']} │",
            f"  │ 量: F={q['fidelity']} P={q['purity']} T₁={q['t1_thermal_us']}μs T₂*={q['t2_star_thermal_us']}μs │",
            f"  │ 热: T={th['temperature_k']}K ΔT={th['delta_t_k']}K C_th={th['heat_capacity_j_k']}J/K │",
            f"  └──────────────────────────────────────────────────────────┘",
            "",
            f"  ┌─ 延迟 & 吞吐量 ──────────────────────────────────────────┐",
            f"  │ 循环周期: {d['latency']['total_cycle_ps']:.1f} ps │",
            f"  │ 建立时间: {d['latency']['read_settling_ps']:.1f} ps │",
            f"  │ QOPS: {d['throughput']['qops']:.0f}  │",
            f"  │ 等效GOPS: {d['throughput']['gops']:.4f}  │",
            f"  └──────────────────────────────────────────────────────────┘",
            "",
            f"  ┌─ 能耗 & 能效 ───────────────────────────────────────────┐",
            f"  │ 总输入: {en['total_input_pj']} pJ │",
            f"  │ 焦耳热: {en['joule_heat_pj']} pJ │",
            f"  │ 光输入: {en['photo_input_pj']} pJ │",
            f"  │ 每步能耗: {en['energy_per_step_fj']} fJ │",
            f"  │ EDP: {en['edp_fj_ps']} fJ·ps │",
            f"  └──────────────────────────────────────────────────────────┘",
            "",
            f"  ┌─ 噪声 & SNR ────────────────────────────────────────────┐",
            f"  │ SNR: {nz['snr_db']} dB │",
            f"  │ BER: {nz['ber_estimated']:.2e} │",
            f"  │ 散粒噪声: {nz['shot_noise_na']} nA │",
            f"  │ 热噪声: {nz['thermal_noise_na']} nA │",
            f"  │ 噪声容限: {nz['noise_margin_ua']} μA ({nz['noise_margin_pct']}%) │",
            f"  └──────────────────────────────────────────────────────────┘",
            "",
            f"  ┌─ 能量流 & 耦合 ──────────────────────────────────────────┐",
            f"  │ 光输入: {ef['total_photo_input_pj']} pJ │",
            f"  │ 偏压输入: {ef.get('total_bias_input_pj', 0)} pJ │",
            f"  │ 焦耳热: {ef['total_joule_heat_pj']} pJ │",
            f"  │ 量子损耗: {ef['total_quantum_loss_pj']} pJ │",
            f"  │ 能量守恒: {ef['energy_conservation_pct']}% │",
            f"  │ 热损耗: {ef['thermal_loss_fraction_pct']}% │",
            f"  │ 有效效率: {ef['effective_efficiency_pct']}% │",
            f"  │ 活跃耦合: {cp['active_couplings']} 对 │",
            f"  └──────────────────────────────────────────────────────────┘",
            "",
            f"  ┌─ 循环质量 ──────────────────────────────────────────────┐",
            f"  │ 评分: {ql['cycle_quality_score']:.1f}/100 │",
            f"  │ 收敛: {ql['converged']} │",
            f"  │ 能量守恒RMS: {ql['energy_conservation_rms']} │",
            f"  └──────────────────────────────────────────────────────────┘",
        ]

        return "\n".join(lines)

    @staticmethod
    def multi_mode_comparison_table(comparison: List[Dict]) -> str:
        lines = [
            "",
            "  ╔" + "═" * 76 + "╗",
            "  ║  五域四模式逐项对比" + " " * 32 + "║",
            "  ╠" + "═" * 76 + "╣",
            "",
        ]

        headers = ["指标", "读取", "写入", "光电", "高温"]
        col_w = 15
        header_line = "  │ " + "".join(f"{h:>{col_w}}" for h in headers)
        lines.append(header_line)
        lines.append("  ├" + "─" * (col_w * 4 + 3) + "┤")

        rows = [
            ("隧穿电流(μA)", "current_ua", ".2f"),
            ("MTJ电阻(Ω)", "resistance_ohm", ".1f"),
            ("mz", "mz", ".4f"),
            ("Hk_eff(T)", "hk_eff_t", ".4f"),
            ("保真度", "fidelity", ".8f"),
            ("纯度", "purity", ".6f"),
            ("T₁(μs)", "t1_us", ".1f"),
            ("T₂*(μs)", "t2star_us", ".1f"),
            ("温度(K)", "temp_k", ".2f"),
            ("ΔT(K)", "delta_t_k", ".4f"),
            ("总输入(pJ)", "energy_total_pj", ".4f"),
            ("焦耳热(pJ)", "joule_heat_pj", ".4f"),
            ("EDP(fJ·ps)", "edp_fj_ps", ".4f"),
            ("SNR(dB)", "snr_db", ".1f"),
            ("BER", "ber", ".2e"),
            ("质量评分", "cycle_quality", ".1f"),
            ("切换概率", "switching_prob", ".4f"),
        ]

        for label, key, fmt in rows:
            vals = [c.get(key, 0) for c in comparison]
            row = f"  │ {label:<12s}"
            for v in vals:
                row += f" {v:{fmt}}{' ' * (col_w - len(f'{v:{fmt}}') - 1)}"
                if col_w - len(f"{v:{fmt}}") - 1 < 0:
                    row = row[:-len(f"{v:{fmt}}") - 1] + f"{v:{fmt}} "
                else:
                    row += " "
            lines.append(row)

        lines.append("  └" + "─" * (col_w * 4 + 3) + "┘")
        lines.append("")
        return "\n".join(lines)

    @staticmethod
    def extended_evaluation_report(
        thermal_analysis: Dict,
        magnetic_analysis: Dict,
        quantum_analysis: Dict,
        coupling_analysis: Dict,
        conservation: Dict,
        mode_name: str = "",
    ) -> str:
        lines = [
            "",
            f"  ╔{'═'*62}╗",
            f"  ║  PEMQT 扩展评估 — {mode_name:<40s}║",
            f"  ╚{'═'*62}╝",
            "",
            "  ┌─ 热瞬态响应 ──────────────────────────────────────────┐",
            f"  │ T_init={thermal_analysis['initial_temperature_k']}K → T_final={thermal_analysis['final_temperature_k']}K │",
            f"  │ T_max={thermal_analysis['max_temperature_k']}K  ΔT={thermal_analysis['delta_t_steady_k']}K │",
            f"  │ 热上升时间: {thermal_analysis['thermal_rise_time_ps']:.1f} ps │",
            f"  │ 热时间常数: {thermal_analysis['thermal_time_constant_ps']:.1f} ps │",
            f"  │ 过冲: {thermal_analysis['overshoot_pct']}% │",
            "  └──────────────────────────────────────────────────────────┘",
            "",
            "  ┌─ 磁化响应 ────────────────────────────────────────────┐",
            f"  │ mz: {magnetic_analysis['mz_initial']} → {magnetic_analysis['mz_final']} (摆幅 {magnetic_analysis['mz_swing']}) │",
            f"  │ 切换时间: {magnetic_analysis['switching_time_ps']} ps │",
            f"  │ Hk_VCMA: {magnetic_analysis['hk_vcma_shift_final_t']} T │",
            "  └──────────────────────────────────────────────────────────┘",
            "",
            "  ┌─ 量子退相干分析 ──────────────────────────────────────┐",
            f"  │ F: {quantum_analysis['fidelity_initial']} → {quantum_analysis['fidelity_final']} (漂移 {quantum_analysis['fidelity_drift']}) │",
            f"  │ 最小F: {quantum_analysis['fidelity_min']} 纯度: {quantum_analysis['purity_final']} │",
            f"  │ T₁: {quantum_analysis['t1_final_us']} μs (最小 {quantum_analysis['t1_min_us']} μs) │",
            f"  │ T₂*: {quantum_analysis['t2star_final_us']} μs (最小 {quantum_analysis['t2star_min_us']} μs) │",
            f"  │ 退相干率: {quantum_analysis['decoherence_rate_ps']} /ps │",
            "  └──────────────────────────────────────────────────────────┘",
            "",
            "  ┌─ 耦合矩阵分析 ────────────────────────────────────────┐",
        ]
        cs = coupling_analysis.get("mean_coupling_strengths", {})
        for k, v in cs.items():
            lines.append(f"  │  {k:>20s}: {v} │")
        lines += [
            "  └──────────────────────────────────────────────────────────┘",
            "",
            "  ┌─ 能量守恒详细 ────────────────────────────────────────┐",
            f"  │ 光输入: {conservation['photo_input_pj']} pJ │",
            f"  │ 偏压输入: {conservation['bias_input_pj']} pJ │",
            f"  │ 焦耳热: {conservation['joule_heat_pj']} pJ │",
            f"  │ 量子损耗: {conservation['quantum_loss_pj']} pJ │",
            f"  │ 守恒RMS: {conservation['conservation_rms']} │",
            f"  │ 最大误差: {conservation['max_conservation_error']} │",
            f"  │ 最终误差: {conservation['final_conservation_error']} │",
            f"  │ 焦耳占比: {conservation['joule_fraction_pct']}% │",
            f"  │ 有效效率: {conservation['effective_efficiency_pct']}% │",
            "  └──────────────────────────────────────────────────────────┘",
        ]
        return "\n".join(lines)

    @staticmethod
    def standard_evaluator_report(eval_data: Dict) -> str:
        evaluator = PerformanceEvaluator()
        return evaluator.evaluation_report(eval_data)


# ═══════════════════════════════════════════════════════════════
# 主评估流程
# ═══════════════════════════════════════════════════════════════

def run_full_evaluation():
    print("")
    print("█" * 76)
    print("  PEMQT 五域精细循环 — 全维度性能评估")
    print("  Photo-Electro-Magnetic-Quantum-Thermal Full-Performance Evaluation")
    print("█" * 76)

    bridge = PEMQTPerformanceBridge()
    ext = PEMQTExtendedEvaluator()
    report = PEMQTPerfReport()

    # ── Phase 1: 单模式独立评估 ──
    print("\n" + "▄" * 76)
    print("  Phase 1 — 五模式独立评估")
    print("▄" * 76)

    multi = bridge.multi_mode_evaluation()
    comparison = bridge.multimode_cross_comparison(multi["results"])

    for result in multi["results"]:
        print(report.single_cycle_report(result))

        cycle_mode = result["mode"]
        ext_cfg = {"Read": {"bias_voltage_v": 0.1, "optical_power_mw": 0.0, "initial_mz": 0.99, "ambient_temp_k": 300.0},
                   "Write": {"bias_voltage_v": 0.8, "optical_power_mw": 0.0, "initial_mz": 0.70, "ambient_temp_k": 300.0},
                   "Photo": {"bias_voltage_v": 0.1, "optical_power_mw": 2.0, "initial_mz": 0.71, "ambient_temp_k": 300.0},
                   "HotRead": {"bias_voltage_v": 0.1, "optical_power_mw": 0.0, "initial_mz": 0.99, "ambient_temp_k": 380.0},
                   "FastRead": {"bias_voltage_v": 0.15, "optical_power_mw": 0.0, "initial_mz": 0.99, "ambient_temp_k": 300.0}}
        mode_key = cycle_mode.split("(")[-1].strip(")") if "(" in cycle_mode else cycle_mode.split()[0]
        for mk, cfg in ext_cfg.items():
            if mk.lower() in cycle_mode.lower():
                mode_key = mk
                break

        ext_cycle = None
        for conf_name, params in multi["configs"]:
            if conf_name == cycle_mode:
                ext_cycle = PEMQTFineCycle(**params)
                ext_cycle.run_cycle(500)
                break

        if ext_cycle:
            print(report.extended_evaluation_report(
                thermal_analysis=ext.thermal_transient_analysis(ext_cycle),
                magnetic_analysis=ext.magnetic_response_analysis(ext_cycle),
                quantum_analysis=ext.quantum_decoherence_analysis(ext_cycle),
                coupling_analysis=ext.coupling_energy_analysis(ext_cycle),
                conservation=ext.energy_conservation_detailed(ext_cycle),
                mode_name=cycle_mode,
            ))

    # ── Phase 2: 四模式跨域对比 ──
    print("\n" + "▄" * 76)
    print("  Phase 2 — 四模式逐项对比 & Pareto 分析")
    print("▄" * 76)

    print(report.multi_mode_comparison_table(comparison))

    # ── Phase 3: 标准评估器 10维报告 ──
    print("▄" * 76)
    print("  Phase 3 — 标准10维评估集成 (PerformanceEvaluator)")
    print("▄" * 76)

    ref_cycle = PEMQTFineCycle(bias_voltage_v=0.1, optical_power_mw=0.0, initial_mz=0.99, ambient_temp_k=300.0)
    ref_cycle.run_cycle(500)
    standard_eval = bridge.benchmark_standard_evaluator(ref_cycle)
    print(report.standard_evaluator_report(standard_eval))

    # ── Phase 4: 关键参数汇总 ──
    print("▄" * 76)
    print("  Phase 4 — 关键参数汇总 (JSON)")
    print("▄" * 76)

    import json
    summary = {
        "evaluation_timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "modes_evaluated": len(multi["results"]),
        "comparison": [
            {
                "mode": c["mode"],
                "current_ua": c["current_ua"],
                "mz": c["mz"],
                "fidelity": c["fidelity"],
                "temp_k": c["temp_k"],
                "delta_t_k": c["delta_t_k"],
                "energy_total_pj": c["energy_total_pj"],
                "edp_fj_ps": c["edp_fj_ps"],
                "snr_db": c["snr_db"],
                "ber": c["ber"],
                "quality": c["cycle_quality"],
            }
            for c in comparison
        ],
        "standard_eval_summary": bridge.standard_evaluator.summary_dict(standard_eval),
    }

    print(json.dumps(summary, indent=2, ensure_ascii=False))

    # ── Phase 5: Pareto 前沿 ──
    print("\n▄" * 76)
    print("  Phase 5 — Pareto 前沿 (保真度-能耗-延迟)")
    print("▄" * 76)

    pareto = standard_eval.get("pareto", {})
    print(f"  总采样点: {pareto.get('total_points', 0)}")
    print(f"  Pareto最优: {pareto.get('pareto_optimal_count', 0)}")
    print(f"  最佳EDP: {pareto.get('best_edp', {})}")
    print(f"  最佳保真度: {pareto.get('best_fidelity', {})}")
    print()
    print(f"  {'Fidelity':>10s} {'Lat(μs)':>10s} {'En(pJ)':>12s} {'EDP':>12s}")
    print(f"  {'─'*46}")
    for p in pareto.get("pareto_frontier", [])[:8]:
        print(f"  {p['fidelity']:>10.4f} {p['latency_us']:>10.2f} {p['energy_pj']:>12.2f} {p['edp_pj_us']:>12.1f}")

    print("\n" + "█" * 76)
    print("  PEMQT 全维度性能评估 — 完成")
    print("  评估维度: [A]器件 [B]五域终态 [C]延迟 [D]吞吐 [E]能耗 [F]保真度")
    print("  [G]热动态 [H]耦合矩阵 [I]噪声 [J]多模式对比 [K]能量守恒 [L]质量评分")
    print("█" * 76)
    print()


if __name__ == "__main__":
    run_full_evaluation()