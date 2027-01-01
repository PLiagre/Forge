"""Les requêtes : ce que les gens d'un pays viennent demander à leur prince, et ce que change sa réponse.

Au milieu de chaque mois, `ouvrir` donne au plus une requête à chaque pays qui n'en a pas eu depuis longtemps. Elle naît d'un
état du monde, sa cause : un vassal qui n'a pas la haute justice, une route où passent des marchands, un ordre fâché. Elle
nomme ceux qu'elle concerne et fixe le mois de recettes qui sert d'étalon à ses florins. Une urgence passe devant ; sinon
vient celle que le pays a le moins vue, et rien ne se tire au sort. Le pays qui a déjà autre chose à trancher attend le mois
suivant, et celui qui est en guerre n'entend que les urgences.

Le prince répond par une intention, que le joueur et l'IA (`sim/requetes_ia.py`) déposent par le même chemin. Au bout du délai,
la réponse par défaut vaut ; elle ne prend ni pièce ni point. Une réponse ne crée rien : ses florins passent d'un trésor à une
bourse, ou d'une bourse à un trésor ; ses taux sont des modificateurs datés ; ce qu'on en retient s'efface avec les années.

Les chiffres et les textes vivent dans `data/requetes.toml` (niveau 2). Ce que ce module prend au reste du moteur s'importe dans
ses fonctions.
"""
from collections import Counter
from dataclasses import dataclass, field
import functools
import math
from pathlib import Path
import re
from types import SimpleNamespace
import zlib

import sim.constants as _constantes
from sim import modificateurs as _modificateurs
from sim import ordres as _ordres
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField
from sim.ordres import OrdreInvalide, mot, nombre, table
from sim.vassalite import _ticks

_CHEMIN = Path(__file__).parents[1] / "data" / "requetes.toml"
REPONDRE = "repondre_a_une_requete"
CHAMPS = {REPONDRE: ("type", "maison", "choix")}
SOURCE = "requete"  # « requete:<requête>:<maison> » : d'où viennent les taux d'une réponse

LIEU, VASSAL, AUTRE, VOISIN = "lieu", "vassal", "autre", "voisin"
MENEURS, VILLES = "meneurs", "villes"
FAVEUR, REFUS = "faveur", "refus"
_FORMES = ("sujet", "de", "a", "court")
_CHOIX_MIN, _CHOIX_MAX = 2, 4
_DEUX_MENEURS = 2

_REGLES = ("delai_jours", "jours_entre_deux", "premiere_jours", "etalement_jours", "annees_de_memoire", "florins_au_moins",
           "arrondi_florins", "part_d_une_bourse")
_CHAMPS_D_UNE_REQUETE = ("nom", "dit", "icone", "cause", "seuils", "annees_entre", "par_defaut", "choix")
_DRAPEAUX = ("urgente", "catholique")
_CHAMPS_D_UN_CHOIX = ("id", "nom", "dit")
_FACULTATIFS = ("florins", "avec", "points", "jauges", "ordres", "gens", "privilege", "annees", "trace", "modificateurs", "penchant")
_IA = ("mois_de_recettes", "mois_a_l_aise", "mois_a_garder", "point", "vassal", "voisin", "refus", "deja_fidele", "mecontent", "annees_au_plus")
_MOT = re.compile(r"\{(\w+)(?::([^{}]*))?\}")


def _seuil_valide(champ, valeur) -> bool:
    """Un seuil qui nomme une chose des données la nomme juste ; les autres sont des nombres."""
    from sim import monnaie, vassalite
    if champ == "ordre":
        return valeur in _ordres.ORDRES
    if champ == "privilege":
        return valeur in vassalite.charger_regles().privileges
    if champ == "impots":
        return bool(valeur) and set(valeur) <= set(monnaie.charger_regles().niveaux)
    if champ == "saisons":
        return bool(valeur) and all(0 < debut <= fin <= _constantes.CALENDAR_DAYS_PER_YEAR for debut, fin in valeur)
    return nombre(valeur, champ) is not None


# --- Les données ---------------------------------------------------------------------

@dataclass(frozen=True)
class Choix:
    """Une réponse. `florins` : des mois de recettes, négatifs quand le trésor paie ; `avec` : qui les touche ou les donne ;
    `gens` : acteur → `FAVEUR` ou `REFUS` ; `effets` : ses taux, pendant `annees`, sous le nom `trace` ; `penchant` : trait du
    prince → ce qu'il y ajoute pour l'IA."""

    identifiant: str
    nom: str
    dit: str
    florins: float = 0.0
    avec: str | None = None
    points: dict = field(default_factory=dict)
    jauges: dict = field(default_factory=dict)
    ordres: dict = field(default_factory=dict)
    gens: dict = field(default_factory=dict)
    privilege: str | None = None
    annees: float = 0.0
    trace: str | None = None
    modificateurs: dict = field(default_factory=dict)
    penchant: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Sorte:
    """Une requête des données : sa cause et ses seuils, ses réponses dans l'ordre où l'écran les montre. `urgente` : elle passe
    devant et vient même en guerre ; `catholique` : les seuls pays de la chrétienté latine la reçoivent."""

    identifiant: str
    nom: str
    dit: str
    icone: str
    cause: str
    seuils: dict
    urgente: bool
    catholique: bool
    annees_entre: float
    par_defaut: str
    choix: dict


def remplir(texte, dire) -> str:
    """Le texte, chaque « {acteur:forme} » écrit par `dire(acteur, forme)`."""
    return _MOT.sub(lambda lu: dire(*lu.groups(default="")), texte)


def _lire_un_texte(texte, ou, acteurs) -> str:
    """Un texte dont les acteurs sont ceux de la cause et les formes, celles que l'écran sait écrire."""
    def verifier(acteur, forme):
        if acteur not in acteurs or not (forme in ("", *_FORMES) or forme.count("|") == 1):
            raise OrdreInvalide(f"{ou} : « {{{acteur}{':' if forme else ''}{forme}}} » ne se lit pas ; acteurs : {', '.join(acteurs) or 'aucun'}")
        return ""
    if set("{}") & set(remplir(mot(texte, ou), verifier)):
        raise OrdreInvalide(f"{ou} : accolades mal fermées")
    return texte


def _lire_un_choix(brute, ou, acteurs) -> Choix:
    from sim import famille, jauges, vassalite
    regles = jauges.charger_regles()
    table(brute, ou, _CHAMPS_D_UN_CHOIX, _FACULTATIFS)
    florins, avec = nombre(brute.get("florins", 0), f"{ou}.florins"), brute.get("avec")
    paient, touchent = {LIEU, VASSAL, VILLES}, {LIEU, VASSAL, MENEURS}
    if (avec is None) != (florins == 0) or florins and avec not in (touchent if florins < 0 else paient):
        raise OrdreInvalide(f"{ou}.avec : qui touche les florins ({', '.join(sorted(touchent))}) ou qui les donne ({', '.join(sorted(paient))})")
    if avec in (LIEU, VASSAL) and avec not in acteurs:
        raise OrdreInvalide(f"{ou}.avec : la cause ne donne pas de {avec}")
    for champ, noms in (("points", regles.points), ("jauges", regles.jauges), ("ordres", _ordres.ORDRES),
                        ("penchant", famille.regles_de_la_famille()["traits"])):
        for cle, valeur in table(brute.get(champ, {}), f"{ou}.{champ}", (), tuple(noms)).items():
            if nombre(valeur, f"{ou}.{champ}.{cle}") == 0:
                raise OrdreInvalide(f"{ou}.{champ}.{cle} : écart non nul attendu")
    for acteur, geste in table(brute.get("gens", {}), f"{ou}.gens", (), tuple(a for a in acteurs if a != LIEU)).items():
        if geste not in (FAVEUR, REFUS):
            raise OrdreInvalide(f"{ou}.gens.{acteur} : {FAVEUR} ou {REFUS} attendu, reçu {geste!r}")
    privilege = brute.get("privilege")
    if privilege is not None and (VASSAL not in acteurs or privilege not in vassalite.charger_regles().privileges):
        raise OrdreInvalide(f"{ou}.privilege : un privilège de data/vassalite.toml, pour le vassal de la cause, attendu, reçu {privilege!r}")
    effets = _ordres.lire_les_effets({"modificateurs": brute.get("modificateurs", {})}, ou).modificateurs
    if bool(effets) != ("trace" in brute) or bool(effets) != ("annees" in brute):
        raise OrdreInvalide(f"{ou} : `modificateurs`, `annees` et `trace` vont ensemble")
    if "pays" in effets or {LIEU, "cellule"} & set(effets) and LIEU not in acteurs:
        raise OrdreInvalide(f"{ou}.modificateurs : une portée que la cause ne donne pas")
    if effets:
        mot(brute["trace"], f"{ou}.trace")
        if nombre(brute["annees"], f"{ou}.annees") <= 0:
            raise OrdreInvalide(f"{ou}.annees : une durée attendue")
    return Choix(mot(brute["id"], f"{ou}.id"), _lire_un_texte(brute["nom"], f"{ou}.nom", acteurs), _lire_un_texte(brute["dit"], f"{ou}.dit", acteurs),
                 **{champ: brute[champ] for champ in _FACULTATIFS if champ in brute and champ != "modificateurs"}, modificateurs=effets)


def _lire_une_sorte(identifiant, brute) -> Sorte:
    ou = f"requetes.{identifiant}"
    table(brute, ou, _CHAMPS_D_UNE_REQUETE, _DRAPEAUX)
    if brute["cause"] not in _CAUSES:
        raise OrdreInvalide(f"{ou}.cause : {', '.join(_CAUSES)} attendu, reçu {brute['cause']!r}")
    _lire, acteurs, seuils = _CAUSES[brute["cause"]]
    for champ, valeur in table(brute["seuils"], f"{ou}.seuils", tuple(seuils)).items():
        if not _seuil_valide(champ, valeur):
            raise OrdreInvalide(f"{ou}.seuils.{champ} : {valeur!r} ne se lit pas")
    for drapeau in _DRAPEAUX:
        if not isinstance(brute.get(drapeau, False), bool):
            raise OrdreInvalide(f"{ou}.{drapeau} : vrai ou faux attendu")
    if nombre(brute["annees_entre"], f"{ou}.annees_entre") <= 0:
        raise OrdreInvalide(f"{ou}.annees_entre : une durée attendue")
    if not isinstance(brute["choix"], list) or not _CHOIX_MIN <= len(brute["choix"]) <= _CHOIX_MAX:
        raise OrdreInvalide(f"{ou}.choix : de {_CHOIX_MIN} à {_CHOIX_MAX} réponses attendues")
    lus = [_lire_un_choix(un, f"{ou}.choix[{rang}]", acteurs) for rang, un in enumerate(brute["choix"])]
    choix = {un.identifiant: un for un in lus}
    if len(choix) != len(lus):
        raise OrdreInvalide(f"{ou}.choix : deux réponses de même identifiant")
    defaut = choix.get(brute["par_defaut"])
    if defaut is None:
        raise OrdreInvalide(f"{ou}.par_defaut : une des réponses attendue ({', '.join(choix)}), reçu {brute['par_defaut']!r}")
    if defaut.florins or defaut.points or defaut.privilege:
        raise OrdreInvalide(f"{ou}.par_defaut : elle ne prend ni pièce ni point et n'accorde rien, nul n'ayant répondu")
    return Sorte(identifiant, mot(brute["nom"], f"{ou}.nom"), _lire_un_texte(brute["dit"], f"{ou}.dit", acteurs), mot(brute["icone"], f"{ou}.icone"),
                 brute["cause"], brute["seuils"], *(brute.get(drapeau, False) for drapeau in _DRAPEAUX), brute["annees_entre"],
                 brute["par_defaut"], choix)


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : champs exacts, nombres finis, textes et effets que la cause permet."""
    table(document, "requetes", ("regles", "ia", "requetes"))
    regles = table(document["regles"], "regles", _REGLES)
    for champ in _REGLES:
        if nombre(regles[champ], f"regles.{champ}") <= 0:
            raise OrdreInvalide(f"regles.{champ} : plus que zéro attendu")
    if regles["delai_jours"] <= _constantes.FENETRE_FLUX_TICKS * _constantes.TICK_DURATION_DAYS:
        raise OrdreInvalide("regles.delai_jours : plus d'un mois attendu, l'IA ne décidant qu'une fois par mois")
    ia = table(document["ia"], "ia", (*_IA, "jauges", "grandeurs"))
    for champ in _IA:
        nombre(ia[champ], f"ia.{champ}", 0)
    from sim import jauges
    toutes, grandeurs = tuple(jauges.charger_regles().jauges), tuple(_modificateurs.charger_donnees().grandeurs)
    for champ, lus in (("jauges", table(ia["jauges"], "ia.jauges", toutes)), ("grandeurs", table(ia["grandeurs"], "ia.grandeurs", (), grandeurs))):
        for cle, valeur in lus.items():
            nombre(valeur, f"ia.{champ}.{cle}")
    if not isinstance(document["requetes"], dict) or not document["requetes"]:
        raise OrdreInvalide("requetes : au moins une attendue")
    return SimpleNamespace(regles=regles, ia=ia, requetes={r: _lire_une_sorte(r, brute) for r, brute in document["requetes"].items()})


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    return lire_regles(lire_toml(_CHEMIN))


# --- Ce que le monde garde -------------------------------------------------------------

@dataclass(frozen=True)
class Requete(_NoBadSpatialField):
    """Celle qui attend la réponse d'un pays. `mois` : les florins d'un mois de ses recettes, le jour où elle s'est ouverte ;
    `cell_id` et `rang` : le lieu qu'elle concerne ; `vassal`, `autre`, `voisin` : les maisons."""

    identifiant: str
    ouverte: int
    mois: float
    cell_id: int | None = None
    rang: int | None = None
    vassal: str | None = None
    autre: str | None = None
    voisin: str | None = None

    def en_document(self) -> dict:
        document = {"identifiant": self.identifiant, "ouverte": self.ouverte, "mois": self.mois, "cell_id": self.cell_id, "rang": self.rang,
                    "vassal": self.vassal, "autre": self.autre, "voisin": self.voisin}
        return {cle: valeur for cle, valeur in document.items() if valeur is not None}


@dataclass
class Requetes:
    """`ouvertes` : maison → sa `Requete` ; `vues` : maison → {requête: le tick de la dernière fois}."""

    ouvertes: dict = field(default_factory=dict)
    vues: dict = field(default_factory=dict)

    def en_document(self) -> dict:
        document = {"ouvertes": {m: r.en_document() for m, r in sorted(self.ouvertes.items())},
                    "vues": {m: dict(sorted(lues.items())) for m, lues in sorted(self.vues.items())}}
        return {cle: valeur for cle, valeur in document.items() if valeur}


def installer(monde) -> None:
    monde.requetes = Requetes()


def requetes_de(monde) -> Requetes | None:
    """None dans un monde construit à la main, où nul ne vient rien demander."""
    return getattr(monde, "requetes", None)


def requete_de(monde, maison) -> Requete | None:
    """Celle qui attend la réponse de cette maison, ou None."""
    etat = requetes_de(monde)
    return None if etat is None else etat.ouvertes.get(maison)


# --- Les causes -----------------------------------------------------------------------------

class _Affaire:
    """Ce qu'une cause lit : le monde d'un instant, le pays et les seuils de la requête."""

    def __init__(self, lecture, maison, seuils, cle):
        self.lecture, self.monde, self.maison, self.seuils, self._cle = lecture, lecture.monde, maison, seuils, cle

    def choisir(self, candidats):
        """Un des candidats : toujours le même pour cette requête, ce pays et ce mois ; None quand il n'y en a pas."""
        return min(candidats, key=lambda c: (zlib.crc32(f"{self._cle}:{c}".encode()), str(c)), default=None)

    def au_lieu(self, cell_id, rang=0) -> dict:
        return {"cell_id": cell_id, "rang": rang}

    def au_siege(self) -> dict | None:
        """Là où ce prince dépense."""
        from sim.monnaie import _lieu_de_depense
        siege = _lieu_de_depense(self.monde, self.lecture.par_id[self.maison])
        return None if siege is None else self.au_lieu(*siege)

    def au_bourg(self, garder=lambda _bourg: True) -> dict | None:
        """Un des bourgs du pays que `garder` retient, parmi ceux que nulle réponse à cette requête ne touche encore."""
        source = f"{SOURCE}:{self._cle.partition(':')[0]}:{self.maison}"
        pris = {p.cible[1] for p in self.monde.modificateurs if p.source == source and p.cible[0] in ("lieu", "cellule")}
        choisi = self.choisir(cid for cid in self.lecture.bourgs(self.maison)
                              if cid not in pris and garder(self.monde.cells[cid].lieux[0]))
        return None if choisi is None else self.au_lieu(choisi)

    def vassaux_tranquilles(self) -> list:
        """Ses vassaux qui ne sont ni révoltés ni en train de perdre leurs terres."""
        from sim.vassalite import vassal_de
        liens = ((v, vassal_de(self.monde, v)) for v in self.lecture.vassaux(self.maison))
        return [v for v, lien in liens if lien.revolte is None and lien.absorbe is None]


def _un_vassal_sans_privilege(c):
    from sim.vassalite import vassal_de
    seuils, lecture = c.seuils, c.lecture
    candidats = [v for v in c.vassaux_tranquilles() if seuils["privilege"] not in vassal_de(c.monde, v).privileges
                 and seuils["humeur_au_moins"] <= lecture.humeur(v) <= seuils["humeur_au_plus"]]
    choisi = c.choisir(sorted(candidats, key=lambda v: (-lecture.habitants(v), v))[:seuils["parmi"]])
    return None if choisi is None else {"vassal": choisi}


def _deux_vassaux_voisins(c):
    """Deux vassaux qui tiennent des lieux de la même cellule."""
    vassaux, couples = set(c.vassaux_tranquilles()), set()
    for cid in c.lecture.cellules(c.maison):
        ici = sorted({lieu.maitre for lieu in c.monde.cells[cid].lieux} & vassaux)
        couples.update((un, autre) for rang, un in enumerate(ici) for autre in ici[rang + 1:])
    choisi = c.choisir(couples)
    return None if choisi is None else dict(zip((VASSAL, AUTRE), choisi))


def _en_paix_et_riche(c):
    """Un pays en paix, qui a tant de mois de recettes devant lui et n'a pas encore tout le Renom du monde."""
    from sim import monnaie
    if c.lecture.guerres(c.maison) or c.lecture.renom(c.maison) > c.seuils["renom_au_plus"]:
        return None
    assez = monnaie.tresor_de(c.monde, c.maison) >= c.seuils["mois"] * mois_de_recettes(c.monde, c.maison)
    return c.au_siege() if assez else None


def _un_ordre_mecontent(c):
    loyaute = c.lecture.loyaute(c.maison, c.seuils["ordre"])
    return c.au_siege() if loyaute is not None and loyaute <= c.seuils["loyaute"] else None


def _un_ordre_fidele(c):
    loyaute = c.lecture.loyaute(c.maison, c.seuils["ordre"])
    return c.au_siege() if loyaute is not None and loyaute >= c.seuils["loyaute"] else None


def _en_guerre(c):
    """Une guerre qui dure depuis assez de jours."""
    depuis = [(c.lecture.tick - g.debut) * _constantes.TICK_DURATION_DAYS for g in c.lecture.guerres(c.maison)]
    return c.au_siege() if max(depuis, default=0) >= c.seuils["jours"] else None


def _un_bourg_du_domaine(c):
    return c.au_bourg(lambda bourg: bourg.maitre == c.maison and bourg.population >= c.seuils["habitants"])


def _une_grande_ville(c):
    return c.au_bourg(lambda bourg: bourg.population >= c.seuils["habitants"])


def _un_bourg(c):
    return c.au_bourg()


def _une_route_marchande(c):
    """Le bourg du pays où passent le plus de marchands, quand son Droit ne les garde pas assez."""
    from sim.jauges import charger_regles as regles_des_jauges, etat as jauges_de
    from sim.negoce import negoce_de
    etat, siens = negoce_de(c.monde), set(c.lecture.bourgs(c.maison))
    if etat is None or jauges_de(c.monde, c.maison, regles_des_jauges())["droit"] > c.seuils["droit_au_plus"]:
        return None
    passent = Counter(cid for passage in etat.passages.values() for cid in passage.chemin if cid in siens)
    return c.au_lieu(min(passent, key=lambda cid: (-passent[cid], cid))) if passent else None


def _une_place_de_commerce(c):
    """Un bourg qui a sa foire, son marché, sa halle ou sa draperie."""
    from sim.negoce import negoce_de
    natures = _ordres.charger_regles().raisons[_ordres.VILLES][_ordres.BATIMENTS].batiments
    etat = negoce_de(c.monde)
    places = {b.cell_id for b in c.monde.batiments_de_province if b.nature in natures and not b.en_chantier}
    places |= set() if etat is None else set(etat.foires)
    choisi = c.choisir(cid for cid in c.lecture.bourgs(c.maison) if cid in places)
    return None if choisi is None else c.au_lieu(choisi)


def _une_campagne_chargee(c):
    """Une terre du pays que la famine tient ; à défaut, une quelconque quand l'impôt pèse."""
    from sim import monnaie
    affames = {cid for cid, _rang in c.lecture.affames}
    choisi = c.choisir(cid for cid in c.lecture.bourgs(c.maison) if cid in affames)
    if choisi is None and monnaie.niveau_d_impot(c.monde, c.maison, monnaie.charger_regles()).id in c.seuils["impots"]:
        choisi = c.choisir(c.lecture.bourgs(c.maison))
    return None if choisi is None else c.au_lieu(choisi)


def _en_saison(c) -> bool:
    jour = c.monde.date_simulation["jour_de_l_annee"]
    return any(debut <= jour <= fin for debut, fin in c.seuils["saisons"])


def _une_saison(c):
    """Un bourg du pays, à la saison dite."""
    return c.au_bourg() if _en_saison(c) else None


def _une_crue(c):
    """Un bourg où passent des marchands, à la saison où les eaux montent."""
    from sim.negoce import negoce_de
    etat = negoce_de(c.monde)
    if etat is None or not _en_saison(c):
        return None
    passent = {cid for passage in etat.passages.values() for cid in passage.chemin}
    choisi = c.choisir(cid for cid in c.lecture.bourgs(c.maison) if cid in passent)
    return None if choisi is None else c.au_lieu(choisi)


def _un_chantier_ouvert(c):
    """Un bourg du pays où son prince bâtit."""
    siens = set(c.lecture.bourgs(c.maison))
    choisi = c.choisir({b.cell_id for b in c.monde.batiments_de_province if b.en_chantier and b.maison == c.maison} & siens)
    return None if choisi is None else c.au_lieu(choisi)


def _l_autre_pape(c):
    """Un bourg du pays dont un voisin suit l'autre pape."""
    from sim.papes import pape_de
    sien = pape_de(c.monde, c.maison)
    if sien is None:
        return None
    choisi = c.choisir(cid for cid in c.lecture.bourgs(c.maison)
                       if any(pape_de(c.monde, voisin) not in (None, sien) for voisin in c.lecture.voisins(cid)))
    return None if choisi is None else c.au_lieu(choisi)


def _sous_un_pape(c):
    """Un pays qui suit un pape sans tenir lui-même son siège."""
    from sim.papes import pape_de, tient_le_siege
    pape = pape_de(c.monde, c.maison)
    return None if pape is None or tient_le_siege(c.lecture, c.maison) else c.au_siege()


def _un_prince_de_l_empire(c):
    """L'empereur, pour un pays de l'Empire qui n'est ni le sien, ni son ennemi, ni lié à lui par l'hommage."""
    from sim import empire
    regnant, siege, lecture = empire.empereur_de(c.monde), c.au_siege(), c.lecture
    if siege is None or regnant is None or regnant == c.maison or regnant not in lecture.pays or not empire.est_de_l_empire(lecture, c.maison):
        return None
    return None if regnant in lecture.ennemis(c.maison) or lecture.lies(c.maison, regnant) else {**siege, "voisin": regnant}


def _un_voisin_a_la_frontiere(c):
    """Un pays qui touche une terre dont le prince tient le bourg : ni ami, ni ennemi, ni lié par l'hommage."""
    lecture = c.lecture
    exclus = {c.maison, *lecture.allies(c.maison), *lecture.ennemis(c.maison)}
    choisi = c.choisir((cid, voisin) for cid in lecture.bourgs(c.maison) for voisin in lecture.voisins(cid)
                       if voisin not in exclus and not lecture.lies(c.maison, voisin))
    return None if choisi is None else {**c.au_lieu(next(iter(choisi))), "voisin": choisi[-1]}


# cause → (ce qui la lit, les acteurs qu'elle nomme, ses seuils)
_CAUSES = {
    "vassal_sans_privilege": (_un_vassal_sans_privilege, (VASSAL,), ("privilege", "humeur_au_moins", "humeur_au_plus", "parmi")),
    "deux_vassaux_voisins": (_deux_vassaux_voisins, (VASSAL, AUTRE), ()),
    "paix_et_tresor": (_en_paix_et_riche, (LIEU,), ("mois", "renom_au_plus")),
    "ordre_mecontent": (_un_ordre_mecontent, (LIEU,), ("ordre", "loyaute")),
    "ordre_fidele": (_un_ordre_fidele, (LIEU,), ("ordre", "loyaute")),
    "en_guerre": (_en_guerre, (LIEU,), ("jours",)),
    "bourg_du_domaine": (_un_bourg_du_domaine, (LIEU,), ("habitants",)),
    "grande_ville": (_une_grande_ville, (LIEU,), ("habitants",)),
    "un_bourg": (_un_bourg, (LIEU,), ()),
    "route_marchande": (_une_route_marchande, (LIEU,), ("droit_au_plus",)),
    "place_de_commerce": (_une_place_de_commerce, (LIEU,), ()),
    "campagne_chargee": (_une_campagne_chargee, (LIEU,), ("impots",)),
    "crue": (_une_crue, (LIEU,), ("saisons",)),
    "saison": (_une_saison, (LIEU,), ("saisons",)),
    "chantier_ouvert": (_un_chantier_ouvert, (LIEU,), ()),
    "autre_pape": (_l_autre_pape, (LIEU,), ()),
    "suit_un_pape": (_sous_un_pape, (LIEU,), ()),
    "prince_de_l_empire": (_un_prince_de_l_empire, (LIEU, VOISIN), ()),
    "voisin_a_la_frontiere": (_un_voisin_a_la_frontiere, (LIEU, VOISIN), ()),
}


# --- S'ouvrir --------------------------------------------------------------------------------

def mois_de_recettes(monde, maison) -> float:
    """Ce qu'un mois ordinaire rapporte à ce prince, arrondi : l'étalon des florins d'une requête."""
    from sim import monnaie
    regles, etat = charger_regles().regles, monnaie.monnaie_de(monde)
    lus = 0.0 if etat is None else monnaie.recettes_ordinaires(etat, maison)
    return max(regles["florins_au_moins"], round(lus / regles["arrondi_florins"]) * regles["arrondi_florins"])


def _attend_son_tour(maison, vues, tick, regles) -> bool:
    """Vrai tant qu'il est trop tôt pour une requête de plus dans ce pays."""
    if vues:
        return tick - max(vues.values()) < _ticks(regles["jours_entre_deux"])
    return tick < _ticks(regles["premiere_jours"] + zlib.crc32(maison.encode()) % regles["etalement_jours"])


def _la_prochaine(lecture, maison, vues) -> Requete | None:
    """La première requête dont la cause tient : les urgences d'abord, puis celles que ce pays a le moins vues. En guerre, les
    seules urgences."""
    from sim.papes import est_catholique
    mois, annee = lecture.tick // _constantes.FENETRE_FLUX_TICKS, _ticks(_constantes.CALENDAR_DAYS_PER_YEAR)
    en_paix, latin = not lecture.guerres(maison), est_catholique(lecture.monde, maison)
    ouvertes = [s for s in charger_regles().requetes.values()
                if (en_paix or s.urgente) and (latin or not s.catholique)
                and (s.identifiant not in vues or lecture.tick - vues[s.identifiant] >= s.annees_entre * annee)]
    for sorte in sorted(ouvertes, key=lambda s: (not s.urgente, vues.get(s.identifiant, -1),
                                                 zlib.crc32(f"{s.identifiant}:{maison}:{mois}".encode()))):
        lire, _acteurs, _seuils = _CAUSES[sorte.cause]
        acteurs = lire(_Affaire(lecture, maison, sorte.seuils, f"{sorte.identifiant}:{maison}:{mois}"))
        if acteurs is not None:
            return Requete(sorte.identifiant, lecture.tick, mois_de_recettes(lecture.monde, maison), **acteurs)
    return None


def deja_occupes(lecture) -> set:
    """Les pays qui ont déjà à trancher : une famine, ce qu'un autre pays leur demande, un vassal qui vient de se révolter, un
    agent pris chez eux, une affaire de leur cour."""
    from sim import vassalite
    from sim.diplomatie import EN_ATTENTE
    monde, delai = lecture.monde, _ticks(vassalite.charger_regles().revolte["jours_avant_l_offre"])
    occupes = {*monde.evenements, *(d.a for d in monde.demandes if d.etat == EN_ATTENTE)}
    if monde.vassalite is not None:
        occupes |= {lecture.tete(vassal) for vassal, lien in monde.vassalite.vassaux.items()
                    if lien.revolte is not None and lecture.tick - lien.revolte < delai}
    if monde.intrigues is not None:
        occupes |= {d.victime for d in monde.intrigues.decouvertes if d.reponse is None}
    if monde.cour is not None:
        occupes |= {*monde.cour.evenements}
    return occupes


def ouvrir(lecture) -> None:
    """Au milieu du mois : une requête pour chaque pays dont c'est le tour et qui n'a rien d'autre à trancher ; celles qui n'ont
    plus d'objet se ferment sans suite."""
    monde, etat, tick = lecture.monde, requetes_de(lecture.monde), lecture.tick
    if etat is None:
        return
    regles = charger_regles().regles
    ouvertes = {m: r for m, r in etat.ouvertes.items() if tient(lecture, m, r)}
    vues, occupes = dict(etat.vues), deja_occupes(lecture)
    for maison in lecture.pays:
        siennes = vues.get(maison, {})
        if maison in ouvertes or maison in occupes or _attend_son_tour(maison, siennes, tick, regles):
            continue
        neuve = _la_prochaine(lecture, maison, siennes)
        if neuve is not None:
            ouvertes[maison], vues[maison] = neuve, {**siennes, neuve.identifiant: tick}
    etat.ouvertes, etat.vues = ouvertes, vues


def tient(lecture, maison, requete) -> bool:
    """Vrai tant que ceux qu'elle nomme sont encore là : ses vassaux, son voisin, son bourg, et le pays lui-même."""
    if maison not in lecture.pays:
        return False
    vassaux = lecture.vassaux(maison)
    if any(v is not None and v not in vassaux for v in (requete.vassal, requete.autre)):
        return False
    if requete.voisin is not None and (requete.voisin not in lecture.pays or lecture.lies(maison, requete.voisin)):
        return False
    return requete.cell_id is None or lecture.tete(lecture.monde.cells[requete.cell_id].lieux[requete.rang].maitre) == maison


# --- Répondre -----------------------------------------------------------------------------------

def _bourses_des_villes(lecture, maison) -> dict:
    """cell_id → les pièces de la bourse de ce bourg."""
    from sim.monnaie import monnaie_de
    etat = monnaie_de(lecture.monde)
    return {} if etat is None else {cid: next(iter(etat.bourses[cid])) for cid in lecture.bourgs(maison)}


def _meneurs(lecture, maison) -> list:
    """Les deux vassaux les plus fâchés."""
    return sorted(lecture.vassaux(maison), key=lambda v: (lecture.humeur(v), v))[:_DEUX_MENEURS]


def florins_de(lecture, maison, requete, choix) -> float:
    """Ce que cette réponse coûte au trésor, négatif, ou lui rapporte : jamais plus qu'une part de ce qu'a celui qui paie."""
    from sim import monnaie
    regles, voulus = charger_regles().regles, round(choix.florins * requete.mois)
    if choix.florins <= 0:
        return voulus
    if choix.avec == VASSAL:
        a_lui = monnaie.tresor_de(lecture.monde, requete.vassal)
    elif choix.avec == VILLES:
        a_lui = math.fsum(_bourses_des_villes(lecture, maison).values())
    else:
        a_lui = lecture.monde.monnaie.bourses[requete.cell_id][requete.rang]
    return min(voulus, math.floor(a_lui * regles["part_d_une_bourse"]))


def points_demandes(choix) -> dict:
    """réserve → les points que prend cette réponse."""
    return {reserve: -points for reserve, points in choix.points.items() if points < 0}


@dataclass(frozen=True)
class RepondreAUneRequete:
    """La réponse déposée. `florins` : ce que le trésor paiera ; `couts` : les points qu'elle prendra."""

    maison: str
    choix: str
    florins: float
    couts: tuple

    def points(self) -> dict:
        return dict(self.couts)

    def appliquer(self, monde):
        repondre(monde, self.maison, self.choix)


def refus_du_choix(lecture, maison, requete, choix, pieces, points) -> str | None:
    """Pourquoi ce prince ne peut pas répondre ainsi, ou None. `pieces()` : les florins libres de son trésor ; `points()` :
    réserve → ses points libres."""
    from sim import jauges, monnaie, vassalite
    if not tient(lecture, maison, requete):
        return "l'affaire n'a plus d'objet"
    if choix.privilege is not None:
        refus = vassalite.verifier_un_privilege(lecture, maison, requete.vassal, choix.privilege, True)
        if refus is not None:
            return refus
    if choix.avec == MENEURS and not lecture.vassaux(maison):
        return "vous n'avez pas de vassal"
    florins = florins_de(lecture, maison, requete, choix)
    if choix.florins > 0 and florins < charger_regles().regles["florins_au_moins"]:
        return "ils n'ont pas de quoi payer"
    if florins < 0 and pieces() < -florins:
        return monnaie.refus_faute_de_pieces(-florins, pieces())
    demandes = points_demandes(choix)
    libres = points() if demandes else {}
    return next((jauges.refus_faute_de_points(lecture._regles_des_jauges, reserve, voulus, libres[reserve])
                 for reserve, voulus in demandes.items() if libres[reserve] < voulus), None)


def verifier(monde, intention, lecture=None) -> tuple:
    """`(refus, geste)` d'une réponse, ses champs déjà lus : le dépôt, l'écran et l'IA la jugent à l'identique."""
    from sim import intentions
    from sim.diplomatie import Lecture
    maison, voulu = intention["maison"], intention["choix"]
    requete = requete_de(monde, maison) if isinstance(maison, str) else None
    if requete is None:
        return "nulle requête n'attend votre réponse", None
    sorte = charger_regles().requetes[requete.identifiant]
    if not isinstance(voulu, str) or voulu not in sorte.choix:
        return f"réponse inconnue : {', '.join(sorte.choix)} attendu, reçu {voulu!r}", None
    if any(isinstance(i, RepondreAUneRequete) and i.maison == maison for i in monde.intentions_en_attente):
        return "votre parole est déjà partie", None
    lecture, choix = Lecture(monde) if lecture is None else lecture, sorte.choix[voulu]
    refus = refus_du_choix(lecture, maison, requete, choix, lambda: intentions.pieces_libres(monde, maison),
                           lambda: intentions.points_libres(monde, maison))
    if refus is not None:
        return refus, None
    return None, RepondreAUneRequete(maison, voulu, max(0, -florins_de(lecture, maison, requete, choix)),
                                     tuple(sorted(points_demandes(choix).items())))


def deposer(monde, intention) -> tuple:
    """`(refus, geste)` : la réponse jugée, puis mise en attente si elle n'est pas refusée."""
    refus, geste = verifier(monde, intention)
    if refus is None:
        monde.intentions_en_attente.append(geste)
    return refus, geste


# --- Ce qu'une réponse change ---------------------------------------------------------------------

def _regler_les_florins(lecture, maison, requete, choix) -> None:
    """Les pièces passent d'un trésor à une bourse ou à un trésor, ou l'inverse ; il ne s'en crée pas."""
    from sim import monnaie
    monde, florins = lecture.monde, florins_de(lecture, maison, requete, choix)
    etat = monnaie.monnaie_de(monde)
    if etat is None or florins == 0:
        return
    if florins < 0 and choix.avec == LIEU:
        monnaie.payer(monde, maison, -florins, monnaie.REQUETES, requete.cell_id, requete.rang)
    elif florins < 0:
        vers = [requete.vassal] if choix.avec == VASSAL else _meneurs(lecture, maison)
        libres = min(-florins, max(0.0, monnaie.tresor_de(monde, maison)))
        for beneficiaire in vers:
            monnaie.offrir(monde, maison, beneficiaire, libres / len(vers), monnaie.REQUETES)
    elif choix.avec == VASSAL:
        monnaie.offrir(monde, requete.vassal, maison, florins, monnaie.REQUETES)
    else:
        bourses = _bourses_des_villes(lecture, maison) if choix.avec == VILLES else {requete.cell_id: 1.0}
        rang, total = 0 if choix.avec == VILLES else requete.rang, math.fsum(bourses.values())
        for cid, poids in bourses.items():
            etat.bourses[cid][rang] -= florins * poids / total
        monnaie.encaisser(etat, maison, monnaie.REQUETES, florins)


def _poser_les_taux(monde, maison, requete, choix) -> None:
    """Les taux de cette réponse ; ceux que la même requête avait laissés aux mêmes endroits s'en vont."""
    source, tick = f"{SOURCE}:{requete.identifiant}:{maison}", monde.ticks_ecoules
    fin = tick + _ticks(math.floor(choix.annees * _constantes.CALENDAR_DAYS_PER_YEAR))
    cibles = {LIEU: (LIEU, requete.cell_id, requete.rang), "cellule": ("cellule", requete.cell_id)}
    neuves = [_modificateurs.Pose(f"{SOURCE}-{requete.identifiant}", choix.trace, grandeur, valeur, source,
                                  cibles.get(portee, (portee, maison)), tick, fin)
              for portee, taux in choix.modificateurs.items() for grandeur, valeur in taux.items()]
    ou = {p.cible for p in neuves}
    if neuves:
        monde.modificateurs = sorted((*(p for p in monde.modificateurs if p.source != source or p.cible not in ou), *neuves),
                                     key=_modificateurs._ordre)


def repondre(monde, maison, voulu) -> None:
    """Joue cette réponse et ferme la requête. Une affaire qui n'a plus d'objet se ferme sans rien changer."""
    from sim import diplomatie, jauges, vassalite
    etat, requete = requetes_de(monde), requete_de(monde, maison)
    if requete is None:
        return
    lecture, sorte = diplomatie.Lecture(monde), charger_regles().requetes[requete.identifiant]
    etat.ouvertes = {m: r for m, r in etat.ouvertes.items() if m != maison}
    if not tient(lecture, maison, requete):
        return
    choix, regles = sorte.choix[voulu], jauges.charger_regles()
    _regler_les_florins(lecture, maison, requete, choix)
    if choix.points:
        jauges.recevoir_des_points(monde, maison, choix.points, regles)
    if choix.jauges:
        jauges.deplacer_les_jauges(monde, maison, choix.jauges, regles)
    if _ordres.ordres_de(monde) is not None:
        for ordre, points in choix.ordres.items():
            if ordre in lecture.poids_des_ordres(maison):
                _ordres.retenir(monde, maison, ordre, f"{SOURCE}:{sorte.identifiant}", sorte.nom, points,
                                charger_regles().regles["annees_de_memoire"])
    souvenirs = {FAVEUR: diplomatie.FAVEUR, REFUS: diplomatie.DEMANDE_REFUSEE}
    if choix.gens:
        diplomatie._retenir(monde, [(getattr(requete, acteur), maison, souvenirs[geste]) for acteur, geste in choix.gens.items()])
    if choix.privilege is not None:
        vassalite.accorder_un_privilege(monde, maison, requete.vassal, choix.privilege, True)
    _poser_les_taux(monde, maison, requete, choix)


def jours_pour_repondre(monde, requete) -> int:
    """Les jours qui restent avant que la réponse par défaut ne vaille."""
    return charger_regles().regles["delai_jours"] - (monde.ticks_ecoules - requete.ouverte) * _constantes.TICK_DURATION_DAYS


def avancer(monde) -> None:
    """Chaque jour : une requête restée sans réponse au bout de son délai reçoit celle par défaut."""
    etat = requetes_de(monde)
    if etat is None or not etat.ouvertes:
        return
    for maison in sorted(m for m, r in etat.ouvertes.items() if jours_pour_repondre(monde, r) <= 0):
        repondre(monde, maison, charger_regles().requetes[etat.ouvertes[maison].identifiant].par_defaut)
