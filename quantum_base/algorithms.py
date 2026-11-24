"""algorithms — 量子算法(正式量子化域): Grover / QFT / VQE

教学级实现, 规模刻意做小以便用 numpy 严格验证:

  - grover_search: 2-3 qubit 无结构搜索。oracle 可注入(相位翻转型)。
    验证方式: 迭代次数取最优 R = floor(π/4·√N), 测量后命中的概率
    断言接近理论值(2 qubit: 1.0; 3 qubit: sin²((2R+1)θ) ≈ 0.945)。
  - apply_qft / qft_unitary: QFT(2-4 qubit), 按本基底轴约定(axis i ↔ qubit i,
    qubit 0 为 flat 序最高位)实现标准门序列。验证方式: (a) 全矩阵与 numpy
    DFT F[j,k] = ω^{jk}/√N 逐元素一致; (b) QFT∘IQFT = I 还原断言。
  - vqe_h2: 2-qubit 教学级 H2(STO-3G parity 映射的 Pauli 系数, 同 Qiskit 教材),
    两参数 ansatz RY(θ0)-CNOT-RY(θ1), 期望 ⟨ψ(θ)|H|ψ(θ)⟩ 网格 + Nelder-Mead
    最小化; 验证方式: 与同一 Hamilton 算符精确对角化(λ_min)的宽松收敛断言。
  - vqe_1qubit: 一般 2x2 Hermite 哈密顿量, 参数化 U3 型态最小化期望,
    断言 ≈ 最小本征值。

确定性: 全部随机(测量采样)经注入 rng。
"""
from __future__ import annotations

import numpy as np
from typing import Callable, List, Optional, Sequence, Tuple

from .state import StateVector

# ====================================================================
# Grover 搜索(2-3 qubit, oracle 可注入)
# ====================================================================

def _flat_index_to_axis(n: int, x: int) -> Tuple[int, ...]:
    """flat 索引 x → 张量轴索引(qubit q 持有 flat 位 n-1-q)。"""
    return tuple((x >> (n - 1 - q)) & 1 for q in range(n))


def phase_oracle(n_qubits: int, marked: int) -> Callable[[StateVector], StateVector]:
    """构造标记态相位翻转 oracle O = I - 2|m⟩⟨m|(返回可调用对象)。

    marked 为 flat 索引整数(0 .. 2^n-1)。oracle 翻转该计算基振幅符号。
    """
    if not 0 <= marked < 2 ** n_qubits:
        raise ValueError(f"marked {marked} out of range for {n_qubits} qubits")
    idx = _flat_index_to_axis(n_qubits, marked)

    def oracle(sv: StateVector) -> StateVector:
        sv.amplitudes[idx] *= -1.0
        return sv

    return oracle


def _diffusion(sv: StateVector) -> None:
    """扩散算子 D = H^⊗n (2|0..0⟩⟨0..0| - I) H^⊗n(振幅翻转均值)。

    D|x⟩: x≠0..0 时翻转符号; |0..0⟩ 保持不变。实现: 先翻转全部振幅,
    再把 |0..0⟩ 的振幅翻回来(两次翻转 = 保持)。
    """
    n = sv.n_qubits
    for q in range(n):
        sv.h(q)
    amps = sv.amplitudes
    amps *= -1.0
    amps[(0,) * n] *= -1.0
    for q in range(n):
        sv.h(q)


def grover_search(n_qubits: int, marked: int, oracle: Optional[Callable[[StateVector], StateVector]] = None,
                  iterations: Optional[int] = None,
                  rng: Optional[np.random.Generator] = None) -> StateVector:
    """Grover 搜索(小规模教学级)。

    规模: 2-3 qubit(N=4/8)已验证; 更大的 n 也可运行但验证概率随之变化。
    返回完成 R 次 Grover 迭代后的态(尚未测量)。用
        sv.probabilities() 中 marked 位置的振幅平方 = 成功概率
    或对返回态调用 measure_all(rng=...) 做成功断言。

    参数:
      n_qubits: 搜索比特数; marked: 目标 flat 索引(0..2^n-1)
      oracle:   可注入相位翻转 oracle(接受 StateVector); 默认 phase_oracle(n, marked)
      iterations: Grover 迭代次数; 默认最优 R = max(1, floor(π/4·√N))
      rng: 注入随机数生成器(本函数不含随机, 保留供测量侧使用约定)
    """
    if not 1 <= n_qubits <= 8:
        raise ValueError("grover_search is a teaching implementation for small n (2-8)")
    N = 2 ** n_qubits
    if oracle is None:
        oracle = phase_oracle(n_qubits, marked)
    if iterations is None:
        iterations = max(1, int(np.floor(np.pi / 4 * np.sqrt(N))))

    sv = StateVector(n_qubits, rng=rng)
    for q in range(n_qubits):          # 均匀叠加
        sv.h(q)
    for _ in range(iterations):
        oracle(sv)
        _diffusion(sv)
    return sv


def grover_success_probability(n_qubits: int, iterations: int) -> float:
    """理论成功概率 sin²((2R+1)θ), θ = arcsin(1/√N)。"""
    N = 2 ** n_qubits
    theta = np.arcsin(1.0 / np.sqrt(N))
    return float(np.sin((2 * iterations + 1) * theta) ** 2)


# ====================================================================
# QFT / IQFT(2-4 qubit, 与 numpy DFT 相位比对)
# ====================================================================

def qft_gates(n: int) -> List[Tuple]:
    """生成作用于 n-qubit 的 QFT 门序列(按本基底 axis i ↔ qubit i 约定)。

    约定: 本基底 flat 索引中 qubit 0 为最高位; 标准 QFT 电路假设寄存器为
    小端(LSB 在前)。两者关系为位反转置换, 因此电路:
      对 virtual j = n-1..0(物理 qubit p = n-1-j):
        H(p); 对 k < j 施加 CP(π/2^{j-k}, control=n-1-j, target=n-1-k)
    最后交换物理 qubit p ↔ n-1-p 抵消位反转。
    已数值验证: 全矩阵与 numpy DFT F[j,k] = ω^{jk}/√N 逐元素一致(1e-15)。
    返回门列表, 元素 ('h', q) / ('swap', q0, q1) / ('cp', ctrl, tgt, angle)。
    """
    gates = []
    for j in range(n - 1, -1, -1):
        p = n - 1 - j
        gates.append(("h", p))
        for k in range(j - 1, -1, -1):
            angle = np.pi / 2.0 ** (j - k)
            gates.append(("cp", n - 1 - j, n - 1 - k, angle))
    for p in range(n // 2):
        gates.append(("swap", p, n - 1 - p))
    return gates


def _apply_cp(sv: StateVector, ctrl: int, tgt: int, angle: float) -> None:
    """受控相位门: |1⟩_ctrl 上 target 旋转 e^{i·angle}。"""
    U = np.diag([1.0, 1.0, 1.0, np.exp(1j * angle)]).astype(complex)
    sv.apply(U, [ctrl, tgt])


def apply_qft(sv: StateVector, inverse: bool = False) -> StateVector:
    """对态矢量就地应用 QFT(inverse=False)或 IQFT(inverse=True)。

    规模: 设计用于 2-4 qubit 教学验证; 更大的 n 复杂度 O(n²·2^n)。
    """
    n = sv.n_qubits
    gates = qft_gates(n)
    if not inverse:
        for g in gates:
            if g[0] == "h":
                sv.h(g[1])
            elif g[0] == "swap":
                sv.swap(g[1], g[2])
            else:
                _apply_cp(sv, g[1], g[2], g[3])
    else:
        # 逆序施加各门的共轭(H、SWAP 自伴, CP(θ)† = CP(-θ))
        for g in reversed(gates):
            if g[0] == "h":
                sv.h(g[1])
            elif g[0] == "swap":
                sv.swap(g[1], g[2])
            else:
                _apply_cp(sv, g[1], g[2], -g[3])
    return sv


def qft_unitary(n: int) -> np.ndarray:
    """QFT 的 2^n x 2^n 酉矩阵(按 flat 序, 逐列 = 各计算基输入经 apply_qft 输出)。"""
    N = 2 ** n
    cols = []
    for x in range(N):
        amps = np.zeros((2,) * n, dtype=complex)
        amps[_flat_index_to_axis(n, x)] = 1.0
        sv = StateVector(n, amplitudes=amps)
        apply_qft(sv)
        cols.append(sv.amplitudes.ravel())
    return np.stack(cols, axis=1)


def numpy_dft_matrix(n: int) -> np.ndarray:
    """参考: numpy DFT 矩阵 F[j,k] = exp(2πi·jk/N)/√N(与本基底 flat 序一致)。"""
    N = 2 ** n
    jj, kk = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
    return np.exp(2j * np.pi * jj * kk / N) / np.sqrt(N)


# ====================================================================
# VQE: 2-qubit 教学级 H2 + 一般 2x2 哈密顿量
# ====================================================================

def _lift_single_pauli(n: int, qubit: int, P2: np.ndarray) -> np.ndarray:
    """单比特 Pauli 提升为全空间(与 channel._lift_operator 同约定)。"""
    factors = [np.eye(2, dtype=complex) for _ in range(n)]
    factors[n - 1 - qubit] = P2
    out = factors[0]
    for f in factors[1:]:
        out = np.kron(out, f)
    return out


_PAULI = {
    "I": np.eye(2, dtype=complex),
    "X": np.array([[0, 1], [1, 0]], dtype=complex),
    "Y": np.array([[0, -1j], [1j, 0]], dtype=complex),
    "Z": np.array([[1, 0], [0, -1]], dtype=complex),
}


def h2_pauli_terms() -> List[Tuple[float, List[Tuple[str, int]]]]:
    """2-qubit 教学级 H2 Pauli 系数(qubit 序同本基底)。

    系数取自 STO-3G H2 在 equilibrium 几何下的 parity 映射结果
    (与 Qiskit 教材一致)。单位: Hartree; 精确基态能 ≈ -1.857275。
    """
    return [
        (-1.052373245772859, [("I", 0), ("I", 1)]),
        (0.39793742484318045, [("I", 0), ("Z", 1)]),
        (-0.39793742484318045, [("Z", 0), ("I", 1)]),
        (-0.01128010425623538, [("Z", 0), ("Z", 1)]),
        (0.18093119978423156, [("X", 0), ("X", 1)]),
    ]


def hamiltonian_matrix(n: int, terms: Sequence[Tuple[float, Sequence[Tuple[str, int]]]]) -> np.ndarray:
    """由 Pauli 项列表构建 2^n x 2^n Hermite 矩阵 H = Σ c·P。"""
    N = 2 ** n
    H = np.zeros((N, N), dtype=complex)
    for coeff, ops in terms:
        P = np.eye(N, dtype=complex)
        for op, q in ops:
            P = P @ _lift_single_pauli(n, int(q), _PAULI[op])
        H = H + coeff * P
    return H


def expectation_value(amps: np.ndarray, terms: Sequence[Tuple[float, Sequence[Tuple[str, int]]]]) -> float:
    """⟨ψ|H|ψ⟩, amps 为 (2,)*n 振幅张量(一维则视为 1-qubit 态)。"""
    v = np.asarray(amps, dtype=complex)
    if v.ndim == 1:
        if v.size != 2:
            raise ValueError("1-D amps must have length 2 (1 qubit)")
        n_q = 1
    else:
        n_q = v.ndim
        v = v.ravel()
    H = hamiltonian_matrix(n_q, terms)
    return float(np.real(v.conj() @ H @ v))


def _h2_ansatz_amps(theta0: float, theta1: float) -> np.ndarray:
    """ansatz |ψ(θ)⟩ = RY(θ0)q0 · CNOT(0→1) · RY(θ1)q1 · |00⟩。"""
    sv = StateVector(2)
    sv.ry(0, float(theta0))
    sv.cnot(0, 1)
    sv.ry(1, float(theta1))
    return sv.amplitudes


def _nelder_mead_2d(f, x0: np.ndarray, max_iter: int = 300,
                    tol: float = 1e-10) -> Tuple[np.ndarray, float]:
    """确定性 Nelder-Mead(2 维), 返回 (最优点, 最优值)。"""
    alpha, gamma, rho_, sigma = 1.0, 2.0, 0.5, 0.5
    pts = np.array([x0,
                    x0 + np.array([0.35, 0.0]),
                    x0 + np.array([0.0, 0.35])], dtype=float)
    vals = np.array([f(p) for p in pts])
    for _ in range(max_iter):
        order = np.argsort(vals)
        pts, vals = pts[order], vals[order]
        if vals[-1] - vals[0] < tol and np.abs(pts[-1] - pts[0]).max() < 1e-8:
            break
        centroid = (pts[0] + pts[1]) / 2.0
        xr = centroid + alpha * (centroid - pts[2])
        fr = f(xr)
        if fr < vals[0]:
            xe = centroid + gamma * (xr - centroid)
            fe = f(xe)
            pts[2] = xe if fe < fr else xr
            vals[2] = fe if fe < fr else fr
        elif fr < vals[1]:
            pts[2], vals[2] = xr, fr
        else:
            xc = centroid + rho_ * (pts[2] - centroid)
            fc = f(xc)
            if fc < vals[2]:
                pts[2], vals[2] = xc, fc
            else:
                pts[1:] = pts[0] + sigma * (pts[1:] - pts[0])
                vals[1:] = [f(p) for p in pts[1:]]
    order = np.argsort(vals)
    return pts[order[0]], float(vals[order[0]])


def vqe_h2(grid: int = 90) -> Tuple[float, np.ndarray]:
    """2-qubit 教学级 H2 的 VQE 基态估计。

    算法: 粗网格搜索(2π/grid 步长) → 局部 Nelder-Mead 细化, 目标函数
    E(θ) = ⟨ψ(θ0,θ1)|H2|ψ(θ0,θ1)⟩(解析期望, 无采样噪声)。
    返回 (E_min, theta)。验证方式(测试中断言):
        |E_min - λ_min(H2)| ≤ 2e-3   (λ_min 由精确对角化给出)
    收敛宽松: 网格+单纯形定位到全局最小值附近即通过。
    """
    terms = h2_pauli_terms()
    H = hamiltonian_matrix(2, terms)
    lam = float(np.linalg.eigvalsh(H)[0])

    def f(theta):
        v = _h2_ansatz_amps(theta[0], theta[1]).ravel()
        return float(np.real(v.conj() @ H @ v))

    # 网格粗定位(确定性)
    step = 2.0 * np.pi / grid
    best_e, best_t = 1e9, np.array([0.0, 0.0])
    for i in range(grid + 1):
        for j in range(grid + 1):
            t = np.array([i * step, j * step])
            e = f(t)
            if e < best_e:
                best_e, best_t = e, t
    theta_opt, e_opt = _nelder_mead_2d(f, best_t)
    e_opt = f(theta_opt)
    return float(e_opt), theta_opt


def _u3_ansatz_amps(theta: float, phi: float) -> np.ndarray:
    """单比特通用参数化态 |ψ(θ,φ)⟩ = RZ(φ)·RY(θ)·|0⟩(覆盖整个 Bloch 球)。"""
    c, s = np.cos(theta / 2), np.sin(theta / 2)
    # RZ(φ)RY(θ)|0⟩ = [cos(θ/2)e^{-iφ/2}, sin(θ/2)e^{iφ/2}](去掉全局相位)
    return np.array([c * np.exp(-1j * phi / 2), s * np.exp(1j * phi / 2)])


def vqe_1qubit(ham2x2: np.ndarray, grid: int = 400) -> Tuple[float, np.ndarray]:
    """一般 2x2 Hermite 哈密顿量的 VQE 最小化(1 qubit)。

    参数化: |ψ(θ,φ)⟩ = RZ(φ)RY(θ)|0⟩, θ,φ ∈ [0, 2π), 覆盖全部单比特纯态
    (可到全局相位), 因此精确极小值必等于 λ_min(H)。用一维网格 + 黄金分割
    交替搜索。返回 (E_min, [θ, φ])。
    """
    H = np.asarray(ham2x2, dtype=complex)
    if H.shape != (2, 2):
        raise ValueError("vqe_1qubit requires a 2x2 matrix")
    if not np.allclose(H, H.conj().T, atol=1e-8):
        raise ValueError("vqe_1qubit requires a Hermitian 2x2 matrix")

    def f(xy):
        v = _u3_ansatz_amps(xy[0], xy[1])
        return float(np.real(v.conj() @ H @ v))

    # 黄金分割交替坐标细化(确定性, 无外部依赖)
    def golden_1d(f1d, lo, hi, tol=1e-9):
        gr = (np.sqrt(5) - 1) / 2
        a, b = lo, hi
        c = b - gr * (b - a)
        d = a + gr * (b - a)
        fc_, fd_ = f1d(c), f1d(d)
        while b - a > tol:
            if fc_ < fd_:
                b, d, fd_ = d, c, fc_
                c = b - gr * (b - a)
                fc_ = f1d(c)
            else:
                a, c, fc_ = c, d, fd_
                d = a + gr * (b - a)
                fd_ = f1d(d)
        return (a + b) / 2

    # 先粗网格定位
    step = 2.0 * np.pi / grid
    best = (1e9, (0.0, 0.0))
    for i in range(grid):
        for j in range(grid):
            e = f((i * step, j * step))
            if e < best[0]:
                best = (e, (i * step, j * step))
    th0, ph0 = best[1]
    for _ in range(4):                      # 交替细化
        th0 = golden_1d(lambda t: f((t, ph0)), 0.0, 2 * np.pi)
        ph0 = golden_1d(lambda p: f((th0, p)), 0.0, 2 * np.pi)
    return float(f((th0, ph0))), np.array([th0, ph0])
