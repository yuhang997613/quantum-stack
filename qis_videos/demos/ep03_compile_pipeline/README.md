# 第 03 集: 编译流水线 — 演示脚本

## 演示 1: AST 解析 (4min)

### 文件
```qis
; demos/ep03_compile_pipeline/matmul.qs
LOAD  r0, =0x10
LOAD  r1, =0x20
QQ    r2, r0, r1, 0x01
MAC   r3, r2, r0
PRINT r3
HLT
```

### 命令
```bash
python qslc/src/main.rs matmul.qs --emit-ast > matmul.ast.json
cat matmul.ast.json | python -m json.tool
```

### 讲解
- AST 节点: Load, QQ, MAC, Print, Hlt
- JSON 输出, 人类可读

## 演示 2: HIR/MIR/LIR (8min)

### 命令
```bash
python qslc/src/main.rs matmul.qs --emit-hir
python qslc/src/main.rs matmul.qs --emit-mir
python qslc/src/main.rs matmul.qs --emit-lir
```

### 讲解
- HIR: 高级表达式
- MIR: 类型 + 死代码消除
- LIR: 寄存器分配

## 演示 3: 最终发射 (3min)

### 命令
```bash
python qslc/src/main.rs matmul.qs -o matmul.qis2
xxd matmul.qis2 | head -20
python qis_debugger.py matmul.qis2
```

### 讲解
- 二进制: QIS2 magic + 6 条指令
- 每条 32-bit

## 演示 4: 优化对比 (3min)

### 命令
```bash
# 不优化
python qslc/src/main.rs matmul.qs -O0 -o matmul_O0.qis2

# 优化
python qslc/src/main.rs matmul.qs -O2 -o matmul_O2.qis2

# 比较
diff <(xxd matmul_O0.qis2) <(xxd matmul_O2.qis2)
```

### 讲解
- O0: 直接翻译
- O2: 常量折叠 + 死代码消除
