"""Variante sans alignement : descripteurs locaux invariants par translation et rotation.

Pour chaque minutie i et chaque paire de ses n plus proches voisines (j, l), on quantifie
  d_ij, d_il                 distances (pas `step` pixels),
  β_ij, β_il                 directions des voisines relatives à θ_i (pas `astep` degrés),
  γ_ij, γ_il                 orientations des voisines relatives à θ_i (pas `astep` degrés),
et on concatène ces valeurs en un entier, ensuite transformé par HMAC_K comme les minuties.
Le coffre et le déverrouillage sont inchangés : seul l'ensemble des valeurs change.
Les tolérances côté requête (cases voisines en distance) compensent la quantification.
"""
from __future__ import annotations

import argparse
import itertools
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import eer_from_counts, load_db, pairs  # noqa: E402
from hvc import vault as vlt  # noqa: E402


def descriptors(m, n_nb=3, step=12, astep=30, tol=False):
    out = set()
    pts = [(x, y, t) for x, y, t in m]
    for i, (xi, yi, ti) in enumerate(pts):
        nb = sorted(((math.hypot(x - xi, y - yi), j) for j, (x, y, _) in enumerate(pts) if j != i))[:n_nb]
        feats = []
        for d, j in nb:
            xj, yj, tj = pts[j]
            beta = (math.degrees(math.atan2(-(yj - yi), xj - xi)) - ti) % 360
            gamma = (tj - ti) % 360
            feats.append((d, beta, gamma))
        for (a, b) in itertools.combinations(sorted(feats), 2):
            dq = [(int(a[0] // step),), (int(b[0] // step),)]
            if tol:  # tolérance d'une case en distance pour la requête
                dq = [(v - 1, v, v + 1) for (v,) in dq]
            for d1 in dq[0]:
                for d2 in dq[1]:
                    if d1 < 0 or d2 < 0:
                        continue
                    code = (min(d1, 63), min(d2, 63), int(a[1] // astep), int(b[1] // astep),
                            int(a[2] // astep), int(b[2] // astep))
                    v = 0
                    for c in code:
                        v = (v << 6) | c
                    out.add(v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db", type=Path)
    ap.add_argument("--protocol", default="P3")
    ap.add_argument("--n-nb", type=int, default=3)
    a = ap.parse_args()
    key = os.urandom(32)
    db = load_db(a.db)
    gen, imp = pairs(db, a.protocol)
    best = None
    for step in (8, 12, 16, 20):
        for astep in (20, 30, 45):
            enr = {f: vlt.transform_set(key, descriptors(db[f][1], a.n_nb, step, astep)) for f in db}
            qry = {(f, j): vlt.transform_set(key, descriptors(db[f][j], a.n_nb, step, astep, tol=True))
                   for f in db for j in db[f] if j != 1}
            gc = [len(enr[e] & qry[(q, j)]) for e, q, j in gen]
            ic = [len(enr[e] & qry[(q, j)]) for e, q, j in imp]
            gs = [len(enr[e]) for e, _, _ in gen]
            is_ = [len(enr[e]) for e, _, _ in imp]
            r = eer_from_counts(gc, ic, gs, is_)
            if r and (best is None or r[0] < best[0]):
                best = (r[0], r[1], step, astep, sum(gs) / len(gs))
    e, thr, step, astep, size = best
    print(f"{a.db.name} {a.protocol} : EER = {100 * e:.1f} % (pas {step} px, {astep}°, seuil k+1 ≈ {thr:.1f},"
          f" {size:.0f} valeurs par gabarit)")


if __name__ == "__main__":
    main()
