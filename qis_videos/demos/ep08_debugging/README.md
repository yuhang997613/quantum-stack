# EP08: 调试 - qis_debugger 与 GDB 插件

**时长**: 22 min  **难度**: ⭐⭐  **目标**: 学会用 qis_debugger 和 qis_gdb 调试 QIS 程序

## 大纲

1. **qis_debugger 命令行** (5min)
   - 加载 .qis2: `python qis_debugger.py prog.qis2`
   - 单步模式: `--step`
   - 寄存器查看
   - VCD 波形: `--vcd out.vcd`

2. **断点 / 监视点** (4min)
   - 在指定 PC 设置断点
   - 监视 GPR 变化
   - 条件断点 (watchpoint)

3. **qis_gdb.py 插件** (6min)
   - `qis-regs` — 查看所有寄存器
   - `qis-disasm <addr>` — 反汇编
   - `qis-step` — 单步
   - `qis-info psi` — 查看 PSI 波场
   - `qis-wave` — 波形显示

4. **实战: 调试 18 条指令 demo** (7min)
   - 用 qis_debugger 单步执行
   - 在 MAC 指令前设置断点
   - 检查 ACC 累加器
   - 用 VCD 查看波形

## 演示命令

```bash
# 1. 命令行调试
cd /d c:\Users\lenovo\WorkBuddy\Claw\brain\WeaveSummer
python qis_debugger.py demos/ep02_18_instructions/qop_demo.qis2 --step

# 输出:
# Step 1: QWT  r1, r0, r2  (QOP)
#   r1 = 0x1234A1E8  PC=0x0001
# Step 2: QFT  r1, r0
#   r1 = 0x12344321  PC=0x0002
# ...

# 2. 生成 VCD 波形
python qis_debugger.py demos/ep02_18_instructions/qop_demo.qis2 --vcd out.vcd

# 3. 用 GTKWave 查看
"C:\Program Files\gtkwave\gtkwave.exe" out.vcd

# 4. GDB 插件模式
gdb -x qis_gdb.py
(gdb) qis-regs
(gdb) qis-disasm 0
(gdb) qis-step
(gdb) qis-info psi
```

## qis_gdb 命令速查

| 命令 | 作用 |
|---|---|
| `qis-regs` | 列出所有 GPR + PSI + 特殊寄存器 |
| `qis-disasm <pc>` | 反汇编 PC 处指令 |
| `qis-disasm-range <start> <end>` | 反汇编范围 |
| `qis-step` / `qis-s` | 单步执行一条指令 |
| `qis-continue` / `qis-c` | 连续执行到断点 |
| `qis-break <pc>` | 设置 PC 断点 |
| `qis-watch <reg> <val>` | 监视寄存器值 |
| `qis-info psi [idx]` | 查看 PSI[idx] 复数 |
| `qis-info barrier` | 查看 barrier_cnt |
| `qis-info entropy` | 查看 3 路熵 |
| `qis-wave` | ASCII 波形显示 |
| `qis-trace` | 显示指令流追踪 |
| `qis-reset` | 重置模拟器状态 |
| `qis-load <file.qis2>` | 加载新程序 |
| `qis-vcd <file>` | 输出 VCD 文件 |

## 实战案例

```python
# debug_demo.py
from qis_debugger import QISDebugger

dbg = QISDebugger("demos/ep02_18_instructions/qop_demo.qis2")
dbg.set_breakpoint(0)  # 在 PC=0 设断点
dbg.run()              # 执行到断点

# 查看状态
print(dbg.state.regs.dump())
print(dbg.state.regs.dump_psi())

# 单步 5 次
for _ in range(5):
    dbg.step()
    print(f"PC={dbg.state.regs.pc:#x}  ACC={dbg.state.regs.acc:#x}")
```

## 关键观察

- 单步模式下, 每条指令的副作用完全可观察
- VCD 波形可用于 RTL 跨验证
- GDB 插件模式适合集成到现有工具链
