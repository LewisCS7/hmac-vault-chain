"""Temps d'enrôlement et de vérification, décomposés par étape (médiane et 95e centile).

Avec LocalCAS et LocalLedger, la colonne « registre » ne mesure que la simulation locale :
pour le surcoût réel de Fabric, utilisez Hyperledger Caliper (voir README).
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hvc import vault as vlt  # noqa: E402
from hvc.ledger import LocalLedger  # noqa: E402
from hvc.minutiae import load_xyt, quantize  # noqa: E402
from hvc.storage import LocalCAS, decrypt, encrypt, sha256_hex  # noqa: E402


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))]


def main(db: Path, n: int, f: int, k: int):
    K, E = os.urandom(32), os.urandom(32)
    T = {s: [] for s in ["quantification+HMAC", "verrouillage", "chiffrement+stockage", "registre (écriture)",
                         "lecture+contrôle H(V)", "déverrouillage", "registre (journal)"]}
    with tempfile.TemporaryDirectory() as d:
        store, ledger = LocalCAS(d), LocalLedger()
        fingers = sorted({int(p.stem.split("_")[0]) for p in db.glob("*_1.xyt")})[:n]
        for i in fingers:
            m1, m2 = load_xyt(db / f"{i}_1.xyt"), load_xyt(db / f"{i}_2.xyt")
            t = time.perf_counter(); tr = vlt.transform_set(K, quantize(m1, f)); T["quantification+HMAC"].append(time.perf_counter() - t)
            t = time.perf_counter(); v, h = vlt.lock(tr, k, 300); T["verrouillage"].append(time.perf_counter() - t)
            t = time.perf_counter(); blob = encrypt(E, vlt.serialize(v)); cid = store.put(blob); T["chiffrement+stockage"].append(time.perf_counter() - t)
            t = time.perf_counter(); ledger.register_template(f"u{i}", sha256_hex(blob), cid, h, ("Org1", "Org2")); T["registre (écriture)"].append(time.perf_counter() - t)
            q = vlt.transform_set(K, quantize(m2, f))
            t = time.perf_counter(); rec = ledger.get_template(f"u{i}"); b = store.get(rec.cid); assert sha256_hex(b) == rec.h_vault
            v2 = vlt.deserialize(decrypt(E, b)); T["lecture+contrôle H(V)"].append(time.perf_counter() - t)
            t = time.perf_counter(); ok = vlt.unlock(v2, q, rec.h_secret); T["déverrouillage"].append(time.perf_counter() - t)
            t = time.perf_counter(); ledger.log_decision({"user_id": f"u{i}", "accepted": ok}, ("Org1", "Org2")); T["registre (journal)"].append(time.perf_counter() - t)
    print(f"{'Étape':28s} {'médiane (ms)':>13s} {'95e centile (ms)':>17s}")
    for s, v in T.items():
        print(f"{s:28s} {1000 * statistics.median(v):13.3f} {1000 * pct(v, .95):17.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("db", type=Path)
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--f", type=int, default=24)
    ap.add_argument("--k", type=int, default=8)
    a = ap.parse_args()
    main(a.db, a.n, a.f, a.k)
