"""Recentre les minuties de chaque empreinte sur son point singulier (core) : x' = x − xc + 250."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hvc.extract import core_point  # noqa: E402
from hvc.minutiae import load_xyt, save_xyt  # noqa: E402

raw, xyt, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
for f in sorted(xyt.glob("*.xyt")):
    cx, cy = core_point(raw / (f.stem + ".tif"))
    m = [(x - cx + 250, y - cy + 250, t) for x, y, t in load_xyt(f)]
    m = [(x, y, t) for x, y, t in m if 0 <= x < 500 and 0 <= y < 500]
    save_xyt(out / f.name, m)
