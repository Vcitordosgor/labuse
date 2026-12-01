"""ETUDE-REPRISE-6 — le MAXIMUM ne rend jamais moins qu'un programme accepté sur le même terrain (mêmes
hypothèses). Requêtes du banc (parcelles + programme saisi / composition du maximum) ; aucun chiffre d'architecte.
Mesuré sur AW 8 : programme 18, maximum 17 — la règle de retrait (stationnement qui plafonne) enlevait un T2 (1 place
libérée) au lieu d'un T3 (1,5), selon un surplus de composition au millième."""
from __future__ import annotations

import os

import pytest

CAS = [
 [
  "T01",
  {
   "idus": [
    "97404000AW0099",
    "97404000AW0451",
    "97404000AW0624",
    "97404000AW0625"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T2",
      "nombre": 23,
      "surface_m2": 56
     },
     {
      "type": "T3",
      "nombre": 6,
      "surface_m2": 70
     }
    ]
   }
  },
  {
   "idus": [
    "97404000AW0099",
    "97404000AW0451",
    "97404000AW0624",
    "97404000AW0625"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 0,
     "T2": 79,
     "T3": 21,
     "T4": 0
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T02",
  {
   "idus": [
    "97409000AX0255",
    "97409000AX0256"
   ],
   "type_projet": "social",
   "stationnement": "aerien",
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T2",
      "nombre": 17,
      "surface_m2": 56
     },
     {
      "type": "T3",
      "nombre": 22,
      "surface_m2": 70
     },
     {
      "type": "T4",
      "nombre": 9,
      "surface_m2": 80
     }
    ]
   }
  },
  {
   "idus": [
    "97409000AX0255",
    "97409000AX0256"
   ],
   "type_projet": "social",
   "stationnement": "aerien",
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 0,
     "T2": 35,
     "T3": 46,
     "T4": 19
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T03",
  {
   "idus": [
    "97411000DL0247",
    "97411000DL0248"
   ],
   "type_projet": "senior",
   "stationnement": "aerien",
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T2",
      "nombre": 22,
      "surface_m2": 56
     }
    ]
   }
  },
  {
   "idus": [
    "97411000DL0247",
    "97411000DL0248"
   ],
   "type_projet": "senior",
   "stationnement": "aerien",
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 0,
     "T2": 100,
     "T3": 0,
     "T4": 0
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T04a",
  {
   "idus": [
    "97413000AC0261"
   ],
   "type_projet": "lotissement",
   "stationnement": "aerien",
   "hypotheses": {
    "lot_cible_m2": 450
   }
  },
  {
   "idus": [
    "97413000AC0261"
   ],
   "type_projet": "lotissement",
   "stationnement": "aerien",
   "hypotheses": {
    "lot_cible_m2": 300
   }
  }
 ],
 [
  "T04b",
  {
   "idus": [
    "97413000AC0264"
   ],
   "type_projet": "lotissement",
   "stationnement": "aerien",
   "hypotheses": {
    "lot_cible_m2": 450
   }
  },
  {
   "idus": [
    "97413000AC0264"
   ],
   "type_projet": "lotissement",
   "stationnement": "aerien",
   "hypotheses": {
    "lot_cible_m2": 300
   }
  }
 ],
 [
  "T05",
  {
   "idus": [
    "97411000DH0232"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T2",
      "nombre": 24,
      "surface_m2": 56
     },
     {
      "type": "T3",
      "nombre": 8,
      "surface_m2": 70
     }
    ]
   }
  },
  {
   "idus": [
    "97411000DH0232"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 0,
     "T2": 75,
     "T3": 25,
     "T4": 0
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T06",
  {
   "idus": [
    "97404000AW0008"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T2",
      "nombre": 12,
      "surface_m2": 56
     },
     {
      "type": "T3",
      "nombre": 4,
      "surface_m2": 70
     },
     {
      "type": "T4",
      "nombre": 3,
      "surface_m2": 80
     }
    ]
   }
  },
  {
   "idus": [
    "97404000AW0008"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 0,
     "T2": 63,
     "T3": 21,
     "T4": 16
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T07",
  {
   "idus": [
    "97414000HB0208"
   ],
   "type_projet": "social",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T1",
      "nombre": 3,
      "surface_m2": 30
     },
     {
      "type": "T2",
      "nombre": 5,
      "surface_m2": 56
     },
     {
      "type": "T3",
      "nombre": 6,
      "surface_m2": 70
     },
     {
      "type": "T4",
      "nombre": 7,
      "surface_m2": 80
     }
    ]
   }
  },
  {
   "idus": [
    "97414000HB0208"
   ],
   "type_projet": "social",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 14,
     "T2": 24,
     "T3": 29,
     "T4": 33
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T08",
  {
   "idus": [
    "97415000CT2825"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T2",
      "nombre": 15,
      "surface_m2": 56
     },
     {
      "type": "T3",
      "nombre": 8,
      "surface_m2": 70
     },
     {
      "type": "T4",
      "nombre": 3,
      "surface_m2": 80
     }
    ]
   }
  },
  {
   "idus": [
    "97415000CT2825"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 0,
     "T2": 58,
     "T3": 31,
     "T4": 11
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T09",
  {
   "idus": [
    "97415000CT2970"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T2",
      "nombre": 8,
      "surface_m2": 56
     },
     {
      "type": "T3",
      "nombre": 14,
      "surface_m2": 70
     },
     {
      "type": "T4",
      "nombre": 6,
      "surface_m2": 80
     }
    ]
   }
  },
  {
   "idus": [
    "97415000CT2970"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 0,
     "T2": 29,
     "T3": 50,
     "T4": 21
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T10",
  {
   "idus": [
    "97415000CT2969"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T2",
      "nombre": 4,
      "surface_m2": 56
     },
     {
      "type": "T3",
      "nombre": 12,
      "surface_m2": 70
     },
     {
      "type": "T4",
      "nombre": 4,
      "surface_m2": 80
     }
    ]
   }
  },
  {
   "idus": [
    "97415000CT2969"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 0,
     "T2": 20,
     "T3": 60,
     "T4": 20
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T11",
  {
   "idus": [
    "97411000BH0626"
   ],
   "type_projet": "etudiante",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T1",
      "nombre": 67,
      "surface_m2": 30
     }
    ]
   }
  },
  {
   "idus": [
    "97411000BH0626"
   ],
   "type_projet": "etudiante",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 100,
     "T2": 0,
     "T3": 0,
     "T4": 0
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T11b",
  {
   "idus": [
    "97415000BV0220"
   ],
   "type_projet": "etudiante",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T1",
      "nombre": 67,
      "surface_m2": 30
     }
    ]
   }
  },
  {
   "idus": [
    "97415000BV0220"
   ],
   "type_projet": "etudiante",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 100,
     "T2": 0,
     "T3": 0,
     "T4": 0
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T12",
  {
   "idus": [
    "97413000AV2048"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "saisi",
    "lignes": [
     {
      "type": "T2",
      "nombre": 23,
      "surface_m2": 56
     },
     {
      "type": "T3",
      "nombre": 34,
      "surface_m2": 70
     },
     {
      "type": "T4",
      "nombre": 6,
      "surface_m2": 80
     }
    ]
   }
  },
  {
   "idus": [
    "97413000AV2048"
   ],
   "type_projet": "collectif",
   "stationnement": "sous_sol",
   "niveaux_sous_sol": 1,
   "programme": {
    "mode": "maximum",
    "parts": {
     "T1": 0,
     "T2": 37,
     "T3": 54,
     "T4": 9
    },
    "fixes": {
     "T1": 0,
     "T2": 0,
     "T3": 0,
     "T4": 0
    }
   }
  }
 ],
 [
  "T13",
  {
   "idus": [
    "97415000EP0865"
   ],
   "type_projet": "lotissement",
   "stationnement": "aerien",
   "hypotheses": {
    "lot_cible_m2": 400
   }
  },
  {
   "idus": [
    "97415000EP0865"
   ],
   "type_projet": "lotissement",
   "stationnement": "aerien",
   "hypotheses": {
    "lot_cible_m2": 300
   }
  }
 ]
]


def _session():
    url = os.environ.get("LABUSE_APP_DATABASE_URL") or os.environ.get("LABUSE_DATABASE_URL")
    if not url:
        pytest.skip("base applicative absente")
    from sqlalchemy.orm import sessionmaker
    from labuse.db import make_engine
    return sessionmaker(bind=make_engine(url=url), future=True)()


def _logements(p, mode):
    if p.get("hors_perimetre") or p.get("lotissement") or p.get("aucune_implantation"):
        return None
    if mode == "maximum":
        return (p.get("capacite_maximale") or {}).get("logements")
    dep = p.get("depassement")
    if dep:
        return dep.get("total_tiennent")
    vp = next((v for v in p.get("variantes") or [] if v.get("role") == "votre_programme" and not v.get("absente")), None)
    return ((vp or {}).get("resume") or {}).get("logements")


@pytest.mark.reel
@pytest.mark.parametrize("cle,prog,maxi", CAS, ids=[c[0] for c in CAS])
def test_maximum_jamais_sous_le_programme(cle, prog, maxi):
    from labuse.implantation.service import etudier_payload
    s = _session()
    try:
        n_prog = _logements(etudier_payload(s, dict(prog)), "programme")
        n_max = _logements(etudier_payload(s, dict(maxi)), "maximum")
    finally:
        s.rollback(); s.close()
    if n_prog is None or n_max is None:
        pytest.skip("lotissement, refus ou aucune implantation : pas de maximum de collectif")
    assert n_max >= n_prog, f"{cle} : maximum {n_max} < programme {n_prog}"


def test_retrait_libere_d_abord_le_plus_de_places():
    """Pur : à surplus de composition quasi égal, le retrait enlève le type qui libère le plus de places."""
    from types import SimpleNamespace
    from shapely.geometry import LineString, box
    from labuse.implantation.capacite import _places_imposees
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import Frame, scene_depuis
    from labuse.implantation.moteur import _construire, retirer_pour_stationnement
    from labuse.implantation.regles import charger as charger_regles
    conv = charger()
    regles = charger_regles("97404", "UA")                 # T2 = 1 place, T3/T4 = 1,5
    t = SimpleNamespace(assiette=box(0, 0, 60, 40), zone_implantation=box(4, 4, 56, 36), zone_morceaux=(),
                        voie_edges=[LineString([(0, 0), (60, 0)])], ppr_rouge=None)
    sc = scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))
    rep = ["T2"] * 63 + ["T3"] * 21 + ["T4"] * 16
    _construire("barre", sc, conv, niveaux=2, fraction=1.0, repartition=rep)
    imp, det, _e = _places_imposees(sc, conv, regles, "collectif")
    n0 = len(sc.of("module"))
    retires = retirer_pour_stationnement(sc, conv, regles, "collectif", imp - 3, rep)
    # 3 places à libérer : deux modules à 1,5 place suffisent ; jamais trois retraits dont un T2
    assert retires == 2, (retires, n0)


def test_note_de_hauteur_echappee_une_seule_fois():
    """ETUDE-REPRISE-7 — relu au PDF d'AW 8 : « les hauteurs à l&#x27;égout ». La note de hauteur passait deux fois
    par `esc` (dans la liste puis au rendu du tableau). Une fois suffit : l'apostrophe sort telle quelle."""
    import html as _h
    from labuse.exports.etude_faisabilite import _p8_hypotheses
    payload = {"hypotheses": {"surfaces": {}, "place_m": [], "hauteur_etage_m": 2.8, "toiture_libelle": "en pente",
                              "hauteur_note": "les hauteurs à l'égout, au faîtage et du prospect"},
               "entrees": {"stationnement": "aerien"}, "moteur": {"etiquette": "Estimé"}, "regles": {"zone": "UA"}}
    brut = _p8_hypotheses(payload, {"stationnement": {"mode": "aerien"}}, "EF-1")
    assert "&amp;#x27;" not in brut and "&amp;" not in brut.split("hauteurs à l")[1][:20]
    assert "hauteurs à l'égout" in _h.unescape(brut)


def test_coefficient_imprime_sans_arrondi_trompeur():
    """ETUDE-REPRISE-7 — relu au PDF d'AW 8 : « Plancher → habitable 0,9 » pour 0,8696. Le PDF dit 0,87 et d'où il
    vient (1 / 1,15, coefficient du Bilan)."""
    import html as _h
    from labuse.exports.etude_faisabilite import _p8_hypotheses
    payload = {"hypotheses": {"surfaces": {}, "place_m": [], "hauteur_etage_m": 2.8, "coef_plancher_habitable": 1 / 1.15,
                              "coef_plancher_habitable_arrondi": 0.87, "coef_plancher_bilan": 1.15},
               "entrees": {"stationnement": "aerien"}, "moteur": {"etiquette": "Estimé"}, "regles": {"zone": "UA"}}
    html = _h.unescape(_p8_hypotheses(payload, {"stationnement": {"mode": "aerien"}}, "EF-1"))
    assert "0,87" in html and "1 / 1,15" in html and "habitable (module de logement)</td><td>0,9<" not in html
