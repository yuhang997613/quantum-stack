# Architecture — Quantum Base & Communication Stack

This document describes the state/gate model, how the communication, storage and
orchestration layers sit on top of it, the protocol flows, and the edges that
leave this repository. It is written against the code as exported; where a
statement is verified by a test, the test is named.

Related: [README](../README.md) · [Layout](LAYOUT.md) · [Review](REVIEW.md).

---

## 1. Scope and invariants

The repository is a **layered simulator**:

```
┌──────────────────────────────────────────────────────────────────────┐
│ L7 application        user payloads, demos, lab scripts              │
│ L6 presentation       canonical JSON / QDP2 frames                   │
│ L5 session            session ids (protocol.py)                      │
│ L4 transport          CRC32 verify, NAK, retry                       │
│ L3 network            local passthrough (no routing)                 │
│ L2 datalink           QDP2 | length | JSON + CRC32                   │
│ L1 physical           simulated qubit channel (bit-flip noise)       │
├──────────────────────────────────────────────────────────────────────┤
│ quantum_comm: SQL / tx / container / vc / protocol                   │
│   each object is backed by a real StateVector or DensityMatrix       │
├──────────────────────────────────────────────────────────────────────┤
│ quantum_base: StateVector, DensityMatrix, channels, entropy, QEC,    │
│               BB84, teleportation, algorithms, Circuit DSL           │
├──────────────────────────────────────────────────────────────────────┤
│ numpy (only hard dependency)                                         │
└──────────────────────────────────────────────────────────────────────┘
```

Invariants the architecture is built to preserve:

| Invariant | Where enforced | Test |
|---|---|---|
| `‖ψ‖ = 1` after every gate, measurement and channel | `state._check_normalized` | `test_state_vector`, `test_channels` |
| `U†U = I` for every exported gate | `verification.is_unitary` | `test_state_vector` |
| `tr ρ = 1`, `ρ ⪰ 0`, `ρ = ρ†` | `DensityMatrix.__init__` | `test_density` |
| Bell reduced entropy `= ln 2` | `density.partial_trace` | `test_entanglement` |
| `CHSH = 2√2`, never above | `entanglement.chsh_value` | `test_entanglement` |
| channels are CPTP | channel Kraus/Pauli-twirl forms | `test_channels`, `test_platform_ext` |
| single-qubit error is correctable | repetition-3 / Shor cycles | `test_platform_ext::test_qec_*` |
| teleport fidelity `= 1` | reduced-state fidelity | `test_teleport` |
| determinism from an injected RNG | every stochastic call takes `rng=` | all suites use `default_rng(seed)` |

The one deliberately **absent** API is `DensityMatrix.measure()`.
`test_quantum_base.py::test_multiqubit_basis_measurement` asserts the absence so
that whoever adds it must also add the multi-qubit bit-order cases. Density-matrix
measurement exists only inside protocol code (`tx._measure_z_basis`,
`qec.measure_pauli_string`).

---

## 2. State and gate model

### 2.1 Layout and bit order

- Pure state: `complex128` tensor, shape `(2,)*n`, **axis `i` ↔ qubit `i`**.
  There is no register/endianness ambiguity inside the engine.
- Flattened C-order, qubit `q` maps to bit `n-1-q` of the index. Consequence:
  on two qubits, `x(1)` lights flat index 1 and `x(0)` lights flat index 2. This
  is pinned by `test_multiqubit_basis_measurement`.
- Density matrix: shape `(2,)*n + (2,)*n` — ket axes first, bra axes second; the
  C-order reshape to `2^n × 2^n` is exactly the matrix form (verified in
  `verification._as_matrix`).
- Flat index helpers live in `quantum_comm._helpers`
  (`flat_index_to_bits`, `bits_to_flat_index`) and agree with the engine
  (`_helpers` docstring states the convention and it is exercised by the SQL
  suite).

### 2.2 Gate application

`StateVector.apply(U, qubits)`:

1. one/two-qubit fast paths (`_apply_single_qubit_gate`, `_apply_two_qubit_gate`)
   move the target axes to the front, reshape to `2^k × 2^(n-k)`, left-multiply,
   move axes back;
2. `k ≥ 3` uses the generic axis-permute path;
3. `Toffoli` is a slice-based branch flip (`_apply_toffoli`), O(2^n), not an 8×8
   operator on the full space.

No path materialises a `2^n × 2^n` unitary for an `n`-qubit gate, which is why
`n = 20+` is still usable for specific gates.

### 2.3 Measurement

`StateVector.measure(qubits, rng)`:

1. marginalise `|ψ|²` over unmeasured axes;
2. normalise, sample a flat outcome with `rng.choice`;
3. decode the outcome onto the requested qubit order (`unravel_index` on the
   sorted measured axes);
4. keep only amplitudes matching the outcome, renormalise (`_check_normalized`).

The decode step is the historical bug surface: a swapped bit order would pass
symmetric states. The regression test enumerates **all** basis states for n=2,3
and includes asymmetric pairs (`x(1)|00⟩ → (0,1)`, `x(0)|00⟩ → (1,0)`).

### 2.4 Channels

`channel._lift_operator(op2, qubit, n)` builds `I⊗…⊗op2⊗…⊗I` with `op2` at
Kronecker position `n-1-qubit`. This is the **little-endian** companion to the
engine's axis convention: both describe the same physical qubit, but the mapping
from a qubit index to a flat bit is written twice.

Depolarizing is implemented as the Pauli-twirl identity

```
(1-p)ρ + p·I/2  =  (1 - 3p/4)ρ + (p/4)(XρX + YρY + ZρZ)
```

so no partial trace is needed and `p=1` yields maximum mixedness per qubit
(`purity = 1/2^n`).

### 2.5 Entanglement, algorithms, QEC, QKD, teleportation

- `bell_pair` and `ghz_state` write amplitudes directly; `chsh_value` applies
  `A(a) = cos a·Z + sin a·X` and `B(b)` to `|Φ+⟩`, computes `⟨Z⊗Z⟩` and sums the
  four correlators. Because `A Z A = cos 2a·Z + sin 2a·X`, this yields
  `E(a,b) = cos 2(a-b)` and `S = 2√2` analytically.
- `algorithms.qft_gates` compensates for the engine's bit order with a closing
  SWAP chain; `qft_unitary(n)` is documented as element-wise equal to the numpy
  DFT, and the shipped suite asserts `QFT ∘ IQFT = I` plus normalisation.
- `qec.measure_pauli_string` implements a projective measurement of a Pauli
  string: sample `±1` with `P(+1) = (1 + tr(Pρ))/2`, then apply
  `Π_± = (I ± P)/2` and renormalise. This is what makes syndrome extraction real
  rather than a classical parity lookup.
- `qec.repetition3_qec_cycle` converts the axis index to the channel's flat-bit
  index (`channel_q = n - 1 - q`) before injecting noise — the explicit bridge
  between the two conventions.
- `qkd.BB84` is an intercept-resend model; Eve re-prepares in her measurement
  basis (see §4.1).
- `teleport.teleport` returns `(state, fidelity)` and computes fidelity through
  `DensityMatrix.fidelity`, so the check is on the reduced state, not a label.

---

## 3. Backend layering

### 3.1 Inside `quantum_comm`

```
QuantumSQL ──uses──► StorageBackend(kind=memory|sqlite)
    │                     │ qsql_tables / qsql_rows / qsql_log
    │                     └─ amplitudes serialised as {shape, re[], im[]}
    ├── QuantumTable ── QuantumRow ── StateVector
    └── transaction_log (in-memory list, mirrored to sqlite log)

QuantumContainer ──runtime──► RuntimeBackend(kind=none|pcb|subprocess)
    │                           └─ one handle per started micro-service
    └─ StateVector (global tensor product)

QuantumDataProtocol ──frames──► QueueBackend(kind=memory|redis)
    └─ QDP2 frame + CRC32          └─ LPUSH / BRPOP

AdaptiveConcurrentTransmitter ── DensityMatrix + bit_flip_channel
    └─ per-channel error_rate, protocol profile, ThreadPoolExecutor fan-out
```

Integration is **non-breaking**: every constructor keeps its old positional
signature and gains an optional backend argument
(`QuantumSQL(db_name, storage=...)`, `QuantumContainer(..., runtime=...)`,
`QueueBackend(...)` used by the caller).

### 3.2 Storage contract

- `memory`: no I/O; behaviour identical to the pre-backend classes.
- `sqlite`: schema is created on open; `create_table`, `insert_row`,
  `delete_rows`, `log` are write-through and commit immediately; `load_tables`,
  `load_rows`, `load_log` are called by `QuantumSQL.__init__` to rebuild state.
- Round-trip guarantee: amplitudes are stored with full real/imaginary precision,
  so a reloaded row is bit-comparable to the written one (asserted by
  `test_backends::test_sqlite_persistence`).

### 3.3 Queue contract

- `memory`: thread-safe `deque`, FIFO, zero dependencies.
- `redis`: `LPUSH` / `BRPOP`, injectable client (`fakeredis` in tests, real server
  via `url`). Payloads must be `bytes`; a `str` raises `TypeError` so a text
  frame cannot silently enter the wire.

### 3.4 Runtime contract

| kind | Handle | Stop | Honest status |
|---|---|---|---|
| `none` | dict `{name, state: "virtual"}` | no-op | virtual |
| `pcb` | `weave_summer_os` PCB | `ProcessManager.kill` / state `DEAD` | software PCB, not an OS thread |
| `subprocess` | real `Popen` | `terminate` then `kill` | real process |

`pcb` is the only backend with an external import (`weave_summer_os.kernel.process`);
it is loaded lazily so `none`/`subprocess` work in this repository.

---

## 4. Protocol flows

### 4.1 BB84

```
Alice                         Eve (optional)                  Bob
bits, bases ──prepare──► |b,basis⟩
                              random basis, measure
                              re-prepare |e, eve_basis⟩
                                                    measure in bob_basis
sift on basis agreement ──────────────────────────────► sifted key
QBER = mismatches / sifted length
```

Why re-preparation matters: `_measure` applies `H` for the X basis and does not
undo it, so the collapsed state is in a rotated frame. Reusing it is equivalent
to "re-send in the original basis", which adds a 50 % error to the
`(Bob=X, Eve=X)` cell and pushes QBER from `0.250` to `0.368`. The fix is the
explicit `sv = _prepare(eve_bit, eve_basis)` line; the regression number is
`0.2440` measured over 400 photons × 60 seeds.

### 4.2 Teleportation

```
|ψ⟩_0 ⊗ |Φ+⟩_{1,2}
CNOT(0→1); H(0); measure(0,1) → m0,m1
Bob: if m1: X(2); if m0: Z(2)
fidelity = F( ρ_2 , |ψ⟩⟨ψ| )  == 1
```

### 4.3 Repetition-3 QEC cycle

```
|ψ⟩ ──CNOT(0→1),CNOT(0→2)──► α|000⟩+β|111⟩
     ──bit_flip_channel(p) per qubit, axis→flat-bit converted──► ρ
     ──measure Z0Z1, Z1Z2 (projection)──► syndrome (b1,b2)
     ──correction table──► X on the inferred qubit
     ──CNOT inverse, partial_trace([1,2])──► decoded logical state
assert fidelity(decoded, |ψ⟩) == 1 for a single error
```

### 4.4 QuantumDataProtocol

```
encode:   L7 dict → canonical JSON (+timestamp, format) → QDP2 frame
          packet_id = md5(canonical_json(data))[:8]     (content-addressed)
transmit: for attempt in 1..max_retries:
              if rng < drop_rate: count error, retry
              apply per-byte bit flips
              if crc32(frame) == expected: ACK, return packet
              else: count error + retransmission, retry
          exhausted → {success: False, error: "MAX_RETRIES_EXCEEDED"}
receive:  verify CRC of L2_frame; mismatch → ValueError (+error counters)
          success → decode JSON → return the L7 payload object
```

`packets_received` is incremented by `transmit` on verified delivery, not by
`receive`, to avoid double-counting a round trip (comment in `receive`).

### 4.5 Transmitter

```
payload → canonical JSON → sha256 digest → logical_bit = sum(digest) % 2
        → |000⟩ or |111⟩ → bit_flip_channel(error_rate) × 3
        → sample Z-basis joint outcome from diag(ρ)
        → majority vote → {success, flips, latency_ms, protocol, packet_id}
```

`protocol` is selected from `ConcurrentTxConfig` and payload size; switching a
channel's protocol increments `protocol_switches`. `transmit_concurrent` fans out
with a thread pool (one channel per item), which is genuine concurrency but shares
`self._rng`; tests do not depend on the interleaving.

### 4.6 Container lifecycle

```
add_microservice(name):
    kron(global_state, |0…0⟩^k)            # preserves existing entanglement
    for dep in dependencies: H(a); CNOT(a→b); record pair
add dependency ⇒ one Bell pair ⇒ entropy contribution ln 2
take_snapshot: deep copy(state) + service/entanglement layout
restore_snapshot: replace state and layout, return the snapshot metadata
```

### 4.7 Version control

```
commit:   commit_id = sha256({message, author, branch, parent, state_bytes})[:16]
branch:   pointer at current tip
checkout: state = deep copy of tip commit's state   (uncommitted changes discarded)
merge:    |ψ_m⟩ = (|ψ_target⟩ + |ψ_source⟩)/‖·‖ ; recorded as a merge commit
log:      current branch only (per-branch filter)
push:     copy pending local commits to remote_commits
```

---

## 5. Virtual lab (`qis_virt_lab`)

```
QuantumCircuit (GATE + WAVE ops)
   ├── GATE ops (H/X/T/S/CNOT/MEAS) ──► QuantumBase (QTMDriver 256q + 2-qubit truth)
   └── WAVE ops (QQ/QFT/QWT/.../BARRIER) ──► QisChain (LIR) ──► VirtualPcuPool
                                                  │  (time-sliced on one RTL core)
                                                  ▼
                                            TrueCore
                                        qis_top (PCU unit)  |  cru_chip (full chip)
                                        cru_prog (program-loadable harness)
```

Three schedulers coexist:

1. `schedule_round()` — round-robin: every attached chain runs once per round.
2. `schedule_aware_round()` — barrier groups rendezvous first; non-grouped chains
   are served by descending priority within a per-round `quota_cycles`; a chain
   that exceeds its quota is skipped (`skipped++`), a missing barrier member
   blocks the group (`waited++`).
3. `VirtualPcuPool.summary()` — per-VPCU accounting of real RTL cycles.

The lab is **recorded output**, not a live component: `lab_results.json` holds the
monorepo run (Bell concurrence `0.0 → 1.0`, 16 VPCUs, `A2 Full-Chip PASS=17`,
aware-scheduler self-checks all true). The entry point imports
`weave_summer_os.drivers.rtl_driver`, which is not in this repository, so the lab
cannot be re-run here; see [Review F4](REVIEW.md#f4).

---

## 6. Teaching-video pipeline

`qis_videos/` is **data**: 12 episode scripts (`README.md`, 519 lines), one demo
outline per episode, and generated publish artifacts (`publish/all_episodes.json`,
`bilibili/`, `youtube/`, `schedule/publish_schedule.md`, `index.md`).
`publish_videos.py` at the repository root regenerates those artifacts from its
embedded `EPISODES` table (it writes into `qis_videos/publish/`, so running it is
a content change, not a read-only check). The video code itself
(`qis_perf_demo.py`, `qsl_compiler.py`, `qis_debugger.py`, `qis_gdb.py`, `qis_perf`)
lives in the monorepo and is referenced by name only.

---

## 7. Cross-repo edges

| Edge | Direction | Missing here | Effect |
|---|---|---|---|
| `qis_virt_lab.truecore` / `qchain` / `circuits` | → `weave_summer_os.drivers.rtl_driver` (`RTLBackend`, `RTLOp`, `CORE18`, `pack_inst`) | package | lab import fails |
| `qis_virt_lab.qbase` | → `weave_summer_os.drivers.qtm_driver` (`QTMDriver`) | package | lab import fails |
| `quantum_comm.backends.runtime` (`pcb`) | → `weave_summer_os.kernel.process` (`ProcessManager`, `ProcessState`) | package | `pcb` raises `ImportError` |
| `qis_virt_lab.encodelab` | → `target/release/qslc.exe` | binary | E1 experiment skips |
| `qis_virt_lab.truecore` (cru_chip) | → `cru_chip.v`, `stream.v`, `barrier_ctrl.v`, `cricket_v2.v`, `dewdrop.v`, `emram_ctrl.v`, `moe_router.v`, `cru_noc.v`, `cru_tunnel.v`, `qtm_gates.v`, `pcu_scheduler.v`, `tb_cru_chip.v` | RTL sources at monorepo root | compile probe fails |
| `tests/test_qkd_audit.py` | → `scripts/qkd_audit.py` (`audit`, `main`, `ReplayGuard`) | script | pytest collection error |
| `tests_qis_perf/test_qis_perf.py` | → `qis_perf` package | package | pytest collection error |
| `qis_videos/**/README.md` | → `qsl_compiler.py`, `qis_debugger.py`, `qis_perf`, `examples/`, `qis_spec/` | monorepo files | copy-paste commands do not run |
| `quantum_comm` legacy docstrings | — | — | traceability only |

The two `quantum_*` packages import **nothing** outside the repository except
numpy (and lazily redis, qiskit, or weave_summer_os where a backend or converter
asks for them). That is the architectural boundary this extraction was built to
keep.

---

## 8. Extension points

- **New gate:** add the matrix to `state.GATES` (and the convenient method), then
  extend `circuit.Circuit.gate`'s whitelist. `is_unitary` gives an immediate check.
- **New channel:** follow the Kraus pattern in `channel.amplitude_damping_channel`;
  `DensityMatrix.__init__` rejects non-CPTP output.
- **New observable on rows:** add a property to `QuantumRow` and a name to
  `QuantumTable._evaluate_where`.
- **New backend kind:** implement the three/five methods used by the owning class
  (`load_tables/insert_row/...`, `push/pop/qsize/flush`, `start/stop/status`) and
  extend the `kind` validation — every backend currently rejects unknown kinds by
  name, which is what keeps the failure modes honest.
- **New suite:** script-style is the house style: `check(name, cond)` with an
  explicit pass/fail counter, a final `RESULT` line and `sys.exit(1)` on failure.
  Note that a `check()` which only prints is invisible to pytest (see
  [Review F5](REVIEW.md#f5)); prefer `assert` or a raising check.
