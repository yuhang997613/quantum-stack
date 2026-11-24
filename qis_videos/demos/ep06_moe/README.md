# EP06: MoE 路由与 MRT 指令

**时长**: 15 min  **难度**: ⭐⭐  **目标**: 理解 Mixture-of-Experts 路由机制

## 大纲

1. **MoE 背景** (3min)
   - 传统稠密模型: 所有参数参与每次推理
   - MoE: 输入动态选择 K 个专家
   - 路由 (Routing) 的关键: 让每个 token 找到最合适的专家

2. **MRT 指令详解** (4min)
   - 语法: `MRT rd, rs1, imm`
   - 行为: `route = rs1 % 8` (8 个专家池)
   - 输出: `(route << 8) | (imm & 0xFF)`
   - 与传统 softmax 路由对比

3. **MSP 指令: 分片池** (2min)
   - `MSP rd, rs1, imm`
   - `rd = (imm + rs1) mod 2^32`
   - 用法: 计算专家 ID + offset

4. **实战: 8 专家 MoE 推理** (6min)
   - 输入 4 个 token
   - 每个 token 路由到 1 个专家
   - 专家权重矩阵不同, 模拟稀疏激活

## 演示代码

```qis
; demos/ep06_moe/moe_inference.qs
; 4 tokens, 8 experts, top-1 routing

; === 输入 token IDs ===
LOAD  r1, =0x100    ; token[0] = 256
LOAD  r2, =0x200    ; token[1] = 512
LOAD  r3, =0x300    ; token[2] = 768
LOAD  r4, =0x400    ; token[3] = 1024

; === 路由 ===
MRT   r5, r1, 0x00  ; expert[0] = 256 % 8 = 0
MRT   r6, r2, 0x00  ; expert[1] = 512 % 8 = 0
MRT   r7, r3, 0x00  ; expert[2] = 768 % 8 = 0
MRT   r8, r4, 0x00  ; expert[3] = 1024 % 8 = 0

; === 分发: 用 MSP 计算 expert offset ===
MSP   r9, r5, 0x10  ; offset = 0 + 16 = 16
MSP   r10, r6, 0x20 ; offset = 0 + 32 = 32

; === 专家矩阵乘 (用 MAC 模拟) ===
; Expert 0 weights at r16..r31
MAC   r12, r9, r16  ; token[0] @ expert[0] weight

BARRIER

; === 输出 ===
PRINT r12
PRINT r13
PRINT r14
PRINT r15
HLT
```

## 关键观察

- MRT 用 1 条指令完成路由决策 (传统需要 5-10 条)
- 路由索引在 [0, 8), 均匀分布 (可用 qis_perf 验证)
- 专家间用 BARRIER 同步, 避免数据竞争
