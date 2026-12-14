"""Contrat du programme commandé. Pourcentages en dixièmes de point."""
from collections import Counter
from dataclasses import dataclass, replace
from math import isfinite

TYPES = ("Studio", "T1", "T2", "T3", "T4", "T5")


def dixiemes(x):
    if type(x) not in (int, float) or not 0 <= x <= 100 or round(x, 1) != x:
        raise ValueError("Part attendue de 0 à 100 %, au dixième de point.")
    return round(x * 10)


def surface(x):
    if type(x) not in (int, float) or not isfinite(x) or not 20 <= x <= 160:
        raise ValueError("Surface visée attendue entre 20 et 160 m².")
    return x


@dataclass
class Commande:
    parts: dict
    surfaces: dict
    villas: int = 0
    maison: str = "T4"
    interieur: bool = False

    @classmethod
    def lire(cls, p):
        brut = p.get("parts")
        if not isinstance(brut, dict) or set(brut) - set(TYPES) or p.get("fixes") or p.get("lignes"):
            raise ValueError("Précisez uniquement les pourcentages du programme commandé.")
        parts = {k: dixiemes(v) for k,v in brut.items()}
        if sum(parts.values()) != 1000:
            raise ValueError("La répartition des appartements doit totaliser 100 %.")
        parts = {k:v for k,v in parts.items() if v}
        if "interieur" in p and type(p["interieur"]) is not bool:
            raise ValueError("Précisez si les surfaces incluent la varangue.")
        villas = dixiemes(p.get("part_villas", 0))
        maison = p.get("type_villa", "T4")
        if maison not in ("T4", "T5") or villas == 1000:
            raise ValueError("Précisez une part de villas T4 ou T5 inférieure à 100 %.")
        s = p.get("surfaces", {})
        if not isinstance(s, dict) or set(s) - set(parts) - ({"Villa"} if villas else set()):
            raise ValueError("Surface sans typologie demandée.")
        return cls(parts, {k:surface(v) for k,v in s.items()}, villas, maison, p.get("interieur") is True)

    def conventions(self, cv):
        from .service import conventions_programme, specs_programme
        types = {k:k for k in self.parts}
        if self.villas:
            types["Villa"] = self.maison
        specs = {}
        for cle, base in types.items():
            ligne = {"type":base, "surface_m2":self.surfaces.get(cle)}
            if self.interieur and cle in self.surfaces:
                ligne["varangue_m2"] = 0
            specs[cle] = next(iter(specs_programme({"lignes":[ligne]}).values()))
        nouveau = conventions_programme(cv, specs, None)
        if not set(specs).issubset(nouveau.modules):
            raise ValueError("Surface manquante pour un type de logement demandé.")
        from .conventions import avec_surcharges
        nouveau = avec_surcharges(nouveau)
        return replace(nouveau, commande=self, rdc_activite=cv.rdc_activite)

    def accepte(self, nombres, *, final=False):
        villas = sum(v for k,v in nombres.items() if k in ("Villa", "Villa duplex"))
        total = sum(nombres.values())
        if final and self.villas and (not villas or abs(villas*1000 - self.villas*total) > 50*total):
            return False
        n = total - villas
        return (n > 0 and sum(nombres.get(t, 0) for t in self.parts) == n
                and all(nombres.get(t, 0) and abs(nombres[t]*1000 - p*n) <= 50*n
                        for t,p in self.parts.items()))

    def quantites(self, disponibles):
        """Plus grand vecteur entier dans les intervalles disponibles sur le dessin."""
        for n in range(sum(disponibles.values()), len(self.parts)-1, -1):
            bas = {t:max(1, ((p-50)*n+999)//1000) for t,p in self.parts.items()}
            haut = {t:min(disponibles.get(t,0), (p+50)*n//1000) for t,p in self.parts.items()}
            if sum(bas.values()) > n or sum(haut.values()) < n or any(bas[t]>haut[t] for t in bas):
                continue
            for _ in range(n-sum(bas.values())):
                t = max((t for t in bas if bas[t]<haut[t]), key=lambda k:self.parts[k]*n-1000*bas[k])
                bas[t] += 1
            return bas
        return None

    def ajuster(self, scene):
        modules = scene.of("module")
        nombres = Counter(o.type_logement for o in modules)
        if self.accepte(nombres):
            return True
        cible = self.quantites(nombres)
        if not cible:
            return False
        # Préserver les logements bas. Pas de changement d'étiquette sur un module existant.
        retrait = set()
        for o in sorted(modules, key=lambda x:x.niveau):
            if cible.get(o.type_logement):
                cible[o.type_logement] -= 1
            else:
                retrait.add(id(o))
        scene.objets = [o for o in scene.objets if id(o) not in retrait]
        return True

    def redistribuer(self, scene, conv):
        """Les noyaux restent superposés. Les cloisons peuvent changer d'un étage à l'autre."""
        from .repartition_etages import redistribuer
        redistribuer(scene, conv, self)

    def conforme(self, cap, scene, cv, *, final=False):
        if not self.accepte(cap.par_type, final=final):
            return False
        for o in scene.of("module"):
            t = o.type_logement
            cible = self.surfaces.get("Villa" if t == "Villa duplex" else t)
            if cible is not None and abs(cv.shab_module_m2(t, o.geom_local.area) - cible*cv.modules[t].part) > .01:
                return False
        return True

    def bilan(self, nombres, surfaces):
        """Mesures du plan destinées à l'écran et au dossier, sans arrondir pour décider."""
        total = sum(nombres.values())
        villas = nombres.get("Villa", 0) + nombres.get("Villa duplex", 0)
        lignes = []
        for t, p in self.parts.items():
            n = nombres.get(t, 0)
            lignes.append(self._ligne(t, p, n, total-villas, surfaces.get(t)))
        if self.villas:
            surface_totale = sum(surfaces.get(t,0) for t in ("Villa", "Villa duplex"))
            lignes.append(self._ligne("Villa", self.villas, villas, total, surface_totale))
        return lignes

    def _ligne(self, t, p, n, base, surface_totale):
        return dict(type_logement=("Villa "+self.maison if t=="Villa" else t),
                    logements=n, base=base, vise_pct=p/10,
                    obtenu_pct=round(100*n/base, 2) if base else None,
                    vise_m2=self.surfaces.get(t),
                    moyenne_m2=round(surface_totale/n, 2) if n and surface_totale is not None else None)


def conserver_sol_couvert(scene, initial):
    """Résidu du RDC effectivement libéré, sous l'emprise conservée. Jamais de pleine terre."""
    from shapely.ops import unary_union
    from .geometrie import Objet
    actuel = [o.geom_local for o in scene.of("module") if o.niveau == 0]
    if not initial or scene.parking_rdc or actuel == initial:
        return
    avant = unary_union(initial)
    apres = unary_union(actuel)
    residu = avant.difference(apres)
    for batiment in scene.of("batiment_emprise"):
        portion = residu.intersection(batiment.geom_local)
        for g in getattr(portion, "geoms", [portion]):
            if g.geom_type == "Polygon" and g.area > 1e-6:
                scene.ajouter(Objet("sol_couvert", g, niveau=0, ref=batiment.ref))
        residu = residu.difference(batiment.geom_local)
