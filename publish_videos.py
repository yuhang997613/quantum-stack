"""
publish_videos.py — QIS 教学视频发布准备
=========================================

为 EP01-EP12 生成:
  1. B 站/YouTube 元数据 (标题, 描述, tags, 章节标记)
  2. GitHub Pages 文档站点 (index.md, sidebar.md)
  3. 发布检查清单
  4. 推荐发布时间表

用法:
  python publish_videos.py
  python publish_videos.py --platforms bilibili youtube
"""

from __future__ import annotations
import argparse
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List

ROOT = Path(__file__).parent
VIDEO_README = ROOT / "qis_videos" / "README.md"
OUTPUT_DIR = ROOT / "qis_videos" / "publish"


# ═══════════════════════════════════════════════════════
# 1. EP01-EP12 元数据
# ═══════════════════════════════════════════════════════

EPISODES = [
    {
        "ep": 1, "title_zh": "什么是 QIS: 量子-波统一指令集",
        "title_en": "What is QIS: Quantum-Wave Unified ISA",
        "duration_min": 18, "difficulty": 1,
        "tags": ["QIS", "指令集", "量子计算", "波计算", "RISC-V扩展"],
        "thumbnail": "ep01_hello_qis.png",
        "summary": "本集介绍 QIS 的设计动机: 为什么需要⟪量子-波统一⟫指令集? "
                   "对比传统 CPU、AI 加速器、量子计算的痛点, 提出⟪一切皆波⟫的设计哲学.",
        "demo_dir": "demos/ep01_hello_qis",
        "prerequisites": [],
    },
    {
        "ep": 2, "title_zh": "18 条核心指令详解",
        "title_en": "18 Core Instructions Deep Dive",
        "duration_min": 22, "difficulty": 1,
        "tags": ["QIS", "指令集", "汇编", "QQ", "QFT", "MAC", "MRT"],
        "thumbnail": "ep02_18_instructions.png",
        "summary": "逐条讲解 QIS 的 18 条核心指令: QOP/WOP/MOP/TOP/SYS 五族, "
                   "重点是操作码、延迟、典型用例.",
        "demo_dir": "demos/ep02_18_instructions",
        "prerequisites": [1],
    },
    {
        "ep": 3, "title_zh": "5 阶段编译流水线",
        "title_en": "5-Stage Compilation Pipeline",
        "duration_min": 20, "difficulty": 2,
        "tags": ["QIS", "编译器", "qslc", "AST", "HIR", "LIR", "Rust"],
        "thumbnail": "ep03_compile_pipeline.png",
        "summary": "展示 .qs 源文件如何变成 .qis2 二进制: Parse → HIR → MIR → LIR → Emit. "
                   "深入 qslc 源码, 看每阶段的优化.",
        "demo_dir": "demos/ep03_compile_pipeline",
        "prerequisites": [1, 2],
    },
    {
        "ep": 4, "title_zh": "Wave Domain 编程模型",
        "title_en": "Wave Domain Programming Model",
        "duration_min": 16, "difficulty": 2,
        "tags": ["QIS", "波域", "复数", "PSI", "Wave", "8子系统"],
        "thumbnail": "ep04_wave_domain.png",
        "summary": "理解「一切皆波」在 QIS 中的实际意义. 介绍 Wave/WavePacket 统一表示, "
                   "8 个核心算子, 跨子系统数据流.",
        "demo_dir": "demos/ep04_wave_domain",
        "prerequisites": [1],
    },
    {
        "ep": 5, "title_zh": "复数寄存器 PSI 实战",
        "title_en": "Complex Register PSI in Action",
        "duration_min": 18, "difficulty": 2,
        "tags": ["QIS", "PSI", "复数寄存器", "量子态", "Bell态"],
        "thumbnail": "ep05_psi.png",
        "summary": "学会在程序中使用 PSI 寄存器. "
                   "实战: 用 PSI 模拟 Bell 态制备, 演示复数运算.",
        "demo_dir": "demos/ep05_psi",
        "prerequisites": [4],
    },
    {
        "ep": 6, "title_zh": "MoE 路由与 MRT 指令",
        "title_en": "MoE Routing and MRT Instruction",
        "duration_min": 15, "difficulty": 2,
        "tags": ["QIS", "MoE", "MRT", "MSP", "LLM", "8专家"],
        "thumbnail": "ep06_moe.png",
        "summary": "掌握 MoE 路由指令. "
                   "实战: 8 expert top-2 路由, 模拟 LLM 推理路径.",
        "demo_dir": "demos/ep06_moe",
        "prerequisites": [1, 2],
    },
    {
        "ep": 7, "title_zh": "BARRIER 同步与多 PCU",
        "title_en": "BARRIER Sync and Multi-PCU",
        "duration_min": 20, "difficulty": 3,
        "tags": ["QIS", "BARRIER", "PCU", "NoC", "多核", "同步"],
        "thumbnail": "ep07_barrier.png",
        "summary": "理解 QIS 的多 PCU 同步模型. "
                   "实战: 16 PCU 矩阵分块 + BARRIER 同步 + 性能分析.",
        "demo_dir": "demos/ep07_barrier",
        "prerequisites": [1, 2],
    },
    {
        "ep": 8, "title_zh": "调试: qis_debugger 与 GDB 插件",
        "title_en": "Debugging: qis_debugger and GDB Plugin",
        "duration_min": 22, "difficulty": 2,
        "tags": ["QIS", "调试", "qis_debugger", "qis_gdb", "VCD", "GTKWave"],
        "thumbnail": "ep08_debugging.png",
        "summary": "学会调试 QIS 程序. 实战: 单步跟踪 + GDB 集成 + VCD 波形分析.",
        "demo_dir": "demos/ep08_debugging",
        "prerequisites": [1, 2],
    },
    {
        "ep": 9, "title_zh": "性能: qis_perf 分析器实战",
        "title_en": "Performance: qis_perf Analyzer in Action",
        "duration_min": 25, "difficulty": 3,
        "tags": ["QIS", "性能分析", "qis_perf", "IPC", "热点", "基线对比"],
        "thumbnail": "ep09_perf.png",
        "summary": "掌握 qis_perf 性能分析工具. 实战: 跑 LLM 推理, "
                   "解读 IPC/停顿/热点, 多基线对比, 优化 23%.",
        "demo_dir": "demos/ep09_perf",
        "prerequisites": [8],
    },
    {
        "ep": 10, "title_zh": "形式化验证: 18 条指令 (v1.0 核心) 的 Coq 证明",
        "title_en": "Formal Verification: Coq Proofs for 18 Instructions",
        "duration_min": 20, "difficulty": 4,
        "tags": ["QIS", "形式化验证", "Coq", "Isabelle", "QWT_preserves_psi", "PC_monotonic"],
        "thumbnail": "ep10_formal.png",
        "summary": "理解如何用 Coq 形式化验证 QIS 指令. 关键定理: QWT_preserves_psi, "
                   "WNORM_magnitude, PC_monotonic.",
        "demo_dir": "demos/ep10_formal",
        "prerequisites": [2],
    },
    {
        "ep": 11, "title_zh": "LLVM 后端: -march=rv64ixqiswave",
        "title_en": "LLVM Backend: -march=rv64ixqiswave",
        "duration_min": 18, "difficulty": 3,
        "tags": ["QIS", "LLVM", "TableGen", "RISC-V", "Xqiswave", "后端"],
        "thumbnail": "ep11_llvm.png",
        "summary": "理解 LLVM 后端集成方式. TableGen 指令定义, "
                   "RISCVSubtarget hook, Python 发射器.",
        "demo_dir": "demos/ep11_llvm",
        "prerequisites": [2, 3],
    },
    {
        "ep": 12, "title_zh": "GCC 后端与 peephole 优化",
        "title_en": "GCC Backend and Peephole Optimization",
        "duration_min": 16, "difficulty": 3,
        "tags": ["QIS", "GCC", "peephole", "机器描述", ".md", "RTL"],
        "thumbnail": "ep12_gcc.png",
        "summary": "理解 GCC 后端 + peephole 优化. "
                   "机器描述文件 + mul+add → MAC 优化案例.",
        "demo_dir": "demos/ep12_gcc",
        "prerequisites": [2, 3, 11],
    },
]


# ═══════════════════════════════════════════════════════
# 2. 生成器
# ═══════════════════════════════════════════════════════

def gen_bilibili_meta(ep: Dict) -> str:
    """生成 B 站视频描述"""
    prereq = f"前置: 第{', '.join(str(p) for p in ep['prerequisites'])}集" if ep['prerequisites'] else "无前置"
    return f"""# {ep['title_zh']} | QIS 教学系列 EP{ep['ep']:02d}

{ep['summary']}

## 章节
00:00 开场
00:30 {prereq}
01:00 内容开始

## 配套资源
- 仓库: https://github.com/weavesummer/WeaveSummer
- 演示脚本: {ep['demo_dir']}
- 规范文档: qis_spec/QIS-1_v1.0_spec.md
- 视频脚本: qis_videos/demos/ep{ep['ep']:02d}_*/

## Tags
{' '.join('#' + t for t in ep['tags'])}

## 订阅
- 每周三、周日 18:00 更新
- 三连支持 (点赞/投币/收藏)
- 评论区提问, 优先回复

#QIS #指令集 #量子计算 #波计算 #RISC-V #LLVM #GCC #形式化验证
""".strip()


def gen_youtube_meta(ep: Dict) -> str:
    """生成 YouTube 视频描述 (英文)"""
    return f"""# {ep['title_en']} | QIS Tutorial Series EP{ep['ep']:02d}

{ep['summary']}

## Chapters
00:00 Introduction
00:30 Prerequisites
01:00 Main content

## Resources
- Repo: https://github.com/weavesummer/WeaveSummer
- Demo: {ep['demo_dir']}
- Spec: qis_spec/QIS-1_v1.0_spec.md

## Tags
{', '.join(ep['tags'])}

## Subscribe
- New episodes every Wed/Sun 18:00 (CST)
- Like/Subscribe/Comment

#QIS #InstructionSet #QuantumComputing #WaveComputing #RISCV
""".strip()


def gen_chapters(ep: Dict) -> List[Dict]:
    """生成章节标记 (YouTube/B 站通用)"""
    # 简单线性划分
    total = ep['duration_min'] * 60  # seconds
    n_sections = 5
    section_names = ["开场", "前置知识", "核心内容", "实战演示", "总结预告"]
    chapters = []
    for i in range(n_sections):
        t = int(i * total / n_sections)
        name = section_names[i]
        if i == 0:
            chapters.append({"time": "00:00", "title": f"EP{ep['ep']:02d} {name}"})
        else:
            mm, ss = t // 60, t % 60
            chapters.append({"time": f"{mm:02d}:{ss:02d}", "title": name})
    return chapters


def gen_github_pages_index() -> str:
    """生成 GitHub Pages 主页"""
    md = []
    md.append("# QIS 教学视频系列")
    md.append("")
    md.append("> QIS (Quantum Instruction Set) 是首个将量子、波场、经典统一表示的指令集架构.")
    md.append("> 本系列共 12 集, 适合从硬件爱好者到 AI 工程师.")
    md.append("")

    # 概要
    md.append("## 系列总览")
    md.append("")
    md.append("| EP | 标题 | 时长 | 难度 | 视频 |")
    md.append("|----|------|------|------|------|")
    for ep in EPISODES:
        md.append(f"| EP{ep['ep']:02d} | [{ep['title_zh']}](demos/ep{ep['ep']:02d}_*/) "
                 f"| {ep['duration_min']} min | {'⭐' * ep['difficulty']} | [B 站](#) · [YouTube](#) |")
    md.append("")

    # 学习路径
    md.append("## 推荐学习路径")
    md.append("")
    md.append("### 🎓 入门 (EP01-03)")
    md.append("- 了解 QIS 设计动机")
    md.append("- 掌握 18 条核心指令")
    md.append("- 理解编译流水线")
    md.append("")
    md.append("### 🔧 实战 (EP04-07)")
    md.append("- Wave Domain 编程")
    md.append("- PSI 寄存器使用")
    md.append("- MoE 路由实现")
    md.append("- 多 PCU 同步")
    md.append("")
    md.append("### 🛠 工具链 (EP08-09)")
    md.append("- 调试器 + GDB")
    md.append("- 性能分析")
    md.append("")
    md.append("### 🎓 高级 (EP10-12)")
    md.append("- 形式化验证")
    md.append("- LLVM/GCC 后端")
    md.append("")

    # 资源
    md.append("## 资源")
    md.append("")
    md.append("- [QIS-1 v1.0 规范](../qis_spec/QIS-1_v1.0_spec.md)")
    md.append("- [QIS 处理器 RTL](../qis_rtl/)")
    md.append("- [PyTorch Backend](../qis_pytorch_backend/)")
    md.append("- [LLVM 后端](../llvm_qis_backend/)")
    md.append("- [GCC 后端](../gcc_qis_backend/)")
    md.append("- [GitHub 仓库](https://github.com/weavesummer/WeaveSummer)")
    md.append("")

    md.append("## 社区")
    md.append("")
    md.append("- [B 站: WeaveSummer 官方](https://space.bilibili.com/weavesummer)")
    md.append("- [YouTube: WeaveSummer](https://youtube.com/@weavesummer)")
    md.append("- [GitHub Issues](https://github.com/weavesummer/WeaveSummer/issues)")
    md.append("- [知乎: WeaveSummer 专题](https://zhuanlan.zhihu.com/weavesummer)")
    md.append("")

    md.append("## 许可证")
    md.append("")
    md.append("本系列采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 协议.")
    md.append("")

    return "\n".join(md)


def gen_publish_schedule(start_date: str = "2026-07-01") -> List[Dict]:
    """生成发布时间表 (B 站首发 → YouTube 同步)"""
    start = datetime.fromisoformat(start_date)
    schedule = []
    # B 站: 每周三、周日 18:00
    # YouTube: 1 周后同步
    current = start
    for i, ep in enumerate(EPISODES):
        bilibili_date = current.strftime("%Y-%m-%d")
        youtube_date = (current + timedelta(days=7)).strftime("%Y-%m-%d")
        schedule.append({
            "ep": ep["ep"],
            "title": ep["title_zh"],
            "duration_min": ep["duration_min"],
            "bilibili_date": bilibili_date,
            "youtube_date": youtube_date,
            "bilibili_status": "📝 已剪辑" if i < 3 else "🎬 待录制",
        })
        # 间隔 3-4 天
        current += timedelta(days=3 if i % 2 == 0 else 4)
    return schedule


def gen_publish_checklist() -> str:
    """发布检查清单"""
    return """# QIS 视频系列 — 发布检查清单

## 录制前
- [ ] 屏幕录制软件测试 (OBS Studio 30fps, 1080p)
- [ ] 音频设备测试 (领夹麦 + 降噪)
- [ ] 演示脚本在干净的 Python venv 跑通
- [ ] 所有 VCD/截图都已准备
- [ ] PPT 概念图已制作

## 录制中
- [ ] 关键术语配 PPT 动画 (5-10 秒/段)
- [ ] 故意展示一个 bug + 调试过程
- [ ] 互动问题 + 3 秒停顿
- [ ] 每个 demo 不超过 2 分钟

## 后期
- [ ] 视频剪辑 (DaVinci Resolve)
- [ ] 字幕生成 (讯飞听见 + 人工校对)
- [ ] 关键术语高亮
- [ ] 章节标记 (00:00 章节)
- [ ] 缩略图制作 (1920x1080, 关键概念可视化)
- [ ] 片头 (5 秒 QIS logo)
- [ ] 片尾 (10 秒 订阅/三连提示)

## 发布前
- [ ] B 站账号已认证
- [ ] 视频元数据已填 (标题/描述/tags/章节)
- [ ] 演示代码仓库链接正确
- [ ] 首发时间设置正确 (周三/周日 18:00)
- [ ] YouTube 同步日期 (1 周后)

## 发布后
- [ ] 监控首日数据 (播放/点赞/评论/三连)
- [ ] 24h 内回复所有评论
- [ ] 知乎/掘金图文版同步
- [ ] Twitter/X 英文推广
- [ ] 微信公众号转发
- [ ] 微信群/QQ 群通知
"""


# ═══════════════════════════════════════════════════════
# 3. 主流程
# ═══════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="QIS 视频发布准备")
    parser.add_argument("--platforms", nargs="+", default=["bilibili", "youtube"],
                        choices=["bilibili", "youtube", "all"])
    parser.add_argument("--start-date", default="2026-07-01",
                        help="B 站首发日期 (周三/周日 18:00)")
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR))
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "bilibili").mkdir(exist_ok=True)
    (output_dir / "youtube").mkdir(exist_ok=True)
    (output_dir / "schedule").mkdir(exist_ok=True)

    print("=" * 70)
    print("  QIS 教学视频 — 发布准备")
    print("=" * 70)
    print(f"  EP count: {len(EPISODES)}")
    print(f"  Platforms: {args.platforms}")
    print(f"  Start date: {args.start_date}")
    print(f"  Output: {output_dir}")
    print()

    # 生成元数据
    for ep in EPISODES:
        ep_id = f"ep{ep['ep']:02d}"
        print(f"  [EP{ep['ep']:02d}] {ep['title_zh']} ({ep['duration_min']}min, {'⭐' * ep['difficulty']})")

        if "bilibili" in args.platforms or "all" in args.platforms:
            bilibili_path = output_dir / "bilibili" / f"{ep_id}_meta.txt"
            bilibili_path.write_text(gen_bilibili_meta(ep), encoding="utf-8")

        if "youtube" in args.platforms or "all" in args.platforms:
            youtube_path = output_dir / "youtube" / f"{ep_id}_meta.txt"
            youtube_path.write_text(gen_youtube_meta(ep), encoding="utf-8")

            chapters_path = output_dir / "youtube" / f"{ep_id}_chapters.txt"
            chapters = gen_chapters(ep)
            with chapters_path.open("w", encoding="utf-8") as f:
                for c in chapters:
                    f.write(f"{c['time']} {c['title']}\n")

    print()

    # 发布时间表
    schedule = gen_publish_schedule(args.start_date)
    schedule_path = output_dir / "schedule" / "publish_schedule.md"
    md = []
    md.append("# QIS 视频系列 — 发布时间表")
    md.append("")
    md.append(f"> 首发: B 站 (周三/周日 18:00 CST) | YouTube 同步: 1 周后")
    md.append(f"> 起始: {args.start_date}")
    md.append("")
    md.append("| EP | 标题 | 时长 | B 站首发 | YouTube 同步 | 状态 |")
    md.append("|----|------|------|----------|--------------|------|")
    for s in schedule:
        md.append(f"| EP{s['ep']:02d} | {s['title']} | {s['duration_min']} min "
                 f"| {s['bilibili_date']} | {s['youtube_date']} | {s['bilibili_status']} |")
    md.append("")
    schedule_path.write_text("\n".join(md), encoding="utf-8")
    print(f"  ✓ Schedule: {schedule_path}")

    # 检查清单
    checklist_path = output_dir / "publish_checklist.md"
    checklist_path.write_text(gen_publish_checklist(), encoding="utf-8")
    print(f"  ✓ Checklist: {checklist_path}")

    # GitHub Pages 主页
    pages_index = output_dir / "index.md"
    pages_index.write_text(gen_github_pages_index(), encoding="utf-8")
    print(f"  ✓ GitHub Pages index: {pages_index}")

    # 综合 JSON
    all_meta = {
        "episodes": [
            {
                **ep,
                "bilibili": gen_bilibili_meta(ep),
                "youtube": gen_youtube_meta(ep),
                "chapters": gen_chapters(ep),
            }
            for ep in EPISODES
        ],
        "schedule": schedule,
    }
    json_path = output_dir / "all_episodes.json"
    json_path.write_text(json.dumps(all_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  ✓ JSON: {json_path}")

    print()
    print("=" * 70)
    print("  发布准备完成 ✓")
    print(f"  B 站 元数据:  {output_dir / 'bilibili'}")
    print(f"  YouTube 元数据: {output_dir / 'youtube'}")
    print(f"  时间表:       {schedule_path}")
    print(f"  检查清单:     {checklist_path}")
    print(f"  GitHub Pages: {pages_index}")
    print("=" * 70)


if __name__ == "__main__":
    main()
