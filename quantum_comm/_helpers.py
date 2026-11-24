"""quantum_comm._helpers — internal numeric/shared helpers (formal quantum domain)

Small pure helpers shared by the quantum_comm modules:
  - deterministic serialization of arbitrary JSON-able payloads (numpy tolerant)
  - sha256 content hashing of state-vectors / payloads
  - flat-index <-> per-qubit bit conversion (StateVector C-order ravel convention:
    axis i (qubit i) is the (n-1-i)-th bit of the flattened index)
  - reduced-density von Neumann entropy for a PURE n-qubit state over a kept
    subset of qubits (contraction on the amplitude tensor; never materializes
    the full 2^n x 2^n density matrix)
"""
from __future__ import annotations

import hashlib
import json

import numpy as np


def numpy_default(o):
    """json fallback encoder: numpy arrays / scalars -> python builtins."""
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(f"not JSON serializable: {type(o)!r}")


def canonical_json(data) -> str:
    """Deterministic canonical JSON text for any JSON-able payload."""
    return json.dumps(data, sort_keys=True, ensure_ascii=False, default=numpy_default,
                      separators=(",", ":"))


def payload_digest(data) -> bytes:
    """sha256 digest over the canonical JSON of payload (32 bytes)."""
    return hashlib.sha256(canonical_json(data).encode("utf-8")).digest()


def state_bytes(amps: np.ndarray, precision: int = 12) -> bytes:
    """Deterministic byte representation of a state-vector amplitude tensor."""
    flat = np.asarray(amps).ravel()
    rounded = np.round(flat, precision)
    return rounded.astype(np.complex128).tobytes()


def state_digest(amps: np.ndarray) -> str:
    """Content hash of a state vector (hex)."""
    return hashlib.sha256(state_bytes(amps)).hexdigest()


def flat_index_to_bits(idx: int, n_qubits: int):
    """Flat (C-order ravel) index -> tuple of per-qubit bits, bit i == qubit i.

    Convention verified against quantum_base StateVector: applying X on qubit j
    of an n-qubit register lights flat index 1 << (n - 1 - j).
    """
    return tuple(int((idx >> (n_qubits - 1 - q)) & 1) for q in range(n_qubits))


def bits_to_flat_index(bits) -> int:
    """Inverse of flat_index_to_bits."""
    n = len(bits)
    idx = 0
    for q, b in enumerate(bits):
        if int(b):
            idx |= 1 << (n - 1 - q)
    return idx


def amplitudes_tensor_to_flat(amps: np.ndarray) -> np.ndarray:
    """Tensor amplitudes -> flat 1-D complex array (C-order)."""
    return np.asarray(amps).ravel()


def fidelity_pure(a_amps: np.ndarray, b_amps: np.ndarray) -> float:
    """Fidelity between two pure states: F = |<a|b>|^2."""
    a = np.asarray(a_amps).ravel()
    b = np.asarray(b_amps).ravel()
    if a.shape != b.shape:
        raise ValueError("amplitude tensors have different dimensions")
    return float(abs(np.vdot(a, b)) ** 2)


def reduced_density_matrix(amps: np.ndarray, keep_qubits):
    """Reduced density tensor rho_keep of a PURE state over kept qubits.

    Args:
        amps:        amplitude tensor with shape (2,)*n, axis i <-> qubit i.
        keep_qubits: iterable of qubit indices to keep (others are traced out).

    Returns:
        rho_keep tensor with shape (2,)*k + (2,)*k (ket axes then bra axes),
        matching the DensityMatrix layout of quantum_base.
    """
    amps = np.asarray(amps)
    n = amps.ndim
    if amps.shape != (2,) * n:
        raise ValueError(f"expected amplitude tensor of shape {(2,) * n}")
    keep = sorted(int(q) for q in keep_qubits)
    for q in keep:
        if not 0 <= q < n:
            raise ValueError(f"qubit {q} out of range for {n} qubits")
    if not keep:
        # trace everything out -> scalar 1 (valid pure state normalization)
        return np.array([[1.0 + 0.0j]])
    trace = [q for q in range(n) if q not in keep]
    order = keep + trace
    moved = np.transpose(amps, order)            # (2,)*n with keep axes first
    k = len(keep)
    # rho_red[k1.., k1'..] = sum over traced axes of |psi><psi| contracted on
    # the traced ket axes against the conjugated traced bra axes.  tensordot
    # performs exactly that pair contraction.
    traced = list(range(k, n))
    rho = np.tensordot(moved, np.conj(moved), axes=(traced, traced))
    return rho


def reduced_von_neumann_entropy(amps: np.ndarray, keep_qubits) -> float:
    """von Neumann entropy of the reduced state over keep_qubits (pure input)."""
    rho = reduced_density_matrix(amps, keep_qubits)
    k = rho.ndim // 2
    m = rho.reshape(2 ** k, 2 ** k)
    vals = np.linalg.eigvalsh(m)
    vals = np.clip(vals, 0.0, None)
    ent = 0.0
    for lam in vals:
        if lam > 1e-12:
            ent -= lam * np.log(lam)
    return float(ent)
