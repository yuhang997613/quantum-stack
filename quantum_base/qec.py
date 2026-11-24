"""qec — 量子纠错码(正式量子化域): 3-qubit repetition code + Shor code

全部基于 quantum_base 的真测量(Born 规则采样 + 投影坍缩, rng 注入)与
真信道(bit_flip_channel / phase_flip_channel 或等价 Pauli 信道)。

  - 3-qubit repetition code(bit-flip 码):
        |0⟩_L = |000⟩, |1⟩_L = |111⟩
      编码 = CNOT(0→1) CNOT(0→2); 解码 = 逆 CNOT 后对 qubit 1,2 求迹。
      症候 = Z0Z1, Z1Z2 的 ±1 本征值; 单比特 X 翻转纠正后 fidelity = 1。
      噪声经 bit_flip_channel 注入(允许 p < 1 的混合, 仍能完美纠正)。
  - Shor code(9 qubit, 可选实现):
        |0⟩_L = (|000⟩+|111⟩)(|000⟩+|111⟩)(|000⟩+|111⟩)/(2√2)
        |1⟩_L = (|000⟩-|111⟩)(|000⟩-|111⟩)(|000⟩-|111⟩)/(2√2)
      8 个稳定子症候: Z0Z1, Z1Z2, Z3Z4, Z4Z5, Z6Z7, Z7Z8,
      X0X1X2X3X4X5, X3X4X5X6X7X8; 测试断言任意单比特 X 或 Z 错误可纠正
      (纠正后与理想再编码态的 fidelity = 1)。

测量说明: measure_pauli_string 把 Pauli 串当作可观测量, 依 Born 规则采样
本征值 ±1 并对密度矩阵做投影坍缩 —— 与量子电路经 ancilla 测量等价。
"""
from __future__ import annotations

import numpy as np
from typing import List, Optional, Sequence, Tuple

from .state import StateVector, GATES
from .density import DensityMatrix
from .channel import bit_flip_channel, phase_flip_channel

# ====================================================================
# 密度张量轴工具(行轴 0..n-1, 列轴 n..2n-1; 轴 q ↔ qubit q)
# ====================================================================

def _pauli_op(op: str) -> np.ndarray:
    return GATES[op.upper()]


def _trace_tensor(t: np.ndarray) -> complex:
    """张量密度 (2,)*2n 的迹: 重排 (2^n, 2^n) 后取对角和。"""
    n = t.ndim // 2
    return complex(np.trace(t.reshape(2 ** n, 2 ** n)))


def _lmult(t: np.ndarray, axis: int, M: np.ndarray) -> np.ndarray:
    """在张量 t 的 axis 轴上左乘 2x2 矩阵 M(收缩该轴)。"""
    moved = np.moveaxis(t, axis, 0)
    shp = moved.shape
    out = M @ moved.reshape(2, -1)
    return np.moveaxis(out.reshape(shp), 0, axis)


def _rmult(t: np.ndarray, axis: int, M: np.ndarray) -> np.ndarray:
    """在张量 t 的 axis 轴上右乘 2x2 矩阵 M(收缩该轴)。"""
    moved = np.moveaxis(t, axis, -1)
    shp = moved.shape
    out = moved.reshape(-1, 2) @ M
    return np.moveaxis(out.reshape(shp), -1, axis)


def _pauli_op(op: str) -> np.ndarray:
    return GATES[op.upper()]


def _trace_tensor(t: np.ndarray) -> complex:
    """张量密度 (2,)*2n 的迹: 重排 (2^n, 2^n) 后取对角和。"""
    n = t.ndim // 2
    return complex(np.trace(t.reshape(2 ** n, 2 ** n)))


def apply_pauli(rho: DensityMatrix, qubit: int, op: str) -> DensityMatrix:
    """单比特 Pauli 共轭信道(确定性): ρ → PρP†, op ∈ {I, X, Y, Z}。

    p=1 时与 channel.bit_flip_channel / phase_flip_channel 数学等价
    (小规模由测试比对验证)。
    """
    n = rho.n_qubits
    P2 = _pauli_op(op)
    t = _lmult(rho.matrix, int(qubit), P2)
    t = _rmult(t, n + int(qubit), P2.conj().T)
    return DensityMatrix(n, t)


def apply_cnot(rho: DensityMatrix, control: int, target: int) -> DensityMatrix:
    """在密度矩阵上应用 CNOT(control→target): ρ → UρU†。"""
    n = rho.n_qubits
    U4 = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]],
                  dtype=complex)

    def _mul_full(tens: np.ndarray, front: Sequence[int], M: np.ndarray) -> np.ndarray:
        rest = [i for i in range(tens.ndim) if i not in set(front)]
        axes = list(front) + rest
        moved = np.transpose(tens, axes)
        shp = moved.shape
        out = (M @ moved.reshape(4, -1)).reshape(shp)
        inv = [0] * len(axes)
        for pos, old in enumerate(axes):
            inv[old] = pos
        return np.transpose(out, inv)

    t = _mul_full(rho.matrix, [control, target], U4)                  # Uρ
    t = _mul_full(t, [n + control, n + target], U4.conj().T)          # (Uρ)U†
    return DensityMatrix(n, t)


def _inv_axes(axes: Sequence[int], n: int) -> List[int]:
    inv = [0] * n
    for pos, old in enumerate(axes):
        if old < n:
            inv[old] = pos
        else:
            inv[old - n] = pos
    return inv


def _apply_string_left(t: np.ndarray, ops: Sequence[Tuple[str, int]]) -> np.ndarray:
    for op, q in ops:
        t = _lmult(t, int(q), _pauli_op(op))
    return t


def _apply_string_right(t: np.ndarray, n: int,
                        ops: Sequence[Tuple[str, int]]) -> np.ndarray:
    for op, q in ops:
        t = _rmult(t, n + int(q), _pauli_op(op))
    return t


def measure_pauli_string(rho: DensityMatrix, ops: Sequence[Tuple[str, int]],
                         rng: np.random.Generator) -> Tuple[int, DensityMatrix]:
    """测量 Pauli 串可观测量(本征值 ±1)并投影坍缩。

    Born 规则: P(±1) = tr(Π_± ρ), Π_± = (I ± P)/2。返回 (s, ρ_post):
      s = +1 / -1; ρ_post = Π_s ρ Π_s / P(s), 已归一化且保持 PSD。
    """
    n = rho.n_qubits
    t0 = rho.matrix
    Prho = _apply_string_left(t0, ops)
    s_raw = float(np.real(_trace_tensor(Prho)))          # tr(Pρ) ∈ [-1, 1]
    if rng.random() < 0.5 * (1.0 + s_raw):
        sgn = +1
    else:
        sgn = -1
    # Πρ = ½(ρ + sgn·Pρ);  (Πρ)Π = ½·Πρ + sgn/2·(Πρ)P
    half = 0.5 * (t0 + sgn * Prho)
    right = _apply_string_right(half, n, ops)
    out = 0.5 * (half + sgn * right)
    tr_out = float(np.real(_trace_tensor(out)))
    if tr_out < 1e-14:                                    # 数值保护
        out, tr_out = t0, 1.0
    return int(sgn), DensityMatrix(n, out / tr_out)


# ====================================================================
# 3-qubit repetition code
# ====================================================================

SYNDROME_X_CORRECTION = {
    (0, 0): None,     # 无错误
    (1, 0): 0,        # Z0Z1 反号 → X 错误在 qubit 0
    (1, 1): 1,        # 两个都反号 → qubit 1
    (0, 1): 2,        # Z1Z2 反号 → qubit 2
}


def encode_repetition3_sv(psi: np.ndarray) -> StateVector:
    """编码 |ψ⟩ → α|000⟩ + β|111⟩(经 CNOT 电路)。psi 为 1-qubit 振幅。"""
    psi = np.asarray(psi, dtype=complex)
    if psi.shape != (2,):
        raise ValueError("logical state must be length-2 amplitudes")
    psi = psi / np.linalg.norm(psi)
    amps = np.zeros((2, 2, 2), dtype=complex)
    for a in (0, 1):
        amps[a, 0, 0] = psi[a]
    sv = StateVector(3, amplitudes=amps)
    sv.cnot(0, 1).cnot(0, 2)
    return sv


def encode_repetition3(psi: np.ndarray) -> DensityMatrix:
    """编码到 3-qubit 密度矩阵(重复码 |0⟩_L=|000⟩, |1⟩_L=|111⟩)。"""
    sv = encode_repetition3_sv(psi)
    return DensityMatrix.from_state_vector(sv.amplitudes)


def decode_repetition3(rho: DensityMatrix) -> DensityMatrix:
    """解码: 逆编码 CNOT 后对 qubit 1,2 求迹, 返回 qubit 0 的逻辑态。"""
    rho2 = apply_cnot(rho, 0, 2)
    rho3 = apply_cnot(rho2, 0, 1)
    return rho3.partial_trace([1, 2])


def repetition3_syndrome_measure(rho: DensityMatrix,
                                 rng: np.random.Generator) -> Tuple[Tuple[int, int], DensityMatrix]:
    """测量症候 (Z0Z1, Z1Z2), 返回 (症候比特对, 坍缩后密度)。

    比特: 0 = +1 本征, 1 = -1 本征。
    """
    s1, rho1 = measure_pauli_string(rho, [("Z", 0), ("Z", 1)], rng)
    s2, rho2 = measure_pauli_string(rho1, [("Z", 1), ("Z", 2)], rng)
    b1 = 0 if s1 == +1 else 1
    b2 = 0 if s2 == +1 else 1
    return (b1, b2), rho2


def repetition3_correct(rho: DensityMatrix, syndrome: Tuple[int, int]) -> DensityMatrix:
    """按症候表施加纠正(单比特 X)。"""
    qubit = SYNDROME_X_CORRECTION[tuple(int(s) for s in syndrome)]
    if qubit is None:
        return rho.copy()
    return apply_pauli(rho, qubit, "X")


def repetition3_sv_syndrome_extract(sv3: StateVector,
                                    rng: np.random.Generator) -> Tuple[Tuple[int, int], StateVector]:
    """(电路风格)用两个 ancilla 真测量提取症候。

    ancilla q3 记录 z0⊕z1, q4 记录 z1⊕z2; 测量 ancilla 坍缩, 码 qubit 0-2
    保持相干叠加。返回 (症候比特, 5-qubit 态(码 qubit 0-2 + ancilla 已坍缩))。
    """
    if sv3.n_qubits != 3:
        raise ValueError("repetition3 syndrome extraction needs a 3-qubit state")
    sv = StateVector(5, rng=rng)
    # 初始振幅: sv3 张量 ⊗ ancilla |00⟩
    amps = np.zeros((2,) * 5, dtype=complex)
    for i0 in range(2):
        for i1 in range(2):
            for i2 in range(2):
                amps[i0, i1, i2, 0, 0] = sv3.amplitudes[i0, i1, i2]
    sv = StateVector(5, amplitudes=amps, rng=rng)
    # s0 = z0⊕z1 → ancilla q3; s1 = z1⊕z2 → ancilla q4
    sv.cnot(0, 3).cnot(1, 3).cnot(1, 4).cnot(2, 4)
    # 逐比特测量(单比特部分测量语义清晰, 避免多比特测量元组序歧义)
    (m3,) = sv.measure([3], rng=rng)
    (m4,) = sv.measure([4], rng=rng)
    code_amps = sv.amplitudes[(slice(None),) * 3 + (m3, m4)].copy()
    code_amps = code_amps / np.linalg.norm(code_amps)
    sv3_post = StateVector(3, amplitudes=code_amps, rng=rng)
    return (int(m3), int(m4)), sv3_post


def repetition3_qec_cycle(psi: np.ndarray, error_qubit: int, error_p: float = 1.0,
                          rng: Optional[np.random.Generator] = None) -> Tuple[float, Tuple[int, int]]:
    """完整 QEC 周期: 编码 → bit-flip 信道(p) → 症候测量 → 纠正 → 解码。

    返回 (解码保真度 vs 原始逻辑态, 观测到的症候)。p < 1 时信道产生混合,
    测量坍缩到单一症候扇区后纠正, 解码 fidelity 仍应为 1。
    error_qubit 按本基底轴约定(qubit q = axis q, 与 StateVector 一致)。
    """
    rng = rng if rng is not None else np.random.default_rng()
    psi = np.asarray(psi, dtype=complex)
    psi = psi / np.linalg.norm(psi)
    rho0 = encode_repetition3(psi)
    if not 0 <= int(error_qubit) <= 2:
        raise ValueError("repetition3 code has physical qubits 0..2")
    # 注意: channel 模块的 qubit 编号是小端(flat bit)约定, 本基底轴约定是
    # qubit q = axis q = flat bit (n-1-q); 注入时换算, 保证翻转的是 axis。
    channel_q = rho0.n_qubits - 1 - int(error_qubit)
    noisy = bit_flip_channel(rho0, channel_q, float(error_p))
    (s0, s1), collapsed = repetition3_syndrome_measure(noisy, rng)
    corrected = repetition3_correct(collapsed, (s0, s1))
    logical = decode_repetition3(corrected)
    ideal = DensityMatrix.from_state_vector(psi)
    fid = logical.fidelity(ideal)
    return float(fid), (s0, s1)


# ====================================================================
# Shor code(9 qubit)
# ====================================================================

def shor_generators() -> List[List[Tuple[str, int]]]:
    """Shor 码 8 个稳定子(每个为 (Pauli, qubit) 列表)。"""
    return [
        [("Z", 0), ("Z", 1)],
        [("Z", 1), ("Z", 2)],
        [("Z", 3), ("Z", 4)],
        [("Z", 4), ("Z", 5)],
        [("Z", 6), ("Z", 7)],
        [("Z", 7), ("Z", 8)],
        [("X", 0), ("X", 1), ("X", 2), ("X", 3), ("X", 4), ("X", 5)],
        [("X", 3), ("X", 4), ("X", 5), ("X", 6), ("X", 7), ("X", 8)],
    ]


def _shor_factor(bit: int) -> np.ndarray:
    """单块相位码因子:(|000⟩ + (-1)^bit |111⟩)/√2, 形状 (2,2,2)。"""
    f = np.zeros((2, 2, 2), dtype=complex)
    f[0, 0, 0] = 1.0 / np.sqrt(2)
    f[1, 1, 1] = (-1.0) ** bit / np.sqrt(2)
    return f


def shor_codeword_amplitudes(bit: int) -> np.ndarray:
    """Shor 码字振幅张量(9 qubit): 三块相位码因子之积。"""
    f0 = _shor_factor(bit)
    f1 = _shor_factor(bit)
    f2 = _shor_factor(bit)
    amps = np.einsum("abc,def,ghi->abcdefghi", f0, f1, f2)
    return amps


def encode_shor(psi: np.ndarray) -> DensityMatrix:
    """把 1-qubit 逻辑态 α|0⟩+β|1⟩ 编码为 9-qubit Shor 码密度矩阵。"""
    psi = np.asarray(psi, dtype=complex)
    if psi.shape != (2,):
        raise ValueError("logical state must be length-2 amplitudes")
    psi = psi / np.linalg.norm(psi)
    amps = psi[0] * shor_codeword_amplitudes(0) + psi[1] * shor_codeword_amplitudes(1)
    return DensityMatrix.from_state_vector(amps)


def shor_syndrome_measure(rho: DensityMatrix,
                          rng: np.random.Generator) -> Tuple[Tuple[int, ...], DensityMatrix]:
    """测量 8 个稳定子症候(顺序同 shor_generators), 返回 (比特元组, 坍缩密度)。"""
    bits = []
    cur = rho
    for gen in shor_generators():
        s, cur = measure_pauli_string(cur, gen, rng)
        bits.append(0 if s == +1 else 1)
    return tuple(bits), cur


def shor_correct(rho: DensityMatrix, syndrome: Sequence[int]) -> DensityMatrix:
    """按 8 位症候纠正任意单比特 X / Z / Y 错误。"""
    synd = [int(b) for b in syndrome]
    flipped = [i for i, b in enumerate(synd) if b == 1]
    out = rho
    x_qubit = None
    # X 错误: 由 Z 型稳定子(g1..g6, 下标 0..5)定位
    x_flips = {frozenset({0}): 0, frozenset({0, 1}): 1, frozenset({1}): 2,
               frozenset({2}): 3, frozenset({2, 3}): 4, frozenset({3}): 5,
               frozenset({4}): 6, frozenset({4, 5}): 7, frozenset({5}): 8}
    z_flips = [i for i in flipped if i >= 6]
    z_flip_set = frozenset(z_flips)
    x_gen = [i for i in flipped if i < 6]
    if x_gen:
        x_qubit = x_flips.get(frozenset(x_gen))
        if x_qubit is None:
            raise ValueError(f"uncorrectable X syndrome {syndrome}")
        out = apply_pauli(out, x_qubit, "X")
    # Z 错误: 由 X 型稳定子(g7=X0..X5, g8=X3..X8)定位块
    if z_flip_set == frozenset({6}):
        out = apply_pauli(out, 0, "Z")          # block 0
    elif z_flip_set == frozenset({6, 7}):
        out = apply_pauli(out, 3, "Z")          # block 1
    elif z_flip_set == frozenset({7}):
        out = apply_pauli(out, 6, "Z")          # block 2
    elif z_flip_set:
        raise ValueError(f"uncorrectable Z syndrome {syndrome}")
    return out


def shor_qec_cycle(psi: np.ndarray, error_op: str, error_qubit: int,
                   rng: Optional[np.random.Generator] = None) -> Tuple[float, Tuple[int, ...]]:
    """Shor 码完整 QEC 周期, 注入单比特 Pauli 错误后测量并纠正。

    返回 (纠正后态与理想再编码态的 fidelity, 观测症候)。error_op ∈ {I,X,Y,Z}。
    """
    rng = rng if rng is not None else np.random.default_rng()
    psi = np.asarray(psi, dtype=complex)
    psi = psi / np.linalg.norm(psi)
    ideal = encode_shor(psi)
    if error_op.upper() == "I":
        noisy = ideal
    else:
        if not 0 <= int(error_qubit) <= 8:
            raise ValueError("Shor code has physical qubits 0..8")
        noisy = apply_pauli(ideal, int(error_qubit), error_op.upper())
    synd, collapsed = shor_syndrome_measure(noisy, rng)
    corrected = shor_correct(collapsed, synd)
    fid = corrected.fidelity(ideal)
    return float(fid), synd
