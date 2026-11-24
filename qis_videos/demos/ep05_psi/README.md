# EP05: 复数寄存器 PSI 实战

**时长**: 18 min  **难度**: ⭐⭐  **目标**: 掌握 PSI 寄存器的编程模式

## 大纲

1. **PSI 寄存器 vs GPR** (3min)
   - GPR: 32-bit 整数
   - PSI: 16-bit 复数 (实部 + 虚部)
   - 16 个 PSI 槽 = 16 维波空间

2. **PSI 操作指令** (5min)
   - `WNORM` — 归一化
   - `WPOOL` — 池化 (max / avg)
   - `WATT` — 复域自注意力
   - `WCONV` — 干涉卷积

3. **实战: 用 PSI 实现简单神经网络层** (7min)
   - 输入编码到 PSI
   - 复数矩阵乘法 (用 MAC + PSI 组合)
   - 激活函数 (用 WNORM 模拟 ReLU)
   - 输出解码

4. **性能对比** (3min)
   - 标量实现 vs PSI 实现
   - IPC / 周期数对比

## 演示代码

```qis
; demos/ep05_psi/psinet_layer.qs
; 一个 4 维输入 → 4 维隐藏层的"PSI 网络"层

; === 输入编码: 4 个标量 -> PSI[0..3] ===
LOAD  r0, =0x1000   ; input[0] = 1.0
LOAD  r1, =0x2000   ; input[1] = 2.0
LOAD  r2, =0x3000   ; input[2] = 3.0
LOAD  r3, =0x4000   ; input[3] = 4.0

; 实部写入 PSI (低 16 位)
WATT  psi0, 4       ; PSI[0] = scale(input[0])

; === 复数权重矩阵 W: 4x4 ===
; 存储在 r4..r19 (16 个权重)
LOAD  r4, =0x1234
LOAD  r5, =0x5678
; ... (省略 12 个权重)

; === 矩阵乘法: y = W @ x ===
MAC   r10, r4, r0   ; y[0] += W[0,0] * x[0]
MAC   r11, r5, r1   ; y[1] += W[0,1] * x[1]
; ... 累加

; === 激活函数: ReLU ~ WNORM (归一化) ===
WNORM psi4, psi0
WNORM psi5, psi1

; === 输出: 4 个 PSI → 4 个标量 ===
PRINT r10
PRINT r11
HLT
```

## 关键观察

- 复数运算的"双倍"信息密度 (1 条指令 = 2 个实数乘法)
- PSI 归一化天然提供 L2 范数约束, 类似 attention 缩放
- 用 QIS 模拟器跑这段代码, 记录 IPC 与传统标量实现对比
