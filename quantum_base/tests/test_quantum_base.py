"""quantum_base 全量测试 — 每个测试 ≥1 个真实 assert。

覆盖:
  - 态矢量: 归一化 / 酉门保范 / 门矩阵酉性 / 测量概率与坍缩
  - 密度矩阵: 迹=1 / 半正定 / 纯态与混合态纯度 / von Neumann 熵
  - 纠缠: Bell 态约化熵 = ln2 / GHZ 二分熵 = ln2 / CHSH ≤ 2√2 且 ≈ 2.828
  - 信道: CPTP 性质(迹保持、半正定保持、p=0 恒等)
  - BB84: 理想信道错误率 = 0, 基一致率 ≈ 1/2
  - 隐形传态: fidelity = 1
"""
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _ROOT)
from quantum_base import (  # noqa: E402
    StateVector, DensityMatrix, bell_pair, ghz_state, chsh_value,
    bit_flip_channel, phase_flip_channel, depolarizing_channel,
    BB84, teleport, is_normalized, is_unitary, trace_one, is_psd,
)
from quantum_base.state import rx, ry, rz, u3, GATES  # noqa: E402

RNG = np.random.default_rng(42)
PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")


# ============ 态矢量 ============
def test_state_vector():
    print("-- StateVector --")
    sv = StateVector(3, rng=RNG)
    check("|000> normalized", is_normalized(sv.amplitudes))
    check("|000> amplitude[000]=1", np.isclose(sv.amplitude_of((0, 0, 0)), 1.0))
    sv.h(0).cnot(0, 1)
    check("post-gate norm=1", np.isclose(sv.norm(), 1.0), str(sv.norm()))
    # Bell on (0,1) after H+CNOT: amplitudes only at 000 and 110
    p = sv.probabilities()
    check("Bell-like support {000,110}",
          np.isclose(p[0, 0, 0], 0.5) and np.isclose(p[1, 1, 0], 0.5),
          str(p.sum()))
    # gate unitarity
    for name, U in GATES.items():
        if isinstance(U, np.ndarray):
            check(f"gate {name} unitary", is_unitary(U))
    for fn, nm in [(rx, "RX"), (ry, "RY"), (rz, "RZ")]:
        U = fn(0.7)
        check(f"gate {nm}(0.7) unitary", is_unitary(U))
    U = u3(0.5, 0.2, 0.9)
    check("U3 unitary", is_unitary(U))
    # X^2 = I
    sv2 = StateVector(1, rng=RNG)
    sv2.x(0).x(0)
    check("X^2=I", np.allclose(sv2.amplitudes, [1, 0]))
    # measurement probability & collapse
    sv3 = StateVector(1, rng=RNG)
    sv3.h(0)
    probs = sv3.probabilities()
    check("H|0> prob 1/2 each", np.allclose(probs, [0.5, 0.5]))
    n0 = n1 = 0
    for _ in range(400):
        svt = StateVector(1, rng=RNG)
        svt.h(0)
        (bit,) = svt.measure([0], rng=RNG)
        if bit == 0:
            n0 += 1
            check("collapse to |0>", np.allclose(svt.amplitudes, [1, 0]))
        else:
            n1 += 1
            check("collapse to |1>", np.allclose(svt.amplitudes, [0, 1]))
    check("measurement stats ~50/50", 150 < n0 < 250 and 150 < n1 < 250, f"{n0}/{n1}")
    # partial measurement keeps other qubit
    sv4 = StateVector(2, rng=RNG)
    sv4.h(0)          # (|00>+|10>)/sqrt2 ; measure q0
    sv4.measure([0], rng=RNG)
    check("after partial measure norm=1", np.isclose(sv4.norm(), 1.0))


# ============ 密度矩阵 ============
def test_density():
    print("-- DensityMatrix --")
    sv = StateVector(2, rng=RNG)
    sv.h(0).cnot(0, 1)
    rho = DensityMatrix.from_state_vector(sv.amplitudes)
    check("trace=1", np.isclose(rho.trace(), 1.0))
    check("pure", rho.is_pure())
    check("purity=1", np.isclose(rho.purity(), 1.0))
    check("entropy=0 (pure)", np.isclose(rho.von_neumann_entropy(), 0.0, atol=1e-9))
    # mixed: 50/50 |0><0|, |1><1|
    mix = DensityMatrix.from_mixture(
        [(0.5, np.array([1.0, 0.0])), (0.5, np.array([0.0, 1.0]))], 1)
    check("mixture trace=1", np.isclose(mix.trace(), 1.0))
    check("mixture not pure", not mix.is_pure())
    check("mixture purity=1/2", np.isclose(mix.purity(), 0.5))
    check("mixture entropy=ln2", np.isclose(mix.von_neumann_entropy(), np.log(2), atol=1e-9))
    # partial trace of Bell: reduced state = I/2, entropy ln2
    red = rho.partial_trace([1])
    check("bell reduced purity=1/2", np.isclose(red.purity(), 0.5))
    check("bell reduced entropy=ln2", np.isclose(red.von_neumann_entropy(), np.log(2), atol=1e-9))
    check("bell reduced trace=1", np.isclose(red.trace(), 1.0))
    # separable state: |00> reduced = pure
    sep = StateVector(2, rng=RNG)  # |00>
    red_sep = DensityMatrix.from_state_vector(sep.amplitudes).partial_trace([1])
    check("separable reduced purity=1", np.isclose(red_sep.purity(), 1.0))
    check("separable reduced entropy=0", np.isclose(red_sep.von_neumann_entropy(), 0.0, atol=1e-9))
    # fidelity of identical = 1
    check("fidelity(rho,rho)=1", np.isclose(rho.fidelity(rho), 1.0))
    # orthogonal pure states fidelity 0
    r0 = DensityMatrix.from_state_vector(np.array([1.0, 0.0]))
    r1 = DensityMatrix.from_state_vector(np.array([0.0, 1.0]))
    check("fidelity orthogonal=0", np.isclose(r0.fidelity(r1), 0.0, atol=1e-9))


# ============ 纠缠 ============
def test_entanglement():
    print("-- entanglement --")
    for name in ["phi_plus", "phi_minus", "psi_plus", "psi_minus"]:
        sv = bell_pair(name, rng=RNG)
        check(f"bell {name} normalized", is_normalized(sv.amplitudes))
        rho = DensityMatrix.from_state_vector(sv.amplitudes)
        red = rho.partial_trace([1])
        check(f"bell {name} reduced entropy=ln2",
              np.isclose(red.von_neumann_entropy(), np.log(2), atol=1e-9),
              str(red.von_neumann_entropy()))
    ghz = ghz_state(3, rng=RNG)
    check("ghz3 normalized", is_normalized(ghz.amplitudes))
    rho = DensityMatrix.from_state_vector(ghz.amplitudes)
    red = rho.partial_trace([2])
    check("ghz3 bipartite entropy=ln2",
          np.isclose(red.von_neumann_entropy(), np.log(2), atol=1e-9))
    S = chsh_value(rng=RNG)
    check("CHSH <= 2sqrt2", abs(S) <= 2 * np.sqrt(2) + 1e-9, f"S={S}")
    check("CHSH ~ 2.828 (quantum bound)", abs(abs(S) - 2 * np.sqrt(2)) < 1e-6, f"S={S}")


# ============ 信道 ============
def test_channels():
    print("-- channels --")
    sv = StateVector(1, rng=RNG)
    sv.h(0)
    rho = DensityMatrix.from_state_vector(sv.amplitudes)
    rho0 = DensityMatrix.from_state_vector(np.array([1.0, 0.0]))
    for kind, fn in [("bit_flip", bit_flip_channel), ("phase_flip", phase_flip_channel)]:
        out = fn(rho, 0, 0.3)
        check(f"{kind} trace=1", np.isclose(out.trace(), 1.0))
        check(f"{kind} psd", is_psd(out.to_matrix()))
        id_out = fn(rho0, 0, 0.0)
        check(f"{kind} p=0 identity",
              np.allclose(id_out.to_matrix(), rho0.to_matrix(), atol=1e-9))
    # phase flip on |+> at p=1: Z|+>=|->, still pure, state becomes |-><--|
    plus = np.array([1.0, 1.0]) / np.sqrt(2)
    pf = phase_flip_channel(DensityMatrix.from_state_vector(plus), 0, 1.0)
    check("phase-flip p=1 on |+> pure (Z|+>=|->)", pf.is_pure())
    minus_rho = DensityMatrix.from_state_vector(np.array([1.0, -1.0]) / np.sqrt(2))
    check("phase-flip p=1 on |+> == |->", pf.fidelity(minus_rho) > 1 - 1e-9)
    # phase flip p=0.5 on |+>: mixture of |+> and |-> -> purity < 1
    pf05 = phase_flip_channel(DensityMatrix.from_state_vector(plus), 0, 0.5)
    check("phase-flip p=0.5 on |+> mixed", pf05.purity() < 1.0 - 1e-6)
    # bit flip on |+> leaves unchanged (X|+>=|+>), purity stays 1 at any p
    out_bf = bit_flip_channel(DensityMatrix.from_state_vector(plus), 0, 0.5)
    check("bit-flip on |+> stays pure (X|+>=|+>)", out_bf.is_pure())
    # depolarizing: (1-p)rho + p I/2, p=1 -> max mixed
    dep = depolarizing_channel(rho, 0.3)
    check("depolarizing trace=1", np.isclose(dep.trace(), 1.0))
    check("depolarizing psd", is_psd(dep.to_matrix()))
    dep1 = depolarizing_channel(rho0, 1.0)
    check("depolarizing p=1 -> max mixed purity 1/2",
          np.isclose(dep1.purity(), 0.5, atol=1e-6))
    # depolarizing p=1 on 2-qubit |00> -> purity 1/4 (each qubit maximally mixed)
    dep2 = depolarizing_channel(DensityMatrix(2), 1.0)
    check("depolarizing p=1 2-qubit purity=1/4",
          np.isclose(dep2.purity(), 0.25, atol=1e-6))


# ============ BB84 ============
def test_bb84():
    print("-- BB84 --")
    proto = BB84(length=2000, rng=RNG)
    ak, bk, frac, err = proto.run()
    check("bb84 basis match ~1/2", 0.45 < frac < 0.55, str(frac))
    check("bb84 noiseless error rate = 0", err == 0.0, str(err))
    check("bb84 keys equal", ak == bk)
    check("bb84 key nonempty", len(ak) > 0)
    # eavesdropping creates errors
    ak2, bk2, _, err2 = proto.run(eavesdrop=True)
    check("bb84 eavesdrop error > 0", err2 > 0.0, str(err2))


# ============ 隐形传态 ============
def test_teleport():
    print("-- teleport --")
    for theta in [0.0, 0.6, 1.2, np.pi]:
        _, fid = teleport(theta=theta, phi=0.3, rng=RNG)
        check(f"teleport theta={theta:.2f} fidelity=1", abs(fid - 1.0) < 1e-6, str(fid))


# ============ 多比特基态测量（回归：让 §2.10 类声明可裁决） ============
def test_multiqubit_basis_measurement():
    """Base-state measurement on 2 and 3 qubits, with the bit order pinned.

    Why this test exists. AUDIT_P019_QUANTUM_BASE.md section 2.10 asserted a
    multi-qubit bit-order defect in StateVector.measure(): that measuring the
    2-qubit basis state x(1)|00> raised "state vector is zero; cannot normalize".
    That claim does NOT reproduce (verified 2026-10-12: all 4 two-qubit and all 8
    three-qubit basis states measure correctly, and the ravel/unravel_index decode
    path is self-consistent). But it could not be SETTLED either, because the
    single-qubit-only test coverage meant no assertion in the suite would have
    failed had the claim been true.

    A claim that no test can adjudicate is not a finding, it is an opinion. This
    test makes it decidable: every basis state is measured and the full bit tuple
    is compared, with asymmetric states included precisely so that a swapped
    bit order cannot pass by symmetry.
    """
    print("-- multiqubit basis measurement (bit order pinned) --")
    for n in (2, 3):
        ok_all = True
        first_bad = None
        for idx in range(1 << n):
            # build |idx> publicly (no private state access): flip qubit q where
            # the C-order bit for q is 1. C-order: axis k is bit (n-1-k).
            want = tuple((idx >> (n - 1 - k)) & 1 for k in range(n))
            sv = StateVector(n)
            for q in range(n):
                if want[q]:
                    sv.x(q)
            got = sv.measure_all(rng=np.random.default_rng(1000 + idx))
            if tuple(int(b) for b in got) != want:
                ok_all = False
                if first_bad is None:
                    first_bad = (idx, want, tuple(got))
            # collapse must leave a normalised state
            if not np.isclose(sv.norm(), 1.0, atol=1e-9):
                ok_all = False
                if first_bad is None:
                    first_bad = (idx, want, "norm=%r" % sv.norm())
        check(f"{n}-qubit: all {1 << n} basis states measure to their own bit tuple",
              ok_all, "" if ok_all else str(first_bad))

    # Bit order cannot hide in a symmetric state: |q0=0,q1=1> and |q0=1,q1=0>
    # must give different tuples. A swapped decode would swap these two.
    sv_a = StateVector(2); sv_a.x(1)          # flat idx 1 -> C-order bits (0,1)
    sv_b = StateVector(2); sv_b.x(0)          # flat idx 2 -> C-order bits (1,0)
    ra = tuple(int(b) for b in sv_a.measure_all(rng=np.random.default_rng(1)))
    rb = tuple(int(b) for b in sv_b.measure_all(rng=np.random.default_rng(1)))
    check("x(1)|00> reads (0,1) and x(0)|00> reads (1,0)",
          ra == (0, 1) and rb == (1, 0), "got %s and %s" % (ra, rb))

    # Partial measurement must not disturb the qubit that was not measured.
    sv_p = StateVector(2)
    sv_p.h(0).cnot(0, 1)                      # (|00> + |11>)/sqrt2
    m0 = int(sv_p.measure([0], rng=np.random.default_rng(5))[0])
    probs = sv_p.probabilities().ravel()
    # after measuring q0, the surviving support is |m0 m0>, i.e. C-order index
    # m0*2 + m0; the other qubit must be perfectly correlated with it.
    expected_idx = m0 * 2 + m0
    check("partial measure keeps correlation and normalisation",
          np.isclose(probs[expected_idx], 1.0, atol=1e-9)
          and np.isclose(sv_p.norm(), 1.0, atol=1e-9),
          "m0=%s probs=%s" % (m0, np.round(probs, 4)))

    # Measuring the same qubit again must be idempotent (a collapse is a
    # projection; repeating it cannot change the outcome).
    sv_r = StateVector(2); sv_r.x(0)
    r1 = tuple(int(b) for b in sv_r.measure([0], rng=np.random.default_rng(9)))[0]
    r2 = tuple(int(b) for b in sv_r.measure([0], rng=np.random.default_rng(11)))[0]
    check("re-measuring a collapsed qubit is idempotent", r1 == r2 == 1,
          "r1=%s r2=%s" % (r1, r2))

    # API gap, recorded rather than papered over. My first version of this test
    # called DensityMatrix.measure() and raised AttributeError: the method does
    # not exist. So density-matrix measurement lives ONLY in private
    # implementations -- notably qtm_simulator_honest.HonestRegister.measure,
    # which is a workaround for this gap and which carried a real defect (it
    # handed an unnormalised matrix to the DensityMatrix constructor) precisely
    # because nothing in the shipped library or suite ever exercised the path.
    #
    # This check is deliberately an assertion of ABSENCE: if someone adds
    # DensityMatrix.measure(), this fails, and whoever added it is prompted to
    # bring the multi-qubit bit-order cases above with it.
    check("DensityMatrix.measure is absent (documented API gap, see docstring)",
          not hasattr(DensityMatrix, "measure"))


if __name__ == "__main__":
    test_state_vector()
    test_density()
    test_entanglement()
    test_channels()
    test_bb84()
    test_teleport()
    test_multiqubit_basis_measurement()
    print(f"\n===== RESULT: {PASS} passed, {FAIL} failed =====")
    sys.exit(1 if FAIL else 0)
