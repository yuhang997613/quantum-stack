# Deep Review — weave-quantum

Date: 2026-11-24 · Reviewer: deep-review pass (autonomous) · Checkout:
`dist/github-repos/weave-quantum` · Python 3.13.5 / NumPy 2.1.3 / Windows.
Scope: the whole slice; read-only for all code. Only `README.md`, `docs/*.md`,
`pyproject.toml` (absent before) were created or replaced.

Verdict: **PASS WITH CONDITIONS** — the `quantum_base` / `quantum_comm` library core is
sound and well tested; the integration surface (`qis_virt_lab`, PEMQT, closed-loop physics,
PCB runtime) is not runnable in this slice, and the pytest path is not CI-usable as shipped.

---

## 1. Method

1. **G0 contract.** Finish line: three documents that describe what actually exists, plus a
   verified command log. Explicit non-goals: repairing code, installing packages, network
   access, touching `PROVENANCE.json`.
2. **G1 recon.** Read the export stubs, `DEPENDENCIES.md`, `PROVENANCE.json`, the per-component
   README files, then 30 source/test/config files (list in §2). Enumerated imports
   statically and mapped unresolved modules to sibling repositories. Scanned for duplicate
   definitions and for scripts with file-writing side effects (so nothing was executed in
   place).
3. **G2 decide.** Where a command could mutate the tree, run it from a `%TEMP%` copy; where
   a suite exceeded the 120 s budget, deselect the one slow test and record both numbers
   instead of one misleading number; where pytest's rootdir resolved to a parent project,
   add a repo-local `pyproject.toml` (an allowed file) rather than pass ad-hoc flags.
4. **G3 execute** — documents written after the measurements, not before.
5. **G4 verify** — every claim below quotes a command that was actually run in this session;
   the final `python verify.py` re-run after the edits is recorded in §3.

Environment limits stated up front: no sibling repositories (`weave-os`, `weave-qis`,
`weave-silicon`, `weave-neuro`, `weave-rtl`), no `iverilog`, no network, no package installs.

## 2. Files read

| Group | Files |
|---|---|
| Export/docs | `README.md` (stub), `docs/ARCHITECTURE.md` (stub), `DEPENDENCIES.md`, `PROVENANCE.json`, `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, `Makefile`, `verify.py`, `.github/workflows/ci.yml` |
| Component docs | `quantum_base/README.md`, `quantum_comm/backends/README.md`, `qis_virt_lab/README.md`, `qis_videos/README.md`, `qis_videos/demos/ep01_hello_qis/README.md` |
| `quantum_base` | `__init__.py`, `state.py`, `density.py`, `entanglement.py`, `channel.py` (via `qec` imports), `qkd.py`, `teleport.py`, `qec.py`, `algorithms.py`, `circuit.py`, `verification.py` |
| `quantum_base` tests | `tests/test_quantum_base.py` (all 308 lines), `tests/test_platform_ext.py`, `tests/cross_validate_qiskit.py`, `tests/conftest.py` |
| `quantum_comm` | `__init__.py`, `sql.py`, `tx.py`, `container.py`, `vc.py`, `protocol.py`, `backends/storage.py`, `backends/queue.py`, `backends/runtime.py` |
| `quantum_comm` tests | `tests/test_quantum_comm.py` (all 566 lines), `tests/test_backends.py`, `tests/conftest.py` |
| Lab | `qis_virt_lab/run_lab.py`, `qis_virt_lab/lab_results.json` (structure and values) |
| Physics / PEMQT | `qtm_adaptive_quant.py`, `tunneling_analysis.py`, `stt_closed_loop.py`, `vcma_write_model.py`, `pemqt_v3_main.py`, `cross_validate.py`, `publish_videos.py`, plus class/function inventories of 14 root scripts |
| Other tests | `tests/test_qkd_audit.py`, `tests_qis_perf/test_qis_perf.py` |

Tool-assisted scans (scratch scripts in `%TEMP%`, not added to the repository): unresolved
imports, same-scope duplicate definitions, provenance↔disk diff, dependency probe, per-test
timing.

## 3. Command log

All commands run from the repository root unless noted; `*>` redirects to `%TEMP%` logs.
"Exit" is the real process exit code.

| # | Command | Exit | Observed |
|---|---|---:|---|
| 1 | `python verify.py` | 0 | `ok provenance` / `ok python-compile` / `ok readme-links` / `PASS` |
| 2 | `python quantum_base/tests/test_quantum_base.py` | 0 | `===== RESULT: 475 passed, 0 failed =====`, 1.75 s |
| 3 | `python quantum_comm/tests/test_quantum_comm.py` | 0 | `PASSED 153 assertions across 5 classes (quantum_comm)`, 1.60 s |
| 4 | `python -m pytest quantum_base/tests quantum_comm/tests -q` (before `pyproject.toml`) | 2 | `ERROR collecting test session` → `FileNotFoundError: …WeaveSummer\.dsh_tmp` (pytest rootdir resolved to the parent project; see F10) |
| 5 | same command, after adding `pyproject.toml`, 120 s limit | — | **did not complete**; moved to background, still running after ≈150 s CPU; terminated |
| 6 | `python -m pytest quantum_base/tests quantum_comm/tests -q --deselect quantum_base/tests/test_platform_ext.py::test_shor_full_qec` | 1 | `2 failed, 24 passed, 1 deselected, 1 warning in 3.11s` |
| 7 | `python -m pytest quantum_comm/tests/test_backends.py -q --tb=short` | 1 | `2 failed, 5 passed in 0.62s`; both `ImportError: pcb runtime 需要 weave_summer_os/kernel/process.py` (`ModuleNotFoundError: No module named 'kernel'`) |
| 8 | `python quantum_comm/tests/test_backends.py` | 1 | aborts at `test_runtime_pcb` (4th of 7 groups) with the same `ImportError` |
| 9 | `python -c "import qtm_adaptive_quant"` | 0 | `qtm_adaptive_quant OK no-version` |
| 10 | `python -c "import quantum_base"` | 0 | `quantum_base 0.1.0 17 exports` |
| 11 | `python -c "import quantum_comm"` | 0 | `quantum_comm 0.1.0 8 exports` |
| 12 | `python -X utf8 quantum_base/tests/cross_validate_qiskit.py` | 0 | `===== CROSS-VAL: 6 passed, 0 failed =====`, 1.82 s (qiskit 2.4.0 present) |
| 13 | `python -X utf8 qis_virt_lab/run_lab.py` | 1 | `ModuleNotFoundError: No module named 'weave_summer_os'` (imported from `truecore.py:20`) |
| 14 | `python -X utf8 pemqt_v3_main.py` | 1 | `ModuleNotFoundError: No module named 'pemqt_refined_performance_eval'` (`pemqt_v3_main.py:43`) |
| 15 | `python -X utf8 vcma_write_model.py` (temp copy) | 0 | model tables printed (VCMA 27 660× energy vs STT), 0.86 s |
| 16 | `python vcma_write_model.py` (temp copy, default console encoding) | 1 | `UnicodeEncodeError: 'gbk' codec can't encode character '\xb9'` |
| 17 | `python -X utf8 stt_closed_loop.py` (temp copy) | 0 | `Verdict: STT closed-loop write enables analog precision.`, 1.15 s |
| 18 | `python -X utf8 vcma_vs_stt.py` (temp copy) | 0 | `Adopt STT → VCMA migration strategy…`, 1.07 s |
| 19 | `python -X utf8 vcma_vs_stt_spice_compare.py` (temp copy) | 0 | `Key risk: VCMA still at TRL 3-4`, 0.99 s |
| 20 | `python -X utf8 qtm_adaptive_quant.py` (temp copy) | 0 | `[QTM自适应量子化引擎] 测试完成`, 1.11 s |
| 21 | `python -c "… shor_qec_cycle(psi,'X',0)"` | 0 | `one call sec= 2.99 fid= 1.0000003 synd=(1,0,0,0,0,0,0,0)` |
| 22 | per-function timing of `test_platform_ext.py` (20 s window) | — | grover 0.03 s, qft 0.01 s, vqe 0.85 s, AD 0.02 s, rep3 0.00 s, shor encode 0.14 s, then stuck in `test_shor_full_qec` (killed) |
| 23 | `git status --porcelain` | 0 | ` M .gitignore`, `?? pyproject.toml` — the `.gitignore` edit pre-dates this review (see F12) |
| 24 | `python verify.py` after the documentation edits | 0 | `ok provenance` / `ok python-compile` / `ok readme-links` / `PASS` |

Dependency probe (`python -c`, scratch): `numpy 2.1.3`, `scipy 1.15.3`, `redis 7.1.0`,
`fakeredis 2.37.1`, `qiskit 2.4.0`, `pytest 8.3.4`, `matplotlib 3.10.0`,
`torch 2.11.0+cu128`, `yaml 6.0.2`. Nothing was installed.

### Test summary

| Suite | Result | Exit |
|---|---|---:|
| `quantum_base/tests/test_quantum_base.py` (script) | 475 passed, 0 failed | 0 |
| `quantum_comm/tests/test_quantum_comm.py` (script) | 153 assertions, 5 classes | 0 |
| `quantum_comm/tests/test_backends.py` (script) | aborts at `test_runtime_pcb`; 5 test groups passed before it | 1 |
| `quantum_base/tests/cross_validate_qiskit.py` | 6 passed, 0 failed | 0 |
| pytest, 26 selected tests (1 slow deselected) | 24 passed, 2 failed | 1 |
| pytest, full 27 tests | not completed within 120 s | — |

The two failures are the same missing-sibling `ImportError`; no quantum assertion failed
anywhere in this review.

---

## 4. Findings

Severity: **H**igh = blocks the stated use of the repository; **M**edium = broken path,
false claim, or maintenance hazard; **L**ow = hygiene / portability; **I**nfo.

### F1 · H · PCB runtime cannot load in the export layout
`quantum_comm/backends/runtime.py:24-33` builds candidate directories from the module's own
depth (`…/github-repos/weave_summer_os`, `<repo>/weave_summer_os`) and then imports
`kernel.process`. In the monorepo this resolved; in the slice it resolves to nothing, so
`RuntimeBackend(kind="pcb")` raises `ImportError` (commands 7–8). Effect: two documented
backend features (`pcb` runtime, container↔runtime integration) and two advertised test
groups fail out of the box.
Suggested direction (not applied — out of review scope): locate `weave_summer_os` by walking
up from the repository root or via an env var, and `pytest.importorskip` in the tests.

### F2 · H · The full pytest run does not fit a bounded CI budget
`test_shor_full_qec` runs 27 single-qubit error corrections plus 18 syndrome scans on a
9-qubit density matrix; one `shor_qec_cycle` call costs **2.99 s**, so the test alone is
≈135 s. Measured: full `pytest` did not finish in 120 s (command 5); the same suite with that
one test deselected finishes in **3.11 s** (command 6). The test carries no `slow` marker.
Effect: "run the tests with pytest" is not a usable gate; a CI job would time out or be
cancelled mid-suite.

### F3 · M · Entry points that are dead in every checkout
| Script | Missing import | Consequence |
|---|---|---|
| `pemqt_v3_main.py:43` | `pemqt_refined_performance_eval` | entry point exits 1 (command 14) |
| `pemqt_pcu_v3_consistency.py` | `pemqt_refined_performance_eval` | cannot run |
| `tunneling_closed_loop.py` | `wave_moe_router` | cannot run |
| `cross_validate.py` | `chip_sim`, `wave_golden` (plus `qslc`) | cannot run |

These modules are absent from the export **and** from the monorepo's tracked export set —
they are not recoverable by checking out a sibling repository.

### F4 · M · Tests and demos that point outside the slice
* `tests/test_qkd_audit.py` loads `scripts/qkd_audit.py`; there is no `scripts/` directory
  here → collection error whenever `tests/` is added to `testpaths`. Its assertions are
  otherwise informative: they document the intended QKD gates (baseline QBER ≤ 0.02, Eve
  QBER 0.15–0.35, replay guard, attacks A1–A5, non-empty `gaps`).
* `tests_qis_perf/test_qis_perf.py` imports `qis_perf` (weave-qis).
* `qis_videos/demos/*/README.md` instruct `python qsl_compiler.py`,
  `qis_debugger.py`, `qis_perf_demo.py` — none exist here.
* `quantum_base/circuit.py:14` cites `tests/test_circuit.py`, which is not exported.

### F5 · M · Inconsistent test style (three harness dialects)
| Dialect | Signature | Reporting |
|---|---|---|
| `quantum_base/tests/*` | `check(name, cond, detail="")` | prints `[PASS]/[FAIL]`, global counter, `RESULT` line |
| `quantum_comm/tests/test_quantum_comm.py` | `check(cond, msg)` | raises `AssertionError`, global counter, `PASSED n assertions` |
| `quantum_comm/tests/test_backends.py` | `check(name, cond, detail="")` + `check_raises` | prints, aborts the whole file on the first exception |

Because pytest also collects these modules, the counters and `print` output are captured and
reported as one opaque test per function; a failure in an early `check()` that raises (as in
`test_backends.py`) hides the remaining groups. There is no single convention for "test
count", which is why the README claims 469 (now 475) and the backends README claims 40
assertions while the script aborts before reaching them.

### F6 · L · Duplicated math and tensor plumbing
* `quantum_base/qec.py` defines `_pauli_op` **twice** (lines 34 and 60) and `_trace_tensor`
  **twice** (lines 38 and 64); identical bodies, second definition shadows the first.
  Reproduce: scratch AST scan over module/class scopes → exactly 2 same-scope duplicates.
* The "permute axes → reshape → matrix multiply → inverse permute" idiom is reimplemented at
  five sites: `state.py:35-58, 193-205`, `qec.py:44-57, 89-98`, `density.py:118-122`,
  `_helpers.py:109`. A single helper would remove the risk of a one-site axis-order fix.
* Physical constants are both imported (`shared_constants`) and re-declared
  (`Q_E`, `HBAR`, `K_B`, `EPS0`, `M0`, `C_LIGHT` in `tunneling_analysis.py:27-31`,
  `photonic_excitation_bridge.py:44-49`, `pemqt_100k_tops.py:40-43`,
  `bennett_energy_analyzer.py:48`), so two "sources of truth" coexist.

### F7 · L · GBK console portability
`python vcma_write_model.py` on a `cp936` console dies with `UnicodeEncodeError` (command 16)
because it prints `×`, `─` and CJK without reconfiguring stdout; `python -X utf8` fixes it
(command 15). Only some scripts (`pemqt_v3_main.py`, the test harnesses) call
`sys.stdout.reconfigure(encoding="utf-8")`. Documentation now states the `-X utf8`
requirement; a code fix would be a one-liner per entry point.

### F8 · M (security) · Integrity labels outrun the implementation
1. **CRC32 ≠ authentication.** `QuantumDataProtocol` detects accidental corruption only;
   an attacker can rewrite payload and CRC. There is no MAC, no key, no encryption.
2. **`QUANTUM_SAFE` is a string.** `tx.py:184` returns the protocol label `"QKD_BB84"` but no
   key exchange, encryption or BB84 run happens on that path. A caller reading
   `protocol: "QKD_BB84"` would reasonably believe otherwise.
3. **`shell=True` with interpolated names.** `backends/runtime.py:67-72` builds
   `real_cmd` from `cmd_template.format(name=name)` and passes it to `Popen(shell=True)`.
   Service names are currently internal, but any untrusted name is command injection.
4. **MD5 identifiers.** `protocol.py:83,112,209` and `tx.py:48` derive packet/session ids
   from MD5 while SHA-256 helpers already exist in `_helpers.py`; collision-prone ids are a
   poor signal in a "quantum-safe" package.
5. **QKD is a simulation.** `qkd.py` models sifting and QBER but has no privacy
   amplification, authentication or finite-key analysis. The module docstring says
   "模拟级"; the README must not be read as deployable QKD (it now does not).
6. **SQL is a regex parser over JSON blobs.** `sql.py` matches statements textually and
   accepts arbitrary JSON in `VALUES`; fine for an in-memory model, unsafe if ever wired to
   a public interface.

### F9 · L · Stale or unverified numbers in component docs
`quantum_base/README.md` "469 assertions" (measured 475);
`quantum_comm/backends/README.md` "40 断言" and "GBK/UTF-8 双模式 exit 0" (measured exit 1 on
GBK, abort at group 4); the export stub README's "43 files / 919 KiB" (actual root: 54 files
/ 977 KiB). Fixed for the files this review owns; the component READMEs were left untouched
because they are outside the allowed edit set and still describe the monorepo context.

### F10 · L · No repo-local pytest configuration
Without a `pyproject.toml`/`pytest.ini`, pytest's rootdir discovery walked up to the parent
WeaveSummer `pyproject.toml` (whose `testpaths` belong to the monorepo), and collection then
failed on a broken workspace junction (`FileNotFoundError …\.dsh_tmp`) instead of running
tests (command 4). Added `pyproject.toml` with `minversion`, `testpaths` and `-ra`; commands
5–6 show the suite is now collectable from the repository root.

### F11 · I · `verify.py` proves less than "green" suggests
It checks (a) provenance hashes, (b) that every `.py` compiles, (c) README links resolve.
It does not import modules, run tests, or inspect `docs/`. `PASS` therefore means "the export
is intact and syntactically valid", not "the code works". CI runs only `compileall` +
`verify.py`, so no test ever runs in CI.

### F12 · I · Working-tree state found at review time
`git status` reports ` M .gitignore` (mtime 17:03, before this session started) and
`?? pyproject.toml` (added here). The `.gitignore` diff is
`build/ → /build/`, `dist/ → /dist/`, and removal of `.coverage`, `htmlcov/`, `*.out`.
It was **not** touched; whoever resumes should decide whether to keep or revert it.
`PROVENANCE.json` matches disk exactly: 142 tracked files present, 0 hash mismatches; the
14 untracked files are export scaffolding (12 pre-existing + `pyproject.toml` and this
`docs/REVIEW.md`).

### F13 · L · `qis_virt_lab` is a script bundle, not a package
No `__init__.py`; `run_lab.py` mutates `sys.path` so that `truecore`, `qbase`, `qchain`,
`circuits`, `encodelab` resolve as top-level modules. `import qis_virt_lab.qbase` fails.
The static import scan reported these five as "missing" — they are resolved only under
`run_lab.py`'s path setup, which is worth stating in the lab README (it currently is not).

### F14 · I · Documented API gap
`DensityMatrix.measure()` does not exist, and `test_multiqubit_basis_measurement` asserts
its absence so that adding it forces the multi-qubit bit-order tests to come along. Recorded
in `docs/ARCHITECTURE.md` § 3.3.

---

## 5. Readiness

| Surface | Ready? | Basis |
|---|---|---|
| `quantum_base` library | **Yes** | 475/475 script assertions, 6/6 qiskit cross-validation, deterministic rng, every gate/channel/protocol claim has a numeric assertion |
| `quantum_comm` objects (SQL, tx, container, vc, protocol) | **Yes** | 153 assertions across 5 classes, all green |
| `quantum_comm` backends | **Partly** | `memory`/`sqlite`/`queue(memory)` exercised and pass; `redis` path only with an injected `fakeredis`; `pcb` runtime fails without a sibling repo (F1); `subprocess` is explicitly demo-grade |
| `qis_virt_lab` | **No (in this slice)** | requires `weave_summer_os`, `qis_rtl`, `iverilog`; `run_lab.py` exits 1 (command 13). Recorded `lab_results.json` documents a successful monorepo run — treat it as an artifact, not as evidence produced here |
| Device-physics studies | **Partly** | 5 scripts verified to run standalone (commands 15, 17–20); tunneling/closed-loop/PEMQT need siblings or missing modules (F3) |
| CI / verification | **No** | CI does not run tests; the pytest path cannot complete in 120 s until F2 is addressed |

Overall: **PASS WITH CONDITIONS**. Conditions to call this repository "ready":
(1) mark or bound `test_shor_full_qec`; (2) make the PCB runtime failure skip cleanly
(`importorskip`) or document it as an optional extra; (3) either remove the four dead entry
points (F3) or guard them with explicit `ImportError` messages; (4) add a test step to CI.

## 6. What this review did not verify

* No sibling repository was present, so every cross-repo path (lab, PEMQT, closed-loop,
  `qis_perf` tests) is verified only to the point of its first failed import.
* Nothing was installed or upgraded; the optional-dependency matrix reflects this
  workstations's environment, not a clean container.
* `iverilog`/`yosys` were not available, so no RTL was simulated; `lab_results.json` values
  are quoted as recorded artifacts.
* Long-running physics sweeps (`kuramoto_convergence_proof.py` plotting, `pemqt_100k_tops.py`,
  `universal_supremacy.py`) were not executed: they write artifacts and/or need siblings.
* Windows console/encoding behaviour is verified on `cp936` only.

## 7. Files changed by this review

| File | Change |
|---|---|
| `README.md` | replaced export stub with verified overview, status table, quickstart, dependency matrix, running boundary, provenance |
| `docs/ARCHITECTURE.md` | replaced stub with module map, state/gate model, comm/backend layering, QKD flows, lab domains, physics taxonomy, cross-repo edges, verification architecture |
| `docs/REVIEW.md` | this document (new) |
| `pyproject.toml` | new, pytest-only configuration (`testpaths`, `-ra`) so the suite is collectable from the repository root |

Not touched: all Python sources, tests, `PROVENANCE.json`, `Makefile`, `.github/workflows/ci.yml`,
the component READMEs, and the pre-existing `.gitignore` working-tree modification.
