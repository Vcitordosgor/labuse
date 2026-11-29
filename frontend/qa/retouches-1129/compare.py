"""RETOUCHES-1129 — assemble chaque paire avant/après en une image côte à côte (<nom>__compare.png).
Usage : ~/Desktop/labuse/.venv/bin/python frontend/qa/retouches-1129/compare.py [nom…]"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[3] / "captures" / "retouches-1129"


def compare(nom: str) -> None:
    a, b = OUT / f"{nom}__avant.png", OUT / f"{nom}__apres.png"
    if not (a.exists() and b.exists()):
        return
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    h = max(ia.height, ib.height) + 60
    c = Image.new("RGB", (ia.width + ib.width + 30, h), (24, 24, 24))
    d = ImageDraw.Draw(c)
    d.text((10, 15), "AVANT", fill=(230, 230, 230))
    d.text((ia.width + 40, 15), "APRES", fill=(74, 222, 128))
    c.paste(ia, (0, 60))
    c.paste(ib, (ia.width + 30, 60))
    c.save(OUT / f"{nom}__compare.png")
    print("  compare", nom)


noms = sys.argv[1:] or sorted({p.name.split("__")[0] for p in OUT.glob("*__avant.png")})
for n in noms:
    compare(n)
