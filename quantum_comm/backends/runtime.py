"""runtime — RuntimeBackend: 容器微服务的可执行运行时后端。

kind="none"        → 纯内存(默认, 零依赖; 旧 QuantumContainer 行为)
kind="pcb"         → weave_summer_os kernel.process ProcessManager(PCB 状态机)
kind="subprocess"  → 真实子进程(Popen; 演示级命令)

诚实性: pcb 运行时是仓库 kernel 的软件 PCB(非 OS 线程); subprocess 才是真进程。
"""
from __future__ import annotations

import subprocess
import sys
from typing import Dict, List, Optional

import os


def _load_process_manager():
    """延迟加载 weave_summer_os kernel.process(避免硬依赖)。"""
    import importlib.util
    from pathlib import Path
    candidates = [
        Path(__file__).resolve().parent.parent.parent.parent / "weave_summer_os",
        Path(__file__).resolve().parent.parent.parent / "weave_summer_os",
    ]
    for d in candidates:
        if d.exists() and str(d) not in sys.path:
            sys.path.insert(0, str(d))
    try:
        from kernel.process import ProcessManager, ProcessState  # type: ignore
        return ProcessManager, ProcessState
    except Exception as e:
        raise ImportError("pcb runtime 需要 weave_summer_os/kernel/process.py") from e


class RuntimeBackend:
    """微服务运行时后端(none | pcb | subprocess)。"""

    def __init__(self, kind: str = "none", cmd_template: Optional[str] = None):
        self.kind = str(kind).lower()
        if self.kind not in ("none", "pcb", "subprocess"):
            raise ValueError(
                f"未知 runtime kind {kind!r}(支持: none | pcb | subprocess)")
        self.cmd_template = cmd_template
        self._pm = None
        self._process_state = None
        self._handles: Dict[str, object] = {}
        if self.kind == "pcb":
            pm_cls, ps_cls = _load_process_manager()
            self._pm = pm_cls()
            self._process_state = ps_cls

    # ------------------------------------------------------------------ 服务生命周期
    def start_service(self, name: str, cmd: Optional[str] = None) -> object:
        """启动一个微服务执行单元, 返回句柄(PCB 或 Popen)。"""
        if name in self._handles:
            raise ValueError(f"服务已启动: {name}")
        if self.kind == "none":
            handle = {"name": name, "state": "virtual"}
        elif self.kind == "pcb":
            pcb = self._pm.spawn(
                name=name, domain="user", priority=0,
                cmdline=cmd or f"{name} --service",
            )
            handle = pcb
        else:  # subprocess
            real_cmd = cmd or (self.cmd_template or "").format(name=name)
            if not real_cmd:
                real_cmd = sys.executable + ' -c "print(\'' + name + ' service\')"'
            proc = subprocess.Popen(
                real_cmd, shell=True,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            handle = proc
        self._handles[name] = handle
        return handle

    def stop_service(self, name: str) -> None:
        if name not in self._handles:
            raise ValueError(f"服务未启动: {name}")
        handle = self._handles.pop(name)
        if self.kind == "pcb":
            try:
                self._pm.kill(handle.pid)
            except Exception:
                self._pm.set_state(handle.pid, self._process_state.DEAD)
        elif self.kind == "subprocess":
            try:
                handle.terminate()
                handle.wait(timeout=5)
            except Exception:
                try:
                    handle.kill()
                except Exception:
                    pass

    def status(self, name: str) -> str:
        if name not in self._handles:
            return "stopped"
        handle = self._handles[name]
        if self.kind == "pcb":
            return str(handle.state.name)
        if self.kind == "subprocess":
            return "running" if handle.poll() is None else "exited"
        return "virtual"

    def set_state(self, name: str, state_name: str) -> None:
        """pcb 专用: 设置进程状态(READY/RUNNING/BLOCKED/DEAD)。"""
        if self.kind != "pcb":
            raise ValueError("set_state 仅 pcb runtime 支持")
        if name not in self._handles:
            raise ValueError(f"服务未启动: {name}")
        st = getattr(self._process_state, state_name.upper(), None)
        if st is None:
            raise ValueError(f"未知状态: {state_name}")
        self._pm.set_state(self._handles[name].pid, st)

    def list(self) -> List[Dict]:
        out = []
        for name, handle in self._handles.items():
            out.append({"name": name, "kind": self.kind, "status": self.status(name)})
        return out

    def stop_all(self) -> int:
        n = 0
        for name in list(self._handles):
            try:
                self.stop_service(name)
                n += 1
            except Exception:
                pass
        return n

    def __repr__(self) -> str:
        return f"RuntimeBackend(kind={self.kind!r}, services={len(self._handles)})"