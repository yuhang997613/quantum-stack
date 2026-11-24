# QIS 教学视频系列

> QIS (Quantum Instruction Set) 是首个将量子、波场、经典统一表示的指令集架构.
> 本系列共 12 集, 适合从硬件爱好者到 AI 工程师.

## 系列总览

| EP | 标题 | 时长 | 难度 | 视频 |
|----|------|------|------|------|
| EP01 | [什么是 QIS: 量子-波统一指令集](demos/ep01_*/) | 18 min | ⭐ | [B 站](#) · [YouTube](#) |
| EP02 | [18 条核心指令详解](demos/ep02_*/) | 22 min | ⭐ | [B 站](#) · [YouTube](#) |
| EP03 | [5 阶段编译流水线](demos/ep03_*/) | 20 min | ⭐⭐ | [B 站](#) · [YouTube](#) |
| EP04 | [Wave Domain 编程模型](demos/ep04_*/) | 16 min | ⭐⭐ | [B 站](#) · [YouTube](#) |
| EP05 | [复数寄存器 PSI 实战](demos/ep05_*/) | 18 min | ⭐⭐ | [B 站](#) · [YouTube](#) |
| EP06 | [MoE 路由与 MRT 指令](demos/ep06_*/) | 15 min | ⭐⭐ | [B 站](#) · [YouTube](#) |
| EP07 | [BARRIER 同步与多 PCU](demos/ep07_*/) | 20 min | ⭐⭐⭐ | [B 站](#) · [YouTube](#) |
| EP08 | [调试: qis_debugger 与 GDB 插件](demos/ep08_*/) | 22 min | ⭐⭐ | [B 站](#) · [YouTube](#) |
| EP09 | [性能: qis_perf 分析器实战](demos/ep09_*/) | 25 min | ⭐⭐⭐ | [B 站](#) · [YouTube](#) |
| EP10 | [形式化验证: 18 条指令的 Coq 证明](demos/ep10_*/) | 20 min | ⭐⭐⭐⭐ | [B 站](#) · [YouTube](#) |
| EP11 | [LLVM 后端: -march=rv64ixqiswave](demos/ep11_*/) | 18 min | ⭐⭐⭐ | [B 站](#) · [YouTube](#) |
| EP12 | [GCC 后端与 peephole 优化](demos/ep12_*/) | 16 min | ⭐⭐⭐ | [B 站](#) · [YouTube](#) |

## 推荐学习路径

### 🎓 入门 (EP01-03)
- 了解 QIS 设计动机
- 掌握 18 条核心指令
- 理解编译流水线

### 🔧 实战 (EP04-07)
- Wave Domain 编程
- PSI 寄存器使用
- MoE 路由实现
- 多 PCU 同步

### 🛠 工具链 (EP08-09)
- 调试器 + GDB
- 性能分析

### 🎓 高级 (EP10-12)
- 形式化验证
- LLVM/GCC 后端

## 资源

- [QIS-1 v1.0 规范](../qis_spec/QIS-1_v1.0_spec.md)
- [QIS 处理器 RTL](../qis_rtl/)
- [PyTorch Backend](../qis_pytorch_backend/)
- [LLVM 后端](../llvm_qis_backend/)
- [GCC 后端](../gcc_qis_backend/)
- [GitHub 仓库](https://github.com/weavesummer/WeaveSummer)

## 社区

- [B 站: WeaveSummer 官方](https://space.bilibili.com/weavesummer)
- [YouTube: WeaveSummer](https://youtube.com/@weavesummer)
- [GitHub Issues](https://github.com/weavesummer/WeaveSummer/issues)
- [知乎: WeaveSummer 专题](https://zhuanlan.zhihu.com/weavesummer)

## 许可证

本系列采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 协议.
