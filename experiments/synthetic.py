"""Génère une base SYNTHÉTIQUE au format FVC (100 doigts × 8 empreintes, fichiers .xyt).

Elle sert uniquement à tester la chaîne de bout en bout avant d'utiliser les vraies bases
FVC2002/FVC2004. Ses taux d'erreur n'ont aucune valeur scientifique.

Modèle : minuties de référence tirées au hasard, puis pour chaque empreinte une petite
translation, un bruit de position et d'angle, la perte de quelques minuties et l'ajout de
fausses minuties. Les empreintes 3 à 6 sont plus déformées, comme dans FVC2002.
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hvc.minutiae import save_xyt  # noqa: E402


def make(out: Path, fingers: int = 100, impressions: int = 8, seed: int = 7) -> None:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    for f in range(1, fingers + 1):
        base = [(rng.uniform(40, 460), rng.uniform(40, 460), rng.uniform(0, 360))
                for _ in range(rng.randint(35, 55))]
        for i in range(1, impressions + 1):
            hard = 3 <= i <= 6
            dx, dy = (rng.gauss(0, 4 if hard else 1.5) for _ in range(2))
            pos_sd, ang_sd, drop = (4.0, 8.0, 0.25) if hard else (2.0, 4.0, 0.12)
            m = [(min(max(x + dx + rng.gauss(0, pos_sd), 0), 499),
                  min(max(y + dy + rng.gauss(0, pos_sd), 0), 499),
                  (t + rng.gauss(0, ang_sd)) % 360)
                 for x, y, t in base if rng.random() > drop]
            m += [(rng.uniform(0, 499), rng.uniform(0, 499), rng.uniform(0, 360))
                  for _ in range(rng.randint(2, 6))]
            save_xyt(out / f"{f}_{i}.xyt", m)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    make(a.out, seed=a.seed)
    print(f"Base synthétique écrite dans {a.out}")
