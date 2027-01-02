"""Ce qui réclame l'œil d'une maison : ses alertes du jour, et les nouvelles de l'année.

Une vue dérivée, lue sur l'état du monde au tick courant : rien ne se stocke, rien ne s'écrit. Une alerte dure tant que
sa cause dure, ou quelques jours après un fait d'un jour, puis se tait. Une nouvelle est un fait daté que le monde garde
déjà : une guerre, une place prise, une bataille, une paix, un hommage, la révolte d'un vassal, une promesse jurée ou
rompue, un cadeau, une terre vendue, une banqueroute, un feu, une fièvre, la peste, une famine, un chantier achevé, une
mission accomplie, un complot pris, quelqu'un qu'on écarte de sa cour ou qui y revient, une intrigue, un titre, l'élection d'un empereur, une excommunication, un concile ; dans les familles, une
naissance, une mort, un mariage, une succession. Un cas que la maison tranche porte la clé de sa décision
(`sim/decisions_servies.py`).

Les seuils, les durées et les noms sont ceux de `data/alertes.toml`. Une maison veille sur ses lieux et sur ceux de ses
vassaux : la guerre, la famine et la peste s'y signalent partout, le grain, les chantiers et les siens chez elle seule.
"""
import functools
import math
from pathlib import Path
import tomllib
from types import SimpleNamespace
from typing import NamedTuple

import sim.constants as _constantes
from sim import batiments as _batiments, cite as _cite, conseil as _conseil, diplomatie as _diplomatie
from sim import complot as _complot, complot_servi
from sim import diplomatie_ia as _diplomatie_ia, famille as _famille, famille_vie as _vie, mariage as _mariage
from sim import heritage as _heritage
from sim import succession as _succession
from sim import dette as _dette, empire as _empire, empire_servi, evenements as _evenements, foncier as _foncier, gages as _gages
from sim import guerre as _guerre
from sim import intrigue as _intrigue, intrigue_servie
from sim import marchandises as _marchandises, missions as _missions, monnaie as _monnaie, ordres as _ordres
from sim import paix as _paix, papes as _papes, peste as _peste, quartiers as _quartiers, rencontres as _rencontres
from sim import requetes as _requetes, vassalite as _vassalite
from sim.chantiers import salaire_journee_kg
from sim.departs import ration_journaliere, reserve_en_jours
from sim.famille_servie import dire_le_fait
from sim.model import lire_stock_marchandise
from sim.pages import UN_VOLET, UNE_DECISION, UNE_PAGE, VOLET_DE_LA_DIPLOMATIE, vers
from sim.pays_servis import noms_des_pays_tenus
from sim.phrases import a, accorde, de, en_tete, le, sujet
from sim.province_servie import ecrire_masse
from sim.raisons import camps, en_conflit
from sim.registre import Releve, chantiers
from sim.site1400 import villes_dessinees

_CHEMIN = Path(__file__).parents[1] / "data" / "alertes.toml"
DANGER, ATTENTION, INFORMATION, BONNE = "danger", "attention", "information", "bonne"
GRAVITES = (DANGER, ATTENTION, INFORMATION, BONNE)
SIEGE, ATTAQUE, BATAILLE, FAMINE, FIEVRE, INCENDIE = "siege", "attaque", "bataille", "famine", "fievre", "incendie"
GUERRE, PERTE, DEFAITE, EVENEMENT, VIVRES, GRENIER = "guerre", "perte", "defaite", "evenement", "vivres", "grenier"
RESERVE, CHANTIER, OFFRE, PAIX, HOMMAGE = "reserve", "chantier", "offre", "paix", "hommage"
VICTOIRE, PRISE, ACHEVE, PESTE = "victoire", "prise", "acheve", "peste"
APPEL, MENACE, PACTE, RUPTURE, ALLIANCE, CADEAU = "appel", "menace", "pacte", "rupture", "alliance", "cadeau"
DETTE, TERRE, CHERTE, MISSION = "dette", "terre", "cherte", "mission"
REVOLTE, REFUS, ORDRE = "revolte", "refus", "ordre"
SANS_HERITIER, MARIAGE, MALADIE, CONSEIL = "sans_heritier", "mariage", "maladie", "conseil"
DEUIL, NAISSANCE = "deuil", "naissance"
AGENT, INTRIGUE = "agent", "intrigue"
COMPLOT = "complot"
EXCOMMUNIE, ELECTION, TITRE, EMPEREUR, CONCILE = "excommunie", "election", "titre", "empereur", "concile"
SORTES = (SIEGE, ATTAQUE, BATAILLE, PESTE, FAMINE, FIEVRE, INCENDIE, GUERRE, APPEL, REVOLTE, PERTE, DEFAITE, EVENEMENT, COMPLOT, MARIAGE,
          MALADIE, SANS_HERITIER, MENACE, AGENT, ORDRE, REFUS, DETTE, VIVRES, GRENIER, RESERVE, CHANTIER, CHERTE, PACTE, TERRE, OFFRE, RUPTURE, PAIX, HOMMAGE, DEUIL,
          CONSEIL, INTRIGUE, MISSION, ALLIANCE, CADEAU, NAISSANCE, VICTOIRE, PRISE, ACHEVE, EXCOMMUNIE, ELECTION, TITRE,
          EMPEREUR, CONCILE)
_SEUILS = ("reserve_jours", "vivres_jours", "echeance_jours", "cherte_centiemes")
_CENTIEMES = 100
_FAITS_D_UN_JOUR = (INCENDIE, GUERRE, PERTE, DEFAITE, RUPTURE, CADEAU, CONSEIL, VICTOIRE, PRISE, ACHEVE, DEUIL, NAISSANCE, INTRIGUE,
                    TITRE, EMPEREUR, CONCILE)
# Qui régnerait à défaut d'héritier, par le titre qu'il prendrait (`famille_vie.titre_a_defaut`).
_A_DEFAUT = {_vie.LOINTAIN: "un cousin éloigné", _vie.FILS: "un fils que personne ne connaît encore"}
# Comment finit une intrigue que son prince a lui-même arrêtée : il le sait déjà.
_FINS_VOULUES = (_intrigue.ABANDONNEE, _intrigue.RAPPELE)
# Ce que devient un fait de l'Empire ou de l'Église parmi les nouvelles.
_NOUVELLES_DE_L_EMPIRE = {
    _empire.ELEVE: TITRE, _empire.CANDIDAT: EMPEREUR, _empire.ELU: EMPEREUR, _empire.SANS_ELU: EMPEREUR, _empire.DEPOSE: EMPEREUR,
    _empire.VACANCE: EMPEREUR, _papes.FRAPPE: EXCOMMUNIE, _papes.ABSOUS: CONCILE, _papes.OBEDIENCE: CONCILE, _papes.OUVERTURE: CONCILE,
    _papes.NOUVEAU_PAPE: CONCILE, _papes.SANS_EFFET: CONCILE}
# Ceux que tout l'Empire regarde, et ceux que regarde toute l'Église.
_AFFAIRES_DE_L_EMPIRE = (_empire.VACANCE, _empire.DEPOSE, _empire.ELU, _empire.SANS_ELU)
_AFFAIRES_DE_L_EGLISE = (_papes.NOUVEAU_PAPE, _papes.SANS_EFFET)
# Ce qu'un fait de la chronique devient parmi les nouvelles ; la majorité et l'enfant mort-né n'en sont pas.
_NOUVELLES_DES_FAMILLES = {_vie.NAISSANCE: NAISSANCE, _vie.MORT: DEUIL, _vie.SUCCESSION: DEUIL, _mariage.MARIAGE: MARIAGE,
                           _heritage.APANAGE: TERRE, _heritage.HERITAGE: TERRE, _heritage.RETOUR: TERRE,
                           _heritage.PRETENDANT: TERRE, _complot.COMPLOT: COMPLOT, _complot.ELOIGNEMENT: COMPLOT,
                           _complot.ARRESTATION: COMPLOT, _complot.RAPPEL: COMPLOT}


class AlertesInvalides(ValueError):
    """Une donnée des alertes que le monde refuse, avec le champ qu'elle nomme."""


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : des jours entiers, et chaque sorte que le code connaît, dans l'ordre où elle presse."""
    def entier(table, cle, ou, minimum=1):
        valeur = table.get(cle) if isinstance(table, dict) else None
        if type(valeur) is not int or valeur < minimum:
            raise AlertesInvalides(f"{ou}.{cle} : entier d'au moins {minimum} attendu ; reçu {valeur!r}")
    for ou, cles in (("seuils", _SEUILS), ("jours", _FAITS_D_UN_JOUR), ("cas", ("au_plus",)), ("nouvelles", ("jours", "au_plus"))):
        for cle in cles:
            entier(document.get(ou), cle, ou)
    sortes = document.get("sortes")
    if not isinstance(sortes, dict) or set(sortes) != set(SORTES):
        raise AlertesInvalides(f"sortes : {', '.join(SORTES)} attendues")
    for sorte, table in sortes.items():
        if not isinstance(table.get("nom"), str) or not table["nom"].strip():
            raise AlertesInvalides(f"sortes.{sorte}.nom : un nom attendu")
        if table.get("gravite") not in GRAVITES:
            raise AlertesInvalides(f"sortes.{sorte}.gravite : {', '.join(GRAVITES)} attendues ; reçu {table.get('gravite')!r}")
    rangs = [GRAVITES.index(table["gravite"]) for table in sortes.values()]
    if rangs != sorted(rangs):
        raise AlertesInvalides("sortes : de la plus grave à la moins grave, attendu")
    return SimpleNamespace(**document)


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    with open(_CHEMIN, "rb") as fichier:
        return lire_regles(tomllib.load(fichier))


# ---------- Ce qu'on lit une fois ----------

def _jours(nombre) -> str:
    return f"{nombre} jour" if nombre <= 1 else f"{nombre} jours"


def _depuis(nombre) -> str:
    return f"depuis {_jours(nombre)}" if nombre > 0 else "depuis ce matin"


def _il_y_a(nombre) -> str:
    return f"il y a {_jours(nombre)}" if nombre > 0 else "aujourd'hui"


def _delai(nombre) -> str:
    return _jours(nombre) if nombre > 0 else "dernier jour"


def _hommes(nombre) -> str:
    return f"{_guerre.ecrire_nombre(nombre, 0)} homme" + ("" if nombre <= 1 else "s")


class _Releve(Releve):
    """Le relevé d'une maison (`sim.registre`), avec les seuils et les durées des alertes."""

    def __init__(self, monde, maison, noms, pays):
        super().__init__(monde, maison, noms, pays)
        self.regles = charger_regles()

    @functools.cached_property
    def lecture(self):
        return _diplomatie.Lecture(self.monde, self.par_id)

    @functools.cached_property
    def famille(self):
        return _famille.famille_de(self.monde)

    @functools.cached_property
    def chef(self):
        """Le chef de la maison dans la famille ; None quand le monde n'en a pas."""
        return None if self.famille is None else _famille.chef_de(self.monde, self.maison)

    @functools.cached_property
    def heritiers(self) -> list:
        return [] if self.chef is None else [self.famille.personnes[i] for i, _titre in _succession.ordre(self.monde, self.maison)]

    def faits_de_famille(self, jours):
        """La chronique lue par la fin, où sont les jours récents, jusqu'au premier fait de `jours` jours ou plus."""
        for fait in reversed(() if self.famille is None else self.famille.chronique):
            if self.il_y_a(fait["tick"]) >= jours:
                return
            yield fait

    def prend(self, prise) -> str:
        """« Les Ottomans prennent Constantinople à Byzance » ; une ville qui portait le nom de son maître ne se dit pas deux fois."""
        lieu, perd, prend = self.lieu(prise["cell_id"]), self.nom(prise["de"]), self.nom(prise["a"])
        return f"{sujet(prend)} {accorde(prend, 'prend', 'prennent')} {lieu}" + ("" if perd == lieu else f" {a(perd)}")

    def recent(self, sorte, tick) -> bool:
        return self.il_y_a(tick) < self.regles.jours[sorte]

    def siege(self, maison) -> tuple:
        """`(cellule, rang)` du siège d'une maison ; `(None, None)` quand il est hors de la carte."""
        fiche = self.par_id.get(maison)
        return (None, None) if fiche is None or fiche.cell_id not in self.monde.cells else (fiche.cell_id, fiche.rang)


def _cas(cle, dit, lieu, mesure, cell_id=None, rang=None, depuis=None, tri=0, **plus) -> dict:
    """Un cas d'une alerte. `dit` : la phrase entière ; `lieu` et `mesure` : la même chose en deux mots, pour une liste.
    `tri` range les cas d'une sorte, le plus pressant d'abord, et n'est pas servi."""
    return {"cle": cle, "dit": dit, "lieu": lieu, "mesure": mesure, "cell_id": cell_id, "rang": rang, "depuis": depuis,
            "tri": tri} | plus


# ---------- Les alertes ----------

def _sieges(r):
    for cid, siege in sorted(getattr(r.monde, "sieges", {}).items()):
        if (cid, 0) in r.lieux:
            hommes, jours = sum(a.hommes for a in r.monde.armees if a.siege == cid), r.il_y_a(siege.debut)
            yield SIEGE, _cas(f"{SIEGE}:{cid}:{siege.debut}",
                              f"Siège {de(r.lieu(cid))} par {le(r.nom(siege.assiegeant))} : {_hommes(hommes)}, {_depuis(jours)}",
                              r.lieu(cid), _hommes(hommes), cid, 0, siege.debut, -jours, tenue=r.tenue(r.lieux[cid, 0]))


def _attaques(r):
    """Une armée ennemie qui marche sur un de nos lieux, ou qui s'y tient sans l'assiéger."""
    vitesse = None
    for armee in sorted(getattr(r.monde, "armees", ()), key=lambda a: a.identifiant):
        if armee.siege is not None or r.est_des_miens(armee.maison):
            continue
        marche = armee.destination is not None and tuple(armee.destination) in r.lieux
        ou = tuple(armee.destination) if marche else (armee.cell_id, armee.rang)
        if ou not in r.lieux or not _guerre.en_guerre(r.monde, r.lieux[ou].maitre, armee.maison, par_id=r.par_id):
            continue
        qui, combien, lieu, jours = r.nom(armee.maison), _hommes(armee.hommes), r.lieu(*ou), 0
        if marche:
            vitesse = _guerre.charger_regles().vitesse_marche_km_par_jour if vitesse is None else vitesse
            jours = max(1, math.ceil((_guerre.km_de_marche(r.monde, armee, armee.route) - armee.avance_km) / vitesse))
        dit = f"{combien} {de(qui)} marchent sur {lieu} : {_jours(jours)}" if marche else f"{combien} {de(qui)} campent à {lieu}"
        yield ATTAQUE, _cas(f"{ATTAQUE}:{armee.identifiant}:{ou[0]}", dit, lieu, _jours(jours) if marche else "sur place",
                            *ou, None, jours, tenue=r.tenue(r.lieux[ou]), armee=armee.identifiant)


def _batailles(r):
    for engagement in getattr(r.monde, "batailles", ()):
        notre = next((n for n, camp in enumerate(engagement.camps) if r.est_des_miens(camp.maison)), None)
        if notre is None:
            continue
        lieu, rivale = r.lieu(engagement.cell_id, engagement.rang), r.nom(engagement.camps[1 - notre].maison)
        nous, eux = (sum(engagement.camps[n].hommes_par_arme().values()) for n in (notre, 1 - notre))
        ou = (engagement.cell_id, engagement.rang, engagement.tick)
        if engagement.bataille is not None:
            yield BATAILLE, _cas(f"{BATAILLE}:{engagement.identifiant}", f"Bataille à {lieu} contre {le(rivale)} : {_hommes(nous)} contre {_hommes(eux)}",
                                 lieu, f"contre {le(rivale)}", *ou, bataille=engagement.identifiant)
        elif engagement.etat == _rencontres.FINIE:
            sorte = VICTOIRE if engagement.issue["vainqueur"] == notre else DEFAITE
            if r.recent(sorte, engagement.tick):
                yield sorte, _cas(f"{sorte}:{engagement.identifiant}", f"{r.regles.sortes[sorte]['nom']} à {lieu} contre {le(rivale)}",
                                  lieu, f"contre {le(rivale)}", *ou, r.il_y_a(engagement.tick), bataille=engagement.identifiant)


def _famines(r):
    """La faim qui dure, partout ; chez la maison, le lieu qui commence à manquer et celui dont la réserve s'épuise."""
    ration = ration_journaliere()
    for (cid, rang), lieu in sorted(r.lieux.items()):
        if lieu.population <= 0:
            continue
        faim, nom = lieu.duree_faim_ticks * _constantes.TICK_DURATION_DAYS, r.lieu(cid, rang)
        if faim > _constantes.FAIM_AVANT_SECOURS_JOURS:
            yield FAMINE, _cas(f"{FAMINE}:{cid}:{rang}", f"On meurt de faim à {nom} depuis {_jours(faim)}", nom, _jours(faim), cid, rang,
                               r.tick - lieu.duree_faim_ticks, -faim, tenue=r.tenue(lieu))
        elif lieu.maitre == r.maison:
            stock = lire_stock_marchandise(lieu, _constantes.MARCHANDISE_NOURRITURE)
            reste = 0 if faim else math.floor(reserve_en_jours(lieu.population, max(0.0, stock), lieu.dette_alimentaire_kg, ration))
            if reste < r.regles.seuils["reserve_jours"]:
                dit = f"{nom} manque de grain depuis {_jours(faim)}" if faim else f"{nom} n'a plus que {_jours(reste)} de grain" if reste else f"{nom} n'a plus de grain"
                yield RESERVE, _cas(f"{RESERVE}:{cid}:{rang}", dit, nom, _jours(reste) if reste else "vide", cid, rang, None, (reste, -faim))


def _malheurs_des_villes(r):
    """Le feu et la fièvre d'une ville dessinée : le feu quelques jours, la fièvre tant qu'elle couche quelqu'un."""
    for cid in villes_dessinees():
        lieu = r.lieux.get((cid, 0))
        if lieu is None:
            continue
        etat, site = getattr(r.monde, "quartiers", {}).get(cid, _quartiers.Quartiers()), _quartiers.site_de(cid)
        nom, tenue = r.lieu(cid), r.tenue(lieu)
        for feu in etat.incendies:
            if r.recent(INCENDIE, feu.tick):
                maisons = f"{len(feu.lots)} maison" + ("" if len(feu.lots) <= 1 else "s")
                yield INCENDIE, _cas(f"{INCENDIE}:{cid}:{feu.tick}", f"Le feu a pris {maisons} à {nom}, {_quartiers.rue_de(site, feu.lot)}",
                                     nom, maisons, cid, 0, feu.tick, r.il_y_a(feu.tick), tenue=tenue)
        for fievre in etat.fievres:
            if r.tick < fievre.fin:
                yield FIEVRE, _cas(f"{FIEVRE}:{cid}:{fievre.tick}", f"Fièvre à {nom} : {fievre.malades} malades, {_quartiers._nom_du_point(site, fievre.place)}",
                                   nom, f"{fievre.malades} malades", cid, 0, fievre.tick, -fievre.malades, tenue=tenue)


def _malades(nombre) -> str:
    return f"{_guerre.ecrire_nombre(nombre, 0)} malade" + ("" if nombre <= 1 else "s")


def _pestes(r):
    """Chaque terre malade où la maison ou un vassal tient un lieu, et chaque province de la maison, encore saine et
    ouverte, qui l'a à ses portes : c'est le moment de la fermer. Ses provinces d'abord : elle seule peut y agir."""
    if not _peste.en_cours(r.monde):
        return
    rangs = {}
    for cid, rang in r.lieux:
        rangs[cid] = min(rang, rangs.get(cid, rang))
    menacees = _peste.a_fermer(r.monde)
    for cid, rang in sorted(rangs.items()):
        lieu, foyer = r.lieux[cid, rang], _peste.foyer_actif(r.monde, cid)
        sienne = rang == 0 and lieu.maitre == r.maison
        if foyer is not None:
            yield PESTE, _cas(f"{PESTE}:{cid}:{foyer.debut}", f"Peste à {r.lieu(cid)} : {_malades(foyer.malades)}, {_depuis(r.il_y_a(foyer.debut))}",
                              r.lieu(cid), _malades(foyer.malades), cid, rang, foyer.debut, (not sienne, 0, -foyer.malades), tenue=r.tenue(lieu))
        elif cid in menacees and sienne:
            voisin = _peste.a_ses_portes(r.monde, cid)[0]
            yield PESTE, _cas(f"{PESTE}:{cid}:portes", f"La peste est à {r.lieu(voisin.cell_id)}, aux portes de {r.lieu(cid)}",
                              r.lieu(cid), "aux portes", cid, 0, None, (False, 1, -voisin.malades), tenue=r.tenue(lieu))


def _declare(agresseur, defenseur) -> str:
    return f"{sujet(agresseur)} {accorde(agresseur, 'déclare', 'déclarent')} la guerre {a(defenseur)}"


def _guerres(r):
    for guerre in getattr(r.monde, "guerres", ()):
        # Le jour du départ, les guerres de 1400 durent déjà : elles ne se déclarent pas.
        if guerre.debut > 0 and r.recent(GUERRE, guerre.debut) and not r.est_des_miens(guerre.agresseur) \
                and en_conflit([(guerre.agresseur, guerre.defenseur)], r.chaine, {guerre.agresseur}):
            nom = r.nom(guerre.agresseur)
            siege = r.par_id[guerre.agresseur] if guerre.agresseur in r.par_id else None
            yield GUERRE, _cas(f"{GUERRE}:{guerre.identifiant}", _declare(nom, r.nom(guerre.defenseur)), nom,
                               _il_y_a(r.il_y_a(guerre.debut)), getattr(siege, "cell_id", None), getattr(siege, "rang", None),
                               guerre.debut, r.il_y_a(guerre.debut), guerre=guerre.identifiant, vers=vers(UN_VOLET, VOLET_DE_LA_DIPLOMATIE))
        for ici, en_face in (camps(guerre), reversed(camps(guerre))):
            if r.chaine.isdisjoint(ici):
                continue
            for allie, _tete, depuis in guerre.allies:
                if allie in en_face and r.recent(GUERRE, depuis):
                    yield GUERRE, _cas(f"{GUERRE}:{guerre.identifiant}:{allie}", f"{sujet(r.nom(allie))} {accorde(r.nom(allie), 'entre', 'entrent')} en guerre contre vous",
                                       r.nom(allie), _il_y_a(r.il_y_a(depuis)), *r.siege(allie), depuis, r.il_y_a(depuis), guerre=guerre.identifiant,
                                       vers=vers(UN_VOLET, VOLET_DE_LA_DIPLOMATIE))


def _ce_qu_on_demande(r, demande, nom) -> tuple:
    """`(sorte, verbe)` de ce qu'un pays demande à la maison."""
    if demande.sorte == _diplomatie.APPEL:
        return APPEL, accorde(nom, "vous appelle aux armes", "vous appellent aux armes")
    if demande.sorte == _diplomatie.ALLIANCE:
        return PACTE, accorde(nom, "vous propose une alliance", "vous proposent une alliance")
    if demande.sorte == _vassalite.HOMMAGE:
        return HOMMAGE, accorde(nom, "vous offre son hommage", "vous offrent leur hommage")
    if demande.sorte == _empire.TITRE:
        titre, florins = _empire.dire_le_titre(r.monde, demande.de, demande.titre["titre"]).lower(), _monnaie.dire_florins(demande.titre["florins"])
        return TITRE, f"{accorde(nom, 'vous demande', 'vous demandent')} le titre de {titre} pour {florins}"
    prix = f"pour {_monnaie.dire_florins(demande.terre['florins'])}"
    if demande.sorte == _foncier.ACHAT:
        return TERRE, f"{accorde(nom, 'veut', 'veulent')} vous acheter une terre {prix}"
    return TERRE, f"{accorde(nom, 'vous propose', 'vous proposent')} une terre {prix}"


def _demandes(r):
    """Ce qu'on demande à la maison : ses armes, son alliance, un marché, ou de recevoir un hommage."""
    for demande in getattr(r.monde, "demandes", ()):
        if demande.a != r.maison or demande.etat != _diplomatie.EN_ATTENTE:
            continue
        nom, jours = r.nom(demande.de), _diplomatie.jours_pour_repondre(demande.sorte) - r.il_y_a(demande.tick)
        sorte, quoi = _ce_qu_on_demande(r, demande, nom)
        yield sorte, _cas(f"{sorte}:{demande.identifiant}", f"{sujet(nom)} {quoi} : {_delai(jours)} pour répondre", nom, _delai(jours),
                          *r.siege(demande.de), demande.tick, jours, vers=vers(UNE_DECISION, f"demande:{demande.identifiant}"))


def _vassaux(r):
    """Ses vassaux qui se révoltent ou refusent leurs devoirs, et ceux qui viennent de la quitter."""
    etat = _vassalite.vassalite_de(r.monde)
    if etat is None:
        return
    delai = _vassalite.charger_regles().revolte["jours_avant_l_offre"]
    for vassal in r.lecture.vassaux(r.maison):
        lien, nom = _vassalite.vassal_de(r.monde, vassal), r.nom(vassal)
        if lien.revolte is not None:
            jours = r.il_y_a(lien.revolte)
            ou = vers(UNE_DECISION, f"{REVOLTE}:{vassal}:{lien.revolte}") if jours < delai else vers(UNE_PAGE, "vassal", vassal)
            yield REVOLTE, _cas(f"{REVOLTE}:{vassal}:{lien.revolte}", f"{sujet(nom)} se révolte et cherche un autre maître, {_depuis(jours)}", nom,
                                _depuis(jours), *r.siege(vassal), lien.revolte, -r.lecture.habitants(vassal), vers=ou)
        elif lien.refuse is not None:
            jours = r.il_y_a(lien.refuse)
            yield REFUS, _cas(f"{REFUS}:{vassal}:{lien.refuse}", f"{sujet(nom)} refuse ses devoirs, {_depuis(jours)}", nom, _depuis(jours),
                              *r.siege(vassal), lien.refuse, -r.lecture.habitants(vassal), vers=vers(UNE_PAGE, "vassal", vassal))
    for fait in etat.finis:
        if fait["issue"] == _vassalite.PARTI and fait["suzerain"] == r.maison and r.recent(PERTE, fait["tick"]):
            jours = r.il_y_a(fait["tick"])
            yield PERTE, _cas(f"{PERTE}:{fait['vassal']}:{fait['tick']}", _dire_le_depart(r, fait), r.nom(fait["vassal"]), _il_y_a(jours),
                              *r.siege(fait["vassal"]), fait["tick"], jours, vers=vers(UNE_PAGE, "pays", fait["nouveau"]))


def _ordres_mecontents(r):
    """Les ordres du pays que le dernier jugement a trouvés mécontents ou en colère : ce qu'ils lui ôtent déjà."""
    regles, etat = _ordres.charger_regles(), _ordres.ordres_de(r.monde)
    if etat is None:
        return
    for ordre, (juge, depuis) in etat.etats.get(r.maison, {}).items():
        if juge in (_ordres.MECONTENT, _ordres.COLERE) and ordre in r.lecture.poids_des_ordres(r.maison):
            jours, nom = r.il_y_a(depuis), regles.ordres[ordre].etats[juge].nom
            yield ORDRE, _cas(f"{ORDRE}:{ordre}:{juge}:{depuis}", f"{nom}, {_depuis(jours)}", nom, _depuis(jours), *r.siege(r.maison), depuis,
                              (juge != _ordres.COLERE, -jours), vers=vers(UNE_PAGE, "ordres"))


def _dire_le_depart(r, fait) -> str:
    """« Le Seigneur de Nice quitte la Savoie pour Milan », et ce que deviennent les autres révoltes."""
    vassal, ancien = r.nom(fait["vassal"]), r.nom(fait["suzerain"])
    if fait["issue"] == _vassalite.PARTI:
        return f"{sujet(vassal)} {accorde(vassal, 'quitte', 'quittent')} {le(ancien)} pour {le(r.nom(fait['nouveau']))}"
    if fait["issue"] == _vassalite.ABSORBE:
        return f"{sujet(ancien)} {accorde(ancien, 'reprend', 'reprennent')} les terres {de(vassal)}"
    return f"{sujet(vassal)} {accorde(vassal, 'se soumet', 'se soumettent')} {a(ancien)}"


def _menaces(r):
    """Les pays qui auraient une raison d'attaquer la maison, une armée à portée, et que plus rien ne retient."""
    for rang, (pays, _raison, retenues) in enumerate(_diplomatie_ia.convoitises(r.lecture, r.maison)):
        if not retenues:
            nom, hommes = r.nom(pays), _hommes(r.lecture.hommes(pays))
            yield MENACE, _cas(f"{MENACE}:{pays}", f"Rien ne retient {le(nom)} de vous attaquer : {hommes}", nom, hommes, *r.siege(pays),
                               None, rang, vers=vers(UNE_PAGE, "pays", pays))


def _dire_la_fin(r, finie, a_vous=False) -> str:
    """Ce qu'a fait le pays qui a mis fin à une promesse, dit à la maison qu'il quitte ou aux autres."""
    par, cause = finie["par"], finie["cause"]
    nom, autre = r.nom(par), r.nom(next(m for m in finie["maisons"] if m != par))
    if cause != _diplomatie.FIN_ROMPUE:
        fait = accorde(nom, "refuse", "refusent") if cause == _diplomatie.FIN_REFUS else accorde(nom, "cesse", "cessent")
        return f"{sujet(nom)} {fait} de se battre {'à vos côtés' if a_vous else f'aux côtés {de(autre)}'}"
    if finie["sorte"] == _diplomatie.ALLIANCE:
        return f"{sujet(nom)} {accorde(nom, 'rompt son', 'rompent leur')} alliance avec {'vous' if a_vous else le(autre)}"
    return f"{sujet(nom)} ne {'vous ' if a_vous else ''}{accorde(nom, 'défend', 'défendent')} plus{'' if a_vous else f' {le(autre)}'}"


def _ruptures(r):
    """Un allié a repris sa parole, ou ne l'a pas tenue."""
    for finie in getattr(r.monde, "alliances_finies", ()):
        par = finie["par"]
        if par not in (None, r.maison) and r.maison in finie["maisons"] and r.recent(RUPTURE, finie["fin"]):
            jours = r.il_y_a(finie["fin"])
            yield RUPTURE, _cas(f"{RUPTURE}:{par}:{finie['fin']}", _dire_la_fin(r, finie, a_vous=True), r.nom(par), _il_y_a(jours),
                                *r.siege(par), finie["fin"], jours, vers=vers(UNE_PAGE, "pays", par))


def _cadeaux_recus(r):
    """`(qui offre, quand, ce qui s'en dit)`, le dernier cadeau de chaque pays."""
    for souvenir in getattr(r.monde, "souvenirs", ()):
        if souvenir.regle == _diplomatie.CADEAU and souvenir.de == r.maison:
            nom = r.nom(souvenir.vers)
            yield souvenir.vers, souvenir.debut, f"{sujet(nom)} vous {accorde(nom, 'envoie', 'envoient')} un cadeau"


def _cadeaux(r):
    for pays, tick, dit in _cadeaux_recus(r):
        if r.recent(CADEAU, tick):
            yield CADEAU, _cas(f"{CADEAU}:{pays}:{tick}", dit, r.nom(pays), _il_y_a(r.il_y_a(tick)), *r.siege(pays), tick, r.il_y_a(tick),
                               vers=vers(UNE_PAGE, "pays", pays))


def _places(r):
    for prise in getattr(r.monde, "prises", ()):
        for sorte, cle in ((PERTE, "de"), (PRISE, "a")):
            if r.est_des_miens(prise[cle]) and r.recent(sorte, prise["tick"]):
                jours = r.il_y_a(prise["tick"])
                yield sorte, _cas(f"{sorte}:{prise['cell_id']}:{prise['tick']}", r.prend(prise), r.lieu(prise["cell_id"]),
                                  _il_y_a(jours), prise["cell_id"], 0, prise["tick"], jours)


def _evenement(r):
    for evenement in _evenements.document_de_l_evenement(r.monde, r.maison, r.noms)["evenements"]:
        jours = (evenement["ferme_au_tick"] - r.tick) * _constantes.TICK_DURATION_DAYS
        lieu = evenement["lieux"][0] if evenement["lieux"] else (None, None)
        yield EVENEMENT, _cas(f"{EVENEMENT}:{evenement['identifiant']}:{evenement['ouvert']}", f"{evenement['nom']} : {_delai(jours)} pour décider",
                              evenement["nom"], _delai(jours), *lieu, evenement["ouvert"], jours,
                              vers=vers(UNE_DECISION, f"{EVENEMENT}:{evenement['identifiant']}:{evenement['ouvert']}"))


def _complots(r):
    """On complote à la cour de la maison : dès le premier signe, et nommé au soupçon (`complot_servi.ce_qu_on_sait`)."""
    lu = complot_servi.ce_qu_on_sait(r.monde, r.maison).complot
    if lu is None:
        return
    (premier, _texte), (tick, texte) = lu["signes"][0], lu["signes"][-1]
    texte, qui = f"{texte[:1].lower()}{texte[1:]}", "Votre cour"
    if lu["meneur"] is not None:
        qui, gouvernant = lu["noms"][lu["meneur"]], _famille.gouvernant(r.monde, r.maison)
        vise = "vous" if gouvernant is not None and gouvernant.id == lu["cible"] else lu["noms"][lu["cible"]]
        texte = f"{qui} comploterait contre {vise} ; dernier signe : {texte}"
    jours = r.il_y_a(tick)
    yield COMPLOT, _cas(f"{COMPLOT}:{r.maison}:{premier}", f"On parle bas à votre cour : {texte}", qui, _il_y_a(jours),
                        *r.siege(r.maison), premier, jours, vers=vers(UNE_PAGE, "famille"))


def _requete(r):
    """Ce que ses gens lui demandent, tant que ceux que la requête nomme sont là."""
    from sim.requetes_servies import cle
    requete = _requetes.requete_de(r.monde, r.maison)
    if requete is not None and _requetes.tient(r.lecture, r.maison, requete):
        nom, jours = _requetes.charger_regles().requetes[requete.identifiant].nom, _requetes.jours_pour_repondre(r.monde, requete)
        lieu = r.siege(r.maison) if requete.cell_id is None else (requete.cell_id, requete.rang)
        yield EVENEMENT, _cas(cle(requete), f"{nom} : {_delai(jours)} pour décider", nom, _delai(jours), *lieu, requete.ouverte, jours,
                              vers=vers(UNE_DECISION, cle(requete)))


def _intrigues(r):
    """L'agent surpris chez soi, tant qu'on n'a rien décidé ; comment ses propres intrigues finissent ; celle que le trésor ne porte
    plus ; le droit qui s'éteint à la fin de l'année."""
    etat = _intrigue.intrigues_de(r.monde)
    if etat is None:
        return
    page = vers(UNE_PAGE, intrigue_servie.INTRIGUE)
    trouvee = _intrigue.decouverte_a_trancher(r.monde, r.maison)
    if trouvee is not None and trouvee.coupable in r.par_id:
        jours, cle = max(0, _intrigue.jours_pour_repondre(r.monde, trouvee)), intrigue_servie.cle(trouvee)
        yield EVENEMENT, _cas(cle, f"{intrigue_servie.dire_le_masque(r, trouvee, True)} : {_delai(jours)} pour décider", "Un agent démasqué", _delai(jours),
                              *r.siege(r.maison), trouvee.tick, jours, vers=vers(UNE_DECISION, cle))
    for fait in etat.faits:
        if fait["maison"] == r.maison and fait["issue"] not in _FINS_VOULUES and r.recent(INTRIGUE, fait["tick"]):
            jours, nom = r.il_y_a(fait["tick"]), r.nom(fait["cible"])
            sorte = AGENT if fait["issue"] == _intrigue.DECOUVERTE else INTRIGUE
            yield sorte, _cas(f"{sorte}:{fait['cible']}:{fait['sorte']}:{fait['tick']}", intrigue_servie.dire_la_fin(r, fait), nom, _il_y_a(jours),
                              *r.siege(fait["cible"]), fait["tick"], jours, vers=intrigue_servie.la_page_d_intrigue(fait["cible"]))
    affaire = etat.affaires.get(r.maison)
    if affaire is not None and _monnaie.tresor_de(r.monde, r.maison) < affaire.florins:
        dit = f"Votre intrigue contre {le(r.nom(affaire.cible))} attend {_monnaie.dire_florins(affaire.florins)}"
        yield INTRIGUE, _cas(f"{INTRIGUE}:impayee", dit, r.nom(affaire.cible), "sans florins", *r.siege(affaire.cible), affaire.debut, -1, vers=page)
    annee = _constantes.date_de_tick(r.tick)["annee"]
    for droit in _intrigue.droits_de(r.monde, r.maison):
        if annee >= droit.raison.depuis + _intrigue.charger_regles().sortes[_intrigue.DROIT].annees:
            ou = r.lieu(droit.raison.cell_id)
            yield INTRIGUE, _cas(f"{INTRIGUE}:droit:{droit.raison.cell_id}", f"Votre droit sur {ou} s'éteint à la fin de l'année", ou, "dernière année",
                                 droit.raison.cell_id, 0, vers=page)


def _l_empire(r):
    """L'élection où la maison a son mot à dire, le titre qu'elle n'a plus qu'à demander, et ce qui vient de changer dans l'Empire."""
    etat = _empire.empire_de(r.monde)
    if etat is None:
        return
    page, ouverte = vers(UNE_PAGE, empire_servi.EMPIRE), empire_servi.election_ouverte(r.lecture, r.maison)
    if ouverte is not None:
        cle, jours = empire_servi.cle_d_une_election(ouverte), -r.il_y_a(ouverte.vote)
        yield ELECTION, _cas(cle, f"Les électeurs choisissent un empereur : {_delai(jours)} pour soutenir un candidat", "L'Empire", _delai(jours),
                             *r.siege(r.maison), ouverte.depuis, jours, vers=vers(UNE_DECISION, cle))
    voulu = empire_servi.titre_a_demander(r.lecture, r.maison)
    if voulu is not None:
        dit = _empire.dire_le_titre(r.monde, r.maison, voulu)
        yield TITRE, _cas(f"{TITRE}:{voulu}", f"Tout y est pour devenir {dit.lower()}", dit, "à demander", *r.siege(r.maison), tri=-1, vers=page)
    regarde = _empire.est_de_l_empire(r.lecture, r.maison)
    yield from _faits_du_moment(r, etat, page, lambda fait: (regarde and fait["sorte"] in _AFFAIRES_DE_L_EMPIRE)
                                or (fait["maison"] == r.maison and fait["sorte"] in (_empire.ELEVE, _empire.ELU)))


def _l_eglise(r):
    """L'excommunication du prince, et celle dont son clergé le menace ; le concile qui attend sa réponse, puis ce qu'il décide."""
    etat = _papes.eglise_de(r.monde)
    if etat is None or not _papes.est_catholique(r.monde, r.maison):
        return
    page, frappe = vers(UNE_PAGE, empire_servi.EGLISE), _papes.excommunication_de(r.monde, r.maison)
    reste = _papes.jours_avant_la_frappe(r.monde, r.maison)
    if frappe is not None:
        cle, jours, pape = empire_servi.cle_d_une_excommunication(frappe), r.il_y_a(frappe.depuis), _papes.dire(r.monde, frappe.pape)
        yield EXCOMMUNIE, _cas(cle, f"{en_tete(pape)} vous a excommunié, {_il_y_a(jours)}", en_tete(pape), _depuis(jours), *r.siege(r.maison), frappe.depuis, jours,
                               vers=vers(UNE_DECISION, cle) if empire_servi.jours_pour_plier(r.monde, frappe) > 0 else page)
    elif reste is not None:
        pape = _papes.dire(r.monde, _papes.pape_de(r.monde, r.maison))
        yield EXCOMMUNIE, _cas(f"{EXCOMMUNIE}:menace", f"Votre clergé se plaint de vous : {pape} vous excommunie dans {_jours(reste)}", en_tete(pape),
                               f"dans {_jours(reste)}", *r.siege(r.maison), tri=reste, vers=page)
    if etat.concile is not None and _papes.refus_de_repondre_au_concile(r.monde, r.maison) is None:
        cle, jours, ville = empire_servi.cle_d_un_concile(etat.concile), _papes.jours_pour_repondre(r.monde), _papes.concile_par_id(etat.concile.identifiant).nom
        yield CONCILE, _cas(cle, f"Le concile {de(ville)} vous demande de le suivre : {_delai(jours)} pour répondre", f"Concile {de(ville)}", _delai(jours),
                            *r.siege(r.maison), etat.concile.ouvert, jours, vers=vers(UNE_DECISION, cle))
    yield from _faits_du_moment(r, etat, page, lambda fait: fait["sorte"] in _AFFAIRES_DE_L_EGLISE)


def _faits_du_moment(r, etat, page, regarde):
    """Quelques jours, les faits de l'Empire ou de l'Église que la maison regarde."""
    for fait in etat.faits:
        sorte = _NOUVELLES_DE_L_EMPIRE[fait["sorte"]]
        if regarde(fait) and r.recent(sorte, fait["tick"]):
            jours = r.il_y_a(fait["tick"])
            yield sorte, _cas(_cle_d_un_fait(sorte, fait), empire_servi.dire_un_fait(r, fait), r.regles.sortes[sorte]["nom"], _il_y_a(jours),
                              *_ou_d_un_fait(r, fait), fait["tick"], jours, vers=page)


def _cle_d_un_fait(sorte, fait) -> str:
    return f"{sorte}:{fait['sorte']}:{fait['maison'] or fait.get('concile', '')}:{fait['tick']}"


def _ou_d_un_fait(r, fait) -> tuple:
    """Le siège de la maison, ou celui du pape qu'un concile élit ; nulle part quand les électeurs ou le concile n'élisent personne."""
    if fait["maison"] is not None:
        return r.siege(fait["maison"])
    siege = _papes.concile_par_id(fait["concile"]).siege if fait["sorte"] == _papes.NOUVEAU_PAPE else None
    return (siege, 0) if siege in r.monde.cells else (None, None)


def _grenier_et_vivres(r):
    """Le grenier qui ne paiera pas les chantiers ouverts, et les armées au bout de leurs vivres."""
    kg = _batiments.grain_du_grenier_kg(r.monde, r.maison)
    fiche = r.par_id[r.maison]
    if kg is not None:
        promis = _cite.salaires_promis_kg(r.monde, r.maison, [
            journees * salaire_journee_kg(r.monde, cid) for cid, journees in _batiments.journees_restantes(r.monde, r.maison).items()])
        if kg <= 0 or promis > kg:
            manque = f"manque {ecrire_masse(promis - kg)}"
            dit = "Votre grenier est vide" if kg <= 0 else f"Il {manque} à votre grenier pour payer les chantiers ouverts"
            yield GRENIER, _cas(GRENIER, dit, "Votre grenier", "vide" if kg <= 0 else manque, fiche.cell_id, fiche.rang)
    ration = _guerre.charger_regles().ration_kg_par_homme_par_jour
    for armee in sorted(getattr(r.monde, "armees", ()), key=lambda a: a.identifiant):
        if armee.maison != r.maison or not armee.hommes:
            continue
        reste = 0 if armee.dette_kg > 0 else math.floor(armee.vivres_kg / (armee.hommes * ration))
        if reste < r.regles.seuils["vivres_jours"]:
            lieu = r.lieu(armee.cell_id, armee.rang)
            yield VIVRES, _cas(f"{VIVRES}:{armee.identifiant}", f"{_hommes(armee.hommes)} à {lieu} : {f'{_jours(reste)} de vivres' if reste else 'plus de vivres'}", lieu, _jours(reste) if reste else "vide",
                               armee.cell_id, armee.rang, None, reste, armee=armee.identifiant)


def _chantiers_arretes(r):
    for c in chantiers(r):
        if c.arret is not None:
            yield CHANTIER, _cas(f"{CHANTIER}:{c.cle}", f"Chantier arrêté à {c.lieu} : {c.nom}, {c.arret}", f"{c.nom}, {c.lieu}", c.arret,
                                 c.cell_id, 0, None, c.identifiant, lot=c.lot)


def _acheves(r):
    types = None
    for b in getattr(r.monde, "batiments_de_province", ()):
        if b.maison == r.maison and b.fin is not None and r.recent(ACHEVE, b.fin):
            types = _batiments.charger_types() if types is None else types
            nom = types[b.nature].nom
            yield ACHEVE, _cas(f"{ACHEVE}:{b.identifiant}", f"{nom} : chantier achevé à {r.lieu(b.cell_id)}", f"{nom}, {r.lieu(b.cell_id)}",
                               _il_y_a(r.il_y_a(b.fin)), b.cell_id, 0, b.fin, r.il_y_a(b.fin))


def _offres(r):
    for p in getattr(r.monde, "propositions", ()):
        if p.a == r.maison and p.etat == _paix.EN_ATTENTE:
            jours = _paix.charger_regles().proposition_jours - r.il_y_a(p.tick)
            fiche = r.par_id.get(p.de)
            yield OFFRE, _cas(f"{OFFRE}:{p.identifiant}", f"{sujet(r.nom(p.de))} {accorde(r.nom(p.de), 'propose', 'proposent')} la paix : {_delai(jours)} pour répondre", r.nom(p.de), _delai(jours),
                              getattr(fiche, "cell_id", None), getattr(fiche, "rang", None), p.tick, jours, proposition=p.identifiant,
                              vers=vers(UNE_DECISION, f"{OFFRE}:{p.identifiant}"))


def _dettes(r):
    """L'intérêt impayé, qui mène à la banqueroute, puis le prêt qui vient à terme quand le trésor n'y suffit pas."""
    prets = _dette.prets_de(r.monde, r.maison)
    if not prets:
        return
    delai, tresor = _dette.charger_regles()["pret"]["mois_avant_la_banqueroute"], _monnaie.tresor_de(r.monde, r.maison)
    for pret in prets:
        ou, reste = r.lieu(pret.cell_id), (pret.echeance - r.tick) * _constantes.TICK_DURATION_DAYS
        if pret.retard:
            mois = f"{pret.retard} mois impayé{'s' if pret.retard > 1 else ''}"
            yield DETTE, _cas(f"{DETTE}:{pret.identifiant}", f"Intérêts dus à {ou} : {mois}, la banqueroute à {delai}", ou, mois, pret.cell_id, 0,
                              pret.debut, (0, -pret.retard), vers=vers(UNE_PAGE, "dettes"))
        elif reste <= r.regles.seuils["echeance_jours"] and tresor < pret.principal:
            yield DETTE, _cas(f"{DETTE}:{pret.identifiant}", f"{_monnaie.dire_florins(pret.principal)} à rendre à {ou} : {_delai(reste)}, et le trésor n'y suffit pas",
                              ou, _delai(reste), pret.cell_id, 0, pret.debut, (1, reste), vers=vers(UNE_PAGE, "dettes"))


def _dire_le_frein(r, freins) -> str:
    """Ce qui retient un bien trop cher chez ses voisins, le pire seul. Une taxe de toujours n'explique pas un prix qui monte :
    à défaut d'une raison neuve, il en reste peu."""
    if not freins or freins[0].ancien:
        return "il en reste peu"
    sorte, pays = freins[0].sorte, r.nom(freins[0].pays)
    if sorte == _marchandises.EN_GUERRE:
        return f"votre guerre contre {le(pays)} ferme la route"
    if sorte == _marchandises.FERMEE:
        return f"la route {de(pays)} est fermée"
    return f"{le(pays)} {accorde(pays, 'en interdit', 'en interdisent') if sorte == _marchandises.INTERDITE else accorde(pays, 'en taxe', 'en taxent')} la sortie"


def _chertes(r):
    """Ce que le pays paie bien plus cher que d'habitude, et ce qui le retient. Un seigneur, qui ne règle aucune frontière, n'en sait rien."""
    marche = _marchandises.marchandises_du_monde(r.monde, r.lecture)
    if marche is None or r.chaine != {r.maison}:
        return
    for k, bien in enumerate(marche.regles.biens):
        centiemes = round(marche.cherte(r.maison, k) * _CENTIEMES)
        if centiemes < r.regles.seuils["cherte_centiemes"]:
            continue
        plus = f"+{_guerre.ecrire_nombre(centiemes - _CENTIEMES, 0)} %"
        dit = f"{en_tete(bien.le)}, {plus} : {_dire_le_frein(r, marche.freins(r.maison, k))}"
        yield CHERTE, _cas(f"{CHERTE}:{bien.id}", dit, bien.nom, plus, *r.siege(r.maison), tri=-centiemes, vers=vers(UNE_PAGE, "commerce"))


def _missions_a_prendre(r):
    """Les missions dont les buts sont atteints et que le prince du pays n'a pas encore prises."""
    if not _missions.missions_de(r.maison):
        return
    for mission in _missions.pretes(r.lecture, r.maison):
        yield MISSION, _cas(f"{MISSION}:{mission.id}", f"{mission.nom} : ses buts sont atteints", mission.nom, "à prendre", *r.siege(r.maison),
                            tri=mission.ligne, vers=vers(UNE_PAGE, _missions.PAGE))


def _sans_heritier(r):
    """La maison que personne des siens ne peut reprendre ; une institution élit son chef et n'en manque pas."""
    if r.chef is None or r.heritiers or _succession.loi(r.monde, r.maison) == _succession.ELECTION:
        return
    a_defaut = _A_DEFAUT.get(_vie.titre_a_defaut(r.monde, r.par_id[r.maison]))
    if a_defaut is not None:
        yield SANS_HERITIER, _cas(f"{SANS_HERITIER}:{r.chef.id}", f"{r.chef.nom} n'a pas d'héritier : à sa mort, {a_defaut} régnera",
                                  r.chef.nom, a_defaut, *r.siege(r.maison), vers=vers(UNE_PAGE, "famille"))


def _mariages_demandes(r):
    """Les demandes en mariage qui attendent la réponse de la maison."""
    for demande in () if r.famille is None else r.famille.demandes:
        if demande.a != r.maison or demande.etat != _diplomatie.EN_ATTENTE:
            continue
        nom, personnes = r.nom(demande.de), r.famille.personnes
        jours = _famille.regles_de_la_famille()["mariage"]["jours_pour_repondre"] - r.il_y_a(demande.tick)
        dit = (f"{sujet(nom)} {accorde(nom, 'propose', 'proposent')} un mariage, {personnes[demande.personne].nom} et "
               f"{personnes[demande.parti].nom} : {_delai(jours)} pour répondre")
        yield MARIAGE, _cas(f"{MARIAGE}:{demande.identifiant}", dit, nom, _delai(jours), *r.siege(demande.de), demande.tick,
                            jours, vers=vers(UNE_DECISION, f"{MARIAGE}:{demande.identifiant}"))


def _maladies(r):
    """Le chef et son premier héritier quand un mal les tient."""
    if r.chef is None:
        return
    premier = r.heritiers[0] if r.heritiers else None
    for rang, individu in enumerate((r.chef, premier)):
        if individu is None or individu.mal is None:
            continue
        femme = individu.sexe == _famille.FEMME
        qui = ("première héritière" if femme else "premier héritier") if rang else "à la tête de la maison"
        mal, jours = _famille.regles_de_la_famille()["maux"][individu.mal]["nom"], r.il_y_a(individu.mal_depuis)
        yield MALADIE, _cas(f"{MALADIE}:{individu.id}:{individu.mal_depuis}",
                            f"{individu.nom}, {qui}, est malade : {mal.lower()}, {_depuis(jours)}", individu.nom, mal,
                            *r.siege(r.maison), individu.mal_depuis, rang, vers=vers(UNE_PAGE, "personne", individu.id))


def _charges_vides(r):
    """Chaque charge sans titulaire, quand la maison a quelqu'un à y mettre ; quelques jours, pourquoi le dernier est parti."""
    if r.chef is None:
        return
    titulaires, fiches = _conseil.titulaires(r.monde, r.maison), _famille.regles_de_la_famille()["conseil"]
    if len(titulaires) == len(fiches) or not _conseil.libres(r.monde, r.maison):
        return
    partis = {}
    for fait in r.faits_de_famille(r.regles.jours[CONSEIL]):
        if fait["sorte"] == _gages.DEPART and fait["maison"] == r.maison:
            partis.setdefault(fait["place"], fait)
    for rang, (place, fiche) in enumerate(fiches.items()):
        if place not in titulaires:
            parti = partis.get(place)
            dit = f"Votre conseil n'a pas de {fiche['nom'].lower()}" if parti is None else dire_le_fait(r.famille, parti).removesuffix(".")
            yield CONSEIL, _cas(f"{CONSEIL}:{place}", dit, fiche["nom"], "charge vide" if parti is None else "gages impayés",
                                *r.siege(r.maison), tri=rang, vers=vers(UNE_PAGE, "conseil"))


def _deuils_et_naissances(r):
    """Les morts et les naissances de la maison, quelques jours ; la mort du chef dit qui lui succède."""
    successions = {}
    for fait in r.faits_de_famille(max(r.regles.jours[DEUIL], r.regles.jours[NAISSANCE])):
        if fait["maison"] != r.maison:
            continue
        # La succession suit la mort dans la chronique : lue par la fin, elle vient d'abord.
        if fait["sorte"] == _vie.SUCCESSION:
            successions[fait["autre"]] = fait
        sorte = {_vie.MORT: DEUIL, _vie.NAISSANCE: NAISSANCE}.get(fait["sorte"])
        if sorte is None or not r.recent(sorte, fait["tick"]):
            continue
        dit = dire_le_fait(r.famille, fait)
        if fait["personne"] in successions:
            dit = f"{dit} {dire_le_fait(r.famille, successions[fait['personne']])}"
        nom, jours = r.famille.personnes[fait["personne"]].nom, r.il_y_a(fait["tick"])
        yield sorte, _cas(f"{sorte}:{fait['personne']}", dit.removesuffix("."), nom, _il_y_a(jours), *r.siege(r.maison),
                          fait["tick"], jours,
                          vers=vers(UNE_PAGE, "famille") if sorte == DEUIL else vers(UNE_PAGE, "personne", fait["personne"]))


_LECTEURS = (_sieges, _attaques, _batailles, _famines, _pestes, _malheurs_des_villes, _guerres, _demandes, _vassaux, _ordres_mecontents, _places, _evenement, _complots, _requete, _intrigues,
             _l_empire, _l_eglise, _menaces, _ruptures, _cadeaux, _dettes, _chertes, _grenier_et_vivres, _chantiers_arretes, _offres,
             _missions_a_prendre, _acheves, _mariages_demandes, _maladies, _sans_heritier, _charges_vides,
             _deuils_et_naissances)


def _alertes(r) -> list:
    """Une entrée par sorte présente, dans l'ordre des données, ses cas du plus au moins pressant."""
    par_sorte = {}
    for lecteur in _LECTEURS:
        for sorte, cas in lecteur(r):
            par_sorte.setdefault(sorte, []).append(cas)
    alertes = []
    for sorte, table in r.regles.sortes.items():
        cas = sorted(par_sorte.get(sorte, ()), key=lambda c: (c["tri"], c["cle"]))
        if cas:
            alertes.append({"sorte": sorte, "nom": table["nom"], "gravite": table["gravite"], "nombre": len(cas),
                            "cas": [{k: v for k, v in c.items() if k != "tri"} for c in cas[:r.regles.cas["au_plus"]]]})
    return alertes


# ---------- Les nouvelles ----------

class _Fait(NamedTuple):
    """Un fait daté du monde, sa phrase et le lieu où il mène. `chez_vous` : la maison ou un de ses vassaux y est mêlé."""

    tick: int
    sorte: str
    cle: str
    dit: str
    cell_id: int | None
    rang: int | None
    chez_vous: bool


def _faits(r):
    """Les faits datés que le monde garde, sans ordre."""
    monde, des_miens = r.monde, r.est_des_miens

    for guerre in (*(g.en_document() for g in getattr(monde, "guerres", ())), *(p["guerre"] for p in getattr(monde, "paix", ()))):
        agresseur, defenseur, allies = guerre["agresseur"], guerre["defenseur"], guerre.get("allies", ())
        chez_vous = defenseur in r.chaine or any(map(des_miens, (agresseur, defenseur, *(allie["maison"] for allie in allies))))
        if guerre["debut"] > 0:
            yield _Fait(guerre["debut"], GUERRE, f"{GUERRE}:{guerre['identifiant']}", _declare(r.nom(agresseur), r.nom(defenseur)), *r.siege(agresseur), chez_vous)
        for allie in allies:
            nom = r.nom(allie["maison"])
            yield _Fait(allie["depuis"], GUERRE, f"{GUERRE}:{guerre['identifiant']}:{allie['maison']}",
                        f"{sujet(nom)} {accorde(nom, 'prend', 'prennent')} les armes aux côtés {de(r.nom(allie['tete']))}", *r.siege(allie["maison"]), chez_vous)
    for lien in getattr(monde, "alliances", ()):
        une, autre = r.nom(lien.a), r.nom(lien.b)
        if lien.debut > 0:
            dit = (f"{sujet(une)} et {le(autre)} jurent une alliance" if lien.sorte == _diplomatie.ALLIANCE
                   else f"{sujet(une)} {accorde(une, 'promet', 'promettent')} de défendre {le(autre)}")
            yield _Fait(lien.debut, ALLIANCE, f"{ALLIANCE}:{lien.a}:{lien.b}:{lien.sorte}", dit, *r.siege(lien.a), des_miens(lien.a) or des_miens(lien.b))
    for finie in getattr(monde, "alliances_finies", ()):
        if finie["par"] is not None:
            yield _Fait(finie["fin"], RUPTURE, f"{RUPTURE}:{':'.join(finie['maisons'])}:{finie['fin']}", _dire_la_fin(r, finie),
                        *r.siege(finie["par"]), any(map(des_miens, finie["maisons"])))
    for pays, tick, dit in _cadeaux_recus(r):
        yield _Fait(tick, CADEAU, f"{CADEAU}:{pays}:{tick}", dit, *r.siege(pays), True)
    yield from _faits_d_argent(r)
    yield from _faits_des_vassaux(r)
    yield from _faits_des_familles(r)
    yield from _faits_des_intrigues(r)
    yield from _faits_de_l_empire(r)
    for paix in getattr(monde, "paix", ()):
        agresseur, defenseur = paix["guerre"]["agresseur"], paix["guerre"]["defenseur"]
        fiche = r.par_id.get(defenseur)
        yield _Fait(paix["tick"], PAIX, f"{PAIX}:{paix['guerre']['identifiant']}", f"{sujet(r.nom(agresseur))} et {le(r.nom(defenseur))} font la paix",
                    getattr(fiche, "cell_id", None), getattr(fiche, "rang", None), des_miens(agresseur) or des_miens(defenseur))
    for h in getattr(monde, "hommages", ()):
        fiche, vassal = r.par_id.get(h["vassal"]), r.nom(h["vassal"])
        yield _Fait(h["tick"], HOMMAGE, f"{HOMMAGE}:{h['vassal']}:{h['tick']}", f"{sujet(vassal)} {accorde(vassal, 'prête', 'prêtent')} hommage {a(r.nom(h['suzerain']))}",
                    getattr(fiche, "cell_id", None), getattr(fiche, "rang", None), des_miens(h["vassal"]) or des_miens(h["suzerain"]))
    for p in getattr(monde, "prises", ()):
        sorte = PERTE if des_miens(p["de"]) else PRISE
        yield _Fait(p["tick"], sorte, f"{PRISE}:{p['cell_id']}:{p['tick']}", r.prend(p), p["cell_id"], 0, des_miens(p["de"]) or des_miens(p["a"]))
    for e in getattr(monde, "batailles", ()):
        if e.etat == _rencontres.FINIE:
            gagne, perd = (e.camps[n].maison for n in (e.issue["vainqueur"], 1 - e.issue["vainqueur"]))
            sorte = DEFAITE if des_miens(perd) else VICTOIRE if des_miens(gagne) else BATAILLE
            yield _Fait(e.tick, sorte, f"{BATAILLE}:{e.identifiant}", f"{sujet(r.nom(gagne))} {accorde(r.nom(gagne), 'bat', 'battent')} {le(r.nom(perd))} à {r.lieu(e.cell_id, e.rang)}",
                        e.cell_id, e.rang, sorte != BATAILLE)
    for cid in villes_dessinees():
        if (cid, 0) not in r.lieux:
            continue
        etat, site = getattr(monde, "quartiers", {}).get(cid, _quartiers.Quartiers()), _quartiers.site_de(cid)
        for feu in etat.incendies:
            yield _Fait(feu.tick, INCENDIE, f"{INCENDIE}:{cid}:{feu.tick}",
                        f"Incendie à {r.lieu(cid)} · {_quartiers.rue_de(site, feu.lot)} · {len(feu.lots)} maison{'' if len(feu.lots) <= 1 else 's'}{_morts(feu.morts)}",
                        cid, 0, True)
        for f in etat.fievres:
            yield _Fait(f.tick, FIEVRE, f"{FIEVRE}:{cid}:{f.tick}", f"Fièvre à {r.lieu(cid)} · {_quartiers._nom_du_point(site, f.place)} · {f.malades} malades{_morts(f.morts)}",
                        cid, 0, True)
    peste, a_nous = getattr(monde, "peste", None), {cid for cid, _rang in r.lieux}
    for cid, foyer in peste.foyers.items() if peste is not None else ():
        # Chez les autres, seule la naissance d'une vague fait une nouvelle.
        if cid in a_nous:
            venue = "" if foyer.de is None else f" · venue {de(r.lieu(foyer.de))}"
            yield _Fait(foyer.debut, PESTE, f"{PESTE}:{cid}:{foyer.debut}",
                        f"Peste à {r.lieu(cid)}{venue} · {_malades(foyer.malades)}{_morts(_peste.morts_a_ce_jour(monde, foyer))}", cid, 0, True)
        elif foyer.de is None:
            yield _Fait(foyer.debut, PESTE, f"{PESTE}:{cid}:{foyer.debut}", f"La peste paraît à {r.lieu(cid)}", cid, 0, False)
    for pose in getattr(monde, "modificateurs", ()):
        if pose.identifiant == _evenements.IDENTIFIANT_FAMINE and pose.cible[0] == "lieu" and pose.cible[1:] in r.lieux:
            cid, rang = pose.cible[1:]
            yield _Fait(pose.debut, FAMINE, f"{FAMINE}:{cid}:{rang}:{pose.debut}", f"La famine prend {r.lieu(cid, rang)}", cid, rang, True)
    achevees = [b for b in getattr(monde, "batiments_de_province", ()) if b.maison == r.maison and b.fin is not None]
    types = _batiments.charger_types() if achevees else {}
    for b in achevees:
        yield _Fait(b.fin, ACHEVE, f"{ACHEVE}:{b.identifiant}", f"{types[b.nature].nom} : chantier achevé à {r.lieu(b.cell_id)}", b.cell_id, 0, True)
    for pays, prises in sorted(getattr(monde, "missions", {}).items()):
        for identifiant, tick in prises.items():
            mission = _missions.missions_de(pays).get(identifiant)
            if mission is not None:
                yield _Fait(tick, MISSION, f"{MISSION}:{pays}:{identifiant}", f"{sujet(r.nom(pays))} : « {mission.nom} »", *r.siege(pays), des_miens(pays))


def _faits_des_vassaux(r):
    """Les vassaux qui se révoltent, partent ou se soumettent, et les terres reprises ; qui rentre chez lui ne fait rien d'autre."""
    etat = _vassalite.vassalite_de(r.monde)
    for vassal, lien in () if etat is None else sorted(etat.vassaux.items()):
        if lien.revolte is not None and vassal in r.par_id:
            suzerain = r.par_id[vassal].suzerain
            yield _Fait(lien.revolte, REVOLTE, f"{REVOLTE}:{vassal}:{lien.revolte}", f"{sujet(r.nom(vassal))} se révolte contre {le(r.nom(suzerain))}",
                        *r.siege(vassal), r.est_des_miens(suzerain))
    for fait in () if etat is None else etat.finis:
        if fait["issue"] != _vassalite.RENTRE and fait["vassal"] in r.par_id:
            yield _Fait(fait["tick"], HOMMAGE, f"{HOMMAGE}:{fait['vassal']}:{fait['tick']}", _dire_le_depart(r, fait), *r.siege(fait["vassal"]),
                        any(r.est_des_miens(m) for m in (fait["suzerain"], fait["nouveau"]) if m is not None))


def _faits_des_intrigues(r):
    """Les siennes, le droit qu'un pays retrouve sur une terre, l'agent pris chez soi et ceux que les autres dénoncent ; ce que les
    princes se font en secret ne se dit pas."""
    etat = _intrigue.intrigues_de(r.monde)
    for fait in () if etat is None else etat.faits:
        maison, tick, sorte = fait["maison"], fait["tick"], AGENT if fait["issue"] == _intrigue.DECOUVERTE else INTRIGUE
        cle = f"{sorte}:{maison}:{fait['cible']}:{fait['sorte']}:{tick}"
        if maison == r.maison:
            if fait["issue"] not in _FINS_VOULUES:
                yield _Fait(tick, sorte, cle, intrigue_servie.dire_la_fin(r, fait), *r.siege(fait["cible"]), True)
        elif fait["sorte"] == _intrigue.DROIT and fait["issue"] == _intrigue.REUSSIE:
            yield _Fait(tick, sorte, cle, intrigue_servie.dire_le_droit(r, fait), fait["cell_id"], 0, r.est_des_miens(fait["cible"]))
    for trouvee in () if etat is None else etat.decouvertes:
        a_vous = trouvee.victime == r.maison
        if a_vous or (trouvee.reponse == _intrigue.DENONCER and trouvee.coupable != r.maison):
            yield _Fait(trouvee.tick if a_vous else trouvee.repondue, AGENT, f"{AGENT}:{trouvee.victime}:{trouvee.coupable}:{trouvee.tick}",
                        intrigue_servie.dire_le_masque(r, trouvee, a_vous), *r.siege(trouvee.coupable), a_vous)


def _faits_de_l_empire(r):
    """Les titres donnés, les élections, les papes que l'on quitte, les excommunications et les conciles."""
    for etat in (_empire.empire_de(r.monde), _papes.eglise_de(r.monde)):
        for fait in () if etat is None else etat.faits:
            sorte = _NOUVELLES_DE_L_EMPIRE[fait["sorte"]]
            yield _Fait(fait["tick"], sorte, _cle_d_un_fait(sorte, fait), empire_servi.dire_un_fait(r, fait), *_ou_d_un_fait(r, fait),
                        fait["maison"] is not None and r.est_des_miens(fait["maison"]))


def _a_ete_chef(r, maison, personne) -> bool:
    """La personne tient la maison, ou la tenait avant le chef d'aujourd'hui."""
    chef = _famille.chef_de(r.monde, maison)
    return (chef is not None and chef.id == personne) or r.famille.regnes.get(maison, {}).get("avant") == personne


def _faits_des_familles(r):
    """Ce que la chronique raconte : tout chez la maison et ses vassaux ; ailleurs, la succession d'un chef de pays et le
    mariage d'un chef. Un mariage noté dans les deux maisons ne fait qu'une nouvelle."""
    noces, apports = {}, set()
    for fait in r.faits_de_famille(r.regles.nouvelles["jours"]):
        sorte, maison = _NOUVELLES_DES_FAMILLES.get(fait["sorte"]), fait["maison"]
        if sorte is None:
            continue
        chez_vous = r.est_des_miens(maison)
        de_pays = fait["sorte"] == _vie.SUCCESSION and maison in r.pays
        if not (chez_vous or de_pays or (sorte == MARIAGE and _a_ete_chef(r, maison, fait["personne"]))):
            continue
        dit = dire_le_fait(r.famille, fait).removesuffix(".")
        if sorte == MARIAGE:
            cle = f"{sorte}:{':'.join(fait['couple'])}:{fait['tick']}"
        else:
            cle = f"{sorte}:{fait['sorte']}:{fait['personne']}:{fait['tick']}"
            if not chez_vous:
                dit = f"{sujet(r.nom(maison))} : {dit}"
        nouvelle = _Fait(fait["tick"], sorte, cle, dit, *r.siege(maison), chez_vous)
        if fait["sorte"] == _heritage.HERITAGE:
            # Noté dans la maison qui donne et dans celle qui reçoit : une seule nouvelle.
            if cle not in apports:
                apports.add(cle)
                yield nouvelle
        elif sorte != MARIAGE:
            yield nouvelle
        elif chez_vous or cle not in noces:
            noces[cle] = nouvelle
    yield from noces.values()


def _faits_d_argent(r):
    """Les terres vendues, engagées ou reprises, les banqueroutes et les monnaies affaiblies."""
    foncier, dettes = getattr(r.monde, "foncier", None), getattr(r.monde, "dettes", None)
    for vente in () if foncier is None else foncier.ventes:
        qui, ou = r.nom(vente["de"]), r.lieu(vente["cell_id"], min(vente["rangs"]))
        fait = accorde(qui, "vend", "vendent") if vente["gage"] is None else accorde(qui, "engage", "engagent")
        yield _Fait(vente["tick"], TERRE, f"{TERRE}:{vente['cell_id']}:{vente['tick']}",
                    f"{sujet(qui)} {fait} {ou} {a(r.nom(vente['a']))} pour {_monnaie.dire_florins(vente['florins'])}", vente["cell_id"], min(vente["rangs"]),
                    r.est_des_miens(vente["de"]) or r.est_des_miens(vente["a"]))
    for table, fait in () if dettes is None else ((dettes.banqueroutes, "banqueroute"), (dettes.affaiblies, "monnaie")):
        for pays, tick in sorted(table.items()):
            nom = r.nom(pays)
            dit = accorde(nom, "fait banqueroute", "font banqueroute") if fait == "banqueroute" else accorde(nom, "affaiblit sa monnaie", "affaiblissent leur monnaie")
            yield _Fait(tick, DETTE, f"{DETTE}:{fait}:{pays}:{tick}", f"{sujet(nom)} {dit}", *r.siege(pays), r.est_des_miens(pays))


def _morts(n) -> str:
    """Les morts d'un feu, d'une fièvre ou de la peste, à la suite de ses maisons ou de ses malades ; rien quand il n'y en a pas."""
    return "" if n == 0 else f", {_guerre.ecrire_nombre(n, 0)} mort{'' if n <= 1 else 's'}"


def _nouvelles(r) -> list:
    """Les faits de l'année écoulée, du plus récent au plus ancien ; le même jour, le plus grave d'abord."""
    ordre = {sorte: rang for rang, sorte in enumerate(r.regles.sortes)}
    faits = sorted((f for f in _faits(r) if r.il_y_a(f.tick) < r.regles.nouvelles["jours"]), key=lambda f: (-f.tick, ordre[f.sorte], f.cle))
    return [f._asdict() | {"nom": r.regles.sortes[f.sorte]["nom"], "gravite": r.regles.sortes[f.sorte]["gravite"],
                           "date": _constantes.date_de_tick(f.tick)} for f in faits[:r.regles.nouvelles["au_plus"]]]


def document_des_alertes(monde, maison, noms, pays=None) -> dict:
    """`GET /alertes?maison=M` : ce qui réclame l'œil de la maison au tick courant, et les nouvelles de son année.

    `noms` : les noms servis des lieux, par cellule (`sim.noms.noms_depuis_monde`). `pays` : le nom du pays de chaque
    maison qui règne (`pays_servis.noms_des_pays_tenus`), lu sur le monde quand il n'est pas donné.
    """
    releve = _Releve(monde, maison, noms, noms_des_pays_tenus(monde) if pays is None else pays)
    return {"maison": maison, "tick": monde.ticks_ecoules, "date": monde.date_simulation,
            "alertes": _alertes(releve), "nouvelles": _nouvelles(releve)}
