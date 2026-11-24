#!/usr/bin/env python3
"""
PEMQT v3 - QIS 指令性能映射 (v3.0 快照 29 条; SSOT qis_pkg.vh v3.3 = 45 条 / 12 功能族)
29 QIS Instructions PEMQT Performance Mapping (v3.0 snapshot)

═══════════════════════════════════════════════════════════════════
v3.0 完整 29 条指令 (9 族), 严格对齐 qis_pkg.vh 操作码:
注: v3.3 SSOT 为 45 条 / 12 功能族 (v3.0 之后新增 SCALAR 4 + SEC 6 + HYBRID 6), 本文件为 v3.0 快照

[1] QOP 量子运算     × 4  (0x00-0x0C)
[2] WOP 波算子       × 4  (0x10-0x1C)
[3] MOP 矩阵/MoE     × 4  (0x20-0x2C)
[4] TOP 熵隧穿       × 3  (0x30-0x38)
[5] POP 光子操作     × 3  (0x40-0x48)
[6] EMQ 电磁量子     × 2  (0x50-0x54)
[7] BRH 分支跳转     × 4  (0x60-0x6C)
[8] LSU 加载存储     × 2  (0x70-0x74)
[9] SYS 系统         × 3  (0xF0-0xFF)

每条指令给出 4 维性能 + 5 域权重:
    - 延迟 ns    (@1GHz: 1周期 = 1ns, 对齐 RTL LAT_xxx)
    - 能量 fJ
    - 失真 %     (PEMQT 5 域耦合导致的精度损失)
    - 温升 K
    - 5域权重    P(光子)/E(电子)/M(磁畴)/Q(量子)/Th(热)
═══════════════════════════════════════════════════════════════════
"""

import sys, os, json
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import math
from typing import Dict, List
from dataclasses import dataclass, field, asdict

sys.path.insert(0, ".")


# ═══════════════════════════════════════════════════════════════
# 29 条 QIS 指令 (v3.0 快照; v3.3 SSOT 共 45 条) 的 PEMQT 性能模型 (严格对齐 qis_pkg.vh)
# ═══════════════════════════════════════════════════════════════

@dataclass
class InstructionPerf:
    """单条 QIS 指令的 PEMQT 性能"""
    opcode: str             # 16进制编码
    mnemonic: str           # 助记符
    family: str             # QOP/WOP/MOP/TOP/POP/EMQ/BRH/LSU/SYS
    description: str        # 物理含义
    latency_ns: float       # 延迟 (@1GHz: ns = 周期数)
    energy_fj: float        # 能量 (fJ)
    distortion_pct: float   # 失真 (%)
    delta_t_k: float        # 温升 (K)
    pemqt_5d: Dict          # 5 域物理映射权重 {P,E,M,Q,Th}


# ── QOP 量子运算 (4条) ──
QOP_4 = [
    InstructionPerf("0x00", "QQ", "QOP", "(a*b)+(a*imm) 双乘量子四元",
                    3.0, 850.0, 0.5, 0.12,
                    {"P": 0.0, "E": 0.30, "M": 0.40, "Q": 0.25, "Th": 0.05}),
    InstructionPerf("0x04", "QFT", "QOP", "量子傅里叶变换",
                    8.0, 2400.0, 1.2, 0.38,
                    {"P": 0.0, "E": 0.35, "M": 0.20, "Q": 0.40, "Th": 0.05}),
    InstructionPerf("0x08", "QWT", "QOP", "量子小波 (Gray 编码+乘)",
                    6.0, 1800.0, 0.8, 0.28,
                    {"P": 0.0, "E": 0.30, "M": 0.30, "Q": 0.35, "Th": 0.05}),
    InstructionPerf("0x0C", "QENT", "QOP", "量子纠缠 (XOR)",
                    2.0, 480.0, 0.2, 0.05,
                    {"P": 0.0, "E": 0.20, "M": 0.50, "Q": 0.25, "Th": 0.05}),
]

# ── WOP 波算子 (4条) ──
WOP_4 = [
    InstructionPerf("0x10", "WCONV", "WOP", "波卷积",
                    4.0, 1200.0, 0.6, 0.18,
                    {"P": 0.15, "E": 0.25, "M": 0.30, "Q": 0.20, "Th": 0.10}),
    InstructionPerf("0x14", "WATT", "WOP", "波注意力 (8-bit 复数乘)",
                    8.0, 2400.0, 1.0, 0.36,
                    {"P": 0.10, "E": 0.30, "M": 0.25, "Q": 0.25, "Th": 0.10}),
    InstructionPerf("0x18", "WPOOL", "WOP", "波池化 (max 模)",
                    3.0, 600.0, 0.3, 0.10,
                    {"P": 0.10, "E": 0.20, "M": 0.30, "Q": 0.30, "Th": 0.10}),
    InstructionPerf("0x1C", "WNORM", "WOP", "波归一化",
                    2.0, 500.0, 0.2, 0.08,
                    {"P": 0.10, "E": 0.20, "M": 0.30, "Q": 0.30, "Th": 0.10}),
]

# ── MOP 矩阵/MoE (4条) ──
MOP_4 = [
    InstructionPerf("0x20", "MSP", "MOP", "矩阵分片",
                    5.0, 1500.0, 0.4, 0.22,
                    {"P": 0.0, "E": 0.25, "M": 0.40, "Q": 0.25, "Th": 0.10}),
    InstructionPerf("0x24", "MRT", "MOP", "MoE 路由",
                    4.0, 1200.0, 0.4, 0.20,
                    {"P": 0.0, "E": 0.30, "M": 0.35, "Q": 0.25, "Th": 0.10}),
    InstructionPerf("0x28", "MAC", "MOP", "矩阵乘加",
                    12.0, 3600.0, 0.6, 0.45,
                    {"P": 0.0, "E": 0.30, "M": 0.35, "Q": 0.25, "Th": 0.10}),
    InstructionPerf("0x2C", "MMA", "MOP", "矩阵乘累 (复数)",
                    16.0, 4800.0, 0.8, 0.60,
                    {"P": 0.0, "E": 0.30, "M": 0.30, "Q": 0.30, "Th": 0.10}),
]

# ── TOP 熵隧穿 (3条) ──
TOP_3 = [
    InstructionPerf("0x30", "TTC", "TOP", "熵隧穿 (写入)",
                    4.0, 1500.0, 0.5, 0.25,
                    {"P": 0.0, "E": 0.40, "M": 0.35, "Q": 0.15, "Th": 0.10}),
    InstructionPerf("0x34", "TTM", "TOP", "熵隧穿 (Golden 乘)",
                    6.0, 1800.0, 0.5, 0.30,
                    {"P": 0.0, "E": 0.35, "M": 0.35, "Q": 0.20, "Th": 0.10}),
    InstructionPerf("0x38", "TTQ", "TOP", "量子隧穿 (a^(imm<<3))",
                    8.0, 2400.0, 0.6, 0.32,
                    {"P": 0.0, "E": 0.35, "M": 0.30, "Q": 0.25, "Th": 0.10}),
]

# ── POP 光子操作 (3条) — 对齐 qis_pkg.vh ──
POP_3 = [
    InstructionPerf("0x40", "POP_POE", "POP", "光电激发 → Q 态制备 (850nm VCSEL, τ_sp=200ps)",
                    3.0, 350.0, 0.4, 0.15,
                    {"P": 0.50, "E": 0.20, "M": 0.15, "Q": 0.10, "Th": 0.05}),
    InstructionPerf("0x44", "POP_PTR", "POP", "光热辅助读取 (Seebeck S=120μV/K, MTJ TMR)",
                    2.0, 280.0, 0.3, 0.12,
                    {"P": 0.35, "E": 0.15, "M": 0.25, "Q": 0.05, "Th": 0.20}),
    InstructionPerf("0x48", "POP_PQC", "POP", "光-电-量纠缠 (三模耦合, g/2π≈5GHz)",
                    4.0, 700.0, 0.8, 0.28,
                    {"P": 0.35, "E": 0.20, "M": 0.15, "Q": 0.25, "Th": 0.05}),
]

# ── EMQ 电磁量子 (2条) — 对齐 qis_pkg.vh ──
EMQ_2 = [
    InstructionPerf("0x50", "EMQ_RABI", "EMQ", "Rabi 旋转 (VCMA ξ=35fJ/Vm, B=50mT)",
                    5.0, 900.0, 0.6, 0.22,
                    {"P": 0.05, "E": 0.40, "M": 0.20, "Q": 0.30, "Th": 0.05}),
    InstructionPerf("0x54", "EMQ_CPMG", "EMQ", "动力学解耦 (N=16 π脉冲, T2*>200μs)",
                    6.0, 1200.0, 0.5, 0.30,
                    {"P": 0.05, "E": 0.35, "M": 0.15, "Q": 0.40, "Th": 0.05}),
]

# ── BRH 分支跳转 (4条) — v3.0 P0 新增 ──
BRH_4 = [
    InstructionPerf("0x60", "BEQ", "BRH", "等于时跳转 (rs1==rs2 → PC+=sign_ext(imm))",
                    1.0, 120.0, 0.1, 0.02,
                    {"P": 0.0, "E": 0.70, "M": 0.05, "Q": 0.05, "Th": 0.20}),
    InstructionPerf("0x64", "BNE", "BRH", "不等时跳转 (rs1!=rs2 → PC+=sign_ext(imm))",
                    1.0, 120.0, 0.1, 0.02,
                    {"P": 0.0, "E": 0.70, "M": 0.05, "Q": 0.05, "Th": 0.20}),
    InstructionPerf("0x68", "JMP", "BRH", "无条件跳转 (PC+=sign_ext(imm))",
                    1.0, 80.0, 0.05, 0.01,
                    {"P": 0.0, "E": 0.65, "M": 0.05, "Q": 0.05, "Th": 0.25}),
    InstructionPerf("0x6C", "JAL", "BRH", "跳转并链接 (rd=PC+1, PC+=sign_ext(imm))",
                    1.0, 150.0, 0.1, 0.02,
                    {"P": 0.0, "E": 0.70, "M": 0.05, "Q": 0.05, "Th": 0.20}),
]

# ── LSU 加载存储 (2条) — v3.0 P2 新增 ──
LSU_2 = [
    InstructionPerf("0x70", "LD", "LSU", "加载字 (rd = DMEM[rs1+sign_ext(imm)], 4B对齐)",
                    2.0, 200.0, 0.2, 0.08,
                    {"P": 0.0, "E": 0.40, "M": 0.35, "Q": 0.05, "Th": 0.20}),
    InstructionPerf("0x74", "ST", "LSU", "存储字 (DMEM[rs1+sign_ext(imm)] = rs2, 4B对齐)",
                    1.0, 250.0, 0.15, 0.10,
                    {"P": 0.0, "E": 0.35, "M": 0.40, "Q": 0.05, "Th": 0.20}),
]

# ── SYS 系统 (3条) ──
SYS_3 = [
    InstructionPerf("0xF0", "BARRIER", "SYS", "屏障同步",
                    1.0, 100.0, 0.0, 0.01,
                    {"P": 0.0, "E": 0.0, "M": 0.0, "Q": 0.0, "Th": 1.0}),
    InstructionPerf("0xF1", "NOP", "SYS", "空操作",
                    1.0, 50.0, 0.0, 0.01,
                    {"P": 0.0, "E": 0.0, "M": 0.0, "Q": 0.0, "Th": 1.0}),
    InstructionPerf("0xFF", "HLT", "SYS", "停机",
                    1.0, 30.0, 0.0, 0.00,
                    {"P": 0.0, "E": 0.0, "M": 0.0, "Q": 0.0, "Th": 1.0}),
]

ALL_29 = QOP_4 + WOP_4 + MOP_4 + TOP_3 + POP_3 + EMQ_2 + BRH_4 + LSU_2 + SYS_3


# ═══════════════════════════════════════════════════════════════
# 性能分析器
# ═══════════════════════════════════════════════════════════════

class InstructionPerfAnalyzer:
    """29 条 QIS 指令 (v3.0 快照) 的 PEMQT 性能分析 (SSOT 对齐版)"""

    def __init__(self):
        self.instructions = ALL_29
        self._build_index()

    def _build_index(self):
        self.by_opcode = {inst.opcode: inst for inst in self.instructions}
        self.by_mnemonic = {inst.mnemonic: inst for inst in self.instructions}
        self.by_family: Dict[str, List[InstructionPerf]] = {}
        for inst in self.instructions:
            self.by_family.setdefault(inst.family, []).append(inst)

    def lookup(self, *, opcode: str = None, mnemonic: str = None) -> InstructionPerf:
        if opcode:
            return self.by_opcode[opcode]
        if mnemonic:
            return self.by_mnemonic[mnemonic]
        raise ValueError("specify opcode or mnemonic")

    def latency_table_ns(self) -> Dict[str, float]:
        """返回 RTL 兼容延迟表 (指令名 → ns, @1GHz 等效周期数)"""
        return {inst.mnemonic: inst.latency_ns for inst in self.instructions}

    def family_summary(self) -> Dict[str, Dict]:
        out = {}
        for fam, insts in self.by_family.items():
            n = len(insts)
            out[fam] = {
                "count": n,
                "avg_latency_ns": sum(i.latency_ns for i in insts) / n,
                "avg_energy_fj": sum(i.energy_fj for i in insts) / n,
                "avg_distortion_pct": sum(i.distortion_pct for i in insts) / n,
                "avg_delta_t_k": sum(i.delta_t_k for i in insts) / n,
                "total_energy_fj": sum(i.energy_fj for i in insts),
            }
        return out

    def coverage_report(self) -> Dict:
        families = sorted(self.by_family.keys())
        core_count = len(QOP_4) + len(WOP_4) + len(MOP_4) + len(TOP_3) + len(SYS_3)
        pop_emq_count = len(POP_3) + len(EMQ_2)
        brh_count = len(BRH_4)
        lsu_count = len(LSU_2)
        total = len(self.instructions)
        return {
            "total_instructions": total,
            "core_18": core_count,
            "pop_emq": pop_emq_count,
            "brh": brh_count,
            "lsu": lsu_count,
            "coverage_pct": 100.0,
            "families": families,
        }

    def to_dict_list(self) -> List[Dict]:
        return [asdict(inst) for inst in self.instructions]

    def print_table(self):
        print(f"  {'Opcode':<8} {'Mnem':<12} {'Fam':<5} "
              f"{'Lat(ns)':>8} {'E(fJ)':>8} {'Dist(%)':>8} {'DT(K)':>7}  {'Description'}")
        print(f"  {'-'*90}")
        for inst in self.instructions:
            print(f"  {inst.opcode:<8} {inst.mnemonic:<12} {inst.family:<5} "
                  f"{inst.latency_ns:>8.1f} {inst.energy_fj:>8.0f} "
                  f"{inst.distortion_pct:>8.1f} {inst.delta_t_k:>7.2f}  {inst.description}")


def main():
    print("=" * 90)
    print("  PEMQT v3 - 29 条 QIS 指令 (v3.0 快照) 性能映射 (SSOT 对齐 qis_pkg.vh)")
    print("=" * 90)

    analyzer = InstructionPerfAnalyzer()
    cov = analyzer.coverage_report()

    print(f"\n  指令覆盖: {cov['coverage_pct']:.0f}% ({cov['total_instructions']}/29)")
    print(f"    核心 {cov['core_18']} (QOP×4 + WOP×4 + MOP×4 + TOP×3 + SYS×3)")
    print(f"    POP/EMQ {cov['pop_emq']} (POP×3 + EMQ×2)")
    print(f"    BRH {cov['brh']} (BEQ/BNE/JMP/JAL)")
    print(f"    LSU {cov['lsu']} (LD/ST)")
    print(f"    9 族: {', '.join(cov['families'])}")

    analyzer.print_table()

    # 按族汇总
    print("\n  按族汇总:")
    fs = analyzer.family_summary()
    print(f"  {'Family':<6} {'Cnt':>3} {'AvgLat(ns)':>10} {'AvgE(fJ)':>9} "
          f"{'AvgDist(%)':>10} {'AvgDT(K)':>8} {'TotE(fJ)':>9}")
    print(f"  {'-'*62}")
    for f, v in fs.items():
        print(f"  {f:<6} {v['count']:>3} {v['avg_latency_ns']:>10.1f} {v['avg_energy_fj']:>9.0f} "
              f"{v['avg_distortion_pct']:>10.1f} {v['avg_delta_t_k']:>8.2f} {v['total_energy_fj']:>9.0f}")

    # 加权平均性能
    total_e = sum(v['total_energy_fj'] for v in fs.values())
    avg_lat = sum(i.latency_ns for i in analyzer.instructions) / len(analyzer.instructions)
    avg_e = total_e / len(analyzer.instructions)
    avg_dist = sum(i.distortion_pct for i in analyzer.instructions) / len(analyzer.instructions)
    avg_dt = sum(i.delta_t_k for i in analyzer.instructions) / len(analyzer.instructions)
    print(f"\n  全局平均: Lat={avg_lat:.2f}ns  E={avg_e:.0f}fJ  Dist={avg_dist:.2f}%  ΔT={avg_dt:.3f}K")
    print(f"  PCU P2 基准: 0.5mW @ 1GHz, 197×160 μm², 4CU+64KB eMRAM+5-port NoC")

    # 保存 JSON
    out = {
        "version": "3.0",
        "ssot": "qis_pkg.vh",
        "total_instructions": 29,
        "coverage": cov,
        "family_summary": fs,
        "global_avg": {
            "latency_ns": round(avg_lat, 3),
            "energy_fj": round(avg_e, 1),
            "distortion_pct": round(avg_dist, 3),
            "delta_t_k": round(avg_dt, 4),
        },
        "pcu_p2_baseline": {
            "technology": "22nm FDSOI + STT-MRAM",
            "vdd_v": 0.75,
            "freq_ghz": 1.0,
            "power_mw": 0.5,
            "area_um2": 197 * 160,
            "n_cu": 4,
            "dmem_kb": 64,
            "noc_ports": 5,
            "noc_flit_bits": 24,
        },
        "instructions": analyzer.to_dict_list(),
    }
    with open("pemqt_v3_29_instructions.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"\n  已保存: pemqt_v3_29_instructions.json")

    # 保存 CSV
    import csv
    with open("pemqt_v3_29_instructions.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["opcode", "mnemonic", "family", "latency_ns", "energy_fj",
                    "distortion_pct", "delta_t_k", "P", "E", "M", "Q", "Th", "description"])
        for inst in analyzer.instructions:
            w.writerow([inst.opcode, inst.mnemonic, inst.family,
                        inst.latency_ns, inst.energy_fj, inst.distortion_pct,
                        inst.delta_t_k,
                        inst.pemqt_5d["P"], inst.pemqt_5d["E"],
                        inst.pemqt_5d["M"], inst.pemqt_5d["Q"], inst.pemqt_5d["Th"],
                        inst.description])
    print(f"  已保存: pemqt_v3_29_instructions.csv")

    # 生成 RTL 延迟表 (用于一致性检查)
    print("\n  RTL 延迟表 (周期 = ns @1GHz, 与 `LAT_xxx 宏对比):")
    lt = analyzer.latency_table_ns()
    for mnem, lat in lt.items():
        print(f"    LAT_{mnem:<12} = {int(lat)}")

    return out


if __name__ == "__main__":
    main()
