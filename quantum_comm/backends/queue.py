"""queue — QueueBackend: 消息队列传输后端。

kind="memory" → collections.deque(默认, 零依赖, FIFO)
kind="redis"  → redis 列表(LPUSH/BRPOP), 生产连真 server(url), 测试可传 fakeredis server。
"""
from __future__ import annotations

import threading
from collections import deque
from typing import Optional

_QUEUE_IMPORT_ERROR = (
    "redis 队列需要 redis-py(pip install redis); 无 server 时测试可传 "
    "fakeredis.FakeStrictRedis()(pip install fakeredis)。"
)


class QueueBackend:
    """消息队列后端(memory | redis)。"""

    def __init__(self, kind: str = "memory", url: Optional[str] = None,
                 list_name: str = "qcomm", redis_client: Optional[object] = None):
        self.kind = str(kind).lower()
        if self.kind not in ("memory", "redis"):
            raise ValueError(f"未知 queue kind {kind!r}(支持: memory | redis)")
        self.url = url
        self.list_name = list_name
        self._memory: deque = deque()
        self._lock = threading.Lock()
        self._redis = None
        if self.kind == "redis":
            self._redis = self._connect(redis_client)

    def _connect(self, client: Optional[object]) -> object:
        if client is not None:
            return client          # 测试注入(fakeredis)或调用方注入
        try:
            import redis  # type: ignore
        except ImportError as e:
            raise ImportError(_QUEUE_IMPORT_ERROR) from e
        return redis.Redis.from_url(self.url or "redis://localhost:6379/0")

    # ------------------------------------------------------------------ 操作
    def push(self, payload: bytes) -> None:
        if not isinstance(payload, (bytes, bytearray)):
            raise TypeError("queue payload 必须为 bytes")
        if self.kind == "memory":
            with self._lock:
                self._memory.append(bytes(payload))
        else:
            self._redis.lpush(self.list_name, bytes(payload))

    def pop(self, timeout: float = 0.0) -> Optional[bytes]:
        """弹出队首; 空队列: memory 返回 None, redis 按 timeout 阻塞。"""
        if self.kind == "memory":
            with self._lock:
                return self._memory.popleft() if self._memory else None
        try:
            item = self._redis.brpop(self.list_name, timeout=timeout)
        except Exception:
            return None
        return item[1] if item else None

    def qsize(self) -> int:
        if self.kind == "memory":
            with self._lock:
                return len(self._memory)
        try:
            return int(self._redis.llen(self.list_name) or 0)
        except Exception:
            return 0

    def flush(self) -> None:
        if self.kind == "memory":
            with self._lock:
                self._memory.clear()
        else:
            try:
                self._redis.delete(self.list_name)
            except Exception:
                pass

    def close(self) -> None:
        self.flush()

    def __repr__(self) -> str:
        return f"QueueBackend(kind={self.kind!r}, list={self.list_name!r})"
