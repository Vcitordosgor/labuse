"""COCORICO-4 temps 1 — planche de contrôle pour Vic.

80 vignettes ortho (IGN WMS, même fond que l'app) avec le CONTOUR de la parcelle :
  · 40 marquées règle A · 20 marquées règle B · 20 NON marquées « juste sous les seuils »
    (bâti < 10 %, sol imperméabilisé 46–50 % → ratent de peu la règle A).
Sous chaque vignette : IDU, commune, propriétaire, règle, longueur d'axe / imperm / bâti / forme.

Les vignettes sont de VRAIES images (WMS GetMap), vérifiées non noires (luminance moyenne PIL),
intégrées en base64 → planche.html autonome. Lancer :
  PYTHONPATH=src ~/Desktop/labuse-main/.venv/bin/python reports/COCORICO-4/planche_gen.py
"""
from __future__ import annotations

import base64
import io
import math
import sys

import requests
from PIL import Image
from sqlalchemy import text

from labuse.db import session_scope

WMS = ("https://data.geopf.fr/wms-r/wms?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap"
       "&LAYERS=ORTHOIMAGERY.ORTHOPHOTOS&STYLES=&CRS=EPSG:4326&FORMAT=image/jpeg"
       "&WIDTH={w}&HEIGHT={h}&BBOX={bbox}")
W = H = 300
OUT = "reports/COCORICO-4/planche.html"

# Mesures d'une parcelle (mêmes définitions que voirie_compute, calculées à la volée pour les
# non-marquées comme pour recouper les marquées).
MESURES_SQL = text("""
WITH cos AS (
  SELECT SUM(m2) tot,
         SUM(m2) FILTER (WHERE classe='Bâtiment') bati,
         SUM(m2) FILTER (WHERE classe IN ('Zone imperméable','Piscine','Serre')) imp
  FROM parcel_cosia_couverture WHERE idu=:idu)
SELECT
  round((100.0*COALESCE(cos.imp,0)/GREATEST(COALESCE(p.contenance_m2,ST_Area(p.geom_2975)),cos.tot))::numeric,1) imperm,
  round((100.0*COALESCE(cos.bati,0)/GREATEST(COALESCE(p.contenance_m2,ST_Area(p.geom_2975)),cos.tot))::numeric,1) bati,
  round((ST_Perimeter(p.geom_2975)*ST_Perimeter(p.geom_2975)/NULLIF(ST_Area(p.geom_2975),0))::numeric,1) forme,
  round(COALESCE((SELECT SUM(ST_Length(ST_Intersection(v.geom_2975,p.geom_2975)))
     FROM spatial_layers v WHERE v.kind='voirie' AND v.subtype<>ALL(ARRAY['Sentier','Escalier'])
       AND ST_Intersects(v.geom_2975,p.geom_2975)),0)::numeric,1) axis,
  p.commune,
  ST_XMin(g4) xmin, ST_YMin(g4) ymin, ST_XMax(g4) xmax, ST_YMax(g4) ymax,
  ST_AsGeoJSON(g4,6) contour
FROM parcels p, cos, LATERAL (SELECT ST_Transform(p.geom,4326) g4) e
WHERE p.idu=:idu
""")

OWNER_SQL = text("SELECT groupe_label, denomination FROM parcelle_personne_morale WHERE idu=:idu")


def select_idus(s) -> list[tuple[str, str]]:
    a = [r[0] for r in s.execute(text(
        "SELECT idu FROM parcel_voirie WHERE regle='A' ORDER BY md5(idu) LIMIT 40")).all()]
    b = [r[0] for r in s.execute(text(
        "SELECT idu FROM parcel_voirie WHERE regle='B' ORDER BY md5(idu) LIMIT 20")).all()]
    near = [r[0] for r in s.execute(text("""
      WITH cos AS (SELECT idu, SUM(m2) tot, SUM(m2) FILTER (WHERE classe='Bâtiment') bati,
                          SUM(m2) FILTER (WHERE classe IN ('Zone imperméable','Piscine','Serre')) imp
                   FROM parcel_cosia_couverture GROUP BY idu)
      SELECT p.idu FROM parcels p JOIN cos ON cos.idu=p.idu
      WHERE p.cadastre_disparue_le IS NULL AND cos.tot>0
        AND 100.0*COALESCE(cos.bati,0)/GREATEST(COALESCE(p.contenance_m2,ST_Area(p.geom_2975)),cos.tot) < 10
        AND 100.0*COALESCE(cos.imp,0)/GREATEST(COALESCE(p.contenance_m2,ST_Area(p.geom_2975)),cos.tot)
            BETWEEN 46 AND 50
      ORDER BY md5(p.idu) LIMIT 20""")).all()]
    return ([(i, "A") for i in a] + [(i, "B") for i in b] + [(i, "near") for i in near])


def bbox_and_proj(xmin, ymin, xmax, ymax):
    """Carré en mètres centré sur la parcelle (parcelle ≈ 66 % du cadre), + projeteur lon/lat→pixel."""
    lon0, lat0 = (xmin + xmax) / 2, (ymin + ymax) / 2
    coslat = math.cos(math.radians(lat0))
    wlon_m = (xmax - xmin) * 111320 * coslat
    hlat_m = (ymax - ymin) * 111320
    half_m = max(max(wlon_m, hlat_m) * 0.75, 25.0)
    dlon = half_m / (111320 * coslat)
    dlat = half_m / 111320
    west, east = lon0 - dlon, lon0 + dlon
    south, north = lat0 - dlat, lat0 + dlat
    bbox = f"{south},{west},{north},{east}"  # WMS 1.3.0 EPSG:4326 = lat,lon

    def proj(lon, lat):
        x = (lon - west) / (east - west) * W
        y = (north - lat) / (north - south) * H
        return x, y
    return bbox, proj


def fetch_ortho(bbox: str) -> tuple[str, float]:
    url = WMS.format(w=W, h=H, bbox=bbox)
    last = 0.0
    for _ in range(3):
        try:
            r = requests.get(url, timeout=30)
            if r.status_code == 200 and r.content:
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                last = sum(img.convert("L").getdata()) / (img.width * img.height)
                if last >= 8.0:  # non noir
                    # Ré-encodage léger (JPEG q70) pour que la planche autonome reste < 2 Mio
                    # (politique anti-bloat du dépôt, MENAGE-1). Mêmes parcelles, image équivalente.
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=58, optimize=True)
                    return base64.b64encode(buf.getvalue()).decode(), last
        except Exception as exc:  # noqa: BLE001
            print(f"   fetch retry ({exc})", file=sys.stderr)
    return "", last


def contour_points(contour_geojson: str, proj) -> list[str]:
    import json
    g = json.loads(contour_geojson)
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    rings = []
    for poly in polys:
        for ring in poly:
            pts = " ".join(f"{proj(lon, lat)[0]:.1f},{proj(lon, lat)[1]:.1f}" for lon, lat in ring)
            rings.append(pts)
    return rings


def owner_label(s, idu: str) -> str:
    r = s.execute(OWNER_SQL, {"idu": idu}).mappings().first()
    if not r:
        return "Particulier ou non identifié"
    lbl = (r["groupe_label"] or "").strip()
    den = (r["denomination"] or "").strip()
    return " — ".join(x for x in (lbl, den) if x) or "Personne morale"


REGLE_TXT = {"A": "Règle A — voie", "B": "Règle B — parking / placette", "near": "NON marquée — juste sous le seuil"}
REGLE_CLS = {"A": "a", "B": "b", "near": "near"}


def main() -> None:
    cards, noirs = [], 0
    with session_scope() as s:
        idus = select_idus(s)
        print(f"{len(idus)} parcelles sélectionnées ; récupération des orthos…")
        for n, (idu, kind) in enumerate(idus, 1):
            m = s.execute(MESURES_SQL, {"idu": idu}).mappings().first()
            if not m:
                continue
            bbox, proj = bbox_and_proj(m["xmin"], m["ymin"], m["xmax"], m["ymax"])
            b64, lum = fetch_ortho(bbox)
            if not b64:
                noirs += 1
                print(f"   ⚠ {idu} ortho noire/indispo (lum={lum:.1f})", file=sys.stderr)
            rings = contour_points(m["contour"], proj)
            owner = owner_label(s, idu)
            polys = "".join(
                f'<polygon points="{p}" fill="none" stroke="#39FF14" stroke-width="2.4" '
                f'stroke-linejoin="round"/>' for p in rings)
            img = (f'<img src="data:image/jpeg;base64,{b64}" width="{W}" height="{H}" alt="ortho"/>'
                   if b64 else f'<div class="noimg">ortho indisponible</div>')
            cards.append(f"""
  <figure class="card {REGLE_CLS[kind]}">
    <div class="vign">{img}<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}">{polys}</svg></div>
    <figcaption>
      <div class="idu">{idu}</div>
      <div class="meta">{m['commune']}</div>
      <div class="owner">{owner}</div>
      <div class="regle {REGLE_CLS[kind]}">{REGLE_TXT[kind]}</div>
      <div class="mes">axe <b>{m['axis']} m</b> · imperm <b>{m['imperm']} %</b> · bâti <b>{m['bati']} %</b> · forme <b>{m['forme']}</b></div>
    </figcaption>
  </figure>""")
            if n % 10 == 0:
                print(f"   {n}/{len(idus)}")

    html = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<title>COCORICO-4 — planche de contrôle voiries</title>
<style>
  body{{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:#0b130d;color:#e8f0ea;margin:0;padding:24px}}
  h1{{font-size:20px;margin:0 0 4px}} .sub{{color:#9fb3a6;font-size:13px;margin-bottom:18px;line-height:1.5}}
  .legend span{{display:inline-block;margin-right:16px;font-size:12px}}
  .dot{{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:middle}}
  .dot.a{{background:#39FF14}} .dot.b{{background:#38bdf8}} .dot.near{{background:#f59e0b}}
  .grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:16px;margin-top:18px}}
  .card{{margin:0;background:#121c15;border:1px solid #1e2c22;border-radius:8px;overflow:hidden}}
  .card.a{{border-top:3px solid #39FF14}} .card.b{{border-top:3px solid #38bdf8}} .card.near{{border-top:3px solid #f59e0b}}
  .vign{{position:relative;width:{W}px;height:{H}px;margin:0 auto;background:#000}}
  .vign svg{{position:absolute;inset:0}} .noimg{{display:flex;align-items:center;justify-content:center;height:100%;color:#f87171;font-size:13px}}
  figcaption{{padding:8px 10px 10px}}
  .idu{{font-weight:700;font-size:14px;letter-spacing:.3px}} .meta{{color:#9fb3a6;font-size:12px}}
  .owner{{font-size:12px;margin:2px 0;color:#cfe0d5}}
  .regle{{font-size:12px;font-weight:600;margin:3px 0}} .regle.a{{color:#39FF14}} .regle.b{{color:#38bdf8}} .regle.near{{color:#f59e0b}}
  .mes{{font-size:11px;color:#9fb3a6}} .mes b{{color:#e8f0ea}}
</style></head><body>
<h1>COCORICO-4 — planche de contrôle « voirie ou espace commun »</h1>
<div class="sub">Temps 1 (marquage seul, rien n'est encore servi à l'écran). Contour <b style="color:#39FF14">vert</b> = parcelle.
Fond : ortho IGN (ORTHOIMAGERY.ORTHOPHOTOS, même fond que l'app). {len(cards) - noirs}/{len(cards)} vignettes avec image.</div>
<div class="legend">
  <span><i class="dot a"></i>Règle A — axe voirie &gt; 10 m, bâti &lt; 10 %, imperm &gt; 50 %</span>
  <span><i class="dot b"></i>Règle B — pas d'axe, imperm &gt; 85 %, bâti &lt; 5 %, propriétaire public/bailleur</span>
  <span><i class="dot near"></i>NON marquée — juste sous les seuils</span>
</div>
<div class="grid">{''.join(cards)}</div>
</body></html>"""
    with open(OUT, "w") as f:
        f.write(html)
    print(f"✓ planche écrite : {OUT} ({len(cards)} vignettes, {noirs} sans image)")


if __name__ == "__main__":
    main()
