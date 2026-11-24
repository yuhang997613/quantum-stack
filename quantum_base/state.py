"""StateVector — 态矢量量子模拟引擎(正式量子化域)

表示 n-qubit 纯态 |ψ⟩, 内部以形状 (2,)*n 的复张量存储(axis i ↔ qubit i,
即 |q_{n-1} ... q_0⟩ 的 tensor 约定, 无字节序歧义)。

提供:
  - 常用酉门: I, X, Y, Z, H, S, T, RX(θ), RY(θ), RZ(θ), P(φ), U3(θ,φ,λ)
  - 双比特门: CNOT, CZ, SWAP(含受控任意单比特门)
  - 三比特门: Toffoli
  - 测量: 概率采样 + 投影坍缩(可注入 rng)
  - 校验: 归一化 / 保真度

数学性质(numpy 可精确验证):
  ||ψ|| = 1; 门矩阵 U†U = I; 测量概率和为 1; 测量后态仍归一化。
"""
from __future__ import annotations

import numpy as np
from typing import Optional, Sequence, Tuple, Union

# ====================================================================
# 单比特门(标准 2x2 矩阵)
# ====================================================================

def _check_normalized(sv: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(sv)
    if norm == 0:
        raise ValueError("state vector is zero; cannot normalize")
    return sv / norm

def _move_axis_first(a: np.ndarray, axis: int) -> np.ndarray:
    """把指定 qubit axis 移到第 0 维。"""
    return np.moveaxis(a, axis, 0)

def _apply_single_qubit_gate(state: np.ndarray, U: np.ndarray, qubit: int) -> np.ndarray:
    """对 qubit 应用 2x2 酉 U: 轴提升 → 矩阵乘 → 轴还原。"""
    n = state.ndim
    # state 形状 (2,)*n, 把 qubit 轴移到首位
    moved = _move_axis_first(state, qubit)          # (2, 2, ..., 2)
    flat = moved.reshape(2, -1)                     # (2, 2^(n-1))
    out = U @ flat                                  # (2, 2^(n-1))
    restored = out.reshape((2,) * n)
    # 把 qubit 轴放回原位
    return np.moveaxis(restored, 0, qubit)

def _apply_two_qubit_gate(state: np.ndarray, U4: np.ndarray, q0: int, q1: int) -> np.ndarray:
    """对 (q0, q1) 应用 4x4 酉 U4。q0 为控制/第一索引。"""
    n = state.ndim
    axes = [q0, q1] + [i for i in range(n) if i not in (q0, q1)]
    moved = np.transpose(state, axes)               # (2,2, 2,...,2)
    flat = moved.reshape(4, -1)                     # (4, 2^(n-2))
    out = U4 @ flat
    restored = out.reshape((2, 2) + (2,) * (n - 2))
    # 还原轴顺序
    inv_axes = [0] * n
    for new_pos, old_axis in enumerate(axes):
        inv_axes[old_axis] = new_pos
    return np.transpose(restored, inv_axes)

# ---- 单比特门定义 ----
GATES = {
    "I": np.array([[1.0, 0.0], [0.0, 1.0]], dtype=complex),
    "X": np.array([[0.0, 1.0], [1.0, 0.0]], dtype=complex),
    "Y": np.array([[0.0, -1j], [1j, 0.0]], dtype=complex),
    "Z": np.array([[1.0, 0.0], [0.0, -1.0]], dtype=complex),
    "H": np.array([[1.0, 1.0], [1.0, -1.0]], dtype=complex) / np.sqrt(2),
    "S": np.array([[1.0, 0.0], [0.0, 1j]], dtype=complex),
    "T": np.array([[1.0, 0.0], [0.0, np.exp(1j * np.pi / 4)]], dtype=complex),
}

def rx(theta: float) -> np.ndarray:
    c, s = np.cos(theta / 2), -1j * np.sin(theta / 2)
    return np.array([[c, s], [s, c]], dtype=complex)

def ry(theta: float) -> np.ndarray:
    c, s = np.cos(theta / 2), np.sin(theta / 2)
    return np.array([[c, -s], [s, c]], dtype=complex)

def rz(theta: float) -> np.ndarray:
    return np.array([[np.exp(-1j * theta / 2), 0], [0, np.exp(1j * theta / 2)]], dtype=complex)

def phase(phi: float) -> np.ndarray:
    """P(φ) = diag(1, e^{iφ})"""
    return np.array([[1.0, 0.0], [0.0, np.exp(1j * phi)]], dtype=complex)

def u3(theta: float, phi: float, lam: float) -> np.ndarray:
    """通用单比特 U3(θ,φ,λ) — 任意单比特酉(全局相位约定同 Qiskit)。"""
    c, s = np.cos(theta / 2), np.sin(theta / 2)
    return np.array([
        [c, -np.exp(1j * lam) * s],
        [np.exp(1j * phi) * s, np.exp(1j * (phi + lam)) * c],
    ], dtype=complex)

# ---- 双比特门 ----
def cnot(control: int, target: int, n_qubits: int) -> np.ndarray:
    """返回作用于 (control, target) 的 4x4 CNOT 矩阵(control 为第一索引)。"""
    # 基序 |00>, |01>, |10>, |11> (q0=control, q1=target)
    return np.array([
        [1, 0, 0, 0],
        [0, 1, 0, 0],
        [0, 0, 0, 1],
        [0, 0, 1, 0],
    ], dtype=complex)

def cz(q0: int, q1: int, n_qubits: int) -> np.ndarray:
    return np.diag([1, 1, 1, -1]).astype(complex)

def swap(q0: int, q1: int, n_qubits: int) -> np.ndarray:
    return np.array([
        [1, 0, 0, 0],
        [0, 0, 1, 0],
        [0, 1, 0, 0],
        [0, 0, 0, 1],
    ], dtype=complex)

# ---- 三比特门(Toffoli 按轴操作, 走通用全空间太贵; 用切片实现) ----
def _apply_toffoli(state: np.ndarray, c0: int, c1: int, target: int) -> np.ndarray:
    """Toffoli: 当 c0=c1=1 时翻转 target。轴切片实现, O(2^n)。"""
    n = state.ndim
    # 取 c0=1,c1=1 的分支: 用 np.take 沿轴取索引 1
    idx = [slice(None)] * n
    idx[c0] = 1
    idx[c1] = 1
    branch = state[tuple(idx)]            # 形状 (2,)*n 去掉两个轴 → 仍 n 维? 不,
    # 整数索引会降维, 用 keepdims 技巧
    idx_full = [slice(None)] * n
    idx_full[c0] = slice(1, 2)
    idx_full[c1] = slice(1, 2)
    branch = state[tuple(idx_full)]       # 保持 n 维, 目标轴仍是 2
    # 翻转 target 轴
    flip = np.flip(branch, axis=target)
    out = state.copy()
    out[tuple(idx_full)] = flip
    return out


class StateVector:
    """n-qubit 态矢量。内部: 形状 (2,)*n 复张量, axis i ↔ qubit i。"""

    def __init__(self, n_qubits: int, amplitudes: Optional[np.ndarray] = None,
                 rng: Optional[np.random.Generator] = None):
        if n_qubits < 1:
            raise ValueError("n_qubits must be >= 1")
        self.n_qubits = int(n_qubits)
        self._rng = rng if rng is not None else np.random.default_rng()
        if amplitudes is None:
            self._amps = np.zeros((2,) * self.n_qubits, dtype=complex)
            self._amps[(0,) * self.n_qubits] = 1.0          # |0...0>
        else:
            arr = np.asarray(amplitudes, dtype=complex)
            if arr.shape != (2,) * self.n_qubits:
                raise ValueError(
                    f"amplitudes shape {arr.shape} != {(2,) * self.n_qubits}")
            self._amps = _check_normalized(arr.copy())

    # ---- 基础访问 ----
    @property
    def amplitudes(self) -> np.ndarray:
        return self._amps

    def norm(self) -> float:
        return float(np.linalg.norm(self._amps))

    def amplitude_of(self, basis: Sequence[int]) -> complex:
        """返回指定计算基 |b0 b1 ...⟩(长度 n)的振幅。"""
        return complex(self._amps[tuple(basis)])

    def probabilities(self) -> np.ndarray:
        """各计算基概率张量(和为 1)。"""
        return np.abs(self._amps) ** 2

    # ---- 门应用 ----
    def apply(self, U: np.ndarray, qubits: Union[int, Sequence[int]]) -> "StateVector":
        """应用酉门。U 为 2^k x 2^k, qubits 为 k 个 qubit 索引(按顺序对应 U 的行序)。"""
        if isinstance(qubits, (int, np.integer)):
            qubits = [int(qubits)]
        qubits = [int(q) for q in qubits]
        k = len(qubits)
        U = np.asarray(U, dtype=complex)
        if U.shape != (2 ** k, 2 ** k):
            raise ValueError(f"gate shape {U.shape} incompatible with {k} qubits")
        if k == 1:
            self._amps = _apply_single_qubit_gate(self._amps, U, qubits[0])
        elif k == 2:
            self._amps = _apply_two_qubit_gate(self._amps, U, qubits[0], qubits[1])
        elif k == 3:
            # 通用三比特: 构造全空间? 直接 8x8 张量作用(小规模够用)
            self._apply_k_qubit_gate_general(U, qubits)
        else:
            self._apply_k_qubit_gate_general(U, qubits)
        return self

    def _apply_k_qubit_gate_general(self, U: np.ndarray, qubits: Sequence[int]) -> None:
        """k>2 通用实现: 轴重排 → reshape (2^k, -1) → 左乘 → 还原。"""
        n = self.n_qubits
        k = len(qubits)
        axes = list(qubits) + [i for i in range(n) if i not in qubits]
        moved = np.transpose(self._amps, axes)
        flat = moved.reshape(2 ** k, -1)
        out = U @ flat
        restored = out.reshape((2,) * k + (2,) * (n - k))
        inv = [0] * n
        for pos, old in enumerate(axes):
            inv[old] = pos
        self._amps = np.transpose(restored, inv)

    # ---- 便捷门 ----
    def h(self, q: int) -> "StateVector":
        return self.apply(GATES["H"], q)

    def x(self, q: int) -> "StateVector":
        return self.apply(GATES["X"], q)

    def y(self, q: int) -> "StateVector":
        return self.apply(GATES["Y"], q)

    def z(self, q: int) -> "StateVector":
        return self.apply(GATES["Z"], q)

    def rx(self, q: int, theta: float) -> "StateVector":
        return self.apply(rx(theta), q)

    def ry(self, q: int, theta: float) -> "StateVector":
        return self.apply(ry(theta), q)

    def rz(self, q: int, theta: float) -> "StateVector":
        return self.apply(rz(theta), q)

    def cnot(self, control: int, target: int) -> "StateVector":
        return self.apply(cnot(control, target, self.n_qubits), [control, target])

    def cz(self, q0: int, q1: int) -> "StateVector":
        return self.apply(cz(q0, q1, self.n_qubits), [q0, q1])

    def swap(self, q0: int, q1: int) -> "StateVector":
        return self.apply(swap(q0, q1, self.n_qubits), [q0, q1])

    def toffoli(self, c0: int, c1: int, target: int) -> "StateVector":
        self._amps = _apply_toffoli(self._amps, c0, c1, target)
        return self

    # ---- 测量 ----
    def measure(self, qubits: Optional[Sequence[int]] = None,
                rng: Optional[np.random.Generator] = None) -> Tuple[int, ...]:
        """测量指定 qubit 集(默认全部), 概率采样后投影坍缩, 返回经典结果。

        坍缩保持归一化。测量集外的 qubit 不受影响(部分测量语义)。
        """
        if qubits is None:
            qubits = list(range(self.n_qubits))
        qubits = [int(q) for q in qubits]
        rng = rng if rng is not None else self._rng

        # 被测量轴(按原轴升序, 与 sum(axis=...) 后残余轴序一致)的联合概率。
        measured_sorted = sorted(qubits)
        unmeasured = [i for i in range(self.n_qubits) if i not in qubits]
        probs = np.abs(self._amps) ** 2
        if unmeasured:
            probs = probs.sum(axis=tuple(unmeasured))
        # probs 形状 = (2,)*len(measured_sorted), 轴 k ↔ measured_sorted[k]
        total = float(probs.sum())
        if total <= 0:
            raise RuntimeError("zero-probability measurement")
        flat = probs.ravel()
        flat = flat / total
        outcome_flat = int(rng.choice(len(flat), p=flat))
        # 在轴序为 measured_sorted 的概率张量上取多下标(C-order ravel 的逆)
        idx_tuple = np.unravel_index(outcome_flat, probs.shape)
        # 映射回用户请求的 qubits 顺序
        bit_by_qubit = {q: int(b) for q, b in zip(measured_sorted, idx_tuple)}
        outcome = tuple(bit_by_qubit[q] for q in qubits)

        # 坍缩: 保留匹配 outcome 的振幅, 其余置零, 归一化
        mask = [slice(None)] * self.n_qubits
        for q, bit in zip(qubits, outcome):
            mask[q] = bit
        kept = np.zeros_like(self._amps)
        kept[tuple(mask)] = self._amps[tuple(mask)]
        self._amps = _check_normalized(kept)
        return outcome

    def measure_all(self, rng: Optional[np.random.Generator] = None) -> Tuple[int, ...]:
        return self.measure(list(range(self.n_qubits)), rng=rng)

    def copy(self) -> "StateVector":
        sv = StateVector.__new__(StateVector)
        sv.n_qubits = self.n_qubits
        sv._amps = self._amps.copy()
        sv._rng = self._rng
        return sv

    def __repr__(self) -> str:
        return f"StateVector(n={self.n_qubits}, norm={self.norm():.6f})"


# 便捷命名空间
gates = {
    "I": GATES["I"], "X": GATES["X"], "Y": GATES["Y"], "Z": GATES["Z"],
    "H": GATES["H"], "S": GATES["S"], "T": GATES["T"],
    "RX": rx, "RY": ry, "RZ": rz, "P": phase, "U3": u3,
}
