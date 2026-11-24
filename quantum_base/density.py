"""DensityMatrix — 密度矩阵表示(正式量子化域)

支持:
  - 从纯态构造 / 从混合态列表构造(带概率)
  - 部分求迹 partial_trace(子系统消除)
  - 纯度 purity、von Neumann 熵、保真度、迹距离
  - 校验: 厄米 / 半正定 / 迹=1

数学性质(测试断言保护):
  tr(ρ) = 1; ρ = ρ†; ρ ⪰ 0; 纯态熵 = 0; Bell 态单比特约化熵 = ln 2。
"""
from __future__ import annotations

import numpy as np
from typing import Optional, Sequence

from .verification import is_normalized, trace_one, is_psd


def _rho_from_psi(psi: np.ndarray) -> np.ndarray:
    """纯态 |ψ⟩(形状 (2,)*n) → 密度矩阵(两套轴 (2,)*2n)。"""
    n = psi.ndim
    flat = psi.ravel()
    return np.tensordot(flat, flat.conj(), axes=0).reshape((2,) * n + (2,) * n)


class DensityMatrix:
    """n-qubit 密度矩阵。内部形状 (2,)*n + (2,)*n(前 n 轴=行/ket, 后 n 轴=列/bra)。"""

    def __init__(self, n_qubits: int, matrix: Optional[np.ndarray] = None):
        if n_qubits < 1:
            raise ValueError("n_qubits must be >= 1")
        self.n_qubits = int(n_qubits)
        if matrix is None:
            psi = np.zeros((2,) * self.n_qubits, dtype=complex)
            psi[(0,) * self.n_qubits] = 1.0
            self._rho = _rho_from_psi(psi)
        else:
            arr = np.asarray(matrix, dtype=complex)
            if arr.shape != (2,) * self.n_qubits + (2,) * self.n_qubits:
                raise ValueError(f"density shape {arr.shape} incompatible")
            if not trace_one(arr) or not is_psd(arr):
                raise ValueError("matrix is not a valid density matrix (not PSD or trace != 1)")
            self._rho = arr

    # ---- 构造 ----
    @classmethod
    def from_state_vector(cls, amplitudes: np.ndarray) -> "DensityMatrix":
        psi = np.asarray(amplitudes, dtype=complex)
        n = psi.ndim
        if psi.shape != (2,) * n or n < 1:
            raise ValueError(f"state must have shape (2,)*n, got {psi.shape}")
        return cls(n, _rho_from_psi(psi))

    @classmethod
    def from_mixture(cls, states: Sequence[tuple], n_qubits: int) -> "DensityMatrix":
        """从 (概率 p_i, 纯态张量 ψ_i) 列表构造混合态 ρ = Σ p_i |ψ_i⟩⟨ψ_i|。"""
        rho = np.zeros((2,) * n_qubits + (2,) * n_qubits, dtype=complex)
        total_p = 0.0
        for p, psi in states:
            p = float(p)
            if p < 0:
                raise ValueError("negative mixture probability")
            total_p += p
            psi = np.asarray(psi, dtype=complex)
            if psi.shape != (2,) * n_qubits:
                raise ValueError("state shape mismatch")
            if not is_normalized(psi):
                raise ValueError("mixture component is not normalized")
            rho = rho + p * _rho_from_psi(psi)
        if abs(total_p - 1.0) > 1e-9:
            raise ValueError(f"mixture probabilities sum to {total_p} != 1")
        return cls(n_qubits, rho)

    # ---- 访问 ----
    @property
    def matrix(self) -> np.ndarray:
        return self._rho

    def to_matrix(self) -> np.ndarray:
        """展平为 2^n x 2^n 矩阵。"""
        return self._rho.reshape(2 ** self.n_qubits, 2 ** self.n_qubits)

    # ---- 性质 ----
    def is_pure(self, tol: float = 1e-9) -> bool:
        return abs(self.purity() - 1.0) < tol

    def purity(self) -> float:
        """tr(ρ²): 纯态 = 1, 完全混合 = 1/2^n。"""
        m = self.to_matrix()
        return float(np.real(np.trace(m @ m)))

    def von_neumann_entropy(self) -> float:
        """S(ρ) = -tr(ρ ln ρ) = -Σ λ ln λ(nats)。"""
        vals = np.linalg.eigvalsh(self.to_matrix())
        vals = np.clip(vals, 0.0, None)
        ent = 0.0
        for lam in vals:
            if lam > 1e-12:
                ent -= lam * np.log(lam)
        return float(ent)

    def partial_trace(self, trace_out: Sequence[int]) -> "DensityMatrix":
        """对指定 qubit 集求部分迹, 返回保留 qubit 的约化密度矩阵。

        例: 2-qubit 态 partial_trace([1]) → qubit 0 的约化 1-qubit 密度矩阵。
        """
        trace_out = sorted(int(q) for q in trace_out)
        if not trace_out:
            return self.copy()
        keep = [i for i in range(self.n_qubits) if i not in trace_out]
        if not keep:
            raise ValueError("cannot trace out all qubits; use trace instead")
        m = self.n_qubits
        rho = self._rho
        row_axes = keep + trace_out
        col_axes = [a + m for a in row_axes]
        moved = np.transpose(rho, row_axes + col_axes)
        k, t = len(keep), len(trace_out)
        arr = moved.reshape(2 ** k, 2 ** t, 2 ** k, 2 ** t)
        # red[i, i'] = Σ_j arr[i, j, i', j]
        perm = np.transpose(arr, (0, 2, 1, 3))
        red = np.trace(perm, axis1=2, axis2=3)          # (2^k, 2^k)
        return DensityMatrix(k, red.reshape((2,) * k + (2,) * k))

    def trace(self) -> complex:
        return complex(np.trace(self.to_matrix()))

    def fidelity(self, other: "DensityMatrix") -> float:
        """F(ρ, σ) = (tr √(√ρ σ √ρ))²(对纯态退化为 |⟨ψ|φ⟩|²)。"""
        rho, sig = self.to_matrix(), other.to_matrix()
        evals, evecs = np.linalg.eigh(rho)
        sqrt_rho = (evecs * np.sqrt(np.clip(evals, 0, None))) @ evecs.conj().T
        mid = sqrt_rho @ sig @ sqrt_rho
        evals2 = np.linalg.eigvalsh(mid)
        return float(np.sum(np.sqrt(np.clip(evals2, 0, None))) ** 2)

    def trace_distance(self, other: "DensityMatrix") -> float:
        """D(ρ, σ) = ½ Σ|λ_i(ρ-σ)|。"""
        diff = self.to_matrix() - other.to_matrix()
        vals = np.linalg.eigvalsh(diff)
        return float(0.5 * np.abs(vals).sum())

    def copy(self) -> "DensityMatrix":
        return DensityMatrix(self.n_qubits, self._rho.copy())

    def __repr__(self) -> str:
        return f"DensityMatrix(n={self.n_qubits}, purity={self.purity():.6f})"
