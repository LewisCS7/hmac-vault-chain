"""Descripteurs locaux invariants pour le coffre flou à clé, avec réglage et test séparés.

Réglage des paramètres sur des bases de DÉVELOPPEMENT, puis une seule évaluation, paramètres
figés, sur des bases de TEST jamais vues pendant le réglage.

Descripteur : pour chaque minutie i (qualité ≥ qmin) et chaque paire (j, l) parmi ses n plus
proches voisines, on quantifie (d_ij, d_il, β_ij, β_il, γ_ij, γ_il) :
  d = distance (pas `step` px), β = direction de la voisine relative à θ_i,
  γ = orientation de la voisine relative à θ_i (pas `astep` degrés).
Chaque code (36 bits) est transformé par HMAC_K, comme dans le coffre à clé.
La requête tolère ±1 case sur les distances (tol ≥ 1) et sur β (tol = 2).

Critère de sécurité : le coffre n'est ouvert qu'avec au moins k + 1 ≥ KMIN + 1 coïncidences.
Point de fonctionnement : plus petit k ≥ KMIN tel que FAR ≤ FAR_MAX ; on rapporte le GAR.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import eer_from_counts, pairs  # noqa: E402
from hvc import vault as vlt  # noqa: E402

KMIN = 7          # degré minimal du polynôme (au moins 8 coïncidences)
FAR_MAX = 0.01


def load_q(folder: Path):
    db = {}
    for p in sorted(folder.glob("*.xyt")):
        f, i = (int(v) for v in p.stem.split("_"))
        rows = [tuple(float(v) for v in l.split()) for l in p.read_text().splitlines() if l.strip()]
        db.setdefault(f, {})[i] = rows
    return db


def descriptors(m, qmin, n_nb, step, astep, tol=0):
    pts = [(x, y, t) for x, y, t, *q in m if (q[0] if q else 100) >= qmin]
    nbins = int(math.ceil(360 / astep))
    out = set()
    for i, (xi, yi, ti) in enumerate(pts):
        nb = sorted((math.hypot(x - xi, y - yi), j) for j, (x, y, _) in enumerate(pts) if j != i)[:n_nb]
        feats = []
        for d, j in nb:
            xj, yj, tj = pts[j]
            beta = (math.degrees(math.atan2(-(yj - yi), xj - xi)) - ti) % 360
            feats.append((d, beta, (tj - ti) % 360))
        for a, b in itertools.combinations(sorted(feats), 2):
            d1, d2 = int(a[0] // step), int(b[0] // step)
            b1, b2 = int(a[1] // astep), int(b[1] // astep)
            g1, g2 = int(a[2] // astep), int(b[2] // astep)
            dd = (-1, 0, 1) if tol >= 1 else (0,)
            bb = (-1, 0, 1) if tol >= 2 else (0,)
            for e1, e2, f1, f2 in itertools.product(dd, dd, bb, bb):
                c = (d1 + e1, d2 + e2, (b1 + f1) % nbins, (b2 + f2) % nbins, g1, g2)
                if c[0] < 0 or c[1] < 0:
                    continue
                v = 0
                for x in c:
                    v = (v << 6) | min(x, 63)
                out.add(v)
    return out


def evaluate_db(db, params, key, protocol="P3", use_hmac=False):
    """use_hmac=False : comptage sur les codes bruts (identique, car HMAC est injectif en pratique
    sur ces entrées) ; use_hmac=True pour l'évaluation finale avec la vraie transformation."""
    qmin, n_nb, step, astep, tol = params
    tf = (lambda c: vlt.transform_set(key, c)) if use_hmac else (lambda c: c)
    enr = {f: tf(descriptors(db[f][1], qmin, n_nb, step, astep, 0)) for f in db}
    qry = {(f, j): tf(descriptors(db[f][j], qmin, n_nb, step, astep, tol))
           for f in db for j in db[f] if j != 1}
    gen, imp = pairs(db, protocol)
    gc = [len(enr[e] & qry[(q, j)]) for e, q, j in gen]
    ic = [len(enr[e] & qry[(q, j)]) for e, q, j in imp]
    res = {"eer": None, "k": None, "gar": 0.0, "far": None, "size": sum(len(v) for v in enr.values()) / len(enr)}
    r = eer_from_counts(gc, ic, [999] * len(gc), [999] * len(ic))
    res["eer"] = r[0] if r else None
    for k in range(KMIN, 200):
        far = sum(c >= k + 1 for c in ic) / len(ic)
        if far <= FAR_MAX:
            res.update(k=k, far=far, gar=sum(c >= k + 1 for c in gc) / len(gc))
            break
    return res


GRID = [(q, n, s, a, t) for q in (0, 20, 40) for n in (3, 4, 5) for s in (8, 12, 16)
        for a in (20, 30, 45) for t in (1, 2)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", nargs="+", type=Path, required=True)
    ap.add_argument("--test", nargs="+", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("resultats/descripteurs_locaux.json"))
    a = ap.parse_args()
    key = os.urandom(32)
    dev = {p.name: load_q(p) for p in a.dev}
    test = {p.name: load_q(p) for p in a.test}

    best = None
    for params in GRID:
        scores = [evaluate_db(db, params, key) for db in dev.values()]
        obj = sum(s["gar"] for s in scores) / len(scores)
        if best is None or obj > best[0]:
            best = (obj, params, scores)
    obj, params, dev_scores = best
    names = ["qualité min", "voisines", "pas distance (px)", "pas angle (°)", "tolérance"]
    print("Paramètres retenus sur le développement :", dict(zip(names, params)))
    print(f"GAR moyen en développement : {100 * obj:.1f} %")
    for n, s in zip(dev, dev_scores):
        print(f"  dev  {n}: GAR {100 * s['gar']:.1f} % à k={s['k']} (FAR {100 * (s['far'] or 0):.2f} %), EER {100 * s['eer']:.1f} %")
    test_scores = {n: evaluate_db(db, params, key, use_hmac=True) for n, db in test.items()}
    for n, s in test_scores.items():
        print(f"  test {n}: GAR {100 * s['gar']:.1f} % à k={s['k']} (FAR {100 * (s['far'] or 0):.2f} %), EER {100 * s['eer']:.1f} %,"
              f" {s['size']:.0f} valeurs par gabarit")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"params": dict(zip(names, params)), "kmin": KMIN, "far_max": FAR_MAX,
                                 "dev": dict(zip(dev, dev_scores)), "test": test_scores}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
