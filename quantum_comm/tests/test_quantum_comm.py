# -*- coding: utf-8 -*-
"""quantum_comm.tests.test_quantum_comm — contract-driven assertions.

Run from the repository root (or anywhere; the script puts the repo root on
sys.path itself):

    python -X utf8 quantum_comm/tests/test_quantum_comm.py

Exit code reflects pass/fail; the number of PASSED assertions is printed.
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import base64
import copy
import json

import numpy as np

from quantum_comm import (
    QuantumSQL, QuantumTable, QuantumRow,
    AdaptiveConcurrentTransmitter, ConcurrentTxConfig,
    QuantumContainer,
    QuantumVersionControl,
    QuantumDataProtocol,
)

_PASS = 0
LN2 = float(np.log(2))


def check(cond, msg):
    """assert-style check with pass counting."""
    global _PASS
    if not cond:
        raise AssertionError(f"FAILED: {msg}")
    _PASS += 1


def check_raises(exc, fn, msg):
    global _PASS
    try:
        fn()
    except exc:
        _PASS += 1
        return
    raise AssertionError(f"FAILED (no {exc.__name__} raised): {msg}")


def sql_exec(table, statement):
    """Run a SQL statement against a bare QuantumTable through a scratch DB."""
    db = QuantumSQL("_scratch")
    db.tables[table.name] = table
    return db.execute(statement)


# ============================================================================
# QuantumSQL / QuantumTable / QuantumRow
# ============================================================================

def test_quantum_sql():
    print("[SQL] rows carry real quantum_base states")
    db = QuantumSQL(db_name="t_db")
    t = db.create_table("t", n_qubits=3)
    check(db.tables["t"] is t, "create_table registers table in db.tables")
    check(db.tables["t"].n_qubits == 3, "table n_qubits stored")
    check_raises(ValueError, lambda: db.create_table("t", 3), "duplicate table")

    # deterministic encoding + distinguishability
    payload = {"a": 1, "b": [1, 2, 3], "tag": "same"}
    rid1 = t.insert(payload)
    rid2 = t.insert(payload)
    check(rid1 == 0 and rid2 == 1, "insert returns monotone row ids")
    r1, r2 = t.rows[0], t.rows[1]
    check(r1.fidelity_to(r2) > 1.0 - 1e-9,
          "same data -> same state (fidelity ~ 1)")
    check(np.array_equal(r1.amplitudes, r2.amplitudes),
          "same data -> bit-identical amplitudes (deterministic)")
    check(abs(r1.max_amplitude - r2.max_amplitude) < 1e-12,
          "same data -> same max_amplitude")
    r3 = QuantumRow.from_data({"a": 999, "b": [9]}, row_id=99, n_qubits=3)
    check(r1.fidelity_to(r3) < 0.95,
          "different data -> different state (fidelity < 1)")

    # amplitude/phase observables & pool distinguishability
    pool_rows = []
    for i in range(8):
        pool_rows.append(QuantumRow.from_data(
            {"seed": i, "vec": list(range(i + 1))}, row_id=i, n_qubits=3))
    amps_set = {round(r.max_amplitude, 8) for r in pool_rows}
    phases_set = {round(r.dominant_phase, 8) for r in pool_rows}
    check(len(amps_set) >= 3,
          f"max_amplitude distinguishes rows (got {len(amps_set)} distinct)")
    check(len(phases_set) >= 3,
          f"dominant_phase distinguishes rows (got {len(phases_set)} distinct)")
    check(all(0.0 < r.max_amplitude <= 1.0 for r in pool_rows),
          "max_amplitude is a true probability amplitude in (0,1]")
    check(all(np.isclose(np.linalg.norm(r.amplitudes), 1.0) for r in pool_rows),
          "every row state is normalized")

    # WHERE amplitude > threshold (real observable based query)
    table_b = QuantumTable("b", n_qubits=3)
    for i, _r in enumerate(pool_rows):
        table_b.insert({"seed": i})
    rows_b = table_b.rows
    # locate the two largest DISTINCT amplitudes (adjacent in sorted order) so
    # a threshold between them selects exactly one row
    sorted_amps = sorted((r.max_amplitude, r.row_id) for r in rows_b)
    top_pair = None
    for k in range(len(sorted_amps) - 1, 0, -1):
        if sorted_amps[k][0] - sorted_amps[k - 1][0] > 1e-9:
            top_pair = (sorted_amps[k], sorted_amps[k - 1])
            break
    check(top_pair is not None,
          "pool contains rows with distinct max amplitudes")
    hi_amp, hi_id = top_pair[0]
    below_amp, _lo_id = top_pair[1]
    mid = (hi_amp + below_amp) / 2.0
    res = sql_exec(table_b, f"SELECT * FROM b WHERE amplitude > {mid:.9f}")
    check(res["n_results"] == 1 and len(res["results"]) == 1,
          "WHERE amplitude filters to the larger row")
    check(res["results"][0]["row_id"] == hi_id,
          "WHERE amplitude returns the correct row id")

    # SQL INSERT with JSON inside VALUES (parens inside strings)
    tricky = {"x": 1, "nested": {"y": [1, 2], "z": "a)b(c"}, "close": "))"}
    out = db.execute(f"INSERT INTO t VALUES ({json.dumps(tricky)})")
    check(out["affected_rows"] == 1 and out["row_id"] == 2,
          "INSERT parses VALUES content even with ')' inside strings")
    check(t.rows[2].to_dict()["metadata"]["data"] == tricky,
          "inserted metadata round-trips the original data")

    # SELECT full table through the SQL layer
    sel = db.execute("SELECT * FROM t")
    check(sel["n_results"] == 3 and len(sel["results"]) == 3,
          "SELECT * returns every row dict")
    row_dict = sel["results"][0]
    for key in ("row_id", "max_amplitude", "dominant_phase", "entropy",
                "metadata", "state_hash"):
        check(key in row_dict, f"row dict exposes {key}")

    # unknown WHERE fields -> ValueError (no silent match-all)
    check_raises(ValueError,
                 lambda: db.execute("SELECT * FROM t WHERE color = 1"),
                 "unknown WHERE field raises")
    check_raises(ValueError,
                 lambda: db.execute("SELECT * FROM t WHERE amplitude = red"),
                 "non-numeric WHERE value raises")

    # real entropy observable (n=3 RX/RY+CNOT rows are mostly entangled)
    et = QuantumTable("e", n_qubits=3)
    for i in range(12):
        et.insert({"payload": f"row-{i}", "mix": [i, i + 1, i * 3]})
    ent_list = [r.entropy for r in et.rows]
    check(any(e > 1e-3 for e in ent_list),
          "at least one data-driven row is genuinely entangled (entropy>0)")
    th = 1e-3
    res2 = sql_exec(et, f"SELECT * FROM e WHERE entropy > {th:.6f}")
    check(all(rowd["entropy"] > th for rowd in res2["results"]),
          "WHERE entropy > threshold returns only high-entropy rows")
    n_sep = sum(1 for r in et.rows if r.entropy < th)
    before_del = len(et.rows)
    dres = sql_exec(et, f"DELETE FROM e WHERE entropy < {th:.6f}")
    check(dres["affected_rows"] == n_sep,
          "DELETE with a measured entropy filter removes the matching rows")
    check(len(et.rows) == before_del - n_sep,
          "rows above the threshold survive the DELETE")
    check(all(r.entropy >= th for r in et.rows),
          "surviving rows all pass the entropy filter")
    # 1-qubit rows are always separable -> '=' filter path
    ones = QuantumTable("o", n_qubits=1)
    for i in range(3):
        ones.insert({"i": i})
    dro = sql_exec(ones, "DELETE FROM o WHERE entanglement = 0")
    check(dro["affected_rows"] == 3 and len(ones.rows) == 0,
          "WHERE entanglement = 0 removes all separable 1-qubit rows")

    # row quantum gate application (real unitary)
    r0 = QuantumRow.from_data({"g": 0}, row_id=0, n_qubits=1)
    before = r0.state.amplitudes.copy()
    r0.apply_quantum_gate("H")
    check(np.abs(before - r0.state.amplitudes).max() > 1e-6,
          "H gate really changes the row state")
    r0.apply_quantum_gate("H")
    check(np.abs(before - r0.state.amplitudes).max() < 1e-9,
          "H^2 == identity on the row state")
    check_raises(ValueError, lambda: r0.apply_quantum_gate("NOT_A_GATE"),
                 "unknown gate raises")

    # measurement is a real projective collapse
    rng = np.random.default_rng(42)
    mrow = QuantumRow.from_data({"m": 7}, row_id=0, n_qubits=1, rng=rng)
    mrow.apply_quantum_gate("H")
    outcome = mrow.measure(rng=rng)
    check(outcome in (0, 1), "measure returns a classical bit")
    check(np.isclose(np.abs(mrow.amplitudes.ravel()[outcome]), 1.0, atol=1e-9),
          "after collapse the measured basis has probability ~ 1")
    second = mrow.measure(rng=rng)
    check(second == outcome, "collapsed state re-measures identically")

    # UPDATE SET gate=... via SQL
    ud = QuantumTable("u", n_qubits=3)
    ud.insert({"k": 1})
    before_u = ud.rows[0].state.amplitudes.copy()
    upd = sql_exec(ud, "UPDATE u SET gate=H")
    check(upd["affected_rows"] == 1, "UPDATE affects exactly one row")
    check(np.abs(before_u - ud.rows[0].state.amplitudes).max() > 1e-6,
          "UPDATE applies a real H gate")

    # DELETE via row_id
    dd = QuantumTable("d", n_qubits=3)
    for i in range(4):
        dd.insert({"i": i})
    n_before = len(dd.rows)
    res_del = sql_exec(dd, "DELETE FROM d WHERE row_id = 0")
    check(res_del["affected_rows"] == 1 and len(dd.rows) == n_before - 1,
          "DELETE removes the matching row")
    check(all(r.row_id != 0 for r in dd.rows), "deleted row is gone")

    # explain / drop table / transaction log
    plan = db.explain("SELECT * FROM t")
    check(isinstance(plan, str) and "Table: t" in plan, "explain returns plan")
    db.drop_table("t")
    check("t" not in db.tables, "drop_table removes the table")
    check_raises(ValueError, lambda: db.drop_table("t"), "drop missing table")
    check(len(db.transaction_log) >= 2, "transaction log grows with ops")
    check_raises(ValueError, lambda: db.execute("SELCT * FROM x"),
                 "unknown SQL verb raises")


# ============================================================================
# AdaptiveConcurrentTransmitter
# ============================================================================

def test_tx():
    print("[TX] 3-qubit repetition code over quantum_base bit-flip channel")
    check(len(ConcurrentTxConfig) == 4, "ConcurrentTxConfig keeps 4 values")

    # p = 0 -> noiseless: every packet succeeds, no correction events
    tx0 = AdaptiveConcurrentTransmitter(n_channels=4,
                                        config=ConcurrentTxConfig.ADAPTIVE,
                                        rng=np.random.default_rng(1))
    results0 = [tx0.transmit({"i": i}) for i in range(60)]
    check(all(r["success"] for r in results0), "p=0: every transmission succeeds")
    check(tx0.stats["errors_uncorrected"] == 0, "p=0: no decode errors")
    check(not any(r["error_corrected"] for r in results0),
          "p=0: no error-corrected events")
    r0 = results0[0]
    for key in ("success", "channel_id", "protocol", "latency_ms",
                "error_corrected", "packet_id"):
        check(key in r0, f"transmit result exposes {key}")

    # p = 0.2 -> majority vote lowers the error rate significantly
    tx2 = AdaptiveConcurrentTransmitter(n_channels=4, rng=np.random.default_rng(3))
    for ch in tx2.channels:
        ch["error_rate"] = 0.2
    n = 400
    for i in range(n):
        tx2.transmit({"i": i})
    err_rate = tx2.stats["errors_uncorrected"] / n
    check(err_rate < 0.15, f"post-decode error rate {err_rate:.4f} << p=0.2")
    check(err_rate < 0.7 * 0.2, "repetition code error rate drops by ~half+")
    check(tx2.stats["errors_corrected"] > 0,
          "single bit flips are corrected (majority vote)")
    check(err_rate > 0.0, "channel noise produced some decode errors")

    # determinism: identical seeds -> identical outcomes
    def run_trace(seed):
        tx = AdaptiveConcurrentTransmitter(
            n_channels=2, config=ConcurrentTxConfig.ADAPTIVE,
            error_rate=0.1, rng=np.random.default_rng(seed))
        out = []
        for i in range(100):
            r = tx.transmit({"k": i})
            out.append((r["logical_bit"], r["decoded_bit"]))
        return out
    check(run_trace(9) == run_trace(9),
          "fixed rng seed -> deterministic transmission outcomes")

    # transmit_concurrent truly parallel over independent channels
    txc = AdaptiveConcurrentTransmitter(n_channels=3, rng=np.random.default_rng(5))
    packets = [{"type": "p", "id": i} for i in range(12)]
    res = txc.transmit_concurrent(packets)
    check(len(res) == 12, "transmit_concurrent returns one result per packet")
    check(all(r["success"] for r in res), "concurrent p=0 all succeed")
    check(txc.stats["total_transmissions"] == 12, "stats count every packet")

    stats = tx0.get_stats()
    for key in ("total_transmissions", "errors_corrected", "active_channels",
                "n_channels", "config"):
        check(key in stats, f"get_stats exposes {key}")
    check(stats["config"] == "adaptive", "config value reported")
    tx0.optimize_routing()
    check(all(0.1 <= ch["bandwidth"] <= 10.0 for ch in tx0.channels),
          "optimize_routing keeps bandwidth bounded")


# ============================================================================
# QuantumContainer
# ============================================================================

def test_container():
    print("[Container] true tensor product + Bell-pair entanglement")

    # single entangled pair -> ln2 entropy, exact dimension
    c = QuantumContainer("c1", image="img:1", n_qubits=1)
    c.add_microservice("a")
    c.add_microservice("b", dependencies=["a"])
    check(c.total_qubits == 2, "two 1-qubit services -> 2 qubits total")
    check(len(c.state.amplitudes.ravel()) == 4,
          "container dimension is exactly 2^2 (no truncation)")
    check(np.isclose(np.linalg.norm(c.state.amplitudes), 1.0),
          "global state normalized after CNOT")
    check(len(c.entanglement_network) == 1, "one Bell pair recorded")
    ent = c.get_quantum_info()["entanglement_entropy"]
    check(abs(ent - LN2) < 1e-9, f"Bell pair entropy == ln2 (got {ent:.6f})")
    check(abs(c.get_quantum_info()["quantum_state_norm"] - 1.0) < 1e-9,
          "quantum_state_norm == 1")
    check(abs(c.service_entropy("a") - LN2) < 1e-9,
          "each entangled service has reduced entropy ln2")
    check(abs(c.entanglement_network[0][2] - LN2) < 1e-9,
          "network tuple carries the real entanglement measure")

    # two disjoint pairs -> 2*ln2
    c2 = QuantumContainer("c2", n_qubits=1)
    c2.add_microservice("s1")
    c2.add_microservice("s2", dependencies=["s1"])
    c2.add_microservice("s3")
    c2.add_microservice("s4", dependencies=["s3"])
    check(c2.total_qubits == 4, "four services -> 4 qubits")
    ent2 = c2.get_quantum_info()["entanglement_entropy"]
    check(abs(ent2 - 2 * LN2) < 1e-9,
          f"two disjoint Bell pairs -> 2 ln2 (got {ent2:.6f})")

    # snapshot = deep copy; restore truly restores the state
    c3 = QuantumContainer("c3", n_qubits=1)
    c3.add_microservice("api")
    c3.add_microservice("auth", dependencies=["api"])
    original = c3.state.amplitudes.copy()
    snap_id = c3.take_snapshot(tag="v1")
    check(snap_id == "snap_0", "snapshot id is deterministic")
    check(len(c3.snapshots) == 1, "snapshot appended")
    check("snapshot_id" in c3.snapshots[0], "snapshot record has snapshot_id")
    c3.state.x(0)          # mutate the global state
    c3.state.h(1)
    check(np.abs(c3.state.amplitudes - original).max() > 1e-6,
          "state really changed after mutation")
    restored = c3.restore_snapshot(snap_id)
    check(isinstance(restored, dict) and restored["snapshot_id"] == snap_id,
          "restore_snapshot returns the snapshot record")
    check(np.allclose(c3.state.amplitudes, original, atol=1e-12),
          "restore_snapshot truly restores the global state")
    check(abs(c3.get_quantum_info()["entanglement_entropy"] - LN2) < 1e-9,
          "entanglement restored after restore")
    check_raises(ValueError, lambda: c3.restore_snapshot("snap_99"),
                 "unknown snapshot raises")

    # per-service qubit budget > 1 and metadata attribute
    c4 = QuantumContainer("c4", image="x", n_qubits=2)
    check(c4.metadata == {}, "metadata attribute available")
    c4.metadata["team"] = "alpha"
    c4.add_microservice("front")
    check(c4.total_qubits == 2 and len(c4.state.amplitudes.ravel()) == 4,
          "2-qubit micro-service -> dim 4 global state")
    c4.add_microservice("back", dependencies=["front"])
    check(abs(c4.service_entropy("front") - LN2) < 1e-9,
          "2-qubit services give ln2 when one Bell pair entangles them")
    info4 = c4.get_quantum_info()
    for key in ("container_id", "n_microservices", "n_entanglements",
                "entanglement_entropy", "quantum_state_norm"):
        check(key in info4, f"get_quantum_info exposes {key}")
    check(info4["container_id"] == "c4" and info4["n_microservices"] == 2,
          "container info fields correct")


# ============================================================================
# QuantumVersionControl
# ============================================================================

def test_vc():
    print("[VC] immutable snapshots, real checkout restore, superposition merge")
    r = QuantumVersionControl(repo_name="vr", n_qubits=3)
    check(r.repo_name == "vr" and r.current_branch == "main",
          "repo initialises on main")
    cid1 = r.commit("first commit", author="rain")
    check(isinstance(cid1, str) and len(cid1) == 16, "commit id is a hash str")
    check(r.branches["main"] == cid1 and len(r.commits) == 1,
          "branch tip points to the new commit")

    # commit stores an immutable deep copy
    committed_state = r.commits[0]["state"].amplitudes.copy()
    r.state.x(0)
    check(np.array_equal(r.commits[0]["state"].amplitudes, committed_state),
          "commit snapshot is unaffected by later worktree mutation")
    check(np.abs(r.state.amplitudes - committed_state).max() > 1e-9,
          "worktree state changed after commit")

    # checkout truly restores the committed state (复原)
    r.checkout("main")
    check(np.allclose(r.state.amplitudes, committed_state, atol=1e-12),
          "checkout restores the committed quantum state (复原)")
    check_raises(ValueError, lambda: r.checkout("nope"), "unknown branch raises")

    # deterministic content-derived commit ids
    r2 = QuantumVersionControl(repo_name="vr", n_qubits=3)
    cid2 = r2.commit("first commit", author="rain")
    check(cid2 == cid1, "identical content -> identical deterministic commit id")
    r3 = QuantumVersionControl(repo_name="vr", n_qubits=3)
    cid3 = r3.commit("other commit", author="rain")
    check(cid3 != cid1, "different content -> different commit id")

    # branch + divergence + merge (superposition)
    repo = QuantumVersionControl("merge_repo", n_qubits=3)
    id_a = repo.commit("A", author="rain")          # state |000>
    state_a = repo.commits[-1]["state"].amplitudes.copy()
    repo.branch("feat")
    check("feat" in repo.branches, "branch created")
    repo.checkout("feat")
    repo.state.x(1)                                  # -> |010>
    id_b = repo.commit("B", author="rain")
    state_b = repo.commits[-1]["state"].amplitudes.copy()
    check(repo.commits[-1]["branch"] == "feat", "commit recorded on feat")
    repo.checkout("main")                            # back to |000>
    check(np.allclose(repo.state.amplitudes, state_a, atol=1e-12),
          "checkout to main restores main tip state")
    merge_id = repo.merge("feat")
    merged_amps = repo.commits[-1]["state"].amplitudes
    expected = (state_a + state_b)
    expected = expected / np.linalg.norm(expected)
    check(np.allclose(merged_amps, expected, atol=1e-9),
          "merge state == normalized superposition (a+b)/||a+b||")
    check(repo.commits[-1]["branch"] == "main",
          "merge commit lands on the current branch")
    check(repo.branches["main"] == merge_id, "main tip advanced to merge")
    check(np.allclose(repo.state.amplitudes, merged_amps, atol=1e-9),
          "worktree reflects merged superposition")

    # log filters by the current branch (feat commits excluded on main)
    main_ids = [c["commit_id"] for c in repo.log(100)]
    check(id_b not in main_ids, "log on main excludes feat-only commit B")
    check(id_a in main_ids and merge_id in main_ids,
          "log on main contains A and the merge commit")
    check(all("state" not in c for c in repo.log(100)),
          "log entries stay lightweight (no raw state objects)")
    repo.checkout("feat")
    feat_ids = [c["commit_id"] for c in repo.log(100)]
    check(id_b in feat_ids, "log on feat contains the feat commit B")
    check(id_a not in feat_ids and merge_id not in feat_ids,
          "branch-filtered log on feat excludes main-only commits")
    repo.checkout("main")
    check_raises(ValueError, lambda: repo.merge("main"),
                 "cannot merge a branch into itself")

    # push
    n1 = repo.push()
    check(n1 == len(repo.commits), "push moves every pending commit")
    check(len(repo.remote_commits) == len(repo.commits),
          "remote_commits mirrors local history")
    check(repo.push() == 0, "second push has nothing pending")
    check_raises(ValueError, lambda: repo.branch("feat"), "duplicate branch")

    # vc attrs used by the bridge stats
    stats_attrs = (repo.repo_name, len(repo.commits), len(repo.branches),
                   repo.current_branch, len(repo.remote_commits))
    check(all(isinstance(a, (str, int)) for a in stats_attrs),
          "bridge stats attributes present")


# ============================================================================
# QuantumDataProtocol
# ============================================================================

def test_protocol():
    print("[Protocol] L2 framing + CRC32 + reliable transmission")
    p = QuantumDataProtocol()
    payload = {"type": "inference", "values": [1.0, 2.0, 3.0], "ok": True}
    packet = p.encode(payload)
    for key in ("packet_id", "L7_app", "L6_presentation", "L2_frame", "crc32"):
        check(key in packet, f"encoded packet exposes {key}")
    check("crc32" in packet["L2_frame"] and "frame_b64" in packet["L2_frame"],
          "L2 frame carries CRC32 and frame bytes")
    packet2 = p.encode(payload)
    check(packet2["packet_id"] == packet["packet_id"],
          "identical payload -> identical packet_id")
    check(p.encode({"other": 1})["packet_id"] != packet["packet_id"],
          "different payload -> different packet_id")

    # default channel is noiseless
    tx = p.transmit(packet)
    check(tx["success"] is True, "noiseless transmit succeeds")
    check(tx["attempts"] == 1, "noiseless transmit takes one attempt")
    for key in ("session_id", "attempts", "packet_id"):
        check(key in tx, f"tx result exposes {key}")
    check(p.stats["packets_sent"] == 1 and p.stats["packets_received"] == 1,
          "send/receive counters increment")

    # receive decodes back to the L7 payload
    got = p.receive(packet)
    check(got == payload, "receive returns the original L7 payload")

    # round trip through the delivered packet from transmit
    txr = p.transmit(packet)
    got2 = p.receive(txr["packet"])
    check(got2 == payload, "transmitted packet decodes identically")

    # CRC catches corruption (flip one frame byte, keep stored CRC)
    bad = copy.deepcopy(packet)
    frame = bytearray(base64.b64decode(bad["L2_frame"]["frame_b64"]))
    frame[len(frame) // 2] ^= 0x01
    bad["L2_frame"]["frame_b64"] = base64.b64encode(bytes(frame)).decode("ascii")
    check_raises(ValueError, lambda: p.receive(bad),
                 "CRC32 detects a corrupted frame")

    # injected drop -> MAX_RETRIES_EXCEEDED
    pd = QuantumDataProtocol(drop_rate=1.0, max_retries=3,
                             rng=np.random.default_rng(0))
    pd_tx = pd.transmit(packet)
    check(pd_tx["success"] is False, "permanent drop -> transmission fails")
    check(pd_tx.get("error") == "MAX_RETRIES_EXCEEDED",
          "failure carries MAX_RETRIES_EXCEEDED")
    check(pd.stats["errors"] == 3 and pd.stats["retransmissions"] == 2,
          "drop attempts counted as errors + retransmissions")

    # injected bit flips trigger retransmission, eventually delivered
    pf = QuantumDataProtocol(bit_flip_rate=0.004, max_retries=4,
                             rng=np.random.default_rng(11))
    ok = [pf.transmit(packet) for _ in range(40)]
    check(all(r["success"] for r in ok),
          "flip noise is overcome by CRC retransmission")
    check(pf.stats["retransmissions"] > 0,
          "damaged packets triggered real retransmissions")
    check(pf.stats["errors"] > 0, "damage events counted as errors")

    # reliability / layer status / stats reset (bridge reset pattern)
    st = pf.get_stats()
    check("reliability" in st and "layer_status" in st, "get_stats complete")
    check(0.0 <= st["reliability"] <= 1.0, "reliability in [0,1]")
    check(len(st["layer_status"]) == 7, "7 protocol layers reported")
    pf.stats = {"packets_sent": 0, "packets_received": 0,
                "errors": 0, "retransmissions": 0}
    pf.transmit(packet)
    check(pf.stats["packets_sent"] == 1,
          "bridge-style stats reset keeps counters working")


# ============================================================================

def main():
    test_quantum_sql()
    test_tx()
    test_container()
    test_vc()
    test_protocol()
    print()
    print(f"PASSED {_PASS} assertions across 5 classes (quantum_comm)")


if __name__ == "__main__":
    main()
