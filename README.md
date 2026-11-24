# Weave Quantum — Quantum Base, Comm Backends & Virtual Lab

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Quantum primitives, communication/storage/orchestration backends, QKD/protocol stack, virtual lab, teaching material, device physics (QTM, tunneling, VCMA/STT) and performance probes.

> **中文简介**：本仓库是 WeaveSummer 全栈计算架构拆分出的「Quantum Base, Comm Backends & Virtual Lab」子项目，
> 保留原始目录布局与导入路径，以便与同系列其它仓库并排开发。

This repository is one slice of the **WeaveSummer** research portfolio — a
full-stack compute-fabric project spanning silicon, ISA, compiler, operating
system, renderer and wave-domain AI. The monorepo remains the integration
tree; this repository is the publication unit for one coherent subsystem.

## What is in here

| Component | Files | Size |
|---|---:|---:|
| `(root)` | 43 | 919 KiB |
| `quantum_comm` | 18 | 174 KiB |
| `quantum_base` | 17 | 102 KiB |
| `qis_videos` | 53 | 92 KiB |
| `qis_virt_lab` | 9 | 64 KiB |
| `tests_qis_perf` | 1 | 12 KiB |
| `tests` | 1 | 2 KiB |

- **Imported slice**: 142 files, 1.3 MiB.
- **Tests**: 9 test modules.
- **Primary language**: Python.

## Quick start

```bash
git clone <this-repo>
cd weave-quantum
python verify.py          # dependency-free self-check
make verify               # same, via make
```

Language-specific instructions live in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
and in the per-component README files carried over from the monorepo.

## Repository layout

The original monorepo directory names are preserved verbatim, so existing
imports (`import nostos`, `include "qis_pkg.vh"`, bare top-level module names)
keep working when the repository root is on `sys.path` / `-I`.

## Dependencies on sibling WeaveSummer repositories

This slice is complete for reading and for the checks in `verify.py`. Code
paths that integrate with other subsystems expect the sibling repositories to
be checked out **next to this one** (for example `../weave-core`). Detected
cross-repo imports:

- `shared_constants` → weave-qis
- `performance_evaluator` → weave-silicon
- `qis_sim_v3_optimized` → weave-qis
- `realistic_refinement` → weave-silicon
- `shared_mixins` → weave-qis
- `dual_domain_bridge` → weave-neuro
- `emram_unified_pool` → weave-rtl
- `global_pool_scheduler` → weave-neuro
- `weave_summer_os` → weave-os
- `qis_perf` → weave-qis

See [DEPENDENCIES.md](DEPENDENCIES.md) for the full matrix and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the module map.

## Provenance

Extracted from the WeaveSummer monorepo at commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`
on 2026-11-24. Every file's SHA-256 and original path are recorded in
[PROVENANCE.json](PROVENANCE.json). Build output, datasets, model weights,
vendored toolchains and secrets were excluded by rule; see
`docs/ARCHITECTURE.md` § Provenance policy.

## License

MIT — see [LICENSE](LICENSE).
