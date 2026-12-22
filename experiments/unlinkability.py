"""Non-chaînabilité : deux gabarits d'un même doigt, construits avec deux clés indépendantes,
partagent-ils des valeurs transformées ?

Toutes les paires (impression i avec la clé K1, impression j avec la clé K2) sont comparées :
« appariées » si le doigt est le même, « non appariées » sinon. Témoin : même clé des deux côtés,
où les paires appariées doivent partager des valeurs (preuve que le test est sensible).

Usage : unlinkability.py DOSSIER_XYT [--f 24]
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hvc import vault as vlt  # noqa: E402
from hvc.minutiae import load_xyt, quantize  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db", type=Path)
    ap.add_argument("--f", type=int, default=24)
    a = ap.parse_args()
    k1, k2 = os.urandom(32), os.urandom(32)
    sets = defaultdict(dict)
    for p in sorted(a.db.glob("*.xyt")):
        finger, imp = (int(v) for v in p.stem.split("_"))
        sets[finger][imp] = quantize(load_xyt(p), a.f)
    t1 = {(f, i): vlt.transform_set(k1, q) for f, d in sets.items() for i, q in d.items()}
    t2 = {(f, i): vlt.transform_set(k2, q) for f, d in sets.items() for i, q in d.items()}
    keys = sorted(t1)
    res = {"appariées": [0, 0], "non appariées": [0, 0], "témoin même clé, appariées": [0, 0]}
    for (fa, ia) in keys:
        for (fb, ib) in keys:
            shared = len(t1[(fa, ia)] & t2[(fb, ib)])
            r = res["appariées" if fa == fb else "non appariées"]
            r[0] += 1
            r[1] += shared > 0
            if fa == fb:
                w = res["témoin même clé, appariées"]
                w[0] += 1
                w[1] += len(t1[(fa, ia)] & t1[(fb, ib)]) > 0
    for name, (n, hit) in res.items():
        print(f"{name} : {hit}/{n} comparaisons avec au moins une valeur commune")


if __name__ == "__main__":
    main()
