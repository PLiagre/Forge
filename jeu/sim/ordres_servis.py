"""Les pages des trois ordres et des lois : ce que la noblesse, les villes et le clergé pensent de leur prince, ce que cela
change, les privilèges qu'il leur accorde, et les lois qu'il donne.

Une vue dérivée (`sim/pages.py`) : elle lit `sim/ordres.py` et `sim/lois.py` et n'écrit rien. La loyauté se lit aujourd'hui ;
ce qu'elle change, tel que le milieu du mois l'a jugé. Chaque refus est celui que le dépôt rendrait.
"""
import math

from sim import gestes_d_etat as _gestes
from sim import jauges as _jauges
from sim import lois as _lois
from sim import modificateurs as _modificateurs
from sim import ordres as _ordres
from sim.constants import dire_date
from sim.diplomatie_servie import I_HOMMES, I_OPINION, dire_annees
from sim.guerre import ecrire_nombre
from sim.pages import (BON, MAUVAIS, NORMAL, SOURD, TITRE, UNE_PAGE, bulle, case, compte, dire_signe, geste, icone_de_la_grandeur, jauge, ligne,
                       pour_cent, rangee, section, signe, vers)
from sim.phrases import de
from sim.vassalite import DUS, HOMMES

ORDRES, LOIS = "ordres", "lois"
I_ORDRES = {_ordres.NOBLESSE: "Etat/noblesse", _ordres.VILLES: "Etat/villes", _ordres.CLERGE: "Etat/clerge"}
I_LOIS, I_FLORINS, I_DONNEE = "Etat/lois", "BarreDuPays/tresor", "AlertesEtOrdres/coche"
# Ce qu'un taux touche, dit après son nom.
PORTEES = {_modificateurs.ROYAUME: "tout le pays", _modificateurs.BOURGS: "vos bourgs", _modificateurs.FIEFS: "les terres de vos vassaux"}
# Ce que devient une part due ou un prix : son nom, son icône, et s'il est bon qu'il monte.
_FACTEURS = {DUS: ("Ce que vos vassaux vous doivent", I_FLORINS, True), HOMMES: ("Les hommes de vos vassaux", I_HOMMES, True),
             _ordres.LOIS: ("Le prix des lois", I_LOIS, False), _lois.SOLDE: ("La solde de vos hommes", I_FLORINS, False)}
_METIER, _I_METIER = "Le métier de vos capitaines", "Bataille/capitaine"
_POUR_CENT, _DECIMALES = 100, 2


def decimales(points) -> int:
    """Les chiffres après la virgule qu'il faut pour écrire ce nombre, deux au plus : « 4 », « 0,3 », « 0,25 »."""
    return next((n for n in range(_DECIMALES) if round(points, n) == points), _DECIMALES)


# --- Ce qu'un état, un privilège, une loi ou une réponse change : des cases, et les lignes qui les disent ---------

def dire_les_taux(par_portee, ou) -> tuple:
    """`(cases, lignes)` de taux rangés par portée ; `ou(portee)` : ce que cette portée touche, en mots."""
    grandeurs, cases, lignes = _modificateurs.charger_donnees().grandeurs, [], []
    for portee, taux in par_portee.items():
        for grandeur, valeur in taux.items():
            texte, ton = pour_cent(grandeur, valeur)
            cases.append(case(texte, ton, icone_de_la_grandeur(grandeur)))
            lignes.append(ligne(f"{grandeurs[grandeur].nom}, {ou(portee)}", texte, ton))
    return cases, lignes


def dire_les_points(ecarts, par_mois=False) -> tuple:
    """`(cases, lignes)` de ce que gagnent ou perdent des jauges et des réserves."""
    regles, cases, lignes = _jauges.charger_regles(), [], []
    noms = {cle: table["nom"] for cle, table in (*regles.jauges.items(), *regles.points.items())}
    for cle, points in ecarts.items():
        cases.append(jauge(cle, points, decimales(points)))
        lignes.append(compte(noms[cle] + (" par mois" if par_mois else ""), points, decimales=decimales(points)))
    return cases, lignes


def _dire_les_facteurs(facteurs) -> tuple:
    cases, lignes = [], []
    for cle, facteur in facteurs.items():
        nom, icone, mieux_haut = _FACTEURS[cle]
        texte, ton = f"{dire_signe((facteur - 1) * _POUR_CENT)} %", BON if (facteur > 1) == mieux_haut else MAUVAIS
        cases.append(case(texte, ton, icone))
        lignes.append(ligne(nom, texte, ton))
    return cases, lignes


def _joindre(*lues) -> tuple:
    return [c for cases, _lignes in lues for c in cases], [l for _cases, lignes in lues for l in lignes]


def _dire_les_effets(effets) -> tuple:
    return _joindre(dire_les_taux(effets.modificateurs, PORTEES.get), dire_les_points(effets.jauges, par_mois=True))


def _dire_la_loyaute(c, loyaute) -> list:
    """Ce que chaque ordre que le pays a en pense."""
    noms = _ordres.charger_regles().ordres
    return [compte(noms[ordre].nom, points) for ordre, points in loyaute.items() if ordre in c.lecture.poids_des_ordres(c.maison)]


# --- Les ordres -------------------------------------------------------------------------------------------------

def _en_un_mot(ordre, nom) -> str:
    """« Mécontente », sous le titre qui dit déjà « Noblesse »."""
    mot = nom.removeprefix(ordre.nom).strip()
    return mot[:1].upper() + mot[1:]


def _ce_que_dit_un_etat(ordre, seuils, poids) -> list:
    """À partir de quelle loyauté cet ordre change d'état, et ce que cela change."""
    lignes = []
    for etat, ton in ((_ordres.FIDELE, BON), (_ordres.MECONTENT, MAUVAIS), (_ordres.COLERE, MAUVAIS)):
        lignes.append(ligne(f"{_en_un_mot(ordre, ordre.etats[etat].nom)}, dès {dire_signe(seuils[etat])}", None, TITRE))
        lignes += _dire_les_effets(ordre.etats[etat].effets)[1]
        if etat == _ordres.MECONTENT and poids >= seuils["poids_pour_s_opposer"]:
            lignes.append(ligne("Refuse les lois qui lui déplaisent", None, MAUVAIS))
    return lignes


def _ce_qu_il_pense(c, ordre, poids) -> dict:
    """L'état de l'ordre, ce qu'il change, et pourquoi il pense cela."""
    regles, loyaute = _ordres.charger_regles(), c.lecture.loyaute(c.maison, ordre.identifiant)
    etat = _ordres.etat_de(loyaute)
    juge = _ordres.ordres_de(c.monde).etats.get(c.maison, {}).get(ordre.identifiant)
    cases = [] if juge is None else _dire_les_effets(ordre.etats[juge[0]].effets)[0]
    nom = _en_un_mot(ordre, ordre.tranquille if etat is None else ordre.etats[etat].nom)
    raisons = [compte(r["nom"], r["points"]) for r in c.lecture.raisons_de_l_ordre(c.maison, ordre.identifiant) if round(r["points"])]
    return rangee(f"loyaute:{ordre.identifiant}", nom, *cases, signe(loyaute, I_OPINION), icone=I_ORDRES[ordre.identifiant],
                  ton=NORMAL if etat is None else BON if etat == _ordres.FIDELE else MAUVAIS,
                  infobulle=bulle(f"{ordre.nom} : ce qu'on pense de vous", *raisons, compte("En tout", loyaute),
                                  *_ce_que_dit_un_etat(ordre, regles.seuils, poids), phrase=ordre.dit),
                  mene=vers(UNE_PAGE, "vassaux") if ordre.identifiant == _ordres.NOBLESSE else None)


def _un_privilege(c, privilege, tenus) -> dict:
    """Ce qu'il coûte et ce qu'il rapporte ; un clic l'accorde, ou le reprend."""
    regles, tenu = _ordres.charger_regles().des_privileges, privilege.identifiant in tenus
    cases, lignes = _joindre(_dire_les_facteurs(privilege.facteurs), _dire_les_effets(privilege.effets))
    if tenu:
        lignes = [ligne("Accordé le", dire_date(tenus[privilege.identifiant])), *lignes, *_dire_la_loyaute(c, privilege.loyaute),
                  ligne("Le reprendre", f"{dire_signe(regles['repris_points'])} pendant {dire_annees(regles['repris_annees'])}", MAUVAIS)]
    else:
        lignes += [*_dire_la_loyaute(c, privilege.loyaute), ligne("Ne se reprend pas avant", dire_annees(regles["annees_avant_de_reprendre"]))]
    infobulle = bulle(privilege.nom, *lignes, phrase=privilege.dit)
    intention = {"type": _gestes.ACCORDER_A_UN_ORDRE, "maison": c.maison, "privilege": privilege.identifiant, "accorde": not tenu}
    return rangee(f"privilege:{privilege.identifiant}", privilege.nom, *cases, signe(privilege.loyaute[privilege.ordre], I_OPINION), icone=privilege.icone,
                  choisie=tenu, infobulle=infobulle,
                  agir=geste(f"{'Reprendre' if tenu else 'Accorder'} : {privilege.nom.lower()}", privilege.icone, intention, engage=True, infobulle=infobulle,
                             refus=_gestes.verifier(c.monde, intention, c.lecture)[0]))


def page_des_ordres(c) -> dict:
    """Une section par ordre du pays : ce qu'il pense, puis ses privilèges."""
    entete, regles = {"titre": "Les ordres du pays", "icone": I_ORDRES[_ordres.NOBLESSE]}, _ordres.charger_regles()
    if _ordres.ordres_de(c.monde) is None:
        return entete | {"sections": [section(None, vide="Ce monde n'a pas d'ordres.")]}
    tenus = _ordres.privileges_de(c.monde, c.maison)
    return entete | {"sections": [
        section(regles.ordres[ordre].nom, [_ce_qu_il_pense(c, regles.ordres[ordre], poids),
                                           *(_un_privilege(c, p, tenus) for p in regles.privileges.values() if p.ordre == ordre)],
                droite=f"{ecrire_nombre(poids * _POUR_CENT, 0)} % {regles.ordres[ordre].pese}") for ordre, poids in c.lecture.poids_des_ordres(c.maison).items()]}


# --- Les lois ------------------------------------------------------------------------------------------------------

def dire_la_reserve(libres, nom) -> str:
    """« 92 points de Plume », « 1 point d'Épée » : ce qui reste entier dans une réserve."""
    entiers = max(0, math.floor(libres))
    return f"{ecrire_nombre(entiers, 0)} point{'s' if entiers > 1 else ''} {de(nom)}"


def _une_loi(c, loi, donnees, libres) -> dict:
    """Ce qu'elle change et ce qu'elle coûte ; un clic la donne, pour toujours."""
    regles, reserve = _lois.charger_regles(), _jauges.charger_regles().points[loi.domaine]["nom"]
    donnee, cout = loi.identifiant in donnees, _lois.cout(c.monde, c.maison, loi.identifiant)
    cases, lignes = _joindre(_dire_les_effets(loi.effets), dire_les_points(loi.points, par_mois=True), _dire_les_facteurs(loi.facteurs))
    if loi.metier:
        cases.append(signe(loi.metier, _I_METIER))
        lignes.append(compte(_METIER, loi.metier))
    if loi.loyaute:
        lignes += [*_dire_la_loyaute(c, loi.loyaute), ligne("On s'y fait en", dire_annees(regles.annees_pour_s_y_faire), SOURD)]
    if loi.contre is not None:
        lignes.append(ligne("Exclut", regles.lois[loi.contre].nom, MAUVAIS))
    if donnee:
        lignes.insert(0, ligne("Donnée le", dire_date(donnees[loi.identifiant])))
        cases.append(case(None, BON, I_DONNEE))
    else:
        lignes.append(ligne("Coûte", f"{ecrire_nombre(cout, 0)} points {de(reserve)}", NORMAL if libres[loi.domaine] >= cout else MAUVAIS))
        cases.append(case(ecrire_nombre(cout, 0), TITRE if libres[loi.domaine] >= cout else SOURD))
    infobulle = bulle(loi.nom, *lignes, phrase=loi.dit)
    intention = {"type": _gestes.DONNER_UNE_LOI, "maison": c.maison, "loi": loi.identifiant}
    fermee = not donnee and (loi.contre in donnees or loi.apres is not None and loi.apres not in donnees)
    return rangee(loi.identifiant, loi.nom, *cases, icone=loi.icone, choisie=donnee, ton=SOURD if fermee else NORMAL, infobulle=infobulle,
                  agir=None if donnee else geste(f"Loi : {loi.nom.lower()}", loi.icone, intention, engage=True, infobulle=infobulle,
                                                 refus=_gestes.verifier(c.monde, intention, c.lecture)[0]))


def page_des_lois(c) -> dict:
    """Une section par domaine, avec les points qui le paient ; la dernière colonne est le prix."""
    from sim.intentions import points_libres
    entete, regles = {"titre": "Les lois du pays", "icone": I_LOIS}, _lois.charger_regles()
    if _lois.lois_de(c.monde) is None:
        return entete | {"sections": [section(None, vide="Ce monde n'a pas de lois.")]}
    donnees, libres, noms = _lois.donnees_par(c.monde, c.maison), points_libres(c.monde, c.maison), _jauges.charger_regles().points
    return entete | {"sections": [
        section(nom, [_une_loi(c, loi, donnees, libres) for loi in regles.lois.values() if loi.domaine == domaine],
                droite=f"{dire_la_reserve(libres[domaine], noms[domaine]['nom'])} · prix") for domaine, nom in regles.domaines.items()]}


PAGES = {ORDRES: page_des_ordres, LOIS: page_des_lois}
