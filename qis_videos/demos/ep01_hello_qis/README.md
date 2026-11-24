# 第 01 集: 什么是 QIS — 演示脚本

## 演示 1: 跑分对比 (5min)

### 命令
```bash
# 跑分传统 CPU (QIS 模拟)
python qis_perf_demo.py

# 看输出
cat outputs/perf_report.md
```

### 讲解要点
- 传统 CPU: IPC ~0.5-1.0
- QIS 模拟: IPC 可达 2-3 (因为没有缓存未命中)
- 注意: QIS 是真硬件时, IPC > 4.0

## 演示 2: Hello QIS (5min)

### 文件
```qis
; demos/ep01_hello_qis/hello.qs
;
; 第一个 QIS 程序: 计算 6 * 7 = 42
;

.section .text
.global _start

_start:
    LOAD   r0, =6          ; r0 = 6
    LOAD   r1, =7          ; r1 = 7
    QQ     r2, r0, r1, 0x01 ; r2 = 6 * 7 = 42
    PRINT  r2              ; 打印 42
    HLT
```

### 命令
```bash
# 编译
python qsl_compiler.py demos/ep01_hello_qis/hello.qs -o hello.qis2

# 仿真
python qis_debugger.py hello.qis2

# 输出
42
```

### 讲解要点
- LOAD 是伪指令, 展开为多个 ADD
- QQ 是核心指令
- HLT 终止

## 演示 3: VCD 波形 (3min)

### 命令
```bash
python qis_debugger.py hello.qis2 --vcd hello.vcd
# 提示用户用 GTKWave 打开
```

### 讲解要点
- PC: 0 → 1 → 2 → 3
- r2: 0 → 0 → 42 → 42

---

## 视频录制注意事项

1. **速度**: 每个 demo 不要超过 2 分钟, 加快节奏
2. **错误处理**: 故意展示一个 bug, 再用 qis_gdb 调试
3. **互动**: "现在你能猜到下一条 PC 吗?" 停顿 3 秒
4. **强调重点**: 关键术语配 PPT 动画 (5-10 秒)

---

## 字幕脚本 (节选)

> "QIS 不只是另一个 RISC-V 扩展. 它是首个将量子、波场、经典统一表示的
> 指令集架构. 想象一下, 你的 LLM 推理不再需要 GPU ——
> 一颗 QIS 芯片就够了. 听起来疯狂? 让我们看看数据."
