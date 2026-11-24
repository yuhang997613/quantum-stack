# quantum_base — 虚拟量子模拟基底

**正式量子化域**的数学核心: 纯 numpy、零外部依赖、确定性可控的真实量子模拟引擎。

## 为什么存在
审查发现仓库原"量子通信"代码全部是复向量+随机数+字符串标签对经典操作的改名仿真。
quantum_base 提供**可检验的真实量子语义**, 所有声称都有数学断言保护。

## 能力
| 模块 | 能力 |
|---|---|
| state.py | 态矢量引擎: H/X/Y/Z/S/T/RX/RY/RZ/P/U3、CNOT/CZ/SWAP/Toffoli、测量+坍缩 |
| density.py | 密度矩阵: 混合态构造、部分求迹、纯度、von Neumann 熵、保真度、迹距离 |
| entanglement.py | Bell 态×4、GHZ、二分纠缠熵、CHSH 博弈(量子界 2√2) |
| channel.py | 噪声信道(CPTP): 比特翻转/相位翻转/去极化(标准 I/2 约定) |
| qkd.py | BB84 密钥分发(含窃听模拟) |
| teleport.py | 量子隐形传态(保真度=1) |
| verification.py | 归一化/酉性/厄米/半正定/迹校验 |

## 用法
```python
from quantum_base import StateVector, DensityMatrix, bell_pair, chsh_value

sv = StateVector(2)
sv.h(0).cnot(0, 1)                     # |Φ+⟩
red = DensityMatrix.from_state_vector(sv.amplitudes).partial_trace([1])
print(red.von_neumann_entropy())       # ≈ 0.693 = ln 2
print(chsh_value())                    # ≈ 2.828 ≤ 2√2
```

## 验证
```bash
python quantum_base/tests/test_quantum_base.py    # 469 assertions, 全部通过
```
覆盖: ||ψ||=1、U†U=I、tr ρ=1、ρ⪰0、Bell 约化熵=ln2、CHSH ∈ [-2√2, 2√2]、
信道 CPTP、BB84 无噪零错误、隐形传态 fidelity=1。
确定性: 所有随机(测量/噪声/基选择)经注入 rng。
