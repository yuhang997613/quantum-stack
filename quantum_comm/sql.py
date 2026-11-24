"""quantum_comm.sql — QuantumSQL / QuantumTable / QuantumRow (formal quantum domain)

Every row is a REAL n-qubit pure state carried by a quantum_base.StateVector.

Data encoding (from_data):
    1. data -> canonical JSON text (sort_keys, numpy tolerant)
    2. text -> sha256 digest (32 bytes, deterministic)
    3. digest bytes drive a parameterized RX/RY gate sequence (one 2-byte angle
       pair per step, rotation on the digest-driven qubit) interleaved with CNOT
       diffusion so every final amplitude depends on every input byte.  The
       circuit starts from |0...0> so the map data -> state is deterministic:
       equal data -> identical state (fidelity 1), distinct data -> distinct
       state (fidelity < 1 almost surely).

Measurable per-row observables (all REAL linear algebra, no fake labels):
    amplitudes      full complex amplitude tensor  |a0> ... (basis amplitudes)
    max_amplitude   largest magnitude probability amplitude  max|alpha_i|
    dominant_phase  phase of the largest-magnitude amplitude
    entropy         von Neumann entropy of qubit 0 vs the rest (n>=2), else 0
    entanglement    alias of entropy (used by WHERE entanglement = N)

SQL surface (parser + semantics):
    INSERT INTO t VALUES (<json>)   — inserts a row; VALUES parentheses are
                                      matched as the outermost '(' ... ')' so
                                      ')' inside strings no longer break it.
    SELECT * FROM t [WHERE field op val]
    UPDATE t SET gate=<name> [WHERE ...]     — applies a real quantum gate
    DELETE FROM t [WHERE ...]                — measures the row then removes it
    CREATE TABLE t (n_qubits=N)
    WHERE supports amplitude / phase / entropy / entanglement / row_id with
    operators > >= < <= = == != ; UNKNOWN fields raise ValueError (no more
    silent match-everything).
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np

from quantum_base import StateVector
from quantum_base.state import GATES

from quantum_comm._helpers import (
    canonical_json,
    payload_digest,
    state_digest,
    flat_index_to_bits,
    bits_to_flat_index,
    amplitudes_tensor_to_flat,
    fidelity_pure,
    reduced_von_neumann_entropy,
)

__all__ = ["QuantumSQL", "QuantumTable", "QuantumRow"]


def _default_n_qubits(n_qubits: Optional[int], fallback: int = 3) -> int:
    n = fallback if n_qubits is None else int(n_qubits)
    if n < 1:
        raise ValueError("n_qubits must be >= 1")
    return n


# ============================================================================
# QuantumRow
# ============================================================================

class QuantumRow:
    """One database row == one real n-qubit pure quantum state."""

    _SUPPORTED_GATES = ("H", "X", "Y", "Z", "S", "T", "RX", "RY", "RZ")

    def __init__(self, row_id: int, state: StateVector,
                 metadata: Optional[Dict] = None,
                 rng: Optional[np.random.Generator] = None):
        self.row_id = int(row_id)
        self.state = state                      # quantum_base.StateVector
        self.n_qubits = int(state.n_qubits)
        self.metadata = metadata or {}
        self._rng = rng if rng is not None else np.random.default_rng()

    # ------------------------------------------------------------------ 构造
    @classmethod
    def from_data(cls, data: Any, row_id: int, n_qubits: int,
                  rng: Optional[np.random.Generator] = None) -> "QuantumRow":
        """Deterministically encode data into a real quantum state."""
        n = _default_n_qubits(n_qubits)
        digest = payload_digest(data)
        sv = cls._prepare_state(digest, n, rng)
        metadata = {
            "data": data,
            "n_qubits": n,
            "encoding": "rx_ry_param_circuit",
        }
        return cls(row_id=row_id, state=sv, metadata=metadata, rng=rng)

    @staticmethod
    def _prepare_state(digest: bytes, n_qubits: int,
                       rng: Optional[np.random.Generator]) -> StateVector:
        """Build the deterministic RX/RY + CNOT state from a 32-byte digest."""
        sv = StateVector(n_qubits, rng=rng)          # |0...0>
        if n_qubits == 1:
            for i in range(0, 32, 2):
                theta1 = 2.0 * np.pi * digest[i] / 255.0
                theta2 = 2.0 * np.pi * digest[i + 1] / 255.0
                step = i // 2
                if step % 2 == 0:
                    sv.ry(0, theta1)
                    sv.rx(0, theta2)
                else:
                    sv.rx(0, theta1)
                    sv.ry(0, theta2)
        else:
            for i in range(0, 32, 2):
                theta1 = 2.0 * np.pi * digest[i] / 255.0
                theta2 = 2.0 * np.pi * digest[i + 1] / 255.0
                step = i // 2
                q = step % n_qubits
                if step % 2 == 0:
                    sv.ry(q, theta1)
                    sv.rx(q, theta2)
                else:
                    sv.rx(q, theta1)
                    sv.ry(q, theta2)
                # CNOT diffusion: entangles / mixes so every amplitude depends
                # on every digest byte (also makes entropy observable nonzero
                # for most payloads).
                sv.cnot(q, (q + 1) % n_qubits)
        return sv

    # ------------------------------------------------------------------ 访问
    @property
    def amplitudes(self) -> np.ndarray:
        """Full complex amplitude tensor (shape (2,)*n_qubits)."""
        return self.state.amplitudes

    @property
    def quantum_state(self) -> np.ndarray:
        """Flat complex amplitudes (legacy convenience)."""
        return amplitudes_tensor_to_flat(self.state.amplitudes).copy()

    @property
    def max_amplitude(self) -> float:
        """True max probability amplitude: max_i |alpha_i| (sqrt of max prob)."""
        return float(np.max(np.abs(self.state.amplitudes)))

    def get_max_amplitude(self) -> float:
        return self.max_amplitude

    @property
    def dominant_phase(self) -> float:
        """Phase (radians) of the largest-magnitude amplitude."""
        flat = amplitudes_tensor_to_flat(self.state.amplitudes)
        idx = int(np.argmax(np.abs(flat)))
        return float(np.angle(flat[idx]))

    def get_dominant_phase(self) -> float:
        return self.dominant_phase

    @property
    def entropy(self) -> float:
        """von Neumann entropy of the reduced state of qubit 0 (vs the rest)."""
        if self.n_qubits <= 1:
            return 0.0
        return reduced_von_neumann_entropy(self.state.amplitudes, keep_qubits=[0])

    @property
    def entanglement(self) -> float:
        """Alias of entropy; queried via WHERE entanglement = N."""
        return self.entropy

    # ------------------------------------------------------------------ 操作
    def apply_quantum_gate(self, gate_name: str, qubit: int = 0,
                           theta: Optional[float] = None) -> "QuantumRow":
        """Apply a real quantum gate to the row state (in place).

        Supported names: H X Y Z S T RX RY RZ.  RX/RY/RZ accept an optional
        theta (default pi/4).  Optional syntax "RX(1.2)" / "RY(pi/3)" parses an
        angle from the string as well.
        """
        name = str(gate_name).strip().upper()
        angle = theta
        m = re.match(r"^([A-Z]+)\((.*?)\)$", name)
        if m:
            name = m.group(1)
            raw = m.group(2).strip()
            if angle is None and raw:
                angle = _parse_angle(raw)
        if name not in self._SUPPORTED_GATES:
            raise ValueError(
                f"unsupported quantum gate {gate_name!r}; choose from "
                f"{self._SUPPORTED_GATES}")
        q = int(qubit)
        if not 0 <= q < self.n_qubits:
            raise ValueError(f"qubit {q} out of range for {self.n_qubits} qubits")
        if name in ("RX", "RY", "RZ"):
            if angle is None:
                angle = np.pi / 4.0
            theta = float(angle)
        if name == "H":
            self.state.h(q)
        elif name == "X":
            self.state.x(q)
        elif name == "Y":
            self.state.y(q)
        elif name == "Z":
            self.state.z(q)
        elif name == "S":
            self.state.apply(GATES["S"], q)
        elif name == "T":
            self.state.apply(GATES["T"], q)
        elif name == "RX":
            self.state.rx(q, theta)
        elif name == "RY":
            self.state.ry(q, theta)
        elif name == "RZ":
            self.state.rz(q, theta)
        return self

    def measure(self, rng: Optional[np.random.Generator] = None) -> int:
        """True measurement: projectively collapse the state, return the flat
        classical basis index that was observed."""
        rng = rng if rng is not None else self._rng
        bits = []
        for q in range(self.n_qubits):
            (b,) = self.state.measure([q], rng=rng)     # per-qubit marginal
            bits.append(int(b))
        return bits_to_flat_index(bits)

    def fidelity_to(self, other: "QuantumRow") -> float:
        """Fidelity to another row state (real |<psi|phi>|^2)."""
        if other.n_qubits != self.n_qubits:
            raise ValueError("rows have different n_qubits")
        return fidelity_pure(self.state.amplitudes, other.state.amplitudes)

    def to_dict(self) -> Dict[str, Any]:
        """Dictionary snapshot (legacy-compatible keys + new observables)."""
        flat = amplitudes_tensor_to_flat(self.state.amplitudes)
        preview = np.round(flat[:4], 6).tolist()
        return {
            "row_id": self.row_id,
            "quantum_state_precision": str(preview),
            "max_amplitude": self.max_amplitude,
            "dominant_phase": self.dominant_phase,
            "entropy": self.entropy,
            "state_hash": state_digest(self.state.amplitudes)[:16],
            "n_qubits": self.n_qubits,
            "metadata": self.metadata,
        }

    def copy(self) -> "QuantumRow":
        return QuantumRow(self.row_id, self.state.copy(), dict(self.metadata), self._rng)

    def __repr__(self) -> str:
        return (f"QuantumRow(id={self.row_id}, n={self.n_qubits}, "
                f"max_amp={self.max_amplitude:.6f})")


def _parse_angle(raw: str) -> float:
    raw = raw.strip()
    if raw.startswith("pi"):
        try:
            frac = raw[2:] or ""
            if frac == "":
                return float(np.pi)
            frac = frac.replace("*", "").strip()
            return float(eval(frac, {"__builtins__": {}}, {"pi": np.pi}))  # noqa: S307
        except Exception:
            pass
    return float(raw)


# ============================================================================
# QuantumTable
# ============================================================================

_WHERE_FIELDS = ("amplitude", "phase", "entropy", "entanglement", "row_id")


class QuantumTable:
    """A table of QuantumRow quantum states."""

    def __init__(self, name: str, n_qubits: int = 3,
                 rng: Optional[np.random.Generator] = None):
        self.name = name
        self.n_qubits = _default_n_qubits(n_qubits)
        self.rows: List[QuantumRow] = []
        self.row_counter = 0
        self._rng = rng if rng is not None else np.random.default_rng()

    def insert(self, data: Any) -> int:
        """Insert data as a new quantum row; returns its row_id."""
        row = QuantumRow.from_data(data=data, row_id=self.row_counter,
                                   n_qubits=self.n_qubits, rng=self._rng)
        self.rows.append(row)
        self.row_counter += 1
        return row.row_id

    def select(self, where_clause: Optional[str] = None) -> List[Dict]:
        """Return row dicts filtered by the WHERE clause (None -> all)."""
        results = []
        for row in self.rows:
            if where_clause is None or self._evaluate_where(row, where_clause):
                results.append(row.to_dict())
        return results

    def update(self, set_clause: str,
               where_clause: Optional[str] = None) -> int:
        """Apply a real quantum gate to matching rows; returns affected count."""
        gate, qubit, theta = self._parse_set_clause(set_clause)
        n_affected = 0
        for row in self.rows:
            if where_clause is None or self._evaluate_where(row, where_clause):
                row.apply_quantum_gate(gate, qubit=qubit, theta=theta)
                n_affected += 1
        return n_affected

    def delete(self, where_clause: Optional[str] = None) -> int:
        """Measure + remove matching rows; returns deleted count."""
        n_deleted = 0
        remaining = []
        for row in self.rows:
            if where_clause is None or self._evaluate_where(row, where_clause):
                row.measure()                     # collapse (recorded effect)
                n_deleted += 1
            else:
                remaining.append(row)
        self.rows = remaining
        return n_deleted

    # ------------------------------------------------------------ WHERE 解析
    @staticmethod
    def _parse_where(where_clause: str):
        """Parse 'field op value'; returns (field, op, value)."""
        s = where_clause.strip().rstrip(";").strip()
        m = re.match(
            r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(<=|>=|==|!=|=|<|>)\s*"
            r"(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*$", s)
        if not m:
            raise ValueError(f"无法识别的 WHERE 子句: {where_clause!r}")
        field = m.group(1).lower()
        op = m.group(2)
        if op == "=":
            op = "=="
        value = float(m.group(3))
        if field not in _WHERE_FIELDS:
            raise ValueError(
                f"WHERE 字段 {field!r} 不被支持(支持: {', '.join(_WHERE_FIELDS)})")
        return field, op, value

    def _evaluate_where(self, row: QuantumRow, where_clause: str) -> bool:
        """Evaluate a WHERE clause against a row. Unknown fields raise."""
        field, op, value = self._parse_where(where_clause)
        if field == "amplitude":
            got = row.max_amplitude
        elif field == "phase":
            got = row.dominant_phase
        elif field in ("entropy", "entanglement"):
            got = row.entropy
        else:  # row_id
            got = float(row.row_id)
        if op == ">":
            return got > value
        if op == ">=":
            return got >= value
        if op == "<":
            return got < value
        if op == "<=":
            return got <= value
        if op == "==":
            return abs(got - value) < 1e-12 if field != "row_id" else int(got) == int(value)
        if op == "!=":
            return abs(got - value) >= 1e-12 if field != "row_id" else int(got) != int(value)
        raise ValueError(f"unsupported operator {op!r}")

    @staticmethod
    def _parse_set_clause(set_clause: str):
        """Parse 'gate=H' / 'gate=RX(1.2)' / 'gate=RY,qubit=1'."""
        s = set_clause.strip().rstrip(";").strip()
        gate = None
        qubit = 0
        theta = None
        for part in s.split(","):
            part = part.strip()
            m = re.match(r"^gate\s*=\s*(.+)$", part, flags=re.I)
            if m:
                gate = m.group(1).strip()
                continue
            m = re.match(r"^qubit\s*=\s*(\d+)$", part, flags=re.I)
            if m:
                qubit = int(m.group(1))
                continue
            m = re.match(r"^rotation\s*=\s*(.+)$", part, flags=re.I)
            if m:
                theta = _parse_angle(m.group(1).strip())
                continue
        if not gate:
            raise ValueError(f"SET 子句缺少 gate=...: {set_clause!r}")
        return gate, qubit, theta


# ============================================================================
# QuantumSQL
# ============================================================================

class QuantumSQL:
    """Quantum database: INSERT/SELECT/UPDATE/DELETE over real quantum rows."""

    def __init__(self, db_name: str = "quantum_db",
                 rng: Optional[np.random.Generator] = None,
                 storage: Optional["StorageBackend"] = None):
        self.db_name = db_name
        self.tables: Dict[str, QuantumTable] = {}
        self.transaction_log: List[Dict] = []
        self._rng = rng if rng is not None else np.random.default_rng()
        # 工程后端: 可插拔持久化(StorageBackend; None=纯内存, 向后兼容)
        self.storage = storage
        if self.storage is not None:
            self._load_from_storage()


    # ------------------------------------------------------------------ 持久化
    def _load_from_storage(self) -> None:
        """从 sqlite 后端重载表/行/日志(同路径重建可恢复)。"""
        if self.storage is None:
            return
        for table_name, n_qubits in self.storage.load_tables().items():
            table = QuantumTable(table_name, n_qubits=n_qubits, rng=self._rng)
            for rec in self.storage.load_rows(table_name):
                row = QuantumRow.from_data(
                    data=rec["data"], row_id=rec["row_id"],
                    n_qubits=n_qubits, rng=self._rng)
                # 用落盘的振幅精确恢复(覆盖确定性编码, 保证与写入时一致)
                row.state = StateVector(n_qubits, amplitudes=rec["amps"], rng=self._rng)
                table.rows.append(row)
                table.row_counter = max(table.row_counter, rec["row_id"] + 1)
            self.tables[table_name] = table
        self.transaction_log = self.storage.load_log()

    def _persist_table(self, table_name: str, n_qubits: int) -> None:
        if self.storage is not None:
            self.storage.create_table(table_name, n_qubits)

    def _persist_row(self, table_name: str, row) -> None:
        if self.storage is not None:
            self.storage.insert_row(
                table_name, row.row_id, row.metadata.get("data", {}),
                row.state.amplitudes)

    def _persist_delete(self, table_name: str, row_ids) -> None:
        if self.storage is not None:
            self.storage.delete_rows(table_name, list(row_ids))

    def close(self) -> None:
        """关闭持久化后端(落盘提交)。"""
        if self.storage is not None:
            self.storage.close()

    def create_table(self, table_name: str, n_qubits: int = 3) -> QuantumTable:
        if table_name in self.tables:
            raise ValueError(f"表已存在: {table_name}")
        table = QuantumTable(table_name, n_qubits=n_qubits, rng=self._rng)
        self.tables[table_name] = table
        self._persist_table(table_name, n_qubits)
        self._log("CREATE_TABLE", {"table": table_name, "n_qubits": int(n_qubits)})
        return table

    def drop_table(self, table_name: str) -> None:
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        table = self.tables.pop(table_name)
        if self.storage is not None:
            self.storage.drop_table(table_name)
        self._log("DROP_TABLE", {"table": table_name, "n_rows": len(table.rows)})

    # ------------------------------------------------------------------ 执行
    def execute(self, sql: str) -> Dict[str, Any]:
        text = sql.strip()
        if not text:
            raise ValueError("empty SQL")
        upper = text.upper()
        if upper.startswith("INSERT"):
            return self._execute_insert(text)
        if upper.startswith("SELECT"):
            return self._execute_select(text)
        if upper.startswith("UPDATE"):
            return self._execute_update(text)
        if upper.startswith("DELETE"):
            return self._execute_delete(text)
        if upper.startswith("CREATE TABLE"):
            return self._execute_create(text)
        raise ValueError(f"不支持的 SQL: {sql[:60]}")

    # ---- INSERT (robust VALUES parenthesis extraction)
    def _execute_insert(self, sql: str) -> Dict[str, Any]:
        m = re.match(r"^\s*INSERT\s+INTO\s+(\S+)\s+VALUES\s*", sql,
                     flags=re.I)
        if not m:
            raise ValueError(f"无法解析 INSERT: {sql[:80]}")
        table_name = m.group(1)
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        data = _extract_values_json(sql[m.end():])
        row_id = self.tables[table_name].insert(data)
        row = self.tables[table_name].rows[-1]
        self._persist_row(table_name, row)
        self._log("INSERT", {"table": table_name, "row_id": row_id})
        return {"affected_rows": 1, "row_id": row_id}

    # ---- SELECT
    def _execute_select(self, sql: str) -> Dict[str, Any]:
        m = re.match(r"^\s*SELECT\b.*?\bFROM\s+(\S+)(?:\s+WHERE\s+(.*))?$",
                     sql, flags=re.I | re.S)
        if not m:
            raise ValueError(f"无法解析 SELECT: {sql[:80]}")
        table_name = m.group(1)
        where_clause = (m.group(2) or "").strip().rstrip(";").strip() or None
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        results = self.tables[table_name].select(where_clause)
        return {"n_results": len(results), "results": results}

    # ---- UPDATE
    def _execute_update(self, sql: str) -> Dict[str, Any]:
        m = re.match(
            r"^\s*UPDATE\s+(\S+)\s+SET\s+(.+?)(?:\s+WHERE\s+(.+))?$",
            sql, flags=re.I | re.S)
        if not m:
            raise ValueError(f"无法解析 UPDATE: {sql[:80]}")
        table_name = m.group(1)
        set_clause = m.group(2).strip().rstrip(";").strip()
        where_clause = (m.group(3) or "").strip().rstrip(";").strip() or None
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        n = self.tables[table_name].update(set_clause, where_clause)
        # UPDATE 施加量子门后振幅改变 → 重新落盘受影响行
        if n and self.storage is not None:
            for row in self.tables[table_name].rows:
                self._persist_row(table_name, row)
        return {"affected_rows": n}

    # ---- DELETE
    def _execute_delete(self, sql: str) -> Dict[str, Any]:
        m = re.match(r"^\s*DELETE\s+FROM\s+(\S+)(?:\s+WHERE\s+(.*))?$",
                     sql, flags=re.I | re.S)
        if not m:
            raise ValueError(f"无法解析 DELETE: {sql[:80]}")
        table_name = m.group(1)
        where_clause = (m.group(2) or "").strip().rstrip(";").strip() or None
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        # DELETE 前记录将删除的行 id(供后端删除)
        deleted_ids = [row.row_id for row in self.tables[table_name].rows
                       if self.tables[table_name]._evaluate_where(
                           row, where_clause)] if where_clause else                       [row.row_id for row in self.tables[table_name].rows]
        n = self.tables[table_name].delete(where_clause)
        if n and self.storage is not None:
            self._persist_delete(table_name, deleted_ids)
        return {"affected_rows": n}

    # ---- CREATE TABLE
    def _execute_create(self, sql: str) -> Dict[str, Any]:
        m = re.match(r"^\s*CREATE\s+TABLE\s+(\S+)", sql, flags=re.I)
        if not m:
            raise ValueError(f"无法解析 CREATE TABLE: {sql[:80]}")
        table_name = m.group(1)
        n_qubits = 3
        pm = re.search(r"n_qubits\s*=\s*(\d+)", sql, flags=re.I)
        if pm:
            n_qubits = int(pm.group(1))
        self.create_table(table_name, n_qubits=n_qubits)
        return {"affected_rows": 0, "message": f"Table {table_name} created"}

    def explain(self, sql: str) -> str:
        """Quantum execution-plan explanation (rows to scan / measurements)."""
        m = re.search(r"\bFROM\s+(\S+)", sql, flags=re.I)
        table_name = m.group(1) if m else None
        if table_name and table_name in self.tables:
            n_rows = len(self.tables[table_name].rows)
            n_q = self.tables[table_name].n_qubits
            return (f"Quantum Execution Plan:\n"
                    f"  Table: {table_name}\n"
                    f"  Rows to scan: {n_rows}\n"
                    f"  Row register: {n_q} qubits (dim {2 ** n_q})\n"
                    f"  Quantum cost: O({n_rows} state operations)")
        return "Unable to generate execution plan"

    def _log(self, operation: str, details: Dict) -> None:
        entry = {
            "timestamp": datetime.now().isoformat(),
            "operation": operation,
            "details": details,
        }
        self.transaction_log.append(entry)
        if self.storage is not None:
            self.storage.log(operation, details)


def _extract_values_json(after_values: str) -> Any:
    """Extract + parse the JSON payload inside the outermost '(...)' following
    the VALUES keyword. Parentheses inside JSON strings are handled by taking
    the first '(' and the LAST ')' of the statement (json text itself never
    ends with ')').
    """
    rest = after_values.strip().rstrip(";")
    open_pos = rest.find("(")
    if open_pos == -1:
        raise ValueError("INSERT 缺少 VALUES 括号")
    close_pos = rest.rfind(")")
    if close_pos == -1 or close_pos < open_pos:
        raise ValueError("INSERT VALUES 括号不匹配")
    payload = rest[open_pos + 1:close_pos]
    try:
        return json.loads(payload)
    except Exception:
        return {"raw": payload}
