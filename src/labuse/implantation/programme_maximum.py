"""Composition du programme pour une recherche du plus grand nombre de logements."""
from collections import Counter
from dataclasses import dataclass
from .commande import Commande


# ETUDE-PRO-1 (phase 2) — types acceptés dans une répartition en pourcentages : le Studio (type distinct du T1,
# surface par défaut au catalogue `modules_optionnels`, question ouverte D0 dans DECISIONS.md) et T1 à T4.
TYPES_REPARTITION = ("Studio", "T1", "T2", "T3", "T4")


def repartir_total(parts: dict[str, int], total: int) -> dict[str, int]:
    """ETUDE-PRO-1 (phase 2a) — pourcentages (somme 100) → nombres ENTIERS dont la somme vaut exactement `total`,
    au plus fort reste (départage : plus grande part, puis le type le plus grand, T4 avant T2). Déterministe."""
    return ProgrammeMaximum(fixes={}, parts={t: n for t, n in parts.items() if n}).cible(int(total))


@dataclass
class ProgrammeMaximum:
    fixes: dict[str, int]
    parts: dict[str, int]
    commande: Commande | None = None

    @classmethod
    def lire(cls, programme):
        if programme.get("commande") is True:
            c = Commande.lire(programme)
            return cls({}, c.parts, c)
        def lire_table(champ, borne):
            valeurs = programme.get(champ, {})
            if not isinstance(valeurs, dict) or any(
                t not in TYPES_REPARTITION or type(n) is not int or not 0 <= n <= borne
                for t, n in valeurs.items()
            ):
                raise ValueError(f"Valeurs incorrectes pour {champ}.")
            return {t: valeurs[t] for t in sorted(valeurs) if valeurs[t]}

        fixes = lire_table("fixes", 200)
        parts = lire_table("parts", 100)
        if sum(parts.values()) != 100 or fixes.keys() & parts.keys():
            raise ValueError("Répartissez 100 % du complément entre les typologies sans quantité imposée.")
        return cls(fixes, parts)

    def cible(self, total):
        reste = max(0, total - sum(self.fixes.values()))
        # Arrondi au plus fort reste sur le programme entier, même avec plusieurs bâtiments.
        denom = 1000 if self.commande else 100
        quotas = {t: reste * part for t, part in self.parts.items()}
        complement = {t: q // denom for t, q in quotas.items()}
        ordre = sorted(quotas, key=lambda t: (quotas[t] % denom, self.parts[t], t), reverse=True)
        for t in ordre[:reste - sum(complement.values())]:
            complement[t] += 1
        return {**self.fixes, **complement}

    def couvre_fixes(self, par_type) -> bool:
        """ETUDE-REPRISE-1 — les quantités IMPOSÉES sont tenues (au moins) par une composition dessinée."""
        return all((par_type or {}).get(t, 0) >= n for t, n in self.fixes.items())

    def ajuster(self, scene):
        """Conserve le RDC entier et enlève uniquement des modules dessinés aux étages."""

        modules = sorted((o for o in scene.objets if o.kind == "module"), key=lambda o: o.niveau)
        disponibles = Counter(o.type_logement for o in modules)
        rdc = Counter(o.type_logement for o in modules if o.niveau == 0)
        for total in range(len(modules), max(1, sum(self.fixes.values())) - 1, -1):
            cible = self.cible(total)
            if all(rdc[t] <= n <= disponibles[t] for t, n in cible.items()):
                retirer = set()
                for o in modules:
                    if cible[o.type_logement]:
                        cible[o.type_logement] -= 1
                    else:
                        retirer.add(id(o))
                scene.objets = [o for o in scene.objets if id(o) not in retirer]
                return True
        return False

    def description(self):
        if self.commande:
            c = self.commande
            lignes = [f"{n/10:g} % {t}" for t,n in self.parts.items()]
            if c.villas:
                lignes.append(f"{c.villas/10:g} % de villas {c.maison} sur le total")
            for t in [*c.parts, *(["Villa"] if c.villas else [])]:
                lignes.append(f"{t} {c.surfaces[t]:g} m²" if t in c.surfaces else f"{t} estimé au catalogue")
            lignes.append("surfaces saisies hors varangue" if c.interieur else "varangue comprise")
            return ("Programme commandé à 5 points près · " + " · ".join(lignes)).replace(".", ",")
        elements = [f"{n} {t} imposés" for t, n in self.fixes.items()]
        elements.extend(f"{n} % de {t}" for t, n in self.parts.items())
        return "Maximum de logements · " + " · ".join(elements) + (" (sur le complément)" if self.fixes else "")
