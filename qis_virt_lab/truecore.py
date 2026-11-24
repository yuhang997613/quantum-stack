"""truecore.py — 真核引擎 (最优形式)

两种真核引擎:
  - engine="qis_top" (默认): qis_rtl 单 PCU 真核单元. 最简最优: iverilog 一次编译
    (rtl_driver.py 2026-09 已补 sec_unit/band_crypto), vvp 批量执行, RESULT 可解析.
  - engine="cru_chip" (可选探测): 全芯片 (cru_chip + NoC/barrier/emram 等, 16 模块集,
    见 WEAVE_OS_IMPLEMENTATION 线 B). 首次调用尝试编译; 失败则报告原因不阻塞.

统一接口: run_words(words: list[int]) -> RESULT dict (n_insts/pc/halted/barrier/acc/cycles)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from weave_summer_os.drivers.rtl_driver import RTLBackend, CORE18  # noqa: E402

LAB = Path(__file__).resolve().parent

# cru_chip 全芯片源文件集 (根目录, 线 B 16 模块文档集合的子集 + 依赖)
CRU_SRCS = [
    "tb_cru_chip.v", "cru_chip.v", "stream.v", "barrier_ctrl.v",
    "cricket_v2.v", "dewdrop.v", "emram_ctrl.v", "moe_router.v",
    "cru_noc.v", "cru_tunnel.v", "qtm_gates.v", "pcu_scheduler.v",
]
CRU_VVP = LAB / "_cru_chip.vvp"
CRU_LOG = LAB / "_cru_compile.log"
CRU_PROG_VVP = LAB / "_cru_prog.vvp"
CRU_PROG_LOG = LAB / "_cru_prog_compile.log"
CRU_PROG_MEM = ROOT / "cru_prog.mem"

# LIR opcode -> (family, subclass) — cru_chip direct 模式 (A2 标签口径)
# QOP(00): QQ QFT QWT QENT | WOP(01): WCONV WATT WPOOL WNORM
# MOP(10): MSP MRT MAC MMA  | TOP(11): TTC TTM TTQ
CRU_FAM = {0x00: 0, 0x04: 0, 0x08: 0, 0x0C: 0,
           0x10: 1, 0x14: 1, 0x18: 1, 0x1C: 1,
           0x20: 2, 0x24: 2, 0x28: 2, 0x2C: 2,
           0x30: 3, 0x34: 3, 0x38: 3}
CRU_SUB = {0x00: 0, 0x04: 1, 0x08: 2, 0x0C: 3,
           0x10: 0, 0x14: 1, 0x18: 2, 0x1C: 3,
           0x20: 0, 0x24: 1, 0x28: 2, 0x2C: 3,
           0x30: 0, 0x34: 1, 0x38: 2}


def lir_to_cru(op: int, rd: int = 0, rs1: int = 0, rs2: int = 0, imm: int = 0) -> int:
    """RTL LIR op -> cru_chip 直驱词 (可装载芯片程序格式).

    编码: [1:0]=family [4:2]=subclass [12:5]=opA(imm低8) [20:13]=opB(imm高8)
          [28:21]=opC(rd) ; 不支持 SYS/BRH/LSU/EMQ/POP (芯片 direct 面为 4 族).
    """
    if op not in CRU_FAM:
        raise ValueError(f"cru direct 面不支持 op=0x{op:02X} (仅 QOP/WOP/MOP/TOP)")
    fam = CRU_FAM[op]
    sub = CRU_SUB[op]
    opA = imm & 0xFF
    opB = (imm >> 8) & 0xFF
    opC = rd & 0xFF
    return fam | (sub << 2) | (opA << 5) | (opB << 13) | (opC << 21)


class TrueCore:
    """真核执行引擎 (PCU/QIS 指令的硬件真值来源)."""

    def __init__(self, engine: str = "qis_top"):
        self.engine = engine
        if engine == "qis_top":
            self.backend = RTLBackend()  # qis_rtl qis_top (rtl_prog.mem 驱动)
            self.cru = None
        elif engine == "cru_chip":
            self.backend = None
            self.cru = self._probe_cru_chip()
        elif engine == "cru_prog":
            self.backend = None
            self.cru = self._probe_cru_prog()
        else:
            raise ValueError(f"unknown engine: {engine}")

    @staticmethod
    def _probe_cru_chip() -> dict:
        """一次编译探测 cru_chip 全芯片; 返回 {ok, log, vvp}."""
        if CRU_VVP.exists():
            return {"ok": True, "log": "(cached)", "vvp": str(CRU_VVP)}
        cmd = ["iverilog", "-g2012", "-o", str(CRU_VVP)]
        for s in CRU_SRCS:
            cmd.append(str(ROOT / s))
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=150)
            ok = r.returncode == 0 and CRU_VVP.exists()
            CRU_LOG.write_text((r.stdout or "") + (r.stderr or ""), encoding="utf-8")
            return {"ok": ok, "log": ((r.stderr or "") + (r.stdout or ""))[-500:], "vvp": str(CRU_VVP)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "log": f"exception: {e}", "vvp": ""}

    @staticmethod
    def _probe_cru_prog() -> dict:
        """可装载程序芯片 harness: tb_cru_prog.v + 芯片模块集, 一次编译缓存."""
        if CRU_PROG_VVP.exists():
            return {"ok": True, "log": "(cached)", "vvp": str(CRU_PROG_VVP)}
        cmd = ["iverilog", "-g2012", "-o", str(CRU_PROG_VVP), str(LAB / "tb_cru_prog.v")]
        for s in CRU_SRCS[1:]:  # 跳过 tb_cru_chip.v, 用我们的 tb
            cmd.append(str(ROOT / s))
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=150)
            ok = r.returncode == 0 and CRU_PROG_VVP.exists()
            CRU_PROG_LOG.write_text((r.stdout or "") + (r.stderr or ""), encoding="utf-8")
            return {"ok": ok, "log": ((r.stderr or "") + (r.stdout or ""))[-500:], "vvp": str(CRU_PROG_VVP)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "log": f"exception: {e}", "vvp": ""}

    def status(self) -> dict:
        if self.engine == "qis_top":
            return {"engine": "qis_top (qis_rtl real-core PCU unit)", "selftest": self.selftest()}
        if self.engine == "cru_prog":
            return {"engine": "cru_chip (program-loadable)", "probe": self.cru}
        return {"engine": "cru_chip (full-chip A2 selftest)", "probe": self.cru}

    def selftest(self) -> dict:
        """CORE18 基线自检."""
        res = self.backend.run(CORE18)
        res["expect"] = "halted=1 cycles~22"
        res["status"] = "OK" if res.get("halted") == 1 else "FAIL"
        return res

    def run_words(self, words: list, timeout: int = 60) -> dict:
        if self.engine == "qis_top":
            return self.backend.run_words(words, timeout=timeout)
        r = subprocess.run(
            ["vvp", str(CRU_VVP)], cwd=str(ROOT), capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
        out = (r.stdout or "") + (r.stderr or "")
        return {"engine": "cru_chip", "raw_tail": out[-400:], "returncode": r.returncode}

    def run_qis2(self, qis2_path) -> dict:
        """Rust qslc 产物 -> 真核 (qis_top 引擎)."""
        if self.engine != "qis_top":
            return {"error": "qis2 载荷仅 qis_top 引擎 (芯片面用 lir_to_cru 编码)"}
        return self.backend.run_qis2(str(qis2_path))

    def run_cru_program(self, cru_words: list, timeout: int = 120) -> dict:
        """可装载程序芯片执行: cru_words (lir_to_cru 编码) -> RESULT."""
        if self.engine != "cru_prog":
            return {"error": "engine must be cru_prog"}
        if not self.cru.get("ok"):
            return {"error": "cru_prog harness unavailable", "probe": self.cru}
        CRU_PROG_MEM.write_text("\n".join(f"{w:08x}" for w in cru_words) + "\nffffffff\n", encoding="utf-8")
        try:
            r = subprocess.run(["vvp", str(CRU_PROG_VVP)], cwd=str(ROOT),
                               capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout)
        finally:
            if CRU_PROG_MEM.exists():
                CRU_PROG_MEM.unlink()
        out = (r.stdout or "") + (r.stderr or "")
        import re
        m = re.search(
            r"RESULT: n_insts=(\d+) cycles=(\d+) fails=(\d+) status=0x([0-9a-fA-F]+) result=0x([0-9a-fA-F]+)",
            out)
        if not m:
            return {"error": "no RESULT in cru_prog output", "raw_tail": out[-600:]}
        return {
            "engine": "cru_chip-program",
            "n_insts": int(m.group(1)),
            "cycles": int(m.group(2)),
            "fails": int(m.group(3)),
            "status": int(m.group(4), 16),
            "result": int(m.group(5), 16),
            "final": "PASS" if int(m.group(3)) == 0 else "FAIL",
            "raw_tail": out[-900:],
        }