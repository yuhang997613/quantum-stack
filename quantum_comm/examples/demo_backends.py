"""quantum_comm 工程后端一体演示: SQL(sqlite 真持久化) + Redis 队列 + Container 运行时。

运行: python -X utf8 quantum_comm/examples/demo_backends.py
"""
import os
import sys
import tempfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import json

def main():
    print("=" * 70)
    print("quantum_comm 工程后端一体演示: SQL / Redis 队列 / Container 运行时")
    print("=" * 70)

    # ---------- 1. SQL: sqlite 真持久化 ----------
    from quantum_comm.sql import QuantumSQL
    from quantum_comm.backends import StorageBackend, QueueBackend, RuntimeBackend
    from quantum_comm.container import QuantumContainer
    from quantum_comm.protocol import QuantumDataProtocol

    path = os.path.join(tempfile.mkdtemp(prefix="qcomm_demo_"), "brain.sqlite")
    st = StorageBackend(kind="sqlite", path=path)
    db = QuantumSQL(db_name="brain", storage=st)
    db.create_table("cognition", n_qubits=4)
    for i in range(3):
        db.execute("INSERT INTO cognition VALUES (" + json.dumps({"step": i, "loss": 0.2 ** i}) + ")")
    db.close()
    st2 = StorageBackend(kind="sqlite", path=path)
    db2 = QuantumSQL(db_name="brain", storage=st2)
    print("[1] SQL(sqlite): 写入 3 行后重开恢复 ->", len(db2.tables["cognition"].rows), "行 (持久化 OK)");
    db2.close()

    # ---------- 2. Redis 队列: 协议帧经队列传输 ----------
    import fakeredis
    r = fakeredis.FakeStrictRedis()
    q = QueueBackend(kind="redis", list_name="wire", redis_client=r)
    proto = QuantumDataProtocol(drop_rate=0.0, bit_flip_rate=0.0)
    packet = proto.encode({"kind": "sync", "payload": [1, 2, 3]})
    q.push(packet["L2_frame"]["frame_b64"].encode("ascii"))
    got = q.pop(timeout=0.01)
    rx = {"packet_id": packet["packet_id"], "L7_app": packet["L7_app"],
          "L6_presentation": packet["L6_presentation"],
          "L2_frame": {"frame_b64": got.decode("ascii"),
                       "crc32": packet["L2_frame"]["crc32"],
                       "length": packet["L2_frame"]["length"]}}
    payload = proto.receive(rx)
    print("[2] Redis 队列: 帧经队列往返, payload =", payload.get("kind"), "(CRC 校验 OK)");
    q.flush()

    # ---------- 3. Container 运行时: PCB 进程映射 ----------
    rt = RuntimeBackend(kind="pcb")
    c = QuantumContainer("brain_app", n_qubits=1, runtime=rt)
    c.add_microservice("cortex")
    c.add_microservice("hippocampus", dependencies=["cortex"])
    info = c.get_quantum_info()
    status = c.runtime_status()
    print("[3] Container: 微服务", len(c.microservices), "| 运行时:", status,
          "| 纠缠熵:", round(info["entanglement_entropy"], 4));
    c.stop_runtime()

    print("\n" + "=" * 70)
    print("一体落地完成: 量子域已可接 sqlite 持久化 / redis 队列 / 进程运行时")
    print("=" * 70)


if __name__ == "__main__":
    main()