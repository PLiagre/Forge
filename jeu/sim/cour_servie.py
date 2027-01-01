"""La cour servie : `GET /famille/cour?maison=M`, ce que chacun y pense de chacun, les liens, les promesses, ce qu'on sait
des complots, les écartés et les gestes qu'on peut faire. Une vue dérivée sans écriture.

Les points ne sont pas arrondis et aucune phrase ne porte d'identifiant.
"""
import sim.constants as _constantes
from sim import complot as _complot
from sim import complot_servi as _servi
from sim import cour as _cour
from sim import famille as _famille
from sim import gestes_de_la_cour as _gestes
from sim.famille_servie import _Lecture
from sim.maisons_servies import MaisonInconnue


def _date(tick) -> dict | None:
    return None if tick is None else _famille.date_de(tick)


def _regard(cour, de, vers) -> dict:
    raisons = cour.raisons(de, vers)
    return {"de": de, "vers": vers, "total": cour.total(raisons),
            "raisons": [raison | {"depuis": _date(raison["depuis"]), "fin": _date(raison["fin"])} for raison in raisons]}


def _liens(monde, cour) -> list:
    """Les liens entre deux personnes de la cour ; `nom` : ce que la seconde est à la première, accordé à elle."""
    etat, gens = _cour.cour_de(monde), {p.id: p for p in cour.gens}
    lus = () if etat is None else sorted(etat.liens.items())
    return [{"sorte": lien["sorte"], "nom": cour.regles.liens[lien["sorte"]]["noms"][gens[autre].sexe],
             "personnes": [un, autre], "depuis": _date(lien["depuis"])}
            for (un, autre), lien in lus if un in gens and autre in gens]


def _promesses(monde, cour) -> list:
    """Les promesses de la maison à des gens de sa cour, avec les jours qui restent pour les tenir."""
    etat, gens = _cour.cour_de(monde), {p.id for p in cour.gens}
    lues = () if etat is None else sorted(etat.promesses.items())
    regle = cour.regles.promesse
    return [{"personne": personne, "quoi": promesse["quoi"], "quoi_nom": regle["quoi"][promesse["quoi"]],
             "jours": max(0, regle["jours"] - (monde.ticks_ecoules - promesse["depuis"]) * _constantes.TICK_DURATION_DAYS)}
            for personne, promesse in lues if promesse["maison"] == cour.maison and personne in gens]


def _signes(signes) -> list:
    return [{"texte": texte, "date": _date(tick)} for tick, texte in signes]


def _le_complot(su) -> dict | None:
    """Celui qui court, tel qu'on le connaît : sa sorte ne se sait qu'à la preuve."""
    if su.complot is None:
        return None
    lu = su.complot
    return {"etat": lu["etat"], "signes": _signes(lu["signes"]), "meneur": lu["meneur"], "cible": lu["cible"],
            "sorte": None, "sorte_nom": None}


def _les_affaires(su) -> list:
    """Les affaires qu'on connaît, les dernières d'abord ; None pour ce qu'on en ignore."""
    regles = _complot.charger_regles()
    lues = []
    for a in su.affaires:
        sorte = regles.sortes[a["sorte"]]
        raisons = None if a["raisons"] is None else [{"nom": nom, "points": points} for nom, points in a["raisons"]]
        lues.append({"identifiant": a["identifiant"], "sorte": a["sorte"], "nom": sorte.nom, "dit": sorte.dit,
                     "issue": a["issue"], "issue_nom": regles.issues[a["issue"]], "debut": _date(a["debut"]),
                     "date": _date(a["tick"]), "meneur": a["meneur"], "cible": a["cible"], "complices": a["complices"],
                     "noms": a["noms"], "motifs": a["motifs"], "chance": a["chance"], "raisons": raisons,
                     "signes": _signes(a["signes"]), "florins": a["florins"], "reponse": a["reponse"]})
    return lues


def _les_ecartes(monde, maison) -> list:
    noms = _complot.charger_regles().ecarter
    return [{"personne": e["individu"].id, "nom": e["individu"].nom, "comment": e["comment"], "comment_nom": noms[e["comment"]],
             "depuis": _date(e["depuis"]), "jours": e["jours"]} for e in _servi.ecartes_de(monde, maison)]


def _l_enquete(monde, maison) -> dict:
    """Ce qu'elle coûte et donne, son refus, et les jours qui restent à celle qui court (0 : aucune)."""
    regles, cour = _complot.charger_regles().enquete, _cour.cour_de(monde)
    reste = 0 if cour is None else max(0, cour.enquetes.get(maison, 0) - monde.ticks_ecoules)
    return {"sceau": regles["sceau"], "jours": regles["jours"], "facteur": regles["facteur"],
            "refus": _gestes.refus_d_enqueter(monde, maison), "reste": reste * _constantes.TICK_DURATION_DAYS}


def _ecarter(monde, cour, personne) -> list:
    """Éloigner et arrêter : leur prix en Droit, avec la preuve qu'on a ou sans, et leur refus."""
    regles = _complot.charger_regles().ecarter
    preuve = _cour.cour_de(monde) is not None and _complot.preuve(monde, cour.maison, personne) is not None
    couts = regles["droit_avec_preuve" if preuve else "droit_sans_preuve"]
    return [{"comment": comment, "nom": regles[comment], "droit": couts[comment], "preuve": preuve,
             "refus": _gestes.refus_d_ecarter(monde, cour.maison, personne, comment, lecture=cour)}
            for comment in _complot.COMMENT]


def _les_gestes(monde, cour) -> list:
    """Pour chacun, sauf qui gouverne : le don et les promesses, leur prix et leur refus, puis l'écarter."""
    maison, gouvernant = cour.maison, cour.gouvernant
    if gouvernant is None:
        return []
    prix, promesses = _gestes.prix_d_un_don(monde, maison), cour.regles.promesse["quoi"]
    return [{"personne": p.id,
             "don": {"florins": prix, "refus": _gestes.refus_du_don(monde, maison, p.id, lecture=cour)},
             "promesses": [{"quoi": quoi, "nom": nom,
                            "refus": _gestes.refus_de_promettre(monde, maison, p.id, quoi, lecture=cour)}
                           for quoi, nom in promesses.items()],
             "ecarter": _ecarter(monde, cour, p.id)}
            for p in cour.gens if p.id != gouvernant.id]


def document_de_la_cour(monde, maison, noms=None, pays=None) -> dict:
    """La cour d'une maison au tick courant ; `noms` et `pays` : comme pour `/famille`."""
    lecture = _Lecture(monde, noms, pays)
    if maison not in lecture.par_id:
        raise MaisonInconnue(maison)
    cour = _cour.Lecture(monde, maison, lecture.enfants)
    gouvernant = cour.gouvernant
    su = _servi.ce_qu_on_sait(monde, maison)
    return {
        "maison": maison, "nom": lecture.nom_de_maison(maison), **lecture.entete(),
        "gouvernant": None if gouvernant is None else gouvernant.id,
        "personnes": [{"id": p.id, "nom": p.nom, "sexe": p.sexe, "age": _famille.age(p, lecture.tick), "maison": p.maison,
                       "charge": lecture.charge(p)} for p in cour.gens],
        "regards": [_regard(cour, de.id, vers.id) for de in cour.gens for vers in cour.gens if de.id != vers.id],
        "liens": _liens(monde, cour), "promesses": _promesses(monde, cour), "gestes": _les_gestes(monde, cour),
        "complot": _le_complot(su), "affaires": _les_affaires(su), "ecartes": _les_ecartes(monde, maison),
        "enquete": _l_enquete(monde, maison),
    }
