"""Transformation HMAC à clé et coffre flou (fuzzy vault) sur GF(p).

Différences avec Maurya et al. (2025) :
  * le mappage P = q·G (G public) est remplacé par t = HMAC-SHA256(K, q) mod p, K secret ;
  * la vérification Pub′ = s′·G est remplacée par la comparaison de H(s′) à H(s).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

from .field import P, interpolate, poly_eval

Point = Tuple[int, int]


def hmac_transform(key: bytes, q: int) -> int:
    """t = HMAC-SHA256(K, q) réduit dans GF(p). Sans K, t est imprévisible."""
    digest = hmac.new(key, q.to_bytes(8, "big"), hashlib.sha256).digest()
    return int.from_bytes(digest[:8], "big") % P


def transform_set(key: bytes, qs: Iterable[int]) -> set[int]:
    return {hmac_transform(key, q) for q in qs}


def secret_digest(coeffs: Sequence[int]) -> str:
    """H(s) = SHA-256 de la concaténation des coefficients (8 octets chacun)."""
    blob = b"".join(c.to_bytes(8, "big") for c in coeffs)
    return hashlib.sha256(blob).hexdigest()


@dataclass
class Vault:
    points: List[Point]            # points réels et paillettes, mélangés
    degree: int                    # k
    params: dict = field(default_factory=dict)


def lock(genuine_x: Iterable[int], degree: int, n_chaff: int = 300,
         max_genuine: Optional[int] = None, rng: Optional[secrets.SystemRandom] = None
         ) -> Tuple[Vault, str]:
    """Verrouille un secret aléatoire avec les valeurs transformées de l'utilisateur.

    Renvoie le coffre V et l'empreinte H(s). Le secret s lui-même n'est pas conservé.
    """
    rng = rng or secrets.SystemRandom()
    xs = sorted(set(genuine_x))
    if max_genuine is not None and len(xs) > max_genuine:
        xs = rng.sample(xs, max_genuine)
    if len(xs) < degree + 1:
        raise ValueError(f"Trop peu de minuties ({len(xs)}) pour un polynôme de degré {degree}.")
    coeffs = [rng.randrange(P) for _ in range(degree + 1)]
    pts: List[Point] = [(x, poly_eval(coeffs, x)) for x in xs]
    used = set(xs)
    while len(pts) < len(xs) + n_chaff:
        cx = rng.randrange(P)
        if cx in used:
            continue
        cy = rng.randrange(P)
        if cy == poly_eval(coeffs, cx):
            continue
        used.add(cx)
        pts.append((cx, cy))
    rng.shuffle(pts)
    return Vault(points=pts, degree=degree), secret_digest(coeffs)


def unlock(vault: Vault, query_x: Iterable[int], h_s: str) -> bool:
    """Tente de déverrouiller le coffre avec les valeurs transformées de la requête.

    Les abscisses sont des valeurs HMAC sur 61 bits : une paillette ne coïncide avec une
    valeur de requête qu'avec une probabilité négligeable (≈ 2^-61). Les candidats sont donc
    des points réels, et k + 1 d'entre eux suffisent à retrouver le polynôme.
    """
    q = set(query_x)
    cand = [pt for pt in vault.points if pt[0] in q]
    k = vault.degree
    if len(cand) < k + 1:
        return False
    # Par prudence (collision improbable), on essaie quelques sous-ensembles disjoints.
    for start in range(0, len(cand) - k, k + 1):
        coeffs = interpolate(cand[start:start + k + 1])
        if hmac.compare_digest(secret_digest(coeffs), h_s):
            return True
    return False


def serialize(v: Vault) -> bytes:
    import json
    return json.dumps({"k": v.degree, "params": v.params,
                       "points": [[x, y] for x, y in v.points]}, separators=(",", ":")).encode()


def deserialize(b: bytes) -> Vault:
    import json
    d = json.loads(b)
    return Vault(points=[(x, y) for x, y in d["points"]], degree=d["k"], params=d.get("params", {}))
