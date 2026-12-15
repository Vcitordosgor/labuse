"""Dossier de décision de la variante enregistrée. Aucun appel réseau ni recalcul de projet."""
from html import escape
from math import floor

from .etude_faisabilite import _refs_parcelles, _type_projet_label
from .rendu import _FONT_FACE


def texte(x):
    return escape(str(x)) if x is not None and x != "" else "Non renseigné"


def nombre(x, decimales=0):
    return (f"{x:,.{decimales}f}".replace(",", " ").replace(".", ",")
            if isinstance(x, (int, float)) else "—")


def surface(x):
    return nombre(x) + " m²" if x is not None else "Non mesurée"


def tableau(entetes, lignes):
    th = "".join(f"<th>{texte(x)}</th>" for x in entetes)
    tr = "".join("<tr>" + "".join(f"<td>{texte(x)}</td>" for x in ligne) + "</tr>" for ligne in lignes)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


_STYLE = """
@page {size:A4; margin:15mm 15mm 18mm;
 @bottom-left {content:"LABUSE    /    Esquisse de faisabilité    ·    Validation architecturale requise"; font:8pt Inter;color:#4f6470}
 @bottom-right {content:counter(page) "   /   " counter(pages); font:8pt Inter;color:#284f49}}
body{margin:0;color:#16332f;font:10pt/1.43 Inter,sans-serif}
section+section{break-before:page}
header{border-bottom:1pt solid #14715d;padding:0 0 3mm;font-size:8pt;color:#37625b}
header b{font-size:11pt;color:#10342c;letter-spacing:1pt}header span{float:right;padding-top:1mm}
h1{font-size:23pt;line-height:1.15;letter-spacing:-.6pt;margin:7mm 0 2mm}
h2{font-size:12pt;margin:6mm 0 2mm;break-after:avoid}
p{margin:1.5mm 0 3mm}small,.note{font-size:8.5pt;color:#465d5b}
.verdict{background:#e8f4ef;border-left:3pt solid #14715d;padding:4mm;margin:5mm 0;font-size:12pt}
.attention{background:#fff2df;border-left-color:#ac630f}
.chiffres{display:table;width:100%;margin:4mm 0}.chiffres div{display:table-cell;width:33%;vertical-align:top}
.chiffres b{font-size:19pt;display:block;letter-spacing:-.4pt}
table{width:100%;border-collapse:collapse;font-size:9pt;font-variant-numeric:tabular-nums}
th{font-weight:600;background:#eff4f2;color:#335650}td,th{text-align:right;padding:1.65mm 2mm;border-bottom:.5pt solid #dde6e3}
td:first-child,th:first-child{text-align:left}tr{break-inside:avoid}
.dessin svg{display:block;width:100%;height:auto;max-height:124mm}
.entree-rue .dessin svg{max-height:110mm}
section .entree-rue .note{margin:.8mm 0 1.3mm}
.coupe svg{max-height:78mm}
.sources td,.sources th{padding:.95mm 1.2mm;font-size:8.5pt;line-height:1.25}
.sources h2{margin-top:4mm}.sources tr:nth-child(even){background:#f7faf9}
.sources .dense td,.sources .dense th{padding:.7mm 1mm;font-size:8pt}
.sources .dense td:nth-child(odd),.sources .dense th:nth-child(odd){text-align:left;width:32%}
.sources .dense td:nth-child(even),.sources .dense th:nth-child(even){width:18%}
.sources .dense td:nth-child(3),.sources .dense th:nth-child(3){border-left:2mm solid #fff}
section:nth-of-type(2) h2{margin:3mm 0 1mm}
section:nth-of-type(2) .chiffres{margin:2mm 0}
section:nth-of-type(2) p{margin:1mm 0 2mm}
section:nth-of-type(3) td,section:nth-of-type(3) th{padding:1mm 1.5mm}
section:nth-of-type(3) h2{margin-top:4mm}
section:nth-of-type(3) p{margin:1mm 0 2mm}
a{color:#106957}li{margin:1mm 0}ul{padding-left:5mm}
.gradins p{margin:.75mm 0 1.4mm}.gradins .coupe svg{max-height:68mm}.gradins h2{margin:3mm 0 1mm}
.gradins li{margin:.5mm 0;break-inside:avoid}
.gradins ul{margin:1mm 0}.gradins .coupe svg{max-height:70mm}
"""


def rendu_decision(payload, ref, genere_le, *, annexe=None):
    from ..implantation.decision import decision, libelle_signalement, perimetre, sous_sol_a_confier, surfaces_plan

    v = next((x for x in payload.get("variantes") or [] if not x.get("absente") and x.get("ref") == ref), None)
    if not v or not payload.get("revision_id"):
        raise ValueError("Variante ou révision indisponible.")
    d = v.get("decision") or decision(payload, v)
    total_archive_incoherent = d["plan"] != (v.get("resume") or {}).get("logements")
    if total_archive_incoherent:
        d = {**d, "plan": None, "coherent": False, "statut": "À revoir",
             "verdict": "Le total archivé contredit le résumé du plan. Relancer le calcul."}
    t = payload.get("terrain") or {}
    s = payload.get("perimetre") or perimetre(t)
    lecture = d.get("lecture") or {}
    zones = lecture.get("morceaux") or []
    e, r = payload.get("entrees") or {}, payload.get("regles") or {}
    st, resume = v.get("stationnement") or {}, v.get("resume") or {}
    numero = payload["revision_id"][:15]
    titre = {"optimisation": "Variante de capacité", "alternative": "Autre implantation",
             "votre_programme": "Plan étudié"}.get(ref, "Implantation")
    site = f"{e.get('commune') or t.get('commune') or 'Commune inconnue'} · {_refs_parcelles(payload)}"
    entete = (f"<header><span>{texte(titre)} · {texte(numero)} · {texte(genere_le)}</span>"
              "<b>LABUSE</b>　 /　 ÉTUDE DE FAISABILITÉ</header>")
    def page(titre_page, contenu):
        return f"<section>{entete}<h1>{texte(titre_page)}</h1>{contenu}</section>"
    def bloc(val, legende):
        return f"<div><b>{texte(val)}</b><small>{texte(legende)}</small></div>"
    def dessin(cle):
        # SVG produit par le serveur et figé dans la révision. Aucune entrée HTML du formulaire.
        return v.get(cle) or "<p>Dessin indisponible pour cette variante.</p>"
    rouge = d["manque"] or not d["coherent"] or d["statut"] != "Exploitable en pré-faisabilité"
    mode_parking = {"aerien": " · Stationnement en surface", "sous_sol": " · Stationnement en sous-sol"}.get(st.get("mode"), "")
    if t.get("voie_hypothese"):
        mode_parking += " · Voie supposée, alignement à confirmer"
    from .etude_enveloppe import fourchette
    synthese = fourchette(payload.get("enveloppe"),d["plan"]) + (f"<p>{texte(_type_projet_label(e.get('type_projet')))} · zone {texte(r.get('zone'))} · "
                f"{texte(v.get('niveaux_label'))} · {texte(titre)}{mode_parking}</p>"
                f'<div class="verdict {"attention" if rouge else ""}"><b>{texte(d["verdict"])}</b>'
                f'　·　{texte(d["statut"])}</div><div class="chiffres">'
                + bloc(nombre(d["plan"]), "logements écartés du prix" if payload.get("reserve_terrain") else "logements au plan")
                + bloc(surface(resume.get("sdp_m2")), "clos estimé avec noyaux")
                + bloc(nombre(st.get("places")), "places dessinées") + "</div>")
    if resume.get("villas"):
        villas = resume["villas"]
        villa = next((l["type_logement"] for l in v["programme"].get("commande", [])
                      if l["type_logement"].startswith("Villa")), "Villa T4")
        synthese += (f"<p>{nombre(d['plan'] - villas)} en collectif et {nombre(villas)} en {texte(villa)}. "
                     "Sans division. Accès individuels à vérifier.</p>")
    if t.get("aire_nette_m2") is not None and not t.get("bilan_assiette"):
        synthese += f"<p>Base d’emprise et de perméabilité après exclusions · {surface(t['aire_nette_m2'])}</p>"
    terrain = payload.get("comparaison_terrain") or {}
    plat, reel = terrain.get("maximum_reglementaire"), terrain.get("capacite_terrain")
    if v.get("role") == "votre_programme" and plat is not None and not payload.get("reserve_activite"):
        titre_plat = "Dessin à plat avant exclusion TRI, hors prix" if terrain.get("avant_tri") else "Maximum réglementaire trouvé à plat"
        synthese += (f"<p>{titre_plat} · {nombre(plat)} logements. "
                     f"Terrain · {nombre(reel) if reel is not None else 'non établi'}. "
                     f"""{texte(terrain.get("hypothese"))}</p>""")
        for cle, champ, titre in (("initial", "a_plat", "Plan initial"), ("retenu", "hauteurs", "Plan retenu")):
            mesures = [(c, h) for c in terrain.get(cle, []) for h in c.get(champ, [])]
            if mesures:
                c, h = max(mesures, key=lambda x: x[1]["hauteur_aval_m"] - x[1]["plafond_m"])
                etat = "" if h["conforme"] else " · non conforme"
                synthese += (f'<p>{titre} · {texte(c["ref"])} · {texte(h["point"])} aval '
                             f'{nombre(h["hauteur_aval_m"], 2)} m sur {nombre(h["plafond_m"], 2)} m{etat}. '
                             f'{texte(c["source"])}</p>')
        ecart = terrain.get("distance_critique")
        if ecart:
            synthese += (f'<p>Distance {texte(ecart["a"])} – {texte(ecart["b"])} · {nombre(ecart["distance_m"], 3)} m '
                         f'pour {nombre(ecart["minimum_m"], 3)} m exigés · marge {nombre(ecart["marge_m"], 3)} m '
                         f'({texte(ecart["article"])}).</p>')
        if terrain.get("disposition") in ("eventail", "aval", "amont"):
            synthese += "<p>Ailes orientées selon les replats du terrain.</p>"
        if terrain.get("rouge_m2"):
            synthese += f"<p>PPR rouge retiré dans les deux calculs · {surface(terrain['rouge_m2'])}.</p>"
        if terrain.get("bleu_m2"):
            hors = terrain.get("hors_bleu")
            synthese += "<p>Prescriptions du PPR à respecter. " + (
                f"{nombre(hors)} logements trouvés hors bleu avant étude de la rampe."
                if hors is not None else "La zone bleue ne vaut pas interdiction générale.") + "</p>"
    if e.get("type_projet") == "foyers":
        commun = (v.get("programme") or {}).get("rdc_activite") or {}
        synthese += f'<p>Services communs au RDC · {surface(commun.get("surface_m2"))} réservés. Bilan des studios seuls. Services, commerces et bureaux hors chiffrage. Accessibilité à vérifier.</p>'
    activite = (v.get("programme") or {}).get("rdc_activite") or {}
    if activite.get("stationnement"):
        synthese += f'<p>{texte(activite["stationnement"])} Local hors chiffrage. Parking inclus. Destination et accès à vérifier.</p>'
    if payload.get("reserve_activite"):
        local = (v.get("programme") or {}).get("rdc_activite") or {}
        usage = {"local_commun": "local commun", "commerce": "commerce", "bureaux": "bureaux"}.get(local.get("usage"), "local")
        synthese += f'<p>RDC · {usage} · {surface(local.get("surface_m2"))} réservés. {texte(payload["reserve_activite"])}</p>'
    if payload.get("reserve_terrain"):
        synthese += f"<p><b>{texte(payload['reserve_terrain'])}</b></p>"
    if payload.get("reserve_sol"):
        synthese += f"<p><b>{texte(payload['reserve_sol']['message'])}</b></p>"
        conditions = v.get("conditions_sol")
        if conditions:
            synthese += (f"<p>Emprise requise pour le dessin · {nombre(conditions['ces_min_pct'], 1)} % au moins. "
                         f"Perméabilité possible avant aménagements · {nombre(conditions['permeabilite_max_pct'], 1)} % au plus.</p>")
    if st.get("prix_sous_reserve"):
        synthese += "<p><b>Sous-sol · rampe d'accès à confirmer par l'architecte.</b></p>"
        if st.get("places_niveau_moins2"):
            synthese += (f"<p>R−1 · {nombre(st['places_niveau_moins1'])} places. "
                         f"R−2 · {nombre(st['places_niveau_moins2'])} places. Liaison entre niveaux à étudier.</p>")
    elif st.get("mode") == "rdc":
        synthese += f"<p>{nombre(st['places_sous_immeuble'])} places sous immeuble. Poteaux et hauteur libre à confirmer.</p>"
        if (st.get("socle") or {}).get("texte"):
            synthese += f"<p>{texte(st['socle']['texte'])}</p>"
    elif not payload.get("reserve_sol") and not payload.get("reserve_terrain") and sous_sol_a_confier(v, e.get("stationnement")):
        synthese += '<p><b>Sous-sol à confier à un architecte.</b> Utiliser le dossier de la variante en surface comme base de prix.</p>'
    if st.get("mode") == "sous_sol" and st.get("places_sous_immeuble"):
        synthese += f"<p>Dont {nombre(st['places_sous_immeuble'])} places au RDC sous immeuble. Poteaux et hauteur libre à confirmer.</p>"
    synthese += "<h2>Programme par type</h2>" + tableau(
        ["Logements", "Demande", "Plan", "Manque"],
        [[l["type"], nombre(l["demande"]), nombre(l["plan"]), nombre(l["manque"])] for l in d["lignes"]]
        + [["Ensemble", nombre(d["demande"]), nombre(d["plan"]), nombre(d["manque"])]])
    duplex = (v.get("programme") or {}).get("duplex")
    if duplex:
        unite = "paires de modules" if duplex["apparies"] > 1 else "paire de modules"
        synthese += (f'<p class="note">Duplex sur le plan · {nombre(duplex["apparies"])} {unite}. '
                     'Chaque paire compte une fois, au niveau bas. Escaliers intérieurs à dessiner.')
        if duplex["demi_modules_sans_paire"]:
            synthese += (f' {nombre(duplex["demi_modules_sans_paire"])} demi-modules sans paire. '
                         f'{nombre(duplex["surface_sans_paire_m2"], 1)} m² indicatifs exclus des logements. '
                         'Le clos construit reste au plan.')
        synthese += "</p>"
    synthese += ("<h2>Terrain et limites du calcul</h2>" + tableau(["Contour", "Surface"], [
        ["Contenance cadastrale entière", surface(s["cadastre"])],
        ["Part cadastrale étudiée au prorata du zonage", surface(s["part_etudiee"])],
        ["Contour géométrique étudié avant reculs", surface(s["contour_mesure"])],
        *[[ligne["libelle"], f"{nombre(ligne['surface_m2'], 1)} m²"] for ligne in t.get("bilan_assiette", [])],
        ["Zone d’implantation après retraits" + (f" · {len(zones)} secteurs" if len(zones) > 1 else ""),
         surface(lecture["implantation"] if zones else s["implantation"])],
        ["Emprise du bâtiment sur ce plan", surface(v.get("emprise_sol_m2"))]]))
    if lecture.get("objectif"):
        synthese += f'<p class="note">{texte(lecture["objectif"])}</p>'
    if lecture.get("acces_isole"):
        synthese += f'<p class="note">{texte(lecture["acces_isole"])}</p>'
    if annexe is not None:
        synthese += '<p class="note">Bilan de cette variante et hypothèses saisis en dernière page.</p>'
    if payload.get("terrain_suppose_libere"):
        synthese += '<p class="note">Le calcul suppose le bâti existant démoli.</p>'
    if s["hors_zone"] and s["hors_zone"] > 1:
        synthese += f'<p class="note">{surface(s["hors_zone"])} hors de la part étudiée. La base du CES reste à valider.</p>'
    if (payload.get("recherche") or {}).get("etat") == "partielle":
        synthese += "<p>Recherche partielle. D’autres implantations peuvent exister.</p>"
    urgents = [c["nom"] for c in v.get("controles") or [] if c.get("resultat") in ("Échoué", "À confirmer", "Non effectué")]
    if urgents:
        synthese += "<h2>À lever en priorité</h2><p>" + texte(" · ".join(urgents[:4])) + "</p>"
    html = page(site, synthese)
    mode = {"sous_sol": "En sous-sol", "aerien": "En surface", "rdc": "Sous immeuble"}.get(st.get("mode"), "Mode à confirmer")
    stat = (payload.get("stationnement_regimes") or {}).get("general") or {}
    plan = f'<p>{texte(site)} · {texte(titre)}</p><div class="dessin">{dessin("planche_svg")}</div>'
    libelle = "hypothèse à confirmer" if e.get("type_projet") in ("senior", "etudiante") else "besoin calculé pour le plan"
    plan += '<h2>Stationnement</h2><div class="chiffres">' + bloc(nombre(st.get("places_imposees")), libelle)
    plan += bloc(nombre(st.get("places")), "places au plan") + bloc(mode, "implantation") + "</div>"
    plan += f'<p>{texte(stat.get("regle_courte"))} · art. {texte(stat.get("article"))} · p. {nombre(stat.get("page_pdf"))}</p>'
    if st.get("residents") is not None:
        plan += f'<p>{nombre(st["residents"])} résidents · {nombre(st.get("visiteurs"))} visiteurs'
        if st.get("page_arrondi"):
            plan += f' · arrondi inférieur p. {nombre(st["page_arrondi"])}'
        plan += "</p>"
    for condition in st.get("conditions") or []:
        plan += f'<p class="note">{texte(condition)}</p>'
    liaison = st.get("liaison")
    if liaison:
        cumul = (f'{liaison["reliees"]} sur {liaison["total"]} reliées au −1 en plan. '
                  if liaison.get("reliees") is not None else "")
        plan += f'<p class="note">{cumul}{texte(liaison["motif"])}</p>'
        manoeuvre = liaison.get("manoeuvre") or {}
        if manoeuvre.get("virages_a_plat"):
            plan += '<p class="note">Le véhicule termine la descente en ligne droite. Chaque virage testé se déroule entièrement sur le plancher du sous-sol.</p>'
        elif manoeuvre and liaison.get("raccord"):
            plan += '<p class="note">Cette révision a testé séparément la giration en plan et le profil dans l’axe de la rampe. Virages sur la pente non vérifiés.</p>'
        approche = liaison.get("approche_voie") or {}
        if approche.get("lecture"):
            plan += f'<p class="note">{texte(approche["lecture"])} Bordure, trottoir et droit d’accès à vérifier.</p>'
        virage = approche.get("virage")
        if virage:
            essais = virage.get("essais") or []
            if essais:
                valeurs = " · ".join(f'{texte(essai["depuis"])} {nombre(essai["hors_m2"], 1)} m²' for essai in essais)
                plan += (f'<p class="note">Virage depuis la rue, emprise à relever hors de la chaussée modélisée et de la rampe · {valeurs}. '
                         'Largeur IGN supposée centrée sur l’axe. Signalisation, bordure et passage à vérifier. Calques du DXF 2D.</p>')
            else:
                plan += '<p class="note">Aucun virage direct trouvé sur le tronçon disponible avec le véhicule testé.</p>'
        autre = liaison.get("autre_palier")
        if autre:
            plan += (f'<p class="note">Autre dessin avec un palier de {nombre(autre["profondeur_m"], 1)} m. '
                     f'{nombre(autre["places_au_plan"])} places pour {nombre(liaison["total"])} recherchées. '
                     f'{nombre(autre["atteintes"])} atteintes après la descente droite.</p>')
    plan += '<p class="note">Les places au plan ne prouvent pas la continuité de la desserte, les girations ni la faisabilité des rampes. Les activités hors logement doivent être instruites séparément.</p>'
    plan += f'<p class="note"><b>Sol disponible · {surface(v.get("pleine_terre_m2"))}</b> avant aménagements complémentaires, dont toute rampe restant à placer. Vérifier les dalles, les cheminements et les prescriptions de risque.</p>'
    for zone in v.get("diagnostic_ppr") or []:
        emprise = (zone.get("intersections_m2") or {}).get("desserte")
        if zone.get("lecture_bleue"):
            plan += f'<h2>Zone {texte(zone.get("code"))} · pièces à obtenir</h2>'
            plan += '<p class="note">' + texte(" ".join(zone["a_obtenir"])) + '</p>'
            plan += f'<p class="note"><a href="{texte(zone["source_url"])}">Règlement du PPR</a></p>'
        if zone.get("couleur") != "rouge" or not emprise or emprise <= 0:
            continue
        plan += f'<h2>Desserte en zone {texte(zone.get("code"))}</h2>'
        source = zone.get("source_url") or ""
        lien = (f' <a href="{texte(source)}">Règlement du {texte(zone.get("approbation"))}</a>.'
                if source.startswith("https://") else "")
        plan += f'<p class="note">{nombre(emprise, 2)} m² de desserte recoupent cette zone sur le dessin.{lien}</p>'
        plan += '<p class="note">' + texte(" ".join(zone.get("a_obtenir") or [])) + '</p>'
    if ((liaison or {}).get("approche_voie") or {}).get("virage"):
        plan = '<div class="entree-rue">' + plan + "</div>"
    html += page("Plan masse", plan)
    coupe = f'<p>{texte(site)} · {texte(v.get("niveaux_label"))}</p><div class="dessin coupe">{dessin("coupe_svg")}</div>'
    coupe += '<p class="note">Coupe de principe. Les altitudes et les décrochements sont à contrôler sur un relevé de géomètre.</p>'
    cotes = (v.get("modele_niveaux") or {}).get("plateformes") or {}
    if cotes:
        lib = " · ".join(f'{texte(ref)} de {nombre(c["min_m"], 2)} à {nombre(c["max_m"], 2)} m, '
                         f'RDC supposé à {nombre(c["rdc_m"], 2)} m' for ref, c in sorted(cotes.items()))
        relief = texte((v.get("source_relief") or {}).get("libelle") or "Source altimétrique non renseignée")
        coupe += f'<p class="note">{relief} · {lib}. Cotes proposées par corps de bâtiment. Terrassements à chiffrer.</p>'
    for corps in terrain.get("retenu") or []:
        if corps.get("plancher_ppr_m") is not None and v.get("role") == "votre_programme":
            coupe += (f'<p class="note">{texte(corps["ref"])} · plancher retenu {nombre(corps["rdc_m"], 2)} m '
                      f'pour un minimum de calcul PPR de {nombre(corps["plancher_ppr_m"], 2)} m.</p>')
    niveaux = v.get("distribution_niveaux") or []
    for controle in v.get("controles") or []:
        if controle.get("nom") == "Implantation étagée à vérifier" and cotes:
            coupe += f'<p class="note">{texte(controle.get("mesure"))}</p>'
    if any(l.get("combles") for l in niveaux):
        coupe += '<p class="note">Combles représentés par leur enveloppe. Rampants et surfaces utiles à vérifier.</p>'
    if niveaux:
        coupe += "<h2>Répartition au plan</h2>" + tableau(["Niveau", "Répartition", "Clos estimé"], [
            ["Combles" if l.get("combles") else ("RDC" if l["niveau"] == 0 else f"R+{l['niveau']}"),
             " · ".join(f"{n} {k}" for k,n in sorted(l["par_type"].items()) if n), surface(l.get("sdp_m2"))]
            for l in niveaux])
    a = v.get("surfaces_plan") or surfaces_plan(payload, v)
    coupe += ("<h2>Surfaces du dessin</h2>"
              f"<p>Clos estimé avec noyaux {surface(a['clos_estime'])} · Varangues du programme {surface(a['varangues'])} "
              f"· Coursives ouvertes {surface(a['coursives'])}.</p>")
    if a["avec_ouverts"] is not None:
        coupe += f"<p>Avec les parties ouvertes, hors stationnement {surface(a['avec_ouverts'])}.</p>"
    if a["socle_enterre"] is not None:
        coupe += f"<p>Emprise distincte du sous-sol {surface(a['socle_enterre'])}.</p>"
    coupe += '<p class="note">Le clos estimé précède les déductions réglementaires à vérifier (R. 111-22).</p>'
    if not d["coherent"]:
        coupe += "<p>Les comptes par niveau et le programme ne concordent pas. Ne pas engager d’offre sur ces quantités.</p>"
    coupe += "<h2>Portée de l’étude</h2><p>Implantation exploratoire. Les logements ne sont pas des plans intérieurs. Le nombre trouvé ne constitue pas un plafond réglementaire.</p>"
    signalements = [texte(libelle_signalement(x)) for x in t.get("contraintes_signalees") or []]
    portee = '<p class="note">Portée à vérifier sur l’emprise du projet.</p>'
    def liste_signalements(lignes):
        return '<ul class="note">' + ''.join(f"<li>{ligne}</li>" for ligne in lignes) + "</ul>"

    pages_signalements = ""
    if len(signalements) > 8:
        # Garder le titre, la révision et le contexte avec chaque liste longue.
        pages = (len(signalements) + 11) // 12
        par_page = (len(signalements) + pages - 1) // pages
        for debut in range(0, len(signalements), par_page):
            pages_signalements += page("Signalements sur les parcelles",
                                       portee + liste_signalements(signalements[debut:debut + par_page]))
        alerte = ""
    elif signalements:
        alerte = "<h2>Signalements sur les parcelles</h2>" + portee + liste_signalements(signalements)
    else:
        alerte = '<p class="note">Signalements complémentaires non renseignés dans cette révision.</p>'
    gradins = v.get("gradins")
    avec_gradins = bool(gradins and gradins.get("coupe_svg"))
    html += page("Coupe et niveaux", coupe)
    if avec_gradins:
        types = " · ".join(f"{n} {texte(k)}" for k,n in sorted(gradins["par_type"].items()))
        option = (f'<p>{texte(site)} · alternative au plan initial · {gradins["logements"]} logements dessinés ({types}).</p>'
                  f'<div class="dessin coupe">{gradins["coupe_svg"]}</div>'
                  f'<p>Égout aval maximal de {nombre(gradins["egout_aval_m"], 2)} m sur les points mesurés. '
                  f'Plafond de {nombre(gradins["plafond_m"], 2)} m · {texte(gradins.get("article"))}'
                  f' · page {texte(gradins.get("page"))}.</p>'
                  '<p>Accès aux logements, sous-sol et soutènements à reprendre pour cette esquisse.</p>')
        superposition = gradins.get("sous_sol_initial")
        if superposition:
            option += (f'<p class="note"><b>Parking initial sous les gradins</b> · {nombre(superposition["minimum_m"], 2)} m '
                       'au plus bas entre planchers superposés, avant dalle, poutres et réseaux.')
            if superposition["sous_vehicule_m2"] > 0:
                option += (f' Sur {nombre(superposition["sous_vehicule_m2"], 1)} m², moins de '
                           f'{nombre(superposition["hauteur_vehicule_m"], 3)} m, hauteur à vide du véhicule. '
                           f'Places entièrement dans cette zone · {nombre(superposition["places_entieres"])}. '
                           f'<a href="{texte(superposition["source"])}">Cote H</a>.')
            option += '</p>'
        circulation = gradins.get("circulation") or {}
        if circulation.get("modules_etage"):
            option += (f'<p>Une coursive de {nombre(circulation["largeur_m"], 2)} m relie '
                       f'{circulation["relies_a_une_cage"]} des {circulation["modules_etage"]} modules d’étage '
                       'à une cage superposée jusqu’au RDC. Accès depuis la rue, portes et escaliers à étudier.</p>')
        if gradins.get("ecart_rdc_aval_m") is not None:
            option += f'<p>Plancher jusqu’à {nombre(gradins["ecart_rdc_aval_m"], 2)} m au-dessus du point bas. Fondation ou soutènement à étudier.</p>'
        if gradins.get("demande_satisfaite") is not None:
            option += f'<p>{gradins["demande_satisfaite"]} des {gradins["demande_totale"]} logements demandés retrouvés par typologie.</p>'
        reserve = gradins.get("reserve_hauteur")
        if reserve:
            option += (f'<p>Réserve verticale sur le modèle · {nombre(round(reserve["marge_finale_m"] * 100))} cm '
                       'sous le plafond le plus proche. Essai à 10 cm, hors incertitude sur le terrain réel.</p>')
        terre = gradins.get("terre_plein")
        if terre:
            option += (f'<p>Hypothèse de terre-plein sur {nombre(terre["emprise_m2"], 1)} m². '
                       f'Pour niveler le sol jusqu’aux planchers, enlever environ {nombre(floor(terre["au_dessus_m3"] + 0.5))} m³ '
                       f'et combler environ {nombre(floor(terre["au_dessous_m3"] + 0.5))} m³. '
                       f'Maille de {nombre(terre["maille_m"], 2)} m. Hors sous-sol, fondations, talus et soutènements.</p>')
        html += page("Implantation en gradins", '<div class="gradins">' + option + alerte + "</div>")
    controles = v.get("controles") or []
    bilan = " · ".join(f"{n} {k.lower()}" for k,n in sorted(d["controles"].items()))
    preuves = f'<p>{len(controles)} contrôles · {texte(bilan)}</p><div class="sources">'
    lignes = [[c.get("nom"), c.get("resultat")] for c in controles]
    if len(lignes) > 16:
        milieu = (len(lignes) + 1) // 2
        # Préserver chaque point et son état. Un emplacement absent reste vide.
        paires = [g + (lignes[i+milieu] if i+milieu < len(lignes) else [" ", " "])
                  for i, g in enumerate(lignes[:milieu])]
        preuves += '<div class="dense">' + tableau(["Point vérifié", "État"] * 2, paires) + '</div>'
    else:
        preuves += tableau(["Point vérifié", "État"], lignes)
    preuves += "<h2>Références du règlement</h2>"
    sources = [(l.get("nom"), l.get("article"), l.get("page_pdf")) for l in r.get("lignes") or []
               if l.get("validee") and l.get("article") and l.get("page_pdf") and "stationnement" not in l.get("nom","").lower()]
    if stat.get("article"):
        sources.append(("Stationnement", stat["article"], stat.get("page_pdf")))
    preuves += tableau(["Règle", "Article", "Page PDF"], list(dict.fromkeys(sources))) + "</div>"
    url = r.get("source_url") or stat.get("source_url")
    if url and url.startswith("https://"):
        preuves += f'<p><a href="{texte(url)}">Consulter le règlement original · {texte(r.get("millesime"))}</a></p>'
    preuves += f'<p class="note">Révision {texte(payload["revision_id"])} · {texte(titre)}</p>'
    html += page("Contrôles et sources", preuves if avec_gradins else preuves + alerte)
    html += pages_signalements
    if annexe is not None:
        from ..implantation.economie_etude import chiffrer
        b = chiffrer(payload, v, annexe)

        def euros(valeur):
            return f"{valeur:,.2f}".replace(",", " ").replace(".", ",") + " €"

        postes = ["Vente · m² de logements avec varangues", "Travaux · m² clos hors parking",
                  "Stationnement · place dessinée", "Foncier de toute l’assiette · forfait",
                  "Autres coûts · forfait"]
        lignes = [[nom, nombre(q, 1) if i < 2 else nombre(q), euros(prix), euros(montant)]
                  for i, (nom, q, prix, montant) in enumerate(zip(postes, b["quantites"], b["unitaires"], b["montants"]))]
        contenu = f'<p>{texte(site)} · {texte(titre)} · {texte(payload["revision_id"])} · {texte(b["ref"])}</p>'
        contenu += "<p>Hypothèses saisies pour ce plan, en euros HT. La surface de vente indicative multiplie les quantités dessinées par les surfaces saisies par type, varangues comprises.</p>"
        contenu += tableau(["Poste", "Quantité", "Prix unitaire HT", "Montant HT"], lignes)
        contenu += tableau(["Résultat", "Montant HT"], [["Recettes estimées", euros(b["recettes"])],
                            ["Total des coûts saisis, foncier inclus", euros(b["cout"])],
                            ["Solde avant impôt", euros(b["solde"])]])
        if b["reserve_fonciere"]:
            contenu += f'<p><b>Prix foncier en attente.</b> {texte(b["reserve_fonciere"])}</p>'
            if b["cible"] is not None:
                contenu += f'<p>Solde à conserver saisi · {euros(b["cible"])}</p>'
        elif b["cible"] is not None:
            disponible = b["foncier_admissible"]
            libelle = "Foncier disponible pour ce solde" if disponible >= 0 else "Déficit avant tout achat de terrain"
            contenu += tableau(["Hypothèse de négociation", "Montant HT"],
                               [["Solde à conserver", euros(b["cible"])], [libelle, euros(abs(disponible))]])
        liaison_chiffree = v.get("stationnement", {}).get("liaison") or {}
        avis_parking = liaison_chiffree.get("avis") if (liaison_chiffree.get("manoeuvre") or {}).get("virages_a_plat") else None
        reserves = [(d.get("lecture") or {}).get("acces_isole"), avis_parking]
        if v.get("stationnement", {}).get("mode") == "sous_sol" and not reserves[1]:
            reserves[1] = "La desserte des places chiffrées en sous-sol reste à démontrer."
        for reserve in filter(None, reserves):
            contenu += f'<p class="note"><b>Accès sur ce plan</b> · {texte(reserve)}</p>'
        marche = payload.get("marche_vefa") or {}
        if marche.get("etat") == "lu":
            mediane = marche.get("mediane_ttc_m2_bati")
            repere = (f'{nombre(mediane)} € TTC par m² bâti d’habitation. La mutation peut inclure d’autres lots.'
                      if mediane is not None else "Échantillon insuffisant pour publier une médiane.")
            contenu += (f'<p class="note"><b>Repère communal VEFA</b> · Ventes utilisables · {nombre(marche["ventes"])} sur '
                        f'{nombre(marche["annees"])} ans au {texte("/".join(marche["fin"].split("-")[::-1]))} · seuil {nombre(marche["seuil"])}. {repere} '
                        '<a href="https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres-geolocalisees">DGFiP · DVF</a></p>')
        elif marche.get("etat") == "indisponible":
            contenu += '<p class="note">Référence communale VEFA indisponible lors du calcul.</p>'
        contenu += f'<p>Référence du chiffrage · {texte(b["source"] or "Non renseignée")}</p>'
        contenu += "<p class='note'>Les montants viennent de la saisie. Vérifier la desserte des places et le métrage de vente. Démolition, soutènements, réseaux, honoraires, financement, frais d’acquisition, taxes et aléas doivent être couverts dans les coûts saisis.</p>"
        html += page("Bilan de la variante", contenu)
        numero += "-" + b["ref"]
    return {"numero": numero, "retenu_ref": ref, "html": '<!doctype html><html lang="fr"><meta charset="utf-8"><style>'
            + _FONT_FACE + _STYLE + "</style><body>" + html + "</body></html>"}
