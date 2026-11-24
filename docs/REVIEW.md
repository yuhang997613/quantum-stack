# Review — Quantum Base & Communication Stack

**Verdict: PASS with documented gaps.** `python verify.py` is green, the two
script suites are green (475 and 153 checks), and the simulator's claims are
backed by real linear algebra. Four suites that share this directory cannot run
because they import modules that were never exported; they are recorded here
rather than deleted, and CI does not pretend to run them.

- Review date: 2026-11-25
- Environment: Windows, Python 3.13.5, numpy 2.1.3, pytest 8.3.4, qiskit 2.4.0,
  redis-py 7.1.0, fakeredis present, iverilog/vvp present (`D:\iverilog\bin`)
- Scope: documentation, test/CI wiring, reproducibility evidence. **No source
  file was modified**; `PROVENANCE.json` untouched.

Related: [README](../README.md) · [Architecture](ARCHITECTURE.md) · [Layout](LAYOUT.md).

---

## 1. What was reviewed

- `quantum_base/` — 11 modules + tests + example, read in full: `state.py`,
  `density.py`, `entanglement.py`, `channel.py`, `qkd.py`, `teleport.py`,
  `verification.py`, `algorithms.py`, `qec.py`, `circuit.py`, pack `__init__`.
- `quantum_comm/` — `sql.py`, `tx.py`, `container.py`, `vc.py`, `protocol.py`,
  `_helpers.py`, the three backends, both demos, and the 46 KB legacy module's
  header (deprecated pseudo-quantum, kept for traceability).
- `qis_virt_lab/` — `truecore.py`, `qbase.py`, `qchain.py`, `circuits.py`,
  `encodelab.py`, `run_lab.py`, `tb_cru_prog.v` (existence), `lab_results.json`.
- `qis_videos/` — series README, episode outlines, publish artifacts,
  `publish_videos.py`.
- Root: `verify.py`, `PROVENANCE.json`, `Makefile`, CI, `.gitignore`.

That is 25+ files read end-to-end, exceeding the 15-file sampling target.

---

## 2. Command evidence

Every command below was executed in this repository on 2026-11-25. Exit codes are
the process exit codes as observed.

| # | Command | Observed output (tail) | Exit |
|---|---|---|---|
| 1 | `python --version` / dep probes | `3.13.5`, numpy `2.1.3`, pytest `8.3.4`, qiskit `2.4.0` | 0 |
| 2 | `python verify.py` | `ok provenance` / `ok python-compile` / `ok readme-links` / `PASS` | 0 |
| 3 | `python quantum_base/tests/test_quantum_base.py` | `===== RESULT: 475 passed, 0 failed =====` | 0 |
| 4 | `python -X utf8 quantum_comm/tests/test_quantum_comm.py` | `PASSED 153 assertions across 5 classes` | 0 |
| 5 | `python -c "import quantum_base"` | `quantum_base OK 0.1.0 17` | 0 |
| 6 | `python -c "import quantum_comm"` | `quantum_comm OK 0.1.0 8` | 0 |
| 7 | `python -c "from quantum_comm.backends import ..."` | `backends OK` | 0 |
| 8 | `python -m pytest` (after local `pyproject.toml`) | `12 passed in 0.74s` | 0 |
| 9 | `python -m pytest -q` **before** local `pyproject.toml` | `Interrupted: 1 error during collection` (`FileNotFoundError … .dsh_tmp`) | 2 |
| 10 | `python -m pytest tests` | 2 errors: `scripts/qkd_audit.py` missing | 1 |
| 11 | `python -m pytest tests_qis_perf` | `ModuleNotFoundError: No module named 'qis_perf'` | 2 |
| 12 | `python -X utf8 quantum_comm/tests/test_backends.py` | `5 passed, 2 failed` at `test_runtime_pcb`, `test_container_runtime_integration` | 1 |
| 13 | `python quantum_base/tests/test_platform_ext.py` | `===== RESULT: 28 passed, 0 failed =====` | 0 |
| 14 | `python quantum_base/tests/cross_validate_qiskit.py` | `===== CROSS-VAL: 6 passed, 0 failed =====` | 0 |
| 15 | `python quantum_base/examples/demo_quantum.py` | Bell entropy `0.693147`, CHSH `2.8284`, teleport `1.000000` | 0 |
| 16 | `python -X utf8 quantum_comm/demo.py` | all five demos complete | 0 |
| 17 | `python -X utf8 quantum_comm/examples/demo_backends.py` | `ImportError: pcb runtime 需要 weave_summer_os/kernel/process.py` | 1 |
| 18 | `python qis_virt_lab/run_lab.py` | `ModuleNotFoundError: No module named 'weave_summer_os'` | 1 |
| 19 | `python -m pytest tests/ -q --timeout=120` | `error: unrecognized arguments: --timeout=120` (plugin absent) | 4 |

Note on #9: with no local pytest config, pytest reported
`inifile/rootdir = <monorepo>` (the parent `pyproject.toml`, whose `testpaths`
list sibling projects) and aborted during session collection with a
`FileNotFoundError` on an environment path, exit 2. Adding a repo-local
`pyproject.toml` isolated the rootdir and made the configured subset green (#8).
This is an environment fix, not a code change; the behavioural suites (#2-#4)
were never affected and were green before and after.

---

## 3. Findings

Severity: **H**igh = a suite or advertised feature is broken here, **M**edium =
misleading green / maintainability sink, **L**ow = cosmetic or documentation
drift, **Info** = deliberate, recorded boundary.

### F1

**High — the QKD audit suite cannot collect.**

`tests/test_qkd_audit.py:24` sets `AUDIT_PATH = <repo>/scripts/qkd_audit.py`, but
the export contains no `scripts/` directory (the script stayed in the monorepo).
Both tests error at fixture setup with `FileNotFoundError`; `pytest` exits 1.

Impact: the GO/NO-GO audit gates, replay-guard check and "gaps must stay
non-empty" assertions are **not running anywhere** in this repository. A green
`verify.py` says nothing about them.

Recommendation: export `scripts/qkd_audit.py` in a follow-up, or guard the module
with `pytest.importorskip` / a skip when the path is absent so the failure is
visible as a skip rather than an error.

### F2

**High — the QIS perf suite cannot collect.**

`tests_qis_perf/test_qis_perf.py:24` imports `qis_perf` (analyzer, report,
baseline, hotspot). The package was not exported; collection aborts with
`ModuleNotFoundError`, `pytest` exits 2.

Recommendation: same as F1 — export the package or convert to an explicit skip
keyed on `importlib.util.find_spec("qis_perf")`.

### F3

**High — `pcb` runtime is unavailable, taking two backend tests with it.**

`quantum_comm/backends/runtime.py:30-33` imports
`weave_summer_os.kernel.process` and raises `ImportError` when absent.
`test_backends.py` therefore fails `test_runtime_pcb` and
`test_container_runtime_integration` (5 passed, 2 failed, exit 1), and
`examples/demo_backends.py` dies at step 3 (exit 1).

The other backend paths are genuinely covered and pass: sqlite write→close→reopen
restores rows and log, memory/redis queue FIFO, subprocess start/stop, and the
protocol-over-redis end-to-end round trip.

Recommendation: document `pcb` as an optional integration (done in
[README](../README.md#limitations) and [Architecture](ARCHITECTURE.md#34-runtime-contract)),
and add `pytest.importorskip("weave_summer_os")` to the two tests so the default
`test_backends.py` run is not red for an absent optional dependency.

### F4

**Medium — the virtual lab is a recorded artifact, not a runnable component.**

`qis_virt_lab/truecore.py:20` imports `RTLBackend, CORE18` from
`weave_summer_os.drivers.rtl_driver`; `qbase.py:17` imports `QTMDriver`;
`run_lab.py` exits 1 at import time. The lab additionally needs twelve RTL
sources at the monorepo root and `target/release/qslc.exe` for the E1 encode
experiment. `iverilog`/`vvp` **are** installed here, so the missing piece is the
sibling package and sources, not the toolchain.

`lab_results.json` is internally consistent (Bell state `(|00⟩+|11⟩)/√2`,
concurrence `1.0`, entropy `ln 2`; aware-scheduler checks all `true`), so it is
usable as evidence — but it cannot be regenerated from this checkout.

Recommendation: keep `lab_results.json` labelled as recorded evidence (done in
[Layout](LAYOUT.md)), and treat `qis_virt_lab` as a cross-repo integration demo.

### F5

**Medium — a green pytest run is weaker than it looks for three suites.**

`quantum_base/tests/test_quantum_base.py:33-40`,
`quantum_base/tests/test_platform_ext.py:33-40` and
`quantum_comm/tests/test_backends.py:25-32` define

```python
def check(name, cond, detail=""):
    if cond: PASS += 1; print(...)
    else:    FAIL += 1; print(...)
```

No assertion, no exception. Under pytest the seven / eight / seven `test_*`
functions always pass unless the *code under test* raises; the 475 / 28 counts
(and whatever `test_backends.py` reaches) only mean anything when the script is
run as `__main__`.
`test_quantum_comm.py:39-44` is the counter-example: its `check` raises
`AssertionError`, so pytest signal is real there, as do the `check_raises`
helpers in `test_backends.py`.

Impact: `pytest` reporting `12 passed` is **not** evidence that 475 simulator
checks passed. The script run is the authoritative check, which is why CI invokes
the scripts directly.

Recommendation: have `check()` collect failures and raise at the end (or use
plain `assert`) so both entry points agree.

### F6

**Low — assertion-count drift.**

`quantum_base/README.md:33` and `quantum_base/examples/demo_quantum.py:59` say
"469 assertions"; the suite now reports **475**. The extra six come from the
multi-qubit measurement regression block
(`test_multiqubit_basis_measurement`).

Recommendation: update both strings, or stop quoting a number that drifts. Note
that `quantum_base/README.md` **is** a provenance file, so editing it requires a
re-export/re-hash; that is why this pass records the drift instead of fixing it.

### F7

**Low — duplicated definitions in `qec.py`.**

`_pauli_op` and `_trace_tensor` are defined twice, at lines 34-41 and again at
60-67, with identical bodies. Python silently keeps the second binding. Harmless
today, but the second block also follows `_lmult`/`_rmult`, which makes the file
look like a bad merge.

Recommendation: delete lines 60-67.

### F8

**Low — dead code in `_apply_toffoli`.**

`state.py:121-134` computes `branch = state[tuple(idx)]` (integer-indexed, which
drops axes), then immediately recomputes a slice-preserving branch and never uses
the first one. Comment text ("形状 … 仍 n 维? 不,") shows the abandoned attempt.

Recommendation: remove the integer-index block; keep the `slice(1,2)` version.

### F9

**Medium — two qubit→flat-bit mappings coexist.**

- Engine: axis `q` is qubit `q`; flat bit is `n-1-q` (`state.py`, pinned by tests).
- `channel._lift_operator` (`channel.py:19-31`) places qubit `q` at Kronecker
  position `n-1-q`, i.e. the little-endian flat bit.
- `algorithms._lift_single_pauli` follows the same little-endian convention.
- `qec.repetition3_qec_cycle` (`qec.py:255-258`) converts explicitly:
  `channel_q = n_qubits - 1 - error_qubit`.

Both conventions describe the same qubit, and every current call site is correct.
The hazard is a future caller injecting a channel on the wrong index: on a
symmetric state the error is invisible.

Recommendation: one helper (`engine_axis_to_flat_bit(n, q)`) used by channel,
algorithms and QEC; a property test that a channel on axis `q` changes the same
qubit a Z measurement on axis `q` reports.

### F10

**Low — misleading `shots` parameter.**

`entanglement.chsh_value(rng=None, shots=200000)` never uses `shots`: the value is
computed analytically from the closed-form correlators, which is why the test can
assert `|S - 2√2| < 1e-6`. The docstring mentions sampling.

Recommendation: drop `shots`, or implement a sampled variant under a different
name so the API states which one it is.

### F11

**Low — internal doc links point outside the export.**

`qis_videos/README.md:45-48` links to `../examples/`, `../qis_spec/QIS-1_v1.0_spec.md`;
`quantum_comm/backends/README.md:3` points at
`docs/QUANTUM_COMM_BACKENDS_DESIGN.md`. None exist here. `verify.py` only checks
links in the root `README.md`, so these stay invisible and green.

Recommendation: `verify.py` could walk `docs/*.md` next; until then this review
records them.

### F12

**Low — the legacy module advertises capabilities the replacement dropped.**

`quantum_comm/legacy_paper_crane_enhanced.py` (1,325 lines, 46 KB) is explicitly
deprecated (header lines 1-13): hash/random-number pseudo-quantum, kept for
traceability, not part of the API (only mentioned in
`quantum_comm/__init__.py:5`). Its docstring still promises "Docker/K8s 集成" and
"Git 原理适配量子态"; the formal `QuantumContainer` deliberately makes no
Docker/K8s claim, and `backends/README.md` states that explicitly. Anyone reading
the legacy file first gets a false picture of scope.

Recommendation: leave the code as-is for provenance, but keep the deprecation
header (already present) and point readers at `quantum_comm/__init__.py`; do not
import it.

### F13

**Info — `PROVENANCE.json` deliberately excludes the scaffold.**

The manifest covers 100 files / 472,059 bytes; `README.md`, `verify.py`,
`docs/`, `.github/`, `Makefile`, `LICENSE`, `pyproject.toml` are not listed. That
is the right choice for a review pass: hashes protect the **exported** content,
and documentation edits (this review) cannot invalidate them.

### F14

**Info — BB84 is detection-only.**

`qkd.py` implements prepare/measure/sift/QBER plus a single intercept-resend Eve.
There is no authentication, no privacy amplification, no Cascade, no abort
threshold, and no key store. `tx.py`'s `QKD_BB84` is a routing label for the
transmitter profile, not a key exchange. The module docstring says "simulation
level, no eavesdropper" in its first line while `run(eavesdrop=True)` exists —
a stale sentence.

### F15

**Info — pytest rootdir leakage (fixed in this pass).**

Without a repo-local config, pytest used the monorepo's `pyproject.toml`
(`rootdir` = monorepo root, `testpaths` listing non-existent siblings) and
aborted with exit 2. The repo-local `pyproject.toml` added in this review pins
rootdir and `testpaths` to the two green suites.

---

## 4. Suite health matrix

| Suite | Kind | Runnable here | Signal strength |
|---|---|---|---|
| `quantum_base/tests/test_quantum_base.py` | script + pytest funcs | yes (0) | **strong** as script (475 checks); weak via pytest (F5) |
| `quantum_comm/tests/test_quantum_comm.py` | script + pytest funcs | yes (0) | **strong** both ways (raising `check`) |
| `quantum_base/tests/test_platform_ext.py` | script + pytest funcs | yes (0) | **strong** as script (28 checks); weak via pytest (F5) |
| `quantum_base/tests/cross_validate_qiskit.py` | script | yes (0) | strong when qiskit present; self-skips otherwise |
| `quantum_comm/tests/test_backends.py` | script + pytest funcs | partially (1) | **strong** as script; pytest partial (`check` prints, `check_raises` raises); `pcb` fails (F3) |
| `tests/test_qkd_audit.py` | pytest | no (1) | none (F1) |
| `tests_qis_perf/test_qis_perf.py` | pytest | no (2) | none (F2) |
| `qis_virt_lab/run_lab.py` | script | no (1) | none here (F4) |

---

## 5. Dependency matrix

| Dependency | Needed by | Present here | Behaviour if absent |
|---|---|---|---|
| numpy | everything | 2.1.3 | hard failure at import |
| redis-py / fakeredis | `QueueBackend(kind="redis")` | 7.1.0 / yes | `ImportError` with an actionable message |
| qiskit | `Circuit.to_qiskit`, cross-validation | 2.4.0 | cross-validation exits 0 with a skip message |
| weave_summer_os | `RuntimeBackend(kind="pcb")`, all of `qis_virt_lab` | **no** | `ImportError` (F3, F4) |
| qis_perf | `tests_qis_perf` | **no** | collection error (F2) |
| scripts/qkd_audit.py | `tests/test_qkd_audit.py` | **no** | fixture `FileNotFoundError` (F1) |
| qslc.exe | lab E1 experiment | **no** | experiment row reports `qslc_available: false` |
| iverilog / vvp | lab RTL execution | yes (`D:\iverilog\bin`) | compile probe returns `ok: false` |
| pytest-timeout | `--timeout` flag | **no** | exit 4 (unknown argument) |

---

## 6. Changes made by this review

Documentation and wiring only — no Python source, no `PROVENANCE.json`:

| File | Change |
|---|---|
| `README.md` | rewritten: what/why/components/quantum model/backends/QKD/quick start/tests/applications/limitations/provenance |
| `docs/ARCHITECTURE.md` | 3-line stub → full layering, state/gate model, flows, cross-repo edges |
| `docs/REVIEW.md` | this document |
| `docs/LAYOUT.md` | annotated tree, entry points, artifacts, where to add code |
| `pyproject.toml` | **new**: package metadata + numpy dep + pytest rootdir/testpaths isolation |
| `.github/workflows/ci.yml` | verify + the two green script suites, with numpy installed |
| `Makefile` | `verify`, `base`, `comm`, `test` targets |

CI intentionally does **not** run the suites in F1-F4: invoking them would make
the pipeline red for code that is absent from the export, which is exactly the
"green by omission" failure this review is documenting elsewhere. They are
listed in the matrix above and in the README so the gap is visible.

---

## 7. Recommendations, in order

1. **Restore or retire the two orphan suites** (F1, F2): export
   `scripts/qkd_audit.py` and `qis_perf`, or convert them to explicit skips.
2. **Make `check()` raise** in `test_quantum_base.py` / `test_platform_ext.py`
   (F5) so pytest and script runs agree.
3. **Guard the `pcb` tests** with `pytest.importorskip` (F3).
4. **Unify the qubit mapping** behind one helper (F9).
5. **Delete duplicated/dead code** in `qec.py` and `state.py` (F7, F8).
6. **Fix the 469 → 475 drift** (F6) and the BB84 "no eavesdropper" sentence (F14).
7. **Extend `verify.py`** to check `docs/*.md` links (F11).

None of these change any verified quantum result; they change how visible the
existing results are.

---

## 8. How to reproduce

```bash
cd quantum-stack
python verify.py
python quantum_base/tests/test_quantum_base.py
python -X utf8 quantum_comm/tests/test_quantum_comm.py
python -m pytest
# optional / expected-to-fail evidence:
python quantum_base/tests/test_platform_ext.py
python quantum_base/tests/cross_validate_qiskit.py
python -X utf8 quantum_comm/tests/test_backends.py   # 2 failures, needs weave_summer_os
python -m pytest tests                              # 2 errors, needs scripts/qkd_audit.py
python -m pytest tests_qis_perf                     # collection error, needs qis_perf
python qis_virt_lab/run_lab.py                      # ImportError, needs weave_summer_os
```
