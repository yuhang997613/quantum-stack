"""circuits.py — 量子电路控制 (gate × wave 双域)

- GATE ops: H/X/T/S/CNOT/MEAS → quantum base (QTM 基座 + 态矢真值);
- WAVE ops: QQ/QFT/QWT/WATT/.../TTC/barrier → QIS 链 (LIR), 送真核执行;
- 电路 = 两域统一描述: run_base() 与 run_truecore() 双目标.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from weave_summer_os.drivers.rtl_driver import RTLOp  # noqa: E402

from qbase import QuantumBase  # noqa: E402
from qchain import QisChain, LirOp, barrier, qq  # noqa: E402

WAVE_OPS = {
    "QQ": RTLOp.QQ, "QFT": RTLOp.QFT, "QWT": RTLOp.QWT, "QENT": RTLOp.QENT,
    "WCONV": RTLOp.WCONV, "WATT": RTLOp.WATT, "WPOOL": RTLOp.WPOOL, "WNORM": RTLOp.WNORM,
    "MSP": RTLOp.MSP, "MRT": RTLOp.MRT, "MAC": RTLOp.MAC, "MMA": RTLOp.MMA,
    "TTC": RTLOp.TTC, "TTM": RTLOp.TTM, "TTQ": RTLOp.TTQ,
}


class GateOp:
    """GATE 域操作 (作用于 quantum base)."""

    def __init__(self, gate: str, qubit: int, theta: float = 0.0, control: int = None):
        self.gate = gate.upper()
        self.qubit = qubit
        self.theta = theta
        self.control = control  # CNOT 用

    def run(self, base: QuantumBase, rng: random.Random):
        if self.gate == "CNOT":
            return base.cnot_q(self.control, self.qubit)
        if self.gate == "MEAS":
            return base.measure(self.qubit, rng)
        return base.apply(self.gate, self.qubit, self.theta)


class WaveOp:
    """WAVE 域操作 (编译为 QIS 链指令, 送真核)."""

    def __init__(self, name: str, imm: int = 0, rd: int = 0, rs1: int = 0):
        self.name = name.upper()
        self.imm = imm
        self.rd = rd
        self.rs1 = rs1


class QuantumCircuit:
    """电路控制: GATE + WAVE 双域操作序列."""

    def __init__(self, name: str, qubits: int = 2):
        self.name = name
        self.qubits = qubits
        self.ops = []
        self.qtm_pair = (0, 1)  # QTM 基座 qubit 对 (态矢用)

    # ---- GATE 域 ----
    def h(self, q: int):
        self.ops.append(GateOp("H", q))
        return self

    def x(self, q: int):
        self.ops.append(GateOp("X", q))
        return self

    def t(self, q: int):
        self.ops.append(GateOp("T", q))
        return self

    def s(self, q: int):
        self.ops.append(GateOp("S", q))
        return self

    def cnot(self, control: int, target: int):
        self.ops.append(GateOp("CNOT", target, control=control))
        return self

    def measure(self, q: int):
        self.ops.append(GateOp("MEAS", q))
        return self

    # ---- WAVE 域 ----
    def wave(self, name: str, imm: int = 0, rd: int = 0, rs1: int = 0):
        self.ops.append(WaveOp(name, imm=imm, rd=rd, rs1=rs1))
        return self

    def wave_chain_ops(self) -> list:
        """WAVE 域 ops → 链式数据流 LIR (rd 递增, rs1=上一 rd; qq 是种子)."""
        lir = []
        prev = 0
        for op in self.ops:
            if isinstance(op, WaveOp):
                if op.name == "QQ":
                    rd = op.rd or 1
                    lir.append(qq(op.imm))
                    prev = rd
                elif op.name in WAVE_OPS:
                    rd = op.rd or (prev + 1)
                    lir.append(LirOp(WAVE_OPS[op.name], rd, op.rs1 or prev, 0, op.imm))
                    prev = rd
                elif op.name == "BARRIER":
                    lir.append(barrier())
                elif op.name == "HLT":
                    pass  # trailer 自动加
        return lir

    def to_chain(self, name: str = None, domain: str = "user",
                 quantum_required: bool = False) -> QisChain:
        return QisChain(
            name or self.name, self.wave_chain_ops(),
            domain=domain, quantum_required=quantum_required,
        )

    # ---- 执行 ----
    def run_base(self, base: QuantumBase, seed: int = 42) -> dict:
        rng = random.Random(seed)
        for op in self.ops:
            if isinstance(op, GateOp):
                op.run(base, rng)
        return base.probe()

    def describe(self) -> str:
        parts = []
        for op in self.ops:
            if isinstance(op, GateOp):
                if op.gate == "CNOT":
                    parts.append(f"CNOT(q{op.control},q{op.qubit})")
                else:
                    parts.append(f"{op.gate}(q{op.qubit})")
            else:
                parts.append(op.name + (f"[{op.imm}]" if op.imm else ""))
        return " → ".join(parts)


# ---- 常用电路工厂 ----
def bell_circuit() -> QuantumCircuit:
    """Bell 态: H(q0) CNOT(q0,q1)"""
    return QuantumCircuit("bell").h(0).cnot(0, 1)


def kuramoto_wave_circuit(seed: int = 7) -> QuantumCircuit:
    """OS 波域微内核链 (与 os_kernel_b.qs 同语义): QQ→QFT→QWT→WATT→MSP→MRT→MAC→MMA→TTC→BARRIER"""
    c = QuantumCircuit("os_wave_kernel")
    for name, imm in [("QQ", seed), ("QFT", 0), ("QWT", 0), ("WATT", 8),
                      ("MSP", 5), ("MRT", 0), ("MAC", 64), ("MMA", 0),
                      ("TTC", 0), ("BARRIER", 0)]:
        c.wave(name, imm=imm)
    return c


def core18_circuit() -> QuantumCircuit:
    """18 条真核基线链 (与 rtl_driver.CORE18 同)."""
    c = QuantumCircuit("core18")
    seq = [("QQ", 0x123), ("QFT", 0), ("QWT", 0), ("QENT", 0), ("WCONV", 0),
           ("WATT", 0), ("WPOOL", 0), ("WNORM", 0), ("MSP", 5), ("MRT", 0xFF),
           ("MAC", 0), ("MMA", 0), ("TTC", 0), ("TTM", 0), ("TTQ", 0), ("BARRIER", 0)]
    for name, imm in seq:
        c.wave(name, imm=imm)
    return c
