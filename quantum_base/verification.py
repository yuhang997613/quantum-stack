"""verification — 量子态数学性质校验工具(正式量子化域)

供测试与运行时断言使用的数值校验:
  is_normalized / is_unitary / is_hermitian / is_psd / trace_one
"""
from __future__ import annotations

import numpy as np
from typing import Optional


def is_normalized(psi: np.ndarray, tol: float = 1e-9) -> bool:
    """态矢量(任意形状)是否归一化。"""
    psi = np.asarray(psi)
    return abs(np.linalg.norm(psi) - 1.0) < tol


def _as_matrix(A: np.ndarray) -> np.ndarray:
    """把 (2,)*2n 张量密度矩阵或 2D 方阵统一展平为 2D 方阵。

    tensor 形状 (2,)*n+(2,)*n 的 C-order 展平: 前 n 轴 → 行, 后 n 轴 → 列,
    恰好等于 |ψ⟩⟨ψ| 的矩阵形式(行=ket 基, 列=bra 基)。
    """
    A = np.asarray(A, dtype=complex)
    if A.ndim == 2:
        return A
    if A.ndim % 2 != 0:
        raise ValueError(f"cannot reshape {A.shape} to square matrix")
    n = A.ndim // 2
    if A.shape != (2,) * (2 * n):
        raise ValueError(f"tensor shape {A.shape} not a density layout")
    return A.reshape(2 ** n, 2 ** n)


def is_unitary(U: np.ndarray, tol: float = 1e-8) -> bool:
    """矩阵是否酉: U†U = I。"""
    U = np.asarray(U, dtype=complex)
    if U.ndim != 2 or U.shape[0] != U.shape[1]:
        return False
    n = U.shape[0]
    return np.allclose(U.conj().T @ U, np.eye(n), atol=tol)


def is_hermitian(A: np.ndarray, tol: float = 1e-8) -> bool:
    M = _as_matrix(A)
    return np.allclose(M, M.conj().T, atol=tol)


def is_psd(A: np.ndarray, tol: float = 1e-8) -> bool:
    """矩阵是否半正定(厄米 + 最小特征值 >= -tol)。支持张量密度形状。"""
    M = _as_matrix(A)
    if not is_hermitian(M, tol):
        return False
    vals = np.linalg.eigvalsh(M)
    return bool(np.min(vals) >= -tol)


def trace_one(A: np.ndarray, tol: float = 1e-8) -> bool:
    M = _as_matrix(A)
    return abs(np.trace(M) - 1.0) < tol