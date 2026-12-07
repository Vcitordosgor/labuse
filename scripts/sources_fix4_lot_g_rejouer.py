"""SOURCES-FIX-4 lot G — rejoue les preuves de SOURCES-AUDIT-4 (pack_local.sql, lecture seule) et compare
aux chiffres « local » de DEFAUTS.csv (doublons stricts, commune ≠ géométrie, communes à 0).

  --pack SORTIE.txt       : sortie brute de `psql -X -A -t -F'|' -f pack_local.sql` (déjà exécutée)
  --defauts DEFAUTS.csv   : registre des 155 défauts
  --sortie COMPARAISON.csv"""
from __future__ import annotations

import argparse
import csv
import re

RE_DUP = re.compile(r"^(?:kind=)?([\w]+) : (\d+) ligne\(s\) strictement identique\(s\) en local")
RE_INC = re.compile(r"^(?:kind=)?([\w]+) : (\d+) \(local\) / [^ ]+ \(prod\) ligne\(s\) dont la colonne commune")
RE_ZERO = re.compile(r"^couverture : `(?:kind:)?([\w:]+)` : (\d+) commune\(s\) à 0")


def lire_pack(chemin):
    dup, inc, com = {}, {}, {}
    for ligne in open(chemin, encoding="utf-8"):
        p = ligne.rstrip("\n").split("|")
        if len(p) < 3:
            continue
        tag, obj = p[0], p[1]
        if tag in ("DUP", "KDUP") and p[-1].isdigit():
            dup[obj] = int(p[-1])
        elif tag in ("INCOH", "KINCOH") and p[-1].isdigit():
            inc[obj] = int(p[-1])
        elif tag in ("COM", "KCOM") and len(p) >= 5 and p[-1].isdigit():
            com.setdefault(obj, set()).add(p[-2])
    return dup, inc, com


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--defauts", required=True)
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args()
    dup, inc, com = lire_pack(a.pack)
    lignes = []
    for d in csv.DictReader(open(a.defauts, encoding="utf-8"), delimiter=";"):
        t = d["defaut"].strip('"')
        for rx, mesure, base in ((RE_DUP, "doublons stricts", dup), (RE_INC, "commune ≠ géométrie", inc)):
            m = rx.match(t)
            if m:
                obj, avant = m.group(1), int(m.group(2))
                apres = base.get(obj)
                lignes.append({"n": d["n"], "objet": obj, "mesure": mesure, "avant_audit": avant,
                               "apres_fix": "" if apres is None else apres, "statut_registre": d["statut"]})
        m = RE_ZERO.match(t)
        if m:
            lignes.append({"n": d["n"], "objet": m.group(1), "mesure": "communes à 0", "avant_audit": int(m.group(2)),
                           "apres_fix": "voir lot-d (ZÉRO PROUVÉ)", "statut_registre": d["statut"]})
    with open(a.sortie, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]), delimiter=";", lineterminator="\n")
        w.writeheader()
        w.writerows(lignes)
    chiffres = [x for x in lignes if isinstance(x["apres_fix"], int)]
    print(f"{len(lignes)} mesures rejouées ; avec chiffre : {len(chiffres)} ; "
          f"avant {sum(x['avant_audit'] for x in chiffres)} → après {sum(x['apres_fix'] for x in chiffres)}")
    for x in chiffres:
        if x["apres_fix"]:
            print("  reste", x["n"], x["objet"], x["mesure"], x["avant_audit"], "→", x["apres_fix"])


if __name__ == "__main__":
    main()
