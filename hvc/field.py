"""Arithmétique dans le corps fini GF(p), p = 2^61 − 1 (premier de Mersenne)."""
from __future__ import annotations

from typing import List, Sequence, Tuple

P = (1 << 61) - 1


def inv(a: int) -> int:
    return pow(a % P, P - 2, P)


def poly_eval(coeffs: Sequence[int], x: int) -> int:
    """Évalue F(x) = c0 + c1·x + … + ck·x^k par la méthode de Horner."""
    acc = 0
    for c in reversed(coeffs):
        acc = (acc * x + c) % P
    return acc


def interpolate(points: Sequence[Tuple[int, int]]) -> List[int]:
    """Interpolation de Lagrange : renvoie les k + 1 coefficients du polynôme
    de degré ≤ k passant par les k + 1 points donnés (abscisses distinctes)."""
    n = len(points)
    coeffs = [0] * n
    xs = [x for x, _ in points]
    if len(set(xs)) != n:
        raise ValueError("Abscisses non distinctes.")
    for j, (xj, yj) in enumerate(points):
        # Base de Lagrange L_j(x) = Π_{m≠j} (x − x_m) / (x_j − x_m)
        basis = [1]
        denom = 1
        for m, xm in enumerate(xs):
            if m == j:
                continue
            basis = [((basis[i - 1] if i > 0 else 0) - xm * (basis[i] if i < len(basis) else 0)) % P
                     for i in range(len(basis) + 1)]
            denom = denom * (xj - xm) % P
        scale = yj * inv(denom) % P
        for i in range(n):
            coeffs[i] = (coeffs[i] + basis[i] * scale) % P
    return coeffs
