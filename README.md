# Quantum Base & Communication Stack

[![CI](https://github.com/yuhang997613/quantum-stack/actions/workflows/ci.yml/badge.svg)](https://github.com/yuhang997613/quantum-stack/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A dependency-light **quantum simulator** (`quantum_base`), a **communication /
storage / orchestration stack** built on top of it (`quantum_comm`), the **BB84 /
teleportation / QEC** protocol flows, a **virtual lab** that bridges the simulator
to a real RTL core (`qis_virt_lab`), and a **12-episode teaching-video package**
(`qis_videos`).

> One repository, one subproject — part of the [open research portfolio](https://github.com/yuhang997613/research-portfolio). Extracted from the WeaveSummer monorepo (source commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`).
>
> **What this is not.** There is no quantum hardware here and no claim of
> quantum advantage. Every "quantum" object is a state vector / density matrix
> evolved with real linear algebra on a classical CPU. QKD is a protocol-level
> simulation, not a key-distribution appliance.

## What is in here

| Component | Role | Deps | Runs standalone? |
|---|---|---|---|
| [`quantum_base`](quantum_base/README.md) | State-vector + density-matrix engine, gates, measurement, noise channels, entanglement, Grover/QFT/VQE, repetition-3 and Shor QEC, BB84, teleportation | numpy | **yes** |
| [`quantum_comm`](quantum_comm/__init__.py) | Quantum SQL, adaptive transmitter, container, version control, 7-layer data protocol — all on `quantum_base` | numpy | **yes** |
| [`quantum_comm/backends`](quantum_comm/backends/README.md) | Pluggable engineering backends: sqlite storage, redis queue, pcb/subprocess runtime | numpy, optional redis | sqlite/redis/subprocess **yes**; `pcb` needs `weave_summer_os` |
| [`qis_virt_lab`](qis_virt_lab/README.md) | Virtual PCU pool + QIS chain scheduler on a real RTL core; QSL → qslc → `.qis2` encode lab | monorepo siblings | no (needs `weave_summer_os`, RTL sources, `qslc.exe`) |
| [`qis_videos`](qis_videos/README.md) | 12 episode scripts, Bilibili/YouTube metadata, publish schedule | none | data only |
| `tests/`, `tests_qis_perf/` | Tests for monorepo modules that were **not** exported | `qis_perf`, `scripts/qkd_audit.py` | no (see [review](docs/REVIEW.md)) |

100 exported files, 472,059 bytes tracked in `PROVENANCE.json`; the docs, CI,
`verify.py` and `pyproject.toml` around them are scaffold added after export.

## Why

The pre-review code in this area — still shipped as
`quantum_comm/legacy_paper_crane_enhanced.py` for traceability — implemented
"quantum SQL / containers / version control" as hashes, random numbers and
string labels over ordinary Python objects. Nothing in it was unitary, nothing
was normalised, and no test could tell it apart from a classical mock.

`quantum_base` exists to replace that with claims a test can adjudicate:

- state vectors are normalised, `‖ψ‖ = 1`;
- every gate matrix satisfies `U†U = I`;
- density matrices are Hermitian, PSD and trace-1;
- a Bell pair has reduced entropy `ln 2`, and CHSH reaches `2√2` but not beyond;
- noise channels are CPTP and preserve the trace;
- teleportation fidelity is exactly `1`;
- BB84 over an ideal channel has QBER `0`, and an intercept-resend eavesdropper
  is detectable at the textbook `≈ 0.25`.

`quantum_comm` then re-implements the five legacy classes on that engine, keeping
the public names so the monorepo bridge keeps working, and adds real engineering
backends (sqlite file persistence, redis queues, process runtimes).

## Components

### `quantum_base` — the engine

| Module | Contents |
|---|---|
| `state.py` | `StateVector`: I/X/Y/Z/H/S/T, RX/RY/RZ/P/U3, CNOT/CZ/SWAP/Toffoli, Born-rule measurement with projection collapse |
| `density.py` | `DensityMatrix`: mixtures, partial trace, purity, von Neumann entropy, fidelity, trace distance |
| `entanglement.py` | 4 Bell states, n-qubit GHZ, bipartite entropy, analytic CHSH |
| `channel.py` | bit-flip, phase-flip, depolarizing, amplitude damping, generalised amplitude damping |
| `qec.py` | repetition-3 code (syndrome via Pauli-string measurement) and 9-qubit Shor code |
| `qkd.py` | BB84 with sifting, QBER and optional intercept-resend eavesdropper |
| `teleport.py` | 3-qubit teleportation with Pauli correction |
| `algorithms.py` | Grover (n ≤ 8), QFT/IQFT + unitary, VQE for H₂ and for a general 2×2 Hamiltonian |
| `circuit.py` | small circuit DSL, optional Qiskit round-trip |
| `verification.py` | `is_normalized`, `is_unitary`, `is_hermitian`, `is_psd`, `trace_one` |

### `quantum_comm` — the stack

| Class | Module | What is actually quantum |
|---|---|---|
| `QuantumSQL` / `QuantumTable` / `QuantumRow` | `sql.py` | each row is a pure state; the payload's sha256 drives an RX/RY + CNOT encoding circuit |
| `AdaptiveConcurrentTransmitter` | `tx.py` | 3-qubit repetition code over a real bit-flip channel, majority-vote decode |
| `QuantumContainer` | `container.py` | global state is the true tensor product; dependencies get a real Bell pair |
| `QuantumVersionControl` | `vc.py` | commits are content-addressed deep copies; merge is a renormalised superposition |
| `QuantumDataProtocol` | `protocol.py` | 7 observable layers, CRC32 framing, retry on damaged frames |

### Engineering backends

`StorageBackend(kind="memory" | "sqlite")`,
`QueueBackend(kind="memory" | "redis")`,
`RuntimeBackend(kind="none" | "pcb" | "subprocess")`. See
[the backend contract](quantum_comm/backends/README.md).

## Quantum model

**State layout.** A pure state is a complex tensor of shape `(2,)*n`, axis `i`
being qubit `i`. Flattened C-order, qubit `q` owns bit `n-1-q` of the index, so
`x(1)` on two qubits lights flat index `1` and `x(0)` lights flat index `2`.
A density matrix is laid out `(2,)*n + (2,)*n` (ket axes, then bra axes).

**Gates and measurement.** Gates are applied by axis permutation + reshape +
matrix multiply, so an `n`-qubit state is never expanded to a `2^n × 2^n`
operator. Measurement samples the requested subset by Born's rule, projects the
matching subspace, and renormalises; an unmeasured qubit keeps its correlations.
All randomness comes from an injected `numpy.random.Generator`, so a run is
reproducible from its seed.

**Noise.** Channels act on the density matrix:

| Channel | Map | Landmark |
|---|---|---|
| bit flip | `(1-p)ρ + p XρX` | `p=0` identity |
| phase flip | `(1-p)ρ + p ZρZ` | `Z|+⟩ = |−⟩` |
| depolarizing | `(1-p)ρ + p I/2` per qubit | `p=1` → purity `1/2^n` |
| amplitude damping | Kraus `K0, K1` | `γ=1` relaxes `|1⟩` to `|0⟩` |
| generalised damping | 4 Kraus operators | thermal fixed point |

Note the two qubit-numbering conventions that meet here: `StateVector` indexes
axes, while `channel._lift_operator` builds a Kronecker chain with qubit `q` at
position `n-1-q` (little-endian flat bit). `qec.repetition3_qec_cycle` converts
explicitly; see [the review](docs/REVIEW.md#f9) for the hazard this creates.

**Entanglement and algorithms.** Bell/GHZ construction is direct, not
gate-simulated. CHSH is computed from the closed-form expectation (no sampling,
despite the `shots` argument). Grover uses `R = ⌊π/4·√N⌋` iterations and
`grover_success_probability` gives the matching `sin²((2R+1)θ)`. QFT is a gate
sequence whose full unitary equals the numpy DFT matrix element-wise; VQE is
deterministic (grid + Nelder-Mead / golden section), not shot-based.

## Communication, storage and orchestration

```
        QuantumDataProtocol          7 layers, QDP2 frame + CRC32, retries
        AdaptiveConcurrentTransmitter  3-qubit repetition code over bit-flip
        QuantumContainer             kron(...) global state, Bell entanglement
        QuantumVersionControl        content-addressed commits, superposition merge
        QuantumSQL                   deterministic data -> pure state, SQL subset
                        │
                        ▼
                  quantum_base: StateVector, DensityMatrix, channels, entropy
                        │
        ┌───────────────┼────────────────┬──────────────────┐
     StorageBackend  QueueBackend    RuntimeBackend      (in-memory defaults)
      memory/sqlite   memory/redis    none/pcb/subprocess
```

- **SQL** supports `CREATE TABLE`, `INSERT ... VALUES (<json>)`,
  `SELECT * [WHERE ...]`, `UPDATE ... SET gate=<name>`, `DELETE`. `WHERE` may
  filter on `row_id`, `amplitude`, `phase`, `entropy`, `entanglement`; unknown
  fields raise instead of silently matching everything.
- **Storage** persists tables, rows, complex amplitudes and a transaction log to
  sqlite. Re-opening the same path restores every row (verified by re-reading
  amplitudes, not just JSON metadata).
- **Transmitter** hashes the payload to one logical bit, encodes it as
  `|000⟩`/`|111⟩`, pushes all three qubits through a bit-flip channel at the
  channel's `error_rate`, measures in the Z basis and majority-votes. A single
  flip is corrected; two or more are reported as `success=False`.
- **Container** appends each micro-service as `|0…0⟩` via `kron`, so earlier
  entanglement survives; adding a service with a dependency applies `H` + `CNOT`
  across the pair. Snapshots are deep copies and restore really restores.
- **Version control** hashes `{message, author, branch, parent, state}` into a
  16-hex commit id; `checkout` restores the tip state; `merge` stores
  `(ψ_target + ψ_source)/‖·‖`.
- **Protocol** emits `QDP2 | length | JSON` with a CRC32; `transmit` retries on
  drops and on CRC failure up to `max_retries`; `receive` re-checks the CRC and
  raises `ValueError` on damage.

## QKD flows

### BB84 (simulated, in `quantum_base/qkd.py`)

1. Alice draws random bits and bases; a `0/1` in the Z basis prepares `|0⟩/|1⟩`,
   in the X basis `|+⟩/|−⟩`.
2. Bob draws an independent random basis and measures.
3. Sifting keeps the positions where the bases agree (≈ 50 %).
4. QBER is the disagreement rate over the sifted key.
5. With `eavesdrop=True`, Eve measures in a random basis and **re-prepares** the
   photon in the basis she used, then Bob measures. The re-preparation is
   load-bearing: an earlier version reused the collapsed state and inflated QBER
   from ≈ 0.25 to ≈ 0.368 (fixed 2026-10-09; see the comment in `qkd.py`).

Observed in this repository: ideal channel QBER `0.0000`, eavesdropper QBER
`0.2440` over 400 photons × 60 seeds (recorded in the module comment); a single
`BB84(length=2000).run()` in the test suite asserts `err == 0.0` and
`err > 0.0` with Eve.

### Teleportation (`quantum_base/teleport.py`)

Prepare `|ψ⟩` on qubit 0, a Bell pair on (1,2), apply `CNOT(0→1)` then `H(0)`,
measure qubits 0 and 1, apply `X^{m1} Z^{m0}` on qubit 2. Fidelity is compared
through the reduced density matrix and equals `1`.

### QEC flows (`quantum_base/qec.py`)

- **Repetition-3:** encode with `CNOT(0→1) CNOT(0→2)`; measure `Z0Z1` and `Z1Z2`
  by Pauli-string measurement (Born sampling + projection); correct the single
  flipped qubit; decode with the inverse CNOTs and trace out qubits 1–2.
- **Shor-9:** the 9-qubit code word with its eight stabiliser generators; any
  single-qubit `X` or `Z` error is corrected back to fidelity `1`.

### What these flows do **not** do

No privacy amplification, no authentication, no Cascade/error correction, no
abort threshold, no key store. `tx.py`'s `QKD_BB84` protocol name is a routing
label, not an actual key exchange. The audit gate suite that would have checked
`GO/NO-GO` decisions (`tests/test_qkd_audit.py`) points at `scripts/qkd_audit.py`,
which was not exported — see [the review](docs/REVIEW.md#f1).

## Quick start

```bash
# from this repository, no install required (numpy only)
python verify.py                                   # hashes, compile, README links
python quantum_base/tests/test_quantum_base.py     # 475 checks
python -X utf8 quantum_comm/tests/test_quantum_comm.py   # 153 assertions
```

Installable form (flat layout, two packages; `pyproject.toml` declares the
metadata and `numpy` — a build needs setuptools ≥ 68 and network for build
isolation):

```bash
python -m pip install -e .            # numpy only
python -m pip install -e ".[backends]"  # + redis / fakeredis
```

```python
from quantum_base import StateVector, DensityMatrix, bell_pair, chsh_value, BB84

sv = StateVector(2)
sv.h(0).cnot(0, 1)                                  # |Φ+⟩
rho = DensityMatrix.from_state_vector(sv.amplitudes)
print(rho.partial_trace([1]).von_neumann_entropy()) # 0.693147 = ln 2
print(chsh_value())                                 # 2.828427 = 2√2
print(BB84(length=512).run()[-1])                   # QBER 0.0

from quantum_comm import QuantumSQL
db = QuantumSQL(db_name="demo")
db.create_table("rows", n_qubits=3)
db.execute('INSERT INTO rows VALUES ({"id": 1})')
print(db.execute("SELECT * FROM rows")["results"][0]["max_amplitude"])
```

## Tests

The authoritative entry points are **scripts**, not pytest plugins: they print
one line per check and exit non-zero on any failure. Results below were produced
on 2026-11-25 with Python 3.13.5, numpy 2.1.3, pytest 8.3.4, qiskit 2.4.0.

| Suite | Command | Observed | Exit |
|---|---|---|---|
| repository self-check | `python verify.py` | provenance, compile, links all `ok`; `PASS` | 0 |
| simulator | `python quantum_base/tests/test_quantum_base.py` | `475 passed, 0 failed` | 0 |
| comm stack | `python -X utf8 quantum_comm/tests/test_quantum_comm.py` | `153 assertions across 5 classes` | 0 |
| platform extensions | `python quantum_base/tests/test_platform_ext.py` | `28 passed, 0 failed` | 0 |
| Qiskit cross-check | `python quantum_base/tests/cross_validate_qiskit.py` | `6 passed, 0 failed` | 0 |
| pytest (configured subset) | `python -m pytest` | `12 passed` | 0 |
| backends | `python -X utf8 quantum_comm/tests/test_backends.py` | 5 passed, **2 failed** (needs `weave_summer_os` for `pcb`) | 1 |
| monorepo audit tests | `python -m pytest tests` | **ERROR**: `scripts/qkd_audit.py` missing | 1 |
| monorepo perf tests | `python -m pytest tests_qis_perf` | **ERROR**: `qis_perf` not exported | 2 |

CI runs `verify.py` plus the two green script suites (see
`.github/workflows/ci.yml`). `pyproject.toml` pins pytest to those two suites so a
bare `pytest` is green as well. The failing suites are kept for provenance and
documented rather than deleted.

## Applications

- **Teaching:** every primitive has a number a student can check by hand —
  `ln 2`, `2√2`, QBER `0.25`, fidelity `1`.
- **Protocol prototyping:** swap in a channel, a code or a measurement strategy
  and read the fidelity/QBER/entropy back.
- **Backend sketches:** sqlite/redis/process backends show how a quantum-flavoured
  data layer would attach to ordinary infrastructure.
- **Video course:** `qis_videos` scripts and publish metadata for a 12-episode
  QIS series; `qis_virt_lab` records the simulator ↔ RTL-core bridge used as
  episode evidence.

## Limitations

- **Classical simulation only.** Memory is `2^n` amplitudes; the container guards
  at 24 qubits, the lab at 256 *virtual* qubits with a 2-qubit truth vector.
- **Small-scale algorithms.** Grover is validated at 2–3 qubits, QFT at 2–4, VQE
  is deterministic and unshaded.
- **QKD is protocol-level.** No authentication, privacy amplification, error
  correction or key management; the eavesdropper is a single intercept-resend
  model.
- **Mixed qubit-order conventions** between the state engine and the channel
  lifting code (documented, converted explicitly in QEC).
- **Cross-repo gaps.** `qis_virt_lab` needs `weave_summer_os`, root-level RTL
  sources and `target/release/qslc.exe`; the `pcb` runtime needs
  `weave_summer_os/kernel/process.py`; `tests/` needs `scripts/qkd_audit.py`;
  `tests_qis_perf/` needs `qis_perf`.
- **Stale numbers.** `quantum_base/README.md` and `demo_quantum.py` still print
  "469 asserts"; the suite now reports 475.
- **Legacy file.** `legacy_paper_crane_enhanced.py` is deprecated, classical, and
  still advertises Docker/K8s integration that the replacement does not claim; it
  is not part of the package API.
- **No lint/type gate.** `verify.py` compiles and hashes; it does not run ruff,
  mypy, or the behavioral suites.

## Provenance

Extracted from the WeaveSummer monorepo at commit
`a68ec4a0ce57ee1e455592095faafa563aa9da41`. Every exported file's source path,
source hash and export hash is recorded in [`PROVENANCE.json`](PROVENANCE.json);
`verify.py` re-hashes all 100 entries (line endings normalised for text files).
The post-export scaffold — `README.md`, `verify.py`, `docs/`, `.github/`,
`Makefile`, `LICENSE`, `pyproject.toml` — is deliberately outside that manifest,
so documentation edits cannot launder a content change.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — state/gate model, backend layering,
  protocol flows, cross-repo edges.
- [Layout](docs/LAYOUT.md) — every directory, entry point and artifact.
- [Review](docs/REVIEW.md) — commands, evidence, findings and open gaps.
- [Makefile](Makefile) — `make verify`, `make base`, `make comm`, `make test`.

## License

MIT — see [LICENSE](LICENSE).
