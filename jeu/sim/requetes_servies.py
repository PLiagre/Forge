"""La fenêtre d'une requête : qui demande, ce que pensent ceux que la réponse touche, et ce que chaque réponse change.

Une vue dérivée (`sim/decisions_servies.py`) : elle lit `sim/requetes.py` et n'écrit rien. Chaque refus est celui que le dépôt
rendrait, et les florins, ceux que la réponse prendrait vraiment aujourd'hui.
"""
from sim import requetes as _requetes
from sim import vassalite as _vassalite
from sim.diplomatie_servie import I_NON, I_OPINION, I_OUI, dire_annees, nombre
from sim.economie_ia import MOIS_DE_L_ANNEE
from sim.guerre import ecrire_nombre
from sim.ordres_servis import I_FLORINS, I_ORDRES, ORDRES, PORTEES, dire_les_points, dire_les_taux
from sim.pages import MAUVAIS, SOURD, UNE_PAGE, UNE_TERRE, bulle, case, compte, decision, geste, ligne, rangee, signe, vers
from sim.phrases import a, accorde, de, le, sujet

I_BOURG, I_ACCORDE = "Cabinet/bourg", "Cabinet/sceau_cire"
_POUR_CENT = 100


def _duree(annees) -> str:
    """« 3 ans », « 6 mois »."""
    return dire_annees(annees) if annees >= 1 else f"{ecrire_nombre(annees * MOIS_DE_L_ANNEE, 0)} mois"


def _dire(c, requete):
    """`(acteur, forme) → texte` pour les textes de cette requête."""
    siege = c.releve.lieu

    def dire(acteur, forme):
        if acteur == _requetes.LIEU:
            nom = siege(requete.cell_id, requete.rang)
        else:
            maison = getattr(requete, acteur)
            nom = c.nom(maison)
            if forme == "court":
                fiche = c.releve.par_id[maison]
                return siege(fiche.cell_id, fiche.rang)
        if "|" in forme:
            return accorde(nom, *forme.split("|"))
        return {"": le, "sujet": sujet, "de": de, "a": a}[forme](nom)
    return dire


# --- Ce qu'une réponse change ------------------------------------------------------------------

def _florins(c, requete, choix) -> tuple:
    florins = _requetes.florins_de(c.lecture, c.maison, requete, choix)
    if not florins:
        return [], []
    return [signe(florins, I_FLORINS)], [compte("Votre trésor", florins, " florins")]


def _aux_ordres(c, choix) -> tuple:
    from sim import ordres
    noms, siens = ordres.charger_regles().ordres, c.lecture.poids_des_ordres(c.maison)
    lus = [(ordre, points) for ordre, points in choix.ordres.items() if ordre in siens]
    return [signe(points, I_ORDRES[ordre]) for ordre, points in lus], [compte(noms[ordre].nom, points) for ordre, points in lus]


def _aux_gens(c, requete, choix) -> tuple:
    """Ce qu'en retient chaque maison que la réponse touche, et le privilège qu'elle en reçoit."""
    from sim import diplomatie
    souvenirs, privileges = c.lecture.regles.souvenirs, _vassalite.charger_regles().privileges
    cases, lignes = [], []
    if choix.privilege is not None:
        privilege = privileges[choix.privilege]
        cases.append(signe(privilege.humeur, I_OPINION))
        lignes += [compte(c.nom(requete.vassal), privilege.humeur), ligne("Reçoit", privilege.nom.lower())]
        if privilege.dus != 1:
            lignes.append(ligne("Ses devoirs", f"−{ecrire_nombre((1 - privilege.dus) * _POUR_CENT, 0)} %", MAUVAIS))
    for acteur, reponse in choix.gens.items():
        points = souvenirs[diplomatie.FAVEUR if reponse == _requetes.FAVEUR else diplomatie.DEMANDE_REFUSEE].points
        cases.append(signe(points, I_OPINION))
        lignes.append(compte(c.nom(getattr(requete, acteur)), points))
    return cases, lignes


def _aux_taux(c, requete, choix) -> tuple:
    """Chaque taux posé, ce qu'il touche et pour combien de temps."""
    def ou(portee):
        if portee in PORTEES:
            return PORTEES[portee]
        return f"autour {de(c.releve.lieu(requete.cell_id))}" if portee == "cellule" else a(c.releve.lieu(requete.cell_id, requete.rang))
    cases, lignes = dire_les_taux(choix.modificateurs, ou)
    return cases, [*lignes, ligne("Pendant", _duree(choix.annees), SOURD)] if lignes else []


def _icone(sorte, choix) -> str:
    """Celle de ce que la réponse coûte d'abord ; la réponse par défaut a toujours la même."""
    if choix.identifiant == sorte.par_defaut:
        return I_NON
    if choix.florins > 0:
        return "Cabinet/recevoir"
    if choix.florins < 0:
        return I_FLORINS
    reserve = next(iter(_requetes.points_demandes(choix)), None)
    if reserve is not None:
        return f"BarreDuPays/{reserve}"
    return I_ACCORDE if choix.privilege is not None or choix.modificateurs else I_OUI


def _reponse(c, requete, sorte, choix, dire) -> tuple:
    """`(geste, cases)` d'une réponse."""
    cases, lignes = [], []
    for lues in (_florins(c, requete, choix), dire_les_points({**choix.points, **choix.jauges}), _aux_ordres(c, choix), _aux_gens(c, requete, choix),
                 _aux_taux(c, requete, choix)):
        cases += lues[0]
        lignes += lues[1]
    nom = _requetes.remplir(choix.nom, dire)
    intention = {"type": _requetes.REPONDRE, "maison": c.maison, "choix": choix.identifiant}
    return geste(nom, _icone(sorte, choix), intention, libelle=nom, refus=_requetes.verifier(c.monde, intention, c.lecture)[0],
                 infobulle=bulle(nom, *lignes, phrase=_requetes.remplir(choix.dit, dire))), cases


# --- Qui demande, et qui regarde -----------------------------------------------------------------

def _qui(c, requete, sorte) -> list:
    """Ceux que la requête nomme, puis les ordres qu'une de ses réponses touche, avec ce qu'ils pensent aujourd'hui."""
    from sim import ordres
    lecture, rangees = c.lecture, []
    if requete.cell_id is not None:
        lieu = c.monde.cells[requete.cell_id].lieux[requete.rang]
        rangees.append(rangee("lieu", c.releve.lieu(requete.cell_id, requete.rang), case(f"{nombre(lieu.population)} habitants", SOURD), icone=I_BOURG,
                              mene=vers(UNE_TERRE, requete.cell_id)))
    for vassal in filter(None, (requete.vassal, requete.autre)):
        rangees.append(c.pays(f"vassal:{vassal}", vassal, signe(lecture.humeur(vassal), I_OPINION), mene=vers(UNE_PAGE, "vassal", vassal)))
    if requete.voisin is not None:
        rangees.append(c.pays("voisin", requete.voisin, signe(lecture.opinion(requete.voisin, c.maison), I_OPINION), mene=vers(UNE_PAGE, "pays", requete.voisin)))
    touches = {ordre for choix in sorte.choix.values() for ordre in choix.ordres}
    for ordre in lecture.poids_des_ordres(c.maison):
        if ordre in touches:
            loyaute = lecture.loyaute(c.maison, ordre)
            rangees.append(rangee(f"ordre:{ordre}", ordres.charger_regles().ordres[ordre].nom, signe(loyaute, I_OPINION), icone=I_ORDRES[ordre],
                                  mene=vers(UNE_PAGE, ORDRES)))
    return rangees


def cle(requete) -> str:
    """La clé de sa fenêtre : elle ne change pas tant que la requête attend."""
    return f"requete:{requete.identifiant}:{requete.ouverte}"


def requete_a_trancher(c):
    """La requête qui attend la réponse du pays, tant que ceux qu'elle nomme sont là."""
    requete = _requetes.requete_de(c.monde, c.maison)
    if requete is None or not _requetes.tient(c.lecture, c.maison, requete):
        return
    sorte = _requetes.charger_regles().requetes[requete.identifiant]
    dire = _dire(c, requete)
    yield decision(cle(requete), sorte.nom, _requetes.remplir(sorte.dit, dire), max(0, _requetes.jours_pour_repondre(c.monde, requete)),
                   _qui(c, requete, sorte), [_reponse(c, requete, sorte, choix, dire) for choix in sorte.choix.values()],
                   icone=sorte.icone, sinon=_requetes.remplir(sorte.choix[sorte.par_defaut].nom, dire))
