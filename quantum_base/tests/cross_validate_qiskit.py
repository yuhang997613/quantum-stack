"""交叉验证: quantum_base vs qiskit(若已安装)。

对比项:
  1. H->CNOT 后的 Bell 态振幅
  2. RX/RY/RZ/U3 应用后振幅
  3. 测量概率分布
qiskit 缺失时跳过(exit 0 并提示)。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np

try:
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector
    HAS_QISKIT = True
except Exception:
    HAS_QISKIT = False

from quantum_base import StateVector
from quantum_base.state import u3, rx, ry, rz

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")


def qiskit_amps_from_circuit(circ: "QuantumCircuit"):
    sv = Statevector(circ)
    return np.asarray(sv.data, dtype=complex)


def main():
    if not HAS_QISKIT:
        print("qiskit not installed; cross-validation skipped (OK)")
        sys.exit(0)

    print("-- H+CNOT Bell state --")
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.cx(0, 1)
    qk = qiskit_amps_from_circuit(qc)               # qiskit 序: [00,01,10,11] 但 bit 序反
    sv = StateVector(2)
    sv.h(0).cnot(0, 1)
    mine = sv.amplitudes.ravel()                     # 我们的序: [00(q0=0,q1=0), 01, 10, 11]? axis0=q0 变化最慢
    # qiskit little-endian: data[i] 的 i 二进制 b1b0, b0=q0 → data[0]=|00>, data[3]=|11>
    check("bell support {00,11}", np.allclose(np.abs(qk), np.abs(mine), atol=1e-12),
          f"qk={np.round(qk,4)} mine={np.round(mine,4)}")

    print("-- single-qubit rotation consistency --")
    for name, fn, ang in [("RX", rx, 0.7), ("RY", ry, 1.1), ("RZ", rz, 0.4)]:
        qc2 = QuantumCircuit(1)
        getattr(qc2, name.lower())(ang, 0)
        qk2 = qiskit_amps_from_circuit(qc2)
        sv2 = StateVector(1)
        sv2.apply(fn(ang), 0)
        # 全局相位允许差
        phase_diff = np.angle(qk2[0]) - np.angle(sv2.amplitudes[0])
        aligned = sv2.amplitudes * np.exp(1j * phase_diff)
        check(f"{name}({ang}) matches qiskit", np.allclose(qk2, aligned, atol=1e-9),
              f"qk={np.round(qk2,5)} mine={np.round(sv2.amplitudes,5)}")

    print("-- U3 consistency --")
    qc3 = QuantumCircuit(1)
    qc3.u(0.5, 0.2, 0.9, 0)
    qk3 = qiskit_amps_from_circuit(qc3)
    sv3 = StateVector(1)
    sv3.apply(u3(0.5, 0.2, 0.9), 0)
    phase_diff = np.angle(qk3[0]) - np.angle(sv3.amplitudes[0])
    aligned = sv3.amplitudes * np.exp(1j * phase_diff)
    check("U3 matches qiskit", np.allclose(qk3, aligned, atol=1e-9))

    print("-- 3-qubit GHZ support --")
    qc4 = QuantumCircuit(3)
    qc4.h(0)
    qc4.cx(0, 1)
    qc4.cx(0, 2)
    qk4 = qiskit_amps_from_circuit(qc4)
    sv4 = StateVector(3)
    sv4.h(0).cnot(0, 1).cnot(0, 2)
    mine4 = sv4.amplitudes.ravel()
    # qiskit data index little-endian: bit0=q0. 支持 {000,111}: data[0], data[7]
    check("ghz support {000,111}",
          np.isclose(abs(qk4[0]) ** 2, 0.5) and np.isclose(abs(qk4[7]) ** 2, 0.5)
          and np.allclose(np.abs(qk4), np.abs(mine4), atol=1e-12),
          f"mine support={np.round(np.abs(mine4)**2,3)}")

    print(f"\n===== CROSS-VAL: {PASS} passed, {FAIL} failed =====")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
