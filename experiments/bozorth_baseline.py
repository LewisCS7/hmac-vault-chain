"""Référence sans protection : EER du comparateur NBIS bozorth3 sur les mêmes paires.

Sert à vérifier que les minuties extraites sont exploitables : si bozorth3 obtient un faible EER
alors que le coffre par quantification échoue, la limite vient de la méthode, pas des données.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import load_db, pairs  # noqa: E402


def eer(gen, imp):
    ths = sorted(set(gen + imp))
    best = (1.0, None)
    for t in ths:
        far = sum(s >= t for s in imp) / len(imp)
        frr = sum(s < t for s in gen) / len(gen)
        if abs(far - frr) < best[0]:
            best = (abs(far - frr), (far + frr) / 2, t)
    return best[1], best[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("db", type=Path)
    ap.add_argument("--protocol", default="P3")
    ap.add_argument("--nbis", type=Path, default=Path("/home/claude/tools/nbis_install/bin"))
    a = ap.parse_args()
    db = load_db(a.db)
    gen, imp = pairs(db, a.protocol)
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    files = {}
    for p in a.db.glob("*.xyt"):  # bozorth3 n'accepte que des entiers
        rows = [l.split() for l in p.read_text().splitlines() if l.strip()]
        (tmp / p.name).write_text("".join(f"{round(float(x))} {round(float(y))} {round(float(t))}\n" for x, y, t, *_ in rows))
        files[p.stem] = tmp / p.name

    def score(e, q, j):
        out = subprocess.run([str(a.nbis / "bozorth3"), str(files[f"{e}_1"]), str(files[f"{q}_{j}"])],
                             capture_output=True, text=True, check=True).stdout.split()
        return int(out[0])

    g = [score(*p) for p in gen]
    i = [score(*p) for p in imp]
    e, t = eer(g, i)
    print(f"{a.db.name} {a.protocol} : EER bozorth3 = {100 * e:.1f} % (seuil {t})")


if __name__ == "__main__":
    main()
