"""Lecture des minuties et quantification (identique à Maurya et al., 2025, § 4.2)."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Tuple

Minutia = Tuple[float, float, float]  # (x, y, theta en degrés)

BITS = 6                 # bits par composante, comme dans l'article
MAX_VAL = (1 << BITS) - 1


def load_xyt(path: str | Path) -> List[Minutia]:
    """Lit un fichier .xyt (format NBIS mindtct : x y theta [qualité])."""
    out: List[Minutia] = []
    for line in Path(path).read_text().splitlines():
        parts = line.split()
        if len(parts) >= 3:
            out.append((float(parts[0]), float(parts[1]), float(parts[2]) % 360))
    return out


def save_xyt(path: str | Path, minutiae: Iterable[Minutia]) -> None:
    Path(path).write_text("".join(f"{int(x)} {int(y)} {int(t)}\n" for x, y, t in minutiae))


def quantize(minutiae: Iterable[Minutia], f: int) -> set[int]:
    """Quantifie chaque minutie en un entier q de 3 × 6 = 18 bits.

    x' = floor(x / f), y' = floor(y / f), θ' = floor(θ / f), concaténés en binaire.
    Renvoie un ensemble : deux minuties qui tombent dans la même case ne comptent qu'une fois.
    """
    if f <= 0:
        raise ValueError("Le facteur de quantification f doit être positif.")
    out: set[int] = set()
    for x, y, t in minutiae:
        xq, yq, tq = int(x // f), int(y // f), int(t // f)
        if min(xq, yq, tq) < 0 or max(xq, yq, tq) > MAX_VAL:
            raise ValueError(
                f"Valeur quantifiée hors de 6 bits pour f={f} : ({xq}, {yq}, {tq}). "
                "Augmentez f ou normalisez l'image à 500 × 500 pixels."
            )
        out.add((xq << (2 * BITS)) | (yq << BITS) | tq)
    return out


def quantize_expanded(minutiae: Iterable[Minutia], f: int, angle: bool = True) -> set[int]:
    """Quantification côté requête avec tolérance : chaque minutie produit aussi les cases
    voisines (±1 en x et y, et en θ si angle=True, avec bouclage de l'angle).
    Le coffre enrôlé reste inchangé ; seule la requête teste plusieurs cases."""
    n_theta = int(359 // f) + 1
    out: set[int] = set()
    for x, y, t in minutiae:
        xq, yq, tq = int(x // f), int(y // f), int(t // f)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dt in ((-1, 0, 1) if angle else (0,)):
                    a, b, c = xq + dx, yq + dy, (tq + dt) % n_theta
                    if 0 <= a <= MAX_VAL and 0 <= b <= MAX_VAL:
                        out.add((a << (2 * BITS)) | (b << BITS) | c)
    return out
