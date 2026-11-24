"""teleport — 量子隐形传态协议(正式量子化域)

标准三 qubit 传态(教学级, 经测试验证保真度 = 1):
  1. Alice 持有未知态 |ψ⟩(qubit 0)与 Bell 对一半(qubit 1);
     Bob 持有 Bell 对另一半(qubit 2)。
  2. Alice 对 (0,1) 做 Bell 测量(CNOT + H + 计算基测量);
  3. 经典通信两位结果 → Bob 应用相应 Pauli 修正;
  4. Bob 的 qubit 2 状态 = 原 |ψ⟩(验证: fidelity = 1)。

返回 (bob_state, fidelity)。
"""
from __future__ import annotations

import numpy as np
from typing import Optional, Tuple

from .state import StateVector, GATES
from .density import DensityMatrix


def teleport(theta: float = 0.6, phi: float = 0.3,
             rng: Optional[np.random.Generator] = None) -> Tuple[StateVector, float]:
    """传态 |ψ⟩ = cos(θ/2)|0⟩ + e^{iφ}sin(θ/2)|1⟩(qubit 0)到 Bob(qubit 2)。

    返回 (bob_final_state, fidelity_vs_original)。
    """
    rng = rng if rng is not None else np.random.default_rng()

    # 初始: |ψ⟩_0 ⊗ |Φ+⟩_{1,2}
    from .state import u3
    sv = StateVector(3, rng=rng)
    # qubit 0: 制备 |ψ⟩(U3(θ,φ,0) 作用于 |0⟩)
    sv.apply(u3(theta, phi, 0.0), 0)
    # Bell 对在 qubit 1,2
    sv.h(1)
    sv.cnot(1, 2)
    original_psi0 = sv.amplitudes[(slice(None), 0, 0)].copy()
    original_psi0 = original_psi0 / np.linalg.norm(original_psi0)

    # Alice: CNOT(0→1), H(0), 测量 qubit 0,1
    sv.cnot(0, 1)
    sv.h(0)
    m0, m1 = sv.measure([0, 1], rng=rng)

    # Bob 修正(按 m0, m1): X^{m1} Z^{m0}
    if m1:
        sv.x(2)
    if m0:
        sv.z(2)

    # 验证: 比较 qubit 2 状态与原始 qubit 0 状态(保真度应 = 1)
    bob_rho = DensityMatrix.from_state_vector(sv.amplitudes).partial_trace([0, 1])
    orig_rho = DensityMatrix.from_state_vector(original_psi0)
    fid = bob_rho.fidelity(orig_rho)
    return sv, float(fid)
