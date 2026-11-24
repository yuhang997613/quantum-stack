"""qchain.py — 虚拟 PCU × QIS 链 (真核上虚拟化)

- LirOp: 与 RTL 真核同口径的指令 (op/rd/rs1/rs2/imm, 见 rtl_driver.pack_inst).
- QisChain: 有序指令链 (名字/域/量子需求) + words() (RTL 词, 自动 HLT trailer).
- VirtualPcu: 虚拟 PCU (id/链/累计真实 cycles/halted/运行次数).
- VirtualPcuPool: 在单个物理真核上时分复用 N 个虚拟 PCU:
    每个调度轮次把各链的 words 交给 TrueCore 执行 (真实 RTL cycles),
    按虚拟配额记账 — 物理真核 1 条流水线, 虚拟化出 N 条 PCU/QIS 链.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from weave_summer_os.drivers.rtl_driver import RTLBackend, RTLOp  # noqa: E402

from truecore import TrueCore  # noqa: E402


class LirOp:
    __slots__ = ("op", "rd", "rs1", "rs2", "imm")

    def __init__(self, op: int, rd: int = 0, rs1: int = 0, rs2: int = 0, imm: int = 0):
        self.op = op
        self.rd = rd
        self.rs1 = rs1
        self.rs2 = rs2
        self.imm = imm

    def word(self) -> int:
        return RTLBackend.pack_inst(self.op, self.rd, self.rs1, self.rs2, self.imm)

    def name(self) -> str:
        return OP_NAMES.get(self.op, f"0x{self.op:02X}")

    def __repr__(self):
        return f"LirOp({self.name()}, rd={self.rd}, rs1={self.rs1}, rs2={self.rs2}, imm={self.imm})"


OP_NAMES = {
    RTLOp.QQ: "QQ", RTLOp.QFT: "QFT", RTLOp.QWT: "QWT", RTLOp.QENT: "QENT",
    RTLOp.WCONV: "WCONV", RTLOp.WATT: "WATT", RTLOp.WPOOL: "WPOOL", RTLOp.WNORM: "WNORM",
    RTLOp.MSP: "MSP", RTLOp.MRT: "MRT", RTLOp.MAC: "MAC", RTLOp.MMA: "MMA",
    RTLOp.TTC: "TTC", RTLOp.TTM: "TTM", RTLOp.TTQ: "TTQ",
    RTLOp.POP_POE: "POP_POE", RTLOp.POP_PTR: "POP_PTR", RTLOp.POP_PQC: "POP_PQC",
    RTLOp.EMQ_RABI: "EMQ_RABI", RTLOp.EMQ_CPMG: "EMQ_CPMG",
    RTLOp.BEQ: "BEQ", RTLOp.BNE: "BNE", RTLOp.JMP: "JMP", RTLOp.JAL: "JAL",
    RTLOp.LD: "LD", RTLOp.ST: "ST",
    RTLOp.BARRIER: "BARRIER", RTLOp.NOP: "NOP", RTLOp.HLT: "HLT",
}


def qq(imm: int = 0) -> LirOp:
    return LirOp(RTLOp.QQ, 1, 0, 0, imm)


def wave(op, rd: int, rs1: int, imm: int = 0) -> LirOp:
    return LirOp(op, rd, rs1, 0, imm)


def barrier() -> LirOp:
    return LirOp(RTLOp.BARRIER)


def hlt() -> LirOp:
    return LirOp(RTLOp.HLT)


class QisChain:
    """QIS 链: 有序 LIR 指令 + 元数据.

    调度策略字段 (配额/优先级/barrier 感知):
      priority      — 0..3, 越高越先服务 (同配额下决定顺序/抢占序);
      quota_cycles  — 每轮预算 cycles (None = 不限); 超过预算则本轮跳过 (waited++);
      barrier_group — 组名: 同组链形成势垒会合, 每轮全部成员各执行 1 次才放行
                       (模拟多 PCU barrier_cnt 语义的虚拟化);
      cost_cycles   — 可选预估值; 缺省用上一次真实 RTL cycles (首轮放行一次).
    """

    def __init__(self, name: str, ops: list, domain: str = "user",
                 quantum_required: bool = False, meta: dict = None,
                 priority: int = 2, quota_cycles: int = None,
                 barrier_group: str = None, cost_cycles: int = None):
        self.name = name
        self.ops = list(ops)
        self.domain = domain
        self.quantum_required = quantum_required
        self.meta = meta or {}
        self.priority = priority
        self.quota_cycles = quota_cycles
        self.barrier_group = barrier_group
        self.cost_cycles = cost_cycles
        self.has_barrier = any(o.op == 0xF0 for o in ops)

    def words(self) -> list:
        ws = [o.word() for o in self.ops]
        # HLT trailer (真核停止)
        if not ws or ws[-1] != RTLBackend.pack_inst(RTLOp.HLT, 0, 0, 0, 0):
            ws.append(RTLBackend.pack_inst(RTLOp.HLT, 0, 0, 0, 0))
        return ws

    def text(self) -> str:
        return " | ".join(o.name() for o in self.ops)

    def stats(self) -> dict:
        return {
            "chain": self.name,
            "instructions": len(self.ops),
            "bytes": len(self.words()) * 4,
            "ops": self.text(),
        }


class VirtualPcu:
    """虚拟 PCU: 分时复用物理真核的单条流水线."""

    def __init__(self, vpc_id: int):
        self.vpc_id = vpc_id
        self.chain = None
        self.cycles = 0
        self.runs = 0
        self.halted = False
        self.last = {}

    def attach(self, chain: QisChain) -> None:
        self.chain = chain
        self.cycles = 0
        self.runs = 0
        self.halted = False
        self.ever_run = False
        self.last_cost = chain.cost_cycles or 0
        self.round_cycles = 0
        self.skipped = 0       # 配额不足被跳过轮次
        self.waited = 0        # barrier 组未会合等待轮次
        self.barrier_arrived = 0

    def snapshot(self) -> dict:
        return {
            "vpc": self.vpc_id,
            "chain": self.chain.name if self.chain else None,
            "cycles": self.cycles,
            "runs": self.runs,
            "halted": self.halted,
            "priority": self.chain.priority if self.chain else None,
            "quota_cycles": self.chain.quota_cycles if self.chain else None,
            "barrier_group": self.chain.barrier_group if self.chain else None,
            "skipped": self.skipped,
            "waited": self.waited,
            "barrier_arrived": self.barrier_arrived,
            "last": self.last,
        }


class VirtualPcuPool:
    """在单个真核引擎上虚拟化 N 个 PCU/QIS 链 (时分复用, 真实 cycles 记账)."""

    def __init__(self, total: int = 16, engine: str = "qis_top"):
        self.total = total
        self.engine = engine
        self.core = TrueCore(engine=engine)
        self.pcus = [VirtualPcu(i) for i in range(total)]
        self.round = 0
        self.results = []

    def attach(self, vpc_id: int, chain: QisChain) -> None:
        self.pcus[vpc_id].attach(chain)

    def schedule_round(self) -> list:
        """一轮调度: 所有已挂链的虚拟 PCU 依次在物理真核上执行真实 cycles."""
        out = []
        for pcu in self.pcus:
            if pcu.chain is None:
                continue
            res = self.core.run_words(pcu.chain.words())
            pcu.cycles += int(res.get("cycles", 0))
            pcu.runs += 1
            pcu.halted = res.get("halted") == 1
            pcu.last = res
            out.append({"vpc": pcu.vpc_id, "chain": pcu.chain.name, **res})
        self.round += 1
        self.results.extend(out)
        return out

    def _run_once(self, pcu: VirtualPcu) -> dict:
        res = self.core.run_words(pcu.chain.words())
        cost = int(res.get("cycles", 0))
        pcu.cycles += cost
        pcu.runs += 1
        pcu.ever_run = True
        pcu.last_cost = cost
        pcu.round_cycles += cost
        pcu.halted = res.get("halted") == 1
        pcu.last = res
        return {"vpc": pcu.vpc_id, "chain": pcu.chain.name, "priority": pcu.chain.priority,
                "cost": cost, **res}

    def schedule_aware_round(self) -> dict:
        """配额/优先级/barrier 感知轮次.

        规则:
          1) barrier 组优先: 同组链每轮各执行 1 次 (会合); 全部到达后 barrier_arrived
             记为该组当前轮, 组未齐时成员 waited++ (虚拟多 PCU 同步语义);
          2) 非组链按 priority 降序; 链在预算内可多轮执行
             (round_cycles + last_cost <= quota_cycles); 首轮无成本估计时放行一次;
          3) 超预算链本轮跳过并 skipped++.
        """
        attached = [p for p in self.pcus if p.chain is not None]
        # 先清理上轮 round_cycles
        for p in attached:
            p.round_cycles = 0
        rows = []
        groups = {}
        for p in attached:
            g = p.chain.barrier_group or f"__solo_{p.vpc_id}"
            groups.setdefault(g, []).append(p)
        for gname in sorted(groups, key=lambda g: g.startswith("__solo_")):
            members = sorted(groups[gname], key=lambda p: (-p.chain.priority, p.vpc_id))
            if not gname.startswith("__solo_"):
                # barrier 会合: 成员可跑则本轮各执行 1 次;
                # 成员配额 < 单次成本 -> 缺席 (waited++), 组不释放 (虚拟多 PCU 同步)
                arrived = 0
                for pcu in members:
                    quota = pcu.chain.quota_cycles
                    allowed = (not pcu.ever_run) or quota is None or pcu.last_cost <= quota
                    if not allowed:
                        pcu.waited += 1
                        continue
                    row = self._run_once(pcu)
                    pcu.barrier_arrived += 1
                    arrived += 1
                    rows.append({**row, "group": gname, "barrier": 1})
                released = arrived == len(members) and arrived > 0
                rows.append({"group": gname, "members": len(members),
                             "barrier_arrived": arrived, "released": released,
                             "barrier_event": True})
            else:
                for pcu in members:
                    while True:
                        quota = pcu.chain.quota_cycles
                        if quota is not None and pcu.ever_run \
                                and pcu.round_cycles + pcu.last_cost > quota:
                            pcu.skipped += 1
                            break
                        row = self._run_once(pcu)
                        rows.append({**row, "group": None, "barrier": 0})
                        if quota is None:
                            break  # 无配额 = 每轮 1 次 (round-robin 基线)
                        if pcu.round_cycles >= quota:
                            break
                        if pcu.runs > 256:
                            break
        self.round += 1
        self.results.extend(rows)
        return rows

    def summary(self) -> dict:
        return {
            "engine": self.engine,
            "virtual_pcus": self.total,
            "attached": sum(1 for p in self.pcus if p.chain is not None),
            "rounds": self.round,
            "pcu": [p.snapshot() for p in self.pcus if p.chain is not None],
        }