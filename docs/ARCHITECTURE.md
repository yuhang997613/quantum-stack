# Architecture — weave-quantum

Scope: quantum-state primitives, communication/storage/orchestration backends, QKD and
protocol stack, QIS virtual lab, teaching material, device-physics studies and PEMQT
performance evaluations.

This document replaces the generated stub. Every statement is checkable against the files
listed in `PROVENANCE.json`; run identifiers refer to `docs/REVIEW.md` § 3.

---

## 1. Layering at a glance

```
                     ┌──────────────────────────────────────────────────────┐
  research / eval    │ root scripts: PEMQT, tunneling, STT, VCMA, QTM,      │
  (not a library)    │ universal_supremacy, kuramoto, physics_energy_…      │
                     └───────────────┬──────────────────────────────────────┘
                                     │ imports (often cross-repo)
                     ┌───────────────▼──────────────────────────────────────┐
  virtualization     │ qis_virt_lab: GATE domain → quantum_base QTM 256q    │
  lab                │               WAVE domain → QisChain → VirtualPcuPool │
                     │               → TrueCore (qis_top / cru_chip / prog) │
                     └───────────────┬──────────────────────────────────────┘
                                     │
                     ┌───────────────▼──────────────────────────────────────┐
  quantum objects    │ quantum_comm: QuantumSQL, Tx, Container, VC, Protocol│
                     │ backends: Storage(memory|sqlite), Queue(memory|redis),│
                     │           Runtime(none|pcb|subprocess)               │
                     └───────────────┬──────────────────────────────────────┘
                                     │ real linear algebra
                     ┌───────────────▼──────────────────────────────────────┐
  engine             │ quantum_base: StateVector, DensityMatrix, channels,  │
                     │ Bell/GHZ/CHSH, BB84, teleport, QEC, Grover/QFT/VQE,  │
                     │ Circuit DSL — NumPy only, deterministic via rng       │
                     └──────────────────────────────────────────────────────┘
```

Import direction is strictly downward. `quantum_base` never imports `quantum_comm`; the
only third-party import in either package is NumPy.

---

## 2. Module map

| Path | Role | Key symbols | Depends on |
|---|---|---|---|
| `quantum_base/state.py` | Pure-state engine, gates, measurement | `StateVector`, `GATES`, `rx/ry/rz/u3`, `cnot/cz/swap`, `_apply_toffoli` | NumPy |
| `quantum_base/density.py` | Mixed states, partial trace, entropy, fidelity | `DensityMatrix.from_state_vector/from_mixture`, `partial_trace`, `purity`, `von_neumann_entropy`, `fidelity`, `trace_distance` | `verification` |
| `quantum_base/entanglement.py` | Bell/GHZ preparation, bipartite entropy, CHSH | `bell_pair`, `ghz_state`, `von_neumann_entropy_of_state`, `chsh_value` | `state`, `density` |
| `quantum_base/channel.py` | CPTP noise channels | `bit_flip_channel`, `phase_flip_channel`, `depolarizing_channel`, `amplitude_damping_channel`, `apply_channel` | `density` |
| `quantum_base/qkd.py` | BB84 with optional intercept–resend Eve | `BB84.run(eavesdrop=…)` | `state` |
| `quantum_base/teleport.py` | 3-qubit teleportation | `teleport(theta, phi, rng)` | `state`, `density` |
| `quantum_base/qec.py` | Repetition-3 and Shor-9 codes | `encode/decode_repetition3`, `encode_shor`, `shor_qec_cycle`, `shor_generators`, `apply_pauli`, `measure_pauli_string` | `state`, `density`, `channel` |
| `quantum_base/algorithms.py` | Teaching-grade algorithms | `grover_search`, `apply_qft`, `qft_gates`, `vqe_1qubit`, `vqe_h2` | `state` |
| `quantum_base/circuit.py` | Gate-sequence DSL | `Circuit`, `to_qiskit`/`from_qiskit` (optional) | `state` |
| `quantum_base/verification.py` | Numeric predicates for tests | `is_normalized`, `is_unitary`, `is_hermitian`, `is_psd`, `trace_one` | NumPy |
| `quantum_comm/sql.py` | Row = quantum state; SQL surface | `QuantumSQL`, `QuantumTable`, `QuantumRow` | `quantum_base`, `_helpers` |
| `quantum_comm/tx.py` | Repetition-code transmission | `AdaptiveConcurrentTransmitter`, `ConcurrentTxConfig` | `quantum_base` |
| `quantum_comm/container.py` | Tensor-product container of services | `QuantumContainer` | `quantum_base` |
| `quantum_comm/vc.py` | Git-like state history | `QuantumVersionControl` | `quantum_base` |
| `quantum_comm/protocol.py` | 7-layer framing with CRC32 | `QuantumDataProtocol` | `_helpers` |
| `quantum_comm/backends/storage.py` | Persistence | `StorageBackend(kind=memory\|sqlite)` | `sqlite3` |
| `quantum_comm/backends/queue.py` | Message queue | `QueueBackend(kind=memory\|redis)` | `redis`/`fakeredis` (optional) |
| `quantum_comm/backends/runtime.py` | Service runtime | `RuntimeBackend(kind=none\|pcb\|subprocess)` | `weave_summer_os.kernel` (pcb), `subprocess` |
| `qis_virt_lab/truecore.py` | Real-core engine over `qis_rtl` | `TrueCore`, `lir_to_cru`, `CRU_FAM` | `weave_summer_os.drivers.rtl_driver`, iverilog |
| `qis_virt_lab/qbase.py` | QTM 256-qubit driver shim | `QuantumBase.probe` | `weave_summer_os.drivers.qtm_driver` |
| `qis_virt_lab/qchain.py` | LIR chains + time-multiplexed virtual PCUs | `LirOp`, `QisChain`, `VirtualPcu`, `VirtualPcuPool` | `truecore` |
| `qis_virt_lab/circuits.py` | GATE/WAVE circuit control | `bell_circuit`, `os_wave_kernel`, `core18_circuit` | `qbase`, `qchain` |
| `qis_virt_lab/encodelab.py` | QSL → `.qis2` → real-core word lab | `EncodeLab` | `weave_summer_os.qsl.qis_loader` |
| root `*.py` | Device physics / PEMQT studies (see § 7) | classes listed per family | NumPy + sibling repos |

`qis_virt_lab` has **no `__init__.py`**: `run_lab.py` inserts its own directory into
`sys.path`, so its modules are imported by bare name (`import truecore`), not as a package.
That is deliberate (monorepo path compatibility) but means `import qis_virt_lab.qbase`
cannot work.

---

## 3. `quantum_base` state and gate model

### 3.1 Representation

`StateVector(n)` stores a complex tensor of shape `(2,)*n`; **axis `i` is qubit `i`**.
Flat C-order index `k` therefore reads qubit `q` as bit `(n-1-q)` — qubit 0 is the most
significant bit. The test suite pins this: `x(1)|00⟩` measures `(0,1)`, `x(0)|00⟩`
measures `(1,0)`.

Registration rules: `n_qubits >= 1`; injected amplitudes must match `(2,)*n` and are
normalised on entry (`_check_normalized`). All randomness (measurement, channel sampling,
basis choice) comes from an injected `numpy.random.Generator`, defaulting to
`np.random.default_rng()`.

### 3.2 Unitary application

Three code paths, all axis-preserving:

| k (qubits touched) | Path | Mechanism |
|---|---|---|
| 1 | `_apply_single_qubit_gate` | `moveaxis` target to front → reshape `(2, -1)` → `U @ flat` → restore |
| 2 | `_apply_two_qubit_gate` | transpose `(q0,q1,rest)` → reshape `(4, -1)` → `4×4 @ flat` → inverse transpose |
| ≥ 3 | `_apply_k_qubit_gate_general` | full axis permutation → reshape `(2^k, -1)` → `U @ flat` → inverse |

`toffoli(c0,c1,target)` bypasses the general path: it slices the `c0=c1=1` branch
(`slice(1,2)` to keep rank), flips the target axis, and writes the branch back — O(2^n)
rather than an 8×8 contraction.

Gates are the standard matrices: `I X Y Z H S T`, rotations
`RX=[[c,-is],[ -is,c]]`, `RY`, `RZ`, phase `P(φ)=diag(1,e^{iφ})`, and
`U3(θ,φ,λ)` with the Qiskit phase convention. `GATES` holds the fixed matrices;
`gates` adds the parameterised constructors.

### 3.3 Measurement

`measure(qubits, rng)` is a projective measurement of an arbitrary subset:

1. marginalise `|ψ|²` over the *unmeasured* axes;
2. `rng.choice` over the C-order-ravelled marginal;
3. invert with `unravel_index`, map bits back to the caller's qubit order;
4. zero all amplitudes outside the outcome and renormalise.

Because step 4 renormalises, a repeated measurement of a collapsed qubit is idempotent and
a partial measurement leaves the other qubits' correlations untouched. `measure_all()` is
the whole-register shorthand. `DensityMatrix.measure()` **does not exist** — the test suite
asserts its absence on purpose, so that adding it forces the multi-qubit bit-order cases to
be added at the same time.

### 3.4 Density matrices

`DensityMatrix(n)` stores a `(2,)*n + (2,)*n` tensor (ket axes then bra axes) and rejects
matrices that fail `trace_one` or `is_psd`. It provides `from_state_vector`,
`from_mixture`, `partial_trace`, `purity`, `von_neumann_entropy`, `fidelity` and
`trace_distance`. Bell-state reduced states are `I/2`, giving entropy `ln 2` — asserted,
not asserted-by-comment.

### 3.5 Protocols

* **BB84** (`qkd.py`): Alice draws bits and bases; `_prepare` builds `|0⟩/|1⟩` for Z or
  `|+⟩/|-⟩ = H|0⟩/H|1⟩` for X; Bob's `_measure` applies `H` when measuring in X and then
  measures in Z. With `eavesdrop=True` Eve measures in a random basis and **re-prepares**
  in that basis. The re-preparation is load-bearing: an earlier version reused the
  collapsed state, which left it in a rotated frame and pushed QBER from the textbook
  ~0.25 to 0.368. Sifting keeps equal-basis positions; QBER is the mismatch rate.
* **Teleportation** (`teleport.py`): prepare `|ψ⟩₀ ⊗ |Φ⁺⟩₁₂` via `U3(θ,φ,0)`; Alice does
  `CNOT(0→1)`, `H(0)`, measures qubits 0 and 1, then applies `X^{m1} Z^{m0}` to qubit 2.
  Returns `(bob_state, fidelity)`, with fidelity 1 asserted for four angles.
* **QEC** (`qec.py`): repetition-3 (encode `CNOT(0→1)`, `CNOT(0→2)`; decode by inverse
  CNOTs and tracing out qubits 1,2) and Shor-9 with eight stabiliser generators
  (`Z0Z1, Z1Z2, Z3Z4, Z4Z5, Z6Z7, Z7Z8, X0X1X2X3X4X5, X3X4X5X6X7X8`). Pauli strings are
  measured as observables: Born-rule sample of ±1 followed by a projection of the density
  matrix.
* **Algorithms** (`algorithms.py`): phase-oracle Grover for 2–3 qubits, `apply_qft` /
  `qft_unitary` verified element-wise against `F[j,k]=ω^{jk}/√N`, and two VQE variants
  minimising `⟨ψ(θ)|H|ψ(θ)⟩`.

---

## 4. `quantum_comm` — quantum objects with engineering backends

### 4.1 Row = state (QuantumSQL)

`QuantumRow.from_data(data, n_qubits)` is deterministic:

```
data → canonical JSON (sort_keys) → SHA-256 (32 bytes)
     → per 2-byte pair: RX(θ) / RY(φ) on digest-selected qubit, interleaved with CNOT diffusion
     → final amplitudes start from |0…0⟩
```

Equal data yields bit-identical states (fidelity 1); different data yields a different
state. Observables are real linear algebra: `max_amplitude`, `dominant_phase`, `entropy`
(von Neumann entropy of qubit 0 versus the rest) and `entanglement` (alias of entropy).

SQL surface: `CREATE TABLE (n_qubits=N)`, `INSERT … VALUES (<json>)` (outermost-parenthesis
matching, so `)` inside strings is safe), `SELECT * [WHERE …]`, `UPDATE … SET gate=<name>`,
`DELETE … [WHERE …]`, `explain`, `drop_table`. `WHERE` accepts
`amplitude|phase|entropy|entanglement|row_id` with `> >= < <= = == !=`; unknown fields raise
`ValueError` instead of silently matching everything. Every operation appends to
`transaction_log`.

### 4.2 Transmission, containers, version control, protocol

| Object | Model | Invariants asserted |
|---|---|---|
| `AdaptiveConcurrentTransmitter` | payload → logical bit → repetition-3 code word → per-qubit bit-flip channel → Z-basis measurement + majority vote; `transmit_concurrent` fans packets over channels | p=0 ⇒ every packet succeeds; p=0.2 ⇒ decoded error rate < 0.7·p and > 0; identical seeds ⇒ identical traces |
| `QuantumContainer` | global state = true tensor product of service registers (`kron(old, |0⟩^k)`), Bell pair per dependency edge, cap `_MAX_TOTAL_QUBITS = 24` | dimension exactly `2**total_qubits`; one Bell pair ⇒ entropy `ln 2`; two disjoint pairs ⇒ `2 ln 2`; snapshot/restore is a deep copy round-trip |
| `QuantumVersionControl` | commit = immutable deep copy + content hash; checkout restores; merge = renormalised superposition of two branch tips; `log` filters by current branch | deterministic commit ids; checkout restores amplitudes; merge equals `(a+b)/‖a+b‖`; push is incremental |
| `QuantumDataProtocol` | 7 layers, `QDP2` magic frame, CRC32, retransmission on damage, injectable `drop_rate`/`bit_flip_rate` | corrupted frame raises; permanent drop ⇒ `MAX_RETRIES_EXCEEDED` after `max_retries` attempts; `layer_status` reports 7 layers |

### 4.3 Backend layering

```
 callers:  QuantumSQL            QuantumContainer        protocol frames
              │                        │                       │
        ┌─────▼──────┐          ┌──────▼──────┐         ┌──────▼──────┐
        │ Storage    │          │ Runtime     │         │ Queue       │
        │ memory     │          │ none        │         │ memory      │
        │ sqlite ────┼─ file    │ pcb ────────┼─ kernel │ redis ──────┼─ server
        └────────────┘          │ subprocess  │         └─────────────┘
                                └─────────────┘
```

* `StorageBackend(kind="sqlite", path=…)` creates `qsql_tables`, `qsql_rows`
  (`row_id`, canonical JSON `data`, `amp_json` = re/im arrays) and `qsql_log`
  (autoincrement op log). Re-opening the same path reloads tables, rows, amplitudes and
  the transaction log.
* `QueueBackend(kind="redis")` uses `LPUSH`/`BRPOP` on a list; a client can be injected
  (`fakeredis.FakeStrictRedis()`), so tests never need a server. Payloads must be bytes.
* `RuntimeBackend(kind="pcb")` lazily loads `kernel.process.ProcessManager` from
  `weave_summer_os`, and **raises `ImportError` when that sibling is absent** — the two
  failing pytest cases. `kind="subprocess"` is a real `Popen` (demo-grade).

Backends are injectable and degradable: `memory` and `none` need no third-party package,
so the object layer never hard-depends on infrastructure.

### 4.4 QKD / protocol flows

```
BB84                             Data protocol (7 layers)
────                             ─────────────────────────
Alice bits/bases                 L7 application  payload dict
  │ prepare |0⟩,|1⟩,|+⟩,|-⟩      L6 presentation canonical JSON
  ▼                              L2 datalink     header + CRC32 frame (QDP2)
[optional Eve: measure,           │
 re-prepare in her basis]         ▼
  ▼                            channel: drop_rate / bit_flip_rate
Bob measures in random basis     │
  ▼                              ▼
sift equal-basis positions     receiver CRC check ── fail ──► NAK → retransmit
  ▼                              │ pass                        (≤ max_retries)
QBER = mismatches / sifted     L7 payload returned
(noiseless→0; Eve→~0.25)
```

`tests/test_qkd_audit.py` (not runnable in this slice — it loads the absent
`scripts/qkd_audit.py`) encodes the intended acceptance gates for a fuller audit:
baseline QBER ≤ 0.02, eavesdropped QBER in 0.15–0.35, a replay guard that blocks replays,
five named attacks `A1–A5`, and a non-empty `gaps` list that must not be polished away.

---

## 5. `qis_virt_lab` — true core × quantum base

Two instruction domains share one container:

| Domain | Ops | Executes on |
|---|---|---|
| GATE | `H X T S CNOT MEAS` | `QuantumBase` (QTM 256-qubit driver) — real 2-qubit state vector, concurrence |
| WAVE | `QQ QFT QWT WATT … TTC BARRIER` | `QisChain` LIR → `VirtualPcuPool` → `TrueCore` (RTL, cycle-accurate) |

`TrueCore` has three engines: `qis_top` (single PCU unit, default), `cru_chip` (whole-chip
self-test, compiled once and cached) and `cru_prog` (programmable full-chip harness,
`tb_cru_prog.v`, loading `cru_prog.mem`; op encoding
`[1:0] family, [4:2] subclass, [12:5] opA, [20:13] opB, [28:21] opC`, `0xFFFFFFFF` terminator).

`VirtualPcuPool(n)` time-multiplexes `n` virtual PCUs over one physical core. `QisChain`
carries policy fields `priority (0..3)`, `quota_cycles`, `barrier_group`, `cost_cycles`;
`schedule_aware_round` runs barrier groups first (all members execute once before release),
then non-group chains by priority within quota, counting `skipped` for over-quota chains
and `waited` for absent barrier members. Cycles are booked from real RTL runs.

Recorded results in `qis_virt_lab/lab_results.json` (artifact from the monorepo run, **not**
re-executed in this slice): `qis_top` self-test `halted=1 cycles=22`; `cru_chip.ok = true`;
`cru_prog` 9 instructions → `cycles=156 fails=0 PASS`; Bell circuit concurrence `0.0 → 1.0`,
entangled qubits 2, amplitudes `±0.707` at `|00⟩` and `|11⟩`; pool 16 VPCUs, 3 chains,
2 rounds; all four `aware_sched` checks true; 9 encode-lab entries (QSL → `qslc` → `.qis2`
→ OS loader → RTL words).

Known boundary: gate-level ops have **no** real-core ISA encoding — GATE runs only on
`quantum_base`; WAVE-only programs reach the RTL.

---

## 6. Device-physics taxonomy (root scripts)

| Family | Files | Core model | Artifacts / entry |
|---|---|---|---|
| QTM adaptive quantization | `qtm_adaptive_quant.py` | wave-field entropy (spatial/temporal/modal) drives tunnel-barrier state (LOW…ULTRA_HIGH) and mixed precision (2/4/8/16/32/64 bit); asymmetric amplitude/phase quantization; error feedback loop | `main()` demo; runs with NumPy only (verified) |
| Gate tunneling | `tunneling_analysis.py` (`GateTunnelingModel`) | WKB direct tunneling + Fowler–Nordheim; `φ_B` = 3.15 eV (SiO₂), 1.50 eV (HfO₂) | `TunnelingAnalysisEngine.full_report` |
| S/D tunneling | same file (`SourceDrainTunnelingModel`) | BTBT + subthreshold diffusion; Si bandgap 1.12 eV, `Nc/Nv` at 300 K | full report |
| MTJ tunneling | same file (`MTJTunnelingModel`) | coherent MgO barrier, `φ_B` 0.40 eV (P) vs 0.75 eV (AP) → TMR; Tsu–Esaki / Landauer | full report |
| Tunneling control & use | same file (`TunnelingControlStrategies`, `TunnelingUtilization`) | multi-gate, body bias, work function, dielectric engineering; TFET / sensing modes | full report |
| Tunneling closed loop | `tunneling_closed_loop.py` | pipeline stages (IntEnum) with per-stage metrics; mixes in `PhysicalDetailMixin`, `PerformanceEvalMixin` | needs weave-silicon/neuro/rtl modules |
| STT write | `stt_closed_loop.py` | Sun switching model `P_sw = 1 − exp(−(t/τ₀)·exp(−Δ(1−I/I_C0)^n))`; multi-level conductance `G = P·G_P + (1−P)·G_AP`; write–verify–retry; endurance | writes `stt_closed_loop_result.json`; runs standalone (verified) |
| VCMA write | `vcma_write_model.py` | `E = ½·C_gate·V²·(1−η)`, η = 0.85 charge recovery; MgO/CoFeB PMA; array write comparison vs STT | prints model tables; runs standalone (verified) |
| VCMA vs STT | `vcma_vs_stt.py`, `vcma_vs_stt_spice_compare.py`, `*.sp` | energy/latency/corner comparison, parasitic array model, Pareto/TRL assessment | JSON result files; run standalone (verified) |
| QTM/PEMQT evaluation | `pemqt_*` (13 files) | 5-domain PCU v3 consistency, instruction-performance mapping (23/29/45-instruction snapshots), seven domain wrappers, 22FDX vs N5 processes, energy/throughput/TOPS | JSON/CSV snapshots committed; most need `shared_constants` etc. |
| Energy derivation | `physics_energy_derivation.py`, `bennett_energy_analyzer.py` | bottom-up MAC → CU → PCU → meta-core → system energy; Bennett reversible-injection accounting | `main()` reports |
| Coupling / calibration | `adaptive_coupling_k.py`, `compute_calibration.py`, `cross_validate.py` | adaptive K coupling sweeps; calibration curves; Python↔Rust QSL cross-validation | cross-validation needs `qslc` |
| Cross-domain physics | `photo_electro_magnetic_quantum_thermal_cycle.py`, `photonic_excitation_bridge.py`, `universal_supremacy.py`, `kuramoto_convergence_proof.py` | five-domain energy cycle; photonic excitation bridge; universal compute-engine model; Kuramoto convergence with Ott–Antonsen checks | plotting needs matplotlib |

These scripts are **studies, not a package**: they print reports, write JSON/CSV into the
current directory, and several import sibling-repo constants. They are excluded from CI
beyond byte-compilation.

---

## 7. Cross-repo edges

| Module imported | Owner | Used by | Behaviour when absent |
|---|---|---|---|
| `weave_summer_os.drivers.rtl_driver` / `qtm_driver` | weave-os | `qis_virt_lab/{truecore,qbase,qchain,circuits,run_lab}.py` | `run_lab.py` exits 1 (`ModuleNotFoundError`) |
| `weave_summer_os.qsl.qis_loader` | weave-os | `qis_virt_lab/encodelab.py` | encode lab unavailable |
| `kernel.process` (inside `weave_summer_os`) | weave-os | `quantum_comm/backends/runtime.py` (`pcb`) | `ImportError`; 2 backend tests fail |
| `shared_constants` | weave-qis | five PEMQT/physics scripts | import error |
| `performance_evaluator` | weave-silicon | `pemqt_performance_evaluation.py` | import error |
| `realistic_refinement` | weave-silicon | `tunneling_analysis.py` | import error |
| `qis_sim_v3_optimized` | weave-qis | `pemqt_qis_fusion.py` | import error |
| `shared_mixins`, `dual_domain_bridge`, `global_pool_scheduler`, `emram_unified_pool` | weave-qis / weave-neuro / weave-rtl | `tunneling_closed_loop.py` | import error |
| `qis_perf` | weave-qis | `tests_qis_perf/test_qis_perf.py` | collection error |
| `qis_rtl` Verilog + `iverilog` | weave-rtl | `qis_virt_lab/truecore.py` | lab cannot execute |

Two imports are missing even from the monorepo: `pemqt_refined_performance_eval` (used by
`pemqt_v3_main.py` and `pemqt_pcu_v3_consistency.py`) and `wave_moe_router`
(`tunneling_closed_loop.py`). Those two entry points are dead as shipped.

---

## 8. Verification architecture

`verify.py` (stdlib only) runs three checks and prints `ok`/`FAIL` per check:

1. **provenance** — every `PROVENANCE.json` path exists and its SHA-256 matches the file;
2. **python-compile** — `py_compile` over every `*.py` (in a temp cfile directory);
3. **readme-links** — every relative Markdown link in `README.md` resolves.

CI (`.github/workflows/ci.yml`) runs `python -m compileall -q .` and `python verify.py` on
Python 3.11. It does **not** run the test suites.

Two test styles coexist:

| Style | Examples | Contract |
|---|---|---|
| Script harness | `quantum_base/tests/test_quantum_base.py`, `quantum_comm/tests/test_quantum_comm.py`, `test_backends.py`, `test_platform_ext.py` | module-level `check()` counter, prints `[PASS]/[FAIL]`, `sys.exit(1)` on failure, run as a script |
| pytest | `tests/test_qkd_audit.py`, `tests_qis_perf/test_qis_perf.py`, plus pytest's collection of the harness modules | plain asserts / fixtures |

Consequence: the harness modules are *also* collected by pytest, where the counter-based
`check()` gives no per-assertion report and the slow Shor case has no marker to deselect it
by default. `quantum_base/tests/conftest.py` and `quantum_comm/tests/conftest.py` only put
the repository root on `sys.path`.

`pyproject.toml` (added by this review) pins `testpaths = ["quantum_base/tests",
"quantum_comm/tests"]` and `addopts = "-ra"` so `python -m pytest` works from the repository
root instead of inheriting a parent-directory `pyproject.toml`.

---

## 9. Provenance and export policy

Included: source, specifications, tests, reproducible small fixtures, docs, committed
result snapshots (`*.json`, `*.csv`) that the reports cite.

Excluded by rule: build output (`dist/`, `target/`, `outputs/`, `runs/`), datasets and
weights (`.npz`, `.pt`, `.bin`), waveform/synthesis products (`.vcd`, `.vvp`, `.gds`), logs,
screenshots, vendored toolchains (`tools/coq`, `yosys-0.33`, `third_party`), HSM material
and secrets. The monorepo remains the canonical integration tree and retains that material.

`PROVENANCE.json` records, per file: exported `path`, monorepo `source_path`, `size`,
`source_sha256` and exported `sha256`. Export scaffolding (`verify.py`, `Makefile`, CI,
`LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, `DEPENDENCIES.md`, `README.md`, `docs/`,
`pyproject.toml`) is intentionally untracked by it; `verify.py` hashes the 142 tracked
files only.
