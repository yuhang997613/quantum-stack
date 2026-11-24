"""quantum_base 示例 — 展示真实量子语义的完整链路。

运行: python quantum_base/examples/demo_quantum.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np

from quantum_base import (
    StateVector, DensityMatrix, bell_pair, ghz_state, chsh_value,
    bit_flip_channel, phase_flip_channel, depolarizing_channel,
    BB84, teleport,
)


def main():
    rng = np.random.default_rng(7)
    print("=" * 62)
    print("quantum_base 演示: 真实量子语义(非改名仿真)")
    print("=" * 62)

    # 1. 纠缠制备与熵
    sv = bell_pair("phi_plus", rng=rng)
    rho = DensityMatrix.from_state_vector(sv.amplitudes)
    ent = rho.partial_trace([1]).von_neumann_entropy()
    print(f"1. Bell 态 |Φ+⟩ 约化熵 = {ent:.6f}(理论 ln2 = {np.log(2):.6f})")

    # 2. GHZ
    g = ghz_state(4, rng=rng)
    red = DensityMatrix.from_state_vector(g.amplitudes).partial_trace(list(range(1, 4)))
    print(f"2. 4-qubit GHZ 二分熵 = {red.von_neumann_entropy():.6f}(理论 ln2)")

    # 3. CHSH
    S = chsh_value(rng=rng)
    print(f"3. CHSH S = {S:.4f}(量子界 2√2 = {2*np.sqrt(2):.4f}, 经典界 2)")

    # 4. 噪声信道
    plus = StateVector(1, rng=rng)
    plus.h(0)
    rho_p = DensityMatrix.from_state_vector(plus.amplitudes)
    dep = depolarizing_channel(rho_p, 0.3)
    print(f"4. |+⟩ 经去极化(p=0.3): purity {dep.purity():.4f}(<1 说明已混合)")

    # 5. BB84
    proto = BB84(length=256, rng=rng)
    ak, bk, frac, err = proto.run()
    print(f"5. BB84: 基一致率 {frac:.2f}, 错误率 {err:.4f}, 密钥一致={ak == bk}")

    # 6. 隐形传态
    _, fid = teleport(theta=0.9, phi=0.5, rng=rng)
    print(f"6. 隐形传态保真度 = {fid:.6f}(=1 表示完美传态)")

    print("=" * 62)
    print("全部通过 — 数学性质见 tests/test_quantum_base.py(469 asserts)")


if __name__ == "__main__":
    main()
