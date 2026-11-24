# QIS 教学视频系列 — 脚本与大纲

> 本目录包含 QIS (Quantum Instruction Set) 教学视频的完整脚本与分集大纲,
> 适合 B 站 / YouTube 发布. 每个视频 15-25 分钟, 共 12 集.

## 系列总览

| 集 | 标题 | 时长 | 难度 |
|---|---|---|---|
| 01 | 什么是 QIS: 量子-波统一指令集 | 18min | ⭐ |
| 02 | 18 条核心指令详解 | 22min | ⭐ |
| 03 | 5 阶段编译流水线 | 20min | ⭐⭐ |
| 04 | Wave Domain 编程模型 | 16min | ⭐⭐ |
| 05 | 复数寄存器 PSI 实战 | 18min | ⭐⭐ |
| 06 | MoE 路由与 MRT 指令 | 15min | ⭐⭐ |
| 07 | BARRIER 同步与多 PCU | 20min | ⭐⭐⭐ |
| 08 | 调试: qis_debugger 与 GDB 插件 | 22min | ⭐⭐ |
| 09 | 性能: qis_perf 分析器实战 | 25min | ⭐⭐⭐ |
| 10 | 形式化验证: 18 条指令的 Coq 证明 | 20min | ⭐⭐⭐⭐ |
| 11 | LLVM 后端: -march=rv64ixqiswave | 18min | ⭐⭐⭐ |
| 12 | GCC 后端与 peephole 优化 | 16min | ⭐⭐⭐ |

**总时长**: ~228 分钟 (3.8 小时)

## 录制建议

### 设备与软件
- 屏幕录制: OBS Studio (1080p, 30fps)
- 音频: 领夹麦 + 后处理降噪
- 字幕: 讯飞听见 + 人工校对
- 剪辑: DaVinci Resolve (免费)

### 风格
- 演示驱动: 每集至少 3 个 live demo
- 概念图: 关键概念配 PPT 动画
- 代码: 字体 Fira Code 18pt, 高亮关键行

### 发布策略
- B 站: 首发, 加中文字幕
- YouTube: 1 周后同步, 英文/双语字幕
- 知乎/掘金: 配套图文版

## 配套资源

- 仓库: [WeaveSummer](../)
- 演示脚本: [demos/](demos/)
- 示例代码: [examples/](../examples/)
- 规范文档: [QIS-1_v1.0_spec.md](../qis_spec/QIS-1_v1.0_spec.md)

---

# 第 01 集: 什么是 QIS: 量子-波统一指令集

## 目标
让观众理解 QIS 的设计动机: 为什么需要"量子-波统一"指令集?

## 大纲 (18min)

### 0:00 - 2:00 开场
> "今天我们要聊一个奇怪的东西: 量子指令集.
> 等等, 我们不是有 RISC-V / x86 / ARM 吗? 为什么要再造一个?"

### 2:00 - 6:00 问题陈述
- **传统 CPU**: 标量/向量, 内存分层, 离散时间
- **AI 加速器**: Tensor Core, 矩阵乘加, 但仍是 SIMD
- **量子计算**: 叠加态, 纠缠, 测量 — 但需要 mK 低温
- **共同痛点**: 内存墙 + 能耗墙 + 编程模型分裂

**Demo**: 跑 `qis_perf` 跑分, 显示传统 vs QIS 在 LLM 推理上的差距

### 6:00 - 12:00 QIS 的设计哲学
1. **统一表示**: 一切皆波 (Wave)
   - 标量 = 0 维波
   - 向量 = 1 维波
   - 矩阵 = 2 维波
   - 张量 = N 维波
2. **统一计算**: 5 大操作
   - QOP (量子): 叠加/纠缠/小波
   - WOP (波场): 卷积/注意力/池化
   - MOP (矩阵): MoE 路由/MAC
   - TOP (隧穿): 跨域访问
   - SYS (系统): 屏障/同步/停机
3. **统一内存**: 48-bit eMRAM 统一寻址
   - 量子态 + 波场 + 经典数据 同一地址空间

### 12:00 - 16:00 第一个 QIS 程序
```qis
; hello_qis.qs
LOAD r0, =0x42         ; 加载常数
QQ   r1, r0, r0, 0x01  ; r1 = r0 * r0
WAV  r2, r1            ; 转换为波
QFT  r2                ; 量子傅里叶变换
PRINT r2               ; 输出
HLT                    ; 停机
```

**Demo**: 用 `qslc` 编译, `qis_debugger` 跑, 看 VCD 波形

### 16:00 - 18:00 总结
- QIS 不是替代 RISC-V, 而是 rv64i + Xqiswave 扩展
- 18 条核心指令, 96% 任务覆盖
- 下一集: 详解每条指令

---

# 第 02 集: 18 条核心指令详解

## 目标
逐条讲解 18 条 QIS 指令, 重点是操作码、延迟、典型用例.

## 大纲 (22min)

### 0:00 - 1:00 复习
回顾第 01 集, 5 族结构.

### 1:00 - 6:00 QOP 族 (4 条)
- **QQ** (0x00, 3 周期): 量子四元运算 rd = rs1*rs2 + rs1*imm
  - 用例: 点积, MAC 累加
- **QFT** (0x04, 8 周期): 量子傅里叶变换
  - 用例: Shor 算法, 信号处理
- **QWT** (0x08, 6 周期): 量子小波变换
  - 用例: 多分辨率分析, 特征提取
- **QENT** (0x0C, 2 周期): 量子纠缠
  - 用例: Bell 态, 相关性

**Demo**: 写 4 个小 QIS 程序分别用这 4 条指令

### 6:00 - 12:00 WOP 族 (4 条)
- **WCONV** (0x10, 4 周期): 干涉卷积
  - 用例: CNN 卷积层
- **WATT** (0x14, 8 周期): 复域自注意力
  - 用例: Transformer attention
- **WPOOL** (0x18, 3 周期): 频域池化
  - 用例: 池化层, 下采样
- **WNORM** (0x1C, 2 周期): L2 归一化
  - 用例: LayerNorm, RMSNorm

**Demo**: 写一个 1D CNN 完整 forward pass

### 12:00 - 16:00 MOP 族 (4 条)
- **MSP** (0x20, 5 周期): MoE 分片池
- **MRT** (0x24, 4 周期): MoE 路由
- **MAC** (0x28, 12 周期): 矩阵乘加
- **MMA** (0x2C, 16 周期): 矩阵-矩阵乘加

**Demo**: 实现 8-expert MoE 路由

### 16:00 - 19:00 TOP + SYS 族 (6 条)
- **TTC** (0x30, 6 周期): 时序隧穿控制
- **QTM** (0x34, 10 周期): 量子隧道矩阵
- **QTUNN** (0x38, 8 周期): 量子隧穿
- **BARRIER** (0xF0, 1 周期): 屏障同步
- **NOP** (0xF4, 1 周期): 空操作
- **HLT** (0xF8, 1 周期): 停机

### 19:00 - 22:00 总结表
- 速查表 (打印版)
- 性能提示: 指令延迟分布
- 下一集预告: 编译流水线

---

# 第 03 集: 5 阶段编译流水线

## 目标
展示 .qs 源文件如何变成 .qis2 二进制.

## 大纲 (20min)

### 0:00 - 2:00 概览
5 阶段:
1. **Parse** (.qs → AST)
2. **HIR** (AST → High-level IR)
3. **MIR** (HIR → Mid-level IR, 类型检查)
4. **LIR** (MIR → Low-level IR, 寄存器分配)
5. **Emit** (LIR → .qis2)

### 2:00 - 6:00 阶段 1-2: Parse + HIR
- 词法分析: 关键字, 标识符, 立即数
- 语法分析: 递归下降
- HIR 提升: 表达式 → SSA 形式

**Demo**: 调试 `qslc/src/ast.rs`, 单步跟踪 parse

### 6:00 - 10:00 阶段 3: MIR
- 类型推导: int/float/wave
- 死代码消除
- 常量折叠

**Demo**: 看 HIR → MIR 的转换

### 10:00 - 16:00 阶段 4: LIR (重点)
- 寄存器分配: 16 GPR 紧张, 需 spill
- PSI 寄存器特殊处理
- 指令选择: 模式匹配

**Demo**: 用 `qis_perf` 看不同 LIR 优化的效果

### 16:00 - 20:00 阶段 5: Emit
- 32-bit 编码 (op 6-bit + rd 4 + rs1 4 + rs2 4 + imm 14)
- 二进制格式: QIS2 magic + version + n_insts + data

**Demo**: 从汇编到二进制的全过程

### 20:00 总结 + 下一集

---

# 第 04 集: Wave Domain 编程模型

## 目标
理解"一切皆波"在 QIS 中的实际意义.

## 大纲 (16min)

### 0:00 - 3:00 复数回顾
- 复数 = a + bi
- 极坐标 = r·e^(iθ)
- 用 Python 演示: 复数 = 2D 向量 = 2D 旋转

### 3:00 - 8:00 Wave 类
```python
@dataclass(frozen=True)
class Wave:
    real: int
    imag: int
```

- 16 个 PSI 寄存器, 复数存储
- 内积/外积/张量积
- 模长/相位/频率/熵

### 8:00 - 13:00 WavePacket 统一表示
跨子系统:
- 文本 → 768 维 → 16 维 Wave
- 图像 → 4096 维 → 16 维 Wave
- 音频 → 1024 维 → 16 维 Wave

**Demo**: 跑 `weaving_8_subsystem.py`, 看内积矩阵

### 13:00 - 16:00 8 个核心算子
encode / decode / propagate / synchronize / fuse / entropy / uncompute / embed

---

# 第 05 集: 复数寄存器 PSI 实战

## 目标
学会在程序中使用 PSI 寄存器.

## 大纲 (18min)

### 0:00 - 3:00 PSI 寄存器 vs GPR
- GPR: 16 个 i32
- PSI: 16 个复数 (实部 i16 + 虚部 i16)

### 3:00 - 9:00 加载与存储
```qis
SET   psi[0] = (1.0, 0.0)  ; 加载基态
WAV   r0, psi[0]            ; r0 = |psi[0]|²
```

### 9:00 - 14:00 复数运算
- 模长: WNORM
- 旋转: QFT
- 卷积: WCONV (PSI vs PSI)

### 14:00 - 18:00 实战: 量子态模拟
模拟 Bell 态制备.

---

# 第 06 集: MoE 路由与 MRT 指令

## 目标
掌握 MoE 路由指令, 理解 8-expert 路由.

## 大纲 (15min)

### 0:00 - 3:00 MoE 背景
- Mixture of Experts: N 个 expert, router 选 K 个
- 8 expert 路由 = 3-bit 索引

### 3:00 - 8:00 MRT 指令
- 编码: `MRT rd, rs1, imm`
- 语义: `route = rs1 % 8; rd = (route << 8) | imm`

### 8:00 - 12:00 MSP 指令
- MoE 分片池
- 用例: 负载均衡

### 12:00 - 15:00 完整 MoE 程序
8 个 expert, top-2 路由.

---

# 第 07 集: BARRIER 同步与多 PCU

## 目标
理解 QIS 的多 PCU 同步模型.

## 大纲 (20min)

### 0:00 - 3:00 什么是 PCU
- PCU = Processing Compute Unit
- QIS 芯片: 1024 个 PCU
- 每个 PCU 独立执行, 通过 NoC 通信

### 3:00 - 8:00 同步问题
- 1000 个 PCU 各自跑, 如何知道大家都跑完?
- 屏障 (BARRIER) = 同步点

### 8:00 - 13:00 BARRIER 语义
- 等待所有 PCU 到达
- barrier_cnt++
- status = 0x10

### 13:00 - 18:00 实战: 矩阵分块
- 分 16 个 PCU, 各自算 1/16 矩阵
- BARRIER 同步
- 合并结果

### 18:00 - 20:00 性能分析
- 用 `qis_perf` 看 barrier 数量

---

# 第 08 集: 调试: qis_debugger 与 GDB 插件

## 目标
学会调试 QIS 程序.

## 大纲 (22min)

### 0:00 - 3:00 调试工具概览
- qis_debugger: 周期精确仿真
- qis_gdb: GDB 集成
- VCD 波形

### 3:00 - 9:00 qis_debugger 基础
```bash
python qis_debugger.py program.qis2 --step
python qis_debugger.py program.qis2 --vcd wave.vcd
```

**Demo**: 单步跟踪

### 9:00 - 15:00 qis_gdb
```bash
gdb -x qis_gdb.py program
(gdb) qis-info
(gdb) qis-reg
(gdb) qis-disasm
(gdb) qis-step
```

**Demo**: 调试一个有 bug 的程序

### 15:00 - 20:00 VCD 波形
- 打开 GTKWave
- 看 PC, GPR, PSI 变化

### 20:00 - 22:00 总结

---

# 第 09 集: 性能: qis_perf 分析器实战

## 目标
掌握 `qis_perf` 性能分析工具.

## 大纲 (25min)

### 0:00 - 3:00 为什么需要性能分析
- 跑分 vs 优化
- IPC, 停顿, 热点

### 3:00 - 9:00 qis_perf 基础
```bash
python -m qis_perf program.qis2
```

输出: Markdown / JSON 报告.

**Demo**: 跑一个真实 QIS 程序

### 9:00 - 15:00 解读报告
- IPC (Instructions Per Cycle)
- 指令族分布
- 热点
- 屏障统计

### 15:00 - 20:00 多基线对比
```bash
python -m qis_perf --baseline baseline.qis2 program.qis2
```

### 20:00 - 25:00 优化案例
- 真实 case: LLM 推理, 优化 23% IPC

---

# 第 10 集: 形式化验证: 18 条指令的 Coq 证明

## 目标
理解如何用 Coq 形式化验证 QIS 指令.

## 大纲 (20min)

### 0:00 - 3:00 什么是形式化验证
- 测试 vs 证明
- 数学 vs 工程

### 3:00 - 8:00 Coq 入门
- 归纳构造
- 依赖类型
- Tactics: intros, unfold, reflexivity

### 8:00 - 14:00 QIS_Formal.v
逐条读 18 条指令的 Coq 定义.

**Demo**: 在 CoqIDE 中加载文件

### 14:00 - 18:00 关键定理
- QWT_preserves_psi
- WNORM_magnitude
- PC_monotonic

### 18:00 - 20:00 Python 跨验证
- `qis_formal/reference.py`
- 18 条可执行性质

---

# 第 11 集: LLVM 后端: -march=rv64ixqiswave

## 目标
理解 LLVM 后端集成方式.

## 大纲 (18min)

### 0:00 - 3:00 RISC-V 自定义扩展
- TableGen 简介
- rv64i + Xxxx 模式

### 3:00 - 8:00 TableGen 指令定义
```td
def QWT : RVInstR<0b0001011, 0b010, "qwt", []>;
```

**Demo**: 看 `RISCVInstrInfoXqiswave.td`

### 8:00 - 13:00 子目标 hook
- `RISCVSubtarget::hasXqiswave()`
- 延迟表

### 13:00 - 18:00 Python 发射器
不构建完整 LLVM, 用 `qis_llvm_emitter` 演示.

---

# 第 12 集: GCC 后端与 peephole 优化

## 目标
理解 GCC 后端 + peephole 优化.

## 大纲 (16min)

### 0:00 - 3:00 GCC vs LLVM
- 机器描述 (.md) vs TableGen (.td)
- RTL vs MCInst

### 3:00 - 8:00 机器描述
```scheme
(define_insn "qis_qq" ... "qq\t%0, %1, %2, %3" ...)
```

### 8:00 - 12:00 Peephole 优化
mul+add → MAC.

**Demo**: `qis_gcc_emitter/peephole.py`

### 12:00 - 16:00 性能对比
LLVM vs GCC 后端的代码质量.

---

## 附录: 演示脚本索引

每个视频的演示脚本在 `demos/` 目录:

```
demos/
├── ep01_hello_qis/         [✓ 已完成]
├── ep02_18_instructions/   [✓ 已完成]
├── ep03_compile_pipeline/  [✓ 已完成]
├── ep04_wave_domain/       [✓ 已完成]
├── ep05_psi/               [✓ 已完成]
├── ep06_moe/               [✓ 已完成]
├── ep07_barrier/           [✓ 已完成]
├── ep08_debugging/         [✓ 已完成]
├── ep09_perf/              [✓ 已完成]
├── ep10_formal/            [✓ 已完成]
├── ep11_llvm/              [✓ 已完成]
└── ep12_gcc/               [✓ 已完成]
```

每个目录包含:
- `run.sh` — 一键运行
- `README.md` — 演示步骤说明
- `*.qs` — 示例 QIS 源码

## 录制状态

所有 12 集的大纲与演示脚本已就绪. 录制建议:
- 第 01-03 集: 适合作为发布首批 (基础概念)
- 第 04-07 集: 编程实战 (核心观众群)
- 第 08-09 集: 工具链展示 (开发者导向)
- 第 10-12 集: 高级主题 (研究者导向)
