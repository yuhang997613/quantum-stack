"""circuit — 轻量 Circuit DSL(正式量子化域)

把"门序列"(门名 + 参数 + qubit 索引)表示成可执行对象:

    Circuit(n_qubits)
        .h(0).cnot(0, 1)            # 链式便捷门
        .rx(np.pi/3, 0)             # 参数门
    circ.execute() -> StateVector   # 在本基底引擎上执行

支持的合法门名(小写): h, x, y, z, rx, ry, rz, cnot, cz, swap, toffoli。
任意门也可用 .gate(name, qubits, params=()) 追加。

与手写等价序列的 allclose 断言、to_qiskit/from_qiskit(可选, qiskit 可用时)
转换都见 tests/test_circuit.py。

说明: 本基底的 flat 序中 qubit 0 为最高位, 与 qiskit(小端)差一个
寄存器位反转; to_qiskit/from_qiskit 内部自动做 qubit 索引镜像
(q → n-1-q), 保证转换后的 qiskit 电路与本基底执行结果逐元素一致。
"""
from __future__ import annotations

import numpy as np
from typing import List, Optional, Sequence, Tuple, Union

from .state import StateVector, GATES, rx as _rx, ry as _ry, rz as _rz

# 门名 -> (单比特矩阵 / 参数矩阵函数 / 多比特处理器)
_SINGLE_FIXED = {"h", "x", "y", "z", "s", "t"}
_SINGLE_ROT = {"rx", "ry", "rz"}


class Circuit:
    """轻量量子线路 DSL。门序列为 (name, params, qubits) 三元组列表。"""

    def __init__(self, n_qubits: int):
        if n_qubits < 1:
            raise ValueError("n_qubits must be >= 1")
        self.n_qubits = int(n_qubits)
        self.instructions: List[Tuple[str, Tuple[float, ...], Tuple[int, ...]]] = []

    # ---- 追加门(链式) ----
    def gate(self, name: str, qubits: Union[int, Sequence[int]],
             params: Sequence[float] = ()) -> "Circuit":
        """追加门: name ∈ {h,x,y,z,rx,ry,rz,cnot,cz,swap,toffoli}。"""
        name = name.lower()
        if name not in ("h", "x", "y", "z", "rx", "ry", "rz",
                        "cnot", "cz", "swap", "toffoli"):
            raise ValueError(f"unsupported gate {name!r}")
        if isinstance(qubits, (int, np.integer)):
            qs = [int(qubits)]
        else:
            qs = [int(q) for q in qubits]
        if name in _SINGLE_FIXED:
            if len(qs) != 1 or params:
                raise ValueError(f"{name} takes exactly one qubit and no params")
        elif name in _SINGLE_ROT:
            if len(qs) != 1 or len(params) != 1:
                raise ValueError(f"{name} takes one qubit and one angle param")
        else:  # 多比特
            if params:
                raise ValueError(f"{name} takes no params")
            if name in ("cnot", "cz", "swap") and len(qs) != 2:
                raise ValueError(f"{name} takes exactly two qubits")
            if name == "toffoli" and len(qs) != 3:
                raise ValueError("toffoli takes exactly three qubits")
        for q in qs:
            if not 0 <= q < self.n_qubits:
                raise ValueError(f"qubit {q} out of range for {self.n_qubits} qubits")
        self.instructions.append((name, tuple(float(p) for p in params), tuple(qs)))
        return self

    def h(self, q: int) -> "Circuit":
        return self.gate("h", q)

    def x(self, q: int) -> "Circuit":
        return self.gate("x", q)

    def y(self, q: int) -> "Circuit":
        return self.gate("y", q)

    def z(self, q: int) -> "Circuit":
        return self.gate("z", q)

    def rx(self, theta: float, q: int) -> "Circuit":
        return self.gate("rx", q, (theta,))

    def ry(self, theta: float, q: int) -> "Circuit":
        return self.gate("ry", q, (theta,))

    def rz(self, theta: float, q: int) -> "Circuit":
        return self.gate("rz", q, (theta,))

    def cnot(self, control: int, target: int) -> "Circuit":
        return self.gate("cnot", (control, target))

    def cz(self, q0: int, q1: int) -> "Circuit":
        return self.gate("cz", (q0, q1))

    def swap(self, q0: int, q1: int) -> "Circuit":
        return self.gate("swap", (q0, q1))

    def toffoli(self, c0: int, c1: int, target: int) -> "Circuit":
        return self.gate("toffoli", (c0, c1, target))

    # ---- 执行 ----
    def execute(self, amplitudes: Optional[np.ndarray] = None,
                rng: Optional[np.random.Generator] = None) -> StateVector:
        """按门序列执行, 返回 StateVector。

        amplitudes 可选: 初始振幅((2,)*n 张量); 默认 |0...0⟩。
        """
        sv = StateVector(self.n_qubits, amplitudes=amplitudes, rng=rng)
        for name, params, qs in self.instructions:
            if name in _SINGLE_FIXED:
                sv.apply(GATES[name.upper()], qs[0])
            elif name == "rx":
                sv.apply(_rx(params[0]), qs[0])
            elif name == "ry":
                sv.apply(_ry(params[0]), qs[0])
            elif name == "rz":
                sv.apply(_rz(params[0]), qs[0])
            elif name == "cnot":
                sv.cnot(qs[0], qs[1])
            elif name == "cz":
                sv.cz(qs[0], qs[1])
            elif name == "swap":
                sv.swap(qs[0], qs[1])
            elif name == "toffoli":
                sv.toffoli(qs[0], qs[1], qs[2])
            else:  # pragma: no cover
                raise RuntimeError(f"unhandled gate {name}")
        return sv

    def __len__(self) -> int:
        return len(self.instructions)

    def __repr__(self) -> str:
        return f"Circuit(n={self.n_qubits}, gates={len(self.instructions)})"

    # ---- qiskit 互转(可选) ----
    def to_qiskit(self):
        """转 qiskit QuantumCircuit(需 qiskit 已安装)。

        qiskit 寄存器为小端序, 本基底 qubit 0 为最高位; 转换时对 qubit 索引
        做镜像 q -> n-1-q, 保证两框架物理态一致(振幅逐元素相等)。
        """
        try:
            from qiskit import QuantumCircuit
        except Exception as exc:  # pragma: no cover
            raise ImportError("to_qiskit requires qiskit installed") from exc
        qc = QuantumCircuit(self.n_qubits)
        n = self.n_qubits
        for name, params, qs in self.instructions:
            if name == "h":
                qc.h(n - 1 - qs[0])
            elif name == "x":
                qc.x(n - 1 - qs[0])
            elif name == "y":
                qc.y(n - 1 - qs[0])
            elif name == "z":
                qc.z(n - 1 - qs[0])
            elif name == "rx":
                qc.rx(params[0], n - 1 - qs[0])
            elif name == "ry":
                qc.ry(params[0], n - 1 - qs[0])
            elif name == "rz":
                qc.rz(params[0], n - 1 - qs[0])
            elif name == "cnot":
                qc.cx(n - 1 - qs[0], n - 1 - qs[1])
            elif name == "cz":
                qc.cz(n - 1 - qs[0], n - 1 - qs[1])
            elif name == "swap":
                qc.swap(n - 1 - qs[0], n - 1 - qs[1])
            elif name == "toffoli":
                qc.ccx(n - 1 - qs[0], n - 1 - qs[1], n - 1 - qs[2])
        return qc

    @classmethod
    def from_qiskit(cls, qc) -> "Circuit":
        """从 qiskit QuantumCircuit 转换(需 qiskit; 与 to_qiskit 互逆)。"""
        circ = cls(qc.num_qubits)
        n = qc.num_qubits
        for instr in qc.data:
            name = instr.operation.name.lower()
            qs = tuple(n - 1 - qc.find_bit(q).index for q in instr.qubits)
            ps = tuple(float(x) for x in instr.operation.params)
            if name in ("cx", "cnot"):
                name = "cnot"
            elif name == "ccx":
                name = "toffoli"
            elif name == "barrier":
                continue
            circ.gate(name, qs, ps)
        return circ
