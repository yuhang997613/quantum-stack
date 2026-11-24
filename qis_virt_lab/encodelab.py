"""encodelab.py — 编码 lab (QSL/QIS/RTL-mem 三格式 ↔ 真核)

实验:
  E1 电路 → QSL 文本 → Rust qslc → .qis2 → OS loader 解码 (恒等性) → 真核词 → 真核 RESULT
  E2 电路 → lab LIR → RTL 词 (直驱路径) → 真核 RESULT
  E3 词级统计: bytes/insts/cycles 对照
"""
from __future__ import annotations

import json
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

QSLCEXE = ROOT / "target" / "release" / "qslc.exe"

# qslc 流的 op 在低字节 (op[7:0]); 见 qis2mem.py 与 rtl_driver.qslc_word_to_rtl
def qslc_word_to_rtl(q: int) -> int:
    return (((q & 0xFF) << 24)
            | (((q >> 8) & 0xF) << 20)
            | (((q >> 12) & 0xF) << 16)
            | (((q >> 16) & 0xF) << 12)
            | ((q >> 20) & 0xFFF))


def load_qis2_words(qis2_path) -> list:
    data = Path(qis2_path).read_bytes()
    n_insts = struct.unpack_from("<I", data, 6)[0]
    words = []
    off = 18
    for _ in range(n_insts):
        words.append(qslc_word_to_rtl(struct.unpack_from("<I", data, off)[0]))
        off += 4
    # RTL-format HLT trailer (真核停止条件; 与 qis2mem.py 一致)
    words.append(0xFF000000)
    return words


def qsl_from_wave_ops(ops_text: list, seed: int = 7) -> str:
    """把 (name, imm) 序列渲染为 qslc 可编译的 QSL (单变量复用, 16 GPR 内)."""
    lines = ["fn main() {", "    let a: wave = qq(%d);" % seed]
    for name, imm in ops_text:
        if name in ("QQ", "BARRIER"):
            continue
        imm_s = f", {imm}" if imm else ""
        lines.append(f"    a = {name.lower()}(a{imm_s});")
    lines.append("    barrier;")
    lines.append("    return a;")
    lines.append("}")
    return "\n".join(lines)


class EncodeLab:
    def __init__(self, truecore):
        self.core = truecore
        self.qslc_ok = QSLCEXE.exists()

    # E1: QSL → qslc → .qis2 → loader 解码 → 真核词 → 真核
    def e1_qsl_roundtrip(self, name: str, ops_text: list, seed: int = 7,
                         out_dir: Path = None) -> dict:
        out_dir = out_dir or Path(__file__).resolve().parent
        qsl_path = out_dir / f"_lab_{name}.qs"
        qis2_path = out_dir / f"_lab_{name}.qis2"
        qsl_path.write_text(qsl_from_wave_ops(ops_text, seed), encoding="utf-8")
        row = {"exp": "E1", "name": name, "qslc_available": self.qslc_ok}
        if not self.qslc_ok:
            row["error"] = "qslc.exe missing"
            return row
        r = subprocess.run([str(QSLCEXE), "compile", str(qsl_path), "-o", str(qis2_path)],
                           capture_output=True, text=True, timeout=60)
        row["compile_rc"] = r.returncode
        row["compile_tail"] = (r.stdout or r.stderr or "")[-300:]
        if r.returncode != 0 or not qis2_path.exists():
            return row
        data = qis2_path.read_bytes()
        row["qis2_bytes"] = len(data)
        # OS loader 解码 (恒等性)
        try:
            from weave_summer_os.qsl.qis_loader import QISLoader
            prog = QISLoader.decode(str(qis2_path))
            row["decoded"] = [str(i) for i in prog.instructions]
            row["decode_n"] = len(prog.instructions)
        except Exception as e:  # noqa: BLE001
            row["decode_error"] = str(e)
        # 真核词 + 真核执行
        words = load_qis2_words(qis2_path)
        row["rtl_words"] = [f"{w:08X}" for w in words]
        row["rtl_res"] = self.core.run_words(words)
        return row

    # E2: lab LIR 直驱
    def e2_direct_chain(self, chain) -> dict:
        words = chain.words()
        res = self.core.run_words(words)
        return {"exp": "E2", "name": chain.name, "instructions": len(chain.ops),
                "bytes": len(words) * 4, "words": [f"{w:08X}" for w in words[:12]],
                "res": res}

    def table(self, rows: list) -> str:
        lines = []
        for r in rows:
            res = r.get("rtl_res") or r.get("res") or {}
            lines.append(
                f"  {r.get('exp','?'):<4} {r.get('name','?'):<22} "
                f"bytes={r.get('qis2_bytes', r.get('bytes', '-')):<5} "
                f"insts={r.get('decode_n', r.get('instructions', '-')):<4} "
                f"halted={res.get('halted','-')} cycles={res.get('cycles','-')}"
            )
        return "\n".join(lines)