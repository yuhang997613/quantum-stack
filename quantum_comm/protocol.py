"""quantum_comm.protocol — QuantumDataProtocol 7-layer stack (formal quantum domain)

Seven observable protocol layers (legacy naming kept):

    L1 physical        qubit/quantum-state transport medium
    L2 datalink        framing + CRC32 integrity check of every frame
    L3 network         packet routing (local passthrough)
    L4 transport       reliable transmission with retransmission on damage
    L5 session         session ids per transmission
    L6 presentation    JSON encoding of the payload
    L7 application     the user payload

encode(data)   L7 JSON -> L6 presentation -> L2 frame with CRC32; returns a
               packet {packet_id, L7_app, L6_presentation, L2_frame, crc32,...}
transmit(packet) simulates the channel: injectable drop_rate (per attempt) and
               bit_flip_rate (per frame byte).  Damaged frames fail the CRC
               check at the receiver, which NAKs -> the transmitter retransmits
               (stats.retransmissions += 1, stats.errors += 1) up to max_retries.
               Default noise is 0 -> always a single clean attempt.
receive(packet) verifies the CRC32 of L2_frame; on mismatch counts the damage
               and raises ValueError; on success decodes and returns the L7
               payload (bridge-compatible: returns the payload object directly).

get_stats() returns {packets_sent, packets_received, errors, retransmissions,
                     reliability, layer_status}.
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
import zlib
from datetime import datetime
from typing import Any, Dict, Optional

from quantum_comm._helpers import canonical_json

__all__ = ["QuantumDataProtocol"]

_MAGIC = b"QDP2"
_LAYER_STATUS = "READY"


class QuantumDataProtocol:
    """Reliable CRC-protected data protocol with an injectable noisy channel."""

    def __init__(self, drop_rate: float = 0.0, bit_flip_rate: float = 0.0,
                 max_retries: int = 3,
                 rng: Optional[object] = None):
        import numpy as np
        self.drop_rate = float(drop_rate)
        self.bit_flip_rate = float(bit_flip_rate)
        self.max_retries = int(max_retries)
        self._rng = rng if rng is not None else np.random.default_rng()
        self.layers = {
            "L1_physical": {"name": "Quantum Physical", "status": _LAYER_STATUS},
            "L2_datalink": {"name": "Quantum Data Link", "status": _LAYER_STATUS},
            "L3_network": {"name": "Quantum Network", "status": _LAYER_STATUS},
            "L4_transport": {"name": "Quantum Transport", "status": _LAYER_STATUS},
            "L5_session": {"name": "Quantum Session", "status": _LAYER_STATUS},
            "L6_presentation": {"name": "Quantum Presentation", "status": _LAYER_STATUS},
            "L7_application": {"name": "Quantum Application", "status": _LAYER_STATUS},
        }
        self.stats = {
            "packets_sent": 0,
            "packets_received": 0,
            "errors": 0,
            "retransmissions": 0,
        }
        self._session_counter = 0

    # ------------------------------------------------------------------ 编码
    def encode(self, data: Any) -> Dict[str, Any]:
        """L7/L6/L2 encode: JSON payload -> frame with CRC32."""
        app_data = {
            "payload": data,
            "timestamp": datetime.now().isoformat(),
            "format": "quantum_v1",
        }
        # packet_id is a pure content hash of the L7 payload (timestamps must
        # not leak into it), so identical data -> identical packet_id.
        packet_id = hashlib.md5(
            canonical_json(data).encode("utf-8")).hexdigest()[:8]
        payload_text = canonical_json(app_data)
        payload_bytes = payload_text.encode("utf-8")
        header = _MAGIC + struct.pack(">I", len(payload_bytes))
        frame = header + payload_bytes
        crc = zlib.crc32(frame) & 0xFFFFFFFF
        packet = {
            "packet_id": packet_id,
            "L7_app": app_data,
            "L6_presentation": {
                "encoding": "crc32_frame_v1",
                "format": app_data["format"],
                "size_bytes": len(payload_bytes),
            },
            "L2_frame": {
                "frame_b64": base64.b64encode(frame).decode("ascii"),
                "crc32": crc,
                "length": len(payload_bytes),
            },
            "crc32": crc,
        }
        return packet

    # ------------------------------------------------------------------ 传输
    def transmit(self, packet: Dict[str, Any]) -> Dict[str, Any]:
        """L4/L5 transmit over the simulated channel with CRC-based retry."""
        self.stats["packets_sent"] = self.stats.get("packets_sent", 0) + 1
        self._session_counter += 1
        session_id = hashlib.md5(
            f"{packet['packet_id']}|{self._session_counter}|{datetime.now().isoformat()}"
            .encode("utf-8")).hexdigest()[:8]
        frame_b64 = packet["L2_frame"]["frame_b64"]
        expected_crc = int(packet["L2_frame"]["crc32"]) & 0xFFFFFFFF
        frame = bytearray(base64.b64decode(frame_b64))
        for attempt in range(1, self.max_retries + 1):
            if self._rng.random() < self.drop_rate:
                # packet dropped in transit
                self.stats["errors"] = self.stats.get("errors", 0) + 1
                if attempt < self.max_retries:
                    self.stats["retransmissions"] = (
                        self.stats.get("retransmissions", 0) + 1)
                continue
            noisy = bytearray(frame)
            self._apply_flips(noisy)
            if self._crc_ok(bytes(noisy), expected_crc):
                # clean delivery (CRC verified)
                self.stats["packets_received"] = (
                    self.stats.get("packets_received", 0) + 1)
                delivered = self._packet_from_frame(bytes(noisy), packet)
                return {
                    "success": True,
                    "session_id": session_id,
                    "attempts": attempt,
                    "packet_id": packet["packet_id"],
                    "packet": delivered,
                }
            # damaged -> receiver NAKs -> retransmit
            self.stats["errors"] = self.stats.get("errors", 0) + 1
            if attempt < self.max_retries:
                self.stats["retransmissions"] = (
                    self.stats.get("retransmissions", 0) + 1)
        return {
            "success": False,
            "session_id": session_id,
            "attempts": self.max_retries,
            "packet_id": packet["packet_id"],
            "error": "MAX_RETRIES_EXCEEDED",
            "packet": None,
        }

    def _apply_flips(self, frame: bytearray) -> int:
        """Flip random bits inside the frame body with bit_flip_rate per byte."""
        flips = 0
        for i in range(len(frame)):
            if self._rng.random() < self.bit_flip_rate:
                bit = int(self._rng.integers(0, 8))
                frame[i] ^= 1 << bit
                flips += 1
        return flips

    @staticmethod
    def _crc_ok(frame: bytes, expected_crc: int) -> bool:
        return (zlib.crc32(frame) & 0xFFFFFFFF) == expected_crc

    # ------------------------------------------------------------------ 接收
    def receive(self, packet: Dict[str, Any]) -> Any:
        """L2/L3 receive: CRC check + decode back to the L7 payload.

        CRC mismatch -> counts the failure and raises ValueError (报错).  On
        success returns the payload object (legacy-compatible).

        Note: packets_received is counted at transmit()-time (ACK on verified
        delivery); receive() only decodes an already-delivered frame, so it
        must NOT increment the counter again (would double-count a roundtrip).
        """
        frame_b64 = packet.get("L2_frame", {}).get("frame_b64")
        expected_crc = packet.get("L2_frame", {}).get("crc32")
        if not frame_b64 or expected_crc is None:
            raise ValueError("packet 缺少 L2_frame 数据")
        frame = base64.b64decode(frame_b64)
        actual_crc = zlib.crc32(frame) & 0xFFFFFFFF
        if actual_crc != int(expected_crc) & 0xFFFFFFFF:
            self.stats["errors"] = self.stats.get("errors", 0) + 1
            self.stats["retransmissions"] = self.stats.get("retransmissions", 0) + 1
            raise ValueError(f"CRC32 校验失败 (packet {packet.get('packet_id')})")
        app = self._decode_frame(frame)
        return app.get("payload") if isinstance(app, dict) else app

    # ------------------------------------------------------------------ 内部
    @staticmethod
    def _decode_frame(frame: bytes) -> Any:
        if not frame.startswith(_MAGIC):
            raise ValueError("非法的帧头")
        length = struct.unpack(">I", frame[4:8])[0]
        payload_bytes = frame[8:8 + length]
        return json.loads(payload_bytes.decode("utf-8"))

    def _packet_from_frame(self, frame: bytes, template: Dict[str, Any]) -> Dict[str, Any]:
        """Reconstitute a packet from a delivered frame (frame contents are
        authoritative; template only supplies ids)."""
        app = self._decode_frame(frame)
        payload_text = canonical_json(app)
        payload_bytes = payload_text.encode("utf-8")
        crc = zlib.crc32(frame) & 0xFFFFFFFF
        packet = {
            "packet_id": hashlib.md5(payload_bytes).hexdigest()[:8],
            "L7_app": app,
            "L6_presentation": {
                "encoding": "crc32_frame_v1",
                "format": app.get("format"),
                "size_bytes": len(payload_bytes),
            },
            "L2_frame": {
                "frame_b64": base64.b64encode(frame).decode("ascii"),
                "crc32": crc,
                "length": len(payload_bytes),
            },
            "crc32": crc,
        }
        if template.get("packet_id"):
            packet["packet_id"] = template["packet_id"]
        return packet

    def get_stats(self) -> Dict[str, Any]:
        sent = max(1, int(self.stats.get("packets_sent", 0)))
        received = int(self.stats.get("packets_received", 0))
        return {
            **self.stats,
            "layer_status": {k: v["status"] for k, v in self.layers.items()},
            "reliability": received / sent,
        }
