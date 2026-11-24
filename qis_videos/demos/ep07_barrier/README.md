# EP07: BARRIER 同步与多 PCU

**时长**: 20 min  **难度**: ⭐⭐⭐  **目标**: 掌握多 PCU 同步编程

## 大纲

1. **PCU 概念** (3min)
   - PCU = Processing/Compute Unit
   - 16 个 PCU 组成一个 QIS 核
   - 每个 PCU 有独立 GPR/PSI, 共享 ACC

2. **同步原语** (5min)
   - `BARRIER` — 全 PCU 同步点
   - `barrier_cnt` 计数器
   - 流水线停顿 vs 显式 BARRIER

3. **MAP 模式** (4min)
   - 数据并行: 16 个 PCU 各处理 1/16 数据
   - 用 BARRIER 收拢结果
   - 与 SIMD 的区别: PCU 独立指令流

4. **实战: 16 元素并行求和** (8min)
   - 输入: 16 个数 (分布在 16 个 PCU 的 PSI)
   - 各 PCU 计算部分和
   - BARRIER 同步
   - 用 MAC 累加到 ACC

## 演示代码

```qis
; demos/ep07_barrier/parallel_sum.qs
; 16 PCU 并行求和

; === 阶段 1: 各 PCU 加载数据 (假设分布在 PSI) ===
; PSI[0..15] 已由系统预填 16 个 32-bit 数
WATT  psi0, 4        ; PSI[0] *= 4 (缩放)

BARRIER              ; 等待所有 PCU 完成

; === 阶段 2: 树形归约 ===
; 16 -> 8 -> 4 -> 2 -> 1
WPOOL psi0, 2        ; 每 2 个 PCU 合并
BARRIER

WPOOL psi0, 2
BARRIER

WPOOL psi0, 2
BARRIER

WPOOL psi0, 2        ; 最终结果在 PCU 0

; === 阶段 3: 收集到 ACC ===
MAC   r0, psi0, r1   ; 标量求和

PRINT r0
HLT
```

## 关键观察

- 16 个 PCU 同步仅需 1 条 BARRIER (传统需要 fence/lock)
- WPOOL 的 `pool_size=2` 自动处理边界 (不抛异常)
- 树形归约: 16→1 仅需 4 轮 BARRIER (O(log N))
