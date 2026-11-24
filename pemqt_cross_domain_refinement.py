#!/usr/bin/env python3
"""
PEMQT 跨域深度与厚度精细化模型
PEMQT Cross-Domain Depth and Thickness Refinement

═══════════════════════════════════════════════════════════════════
在原有五域循环引擎基础上, 从两个维度精细化:

[1] 厚度精细化 (Thickness Refinement)
  - MTJ 多层膜完整堆叠参数 (CoFeB/MgO/CoFeB/Ta/W...)
  - 厚度依赖的物理效应:
    * MgO 厚度 → TMR 比, RA 积, 击穿电压, 势垒透明度
    * CoFeB 厚度 → VCMA 系数, 垂直各向异性, 热稳定因子 Δ
    * 界面粗糙度 → 隧穿不均匀性, 1/f 噪声
    * 自由层/参考层不对称 → STT 效率, 偶极场

[2] 跨域深度 (Cross-Domain Depth)
  - 每对耦合展开为多物理机制通道 (Multi-Channel)
  - P→E: 光电流 + 热电子发射 + 碰撞电离
  - E→M: VCMA + STT + Oersted 场 + SOT
  - M→E: TMR + 巨磁电阻 + 反常霍尔效应
  - Th→M: 热磁效应 + 热涨落 + 热辅助翻转
  - Th→Q: 热退相干 + 声子散射 + 电荷噪声
  - 非线性耦合: 饱和效应, 迟滞, 交叉调制
═══════════════════════════════════════════════════════════════════
"""

import math
import numpy as np
from typing import Dict, List, Tuple, Optional, Callable
from dataclasses import dataclass, field

from shared_constants import (
    Q_E, HBAR, H_PLANCK, M_E, K_B, MU0, C_LIGHT, MU_B,
    K_B_OVER_Q_E, MGO_BARRIER_HEIGHT_EV, MGO_EFFECTIVE_MASS_M0,
    MGO_KAPPA_MIN_PER_NM, COFEB_MS_A_M, COFEB_SPIN_POLARIZATION,
    COFEB_ANISOTROPY_KU_JM3, COFEB_GILBERT_DAMPING, COFEB_GYROMAGNETIC,
    photon_energy_ev,
)


# ═══════════════════════════════════════════════════════════════
# [1] 厚度精细化 — MTJ 多层膜完整堆叠参数
# ═══════════════════════════════════════════════════════════════

@dataclass
class MTJStackProfile:
    """MTJ 多层膜完整堆叠厚度参数 (nm 精度)

    典型垂直 MTJ 堆叠 (bottom→top):
      W Seed (3nm) / CoFeB PL (2.5nm) / Ru (0.4nm) /
      CoFeB Ref (2.0nm) / MgO (1.0nm) / CoFeB Free (1.5nm) /
      Ta Cap (5nm)

    Ref: IEDM 2020-2023, VLSI 2022-2023 典型 pMTJ 堆叠
    """
    # ── 种子层 ──
    w_seed_nm: float = 3.0           # W(001) 种子层
    pt_seed_nm: float = 2.0          # Pt 种子层 (可选)
    seed_roughness_rms_nm: float = 0.1  # 种子层 RMS 粗糙度

    # ── 钉扎层 (Pinned Layer, PL) ──
    t_pl_cofeb_nm: float = 2.5       # 钉扎层 CoFeB 厚度
    pl_b_conc_pct: float = 25.0      # B 浓度 (%) 
    pl_interlayer_nm: float = 0.4    # Ru 或 Ta 耦合层
    pl_synthetic_af: bool = True     # 人工反铁磁 (SAF) 结构

    # ── 参考层 (Reference Layer, RL) ──
    t_rl_cofeb_nm: float = 2.0       # 参考层 CoFeB 厚度  
    rl_b_conc_pct: float = 20.0      # B 浓度 (%)
    rl_moment_ratio: float = 1.0     # 相对饱和磁化强度比

    # ── MgO 势垒层 (Barrier) ──
    t_mgo_nm: float = 1.0            # MgO (001) 厚度
    mgo_crystallinity_pct: float = 95.0  # 结晶度 (%)
    mgo_interface_rms_nm: float = 0.05   # 界面 RMS 粗糙度
    mgo_mg_ratio: float = 0.5        # Mg:O 原子比
    mgo_breakdown_voltage_v: float = 1.6  # MgO 击穿电压

    # ── 自由层 (Free Layer, FL) ──
    t_fl_cofeb_nm: float = 1.5       # 自由层 CoFeB 厚度
    fl_b_conc_pct: float = 20.0      # B 浓度 (%)
    fl_ta_cap_nm: float = 0.3        # Ta 覆盖层 (B 吸收)
    fl_capping_nm: float = 5.0       # Ta/Ru 顶部覆盖层

    # ── 额外覆盖 ──
    ta_cap_nm: float = 5.0           # Ta 顶部覆盖层
    ru_cap_nm: float = 3.0           # Ru 覆盖层 (可选)

    # ── MTJ 几何 ──
    mtj_diameter_nm: float = 70.0    # MTJ 直径 (圆形)
    mtj_shape: str = "circular"      # circular / elliptical
    ellipticity: float = 1.0         # 椭圆比 (1 = 圆形)

    @property
    def total_stack_nm(self) -> float:
        """总堆叠厚度"""
        return (self.w_seed_nm + self.pt_seed_nm +
                self.t_pl_cofeb_nm + self.pl_interlayer_nm +
                self.t_rl_cofeb_nm + self.t_mgo_nm +
                self.t_fl_cofeb_nm + self.fl_ta_cap_nm +
                self.fl_capping_nm)

    @property
    def area_m2(self) -> float:
        r = self.mtj_diameter_nm * 1e-9 / 2.0
        if self.mtj_shape == "elliptical":
            return math.pi * r ** 2 * self.ellipticity
        return math.pi * r ** 2

    @property
    def area_um2(self) -> float:
        return self.area_m2 * 1e12

    @property
    def free_layer_volume_m3(self) -> float:
        return self.area_m2 * self.t_fl_cofeb_nm * 1e-9


# ═══════════════════════════════════════════════════════════════
# [2] 厚度依赖物理效应模型
# ═══════════════════════════════════════════════════════════════

class ThicknessDependentPhysics:
    """厚度依赖的物理效应: 解析/半解析模型

    所有方法均为 @staticmethod, 输入厚度 (nm), 输出物理量.
    """

    # ── MgO 势垒相关 ──

    @staticmethod
    def tmr_vs_mgo_thickness(t_mgo_nm: float, p: float = 0.65,
                              interface_rms: float = 0.05) -> float:
        """TMR 比 vs MgO 厚度 (Slonczewski 模型 + 界面修正)

        TMR = 2P²/(1-P²) × exp(-(t_mgo/λ_TMR)) × exp(-(2π·interface_rms/λ)²)
        """
        if t_mgo_nm < 0.3 or t_mgo_nm > 2.5:
            return 0.0
        tmr_ideal = 2 * p ** 2 / max(1 - p ** 2, 1e-6)
        lambda_tmr = 0.37  # nm (自旋扩散长度)
        thickness_factor = math.exp(-(t_mgo_nm - 0.8) / lambda_tmr)
        # 界面粗糙度衰减
        k_interface = 2 * math.pi * interface_rms / 0.2  # λ ≈ 0.2 nm
        interface_factor = math.exp(-k_interface ** 2)
        return tmr_ideal * thickness_factor * interface_factor

    @staticmethod
    def ra_product_vs_mgo_thickness(t_mgo_nm: float,
                                     phi_b_ev: float = 0.4,
                                     m_eff: float = 0.18) -> float:
        """RA 积 vs MgO 厚度 (Brinkman-Dynes-Rowell 模型)

        RA = RA_0 × exp(2κ·t_mgo) / (κ·t_mgo)
        κ = sqrt(2·m_eff·m_e·φ_b) / ħ
        """
        if t_mgo_nm < 0.3:
            return 1.0
        kappa = (math.sqrt(2 * m_eff * M_E * phi_b_ev * Q_E) / HBAR) * 1e-9
        ra_0 = 0.5  # Ω·μm² 基本值
        if kappa * t_mgo_nm < 0.1:
            return ra_0
        ra = ra_0 * math.exp(2 * kappa * t_mgo_nm) / (2 * kappa * t_mgo_nm)
        return min(ra, 500.0)

    @staticmethod
    def mgo_breakdown_voltage(t_mgo_nm: float) -> float:
        """MgO 击穿电压 vs 厚度 (经验公式)

        E_BD = 12 MV/cm, V_BD = E_BD * t_MgO
        V_BD = 12 MV/cm * t_mgo_nm * 1e-7 cm/nm = 1.2 * t_mgo_nm V
        """
        e_bd_mv_cm = 12.0  # MV/cm
        return e_bd_mv_cm * t_mgo_nm * 1e-1

    @staticmethod
    def barrier_transparency(t_mgo_nm: float, phi_b_ev: float = 0.4,
                              voltage_v: float = 0.1) -> float:
        """势垒透明度 (WKB 近似)"""
        kappa_si = MGO_KAPPA_MIN_PER_NM
        t_m = t_mgo_nm * 1e-9
        v = min(abs(voltage_v), phi_b_ev / 2)
        # WKB: T ≈ exp(-2·κ·t·sqrt(1 - V/φ_b))
        sqrt_factor = math.sqrt(max(0.01, 1 - v / max(phi_b_ev, 1e-6)))
        return math.exp(-2 * kappa_si * t_mgo_nm * sqrt_factor)

    # ── CoFeB 自由层厚度相关 ──

    @staticmethod
    def vcma_coefficient_vs_thickness(t_fm_nm: float,
                                       xi_0: float = 100.0) -> float:
        """VCMA 系数 vs 自由层厚度

        ξ(t_FM) = ξ_0 / t_FM   (表面效应主导)
        Ref: Nat. Mater. 2022, IEDM 2023
        """
        if t_fm_nm < 0.5:
            return xi_0 / 0.5
        return xi_0 / max(t_fm_nm, 0.5)

    @staticmethod
    def perpendicular_anisotropy_k_eff(t_fm_nm: float,
                                        k_i_mj_m2: float = 1.5e-3,
                                        k_v_j_m3: float = 3.0e5,
                                        ms: float = COFEB_MS_A_M) -> float:
        """有效垂直各向异性 K_eff (J/m³)

        K_eff = K_v + K_i/t_FM - ½·μ₀·Mₛ²
        """
        mu0_ms2 = MU0 * ms ** 2 / 2.0
        k_eff = k_v_j_m3 + k_i_mj_m2 / max(t_fm_nm * 1e-9, 1e-12) - mu0_ms2
        return k_eff

    @staticmethod
    def thermal_stability_factor(t_fm_nm: float, t_mgo_nm: float,
                                  temp_k: float = 300.0,
                                  mtj_diameter_nm: float = 70.0) -> float:
        """热稳定因子 Δ = K_eff·V / (k_B·T)"""
        k_eff = ThicknessDependentPhysics.perpendicular_anisotropy_k_eff(t_fm_nm)
        r = mtj_diameter_nm * 1e-9 / 2.0
        v_m3 = math.pi * r ** 2 * t_fm_nm * 1e-9
        delta = k_eff * v_m3 / (K_B * temp_k)
        return max(0, delta)

    @staticmethod
    def stt_efficiency_vs_thickness(t_fm_nm: float,
                                     polarization: float = 0.65) -> float:
        """STT 效率 vs 自由层厚度"""
        eta_ideal = polarization / (1 + polarization ** 2)
        thickness_factor = 1.0 - math.exp(-t_fm_nm / 1.2)
        return eta_ideal * thickness_factor

    @staticmethod
    def dipole_field_vs_thickness(t_fl_nm: float, t_rl_nm: float,
                                   ms: float = COFEB_MS_A_M) -> float:
        """偶极场 (自由层 vs 参考层厚度不对称)

        H_dip ≈ Mₛ·(t_RL - t_FL) / (t_FL + t_RL)
        """
        if t_fl_nm + t_rl_nm < 0.1:
            return 0.0
        return ms * (t_rl_nm - t_fl_nm) / max(t_fl_nm + t_rl_nm, 0.1)

    @staticmethod
    def curie_temp_vs_thickness(t_fm_nm: float) -> float:
        """居里温度 vs 薄膜厚度 (有限尺寸效应)

        T_C(t) = T_C_bulk × (1 - (ξ/t)^(1/ν))
        """
        tc_bulk = 1200.0  # CoFeB bulk
        xi = 0.5          # 关联长度 nm
        nu = 0.7          # 临界指数
        if t_fm_nm < xi:
            return tc_bulk * 0.8
        return tc_bulk * (1 - (xi / t_fm_nm) ** (1 / nu))

    @staticmethod
    def gilbert_damping_vs_thickness(t_fm_nm: float) -> float:
        """Gilbert 阻尼 vs 薄膜厚度 (自旋泵浦修正)

        α(t) = α_bulk + g↑↓·γ·ħ / (4π·Mₛ·t)
        """
        alpha_bulk = 0.005
        g_up_down = 2.5e19  # 自旋混合电导 (m⁻²)
        t_m = t_fm_nm * 1e-9
        if t_m < 1e-10:
            return alpha_bulk
        alpha_sp = (g_up_down * COFEB_GYROMAGNETIC * HBAR /
                    (4 * math.pi * COFEB_MS_A_M * t_m))
        return alpha_bulk + alpha_sp


# ═══════════════════════════════════════════════════════════════
# [3] 深度耦合 — 多通道耦合模型
# ═══════════════════════════════════════════════════════════════

@dataclass
class CouplingChannel:
    """单通道耦合描述子

    每个耦合对 (i→j) 包含多个物理机制通道,
    每通道有独立强度、时间常数、非线性度.
    """
    name: str                              # 通道名称
    mechanism: str                         # 物理机制描述
    strength: float = 0.0                  # 当前耦合强度 [0,1]
    time_constant_ps: float = 1.0          # 响应时间常数
    nonlinear_exponent: float = 1.0        # 非线性指数 (>1 超线性, <1 亚线性)
    saturation_level: float = 1.0          # 饱和上限
    threshold: float = 0.0                 # 激活阈值
    history_dependence: float = 0.0        # 历史依赖系数 [0,1]

    def compute_effective_strength(self, drive: float,
                                    prev_strength: float = 0.0) -> float:
        """计算有效耦合强度 (含非线性和历史依赖)"""
        effective_drive = max(0.0, drive - self.threshold)
        nonlinear = effective_drive ** self.nonlinear_exponent
        saturated = min(nonlinear, self.saturation_level)
        # 历史依赖 (低通滤波)
        if self.history_dependence > 0:
            blended = (self.history_dependence * prev_strength +
                       (1 - self.history_dependence) * saturated)
            return min(blended, self.saturation_level)
        return min(saturated, self.saturation_level)


class DeepCouplingMatrix:
    """深度多通道耦合矩阵

    在原有 10 对耦合基础上, 每对展开为多物理机制通道.
    支持:
      - 每通道独立非线性、饱和、阈值
      - 通道间相干/非相干叠加
      - 时间依赖动态响应
      - 耦合强度可谐调
    """

    DOMAIN_NAMES = ["光子(P)", "电子(E)", "磁(M)", "量子(Q)", "热(Th)"]
    P, E, M, Q, Th = 0, 1, 2, 3, 4

    def __init__(self):
        # channels[(from, to)] = [CouplingChannel, ...]
        self.channels: Dict[Tuple[int, int], List[CouplingChannel]] = {}
        self._prev_strengths: Dict[str, float] = {}
        self._init_all_channels()

    def _init_all_channels(self):
        """初始化所有耦合通道 (10 对耦合 × 多通道)"""

        # ── P→E: 光电转换 (3 channels) ──
        self.channels[(self.P, self.E)] = [
            CouplingChannel(
                "光电流直接产生", "光子→电子-空穴对 → 光电流",
                nonlinear_exponent=0.9, time_constant_ps=0.5,
                saturation_level=0.95),
            CouplingChannel(
                "热电子发射", "高能光子→热电子越过势垒",
                nonlinear_exponent=1.8, time_constant_ps=2.0,
                threshold=0.3, saturation_level=0.7),
            CouplingChannel(
                "碰撞电离", "高能载流子→次级电子-空穴对",
                nonlinear_exponent=2.5, time_constant_ps=5.0,
                threshold=0.6, saturation_level=0.5),
        ]

        # ── P→Q: 光量子态制备 (2 channels) ──
        self.channels[(self.P, self.Q)] = [
            CouplingChannel(
                "相干态制备", "激光脉冲→量子态叠加",
                nonlinear_exponent=0.8, time_constant_ps=1.0,
                saturation_level=0.98),
            CouplingChannel(
                "纠缠光子对", "自发参量下转换→纠缠态",
                nonlinear_exponent=2.0, time_constant_ps=10.0,
                threshold=0.5, saturation_level=0.85),
        ]

        # ── P→Th: 光热效应 (2 channels) ──
        self.channels[(self.P, self.Th)] = [
            CouplingChannel(
                "光吸收加热", "光子能量→晶格振动 (热)",
                nonlinear_exponent=1.0, time_constant_ps=5.0,
                saturation_level=0.9),
            CouplingChannel(
                "载流子弛豫", "热载流子→声子发射",
                nonlinear_exponent=1.2, time_constant_ps=2.0,
                saturation_level=0.8),
        ]

        # ── E→M: 电控磁化 (4 channels — 最丰富) ──
        self.channels[(self.E, self.M)] = [
            CouplingChannel(
                "VCMA", "电场→势垒高度调制→各向异性场",
                nonlinear_exponent=1.0, time_constant_ps=0.2,
                saturation_level=0.95),
            CouplingChannel(
                "STT", "自旋极化电流→自旋转移矩",
                nonlinear_exponent=1.3, time_constant_ps=1.0,
                threshold=0.2, saturation_level=0.9,
                history_dependence=0.1),
            CouplingChannel(
                "Oersted 场", "电流→环绕磁场",
                nonlinear_exponent=1.0, time_constant_ps=0.1,
                saturation_level=0.6),
            CouplingChannel(
                "SOT", "自旋轨道矩 (重金属层)",
                nonlinear_exponent=1.5, time_constant_ps=2.0,
                threshold=0.4, saturation_level=0.8),
        ]

        # ── E→Th: 焦耳热 (2 channels) ──
        self.channels[(self.E, self.Th)] = [
            CouplingChannel(
                "焦耳热", "I²R → 晶格加热",
                nonlinear_exponent=2.0, time_constant_ps=5.0,
                saturation_level=0.95),
            CouplingChannel(
                "Peltier 效应", "异质结界面吸/放热",
                nonlinear_exponent=1.0, time_constant_ps=1.0,
                threshold=0.1, saturation_level=0.5),
        ]

        # ── E→Q: 电学量子读出 (2 channels) ──
        self.channels[(self.E, self.Q)] = [
            CouplingChannel(
                "隧穿读出", "MTJ 电流 → 量子态投影测量",
                nonlinear_exponent=1.0, time_constant_ps=0.5,
                saturation_level=0.99),
            CouplingChannel(
                "色散读出", "谐振腔频移 → 量子态检测",
                nonlinear_exponent=0.7, time_constant_ps=20.0,
                saturation_level=0.95),
        ]

        # ── M→E: 磁电转换 (3 channels) ──
        self.channels[(self.M, self.E)] = [
            CouplingChannel(
                "TMR", "磁化方向→隧穿电阻变化",
                nonlinear_exponent=1.0, time_constant_ps=0.1,
                saturation_level=0.98),
            CouplingChannel(
                "巨磁电阻 (GMR)", "自旋相关散射→电阻",
                nonlinear_exponent=0.8, time_constant_ps=0.05,
                saturation_level=0.7),
            CouplingChannel(
                "反常霍尔效应 (AHE)", "磁化→横向电压",
                nonlinear_exponent=1.0, time_constant_ps=0.1,
                saturation_level=0.5),
        ]

        # ── M→Q: 自旋-量子接口 (2 channels) ──
        self.channels[(self.M, self.Q)] = [
            CouplingChannel(
                "自旋态注入", "磁化方向→量子比特初始化",
                nonlinear_exponent=1.0, time_constant_ps=1.0,
                saturation_level=0.97),
            CouplingChannel(
                "磁量子纠缠", "自旋波→量子纠缠通道",
                nonlinear_exponent=2.0, time_constant_ps=50.0,
                threshold=0.3, saturation_level=0.7),
        ]

        # ── Th→M: 热磁耦合 (3 channels) ──
        self.channels[(self.Th, self.M)] = [
            CouplingChannel(
                "各向异性热衰减", "温度→K_u(T) → 磁各向异性",
                nonlinear_exponent=1.5, time_constant_ps=10.0,
                saturation_level=0.9),
            CouplingChannel(
                "热涨落", "温度→磁矩热扰动",
                nonlinear_exponent=0.5, time_constant_ps=1.0,
                saturation_level=1.0),
            CouplingChannel(
                "热辅助翻转", "温度降低翻转势垒",
                nonlinear_exponent=2.0, time_constant_ps=5.0,
                threshold=0.2, saturation_level=0.85),
        ]

        # ── Th→Q: 热-量子退相干 (3 channels) ──
        self.channels[(self.Th, self.Q)] = [
            CouplingChannel(
                "声子散射退相干", "晶格振动→量子相位随机化",
                nonlinear_exponent=1.0, time_constant_ps=5.0,
                saturation_level=1.0),
            CouplingChannel(
                "电荷涨落噪声", "热激发电荷→电势涨落",
                nonlinear_exponent=1.2, time_constant_ps=2.0,
                saturation_level=0.8),
            CouplingChannel(
                "自旋涨落噪声", "热磁涨落→自旋退相干",
                nonlinear_exponent=1.5, time_constant_ps=10.0,
                threshold=0.1, saturation_level=0.9),
        ]

        # ── Q→E: 量子-电接口 (1 channel) ──
        self.channels[(self.Q, self.E)] = [
            CouplingChannel(
                "态依赖电流", "量子态→隧穿电导调制",
                nonlinear_exponent=1.0, time_constant_ps=0.5,
                saturation_level=0.95),
        ]

        # ── Q→Th: 量子发热 (1 channel) ──
        self.channels[(self.Q, self.Th)] = [
            CouplingChannel(
                "测量发热", "量子态塌缩→能量耗散",
                nonlinear_exponent=1.0, time_constant_ps=1.0,
                saturation_level=0.3),
        ]

    def compute_coupling(self, from_idx: int, to_idx: int,
                         drive_signals: Dict[str, float]) -> Dict:
        """计算指定耦合对的多通道有效强度

        Args:
            from_idx, to_idx: 域索引
            drive_signals: {通道名: 驱动值} 字典

        Returns:
            {通道名: 有效强度} + 聚合强度
        """
        chs = self.channels.get((from_idx, to_idx), [])
        results = {}
        total_weighted = 0.0
        n_active = 0

        for ch in chs:
            drive = drive_signals.get(ch.name, 0.0)
            prev_key = f"{from_idx}_{to_idx}_{ch.name}"
            prev = self._prev_strengths.get(prev_key, 0.0)
            effective = ch.compute_effective_strength(drive, prev)
            self._prev_strengths[prev_key] = effective
            results[ch.name] = round(effective, 6)
            total_weighted += effective
            if effective > 0.01:
                n_active += 1

        results["_aggregate"] = round(
            total_weighted / max(len(chs), 1), 6)
        results["_n_active"] = n_active
        results["_n_total"] = len(chs)
        return results

    def compute_all_couplings(self,
                               state_signals: Dict[Tuple[int, int], Dict[str, float]]
                               ) -> Dict[Tuple[int, int], Dict]:
        """计算所有耦合对的深度耦合强度"""
        all_results = {}
        for (fi, ti) in self.channels:
            sigs = state_signals.get((fi, ti), {})
            all_results[(fi, ti)] = self.compute_coupling(fi, ti, sigs)
        return all_results

    def get_coupling_summary(self,
                              all_results: Dict[Tuple[int, int], Dict]) -> List[Dict]:
        """生成耦合汇总报告"""
        summary = []
        for (fi, ti), res in all_results.items():
            agg = res.get("_aggregate", 0)
            n_active = res.get("_n_active", 0)
            if agg > 0.01:
                channels_detail = {k: v for k, v in res.items()
                                   if not k.startswith("_")}
                summary.append({
                    "from": self.DOMAIN_NAMES[fi],
                    "to": self.DOMAIN_NAMES[ti],
                    "aggregate_strength": agg,
                    "active_channels": n_active,
                    "channels": channels_detail,
                })
        return sorted(summary, key=lambda x: -x["aggregate_strength"])


# ═══════════════════════════════════════════════════════════════
# [4] 精细化驱动信号生成器
# ═══════════════════════════════════════════════════════════════

class RefinedDriveSignals:
    """从五域状态生成深度耦合所需的驱动信号"""

    @staticmethod
    def from_cycle_state(cycle) -> Dict[Tuple[int, int], Dict[str, float]]:
        """从 PEMQTFineCycle 当前状态提取所有驱动信号"""
        p = cycle.photo
        e = cycle.electro
        m = cycle.magnetic
        q = cycle.quantum
        th = cycle.thermal

        signals = {}

        # P→E
        signals[(0, 1)] = {
            "光电流直接产生": p.quantum_efficiency * p.excitation_probability,
            "热电子发射": p.excitation_probability * (1 + e.bias_voltage_v),
            "碰撞电离": p.quantum_efficiency * e.bias_voltage_v ** 2,
        }

        # P→Q
        signals[(0, 3)] = {
            "相干态制备": p.coherent_fraction,
            "纠缠光子对": p.coherent_fraction * p.optical_power_mw / 5.0,
        }

        # P→Th
        signals[(0, 4)] = {
            "光吸收加热": p.excitation_probability * 0.3,
            "载流子弛豫": p.quantum_efficiency * 0.2,
        }

        # E→M
        write_current_ratio = abs(e.tunneling_current_ua) / max(cycle.ic0_ua, 1e-6)
        signals[(1, 2)] = {
            "VCMA": abs(e.bias_voltage_v) / 1.0,
            "STT": min(1.0, write_current_ratio),
            "Oersted 场": min(1.0, abs(e.tunneling_current_ua) / 100.0),
            "SOT": min(1.0, write_current_ratio * 0.5 + abs(e.bias_voltage_v) * 0.3),
        }

        # E→Th
        signals[(1, 4)] = {
            "焦耳热": min(1.0, (e.tunneling_current_ua / 100.0) ** 2),
            "Peltier 效应": abs(e.tunneling_current_ua) * e.bias_voltage_v / 50.0,
        }

        # E→Q
        signals[(1, 3)] = {
            "隧穿读出": q.readout_fidelity,
            "色散读出": q.fidelity * (1 - th.delta_t_total_k / 50.0),
        }

        # M→E
        signals[(2, 1)] = {
            "TMR": abs(m.mz),
            "巨磁电阻 (GMR)": abs(m.mz) * 0.5,
            "反常霍尔效应 (AHE)": abs(m.my) * 0.3,
        }

        # M→Q
        signals[(2, 3)] = {
            "自旋态注入": min(1.0, (1 + m.mz) / 2.0),
            "磁量子纠缠": m.switching_probability * 0.5,
        }

        # Th→M
        delta_t = th.delta_t_total_k
        signals[(4, 2)] = {
            "各向异性热衰减": min(1.0, delta_t / 100.0),
            "热涨落": min(1.0, delta_t / 50.0),
            "热辅助翻转": min(1.0, max(0, delta_t - 10) / 90.0),
        }

        # Th→Q
        signals[(4, 3)] = {
            "声子散射退相干": min(1.0, delta_t / 100.0),
            "电荷涨落噪声": min(1.0, delta_t * e.tunneling_current_ua / 5000.0),
            "自旋涨落噪声": min(1.0, delta_t * (1 - abs(m.mz)) / 20.0),
        }

        # Q→E
        signals[(3, 1)] = {
            "态依赖电流": 1.0 - q.fidelity,
        }

        # Q→Th
        signals[(3, 4)] = {
            "测量发热": q.leakage_probability * 0.1,
        }

        return signals


# ═══════════════════════════════════════════════════════════════
# [5] 精细化比较与报告
# ═══════════════════════════════════════════════════════════════

class RefinementAnalyzer:
    """精细化工况分析: 厚度扫描 + 耦合深度对比"""

    @staticmethod
    def thickness_scan(stack: MTJStackProfile,
                       mgo_range: Tuple[float, float, int] = (0.6, 2.0, 8),
                       fm_range: Tuple[float, float, int] = (0.8, 2.5, 8)
                       ) -> Dict:
        """厚度扫描分析: MgO 和 CoFeB 厚度对关键指标影响"""
        t_mgos = np.linspace(mgo_range[0], mgo_range[1], mgo_range[2])
        t_fms = np.linspace(fm_range[0], fm_range[1], fm_range[2])

        scan_data = []
        for t_mgo in t_mgos:
            for t_fm in t_fms:
                tmr = ThicknessDependentPhysics.tmr_vs_mgo_thickness(
                    t_mgo, interface_rms=0.05)
                ra = ThicknessDependentPhysics.ra_product_vs_mgo_thickness(t_mgo)
                vbd = ThicknessDependentPhysics.mgo_breakdown_voltage(t_mgo)
                xi = ThicknessDependentPhysics.vcma_coefficient_vs_thickness(t_fm)
                delta = ThicknessDependentPhysics.thermal_stability_factor(
                    t_fm, t_mgo, mtj_diameter_nm=stack.mtj_diameter_nm)
                alpha = ThicknessDependentPhysics.gilbert_damping_vs_thickness(t_fm)
                tc = ThicknessDependentPhysics.curie_temp_vs_thickness(t_fm)
                scan_data.append({
                    "t_mgo_nm": round(t_mgo, 2),
                    "t_fm_nm": round(t_fm, 2),
                    "tmr_pct": round(tmr * 100, 1),
                    "ra_ohm_um2": round(ra, 2),
                    "vbd_v": round(vbd, 2),
                    "vcma_fj_vm": round(xi, 1),
                    "delta": round(delta, 1),
                    "alpha": round(alpha, 4),
                    "tc_k": round(tc, 0),
                })

        return {
            "description": "MTJ 厚度参数扫描: MgO(0.6-2.0nm) × CoFeB(0.8-2.5nm)",
            "n_points": len(scan_data),
            "data": scan_data,
            "recommendations": RefinementAnalyzer._thickness_recommendations(scan_data),
        }

    @staticmethod
    def _thickness_recommendations(scan_data: List[Dict]) -> List[str]:
        """基于扫描数据生成厚度推荐"""
        recs = []
        # 查找最佳 TMR 配置
        best_tmr = max(scan_data, key=lambda x: x["tmr_pct"])
        recs.append(f"最大 TMR: t_MgO={best_tmr['t_mgo_nm']}nm, "
                    f"t_FM={best_tmr['t_fm_nm']}nm → TMR={best_tmr['tmr_pct']}%")

        # 查找热稳定因子 > 40 的配置 (10年数据保持)
        delta_ok = [d for d in scan_data if d["delta"] >= 40]
        if delta_ok:
            best_delta = max(delta_ok, key=lambda x: x["delta"])
            recs.append(f"热稳定 Δ≥40: t_MgO={best_delta['t_mgo_nm']}nm, "
                        f"t_FM={best_delta['t_fm_nm']}nm → Δ={best_delta['delta']}")

        # 查找 VCMA 与可靠性平衡
        vcma_good = [d for d in scan_data if d["vcma_fj_vm"] >= 80 and d["vbd_v"] >= 1.2]
        if vcma_good:
            best_vcma = max(vcma_good, key=lambda x: x["vcma_fj_vm"] * x["vbd_v"])
            recs.append(f"VCMA×VBD 平衡: t_MgO={best_vcma['t_mgo_nm']}nm, "
                        f"t_FM={best_vcma['t_fm_nm']}nm → "
                        f"ξ={best_vcma['vcma_fj_vm']} fJ/Vm, VBD={best_vcma['vbd_v']}V")

        # 推荐最平衡配置
        balanced = max(scan_data, key=lambda x:
                       x["tmr_pct"] * 0.3 + min(40, x["delta"]) * 0.3 +
                       x["vcma_fj_vm"] * 0.2 + x["vbd_v"] * 0.2)
        recs.append(f"综合推荐: t_MgO={balanced['t_mgo_nm']}nm, "
                    f"t_FM={balanced['t_fm_nm']}nm")

        return recs

    @staticmethod
    def coupling_depth_comparison(cycle) -> Dict:
        """比较传统单通道耦合 vs 深度多通道耦合"""
        from photo_electro_magnetic_quantum_thermal_cycle import CrossCouplingMatrix

        # 传统耦合
        traditional = cycle.coupling.coupling_summary()
        trad_map = {}
        for ac in traditional.get("active_couplings", []):
            trad_map[(ac["from"], ac["to"])] = ac["strength"]

        # 深度耦合
        deep = DeepCouplingMatrix()
        signals = RefinedDriveSignals.from_cycle_state(cycle)
        deep_results = deep.compute_all_couplings(signals)
        deep_summary = deep.get_coupling_summary(deep_results)

        # 域名字符映射: "光子(P)" -> "P", "电子(E)" -> "E", etc.
        def extract_abbrev(name):
            for c in name:
                if c.isalpha() and c.isascii() and c.isupper():
                    return c
            return name[0]

        # 对比
        comparison = []
        for ds in deep_summary:
            f, t = ds["from"], ds["to"]
            f_abbr = extract_abbrev(f)
            t_abbr = extract_abbrev(t)
            # 找传统耦合中对应
            trad_strength = 0.0
            for (tf, tt), ts in trad_map.items():
                if tf == f_abbr and tt == t_abbr:
                    trad_strength = ts
                    break
            comparison.append({
                "coupling": f"{f}→{t}",
                "traditional_single": trad_strength,
                "deep_multi_channel": ds["aggregate_strength"],
                "active_channels": ds["active_channels"],
                "channels_detail": ds["channels"],
                "enhancement": (ds["aggregate_strength"] / max(trad_strength, 0.001)
                                if trad_strength > 0 else float('inf')),
            })

        return {
            "comparison": comparison,
            "deep_summary": deep_summary,
            "traditional_summary": traditional,
            "n_total_channels": sum(1 for v in deep.channels.values() for _ in v),
            "n_coupling_pairs": len(deep.channels),
        }


# ═══════════════════════════════════════════════════════════════
# [6] 主演示函数
# ═══════════════════════════════════════════════════════════════

def run_refinement_demo():
    """运行跨域深度与厚度精细化演示"""
    print()
    print("█" * 80)
    print("  PEMQT 跨域深度与厚度精细化模型")
    print("  Cross-Domain Depth & Thickness Refinement")
    print("█" * 80)

    # ── 1. MTJ 堆叠配置 ──
    print("\n" + "▄" * 80)
    print("  [1] MTJ 多层膜堆叠厚度配置")
    print("▄" * 80)

    stack = MTJStackProfile(
        t_mgo_nm=1.0,
        t_fl_cofeb_nm=1.5,
        t_rl_cofeb_nm=2.0,
        mtj_diameter_nm=70.0,
        mgo_interface_rms_nm=0.05,
    )
    print(f"\n  MTJ 堆叠配置:")
    print(f"    总堆叠厚度: {stack.total_stack_nm:.1f} nm")
    print(f"    MTJ 面积: {stack.area_um2:.4f} μm²")
    print(f"    自由层体积: {stack.free_layer_volume_m3:.2e} m³")
    print(f"\n  各层厚度 (nm):")
    layers = [
        ("W Seed", stack.w_seed_nm),
        ("Pt Seed", stack.pt_seed_nm),
        ("PL CoFeB", stack.t_pl_cofeb_nm),
        ("Spacer", stack.pl_interlayer_nm),
        ("RL CoFeB", stack.t_rl_cofeb_nm),
        ("MgO Barrier", stack.t_mgo_nm),
        ("FL CoFeB", stack.t_fl_cofeb_nm),
        ("Ta Cap (thin)", stack.fl_ta_cap_nm),
        ("Cap (thick)", stack.fl_capping_nm),
    ]
    for name, t in layers:
        print(f"    {name:>15s}: {t:.2f} nm")

    # ── 2. 厚度扫描 ──
    print("\n" + "▄" * 80)
    print("  [2] 厚度参数扫描 — MgO × CoFeB 厚度对关键指标影响")
    print("▄" * 80)

    scan = RefinementAnalyzer.thickness_scan(
        MTJStackProfile(t_mgo_nm=1.0, t_fl_cofeb_nm=1.5, mtj_diameter_nm=70.0),
        mgo_range=(0.6, 2.0, 5), fm_range=(0.8, 2.5, 5)
    )

    print(f"\n  {'t_MgO':>7s} {'t_FM':>7s} {'TMR%':>8s} {'RA':>8s} {'VBD':>7s} "
          f"{'ξ_VCMA':>9s} {'Δ':>6s} {'α':>7s} {'T_C':>7s}")
    print(f"  {'─'*70}")
    for d in scan["data"][::5]:  # 每5个采样点
        print(f"  {d['t_mgo_nm']:>6.1f} {d['t_fm_nm']:>6.1f} "
              f"{d['tmr_pct']:>7.1f} {d['ra_ohm_um2']:>7.1f} "
              f"{d['vbd_v']:>6.2f} {d['vcma_fj_vm']:>8.1f} "
              f"{d['delta']:>5.1f} {d['alpha']:>6.4f} {d['tc_k']:>6.0f}")

    print("\n  厚度推荐:")
    for rec in scan["recommendations"]:
        print(f"    - {rec}")

    # ── 3. 单点厚度物理验证 ──
    print("\n" + "▄" * 80)
    print("  [3] 当前厚度参数下的物理效应计算")
    print("▄" * 80)

    td = ThicknessDependentPhysics
    print(f"\n  MgO barrier (t={stack.t_mgo_nm}nm):")
    print(f"    TMR 比: {td.tmr_vs_mgo_thickness(stack.t_mgo_nm)*100:.1f}%")
    print(f"    RA 积: {td.ra_product_vs_mgo_thickness(stack.t_mgo_nm):.2f} Ω·μm²")
    print(f"    击穿电压: {td.mgo_breakdown_voltage(stack.t_mgo_nm):.2f} V")
    print(f"    势垒透明度: {td.barrier_transparency(stack.t_mgo_nm):.4f}")

    print(f"\n  CoFeB free layer (t={stack.t_fl_cofeb_nm}nm):")
    print(f"    VCMA 系数: {td.vcma_coefficient_vs_thickness(stack.t_fl_cofeb_nm):.1f} fJ/V·m")
    print(f"    有效各向异性 K_eff: {td.perpendicular_anisotropy_k_eff(stack.t_fl_cofeb_nm):.1e} J/m³")
    print(f"    热稳定因子 Δ: {td.thermal_stability_factor(stack.t_fl_cofeb_nm, stack.t_mgo_nm, mtj_diameter_nm=70):.0f}")
    print(f"    STT 效率: {td.stt_efficiency_vs_thickness(stack.t_fl_cofeb_nm):.4f}")
    print(f"    Gilbert 阻尼 α: {td.gilbert_damping_vs_thickness(stack.t_fl_cofeb_nm):.4f}")
    print(f"    居里温度: {td.curie_temp_vs_thickness(stack.t_fl_cofeb_nm):.0f} K")
    print(f"    偶极场: {td.dipole_field_vs_thickness(stack.t_fl_cofeb_nm, stack.t_rl_cofeb_nm):.1f} A/m")

    # ── 4. 深度耦合通道 ──
    print("\n" + "▄" * 80)
    print("  [4] 深度多通道耦合模型")
    print("▄" * 80)

    deep = DeepCouplingMatrix()
    n_total = 0
    print(f"\n  耦合对展开: {len(deep.channels)} 对 → "
          f"{sum(len(v) for v in deep.channels.values())} 通道")
    print(f"\n  {'耦合对':>12s} {'通道数':>6s} {'物理机制':>30s}")
    print(f"  {'─'*50}")
    for (fi, ti), chs in sorted(deep.channels.items()):
        mechanisms = ", ".join(c.mechanism.split("→")[0] for c in chs[:2])
        print(f"  {DeepCouplingMatrix.DOMAIN_NAMES[fi][:2]}→"
              f"{DeepCouplingMatrix.DOMAIN_NAMES[ti][:2]:>8s} "
              f"{len(chs):>5d}  {mechanisms}")

    # ── 5. 精细循环 + 耦合对比 ──
    print("\n" + "▄" * 80)
    print("  [5] 五域精细循环 + 深度耦合对比")
    print("▄" * 80)

    from photo_electro_magnetic_quantum_thermal_cycle import PEMQTFineCycle, PEMQTCycleReporter

    cycle = PEMQTFineCycle(
        wavelength_nm=850.0,
        optical_power_mw=2.0,
        bias_voltage_v=0.3,
        ambient_temp_k=300.0,
    )

    # 应用厚度精细化参数
    cycle.mgo_thickness_nm = stack.t_mgo_nm
    cycle.t_fm_nm = stack.t_fl_cofeb_nm
    cycle.mtj_size_nm = stack.mtj_diameter_nm
    cycle._init_physical_params()

    # 运行循环
    history = cycle.run_cycle(n_steps=500)

    print(f"\n  循环完成: {len(history)} 步, {cycle.time_ps:.0f} ps")

    # 生成驱动信号并计算深度耦合
    signals = RefinedDriveSignals.from_cycle_state(cycle)
    deep_results = deep.compute_all_couplings(signals)
    deep_summary = deep.get_coupling_summary(deep_results)

    comparison = RefinementAnalyzer.coupling_depth_comparison(cycle)

    print(f"\n  {'耦合':>16s} {'传统':>10s} {'深度多通道':>12s} {'通道数':>6s} {'增强比':>8s}")
    print(f"  {'─'*56}")
    for c in comparison["comparison"]:
        enh = c["enhancement"]
        enh_str = f"{enh:.1f}×" if enh != float('inf') else "N/A"
        print(f"  {c['coupling']:>16s} {c['traditional_single']:>10.4f} "
              f"{c['deep_multi_channel']:>12.4f} {c['active_channels']:>5d} "
              f"{enh_str:>8s}")

    # 深度耦合通道明细 (Top 5)
    print(f"\n  深度耦合通道明细 (Top 5):")
    print(f"  {'耦合':>12s} {'通道':>20s} {'强度':>8s} {'非线性':>6s} {'τ(ps)':>7s}")
    print(f"  {'─'*56}")
    for ds in deep_summary[:5]:
        for ch_name, ch_val in ds["channels"].items():
            if not ch_name.startswith("_"):
                print(f"  {ds['from'][:2]}→{ds['to'][:2]:>6s} {ch_name:>20s} "
                      f"{ch_val:>8.4f}")

    # ── 6. 性能影响评估 ──
    print("\n" + "▄" * 80)
    print("  [6] 精细化前后性能影响评估")
    print("▄" * 80)

    report = PEMQTCycleReporter.full_report(cycle)
    # 只输出关键行
    for line in report.split("\n"):
        if "循环质量评分" in line or "保真度" in line or "温度" in line or \
           "总能量" in line or "有效效率" in line:
            print(f"  {line.strip()}")

    # ── 总结 ──
    print("\n" + "█" * 80)
    print("  精细化总结: Thickness + Cross-Domain Coupling Refinement")
    print("█" * 80)

    print(f"""
  厚度精细化 (Thickness Refinement):
    • MTJ 多层膜完整堆叠: {len(layers)} 层, 总厚 {stack.total_stack_nm:.1f} nm
    • MgO 势垒: t={stack.t_mgo_nm}nm, TMR={td.tmr_vs_mgo_thickness(stack.t_mgo_nm)*100:.0f}%, 
      RA={td.ra_product_vs_mgo_thickness(stack.t_mgo_nm):.1f} Ω·μm², VBD={td.mgo_breakdown_voltage(stack.t_mgo_nm):.2f}V
    • CoFeB 自由层: t={stack.t_fl_cofeb_nm}nm, Δ={td.thermal_stability_factor(stack.t_fl_cofeb_nm, stack.t_mgo_nm, mtj_diameter_nm=70):.0f},
      ξ_VCMA={td.vcma_coefficient_vs_thickness(stack.t_fl_cofeb_nm):.0f} fJ/V·m
    • 厚度依赖物理效应: 完整 TMR 模型, VCMA系数, 热稳定因子, 阻尼, 居里温度等

  跨域耦合深度 (Cross-Domain Coupling Depth):
    • {len(deep.channels)} 对耦合展开为 {comparison['n_total_channels']} 个物理通道
    • 每通道独立: 非线性指数, 饱和限, 阈值, 历史依赖
    • 与传统模型对比: 多通道聚合强度/传统单通道强度 → 精细化因子
    • E→M 最丰富: VCMA + STT + Oersted场 + SOT (4通道)
    • Th→Q 最精细: 声子散射 + 电荷噪声 + 自旋涨落 (3通道)
    • 动态响应: 时间常数从 0.05ps (GMR) 到 50ps (磁量子纠缠)
    """)

    print("█" * 80)
    print("  Refinement Demo Complete")
    print("█" * 80)
    print()


if __name__ == "__main__":
    run_refinement_demo()