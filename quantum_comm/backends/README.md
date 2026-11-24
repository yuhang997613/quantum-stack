# quantum_comm 工程后端层(SQL 持久化 / Redis 队列 / Container 运行时)

> 设计契约: docs/QUANTUM_COMM_BACKENDS_DESIGN.md

## 背景
审查发现旧模块声称"持久化 QuantumSQL / Docker-K8s / 队列传输"但无实现。
本层在 quantum_comm(正式量子域)上加可插拔工程后端, 让量子语义可接真实基础设施。

## 组件

| 后端 | 文件 | 能力 | 默认 |
|---|---|---|---|
| StorageBackend | backends/storage.py | memory / **sqlite 真落盘**(表/行/振幅/事务日志, 同路径重开完整重载) | memory(零依赖) |
| QueueBackend | backends/queue.py | memory / **redis 列表队列**(LPUSH/BRPOP; 生产接真 server, 测试用 fakeredis) | memory |
| RuntimeBackend | backends/runtime.py | none / **pcb**(weave_summer_os kernel PCB 状态机) / **subprocess**(真进程) | none |

接入点(非破坏, 向后兼容):
- `QuantumSQL(db_name, storage=StorageBackend(kind="sqlite", path=...))` — 全 SQL 操作落盘
- `QuantumContainer(..., runtime=RuntimeBackend(kind="pcb"))` — 微服务同步映射执行单元; `runtime_status()/stop_runtime()`
- `QueueBackend` 可承载 QuantumDataProtocol 帧(端到端测试验证 CRC 往返)

## 验证
```bash
python -X utf8 quantum_comm/tests/test_backends.py   # 40 断言
python -X utf8 quantum_comm/examples/demo_backends.py
```
GBK/UTF-8 双模式 exit 0; 已纳入 scripts/verify_remediation.py(总验收 ALL OK 11 项)。

## 诚实声明
- redis 无本地 server 时测试走 fakeredis(纯 python, redis-py 协议兼容); 生产配置 url 即接真 redis。
- pcb 运行时是仓库 kernel 的软件 PCB; subprocess 才是真 OS 进程(Windows 演示级)。
- 不声称 Docker/K8s 集成; "container 工程化" = 进程运行时后端。