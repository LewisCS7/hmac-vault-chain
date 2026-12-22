"""Extraction de minuties, sans logiciel externe.

Méthode classique : normalisation, segmentation par variance locale, champ d'orientation par
gradients, amélioration par banc de filtres de Gabor, binarisation, squelettisation, puis
nombre de croisements (1 = terminaison, 3 = bifurcation). Les minuties trop proches du bord
de l'empreinte ou trop proches entre elles sont supprimées.

Elle remplace NBIS mindtct quand celui-ci n'est pas disponible. Les coordonnées sont ramenées
dans un cadre de 500 × 500 pixels, comme le prétraitement de Maurya et al. (2025).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np
from scipy import ndimage
from skimage.morphology import skeletonize

N_ANGLES = 16
WAVELENGTH = 9.0          # période des crêtes à 500 dpi (pixels)


def _orientation(img: np.ndarray, sigma: float = 7.0) -> np.ndarray:
    gx = cv2.Sobel(img, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(img, cv2.CV_32F, 0, 1, ksize=3)
    gxx = cv2.GaussianBlur(gx * gx, (0, 0), sigma)
    gyy = cv2.GaussianBlur(gy * gy, (0, 0), sigma)
    gxy = cv2.GaussianBlur(gx * gy, (0, 0), sigma)
    # Orientation du gradient, puis + 90° pour la direction des crêtes, dans [0, π)
    theta = 0.5 * np.arctan2(2 * gxy, gxx - gyy) + np.pi / 2
    # Lissage en angle doublé
    c = cv2.GaussianBlur(np.cos(2 * theta), (0, 0), 3)
    s = cv2.GaussianBlur(np.sin(2 * theta), (0, 0), 3)
    return (0.5 * np.arctan2(s, c)) % np.pi


def _mask(img: np.ndarray, block: int = 16, thr: float = 0.12) -> np.ndarray:
    h, w = img.shape
    m = np.zeros((h, w), np.uint8)
    for i in range(0, h, block):
        for j in range(0, w, block):
            if img[i:i + block, j:j + block].std() > thr:
                m[i:i + block, j:j + block] = 1
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (block * 2 + 1, block * 2 + 1))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k)
    lab, n = ndimage.label(m)
    if n > 1:  # on garde la plus grande composante
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        m = (lab == (1 + int(np.argmax(sizes)))).astype(np.uint8)
    return m


def _enhance(img: np.ndarray, theta: np.ndarray) -> np.ndarray:
    # Crêtes claires : on inverse l'image normalisée (les crêtes sont sombres sur FVC)
    src = -img
    responses = []
    for a in range(N_ANGLES):
        ang = a * np.pi / N_ANGLES
        # getGaborKernel : theta = orientation de la normale aux bandes
        k = cv2.getGaborKernel((21, 21), 4.0, ang + np.pi / 2, WAVELENGTH, 1.0, 0, ktype=cv2.CV_32F)
        k -= k.mean()
        responses.append(cv2.filter2D(src, cv2.CV_32F, k))
    responses = np.stack(responses)
    idx = np.round(theta / np.pi * N_ANGLES).astype(int) % N_ANGLES
    return np.take_along_axis(responses, idx[None], 0)[0]


def _trace_angle(skel: np.ndarray, y: int, x: int, steps: int = 10) -> float | None:
    """Suit la crête depuis une terminaison et renvoie la direction de la minutie (degrés)."""
    h, w = skel.shape
    prev, cur = None, (y, x)
    for _ in range(steps):
        nxt = None
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == dx == 0:
                    continue
                p = (cur[0] + dy, cur[1] + dx)
                if 0 <= p[0] < h and 0 <= p[1] < w and skel[p] and p != prev and p != (y, x):
                    nxt = p
                    break
            if nxt:
                break
        if nxt is None:
            break
        prev, cur = cur, nxt
    if cur == (y, x):
        return None
    # Direction de la crête vers la terminaison (sortante)
    return math.degrees(math.atan2(-(y - cur[0]), x - cur[1])) % 360


def extract(path: str | Path, frame: int = 500, border: int = 12, min_dist: int = 8
            ) -> List[Tuple[float, float, float]]:
    raw = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if raw is None:
        raise FileNotFoundError(path)
    img = raw.astype(np.float32)
    img = (img - img.mean()) / (img.std() + 1e-6)
    mask = _mask(img)
    theta = _orientation(img)
    enh = _enhance(img, theta)
    ridges = (enh > 0) & (mask > 0)
    ridges = ndimage.binary_opening(ridges, iterations=1)
    skel = skeletonize(ridges).astype(np.uint8)

    # Nombre de croisements
    p = np.pad(skel, 1)
    nb = [p[0:-2, 1:-1], p[0:-2, 2:], p[1:-1, 2:], p[2:, 2:], p[2:, 1:-1], p[2:, 0:-2], p[1:-1, 0:-2], p[0:-2, 0:-2]]
    cn = sum(np.abs(nb[i].astype(int) - nb[(i + 1) % 8].astype(int)) for i in range(8)) // 2
    dist = ndimage.distance_transform_edt(mask)

    cand = []
    ys, xs = np.nonzero(skel)
    for y, x in zip(ys, xs):
        c = cn[y, x]
        if c not in (1, 3) or dist[y, x] < border:
            continue
        if c == 1:
            a = _trace_angle(skel, y, x)
            if a is None:
                continue
        else:  # bifurcation : orientation de la crête, dans [0, 180)
            a = math.degrees(theta[y, x]) % 180
        cand.append((x, y, a, c))

    # Suppression des paires trop proches (artefacts : petits ponts, crêtes cassées)
    keep = [True] * len(cand)
    for i in range(len(cand)):
        for j in range(i + 1, len(cand)):
            if keep[i] and keep[j] and math.hypot(cand[i][0] - cand[j][0], cand[i][1] - cand[j][1]) < min_dist:
                keep[i] = keep[j] = False
    h, w = raw.shape
    sx, sy = frame / w, frame / h
    return [(x * sx, y * sy, a) for (x, y, a, _), k in zip(cand, keep) if k]


def core_point(path: str | Path, frame: int = 500):
    """Point singulier (core) par l'indice de Poincaré sur le champ d'orientation lissé.

    Renvoie (x, y) dans le cadre 500 × 500, ou le centre de l'empreinte si aucun core n'est
    trouvé. Sert à recentrer les minuties avant la quantification.
    """
    raw = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    img = raw.astype(np.float32)
    img = (img - img.mean()) / (img.std() + 1e-6)
    mask = _mask(img)
    theta = _orientation(img, sigma=9.0)
    b = 8
    h, w = theta.shape
    ys, xs = np.arange(b, h - b, b), np.arange(b, w - b, b)
    th = theta[np.ix_(ys, xs)]
    mk = mask[np.ix_(ys, xs)]
    dist = ndimage.distance_transform_edt(mask)[np.ix_(ys, xs)]
    best = None
    ring = [(-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1)]
    for i in range(1, th.shape[0] - 1):
        for j in range(1, th.shape[1] - 1):
            if not mk[i, j] or dist[i, j] < 24:
                continue
            s = 0.0
            for k in range(8):
                a1 = th[i + ring[k][0], j + ring[k][1]]
                a2 = th[i + ring[(k + 1) % 8][0], j + ring[(k + 1) % 8][1]]
                d = a2 - a1
                if d > np.pi / 2:
                    d -= np.pi
                elif d < -np.pi / 2:
                    d += np.pi
                s += d
            idx = s / np.pi
            if abs(idx - 1) < 0.3:  # core (indice +1/2 en demi-tours → somme ≈ π)
                cand = (dist[i, j], xs[j], ys[i])
                if best is None or cand[0] > best[0]:
                    best = cand
    if best is None:
        cy, cx = ndimage.center_of_mass(mask)
    else:
        _, cx, cy = best
    return cx * frame / w, cy * frame / h
