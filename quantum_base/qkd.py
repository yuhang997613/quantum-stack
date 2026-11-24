"""qkd — BB84 量子密钥分发模拟(正式量子化域)

完整 BB84 协议(模拟级, 无窃听者):
  1. Alice 随机选择 比特 + 基(Z 或 X)制备单光子态;
  2. Bob 随机选择基测量;
  3. Sifting: 保留基一致的位置;
  4. 错误率估计(理想信道 = 0);
  5. 密钥一致性验证(理想信道下 Alice/Bob 密钥完全相同)。

确定性: 全部随机经注入 rng, 可复现。
"""
from __future__ import annotations

import numpy as np
from typing import Optional, Tuple

from .state import StateVector, GATES

Z_BASIS, X_BASIS = 0, 1


def _prepare(bit: int, basis: int) -> StateVector:
    sv = StateVector(1)
    if basis == Z_BASIS:
        if bit == 1:
            sv.x(0)
    else:  # X basis: |+⟩ = H|0⟩ = (|0⟩+|1⟩)/√2, |-⟩ = H|1⟩ = (|0⟩-|1⟩)/√2
        if bit == 1:
            sv.x(0)          # |0⟩ -> |1⟩
        sv.h(0)              # H|0⟩=|+⟩, H|1⟩=|-⟩
    return sv


def _measure(sv: StateVector, basis: int, rng: np.random.Generator) -> int:
    if basis == X_BASIS:
        # 先转回 Z 基再测量: H† = H
        sv.h(0)
    out, = sv.measure([0], rng=rng)
    return int(out)


class BB84:
    """BB84 模拟。run() 返回 (alice_key, bob_key, basis_match_frac, error_rate)。"""

    def __init__(self, length: int = 128, rng: Optional[np.random.Generator] = None):
        self.length = int(length)
        self.rng = rng if rng is not None else np.random.default_rng()

    def run(self, eavesdrop: bool = False) -> Tuple[list, list, float, float]:
        n = self.length
        alice_bits = self.rng.integers(0, 2, size=n).tolist()
        alice_basis = self.rng.integers(0, 2, size=n).tolist()
        bob_basis = self.rng.integers(0, 2, size=n).tolist()

        # 信道: 可选窃听(中间测量)模拟 —— 窃听者用随机基测量再重发
        received = []
        for i in range(n):
            sv = _prepare(alice_bits[i], alice_basis[i])
            if eavesdrop:
                eve_basis = int(self.rng.integers(0, 2))
                eve_bit = _measure(sv, eve_basis, self.rng)   # 窃听(坍缩)
                # 重发: Eve 必须在她**所选的那个基**上重新制备光子。
                #
                # 缺陷（2026-10-09 同行审查发现并修复，见
                # papers/REVIEW_NOSTOS_PAPERCRANE_2026-10-09.md §4-③）：
                # 原实现丢弃了 `_measure` 的返回值、沿用被就地坍缩的 `sv`。
                # 而 `_measure` 在 X 基时会先施加 `h(0)` 再测量，且**不回旋**，
                # 因此经 X 基窃听后的 `sv` 处于旋转帧里，等价于一个 Z 基态 ——
                # 也就是"按原基重发"，正是 qkd_core.py:10-13 指出的那个错误。
                # 后果是 (Bob=X, Eve=X) 这一格出现额外的 50% 错误，把总体
                # QBER 从教科书的 0.250 抬到 0.368（400 光子 × 60 种子实测）。
                # 修复即显式重发：实测回到 0.2440。
                sv = _prepare(eve_bit, eve_basis)
            bob_result = _measure(sv, bob_basis[i], self.rng)
            received.append(bob_result)

        # Sifting
        alice_key = [alice_bits[i] for i in range(n) if alice_basis[i] == bob_basis[i]]
        bob_key = [received[i] for i in range(n) if alice_basis[i] == bob_basis[i]]
        basis_match_frac = len(alice_key) / n if n else 0.0
        if not alice_key:
            error_rate = 0.0
        else:
            error_rate = sum(a != b for a, b in zip(alice_key, bob_key)) / len(alice_key)
        return alice_key, bob_key, float(basis_match_frac), float(error_rate)
