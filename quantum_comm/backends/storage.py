"""storage — StorageBackend: QuantumSQL 的可插拔持久化后端。

kind="memory"  → 纯内存(旧行为, 零依赖)
kind="sqlite"  → 真实 sqlite 落盘(表结构/行/量子态振幅/事务日志),
                 同路径重建 QuantumSQL 对象可完整重载。

诚实性: 量子行以"确定性振幅(实/虚部)"落盘; 重载 = 振幅 → StateVector(与写入一致)。
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List, Optional

import numpy as np


def _amps_to_json(amps: np.ndarray) -> str:
    a = np.asarray(amps, dtype=complex)
    return json.dumps({
        "shape": list(a.shape),
        "re": [float(x.real) for x in a.ravel()],
        "im": [float(x.imag) for x in a.ravel()],
    })


def _amps_from_json(text: str) -> np.ndarray:
    d = json.loads(text)
    re = np.asarray(d["re"], dtype=np.float64)
    im = np.asarray(d["im"], dtype=np.float64)
    arr = (re + 1j * im).reshape(d["shape"])
    return arr.astype(np.complex128)


class StorageBackend:
    """QuantumSQL 持久化后端。"""

    def __init__(self, kind: str = "memory", path: Optional[str] = None):
        self.kind = str(kind).lower()
        if self.kind not in ("memory", "sqlite"):
            raise ValueError(
                f"未知 storage kind {kind!r}(支持: memory | sqlite)")
        self.path = path
        self._conn: Optional[sqlite3.Connection] = None
        self._row_counter: Dict[str, int] = {}
        if self.kind == "sqlite":
            if not self.path:
                raise ValueError("sqlite storage 需要 path")
            self._conn = sqlite3.connect(self.path)
            self._init_schema()

    # ------------------------------------------------------------------ 模式
    def _init_schema(self) -> None:
        assert self._conn is not None
        cur = self._conn.cursor()
        cur.execute(
            "CREATE TABLE IF NOT EXISTS qsql_tables("
            "table_name TEXT PRIMARY KEY, n_qubits INTEGER)")
        cur.execute(
            "CREATE TABLE IF NOT EXISTS qsql_rows("
            "table_name TEXT NOT NULL, row_id INTEGER NOT NULL,"
            "data TEXT NOT NULL, amp_json TEXT NOT NULL,"
            "PRIMARY KEY(table_name, row_id))")
        cur.execute(
            "CREATE TABLE IF NOT EXISTS qsql_log("
            "seq INTEGER PRIMARY KEY AUTOINCREMENT, op TEXT NOT NULL,"
            "details TEXT NOT NULL)")
        self._conn.commit()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.commit()
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------------ 表
    def create_table(self, table_name: str, n_qubits: int) -> None:
        if self._conn is None:
            return
        cur = self._conn.cursor()
        cur.execute("INSERT OR REPLACE INTO qsql_tables VALUES (?, ?)",
                    (table_name, int(n_qubits)))
        self._conn.commit()

    def drop_table(self, table_name: str) -> None:
        if self._conn is None:
            return
        cur = self._conn.cursor()
        cur.execute("DELETE FROM qsql_rows WHERE table_name=?", (table_name,))
        cur.execute("DELETE FROM qsql_tables WHERE table_name=?", (table_name,))
        self._conn.commit()

    def load_tables(self) -> Dict[str, int]:
        """返回 {table_name: n_qubits}(sqlite 已存在的表)。"""
        if self._conn is None:
            return {}
        cur = self._conn.cursor()
        cur.execute("SELECT table_name, n_qubits FROM qsql_tables")
        return {name: int(nq) for name, nq in cur.fetchall()}

    # ------------------------------------------------------------------ 行
    def insert_row(self, table_name: str, row_id: int,
                   data: Dict[str, Any], amps: np.ndarray) -> None:
        if self._conn is None:
            return
        cur = self._conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO qsql_rows VALUES (?, ?, ?, ?)",
            (table_name, int(row_id),
             json.dumps(data, ensure_ascii=False, default=str),
             _amps_to_json(amps)))
        self._conn.commit()

    def delete_rows(self, table_name: str, row_ids: List[int]) -> None:
        if self._conn is None:
            return
        cur = self._conn.cursor()
        for rid in row_ids:
            cur.execute(
                "DELETE FROM qsql_rows WHERE table_name=? AND row_id=?",
                (table_name, int(rid)))
        self._conn.commit()

    def load_rows(self, table_name: str
                  ) -> List[Dict[str, Any]]:
        """返回 [{row_id, data, amp_json}] 供 QuantumSQL 重载。"""
        if self._conn is None:
            return []
        cur = self._conn.cursor()
        cur.execute("SELECT row_id, data, amp_json FROM qsql_rows "
                    "WHERE table_name=? ORDER BY row_id", (table_name,))
        out = []
        for rid, data_text, amp_text in cur.fetchall():
            out.append({
                "row_id": int(rid),
                "data": json.loads(data_text),
                "amps": _amps_from_json(amp_text),
            })
        return out

    # ------------------------------------------------------------------ 日志
    def log(self, operation: str, details: Dict[str, Any]) -> None:
        if self._conn is None:
            return
        cur = self._conn.cursor()
        cur.execute("INSERT INTO qsql_log(op, details) VALUES (?, ?)",
                    (operation, json.dumps(details, ensure_ascii=False, default=str)))
        self._conn.commit()

    def load_log(self) -> List[Dict[str, Any]]:
        if self._conn is None:
            return []
        cur = self._conn.cursor()
        cur.execute("SELECT op, details FROM qsql_log ORDER BY seq")
        return [{"op": op, **json.loads(details)}
                for op, details in cur.fetchall()]

    def __repr__(self) -> str:
        return f"StorageBackend(kind={self.kind!r}, path={self.path!r})"
