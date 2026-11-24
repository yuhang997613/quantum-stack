"""quantum_comm — 正式量子化域: 通信/存储/编排的量子包(基于 quantum_base)

Replacements for the legacy pseudo-quantum classes of
`quantum communication/paper_crane_enhanced.py` (which survives as
quantum_comm.legacy_paper_crane_enhanced for traceability only).

Every quantum behaviour in this package is real linear algebra executed on the
quantum_base engine (StateVector / DensityMatrix / noise channels / entropy):

    QuantumSQL / QuantumTable / QuantumRow       sql.py
    AdaptiveConcurrentTransmitter / ConcurrentTxConfig   tx.py
    QuantumContainer                              container.py
    QuantumVersionControl                         vc.py
    QuantumDataProtocol                           protocol.py

Public class names are kept identical to the legacy module so the
papercrane/quantum_bridge layer keeps working during migration.
"""
from quantum_comm.sql import QuantumSQL, QuantumTable, QuantumRow
from quantum_comm.tx import AdaptiveConcurrentTransmitter, ConcurrentTxConfig
from quantum_comm.container import QuantumContainer
from quantum_comm.vc import QuantumVersionControl
from quantum_comm.protocol import QuantumDataProtocol

__all__ = [
    "QuantumSQL", "QuantumTable", "QuantumRow",
    "AdaptiveConcurrentTransmitter", "ConcurrentTxConfig",
    "QuantumContainer",
    "QuantumVersionControl",
    "QuantumDataProtocol",
]
__version__ = "0.1.0"
