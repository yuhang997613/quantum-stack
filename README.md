# Weave Quantum — Quantum Primitives, Comm Backends, Virtual Lab & Device Physics

[![CI](https://github.com/yuhang997613/weave-quantum/actions/workflows/ci.yml/badge.svg)](https://github.com/yuhang997613/weave-quantum/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> Part of the **WeaveSummer** research portfolio — [all repositories](https://github.com/yuhang997613?tab=repositories).


Python slice of the **WeaveSummer** compute-fabric monorepo. It carries three layers that
actually execute — `quantum_base` (real linear-algebra quantum engine), `quantum_comm`
(communication / storage / orchestration objects built on it) and `qis_virt_lab`
(true-core × quantum-base virtualization) — plus teaching material (`qis_videos`) and a
set of standalone device-physics / performance studies (QTM adaptive quantization, gate /
S/D / MTJ tunneling, STT and VCMA write models, PEMQT evaluations).

> **中文简介**：本仓库是 WeaveSummer 全栈计算架构拆分出的「Quantum Base, Comm Backends &
> Virtual Lab」子项目，保留原始目录布局与导入路径。`quantum_base` / `quantum_comm` 是
> 可执行、可测试的正式量子域；`qis_virt_lab` 与 PEMQT/器件物理脚本依赖兄弟仓库模块，
> 在本切片内需要额外检出才能跑通（见下文「运行边界」）。

## Status

| Claim | Evidence (run in this checkout, Python 3.13.5, Windows) |
|---|---|
| Repository self-check | `python verify.py` → `ok provenance / ok python-compile / ok readme-links`, `PASS`, exit 0 |
| quantum_base suite | `python quantum_base/tests/test_quantum_base.py` → `===== RESULT: 475 passed, 0 failed =====`, exit 0, 1.75 s |
| quantum_comm suite | `python quantum_comm/tests/test_quantum_comm.py` → `PASSED 153 assertions across 5 classes (quantum_comm)`, exit 0, 1.60 s |
| qiskit cross-validation | `python quantum_base/tests/cross_validate_qiskit.py` → `CROSS-VAL: 6 passed, 0 failed`, exit 0 |
| pytest collection | `python -m pytest quantum_base/tests quantum_comm/tests -q` → `24 passed, 2 failed, 1 deselected` with `--deselect ...::test_shor_full_qec` (3.11 s); the *full* run exceeds the 120 s budget because of that one test |
| Backends backend suite | `python quantum_comm/tests/test_backends.py` → exit 1: `ImportError: pcb runtime 需要 weave_summer_os/kernel/process.py` |

Failure detail: the two pytest failures (`test_runtime_pcb`,
`test_container_runtime_integration`) are *missing sibling repository*, not broken quantum
math — `RuntimeBackend(kind="pcb")` imports `weave_summer_os/kernel/process.py`, which is
not part of this slice. Full analysis in [docs/REVIEW.md](docs/REVIEW.md).

## What is in here

| Component | Files | Python | Size | Purpose |
|---|---:|---:|---:|---|
| `(root)` | 54 | 30 | 977 KiB | PEMQT evaluations, device physics (QTM / tunneling / STT / VCMA), `verify.py`, export metadata |
| `quantum_comm` | 18 | 17 | 174 KiB | QuantumSQL, transmitter, container, version control, 7-layer protocol, storage/queue/runtime backends |
| `quantum_base` | 17 | 16 | 102 KiB | State vectors, density matrices, channels, Bell/GHZ/CHSH, BB84, teleportation, QEC, Grover/QFT/VQE, Circuit DSL |
| `qis_videos` | 53 | 0 | 92 KiB | 12-episode QIS teaching series: outlines, demo scripts, publish metadata |
| `qis_virt_lab` | 9 | 6 | 64 KiB | True-core engine (`qis_top` / `cru_chip` / `cru_prog`), QIS chains, virtual PCU pool, encode lab |
| `tests` | 1 | 1 | 2 KiB | QKD audit test — points at `scripts/qkd_audit.py`, absent from this slice |
| `tests_qis_perf` | 1 | 1 | 12 KiB | qis_perf tests — require the `weave-qis` sibling |
| `docs` | 2 | 0 | 44 KiB | This architecture + review pair |

Totals: 156 files on disk, 71 Python files, 26,570 Python lines, 1.43 MiB.
`PROVENANCE.json` tracks the 142 imported source files (1,397,822 bytes); the remaining 14
files are export scaffolding (`verify.py`, `Makefile`, CI, licence, docs, this README,
`pyproject.toml`).

## Quick start (verified)

The library layer needs only CPython + NumPy:

```bash
git clone https://github.com/yuhang997613/weave-quantum.git && cd weave-quantum

python verify.py                                   # PASS: provenance, compile, README links
python quantum_base/tests/test_quantum_base.py     # 475 passed, 0 failed
python quantum_comm/tests/test_quantum_comm.py     # 153 assertions, exit 0
python -X utf8 quantum_base/tests/cross_validate_qiskit.py   # 6 passed (skips if qiskit absent)
```

Minimal API demo (real amplitudes, no simulation theatre):

```python
from quantum_base import StateVector, DensityMatrix, bell_pair, chsh_value

sv = StateVector(2)
sv.h(0).cnot(0, 1)                                  # |Φ+⟩ = (|00⟩+|11⟩)/√2
rho = DensityMatrix.from_state_vector(sv.amplitudes).partial_trace([1])
print(rho.von_neumann_entropy())                    # 0.6931… = ln 2
print(chsh_value())                                 # 2.828… = 2√2 (Tsirelson bound)
```

> On a `cp936`/GBK Windows console the device-physics scripts must be run as
> `python -X utf8 <script>.py`; without it they die with `UnicodeEncodeError` on the
> first non-ASCII print (observed, see REVIEW F7).

Physics models that run standalone with only NumPy (verified from a scratch copy so the
repository is not polluted with their JSON reports):

```bash
python -X utf8 vcma_write_model.py            # exit 0, 0.86 s
python -X utf8 stt_closed_loop.py             # exit 0, 1.15 s
python -X utf8 vcma_vs_stt.py                 # exit 0, 1.07 s
python -X utf8 vcma_vs_stt_spice_compare.py   # exit 0, 0.99 s
python -X utf8 qtm_adaptive_quant.py          # exit 0, 1.11 s
```

Each script writes its result JSON into the **current working directory** — run them from a
scratch directory if you do not want them added to the tree.

## Running boundary (what does *not* run in this slice)

| Entry point | Result here | Why |
|---|---|---|
| `python qis_virt_lab/run_lab.py` | exit 1, `ModuleNotFoundError: No module named 'weave_summer_os'` | needs `weave-os` (`weave_summer_os.drivers.*`), `qis_rtl` Verilog and `iverilog` |
| `python pemqt_v3_main.py` | exit 1, `ModuleNotFoundError: No module named 'pemqt_refined_performance_eval'` | module is absent even in the monorepo export set |
| `python quantum_comm/tests/test_backends.py` | exit 1 at `test_runtime_pcb` | PCB runtime needs `weave_summer_os/kernel/process.py` |
| `python tests/test_qkd_audit.py` | import error | test loads `scripts/qkd_audit.py`, which is not exported |
| `qis_videos/demos/*/README.md` | instructions only | they call `qsl_compiler.py`, `qis_debugger.py`, `qis_perf_demo.py` from sibling repos |
| `pemqt_*` evaluations | import error | need `shared_constants` / `performance_evaluator` / `qis_sim_v3_optimized` |

## Dependency matrix

| Dependency | Required by | Needed? | Present here |
|---|---|---|---|
| CPython ≥ 3.10 | everything | required | 3.13.5 |
| stdlib only (`hashlib`, `sqlite3`, `zlib`, `struct`, `deque`) | `verify.py`, `Makefile` targets, `StorageBackend`, `QueueBackend(memory)`, `RuntimeBackend(none)` | required | yes |
| NumPy | `quantum_base`, `quantum_comm`, all root physics scripts | required | 2.1.3 |
| pytest | `python -m pytest`, `tests/`, `tests_qis_perf/` | optional (script harnesses are authoritative) | 8.3.4 |
| redis-py | `QueueBackend(kind="redis")` against a real server | optional | 7.1.0 (no server used) |
| fakeredis | redis queue + protocol-over-queue tests | optional (tests skip if absent) | 2.37.1 |
| qiskit | `quantum_base/tests/cross_validate_qiskit.py`, `Circuit.to_qiskit/from_qiskit` | optional (skip path) | 2.4.0 |
| matplotlib | `kuramoto_convergence_proof.py` plots | optional | 3.10.0 |
| `weave_summer_os` (weave-os), `qis_rtl`, `qslc`, `qis_perf` (weave-qis), `realistic_refinement` / `performance_evaluator` (weave-silicon), `shared_mixins` / `shared_constants` (weave-qis), `dual_domain_bridge` / `global_pool_scheduler` (weave-neuro), `emram_unified_pool` (weave-rtl) | lab, PEMQT, closed-loop and perf paths | for those paths only | **absent** |

`redis://` is never contacted by the test suite: redis paths take an injected
`fakeredis.FakeStrictRedis()`. Nothing in this repository requires network access.

## Cross-repository dependencies

Detected unresolved imports (not stdlib, not vendored here) and their owning repository:

| Module | Owner repo | Consumers |
|---|---|---|
| `shared_constants` | weave-qis | `pemqt_cross_domain_refinement`, `pemqt_pcu_v3_consistency`, `pemqt_performance_evaluation`, `pemqt_system_throughput`, `photo_electro_magnetic_quantum_thermal_cycle` |
| `performance_evaluator` | weave-silicon | `pemqt_performance_evaluation` |
| `qis_sim_v3_optimized` | weave-qis | `pemqt_qis_fusion` |
| `realistic_refinement` | weave-silicon | `tunneling_analysis` |
| `shared_mixins` | weave-qis | `tunneling_closed_loop` |
| `dual_domain_bridge` | weave-neuro | `tunneling_closed_loop` |
| `global_pool_scheduler` | weave-neuro | `tunneling_closed_loop` |
| `emram_unified_pool` | weave-rtl | `tunneling_closed_loop` |
| `weave_summer_os.{drivers,qsl}` | weave-os | `qis_virt_lab/*`, `quantum_comm/backends/runtime.py` (PCB) |
| `qis_perf` | weave-qis | `tests_qis_perf/test_qis_perf.py` |
| `qis_rtl` + `iverilog` | weave-rtl | `qis_virt_lab/truecore.py` |

Sibling repositories are expected **next to this one**; see [DEPENDENCIES.md](DEPENDENCIES.md).

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — module map, state/gate model, backend
  layering, QKD flows, virtual-lab domains, device-physics taxonomy, cross-repo edges.
- [docs/REVIEW.md](docs/REVIEW.md) — deep-review method, command log, findings, readiness
  verdict.
- Component notes: [quantum_base/README.md](quantum_base/README.md),
  [quantum_comm/backends/README.md](quantum_comm/backends/README.md),
  [qis_virt_lab/README.md](qis_virt_lab/README.md),
  [qis_videos/README.md](qis_videos/README.md).

## Provenance

Extracted from the WeaveSummer monorepo at commit
`a68ec4a0ce57ee1e455592095faafa563aa9da41` on 2026-11-24. Every imported file's SHA-256
and original path are in [PROVENANCE.json](PROVENANCE.json); `python verify.py` re-hashes
all 142 entries on every run. Build output, datasets, weights, waveforms, vendored
toolchains and secrets were excluded by rule (`docs/ARCHITECTURE.md` § Provenance policy).
The monorepo remains the integration tree.

## License

MIT — see [LICENSE](LICENSE). Research code, not a production service; security policy in
[SECURITY.md](SECURITY.md).