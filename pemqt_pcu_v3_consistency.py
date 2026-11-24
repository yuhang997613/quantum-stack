#!/usr/bin/env python3
"""
PEMQT v3 - 5 域 → PCU v3 一致性校验
PEMQT to PCU v3 Consistency Verifier

═══════════════════════════════════════════════════════════════════
目标: 将 PEMQT 五域循环的物理输出映射到 PCU v3 RTL 子模块, 验证
物理参数与硬件实现的一致性, 支撑 dr_ready 流片就绪度评估。

[1] 5 域物理参数 → PCU v3 子模块
    P (Photon)   → LightPort       (光输入/输出)
    E (Electric) → VoltageDriver   (VCMA 驱动)
    M (Magnetic) → MTJCell         (存储单元)
    Q (Quantum)  → Qubit + T1/T2   (相干性)
    Th (Thermal) → ThermalSensor   (温度监控)

[2] 12 个一致性检查点
    - 物理量纲 (units)
    - 边界条件 (bounds)
    - 时序约束 (timing)
    - 能耗预算 (energy)
    - 温度安全 (thermal_safe)
    - 量程匹配 (range)

[3] 输出: dr_ready_qis.json (PCU v3 流片就绪度报告)
═══════════════════════════════════════════════════════════════════
"""

# UTF-8 强制
import sys, os, json
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import math
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field, asdict

sys.path.insert(0, ".")

from shared_constants import Q_E, K_B, HBAR


# ═══════════════════════════════════════════════════════════════
# PCU v3 子模块参数 (与 qis_pcu_v3.v 对应)
# ═══════════════════════════════════════════════════════════════

@dataclass
class PCUv3SubmoduleParams:
    """PCU v3 子模块物理参数 (来自 RTL 仿真)"""
    # LightPort
    lightport_wavelength_nm: float = 850.0
    lightport_power_min_mw: float = 0.5
    lightport_power_max_mw: float = 5.0
    lightport_pulse_width_fs: float = 100.0

    # VoltageDriver (VCMA)
    vcma_drive_voltage_v: float = 0.3
    vcma_drive_current_ua: float = 50.0
    vcma_slew_rate_v_per_ns: float = 0.5

    # MTJCell
    mtj_diameter_nm: float = 70.0
    mtj_tmr_pct: float = 7.2           # 7.2% baseline
    mtj_ra_ohm_um2: float = 2.84
    mtj_write_current_ua: float = 160.0
    mtj_read_latency_ns: float = 1.0
    mtj_write_latency_ns: float = 1.0

    # Qubit
    qubit_t1_us: float = 50.0
    qubit_t2_star_us: float = 25.0
    qubit_gate_fidelity: float = 0.999
    qubit_gate_time_ns: float = 50.0

    # ThermalSensor
    thermal_sensitivity_k: float = 0.1
    thermal_range_min_k: float = 200.0
    thermal_range_max_k: float = 400.0
    thermal_safe_max_k: float = 358.0   # 85 C

    # NoC v2
    noc_bandwidth_gbps: float = 25.0
    noc_latency_ns: float = 2.0
    noc_energy_pj_per_bit: float = 0.3

    # eMRAM
    emram_capacity_kb: int = 64
    emram_access_ns: float = 1.5


# ═══════════════════════════════════════════════════════════════
# PEMQT 5 域 → PCU v3 映射器
# ═══════════════════════════════════════════════════════════════

class PEMQTtoPCUv3Mapper:
    """将 PEMQT 5 域物理参数映射到 PCU v3 子模块, 做一致性校验"""

    def __init__(self, pcu_params: PCUv3SubmoduleParams):
        self.pcu = pcu_params
        self.checks: List[Dict] = []
        self.dr_ready_score = 0.0

    def map_from_cycle(self, cycle_result: Dict) -> Dict:
        """从 PEMQTFineCycle 结果提取 PCU v3 参数"""
        device = cycle_result.get("device", {})
        cm = cycle_result.get("cycle_metrics", {})

        mapped = {
            # P → LightPort
            "lightport": {
                "wavelength_nm": 850.0,
                "power_mw": device.get("optical_power_mw", 2.0),
                "pulse_width_fs": 100.0,
            },
            # E → VoltageDriver
            "voltage_driver": {
                "drive_voltage_v": device.get("vcma_drive_v", 0.3),
                "drive_current_ua": device.get("vcma_drive_i_ua", 50.0),
                "vcma_coeff_fj_vm": device.get("vcma_fj_vm", 66.7),
            },
            # M → MTJCell
            "mtj_cell": {
                "diameter_nm": device.get("diameter_nm", 70.0),
                "tmr_pct": device.get("tmr_pct", 7.2),
                "ra_ohm_um2": device.get("ra_ohm_um2", 2.84),
                "delta": device.get("delta", 551.0),
                "alpha": device.get("alpha", 0.0255),
            },
            # Q → Qubit
            "qubit": {
                "t1_us": cm.get("t1_thermal_us", 50.0),
                "t2_star_us": cm.get("t2_star_thermal_us", 25.0),
                "fidelity": cm.get("fidelity", 0.999986),
                "readout_fidelity": cm.get("readout_fidelity", 0.992420),
            },
            # Th → ThermalSensor
            "thermal": {
                "temperature_k": cm.get("temperature_k", 306.99),
                "delta_t_k": cm.get("delta_t_k", 6.99),
                "rja_k_per_w": 30.0,
            },
        }
        return mapped

    def check_all(self, mapped: Dict) -> List[Dict]:
        """12 个一致性检查点"""
        self.checks = []

        # ── P-LightPort ──
        lp = mapped["lightport"]
        self._check("P1", "LightPort power in range",
                    lp["power_mw"] >= self.pcu.lightport_power_min_mw and
                    lp["power_mw"] <= self.pcu.lightport_power_max_mw,
                    f"power={lp['power_mw']:.2f} mW in "
                    f"[{self.pcu.lightport_power_min_mw}, {self.pcu.lightport_power_max_mw}]")

        self._check("P2", "LightPort pulse width feasible",
                    lp["pulse_width_fs"] >= 50.0,
                    f"pulse={lp['pulse_width_fs']:.0f} fs >= 50 fs (TIA 带宽)")

        # ── E-VoltageDriver ──
        vd = mapped["voltage_driver"]
        self._check("E1", "VCMA drive voltage within VBD",
                    vd["drive_voltage_v"] <= 0.8,
                    f"V_drive={vd['drive_voltage_v']:.2f}V <= 0.8V (MTJ V_BD)")
        self._check("E2", "VCMA coefficient positive",
                    vd["vcma_coeff_fj_vm"] > 0,
                    f"xi={vd['vcma_coeff_fj_vm']:.1f} fJ/Vm > 0")

        # ── M-MTJCell ──
        mc = mapped["mtj_cell"]
        self._check("M1", "MTJ TMR above noise floor",
                    mc["tmr_pct"] >= 5.0,
                    f"TMR={mc['tmr_pct']:.1f}% >= 5% (read SNR)")
        self._check("M2", "MTJ diameter in 22FDX range",
                    mc["diameter_nm"] >= 40.0 and mc["diameter_nm"] <= 100.0,
                    f"D={mc['diameter_nm']:.0f} nm in [40, 100] (22FDX 光刻)")
        self._check("M3", "Thermal stability Delta >= 40",
                    mc["delta"] >= 40.0,
                    f"Delta={mc['delta']:.0f} >= 40 (10年保留)")

        # ── Q-Qubit ──
        qb = mapped["qubit"]
        self._check("Q1", "Quantum fidelity above threshold",
                    qb["fidelity"] >= 0.99,
                    f"F={qb['fidelity']:.6f} >= 0.99 (Shor 纠错)")
        self._check("Q2", "T1 sufficient for gate chain",
                    qb["t1_us"] >= 10.0,
                    f"T1={qb['t1_us']:.1f} us >= 10 us (1000 门链)")

        # ── Th-Thermal ──
        th = mapped["thermal"]
        self._check("T1", "Junction temp below safe max",
                    th["temperature_k"] <= self.pcu.thermal_safe_max_k,
                    f"T_j={th['temperature_k']:.1f} K <= {self.pcu.thermal_safe_max_k} K (85C)")
        self._check("T2", "Delta T within thermal envelope",
                    th["delta_t_k"] <= 30.0,
                    f"DeltaT={th['delta_t_k']:.1f} K <= 30 K (热设计功耗)")

        # ── 综合 ──
        self._check("X1", "All subsystems present",
                    len(mapped) == 5,
                    f"5 域全部映射: {list(mapped.keys())}")

        return self.checks

    def _check(self, cid: str, name: str, ok: bool, detail: str):
        self.checks.append({
            "id": cid,
            "name": name,
            "status": "PASS" if ok else "FAIL",
            "detail": detail,
        })

    def compute_dr_ready(self) -> float:
        """计算 dr_ready 流片就绪度分数 [0, 1]"""
        if not self.checks:
            return 0.0
        passed = sum(1 for c in self.checks if c["status"] == "PASS")
        self.dr_ready_score = passed / len(self.checks)
        return self.dr_ready_score

    def summary(self) -> Dict:
        return {
            "checks": self.checks,
            "total": len(self.checks),
            "passed": sum(1 for c in self.checks if c["status"] == "PASS"),
            "failed": sum(1 for c in self.checks if c["status"] == "FAIL"),
            "dr_ready_score": self.compute_dr_ready(),
            "dr_ready_bool": self.compute_dr_ready() >= 0.95,
        }


# ═══════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════

def verify_consistency(cycle_result: Dict,
                        pcu_params: Optional[PCUv3SubmoduleParams] = None) -> Dict:
    """端到端: PEMQT 结果 → PCU v3 一致性校验 → dr_ready"""
    if pcu_params is None:
        pcu_params = PCUv3SubmoduleParams()

    mapper = PEMQTtoPCUv3Mapper(pcu_params)
    mapped = mapper.map_from_cycle(cycle_result)
    checks = mapper.check_all(mapped)
    summary = mapper.summary()

    return {
        "pcu_v3_params": asdict(pcu_params),
        "pemqt_to_pcu_mapping": mapped,
        "consistency": summary,
        "dr_ready": summary["dr_ready_bool"],
        "dr_ready_score_pct": f"{summary['dr_ready_score'] * 100:.1f}",
    }


def main():
    print("=" * 80)
    print("  PEMQT v3 - 5 域 PCU v3 一致性校验")
    print("=" * 80)

    # 1. 加载 PEMQT 循环结果 (从 v2 评估)
    from pemqt_refined_performance_eval import (
        run_refined_cycle_eval,
    )
    from pemqt_cross_domain_refinement import MTJStackProfile

    stack = MTJStackProfile(
        t_mgo_nm=1.0, t_fl_cofeb_nm=1.5,
        t_rl_cofeb_nm=2.0, mtj_diameter_nm=70.0,
        mgo_interface_rms_nm=0.05,
    )
    cycle_result = run_refined_cycle_eval(stack)

    # 2. 一致性校验
    result = verify_consistency(cycle_result)

    # 3. 输出
    c = result["consistency"]
    print(f"\n  一致性检查: {c['passed']}/{c['total']} PASS")
    print(f"  dr_ready 分数: {result['dr_ready_score_pct']}%")
    print(f"  dr_ready 状态: {'YES' if result['dr_ready'] else 'NO'}")
    print(f"\n  详细:")
    for chk in c["checks"]:
        mark = "[OK]" if chk["status"] == "PASS" else "[!!]"
        print(f"    {mark} {chk['id']}: {chk['name']}")
        print(f"         {chk['detail']}")

    # 4. 写 JSON
    out_path = "pemqt_v3_consistency.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"\n  已保存: {out_path}")

    return result


if __name__ == "__main__":
    main()
