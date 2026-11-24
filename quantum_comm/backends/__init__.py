"""quantum_comm.backends — 工程后端层(可插拔基础设施)

  storage.py   StorageBackend: memory | sqlite(真落盘) → QuantumSQL
  queue.py     QueueBackend:   memory | redis(fakeredis/真 server) → 消息队列
  runtime.py   RuntimeBackend: none | pcb | subprocess → 容器微服务运行时

设计契约: docs/QUANTUM_COMM_BACKENDS_DESIGN.md
"""
from .storage import StorageBackend
from .queue import QueueBackend
from .runtime import RuntimeBackend

__all__ = ["StorageBackend", "QueueBackend", "RuntimeBackend"]
__version__ = "0.1.0"
