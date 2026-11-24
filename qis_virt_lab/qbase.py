"""qbase.py — quantum base (QTM 量子基座) × 2-qubit 电路真值

quantum base = weave_summer_os QTMDriver (256 qubit, alpha/beta/coherence,
H/X/T/S/CNOT/entangle 门语义 — 纯 Python 零依赖).
上层叠加 2-qubit 态矢真值 (Bell/concurrence), 供电路控制校验.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from weave_summer_os.drivers.qtm_driver import QTMDriver  # noqa: E402

SQRT2 = 2 ** 0.5


class QuantumBase:
    """QTM 基座 + 2-qubit 态矢; 电路控制与度量接口."""

    def __init__(self, qubits: int = 256, sv_qubits=(0, 1)):
        self.qtm = QTMDriver(qubits=qubits)
        self.qtm.init()
        self.q0, self.q1 = sv_qubits  # 态矢对应的 QTM qubit 对
        # 2-qubit 态矢 a|00> + b|01> + c|10> + d|11>
        self.sv = [complex(1, 0), complex(0, 0), complex(0, 0), complex(0, 0)]

    # ---- 态矢门 (2-qubit 真值) ----
    def _idx(self, q: int) -> list:
        return [0, 1] if q == self.q0 else [2, 3]

    def hadamard(self, q: int) -> None:
        i0, i1 = self._idx(q)
        a, b = self.sv[i0], self.sv[i1]
        self.sv[i0] = (a + b) / SQRT2
        self.sv[i1] = (a - b) / SQRT2

    def x(self, q: int) -> None:
        i0, i1 = self._idx(q)
        self.sv[i0], self.sv[i1] = self.sv[i1], self.sv[i0]

    def phase(self, q: int, factor: complex) -> None:
        i1 = self._idx(q)[1]
        self.sv[i1] = self.sv[i1] * factor

    def cnot(self, control: int, target: int) -> None:
        # 状态索引 bit0=q0, bit1=q1
        def cbit(v: int, q: int) -> int:
            return (v >> (q - self.q0)) & 1

        new = [complex(0, 0)] * 4
        for v in range(4):
            if cbit(v, control) == 1:
                tv = v ^ (1 << (target - self.q0))
            else:
                tv = v
            new[tv] += self.sv[v]
        self.sv = new

    def measure(self, q: int, rng: random.Random) -> int:
        i1 = self._idx(q)[1]
        p1 = abs(self.sv[i1]) ** 2
        outcome = 1 if rng.random() < p1 else 0
        for i in range(4):
            if (i == i1) != (outcome == 1):
                self.sv[i] = complex(0, 0)
        norm = math.sqrt(sum(abs(x) ** 2 for x in self.sv)) or 1.0
        self.sv = [x / norm for x in self.sv]
        return outcome

    # ---- QTM 基座门 (与态矢同步) ----
    def apply(self, gate: str, q: int, theta: float = 0.0) -> bool:
        ok = self.qtm.apply(q, gate, theta)
        if ok:
            if gate == "H":
                self.hadamard(q)
            elif gate == "X":
                self.x(q)
            elif gate == "S":
                self.phase(q, complex(0, 1))
            elif gate == "T":
                self.phase(q, complex(0.7071, 0.7071))
        return ok

    def cnot_q(self, control: int, target: int) -> bool:
        ok = self.qtm.cnot(control, target)
        if ok:
            self.cnot(control, target)
        return ok

    def entangle(self, a: int, b: int) -> bool:
        return self.qtm.entangle(a, b)

    # ---- 度量 ----
    def concurrence(self) -> float:
        """2-qubit 纯态 concurrence = 2|a*d - b*c| (Bell = 1)."""
        a, b, c, d = self.sv
        return abs(2.0 * (a * d - b * c))

    def probe(self) -> dict:
        p = self.qtm.probe()
        p["sv"] = [f"{x.real:+.3f}{x.imag:+.3f}i" for x in self.sv]
        p["concurrence"] = round(self.concurrence(), 4)
        p["p_q0_1"] = round(abs(self.sv[2]) ** 2 + abs(self.sv[3]) ** 2, 4)
        p["p_q1_1"] = round(abs(self.sv[1]) ** 2 + abs(self.sv[3]) ** 2, 4)
        return p
