"""quantum_comm backends 全量测试(SQL 持久化 / Redis 队列 / Container 运行时)."""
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
import numpy as np
from quantum_comm.backends import StorageBackend, QueueBackend, RuntimeBackend
from quantum_comm.sql import QuantumSQL
from quantum_comm.container import QuantumContainer
from quantum_comm.protocol import QuantumDataProtocol

_PASS = 0
_FAIL = 0


def check(name, cond, detail=""):
    global _PASS, _FAIL
    if cond:
        _PASS += 1
        print("  [PASS] " + name)
    else:
        _FAIL += 1
        print("  [FAIL] " + name + " " + detail)


def check_raises(exc, fn, msg):
    global _PASS
    try:
        fn()
    except exc:
        _PASS += 1
        return
    raise AssertionError("FAILED (no " + exc.__name__ + " raised): " + msg)


def _fresh_db_path():
    return os.path.join(tempfile.mkdtemp(prefix="qcomm_backend_"), "q.sqlite")


# ============ 1. sqlite 持久化 ============
def test_sqlite_persistence():
    print("-- sqlite persistence --")
    path = _fresh_db_path()
    st = StorageBackend(kind="sqlite", path=path)
    db = QuantumSQL(db_name="t", storage=st)
    db.create_table("mem", n_qubits=3)
    for i in range(4):
        db.execute("INSERT INTO mem VALUES (" + json.dumps({"epoch": i, "loss": 0.1 * i}) + ")")
    db.execute("UPDATE mem SET gate=H WHERE row_id = 1")
    db.close()
    st2 = StorageBackend(kind="sqlite", path=path)
    db2 = QuantumSQL(db_name="t", storage=st2)
    check("reopen: 4 rows", len(db2.tables["mem"].rows) == 4)
    check("reopen: metadata intact", db2.tables["mem"].rows[0].metadata.get("data", {}).get("epoch") == 0)
    check("reopen: states normalized", all(
        abs(float(np.linalg.norm(r.state.amplitudes)) - 1.0) < 1e-9
        for r in db2.tables["mem"].rows))
    a0 = db2.tables["mem"].rows[0].state.amplitudes
    a1 = db2.tables["mem"].rows[1].state.amplitudes
    check("reopen: H gate applied on row1", not np.allclose(a0, a1))
    db2.execute("DELETE FROM mem WHERE row_id = 3")
    db2.close()
    st3 = StorageBackend(kind="sqlite", path=path)
    db3 = QuantumSQL(db_name="t", storage=st3)
    check("reopen after delete: 3 rows", len(db3.tables["mem"].rows) == 3)
    check("transaction log persisted", len(db3.transaction_log) >= 5, "got " + str(len(db3.transaction_log)))
    db3.close()
    check_raises(ValueError, lambda: StorageBackend(kind="mongo"), "unknown kind")
    dbm = QuantumSQL(db_name="m")
    dbm.create_table("x", n_qubits=2)
    dbm.execute('INSERT INTO x VALUES ({"a":1})')
    check("memory storage still works", len(dbm.tables["x"].rows) == 1)


# ============ 2. QueueBackend ============
def test_queue_memory():
    print("-- queue memory --")
    q = QueueBackend(kind="memory")
    q.push(b"a")
    q.push(b"b")
    q.push(b"c")
    check("memory qsize=3", q.qsize() == 3)
    check("memory FIFO a", q.pop() == b"a")
    check("memory FIFO b", q.pop() == b"b")
    check("memory FIFO c", q.pop() == b"c")
    check("memory pop empty None", q.pop(timeout=0.01) is None)
    q.flush()
    check("memory flush", q.qsize() == 0)


def test_queue_redis():
    print("-- queue redis (fakeredis) --")
    try:
        import fakeredis
    except ImportError:
        print("  [SKIP] fakeredis not installed")
        return
    r = fakeredis.FakeStrictRedis()
    q = QueueBackend(kind="redis", list_name="q1", redis_client=r)
    q.push(b"ping")
    q.push(b"pong")
    check("redis qsize=2", q.qsize() == 2)
    check("redis pop ping", q.pop(timeout=0.01) == b"ping")
    check("redis pop pong", q.pop(timeout=0.01) == b"pong")
    check("redis pop empty None", q.pop(timeout=0.01) is None)
    check_raises(TypeError, lambda: q.push("not bytes"), "payload must be bytes")
    q.flush()
    check("redis flush", q.qsize() == 0)


# ============ 3. RuntimeBackend ============
def test_runtime_pcb():
    print("-- runtime pcb --")
    rt = RuntimeBackend(kind="pcb")
    rt.start_service("svc1")
    rt.start_service("svc2")
    check("pcb started READY", rt.status("svc1") == "READY")
    rt.set_state("svc1", "RUNNING")
    check("pcb RUNNING", rt.status("svc1") == "RUNNING")
    check("pcb list 2", len(rt.list()) == 2)
    rt.stop_service("svc1")
    check("pcb stopped", rt.status("svc1") == "stopped")
    n = rt.stop_all()
    check("pcb stop_all=1", n == 1)
    check_raises(ValueError, lambda: rt.set_state("nope", "RUNNING"), "unknown service")


def test_runtime_subprocess():
    print("-- runtime subprocess --")
    rt = RuntimeBackend(kind="subprocess")
    handle = rt.start_service("echoer")
    check("subprocess started alive", handle.poll() is None)
    rt.stop_service("echoer")
    check("subprocess stopped", rt.status("echoer") == "stopped")


# ============ 4. QuantumContainer x RuntimeBackend ============
def test_container_runtime_integration():
    print("-- container x runtime --")
    rt = RuntimeBackend(kind="pcb")
    c = QuantumContainer("app", n_qubits=1, runtime=rt)
    c.add_microservice("api")
    c.add_microservice("db", dependencies=["api"])
    check("container services=2", len(c.microservices) == 2)
    check("runtime mapped api", c.runtime_status()["api"] == "READY")
    check("runtime mapped db", c.runtime_status()["db"] == "READY")
    info = c.get_quantum_info()
    check("entanglement real (entropy>0)", info["entanglement_entropy"] > 0.0, str(info["entanglement_entropy"]))
    n_stopped = c.stop_runtime()
    check("stop_runtime=2", n_stopped == 2)
    check("quantum state survives runtime stop", c.state is not None)
    c2 = QuantumContainer("app2", n_qubits=1)
    c2.add_microservice("svc")
    check("no runtime -> virtual", c2.runtime_status()["svc"] == "virtual")
    check("stop_runtime noop", c2.stop_runtime() == 0)


# ============ 5. 端到端: 协议帧经 redis 队列 ============
def test_e2e_protocol_over_queue():
    print("-- e2e: protocol frames over redis queue --")
    try:
        import fakeredis
    except ImportError:
        print("  [SKIP] fakeredis not installed")
        return
    r = fakeredis.FakeStrictRedis()
    q = QueueBackend(kind="redis", list_name="wire", redis_client=r)
    proto = QuantumDataProtocol(drop_rate=0.0, bit_flip_rate=0.0)
    packet = proto.encode({"cmd": "sync", "pathway": [1, 2]})
    frame = packet["L2_frame"]["frame_b64"].encode("ascii")
    q.push(frame)
    check("queue carries frame", q.qsize() == 1)
    got = q.pop(timeout=0.01)
    check("frame popped", got is not None)
    rx_packet = {
        "packet_id": packet["packet_id"],
        "L7_app": packet["L7_app"],
        "L6_presentation": packet["L6_presentation"],
        "L2_frame": {"frame_b64": got.decode("ascii"),
            "crc32": packet["L2_frame"]["crc32"],
            "length": packet["L2_frame"]["length"]},
    }
    payload = proto.receive(rx_packet)
    check("e2e payload intact", payload.get("cmd") == "sync")
    check("e2e pathway intact", payload.get("pathway") == [1, 2])
    q.flush()


if __name__ == "__main__":
    test_sqlite_persistence()
    test_queue_memory()
    test_queue_redis()
    test_runtime_pcb()
    test_runtime_subprocess()
    test_container_runtime_integration()
    test_e2e_protocol_over_queue()
    print("\n===== RESULT: " + str(_PASS) + " passed, " + str(_FAIL) + " failed =====")
    sys.exit(1 if _FAIL else 0)