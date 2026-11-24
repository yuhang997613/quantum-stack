# EP10: 形式化验证 - 18 条指令的 Coq 证明

**时长**: 20 min  **难度**: ⭐⭐⭐⭐  **目标**: 理解 QIS 指令集的形式化语义

## 大纲

1. **为什么需要形式化** (3min)
   - 单元测试: 1000 个 case 也只能覆盖有限
   - 形式化: 覆盖所有输入空间
   - RISC-V 标准化要求: Coq 或 Isabelle 规范

2. **QIS_Formal.v 概览** (5min)
   - 类型: `Wave`, `RegisterFile`
   - 18 条指令的 Coq 语义
   - 16 条核心性质

3. **关键定理** (6min)
   - `QWT_preserves_psi` — QWT 不修改 PSI
   - `QENT_involutive` — QENT 对合性 (XOR 自反)
   - `BARRIER_terminates` — 屏障有限步终止
   - `PC_monotonic` — PC 单调

4. **Python reference 与 Coq 的关系** (4min)
   - `qis_formal/reference.py` 是可执行版本
   - 33 条性质, 100% 通过
   - 跨验证: 27 个 .qis2 文件, 92.16% 状态匹配

5. **实战: 验证 WNORM 模长不增** (2min)
   - 看 `prop_wnorm_magnitude_decreases`
   - 看 Coq 中 `WNORM_magnitude` 的 admit 标记
   - 解释整数除法的上界

## 演示命令

```bash
# 1. 运行所有 Python 性质
cd /d c:\Users\lenovo\WorkBuddy\Claw\brain\WeaveSummer
python -m qis_formal.reference

# 输出: 33/33 通过 (100.0%)

# 2. 运行跨验证
python tests_qis_formal/test_cross_validation.py

# 输出: 235/255 WB 状态匹配 (92.16%)

# 3. 查看 Coq 规范
code qis_formal/QIS_Formal.v

# 4. 查看 Isabelle 规范
code qis_formal/QIS_Formal.thy

# 5. (如安装) 编译 Coq
coqc qis_formal/QIS_Formal.v
```

## 关键定理

### 基础语义

```coq
(** QWT 不修改 PSI 寄存器 *)
Theorem QWT_preserves_psi : forall rf rd rs1,
  psi (QWT_semantics rf rd rs1) = psi rf.
Proof. intros. unfold QWT_semantics. reflexivity. Qed.

(** QWT 增加 PC *)
Theorem QWT_increments_pc : forall rf rd rs1,
  pc (QWT_semantics rf rd rs1) = (pc rf) + 1.
Proof. intros. unfold QWT_semantics. reflexivity. Qed.
```

### 高级性质

```coq
(** NOP 幂等: 连续 N 次 NOP = 1 次 NOP + (N-1) PC 推进 *)
Theorem NOP_idempotent : forall rf n,
  pc (iter n NOP_semantics rf) = (pc rf) + n.
Proof.
  intros rf n. induction n; simpl.
  - reflexivity.
  - rewrite IHn. unfold NOP_semantics. lia.
Qed.

(** QENT 满足交换律 *)
Theorem QENT_commutative : forall rf rd rs1 rs2,
  gpr (QENT_semantics rf rd rs1 rs2)
  = gpr (QENT_semantics rf rd rs2 rs1).
Proof.
  intros. unfold QENT_semantics.
  rewrite Z.lxor_comm. reflexivity.
Qed.

(** QENT 是对合的: XOR 性质 *)
Theorem QENT_involutive : forall x y,
  Z.lxor (Z.lxor x y) y = x.
Proof.
  intros. apply Z.lxor_assoc. rewrite Z.lxor_nilpotent. reflexivity.
Qed.
```

## Python 与 Coq 对应

| Python 函数 | Coq 定理 | 状态 |
|---|---|---|
| `prop_qwt_preserves_psi` | `QWT_preserves_psi` | ✓ 已证 |
| `prop_qwt_increments_pc` | `QWT_increments_pc` | ✓ 已证 |
| `prop_wnorm_magnitude_decreases` | `WNORM_magnitude` | △ Admitted (需 Coq Znumtheory) |
| `prop_barrier_terminates` | `BARRIER_terminates` | △ Admitted (需 Coq WF 归纳) |
| `prop_nop_idempotent` | `NOP_idempotent` | ✓ 已证 |
| `prop_qent_commutative` | `QENT_commutative` | ✓ 已证 |
| `prop_qent_involutive` | `QENT_involutive` | ✓ 已证 |
| `prop_pc_monotonic` | `PC_monotonic` | △ Admitted (case 分析) |

## 关键观察

- 简单指令 (QWT, QENT, NOP) 形式化容易
- WNORM 涉及整数除法 + 平方根, 需要 Coq 高级库
- BARRIER 涉及多 PCU 状态, 形式化复杂度高
- Python reference 是 Coq 的"快速原型", 先跑通再形式化
