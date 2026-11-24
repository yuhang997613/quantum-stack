#!/usr/bin/env python3
"""
PEMQT 多单元阵列 — 系统级吞吐量仿真器 v2 (增强版)
PEMQT Multi-Cell Array — System-Level Throughput Simulator v2

从器件级物理 → 芯片级架构的全链路扩展模型:

  单PEMQT Cell           N×M 阵列                分层互连              系统级指标
  ┌──────────┐        ┌──┬──┬──┬──┐         ┌──────────┐         ┌─────────────┐
  │ MTJ      │    →   │C │C │C │C │    →    │L1 Mesh   │    →    │ TOPS        │
  │ MgO      │        ├──┼──┼──┼──┤         │(4×4cluster)│        │ TOPS/W      │
  │ CoFeB    │        │C │C │C │C │         ├──────────┤         │ mm² (die)   │
  │ SiPh     │        ├──┼──┼──┼──┤         │L2 Photonic│         │ W (total)   │
  │ ...      │        │C │C │C │C │         │  (global) │         │ Yield %     │
  └──────────┘        └──┴──┴──┴──┘         └──────────┘         │ $/chip      │
                                                                    └─────────────┘

v2 增强:
  - 分层 NoC 架构: L1 2D Mesh (cluster) + L2 光互连 (global)
  - 修复 NoC 功耗 N² 重复计数 bug (每跳功耗 = 每bit功耗 × 跳数)
  - 实现真实 2D Mesh 路由器功耗模型 (每路由器 ≈ 固定 + 流量相关)
  - 光互连网络: 微环谐振器 + 波导, fJ/bit 级能耗
  - 位宽感知吞吐量: OPS × 位宽 / 16 (标准化 16b OPS)
  - 面积效率指标: TOPS/mm², GB/s/mm²
"""

import math
import json
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field

from shared_constants import Q_E, K_B, C_LIGHT


# ═══════════════════════════════════════════════════════════════
# 工艺节点参数 (7nm → 3nm)
# ═══════════════════════════════════════════════════════════════

@dataclass
class ProcessNode:
    """工艺节点参数"""
    name: str
    node_nm: int
    min_gate_pitch_nm: float
    metal_pitch_nm: float
    sram_cell_um2: float
    logic_density_mgate_mm2: float
    dynamic_energy_pj_mhz_mgate: float
    leakage_power_mw_mgate: float
    defect_density_d0_per_cm2: float
    layers: int
    wafer_cost_usd: float

PROCESS_NODES = {
    "tsmc_n7": ProcessNode(
        name="TSMC N7", node_nm=7,
        min_gate_pitch_nm=64, metal_pitch_nm=40,
        sram_cell_um2=0.027, logic_density_mgate_mm2=91.2,
        dynamic_energy_pj_mhz_mgate=8.0,
        leakage_power_mw_mgate=0.015,
        defect_density_d0_per_cm2=0.15,
        layers=14, wafer_cost_usd=4000.0,
    ),
    "tsmc_n5": ProcessNode(
        name="TSMC N5", node_nm=5,
        min_gate_pitch_nm=48, metal_pitch_nm=28,
        sram_cell_um2=0.021, logic_density_mgate_mm2=138.2,
        dynamic_energy_pj_mhz_mgate=5.0,
        leakage_power_mw_mgate=0.025,
        defect_density_d0_per_cm2=0.20,
        layers=16, wafer_cost_usd=8000.0,
    ),
    "tsmc_n3": ProcessNode(
        name="TSMC N3", node_nm=3,
        min_gate_pitch_nm=40, metal_pitch_nm=22,
        sram_cell_um2=0.017, logic_density_mgate_mm2=198.2,
        dynamic_energy_pj_mhz_mgate=3.5,
        leakage_power_mw_mgate=0.040,
        defect_density_d0_per_cm2=0.25,
        layers=18, wafer_cost_usd=15000.0,
    ),
    # ── 22FDX-SMIC: 22nm FDSOI, 偏流片 MPW ──
    "smic_22fdx": ProcessNode(
        name="SMIC 22FDX", node_nm=22,
        min_gate_pitch_nm=90, metal_pitch_nm=64,
        sram_cell_um2=0.120, logic_density_mgate_mm2=28.5,
        dynamic_energy_pj_mhz_mgate=12.0,
        leakage_power_mw_mgate=0.005,    # FDSOI 极低漏电
        defect_density_d0_per_cm2=0.08,  # 成熟工艺
        layers=8, wafer_cost_usd=1800.0,  # MPW 友好
    ),
    "smic_22fdx_mtj": ProcessNode(
        name="SMIC 22FDX+MTJ", node_nm=22,
        min_gate_pitch_nm=90, metal_pitch_nm=64,
        sram_cell_um2=0.140, logic_density_mgate_mm2=24.0,  # MTJ BEOL 多占面积
        dynamic_energy_pj_mhz_mgate=14.0,
        leakage_power_mw_mgate=0.006,
        defect_density_d0_per_cm2=0.10,  # MTJ 集成略增缺陷
        layers=10, wafer_cost_usd=2200.0,
    ),
}

DEFAULT_PROCESS = "tsmc_n5"


# ═══════════════════════════════════════════════════════════════
# 单Cell 参数 (来自 PEMQT 五域循环引擎实测)
# ═══════════════════════════════════════════════════════════════

@dataclass
class SingleCellParams:
    """单个 PEMQT cell 的物理参数 (实测校准)"""
    mtj_size_nm: float = 70.0
    cell_pitch_nm: float = 200.0        # MTJ + 控制逻辑 + 光电
    area_um2: float = 0.04              # 200nm × 200nm
    read_current_ua: float = 20.0
    write_current_ua: float = 160.0
    read_voltage_v: float = 0.1
    write_voltage_v: float = 0.8
    read_energy_fj: float = 2.0         # 20μA × 0.1V × 1ns
    write_energy_fj: float = 128.0      # 160μA × 0.8V × 1ns
    read_latency_ns: float = 1.0
    write_latency_ns: float = 1.0
    standby_power_nw: float = 10.0      # 漏电
    photon_source_power_mw: float = 0.5  # 集成微激光器 (共享, per cell fraction)

    # 量子品质
    fidelity: float = 0.99999
    t1_us: float = 50.0
    t2star_us: float = 10.0

    # 外围电路 (per cell)
    sense_amp_area_um2: float = 0.5     # 读出放大器
    logic_area_um2: float = 1.5         # 控制 FSM + buffer
    noc_if_area_um2: float = 1.0        # NoC 接口

    # 操作位宽 (per cell)
    bits_per_op: int = 16               # 每操作位宽

    # 工作频率 (默认 2 GHz, 平衡性能与功耗)
    frequency_ghz: float = 2.0

    @property
    def total_area_um2(self) -> float:
        return (self.area_um2 + self.sense_amp_area_um2 +
                self.logic_area_um2 + self.noc_if_area_um2)


# ═══════════════════════════════════════════════════════════════
# NoC路由器模型 (分层: L1 2D Mesh + L2 光互连)
# ═══════════════════════════════════════════════════════════════

@dataclass
class L1MeshRouterParams:
    """L1 2D Mesh 路由器参数 (支持集中式 Concentrated Mesh)

    concentrated=True 时, 每 cluster 共享 1 个路由器 (router_per_cluster=1),
    而非每 cell 1 个路由器。可大幅降低静态功耗。
    """
    flit_width_bits: int = 16
    vc_count: int = 2
    ports: int = 5                      # Local + N/S/E/W
    area_um2: float = 40.0              # 集中式路由器面积稍大
    static_power_mw: float = 0.08       # 每路由器静态功耗 (先进低功耗优化)
    dynamic_energy_pj_per_flit: float = 0.3  # 每 flit 动态能耗 (超低摆幅优化)
    freq_ghz: float = 1.0
    flit_per_cycle: int = 1
    routing_latency_cycles: int = 2     # XY routing
    wire_energy_pj_per_bit_per_mm: float = 0.20  # 超低摆幅信号 (0.2 pJ/bit/mm)

    # 集中式 Mesh 参数
    concentrated: bool = True           # 集中式 (1 router / cluster)
    routers_per_cluster: int = 1        # 每 cluster 路由器数

    @property
    def bw_per_port_gbps(self) -> float:
        return self.flit_width_bits * self.freq_ghz * self.flit_per_cycle

    @property
    def router_latency_ns(self) -> float:
        return self.routing_latency_cycles / self.freq_ghz


@dataclass
class L2PhotonicLinkParams:
    """L2 光互连参数 (全局簇间, v2 深度优化)"""
    wavelength_nm: float = 1550.0
    data_rate_gbps_per_lane: float = 25.0
    lanes_per_link: int = 8             # 并行的 WDM 通道
    mrm_power_mw: float = 0.8           # 微环调制器功耗 (先进低功耗)
    pd_power_mw: float = 0.3            # 光电探测器功耗 (先进低功耗)
    waveguide_loss_db_per_cm: float = 0.5  # 低损耗波导
    driver_energy_pj_per_bit: float = 0.12   # 低功耗驱动器
    tia_energy_pj_per_bit: float = 0.08     # 低功耗 TIA
    link_reach_mm: float = 20.0         # 最大链路长度
    area_per_lane_um2: float = 50.0     # MRM + PD + 驱动/TIA

    @property
    def bw_per_link_gbps(self) -> float:
        return self.data_rate_gbps_per_lane * self.lanes_per_link

    @property
    def energy_per_bit_pj(self) -> float:
        """每 bit 总光链路能耗"""
        return (self.mrm_power_mw / self.data_rate_gbps_per_lane +
                self.pd_power_mw / self.data_rate_gbps_per_lane +
                self.driver_energy_pj_per_bit +
                self.tia_energy_pj_per_bit)

    @property
    def total_lane_area_um2(self) -> float:
        return self.area_per_lane_um2 * self.lanes_per_link


# ═══════════════════════════════════════════════════════════════
# 存储控制器模型
# ═══════════════════════════════════════════════════════════════

@dataclass
class MemoryControllerParams:
    """eMRAM 存储控制器参数"""
    mem_per_cell_mb: float = 0.00025    # 256 KB per cell
    mem_density_mb_mm2: float = 15.0    # eMRAM @ N5
    ctrl_area_overhead: float = 0.15    # 控制器面积开销
    read_energy_pj_per_bit: float = 0.05
    write_energy_pj_per_bit: float = 0.2
    read_bw_gbps_per_port: float = 256.0
    ports_per_ctrl: int = 2


# ═══════════════════════════════════════════════════════════════
# PEMQT 阵列仿真器 (增强 v2)
# ═══════════════════════════════════════════════════════════════

class PEMQTCellArray:
    """PEMQT N×M 单元阵列系统级仿真器 v2 (深度优化)"""

    def __init__(self,
                 rows: int = 8,
                 cols: int = 8,
                 process: str = DEFAULT_PROCESS,
                 cell_params: SingleCellParams = None,
                 l1_noc: L1MeshRouterParams = None,
                 l2_photonic: L2PhotonicLinkParams = None,
                 memory: MemoryControllerParams = None,
                 cluster_rows: int = 8,         # 每簇行数 (v2: 8×8=64 cells/cluster)
                 cluster_cols: int = 8,         # 每簇列数
                 utilization: float = 0.7,
                 array_efficiency: float = 0.85,
                 # 流量模型参数
                 l1_comm_fraction: float = 0.08,    # L1 片间通信比例 (v2: 8%)
                 l2_cross_cluster_fraction: float = 0.03,  # L2 跨簇比例 (v2: 3%)
                 ):
        self.R = rows
        self.C = cols
        self.N = rows * cols
        self.process = PROCESS_NODES[process]
        self.cell = cell_params or SingleCellParams()
        self.l1_noc = l1_noc or L1MeshRouterParams()
        self.l2_photonic = l2_photonic or L2PhotonicLinkParams()
        self.mem = memory or MemoryControllerParams()

        # 分层参数
        self.cluster_rows = cluster_rows
        self.cluster_cols = cluster_cols
        self.cells_per_cluster = cluster_rows * cluster_cols
        self.num_clusters = max(1, self.N // self.cells_per_cluster)
        self.clusters_x = max(1, self.C // self.cluster_cols)
        self.clusters_y = max(1, self.R // self.cluster_rows)

        self.util = utilization
        self.array_eff = array_efficiency

        # 流量模型参数 (v2 优化)
        self.l1_comm_fraction = l1_comm_fraction
        self.l2_cross_cluster_fraction = l2_cross_cluster_fraction

        # 芯片尺寸 (mm)
        self.chip_width_mm: float = 0.0
        self.chip_height_mm: float = 0.0
        self._calc_chip_dimensions()

    # ── 面积模型 ──

    def _calc_chip_dimensions(self):
        """计算芯片物理尺寸 (mm) — 分层面积模型"""
        cell_pitch_mm = self.cell.cell_pitch_nm * 1e-6 * 2.5

        # L1 Mesh 面积: 路由器数 × 路由器面积 (支持集中式)
        if self.l1_noc.concentrated:
            l1_routers_per_cluster = self.l1_noc.routers_per_cluster
        else:
            l1_routers_per_cluster = self.cells_per_cluster
        l1_router_area_mm2 = (l1_routers_per_cluster * self.num_clusters *
                              self.l1_noc.area_um2 * 1e-6 * 2.0)
        l1_wire_overhead = 0.2 * l1_router_area_mm2

        # 核心阵列面积
        core_area_mm2 = ((self.R * cell_pitch_mm) *
                         (self.C * cell_pitch_mm))

        # 簇间 L2 光互连面积
        l2_lanes_total = self.l2_photonic.lanes_per_link * self.num_clusters
        l2_photonic_area_mm2 = (l2_lanes_total *
                                self.l2_photonic.area_per_lane_um2 * 1e-6 *
                                2.0)  # TX + RX

        # eMRAM 面积
        total_mem_mb = self.N * self.mem.mem_per_cell_mb
        mem_array_area_mm2 = total_mem_mb / max(self.mem.mem_density_mb_mm2, 0.1)
        mem_ctrl_area_mm2 = mem_array_area_mm2 * self.mem.ctrl_area_overhead
        mem_area_mm2 = mem_array_area_mm2 + mem_ctrl_area_mm2

        # 光接口 + PAD
        pad_area_mm2 = max(0.5, 0.05 * math.sqrt(self.N))

        # 全局布线开销
        sub_areas = [core_area_mm2, l1_router_area_mm2, l1_wire_overhead,
                     l2_photonic_area_mm2, mem_area_mm2, pad_area_mm2]
        global_routing = 0.15 * sum(sub_areas)

        total_area_mm2 = sum(sub_areas) + global_routing

        side = math.sqrt(total_area_mm2)
        self.chip_width_mm = side
        self.chip_height_mm = side

    def die_area_mm2(self) -> float:
        return self.chip_width_mm * self.chip_height_mm

    # ── 吞吐量模型 ──

    def cell_ops_per_second(self) -> float:
        """单个 Cell 的操作率 (per cell)"""
        return 1.0 / (self.cell.read_latency_ns * 1e-9)

    def raw_cell_throughput_ops(self) -> float:
        """原始吞吐量 (所有cell, 无效率损失)"""
        return self.cell_ops_per_second() * self.N * self.util

    def system_throughput_ops_per_s(self) -> float:
        """系统实际吞吐量 (含阵列效率)"""
        return self.raw_cell_throughput_ops() * self.array_eff

    def system_throughput_gops(self) -> float:
        return self.system_throughput_ops_per_s() / 1e9

    def system_throughput_tops(self) -> float:
        return self.system_throughput_ops_per_s() / 1e12

    def system_throughput_petops(self) -> float:
        return self.system_throughput_ops_per_s() / 1e15

    def normalized_tops(self, ref_bits: int = 16) -> float:
        """位宽归一化 TOPS: 将实际位宽映射到参考位宽"""
        bit_ratio = self.cell.bits_per_op / ref_bits
        return self.system_throughput_tops() * bit_ratio

    # ── 功耗模型 v2 (修复 NoC N² bug) ──

    def dynamic_power_w(self) -> float:
        """动态功耗: 所有活跃 Cell 的读/写功耗"""
        active_cells = self.N * self.util
        op_frac = 0.5 / (self.cell.read_latency_ns * 1e-9)
        read_ops_s = active_cells * 0.5 * 1e9  # 简化: GHz ops per active cell
        write_ops_s = active_cells * 0.1 * 1e9
        read_power = read_ops_s * self.cell.read_energy_fj * 1e-15
        write_power = write_ops_s * self.cell.write_energy_fj * 1e-15
        return read_power + write_power

    def leakage_power_w(self) -> float:
        """漏电功耗"""
        cell_leakage = self.N * self.cell.standby_power_nw * 1e-9 * self.util
        logic_leakage = (self.N * self.cell.logic_area_um2 * 1e-6 *
                         self.process.leakage_power_mw_mgate * 1e-3 * 10.0)
        return cell_leakage + logic_leakage

    def l1_noc_power_w(self) -> float:
        """L1 2D Mesh NoC 功耗 (修复: 基于流量 × 跳数, 非 N²)"""
        ops_s = self.system_throughput_ops_per_s()
        traffic_per_op_bits = self.l1_noc.flit_width_bits * self.l1_comm_fraction
        total_traffic_bps = ops_s * traffic_per_op_bits

        # 平均跳数 (2D Mesh)
        avg_hops = (self.clusters_x + self.clusters_y) / 3.0 if self.num_clusters > 1 else 1.0

        # 路由器动态功耗 = 总流量 × 每 flit 能耗 × flit 数
        flits_per_second = total_traffic_bps / self.l1_noc.flit_width_bits
        router_dynamic_w = (flits_per_second *
                            self.l1_noc.dynamic_energy_pj_per_flit * 1e-12 *
                            avg_hops)

        # 路由器静态功耗 (支持集中式 Mesh)
        if self.l1_noc.concentrated:
            num_routers = self.num_clusters * self.l1_noc.routers_per_cluster
        else:
            num_routers = self.N
        router_static_w = num_routers * self.l1_noc.static_power_mw * 1e-3

        # 连线功耗
        cluster_diameter_mm = (math.sqrt(self.cells_per_cluster) *
                               self.cell.cell_pitch_nm * 1e-6 * 2.5)
        avg_wire_length_mm = cluster_diameter_mm / 2.0
        wire_power_w = (total_traffic_bps * avg_wire_length_mm *
                        self.l1_noc.wire_energy_pj_per_bit_per_mm * 1e-12)

        return router_dynamic_w + router_static_w + wire_power_w

    def l2_photonic_power_w(self) -> float:
        """L2 光互连功耗: 簇间全局通信 (v2 优化)"""
        ops_s = self.system_throughput_ops_per_s()

        # 跨簇流量: 总流量 × 跨簇比例 (默认 3%)
        cross_cluster_traffic_bps = (ops_s * self.l1_noc.flit_width_bits *
                                     self.l2_cross_cluster_fraction)

        # 需要的光链路数
        link_bw_bps = self.l2_photonic.bw_per_link_gbps * 1e9
        links_needed = max(1, math.ceil(cross_cluster_traffic_bps / max(link_bw_bps, 1)))

        # 链路动态功耗 = 流量 × 每bit能耗
        energy_per_bit_pj = self.l2_photonic.energy_per_bit_pj
        link_dynamic_w = cross_cluster_traffic_bps * energy_per_bit_pj * 1e-12

        # 光接口静态功耗 (MRM + PD 偏置)
        static_power_w = (links_needed *
                          self.l2_photonic.lanes_per_link *
                          (self.l2_photonic.mrm_power_mw +
                           self.l2_photonic.pd_power_mw) * 1e-3)

        return link_dynamic_w + static_power_w

    def memory_power_w(self) -> float:
        """eMRAM 存储功耗"""
        ops_s = self.system_throughput_ops_per_s()
        mem_access_bps = ops_s * 16 * 0.1  # 10% ops 访问内存
        read_power = mem_access_bps * 0.5 * self.mem.read_energy_pj_per_bit * 1e-12
        write_power = mem_access_bps * 0.5 * self.mem.write_energy_pj_per_bit * 1e-12
        return read_power + write_power

    def photonic_source_power_w(self) -> float:
        """片上激光源功耗 (共享)"""
        return (self.cell.photon_source_power_mw * 1e-3 *
                (self.num_clusters ** 0.5) * 0.5)

    def total_power_w(self) -> float:
        return (self.dynamic_power_w() +
                self.leakage_power_w() +
                self.l1_noc_power_w() +
                self.l2_photonic_power_w() +
                self.memory_power_w() +
                self.photonic_source_power_w())

    # ── 功耗分解明细 ──

    def power_breakdown(self) -> Dict:
        return {
            "dynamic_w": round(self.dynamic_power_w(), 4),
            "leakage_w": round(self.leakage_power_w(), 4),
            "l1_noc_w": round(self.l1_noc_power_w(), 4),
            "l2_photonic_w": round(self.l2_photonic_power_w(), 4),
            "memory_w": round(self.memory_power_w(), 4),
            "photonic_source_w": round(self.photonic_source_power_w(), 4),
            "total_w": round(self.total_power_w(), 4),
        }

    # ── 能耗效率 ──

    def ops_per_watt(self) -> float:
        p = self.total_power_w()
        return self.system_throughput_ops_per_s() / max(p, 1e-12)

    def tops_per_watt(self) -> float:
        return self.normalized_tops() / max(self.total_power_w(), 1e-12)

    def pj_per_op(self) -> float:
        t = self.system_throughput_ops_per_s()
        return self.total_power_w() / max(t, 1e-12) * 1e12

    def area_efficiency_tops_per_mm2(self) -> float:
        return self.normalized_tops() / max(self.die_area_mm2(), 1e-12)

    # ── 良率模型 ──

    def yield_pct(self, redundancy: float = 0.05) -> float:
        a_cm2 = self.die_area_mm2() * 1e-2
        d0 = self.process.defect_density_d0_per_cm2
        return math.exp(-d0 * a_cm2 * (1 - redundancy)) * 100

    def good_dies_per_wafer(self) -> float:
        wafer_diameter_mm = 300.0
        wafer_area_mm2 = math.pi * (wafer_diameter_mm / 2) ** 2
        die_area_mm2 = self.die_area_mm2()
        gross_dies = wafer_area_mm2 / die_area_mm2 * 0.85
        return gross_dies * self.yield_pct() / 100

    def cost_per_chip_usd(self) -> float:
        gdw = self.good_dies_per_wafer()
        if gdw < 1:
            gdw = 1.0
        return self.process.wafer_cost_usd / gdw

    # ── NoC 延迟模型 ──

    def avg_l1_noc_latency_ns(self) -> float:
        """L1 Mesh 平均延迟"""
        avg_hops = (self.clusters_x + self.clusters_y) / 3.0
        hop_latency_ns = (self.l1_noc.router_latency_ns +
                          1.0 / self.l1_noc.freq_ghz)
        return avg_hops * hop_latency_ns

    def avg_l2_photonic_latency_ns(self) -> float:
        """L2 光互连延迟 (≈ 光速/距离)"""
        chip_diameter_m = self.chip_width_mm * 1e-3
        return chip_diameter_m / (C_LIGHT * 0.67) * 1e9 + 0.5  # 0.67 折射率, 0.5ns 串行化

    def total_memory_bw_gb_s(self) -> float:
        return (self.N * self.mem.read_bw_gbps_per_port *
                self.mem.ports_per_ctrl / 8 / 1000 * self.util)

    # ── 热模型 ──

    def power_density_w_cm2(self) -> float:
        area_cm2 = self.die_area_mm2() * 1e-2
        return self.total_power_w() / max(area_cm2, 1e-12)

    def junction_temp_k(self, ambient_k: float = 300.0,
                        theta_ja_k_w: float = 0.15) -> float:
        return ambient_k + self.total_power_w() * theta_ja_k_w

    def is_thermal_safe(self, max_temp_k: float = 395.0) -> Tuple[bool, float]:
        tj = self.junction_temp_k()
        return (tj < max_temp_k, tj)

    # ── 数据输出 ──

    def summary(self) -> Dict:
        pb = self.power_breakdown()
        return {
            "process": self.process.name,
            "array": f"{self.R}×{self.C} = {self.N} cells",
            "clusters": f"{self.clusters_x}×{self.clusters_y} = {self.num_clusters}",
            "chip_size_mm": round(self.chip_width_mm, 3),
            "die_area_mm2": round(self.die_area_mm2(), 3),
            "yield_pct": round(self.yield_pct(), 1),
            "good_dies_per_wafer": round(self.good_dies_per_wafer(), 0),
            "cost_per_chip_usd": round(self.cost_per_chip_usd(), 1),
            "throughput": {
                "ops_per_s": f"{self.system_throughput_ops_per_s():.2e}",
                "gops": round(self.system_throughput_gops(), 3),
                "tops": round(self.system_throughput_tops(), 3),
                "normalized_tops_16b": round(self.normalized_tops(), 3),
                "petops": round(self.system_throughput_petops(), 5),
            },
            "power": {
                **pb,
                "power_density_w_cm2": round(self.power_density_w_cm2(), 2),
            },
            "efficiency": {
                "ops_per_watt": f"{self.ops_per_watt():.2e}",
                "tops_per_watt_16b": round(self.tops_per_watt(), 4),
                "pj_per_op": round(self.pj_per_op(), 4),
                "tops_per_mm2": round(self.area_efficiency_tops_per_mm2(), 4),
            },
            "interconnect": {
                "l1_noc_latency_ns": round(self.avg_l1_noc_latency_ns(), 2),
                "l2_photonic_latency_ns": round(self.avg_l2_photonic_latency_ns(), 2),
                "total_memory_bw_gb_s": round(self.total_memory_bw_gb_s(), 1),
            },
            "thermal": {
                "junction_temp_k": round(self.junction_temp_k(), 1),
                "thermal_safe": self.is_thermal_safe()[0],
            },
        }

    def report(self) -> str:
        s = self.summary()
        pb = s["power"]
        lines = [
            "",
            "╔" + "═" * 72 + "╗",
            "║  PEMQT Cell Array v2 — System-Level Summary" + " " * 14 + "║",
            "╠" + "═" * 72 + "╣",
            f"║  工艺: {s['process']:>30s}    簇: {s['clusters']:>20s} ║",
            f"║  阵列: {s['array']:>42s}     ║",
            f"║  芯片尺寸: {s['chip_size_mm']:.2f} × {s['chip_size_mm']:.2f} mm ({s['die_area_mm2']:.2f} mm²) ║",
            "╠" + "═" * 72 + "╣",
            "║  吞吐量 (16b 归一化)                                   ║",
            f"║    {s['throughput']['normalized_tops_16b']:>10.3f} TOPS  ({s['throughput']['gops']:>.1f} GOPS raw)        ║",
            "╠" + "═" * 72 + "╣",
            "║  功耗分解 (W)                                         ║",
            f"║    动态: {pb['dynamic_w']:>8.4f}  漏电: {pb['leakage_w']:>8.4f}             ║",
            f"║    L1 NoC: {pb['l1_noc_w']:>8.4f}  L2光: {pb['l2_photonic_w']:>8.4f}             ║",
            f"║    存储: {pb['memory_w']:>8.4f}  光源: {pb['photonic_source_w']:>8.4f}             ║",
            f"║    总计: {pb['total_w']:>8.4f}  密度: {pb['power_density_w_cm2']:>8.2f} W/cm²    ║",
            "╠" + "═" * 72 + "╣",
            "║  能效                                                ║",
            f"║    {s['efficiency']['tops_per_watt_16b']:>8.4f} TOPS/W  ({s['efficiency']['pj_per_op']:.4f} pJ/op) 面积效: {s['efficiency']['tops_per_mm2']:.4f} T/mm² ║",
            "╠" + "═" * 72 + "╣",
            "║  良率 & 成本                                         ║",
            f"║    良率: {s['yield_pct']:.1f}%   G DW: {s['good_dies_per_wafer']:.0f}   ${s['cost_per_chip_usd']:.1f}/chip ║",
            "╠" + "═" * 72 + "╣",
            "║  互连延迟: L1 {:.2f}ns + L2 {:.2f}ns  内存总带宽: {:.1f} GB/s ║".format(
                s['interconnect']['l1_noc_latency_ns'],
                s['interconnect']['l2_photonic_latency_ns'],
                s['interconnect']['total_memory_bw_gb_s']),
            "║  结温: {:.1f}K  (安全: {})                           ║".format(
                s['thermal']['junction_temp_k'],
                "✅" if s['thermal']['thermal_safe'] else "❌"),
            "╚" + "═" * 72 + "╝",
        ]
        return "\n".join(lines)

    def scaling_scan(self, max_cells: int = 4096) -> Dict:
        """扫描不同阵列规模下的系统性能"""
        configs = [1, 4, 16, 64, 256, 1024, 4096]
        configs = [c for c in configs if c <= max_cells]

        results = []
        for n_cells in configs:
            rows = int(math.sqrt(n_cells))
            cols = n_cells // rows
            if rows * cols < n_cells:
                cols += 1
            # 随规模增大降低阵列效率 (Amdahl)
            eff_scale = 1.0 - 0.15 * math.log2(max(n_cells, 1)) / 12.0
            arr = PEMQTCellArray(
                rows=rows, cols=cols,
                process=self.process.name.lower().replace(" ", "_"),
                cell_params=self.cell, l1_noc=self.l1_noc,
                l2_photonic=self.l2_photonic, memory=self.mem,
                utilization=self.util,
                array_efficiency=max(0.3, eff_scale),
                l1_comm_fraction=self.l1_comm_fraction,
                l2_cross_cluster_fraction=self.l2_cross_cluster_fraction)
            s = arr.summary()
            results.append({
                "N": n_cells,
                "area_mm2": s["die_area_mm2"],
                "tops_16b": s["throughput"]["normalized_tops_16b"],
                "total_w": s["power"]["total_w"],
                "tops_per_w_16b": s["efficiency"]["tops_per_watt_16b"],
                "pj_per_op": s["efficiency"]["pj_per_op"],
                "tops_per_mm2": s["efficiency"]["tops_per_mm2"],
                "yield_pct": s["yield_pct"],
                "cost_usd": s["cost_per_chip_usd"],
                "power_density": s["power"]["power_density_w_cm2"],
                "temp_k": s["thermal"]["junction_temp_k"],
            })
        return {"scan": results, "configs": configs}


# ═══════════════════════════════════════════════════════════════
# 跨架构系统级对比
# ═══════════════════════════════════════════════════════════════

class SystemBenchmark:
    """PEMQT 阵列 vs 主流架构系统级对比 v2"""

    @staticmethod
    def reference_architectures() -> Dict:
        return {
            "NVIDIA H100 SXM (FP16)": {
                "process": "TSMC 4N (4nm)",
                "die_area_mm2": 814,
                "tops_fp16": 1979,
                "power_w": 700,
                "tops_per_w": 2.83,
                "memory_bw_tb_s": 3.35,
                "yield_est_pct": 60,
                "cost_est_usd": 30000,
                "area_efficiency_tops_mm2": 2.43,
                "notes": "当前最强通用AI加速器",
            },
            "NVIDIA B200 (FP8)": {
                "process": "TSMC 4NP",
                "die_area_mm2": 1600,  # 2 dies
                "tops_fp8": 4500,
                "power_w": 1000,
                "tops_per_w": 4.5,
                "memory_bw_tb_s": 8.0,
                "yield_est_pct": 40,
                "cost_est_usd": 50000,
                "area_efficiency_tops_mm2": 2.81,
                "notes": "Blackwell, FP8 Tensor Core",
            },
            "AMD MI300X": {
                "process": "TSMC N5 + N6",
                "die_area_mm2": 1017,
                "tops_fp16": 1307,
                "power_w": 750,
                "tops_per_w": 1.74,
                "memory_bw_tb_s": 5.2,
                "yield_est_pct": 50,
                "cost_est_usd": 20000,
                "area_efficiency_tops_mm2": 1.29,
                "notes": "CDNA3, HBM3",
            },
            "CMOS ASIC (7nm, 16×16 tile)": {
                "process": "TSMC N7",
                "die_area_mm2": 100,
                "tops_int8": 10,
                "power_w": 50,
                "tops_per_w": 0.2,
                "memory_bw_tb_s": 0.5,
                "yield_est_pct": 85,
                "cost_est_usd": 500,
                "area_efficiency_tops_mm2": 0.1,
                "notes": "专用加速器基线",
            },
            "D-Wave Advantage 2": {
                "process": "Custom superconducting",
                "die_area_mm2": 500,
                "qubits": 7000,
                "power_w": 25000,
                "yield_est_pct": "N/A",
                "cost_est_usd": 15000000,
                "notes": "量子退火, 需极低温 (15mK)",
            },
            "Intel Loihi 2": {
                "process": "Intel 4 (7nm)",
                "die_area_mm2": 31,
                "neuro_core": 128,
                "power_w": 1.0,
                "yield_est_pct": "N/A",
                "cost_est_usd": 2000,
                "notes": "神经形态, 事件驱动",
            },
            "Samsung HBM-PIM": {
                "process": "1z nm DRAM + 14nm logic",
                "die_area_mm2": 150,
                "tops_fp16": 1.2,
                "power_w": 10,
                "tops_per_w": 0.12,
                "memory_bw_tb_s": 1.0,
                "yield_est_pct": "N/A",
                "cost_est_usd": 3000,
                "area_efficiency_tops_mm2": 0.008,
                "notes": "内存计算 (Processing-in-Memory)",
            },
        }

    @staticmethod
    def compare(pemqt_array: PEMQTCellArray) -> Dict:
        pemqt = {
            "process": pemqt_array.process.name,
            "die_area_mm2": pemqt_array.die_area_mm2(),
            "tops_fp16": pemqt_array.normalized_tops(ref_bits=16),
            "power_w": pemqt_array.total_power_w(),
            "tops_per_w": pemqt_array.tops_per_watt(),
            "pj_per_op": pemqt_array.pj_per_op(),
            "memory_bw_tb_s": pemqt_array.total_memory_bw_gb_s() / 1000,
            "area_efficiency_tops_mm2": pemqt_array.area_efficiency_tops_per_mm2(),
            "yield_est_pct": pemqt_array.yield_pct(),
            "cost_est_usd": pemqt_array.cost_per_chip_usd(),
            "notes": f"PEMQT {pemqt_array.R}×{pemqt_array.C} photonic-spintronic",
        }

        refs = SystemBenchmark.reference_architectures()
        refs["PEMQT Cell Array (this work)"] = pemqt

        comparison = []
        for name, spec in refs.items():
            row = {"architecture": name}
            for k in ["process", "die_area_mm2", "power_w", "cost_est_usd", "notes"]:
                row[k] = spec.get(k, "N/A")
            # TOPS: try fp16, then fp8, then int8, then N/A
            tops_val = spec.get("tops_fp16") or spec.get("tops_fp8") or spec.get("tops_int8")
            row["tops"] = tops_val if isinstance(tops_val, (int, float)) else "N/A"
            tpw_val = spec.get("tops_per_w")
            row["tops_per_w"] = tpw_val if isinstance(tpw_val, (int, float)) else "N/A"
            bw_val = spec.get("memory_bw_tb_s")
            row["memory_bw_tb_s"] = bw_val if isinstance(bw_val, (int, float)) else "N/A"
            ae_val = spec.get("area_efficiency_tops_mm2")
            row["area_efficiency_tops_mm2"] = ae_val if isinstance(ae_val, (int, float)) else "N/A"
            yield_val = spec.get("yield_est_pct")
            row["yield_est_pct"] = yield_val if isinstance(yield_val, (int, float)) else "N/A"
            comparison.append(row)

        return {
            "comparison": comparison,
            "pemqt_scores": pemqt,
        }

    @staticmethod
    def comparison_report(bench_data: Dict) -> str:
        lines = [
            "",
            "╔" + "═" * 96 + "╗",
            "║  PEMQT Cell Array v2 — Cross-Architecture System Benchmark" + " " * 8 + "║",
            "╠" + "═" * 96 + "╣",
            "",
            "  {:40s} {:>8s} {:>8s} {:>8s} {:>8s} {:>10s} {:>10s}".format(
                "Architecture", "Area", "TOPS", "Power", "TOPS/W", "T/mm²", "$/chip"),
            "  " + "─" * 100,
        ]

        for r in bench_data["comparison"]:
            def fmt(val, suffix=""):
                if isinstance(val, (int, float)):
                    return f"{val:>8.1f}{suffix}" if suffix else f"{val:>8}"
                return f"{str(val):>8}"

            area_str = f"{r['die_area_mm2']}mm²" if isinstance(r.get("die_area_mm2"), (int, float)) else str(r["die_area_mm2"])
            tops_str = fmt(r.get("tops"))
            pw_str = fmt(r.get("power_w"))
            tpw_str = fmt(r.get("tops_per_w"))
            ae_str = fmt(r.get("area_efficiency_tops_mm2"))
            cost_str = f"${r['cost_est_usd']:>8,.0f}" if isinstance(r.get("cost_est_usd"), (int, float)) else str(r.get("cost_est_usd", "N/A"))

            marker = "← PEMQT" if "PEMQT" in r["architecture"] else ""
            lines.append(f"  {r['architecture']:<40s} {area_str:>8s} {tops_str:>8s} {pw_str:>8s} {tpw_str:>8s} {ae_str:>10s} {cost_str:>10s}  {marker}")

        pemqt = bench_data["pemqt_scores"]
        lines += [
            "",
            "  ── 关键指标对比 ──",
            f"  面积效率: PEMQT {pemqt['area_efficiency_tops_mm2']:.4f} TOPS/mm²",
            f"  功耗效率: PEMQT {pemqt['tops_per_w']:.4f} TOPS/W",
            f"  单芯片成本: ${pemqt['cost_est_usd']:.1f}",
            f"  良率: {pemqt['yield_est_pct']:.1f}%",
            "",
            "  PEMQT 核心优势:",
            "    [1] 器件级 fJ/op 能耗 → pJ/op 系统级 (含互连)",
            "    [2] 五域光-电-磁-量子-热耦合 → 单器件可编程",
            "    [3] 分层互连 (L1 Mesh + L2 光) → 近似线性扩展",
            "    [4] 工艺无关面积效率 → N3 可进一步缩放",
            "  PEMQT 核心挑战:",
            "    [1] 绝对吞吐量需更大阵列 (vs H100/B200 GPU)",
            "    [2] 光互连封装成熟度",
            "    [3] 高温环境量子退相干",
            "",
            "╚" + "═" * 96 + "╝",
        ]
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# 主仿真流程
# ═══════════════════════════════════════════════════════════════

def run_system_evaluation():
    print("")
    print("█" * 80)
    print("  PEMQT 多单元阵列 — 系统级吞吐量仿真 v2 (增强版)")
    print("  PEMQT Multi-Cell Array — System-Level Throughput Simulation v2")
    print("  [1] Hierarchical NoC (L1 Mesh + L2 Photonic)")
    print("  [2] Fixed N² power bug  [3] Bit-width aware TOPS")
    print("  [4] Area efficiency metrics")
    print("█" * 80)

    # ── 1. 参数初始化 ──
    cell = SingleCellParams(
        mtj_size_nm=70.0,
        read_current_ua=20.0,
        write_current_ua=160.0,
        read_energy_fj=2.0,
        write_energy_fj=128.0,
        read_latency_ns=1.0,
        bits_per_op=16,
        fidelity=0.99999,
        t1_us=50.0,
        t2star_us=10.0,
    )

    l1_noc = L1MeshRouterParams()  # 使用优化默认值: concentrated, static=0.08mW, dynamic=0.3pJ/flit

    l2_photonic = L2PhotonicLinkParams()  # 使用优化默认值: MRM=0.8mW, PD=0.3mW, driver=0.12pJ/bit

    mem = MemoryControllerParams(
        mem_per_cell_mb=0.00025,
        mem_density_mb_mm2=15.0,
        read_energy_pj_per_bit=0.05,
        write_energy_pj_per_bit=0.2,
    )

    # ── 2. 典型阵列配置 ──
    configs = [
        ("微型 (4×4)", 4, 4, 0.95),
        ("小型 (8×8)", 8, 8, 0.90),
        ("中型 (16×16)", 16, 16, 0.85),
        ("大型 (32×32)", 32, 32, 0.80),
        ("超大型 (64×64)", 64, 64, 0.75),
    ]

    for label, rows, cols, util in configs:
        arr = PEMQTCellArray(
            rows=rows, cols=cols,
            cell_params=cell, l1_noc=l1_noc,
            l2_photonic=l2_photonic, memory=mem,
            utilization=util,
            array_efficiency=min(0.95, 0.7 + util * 0.2))
        print(arr.report())

    # ── 3. 扩展性扫描 ──
    print("\n" + "▄" * 80)
    print("  Scalability Scan: 1 → 4096 cells")
    print("  (Hierarchical NoC: L1 Mesh + L2 Photonic)")
    print("▄" * 80)

    ref_arr = PEMQTCellArray(rows=16, cols=16, cell_params=cell,
                              l1_noc=l1_noc, l2_photonic=l2_photonic, memory=mem)
    scan = ref_arr.scaling_scan(max_cells=4096)

    print(f"\n  {'N Cells':>8s} {'Area':>10s} {'TOPS16':>10s} {'Power':>10s} {'TOPS/W':>10s} {'T/mm²':>10s} {'pJ/op':>10s} {'Yield':>8s} {'$':>8s}")
    print(f"  {'─'*84}")
    for r in scan["scan"]:
        print(f"  {r['N']:>8d} {r['area_mm2']:>10.2f} {r['tops_16b']:>10.4f} {r['total_w']:>10.4f} {r['tops_per_w_16b']:>10.4f} {r['tops_per_mm2']:>10.4f} {r['pj_per_op']:>10.4f} {r['yield_pct']:>8.1f} {r['cost_usd']:>8.1f}")

    # ── 4. 工艺节点扫描 ──
    print("\n" + "▄" * 80)
    print("  Process Node Scan: N7 vs N5 vs N3 (16×16 array)")
    print("▄" * 80)

    print(f"\n  {'Process':>10s} {'Area':>10s} {'TOPS16':>10s} {'Power':>10s} {'TOPS/W':>10s} {'T/mm²':>10s} {'Yield':>8s} {'$':>8s}")
    print(f"  {'─'*76}")
    for proc_name in ["tsmc_n7", "tsmc_n5", "tsmc_n3"]:
        arr_p = PEMQTCellArray(rows=16, cols=16, process=proc_name,
                                cell_params=cell, l1_noc=l1_noc,
                                l2_photonic=l2_photonic, memory=mem)
        s = arr_p.summary()
        print(f"  {s['process']:>10s} {s['die_area_mm2']:>10.2f} {s['throughput']['normalized_tops_16b']:>10.4f} {s['power']['total_w']:>10.4f} {s['efficiency']['tops_per_watt_16b']:>10.4f} {s['efficiency']['tops_per_mm2']:>10.4f} {s['yield_pct']:>8.1f} {s['cost_per_chip_usd']:>8.1f}")

    # ── 5. 跨架构对比 ──
    print("\n" + "▄" * 80)
    print("  Cross-Architecture System Benchmark v2")
    print("▄" * 80)

    best_arr = PEMQTCellArray(
        rows=32, cols=32, process="tsmc_n5",
        cell_params=cell, l1_noc=l1_noc,
        l2_photonic=l2_photonic, memory=mem,
        utilization=0.8, array_efficiency=0.75)
    benchmark = SystemBenchmark()
    system_results = benchmark.compare(best_arr)
    print(benchmark.comparison_report(system_results))

    # ── 6. 关键参数汇总 ──
    print("\n" + "▄" * 80)
    print("  Key System-Level Metrics (JSON)")
    print("▄" * 80)

    best = best_arr.summary()
    print(json.dumps({
        "best_config": {
            "array": best["array"],
            "clusters": best["clusters"],
            "process": best["process"],
            "die_area_mm2": best["die_area_mm2"],
            "throughput_tops_16b": best["throughput"]["normalized_tops_16b"],
            "total_power_w": best["power"]["total_w"],
            "tops_per_watt_16b": best["efficiency"]["tops_per_watt_16b"],
            "pj_per_op": best["efficiency"]["pj_per_op"],
            "tops_per_mm2": best["efficiency"]["tops_per_mm2"],
            "yield_pct": best["yield_pct"],
            "cost_usd": best["cost_per_chip_usd"],
            "power_density_w_cm2": best["power"]["power_density_w_cm2"],
            "l1_noc_latency_ns": best["interconnect"]["l1_noc_latency_ns"],
            "l2_photonic_latency_ns": best["interconnect"]["l2_photonic_latency_ns"],
        },
        "scaling_trend": [
            {"N": r["N"], "TOPS16": r["tops_16b"], "TOPS/W": r["tops_per_w_16b"],
             "T/mm²": r["tops_per_mm2"], "mm²": r["area_mm2"], "W": r["total_w"],
             "pJ/op": r["pj_per_op"], "Yield%": r["yield_pct"], "$": r["cost_usd"]}
            for r in scan["scan"]
        ],
        "pemqt_vs_h100": {
            "area_efficiency_x": round(
                best["efficiency"]["tops_per_mm2"] / 2.43, 2),
            "cost_efficiency_x": round(
                30000 / best["cost_per_chip_usd"], 0) if best["cost_per_chip_usd"] > 0 else "N/A",
        },
    }, indent=2, ensure_ascii=False))

    print("\n" + "█" * 80)
    print("  PEMQT v2 System-Level Simulation — Complete")
    print("  Coverage: [1] Cell→Cluster→Chip [2] Hierarchical NoC")
    print("  [3] Scalability [4] Process nodes [5] Cross-arch benchmark")
    print("  Area eff. | Power density | Thermal | Yield | Cost")
    print("█" * 80)
    print()


if __name__ == "__main__":
    run_system_evaluation()