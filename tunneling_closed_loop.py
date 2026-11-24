#!/usr/bin/env python3
"""
全栈端到端隧穿闭环执行管线
基于设计文档第四章4.2节 + 第五章

六阶段闭环 (含光电激发前置):
  Stage 0 - 光电激发: 光子脉冲激发 → EM操控制备目标态 → 光热辅助优化 → PQC纠缠耦合
  Stage 1 - 输入量子化: 多模态原始输入 → Q-OP隧穿采样 → 连续量子波场 → 写入eMRAM
  Stage 2 - 波场特征建模: WaveLM读取Q-Token → W-OP + QIS隧穿互连 → 波场干涉/注意力/融合
  Stage 3 - 智能算力调度: MoE解析波场隐态 → M-OP + T-OP复合指令 → 动态通断/重构/匹配
  Stage 4 - 双域协同运算: PCU集群隧穿并行 + 量子层相干变换 → 优化波场特征张量
  Stage 5 - 自迭代优化: 功耗/时延/误差/保真度回传 → 更新势垒/QIS精度/算力拓扑

全栈集成:
  photonic_excitation_bridge (光电激发+EM操控+隧穿混合)
  qtm_adaptive_quant (QTM波场熵驱动自适应量子化)
  dual_domain_bridge (量子-经典双域互通)
  emram_unified_pool (eMRAM统一内存池)
  wave_moe_router (Wave-MoE动态路由)
  global_pool_scheduler (全域算力池化调度)
"""

import math
import time
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field
from enum import IntEnum
from shared_mixins import PhysicalDetailMixin, PerformanceEvalMixin

from qtm_adaptive_quant import (
    AdaptiveQuantizer, QTMWaveFieldAnalyzer, WaveFieldEntropy,
    QuantConfig, QuantizationArtifact, BarrierConfig, TunnelBarrierController,
)
from dual_domain_bridge import (
    QuantumClassicalCouplingEngine, TunnelingTwoWayConverter,
    QuantumState, ClassicalSignal, MRAMController,
)
from emram_unified_pool import (
    MRAMUnifiedMemorySystem, UnifiedMemoryPool, MemoryRegion,
)
from wave_moe_router import (
    WaveMoERouter, WaveMoEPipeline, RoutingDecision,
)
from global_pool_scheduler import (
    GlobalPoolScheduler, TaskDescriptor, ScheduleDecision,
    DomainType, TaskPriority,
)
from photonic_excitation_bridge import (
    PhotoTunnelingClosedLoop, PhotoStageMetrics,
    PhotonicOpCode, PhotonicExcitationEngine,
    PhotoExcitationModel, EMCoherentControl, PhotoThermalAssist,
)


class PipelineStage(IntEnum):
    PHOTONIC_EXCITATION = 0
    INPUT_QUANTIZATION = 1
    WAVE_FIELD_MODELING = 2
    INTELLIGENT_SCHEDULING = 3
    DUAL_DOMAIN_COMPUTE = 4
    SELF_ITERATION = 5


@dataclass
class StageMetrics:
    stage: PipelineStage
    latency_us: float = 0.0
    energy_pj: float = 0.0
    quantum_fidelity: float = 1.0
    error_rate: float = 0.0
    details: Dict = field(default_factory=dict)


@dataclass
class PipelineState:
    raw_input: Optional[np.ndarray] = None
    psi_photonic: Optional[np.ndarray] = None
    psi_quantized: Optional[np.ndarray] = None
    psi_wave_field: Optional[np.ndarray] = None
    psi_optimized: Optional[np.ndarray] = None
    entropy: WaveFieldEntropy = field(default_factory=WaveFieldEntropy)
    routing_decision: Optional[RoutingDecision] = None
    schedule_decision: Optional[ScheduleDecision] = None
    barrier_config: Optional[BarrierConfig] = None
    stage0_metrics: Optional[List[PhotoStageMetrics]] = None
    iteration: int = 0
    total_convergence: float = 0.0


class TunnelingClosedLoopPipeline(PhysicalDetailMixin, PerformanceEvalMixin):
    def __init__(self, total_pcu: int = 256, total_mem_mb: float = 16.0,
                 enable_photonic: bool = False):
        self.quantizer = AdaptiveQuantizer()
        self.dual_domain = QuantumClassicalCouplingEngine()
        self.emram = MRAMUnifiedMemorySystem(total_mb=total_mem_mb, num_pcu=total_pcu)
        self.moe_pipeline = WaveMoEPipeline(total_pcu=total_pcu)
        self.scheduler = GlobalPoolScheduler(total_pcu=total_pcu)
        self.pcu_per_expert = max(4, total_pcu // 8)

        self.enable_photonic = enable_photonic
        if enable_photonic:
            self.photo_loop = PhotoTunnelingClosedLoop()
            self.photo_engine = PhotonicExcitationEngine()

        self.stage_metrics: List[StageMetrics] = []
        self.iteration_history: List[Dict] = []
        self.convergence_threshold = 0.01
        self.max_iterations = 20

    def stage0_photonic_excitation(self, raw_input: np.ndarray,
                                     wavelength_nm: float = 850.0,
                                     optical_power_mw: float = 1.0,
                                     target_theta_rad: float = 1.5708) -> Tuple[np.ndarray, List[PhotoStageMetrics]]:
        """Stage0: 光电激发+EM操控 → 制备高质量量子态"""
        psi_photonic, metrics = self.photo_loop.stage0_photonic_excitation(
            raw_input, wavelength_nm, optical_power_mw, target_theta_rad)
        return psi_photonic, metrics

    def stage1_input_quantization(self, raw_input: np.ndarray,
                                   modality: str = "wave") -> Tuple[np.ndarray, StageMetrics]:
        t0 = time.time()

        psi = raw_input.astype(np.complex128)
        norm = np.linalg.norm(psi)
        if norm > 0:
            psi = psi / norm

        psi_quantized, quant_info = self.quantizer.forward(psi)

        tag = f"psi_input_iter_{len(self.iteration_history)}"
        self.emram.allocate_wave_field(tag, len(psi_quantized))
        write_latency = self.emram.pool.write_wave_field(tag, psi_quantized)

        entropy = quant_info["entropy"]

        task = TaskDescriptor(
            task_id=f"qop_quant_{len(self.iteration_history)}",
            domain=DomainType.QUANTUM,
            priority=TaskPriority.HIGH,
            demand_pcu=max(4, len(psi) // 8),
            wave_entropy=entropy.total_entropy,
            qis_sequence=["QWT", "QQT", "QRD"],
        )
        self.scheduler.submit_task(task)

        dt = (time.time() - t0) * 1e6
        metrics = StageMetrics(
            stage=PipelineStage.INPUT_QUANTIZATION,
            latency_us=dt,
            energy_pj=quant_info["barrier"].power_nw * dt / 1000.0,
            quantum_fidelity=1.0 - quant_info["artifact"].amplitude_error,
            error_rate=quant_info["artifact"].amplitude_error + quant_info["artifact"].phase_error,
            details={
                "original_dim": len(raw_input),
                "quantized_dim": len(psi_quantized),
                "entropy_total": entropy.total_entropy,
                "barrier_state": quant_info["barrier"].state.name,
                "bitwidth": quant_info["config"].bitwidth_dynamic,
                "emram_write_latency": write_latency,
            },
        )
        self.stage_metrics.append(metrics)
        return psi_quantized, metrics

    def stage2_wave_field_modeling(self, psi: np.ndarray) -> Tuple[np.ndarray, StageMetrics]:
        t0 = time.time()
        n = len(psi)

        psi_local = psi.copy()
        kernel = np.ones(3, dtype=np.complex128) / 3.0
        conv_out = np.zeros(max(1, n - 2), dtype=np.complex128)
        for i in range(len(conv_out)):
            if i + 3 <= n:
                conv_out[i] = np.sum(psi_local[i:i + 3] * np.conj(kernel[::-1]))

        attn_out = np.zeros(n, dtype=np.complex128)
        amps = np.abs(psi_local)
        phases = np.angle(psi_local)
        for i in range(n):
            weights = np.exp(amps[i] * amps * np.cos(phases[i] - phases) * 0.5)
            weights = weights / (np.sum(weights) + 1e-12)
            attn_out[i] = np.sum(weights * psi_local)

        pool_size = max(1, n // 4)
        pool_out = np.zeros(pool_size, dtype=np.complex128)
        for i in range(pool_size):
            segment = psi_local[i * 4:min((i + 1) * 4, n)]
            if len(segment) > 0:
                pool_out[i] = segment[np.argmax(np.abs(segment))]

        fused = (attn_out[:pool_size] * 0.4 + pool_out * 0.3 +
                 np.pad(conv_out[:pool_size], (0, max(0, pool_size - len(conv_out))),
                        constant_values=0) * 0.3)

        tag = f"psi_wave_field_{len(self.iteration_history)}"
        self.emram.allocate_wave_field(tag, len(fused))
        self.emram.pool.write_wave_field(tag, fused)

        dt = (time.time() - t0) * 1e6
        metrics = StageMetrics(
            stage=PipelineStage.WAVE_FIELD_MODELING,
            latency_us=dt,
            energy_pj=dt * 0.5 * len(psi) / 256.0,
            quantum_fidelity=0.95,
            error_rate=0.05,
            details={
                "wconv_dim": len(conv_out),
                "watt_dim": n,
                "wpool_dim": pool_size,
                "fused_dim": len(fused),
            },
        )
        self.stage_metrics.append(metrics)
        return fused, metrics

    def stage3_intelligent_scheduling(self, psi: np.ndarray,
                                       entropy: WaveFieldEntropy) -> Tuple[ScheduleDecision, StageMetrics]:
        t0 = time.time()

        route_result = self.moe_pipeline.router.execute_mop("MRT", psi=psi)
        part_result = self.moe_pipeline.router.execute_mop(
            "MSP", entropy=entropy.total_entropy, demand_pcu=self.pcu_per_expert)
        quant_result = self.moe_pipeline.router.execute_mop(
            "MQX", entropy=entropy.total_entropy)
        cluster_result = self.moe_pipeline.router.execute_mop(
            "MCL", entropy=entropy.total_entropy, current_load=0.6)

        task = TaskDescriptor(
            task_id=f"mop_schedule_{len(self.iteration_history)}",
            domain=DomainType.COMPUTE,
            priority=TaskPriority.HIGH,
            demand_pcu=min(self.pcu_per_expert * 2, 128),
            wave_entropy=entropy.total_entropy,
            qis_sequence=["MRT", "MSP", "MQX", "MCL"],
            min_precision=quant_result.get("bitwidth", 8),
            preferred_precision=quant_result.get("bitwidth", 16),
        )
        decision = self.scheduler.schedule_single(task)

        dt = (time.time() - t0) * 1e6
        metrics = StageMetrics(
            stage=PipelineStage.INTELLIGENT_SCHEDULING,
            latency_us=dt,
            energy_pj=dt * len(decision.allocated_pcus) * 0.5 / 1000.0,
            quantum_fidelity=route_result.get("confidence", 0.9),
            error_rate=1.0 - route_result.get("confidence", 0.9),
            details={
                "experts": route_result.get("experts", []),
                "routing_confidence": route_result.get("confidence", 0),
                "load_balance": route_result.get("load_balance", 0),
                "cluster_action": cluster_result.get("action", "MAINTAIN"),
                "allocated_pcus": decision.allocated_pcus,
                "precision": decision.precision,
            },
        )
        self.stage_metrics.append(metrics)
        return decision, metrics

    def stage4_dual_domain_compute(self, psi: np.ndarray,
                                    schedule: ScheduleDecision) -> Tuple[np.ndarray, StageMetrics]:
        t0 = time.time()

        qs = QuantumState(
            alpha=complex(0.8, 0),
            beta=complex(0.6, 0),
            fidelity=0.99,
        )
        cs, _ = self.dual_domain.converter.quantum_to_classical_direct(qs)

        pcus = schedule.allocated_pcus[:max(1, len(schedule.allocated_pcus) // 2)]
        for pcu_id in pcus:
            if pcu_id < len(psi):
                self.emram.pcu_write(pcu_id, 0x2000 + pcu_id, int(abs(psi[pcu_id]) * 255))

        tqc_result = self.dual_domain.tqc_couple(psi[:min(len(psi), 64)], pcus[0] if pcus else 0)

        qs_recovered, fidelity = self.dual_domain.converter.bidirectional_roundtrip(qs)
        recovered_array = np.array([abs(qs_recovered.alpha), abs(qs_recovered.beta)], dtype=np.complex128)

        classical_result = np.zeros(len(psi), dtype=np.complex128)
        for i, amp in enumerate(np.abs(psi)):
            phase = np.angle(psi[i])
            classical_result[i] = amp * 0.98 * np.exp(1j * phase * 0.99)

        quantum_feedback = self.dual_domain.tqc_feedback(classical_result[:64], pcus[0] if pcus else 0)
        optimized = np.zeros(len(psi), dtype=np.complex128)
        optimized[:len(quantum_feedback)] = quantum_feedback * 0.5 + psi[:len(quantum_feedback)] * 0.5
        optimized[len(quantum_feedback):] = psi[len(quantum_feedback):]

        tag = f"psi_optimized_{len(self.iteration_history)}"
        self.emram.allocate_wave_field(tag, len(optimized))
        self.emram.pool.write_wave_field(tag, optimized)

        dt = (time.time() - t0) * 1e6
        metrics = StageMetrics(
            stage=PipelineStage.DUAL_DOMAIN_COMPUTE,
            latency_us=dt,
            energy_pj=dt * len(pcus) * 0.5 / 1000.0,
            quantum_fidelity=fidelity,
            error_rate=1.0 - fidelity,
            details={
                "pcus_used": len(pcus),
                "ttc_roundtrip_fidelity": fidelity,
                "tqc_channels": tqc_result.get("classical_channels", 0),
                "tunnel_current_ua": tqc_result.get("avg_tunnel_current_ua", 0),
                "emram_writes": 1,
            },
        )
        self.stage_metrics.append(metrics)
        return optimized, metrics

    def stage5_self_iteration(self, psi_before: np.ndarray, psi_after: np.ndarray,
                               all_metrics: List[StageMetrics],
                               state: PipelineState) -> Tuple[Dict, float]:
        total_energy = sum(m.energy_pj for m in all_metrics)
        total_latency = sum(m.latency_us for m in all_metrics)
        avg_fidelity = np.mean([m.quantum_fidelity for m in all_metrics])
        avg_error = np.mean([m.error_rate for m in all_metrics])

        if len(psi_before) > 0 and len(psi_after) > 0:
            min_len = min(len(psi_before), len(psi_after))
            feature_error = np.mean(np.abs(psi_before[:min_len] - psi_after[:min_len]))
        else:
            feature_error = 0.1

        h_before = state.entropy.total_entropy if state else 0.5

        barrier_adjust = {}
        if feature_error > 0.1:
            barrier_adjust["barrier_height_increase"] = 0.2
        if avg_fidelity < 0.9:
            barrier_adjust["barrier_width_decrease"] = 0.1
        if total_energy > 1000.0:
            barrier_adjust["power_gate_idle"] = True

        current = self.quantizer.barrier.current
        if barrier_adjust:
            current.height += barrier_adjust.get("barrier_height_increase", 0)
            current.width_nm -= barrier_adjust.get("barrier_width_decrease", 0)
            current.width_nm = max(0.3, current.width_nm)

        convergence = 1.0 - feature_error / max(h_before + 0.1, 1e-6)
        convergence = max(0.0, min(1.0, convergence))

        feedback = {
            "total_energy_pj": total_energy,
            "total_latency_us": total_latency,
            "avg_fidelity": avg_fidelity,
            "avg_error": avg_error,
            "feature_error": feature_error,
            "convergence": convergence,
            "barrier_adjustments": barrier_adjust,
            "updated_barrier_height": current.height,
            "updated_barrier_width": current.width_nm,
            "iteration": state.iteration if state else 0,
        }

        self.iteration_history.append(feedback)
        return feedback, convergence

    def run_full_closed_loop(self, raw_input: np.ndarray,
                              max_iter: int = 10,
                              convergence_target: float = 0.95,
                              wavelength_nm: float = 850.0,
                              optical_power_mw: float = 1.0,
                              target_theta_rad: float = 1.5708) -> Dict:
        state = PipelineState(raw_input=raw_input)
        psi_current = raw_input.astype(np.complex128)

        norm = np.linalg.norm(psi_current)
        if norm > 0:
            psi_current = psi_current / norm

        print("\n" + "=" * 70)
        mode_label = "光电-隧穿混合" if self.enable_photonic else "全栈端到端隧穿"
        print(f"  {mode_label}闭环执行管线 启动")
        print("=" * 70)
        if self.enable_photonic:
            print(f"  光电参数: λ={wavelength_nm}nm, P_opt={optical_power_mw}mW, "
                  f"θ_target={target_theta_rad:.2f}rad")
        print(f"  输入维度: {len(psi_current)}, 最大迭代: {max_iter}, "
              f"收敛目标: {convergence_target}")
        print("-" * 70)

        if self.enable_photonic:
            psi_current, stage0_m = self.stage0_photonic_excitation(
                psi_current, wavelength_nm, optical_power_mw, target_theta_rad)
            state.psi_photonic = psi_current
            state.stage0_metrics = stage0_m
            print(self.photo_loop.stage0_summary(stage0_m))

        for iteration in range(max_iter):
            state.iteration = iteration
            iter_metrics = []
            print(f"\n  ── 迭代 {iteration + 1}/{max_iter} ──")

            psi_quant, m1 = self.stage1_input_quantization(psi_current, modality="wave")
            state.psi_quantized = psi_quant
            state.entropy = self.quantizer.analyzer.analyze_full(psi_quant)
            state.barrier_config = self.quantizer.barrier.current
            iter_metrics.append(m1)
            print(f"    Stage1 输入量子化: {m1.latency_us:.1f}μs, H={m1.details.get('entropy_total', 0):.3f}, "
                  f"bw={m1.details.get('bitwidth', 0)}bit")

            psi_wave, m2 = self.stage2_wave_field_modeling(psi_quant)
            state.psi_wave_field = psi_wave
            iter_metrics.append(m2)
            print(f"    Stage2 波场建模: {m2.latency_us:.1f}μs, fused_dim={m2.details.get('fused_dim', 0)}")

            schedule, m3 = self.stage3_intelligent_scheduling(psi_wave, state.entropy)
            state.schedule_decision = schedule
            state.routing_decision = None
            iter_metrics.append(m3)
            print(f"    Stage3 智能调度: {m3.latency_us:.1f}μs, PCUs={m3.details.get('allocated_pcus', [])}, "
                  f"precision={m3.details.get('precision', 0)}bit")

            psi_opt, m4 = self.stage4_dual_domain_compute(psi_wave, schedule)
            state.psi_optimized = psi_opt
            iter_metrics.append(m4)
            print(f"    Stage4 双域运算: {m4.latency_us:.1f}μs, fidelity={m4.quantum_fidelity:.4f}, "
                  f"PCUs={m4.details.get('pcus_used', 0)}")

            feedback, convergence = self.stage5_self_iteration(
                psi_current, psi_opt, iter_metrics, state)
            state.total_convergence = convergence
            print(f"    Stage5 自迭代优化: convergence={convergence:.4f}, "
                  f"barrier_h={feedback['updated_barrier_height']:.2f}")

            if convergence >= convergence_target:
                print(f"\n  ✓ 收敛达成: {convergence:.4f} >= {convergence_target} (迭代{iteration + 1}次)")
                break

            psi_current = psi_opt

        total_latency = sum(m.latency_us for m in self.stage_metrics)
        total_energy = sum(m.energy_pj for m in self.stage_metrics)

        final_psi = state.psi_optimized if state.psi_optimized is not None else psi_current
        final_entropy = self.quantizer.analyzer.analyze_full(final_psi)
        energy_report = self.scheduler.global_energy_optimization()

        result = {
            "iterations_completed": state.iteration + 1,
            "convergence": state.total_convergence,
            "total_latency_us": total_latency,
            "total_energy_pj": total_energy,
            "photonic_enabled": self.enable_photonic,
            "final_entropy": final_entropy.total_entropy,
            "final_coherence": final_entropy.coherence,
            "barrier_final": {
                "height": self.quantizer.barrier.current.height,
                "width_nm": self.quantizer.barrier.current.width_nm,
                "state": self.quantizer.barrier.current.state.name,
            },
            "scheduler_power_mw": energy_report.get("current_power_mw", 0),
            "scheduler_action": energy_report.get("action", "STABLE"),
            "emram_stats": self.emram.pool.array.stats(),
            "tunnel_stats": self.scheduler.tunnel_scheduler.stats(),
            "moe_stats": {
                "auxiliary_loss": self.moe_pipeline.router.gate.auxiliary_loss(),
                "num_experts": len(self.moe_pipeline.router.cluster.experts),
            },
            "iteration_history": self.iteration_history,
        }
        if self.enable_photonic and state.stage0_metrics:
            stage0_total_energy = sum(m.energy_pj for m in state.stage0_metrics)
            stage0_total_latency = sum(m.latency_ps for m in state.stage0_metrics) / 1000.0
            result["photonic_stage0"] = {
                "total_energy_pj": stage0_total_energy,
                "total_latency_us": stage0_total_latency,
                "avg_fidelity": float(np.mean([m.fidelity for m in state.stage0_metrics])),
                "steps": [{"name": m.stage_name, "fidelity": m.fidelity,
                           "energy_pj": m.energy_pj} for m in state.stage0_metrics],
            }
        return result

    def full_report(self, result: Dict) -> str:
        mode_label = "光电-隧穿混合" if result.get("photonic_enabled") else "全栈端到端隧穿"
        lines = [
            "",
            "=" * 72,
            f"  {mode_label}闭环执行管线 最终报告",
            "=" * 72,
            f"",
        ]
        if result.get("photonic_stage0"):
            p0 = result["photonic_stage0"]
            lines += [
                f"  ── Stage0 光电激发 ──",
                f"  光电能耗:       {p0['total_energy_pj']:.1f} pJ",
                f"  光电时延:       {p0['total_latency_us']:.1f} μs",
                f"  平均保真度:     {p0['avg_fidelity']:.4f}",
            ]
            for s in p0.get("steps", []):
                lines.append(f"    {s['name']}: fid={s['fidelity']:.4f}, E={s['energy_pj']:.1f}pJ")
            lines.append("")
        lines += [
            f"  ── 收敛状态 ──",
            f"  迭代次数:       {result['iterations_completed']}",
            f"  收敛度:         {result['convergence']:.4f}",
            f"  最终波场熵:     {result['final_entropy']:.4f}",
            f"  最终相干度:     {result['final_coherence']:.4f}",
            f"",
            f"  ── 性能 ──",
            f"  总时延:         {result['total_latency_us']:.1f} μs",
            f"  总能耗:         {result['total_energy_pj']:.1f} pJ",
            f"",
            f"  ── 物理基底 ──",
            f"  隧穿势垒高度:   {result['barrier_final']['height']:.2f}",
            f"  隧穿势垒宽度:   {result['barrier_final']['width_nm']:.2f} nm",
            f"  势垒状态:       {result['barrier_final']['state']}",
            f"",
            f"  ── 调度状态 ──",
            f"  当前功耗:       {result['scheduler_power_mw']:.1f} mW",
            f"  能效动作:       {result['scheduler_action']}",
            f"",
            f"  ── 存储状态 ──",
            f"  eMRAM使用率:    {result['emram_stats']['utilization']*100:.1f}%",
            f"  eMRAM读写:      {result['emram_stats']['reads']}R/{result['emram_stats']['writes']}W",
            f"",
            f"  ── 互连状态 ──",
            f"  隧穿通道:       {result['tunnel_stats']['active_channels']}/{result['tunnel_stats']['total_channels']}",
            f"  激活连接数:     {result['tunnel_stats']['connections']}",
            f"",
            f"  ── MoE路由 ──",
            f"  辅助损失:       {result['moe_stats']['auxiliary_loss']:.6f}",
            f"  活跃专家数:     {result['moe_stats']['num_experts']}",
            f"",
            "=" * 72,
        ]
        return "\n".join(lines)

    def benchmark_vs_classical(self, psi_dim: int = 256) -> Dict:
        rng = np.random.RandomState(42)
        test_psi = (rng.rand(psi_dim) + 1j * rng.rand(psi_dim))
        test_psi = test_psi / np.linalg.norm(test_psi)

        t0 = time.time()
        result = self.run_full_closed_loop(test_psi, max_iter=5, convergence_target=0.90)
        weave_time = result["total_latency_us"]

        t0_cpu = time.time()
        _ = np.fft.fft(test_psi)
        cpu_time = (time.time() - t0_cpu) * 1e6

        return {
            "weave_us": weave_time,
            "cpu_us": cpu_time,
            "speedup": cpu_time / max(weave_time, 1e-6),
            "energy_pj": result["total_energy_pj"],
            "convergence": result["convergence"],
        }


if __name__ == "__main__":
    print("\n" + "=" * 72)
    print("  全栈端到端隧穿闭环执行管线测试")
    print("  QIS自适应量子化指令集 + 全域算力池化架构")
    print("=" * 72)

    pipeline = TunnelingClosedLoopPipeline(total_pcu=256, total_mem_mb=16.0)

    rng = np.random.RandomState(42)
    dims = [64, 128, 256]
    results = []

    for dim in dims:
        print(f"\n{'─' * 60}")
        print(f"  测试维度: {dim}")
        print(f"{'─' * 60}")

        test_input = (rng.rand(dim) + 1j * rng.rand(dim)) * (
            0.3 + 0.7 * rng.random()
        )
        test_input = test_input / np.linalg.norm(test_input)

        result = pipeline.run_full_closed_loop(test_input, max_iter=8, convergence_target=0.92)
        results.append((dim, result))

    print("\n\n" + "=" * 72)
    print("  多维度汇总对比")
    print("=" * 72)
    print(f"  {'维度':<8} {'迭代':<6} {'收敛度':<8} {'总时延':<12} {'总能耗':<12} {'势垒状态':<12}")
    print(f"  {'-' * 58}")
    for dim, result in results:
        print(f"  {dim:<8} {result['iterations_completed']:<6} {result['convergence']:<8.4f} "
              f"{result['total_latency_us']:<8.1f} μs  {result['total_energy_pj']:<8.1f} pJ  "
              f"{result['barrier_final']['state']:<12}")

    print(f"\n{pipeline.full_report(results[-1][1])}")

    print("\n── 经典对比基准 ──")
    bench = pipeline.benchmark_vs_classical(256)
    print(f"  Weave管线: {bench['weave_us']:.1f}μs")
    print(f"  CPU FFT:   {bench['cpu_us']:.1f}μs")
    print(f"  能耗:      {bench['energy_pj']:.1f} pJ")

    print("\n[全栈隧穿闭环管线] 测试完成")