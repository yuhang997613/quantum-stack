# Quantum Base & Communication Stack

[![CI](https://github.com/yuhang997613/quantum-stack/actions/workflows/ci.yml/badge.svg)](https://github.com/yuhang997613/quantum-stack/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Quantum primitives and virtual simulator, communication/storage/orchestration backends, QKD protocols, virtual lab and teaching material.

> One repository, one subproject. Part of a fine-grained portfolio extracted
> from the WeaveSummer monorepo (source commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`).

## What is in here

| Component | Files | Size |
|---|---:|---:|
| `quantum_comm` | 18 | 172 KiB |
| `quantum_base` | 17 | 102 KiB |
| `qis_videos` | 53 | 91 KiB |
| `qis_virt_lab` | 9 | 63 KiB |
| `(root)` | 1 | 18 KiB |
| `tests_qis_perf` | 1 | 12 KiB |
| `tests` | 1 | 2 KiB |

100 files, 0.5 MiB.

## Quick start

```bash
git clone https://github.com/yuhang997613/quantum-stack.git
cd quantum-stack
python verify.py
```

## Verification

`python verify.py` checks every file hash in `PROVENANCE.json`, compiles the
Python sources and resolves README links. CI runs the same check.

## Provenance

Extracted from the WeaveSummer monorepo at commit `a68ec4a0ce57ee1e455592095faafa563aa9da41`. Every file's
source path, source hash and export hash is recorded in `PROVENANCE.json`.

## License

MIT.
