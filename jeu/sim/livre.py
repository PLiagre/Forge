"""Le livre d'une ville dessinée : ses bras, sa halle, son grain, et ce qui manque avec sa raison.

Il lit les métiers (`sim.metiers`), la cité (`sim.cite`) et les consignes (`sim.consignes`) ; il ne change rien au monde.
Le grain se pèse pendant le tick (`Pesee`), entre deux de ses temps : des mesures, gardées trente jours avec les autres
flux. Chaque ligne dit les lieux dont elle parle, pour qu'un clic y mène.
"""
import math
from types import SimpleNamespace

import sim.constants as _constantes
from sim import cite as _cite
from sim import consignes as _consignes
from sim import metiers as _metiers
from sim import quartiers as _quartiers
from sim import siege as _siege
from sim.batiments import grain_du_grenier_kg
from sim.flux import _jours_de_fenetre, flux_de_lieu, jour_courant
from sim.guerre import places_assiegees
from sim.model import contenus_des_paniers

# Les temps du tick entre lesquels le grain se pèse.
GESTES, PERTES, SALAIRES, FEUX, METIERS, GUERRE, RECOLTE, LEVEES, COMMERCE, REPAS, DEPARTS = (
    "gestes", "pertes", "salaires", "feux", "metiers", "guerre", "recolte", "levees", "commerce", "repas", "departs")
VILLAGES, SECOURS, LEVEE, DROITS, VENTES, MOULINS = "villages", "secours", "levee", "droits", "ventes", "moulins"
PANIER, GRENIER = "panier", "grenier"
# Ce que la halle reçoit et ce qui en sort, aux noms du registre du jour (`sim.metiers`).
ENTREES, SORTIES = ("apporte", "fait"), ("employe", "a_la_ville", "vendu", "au_chantier")
# Pourquoi un bien manque quand rien n'arrête ses ateliers : la ville n'en a pas, ils sont trop peu, ou ce qu'ils ont
# fait est encore à la halle.
SANS_ATELIER, TROP_PEU, EN_ROUTE = "sans_atelier", "trop_peu", "en_route"
# La ligne de ceux que la fièvre couche, parmi les bras.
AU_LIT = "malades"
# Le reste d'une soustraction de flottants, qui n'est pas du grain.
_POUSSIERE_KG = 1e-6


# ---------- Le grain, pesé pendant le tick ----------

class Pesee:
    """Le grain de chaque ville à métiers, au panier de son bourg et au grenier de son maître, pesé entre deux temps du tick.

    La somme des postes est exactement ce que le stock a gagné ou perdu. Une place qui tombe garde le compte de son ancien
    maître jusqu'à la chute, puis celui du nouveau.
    """

    def __init__(self, monde):
        self.monde = monde
        self.villes = {cell_id: self._peser(cell_id) for cell_id in sorted(getattr(monde, "metiers", None) or {})}

    def _au_grenier(self, maitre):
        return self.monde.greniers.get(maitre, {}).get(_constantes.MARCHANDISE_NOURRITURE, 0.0)

    def _peser(self, cell_id):
        bourg, maitre = _bourg(self.monde, cell_id), _metiers.maitre_du_bourg(self.monde, cell_id)
        (panier,) = contenus_des_paniers((bourg,), _constantes.MARCHANDISE_NOURRITURE)
        return SimpleNamespace(gens=bourg.population, dette=bourg.dette_alimentaire_kg, panier=panier, maitre=maitre,
                               grenier=self._au_grenier(maitre))

    def noter(self, temps):
        """Note au registre du jour ce que ce temps du tick a changé depuis la pesée d'avant."""
        for cell_id, avant in self.villes.items():
            apres, jour = self._peser(cell_id), jour_courant(self.monde)
            self.villes[cell_id] = apres
            if jour is None:
                continue
            comptes = jour.grain.setdefault(cell_id, {PANIER: {}, GRENIER: {}})
            postes = {temps: apres.panier - avant.panier}
            if temps == REPAS:
                # Le bourg mange sa ration, et creuse sa dette ou la rend ; le reste est venu des champs de ses villages.
                ration = _constantes.consommation_kg_par_habitant_par_tick(_constantes.MARCHANDISE_NOURRITURE)
                mange = avant.gens * ration - (apres.dette - avant.dette)
                if cell_id in places_assiegees(self.monde):
                    # Les chemins des champs sont fermés et la dette bornée : il n'a mangé que ce que son panier a perdu.
                    mange = avant.panier - apres.panier
                postes = {REPAS: -mange, VILLAGES: apres.panier - avant.panier + mange}
            for ou, par_poste in ((PANIER, postes), (GRENIER, {temps: self._au_grenier(avant.maitre) - avant.grenier})):
                for poste, kg in par_poste.items():
                    if abs(kg) > _POUSSIERE_KG:
                        comptes[ou][poste] = comptes[ou].get(poste, 0.0) + kg


def _bourg(monde, cell_id):
    return next(l for l in monde.cells[cell_id].lieux if l.rang == 0)


def _pese(monde, cell_id, ou) -> dict:
    """poste → kilos gagnés ou perdus par ce stock de grain sur la fenêtre des flux."""
    sommes = {}
    for jour in _jours_de_fenetre(monde):
        for poste, kg in jour.grain.get(cell_id, {}).get(ou, {}).items():
            sommes.setdefault(poste, []).append(kg)
    return {poste: math.fsum(kg) for poste, kg in sommes.items()}


def _compte(stock_kg, postes, ou, lieux) -> dict:
    """Un stock, là où il se garde, et ses mouvements : les entrées d'abord, du plus gros au plus petit, chacun là où il se fait."""
    lignes = sorted(((poste, kg) for poste, kg in postes.items() if abs(kg) > _POUSSIERE_KG), key=lambda l: (l[1] < 0, -abs(l[1]), l[0]))
    return {"stock_kg": stock_kg, "postes": [{"poste": poste, "kg": kg, "lieux": lieux.get(poste, ou)} for poste, kg in lignes], "lieux": ou}


def _grain(monde, cell_id, du_mois, ville, ateliers) -> dict:
    """Les deux greniers de la ville : le panier de ses habitants et celui de son maître.

    `ateliers` : usage → leurs places, pour mener aux moulins.
    """
    regles, bourg, maitre = _metiers.charger_regles(), _bourg(monde, cell_id), _metiers.maitre_du_bourg(monde, cell_id)
    droits = math.fsum(du_mois.get("droits", {}).values())
    panier = _pese(monde, cell_id, PANIER)
    # Le jour des métiers, détaillé : le grain au moulin revient en pain ; le maître prend ses droits ; les villages paient.
    ventes, metiers = math.fsum(du_mois.get("paye", {}).values()), panier.pop(METIERS, 0.0)
    panier |= {VENTES: ventes, DROITS: -droits, MOULINS: metiers - ventes + droits}
    # Le jour des levées, détaillé : la part de la récolte part au grenier, les secours en arrivent.
    levee, levees = flux_de_lieu(monde, cell_id, 0)["preleve_kg"] - droits, panier.pop(LEVEES, 0.0)
    panier |= {LEVEE: -levee, SECOURS: levees + levee}
    (stock,) = contenus_des_paniers((bourg,), _constantes.MARCHANDISE_NOURRITURE)
    grenier = _pese(monde, cell_id, GRENIER)
    grenier[DROITS] = grenier.pop(METIERS, 0.0)
    document = ville.site.document
    chateau, porte = [_lieu(ville, _cite.FORTERESSE)], [_la_porte(ville)]
    chantiers = [_lieu(ville, c.lot if c.ouvrage == _cite.MAISON else c.ouvrage) for c in ville.cite.chantiers] or chateau
    des_habitants = [_lieu(ville, c["nom"]) for c in document["communs"] if c["sorte"] == "grenier"] or [_au_milieu(document["place"])]
    au_panier = {RECOLTE: [_le_champ(ville)], MOULINS: [_lieu(ville, place) for place in ateliers.get("moulin", ())], SALAIRES: chantiers,
                 REPAS: [_au_milieu(document["place"])], FEUX: [_lieu(ville, r.lot) for r in reversed(ville.cite.ruines)] or des_habitants,
                 **dict.fromkeys((LEVEE, DROITS, SECOURS), chateau),
                 **dict.fromkeys((VILLAGES, VENTES, COMMERCE, DEPARTS, GUERRE), porte)}
    return {PANIER: _compte(stock, panier, des_habitants, au_panier) | _metiers.vivres(bourg),
            GRENIER: _compte(grain_du_grenier_kg(monde, maitre), grenier, chateau, {SALAIRES: chantiers, GUERRE: porte})
            | {"maison": maitre, "reserve_kg": _consignes.reserve_kg(monde, cell_id)},
            "pain_par_kg": regles.biens["pain"]["grain_par_kg"]}


# ---------- Où mène une ligne ----------

def _au_milieu(points, lot=None, nom=None) -> dict:
    """Le milieu d'un contour, qui porte le rang du lot ou le nom du lieu quand il en a un."""
    x, y = (math.fsum(p[k] for p in points) / len(points) for k in (0, 1))
    return {"lot": lot, "nom": nom, "x": x, "y": y}


def _lieu(ville, place) -> dict:
    """Un lieu de la ville : un lot par son rang, un commun ou une porte par son nom, le château ou les murs par leur ouvrage ; une
    réparation, là où les murs en ont le plus besoin."""
    document = ville.site.document
    if isinstance(place, int):
        return _au_milieu(ville.site.emprise(ville.site.lots[place]), lot=place)
    if place == _cite.FORTERESSE:
        return _au_milieu(document["forteresse"]["cour"], nom=document["forteresse"]["nom"])
    if place == _cite.REPARATION and ville.degats:
        pire = min(ville.degats, key=lambda d: (d["reste"], d["genre"], d["rang"]))
        return _au_milieu([(pire["x_m"], pire["y_m"])], nom=pire["nom"])
    if place in (_cite.ENCEINTE, _cite.REPARATION):
        return _la_porte(ville)
    nomme = next(c for c in (*document["communs"], *(p for e in document["enceintes"] for p in e["portes"])) if c["nom"] == place)
    return _au_milieu([(nomme["x"], nomme["y"])], nom=place)


def _la_porte(ville) -> dict:
    """La porte de la ville la plus proche de sa halle : par là entre ce qui vient du pays, et sort ce qu'on y vend."""
    halle, enceintes = _metiers.commun(ville.site, "halle"), ville.site.document["enceintes"]
    portes = enceintes[max(0, ville.etapes[_cite.ENCEINTE] - 1)]["portes"]
    return _lieu(ville, min(portes, key=lambda p: (math.dist((p["x"], p["y"]), (halle["x"], halle["y"])), p["nom"]))["nom"])


def _le_champ(ville) -> dict:
    """Le champ le plus proche de la halle."""
    halle = _metiers.commun(ville.site, "halle")
    champs = [_au_milieu(c["contour"]) for c in ville.site.document["champs"]]
    return min(champs, key=lambda c: (math.dist((c["x"], c["y"]), (halle["x"], halle["y"])), c["x"], c["y"]))


def _au_point_d_eau(ville, point) -> dict:
    """Un puits creusé, par son lot ; un puits ou une fontaine du site, par son nom ; la rivière, là où elle passe le plus près de la halle."""
    eau = ville.site.document["eau"]
    if point["nom"] != eau["nom"]:
        return _lieu(ville, point["nom"] if point["lot"] is None else point["lot"])
    halle = _metiers.commun(ville.site, "halle")
    x, y, _z = min(eau["axe"], key=lambda p: (math.dist(p[:-1], (halle["x"], halle["y"])), p))
    return _au_milieu([(x, y)], nom=eau["nom"])


def _d_ou_elle_vient(ville, matiere) -> dict:
    """La lisière qu'on coupe pour le bois du site ; la porte de la ville pour le reste."""
    return _au_milieu([_metiers.lisiere_du_jour(ville)]) if matiere["source"] == _metiers.FUTAIE else _la_porte(ville)


# ---------- Ce qui manque, et pourquoi ----------

def _cause(regles, etat, travail, populations, bien):
    """Le maillon qui retient ce bien, en remontant de l'atelier à celui dont il attend la matière.

    `arret` : ce qui ferme ses ateliers, ou `sans_atelier` quand la ville n'en a pas, ou `trop_peu` quand tous
    travaillent, ou `en_route` quand la halle en est pleine. `foyers_de_plus` : combien de foyers il faudrait y loger
    encore, dans des ateliers neufs ou agrandis, au rendement de ceux qui y sont, pour que personne n'en manque au bourg ;
    0 sans atelier où lire ce rendement.
    """
    faiseurs = {a["produit"]: usage for usage, a in regles.ateliers.items()}
    usage = faiseurs[bien]
    while True:
        arret, matiere = etat.arrets.get(usage, (None, None))
        if arret != _metiers.SANS_MATIERE or matiere not in faiseurs:
            break
        usage = faiseurs[matiere]
    if not travail.ateliers[usage]:
        return {"usage": usage, "arret": SANS_ATELIER, "matiere": None, "foyers_de_plus": 0}
    part = _metiers.part_couverte(regles, usage, travail.ateliers, populations)
    foyers = sum(a.foyers for a in travail.ateliers[usage])
    de_plus = math.ceil(foyers * (1 - part) / part) if 0 < part < 1 else 0
    if arret in (None, _metiers.HALLE_PLEINE):
        arret = TROP_PEU if arret is None and de_plus else EN_ROUTE
    return {"usage": usage, "arret": arret, "matiere": matiere, "foyers_de_plus": de_plus}


# ---------- Le livre ----------

def _bras(monde, cell_id, regles, servis, ville):
    """Une ligne par métier du bourg, puis ceux des chantiers, ceux que la fièvre couche, et ceux des champs, qui sont tous les autres."""
    lieux = {}
    for a in servis["ateliers"]:
        lieux.setdefault(a["usage"], []).append((a["ouvert"], a["lot"] if a["commun"] is None else a["commun"]))
    lieux[regles.marchands["usage"]] = [(b["ouverte"], b["lot"]) for b in servis["boutiques"]]
    renforts = {}
    for a in servis["ateliers"]:
        renforts[a["usage"]] = renforts.get(a["usage"], 0) + a["renfort"]
    lignes = [{**{cle: m[cle] for cle in ("metier", "nom", "usage", "atelier", "personnes", "foyers", "bras", "ateliers", "ouverts", "arret", "arret_matiere")},
               "renfort": renforts.get(m["usage"], 0),
               # Les fermés d'abord : c'est là qu'il y a quelque chose à voir.
               "lieux": [_lieu(ville, place) for _ouvert, place in sorted(lieux.get(m["usage"], ()), key=lambda l: l[0])]} for m in servis["metiers"]]
    vides = dict.fromkeys(("usage", "atelier", "arret", "arret_matiere")) | dict.fromkeys(("foyers", "ateliers", "ouverts", "renfort"), 0)
    chantiers, couches = ville.cite.chantiers, sorted((-l["malades"], l["lot"]) for l in servis["logis"] if l["malades"])
    ouvriers = sum(c.bras for c in chantiers)
    lignes.append(vides | {"metier": _constantes.METIER_OUVRIERS, "nom": "Aux chantiers", "personnes": ouvriers, "bras": ouvriers,
                           "lieux": [_lieu(ville, c.lot if c.ouvrage == _cite.MAISON else c.ouvrage) for c in chantiers]})
    # Les maisons où la fièvre couche le plus de monde d'abord.
    lignes.append(vides | {"metier": AU_LIT, "nom": "Au lit, malades", "personnes": -sum(gens for gens, _lot in couches), "bras": 0,
                           "lieux": [_lieu(ville, lot) for _gens, lot in couches]})
    aux_champs = max(0, servis["habitants"] - sum(ligne["personnes"] for ligne in lignes))
    lignes.append(vides | {"metier": _constantes.METIER_PAYSANS, "nom": "Aux champs", "personnes": aux_champs,
                           "foyers": aux_champs // _constantes.TAILLE_FOYER, "bras": 0, "lieux": []})
    return lignes


def _a_la_halle(nom, stock_kg, du_mois) -> dict:
    """Ce qui attend de ce bien, et ses mouvements du mois : les entrées moins les sorties font ce que le stock a gagné."""
    postes = {poste: du_mois.get(poste, {}).get(nom, 0.0) for poste in (*ENTREES, *SORTIES)}
    return {"stock_kg": stock_kg, "entre_kg": math.fsum(postes[p] for p in ENTREES), "sort_kg": math.fsum(postes[p] for p in SORTIES),
            "postes": [{"poste": p, "kg": kg} for p, kg in postes.items() if kg > 0]}


def _gestes(monde, cell_id, ville, releve, ateliers):
    """Les derniers gestes que l'IA ou les syndics ont faits pour cette ville, du plus récent au plus ancien, refus compris.

    Un chantier mène à son lot ou à son ouvrage, une réparation aux murs, le secours au château, un métier servi d'abord à ses ateliers.
    """
    from sim.intentions import TYPE_DONNER_UNE_CONSIGNE, TYPE_OUVRIR_GRENIER, TYPE_REPARER_LES_MURS, TYPES_DE_LA_CITE
    toujours = {TYPE_OUVRIR_GRENIER: [_cite.FORTERESSE], TYPE_REPARER_LES_MURS: [_cite.REPARATION]}
    lignes = []
    for ligne in reversed(releve):
        intention = ligne["intention"]
        d_ici = intention.get("cell") == cell_id and intention["type"] in (*TYPES_DE_LA_CITE, TYPE_DONNER_UNE_CONSIGNE)
        if not d_ici and ligne.get("syndics") != cell_id:
            continue
        lot, ouvrage, valeur = intention.get("lot"), intention.get("ouvrage"), intention.get("valeur")
        places = [p for p in (lot, ouvrage) if p is not None] or (
            toujours.get(intention["type"]) or (ateliers.get(valeur, ()) if isinstance(valeur, str) else ()))
        lignes.append({"tick": ligne["tick"], "il_y_a_jours": (monde.ticks_ecoules - ligne["tick"]) * _constantes.TICK_DURATION_DAYS,
                       "geste": intention["type"], "syndics": "syndics" in ligne, "regle": ligne["raison"].get("regle"), "lot": lot, "ouvrage": ouvrage,
                       "usage": intention.get("usage"), "consigne": intention.get("consigne"), "valeur": valeur, "kg": intention.get("kg"),
                       "refus": ligne.get("refus"), "lieux": [_lieu(ville, place) for place in places]})
        if len(lignes) >= _consignes.charger_regles().livre["gestes"]:
            break
    return lignes


def _plan(monde, cell_id, ville, servis) -> dict:
    """Ce que le plan de la ville lui vaut (`sim.quartiers`), chaque ligne menant au lieu.

    `attendu` : ce qu'il promet en `ans` années. `eaux` : où l'on boit, du plus sale au plus clair, et ce qui y salit
    l'eau. `vues` : combien de maisons et de foyers sous chaque mot, et où sont celles du pire. `incendies`, `fievres` : les
    derniers, du plus récent au plus ancien ; un feu mène à ses maisons, une fièvre à l'eau d'où elle est partie.
    """
    lu, au_plus = _quartiers.document_des_quartiers(monde, cell_id), _consignes.charger_regles().livre["malheurs"]
    foyers, vues = {l["lot"]: l["foyers"] for l in servis["logis"]}, []
    for rang, vue in enumerate(lu["vues"]):
        par_mot = [[m["lot"] for m in lu["maisons"] if m["classes"][rang] == classe] for classe in range(len(vue["mots"]))]
        pire = max((classe for classe, lots in enumerate(par_mot) if lots), default=0)
        vues.append({"vue": vue["vue"], "nom": vue["nom"], "dit": vue["dit"], "pire": pire, "lieux": [_lieu(ville, lot) for lot in par_mot[pire]],
                     "mots": [{"mot": mot, "maisons": len(lots), "foyers": sum(foyers.get(lot, 0) for lot in lots)} for mot, lots in zip(vue["mots"], par_mot)]})
    eaux = [{**{cle: p[cle] for cle in ("nom", "sorte", "habitants", "souillure", "classe", "mot", "fievres")}, "lieux": [_au_point_d_eau(ville, p)],
             "souillent": [{"usage": s["usage"], "nom": s["nom"], "maisons": len(s["lots"]), "part": s["part"], "lieux": [_lieu(ville, lot) for lot in s["lots"]]}
                           for s in p["souillent"]]}
            for p in sorted(lu["points"], key=lambda p: (-p["souillure"], p["nom"])) if p["habitants"]]
    return {"ans": lu["ans"], "attendu": lu["attendu"], "eaux": eaux, "vues": vues,
            "incendies": [i | {"lieux": [_lieu(ville, lot) for lot in i["lots"]]} for i in lu["incendies"][:au_plus]],
            "fievres": [f | {"lieux": [_au_point_d_eau(ville, f)]} for f in lu["fievres"][:au_plus]]}


def document_du_livre(monde, cell_id, releve=()):
    """Le livre de la ville au soir du dernier jour, ou None sans ville dessinée. `releve` : le journal des gestes de l'IA.

    `bras` : qui travaille où. `biens` et `matieres` : ce qui attend à la halle, ce qui y est entré et en est sorti depuis
    trente jours, ce qui en manque au bourg et pourquoi. `grain` : le panier du bourg et le grenier du maître, poste par poste.
    `plan` : l'eau, la foule, le feu, la fièvre et les chemins. `jours` : les jours que couvrent ces comptes, moins de trente
    au début du monde.
    """
    etat, ville, servis = getattr(monde, "metiers", {}).get(cell_id), _cite.lire_cite(monde, cell_id), _metiers.document_des_metiers(monde, cell_id)
    if servis is None:
        return None
    regles, du_mois = _metiers.charger_regles(), servis["flux_30j"]
    ville.degats = _siege.document_des_degats(monde, cell_id)
    populations = [l.population for l in sorted(monde.cells[cell_id].lieux, key=lambda l: l.rang)]
    travail = _metiers.au_travail(ville, servis["foyers"])
    ateliers = {}
    for a in servis["ateliers"]:
        ateliers.setdefault(a["usage"], []).append(a["lot"] if a["commun"] is None else a["commun"])
    halle = _metiers.commun(ville.site, "halle")
    biens = []
    for b in servis["biens"]:
        # Un bien pour les habitants manque quand tous n'en sont pas pourvus ; une matière d'atelier, quand un atelier l'attend.
        manque = b["couverture"] < 1 if b["couverture"] is not None else any(m == b["bien"] for _raison, m in etat.arrets.values())
        cause = _cause(regles, etat, travail, populations, b["bien"]) if manque else None
        biens.append({**{cle: b[cle] for cle in ("bien", "nom", "dit", "couverture")}, **_a_la_halle(b["bien"], b["stock_kg"], du_mois),
                      "besoin_kg_par_jour": _metiers.besoin_du_bourg(regles, b["bien"], populations),
                      "cause": None if cause is None else cause | {"lieux": [_lieu(ville, place) for place in ateliers.get(cause["usage"], ())]},
                      "lieux": [_lieu(ville, halle["nom"])] if halle else []})
    matieres = []
    for m in servis["matieres"]:
        source = regles.matieres[m["matiere"]]
        reste = _metiers.limite_du_jour(monde, cell_id, regles, ville, travail.etables, etat.tires, m["matiere"])
        matieres.append({**{cle: m[cle] for cle in ("matiere", "nom", "dit")}, **_a_la_halle(m["matiere"], m["stock_kg"], du_mois),
                         "pour": [usage for usage, a in regles.ateliers.items() if m["matiere"] in a["matieres"]],
                         "donne_kg_par_jour": reste if source["source"] == _metiers.PAYS else None, "epuisee": reste <= 0,
                         "manque": any(matiere == m["matiere"] for _raison, matiere in etat.arrets.values()),
                         "lieux": [_d_ou_elle_vient(ville, source)]})
    return {"cell_id": cell_id, "nom": servis["nom"], "habitants": servis["habitants"], "foyers": servis["foyers"], "tick": servis["tick"],
            "date": servis["date"], "jours": min(monde.ticks_ecoules, _constantes.FENETRE_FLUX_TICKS) * _constantes.TICK_DURATION_DAYS,
            "bras": _bras(monde, cell_id, regles, servis, ville), "biens": biens, "matieres": matieres,
            "grain": _grain(monde, cell_id, du_mois, ville, ateliers), "plan": _plan(monde, cell_id, ville, servis),
            "consignes": _consignes.document_des_consignes(monde, cell_id),
            "gestes": _gestes(monde, cell_id, ville, releve, ateliers)}
