"""Évaluation de la précision : protocoles P1, P2, P3 sur une base au format FVC.

Entrée : un dossier de fichiers `{doigt}_{empreinte}.xyt` (sortie de NBIS mindtct, par exemple).

Le coffre se déverrouille si et seulement si au moins k + 1 valeurs transformées de la requête
coïncident avec des points réels du coffre (les paillettes ont des abscisses sur 61 bits et ne
coïncident jamais en pratique). On calcule donc, pour chaque paire enrôlement/requête, le
nombre de coïncidences, ce qui donne d'un coup toute la grille (f, k) et la courbe FAR/FRR.
L'option --check refait de vrais verrouillages/déverrouillages sur un échantillon pour
contrôler que les deux méthodes donnent la même décision.
"""
from __future__ import annotations

import argparse
import csv
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hvc.minutiae import load_xyt, quantize, quantize_expanded  # noqa: E402
from hvc import vault as vlt  # noqa: E402

F_GRID = [16, 18, 20, 22, 24, 26, 28, 30]
K_GRID = list(range(5, 12))


def load_db(folder: Path):
    db = defaultdict(dict)
    for p in sorted(folder.glob("*.xyt")):
        finger, imp = p.stem.split("_")
        db[int(finger)][int(imp)] = load_xyt(p)
    return db


def pairs(db, protocol: str):
    fingers = sorted(db)
    if protocol == "P1":
        queries = [2]
    elif protocol == "P2":
        queries = list(range(1, 9))
    elif protocol == "P3":
        queries = list(range(2, 9))
    else:
        raise ValueError(protocol)
    gen, imp = [], []
    for a in fingers:
        for b in fingers:
            for j in queries:
                if j in db[b]:
                    (gen if a == b else imp).append((a, b, j))
    return gen, imp


_ECC = None


def ecc_x(q: int) -> int:
    """Abscisse de q·G sur brainpoolP256r1 (méthode de Maurya et al.), via une table complète."""
    global _ECC
    if _ECC is None:
        from tinyec import registry
        G = registry.get_curve("brainpoolP256r1").g
        _ECC, P = [None], G
        for _ in range(1, 1 << 18):
            _ECC.append(P.x)
            P = P + G
    return _ECC[q]


def transformed(db, f: int, key: bytes, max_genuine, rng, transform: str = "hmac", expand: int = 0):
    """Valeurs transformées de chaque empreinte ; l'ensemble d'enrôlement est éventuellement
    limité à max_genuine points, comme dans l'analyse de sécurité de l'étude de référence."""
    out = {}
    for finger, imps in db.items():
        for imp, m in imps.items():
            qs = quantize(m, f) if (imp == 1 or expand == 0) else quantize_expanded(m, f, angle=expand == 2)
            t = vlt.transform_set(key, qs) if transform == "hmac" else {ecc_x(q) for q in qs if q > 0}
            out[(finger, imp)] = t
    enrolled = {}
    for finger in db:
        t = sorted(out[(finger, 1)])
        if max_genuine and len(t) > max_genuine:
            t = rng.sample(t, max_genuine)
        enrolled[finger] = set(t)
    return out, enrolled


def eer_from_counts(gen_counts, imp_counts, enroll_sizes_gen, enroll_sizes_imp):
    """Balaye le seuil τ = k + 1 sur les entiers et interpole le croisement FAR = FRR."""
    best = None
    prev = None
    for tau in range(1, 60):
        far = sum(c >= tau and s >= tau for c, s in zip(imp_counts, enroll_sizes_imp)) / len(imp_counts)
        frr = 1 - sum(c >= tau and s >= tau for c, s in zip(gen_counts, enroll_sizes_gen)) / len(gen_counts)
        if prev and (prev[1] - prev[2]) * (far - frr) <= 0:
            (t0, far0, frr0) = prev
            d0, d1 = far0 - frr0, far - frr
            w = d0 / (d0 - d1) if d0 != d1 else 0.5
            e = far0 + w * (far - far0)
            best = (e, tau - 1 + w)
            break
        prev = (tau, far, frr)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db", type=Path)
    ap.add_argument("--protocol", default="P3", choices=["P1", "P2", "P3"])
    ap.add_argument("--max-genuine", type=int, default=None)
    ap.add_argument("--check", type=int, default=0, help="nombre de vrais lock/unlock de contrôle")
    ap.add_argument("--out", type=Path, default=Path("resultats"))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--transform", default="hmac", choices=["hmac", "ecc"])
    ap.add_argument("--expand", type=int, default=0, choices=[0, 1, 2],
                    help="tolérance côté requête : 0 aucune, 1 cases voisines en x/y, 2 en x/y/θ")
    a = ap.parse_args()

    rng = random.Random(a.seed)
    key = os.urandom(32)
    db = load_db(a.db)
    gen, imp = pairs(db, a.protocol)
    print(f"{a.protocol} : {len(db)} doigts, {len(gen)} tentatives légitimes, {len(imp)} d'imposteurs")
    a.out.mkdir(parents=True, exist_ok=True)

    rows, eers = [], []
    for f in F_GRID:
        tr, enrolled = transformed(db, f, key, a.max_genuine, rng, a.transform, a.expand)
        cnt = lambda p: len(enrolled[p[0]] & tr[(p[1], p[2])])  # noqa: E731
        gc, ic = [cnt(p) for p in gen], [cnt(p) for p in imp]
        gs, is_ = [len(enrolled[p[0]]) for p in gen], [len(enrolled[p[0]]) for p in imp]
        for k in K_GRID:
            gar = sum(c >= k + 1 and s >= k + 1 for c, s in zip(gc, gs)) / len(gc)
            far = sum(c >= k + 1 and s >= k + 1 for c, s in zip(ic, is_)) / len(ic)
            rows.append({"f": f, "k": k, "GAR_%": round(100 * gar, 2), "FAR_%": round(100 * far, 4)})
        e = eer_from_counts(gc, ic, gs, is_)
        if e:
            eers.append({"f": f, "EER_%": round(100 * e[0], 3), "seuil_k+1": round(e[1], 2)})

        if a.check and f == 24 and a.transform == "hmac":
            ok = 0
            sample = rng.sample(gen, min(a.check // 2, len(gen))) + rng.sample(imp, a.check - min(a.check // 2, len(gen)))
            for (ea, qb, qj) in sample:
                try:
                    v, h = vlt.lock(enrolled[ea], 8, 300)
                    real = vlt.unlock(v, tr[(qb, qj)], h)
                except ValueError:  # trop peu de minuties : l'enrôlement est refusé, donc rejet
                    real = False
                pred = len(enrolled[ea] & tr[(qb, qj)]) >= 9
                ok += real == pred
            print(f"Contrôle f=24, k=8 : {ok}/{len(sample)} décisions identiques entre déverrouillage réel et comptage")

    with open(a.out / f"grille_{a.transform}_{a.protocol}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    with open(a.out / f"eer_{a.transform}_{a.protocol}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["f", "EER_%", "seuil_k+1"])
        w.writeheader()
        w.writerows(eers)
    best = min(eers, key=lambda r: r["EER_%"]) if eers else None
    print(f"Meilleur EER : {best}")
    print(f"Résultats écrits dans {a.out}/")


if __name__ == "__main__":
    main()
