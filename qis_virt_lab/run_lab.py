"""run_lab.py — 真核 × quantum base 联动虚拟化 lab (总入口)

跑法:  cd workspace root && python qis_virt_lab/run_lab.py
产出:  qis_virt_lab/lab_results.json + 控制台分段证据
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from truecore import TrueCore, lir_to_cru, CRU_FAM  # noqa: E402
from qbase import QuantumBase  # noqa: E402
from qchain import VirtualPcuPool, QisChain, LirOp  # noqa: E402
from circuits import (  # noqa: E402
    bell_circuit, kuramoto_wave_circuit, core18_circuit,
)
from weave_summer_os.drivers.rtl_driver import RTLOp  # noqa: E402
from encodelab import EncodeLab  # noqa: E402

OUT = Path(__file__).resolve().parent / "lab_results.json"
REPORT = []


def sec(title: str) -> None:
    REPORT.append("")
    REPORT.append("=" * 72)
    REPORT.append(title)
    REPORT.append("=" * 72)


def main() -> int:
    # ── 0. 真核引擎 (最优形式: qis_top 默认; cru_chip 探测) ──────────────
    sec("0. 真核引擎 (qis_top 默认; cru_chip 全芯片探测)")
    core = TrueCore(engine="qis_top")
    st = core.status()
    print("[truecore]", json.dumps(st, ensure_ascii=False))
    REPORT.append("[truecore] " + json.dumps(st, ensure_ascii=False))

    sec("0b. cru_chip 全芯片 (可选探测, 失败不阻塞)")
    cru = TrueCore._probe_cru_chip()
    print("[cru_chip]", json.dumps(cru, ensure_ascii=False)[:400])
    REPORT.append("[cru_chip] " + json.dumps(cru, ensure_ascii=False)[:400])

    # ── 1. quantum base 联动: Bell 电路 (GATE 域) ───────────────────────
    sec("1. quantum base (QTM) × 电路控制: Bell 态")
    base = QuantumBase(qubits=256)
    bell = bell_circuit()
    print("[bell] ops:", bell.describe())
    before = base.probe()
    print("[bell] before:", json.dumps(before, ensure_ascii=False))
    after = bell.run_base(base)
    print("[bell] after :", json.dumps(after, ensure_ascii=False))
    REPORT.append("[bell] ops: " + bell.describe())
    REPORT.append("[bell] after: " + json.dumps(after, ensure_ascii=False))

    # ── 2. 虚拟化: 在单个物理真核上创建 16 个虚拟 PCU + QIS 链 ──────────
    sec("2. 虚拟化: VirtualPcuPool(16) × QIS 链 on 真核")
    pool = VirtualPcuPool(total=16, engine="qis_top")
    # 链 A: OS 波域微内核 (Rust qslc 同语义)
    chain_a = kuramoto_wave_circuit(seed=7).to_chain("os_wave_kernel", domain="kernel")
    # 链 B: 18 条真核基线
    chain_b = core18_circuit().to_chain("core18", domain="system")
    # 链 C: 迷你链 (QQ→QFT→QWT→WPOOL→BARRIER)
    chain_c = QisChain("mini_qq_qft", [
        LirOp(RTLOp.QQ, 1, 0, 0, 16),
        LirOp(RTLOp.QFT, 2, 1, 0, 0),
        LirOp(RTLOp.QWT, 3, 2, 0, 0),
        LirOp(RTLOp.WPOOL, 4, 3, 0, 2),
    ], domain="user")
    pool.attach(0, chain_a)
    pool.attach(1, chain_b)
    pool.attach(2, chain_c)
    for i in range(3):
        print("[chain]", pool.pcus[i].chain.stats())
        REPORT.append("[chain] " + json.dumps(pool.pcus[i].chain.stats(), ensure_ascii=False))

    # 两轮调度 (每轮 = 每链一次真核执行)
    r1 = pool.schedule_round()
    r2 = pool.schedule_round()
    for row in r1:
        print("[rtl round1]", json.dumps(row, ensure_ascii=False))
    REPORT.append("[rtl round1] " + json.dumps(r1, ensure_ascii=False))
    summary = pool.summary()
    print("[pool]", json.dumps(summary, ensure_ascii=False))
    REPORT.append("[pool] " + json.dumps(summary, ensure_ascii=False))

    # ── 3. 编码 lab ─────────────────────────────────────────────────────
    sec("3. 编码 lab (QSL → qslc → .qis2 → loader → 真核)")
    lab = EncodeLab(core)
    rows = []
    rows.append(lab.e1_qsl_roundtrip("wavelab", [
        ("QQ", 7), ("QFT", 0), ("QWT", 0), ("WATT", 8),
        ("MSP", 5), ("MRT", 0), ("MAC", 64), ("MMA", 0), ("TTC", 0),
    ], seed=7))
    rows.append(lab.e2_direct_chain(chain_c))
    rows.append(lab.e2_direct_chain(chain_b))
    print(lab.table(rows))
    REPORT.append(lab.table(rows))
    for r in rows:
        if "decoded" in r:
            print("[decode]", r["name"], r["decoded"])
            REPORT.append("[decode] " + r["name"] + " " + json.dumps(r["decoded"], ensure_ascii=False))
        if "rtl_res" in r:
            print("[rtl]", r["name"], json.dumps(r["rtl_res"], ensure_ascii=False))
            REPORT.append("[rtl] " + r["name"] + " " + json.dumps(r["rtl_res"], ensure_ascii=False))
        if r.get("compile_rc") not in (None, 0):
            print("[compile-fail]", r.get("name"), r.get("compile_tail", "")[:300])

    # ── 2b. cru_chip 可装载程序芯片 harness ─────────────────────────
    sec("2b. cru_chip 可装载程序 harness (tb_cru_prog.v)")
    core_cru = TrueCore(engine="cru_prog")
    print("[cru_prog]", json.dumps(core_cru.status(), ensure_ascii=False)[:300])
    REPORT.append("[cru_prog] " + json.dumps(core_cru.status(), ensure_ascii=False)[:300])
    cru_rows = []
    for chain in (chain_a, chain_b, chain_c):
        mapped, stripped = [], []
        for o in chain.ops:
            if o.op in CRU_FAM:
                mapped.append(lir_to_cru(o.op, o.rd, o.rs1, o.rs2, o.imm))
            else:
                stripped.append(o.name())
        res = core_cru.run_cru_program(mapped)
        res["chain"] = chain.name
        res["mapped_insts"] = len(mapped)
        res["stripped"] = stripped
        cru_rows.append(res)
        print("[cru_prog run]", json.dumps({k: res[k] for k in ("chain", "mapped_insts", "n_insts", "cycles", "fails", "final") if k in res}, ensure_ascii=False))
        REPORT.append("[cru_prog run] " + json.dumps(res, ensure_ascii=False)[:600])

    # ── 2c. 配额/优先级/barrier 感知调度 (qis_top 引擎) ──────────────
    sec("2c. 升级调度: 配额 × 优先级 × barrier 感知 (3 轮)")
    pool2 = VirtualPcuPool(total=8, engine="qis_top")
    from qchain import QisChain as QC

    def mk(name, ops, **policy):
        return QC(name, ops, **policy)

    grp_a1 = mk("grpA_wave", kuramoto_wave_circuit(seed=7).wave_chain_ops(),
                priority=3, quota_cycles=40, barrier_group="syncA")
    grp_a2 = mk("grpA_core18", core18_circuit().wave_chain_ops(),
                priority=1, quota_cycles=40, barrier_group="syncA")
    grp_b1 = mk("grpB_long", kuramoto_wave_circuit(seed=3).wave_chain_ops(),
                priority=2, quota_cycles=10, barrier_group="syncB")
    grp_b2 = mk("grpB_short", [LirOp(RTLOp.QQ, 1, 0, 0, 5), LirOp(RTLOp.QFT, 2, 1, 0, 0)],
                priority=1, quota_cycles=10, barrier_group="syncB")
    solo_mini = mk("solo_mini_q30", chain_c.ops, priority=2, quota_cycles=30)
    solo_core = mk("solo_core_q25", chain_b.ops, priority=1, quota_cycles=25)
    solo_starved = mk("solo_starved_q5", chain_a.ops, priority=0, quota_cycles=5)
    pool2.attach(0, grp_a1); pool2.attach(1, grp_a2)
    pool2.attach(2, grp_b1); pool2.attach(3, grp_b2)
    pool2.attach(4, solo_mini); pool2.attach(5, solo_core); pool2.attach(6, solo_starved)
    for _ in range(3):
        rows = pool2.schedule_aware_round()
        for row in rows:
            if row.get("barrier_event"):
                print("[aware]", json.dumps(row, ensure_ascii=False))
                REPORT.append("[aware] " + json.dumps(row, ensure_ascii=False))
            else:
                print("[aware]", row.get("chain"), "cost=", row.get("cost"))
    aware_summary = pool2.summary()
    for p in aware_summary["pcu"]:
        print("[aware pcu]", json.dumps(p, ensure_ascii=False))
        REPORT.append("[aware pcu] " + json.dumps(p, ensure_ascii=False))

    # 自检断言 (evidence)
    checks = []
    sA = [p for p in aware_summary["pcu"] if p["barrier_group"] == "syncA"]
    checks.append(("syncA 每轮会合且 3 轮全释放",
                   all(p["barrier_arrived"] == 3 for p in sA) and
                   len([1 for r in pool2.results if r.get("group") == "syncA" and r.get("released")]) == 3))
    sB = [p for p in aware_summary["pcu"] if p["barrier_group"] == "syncB"]
    long_b = [p for p in sB if p["chain"] == "grpB_long"][0]
    checks.append(("syncB: 长链配额 10 < 成本 15 → 第 2/3 轮缺席 (waited=2)", long_b["waited"] == 2))
    mini_p = [p for p in aware_summary["pcu"] if p["chain"] == "solo_mini_q30"][0]
    checks.append(("solo_mini 配额 30 → 每轮 3 次 (9×3=27), 3 轮共 9 次", mini_p["runs"] == 9))
    starved_p = [p for p in aware_summary["pcu"] if p["chain"] == "solo_starved_q5"][0]
    checks.append(("solo_starved 配额 5 < 成本 15 → 首轮放行后跳过 2 轮 (skipped=2)", starved_p["skipped"] == 2))
    for name, ok in checks:
        print("[check]", "OK " if ok else "FAIL", name)
        REPORT.append(("[check] " if ok else "[check-FAIL] ") + name)

    # ── 4. 汇总 ────────────────────────────────────────────────────────
    results = {
        "engine": st,
        "cru_chip": cru,
        "cru_prog": cru_rows,
        "aware_sched": {"rounds": 3, "pcu": aware_summary["pcu"], "checks": dict(checks)},
        "bell_after": after,
        "pool": summary,
        "encode_lab": rows,
    }
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[saved]", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())