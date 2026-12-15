"""Restituer les deux bornes figées, sans calcul du bilan."""
from html import escape


def fourchette(e, plan, *, detail=True):
    if not e:
        return ""
    if e.get("motif"):
        return f"<p>Enveloppe non établie · {escape(e['motif'])}</p>"
    a,b = e["prudent"],e["haut"]
    x,y = a["logements"],b["logements"]
    s = (f"<b>Capacité selon l’enveloppe réglementaire : de {x} à {y} logements</b> "
         f"— estimation, non dessinée. Limites · {escape(a['limite'])} / {escape(b['limite'])}.")
    if plan is not None:
        s += f" <b>Plan dessiné : {plan} logements.</b>"
        if plan<x:
            s += " Le plan dessiné n’utilise pas toute l’enveloppe ; un architecte peut loger davantage."
        if plan>y:
            s += " Incohérence à vérifier. Le plan dépasse la borne haute."
    if detail:
        s += hypotheses(e)
    return "<p>"+s+"</p>"


def hypotheses(e):
    if not e or e.get("motif"):
        return ""
    p=e["hypotheses"]
    return (f'<br><span class="note">Emprise bâtie {p["prudent"]} / {p["haut"]} % · rendement '
            f'{p["rendement_bas"]} / {p["rendement_haut"]} % · combles ou attique jusqu’à {p["comble"]} % · '
            f'{p["ouvrage"]} m²/place en ouvrage ou {p["surface"]} m² en surface · moyenne {e["moyenne_m2"]} m². '
            f'{escape(e["surfaces"])}. {escape(e["note"])} La fourchette ne sert pas au bilan.</span>')
