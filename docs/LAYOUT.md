# Layout — Quantum Base & Communication Stack

Every path below exists in this repository. "Exported" means recorded in
`PROVENANCE.json`; "scaffold" means added around the export (docs, CI, config)
and deliberately not hashed.

- Exported: **100 files, 472,059 bytes**
- Scaffold at time of review: `README.md`, `verify.py`, `docs/`, `.github/`,
  `Makefile`, `LICENSE`, `pyproject.toml`, `.gitattributes`, `.gitignore`
- Hard dependency: **numpy only** (redis/fakeredis/weave_summer_os/qiskit optional)

Related: [README](../README.md) · [Architecture](ARCHITECTURE.md) · [Review](REVIEW.md).

---

## 1. Top-level map

```
quantum-stack/
├── README.md                  entry, quick start, limitations
├── verify.py                  self-check: hashes, py_compile, README links
├── PROVENANCE.json            100 entries: source path, source hash, export hash
├── Makefile                   verify / base / comm / test
├── pyproject.toml             metadata, numpy dep, pytest rootdir + testpaths
├── LICENSE                    MIT
├── .github/workflows/ci.yml   verify + two script suites
├── docs/
│   ├── ARCHITECTURE.md        state/gate model, layers, flows, cross-repo edges
│   ├── REVIEW.md              commands, evidence, findings F1-F15
│   └── LAYOUT.md              this file
├── quantum_base/              simulator (11 modules, ~1,900 LOC + tests/example)
├── quantum_comm/              stack on the simulator (18 files, ~4,400 LOC incl. legacy)
├── qis_virt_lab/              RTL/PCU lab (6 scripts, ~880 LOC + artifacts)
├── qis_videos/                teaching-video scripts + publish metadata
├── tests/                     orphan suite for scripts/qkd_audit.py
└── tests_qis_perf/            orphan suite for the qis_perf package
```

---

## 2. `quantum_base/` — the simulator

```
quantum_base/
├── __init__.py                public surface (17 names), __version__ = 0.1.0
├── state.py                   StateVector, gate matrices, measurement/collapse
├── density.py                 DensityMatrix, partial trace, entropy, fidelity
├── entanglement.py            Bell/GHZ, bipartite entropy, analytic CHSH
├── channel.py                 bit/phase flip, depolarizing, amplitude damping
├── qec.py                     repetition-3 + Shor-9 code, Pauli-string measurement
├── qkd.py                     BB84 with sifting, QBER, intercept-resend Eve
├── teleport.py                3-qubit teleportation
├── algorithms.py              Grover, QFT/IQFT, VQE (H2 + 2x2)
├── circuit.py                 Circuit DSL, optional Qiskit conversion
├── verification.py            is_normalized / is_unitary / is_hermitian / is_psd / trace_one
├── README.md                  module-level rationale and usage
├── examples/
│   └── demo_quantum.py        prints entropy ln2, CHSH 2.828, fidelity 1
└── tests/
    ├── conftest.py            puts repo root on sys.path
    ├── test_quantum_base.py   AUTHORITATIVE: 475 checks, exit 1 on failure
    ├── test_platform_ext.py   28 checks: algorithms / QEC / circuit
    └── cross_validate_qiskit.py  6 comparisons; self-skips without qiskit
```

Where to add: a gate → `state.GATES` + `Circuit.gate`; a channel → `channel.py`
Kraus pattern; an observable → `density.py`; a protocol → new module + export in
`__init__.py`.

## 3. `quantum_comm/` — storage, transport, orchestration

```
quantum_comm/
├── __init__.py                exports 8 names, __version__ = 0.1.0
├── _helpers.py                canonical JSON, sha256 digests, flat-index bits,
│                              reduced entropy (no full density matrix)
├── sql.py                     QuantumSQL / QuantumTable / QuantumRow
├── tx.py                      AdaptiveConcurrentTransmitter + ConcurrentTxConfig
├── container.py               QuantumContainer (kron tensor product, snapshots)
├── vc.py                      QuantumVersionControl (commit/branch/merge/log)
├── protocol.py                QuantumDataProtocol, 7 layers, QDP2 + CRC32
├── demo.py                    five demos, prints stats
├── legacy_paper_crane_enhanced.py  DEPRECATED pseudo-quantum original (46 KB)
├── backends/
│   ├── __init__.py            exports the three backends
│   ├── storage.py             StorageBackend: memory | sqlite (3 tables)
│   ├── queue.py               QueueBackend: memory | redis (LPUSH/BRPOP)
│   ├── runtime.py             RuntimeBackend: none | pcb | subprocess
│   └── README.md              backend contract + honesty notes
├── examples/
│   └── demo_backends.py       sqlite + fakeredis + pcb demo (pcb fails here)
└── tests/
    ├── conftest.py            repo root on sys.path
    ├── test_quantum_comm.py   AUTHORITATIVE: 153 assertions across 5 classes
    └── test_backends.py       7 tests, 5 pass, 2 need weave_summer_os
```

Where to add: a SQL verb → `QuantumSQL._execute_*` + `explain`; a backend kind →
the owning class's methods and its `kind` whitelist; an observable → `QuantumRow`
property + `QuantumTable._evaluate_where`.

## 4. `qis_virt_lab/` — simulator ↔ RTL core

```
qis_virt_lab/
├── truecore.py                TrueCore: qis_top | cru_chip | cru_prog, lir_to_cru
├── qbase.py                   QuantumBase: QTMDriver 256q + 2-qubit truth vector
├── qchain.py                  LirOp, QisChain, VirtualPcu, VirtualPcuPool
├── circuits.py                double-domain QuantumCircuit + factories
├── encodelab.py               E1 QSL→qslc→.qis2→RTL, E2 direct LIR
├── run_lab.py                 entry point, writes lab_results.json
├── tb_cru_prog.v              program-loadable full-chip testbench
├── lab_results.json           RECORDED evidence from the monorepo run
└── README.md                  design, upgrade notes, measured numbers
```

`lab_results.json` keys: `engine`, `cru_chip`, `cru_prog`, `aware_sched`,
`bell_after`, `pool`, `encode_lab`. It is an **artifact**, not regenerable from
this checkout (see [Review F4](REVIEW.md#f4)).

Where to add: a wave op → `circuits.WAVE_OPS` + `qchain.OP_NAMES`; a schedule
policy → `VirtualPcuPool.schedule_aware_round`; an engine → `TrueCore` branch.

## 5. `qis_videos/` — teaching package

```
qis_videos/
├── README.md                  519 lines: 12 episodes, recording/publishing plan
├── demos/
│   ├── ep01_hello_qis/README.md      … one per episode, 01-12
│   ├── ep02_18_instructions/README.md
│   ├── … ep03-ep11 …
│   └── ep12_gcc/README.md
└── publish/
    ├── all_episodes.json      generated metadata for all 12 episodes
    ├── index.md               site landing page
    ├── publish_checklist.md   pre-publish checklist
    ├── schedule/publish_schedule.md
    ├── bilibili/ep01_meta.txt … ep12_meta.txt
    └── youtube/ep01_meta.txt … ep12_meta.txt + ep01_chapters.txt … ep12_chapters.txt
```

`publish_videos.py` at the repository root regenerates `publish/` from its
embedded episode table. Running it **writes files**, so it is a content change,
not a check. Demo outlines reference scripts (`qsl_compiler.py`, `qis_debugger.py`,
`qis_perf`) that live in the monorepo.

## 6. Orphan suites

```
tests/test_qkd_audit.py        imports scripts/qkd_audit.py — not exported
tests_qis_perf/test_qis_perf.py imports qis_perf — not exported
```

They are retained because `PROVENANCE.json` records them and because deleting
tests to get a green build is the failure this review penalizes. They are
excluded from `pyproject.toml`'s `testpaths` and from CI; see
[Review F1/F2](REVIEW.md#f1).

## 7. Entry points

| Purpose | Command | Exit semantics |
|---|---|---|
| repository self-check | `python verify.py` | 0 = provenance, compile, README links all pass |
| simulator suite | `python quantum_base/tests/test_quantum_base.py` | 1 if any of 475 checks fails |
| comm suite | `python -X utf8 quantum_comm/tests/test_quantum_comm.py` | 1 on first failed assertion |
| backend suite | `python -X utf8 quantum_comm/tests/test_backends.py` | 1 today (pcb import) |
| platform extensions | `python quantum_base/tests/test_platform_ext.py` | 1 if any of 28 checks fails |
| Qiskit parity | `python quantum_base/tests/cross_validate_qiskit.py` | 0 with skip if qiskit absent |
| pytest subset | `python -m pytest` | 0; 12 tests from the two green suites |
| simulator demo | `python quantum_base/examples/demo_quantum.py` | 0 |
| comm demo | `python -X utf8 quantum_comm/demo.py` | 0 |
| backends demo | `python -X utf8 quantum_comm/examples/demo_backends.py` | 1 here (pcb) |
| virtual lab | `python qis_virt_lab/run_lab.py` | 1 here (weave_summer_os) |
| publish metadata | `python publish_videos.py` | 0 but rewrites `qis_videos/publish/` |

`make verify`, `make base`, `make comm`, `make test` wrap the first three.

## 8. Conventions

- **Script-first tests.** Each suite is runnable as a script, prints
  `[PASS]`/`[FAIL]` lines, ends with `RESULT: N passed, M failed`, and exits
  non-zero on failure. Three `check()` implementations only count and print — they
  are invisible to pytest ([Review F5](REVIEW.md#f5)).
- **Determinism.** Every stochastic API accepts `rng=`; tests seed
  `np.random.default_rng(42)`.
- **Numbers as contracts.** `ln 2`, `2√2`, QBER `0.25`, fidelity `1`, purity
  `1/2^n`, syndrome tables — the docs quote them and the tests assert them.
- **Provenance.** New source files are *not* added to `PROVENANCE.json`;
  `.py` files are `py_compile`d by `verify.py`, so syntax errors anywhere are
  caught.
- **Language.** Code identifiers and APIs are English; module docstrings and
  several module READMEs are Chinese. This docs set is English for consistency
  with the root README.

## 9. Size profile

| Directory | Files | Size | Notes |
|---|---:|---:|---|
| `quantum_comm/` | 18 | 172 KiB | 4,422 py lines: 1,325 legacy, 787 tests, 2,112 live library |
| `qis_videos/` | 53 | 91 KiB | data only |
| `quantum_base/` | 17 | 102 KiB | 2,559 py lines: 1,900 modules, 596 tests, 63 example |
| `qis_virt_lab/` | 9 | 64 KiB | includes `lab_results.json` (12 KiB) and a 6 KiB testbench |
| root (exported) | 1 | 18 KiB | `publish_videos.py` |
| `tests_qis_perf/` | 1 | 12 KiB | orphan |
| `tests/` | 1 | 2 KiB | orphan |

The two dependency-light packages total ≈7,000 lines of Python, of which ≈1,325
are the deprecated legacy module and ≈1,380 are tests; live library code is
≈4,000 lines. The rest of the repository is recorded artifacts and teaching
material.
