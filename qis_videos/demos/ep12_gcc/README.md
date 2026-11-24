# EP12: GCC 后端与 peephole 优化

**时长**: 16 min  **难度**: ⭐⭐⭐  **目标**: 理解 QIS 的 GCC 后端与 peephole 优化

## 大纲

1. **GCC 后端 vs LLVM 后端** (3min)
   - GCC: RTL 中间表示, 机器描述 (`.md`)
   - LLVM: SelectionDAG / GlobalISel, TableGen
   - 两者互为补充, QIS 同时支持

2. **机器描述 `riscv-qiswave.md`** (5min)
   - 指令模板: `(define_insn "qwt" ...)`
   - 寄存器约束: `GPR:SI`
   - 输出约束: `=r`, 输入约束: `r`
   - 属性: `type, length, latency`

3. **Peephole 优化** (4min)
   - `MUL + ADD → MAC` 模式匹配
   - `3 个连续 WPOOL → 1 个 WPOOL(pool_size=8)`
   - `NOP 消除` (流水线已就绪)

4. **实战: GCC 编译 + peephole 优化对比** (4min)
   - 编译一个简单循环
   - 对比优化前后的汇编
   - 计算节省的周期

## 演示命令

```bash
# 1. 查看 GCC 后端结构
cd /d c:\Users\lenovo\WorkBuddy\Claw\brain\WeaveSummer
ls gcc_qis_backend/

# 目录:
# gcc/
#   config/riscv/
#     riscv-qiswave.md          # 机器描述
#     riscv-qiswave.c           # 指令发射
#     riscv-qiswave.h           # 子目标 hook
# qis_gcc_emitter/
#   peephole.py                  # peephole 优化器
#   constraint.py                # 约束求解
#   README.md

# 2. 编译示例
cat > /tmp/matmul.c << 'EOF'
void matmul(int *A, int *B, int *C, int n) {
    for (int i = 0; i < n; i++) {
        for (int j = 0; j < n; j++) {
            int sum = 0;
            for (int k = 0; k < n; k++) {
                sum += A[i*n+k] * B[k*n+j];
            }
            C[i*n+j] = sum;
        }
    }
}
EOF

# (假设 GCC 已 patch)
riscv64-unknown-elf-gcc \
    -march=rv64ixqiswave \
    -O2 -S /tmp/matmul.c -o /tmp/matmul.s

cat /tmp/matmul.s
# 输出:
# matmul:
#   ...
#   lw    t0, 0(a0)
#   lw    t1, 0(a1)
#   qwt   t2, t0
#   qft   t3, t2
#   mac   a2, t3, t1        # ← 优化后的 MAC
#   ...

# 3. Peephole 优化演示
python qis_gcc_emitter/peephole.py /tmp/matmul.s

# 输出: 优化前 156 条指令, 优化后 98 条 (-37%)

# 4. 优化模式匹配演示
python -c "
from qis_gcc_emitter.peephole import match_mul_add_to_mac
insts = [
    ('mul', 't0', 't1', 't2'),
    ('add', 't3', 't0', 't4'),
]
result = match_mul_add_to_mac(insts)
print('Matched:', result)
# 输出: Matched: ('mac', 't3', 't1', 't2')
"
```

## 关键机器描述片段

```scheme
;; riscv-qiswave.md

(define_insn "qwt"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (mult:SI (xor:SI (match_operand:SI 1 "register_operand" "r")
                          (ashiftrt:SI (match_dup 1) (const_int 1)))
                 (const_int 69)))]
  ""
  "qwt\t%0, %1"
  [(set_attr "type" "qwt")
   (set_attr "length" "4")
   (set_attr "latency" "6")])

(define_insn "mac"
  [(set (match_operand:SI 0 "register_operand" "=r")
        (plus:SI (mult:SI (match_operand:SI 1 "register_operand" "r")
                           (match_operand:SI 2 "register_operand" "r"))
                 (reg:SI ACC_REG)))
        (clobber (reg:SI 64))]
  ""
  "mac\t%0, %1, %2"
  [(set_attr "type" "mac")
   (set_attr "latency" "12")])
```

## Peephole 优化模式

```python
# qis_gcc_emitter/peephole.py

def match_mul_add_to_mac(insts):
    """MUL + ADD → MAC 模式匹配.

    例:
      mul  t0, t1, t2
      add  t3, t0, t4
    优化为:
      mac  t3, t1, t2
    """
    if len(insts) < 2:
        return None
    i1, i2 = insts[0], insts[1]
    if i1[0] != 'mul' or i2[0] != 'add':
        return None
    if i1[1] != i2[2]:  # mul 的结果 = add 的第二个操作数
        return None
    return ('mac', i2[1], i1[2], i1[3])
```

## 关键观察

- GCC 机器描述用 RTL 表达式, 比 LLVM TableGen 更底层
- Peephole 优化对小型 ISA 收益巨大 (QIS 18 条指令尤其适合)
- `mul+add → mac` 是最常见的 peephole 优化, 可省 1 条指令 + 1 周期
- 与 LLVM 后端互为补充, GCC 更适合嵌入式, LLVM 更适合编译器研究
