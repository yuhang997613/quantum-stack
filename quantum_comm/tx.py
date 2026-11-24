"""quantum_comm.tx — AdaptiveConcurrentTransmitter (formal quantum domain)

Transmission model (real quantum error correction on quantum_base):
    * every channel carries an error_rate (per-qubit bit-flip probability);
    * a payload is hashed to a logical bit b in {0,1};
    * b is encoded with the 3-qubit repetition code
          |0L> = |000> , |1L> = |111>
      (quantum_base StateVector, X applied to all three qubits for b == 1);
    * the code word passes through the quantum bit-flip channel
          rho -> (1-p) rho + p X rho X
      (quantum_base bit_flip_channel) applied to each of the 3 qubits;
    * decoding = real measurement of all three qubits in the Z basis followed
      by majority voting.  A single bit flip is corrected; two+ flips cause a
      decode error (reported via success=False).

Determinism: every stochastic step (noise sampling, latency jitter) draws from
the injected rng (rng=None -> internal default_rng).

API (bridge-compatible): AdaptiveConcurrentTransmitter(n_channels, config),
transmit(data, priority, protocol), transmit_concurrent(list), get_stats(),
optimize_routing(); ConcurrentTxConfig Enum with 4 values.
"""
from __future__ import annotations

import hashlib
import threading
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np

from quantum_base import StateVector, DensityMatrix
from quantum_base import bit_flip_channel

from quantum_comm._helpers import canonical_json, payload_digest

__all__ = ["AdaptiveConcurrentTransmitter", "ConcurrentTxConfig"]


class ConcurrentTxConfig(Enum):
    """Transmission configuration profiles (kept from the legacy API)."""
    ULTRA_LOW_LATENCY = "ultra_low_latency"   # direct path, minimal latency
    HIGH_THROUGHPUT = "high_throughput"       # batched high-bandwidth path
    ADAPTIVE = "adaptive"                     # adaptive (default)
    QUANTUM_SAFE = "quantum_safe"             # quantum-safe path


def _md5_hex(text: str) -> str:
    import hashlib
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:8]


class AdaptiveConcurrentTransmitter:
    """N-channel concurrent transmitter with real 3-qubit repetition-code
    error correction over quantum_base noise channels."""

    def __init__(self, n_channels: int = 8,
                 config: ConcurrentTxConfig = ConcurrentTxConfig.ADAPTIVE,
                 error_rate: Optional[float] = None,
                 rng: Optional[np.random.Generator] = None):
        self.n_channels = int(n_channels)
        if self.n_channels < 1:
            raise ValueError("n_channels must be >= 1")
        self.config = config
        self._rng = rng if rng is not None else np.random.default_rng()
        default_er = 0.0 if error_rate is None else float(error_rate)
        self.channels: List[Dict] = []
        for i in range(self.n_channels):
            self.channels.append({
                "id": i,
                "active": False,
                "queue": [],
                "latency_ms": 0.0,
                "error_rate": default_er,
                "bandwidth": 1.0,            # relative bandwidth
                "protocol": "QED",
            })
        self.stats = {
            "total_transmissions": 0,
            "total_bytes": 0,
            "errors_corrected": 0,
            "errors_uncorrected": 0,
            "protocol_switches": 0,
        }
        self.priority_queue: List = []      # legacy placeholder
        self._stats_lock = threading.Lock()

    # ------------------------------------------------------------------ 主 API
    def transmit(self, data: Any, priority: int = 5,
                 protocol: Optional[str] = None) -> Dict:
        """Encode -> repetition code -> noisy channel -> majority decode."""
        channel_id = self._select_best_channel(protocol)
        return self._transmit_impl(data, priority, protocol, channel_id)

    def transmit_concurrent(self, data_list: List[Any]) -> List[Dict]:
        """Transmit many packets in TRUE parallel threads, one per channel."""
        from concurrent.futures import ThreadPoolExecutor

        def worker(i: int, item: Any) -> Dict:
            channel_id = i % self.n_channels
            priority = i % 10
            return self._transmit_impl(item, priority, None, channel_id)

        with ThreadPoolExecutor(max_workers=min(8, len(data_list) or 1)) as ex:
            futures = [ex.submit(worker, i, item)
                       for i, item in enumerate(data_list)]
            return [f.result() for f in futures]

    # ------------------------------------------------------------------ 内部
    def _transmit_impl(self, data: Any, priority: int,
                       protocol: Optional[str],
                       channel_id: int) -> Dict:
        text = canonical_json(data)
        digest = payload_digest(data)
        packet_id = _md5_hex(text)
        logical_bit = int(sum(digest) % 2)
        channel = self.channels[channel_id]
        p = float(channel["error_rate"])
        if protocol is None:
            protocol = self._select_optimal_protocol(text)
        elif protocol != channel.get("protocol"):
            channel["protocol"] = protocol
            with self._stats_lock:
                self.stats["protocol_switches"] += 1

        # --- real 3-qubit repetition code through a real bit-flip channel ---
        sv = StateVector(3, rng=self._rng)
        if logical_bit == 1:
            sv.x(0)
            sv.x(1)
            sv.x(2)
        rho = DensityMatrix.from_state_vector(sv.amplitudes)
        for q in range(3):
            rho = bit_flip_channel(rho, q, p)
        bits = self._measure_z_basis(rho)
        decoded = int(sum(bits) > 1)                    # majority vote
        n_flips = sum(1 for bit in bits if bit != logical_bit)
        ok = decoded == logical_bit
        latency_ms = float(channel["latency_ms"]) + float(self._rng.uniform(1.0, 6.0))

        # channel bookkeeping
        channel["active"] = True
        channel["latency_ms"] = latency_ms

        with self._stats_lock:
            self.stats["total_transmissions"] += 1
            self.stats["total_bytes"] += len(text.encode("utf-8"))
            if ok:
                if n_flips > 0:
                    self.stats["errors_corrected"] += 1
            else:
                self.stats["errors_uncorrected"] += 1

        return {
            "success": bool(ok),
            "channel_id": channel_id,
            "protocol": protocol,
            "latency_ms": latency_ms,
            "error_corrected": bool(n_flips > 0 and ok),
            "error_occurred": bool(n_flips > 0),
            "logical_bit": logical_bit,
            "decoded_bit": decoded,
            "flips": int(n_flips),
            "packet_id": packet_id,
        }

    def _measure_z_basis(self, rho: DensityMatrix):
        """Sample the Z-basis joint measurement of the (possibly noisy) code
        word from its density operator; returns 3 classical bits."""
        probs = np.real(np.diag(rho.to_matrix()))
        total = float(probs.sum())
        if total <= 0:
            raise RuntimeError("zero-probability measurement")
        probs = probs / total
        idx = int(self._rng.choice(len(probs), p=probs))
        return tuple(int((idx >> (3 - 1 - q)) & 1) for q in range(3))

    def _select_optimal_protocol(self, text: str) -> str:
        size = len(text.encode("utf-8"))
        if self.config == ConcurrentTxConfig.ULTRA_LOW_LATENCY:
            return "QED_DIRECT"
        if self.config == ConcurrentTxConfig.HIGH_THROUGHPUT:
            return "QED_BATCH"
        if self.config == ConcurrentTxConfig.QUANTUM_SAFE:
            return "QKD_BB84"
        # ADAPTIVE
        if size < 100:
            return "QED_DIRECT"
        if size < 10000:
            return "QED"
        return "QED_BATCH"

    def _select_best_channel(self, protocol: Optional[str]) -> int:
        """Load-balance: prefer idle, low latency / error channels."""
        best_id = 0
        best_score = float("inf")
        for ch in self.channels:
            score = (ch["latency_ms"] + 100.0 * ch["error_rate"]
                     - 10.0 * ch["bandwidth"])
            if not ch["active"]:
                score -= 50.0
            if score < best_score:
                best_score = score
                best_id = ch["id"]
        self.channels[best_id]["active"] = True
        return best_id

    def get_stats(self) -> Dict:
        """Transmission statistics (legacy keys preserved)."""
        active_channels = sum(1 for ch in self.channels if ch["active"])
        avg_error = float(np.mean([ch["error_rate"] for ch in self.channels]))
        with self._stats_lock:
            stats = dict(self.stats)
        return {
            **stats,
            "active_channels": active_channels,
            "n_channels": self.n_channels,
            "config": self.config.value,
            "avg_channel_error_rate": avg_error,
        }

    def optimize_routing(self) -> None:
        """Adjust channel bandwidth / latency budgets from observed latency."""
        for ch in self.channels:
            if ch["latency_ms"] > 50.0:
                ch["bandwidth"] *= 0.9
            elif ch["latency_ms"] < 10.0:
                ch["bandwidth"] *= 1.1
            ch["bandwidth"] = float(np.clip(ch["bandwidth"], 0.1, 10.0))
