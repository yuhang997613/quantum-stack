# -*- coding: utf-8 -*-
"""quantum_base 平台扩展测试(方向 B 收尾, 主代理补齐)。

覆盖 B1 algorithms(Grover/QFT/VQE)、B2 amplitude-damping、B3 QEC、B4 Circuit DSL。"""
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import numpy as np
from quantum_base import StateVector, DensityMatrix
from quantum_base.algorithms import (
    grover_search, grover_success_probability,
    apply_qft, qft_gates, vqe_1qubit,
)
from quantum_base.qec import (
    encode_repetition3, encode_repetition3_sv, decode_repetition3,
    encode_shor, shor_qec_cycle, shor_generators,
    bit_flip_channel,
)
from quantum_base.circuit import Circuit
from quantum_base.channel import amplitude_damping_channel

_PASS = 0
_FAIL = 0


def check(name, cond, detail=""):
    global _PASS, _FAIL
    if cond:
        _PASS += 1
        print("  [PASS] " + name)
    else:
        _FAIL += 1
        print("  [FAIL] " + name + " " + detail)


def test_grover():
    print("-- B1 Grover --")
    sv = grover_search(n_qubits=3, marked=5, iterations=1)
    check("grover normalized", abs(float(np.linalg.norm(sv.amplitudes)) - 1.0) < 1e-9)
    p = sv.probabilities().ravel()
    check("grover marks 5 amplified", p[5] > 0.5, "p5=" + str(round(float(p[5]), 3)))
    p_theory = grover_success_probability(n_qubits=3, iterations=1)
    check("grover theory ~0.78", abs(p_theory - 0.78125) < 1e-3, str(p_theory))


def test_qft():
    print("-- B1 QFT --")
    sv = StateVector(3)
    sv.x(0)
    out = apply_qft(sv)
    check("qft normalized", abs(float(np.linalg.norm(out.amplitudes)) - 1.0) < 1e-9)
    back = apply_qft(out, inverse=True)
    fid = abs(np.vdot(sv.amplitudes.ravel(), back.amplitudes.ravel()))
    check("qft inverse restores (fidelity~1)", fid > 0.999, str(fid))
    check("qft_gates returns seq", len(qft_gates(3)) > 0)


def test_vqe():
    print("-- B1 VQE 1-qubit --")
    H = np.array([[0.5, 0.3], [0.3, -0.5]], dtype=complex)
    e0 = float(np.linalg.eigvalsh(H)[0])
    energy, theta = vqe_1qubit(H)
    check("vqe finds ground state", abs(energy - e0) < 1e-3, "e=" + str(round(energy, 4)))
    check("vqe theta finite", bool(np.all(np.isfinite(np.asarray(theta, dtype=float)))))


def test_amplitude_damping():
    print("-- B2 amplitude damping --")
    rho1 = DensityMatrix.from_state_vector(np.array([0.0, 1.0]))
    out = amplitude_damping_channel(rho1, 0, 1.0)
    m = out.to_matrix()
    check("AD gamma=1 maps |1> to |0>", abs(m[0, 0] - 1.0) < 1e-9, str(m))
    check("AD trace=1", abs(out.trace() - 1.0) < 1e-9)
    rho0 = DensityMatrix.from_state_vector(np.array([1.0, 0.0]))
    out0 = amplitude_damping_channel(rho0, 0, 0.5)
    check("AD leaves |0> unchanged", abs(out0.to_matrix()[0, 0] - 1.0) < 1e-9)
    half = amplitude_damping_channel(rho1, 0, 0.5)
    check("AD gamma=0.5 half decay", abs(half.to_matrix()[0, 0] - 0.5) < 1e-6, str(half.to_matrix()[0, 0]))


def test_qec_repetition():
    print("-- B3 repetition code --")
    enc = encode_repetition3_sv(np.array([0.0, 1.0]))
    p = enc.probabilities()
    check("rep3 |1L>=|111>", p[(1, 1, 1)] > 0.999)
    noisy = bit_flip_channel(DensityMatrix.from_state_vector(enc.amplitudes), 0, 1.0)
    dec = decode_repetition3(noisy)   # 返回 1-qubit 逻辑态
    m = dec.to_matrix()
    check("rep3 decode after flip -> logical |1>", abs(m[1, 1] - 1.0) < 1e-6,
          "m11=" + str(round(float(m[1, 1]), 4)))
    enc2 = encode_repetition3(np.array([0.0, 1.0]))
    noisy2 = bit_flip_channel(enc2, 0, 1.0)
    check("rep3 noisy trace=1", abs(noisy2.trace() - 1.0) < 1e-9)


def test_qec_shor():
    print("-- B3 Shor encode --")
    enc = encode_shor(np.array([0.0, 1.0]))
    check("shor trace=1", abs(enc.trace() - 1.0) < 1e-9)
    check("shor pure state", abs(enc.purity() - 1.0) < 1e-6, str(enc.purity()))
    diag = np.diag(enc.to_matrix()).real
    # |1L> 是 8 个码字的均匀叠加(每个 1/8=0.125)
    check("shor support uniform 1/8", abs(float(np.max(diag)) - 0.125) < 1e-6, str(float(np.max(diag))))


def test_circuit():
    print("-- B4 Circuit DSL --")
    c = Circuit(2)
    c.h(0).cnot(0, 1)
    sv = c.execute()
    check("circuit bell-like normalized", abs(float(np.linalg.norm(sv.amplitudes)) - 1.0) < 1e-9)
    p = sv.probabilities()
    check("circuit bell support {00,11}",
          abs(p[0, 0] - 0.5) < 1e-6 and abs(p[1, 1] - 0.5) < 1e-6, str(p))
    sv2 = StateVector(2)
    sv2.h(0).cnot(0, 1)
    check("circuit == manual", bool(np.allclose(sv.amplitudes, sv2.amplitudes)))
    c2 = Circuit(1)
    c2.rx(np.pi / 2, 0)
    sv3 = c2.execute()
    check("circuit rx valid", abs(float(np.linalg.norm(sv3.amplitudes)) - 1.0) < 1e-9)




def test_shor_full_qec():
    print("-- B3 Shor full QEC cycle (all single-qubit errors) --")
    psi = np.array([0.6 + 0.1j, 0.8 - 0.2j])
    psi = psi / np.linalg.norm(psi)
    # 8 个稳定子
    gens = shor_generators()
    check("shor has 8 generators", len(gens) == 8)
    # 无错误: fidelity = 1
    fid0, synd0 = shor_qec_cycle(psi, "I", 0)
    check("shor no-error fid=1", abs(fid0 - 1.0) < 1e-6, str(fid0))
    check("shor no-error syndrome all 0", all(b == 0 for b in synd0), str(synd0))
    # 9 种 X + 9 种 Z + 9 种 Y 全部可纠正
    n_ok = 0
    for op in ("X", "Z", "Y"):
        for q in range(9):
            fid, synd = shor_qec_cycle(psi, op, q)
            if abs(fid - 1.0) < 1e-6:
                n_ok += 1
            else:
                print(f"  [FAIL] shor {op} on q{q}: fid={fid:.5f} synd={synd}")
    check("shor corrects all 27 single-qubit errors", n_ok == 27, str(n_ok))
    # syndrome 唯一性: X 错误定位唯一(不同错误 -> 不同 syndrome)
    syns = set()
    for q in range(9):
        _, s = shor_qec_cycle(psi, "X", q)
        syns.add(tuple(s))
    check("shor X syndromes unique per qubit", len(syns) == 9, str(len(syns)))
    # Z 错误只需定位到块(Shor 码性质): 块内 3 个 qubit 的 Z 错误 syndrome 相同
    # (互相等价, 纠正后 fidelity 均 = 1, 已由 "27 errors corrected" 验证)
    syns_z = set()
    for q in range(9):
        _, s = shor_qec_cycle(psi, "Z", q)
        syns_z.add(tuple(s))
    check("shor Z syndromes block-localized (3 unique)", len(syns_z) == 3, str(len(syns_z)))

if __name__ == "__main__":
    test_grover()
    test_qft()
    test_vqe()
    test_amplitude_damping()
    test_qec_repetition()
    test_qec_shor()
    test_shor_full_qec()
    test_circuit()
    print("\n===== RESULT: " + str(_PASS) + " passed, " + str(_FAIL) + " failed =====")
    sys.exit(1 if _FAIL else 0)