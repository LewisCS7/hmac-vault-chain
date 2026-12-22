"""Attaque par table précalculée : méthode ECC d'origine contre méthode HMAC.

Dans la méthode d'origine, chaque minutie quantifiée q (18 bits) devient le point q·G, avec G
public sur brainpoolP256r1, et le coffre stocke l'abscisse de ce point. Comme q ne prend que
2^18 = 262 144 valeurs, l'attaquant calcule toutes les abscisses possibles d'avance et retrouve
chaque minutie réelle du coffre par simple recherche dans la table.

Avec t = HMAC(K, q), la même table est impossible à construire sans K.
"""
from __future__ import annotations

import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hvc import vault as vlt  # noqa: E402
from hvc.minutiae import load_xyt, quantize  # noqa: E402

N_VALUES = 1 << 18


def ecc_table():
    """Abscisses de q·G pour q = 1 … 2^18 − 1, par additions successives (P_{q+1} = P_q + G)."""
    from tinyec import registry
    curve = registry.get_curve("brainpoolP256r1")
    G = curve.g
    table, P = {}, G
    for q in range(1, N_VALUES):
        table[P.x] = q
        P = P + G
    return curve, table


def main(db: Path, f: int = 24, fingers: int = 20):
    files = sorted(db.glob("*_1.xyt"))[:fingers]
    enrolled = [quantize(load_xyt(p), f) for p in files]

    t0 = time.time()
    curve, table = ecc_table()
    t_table = time.time() - t0

    # Méthode d'origine : abscisses de q·G, mêlées à 300 paillettes aléatoires.
    found = total = 0
    for qs in enrolled:
        genuine = [(q * curve.g).x for q in qs if q > 0]
        chaff = [random.randrange(curve.field.p) for _ in range(300)]
        vault_x = genuine + chaff
        found += sum(1 for x in vault_x if x in table and x in genuine)
        total += len(genuine)
    print(f"Méthode ECC d'origine : table de {N_VALUES - 1} points construite en {t_table:.0f} s ;"
          f" {found}/{total} minuties réelles retrouvées ({100 * found / total:.1f} %).")

    # Méthode HMAC : l'attaquant ne connaît pas K et construit sa table avec une clé devinée.
    K = os.urandom(32)
    guess = os.urandom(32)
    guess_table = {vlt.hmac_transform(guess, q): q for q in range(N_VALUES)}
    leaked_table = {vlt.hmac_transform(K, q): q for q in range(N_VALUES)}
    f_guess = f_leak = total = 0
    for qs in enrolled:
        ts = [vlt.hmac_transform(K, q) for q in qs]
        f_guess += sum(1 for t in ts if t in guess_table)
        f_leak += sum(1 for t in ts if t in leaked_table)
        total += len(ts)
    print(f"Méthode HMAC sans la clé K : {f_guess}/{total} minuties retrouvées ({100 * f_guess / total:.1f} %).")
    print(f"Méthode HMAC si K a fuité : {f_leak}/{total} minuties retrouvées ({100 * f_leak / total:.1f} %).")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("db", type=Path)
    ap.add_argument("--f", type=int, default=24)
    ap.add_argument("--fingers", type=int, default=20)
    a = ap.parse_args()
    main(a.db, a.f, a.fingers)
