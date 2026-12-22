"""Protocole expérimental : réglage sur les sets B, test sur les sets A (jamais vus au réglage).

Pour chacune des 12 bases (FVC2000, FVC2002, FVC2004 × DB1–DB4) :
  - le set B (10 doigts × 8 empreintes, « training set » de la compétition) sert uniquement au
    RÉGLAGE des paramètres ;
  - le set A (100 doigts × 8 empreintes, « evaluation set ») sert uniquement au TEST.
Les images de B et de A sont disjointes (vérifié par empreinte MD5).

Trois schémas sont comparés, tous avec le même plancher de sécurité (≥ KMIN + 1 coïncidences) :
  orig  : coffre d'origine (cases x, y, θ quantifiées, sans tolérance) ;
  tol   : même coffre, avec tolérance d'une case en x, y et θ côté requête ;
  desc  : descripteurs locaux invariants (distances et angles aux voisines).
Un SEUL jeu de paramètres est retenu par schéma pour les 12 bases (réglage groupé sur 12 sets B).

Critère de réglage : moyenne, sur les 12 sets B, du GAR à FAR ≤ 1 % avec k ≥ KMIN.
Degré k fixé : plus petit k ≥ KMIN pour lequel le FAR des 12 sets B réunis est ≤ 1 %.
Sur chaque set A on rapporte : EER, GAR à FAR ≤ 1 % (point de la courbe ROC), et GAR / FAR au degré k
fixé sur B (point de fonctionnement qu'un déploiement aurait pu choisir sans voir A).

Usage : protocol_ab.py --out resultats/protocole_AB.json [--lockcheck 50]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import pairs  # noqa: E402
from hvc import vault as vlt  # noqa: E402
from hvc.minutiae import quantize, quantize_expanded  # noqa: E402
from local_descriptors import descriptors, load_q  # noqa: E402

KMIN = 7
FAR_MAX = 0.01
DATA = Path("/home/claude/data")
COMP = {"FVC2000": ("nq00B_DB{i}_B", "nq00A_DB{i}_A"),
        "FVC2002": ("nq02_DB{i}_B", "nq02A_DB{i}_A"),
        "FVC2004": ("nq04_DB{i}_B", "nq04A_DB{i}_A")}
NAMES = [f"{c} DB{i}" for c in COMP for i in range(1, 5)]

DESC_GRID = [("desc", (q, n, s, a, t)) for q in (0, 20, 40) for n in (3, 4, 5) for s in (8, 12, 16)
             for a in (20, 30, 45) for t in (1, 2)]
QUANT_GRID = [("orig", (f,)) for f in range(16, 32, 2)] + [("tol", (f,)) for f in range(16, 32, 2)]

_DEV: dict = {}


def folder(name: str, which: int) -> Path:
    comp, i = name.split(" DB")
    return DATA / COMP[comp][which].format(i=i)


def sets_for(scheme: str, params, m_enr, m_qry):
    """Valeurs (brutes, avant HMAC) de l'enrôlement et de la requête pour un schéma."""
    if scheme == "desc":
        q, n, s, a, t = params
        return descriptors(m_enr, q, n, s, a, 0), descriptors(m_qry, q, n, s, a, t)
    (f,) = params
    xyt = lambda m: [(x, y, t) for x, y, t, *_ in m]  # noqa: E731  (la qualité n'est pas utilisée ici)
    enr = {v for v in quantize(xyt(m_enr), f) if v > 0}
    qry = (quantize(xyt(m_qry), f) if scheme == "orig" else quantize_expanded(xyt(m_qry), f, angle=True))
    return enr, {v for v in qry if v > 0}


def counts(db, scheme, params, tf=None):
    """Nombres de coïncidences pour les paires légitimes et d'imposteurs (protocole P3)."""
    tf = tf or (lambda s: s)
    enr, qry = {}, {}
    for f in db:
        enr[f] = tf(sets_for(scheme, params, db[f][1], db[f][1])[0])
        for j in db[f]:
            if j != 1:
                qry[(f, j)] = tf(sets_for(scheme, params, db[f][1], db[f][j])[1])
    gen, imp = pairs(db, "P3")
    gc = np.array([len(enr[e] & qry[(q, j)]) for e, q, j in gen])
    ic = np.array([len(enr[e] & qry[(q, j)]) for e, q, j in imp])
    size = float(np.mean([len(v) for v in enr.values()]))
    return gc, ic, size


def op_point(gc, ic, kmin=KMIN, far_max=FAR_MAX):
    """Plus petit k ≥ kmin tel que FAR ≤ far_max ; renvoie (k, GAR, FAR) ou None."""
    for k in range(kmin, int(max(ic.max(), gc.max())) + 2):
        far = float(np.mean(ic >= k + 1))
        if far <= far_max:
            return k, float(np.mean(gc >= k + 1)), far
    return None


def at_k(gc, ic, k):
    return float(np.mean(gc >= k + 1)), float(np.mean(ic >= k + 1))


def eer(gc, ic):
    best = None
    prev = None
    for tau in range(0, int(max(ic.max(), gc.max())) + 3):
        far, frr = float(np.mean(ic >= tau)), float(np.mean(gc < tau))
        if prev is not None and (prev[1] - prev[2]) * (far - frr) <= 0:
            d0, d1 = prev[1] - prev[2], far - frr
            w = d0 / (d0 - d1) if d0 != d1 else 0.5
            return prev[1] + w * (far - prev[1])
        prev = (tau, far, frr)
    return best


def _init(names):
    for n in names:
        _DEV[n] = load_q(folder(n, 0))


def _dev_job(job):
    scheme, params = job
    out = {}
    for n, db in _DEV.items():
        gc, ic, size = counts(db, scheme, params)
        out[n] = (gc, ic, size)
    return job, out


def tune(grid, pool):
    best = None
    for job, res in pool.imap_unordered(_dev_job, grid, chunksize=1):
        gars = []
        for n, (gc, ic, _) in res.items():
            op = op_point(gc, ic)
            gars.append(op[1] if op else 0.0)
        obj = float(np.mean(gars))
        if best is None or obj > best[0]:
            best = (obj, job, res)
    obj, job, res = best
    allic = np.concatenate([ic for _, ic, _ in res.values()])
    allgc = np.concatenate([gc for gc, _, _ in res.values()])
    kfix = op_point(allgc, allic)[0]
    return obj, job, kfix, {n: [round(float(x), 4) for x in
                                (op_point(gc, ic) or (0, 0, 0))[1:]] for n, (gc, ic, _) in res.items()}


def lock_check(db, params, key, kfix, n_pairs, rng):
    """Vrais verrouillages / déverrouillages, avec paillettes proportionnelles (≈ 8 × les vrais points)."""
    gen, imp = pairs(db, "P3")
    sample = rng.sample(gen, min(n_pairs, len(gen))) + rng.sample(imp, min(n_pairs, len(imp)))
    ok = t_lock = t_unlock = 0
    for e, q, j in sample:
        enr_raw, _ = sets_for("desc", params, db[e][1], db[e][1])
        _, qry_raw = sets_for("desc", params, db[q][1], db[q][j])
        enr, qry = vlt.transform_set(key, enr_raw), vlt.transform_set(key, qry_raw)
        t0 = time.perf_counter()
        try:
            v, h = vlt.lock(enr, kfix, 8 * len(enr))
        except ValueError:
            real, pred = False, False
            ok += real == pred
            continue
        t_lock += time.perf_counter() - t0
        t0 = time.perf_counter()
        real = vlt.unlock(v, qry, h)
        t_unlock += time.perf_counter() - t0
        ok += real == (len(enr & qry) >= kfix + 1)
    return ok, len(sample), 1000 * t_lock / len(sample), 1000 * t_unlock / len(sample)


def main():
    import random
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("resultats/protocole_AB.json"))
    ap.add_argument("--lockcheck", type=int, default=0, help="paires légitimes (et autant d'imposteurs) par base A")
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--reuse", type=Path, default=None,
                    help="fichier JSON d'une exécution précédente : réutilise les paramètres retenus sur B (pas de nouveau réglage)")
    a = ap.parse_args()
    rng = random.Random(1)
    key = os.urandom(32)
    chosen = {}
    t0 = time.time()
    if a.reuse:
        chosen = {t: {**v, "params": tuple(v["params"])} for t, v in json.loads(a.reuse.read_text())["choisi"].items()}
    with Pool(a.procs, initializer=_init, initargs=(NAMES,)) as pool:
        for tag, grid in ([] if a.reuse else (("desc", DESC_GRID), ("orig", [g for g in QUANT_GRID if g[0] == "orig"]),
                          ("tol", [g for g in QUANT_GRID if g[0] == "tol"]))):
            obj, job, kfix, dev = tune(grid, pool)
            chosen[tag] = {"params": job[1], "k_fixe": kfix, "gar_moyen_B": round(obj, 4), "dev": dev}
            print(f"[{time.time() - t0:5.0f}s] {tag}: params {job[1]}, GAR moyen sur B {100 * obj:.1f} %, k fixé {kfix}", flush=True)

    results = {n: {} for n in NAMES}
    for n in NAMES:
        db = load_q(folder(n, 1))
        for tag in ("orig", "tol", "desc"):
            params, kfix = chosen[tag]["params"], chosen[tag]["k_fixe"]
            gc, ic, size = counts(db, tag, params)
            op = op_point(gc, ic)
            gar_k, far_k = at_k(gc, ic, kfix)
            r = {"eer": round(100 * (eer(gc, ic) or float("nan")), 2),
                 "gar_far1": round(100 * op[1], 2) if op else 0.0, "k_far1": op[0] if op else None,
                 "gar_kfixe": round(100 * gar_k, 2), "far_kfixe": round(100 * far_k, 3),
                 "valeurs_par_gabarit": round(size)}
            if tag == "desc":  # même décision avec la vraie transformation HMAC
                gc2, ic2, _ = counts(db, tag, params, tf=lambda s: vlt.transform_set(key, s))
                r["hmac_identique"] = bool((gc == gc2).all() and (ic == ic2).all())
                if a.lockcheck:
                    ok, tot, tl, tu = lock_check(db, params, key, kfix, a.lockcheck, rng)
                    r["lockcheck"] = {"identiques": ok, "total": tot, "verrouillage_ms": round(tl, 1),
                                      "deverrouillage_ms": round(tu, 2)}
            results[n][tag] = r
        print(n, {t: (results[n][t]["eer"], results[n][t]["gar_far1"]) for t in ("orig", "tol", "desc")}, flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"kmin": KMIN, "far_max": FAR_MAX, "choisi": chosen, "test_A": results},
                                indent=1, ensure_ascii=False))
    print("écrit", a.out)


if __name__ == "__main__":
    main()
