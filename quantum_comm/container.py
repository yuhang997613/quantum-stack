"""quantum_comm.container — QuantumContainer (formal quantum domain)

Model: a container is a collection of micro-services, each owning an integer
number of qubits.  The container's global quantum state is the TRUE tensor
product of every service register (dimension exactly 2 ** total_qubits — never
truncated).  Each new service is appended as a fresh |0...0> register via
kron(old_state, |0>^k), which preserves any pre-existing entanglement.

Entanglement: _entangle_services(a, b) applies H on a's first qubit followed by
a CNOT a->b across the global state (real unitary evolution on quantum_base),
yielding a true Bell pair shared by the two services; the pair is recorded in
entanglement_network.

Observables (real, from quantum_base linear algebra):
    entanglement_entropy  von Neumann entropy of the reduced state over one
                          representative qubit per Bell pair (each independent
                          Bell pair contributes exactly ln 2).
    quantum_state_norm    ||psi|| == 1.

Snapshots: take_snapshot stores a DEEP COPY of the StateVector plus service /
entanglement layout; restore_snapshot truly restores the global state.

Bridge compatibility: container_id / image / metadata / microservices /
entanglement_network / snapshots attributes; add_microservice(name,
dependencies), take_snapshot(tag), restore_snapshot(id), get_quantum_info().
n_qubits is the qubit budget granted to each NEW micro-service (default 1);
the bridge may assign it before adding services.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np

from quantum_base import StateVector

from quantum_comm._helpers import (
    state_digest,
)

__all__ = ["QuantumContainer"]

_MAX_TOTAL_QUBITS = 24    # guard against memory blow-up (2^24 complex ~ 256MB)


class QuantumContainer:
    """A software container whose services form one real multi-qubit state."""

    def __init__(self, container_id: str, image: str = "quantum:latest",
                 n_qubits: int = 1, runtime: Optional[object] = None):
        self.container_id = container_id
        self.image = image
        self.metadata: Dict[str, Any] = {}
        # qubits granted to each new micro-service (bridge may override)
        self.n_qubits = int(n_qubits)
        if self.n_qubits < 1:
            raise ValueError("n_qubits must be >= 1")
        self.microservices: Dict[str, Dict[str, Any]] = {}
        self.entanglement_network: List = []     # [(s1, s2, measure), ...]
        self.snapshots: List[Dict] = []          # [{snapshot_id, tag, ...}]
        self.state: Optional[StateVector] = None # global state (None if empty)
        self._service_order: List[str] = []
        # 工程后端: 可选运行时(none|pcb|subprocess → 微服务映射真实执行单元)
        self.runtime = runtime
        self._runtime_handles: Dict[str, object] = {}

    # ------------------------------------------------------------------ 服务
    def add_microservice(self, service_name: str,
                         dependencies: Optional[List[str]] = None,
                         service_qubits: Optional[int] = None,
                         service_state: Optional[StateVector] = None) -> str:
        """Add a micro-service as a |0...0> register of service_qubits qubits
        (defaults to self.n_qubits), then entangle with existing dependencies.

        service_state: optional prepared StateVector (same size).  Allowed only
        while the container is still fully separable (no entanglements yet),
        since embedding an arbitrary local state afterwards would erase it.
        """
        if service_name in self.microservices:
            raise ValueError(f"微服务已存在: {service_name}")
        deps = list(dependencies or [])
        k = self.n_qubits if service_qubits is None else int(service_qubits)
        if k < 1:
            raise ValueError("service_qubits must be >= 1")
        if service_state is not None:
            if service_state.n_qubits != k:
                raise ValueError("service_state qubit count mismatch")
            if self.state is not None and len(self.entanglement_network) > 0:
                raise ValueError(
                    "cannot embed a prepared service into an entangled "
                    "container; only the default |0...0> preparation is allowed")
        total = (self.state.n_qubits if self.state is not None else 0) + k
        if total > _MAX_TOTAL_QUBITS:
            raise RuntimeError(
                f"refusing {total} total qubits (> {_MAX_TOTAL_QUBITS}); "
                "state dimension would be 2^total")

        # append the new register |0...0> to the global state
        if self.state is None:
            self.state = StateVector(k)
        else:
            new_reg = np.zeros((2,) * k, dtype=complex)
            new_reg[(0,) * k] = 1.0
            old_flat = self.state.amplitudes.ravel()
            new_flat = new_reg.ravel()
            combined = np.kron(old_flat, new_flat).reshape((2,) * (total))
            self.state = StateVector(total, amplitudes=combined)

        old_n = total - k
        qubits = list(range(old_n, total))
        record = {
            "name": service_name,
            "qubits": qubits,
            "n_qubits": k,
            "dependencies": deps,
            "state": service_state,
        }
        self.microservices[service_name] = record
        self._service_order.append(service_name)

        # optional prepared local state (only in the separable case)
        if service_state is not None:
            self._set_service_local_state(service_name, service_state)

        for dep in deps:
            if dep in self.microservices:
                self._entangle_services(service_name, dep)

        # 工程后端: 若提供 runtime, 为微服务启动真实执行单元(pcb/subprocess)
        if self.runtime is not None:
            try:
                handle = self.runtime.start_service(service_name)
                self._runtime_handles[service_name] = handle
            except Exception as e:  # 运行时失败不阻断量子容器(诚实记录)
                self.metadata.setdefault("runtime_errors", []).append(
                    {"service": service_name, "error": str(e)})
        return service_name

    # ------------------------------------------------------------------ 运行时
    def runtime_status(self) -> Dict[str, str]:
        """各微服务的运行时状态(仅当配置了 runtime 后端)。"""
        out: Dict[str, str] = {}
        for name in self._service_order:
            if self.runtime is not None and name in self._runtime_handles:
                out[name] = self.runtime.status(name)
            else:
                out[name] = "virtual"
        return out

    def stop_runtime(self) -> int:
        """停止全部运行时执行单元; 返回停止数(量子态不受影响)。"""
        if self.runtime is None:
            return 0
        n = self.runtime.stop_all()
        self._runtime_handles.clear()
        return n

    def _set_service_local_state(self, service_name: str,
                                 prepared: StateVector) -> None:
        """Embed a prepared pure state on a service whose qubits are still
        separable from the rest (a global unitary from |0> can reach it)."""
        # Rebuild the global state as the product over service registers in
        # order (valid because no entanglement exists at this point).
        n = self.state.n_qubits
        import functools
        factors = []
        for name in self._service_order:
            rec = self.microservices[name]
            if name == service_name:
                factors.append(prepared.amplitudes.ravel())
            else:
                f = np.zeros((2,) * rec["n_qubits"], dtype=complex)
                f[(0,) * rec["n_qubits"]] = 1.0
                factors.append(f.ravel())
        flat = functools.reduce(np.kron, factors)
        self.state = StateVector(n, amplitudes=flat.reshape((2,) * n))
        record["state"] = prepared.copy()

    # ------------------------------------------------------------------ 纠缠
    def _entangle_services(self, s1: str, s2: str) -> None:
        """Generate a real Bell pair across s1's first qubit and s2's first
        qubit (H + CNOT applied to the global state)."""
        if s1 not in self.microservices or s2 not in self.microservices:
            raise ValueError("both services must exist to entangle")
        if s1 == s2:
            raise ValueError("cannot entangle a service with itself")
        q1 = self.microservices[s1]["qubits"][0]
        q2 = self.microservices[s2]["qubits"][0]
        sv = self.state
        sv.h(q1)
        sv.cnot(q1, q2)
        # record pair with a real measure: entropy of the reduced state on q1
        measure = self._qubit_entropy(q1)
        pair = (s1, s2, float(measure))
        if pair not in self.entanglement_network:
            self.entanglement_network.append(pair)

    def _qubit_entropy(self, q: int) -> float:
        return self._reduced_entropy([q])

    def _reduced_entropy(self, keep_qubits) -> float:
        from quantum_comm._helpers import reduced_von_neumann_entropy
        return reduced_von_neumann_entropy(self.state.amplitudes, list(keep_qubits))

    def service_entropy(self, service_name: str) -> float:
        """von Neumann entropy of a single service vs the rest of the
        container."""
        if service_name not in self.microservices:
            raise ValueError(f"微服务不存在: {service_name}")
        return self._reduced_entropy(self.microservices[service_name]["qubits"])

    # ------------------------------------------------------------------ 快照
    def take_snapshot(self, tag: str = "") -> str:
        """Deep-copy the global state and layout into an immutable snapshot."""
        snapshot_id = f"snap_{len(self.snapshots)}"
        snapshot = {
            "snapshot_id": snapshot_id,
            "tag": tag,
            "timestamp": datetime.now().isoformat(),
            "state": self.state.copy() if self.state is not None else None,
            "state_hash": (state_digest(self.state.amplitudes)
                           if self.state is not None else "empty"),
            "microservices": {
                name: {
                    "name": name,
                    "qubits": list(rec["qubits"]),
                    "n_qubits": rec["n_qubits"],
                    "dependencies": list(rec["dependencies"]),
                }
                for name, rec in self.microservices.items()
            },
            "entanglement_network": list(self.entanglement_network),
            "service_order": list(self._service_order),
        }
        self.snapshots.append(snapshot)
        return snapshot_id

    def restore_snapshot(self, snapshot_id: str) -> Dict:
        """Truly restore the global quantum state captured in the snapshot."""
        for snap in self.snapshots:
            if snap.get("snapshot_id") == snapshot_id:
                if snap["state"] is None:
                    self.state = None
                else:
                    self.state = snap["state"].copy()
                self._service_order = list(snap.get("service_order", []))
                self.microservices = {}
                for name, info in snap.get("microservices", {}).items():
                    self.microservices[name] = {
                        "name": name,
                        "qubits": list(info["qubits"]),
                        "n_qubits": info["n_qubits"],
                        "dependencies": list(info.get("dependencies", [])),
                        "state": None,
                    }
                self.entanglement_network = list(snap.get("entanglement_network", []))
                return snap
        raise ValueError(f"快照不存在: {snapshot_id}")

    # ------------------------------------------------------------------ 信息
    def get_quantum_info(self) -> Dict:
        """Container quantum observables (real von Neumann entropy etc.)."""
        n_micro = len(self.microservices)
        n_ent = len(self.entanglement_network)
        if self.state is None:
            return {
                "container_id": self.container_id,
                "n_microservices": n_micro,
                "n_entanglements": n_ent,
                "entanglement_entropy": 0.0,
                "quantum_state_norm": 1.0,
                "n_snapshots": len(self.snapshots),
            }
        norm = float(np.linalg.norm(self.state.amplitudes))
        # reduced density over one representative qubit per Bell pair
        reps = []
        for (s1, _s2, _m) in self.entanglement_network:
            q = self.microservices[s1]["qubits"][0]
            if q not in reps:
                reps.append(q)
        if reps:
            entropy = self._reduced_entropy(reps)
        else:
            entropy = 0.0
        return {
            "container_id": self.container_id,
            "n_microservices": n_micro,
            "n_entanglements": n_ent,
            "entanglement_entropy": float(entropy),
            "quantum_state_norm": norm,
            "n_snapshots": len(self.snapshots),
        }

    # convenience properties for legacy-style consumers
    @property
    def quantum_state(self) -> Optional[np.ndarray]:
        if self.state is None:
            return None
        return self.state.amplitudes.ravel().copy()

    @property
    def total_qubits(self) -> int:
        return self.state.n_qubits if self.state is not None else 0
