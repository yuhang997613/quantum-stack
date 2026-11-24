# EP04: Wave Domain 编程模型

**时长**: 16 min  **难度**: ⭐⭐  **目标**: 理解波域统一表示

## 大纲

1. **波域 vs 时域** (3min)
   - 传统编程: 标量 / 向量 / 张量, 数值计算
   - 波域编程: 复数波, 频率-相位表示
   - 优势: 一次操作完成"全频谱"分析

2. **WavePacket 详解** (5min)
   - 实部 / 虚部 / 频率 / 相位 / 振幅
   - 序列化 (`to_dict` / `from_dict`)
   - 内积 / 距离度量

3. **8 个核心算子** (5min)
   - `encode` / `decode` — 跨域编码
   - `propagate` — 时域演化
   - `synchronize` — 频域同步 (Kuramoto)
   - `fuse` — 多波融合
   - `entropy` — 熵计算
   - `uncompute` — 可逆回退
   - `embed` — 嵌入到子空间

4. **实战: 用 WavePacket 实现聚类** (3min)

## 演示命令

```bash
# 1. WavePacket 基本操作
python -c "
from weave_bridge.core.wave_packet import WavePacket
wp = WavePacket(real=[1, 0, -1, 0], imag=[0, 1, 0, -1], freq=440.0, phase=0.0, amplitude=1.0)
print('Energy:', wp.energy())
print('Serialize:', wp.to_dict())
"

# 2. 算子演示
python weave_bridge/core/operators.py

# 3. 聚类示例
python examples/cluster_with_wavepacket.py
```

## 关键代码片段

```python
from weave_bridge.core.wave_packet import WavePacket
from weave_bridge.core.operators import encode, synchronize, fuse

# 编码: 时域 → 频域
signal = [1.0, 0.5, -0.5, -1.0]
wp = encode(signal, sample_rate=8000)
print(wp.freq)  # 主频

# 同步: 与参考波对齐
ref = WavePacket.from_sine(440.0)
aligned = synchronize(wp, ref)
print(aligned.phase)  # 与参考的相位差

# 融合: 多波叠加
fused = fuse([wp1, wp2, wp3])
print(fused.amplitude)  # 合成振幅
```

## 讲解要点

- 波域不是替代时域, 而是在某些场景下提供更紧凑的表示
- 量子算法的核心思想: 在波域"叠加"后, 再"塌缩"到具体结果
- 与 FFT 的关系: QIS 提供"在线"波域操作, 无需全帧变换
