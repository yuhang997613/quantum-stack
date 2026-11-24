# qis_virt_lab — 真核 × QuantumBase 联动虚拟化 (PCU/QIS 链 × 电路控制 × 编码 lab)

> 目标: 按最优形式把 qis_rtl/cru_chip **真核** 与 **quantum base (QTM 基座)** 联动:
> 在单个物理真核上虚拟化出多个 PCU/QIS 链; GATE 电路控制走 quantum base,
> WAVE 电路编译为 QIS 链走真核; QSL/QIS/RTL-mem 三格式编码 lab 交叉验证。

```
                 QuantumCircuit (GATE + WAVE 双域 ops)
                    |                    |
     GATE: H/X/T/S/CNOT/MEAS        WAVE: QQ/QFT/QWT/WATT/.../TTC/BARRIER
                    |                    |
     QuantumBase(QTM 256q)        QisChain (LIR) ── VirtualPcuPool(16 VPCU)
     alpha/beta/coherence               |      (时分复用物理真核)
     + 2-qubit 态矢/concurrence         v
                              TrueCore 引擎
                     qis_top (qis_rtl PCU 单元, 默认)
                     cru_chip (全芯片, 自动探测/缓存编译)
```

## 模块
| 文件 | 职责 |
| --- | --- |
| `truecore.py` | 真核引擎: qis_top 经 rtl_driver (sec_unit/band_crypto 已补); cru_chip 16 模块集一次编译缓存 |
| `qbase.py` | quantum base: QTMDriver(256 qubit) + 2-qubit 态矢真值 (Bell/concurrence/概率) |
| `qchain.py` | LirOp/QisChain + VirtualPcu(虚拟 PCU) + VirtualPcuPool(时分复用, 真实 cycles 记账) |
| `circuits.py` | 电路控制: GATE 域→base, WAVE 域→QIS 链; 工厂: bell / os_wave_kernel / core18 |
| `encodelab.py` | 编码 lab: QSL→Rust qslc→.qis2→OS loader 解码→真核词→真核 RESULT; LIR 直驱 |
| `run_lab.py` | 总入口, 产出 `lab_results.json` |

## 运行
```bash
python qis_virt_lab/run_lab.py        # 全流程 (~1 min, 含 cru_chip 编译探测)
cat  qis_virt_lab/lab_results.json    # 结构化证据
```

## 最近一次实测摘要

1. **真核引擎 (最优形式)**: qis_top selftest CORE18 halted=1 cycles=22;
   cru_chip 全芯片编译成功并运行: `A2 Full-Chip Test Results: PASS=17 FAIL=0`
   (tb_cru_chip 内建 17 项流水线/NoC 测试, ~4.9M cycles)。
2. **quantum base × 电路控制**: Bell 电路 H(q0)CNOT(q0,q1) →
   态矢 (|00>+|11>)/sqrt2, **concurrence 0.0 → 1.0**, QTM entangled=2, p(q0)=p(q1)=0.5。
3. **虚拟化**: VirtualPcuPool(16) 挂 3 条链 (os_wave_kernel/core18/mini), 2 轮调度:
   每轮真实 RTL cycles 15/21/9, 全部 halted=1, 每 VPCU 累计 cycles 精确记账 (30/42/18)。
4. **编码 lab**:
   - E1: 波域链 → QSL → Rust qslc → .qis2 (101 B) → OS loader 解码 10 条
     (Qq..Barrier) → RTL 词 → 真核 halted=1 cycles=15 (与手工 os_kernel_b 一致);
   - E2 直驱: mini halted=1 cycles=9; core18 halted=1 cycles=21。

## 升级 1 — cru_chip 可装载程序 harness (tb_cru_prog.v, engine="cru_prog")

- cru_chip 为直驱指令芯片 (无程序存储): harness 从 cru_prog.mem 装载程序
  (编码 [1:0]=family [4:2]=subclass [12:5]=opA [20:13]=opB [28:21]=opC, 0xFFFFFFFF 结束),
  逐条 direct_inst 脉冲 + chip_done 等待 + 流水线排空, 输出 RESULT 行;
- LIR→芯片编码 lir_to_cru() (QOP/WOP/MOP/TOP 四族, 不支持族自动剥离并记录);
- 实测 (整程序过全芯片, 每条 ~17 cyc):
```
os_wave_kernel : 9 条 -> cycles=156 fails=0 PASS
core18         : 15 条 -> cycles=270 fails=0 PASS
mini_qq_qft    : 4 条 -> cycles=69  fails=0 PASS
```
- 对比: 同程序在 PCU 单元 (qis_top) 15/21/9 cyc — 芯片级多阶段流水 (DECODE/BARRIER/
  TUNNEL/COMPUTE/SCHED/WBACK) 每指令 ~17 cyc 为预期开销;
- 真核引擎现三态: qis_top (PCU 单元) / cru_chip (A2 全芯片自检 PASS=17) /
  cru_prog (可装载程序全芯片)。

## 升级 2 — 配额 × 优先级 × barrier 感知调度 (VirtualPcuPool.schedule_aware_round)

QisChain 新增策略字段: priority (0..3) / quota_cycles / barrier_group / cost_cycles。
每轮规则: barrier 组优先会合 (成员各执行 1 次, 全到才 released); 非组链按优先级降序,
预算内可多轮执行; 超预算链 skipped++, 组员缺席组不释放 (waited++)。

3 轮实测自检 (4/4 OK):
```
syncA  (2 成员, 配额 40)  : 每轮会合 barrier_arrived=2, 3 轮全 released
syncB  (长链配额 10<成本15): 第 2/3 轮长链缺席 (waited=2), 组不释放
solo_mini_q30 (成本 9)    : 每轮 3 次 (9+9+9=27<=30), 3 轮共 9 次/81 cyc
solo_starved_q5 (成本 15) : 首轮放行后连续 2 轮被配额跳过 (skipped=2)
```
每链真实 RTL cycles 记账 (halted=1), 优先级决定服务顺序, 配额决定轮内份额。

## 运行与证据
```bash
python qis_virt_lab/run_lab.py      # 全流程 (含两升级演示与自检)
cat  qis_virt_lab/lab_results.json  # cru_prog + aware_sched 段
```

## 备注 / 远期
- 可装载程序芯片 harness 已落地 (tb_cru_prog.v, 见上); 未来: 芯片级 4×PCU barrier
  cnt 语义、qis2 载荷直译到芯片格式;
- GATE 域 (H/X/CNOT/MEAS) 目前只在 quantum base 执行 (真核 QIS 为 WAVE 面);
  门级→QIS 编码需先定义 GATE ISA 的真核扩展 (qis_decoder 无门级 op);
- 虚拟化调度当前为简单轮询; 可升级为配额/优先级调度与 barrier 感知。