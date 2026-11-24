#!/usr/bin/env python3
"""
QTM波场熵驱动自适应量子化引擎
基于设计文档第四章4.1节: 以物理隧穿参数为量化核心、波场信息熵为调控依据

核心组件:
  1. 波场信息熵实时计算 (空间熵H_s、时间熵H_t、模态熵H_m)
  2. 隧穿势垒自适应调控 (高熵抬升势垒、低熵压缩位宽)
  3. 复数非对称混合量化 (振幅高精度隧穿 + 相位自适应低精度)
  4. 全链路误差闭环迭代 (噪声/误差回传Wave-MoE动态修正)
"""

import math
import cmath
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field
from enum import IntEnum


class QuantPrecision(IntEnum):
    BIT2 = 2
    BIT4 = 4
    BIT8 = 8
    BIT16 = 16
    BIT32 = 32
    BIT64 = 64
    ADAPTIVE = -1


class TunnelBarrierState(IntEnum):
    LOW = 0
    MEDIUM = 1
    HIGH = 2
    ULTRA_HIGH = 3


class QuantMode(IntEnum):
    SYMMETRIC = 0
    ASYMMETRIC_AMPLITUDE = 1
    ASYMMETRIC_PHASE = 2
    MIXED = 3


@dataclass
class WaveFieldEntropy:
    spatial_entropy: float = 0.0
    temporal_entropy: float = 0.0
    modal_entropy: float = 0.0
    total_entropy: float = 0.0
    coherence: float = 1.0
    phase_variance: float = 0.0
    energy_density: float = 0.0


@dataclass
class BarrierConfig:
    height: float = 1.0
    width_nm: float = 1.0
    transmission_prob: float = 0.0
    state: TunnelBarrierState = TunnelBarrierState.MEDIUM
    power_nw: float = 1.0


@dataclass
class QuantConfig:
    amp_precision: QuantPrecision = QuantPrecision.BIT8
    phase_precision: QuantPrecision = QuantPrecision.BIT4
    mode: QuantMode = QuantMode.MIXED
    bitwidth_dynamic: int = 8
    scale_factor: float = 1.0
    zero_point: float = 0.0


@dataclass
class QuantizationArtifact:
    amplitude_error: float = 0.0
    phase_error: float = 0.0
    energy_loss: float = 0.0
    coherence_degradation: float = 0.0
    information_loss_bits: float = 0.0


class QTMWaveFieldAnalyzer:
    def __init__(self):
        self.entropy_history: List[WaveFieldEntropy] = []
        self.max_history = 64

    def compute_spatial_entropy(self, psi: np.ndarray) -> float:
        n = len(psi)
        if n < 2:
            return 0.0
        amps = np.abs(psi)
        total = float(np.sum(amps)) + 1e-12
        probs = amps / total
        entropy = -float(np.sum(probs * np.log2(probs + 1e-12)))
        max_entropy = np.log2(float(n))
        return entropy / max_entropy if max_entropy > 0 else 0.0

    def compute_temporal_entropy(self, psi: np.ndarray, prev_psi: Optional[np.ndarray] = None) -> float:
        if prev_psi is None or len(psi) != len(prev_psi):
            return 0.5
        delta = np.abs(psi - prev_psi)
        total = float(np.sum(delta)) + 1e-12
        probs = delta / total
        n = len(psi)
        entropy = -float(np.sum(probs * np.log2(probs + 1e-12)))
        max_entropy = np.log2(float(n))
        return entropy / max_entropy if max_entropy > 0 else 0.0

    def compute_modal_entropy(self, psi: np.ndarray) -> float:
        n = len(psi)
        if n < 4:
            return 0.0
        fft = np.fft.fft(psi)
        freqs = np.abs(fft)
        total = float(np.sum(freqs)) + 1e-12
        probs = freqs / total
        entropy = -float(np.sum(probs * np.log2(probs + 1e-12)))
        max_entropy = np.log2(float(len(freqs)))
        return entropy / max_entropy if max_entropy > 0 else 0.0

    def compute_coherence(self, psi: np.ndarray) -> float:
        if len(psi) < 2:
            return 1.0
        phases = np.angle(psi)
        mean_phase = float(np.mean(phases))
        coherence = float(np.abs(np.sum(np.exp(1j * (phases - mean_phase)))) / len(psi))
        return coherence

    def compute_phase_variance(self, psi: np.ndarray) -> float:
        phases = np.angle(psi)
        return float(np.var(phases))

    def compute_energy_density(self, psi: np.ndarray) -> float:
        return float(np.sum(np.abs(psi) ** 2)) / max(len(psi), 1)

    def analyze_full(self, psi: np.ndarray, prev_psi: Optional[np.ndarray] = None) -> WaveFieldEntropy:
        H_s = self.compute_spatial_entropy(psi)
        H_t = self.compute_temporal_entropy(psi, prev_psi)
        H_m = self.compute_modal_entropy(psi)
        total = 0.4 * H_s + 0.3 * H_t + 0.3 * H_m

        ent = WaveFieldEntropy(
            spatial_entropy=H_s,
            temporal_entropy=H_t,
            modal_entropy=H_m,
            total_entropy=total,
            coherence=self.compute_coherence(psi),
            phase_variance=self.compute_phase_variance(psi),
            energy_density=self.compute_energy_density(psi),
        )
        self.entropy_history.append(ent)
        if len(self.entropy_history) > self.max_history:
            self.entropy_history.pop(0)
        return ent

    def entropy_trend(self, window: int = 8) -> float:
        if len(self.entropy_history) < 2:
            return 0.0
        recent = self.entropy_history[-min(window, len(self.entropy_history)):]
        if len(recent) < 2:
            return 0.0
        diffs = [recent[i].total_entropy - recent[i - 1].total_entropy for i in range(1, len(recent))]
        return float(np.mean(diffs))


class TunnelBarrierController:
    def __init__(self):
        self.current = BarrierConfig()
        self.barrier_history: List[BarrierConfig] = []

    def adapt(self, entropy: WaveFieldEntropy) -> BarrierConfig:
        H_total = entropy.total_entropy
        H_trend = 0.0

        if H_total > 0.75:
            state = TunnelBarrierState.ULTRA_HIGH
            height = 2.5
            width = 2.0
            transmission = math.exp(-2 * width * math.sqrt(2 * height))
            power = 5.0
        elif H_total > 0.5:
            state = TunnelBarrierState.HIGH
            height = 1.8
            width = 1.5
            transmission = math.exp(-2 * width * math.sqrt(2 * height))
            power = 2.0
        elif H_total > 0.25:
            state = TunnelBarrierState.MEDIUM
            height = 1.0
            width = 1.0
            transmission = math.exp(-2 * width * math.sqrt(2 * height))
            power = 0.8
        else:
            state = TunnelBarrierState.LOW
            height = 0.5
            width = 0.5
            transmission = math.exp(-2 * width * math.sqrt(2 * height))
            power = 0.2

        self.current = BarrierConfig(
            height=height,
            width_nm=width,
            transmission_prob=transmission,
            state=state,
            power_nw=power,
        )
        self.barrier_history.append(self.current)
        return self.current

    def get_transmission_efficiency(self) -> float:
        return self.current.transmission_prob


class AdaptiveQuantizer:
    def __init__(self):
        self.analyzer = QTMWaveFieldAnalyzer()
        self.barrier = TunnelBarrierController()
        self.config = QuantConfig()
        self.artifact_log: List[QuantizationArtifact] = []
        self.prev_psi: Optional[np.ndarray] = None

    def select_precision(self, entropy: WaveFieldEntropy) -> QuantConfig:
        H_total = entropy.total_entropy
        H_s = entropy.spatial_entropy
        H_m = entropy.modal_entropy

        if H_total > 0.75:
            amp_prec = QuantPrecision.BIT64
            phase_prec = QuantPrecision.BIT32
            bitwidth = 64
        elif H_total > 0.5:
            amp_prec = QuantPrecision.BIT32
            phase_prec = QuantPrecision.BIT16
            bitwidth = 32
        elif H_total > 0.25:
            amp_prec = QuantPrecision.BIT16
            phase_prec = QuantPrecision.BIT8
            bitwidth = 16
        else:
            amp_prec = QuantPrecision.BIT8
            phase_prec = QuantPrecision.BIT4
            bitwidth = 8

        config = QuantConfig(
            amp_precision=amp_prec,
            phase_precision=phase_prec,
            mode=QuantMode.MIXED,
            bitwidth_dynamic=bitwidth,
            scale_factor=1.0 + 0.5 * H_total,
            zero_point=0.0,
        )
        self.config = config
        return config

    def quantize_amplitude(self, psi: np.ndarray, precision: QuantPrecision) -> Tuple[np.ndarray, float]:
        amps = np.abs(psi)
        if precision == QuantPrecision.ADAPTIVE:
            precision = QuantPrecision.BIT8

        levels = 2 ** precision.value
        amp_max = float(np.max(amps)) + 1e-12
        amp_min = float(np.min(amps))

        if amp_max - amp_min < 1e-12:
            return amps, 0.0

        quantized = np.round((amps - amp_min) / (amp_max - amp_min) * (levels - 1))
        quantized = quantized / (levels - 1) * (amp_max - amp_min) + amp_min

        error = float(np.mean(np.abs(amps - quantized)))
        return quantized, error

    def quantize_phase(self, psi: np.ndarray, precision: QuantPrecision) -> Tuple[np.ndarray, float]:
        phases = np.angle(psi)
        if precision == QuantPrecision.ADAPTIVE:
            precision = QuantPrecision.BIT4

        levels = 2 ** precision.value
        phase_quantized = np.round((phases + np.pi) / (2 * np.pi) * (levels - 1))
        phase_quantized = phase_quantized / (levels - 1) * 2 * np.pi - np.pi

        error = float(np.mean(np.abs(phases - phase_quantized)))
        return phase_quantized, error

    def asymmetric_quantize(self, psi: np.ndarray, config: QuantConfig) -> Tuple[np.ndarray, QuantizationArtifact]:
        amp_quant, amp_err = self.quantize_amplitude(psi, config.amp_precision)
        phase_quant, phase_err = self.quantize_phase(psi, config.phase_precision)

        psi_quantized = amp_quant * np.exp(1j * phase_quant)

        original_energy = float(np.sum(np.abs(psi) ** 2))
        quantized_energy = float(np.sum(np.abs(psi_quantized) ** 2))
        energy_loss = abs(original_energy - quantized_energy) / max(original_energy, 1e-12)

        original_coherence = float(np.abs(np.mean(np.exp(1j * np.angle(psi)))))
        quantized_coherence = float(np.abs(np.mean(np.exp(1j * phase_quant))))
        coherence_deg = abs(original_coherence - quantized_coherence)

        info_loss = config.bitwidth_dynamic * (amp_err + phase_err) / 2.0

        artifact = QuantizationArtifact(
            amplitude_error=amp_err,
            phase_error=phase_err,
            energy_loss=energy_loss,
            coherence_degradation=coherence_deg,
            information_loss_bits=info_loss,
        )
        self.artifact_log.append(artifact)
        return psi_quantized, artifact

    def forward(self, psi: np.ndarray) -> Tuple[np.ndarray, Dict]:
        entropy = self.analyzer.analyze_full(psi, self.prev_psi)
        self.barrier.adapt(entropy)
        config = self.select_precision(entropy)
        psi_quantized, artifact = self.asymmetric_quantize(psi, config)

        self.prev_psi = psi_quantized.copy()

        return psi_quantized, {
            "entropy": entropy,
            "barrier": self.barrier.current,
            "config": config,
            "artifact": artifact,
        }

    def feedback_correct(self, artifact: QuantizationArtifact, learning_rate: float = 0.01) -> Dict:
        corrections = {}
        if artifact.amplitude_error > 0.1:
            corrections["barrier_height_increase"] = artifact.amplitude_error * learning_rate * 0.5
        if artifact.phase_error > 0.05:
            corrections["barrier_width_increase"] = artifact.phase_error * learning_rate * 0.3
        if artifact.coherence_degradation > 0.1:
            corrections["phase_precision_upgrade"] = True
        if artifact.energy_loss > 0.05:
            corrections["amp_precision_upgrade"] = True

        if corrections:
            b = self.barrier.current
            b.height += corrections.get("barrier_height_increase", 0)
            b.width_nm += corrections.get("barrier_width_increase", 0)
            b.transmission_prob = math.exp(-2 * b.width_nm * math.sqrt(2 * b.height))

        return corrections

    def error_closed_loop(self, psi: np.ndarray, target_error: float = 0.01, max_iter: int = 10) -> Tuple[np.ndarray, List[Dict]]:
        loop_log = []
        psi_current = psi.copy()

        for iteration in range(max_iter):
            psi_quantized, info = self.forward(psi_current)
            artifact = info["artifact"]
            total_error = artifact.amplitude_error + artifact.phase_error

            loop_log.append({
                "iteration": iteration,
                "total_error": total_error,
                "artifact": artifact,
                "entropy": info["entropy"].total_entropy,
            })

            if total_error < target_error:
                break

            corrections = self.feedback_correct(artifact, learning_rate=0.02)
            psi_current = psi_quantized

        return psi_current, loop_log


class QTMQuantPipeline:
    def __init__(self):
        self.quantizer = AdaptiveQuantizer()

    def process_batch(self, psi_batch: List[np.ndarray]) -> List[Dict]:
        results = []
        for i, psi in enumerate(psi_batch):
            psi_q, info = self.quantizer.forward(psi)
            results.append({
                "index": i,
                "original_dim": len(psi),
                "quantized_dim": len(psi_q),
                "entropy_total": info["entropy"].total_entropy,
                "bitwidth": info["config"].bitwidth_dynamic,
                "barrier_state": info["barrier"].state.name,
                "amp_error": info["artifact"].amplitude_error,
                "phase_error": info["artifact"].phase_error,
                "energy_loss": info["artifact"].energy_loss,
            })
        return results

    def summary(self, results: List[Dict]) -> str:
        lines = []
        lines.append("=" * 70)
        lines.append("  QTM波场熵驱动自适应量子化 — 批量处理报告")
        lines.append("=" * 70)
        lines.append(f"  {'索引':<6} {'熵H':<8} {'位宽':<6} {'势垒':<10} {'振幅误差':<10} {'相位误差':<10}")

        for r in results:
            lines.append(
                f"  {r['index']:<6} {r['entropy_total']:<8.3f} {r['bitwidth']:<6} "
                f"{r['barrier_state']:<10} {r['amp_error']:<10.4f} {r['phase_error']:<10.4f}"
            )

        avg_entropy = np.mean([r["entropy_total"] for r in results])
        avg_amp_err = np.mean([r["amp_error"] for r in results])
        avg_phase_err = np.mean([r["phase_error"] for r in results])

        lines.append("-" * 70)
        lines.append(f"  平均: H={avg_entropy:.3f}  amp_err={avg_amp_err:.4f}  phase_err={avg_phase_err:.4f}")
        lines.append("=" * 70)
        return "\n".join(lines)


if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("  QTM波场熵驱动自适应量子化引擎测试")
    print("=" * 70)

    pipeline = QTMQuantPipeline()

    rng = np.random.RandomState(42)
    test_batch = []
    for i in range(6):
        dim = 256
        amps = rng.rand(dim) * (0.3 + 0.7 * (i / 5.0))
        phases = rng.rand(dim) * 2 * np.pi * (0.2 + 0.8 * (i / 5.0))
        psi = amps * np.exp(1j * phases)
        test_batch.append(psi)

    results = pipeline.process_batch(test_batch)
    print(pipeline.summary(results))

    print("\n  ── 误差闭环迭代测试 ──")
    test_psi = test_batch[3]
    psi_opt, loop_log = pipeline.quantizer.error_closed_loop(test_psi, target_error=0.02, max_iter=8)
    for entry in loop_log:
        print(f"    iter={entry['iteration']}  H={entry['entropy']:.3f}  error={entry['total_error']:.4f}")

    print("\n[QTM自适应量子化引擎] 测试完成")