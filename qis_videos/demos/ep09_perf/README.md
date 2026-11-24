# EP09: 性能 - qis_perf 分析器实战

**时长**: 25 min  **难度**: ⭐⭐⭐  **目标**: 学会用 qis_perf 性能分析器

## 大纲

1. **为什么需要性能分析** (3min)
   - IPC 不是越高越好 (latency 也很重要)
   - 指令族占比揭示热点
   - 优化建议来自对比

2. **qis_perf 命令行** (5min)
   - `python qis_perf_demo.py <file.qis2>`
   - 生成 `outputs/perf_report.md`
   - 多基线对比

3. **IPC 分析** (5min)
   - 传统 CPU: IPC 0.5-1.5
   - QIS 模拟: IPC 2-3 (无 cache miss)
   - 真硬件: IPC > 4.0

4. **指令族热点** (4min)
   - QOP / WOP / MOP / TOP / SYS 占比
   - 优化方向: 减少 WOP, 增加 MOP (并行)
   - 例: 4 个 WCONV → 1 个 MMA

5. **优化建议** (8min)
   - 自动重写: `qis_perf_demo.py --optimize`
   - MUL+ADD → MAC
   - 连续 WPOOL → 1 个 WPOOL
   - NOP 消除

## 演示命令

```bash
# 1. 跑分单个程序
cd /d c:\Users\lenovo\WorkBuddy\Claw\brain\WeaveSummer
python qis_perf_demo.py test_moe_routing.qis2

# 输出:
# ═══════════════════════════════════════════
# 性能报告: test_moe_routing.qis2
# ═══════════════════════════════════════════
# 指令数: 5
# 总周期: 24 (含停顿)
# IPC: 0.21
# 指令族占比:
#   MOP: 80% (MRT*4 + MAC*0)
#   WOP: 20% (WCONV*1)
#   QOP: 0%
# 热点指令: MRT (80% 周期)
# 优化建议: 4 个 MRT 路由可并行 (用 PCU 调度)
# ═══════════════════════════════════════════

# 2. 批量跑分
python qis_perf_demo.py  # 自动扫描所有 .qis2

# 3. 优化对比
python qis_perf_demo.py --optimize test_full_stack.qis2
# Before: 50 cycles, IPC 0.14
# After:  35 cycles, IPC 0.20  (-30%)

# 4. 多基线对比
python qis_perf_demo.py --compare-baseline riscv
python qis_perf_demo.py --compare-baseline x86
```

## 报告示例 (outputs/perf_report.md)

```markdown
# 性能报告 — test_full_stack.qis2

## 概览

| 指标 | 值 |
|---|---|
| 指令数 | 7 |
| 总周期 | 35 |
| IPC | 0.20 |
| 流水线利用率 | 71% |
| 停顿周期 | 10 (29%) |

## 指令族分布

| 族 | 指令数 | 周期占比 |
|---|---|---|
| WOP | 4 | 57% |
| MOP | 1 | 14% |
| SYS | 2 | 29% |

## 热点 (Top 3)

1. `WCONV` (4 次, 16 周期)
2. `NOP` (1 次, 1 周期)
3. `HLT` (1 次, 1 周期)

## 优化建议

1. ⚠️ 4 个连续 WCONV: 考虑向量化 (用 MMA 替换)
2. 💡 1 个 NOP 可删除 (对齐已就绪)
3. ✅ HLT 位置正确

## 与基线对比

| 基线 | IPC | 周期数 | 相对加速 |
|---|---|---|---|
| QIS 真硬件 | 4.5 | 3 | 11.7× |
| RISC-V 模拟 | 1.0 | 35 | 1.0× |
| x86 模拟 | 0.8 | 44 | 0.8× |
```

## 关键观察

- IPC 0.2 看起来低, 但 WCONV 是 4 周期延迟 (与超标量 CPU 相当)
- 真正瓶颈是数据依赖链, 不是指令数
- 优化方向: 减少长延迟指令的串行, 增加并行
