"""quantum_comm.demo — formal-domain demonstration (no emoji; UTF-8 safe)

Run from the repository root so that both quantum_base and quantum_comm are
importable:

    python -X utf8 quantum_comm/demo.py
"""
from __future__ import annotations

import sys
import os


def _bootstrap() -> None:
    """Make the repository root importable when run as a script."""
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(here, ".."))
    if root not in sys.path:
        sys.path.insert(0, root)
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _line(title: str) -> None:
    print("=" * 64)
    print(title)
    print("=" * 64)


def demo_sql() -> None:
    import numpy as np
    from quantum_comm import QuantumSQL
    _line("QuantumSQL (rows are real quantum_base states)")
    db = QuantumSQL(db_name="demo_db")
    db.create_table("embeddings", n_qubits=3)
    for i in range(4):
        data = {"crane_id": f"c{i}", "v": list(np.arange(i + 1) / 2.0)}
        result = db.execute("INSERT INTO embeddings VALUES ("
                            + __import__("json").dumps(data) + ")")
        print(f"  insert -> row_id={result['row_id']}")
    sel = db.execute("SELECT * FROM embeddings")
    for row in sel["results"]:
        print(f"  row {row['row_id']}: max_amp={row['max_amplitude']:.4f} "
              f"phase={row['dominant_phase']:.4f} entropy={row['entropy']:.4f}")
    db.execute("UPDATE embeddings SET gate=H")
    print("  applied real H gate to every row")


def demo_tx() -> None:
    from quantum_comm import AdaptiveConcurrentTransmitter, ConcurrentTxConfig
    _line("AdaptiveConcurrentTransmitter (3-qubit repetition code)")
    tx = AdaptiveConcurrentTransmitter(n_channels=4,
                                       config=ConcurrentTxConfig.ADAPTIVE)
    payloads = [{"type": "grad", "n": 128}, {"type": "token", "e": 2},
                {"type": "state", "step": 7}]
    results = tx.transmit_concurrent(payloads)
    for r in results:
        print(f"  channel={r['channel_id']} protocol={r['protocol']} "
              f"success={r['success']} corrected={r['error_corrected']}")
    print("  stats:", tx.get_stats())


def demo_container() -> None:
    from quantum_comm import QuantumContainer
    _line("QuantumContainer (true tensor product + Bell entanglement)")
    c = QuantumContainer("demo_container", image="demo:latest", n_qubits=1)
    c.add_microservice("api")
    c.add_microservice("auth", dependencies=["api"])   # H + CNOT -> Bell pair
    info = c.get_quantum_info()
    print(f"  services={info['n_microservices']} "
          f"entropy={info['entanglement_entropy']:.4f} (ln2={0.6931:.4f}) "
          f"norm={info['quantum_state_norm']:.4f}")


def demo_vc() -> None:
    from quantum_comm import QuantumVersionControl
    _line("QuantumVersionControl (snapshot / checkout / superposition merge)")
    repo = QuantumVersionControl("demo_repo", n_qubits=3)
    c1 = repo.commit("first", author="rain")
    repo.state.x(0)
    repo.checkout("main")          # discards the uncommitted X -> restore
    c2 = repo.commit("after restore", author="rain")
    repo.branch("feat")
    repo.checkout("feat")
    repo.state.y(1)
    m = repo.merge("main")
    print(f"  commits: {c1} {c2} merge={m}")
    for entry in repo.log(5):
        print(f"  {entry['commit_id'][:8]} {entry['message']} "
              f"[{entry['branch']}]")


def demo_protocol() -> None:
    from quantum_comm import QuantumDataProtocol
    _line("QuantumDataProtocol (L2 framing + CRC32 + reliable transmit)")
    p = QuantumDataProtocol()
    packet = p.encode({"type": "inference", "payload": {"x": [1.0, 2.0]}})
    tx = p.transmit(packet)
    payload = p.receive(packet)
    print(f"  packet_id={packet['packet_id']} tx_success={tx['success']} "
          f"attempts={tx['attempts']} crc32={packet['crc32']:08x}")
    print(f"  received type={payload.get('type')}")
    print("  stats:", {k: v for k, v in p.get_stats().items()
                       if k != "layer_status"})


def main() -> None:
    _bootstrap()
    demo_sql()
    demo_tx()
    demo_container()
    demo_vc()
    demo_protocol()
    print()
    print("All quantum_comm demos finished.")


if __name__ == "__main__":
    main()
