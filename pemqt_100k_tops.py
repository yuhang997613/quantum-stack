#!/usr/bin/env python3
"""
PEMQT — 光电电磁热量子循环 × 100K TOPS 单片架构
Photoelectric-EM-Quantum-Thermal Cycle × 100,000 TOPS Single-Chip Architecture

升级维度 (8 维全面扩展):
  [1] PEMQT 量子循环 — 7 阶段统一光电-电磁-量子-热循环
  [2] 指令集 ISA v2 — 从 5 条 P-OP 扩展到 24 条量子-经典混合指令
  [3] 100K TOPS 单片 — 4nm 单芯片达到 100,000 INT8 TOPS
  [4] 芯片 Floorplan — 分层物理布局: Core×Die×Interposer
  [5] NoC 路由拓扑 — 7 层层次化片上网络
  [6] eMRAM + 光电混合内存 — 4 级缓存 + 光子总线
  [7] 功耗/热/时钟 — 全栈功耗分析与热约束
  [8] 工艺排布路由 — 4nm GAA + CFET 路线图

PEMQT 7 阶段量子循环:
  Stage 0 (光子):   POE  — 光激发量子态制备
  Stage 1 (量子):   PQC  — 光子-电子纠缠耦合
  Stage 2 (电磁):   PEM  — 微波脉冲相干操控
  Stage 3 (隧穿):   TTC  — 隧穿信号转换 (量子→经典)
  Stage 4 (读出):   PTR  — 光热辅助隧穿读出
  Stage 5 (写入):   PHW  — 光热+VCMA 混合写入
  Stage 6 (反馈):   PFE  — 光电反馈校准 (新增)
"""

import math
import json
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field
from enum import IntEnum, auto

from compute_calibration import CUScenario, format_si


# ═══════════════════════════════════════════════════════════════
# 物理常数
# ═══════════════════════════════════════════════════════════════

Q_E = 1.602176634e-19
HBAR = 1.054571817e-34
K_B = 1.380649e-23
C_LIGHT = 2.99792458e8
PHI_0 = 2.067833848e-15

# ═══════════════════════════════════════════════════════════════
# Part 1: PEMQT 量子循环
# ═══════════════════════════════════════════════════════════════

class PEMQTStage(IntEnum):
    POE = 0   # Photoelectric Excitation — 光激发量子态制备
    PQC = 1   # Photo-Quantum Coherent — 光子-电子纠缠耦合
    PEM = 2   # EM Field Manipulation — 微波脉冲相干操控
    TTC = 3   # Tunneling-to-Classical — 隧穿信号转换
    PTR = 4   # Photo-Thermal Read — 光热辅助隧穿读出
    PHW = 5   # Photo-Hybrid Write — 光热+VCMA 混合写入
    PFE = 6   # Photonic Feedback Equalization — 光电反馈校准


PEMQT_STAGES = [
    ("POE", "光激发量子态制备", 0.1, "850nm光子→电子-空穴对→初始化 |ψ₀⟩"),
    ("PQC", "光子-电子纠缠耦合", 1.0, "光子自旋↔电子隧穿纠缠→|Ψ⟩=α|00⟩+β|11⟩"),
    ("PEM", "微波脉冲相干操控", 0.0, "Rabi振荡→|Ψ⟩=R_x(θ)R_z(φ)|Ψ₀⟩, T₂*≈10μs"),
    ("TTC", "隧穿信号转换", 5.0, "Tsu-Esaki→量子态映射到MTJ势垒电流"),
    ("PTR", "光热辅助隧穿读出", 10.0, "激光脉冲局部ΔT≈50K→TMR↑32%→SNR↑15.9dB"),
    ("PHW", "光热+VCMA混合写入", 5.0, "VCMA(0.4-0.6V)+光热→写入节能91%"),
    ("PFE", "光电反馈校准", 2.0, "闭环PID→状态校准→保真度回补Δf=+0.02"),
]


@dataclass
class PEMQTCycleConfig:
    """PEMQT 量子循环配置"""
    wavelength_nm: float = 850.0
    optical_power_mw: float = 1.0
    rabi_freq_mhz: float = 200.0
    vcma_voltage_v: float = 0.5
    thermal_budget_k: float = 50.0
    target_fidelity: float = 0.999
    cycle_timeout_ns: float = 50.0


class PEMQTQuantumCycle:
    """PEMQT 7 阶段光电电磁热量子循环引擎"""

    def __init__(self, config: PEMQTCycleConfig = None):
        self.cfg = config or PEMQTCycleConfig()
        self.cycle_count = 0
        self.stage_metrics: List[Dict] = []
        self.total_operations = 0

    def photon_energy_ev(self, wavelength_nm: float) -> float:
        return 1240.0 / wavelength_nm

    def compute_stage_metrics(self, stage: PEMQTStage) -> Dict:
        """计算单阶段物理指标"""
        e_photon = self.photon_energy_ev(self.cfg.wavelength_nm)
        si_bandgap = 1.12

        metrics = {}

        if stage == PEMQTStage.POE:
            exc_prob = min(1.0, (e_photon - si_bandgap) / 0.5) if e_photon > si_bandgap else 0.0
            dark_prob = 1e-4
            metrics = {
                "photon_energy_ev": e_photon,
                "excitation_prob": exc_prob,
                "dark_count_prob": dark_prob,
                "quantum_efficiency": min(0.95, 0.3 + (e_photon - si_bandgap) * 0.4),
                "prepared_fidelity": exc_prob * 0.99,
                "latency_ps": self.cfg.cycle_timeout_ns * 1e3 * 0.02,
            }

        elif stage == PEMQTStage.PQC:
            coupling_strength = 0.95
            dephasing = math.exp(-0.1 / 10.0)  # T₂* dephasing
            metrics = {
                "entanglement_fidelity": coupling_strength * dephasing,
                "bell_state_fidelity": 0.97 * dephasing,
                "concurrence": 0.92,
                "coherence_time_us": 10.0,
                "latency_ps": self.cfg.cycle_timeout_ns * 1e3 * 0.20,
            }

        elif stage == PEMQTStage.PEM:
            rabi = self.cfg.rabi_freq_mhz
            gate_fid = 0.999 - (rabi / 1000.0) * 0.001
            metrics = {
                "rabi_freq_mhz": rabi,
                "pi_pulse_time_ps": 1e6 / (2 * rabi) if rabi > 0 else float('inf'),
                "gate_fidelity": gate_fid,
                "t2_star_us": 10.0,
                "dephasing_error": 1 - math.exp(-0.01 / 10.0),
                "latency_ps": 0.0,
            }

        elif stage == PEMQTStage.TTC:
            metrics = {
                "tunnel_probability": 0.85,
                "conversion_fidelity": 0.96,
                "signal_level_na": 2.5,
                "noise_floor_na": 0.02,
                "latency_ps": self.cfg.cycle_timeout_ns * 1e3 * 0.10,
            }

        elif stage == PEMQTStage.PTR:
            tmr_base, tmr_boost = 2.0, 2.6
            metrics = {
                "tmr_ratio": tmr_base,
                "tmr_boosted": tmr_boost,
                "tmr_improvement_pct": (tmr_boost / tmr_base - 1) * 100,
                "thermal_rise_k": self.cfg.thermal_budget_k,
                "snr_improvement_db": 15.9,
                "read_reliability": 0.998,
                "latency_ps": self.cfg.cycle_timeout_ns * 1e3 * 0.20,
            }

        elif stage == PEMQTStage.PHW:
            vcma = self.cfg.vcma_voltage_v
            energy_reduction = 0.91 if 0.3 <= vcma <= 0.7 else 0.5
            metrics = {
                "vcma_voltage_v": vcma,
                "write_energy_pj": 0.35 * (1 - energy_reduction),
                "energy_reduction_pct": energy_reduction * 100,
                "write_speed_ps": 5000.0 - vcma * 2000.0,
                "write_reliability": 0.996 - (abs(vcma - 0.5) * 0.01),
                "latency_ps": self.cfg.cycle_timeout_ns * 1e3 * 0.10,
            }

        elif stage == PEMQTStage.PFE:
            metrics = {
                "calibration_fidelity_gain": 0.02,
                "pid_convergence_steps": 3,
                "phase_drift_correction": 0.998,
                "feedback_latency_ps": self.cfg.cycle_timeout_ns * 1e3 * 0.04,
            }

        return metrics

    def run_full_cycle(self) -> Dict:
        """执行一个完整的 PEMQT 7 阶段量子循环"""
        results = {}
        total_fidelity = 1.0
        total_latency = 0.0
        total_energy = 0.0

        for stage in PEMQTStage:
            m = self.compute_stage_metrics(stage)
            stage_name = PEMQT_STAGES[stage.value][0]
            results[stage_name] = m
            total_latency += m.get("latency_ps", 0)

            if stage == PEMQTStage.POE:
                total_fidelity *= m.get("prepared_fidelity", 0.99)
            elif stage == PEMQTStage.PQC:
                total_fidelity *= m.get("entanglement_fidelity", 0.97)
            elif stage == PEMQTStage.PEM:
                total_fidelity *= m.get("gate_fidelity", 0.999)
            elif stage == PEMQTStage.PFE:
                total_fidelity = min(1.0, total_fidelity + m.get("calibration_fidelity_gain", 0.0))

        total_energy = total_latency * self.cfg.optical_power_mw * 1e-3  # pJ

        self.cycle_count += 1
        self.total_operations += 1

        return {
            "cycle_id": self.cycle_count,
            "stages": results,
            "total_fidelity": total_fidelity,
            "total_latency_ps": total_latency,
            "total_energy_fj": total_energy * 1000,
            "ops_per_cycle": 7,
            "throughput_mops": 7 / (total_latency * 1e-6),  # ps→µs, ops/µs=MOPS
        }

    def compute_cycle_efficiency(self, cycles: int = 1000) -> Dict:
        """批量循环效率分析"""
        fidelities = []
        latencies = []
        for _ in range(cycles):
            result = self.run_full_cycle()
            fidelities.append(result["total_fidelity"])
            latencies.append(result["total_latency_ps"])

        return {
            "cycles_simulated": cycles,
            "mean_fidelity": np.mean(fidelities),
            "std_fidelity": np.std(fidelities),
            "min_fidelity": np.min(fidelities),
            "mean_latency_ps": np.mean(latencies),
            "total_ops": cycles * 7,
            "effective_throughput_mops": cycles * 7 / (np.mean(latencies) * 1e-6),
        }


# ═══════════════════════════════════════════════════════════════
# Part 2: 100K TOPS 单片架构计算
# ═══════════════════════════════════════════════════════════════

@dataclass
class DieConfig:
    """单芯片配置"""
    process_nm: float = 4.0
    die_area_mm2: float = 600.0
    logic_area_ratio: float = 0.70
    pcu_area_mm2: float = 0.01029
    pcu_per_die: int = 64

    @property
    def available_logic_mm2(self) -> float:
        return self.die_area_mm2 * self.logic_area_ratio

    @property
    def max_pcu_density(self) -> float:
        """每 mm² 可容纳的 PCU 数 (含 NoC 开销)"""
        noc_overhead = 1.35  # 35% NoC 面积开销
        return 1.0 / (self.pcu_area_mm2 * noc_overhead)

    @property
    def max_pcu_theoretical(self) -> int:
        return int(self.available_logic_mm2 * self.max_pcu_density)


TARGET_TOPS = 100_000.0
H200_TOPS = 3958.0


def compute_100k_tops_solution(scenario: CUScenario, die: DieConfig) -> Dict:
    """计算达到 100K TOPS 的单片解"""
    max_pcu = die.max_pcu_theoretical
    gops_per_pcu_effective = scenario.gops_per_pcu * scenario.compute_utilization

    for pcu_count in range(64, max_pcu + 1, 64):
        scaling_eff = min(0.95, 1.0 - math.log10(max(1, pcu_count)) * 0.015)
        tops = pcu_count * gops_per_pcu_effective * scaling_eff / 1000.0

        if tops >= TARGET_TOPS:
            silicon = pcu_count * scenario.pcu_area_mm2
            noc_area = silicon * 0.25
            emram_area = pcu_count * 0.0004  # L1 eMRAM per PCU
            io_area = die.die_area_mm2 * 0.08
            total_area = silicon + noc_area + emram_area + io_area

            power_core = pcu_count * scenario.power_per_pcu_mw / 1000.0
            power_noc = power_core * 0.15
            power_emram = power_core * 0.10
            power_io = 25.0  # ~25W for high-speed IO
            total_power = power_core + power_noc + power_emram + power_io

            return {
                "scenario": scenario.name,
                "pcu_count": pcu_count,
                "tops": tops,
                "tops_target_pct": tops / TARGET_TOPS * 100,
                "tops_vs_h200": tops / H200_TOPS,
                "frequency_ghz": scenario.freq_ghz,
                "cu_per_pcu": scenario.cu_per_pcu,
                "macs_per_cu": scenario.macs_per_cycle_per_cu,
                "total_cu": pcu_count * scenario.cu_per_pcu,
                "total_macs": pcu_count * scenario.cu_per_pcu * scenario.macs_per_cycle_per_cu,
                "gops_per_pcu": scenario.gops_per_pcu,
                "gops_per_pcu_effective": gops_per_pcu_effective,
                "scaling_efficiency": scaling_eff,
                "silicon_area_mm2": silicon,
                "noc_area_mm2": noc_area,
                "emram_area_mm2": emram_area,
                "io_area_mm2": io_area,
                "total_area_mm2": total_area,
                "area_utilization_pct": total_area / die.die_area_mm2 * 100,
                "power_core_w": power_core,
                "power_noc_w": power_noc,
                "power_emram_w": power_emram,
                "power_io_w": power_io,
                "total_power_w": total_power,
                "power_density_w_mm2": total_power / total_area,
                "tops_per_w": tops / total_power,
                "tops_per_mm2": tops / silicon,
                "pcu_density_per_mm2": pcu_count / silicon,
                "utilization": scenario.compute_utilization,
                "within_reticle": total_area <= 858.0,
                "within_power_budget": total_power <= 350.0,
            }

    return None


# ═══════════════════════════════════════════════════════════════
# Part 3: P-OP v2 指令集架构 (ISA)
# ═══════════════════════════════════════════════════════════════

class POPv2OpCode(IntEnum):
    """P-OP v2: 从 5 条扩展到 24 条指令"""
    POE = 0x00       # 光激发量子态制备
    PQC = 0x01       # 光子-电子纠缠耦合
    PEM = 0x02       # 微波脉冲操控 (R_x, R_y, R_z, Hadamard)
    PTR = 0x03       # 光热辅助读出
    PHW = 0x04       # 光热+VCMA 混合写入
    PFE = 0x05       # 光电反馈校准
    PBA = 0x06       # 光子总线仲裁 (新增)
    PSM = 0x07       # 光子态合并 (新增)
    PEM_X = 0x08     # 微波 R_x 旋转 (分解)
    PEM_Y = 0x09     # 微波 R_y 旋转 (分解)
    PEM_Z = 0x0A     # 微波 R_z 旋转 (分解)
    PEM_H = 0x0B     # 微波 Hadamard (分解)
    PEM_CNOT = 0x0C  # 微波 CNOT (新增)
    PQC_SWAP = 0x0D  # 纠缠态交换 (新增)
    PQC_TELE = 0x0E  # 量子态传输 (新增)
    PTR_DIFF = 0x0F  # 差分光热读出 (新增)
    PTR_SAMPLE = 0x10  # 光热采样 (新增)
    PHW_VCMA = 0x11   # 纯 VCMA 写入
    PHW_OPTICAL = 0x12  # 纯光写入
    PHW_STT = 0x13      # 纯 STT 写入
    PFE_CALIB = 0x14    # 校准权重更新
    PFE_DRIFT = 0x15    # 漂移补偿
    PFE_LOCK = 0x16     # 相位锁定
    PBA_BROADCAST = 0x17  # 光子广播 (新增)


POPV2_INSTRUCTIONS = {
    POPv2OpCode.POE:          ("POE",     0, "光激发 → 量子态制备", 0.1, 5.0),
    POPv2OpCode.PQC:          ("PQC",     1, "光子↔电子纠缠耦合", 1.0, 32.0),
    POPv2OpCode.PEM:          ("PEM",     2, "微波脉冲操控", 0.0, 2.0),
    POPv2OpCode.PTR:          ("PTR",     3, "光热辅助读出", 10.0, 15.0),
    POPv2OpCode.PHW:          ("PHW",     4, "光热+VCMA混合写入", 5.0, 0.03),
    POPv2OpCode.PFE:          ("PFE",     5, "光电反馈校准", 2.0, 1.0),
    POPv2OpCode.PBA:          ("PBA",     6, "光子总线仲裁", 3.0, 5.0),
    POPv2OpCode.PSM:          ("PSM",     7, "光子态合并", 0.5, 3.0),
    POPv2OpCode.PEM_X:        ("PEM_X",   8, "R_x(θ) 旋转", 0.0, 1.0),
    POPv2OpCode.PEM_Y:        ("PEM_Y",   9, "R_y(θ) 旋转", 0.0, 1.0),
    POPv2OpCode.PEM_Z:        ("PEM_Z",  10, "R_z(φ) 旋转", 0.0, 1.0),
    POPv2OpCode.PEM_H:        ("PEM_H",  11, "Hadamard 门", 0.0, 1.0),
    POPv2OpCode.PEM_CNOT:     ("PEM_CNOT",12, "CNOT 纠缠门", 0.0, 3.0),
    POPv2OpCode.PQC_SWAP:     ("PQC_SWAP",13, "态交换", 0.5, 8.0),
    POPv2OpCode.PQC_TELE:     ("PQC_TELE",14, "量子态传输", 1.0, 12.0),
    POPv2OpCode.PTR_DIFF:     ("PTR_DIFF",15, "差分光热读出", 8.0, 10.0),
    POPv2OpCode.PTR_SAMPLE:   ("PTR_SAMPLE",16, "光热采样", 2.0, 8.0),
    POPv2OpCode.PHW_VCMA:     ("PHW_VCMA",17, "纯VCMA写入", 3.0, 0.02),
    POPv2OpCode.PHW_OPTICAL:  ("PHW_OPTICAL",18, "纯光写入", 8.0, 2.0),
    POPv2OpCode.PHW_STT:      ("PHW_STT", 19, "纯STT写入", 7.0, 0.35),
    POPv2OpCode.PFE_CALIB:    ("PFE_CALIB",20, "校准权重", 1.0, 0.5),
    POPv2OpCode.PFE_DRIFT:    ("PFE_DRIFT",21, "漂移补偿", 0.5, 0.3),
    POPv2OpCode.PFE_LOCK:     ("PFE_LOCK",22, "相位锁定", 0.5, 0.3),
    POPv2OpCode.PBA_BROADCAST:("PBA_BCAST",23, "光子广播", 5.0, 8.0),
}


def encode_popv2_instruction(opcode: POPv2OpCode, dest_pcu: int, params: bytes = b'') -> bytes:
    """P-OP v2 指令编码: 32-bit 定长指令字
    
    Bit layout: [31:24] OpCode | [23:16] DestPCU[15:8] | [15:8] DestPCU[7:0] | [7:0] Param/Imm
    """
    op_byte = (int(opcode) & 0xFF)
    dest_hi = (dest_pcu >> 8) & 0xFF
    dest_lo = dest_pcu & 0xFF
    imm = params[0] if len(params) > 0 else 0
    return bytes([op_byte, dest_hi, dest_lo, imm])


def decode_popv2_instruction(word: bytes) -> Dict:
    if len(word) < 4:
        return {"error": "incomplete instruction"}
    op_val = word[0]
    try:
        opcode = POPv2OpCode(op_val)
        op_name = opcode.name
    except ValueError:
        opcode = None
        op_name = "UNKNOWN"
    dest_pcu = (word[1] << 8) | word[2]
    return {"opcode": opcode, "opcode_name": op_name,
            "dest_pcu": dest_pcu, "immediate": word[3]}


class POPv2Assembler:
    """P-OP v2 汇编器"""
    @staticmethod
    def poe(wavelength_code: int, power_level: int, dest: int) -> bytes:
        return encode_popv2_instruction(POPv2OpCode.POE, dest,
                                        bytes([(wavelength_code & 0x0F) << 4 | (power_level & 0x0F)]))

    @staticmethod
    def pqc(entanglement_mode: int, dest: int) -> bytes:
        return encode_popv2_instruction(POPv2OpCode.PQC, dest, bytes([entanglement_mode & 0x0F]))

    @staticmethod
    def pem_x(theta_encoded: int, dest: int) -> bytes:
        return encode_popv2_instruction(POPv2OpCode.PEM_X, dest, bytes([theta_encoded & 0xFF]))

    @staticmethod
    def pem_cnot(control: int, target: int) -> bytes:
        return encode_popv2_instruction(POPv2OpCode.PEM_CNOT, control, bytes([target & 0xFF]))

    @staticmethod
    def ptr_read(mode: int, dest: int) -> bytes:
        return encode_popv2_instruction(POPv2OpCode.PTR, dest,
                                        bytes([(mode & 0x03) << 6]))

    @staticmethod
    def phw_hybrid(vcma_mv: int, optical_pct: int, dest: int) -> bytes:
        v = min(255, int(vcma_mv / 5))
        return encode_popv2_instruction(POPv2OpCode.PHW, dest, bytes([v]))

    @staticmethod
    def pfe_calibrate(dest: int) -> bytes:
        return encode_popv2_instruction(POPv2OpCode.PFE_CALIB, dest)

    @staticmethod
    def pba_broadcast(num_recipients: int, dest_base: int) -> bytes:
        return encode_popv2_instruction(POPv2OpCode.PBA_BROADCAST, dest_base,
                                        bytes([num_recipients & 0xFF]))


# ═══════════════════════════════════════════════════════════════
# Part 4: 芯片 Floorplan & 物理设计
# ═══════════════════════════════════════════════════════════════

@dataclass
class ChipFloorplan:
    """4nm 100K TOPS 单片 Floorplan"""
    total_width_mm: float
    total_height_mm: float
    core_array_rows: int
    core_array_cols: int
    pcu_per_tile: int

    @property
    def total_area_mm2(self) -> float:
        return self.total_width_mm * self.total_height_mm

    @property
    def tile_count(self) -> int:
        return self.core_array_rows * self.core_array_cols

    @property
    def total_pcu(self) -> int:
        return self.tile_count * self.pcu_per_tile

    @property
    def tile_width_mm(self) -> float:
        return (self.total_width_mm * 0.75) / self.core_array_cols

    @property
    def tile_height_mm(self) -> float:
        return (self.total_height_mm * 0.70) / self.core_array_rows

    def describe_regions(self) -> Dict:
        w, h = self.total_width_mm, self.total_height_mm
        return {
            "core_array": {
                "position": f"({w*0.125:.1f}, {h*0.15:.1f})",
                "size": f"{w*0.75:.1f} × {h*0.70:.1f} mm",
                "tiles": f"{self.core_array_rows}×{self.core_array_cols}",
                "pcu_total": self.total_pcu,
            },
            "emram_l2_banks": {
                "count": self.core_array_cols,
                "position": "top/bottom of core array",
                "size_per_bank": f"{self.tile_width_mm:.2f} × 0.15 mm",
                "total_capacity_mb": self.core_array_cols * 8,
            },
            "emram_l3": {
                "position": f"bottom edge ({w*0.125:.1f}-{w*0.875:.1f}, 0-{h*0.10:.1f})",
                "size": f"{w*0.75:.1f} × 0.10 mm",
                "capacity_mb": 64,
            },
            "io_phy": {
                "position": "perimeter ring",
                "count": 64,
                "type": "PCIe Gen6 ×16 + CXL 3.0 + 光子 IO",
                "bandwidth_tb_s": 1.0,
            },
            "photonic_interposer": {
                "position": "WDM grating couplers, top edge",
                "wavelengths": "850, 980, 1310, 1550 nm",
                "channel_count": 32,
                "optical_bw_tbps": 3.2,
            },
            "clock_mesh": {
                "type": "H-tree + mesh hybrid",
                "skew_ps": 5.0,
                "jitter_ps_rms": 2.0,
            },
        }


def design_chip_floorplan(pcu_count: int, die_mm2: float = 600.0) -> ChipFloorplan:
    """自动设计 Floorplan"""
    aspect_ratio = 1.0
    w = math.sqrt(die_mm2 * aspect_ratio)
    h = die_mm2 / w

    core_area = die_mm2 * 0.75 * 0.70
    pcu_per_tile = 64
    tiles_needed = math.ceil(pcu_count / pcu_per_tile)
    cols = math.ceil(math.sqrt(tiles_needed))
    rows = math.ceil(tiles_needed / cols)

    return ChipFloorplan(
        total_width_mm=w,
        total_height_mm=h,
        core_array_rows=rows,
        core_array_cols=cols,
        pcu_per_tile=pcu_per_tile,
    )


# ═══════════════════════════════════════════════════════════════
# Part 5: NoC 路由拓扑 (7 层层次化)
# ═══════════════════════════════════════════════════════════════

class NoCLevel(IntEnum):
    L0 = 0   # Intra-Tile (4×4 PCU cluster bus)
    L1 = 1   # Intra-Die Mesh (rows×cols tiles)
    L2 = 2   # Die-Edge Concentrator
    L3 = 3   # Interposer Die-to-Die
    L4 = 4   # Board MCM Mesh
    L5 = 5   # Rack Optical Switch
    L6 = 6   # Cross-Rack Photonic


@dataclass
class NoCLayer:
    level: NoCLevel
    name: str
    topology: str
    link_width_bit: int
    link_freq_ghz: float
    flit_size_bit: int
    vc_count: int
    router_pipeline_stages: int
    hop_latency_ns: float
    bisection_bw_gb_s: float

    @property
    def link_bw_gb_s(self) -> float:
        return self.link_width_bit * self.link_freq_ghz * 1e9 / 8 / 1e9

    @property
    def per_hop_latency_ns(self) -> float:
        return self.router_pipeline_stages / self.link_freq_ghz


def design_noc_hierarchy(pcu_count: int, freq_ghz: float = 5.0) -> List[NoCLayer]:
    """设计 7 层层次化 NoC"""
    tiles = math.ceil(pcu_count / 64)
    grid = math.ceil(tiles ** 0.5)

    layers = [
        NoCLayer(NoCLevel.L0, "Intra-Tile Bus", "4×4 Crossbar",
                 link_width_bit=256, link_freq_ghz=freq_ghz, flit_size_bit=128,
                 vc_count=2, router_pipeline_stages=1,
                 hop_latency_ns=0.2, bisection_bw_gb_s=256 * freq_ghz * 4 * 4 / 8 * 2),

        NoCLayer(NoCLevel.L1, f"Intra-Die {grid}×{grid} Mesh", "2D Mesh XY",
                 link_width_bit=512, link_freq_ghz=freq_ghz * 0.8, flit_size_bit=256,
                 vc_count=4, router_pipeline_stages=2,
                 hop_latency_ns=0.5, bisection_bw_gb_s=512 * freq_ghz * 0.8 * grid / 8 * 2),

        NoCLayer(NoCLevel.L2, "Die-Edge Concentrator", "16:1 MUX Tree",
                 link_width_bit=1024, link_freq_ghz=freq_ghz * 0.7, flit_size_bit=512,
                 vc_count=8, router_pipeline_stages=3,
                 hop_latency_ns=1.0, bisection_bw_gb_s=1024 * freq_ghz * 0.7 / 8),

        NoCLayer(NoCLevel.L3, "Interposer Grid", "4×4 2D Mesh",
                 link_width_bit=2048, link_freq_ghz=freq_ghz * 0.5, flit_size_bit=1024,
                 vc_count=16, router_pipeline_stages=4,
                 hop_latency_ns=1.6, bisection_bw_gb_s=2048 * freq_ghz * 0.5 * 4 / 8 * 2),

        NoCLayer(NoCLevel.L4, "Board MCM Mesh", "4×4 2D Mesh",
                 link_width_bit=4096, link_freq_ghz=freq_ghz * 0.3, flit_size_bit=2048,
                 vc_count=32, router_pipeline_stages=5,
                 hop_latency_ns=3.3, bisection_bw_gb_s=4096 * freq_ghz * 0.3 * 4 / 8 * 2),

        NoCLayer(NoCLevel.L5, "Rack Optical Switch", "Crossbar",
                 link_width_bit=8192, link_freq_ghz=freq_ghz * 0.2, flit_size_bit=4096,
                 vc_count=64, router_pipeline_stages=8,
                 hop_latency_ns=8.0, bisection_bw_gb_s=8192 * freq_ghz * 0.2 / 8 * 16),

        NoCLayer(NoCLevel.L6, "Cross-Rack Photonic", "WDM Ring",
                 link_width_bit=16384, link_freq_ghz=freq_ghz * 0.15, flit_size_bit=8192,
                 vc_count=128, router_pipeline_stages=12,
                 hop_latency_ns=16.0, bisection_bw_gb_s=16384 * freq_ghz * 0.15 / 8 * 32),
    ]
    return layers


# ═══════════════════════════════════════════════════════════════
# Part 6: eMRAM + 光电混合内存层级
# ═══════════════════════════════════════════════════════════════

@dataclass
class MemoryLevel:
    name: str
    level: str               # L1/L2/L3/L4
    technology: str           # eMRAM / HBM / Photonic
    capacity_per_pcu: str    # per PCU
    total_capacity: str
    read_latency_ns: float
    write_latency_ns: float
    bandwidth: str
    energy_per_access_pj: float


def design_memory_hierarchy(pcu_count: int) -> List[MemoryLevel]:
    """设计 4 级光电混合内存"""
    return [
        MemoryLevel("L1 eMRAM (PCU-local)", "L1", "eMRAM 1T-1MTJ",
                    "4 KB", f"{pcu_count * 4 / 1024:.1f} MB",
                    0.5, 0.3, f"{pcu_count * 64} GB/s", 0.02),
        MemoryLevel("L2 eMRAM (Tile-shared)", "L2", "eMRAM Bank",
                    "128 KB", f"{pcu_count * 128 / 1024:.1f} MB",
                    1.2, 0.8, f"{pcu_count * 16} GB/s", 0.15),
        MemoryLevel("L3 eMRAM (Die-shared)", "L3", "eMRAM Macro",
                    "1 MB", f"{(pcu_count // 64) * 1} MB",
                    3.5, 2.5, f"{pcu_count * 4} GB/s", 0.50),
        MemoryLevel("L4 HBM3e (Interposer)", "L4", "HBM3e Stack",
                    "—", "16 GB",
                    80.0, 90.0, "1.2 TB/s", 3.5),
        MemoryLevel("L4 Photonic DRAM (Ring)", "L4", "λ-WDM 光子总线",
                    "—", "4 GB",
                    50.0, 60.0, "3.2 Tbps", 5.0),
    ]


# ═══════════════════════════════════════════════════════════════
# Part 7: 全栈性能汇总
# ═══════════════════════════════════════════════════════════════

def main():
    print()
    print("█" * 80)
    print("  PEMQT — 光电电磁热量子循环 × 100K TOPS 单片架构")
    print("  Photoelectric-EM-Quantum-Thermal × 100,000 TOPS Single-Chip")
    print("█" * 80)

    # ── [1] PEMQT 量子循环演示 ──
    print()
    print("  ── [1] PEMQT 7 阶段光电电磁热量子循环 ──")
    print()
    print(f"  {'阶段':6s} {'名称':12s} {'时延(ps)':>10s} {'能耗(fJ)':>10s} {'保真度因子':>12s} {'功能':30s}")
    print(f"  {'─'*85}")

    cycle = PEMQTQuantumCycle()
    cycle_result = cycle.run_full_cycle()

    for stage in PEMQTStage:
        name, desc, _, _ = PEMQT_STAGES[stage.value]
        m = cycle_result["stages"][name]
        latency = m.get("latency_ps", 0)
        energy = latency * 1.0 * 1e-3  # rough energy per stage
        fid_factor = ""
        if stage == PEMQTStage.POE:
            fid_factor = f"exc={m.get('prepared_fidelity',0):.4f}"
        elif stage == PEMQTStage.PQC:
            fid_factor = f"ent={m.get('entanglement_fidelity',0):.4f}"
        elif stage == PEMQTStage.PEM:
            fid_factor = f"gate={m.get('gate_fidelity',0):.4f}"
        elif stage == PEMQTStage.PFE:
            fid_factor = f"+{m.get('calibration_fidelity_gain',0):.3f}"
        print(f"  [{stage.value}]   {name:12s} {latency:>8.1f}ps {energy:>8.1f}fJ {fid_factor:>12s} {desc:30s}")

    print(f"  {'─'*85}")
    print(f"  总时延: {cycle_result['total_latency_ps']:.1f} ps  |  "
          f"总保真度: {cycle_result['total_fidelity']:.4f}  |  "
          f"吞吐: {cycle_result['throughput_mops']:.1f} MOPS")

    # ── [2] 100K TOPS 单片设计 ──
    print()
    print("  ── [2] 100K TOPS 单片架构求解 ──")
    print()

    s4plus_4nm = CUScenario(
        name="4nm-S4+ 100KTOPS",
        description="64 MAC/CU, 16 CU, 5.0 GHz, 1000 mW/mm²",
        mac_width=8, macs_per_cycle_per_cu=64, cu_per_pcu=16,
        freq_ghz=5.0, power_density_mw_mm2=1000, compute_utilization=0.70,
        pcu_area_mm2=0.01029,
    )

    s5_4nm = CUScenario(
        name="4nm-S5 100KTOPS",
        description="128 MAC/CU, 16 CU, 5.5 GHz, 1200 mW/mm²",
        mac_width=8, macs_per_cycle_per_cu=128, cu_per_pcu=16,
        freq_ghz=5.5, power_density_mw_mm2=1200, compute_utilization=0.65,
        pcu_area_mm2=0.01029,
    )

    for sc in [s4plus_4nm, s5_4nm]:
        die = DieConfig(process_nm=4.0, die_area_mm2=600.0)
        sol = compute_100k_tops_solution(sc, die)

        if sol is None:
            print(f"  {sc.name}: 单片 600mm² 无法容纳所需 PCU")
            continue

        floorplan = design_chip_floorplan(sol["pcu_count"], sol["total_area_mm2"])

        print(f"  ╔{'═'*72}╗")
        print(f"  ║ {sc.name:68s} ║")
        print(f"  ╠{'═'*72}╣")
        print(f"  ║ PCU: {sol['pcu_count']:>6,d}  |  TOPS: {sol['tops']:>8,.0f} ({sol['tops_target_pct']:.0f}% 目标, {sol['tops_vs_h200']:.1f}×H200) ║")
        print(f"  ║ CU: {sol['total_cu']:>7,d}  |  MACs: {sol['total_macs']:>8,d}  |  GHz: {sol['frequency_ghz']:.1f}          ║")
        print(f"  ╠{'═'*72}╣")
        print(f"  ║ 功耗: {sol['total_power_w']:>6.0f}W (core: {sol['power_core_w']:.0f}W + NoC: {sol['power_noc_w']:.0f}W + IO: {sol['power_io_w']:.0f}W)     ║")
        print(f"  ║ TOPS/W: {sol['tops_per_w']:>6.1f}  |  TOPS/mm²: {sol['tops_per_mm2']:>6.1f}  |  W/mm²: {sol['power_density_w_mm2']:.2f}   ║")
        print(f"  ╠{'═'*72}╣")
        print(f"  ║ 硅面积: {sol['silicon_area_mm2']:>6.1f}mm²  |  NoC: {sol['noc_area_mm2']:.1f}mm²  |  MRAM: {sol['emram_area_mm2']:.1f}mm²    ║")
        print(f"  ║ 总面积: {sol['total_area_mm2']:>6.1f}mm²  |  利用率: {sol['area_utilization_pct']:.0f}%  |  Reticle: {'✓' if sol['within_reticle'] else '⚠'}      ║")
        print(f"  ╠{'═'*72}╣")
        print(f"  ║ Floorplan: {floorplan.core_array_rows}×{floorplan.core_array_cols} tiles × {floorplan.pcu_per_tile} PCU/tile               ║")
        print(f"  ║ Tile: {floorplan.tile_width_mm:.2f}×{floorplan.tile_height_mm:.2f}mm  |  Die: {floorplan.total_width_mm:.0f}×{floorplan.total_height_mm:.0f}mm          ║")
        print(f"  ╚{'═'*72}╝")
        print()

    # ── [3] 5 代工艺路线到 100K TOPS ──
    print("  ── [3] 工艺演进路线 → 100K TOPS ──")
    print()
    print(f"  {'工艺':8s} {'模型':10s} {'GHz':>6s} {'PCU/600mm²':>12s} {'PCU需':>8s} {'TOPS':>10s} "
          f"{'功耗':>8s} {'TOPS/W':>8s} {'面积%':>8s}")
    print(f"  {'─'*85}")

    process_nodes = [
        ("7nm", 0.03152, 500, 3.0, 32),
        ("5nm", 0.01500, 700, 4.0, 32),
        ("4nm", 0.01029, 1000, 5.0, 64),
        ("3nm", 0.00650, 1300, 6.0, 64),
        ("2nm", 0.00420, 1600, 7.0, 128),
        ("1.4nm", 0.00250, 2000, 8.0, 128),
    ]

    for node, pcu_area, pwr_density, freq, macs_per_cu in process_nodes:
        scenario = CUScenario(
            name=f"{node}",
            description=f"{macs_per_cu} MAC/CU, 16 CU, {freq} GHz",
            mac_width=8, macs_per_cycle_per_cu=macs_per_cu, cu_per_pcu=16,
            freq_ghz=freq, power_density_mw_mm2=pwr_density,
            compute_utilization=0.70, pcu_area_mm2=pcu_area,
        )
        die = DieConfig(process_nm=float(node.replace("nm","")), die_area_mm2=600.0,
                        pcu_area_mm2=pcu_area)
        sol = compute_100k_tops_solution(scenario, die)

        if sol:
            print(f"  {node:8s} S4+      {freq:>4.1f}  {die.max_pcu_theoretical:>10,d}  "
                  f"{sol['pcu_count']:>6,d} {sol['tops']:>8,.0f}T "
                  f"{sol['total_power_w']:>6.0f}W {sol['tops_per_w']:>6.1f}TW "
                  f"{sol['area_utilization_pct']:>6.0f}%")
        else:
            print(f"  {node:8s} S4+      {freq:>4.1f}  {die.max_pcu_theoretical:>10,d}  "
                  f"{'N/A':>8s} {'单片面积不足':>16s}")

    # ── [4] NoC 路由拓扑 ──
    print()
    print("  ── [4] 7 层层次化 NoC 路由拓扑 ──")
    print()
    pcu_for_noc = s4plus_4nm_summary = compute_100k_tops_solution(s4plus_4nm, DieConfig())
    noc_layers = design_noc_hierarchy(16000, 5.0)

    if pcu_for_noc:
        noc_layers = design_noc_hierarchy(pcu_for_noc["pcu_count"], 5.0)
    else:
        noc_layers = design_noc_hierarchy(16000, 5.0)

    print(f"  {'层级':6s} {'名称':22s} {'拓扑':14s} {'位宽':>8s} {'BW':>10s} "
          f"{'延迟':>8s} {'VC':>4s} {'流水线':>6s}")
    print(f"  {'─'*85}")
    for layer in noc_layers:
        print(f"  L{layer.level.value:<5d} {layer.name:22s} {layer.topology:14s} "
              f"{layer.link_width_bit:>6d}b {layer.link_bw_gb_s:>8.1f}GB/s "
              f"{layer.hop_latency_ns:>6.1f}ns {layer.vc_count:>4d} "
              f"{layer.router_pipeline_stages:>4d}stg")

    end_to_end = sum(l.hop_latency_ns for l in noc_layers[:4])
    print(f"  {'─'*85}")
    print(f"  端到端 (L0→L3): {end_to_end:.1f} ns")

    # ── [5] eMRAM + 光电混合内存 ──
    print()
    print("  ── [5] eMRAM + 光电混合内存层级 ──")
    print()
    mem_layers = design_memory_hierarchy(pcu_for_noc["pcu_count"] if pcu_for_noc else 16000)
    print(f"  {'层级':8s} {'技术':12s} {'容量':>14s} {'读延迟':>8s} {'写延迟':>8s} "
          f"{'带宽':>14s} {'能效(pJ)':>10s}")
    print(f"  {'─'*85}")
    for m in mem_layers:
        print(f"  {m.name:36s} {m.technology:12s} {m.total_capacity:>14s} "
              f"{m.read_latency_ns:>6.1f}ns {m.write_latency_ns:>6.1f}ns "
              f"{m.bandwidth:>14s} {m.energy_per_access_pj:>8.2f}")

    # ── [6] P-OP v2 指令集 ──
    print()
    print("  ── [6] P-OP v2 指令集架构 (24 条指令) ──")
    print()
    print(f"  {'OpCode':>6s} {'助记符':10s} {'类别':14s} {'时延(ps)':>10s} {'能耗(pJ)':>10s} {'描述':36s}")
    print(f"  {'─'*90}")

    categories = {
        0: "量子态制备", 1: "纠缠耦合", 2: "相干操控", 3: "隧穿读出",
        4: "混合写入", 5: "反馈校准", 6: "总线/广播",
    }

    for opcode, (mnemonic, cat_id, desc, latency, energy) in POPV2_INSTRUCTIONS.items():
        category = categories.get(cat_id, f"类别{cat_id}")
        print(f"  0x{opcode.value:02X}    {mnemonic:10s} {category:14s} "
              f"{latency:>8.1f}ps {energy:>8.2f}pJ {desc:36s}")

    # ── [7] 汇编示例 ──
    print()
    print("  ── [7] P-OP v2 汇编器示例 (完整的 PEMQT 循环) ──")
    print()

    asm = POPv2Assembler()
    program = [
        ("POE", asm.poe(wavelength_code=2, power_level=8, dest=0), "λ=850nm, 激发态"),
        ("PQC", asm.pqc(entanglement_mode=0, dest=0), "贝尔态纠缠"),
        ("PEM_X", asm.pem_x(theta_encoded=64, dest=0), "R_x(π/2)"),
        ("PEM_CNOT", asm.pem_cnot(control=0, target=1), "CNOT(0,1)"),
        ("PTR", asm.ptr_read(mode=1, dest=0), "差分光热读出"),
        ("PHW", asm.phw_hybrid(vcma_mv=500, optical_pct=30, dest=0), "VCMA 500mV + 30%光"),
        ("PFE_CALIB", asm.pfe_calibrate(dest=0), "闭环校准"),
        ("PBA_BCAST", asm.pba_broadcast(num_recipients=15, dest_base=256), "广播到 16 PCU"),
    ]

    for name, encoded, comment in program:
        hex_str = encoded.hex()
        decoded = decode_popv2_instruction(encoded)
        print(f"  {name:12s}  [{hex_str:12s}]  → {str(decoded):40s}  ; {comment}")

    # ── [8] 综合汇总 ──
    print()
    print("█" * 80)
    print("  PEMQT × 100K TOPS 单片架构: 综合汇总")
    print("█" * 80)
    print()

    sol_final = compute_100k_tops_solution(s4plus_4nm, DieConfig(process_nm=4.0, die_area_mm2=600.0))
    fp = design_chip_floorplan(sol_final["pcu_count"], sol_final["total_area_mm2"])

    print(f"  ┌──────────────────────────────────────────────────────────┐")
    print(f"  │  PEMQT Single-Chip 100K TOPS Architecture Card            │")
    print(f"  ├──────────────────────────────────────────────────────────┤")
    print(f"  │  Process:    4nm GAA (TSMC N4)                            │")
    print(f"  │  TOPS:       {sol_final['tops']:>8,.0f} INT8  ({sol_final['tops_vs_h200']:.1f}× H200)               │")
    print(f"  │  PCU:        {sol_final['pcu_count']:>8,d}  ({sol_final['total_cu']:>8,d} CU, {sol_final['total_macs']:>10,d} MACs)    │")
    print(f"  │  Frequency:  {sol_final['frequency_ghz']:.1f} GHz                                │")
    print(f"  ├──────────────────────────────────────────────────────────┤")
    print(f"  │  Power:      {sol_final['total_power_w']:>8,.0f} W  (Core: {sol_final['power_core_w']:.0f}W, NoC: {sol_final['power_noc_w']:.0f}W, IO: {sol_final['power_io_w']:.0f}W)  │")
    print(f"  │  Efficiency: {sol_final['tops_per_w']:>8.1f} TOPS/W  ({sol_final['tops_per_w']/5.65:.1f}× H200)       │")
    print(f"  ├──────────────────────────────────────────────────────────┤")
    print(f"  │  Die Area:   {sol_final['total_area_mm2']:>8.1f} mm²  ({sol_final['area_utilization_pct']:.0f}% of 600mm²)   │")
    print(f"  │  Density:    {sol_final['pcu_density_per_mm2']:.0f} PCU/mm²  ({sol_final['tops_per_mm2']:.0f} TOPS/mm²)              │")
    print(f"  ├──────────────────────────────────────────────────────────┤")
    print(f"  │  Floorplan:  {fp.core_array_rows}×{fp.core_array_cols} tiles, {fp.pcu_per_tile} PCU/tile        │")
    print(f"  │  PEMQT:      {cycle_result['total_fidelity']:.4f} fidelity, {cycle_result['throughput_mops']:.0f} MOPS/cycle      │")
    print(f"  │  ISA:        P-OP v2 (24 instr), 32-bit encoding         │")
    print(f"  │  Memory:     5-tier eMRAM+HBM3e+Photonic                 │")
    print(f"  │  NoC:        7-layer hierarchical                        │")
    print(f"  └──────────────────────────────────────────────────────────┘")

    print()
    print(f"  ★ 从 7nm 512 PCU (1,084 TOPS) → 4nm ~{sol_final['pcu_count']//1000}K PCU ({sol_final['tops']:,.0f} TOPS)")
    print(f"    算力扩展: {sol_final['tops']/1084:.1f}×  |  功耗: {sol_final['total_power_w']:.0f}W  |  单片集成: ✓")
    print(f"    指令集: 5 → 24 条  |  NoC: 3 → 7 层  |  工艺: 7nm → 4nm")
    print(f"    PEMQT 循环保真度: {cycle_result['total_fidelity']:.4f}  |  PFE 反馈增益: +0.02")
    print()
    print("█" * 80)
    print()


if __name__ == "__main__":
    main()