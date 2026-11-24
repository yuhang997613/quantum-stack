# EP11: LLVM 后端 -march=rv64ixqiswave

**时长**: 18 min  **难度**: ⭐⭐⭐  **目标**: 理解 QIS 的 LLVM 后端实现

## 大纲

1. **LLVM 后端架构** (4min)
   - RISC-V 后端的扩展机制
   - Subtarget 与 Feature bits
   - TableGen 指令定义

2. **`-march=rv64ixqiswave` 解析** (3min)
   - `rv64i` — 基础 RISC-V 64-bit
   - `xqiswave` — QIS 自定义扩展
   - 编译选项: `-menable-experimental-extensions`

3. **指令发射 (Instruction Emission)** (5min)
   - TableGen → C++ 调度器
   - `RISCVInstrInfoXqiswave.td` 定义
   - 寄存器类: `GPR` + `PSI`

4. **实战: 编译 C 到 QIS 汇编** (6min)
   - 写一个简单的 C 函数
   - 用 QIS 后端编译
   - 查看生成的 .s
   - 汇编 + 链接

## 演示命令

```bash
# 1. 查看后端结构
cd /d c:\Users\lenovo\WorkBuddy\Claw\brain\WeaveSummer
ls llvm_qis_backend/

# 目录:
# RISCV/
#   RISCVInstrInfoXqiswave.td      # TableGen 指令定义
#   RISCVSubtargetXqiswave.h       # 子目标 hook
# qis_llvm_emitter/
#   instr_emitter.py                # 指令发射器
#   reg_alloc.py                    # 寄存器分配
#   README.md                       # 文档

# 2. 编译示例 C 代码
cat > /tmp/dot_product.c << 'EOF'
int dot_product(int *a, int *b, int n) {
    int sum = 0;
    for (int i = 0; i < n; i++) {
        sum += a[i] * b[i];
    }
    return sum;
}
EOF

# (假设 LLVM 已编译)
clang --target=riscv64 \
      -march=rv64ixqiswave \
      -menable-experimental-extensions \
      -O2 -S /tmp/dot_product.c -o /tmp/dot_product.s

cat /tmp/dot_product.s
# 输出:
# dot_product:
#   addi sp, sp, -32
#   sw   ra, 28(sp)
#   ...
#   qwt  t0, a0          # ← QIS 指令出现!
#   qft  t1, t0
#   mac  a0, t1, a1
#   ...

# 3. 用 QIS 模拟器运行
python qis_llvm_emitter/instr_emitter.py /tmp/dot_product.s
# 输出: 汇编 + 二进制编码

# 4. 跑分对比
python qis_perf_demo.py /tmp/dot_product.qis2
```

## 后端目录结构

```
llvm_qis_backend/
├── README.md
├── RISCV/
│   ├── RISCVInstrInfoXqiswave.td     # 18 条 QIS 指令的 TableGen
│   ├── RISCVSubtargetXqiswave.h      # 子目标配置
│   └── RISCVRegisterInfoXqiswave.td  # 寄存器类定义
├── qis_llvm_emitter/
│   ├── instr_emitter.py               # 指令发射
│   ├── reg_alloc.py                   # 寄存器分配
│   └── peephole.py                    # peephole 优化
└── tests/
    ├── test_emit_qwt.py
    ├── test_emit_mac.py
    └── test_reg_alloc.py
```

## 关键 TableGen 片段

```tablegen
// RISCVInstrInfoXqiswave.td
let hasSideEffects = 0, mayLoad = 0, mayStore = 0 in
def QWT : RISCVInst<(outs GPR:$rd), (ins GPR:$rs1),
                     "qwt", "$rd, $rs1">,
          Sched<[WriteQWT]> {
  let rs2 = 0;
  let imm = 0;
}

def MAC : RISCVInst<(outs GPR:$rd), (ins GPR:$rs1, GPR:$rs2),
                     "mac", "$rd, $rs1, $rs2">,
          Sched<[WriteMAC]>;
```

## 关键观察

- TableGen 是声明式, 真正的发射逻辑在 C++ `RISCVInstrInfo`
- 寄存器类只需 32 个 GPR + 16 个 PSI, 比 AVX-512 简单
- Peephole 优化: `MUL + ADD → MAC` (在 `peephole.py`)
- 完整编译需要 LLVM 13+ 主干代码, 目前是骨架实现
