"""Extrait les minuties de toutes les images .tif d'un dossier FVC vers des fichiers .xyt."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hvc.extract import extract  # noqa: E402
from hvc.minutiae import save_xyt  # noqa: E402

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
dst.mkdir(parents=True, exist_ok=True)
n = []
for img in sorted(src.glob("*.tif")):
    m = extract(img)
    save_xyt(dst / (img.stem + ".xyt"), m)
    n.append(len(m))
print(f"{src.name} : {len(n)} images, {min(n)}–{max(n)} minuties (moyenne {sum(n) / len(n):.0f})")
