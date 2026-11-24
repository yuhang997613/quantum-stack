"""quantum_base — 虚拟量子模拟基底(正式量子化域)

纯 numpy 的确定性量子模拟引擎, 提供可检验的真实量子语义:
  - 态矢量表示(酉门 / 测量坍缩)
  - 密度矩阵表示(部分求迹 / von Neumann 熵 / fidelity)
  - 纠缠态制备(Bell / GHZ)与 CHSH 验证
  - 噪声信道(去极化 / 比特翻转 / 相位翻转)
  - BB84 量子密钥分发协议
  - 量子隐形传态协议

所有"量子"操作均为真实线性代数, 数学性质由测试断言保护:
归一化 ||ψ||=1、酉性 U†U=I、迹 tr(ρ)=1、CHSH ≤ 2√2 等。
所有随机性(测量 / 噪声 / 基选择)经注入 rng, 确定性可控。

版本: 0.1.0
"""
from .state import StateVector, gates
from .density import DensityMatrix
from .entanglement import bell_pair, ghz_state, chsh_value, von_neumann_entropy_of_state
from .channel import depolarizing_channel, bit_flip_channel, phase_flip_channel, apply_channel
from .qkd import BB84
from .teleport import teleport
from .verification import is_normalized, is_unitary, trace_one, is_psd

__all__ = [
    "StateVector", "gates",
    "DensityMatrix",
    "bell_pair", "ghz_state", "chsh_value", "von_neumann_entropy_of_state",
    "depolarizing_channel", "bit_flip_channel", "phase_flip_channel", "apply_channel",
    "BB84", "teleport",
    "is_normalized", "is_unitary", "trace_one", "is_psd",
]
__version__ = "0.1.0"
