"""Extraction des minuties avec NBIS (cwsq + mindtct) pour un dossier d'images FVC (.tif).

Chaque image est convertie en brut 8 bits, compressée en WSQ avec sa résolution, puis
traitée par mindtct. Les minuties (x, y, θ, qualité) sont ramenées dans un cadre de
500 × 500 pixels, comme le prétraitement de Maurya et al. (2025).

Usage : nbis_extract.py DOSSIER_TIF DOSSIER_XYT --ppi 500 [--nbis /chemin/bin] [--min-quality 0]
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


def run(nbis: Path, img: Path, ppi: int, min_q: int):
    a = np.array(Image.open(img).convert("L"), dtype=np.uint8)
    h, w = a.shape
    # cwsq exige au moins 256 × 256 : on comble à droite et en bas avec du fond blanc ;
    # les minuties de la marge ajoutée sont écartées plus bas.
    H, W = max(h, 256), max(w, 256)
    if (H, W) != (h, w):
        a = np.pad(a, ((0, H - h), (0, W - w)), constant_values=255)
    with tempfile.TemporaryDirectory() as d:
        raw = Path(d) / "img.raw"
        raw.write_bytes(a.tobytes())
        subprocess.run([str(nbis / "cwsq"), "2.25", "wsq", str(raw), "-raw_in", f"{W},{H},8,{ppi}"],
                       check=True, capture_output=True)
        subprocess.run([str(nbis / "mindtct"), str(Path(d) / "img.wsq"), str(Path(d) / "out")],
                       check=True, capture_output=True)
        rows = []
        for line in (Path(d) / "out.xyt").read_text().splitlines():
            x, y, t, q = (int(v) for v in line.split()[:4])
            if q >= min_q and x < w and y < h:
                rows.append((x * 500 / w, y * 500 / h, t % 360, q))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--ppi", type=int, default=500)
    ap.add_argument("--nbis", type=Path, default=Path("/home/claude/tools/nbis_install/bin"))
    ap.add_argument("--min-quality", type=int, default=0)
    a = ap.parse_args()
    a.dst.mkdir(parents=True, exist_ok=True)
    counts = []
    for img in sorted(a.src.glob("*.tif")):
        m = run(a.nbis, img, a.ppi, a.min_quality)
        (a.dst / f"{img.stem}.xyt").write_text("".join(f"{x:.1f} {y:.1f} {t:.0f} {q}\n" for x, y, t, q in m))
        counts.append(len(m))
    print(f"{a.src.name} : {len(counts)} images, {min(counts)}–{max(counts)} minuties "
          f"(moyenne {sum(counts) / len(counts):.0f})")


if __name__ == "__main__":
    main()
