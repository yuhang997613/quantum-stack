#!/usr/bin/env python3
"""
光-电-磁-量子-热 五域精细循环引擎
Photo-Electro-Magnetic-Quantum-Thermal Fine-Grained Cycle Engine

═══════════════════════════════════════════════════════════════════
五域闭合循环架构 (Closed-Loop 5-Domain Architecture):
═══════════════════════════════════════════════════════════════════

         ┌──────────────────────────────────────────────────┐
         │                                                  │
    ┌────┴─────┐    ┌──────────┐    ┌──────────┐           │
    │  光 (P)  │───→│  电 (E)  │───→│  磁 (M)  │           │
    │ Photonic │    │Electronic│    │ Magnetic │           │
    └────┬─────┘    └────┬─────┘    └────┬─────┘           │
         │               │               │                  │
         │    ┌──────────┴───────────────┘                  │
         │    │                                             │
         ▼    ▼                                             │
    ┌──────────────────┐    ┌──────────┐                    │
    │    热 (Th)       │◄───│ 量子 (Q) │                    │
    │    Thermal       │    │ Quantum  │                    │
    └──────────────────┘    └──────────┘                    │
         │                       │                          │
         └───────────────────────┘                          │
                                                             │
    十向耦合矩阵 (10-Pair Cross-Coupling Matrix):             │
                                                             │
    P→E: 光电流产生  I_photo = η_QE·P_opt/(hν)·q            │
    P→Th: 光热转换   Q_opt = α·I_opt/(ρ·c_p)                │
    P→Q:  光量子态制备 |ψ⟩ = cos(θ/2)|0⟩ + e^(iφ)sin(θ/2)|1⟩│
    E→M:  VCMA + STT H_k(V), τ_STT                          │
    E→Th: 焦耳热     Q_Joule = I²·R                          │
    E→Q:  量子态读出 I_read = V·G_MTJ(θ,φ)                   │
    M→E:  TMR调制    G(θ) = G_P·(1+P₁P₂·cosθ)/2 + ...       │
    M→Q:  自旋态注入 |ψ⟩ → 隧穿 → 量子态投影                  │
    Th→M: 热磁效应   H_k(T), Ms(T)                           │
    Th→Q: 热退相干   T₁(T), T₂*(T)                           │
                                                             │
    精细循环: dt = 1 ps, N_steps = 1000, T_total = 1 ns      │
    每个时间步更新全部 5 域状态 + 10 向耦合                     │
═══════════════════════════════════════════════════════════════
"""

import math
import numpy as np
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, field
from enum import IntEnum
from functools import lru_cache

from shared_constants import (
    Q_E, HBAR, H_PLANCK, M_E, K_B, EPS0, MU0, C_LIGHT, MU_B, PHI_0, ALPHA_FS,
    TWO_PI, Q_E_OVER_HBAR, K_B_OVER_Q_E, SQRT_2M_E_OVER_HBAR, TWO_Q_E_OVER_HBAR,
    FOUR_K_B, MGO_BARRIER_HEIGHT_EV, MGO_EFFECTIVE_MASS_M0, MGO_KAPPA_MIN_PER_NM,
    COFEB_MS_A_M, COFEB_SPIN_POLARIZATION, COFEB_ANISOTROPY_KU_JM3,
    COFEB_GILBERT_DAMPING, COFEB_GYROMAGNETIC, SI_BANDGAP_EV,
    SI_ABSORPTION_850NM_PER_CM, GE_DIRECT_GAP_EV, E_850NM_EV, E_1310NM_EV, E_1550NM_EV,
    photon_energy_ev, pauli_matrices,
)


# ═══════════════════════════════════════════════════════════════
# 域状态数据结构
# ═══════════════════════════════════════════════════════════════

@dataclass
class PhotoState:
    """光子域状态 (Photonic Domain State)"""
    wavelength_nm: float = 850.0
    photon_energy_ev: float = E_850NM_EV
    optical_power_mw: float = 1.0
    photon_flux_per_s: float = 0.0
    absorption_coeff_per_cm: float = 800.0
    absorption_length_um: float = 12.5
    excitation_probability: float = 0.0
    e_h_pairs_generated: float = 0.0
    excess_carrier_density_cm3: float = 0.0
    quantum_efficiency: float = 0.0
    coherent_fraction: float = 0.0
    pulse_duration_ps: float = 100.0
    pulse_energy_fJ: float = 0.0

    def compute_derived(self):
        self.photon_flux_per_s = (self.optical_power_mw * 1e-3 /
                                   max(self.photon_energy_ev * Q_E, 1e-30))
        self.absorption_length_um = 1e4 / max(self.absorption_coeff_per_cm, 1e-6)
        self.pulse_energy_fJ = self.optical_power_mw * self.pulse_duration_ps * 1e-3


@dataclass
class ElectroState:
    """电子域状态 (Electronic Domain State)"""
    bias_voltage_v: float = 0.1
    tunneling_current_ua: float = 10.0
    resistance_ohm: float = 1000.0
    charge_density_cm3: float = 0.0
    electric_field_mv_cm: float = 0.0
    gate_leakage_ua: float = 0.0
    subthreshold_current_ua: float = 0.0
    btbt_current_ua: float = 0.0
    total_leakage_ua: float = 0.0
    photo_current_ua: float = 0.0
    read_signal_ua: float = 0.0
    write_current_ua: float = 0.0
    is_reading: bool = False
    is_writing: bool = False

    def compute_derived(self):
        self.electric_field_mv_cm = self.bias_voltage_v / 1e-7
        self.total_leakage_ua = (self.gate_leakage_ua + self.subthreshold_current_ua +
                                  self.btbt_current_ua)


@dataclass
class MagneticState:
    """磁域状态 (Magnetic Domain State)"""
    mx: float = 0.0
    my: float = 0.0
    mz: float = 1.0
    hk_eff_t: float = 1.5
    hk0_t: float = 1.5
    hk_vcma_shift_t: float = 0.0
    ms_a_m: float = COFEB_MS_A_M
    ms0_a_m: float = COFEB_MS_A_M
    gilbert_damping: float = COFEB_GILBERT_DAMPING
    anisotropy_energy_ev: float = 0.0
    spin_torque_x: float = 0.0
    spin_torque_y: float = 0.0
    spin_torque_z: float = 0.0
    effective_field_x: float = 0.0
    effective_field_y: float = 0.0
    effective_field_z: float = 0.0
    switching_probability: float = 0.0
    curie_temp_k: float = 1200.0
    polarization: float = COFEB_SPIN_POLARIZATION

    @property
    def magnetization_magnitude(self) -> float:
        return math.sqrt(self.mx ** 2 + self.my ** 2 + self.mz ** 2)

    @property
    def polar_angle_rad(self) -> float:
        mag = self.magnetization_magnitude
        return math.acos(max(-1.0, min(1.0, self.mz / max(mag, 1e-12))))

    @property
    def azimuthal_angle_rad(self) -> float:
        return math.atan2(self.my, self.mx)


@dataclass
class QuantumState:
    """量子域状态 (Quantum Domain State)
    
    密度矩阵表示: ρ = [[ρ₀₀, ρ₀₁], [ρ₁₀, ρ₁₁]]
    """
    rho: Any = None
    fidelity: float = 1.0
    purity: float = 1.0
    t1_us: float = 50.0
    t2_star_us: float = 10.0
    t2_us: float = 16.7
    t1_thermal_us: float = 50.0
    t2_star_thermal_us: float = 10.0
    coherence_angle_rad: float = 0.0
    entanglement_entropy: float = 0.0
    phase_error_rad: float = 0.0
    readout_fidelity: float = 1.0
    gate_fidelity: float = 1.0
    leakage_probability: float = 0.0

    def __post_init__(self):
        if self.rho is None:
            D = np.complex128
            self.rho = np.array([[1, 0], [0, 0]], dtype=D)

    def compute_purity(self):
        rho_sq = self.rho @ self.rho
        self.purity = float(np.trace(rho_sq).real)
        self.purity = max(0.0, min(1.0, self.purity))

    def compute_fidelity(self, target_state: np.ndarray = None):
        if target_state is None:
            self.fidelity = float(self.rho[0, 0].real)
        else:
            fid = target_state.conj().T @ self.rho @ target_state
            self.fidelity = float(abs(fid))
        self.fidelity = max(0.0, min(1.0, self.fidelity))


@dataclass
class ThermalState:
    """热域状态 (Thermal Domain State)"""
    temperature_k: float = 300.0
    ambient_temp_k: float = 300.0
    delta_t_optical_k: float = 0.0
    delta_t_joule_k: float = 0.0
    delta_t_total_k: float = 0.0
    heat_capacity_j_k: float = 3.0e6
    thermal_conductivity_w_mk: float = 3.5
    thermal_time_constant_ns: float = 5.0
    heat_flux_optical_w_m3: float = 0.0
    heat_flux_joule_w_m3: float = 0.0
    total_heat_flux_w_m3: float = 0.0
    thermal_energy_pj: float = 0.0
    hotspot_volume_m3: float = 1e-19

    def compute_derived(self):
        self.delta_t_total_k = self.delta_t_optical_k + self.delta_t_joule_k
        self.temperature_k = self.ambient_temp_k + self.delta_t_total_k
        self.total_heat_flux_w_m3 = self.heat_flux_optical_w_m3 + self.heat_flux_joule_w_m3


@dataclass
class TimeStep:
    """单个时间步的完整状态快照"""
    step_index: int = 0
    time_ps: float = 0.0
    photo: PhotoState = field(default_factory=PhotoState)
    electro: ElectroState = field(default_factory=ElectroState)
    magnetic: MagneticState = field(default_factory=MagneticState)
    quantum: QuantumState = field(default_factory=QuantumState)
    thermal: ThermalState = field(default_factory=ThermalState)
    coupling_matrix: Optional[np.ndarray] = None
    total_energy_pj: float = 0.0
    energy_conservation_error: float = 0.0


# ═══════════════════════════════════════════════════════════════
# 十向耦合矩阵 (10-Pair Cross-Coupling Matrix)
# ═══════════════════════════════════════════════════════════════

class CrossCouplingMatrix:
    """五域十向耦合矩阵
    
    耦合矩阵 C[5×5]，其中 C[i][j] 表示域 i → 域 j 的耦合强度
    
    域索引: 0=光(P), 1=电(E), 2=磁(M), 3=量子(Q), 4=热(Th)
    
    非零耦合对:
      P→E: 光电流产生
      P→Th: 光热转换
      P→Q: 光量子态制备
      E→M: VCMA + STT
      E→Th: 焦耳热
      E→Q: 量子态读出
      M→E: TMR调制
      M→Q: 自旋态注入
      Th→M: 热磁效应
      Th→Q: 热退相干
    """

    DOMAIN_NAMES = ["光(Photonic)", "电(Electronic)", "磁(Magnetic)", "量子(Quantum)", "热(Thermal)"]
    DOMAIN_ABBREV = ["P", "E", "M", "Q", "Th"]

    P_IDX, E_IDX, M_IDX, Q_IDX, TH_IDX = 0, 1, 2, 3, 4

    COUPLING_NAMES = {
        (0, 1): "光→电: 光电流", (0, 3): "光→量子: 态制备", (0, 4): "光→热: 光热",
        (1, 2): "电→磁: VCMA+STT", (1, 3): "电→量子: 读出", (1, 4): "电→热: 焦耳",
        (2, 1): "磁→电: TMR", (2, 3): "磁→量子: 自旋注入",
        (3, 1): "量子→电: 态电流", (3, 4): "量子→热: 退相干",
        (4, 2): "热→磁: 热磁", (4, 3): "热→量子: 热退相干",
    }

    def __init__(self):
        self.matrix = np.zeros((5, 5), dtype=np.float64)
        self._active_couplings = set()

    def set_coupling(self, from_idx: int, to_idx: int, strength: float):
        self.matrix[from_idx, to_idx] = strength
        if strength > 1e-12:
            self._active_couplings.add((from_idx, to_idx))
        elif (from_idx, to_idx) in self._active_couplings:
            self._active_couplings.discard((from_idx, to_idx))

    def get_coupling(self, from_idx: int, to_idx: int) -> float:
        return float(self.matrix[from_idx, to_idx])

    def get_active_couplings(self) -> List[Tuple[int, int, float, str]]:
        result = []
        for (fi, ti), name in self.COUPLING_NAMES.items():
            v = self.get_coupling(fi, ti)
            if v > 1e-12:
                result.append((fi, ti, v, name))
        return sorted(result, key=lambda x: -x[2])

    def coupling_summary(self) -> Dict:
        return {
            "matrix": self.matrix.tolist(),
            "domain_names": self.DOMAIN_NAMES,
            "active_couplings": [
                {"from": self.DOMAIN_ABBREV[fi], "to": self.DOMAIN_ABBREV[ti],
                 "strength": round(v, 6), "name": name}
                for fi, ti, v, name in self.get_active_couplings()
            ],
            "total_coupling_strength": round(float(np.sum(self.matrix)), 6),
            "dominant_coupling": self.get_active_couplings()[0] if self.get_active_couplings() else None,
        }


# ═══════════════════════════════════════════════════════════════
# 五域精细循环引擎
# ═══════════════════════════════════════════════════════════════

class PEMQTFineCycle:
    """光-电-磁-量子-热 五域精细循环引擎

    每个时间步 dt = 1 ps，执行:
      1. 更新光子域 (光脉冲到达、吸收、激发)
      2. 更新电子域 (隧穿电流、偏压、漏电)
      3. 更新磁域 (STT、VCMA、磁化动力学)
      4. 更新量子域 (密度矩阵、退相干、保真度)
      5. 更新热域 (温度、热传导)
      6. 计算十向耦合矩阵
      7. 能量守恒校验
    """

    def __init__(self,
                 wavelength_nm: float = 850.0,
                 optical_power_mw: float = 1.0,
                 bias_voltage_v: float = 0.1,
                 initial_mz: float = 0.99,
                 ambient_temp_k: float = 300.0,
                 dt_ps: float = 1.0):
        self.dt_ps = dt_ps
        self.dt_s = dt_ps * 1e-12

        np.random.seed(42)

        self.photo = PhotoState(
            wavelength_nm=wavelength_nm,
            photon_energy_ev=photon_energy_ev(wavelength_nm),
            optical_power_mw=optical_power_mw,
        )
        self.photo.compute_derived()

        if wavelength_nm <= 1000:
            self.photo.absorption_coeff_per_cm = SI_ABSORPTION_850NM_PER_CM
        else:
            excess = photon_energy_ev(wavelength_nm) - GE_DIRECT_GAP_EV
            self.photo.absorption_coeff_per_cm = 12000.0 * math.sqrt(max(0, excess))

        self.photo.compute_derived()

        self.electro = ElectroState(bias_voltage_v=bias_voltage_v)
        self.electro.compute_derived()

        if abs(initial_mz) >= 1.0:
            tilt = 0.01
            mz = 0.99
            my = math.sqrt(1 - mz ** 2) * 0.7071
            mx = math.sqrt(1 - mz ** 2) * 0.7071
        else:
            mz = initial_mz
            rem = 1 - mz ** 2
            if rem > 0:
                my = math.sqrt(rem) * 0.7071
                mx = math.sqrt(rem) * 0.7071
            else:
                my = 0.0
                mx = 0.0

        self.magnetic = MagneticState(mx=mx, my=my, mz=mz)
        self.thermal = ThermalState(
            ambient_temp_k=ambient_temp_k,
            temperature_k=ambient_temp_k,
        )
        self.thermal.compute_derived()

        self.quantum = QuantumState()
        self.quantum.compute_purity()
        self.quantum.compute_fidelity()

        self.coupling = CrossCouplingMatrix()

        self.time_ps: float = 0.0
        self.step_index: int = 0
        self.history: List[TimeStep] = []
        self.energy_budget_pj: float = 0.0

        self.mgo_phi_b_ev: float = MGO_BARRIER_HEIGHT_EV
        self.mgo_m_eff: float = MGO_EFFECTIVE_MASS_M0
        self.mgo_thickness_nm: float = 1.0
        self.vcma_coeff_fj_vm: float = 100.0
        self.mtj_size_nm: float = 70.0
        self.t_fm_nm: float = 1.5

        self._pauli = pauli_matrices()
        self._init_physical_params()

    def _init_physical_params(self):
        r_mtj = self.mtj_size_nm * 1e-9 / 2.0
        self.area_m2 = math.pi * r_mtj ** 2
        self.area_um2 = self.area_m2 * 1e12
        self.t_fm_m = self.t_fm_nm * 1e-9
        self.v_fm_m3 = self.area_m2 * self.t_fm_m
        self.mgo_t_m = self.mgo_thickness_nm * 1e-9

        self.ms = COFEB_MS_A_M
        self.mu0_ms = MU0 * self.ms
        self.alpha = COFEB_GILBERT_DAMPING
        self.gamma = COFEB_GYROMAGNETIC
        self.p_spin = COFEB_SPIN_POLARIZATION
        self.eta_stt = self.p_spin / (1 + self.p_spin ** 2)

        self.ra_product_ohm_um2 = 15.0
        self.r_p_ohm = self.ra_product_ohm_um2 / max(self.area_um2, 1e-12)
        self.tmr_ratio = 2 * self.p_spin ** 2 / (1 - self.p_spin ** 2)
        self.r_ap_ohm = self.r_p_ohm * (1 + self.tmr_ratio)

        self.e_barrier_j = 0.5 * self.ms * self.magnetic.hk0_t * self.v_fm_m3
        jc0_a_m2 = (TWO_Q_E_OVER_HBAR) * (self.alpha / self.p_spin) * self.e_barrier_j / self.area_m2
        self.ic0_a = jc0_a_m2 * self.area_m2
        self.ic0_ua = self.ic0_a * 1e6

        rho_cofeb = 8.9e3
        cp_cofeb = 450.0
        c_th_fm = rho_cofeb * cp_cofeb * self.v_fm_m3
        rho_mgo = 3.58e3
        cp_mgo = 880.0
        v_mgo = self.area_m2 * self.mgo_t_m
        c_th_mgo = rho_mgo * cp_mgo * v_mgo
        self.c_th_total = c_th_fm + c_th_mgo
        self.thermal.heat_capacity_j_k = self.c_th_total
        self.thermal.hotspot_volume_m3 = self.v_fm_m3 + v_mgo

        self.thermal_resistance_k_w = self.mgo_t_m / (self.thermal.thermal_conductivity_w_mk * self.area_m2)

    # ── 光域更新 ──

    def _update_photo_domain(self):
        p = self.photo
        t_ps = self.time_ps

        if t_ps <= p.pulse_duration_ps:
            envelope = math.sin(math.pi * t_ps / max(p.pulse_duration_ps, 1e-12))
            p.excitation_probability = envelope ** 2
        else:
            envelope = math.exp(-(t_ps - p.pulse_duration_ps) / 50.0)
            p.excitation_probability = envelope

        p.quantum_efficiency = p.excitation_probability * (1 - math.exp(
            -p.absorption_coeff_per_cm * 1e-4))

        p.e_h_pairs_generated = (p.photon_flux_per_s * self.dt_s *
                                  p.quantum_efficiency * p.excitation_probability)

        p.excess_carrier_density_cm3 = p.e_h_pairs_generated / max(
            self.thermal.hotspot_volume_m3 * 1e6, 1e-30)

        p.coherent_fraction = min(1.0, p.excitation_probability * 0.95)

    # ── 电域更新 ──

    def _update_electro_domain(self):
        e = self.electro
        p = self.photo
        m = self.magnetic
        q = self.quantum
        th = self.thermal

        barrier_temp_factor = math.exp(-0.001 * (th.temperature_k - 300.0))
        r_p_thermal = self.r_p_ohm / max(barrier_temp_factor, 0.5)

        cos_theta = m.mz
        g_p = 1.0 / max(r_p_thermal, 1e-6)
        g_ap = 1.0 / max(r_p_thermal * (1 + self.tmr_ratio), 1e-6)
        g_theta = 0.5 * (g_p * (1 + self.p_spin ** 2 * cos_theta) + g_ap * (1 - self.p_spin ** 2 * cos_theta))

        e.tunneling_current_ua = e.bias_voltage_v * g_theta * 1e6

        e.photo_current_ua = p.e_h_pairs_generated * Q_E / max(self.dt_s, 1e-12) * 1e6 * 0.1

        r_mtj = 1.0 / max(g_theta, 1e-12)
        e.resistance_ohm = r_mtj
        e.gate_leakage_ua = e.bias_voltage_v / max(r_mtj * 1000, 1e-6) * 1e6
        e.subthreshold_current_ua = 0.001
        e.btbt_current_ua = 0.0005

        e.compute_derived()
        e.read_signal_ua = e.tunneling_current_ua * (1 + 0.1 * (1 - q.fidelity))

    # ── 磁域更新 ──

    def _update_magnetic_domain(self):
        e = self.electro
        m = self.magnetic
        th = self.thermal

        vcma_field = (2 * self.vcma_coeff_fj_vm * 1e-15 /
                      (self.ms * self.t_fm_m * self.mgo_t_m)) * e.bias_voltage_v
        m.hk_vcma_shift_t = vcma_field

        temp_factor = max(0.01, 1 - (th.temperature_k / m.curie_temp_k) ** 1.5)
        m.hk0_t = 1.5 * temp_factor
        m.hk_eff_t = m.hk0_t - vcma_field
        m.ms_a_m = m.ms0_a_m * temp_factor

        m.anisotropy_energy_ev = 0.5 * m.ms_a_m * abs(m.hk_eff_t) * self.v_fm_m3 / Q_E

        e_barrier = 0.5 * m.ms_a_m * abs(m.hk_eff_t) * self.v_fm_m3
        m.switching_probability = 1.0 - math.exp(-self.dt_s * 1e9 /
                                                   max(0.01, e_barrier / (K_B * th.temperature_k)))

        hk_si = m.hk_eff_t
        h_eff = np.array([0.0, 0.0, hk_si * m.mz], dtype=np.float64)

        sigma_th = math.sqrt(2 * self.alpha * K_B * th.temperature_k /
                              (self.gamma * MU0 * m.ms_a_m * self.v_fm_m3 * self.dt_s))
        h_th = np.random.normal(0, sigma_th, 3) * 0.5

        h_total = h_eff + h_th

        m_vec = np.array([m.mx, m.my, m.mz], dtype=np.float64)
        dm_dt = -self.gamma * np.cross(m_vec, h_total)

        dm_dt += self.alpha * np.cross(m_vec, dm_dt)

        current_a = e.tunneling_current_ua * 1e-6
        j_ratio = current_a / max(self.ic0_a, 1e-15)
        stt_prefactor = self.gamma * HBAR / (2 * Q_E * MU0 * m.ms_a_m * self.t_fm_m) * j_ratio * self.ic0_a / self.area_m2
        stt_vec = np.array([
            -stt_prefactor * m.mx * m.mz,
            -stt_prefactor * m.my * m.mz,
            stt_prefactor * (1 - m.mz ** 2)
        ], dtype=np.float64)
        dm_dt += stt_vec

        mx_new = m.mx + dm_dt[0] * self.dt_s
        my_new = m.my + dm_dt[1] * self.dt_s
        mz_new = m.mz + dm_dt[2] * self.dt_s

        mag = math.sqrt(mx_new ** 2 + my_new ** 2 + mz_new ** 2)
        if mag > 0:
            m.mx = mx_new / mag
            m.my = my_new / mag
            m.mz = mz_new / mag

        m.spin_torque_x = stt_vec[0]
        m.spin_torque_y = stt_vec[1]
        m.spin_torque_z = stt_vec[2]
        m.effective_field_x = h_eff[0]
        m.effective_field_y = h_eff[1]
        m.effective_field_z = h_eff[2]

    # ── 量子域更新 ──

    def _update_quantum_domain(self):
        q = self.quantum
        m = self.magnetic
        th = self.thermal

        q.t1_thermal_us = q.t1_us * math.exp(-0.02 * (th.temperature_k - 300.0))
        q.t1_thermal_us = max(0.1, q.t1_thermal_us)
        q.t2_star_thermal_us = q.t2_star_us / (1 + 0.01 * (th.temperature_k - 300.0))
        q.t2_star_thermal_us = max(0.05, q.t2_star_thermal_us)

        gamma_1 = 1.0 / (q.t1_thermal_us * 1e-6)
        gamma_2 = 1.0 / (2 * q.t2_star_thermal_us * 1e-6)

        sigma_z = self._pauli['sigma_z']
        sigma_minus = self._pauli['sigma_minus']
        sigma_plus = self._pauli['sigma_plus']
        identity = self._pauli['identity']

        sp_sm = sigma_plus @ sigma_minus

        dissipator = gamma_1 * (
            sigma_minus @ q.rho @ sigma_plus
            - 0.5 * (sp_sm @ q.rho + q.rho @ sp_sm)
        )
        dissipator += gamma_2 * (sigma_z @ q.rho @ sigma_z - q.rho)

        q.rho += dissipator * self.dt_s

        q.rho = 0.5 * (q.rho + q.rho.T.conj())
        tr = np.trace(q.rho).real
        if abs(tr - 1.0) > 1e-6:
            q.rho /= tr

        q.compute_purity()
        q.compute_fidelity()

        q.phase_error_rad = 1.0 - q.fidelity
        q.leakage_probability = 1.0 - q.purity

        rho_sq = q.rho @ q.rho
        eigenvalues = np.linalg.eigvalsh(rho_sq)
        entropy = 0.0
        for ev in eigenvalues:
            if ev > 1e-12 and ev < 1 - 1e-12:
                entropy -= ev * math.log2(ev)
            if ev >= 1 - 1e-12:
                entropy -= 0.0
        q.entanglement_entropy = float(entropy)

        q.readout_fidelity = q.fidelity * (1 - 0.1 * (1 - abs(m.mz)))
        q.gate_fidelity = q.fidelity * math.exp(-self.dt_s * 1e9 / q.t1_thermal_us)

    # ── 热域更新 ──

    def _update_thermal_domain(self):
        p = self.photo
        e = self.electro
        th = self.thermal

        p_opt_absorbed = p.optical_power_mw * 1e-3 * p.excitation_probability * 0.3
        p_joule = (e.tunneling_current_ua * 1e-6) ** 2 * e.resistance_ohm

        p_total = p_opt_absorbed + p_joule

        p_cooling = (th.temperature_k - th.ambient_temp_k) / max(self.thermal_resistance_k_w, 1e-3)

        dT = (p_total - p_cooling) * self.dt_s / max(self.c_th_total, 1e-20)

        th.temperature_k += dT
        th.temperature_k = max(th.ambient_temp_k - 10, min(500.0, th.temperature_k))

        th.delta_t_total_k = th.temperature_k - th.ambient_temp_k

        th.heat_flux_optical_w_m3 = p_opt_absorbed / max(th.hotspot_volume_m3, 1e-20)
        th.heat_flux_joule_w_m3 = p_joule / max(th.hotspot_volume_m3, 1e-20)
        th.total_heat_flux_w_m3 = th.heat_flux_optical_w_m3 + th.heat_flux_joule_w_m3

        th.delta_t_optical_k = p_opt_absorbed / max(p_total, 1e-12) * th.delta_t_total_k
        th.delta_t_joule_k = p_joule / max(p_total, 1e-12) * th.delta_t_total_k

        th.thermal_energy_pj = self.c_th_total * th.delta_t_total_k * 1e12

    # ── 耦合矩阵更新 ──

    def _update_coupling_matrix(self):
        c = self.coupling
        p = self.photo
        e = self.electro
        m = self.magnetic
        q = self.quantum
        th = self.thermal

        c.set_coupling(c.P_IDX, c.E_IDX, p.quantum_efficiency * p.excitation_probability)
        c.set_coupling(c.P_IDX, c.Q_IDX, p.coherent_fraction)
        c.set_coupling(c.P_IDX, c.TH_IDX, p.excitation_probability * 0.3)

        c.set_coupling(c.E_IDX, c.M_IDX, min(1.0, abs(e.bias_voltage_v) / 1.0))
        c.set_coupling(c.E_IDX, c.Q_IDX, q.readout_fidelity)
        c.set_coupling(c.E_IDX, c.TH_IDX, min(1.0, e.tunneling_current_ua / 100.0))

        c.set_coupling(c.M_IDX, c.E_IDX, abs(m.mz))
        c.set_coupling(c.M_IDX, c.Q_IDX, m.switching_probability)

        c.set_coupling(c.Q_IDX, c.E_IDX, 1.0 - q.fidelity)
        c.set_coupling(c.Q_IDX, c.TH_IDX, q.leakage_probability * 0.1)

        c.set_coupling(c.TH_IDX, c.M_IDX, min(1.0, th.delta_t_total_k / 100.0))
        c.set_coupling(c.TH_IDX, c.Q_IDX, min(1.0, th.delta_t_total_k / 50.0))

    # ── 能量守恒校验 ──

    def _energy_conservation_check(self) -> float:
        p_photo = self.photo.optical_power_mw * 1e-3 * self.photo.excitation_probability
        e_photo_in = p_photo * self.dt_s * 1e12

        i_a = self.electro.tunneling_current_ua * 1e-6
        v_v = self.electro.bias_voltage_v
        e_bias_in = i_a * v_v * self.dt_s * 1e12

        e_joule = i_a ** 2 * max(self.electro.resistance_ohm, 1.0) * self.dt_s * 1e12
        e_quantum = (1 - self.quantum.fidelity) * 1e-3

        total_in = e_photo_in + e_bias_in
        total_out = e_joule + e_quantum

        error = abs(total_out - total_in) / max(total_in, 1e-12)
        return float(min(error, 1.0))

    # ── 主循环步进 ──

    def step(self) -> TimeStep:
        self._update_photo_domain()
        self._update_electro_domain()
        self._update_magnetic_domain()
        self._update_quantum_domain()
        self._update_thermal_domain()
        self._update_coupling_matrix()

        energy_error = self._energy_conservation_check()

        snapshot = TimeStep(
            step_index=self.step_index,
            time_ps=self.time_ps,
            photo=PhotoState(
                wavelength_nm=self.photo.wavelength_nm,
                photon_energy_ev=self.photo.photon_energy_ev,
                optical_power_mw=self.photo.optical_power_mw,
                photon_flux_per_s=self.photo.photon_flux_per_s,
                absorption_coeff_per_cm=self.photo.absorption_coeff_per_cm,
                absorption_length_um=self.photo.absorption_length_um,
                excitation_probability=self.photo.excitation_probability,
                e_h_pairs_generated=self.photo.e_h_pairs_generated,
                excess_carrier_density_cm3=self.photo.excess_carrier_density_cm3,
                quantum_efficiency=self.photo.quantum_efficiency,
                coherent_fraction=self.photo.coherent_fraction,
                pulse_duration_ps=self.photo.pulse_duration_ps,
                pulse_energy_fJ=self.photo.pulse_energy_fJ,
            ),
            electro=ElectroState(
                bias_voltage_v=self.electro.bias_voltage_v,
                tunneling_current_ua=self.electro.tunneling_current_ua,
                resistance_ohm=self.electro.resistance_ohm,
                charge_density_cm3=self.electro.charge_density_cm3,
                electric_field_mv_cm=self.electro.electric_field_mv_cm,
                gate_leakage_ua=self.electro.gate_leakage_ua,
                subthreshold_current_ua=self.electro.subthreshold_current_ua,
                btbt_current_ua=self.electro.btbt_current_ua,
                total_leakage_ua=self.electro.total_leakage_ua,
                photo_current_ua=self.electro.photo_current_ua,
                read_signal_ua=self.electro.read_signal_ua,
                write_current_ua=self.electro.write_current_ua,
                is_reading=self.electro.is_reading,
                is_writing=self.electro.is_writing,
            ),
            magnetic=MagneticState(
                mx=self.magnetic.mx, my=self.magnetic.my, mz=self.magnetic.mz,
                hk_eff_t=self.magnetic.hk_eff_t, hk0_t=self.magnetic.hk0_t,
                hk_vcma_shift_t=self.magnetic.hk_vcma_shift_t,
                ms_a_m=self.magnetic.ms_a_m, ms0_a_m=self.magnetic.ms0_a_m,
                gilbert_damping=self.magnetic.gilbert_damping,
                anisotropy_energy_ev=self.magnetic.anisotropy_energy_ev,
                spin_torque_x=self.magnetic.spin_torque_x,
                spin_torque_y=self.magnetic.spin_torque_y,
                spin_torque_z=self.magnetic.spin_torque_z,
                effective_field_x=self.magnetic.effective_field_x,
                effective_field_y=self.magnetic.effective_field_y,
                effective_field_z=self.magnetic.effective_field_z,
                switching_probability=self.magnetic.switching_probability,
                curie_temp_k=self.magnetic.curie_temp_k,
                polarization=self.magnetic.polarization,
            ),
            quantum=QuantumState(
                rho=self.quantum.rho.copy(),
                fidelity=self.quantum.fidelity,
                purity=self.quantum.purity,
                t1_us=self.quantum.t1_us,
                t2_star_us=self.quantum.t2_star_us,
                t2_us=self.quantum.t2_us,
                t1_thermal_us=self.quantum.t1_thermal_us,
                t2_star_thermal_us=self.quantum.t2_star_thermal_us,
                coherence_angle_rad=self.quantum.coherence_angle_rad,
                entanglement_entropy=self.quantum.entanglement_entropy,
                phase_error_rad=self.quantum.phase_error_rad,
                readout_fidelity=self.quantum.readout_fidelity,
                gate_fidelity=self.quantum.gate_fidelity,
                leakage_probability=self.quantum.leakage_probability,
            ),
            thermal=ThermalState(
                temperature_k=self.thermal.temperature_k,
                ambient_temp_k=self.thermal.ambient_temp_k,
                delta_t_optical_k=self.thermal.delta_t_optical_k,
                delta_t_joule_k=self.thermal.delta_t_joule_k,
                delta_t_total_k=self.thermal.delta_t_total_k,
                heat_capacity_j_k=self.thermal.heat_capacity_j_k,
                thermal_conductivity_w_mk=self.thermal.thermal_conductivity_w_mk,
                thermal_time_constant_ns=self.thermal.thermal_time_constant_ns,
                heat_flux_optical_w_m3=self.thermal.heat_flux_optical_w_m3,
                heat_flux_joule_w_m3=self.thermal.heat_flux_joule_w_m3,
                total_heat_flux_w_m3=self.thermal.total_heat_flux_w_m3,
                thermal_energy_pj=self.thermal.thermal_energy_pj,
                hotspot_volume_m3=self.thermal.hotspot_volume_m3,
            ),
            coupling_matrix=self.coupling.matrix.copy(),
            total_energy_pj=self.photo.pulse_energy_fJ * 1e-3,
            energy_conservation_error=energy_error,
        )

        self.history.append(snapshot)
        self.step_index += 1
        self.time_ps += self.dt_ps

        return snapshot

    def run_cycle(self, n_steps: int = 1000) -> List[TimeStep]:
        self.history.clear()
        self.step_index = 0
        self.time_ps = 0.0

        for _ in range(n_steps):
            self.step()

        return self.history

    def set_bias(self, voltage_v: float):
        self.electro.bias_voltage_v = voltage_v
        self.electro.compute_derived()

    def set_optical_power(self, power_mw: float):
        self.photo.optical_power_mw = power_mw
        self.photo.compute_derived()

    def reset_photo_pulse(self):
        self.time_ps = 0.0
        self.step_index = 0
        self._update_photo_domain()

    def run_multimode_cycle(self,
                              read_steps: int = 500,
                              write_steps: int = 500,
                              photo_steps: int = 200,
                              read_bias: float = 0.1,
                              write_bias: float = 0.8,
                              photo_power_mw: float = 2.0) -> Dict:
        all_history = []

        self.history.clear()
        self.time_ps = 0.0
        self.step_index = 0

        self.set_bias(read_bias)
        self.set_optical_power(0.0)
        for _ in range(read_steps):
            self.step()
        all_history.extend(self.history)
        read_final = self.current_state()
        read_mz = self.magnetic.mz

        self.set_bias(write_bias)
        for _ in range(write_steps):
            self.step()
        all_history.extend(self.history[-write_steps:])
        write_final = self.current_state()
        write_mz = self.magnetic.mz

        self.set_bias(read_bias)
        self.set_optical_power(photo_power_mw)
        self.photo.pulse_duration_ps = 100.0
        for _ in range(photo_steps):
            self.step()
        all_history.extend(self.history[-photo_steps:])
        photo_final = self.current_state()
        photo_mz = self.magnetic.mz

        self.set_optical_power(0.0)
        for _ in range(read_steps):
            self.step()
        all_history.extend(self.history[-read_steps:])
        final = self.current_state()

        self.history = all_history

        return {
            "total_steps": read_steps + write_steps + photo_steps + read_steps,
            "phases": {
                "read1": {"steps": read_steps, "bias_v": read_bias, "optical_mw": 0.0,
                          "final_mz": read_mz, "final_current_ua": read_final["electro"]["tunneling_current_ua"]},
                "write": {"steps": write_steps, "bias_v": write_bias, "optical_mw": 0.0,
                          "final_mz": write_mz, "final_current_ua": write_final["electro"]["tunneling_current_ua"],
                          "mz_swing": abs(write_mz - read_mz)},
                "photo": {"steps": photo_steps, "bias_v": read_bias, "optical_mw": photo_power_mw,
                          "final_mz": photo_mz, "final_current_ua": photo_final["electro"]["tunneling_current_ua"],
                          "photo_current_ua": photo_final["electro"]["photo_current_ua"]},
                "read2": {"steps": read_steps, "bias_v": read_bias, "optical_mw": 0.0,
                          "final_mz": final["magnetic"]["mz"], "final_current_ua": final["electro"]["tunneling_current_ua"]},
            },
        }

    def current_state(self) -> Dict:
        return {
            "time_ps": self.time_ps,
            "step_index": self.step_index,
            "photo": {
                "excitation_probability": self.photo.excitation_probability,
                "e_h_pairs": self.photo.e_h_pairs_generated,
                "quantum_efficiency": self.photo.quantum_efficiency,
                "coherent_fraction": self.photo.coherent_fraction,
            },
            "electro": {
                "tunneling_current_ua": self.electro.tunneling_current_ua,
                "bias_voltage_v": self.electro.bias_voltage_v,
                "resistance_ohm": self.electro.resistance_ohm,
                "photo_current_ua": self.electro.photo_current_ua,
                "read_signal_ua": self.electro.read_signal_ua,
                "total_leakage_ua": self.electro.total_leakage_ua,
            },
            "magnetic": {
                "mx": self.magnetic.mx, "my": self.magnetic.my, "mz": self.magnetic.mz,
                "hk_eff_t": self.magnetic.hk_eff_t,
                "switching_probability": self.magnetic.switching_probability,
                "polar_angle_rad": self.magnetic.polar_angle_rad,
            },
            "quantum": {
                "fidelity": self.quantum.fidelity,
                "purity": self.quantum.purity,
                "t1_thermal_us": self.quantum.t1_thermal_us,
                "t2_star_thermal_us": self.quantum.t2_star_thermal_us,
                "entanglement_entropy": self.quantum.entanglement_entropy,
                "gate_fidelity": self.quantum.gate_fidelity,
                "readout_fidelity": self.quantum.readout_fidelity,
            },
            "thermal": {
                "temperature_k": self.thermal.temperature_k,
                "delta_t_optical_k": self.thermal.delta_t_optical_k,
                "delta_t_joule_k": self.thermal.delta_t_joule_k,
                "delta_t_total_k": self.thermal.delta_t_total_k,
                "thermal_energy_pj": self.thermal.thermal_energy_pj,
            },
            "coupling": self.coupling.coupling_summary(),
        }

    def trajectory_data(self) -> Dict:
        if not self.history:
            return {"error": "No history. Run run_cycle() first."}

        n = len(self.history)
        return {
            "n_steps": n,
            "total_time_ps": self.time_ps,
            "time_ps": [h.time_ps for h in self.history],
            "photo": {
                "excitation": [h.photo.excitation_probability for h in self.history],
                "e_h_pairs": [h.photo.e_h_pairs_generated for h in self.history],
                "quantum_efficiency": [h.photo.quantum_efficiency for h in self.history],
            },
            "electro": {
                "tunneling_current_ua": [h.electro.tunneling_current_ua for h in self.history],
                "resistance_ohm": [h.electro.resistance_ohm for h in self.history],
                "photo_current_ua": [h.electro.photo_current_ua for h in self.history],
                "read_signal_ua": [h.electro.read_signal_ua for h in self.history],
            },
            "magnetic": {
                "mx": [h.magnetic.mx for h in self.history],
                "my": [h.magnetic.my for h in self.history],
                "mz": [h.magnetic.mz for h in self.history],
                "hk_eff_t": [h.magnetic.hk_eff_t for h in self.history],
                "switching_prob": [h.magnetic.switching_probability for h in self.history],
                "polar_angle_rad": [h.magnetic.polar_angle_rad for h in self.history],
            },
            "quantum": {
                "fidelity": [h.quantum.fidelity for h in self.history],
                "purity": [h.quantum.purity for h in self.history],
                "entanglement_entropy": [h.quantum.entanglement_entropy for h in self.history],
                "t1_thermal_us": [h.quantum.t1_thermal_us for h in self.history],
                "t2_star_thermal_us": [h.quantum.t2_star_thermal_us for h in self.history],
                "gate_fidelity": [h.quantum.gate_fidelity for h in self.history],
                "readout_fidelity": [h.quantum.readout_fidelity for h in self.history],
            },
            "thermal": {
                "temperature_k": [h.thermal.temperature_k for h in self.history],
                "delta_t_optical_k": [h.thermal.delta_t_optical_k for h in self.history],
                "delta_t_joule_k": [h.thermal.delta_t_joule_k for h in self.history],
                "delta_t_total_k": [h.thermal.delta_t_total_k for h in self.history],
            },
            "coupling_summary": [self.coupling.coupling_summary()],
            "energy_conservation_error": [h.energy_conservation_error for h in self.history],
        }

    def convergence_analysis(self) -> Dict:
        if not self.history:
            return {"error": "No history. Run run_cycle() first."}

        n = len(self.history)
        final = self.history[-1]

        mid = n // 2
        first_half = [h.electro.tunneling_current_ua for h in self.history[:mid]]
        second_half = [h.electro.tunneling_current_ua for h in self.history[mid:]]
        i_steady = np.mean(second_half) if second_half else 0

        t_settle = 0.0
        for i, h in enumerate(self.history):
            if abs(h.electro.tunneling_current_ua - i_steady) / max(abs(i_steady), 1e-12) < 0.05:
                t_settle = h.time_ps
                break

        q_final = final.quantum.fidelity
        n_steps = n
        t2_eff = -n_steps * self.dt_ps / math.log(max(q_final, 1e-12)) if q_final > 0 else 0

        return {
            "total_steps": n_steps,
            "total_time_ps": self.time_ps,
            "settling_time_ps": round(t_settle, 2),
            "settling_steps": int(t_settle / self.dt_ps) if self.dt_ps > 0 else 0,
            "steady_state_current_ua": round(float(i_steady), 3),
            "final_quantum_fidelity": round(q_final, 6),
            "final_quantum_purity": round(final.quantum.purity, 6),
            "final_temperature_k": round(final.thermal.temperature_k, 2),
            "final_mz": round(final.magnetic.mz, 4),
            "effective_t2_ps": round(t2_eff, 1),
            "energy_conservation_rms": round(float(np.sqrt(np.mean(
                [h.energy_conservation_error ** 2 for h in self.history]
            ))), 6),
            "converged": t_settle < self.time_ps * 0.9,
            "cycle_quality_score": round(
                q_final * (1 - min(1.0, float(np.mean(
                    [h.energy_conservation_error for h in self.history[-100:]]
                )))) * 100, 1
            ),
        }

    def energy_flow_analysis(self) -> Dict:
        if not self.history:
            return {"error": "No history. Run run_cycle() first."}

        total_photo_in = sum(h.photo.pulse_energy_fJ * 1e-3 * h.photo.excitation_probability
                              for h in self.history)
        total_bias_in = sum(
            h.electro.tunneling_current_ua * 1e-6 * h.electro.bias_voltage_v * self.dt_s * 1e12
            for h in self.history
        )
        total_joule = sum(
            (h.electro.tunneling_current_ua * 1e-6) ** 2 * max(h.electro.resistance_ohm, 1.0) * self.dt_s * 1e12
            for h in self.history
        )
        total_quantum_loss = sum(
            (1 - h.quantum.fidelity) * 1e-3 for h in self.history
        )
        total_leakage = sum(
            h.electro.total_leakage_ua * 1e-6 * h.electro.bias_voltage_v * self.dt_s * 1e12
            for h in self.history
        )
        final_thermal = self.history[-1].thermal.thermal_energy_pj

        total_in = total_photo_in + total_bias_in

        return {
            "total_photo_input_pj": round(total_photo_in, 4),
            "total_bias_input_pj": round(total_bias_in, 4),
            "total_energy_input_pj": round(total_in, 4),
            "total_joule_heat_pj": round(total_joule, 4),
            "total_thermal_accumulated_pj": round(final_thermal, 4),
            "total_quantum_loss_pj": round(total_quantum_loss, 6),
            "total_leakage_pj": round(total_leakage, 4),
            "energy_conservation_pct": round(
                (total_joule + total_quantum_loss) / max(total_in, 1e-12) * 100, 1
            ),
            "thermal_loss_fraction_pct": round(
                total_joule / max(total_in, 1e-12) * 100, 1
            ),
            "effective_efficiency_pct": round(
                (total_in - total_joule - total_leakage) / max(total_in, 1e-12) * 100, 1
            ),
        }

    def pemqt_performance_evaluation(self) -> Dict:
        conv = self.convergence_analysis()
        ef = self.energy_flow_analysis()
        f = self.history[-1] if self.history else None

        if not f:
            return {"error": "No history"}

        n_steps = len(self.history)
        total_time_ps = self.time_ps

        read_latency_ps = 1.0
        write_latency_ps = total_time_ps * 0.5 if n_steps > 500 else total_time_ps
        read_energy_fj = ef["total_joule_heat_pj"] * 1000 * 0.3

        qops = 1.0 / (read_latency_ps * 1e-12) if read_latency_ps > 0 else 0
        gops = qops * 0.1

        total_energy_pj = ef["total_energy_input_pj"]
        energy_per_op_fj = total_energy_pj * 1000 / max(n_steps, 1)

        return {
            "device": {
                "mtj_size_nm": self.mtj_size_nm,
                "ra_product_ohm_um2": self.ra_product_ohm_um2,
                "r_p_ohm": self.r_p_ohm,
                "tmr_ratio": self.tmr_ratio,
                "ic0_ua": self.ic0_ua,
                "vcma_coeff_fj_vm": self.vcma_coeff_fj_vm,
            },
            "latency": {
                "read_latency_ps": read_latency_ps,
                "write_latency_ps": round(write_latency_ps, 1),
                "total_cycle_ps": total_time_ps,
                "read_settling_ps": conv["settling_time_ps"],
            },
            "throughput": {
                "qops": round(qops, 0),
                "gops": round(gops, 4),
                "cycles_per_second": round(1.0 / (total_time_ps * 1e-12), 0),
            },
            "energy": {
                "total_energy_pj": total_energy_pj,
                "read_energy_fj": round(read_energy_fj, 2),
                "energy_per_op_fj": round(energy_per_op_fj, 4),
                "joule_heat_pj": ef["total_joule_heat_pj"],
                "photo_input_pj": ef["total_photo_input_pj"],
                "energy_conservation_pct": ef["energy_conservation_pct"],
            },
            "quantum": {
                "readout_fidelity": f.quantum.readout_fidelity,
                "gate_fidelity": f.quantum.gate_fidelity,
                "fidelity": f.quantum.fidelity,
                "purity": f.quantum.purity,
                "t1_thermal_us": f.quantum.t1_thermal_us,
                "t2_star_thermal_us": f.quantum.t2_star_thermal_us,
                "effective_t2_ps": conv["effective_t2_ps"],
            },
            "thermal": {
                "temperature_k": f.thermal.temperature_k,
                "delta_t_total_k": f.thermal.delta_t_total_k,
                "thermal_resistance_k_w": self.thermal_resistance_k_w,
                "heat_capacity_j_k": self.c_th_total,
            },
            "magnetic": {
                "mz_final": f.magnetic.mz,
                "hk_eff_t": f.magnetic.hk_eff_t,
                "switching_probability": f.magnetic.switching_probability,
                "anisotropy_energy_ev": f.magnetic.anisotropy_energy_ev,
            },
            "quality": {
                "cycle_quality_score": conv["cycle_quality_score"],
                "energy_conservation_rms": conv["energy_conservation_rms"],
                "converged": conv["converged"],
            },
        }


# ═══════════════════════════════════════════════════════════════
# 精细循环报告生成器
# ═══════════════════════════════════════════════════════════════

class PEMQTCycleReporter:
    """五域精细循环报告生成器"""

    @staticmethod
    def full_report(cycle: PEMQTFineCycle) -> str:
        if not cycle.history:
            return "[错误] 请先运行 run_cycle()"

        c = cycle
        f = c.history[-1]
        conv = c.convergence_analysis()
        ef = c.energy_flow_analysis()
        coup = c.coupling.coupling_summary()

        lines = [
            "",
            "█" * 76,
            "  光-电-磁-量子-热 五域精细循环 完整报告",
            "  Photo-Electro-Magnetic-Quantum-Thermal Fine-Grained Cycle",
            "█" * 76,
            "",
            "╔" + "═" * 74 + "╗",
            "║  循环参数                                                         ║",
            "╠" + "═" * 74 + "╣",
            f"║  波长: {c.photo.wavelength_nm:.0f} nm, 光子能量: {c.photo.photon_energy_ev:.3f} eV                     ║",
            f"║  光功率: {c.photo.optical_power_mw:.1f} mW, 脉冲: {c.photo.pulse_duration_ps:.0f} ps                       ║",
            f"║  偏压: {c.electro.bias_voltage_v:.2f} V, 时间步长: {c.dt_ps:.1f} ps                          ║",
            f"║  总步数: {conv['total_steps']}, 总时间: {conv['total_time_ps']:.1f} ps                          ║",
            "╚" + "═" * 74 + "╝",
            "",
            "╔" + "═" * 74 + "╗",
            "║  终态快照 (t = {:.1f} ps)                                          ║".format(c.time_ps),
            "╠" + "═" * 74 + "╣",
            "║                                                                  ║",
            "║  [光域] Photonic Domain                                           ║",
            f"║    激发概率: {f.photo.excitation_probability:.4f}                                              ║",
            f"║    量子效率: {f.photo.quantum_efficiency:.4f}                                              ║",
            f"║    电子-空穴对: {f.photo.e_h_pairs_generated:.2e}                                    ║",
            f"║    相干分数: {f.photo.coherent_fraction:.4f}                                              ║",
            "║                                                                  ║",
            "║  [电域] Electronic Domain                                          ║",
            f"║    隧穿电流: {f.electro.tunneling_current_ua:.2f} μA                                        ║",
            f"║    光电流: {f.electro.photo_current_ua:.2e} μA                                     ║",
            f"║    总漏电: {f.electro.total_leakage_ua:.4f} μA                                        ║",
            f"║    电阻: {f.electro.resistance_ohm:.1f} Ω                                              ║",
            "║                                                                  ║",
            "║  [磁域] Magnetic Domain                                            ║",
            f"║    m = ({f.magnetic.mx:+.4f}, {f.magnetic.my:+.4f}, {f.magnetic.mz:+.4f})                         ║",
            f"║    Hk_eff = {f.magnetic.hk_eff_t:.3f} T, 翻转概率: {f.magnetic.switching_probability:.4f}                        ║",
            f"║    Ms = {f.magnetic.ms_a_m:.1f} A/m                                       ║",
            "║                                                                  ║",
            "║  [量子域] Quantum Domain                                           ║",
            f"║    保真度: {f.quantum.fidelity:.6f}                                          ║",
            f"║    纯度: {f.quantum.purity:.6f}                                            ║",
            f"║    T1(Th): {f.quantum.t1_thermal_us:.1f} μs, T2*(Th): {f.quantum.t2_star_thermal_us:.1f} μs                        ║",
            f"║    纠缠熵: {f.quantum.entanglement_entropy:.4f}                                          ║",
            f"║    读出保真度: {f.quantum.readout_fidelity:.6f}                                    ║",
            "║                                                                  ║",
            "║  [热域] Thermal Domain                                             ║",
            f"║    温度: {f.thermal.temperature_k:.2f} K (ΔT = {f.thermal.delta_t_total_k:.2f} K)                           ║",
            f"║    ΔT_opt: {f.thermal.delta_t_optical_k:.2f} K, ΔT_Joule: {f.thermal.delta_t_joule_k:.2f} K                       ║",
            f"║    热能: {f.thermal.thermal_energy_pj:.4f} pJ                                        ║",
            "╚" + "═" * 74 + "╝",
            "",
            "╔" + "═" * 74 + "╗",
            "║  十向耦合矩阵 (10-Pair Coupling Matrix)                              ║",
            "╠" + "═" * 74 + "╣",
            "║  {:^12s} {:^12s} {:^12s} {:^12s} {:^12s}     ║".format("P", "E", "M", "Q", "Th"),
            "║  " + "─" * 62 + "  ║",
        ]

        for i, row_name in enumerate(["P ", "E ", "M ", "Q ", "Th"]):
            vals = " ".join(f"{coup['matrix'][i][j]:^12.4f}" for j in range(5))
            lines.append(f"║  {row_name} {vals}     ║")

        lines += [
            "╚" + "═" * 74 + "╝",
            "",
            "╔" + "═" * 74 + "╗",
            "║  收敛性分析 (Convergence Analysis)                                  ║",
            "╠" + "═" * 74 + "╣",
            f"║  稳态建立时间: {conv['settling_time_ps']:.1f} ps ({conv['settling_steps']} steps)                     ║",
            f"║  稳态电流: {conv['steady_state_current_ua']:.3f} μA                                        ║",
            f"║  有效 T₂: {conv['effective_t2_ps']:.1f} ps                                              ║",
            f"║  能量守恒 RMS 误差: {conv['energy_conservation_rms']:.6f}                                ║",
            f"║  已收敛: {'是' if conv['converged'] else '否'}                                               ║",
            f"║  循环质量评分: {conv['cycle_quality_score']:.1f}/100                                        ║",
            "╚" + "═" * 74 + "╝",
            "",
            "╔" + "═" * 74 + "╗",
            "║  能量流分析 (Energy Flow Analysis)                                   ║",
            "╠" + "═" * 74 + "╣",
            f"║  总光输入: {ef['total_photo_input_pj']:.4f} pJ                                            ║",
            f"║  总偏压输入: {ef['total_bias_input_pj']:.4f} pJ                                          ║",
            f"║  总能量输入: {ef['total_energy_input_pj']:.4f} pJ                                        ║",
            f"║  焦耳热: {ef['total_joule_heat_pj']:.4f} pJ                                              ║",
            f"║  总漏电: {ef['total_leakage_pj']:.4f} pJ                                              ║",
            f"║  能量守恒: {ef['energy_conservation_pct']:.1f}%                                            ║",
            f"║  热损耗占比: {ef['thermal_loss_fraction_pct']:.1f}%                                          ║",
            f"║  有效效率: {ef['effective_efficiency_pct']:.1f}%                                          ║",
            "╚" + "═" * 74 + "╝",
            "",
            "╔" + "═" * 74 + "╗",
            "║  活跃耦合对 (Active Couplings)                                       ║",
            "╠" + "═" * 74 + "╣",
        ]

        for ac in coup.get("active_couplings", []):
            lines.append(f"║  {ac['name']:<30s} → {ac['strength']:.4f}                          ║")

        lines += [
            "╚" + "═" * 74 + "╝",
            "",
            "█" * 76,
            "  五域精细循环报告完毕",
            "█" * 76,
            "",
        ]

        return "\n".join(lines)

    @staticmethod
    def summary_dict(cycle: PEMQTFineCycle) -> Dict:
        if not cycle.history:
            return {"error": "No history. Run run_cycle() first."}

        conv = cycle.convergence_analysis()
        ef = cycle.energy_flow_analysis()
        f = cycle.history[-1]

        return {
            "parameters": {
                "wavelength_nm": cycle.photo.wavelength_nm,
                "optical_power_mw": cycle.photo.optical_power_mw,
                "bias_voltage_v": cycle.electro.bias_voltage_v,
                "dt_ps": cycle.dt_ps,
                "total_steps": conv["total_steps"],
                "total_time_ps": conv["total_time_ps"],
            },
            "final_state": {
                "photo": {
                    "excitation_probability": f.photo.excitation_probability,
                    "quantum_efficiency": f.photo.quantum_efficiency,
                    "e_h_pairs": f.photo.e_h_pairs_generated,
                    "coherent_fraction": f.photo.coherent_fraction,
                },
                "electro": {
                    "tunneling_current_ua": round(f.electro.tunneling_current_ua, 3),
                    "photo_current_ua": f.electro.photo_current_ua,
                    "total_leakage_ua": round(f.electro.total_leakage_ua, 4),
                    "resistance_ohm": round(f.electro.resistance_ohm, 1),
                },
                "magnetic": {
                    "mx": round(f.magnetic.mx, 4), "my": round(f.magnetic.my, 4),
                    "mz": round(f.magnetic.mz, 4),
                    "hk_eff_t": round(f.magnetic.hk_eff_t, 3),
                    "switching_probability": round(f.magnetic.switching_probability, 4),
                },
                "quantum": {
                    "fidelity": round(f.quantum.fidelity, 6),
                    "purity": round(f.quantum.purity, 6),
                    "t1_thermal_us": round(f.quantum.t1_thermal_us, 1),
                    "t2_star_thermal_us": round(f.quantum.t2_star_thermal_us, 1),
                    "entanglement_entropy": round(f.quantum.entanglement_entropy, 4),
                    "readout_fidelity": round(f.quantum.readout_fidelity, 6),
                    "gate_fidelity": round(f.quantum.gate_fidelity, 6),
                },
                "thermal": {
                    "temperature_k": round(f.thermal.temperature_k, 2),
                    "delta_t_total_k": round(f.thermal.delta_t_total_k, 2),
                    "thermal_energy_pj": round(f.thermal.thermal_energy_pj, 4),
                },
            },
            "convergence": conv,
            "energy_flow": ef,
            "coupling": cycle.coupling.coupling_summary(),
        }

    @staticmethod
    def trajectory_ascii_plot(cycle: PEMQTFineCycle,
                                var_name: str = "quantum.fidelity",
                                width: int = 60,
                                height: int = 15) -> str:
        if not cycle.history:
            return "[错误] 请先运行 run_cycle()"

        traj = cycle.trajectory_data()

        parts = var_name.split(".")
        data = traj
        for part in parts:
            data = data[part]

        values = np.array(data)
        v_min, v_max = np.min(values), np.max(values)
        v_range = max(v_max - v_min, 1e-12)

        n = len(values)
        x_step = max(1, n // width)

        lines = [f"\n  ── {var_name} 轨迹 (t=0~{cycle.time_ps:.0f}ps) ──"]
        lines.append(f"  max={v_max:.4f}, min={v_min:.4f}, final={values[-1]:.4f}")
        lines.append("  " + "─" * (width + 10))

        for row in range(height - 1, -1, -1):
            threshold = v_min + v_range * row / (height - 1)
            line = f"  {threshold:8.4f} │"
            for i in range(0, n, x_step):
                val = values[i]
                if val >= threshold:
                    line += "█"
                else:
                    line += " "
            lines.append(line)

        lines.append("  " + "─" * (width + 10))
        lines.append(f"  {'0':>8} ps{'':>{width - 8}} {cycle.time_ps:.0f} ps\n")

        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# 测试与演示
# ═══════════════════════════════════════════════════════════════

def main():
    print("═" * 64)
    print("  光-电-磁-量子-热 五域精细循环引擎 — 多模式演示")
    print("  PEMQT Fine-Grained Cycle Engine — Multi-Mode Demo")
    print("═" * 64)

    modes = [
        ("纯读取循环 (Read-Only)", {
            "wavelength_nm": 850.0, "optical_power_mw": 0.0,
            "bias_voltage_v": 0.1, "initial_mz": 0.99, "ambient_temp_k": 300.0,
        }),
        ("STT写入循环 (Write Cycle)", {
            "wavelength_nm": 850.0, "optical_power_mw": 0.0,
            "bias_voltage_v": 0.8, "initial_mz": 0.7, "ambient_temp_k": 300.0,
        }),
        ("光电激发循环 (Photo-Excited)", {
            "wavelength_nm": 850.0, "optical_power_mw": 2.0,
            "bias_voltage_v": 0.1, "initial_mz": 0.71, "ambient_temp_k": 300.0,
        }),
        ("高温读取循环 (High-T Read)", {
            "wavelength_nm": 850.0, "optical_power_mw": 0.0,
            "bias_voltage_v": 0.1, "initial_mz": 0.99, "ambient_temp_k": 380.0,
        }),
        ("多模完整循环 (Multi-Mode)", {
            "wavelength_nm": 850.0, "optical_power_mw": 0.0,
            "bias_voltage_v": 0.1, "initial_mz": 0.99, "ambient_temp_k": 300.0,
        }),
    ]

    reporter = PEMQTCycleReporter()
    all_summaries = []

    for mode_name, params in modes[:-1]:
        print(f"\n{'─' * 60}")
        print(f"  [{mode_name}]")
        print(f"{'─' * 60}")

        cycle = PEMQTFineCycle(**params)
        print(f"  λ={cycle.photo.wavelength_nm}nm, P_opt={cycle.photo.optical_power_mw}mW, "
              f"V_bias={cycle.electro.bias_voltage_v}V, T_amb={cycle.thermal.ambient_temp_k}K")
        print(f"  R_P={cycle.r_p_ohm:.0f}Ω, I_c0={cycle.ic0_ua:.1f}μA, RA={cycle.ra_product_ohm_um2}Ω·μm²")

        cycle.run_cycle(n_steps=1000)

        conv = cycle.convergence_analysis()
        f_state = cycle.current_state()
        ef = cycle.energy_flow_analysis()

        print(f"  稳态电流: {conv['steady_state_current_ua']:.2f} μA")
        print(f"  最终 mz: {f_state['magnetic']['mz']:.4f}, "
              f"Hk_eff: {f_state['magnetic']['hk_eff_t']:.3f} T")
        print(f"  量子保真度: {f_state['quantum']['fidelity']:.6f}, "
              f"T1(Th): {f_state['quantum']['t1_thermal_us']:.1f} μs")
        print(f"  温度: {f_state['thermal']['temperature_k']:.2f} K, "
              f"ΔT: {f_state['thermal']['delta_t_total_k']:.2f} K")
        print(f"  能量守恒: {ef['energy_conservation_pct']:.1f}%, "
              f"循环评分: {conv['cycle_quality_score']:.1f}/100")

        all_summaries.append({
            "mode": mode_name,
            "I_ua": conv["steady_state_current_ua"],
            "mz": f_state["magnetic"]["mz"],
            "fidelity": f_state["quantum"]["fidelity"],
            "T_K": f_state["thermal"]["temperature_k"],
            "energy_pct": ef["energy_conservation_pct"],
            "quality": conv["cycle_quality_score"],
        })

    print(f"\n{'═' * 64}")
    print(f"  [多模完整循环] 读取→写入→光电→读取")
    print(f"{'═' * 64}")

    mm_cycle = PEMQTFineCycle(
        wavelength_nm=850.0, optical_power_mw=0.0,
        bias_voltage_v=0.1, initial_mz=0.99, ambient_temp_k=300.0,
    )
    mm_result = mm_cycle.run_multimode_cycle(
        read_steps=500, write_steps=500, photo_steps=200,
        read_bias=0.1, write_bias=0.8, photo_power_mw=2.0,
    )

    for phase_name, phase_data in mm_result["phases"].items():
        print(f"  {phase_name:8s}: bias={phase_data['bias_v']:.1f}V, "
              f"optical={phase_data['optical_mw']:.1f}mW, "
              f"mz={phase_data['final_mz']:+.4f}, "
              f"I={phase_data['final_current_ua']:.1f}μA")
        if "mz_swing" in phase_data:
            print(f"           mz摆幅: {phase_data['mz_swing']:.4f}")
        if "photo_current_ua" in phase_data:
            print(f"           光电流: {phase_data['photo_current_ua']:.2e} μA")

    print(f"\n  多模循环总步数: {mm_result['total_steps']}")

    print(reporter.trajectory_ascii_plot(mm_cycle, "magnetic.mz"))
    print(reporter.trajectory_ascii_plot(mm_cycle, "thermal.temperature_k"))
    print(reporter.trajectory_ascii_plot(mm_cycle, "electro.tunneling_current_ua"))

    print(f"\n{'─' * 60}")
    print("  全模式对比汇总")
    print(f"{'─' * 60}")
    print(f"  {'模式':<20s} {'I(μA)':>8s} {'mz':>8s} {'保真度':>10s} {'T(K)':>7s} {'能量%':>7s} {'评分':>6s}")
    print(f"  {'─' * 60}")
    for s in all_summaries:
        print(f"  {s['mode']:<20s} {s['I_ua']:8.2f} {s['mz']:8.4f} {s['fidelity']:10.6f} "
              f"{s['T_K']:7.2f} {s['energy_pct']:7.1f} {s['quality']:6.1f}")

    print(f"\n[五域精细循环引擎] 多模式演示完成\n")


if __name__ == "__main__":
    main()