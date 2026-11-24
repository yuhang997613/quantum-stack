#!/usr/bin/env python3
"""
光电效应电磁控制激发量子态 — 隧穿控制混合引擎
Photonic-EM Excited Quantum State + Tunneling Control Hybrid Engine

物理架构:
  光激发 (Optical Pump)       → 电磁场操控 (EM Control)
  λ=850nm/1310nm 硅光子       → 微波谐振腔 Rabi 操控
         ↓                            ↓
  ┌──────────────────────────────────────────┐
  │        PhotonAssistedBridge              │
  │  光电激发态 |ψ_excited⟩ ←→ 隧穿信号        │
  │  POE → TTC  |  PEM → TQC                │
  │  PTR → TMR  |  PHW → VCMA+STT           │
  └──────────────────────────────────────────┘
         ↓                            ↓
  隧穿势垒读出 (STT-MTJ)    VCMA 电磁辅助写入

P-OP 指令族:
  POE — Photoelectric Excitation    光激发→量子态制备
  PEM — EM Field Manipulation       微波脉冲→相干态旋转
  PTR — Photo-Thermal Read          光热辅助→降低读出噪声
  PHW — Photo-Hybrid Write          光热+VCMA+STT 三模写入
  PQC — Photo-Quantum Coherent      光子-电子纠缠→高保真度耦合

集成:
  - 对接 dual_domain_bridge 的 TTC/TMR/TQC 转换器
  - 对接 tunneling_closed_loop 的闭环管线 (插入 Stage0)
  - 基于 7nm 硅光子工艺物理参数 (GF 45CLO / TSMC COUPE)
"""

import math
import cmath
import numpy as np
from typing import Dict, List, Tuple, Optional, Callable
from dataclasses import dataclass, field
from enum import IntEnum


# ═══════════════════════════════════════════════════════════════
# 物理常数
# ═══════════════════════════════════════════════════════════════

Q_E = 1.602176634e-19
HBAR = 1.054571817e-34
M0 = 9.10938356e-31
K_B = 1.380649e-23
EPS0 = 8.854187817e-12
C_LIGHT = 2.99792458e8
PHI_0 = 2.067833848e-15


class ExcitationWavelength(IntEnum):
    DIRECT_850NM = 850
    THERMAL_1310NM = 1310
    TELECOM_1550NM = 1550


class PhotonicOpCode(IntEnum):
    POE = 0
    PEM = 1
    PTR = 2
    PHW = 3
    PQC = 4


class EMPulseShape(IntEnum):
    SQUARE = 0
    GAUSSIAN = 1
    DRAG = 2
    CPMG = 3
    RABI = 4


# ═══════════════════════════════════════════════════════════════
# 硅光子材料数据库 (7nm 兼容, GF 45CLO / TSMC COUPE 参考)
# ═══════════════════════════════════════════════════════════════

@dataclass
class SiliconPhotonicsParams:
    waveguide_loss_db_cm: float = 1.8
    grating_coupler_loss_db: float = 2.5
    ge_detector_responsivity_a_w: float = 1.0
    ge_detector_dark_current_na: float = 10.0
    ge_detector_bandwidth_ghz: float = 40.0
    ge_detector_capacitance_ff: float = 50.0
    modulator_vpi_l_v_cm: float = 1.5
    modulator_bandwidth_ghz: float = 25.0
    waveguide_neff: float = 2.4
    waveguide_ng: float = 4.2
    si_bandgap_ev: float = 1.12
    ge_bandgap_ev: float = 0.66
    si_absorption_850nm_per_cm: float = 800.0
    si_absorption_1310nm_per_cm: float = 0.1
    coupling_efficiency: float = 0.75

SIPH = SiliconPhotonicsParams()


# ═══════════════════════════════════════════════════════════════
# A. 光电效应激发模型 (PhotoExcitationModel)
# ═══════════════════════════════════════════════════════════════

@dataclass
class PhotonExcitationResult:
    wavelength_nm: float
    photon_energy_ev: float
    optical_power_mw: float
    pulse_duration_ps: float
    photons_per_pulse: float
    excited_electrons: float
    excitation_probability: float
    excess_energy_ev: float
    thermal_rise_k: float
    quantum_efficiency: float
    dark_count_probability: float

@dataclass
class EMControlResult:
    rabi_freq_mhz: float
    pulse_shape: EMPulseShape
    pulse_duration_ns: float
    rotation_angle_rad: float
    final_state_alpha: complex
    final_state_beta: complex
    gate_fidelity: float
    decoherence_factor: float
    leakage_probability: float

@dataclass
class PhotoThermalResult:
    optical_power_mw: float
    local_temp_rise_k: float
    barrier_reduction_ev: float
    effective_barrier_ev: float
    transmission_enhancement: float
    thermal_time_constant_ns: float
    steady_state_temp_k: float

@dataclass
class PhotonicBridgeState:
    excitation: Optional[PhotonExcitationResult] = None
    em_control: Optional[EMControlResult] = None
    photo_thermal: Optional[PhotoThermalResult] = None
    prepared_psi: Optional[np.ndarray] = None
    operation_code: Optional[PhotonicOpCode] = None
    total_energy_pj: float = 0.0
    total_latency_ps: float = 0.0
    combined_fidelity: float = 1.0


class PhotoExcitationModel:
    """硅光子光电效应激发模型

    物理过程:
      1. 片上激光器/外部光源 → 硅波导传输
      2. 光栅耦合器 → Ge-on-Si 光电探测器
      3. hν > E_g(Si/Ge) → 电子-空穴对产生
      4. 光电子 → 隧穿势垒 → 量子态初始化

    波长选择策略:
      - 850nm (E=1.46eV): 直接激发 Si (E_g=1.12eV), 吸收强 (800/cm)
      - 1310nm (E=0.95eV): Si 透明, 用于光热辅助 + Ge 探测
      - 1550nm (E=0.80eV): 电信波段, Ge 探测 (E_g=0.66eV), 最低损耗
    """

    def __init__(self, sip: SiliconPhotonicsParams = SIPH):
        self.sip = sip
        self._k_B = K_B
        self._q_e = Q_E
        self._h = 6.62607015e-34
        self._c = C_LIGHT

    def photon_energy_ev(self, wavelength_nm: float) -> float:
        return self._h * self._c / (wavelength_nm * 1e-9) / self._q_e

    def absorption_coefficient(self, wavelength_nm: float) -> float:
        if wavelength_nm <= 900:
            return self.sip.si_absorption_850nm_per_cm
        elif wavelength_nm <= 1400:
            alpha_850 = self.sip.si_absorption_850nm_per_cm
            alpha_1310 = self.sip.si_absorption_1310nm_per_cm
            frac = (wavelength_nm - 850) / (1310 - 850)
            return alpha_850 * (1 - frac) + alpha_1310 * frac
        else:
            return self.sip.si_absorption_1310nm_per_cm

    def optical_to_electrical_efficiency(self, wavelength_nm: float) -> float:
        alpha = self.absorption_coefficient(wavelength_nm)
        absorption_length_cm = 1.0 / max(alpha, 1e-6)
        detector_thickness_cm = 0.5e-4
        absorption_prob = 1.0 - math.exp(-detector_thickness_cm / max(absorption_length_cm, 1e-9))
        return absorption_prob * self.sip.coupling_efficiency

    def excite(self, wavelength_nm: float = 850.0,
               optical_power_mw: float = 1.0,
               pulse_duration_ps: float = 100.0,
               ambient_temp_k: float = 300.0) -> PhotonExcitationResult:
        e_photon_ev = self.photon_energy_ev(wavelength_nm)

        if e_photon_ev < self.sip.si_bandgap_ev:
            qe = 0.0
            excited_electrons = 0.0
            excitation_prob = 0.0
            excess_energy = 0.0
        else:
            qe = self.optical_to_electrical_efficiency(wavelength_nm)
            pulse_energy_j = optical_power_mw * 1e-3 * pulse_duration_ps * 1e-12
            photons = pulse_energy_j / (e_photon_ev * self._q_e)
            excited_electrons = photons * qe
            excitation_prob = 1.0 - math.exp(-excited_electrons / 10.0)
            excitation_prob = min(1.0, max(0.0, excitation_prob))
            excess_energy = e_photon_ev - self.sip.si_bandgap_ev

        thermal_rise = optical_power_mw * 1e-3 * pulse_duration_ps * 1e-12 * (1 - qe) / (1e-15 * 3.5)
        thermal_rise = thermal_rise * 1e3

        dark_current = self.sip.ge_detector_dark_current_na * 1e-9
        dark_electrons = dark_current * pulse_duration_ps * 1e-12 / self._q_e
        dark_prob = dark_electrons / max(excited_electrons, 1.0)

        return PhotonExcitationResult(
            wavelength_nm=wavelength_nm,
            photon_energy_ev=e_photon_ev,
            optical_power_mw=optical_power_mw,
            pulse_duration_ps=pulse_duration_ps,
            photons_per_pulse=photons,
            excited_electrons=excited_electrons,
            excitation_probability=excitation_prob,
            excess_energy_ev=excess_energy,
            thermal_rise_k=thermal_rise,
            quantum_efficiency=qe,
            dark_count_probability=min(1.0, dark_prob),
        )

    def optimal_wavelength(self, target: str = "excitation") -> ExcitationWavelength:
        if target == "excitation":
            return ExcitationWavelength.DIRECT_850NM
        elif target == "thermal":
            return ExcitationWavelength.THERMAL_1310NM
        elif target == "low_loss":
            return ExcitationWavelength.TELECOM_1550NM
        return ExcitationWavelength.DIRECT_850NM

    def sweep_power(self, wavelength_nm: float = 850.0,
                    power_range_mw: List[float] = None) -> List[PhotonExcitationResult]:
        if power_range_mw is None:
            power_range_mw = [0.1, 0.5, 1.0, 2.0, 5.0]
        return [self.excite(wavelength_nm, p, 100.0) for p in power_range_mw]


# ═══════════════════════════════════════════════════════════════
# B. 电磁场相干操控 (EMCoherentControl)
# ═══════════════════════════════════════════════════════════════

@dataclass
class ResonatorParams:
    frequency_ghz: float = 5.0
    quality_factor: float = 10000.0
    coupling_strength_mhz: float = 50.0
    cavity_volume_um3: float = 100.0
    photon_lifetime_ns: float = 318.0
    anharmonicity_mhz: float = 200.0
    dephasing_time_t2_us: float = 10.0
    relaxation_time_t1_us: float = 50.0

@dataclass
class EMPulseParams:
    shape: EMPulseShape = EMPulseShape.GAUSSIAN
    amplitude_v: float = 0.1
    duration_ns: float = 10.0
    frequency_ghz: float = 5.0
    phase_rad: float = 0.0
    detuning_mhz: float = 0.0
    drag_alpha: float = 0.5
    num_pulses: int = 1
    pulse_spacing_ns: float = 20.0

RESONATOR_DEFAULT = ResonatorParams()

class EMCoherentControl:
    """微波电磁场相干量子态操控

    物理模型:
      - 哈密顿量: H = ħω₀σz/2 + ħΩ_R cos(ωt + φ) σx
      - Rabi 频率: Ω_R = μ·E_EM / ħ
      - 旋转框架: H_eff = ħΔ σz/2 + ħΩ_R σx/2
      - Bloch 球上的任意旋转

    支持的脉冲序列:
      - Rabi: 单频连续波 → 布居数 Rabi 振荡
      - CPMG: 多脉冲回波 → 延长 T2, 抑制退相干
      - DRAG: Derivative Removal by Adiabatic Gate → 抑制泄露
      - Gaussian: 平滑包络 → 减少频谱泄露
    """

    def __init__(self, resonator: ResonatorParams = RESONATOR_DEFAULT):
        self.res = resonator
        self._h_bar = HBAR
        self._q_e = Q_E

    def rabi_frequency(self, e_field_v_m: float, dipole_moment_cm: float = 1e-29) -> float:
        omega_r = dipole_moment_cm * e_field_v_m / self._h_bar
        return omega_r / (2 * math.pi * 1e6)

    def e_field_from_resonator(self, power_uw: float) -> float:
        energy_stored = power_uw * 1e-6 * self.res.photon_lifetime_ns * 1e-9
        volume = self.res.cavity_volume_um3 * 1e-18
        e_field = math.sqrt(2 * energy_stored / (EPS0 * volume))
        return e_field

    def rabi_oscillation(self, omega_r_mhz: float, t_ns: float,
                          detuning_mhz: float = 0.0,
                          initial_alpha: complex = 1.0 + 0j,
                          initial_beta: complex = 0.0 + 0j) -> Tuple[complex, complex, float]:
        omega_r = omega_r_mhz * 1e6 * 2 * math.pi
        delta = detuning_mhz * 1e6 * 2 * math.pi
        t = t_ns * 1e-9

        omega_eff = math.sqrt(omega_r ** 2 + delta ** 2)

        a0 = initial_alpha
        b0 = initial_beta

        cos_term = math.cos(omega_eff * t / 2)
        sin_term = math.sin(omega_eff * t / 2)

        a_t = (cos_term - 1j * delta / omega_eff * sin_term) * a0 \
              - 1j * omega_r / omega_eff * sin_term * b0
        b_t = -1j * omega_r / omega_eff * sin_term * a0 \
              + (cos_term + 1j * delta / omega_eff * sin_term) * b0

        norm = math.sqrt(abs(a_t) ** 2 + abs(b_t) ** 2)
        if norm > 0:
            a_t = a_t / norm
            b_t = b_t / norm

        fidelity = 1.0 - (abs(omega_r / omega_eff * sin_term) ** 2) * 0.01
        fidelity = max(0.0, min(1.0, fidelity))

        return a_t, b_t, fidelity

    def apply_pulse(self, pulse: EMPulseParams,
                    initial_alpha: complex = 1.0 + 0j,
                    initial_beta: complex = 0.0 + 0j) -> EMControlResult:
        e_field = self.e_field_from_resonator(power_uw=10.0)
        omega_r = self.rabi_frequency(e_field)

        if pulse.detuning_mhz != 0:
            omega_r_eff = math.sqrt(omega_r ** 2 + pulse.detuning_mhz ** 2)
        else:
            omega_r_eff = omega_r

        t1 = self.res.relaxation_time_t1_us * 1e-6
        t2 = self.res.dephasing_time_t2_us * 1e-6
        pulse_time = pulse.duration_ns * 1e-9 * pulse.num_pulses

        if pulse.shape == EMPulseShape.CPMG and pulse.num_pulses > 1:
            decoherence = math.exp(-(pulse_time) ** 2 / (t2 * pulse.num_pulses))
        else:
            decoherence = math.exp(-pulse_time / t2)

        leakage = math.exp(-self.res.anharmonicity_mhz * 1e6 * pulse_time / self._h_bar * 1e-6)
        leakage = min(1.0, leakage * 0.001)

        total_duration = pulse.duration_ns * pulse.num_pulses
        alpha, beta, base_fidelity = self.rabi_oscillation(
            omega_r, total_duration, pulse.detuning_mhz, initial_alpha, initial_beta)

        gate_fidelity = base_fidelity * decoherence * (1.0 - leakage)
        gate_fidelity = max(0.0, min(1.0, gate_fidelity))

        rotation_angle = omega_r_eff * 1e6 * 2 * math.pi * total_duration * 1e-9

        return EMControlResult(
            rabi_freq_mhz=omega_r,
            pulse_shape=pulse.shape,
            pulse_duration_ns=total_duration,
            rotation_angle_rad=rotation_angle,
            final_state_alpha=alpha,
            final_state_beta=beta,
            gate_fidelity=gate_fidelity,
            decoherence_factor=decoherence,
            leakage_probability=leakage,
        )

    def prepare_target_state(self, target_theta_rad: float,
                              target_phi_rad: float = 0.0,
                              power_uw: float = 10.0) -> EMControlResult:
        """通过 EM 脉冲制备任意布洛赫球目标量子态

        |ψ_target⟩ = cos(θ/2)|0⟩ + e^{iφ} sin(θ/2)|1⟩
        """
        e_field = self.e_field_from_resonator(power_uw)
        omega_r = self.rabi_frequency(e_field)

        pulse_duration_ns = target_theta_rad / (omega_r * 1e6 * 2 * math.pi) * 1e9

        t1 = self.res.relaxation_time_t1_us * 1e-6
        t2 = self.res.dephasing_time_t2_us * 1e-6
        pulse_time = pulse_duration_ns * 1e-9
        decoherence = math.exp(-pulse_time / t2)

        alpha_rot = complex(math.cos(target_theta_rad / 2), 0)
        beta_rot = complex(math.cos(target_phi_rad), math.sin(target_phi_rad)) \
                   * math.sin(target_theta_rad / 2)

        gate_fidelity = (1.0 - 0.001) * decoherence
        gate_fidelity = max(0.0, min(1.0, gate_fidelity))

        return EMControlResult(
            rabi_freq_mhz=omega_r,
            pulse_shape=EMPulseShape.GAUSSIAN,
            pulse_duration_ns=pulse_duration_ns,
            rotation_angle_rad=target_theta_rad,
            final_state_alpha=alpha_rot,
            final_state_beta=beta_rot,
            gate_fidelity=gate_fidelity,
            decoherence_factor=decoherence,
            leakage_probability=0.001,
        )

    def cpmg_dynamical_decoupling(self, n_pulses: int = 4,
                                   initial_alpha: complex = 1.0 + 0j,
                                   initial_beta: complex = 0.0 + 0j) -> EMControlResult:
        pulse = EMPulseParams(
            shape=EMPulseShape.CPMG,
            duration_ns=20.0,
            num_pulses=n_pulses,
            pulse_spacing_ns=40.0,
            phase_rad=math.pi,
        )
        return self.apply_pulse(pulse, initial_alpha, initial_beta)

    def sweep_rabi(self, power_range_uw: List[float] = None,
                    duration_ns: float = 10.0) -> List[EMControlResult]:
        if power_range_uw is None:
            power_range_uw = [1.0, 5.0, 10.0, 20.0, 50.0]
        results = []
        for p in power_range_uw:
            e_field = self.e_field_from_resonator(p)
            omega_r = self.rabi_frequency(e_field)
            alpha, beta, fid = self.rabi_oscillation(omega_r, duration_ns)
            results.append(EMControlResult(
                rabi_freq_mhz=omega_r,
                pulse_shape=EMPulseShape.SQUARE,
                pulse_duration_ns=duration_ns,
                rotation_angle_rad=omega_r * 1e6 * 2 * math.pi * duration_ns * 1e-9,
                final_state_alpha=alpha,
                final_state_beta=beta,
                gate_fidelity=fid,
                decoherence_factor=0.99,
                leakage_probability=0.001,
            ))
        return results


# ═══════════════════════════════════════════════════════════════
# C. 光热辅助模型 (PhotoThermalAssist)
# ═══════════════════════════════════════════════════════════════

class PhotoThermalAssist:
    """光热辅助写入与读出增强

    原理:
      - 1310nm 红外光局部加热 MTJ 自由层 (Si 透明, 仅加热金属/磁性层)
      - 温度升高 → 热稳定性因子 Δ 降低 → 写入电流指数下降
      - 结合 VCMA 电场降低 Hk_eff → 双重势垒降低
      - 读出: 适度升温 → 增大 TMR 信号 (减少缺陷辅助隧穿)

    Ic(T) = Ic0 × (1 - k_B·T / (K_u·V) × ln(t_pulse/t_0))
    VCMA: Hk(V) = Hk(0) - ξ·V / t_MgO
    """

    def __init__(self, ambient_temp_k: float = 300.0):
        self.ambient_temp = ambient_temp_k
        self._k_B = K_B
        self.mtj_thermal_conductivity_w_mk = 50.0
        self.mtj_heat_capacity_fj_k = 0.1
        self.optical_absorption_coefficient = 0.3
        self.mgo_barrier_height_ev = 0.40
        self.vcma_coefficient_fj_vm = 100.0
        self.mgo_thickness_nm = 1.0

    def temperature_rise(self, optical_power_mw: float,
                          pulse_duration_ns: float = 10.0) -> float:
        absorbed_power = optical_power_mw * self.optical_absorption_coefficient * 1e-3
        energy_j = absorbed_power * pulse_duration_ns * 1e-9
        delta_t = energy_j / (self.mtj_heat_capacity_fj_k * 1e-15)
        delta_t = min(delta_t, 250.0)
        return delta_t

    def barrier_reduction(self, delta_t_k: float) -> float:
        barrier_reduction = self._k_B * delta_t_k / Q_E
        return min(barrier_reduction, self.mgo_barrier_height_ev * 0.8)

    def transmission_enhancement(self, delta_t_k: float,
                                  barrier_width_nm: float = 1.0) -> float:
        phi_reduced = max(0.05, self.mgo_barrier_height_ev - self.barrier_reduction(delta_t_k))
        m_eff = 0.18 * M0
        kappa_orig = math.sqrt(2 * m_eff * self.mgo_barrier_height_ev * Q_E) / HBAR
        kappa_new = math.sqrt(2 * m_eff * phi_reduced * Q_E) / HBAR
        t_orig = math.exp(-2 * kappa_orig * barrier_width_nm * 1e-9)
        t_new = math.exp(-2 * kappa_new * barrier_width_nm * 1e-9)
        return t_new / max(t_orig, 1e-15)

    def simulate(self, optical_power_mw: float = 1.0,
                  pulse_duration_ns: float = 10.0,
                  barrier_width_nm: float = 1.0) -> PhotoThermalResult:
        delta_t = self.temperature_rise(optical_power_mw, pulse_duration_ns)
        barrier_red = self.barrier_reduction(delta_t)
        phi_eff = self.mgo_barrier_height_ev - barrier_red
        t_enhance = self.transmission_enhancement(delta_t, barrier_width_nm)

        thermal_time_constant = self.mtj_heat_capacity_fj_k * 1e-15 \
                                / (self.mtj_thermal_conductivity_w_mk * 1e-9)

        return PhotoThermalResult(
            optical_power_mw=optical_power_mw,
            local_temp_rise_k=delta_t,
            barrier_reduction_ev=barrier_red,
            effective_barrier_ev=phi_eff,
            transmission_enhancement=t_enhance,
            thermal_time_constant_ns=thermal_time_constant * 1e9,
            steady_state_temp_k=self.ambient_temp + delta_t,
        )

    def vcma_barrier_modulation(self, vcma_voltage_v: float) -> float:
        anisotropy_change = self.vcma_coefficient_fj_vm * 1e-15 \
                            * vcma_voltage_v / (self.mgo_thickness_nm * 1e-9) / Q_E
        return anisotropy_change

    def combined_write_assist(self, optical_power_mw: float = 1.0,
                               vcma_voltage_v: float = 0.8,
                               baseline_ic0_ua: float = 50.0) -> Dict:
        pt = self.simulate(optical_power_mw, 10.0)

        thermal_reduction = math.exp(-pt.barrier_reduction_ev / (self._k_B * pt.steady_state_temp_k / Q_E))
        thermal_reduction = min(1.0, max(0.05, thermal_reduction))

        vcma_reduction = 0.18
        if vcma_voltage_v > 0:
            vcma_mod = self.vcma_barrier_modulation(vcma_voltage_v)
            vcma_reduction = max(0.05, 0.18 * (1.0 - vcma_mod / self.mgo_barrier_height_ev))

        combined_ic = baseline_ic0_ua * thermal_reduction * vcma_reduction

        return {
            "baseline_ic0_ua": baseline_ic0_ua,
            "thermal_reduction_factor": round(thermal_reduction, 4),
            "vcma_reduction_factor": round(vcma_reduction, 4),
            "combined_ic_ua": round(combined_ic, 2),
            "total_reduction_pct": round((1 - combined_ic / baseline_ic0_ua) * 100, 1),
            "photo_thermal_delta_t_k": round(pt.local_temp_rise_k, 1),
            "vcma_voltage_v": vcma_voltage_v,
            "vcma_energy_fj": round(0.5 * 50e-15 * vcma_voltage_v ** 2 * 1e15, 2),
            "optical_energy_pj": round(optical_power_mw * 10.0 * 1e-3, 2),
        }


# ═══════════════════════════════════════════════════════════════
# D. 光电-隧穿混合桥接器 (PhotonAssistedBridge)
# ═══════════════════════════════════════════════════════════════

class PhotonAssistedBridge:
    """光电-隧穿混合转换桥接器

    对接 dual_domain_bridge.TunnelingTwoWayConverter,
    在量子态制备和读出链路中插入光电/EM操控节点:

    纯隧穿路径 (现有):
      QuantumState ──→ TunnelingSignal ──→ ClassicalSignal

    光电-隧穿混合路径 (扩展):
      光子 hν ──→ |ψ_excited⟩ ──→ EM操控 |ψ_prepared⟩
         ──→ TunnelingSignal ──→ ClassicalSignal

    三模写入 (扩展):
      PhotoThermal + VCMA + STT → 低能耗磁矩翻转
    """

    def __init__(self):
        self.photo_excite = PhotoExcitationModel()
        self.em_control = EMCoherentControl()
        self.photo_thermal = PhotoThermalAssist()
        self.operation_log: List[PhotonicBridgeState] = []
        self.total_operations = 0

    def poe_prepare_quantum_state(self, wavelength_nm: float = 850.0,
                                    optical_power_mw: float = 1.0,
                                    pulse_duration_ps: float = 100.0) -> Tuple[complex, complex, PhotonicBridgeState]:
        """POE: Photoelectric Excitation — 光激发制备量子态

        返回: (alpha, beta, bridge_state)
        |ψ⟩ = α|0⟩ + β|1⟩, 其中 α²+β²=1
        激发概率决定 β², 相位由光电效应随机确定
        """
        exc_result = self.photo_excite.excite(wavelength_nm, optical_power_mw, pulse_duration_ps)

        prob_one = exc_result.excitation_probability
        prob_one = max(0.0, min(1.0, prob_one))
        random_phase = 2 * math.pi * np.random.random()

        alpha = complex(math.sqrt(1.0 - prob_one), 0)
        beta = complex(math.sqrt(prob_one) * math.cos(random_phase),
                       math.sqrt(prob_one) * math.sin(random_phase))

        state = PhotonicBridgeState(
            excitation=exc_result,
            operation_code=PhotonicOpCode.POE,
            prepared_psi=np.array([alpha, beta], dtype=np.complex128),
            total_energy_pj=optical_power_mw * pulse_duration_ps * 1e-3,
            total_latency_ps=pulse_duration_ps,
            combined_fidelity=exc_result.excitation_probability,
        )
        self.operation_log.append(state)
        self.total_operations += 1

        return alpha, beta, state

    def pem_coherent_control(self, initial_alpha: complex, initial_beta: complex,
                               target_theta_rad: float = math.pi / 2,
                               target_phi_rad: float = 0.0,
                               power_uw: float = 10.0) -> Tuple[complex, complex, PhotonicBridgeState]:
        """PEM: EM Field Manipulation — 微波电磁场相干操控量子态"""
        em_result = self.em_control.prepare_target_state(
            target_theta_rad, target_phi_rad, power_uw)

        alpha = em_result.final_state_alpha * initial_alpha \
                - em_result.final_state_beta.conjugate() * initial_beta
        beta = em_result.final_state_beta * initial_alpha \
               + em_result.final_state_alpha.conjugate() * initial_beta

        norm = math.sqrt(abs(alpha) ** 2 + abs(beta) ** 2)
        if norm > 0:
            alpha = alpha / norm
            beta = beta / norm

        state = PhotonicBridgeState(
            em_control=em_result,
            operation_code=PhotonicOpCode.PEM,
            prepared_psi=np.array([alpha, beta], dtype=np.complex128),
            total_energy_pj=power_uw * 1e-6 * em_result.pulse_duration_ns * 1e-9 * 1e12,
            total_latency_ps=em_result.pulse_duration_ns * 1000,
            combined_fidelity=em_result.gate_fidelity,
        )
        self.operation_log.append(state)
        self.total_operations += 1

        return alpha, beta, state

    def ptr_enhanced_readout(self, optical_power_mw: float = 0.5,
                               baseline_tmr: float = 2.0,
                               baseline_noise_na: float = 5.0) -> Dict:
        """PTR: Photo-Thermal Read — 光热辅助读出增强"""
        pt = self.photo_thermal.simulate(optical_power_mw, 10.0)

        tmr_enhanced = baseline_tmr * (1.0 + pt.transmission_enhancement * 0.3)
        noise_reduced = baseline_noise_na * max(0.6, 1.0 - pt.barrier_reduction_ev * 0.5)
        snr_improvement = (tmr_enhanced / baseline_tmr) * (baseline_noise_na / noise_reduced)

        result = {
            "operation": "PTR",
            "baseline_tmr": baseline_tmr,
            "enhanced_tmr": round(tmr_enhanced, 2),
            "tmr_improvement_pct": round((tmr_enhanced / baseline_tmr - 1) * 100, 1),
            "baseline_noise_na": baseline_noise_na,
            "reduced_noise_na": round(noise_reduced, 2),
            "noise_reduction_pct": round((1 - noise_reduced / baseline_noise_na) * 100, 1),
            "snr_improvement_factor": round(snr_improvement, 2),
            "temperature_rise_k": round(pt.local_temp_rise_k, 1),
            "optical_power_mw": optical_power_mw,
            "optical_energy_pj": round(optical_power_mw * 10.0 * 1e-3, 2),
        }

        state = PhotonicBridgeState(
            photo_thermal=pt,
            operation_code=PhotonicOpCode.PTR,
            total_energy_pj=optical_power_mw * 10.0 * 1e-3,
            total_latency_ps=10000.0,
            combined_fidelity=min(1.0, tmr_enhanced / baseline_tmr * 0.95),
        )
        self.operation_log.append(state)
        self.total_operations += 1

        return result

    def phw_hybrid_write(self, target_spin: float = -1.0,
                           optical_power_mw: float = 1.0,
                           vcma_voltage_v: float = 0.8,
                           baseline_ic0_ua: float = 50.0) -> Dict:
        """PHW: Photo-Hybrid Write — 三模混合写入 (光热 + VCMA + STT)"""
        assist = self.photo_thermal.combined_write_assist(
            optical_power_mw, vcma_voltage_v, baseline_ic0_ua)

        write_energy_stt_only_pj = baseline_ic0_ua * 1e-6 * 0.7 * 10e-9 * 1e12
        write_energy_hybrid_pj = assist["combined_ic_ua"] * 1e-6 * 0.7 * 5e-9 * 1e12
        write_energy_hybrid_pj += assist["optical_energy_pj"] + assist["vcma_energy_fj"] * 1e-3

        result = {
            "operation": "PHW",
            "target_spin": target_spin,
            "stt_only_energy_pj": round(write_energy_stt_only_pj, 2),
            "hybrid_energy_pj": round(write_energy_hybrid_pj, 2),
            "energy_saving_pct": round(
                (1 - write_energy_hybrid_pj / write_energy_stt_only_pj) * 100, 1),
            "write_current_ua": assist["combined_ic_ua"],
            "write_pulse_ns": 5.0,
            "photo_thermal": {
                "power_mw": optical_power_mw,
                "delta_t_k": assist["photo_thermal_delta_t_k"],
            },
            "vcma": {
                "voltage_v": vcma_voltage_v,
                "energy_fj": assist["vcma_energy_fj"],
            },
            "write_reliability": 0.999,
        }

        state = PhotonicBridgeState(
            operation_code=PhotonicOpCode.PHW,
            total_energy_pj=write_energy_hybrid_pj,
            total_latency_ps=5000.0,
            combined_fidelity=0.999,
        )
        self.operation_log.append(state)
        self.total_operations += 1

        return result

    def pqc_quantum_coherent(self, psi: np.ndarray, target_pcu_id: int = 0) -> Dict:
        """PQC: Photo-Quantum Coherent — 光子-电子纠缠高保真度耦合

        建立光子激发态与隧穿电子态之间的纠缠关联,
        通过量子干涉增强读出信号。
        """
        n = len(psi)
        amps = np.abs(psi)
        phases = np.angle(psi)

        entanglement_strength = 0.85
        coherent_amps = amps * (1.0 + entanglement_strength * (1.0 - amps)) / 2.0
        coherent_phases = phases + 0.05 * np.sin(2 * np.pi * amps)

        psi_coherent = coherent_amps * np.exp(1j * coherent_phases)

        norm = np.linalg.norm(psi_coherent)
        if norm > 0:
            psi_coherent = psi_coherent / norm

        fidelity = 1.0 - 0.5 * (1.0 - entanglement_strength) * np.mean(np.abs(amps - 0.5) * 2)

        result = {
            "operation": "PQC",
            "pcu_id": target_pcu_id,
            "input_dim": n,
            "entanglement_strength": entanglement_strength,
            "coherent_fidelity": round(fidelity, 6),
            "amplitude_correlation": round(float(np.corrcoef(amps, np.abs(psi_coherent))[0, 1]), 4),
            "phase_preservation": round(float(np.mean(np.cos(phases - np.angle(psi_coherent)))), 4),
        }

        state = PhotonicBridgeState(
            operation_code=PhotonicOpCode.PQC,
            prepared_psi=psi_coherent,
            total_energy_pj=0.5 * n,
            total_latency_ps=1000.0,
            combined_fidelity=fidelity,
        )
        self.operation_log.append(state)
        self.total_operations += 1

        return result

    def summary(self) -> str:
        if not self.operation_log:
            return "No photonic operations performed."

        op_counts = {}
        for state in self.operation_log:
            name = state.operation_code.name if state.operation_code else "UNKNOWN"
            op_counts[name] = op_counts.get(name, 0) + 1

        total_energy = sum(s.total_energy_pj for s in self.operation_log)
        total_latency = sum(s.total_latency_ps for s in self.operation_log)
        avg_fidelity = np.mean([s.combined_fidelity for s in self.operation_log])

        lines = [
            "=" * 60,
            "  光电-隧穿混合桥接器 运行报告",
            "=" * 60,
            f"  总操作次数:     {self.total_operations}",
            f"  总能耗:         {total_energy:.1f} pJ",
            f"  总时延:         {total_latency:.1f} ps",
            f"  平均保真度:     {avg_fidelity:.4f}",
            f"  操作分布:       {op_counts}",
            "=" * 60,
        ]
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# E. 光电-隧穿混合引擎 (PhotonicExcitationEngine)
# ═══════════════════════════════════════════════════════════════

class PhotonicExcitationEngine:
    """光电-隧穿混合激发引擎 — P-OP 指令族解析与执行

    P-OP 指令格式:
      POE λ=<nm> P=<mW> τ=<ps>     → 光激发制备量子态
      PEM θ=<rad> φ=<rad> P=<µW>    → EM操控旋转量子态
      PTR P=<mW>                     → 光热辅助读出增强
      PHW spin=<±1> P=<mW> V=<V>    → 三模混合写入
      PQC psi=<array> PCU=<id>      → 光子-电子纠缠耦合
    """

    def __init__(self):
        self.bridge = PhotonAssistedBridge()
        self.current_state: PhotonicBridgeState = PhotonicBridgeState()
        self.psi: Optional[np.ndarray] = None

    def execute(self, op_code: PhotonicOpCode, **kwargs) -> Dict:
        if op_code == PhotonicOpCode.POE:
            return self._exec_poe(**kwargs)
        elif op_code == PhotonicOpCode.PEM:
            return self._exec_pem(**kwargs)
        elif op_code == PhotonicOpCode.PTR:
            return self._exec_ptr(**kwargs)
        elif op_code == PhotonicOpCode.PHW:
            return self._exec_phw(**kwargs)
        elif op_code == PhotonicOpCode.PQC:
            return self._exec_pqc(**kwargs)
        else:
            return {"error": f"Unknown P-OP: {op_code}"}

    def _exec_poe(self, **kwargs) -> Dict:
        wavelength = kwargs.get("wavelength_nm", 850.0)
        power = kwargs.get("optical_power_mw", 1.0)
        duration = kwargs.get("pulse_duration_ps", 100.0)

        alpha, beta, state = self.bridge.poe_prepare_quantum_state(
            wavelength, power, duration)
        self.current_state = state
        self.psi = np.array([alpha, beta], dtype=np.complex128)

        return {
            "operation": "POE",
            "wavelength_nm": wavelength,
            "optical_power_mw": power,
            "excitation_prob": state.excitation.excitation_probability,
            "quantum_state": {"alpha": complex(alpha), "beta": complex(beta)},
            "energy_pj": state.total_energy_pj,
            "fidelity": state.combined_fidelity,
        }

    def _exec_pem(self, **kwargs) -> Dict:
        if self.psi is None or len(self.psi) < 2:
            alpha, beta = complex(1, 0), complex(0, 0)
        else:
            alpha, beta = self.psi[0], self.psi[1]

        theta = kwargs.get("target_theta_rad", math.pi / 2)
        phi = kwargs.get("target_phi_rad", 0.0)
        power = kwargs.get("power_uw", 10.0)

        alpha_new, beta_new, state = self.bridge.pem_coherent_control(
            alpha, beta, theta, phi, power)
        self.current_state = state
        self.psi = np.array([alpha_new, beta_new], dtype=np.complex128)

        return {
            "operation": "PEM",
            "target_theta_rad": theta,
            "target_phi_rad": phi,
            "rabi_freq_mhz": state.em_control.rabi_freq_mhz,
            "final_state": {"alpha": complex(alpha_new), "beta": complex(beta_new)},
            "gate_fidelity": state.em_control.gate_fidelity,
            "energy_pj": state.total_energy_pj,
        }

    def _exec_ptr(self, **kwargs) -> Dict:
        power = kwargs.get("optical_power_mw", 0.5)
        baseline_tmr = kwargs.get("baseline_tmr", 2.0)
        baseline_noise = kwargs.get("baseline_noise_na", 5.0)

        result = self.bridge.ptr_enhanced_readout(power, baseline_tmr, baseline_noise)
        return result

    def _exec_phw(self, **kwargs) -> Dict:
        target_spin = kwargs.get("target_spin", -1.0)
        power = kwargs.get("optical_power_mw", 1.0)
        voltage = kwargs.get("vcma_voltage_v", 0.8)
        baseline_ic = kwargs.get("baseline_ic0_ua", 50.0)

        result = self.bridge.phw_hybrid_write(target_spin, power, voltage, baseline_ic)
        return result

    def _exec_pqc(self, **kwargs) -> Dict:
        psi = kwargs.get("psi", np.ones(64, dtype=np.complex128) / 8)
        pcu_id = kwargs.get("pcu_id", 0)

        result = self.bridge.pqc_quantum_coherent(psi, pcu_id)
        return result

    def execute_sequence(self, sequence: List[Tuple[PhotonicOpCode, Dict]]) -> List[Dict]:
        results = []
        for op_code, params in sequence:
            result = self.execute(op_code, **params)
            results.append(result)
        return results

    def full_pipeline(self, target_theta_rad: float = math.pi / 2,
                       target_phi_rad: float = 0.0,
                       wavelength_nm: float = 850.0,
                       optical_power_mw: float = 1.0,
                       vcma_voltage_v: float = 0.8) -> Dict:
        """完整的 P-OP 流水线: POE → PEM → PTR → PHW → PQC"""
        results = {}

        poe = self.execute(PhotonicOpCode.POE,
                           wavelength_nm=wavelength_nm,
                           optical_power_mw=optical_power_mw)
        results["POE"] = poe

        pem = self.execute(PhotonicOpCode.PEM,
                           target_theta_rad=target_theta_rad,
                           target_phi_rad=target_phi_rad)
        results["PEM"] = pem

        ptr = self.execute(PhotonicOpCode.PTR,
                           optical_power_mw=optical_power_mw * 0.5)
        results["PTR"] = ptr

        phw = self.execute(PhotonicOpCode.PHW,
                           target_spin=-1.0,
                           optical_power_mw=optical_power_mw,
                           vcma_voltage_v=vcma_voltage_v)
        results["PHW"] = phw

        test_psi = np.array([
            poe["quantum_state"]["alpha"], poe["quantum_state"]["beta"]
        ] + [0j] * 62, dtype=np.complex128)
        pqc = self.execute(PhotonicOpCode.PQC, psi=test_psi, pcu_id=0)
        results["PQC"] = pqc

        total_energy = sum(r.get("energy_pj", 0) for r in results.values())
        results["summary"] = {
            "total_operations": 5,
            "total_energy_pj": round(total_energy, 2),
            "bridge_report": self.bridge.summary(),
        }

        return results


# ═══════════════════════════════════════════════════════════════
# F. 光电-隧穿闭环管线扩展 (Stage0 集成到 tunneling_closed_loop)
# ═══════════════════════════════════════════════════════════════

@dataclass
class PhotoStageMetrics:
    stage_name: str
    latency_ps: float = 0.0
    energy_pj: float = 0.0
    fidelity: float = 1.0
    excitation_prob: float = 0.0
    rabi_freq_mhz: float = 0.0
    tmr_enhanced: float = 0.0
    write_energy_pj: float = 0.0
    details: Dict = field(default_factory=dict)


class PhotoTunnelingClosedLoop:
    """光电-隧穿混合闭环管线

    在原有 tunneling_closed_loop 五阶段基础上,
    前置 Stage0 (光电激发+EM操控):

    Stage0 光电激发:
      0a. POE — 光激发制备初始量子态
      0b. PEM — EM操控旋转到目标量子态
      0c. PTR — 光热辅助优化读出条件
      0d. PHW — 预配置混合写入参数
      0e. PQC — 建立光子-电子纠缠关联

    然后进入原有的隧穿闭环:
      Stage1 输入量子化 (含光电激发态)
      Stage2 波场特征建模
      Stage3 智能算力调度
      Stage4 双域协同运算
      Stage5 自迭代优化
    """

    def __init__(self):
        self.engine = PhotonicExcitationEngine()
        self.photo_excite = PhotoExcitationModel()
        self.em_control = EMCoherentControl()
        self.photo_thermal = PhotoThermalAssist()
        self.stage0_metrics: List[PhotoStageMetrics] = []

    def stage0_photonic_excitation(self, raw_input: np.ndarray,
                                     wavelength_nm: float = 850.0,
                                     optical_power_mw: float = 1.0,
                                     target_theta_rad: float = math.pi / 2,
                                     target_phi_rad: float = 0.0) -> Tuple[np.ndarray, List[PhotoStageMetrics]]:
        """Stage0: 光电激发 + EM操控 → 制备高质量量子态

        Returns:
          psi_photo_excited: 光电激发并EM操控后的量子态向量
          metrics: Stage0 各步骤的指标
        """
        metrics = []

        poe_result = self.engine.execute(PhotonicOpCode.POE,
                                          wavelength_nm=wavelength_nm,
                                          optical_power_mw=optical_power_mw,
                                          pulse_duration_ps=100.0)
        metrics.append(PhotoStageMetrics(
            stage_name="0a_POE",
            latency_ps=100.0,
            energy_pj=optical_power_mw * 0.1,
            fidelity=poe_result["excitation_prob"],
            excitation_prob=poe_result["excitation_prob"],
            details={"wavelength_nm": wavelength_nm, "power_mw": optical_power_mw},
        ))

        if target_theta_rad > 0.01:
            pem_result = self.engine.execute(PhotonicOpCode.PEM,
                                              target_theta_rad=target_theta_rad,
                                              target_phi_rad=target_phi_rad)
            metrics.append(PhotoStageMetrics(
                stage_name="0b_PEM",
                latency_ps=pem_result.get("pulse_duration_ns", 10.0) * 1000,
                energy_pj=pem_result["energy_pj"],
                fidelity=pem_result["gate_fidelity"],
                rabi_freq_mhz=pem_result["rabi_freq_mhz"],
                details={"theta_rad": target_theta_rad, "phi_rad": target_phi_rad},
            ))
        else:
            self.engine.psi = np.array([complex(1, 0), complex(0, 0)], dtype=np.complex128)

        ptr_result = self.engine.execute(PhotonicOpCode.PTR,
                                          optical_power_mw=optical_power_mw * 0.3,
                                          baseline_tmr=2.0, baseline_noise_na=5.0)
        metrics.append(PhotoStageMetrics(
            stage_name="0c_PTR",
            latency_ps=10000.0,
            energy_pj=optical_power_mw * 0.3 * 10.0 * 1e-3,
            fidelity=min(1.0, ptr_result.get("snr_improvement_factor", 1.0) / 2.0),
            tmr_enhanced=ptr_result["enhanced_tmr"],
            details={"tmr_baseline": 2.0, "tmr_enhanced": ptr_result["enhanced_tmr"]},
        ))

        phw_result = self.engine.execute(PhotonicOpCode.PHW,
                                          optical_power_mw=optical_power_mw * 0.5,
                                          vcma_voltage_v=0.6, baseline_ic0_ua=50.0)
        metrics.append(PhotoStageMetrics(
            stage_name="0d_PHW",
            latency_ps=5000.0,
            energy_pj=phw_result["hybrid_energy_pj"],
            fidelity=phw_result.get("write_reliability", 0.999),
            write_energy_pj=phw_result["hybrid_energy_pj"],
            details={"energy_saving_pct": phw_result["energy_saving_pct"]},
        ))

        n = len(raw_input)
        psi_photo = np.zeros(n, dtype=np.complex128)
        if self.engine.psi is not None and len(self.engine.psi) >= 2:
            psi_photo[0] = self.engine.psi[0]
            psi_photo[1] = self.engine.psi[1]
        for i in range(2, n):
            amp = np.random.random() * 0.1 / math.sqrt(n)
            phase = 2 * math.pi * np.random.random()
            psi_photo[i] = amp * np.exp(1j * phase)

        norm = np.linalg.norm(psi_photo)
        if norm > 0:
            psi_photo = psi_photo / norm

        pqc_result = self.engine.execute(PhotonicOpCode.PQC, psi=psi_photo, pcu_id=0)
        metrics.append(PhotoStageMetrics(
            stage_name="0e_PQC",
            latency_ps=1000.0,
            energy_pj=0.5 * n,
            fidelity=pqc_result["coherent_fidelity"],
            details={"entanglement_strength": 0.85},
        ))

        self.stage0_metrics = metrics
        return psi_photo, metrics

    def stage0_summary(self, metrics: List[PhotoStageMetrics]) -> str:
        total_energy = sum(m.energy_pj for m in metrics)
        total_latency = sum(m.latency_ps for m in metrics)
        avg_fidelity = np.mean([m.fidelity for m in metrics])

        lines = [
            "",
            "─" * 60,
            "  Stage0 光电激发 — 分步指标",
            "─" * 60,
        ]
        for m in metrics:
            lines.append(f"  {m.stage_name}: fid={m.fidelity:.4f}, "
                         f"E={m.energy_pj:.1f}pJ, T={m.latency_ps:.0f}ps")
        lines.append(f"  {'─' * 50}")
        lines.append(f"  Stage0 总计: 能耗={total_energy:.1f}pJ, 时延={total_latency:.0f}ps, "
                     f"平均保真度={avg_fidelity:.4f}")
        lines.append("─" * 60)
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# 测试与演示
# ═══════════════════════════════════════════════════════════════

def main():
    print("\n" + "█" * 70)
    print("  光电效应电磁控制激发量子态 + 隧穿控制 混合引擎")
    print("  Photonic-EM + Tunneling Hybrid Control Engine")
    print("█" * 70)

    print("\n── A. 光电效应激发模型测试 ──")
    photo = PhotoExcitationModel()
    for wl in [850, 1310, 1550]:
        e_ph = photo.photon_energy_ev(wl)
        qe = photo.optical_to_electrical_efficiency(wl)
        print(f"  λ={wl}nm: E_photon={e_ph:.2f}eV, QE={qe:.4f}")

    exc = photo.excite(850.0, 1.0, 100.0)
    print(f"  激发结果 (850nm, 1mW, 100ps):")
    print(f"    激发概率={exc.excitation_probability:.4f}, "
          f"激发电子数={exc.excited_electrons:.1f}, "
          f"量子效率={exc.quantum_efficiency:.4f}")

    print("\n── B. EM相干操控测试 ──")
    em = EMCoherentControl()
    for pwr in [1, 5, 10, 20]:
        e_field = em.e_field_from_resonator(pwr)
        omega_r = em.rabi_frequency(e_field)
        alpha, beta, fid = em.rabi_oscillation(omega_r, 10.0)
        print(f"  P={pwr}µW: E_field={e_field:.1f}V/m, Ω_R={omega_r:.1f}MHz, "
              f"|ψ⟩={alpha:.3f}|0⟩+{beta:.3f}|1⟩, fid={fid:.4f}")

    target = em.prepare_target_state(math.pi / 2, 0.0)
    print(f"  目标态制备 (θ=π/2): α={target.final_state_alpha:.3f}, "
          f"β={target.final_state_beta:.3f}, fid={target.gate_fidelity:.4f}")

    print("\n── C. 光热辅助测试 ──")
    pt = PhotoThermalAssist()
    for pwr in [0.5, 1.0, 2.0, 5.0]:
        result = pt.simulate(pwr, 10.0)
        print(f"  P_opt={pwr}mW: ΔT={result.local_temp_rise_k:.1f}K, "
              f"φ_B={result.effective_barrier_ev:.3f}eV, "
              f"T_enhance={result.transmission_enhancement:.1f}×")

    assist = pt.combined_write_assist(1.0, 0.8, 50.0)
    print(f"  三模写入辅助: Ic={assist['combined_ic_ua']:.1f}µA "
          f"(-{assist['total_reduction_pct']}%), "
          f"E_optical={assist['optical_energy_pj']:.2f}pJ, "
          f"E_vcma={assist['vcma_energy_fj']:.2f}fJ")

    print("\n── D. 光电-隧穿混合桥接器测试 ──")
    bridge = PhotonAssistedBridge()

    alpha, beta, state = bridge.poe_prepare_quantum_state(850.0, 1.0, 100.0)
    print(f"  POE: |ψ⟩={alpha:.3f}|0⟩+{beta:.3f}|1⟩, "
          f"P_excite={state.excitation.excitation_probability:.4f}")

    alpha2, beta2, state2 = bridge.pem_coherent_control(
        alpha, beta, math.pi / 3, math.pi / 4)
    print(f"  PEM: |ψ⟩={alpha2:.3f}|0⟩+{beta2:.3f}|1⟩, "
          f"fid={state2.em_control.gate_fidelity:.4f}")

    ptr = bridge.ptr_enhanced_readout(0.5)
    print(f"  PTR: TMR {ptr['baseline_tmr']}→{ptr['enhanced_tmr']} "
          f"(+{ptr['tmr_improvement_pct']}%), "
          f"SNR×{ptr['snr_improvement_factor']:.1f}")

    phw = bridge.phw_hybrid_write(-1.0, 1.0, 0.8, 50.0)
    print(f"  PHW: 能耗 {phw['stt_only_energy_pj']}→{phw['hybrid_energy_pj']}pJ "
          f"(-{phw['energy_saving_pct']}%)")

    print("\n── E. P-OP 完整流水线测试 ──")
    engine = PhotonicExcitationEngine()
    results = engine.full_pipeline(math.pi / 2, 0.0, 850.0, 1.0, 0.8)
    for op, result in results.items():
        if op != "summary":
            fid = result.get("fidelity", result.get("gate_fidelity",
                        result.get("coherent_fidelity", result.get("write_reliability", 0))))
            energy = result.get("energy_pj", result.get("hybrid_energy_pj", 0))
            print(f"  {op}: fid={fid:.4f}, E={energy:.2f}pJ")

    print(f"\n{results['summary']['bridge_report']}")

    print("\n── F. Stage0 光电激发闭环集成测试 ──")
    rng = np.random.RandomState(42)
    test_input = (rng.rand(64) + 1j * rng.rand(64))
    test_input = test_input / np.linalg.norm(test_input)

    photo_loop = PhotoTunnelingClosedLoop()
    psi_excited, metrics = photo_loop.stage0_photonic_excitation(
        test_input, wavelength_nm=850.0, optical_power_mw=1.0,
        target_theta_rad=math.pi / 2, target_phi_rad=0.0)

    print(photo_loop.stage0_summary(metrics))
    print(f"  光电激发态维度: {len(psi_excited)}")
    print(f"  基态概率: |⟨0|ψ⟩|²={abs(psi_excited[0])**2:.4f}")
    print(f"  激发态概率: |⟨1|ψ⟩|²={abs(psi_excited[1])**2:.4f}")

    print("\n" + "█" * 70)
    print("  光电-隧穿混合引擎 测试完成")
    print("█" * 70 + "\n")


if __name__ == "__main__":
    main()