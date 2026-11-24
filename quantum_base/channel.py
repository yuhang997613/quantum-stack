"""channel — 噪声量子信道(正式量子化域)

基于密度矩阵实现标准噪声模型(CPTP):
  - 去极化信道(标准约定): ρ → (1-p)ρ + p·I/2, 单比特; 多比特按 qubit 逐个施加
  - 比特翻转: ρ → (1-p)ρ + p·XρX
  - 相位翻转(去相位): ρ → (1-p)ρ + p·ZρZ

由测试断言保护: 迹保持、半正定保持、p=0 恒等、p=1 极限正确。
"""
from __future__ import annotations

import numpy as np
from typing import Optional, Sequence

from .state import GATES
from .density import DensityMatrix


def _lift_operator(op2: np.ndarray, qubit: int, n_qubits: int) -> np.ndarray:
    """把 2x2 算符提升为作用在 qubit 上的 2^n x 2^n 全空间算符。

    约定: to_matrix() 展平为 C-order, flat index 的 bit_k ↔ qubit k
    (qubit 0 为最低位/最后轴)。因此 qubit q 的算符位于 kron 链的第 (n-1-q) 位。
    """
    factors = [np.eye(2, dtype=complex) for _ in range(n_qubits)]
    factors[n_qubits - 1 - qubit] = op2
    U = factors[0]
    for f in factors[1:]:
        U = np.kron(U, f)
    return U


def bit_flip_channel(rho: DensityMatrix, qubit: int, p: float) -> DensityMatrix:
    """比特翻转信道 ρ → (1-p)ρ + p·XρX。"""
    if not 0.0 <= p <= 1.0:
        raise ValueError(f"p must be in [0,1], got {p}")
    n = rho.n_qubits
    m = rho.to_matrix()
    X_full = _lift_operator(GATES["X"], qubit, n)
    out = (1 - p) * m + p * (X_full @ m @ X_full.conj().T)
    return DensityMatrix(n, out.reshape((2,) * n + (2,) * n))


def phase_flip_channel(rho: DensityMatrix, qubit: int, p: float) -> DensityMatrix:
    """相位翻转(去相位)信道 ρ → (1-p)ρ + p·ZρZ。"""
    if not 0.0 <= p <= 1.0:
        raise ValueError(f"p must be in [0,1], got {p}")
    n = rho.n_qubits
    m = rho.to_matrix()
    Z_full = _lift_operator(GATES["Z"], qubit, n)
    out = (1 - p) * m + p * (Z_full @ m @ Z_full.conj().T)
    return DensityMatrix(n, out.reshape((2,) * n + (2,) * n))


def _depolarize_single(rho: DensityMatrix, qubit: int, p: float) -> DensityMatrix:
    """单比特标准去极化: ρ_q → (1-p)ρ_q + p·I/2。

    等价 Pauli-twirl 形式(数学恒等):
      (1-p)ρ + p·I/2 = (1 - 3p/4)ρ + (p/4)·(XρX + YρY + ZρZ)
    用 lifted X/Y/Z 全空间算符实现, 无需部分求迹, 对任意 n 均正确。
    """
    if not 0.0 <= p <= 1.0:
        raise ValueError(f"p must be in [0,1], got {p}")
    n = rho.n_qubits
    m = rho.to_matrix()
    a = 1.0 - 0.75 * p
    b = p / 4.0
    out = a * m
    for G in (GATES["X"], GATES["Y"], GATES["Z"]):
        G_full = _lift_operator(G, qubit, n)
        out = out + b * (G_full @ m @ G_full.conj().T)
    return DensityMatrix(n, out.reshape((2,) * n + (2,) * n))


def depolarizing_channel(rho: DensityMatrix, p: float) -> DensityMatrix:
    """标准去极化: 对每个 qubit 施加 ρ → (1-p)ρ + p·I/2。

    p=1 时每个 qubit 变为最大混合 I/2^n(纯度 1/2^n)。
    """
    if not 0.0 <= p <= 1.0:
        raise ValueError(f"p must be in [0,1], got {p}")
    out = rho.copy()
    for q in range(rho.n_qubits):
        out = _depolarize_single(out, q, p)
    return out


def apply_channel(rho: DensityMatrix, kind: str, p: float,
                  qubits: Optional[Sequence[int]] = None) -> DensityMatrix:
    """统一入口: kind ∈ {bit_flip, phase_flip, depolarizing}。"""
    qubits = list(range(rho.n_qubits)) if qubits is None else list(qubits)
    out = rho.copy()
    if kind == "bit_flip":
        for q in qubits:
            out = bit_flip_channel(out, q, p)
    elif kind == "phase_flip":
        for q in qubits:
            out = phase_flip_channel(out, q, p)
    elif kind == "depolarizing":
        for q in qubits:
            out = _depolarize_single(out, q, p)
    else:
        raise ValueError(f"unknown channel {kind!r}")
    return out

# ====================================================================
# 振幅阻尼信道(追加, 2026 平台化扩展)
# ====================================================================

def amplitude_damping_channel(rho: DensityMatrix, qubit: int, gamma: float) -> DensityMatrix:
    """振幅阻尼信道(Amplitude Damping), 模拟能量向环境耗散。

    Kraus 算符(作用在目标 qubit 上):
        K0 = [[1, 0], [0, sqrt(1-gamma)]],   K1 = [[0, sqrt(gamma)], [0, 0]]
    性质(由 test_channel_ext.py 断言):
      - 迹保持、半正定保持(CPTP);
      - gamma=1 时 |1⟩ 以概率 1 弛豫到 |0⟩(K1|1⟩ = |0⟩);
      - |0⟩ 是任意 gamma 下的不动点;
      - |+⟩ 态纯度在 gamma ∈ [0, 0.5] 上单调下降(去相干主导区间)。
    """
    if not 0.0 <= gamma <= 1.0:
        raise ValueError(f"gamma must be in [0,1], got {gamma}")
    n = rho.n_qubits
    m = rho.to_matrix()
    K0 = np.diag([1.0, np.sqrt(1.0 - gamma)]).astype(complex)
    K1 = np.array([[0.0, np.sqrt(gamma)], [0.0, 0.0]], dtype=complex)
    K0f = _lift_operator(K0, qubit, n)
    K1f = _lift_operator(K1, qubit, n)
    out = (K0f @ m @ K0f.conj().T) + (K1f @ m @ K1f.conj().T)
    return DensityMatrix(n, out.reshape((2,) * n + (2,) * n))


def generalized_amplitude_damping_channel(rho: DensityMatrix, qubit: int,
                                          gamma: float, p: float) -> DensityMatrix:
    """广义振幅阻尼信道(Generalized Amplitude Damping, 有限温度)。

    Kraus 算符(作用在目标 qubit 上):
        K0 = sqrt(p)[[1, 0], [0, sqrt(1-g)]],   K1 = sqrt(p)[[0, sqrt(g)], [0, 0]]
        K2 = sqrt(1-p)[[sqrt(1-g), 0], [0, 1]], K3 = sqrt(1-p)[[0, 0], [sqrt(g), 0]]
    其中 p 为低温(向 |0⟩ 弛豫)分支权重, 1-p 为高温(向 |1⟩ 激发)分支权重。
    性质(由 test_channel_ext.py 断言):
      - CPTP(迹保持、半正定保持);
      - p=1 时退化为 amplitude_damping_channel;
      - gamma=0 为恒等信道;
      - 不动点(热态) σ = p|0⟩⟨0| + (1-p)|1⟩⟨1|: E(σ) = σ;
      - gamma=1 时任意输入一步到达不动点 σ。
    """
    if not 0.0 <= gamma <= 1.0:
        raise ValueError(f"gamma must be in [0,1], got {gamma}")
    if not 0.0 <= p <= 1.0:
        raise ValueError(f"p must be in [0,1], got {p}")
    n = rho.n_qubits
    m = rho.to_matrix()
    sg = np.sqrt(gamma)
    s1g = np.sqrt(1.0 - gamma)
    sqp = np.sqrt(p)
    sq1p = np.sqrt(1.0 - p)
    kraus2 = [
        sqp * np.array([[1.0, 0.0], [0.0, s1g]], dtype=complex),
        sqp * np.array([[0.0, sg], [0.0, 0.0]], dtype=complex),
        sq1p * np.array([[s1g, 0.0], [0.0, 1.0]], dtype=complex),
        sq1p * np.array([[0.0, 0.0], [sg, 0.0]], dtype=complex),
    ]
    out = np.zeros_like(m)
    for K in kraus2:
        Kf = _lift_operator(K, qubit, n)
        out = out + (Kf @ m @ Kf.conj().T)
    return DensityMatrix(n, out.reshape((2,) * n + (2,) * n))
