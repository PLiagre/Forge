"""La page du trésor : ce qu'il a, ce que le mois lui apporte, et les deux réglages qui le changent ; et sa case au
bandeau.

Une vue dérivée (`sim/pages.py`) de `monnaie.document_du_tresor` : le mois passé et un mois ordinaire, ligne à ligne,
puis l'impôt et le train de la cour avec ce que chaque choix rapporte ou coûte. Rien n'est décidé ici.
"""
from sim import monnaie as _monnaie
from sim.guerre import ecrire_nombre
from sim.intentions import TYPE_FIXER_IMPOT, TYPE_TENIR_LA_COUR
from sim.pages import (MESURE, REGLAGE, TITRE, UNE_PAGE, bulle, case, compte, dire_date, dire_signe, geste, jauge, ligne, pour_cent,
                       rangee, section, signe, ton_du_signe, vers)

TRESOR, BANDEAU = "tresor", "bandeau"
I_FLORINS, I_IMPOT, I_COUR, I_DEPARTS = "BarreDuPays/tresor", "Tresor/impot", "Tresor/cour", "Grandeurs/baluchon"
_ICONES = {
    _monnaie.IMPOT: I_IMPOT, _monnaie.VASSAUX: "Cabinet/ecu", _monnaie.MINES: "Matieres/pierre",
    _monnaie.BUTIN: "AlertesEtOrdres/attaque", _monnaie.SUZERAIN: "Cabinet/couronne", _monnaie.COUR: I_COUR,
    _monnaie.GAGES: "Etat/conseil", _monnaie.DONS: "Diplomatie/cadeau", _monnaie.VOLS: "AlertesEtOrdres/sac_vide",
    _monnaie.SOLDE: "BarreDuPays/hommes", _monnaie.CHANTIERS: "AlertesEtOrdres/chantier",
    _monnaie.CADEAUX: "Diplomatie/cadeau", _monnaie.DOTS: "Diplomatie/cadeau", _monnaie.SUCCESSION: "AlertesEtOrdres/defi",
    _monnaie.REQUETES: "Etat/requete", _monnaie.INTRIGUES: "Intrigue/homme", _monnaie.HONNEURS: "Missions/eglise",
    _monnaie.PEAGES: "Commerce/peage", _monnaie.FOIRES: "Commerce/foire", _monnaie.GRAIN: "BarreDuPays/grain",
    _monnaie.INTERETS: "Commerce/pret", _monnaie.EMPRUNTS: "Commerce/pret", _monnaie.TERRES: "Cabinet/terres",
    _monnaie.REFONTE: "Commerce/refonte"}
# La concorde et le renom bougent de moins d'un point par mois.
DECIMALES = 2


def _bulle_du_tresor(lu) -> dict:
    solde, engages = lu["solde_prevu"], lu["florins"] - lu["libres"]
    lignes = [ligne("Dans les coffres", ecrire_nombre(lu["florins"], 0), TITRE)]
    if engages > 0:
        lignes.append(compte("Déjà engagés", -engages))
    if lu["en_route"] > 0:
        lignes.append(compte("En route vers vous", lu["en_route"]))
    return bulle("Trésor", *lignes, compte("Par mois", solde), ligne("Prochains comptes", dire_date(lu["prochains_comptes"])))


def _mesure(lu) -> dict:
    solde = lu["solde_prevu"]
    return rangee("florins", ecrire_nombre(lu["florins"], 0), case(f"florins, {dire_signe(solde)} par mois", ton_du_signe(solde)),
                  icone=I_FLORINS, ton=TITRE, infobulle=_bulle_du_tresor(lu))


def _mois(lu) -> dict:
    """Les lignes du mois passé et celles d'un mois ordinaire, côte à côte, puis ce qui en reste."""
    clos, prevu = ({l["ligne"]: l["florins"] for l in lu[cle]} for cle in ("clos", "prevu"))
    noms = {l["ligne"]: l["nom"] for cle in ("clos", "prevu") for l in lu[cle]}

    def comptes(cle, nom, icone, passe, ordinaire, **plus) -> dict:
        return rangee(cle, nom, signe(passe), signe(ordinaire), icone=icone,
                      infobulle=bulle(nom, compte("Le mois passé", passe, " florins"), compte("Un mois ordinaire", ordinaire, " florins")), **plus)

    rangees = [comptes(cle, noms[cle], _ICONES[cle], clos.get(cle, 0), prevu.get(cle, 0)) for cle in _monnaie.LIGNES if cle in noms]
    rangees.append(comptes("reste", "Reste", I_FLORINS, sum(clos.values()), sum(prevu.values()), ton=TITRE))
    return section("Recettes et dépenses", rangees, droite="mois passé · ordinaire")


def reglage(c, titre, icone, lu, sorte, champ, effets) -> dict:
    """Un réglage : une rangée par choix, celui qui vaut marqué ; un clic sur un autre l'ordonne. `effets(choix)` : les
    cases et les lignes de ce qu'il change d'autre que les florins."""
    rangees = []
    for choix in lu["choix"]:
        dit, (cases, lignes) = f"{titre} : {choix['nom'].lower()}", effets(choix)
        infobulle, choisi = bulle(dit, compte("Par mois", choix["florins"], " florins"), *lignes), choix["id"] == lu["choisi"]
        rangees.append(rangee(choix["id"], choix["nom"], *cases, signe(choix["florins"]), choisie=choisi, infobulle=infobulle, icone=icone,
                              agir=None if choisi else geste(dit, icone, {"type": sorte, "maison": c.maison, champ: choix["id"]},
                                                             infobulle=infobulle)))
    return section(titre, rangees, droite="florins par mois", forme=REGLAGE)


def _effets_de_l_impot(niveau) -> tuple:
    cases, lignes = [], []
    if niveau["concorde"]:
        cases.append(jauge("concorde", niveau["concorde"], DECIMALES))
        lignes.append(compte("Concorde par mois", niveau["concorde"], decimales=DECIMALES))
    if niveau["departs"]:
        texte, ton = pour_cent("departs", niveau["departs"])
        cases.append(case(texte, ton, I_DEPARTS))
        lignes.append(ligne("Départs", texte, ton))
    return cases, lignes


def _effets_de_la_cour(train) -> tuple:
    if not train["renom"]:
        return [], []
    return [jauge("renom", train["renom"], DECIMALES)], [compte("Renom par mois", train["renom"], decimales=DECIMALES)]


def page_du_tresor(c) -> dict:
    entete = {"titre": "Trésor", "icone": I_FLORINS}
    if _monnaie.monnaie_de(c.monde) is None:
        return entete | {"sections": [section(None, vide="Ce monde n'a pas de monnaie.")]}
    lu = _monnaie.document_du_tresor(c.monde, c.maison)
    return entete | {"sections": [
        section(None, [_mesure(lu)], forme=MESURE), _mois(lu),
        reglage(c, "Impôt", I_IMPOT, lu["impot"], TYPE_FIXER_IMPOT, "niveau", _effets_de_l_impot),
        reglage(c, "Cour", I_COUR, lu["cour"], TYPE_TENIR_LA_COUR, "train", _effets_de_la_cour)]}


def page_du_bandeau(c) -> dict:
    """Ce que le bandeau du haut lit ici, une rangée par case : sa valeur, puis ce qu'un mois y change."""
    entete = {"titre": "Bandeau", "icone": I_FLORINS}
    if _monnaie.monnaie_de(c.monde) is None:
        return entete | {"sections": []}
    lu = _monnaie.document_du_tresor(c.monde, c.maison)
    return entete | {"sections": [section(None, [
        rangee("florins", "Trésor", case(ecrire_nombre(lu["florins"], 0), TITRE), signe(lu["solde_prevu"]), icone=I_FLORINS,
               infobulle=_bulle_du_tresor(lu), mene=vers(UNE_PAGE, TRESOR))])]}


PAGES = {TRESOR: page_du_tresor, BANDEAU: page_du_bandeau}
