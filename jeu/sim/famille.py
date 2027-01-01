"""La famille des maisons : les personnes vivantes du monde, leur installation et leur lecture.

`World.personnages` reste la table des identités de 1400 ; `World.famille` est l'état vivant. Les règles sont dans
`data/famille.toml`, les compléments des sources dans `data/familles-1400.json` (MODELE.md, « La famille »).

Ce que 1400 ne dit pas (une naissance, un prénom, une épouse) se tire des identifiants par `tirage`, jamais de la
graine du monde : le monde de 1400 est le même dans toutes les parties. Une personne ne se mute jamais, elle se
remplace par `ecrire`, qui tient ensemble les personnes et les membres des maisons.

Une personne morte dont la date n'est pas sue porte `mort = MORT_SANS_DATE`.

`sim.personnages` s'importe dans les fonctions : ce module se lit depuis la boucle du tick, qu'il importe à son tour.
"""
import copy
import dataclasses
import datetime
import functools
import hashlib
import json
import math
import pathlib
import re
import zlib
from dataclasses import dataclass

import sim.constants as _constantes
from sim.lecture_toml import lire_toml
from sim.model import _NoBadSpatialField

_DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
CHEMIN_REGLES = _DATA / "famille.toml"
CHEMIN_DONNEES = _DATA / "familles-1400.json"

SEXES = ("h", "f")
HOMME, FEMME = SEXES
HISTORIQUE, PLAUSIBLE = "historique", "plausible"
ESTIMEE = "estimee"
VIVANTE = "vivante"
BATARD = "batard"
_LOI_PAR_DEFAUT = "males"
INSTITUTION = "institution"
MORT_SANS_DATE = -1  # mort avant 1400, à une date que les données ne disent pas
GRAINE_DE_1400 = 1400  # la graine des tirages du monde de départ : la même dans toutes les parties

_OCTETS_DU_TIRAGE = 8
_BITS_ECARTES = 11  # un flottant porte 53 bits : au-delà, le tirage arrondirait jusqu'à 1
_ECHELLE = 1 << (_OCTETS_DU_TIRAGE * 8 - _BITS_ECARTES)
_ANNEE_COMMUNE = 1401  # une année de 365 jours, pour ranger un jour du calendrier
_MILIEU_DU_MOIS = 15
_MOITIE = 2
_ANNEE_CITEE = re.compile(r"\b1[0-9]{3}\b")

# Ce qui nomme un enfant d'une maison sans nom de famille, par culture.
_SURNOMS_TURCS = {HOMME: "Çelebi", FEMME: "Hatun"}
_FILIATIONS = {HOMME: "ibn", FEMME: "bint"}
_CULTURES_TURQUES = ("turque",)
_CULTURES_A_FILIATION = ("arabe", "berbère", "tatare")
_PREMIERS_MOTS_LIES = ("Abu", "Abd")  # « Abu Muhammad », « Abd al-Rahman » : le prénom tient en deux mots

_TITRES = ("fils", "petit_enfant", "frere", "neveu", "parent")
_LOIS_ATTENDUES = ("males", "ainesse", "partage", "aptitude", "election")
_TITRES_DU_REGNE = ("fondateur", "lointain", "elu")
_CHAMPS_DES_REGLES = ("ages", "familles_plausibles", "naissances_estimees", "mariage", "competences", "traits",
                      "conseil", "lois", "charges", "titres", "titres_du_regne", "vie", "maux", "naissances", "education",
                      "inconnus", "poids_du_mariage", "regles_du_conseil", "succession", "a_l_armee", "causes")
# Ce que pèse une demande en mariage : chaque poids qui fait une ligne a son nom, les bornes non.
_RAISONS_D_UN_MARIAGE = ("engagement", "opinion", "rang", "epoux_chef", "epoux_heritier", "age", "dot_recue", "dot_donnee",
                         "sans_dot")
_BORNES_D_UN_MARIAGE = ("ecart_libre", "dot_au_plus")
# La table `succession` : ses nombres, ses sous-tables, et les titres auxquels le Droit se lit.
_NOMBRES_D_UNE_SUCCESSION = ("part_du_droit_ancien", "mineur", "femme", "droit_par_mois", "freres_au_plus",
                             "part_d_une_terre", "parts_des_femmes_au_plus")
_TABLES_D_UNE_SUCCESSION = ("droit", "contestation", "pretendant", "changer_la_loi")
_TITRES_DU_DROIT = ("fils", "petit_enfant", "frere", "neveu", "parent", "lointain", "elu")
_CONTESTATION = ("base", "par_point", "mineur", "aptitude", "ambitieux", "loyal", "conseiller", "apanage", "au_plus",
                 "opinion_au_moins", "opinion_au_plus")
_PRETENDANT = ("mois_de_recettes", "florins_au_moins", "annees", "ia_terres", "ia_tresor")
_CHANGER_LA_LOI = ("plume", "droit", "annees_de_regne", "ia_droit")
# La table `a_l_armee` : ce qu'on risque selon l'issue, les traits qui le changent et les seuils de l'IA.
_RISQUES_A_L_ARMEE = ("meurt_vainqueur", "meurt_vaincu", "blesse_vainqueur", "blesse_vaincu", "par_part_des_pertes")
_TRAITS_A_L_ARMEE = ("vaillant", "craintif")
_CHAMPS_A_L_ARMEE = ("presence", *_RISQUES_A_L_ARMEE, "assaut", *_TRAITS_A_L_ARMEE, "mal_de_la_blessure", "ia_guerre",
                     "ia_age")
CAUSE_BATAILLE, CAUSE_POISON = "bataille", "poison"  # les causes de mort qui ne sont pas des maux
_CAUSES = (CAUSE_BATAILLE, CAUSE_POISON)
ARRETER = "arreter"  # ce que fait d'un écarté qui l'a mis au cachot (`sim.complot`)
_EFFETS_DES_TRAITS = ("mortalite", "fecondite")  # les facteurs qu'un trait peut porter
_CHAMPS_D_UN_MAL = {"nom", "dit", "poids", "ages", "guerison", "mort", "affaiblit"}
_CHAMPS_DES_DONNEES = {"date", "fidelite", "maisons", "femmes", "batards", "sans_famille", "liens", "unions",
                       "complements", "prenoms", "institutions"}
_CHAMPS_D_UN_COMPLEMENT = {"id", "maison", "nom", "sexe", "naissance", "pere", "mere", "mort", "source"}


class FamilleInvalide(ValueError):
    """Une règle ou une donnée de la famille que le monde refuse, avec le champ en cause."""


@dataclass(frozen=True)
class Personne(_NoBadSpatialField):
    id: str
    prenom: str
    nom: str
    maison: str  # la maison où elle vit
    nee: str | None  # la maison de son sang ; None si inconnue
    sexe: str
    naissance: int  # tick, négatif avant 1400
    precision: str
    pere: str | None
    mere: str | None
    conjoints: tuple
    origine: str
    traits: tuple
    talents: tuple  # dans l'ordre de `jauges.toml`, competences.domaines
    tuteur: str | None = None
    mal: str | None = None
    mal_depuis: int | None = None
    terme: int | None = None  # tick de l'accouchement attendu
    pere_attendu: str | None = None  # le père de l'enfant attendu, même mort depuis
    mort: int | None = None
    cause: str | None = None

    def __deepcopy__(self, memo):
        return self  # immuable jusqu'au fond : une copie du monde la partage

    def en_document(self) -> dict:
        return {nom: list(valeur) if isinstance(valeur, tuple) else valeur
                for nom, valeur in ((champ, getattr(self, champ)) for champ in _CHAMPS_D_UNE_PERSONNE)}


_CHAMPS_D_UNE_PERSONNE = tuple(champ.name for champ in dataclasses.fields(Personne))


@dataclass(frozen=True)
class DemandeDeMariage(_NoBadSpatialField):
    """La maison `de` demande à la maison `a` de marier `personne`, qui vit chez la première, à `parti`, qui vit chez la
    seconde. `dot` : None, ou un seul de `florins`, `grain_kg`, `cell`. `reponse` : `{tick, total, raisons}`, ce que la
    demande pesait quand on y a répondu."""

    identifiant: int
    de: str
    a: str
    personne: str
    parti: str
    dot: dict | None
    tick: int
    etat: str = "en_attente"
    reponse: dict | None = None

    def en_document(self) -> dict:
        return {"identifiant": self.identifiant, "de": self.de, "a": self.a, "personne": self.personne,
                "parti": self.parti, "dot": None if self.dot is None else dict(self.dot), "tick": self.tick,
                "etat": self.etat, "reponse": None if self.reponse is None else dict(self.reponse)}


@dataclass
class Famille:
    personnes: dict  # id → Personne
    membres: dict  # maison → ids triés des vivants qui y vivent
    suivies: tuple  # les maisons dont la famille entière vit
    conseils: dict  # maison → {place: {"personne": id, "depuis": tick}} (`sim.conseil`)
    chronique: list
    jour: int | None = None  # le dernier tick dont la vie est jouée
    regnes: dict = dataclasses.field(default_factory=dict)  # maison → {depuis, titre, avant} du chef qui a succédé
    nes: int = 0  # les personnes venues au monde depuis 1400, pour leur identifiant
    demandes: list = dataclasses.field(default_factory=list)  # les demandes en mariage (`sim.mariage`)
    demandes_deposees: int = 0  # leur nombre depuis 1400, pour leur identifiant
    # Les petites maisons qu'un cadet a reçues : maison → {tronc, cell_id, rangs, autres, nom, culture, terre, depuis}.
    apanages: dict = dataclasses.field(default_factory=dict)
    entrees: dict = dataclasses.field(default_factory=dict)  # maison du joueur que les sources taisent → {nom, culture}
    lois: dict = dataclasses.field(default_factory=dict)  # maison → {loi, chef, depuis} d'une loi changée
    contestations: dict = dataclasses.field(default_factory=dict)  # maison → {pretendant, depuis[, appui]}
    droits: list = dataclasses.field(default_factory=list)  # les revendications nées des siens (`sim.heritage`)
    exiles: tuple = ()  # les identifiants, triés, de qui est parti en exil chez un autre et des enfants qu'il y a
    meneurs: dict = dataclasses.field(default_factory=dict)  # identifiant d'armée → le chef qui la mène

    def en_document(self) -> dict:
        document = {"personnes": {i: self.personnes[i].en_document() for i in sorted(self.personnes)},
                "membres": {m: list(ids) for m, ids in sorted(self.membres.items())},
                "suivies": list(self.suivies),
                "conseils": {m: {place: dict(tenue) for place, tenue in sorted(places.items())}
                             for m, places in sorted(self.conseils.items())},
                "chronique": [dict(ligne) for ligne in self.chronique],
                "jour": self.jour,
                "regnes": {m: dict(regne) for m, regne in sorted(self.regnes.items())},
                "nes": self.nes,
                "demandes": [demande.en_document() for demande in self.demandes],
                "demandes_deposees": self.demandes_deposees}
        # Ce que rien n'a encore fait naître ne s'écrit pas.
        for champ in ("apanages", "entrees", "lois", "contestations"):
            table = getattr(self, champ)
            if table:
                document[champ] = {m: copy.deepcopy(ligne) for m, ligne in sorted(table.items())}
        if self.droits:
            document["droits"] = [dict(droit) for droit in self.droits]
        if self.exiles:
            document["exiles"] = list(self.exiles)
        if self.meneurs:
            document["meneurs"] = [{"armee": armee, "personne": chef} for armee, chef in sorted(self.meneurs.items())]
        return document


def ecrire(famille, personne):
    """Pose ou remplace une personne, et la range dans les membres de sa maison tant qu'elle vit."""
    avant = famille.personnes.get(personne.id)
    if avant is not None and avant.mort is None:
        restants = tuple(i for i in famille.membres.get(avant.maison, ()) if i != avant.id)
        if restants:
            famille.membres[avant.maison] = restants
        else:
            famille.membres.pop(avant.maison, None)
    famille.personnes[personne.id] = personne
    if personne.mort is None:
        famille.membres[personne.maison] = tuple(sorted((*famille.membres.get(personne.maison, ()), personne.id)))


def quitter_l_armee(famille, personne=None, armee=None):
    """La personne ne mène plus rien, l'armée n'est plus menée."""
    for identifiant, meneur in list(famille.meneurs.items()):
        if identifiant == armee or meneur == personne:
            del famille.meneurs[identifiant]


# ---------- Les règles et les données ----------

def _exiger(condition, champ):
    if not condition:
        raise FamilleInvalide(f"famille : champ invalide : {champ}")


def _entier(valeur) -> bool:
    return isinstance(valeur, int) and not isinstance(valeur, bool) and valeur >= 0


def _part(valeur) -> bool:
    return isinstance(valeur, (int, float)) and not isinstance(valeur, bool) and 0 <= valeur <= 1


def _texte(valeur) -> bool:
    return isinstance(valeur, str) and bool(valeur.strip())


def _accords(valeur) -> bool:
    return isinstance(valeur, dict) and set(valeur) == set(SEXES) and all(_texte(v) for v in valeur.values())


def _bornes(valeur) -> bool:
    return isinstance(valeur, list) and len(valeur) == len(SEXES) and all(map(_entier, valeur)) and 0 < valeur[0] <= valeur[-1]


def _croissants(valeur) -> bool:
    return (isinstance(valeur, list) and bool(valeur) and all(map(_entier, valeur))
            and all(un < autre for un, autre in zip(valeur, valeur[1:])))


def _parts_par_age(table, champ, nom):
    """Une table d'âges : des bornes croissantes, et une part par tranche."""
    _exiger(_croissants(table.get("jusqu_a")), f"{nom}.jusqu_a")
    parts = table.get(champ)
    _exiger(isinstance(parts, list) and len(parts) == len(table["jusqu_a"]) and all(map(_part, parts)), f"{nom}.{champ}")


def _nombre(valeur) -> bool:
    return isinstance(valeur, (int, float)) and not isinstance(valeur, bool) and math.isfinite(valeur)


def _lire_le_mariage(document):
    """Les demandes, les petits partis, la dot de coutume, les bornes de l'IA et ce que pèse une demande."""
    mariage, ages = document["mariage"], document["ages"]
    for champ in ("jours_pour_repondre", "jours_entre_demandes", "demandes_gardees_jours", "petits_partis",
                  "heritiers_a_marier", "age_du_petit_parti", "chef_se_marie_avant", "ia_fille_des",
                  "partis_peses_au_plus"):
        _exiger(_entier(mariage.get(champ)) and mariage[champ] > 0, f"mariage.{champ}")
    # Une demande close reste tant qu'elle retient l'IA d'en faire une autre.
    for champ in ("jours_pour_repondre", "jours_entre_demandes"):
        _exiger(mariage[champ] <= mariage["demandes_gardees_jours"], "mariage.demandes_gardees_jours")
    _exiger(_nombre(mariage.get("dot_annees")) and mariage["dot_annees"] >= 0, "mariage.dot_annees")
    _exiger(_part(mariage.get("dot_part_du_tresor")), "mariage.dot_part_du_tresor")
    bornes = mariage.get("ages_d_un_petit_parti")
    _exiger(_bornes(bornes) and bornes[0] < bornes[-1] and bornes[0] >= ages["mariage_garcon"],
            "mariage.ages_d_un_petit_parti")
    poids = document["poids_du_mariage"]
    champs = {*_RAISONS_D_UN_MARIAGE, *_BORNES_D_UN_MARIAGE, "noms"}
    _exiger(set(poids) == champs, f"poids_du_mariage.{min(set(poids) ^ champs, default='')}")
    for champ in _RAISONS_D_UN_MARIAGE:
        _exiger(_nombre(poids[champ]), f"poids_du_mariage.{champ}")
    for champ in _BORNES_D_UN_MARIAGE:
        _exiger(_nombre(poids[champ]) and poids[champ] >= 0, f"poids_du_mariage.{champ}")
    noms = poids["noms"]
    _exiger(set(noms) == set(_RAISONS_D_UN_MARIAGE), "poids_du_mariage.noms")
    for champ in _RAISONS_D_UN_MARIAGE:
        _exiger(_texte(noms[champ]), f"poids_du_mariage.noms.{champ}")


def _lire_la_vie(document):
    """Les maux, la mortalité, les naissances, l'éducation et les inconnus qui prennent une maison."""
    vie, maux, majorite = document["vie"], document["maux"], document["ages"]["majorite"]
    _parts_par_age(vie, "meurent_par_an", "vie")
    for champ in ("peste_par_mois", "part_des_couches"):
        _exiger(_part(vie.get(champ)), f"vie.{champ}")
    _exiger(_entier(vie.get("chronique_au_plus")) and vie["chronique_au_plus"] > 0, "vie.chronique_au_plus")
    for champ in ("mal_des_couches", "mal_de_la_peste"):
        _exiger(vie.get(champ) in maux, f"vie.{champ}")
    for nom, mal in maux.items():
        _exiger(set(mal) == _CHAMPS_D_UN_MAL, f"maux.{nom} : ses clés")
        _exiger(_texte(mal["nom"]) and _texte(mal["dit"]), f"maux.{nom}.nom")
        _exiger(_entier(mal["poids"]), f"maux.{nom}.poids")
        ages = mal["ages"]
        _exiger(isinstance(ages, list) and len(ages) == len(SEXES) and all(map(_entier, ages)) and ages[0] <= ages[-1],
                f"maux.{nom}.ages")
        for champ in ("guerison", "mort", "affaiblit"):
            _exiger(_part(mal[champ]), f"maux.{nom}.{champ}")
        _exiger(mal["guerison"] + mal["mort"] <= 1, f"maux.{nom}.mort")
    # À chaque âge, un mal qui vient de lui-même et peut tuer : sans lui, la table de mortalité ne se tiendrait pas.
    for age in range(vie["jusqu_a"][-1]):
        _exiger(any(m["poids"] and m["mort"] and m["ages"][0] <= age <= m["ages"][-1] for m in maux.values()),
                f"maux.ages : aucun mal mortel à {age} ans")
    naissances = document["naissances"]
    _parts_par_age(naissances, "par_mois", "naissances")
    for champ in ("des", "age_du_pere", "jours"):
        _exiger(_entier(naissances.get(champ)) and naissances[champ] > 0, f"naissances.{champ}")
    for champ in ("mort_nes", "trait_par_parent", "part_des_parents", "part_des_prenoms_repris"):
        _exiger(_part(naissances.get(champ)), f"naissances.{champ}")
    education = document["education"]
    _exiger(_entier(education.get("des")) and 0 < education["des"] < majorite, "education.des")
    _exiger(_part(education.get("par_mois")), "education.par_mois")
    for champ in ("eleves_au_plus", "tuteurs_proposes"):
        _exiger(_entier(education.get(champ)) and education[champ] > 0, f"education.{champ}")
    for champ in ("age_du_cousin", "age_de_l_elu", "age_du_fils_d_un_petit_seigneur"):
        _exiger(_bornes(document["inconnus"].get(champ)), f"inconnus.{champ}")


def _lire_le_conseil(document):
    """La part du conseiller, la garde d'une charge, les candidats proposés et les seuils de l'IA."""
    conseil = document["regles_du_conseil"]
    _exiger(_part(conseil.get("part")), "regles_du_conseil.part")
    for champ in ("jours_avant_de_reprendre", "candidats_au_plus", "ia_au_moins", "ia_ecart_pour_remplacer"):
        _exiger(_entier(conseil.get(champ)) and conseil[champ] > 0, f"regles_du_conseil.{champ}")


def _lire_la_succession(document):
    """Le Droit de l'héritier, le partage, la contestation, le prétendant et la loi qu'on change."""
    succession, traits = document["succession"], document["traits"]
    champs = {*_NOMBRES_D_UNE_SUCCESSION, *_TABLES_D_UNE_SUCCESSION}
    _exiger(set(succession) == champs, f"succession.{min(set(succession) ^ champs, default='')}")
    for champ in ("part_du_droit_ancien", "part_d_une_terre"):
        _exiger(_part(succession[champ]), f"succession.{champ}")
    for champ in ("mineur", "femme"):
        _exiger(_nombre(succession[champ]), f"succession.{champ}")
    _exiger(_nombre(succession["droit_par_mois"]) and succession["droit_par_mois"] >= 0, "succession.droit_par_mois")
    for champ in ("freres_au_plus", "parts_des_femmes_au_plus"):
        _exiger(_entier(succession[champ]), f"succession.{champ}")
    for table, attendus in (("droit", _TITRES_DU_DROIT), ("contestation", _CONTESTATION), ("pretendant", _PRETENDANT),
                            ("changer_la_loi", _CHANGER_LA_LOI)):
        lue = succession[table]
        _exiger(isinstance(lue, dict) and set(lue) == set(attendus),
                f"succession.{table}.{min(set(lue) ^ set(attendus), default='')}")
        for champ in attendus:
            _exiger(_nombre(lue[champ]), f"succession.{table}.{champ}")
    for champ in _TITRES_DU_DROIT:
        _exiger(succession["droit"][champ] >= 0, f"succession.droit.{champ}")
    contestation = succession["contestation"]
    for champ in _CONTESTATION:
        _exiger(contestation[champ] >= 0, f"succession.contestation.{champ}")
    for champ in ("base", "au_plus"):
        _exiger(_part(contestation[champ]), f"succession.contestation.{champ}")
    _exiger(contestation["opinion_au_moins"] <= contestation["opinion_au_plus"], "succession.contestation.opinion_au_plus")
    for trait in ("ambitieux", "loyal"):
        _exiger(trait in traits, f"succession.contestation.{trait}")
    pretendant = succession["pretendant"]
    for champ in ("mois_de_recettes", "ia_tresor"):
        _exiger(pretendant[champ] >= 0, f"succession.pretendant.{champ}")
    for champ in ("florins_au_moins", "annees", "ia_terres"):
        _exiger(_entier(pretendant[champ]) and pretendant[champ] > 0, f"succession.pretendant.{champ}")
    loi = succession["changer_la_loi"]
    _exiger(loi["plume"] > 0, "succession.changer_la_loi.plume")
    _exiger(loi["droit"] <= 0, "succession.changer_la_loi.droit")
    _exiger(_entier(loi["annees_de_regne"]), "succession.changer_la_loi.annees_de_regne")


def _lire_a_l_armee(document):
    """Le chef à la tête de son armée, et les causes de mort qui ne sont pas des maux."""
    armee = document["a_l_armee"]
    _exiger(set(armee) == set(_CHAMPS_A_L_ARMEE), f"a_l_armee.{min(set(armee) ^ set(_CHAMPS_A_L_ARMEE), default='')}")
    for champ in _RISQUES_A_L_ARMEE:
        _exiger(_part(armee[champ]), f"a_l_armee.{champ}")
    for champ in ("presence", "assaut", *_TRAITS_A_L_ARMEE):
        _exiger(_nombre(armee[champ]) and armee[champ] >= 0, f"a_l_armee.{champ}")
    for champ in _TRAITS_A_L_ARMEE:
        _exiger(champ in document["traits"], f"a_l_armee.{champ}")
    _exiger(armee["mal_de_la_blessure"] in document["maux"], "a_l_armee.mal_de_la_blessure")
    for champ in ("ia_guerre", "ia_age"):
        _exiger(_entier(armee[champ]) and armee[champ] > 0, f"a_l_armee.{champ}")
    causes = document["causes"]
    _exiger(set(causes) == set(_CAUSES), f"causes.{min(set(causes) ^ set(_CAUSES), default='')}")
    for cause, noms in causes.items():
        _exiger(_accords(noms) and cause not in document["maux"], f"causes.{cause}")


def lire_regles(document) -> dict:
    """Valide les règles déjà lues et les rend telles quelles."""
    _exiger(set(document) == set(_CHAMPS_DES_REGLES), "famille.toml : ses tables")
    for table, champs in (("ages", ("majorite", "mariage_fille", "mariage_garcon", "derniere_naissance")),
                          ("familles_plausibles", ("age_du_chef_marie", "ecart_d_age_des_epoux", "age_du_premier_enfant",
                                                   "annees_entre_enfants", "enfants_au_plus", "annees_entre_freres")),
                          ("mariage", ("partis_au_plus", "epouses_au_plus", "generations_de_parente"))):
        for champ in champs:
            _exiger(_entier(document[table].get(champ)) and document[table][champ] > 0, f"{table}.{champ}")
    for champ in ("part_des_chefs_maries", "part_des_enfants_vivants", "part_des_chefs_avec_un_frere"):
        _exiger(_part(document["familles_plausibles"].get(champ)), f"familles_plausibles.{champ}")
    for champ in ("chef_age", "ecart_parent_enfant"):
        bornes = document["naissances_estimees"].get(champ)
        _exiger(isinstance(bornes, list) and len(bornes) == len(SEXES) and all(map(_entier, bornes))
                and bornes[0] < bornes[-1], f"naissances_estimees.{champ}")
    _exiger(_texte(document["mariage"].get("foi_a_plusieurs_epouses")), "mariage.foi_a_plusieurs_epouses")
    competences = document["competences"]
    for champ in ("trait_a_partir_de", "defaut_jusqu_a"):
        _exiger(_entier(competences.get(champ)), f"competences.{champ}")
    _exiger(all(map(_texte, competences.get("noms", {}).values())), "competences.noms")
    traits = document["traits"]
    _exiger(BATARD in traits, f"traits.{BATARD}")
    for nom, trait in traits.items():
        _exiger(_accords(trait.get("noms")) and _texte(trait.get("dit")), f"traits.{nom}")
        _exiger(isinstance(trait.get("qualite"), bool) and trait["qualite"] == (trait.get("sens", 1 if trait["qualite"] else -1) > 0), f"traits.{nom}.qualite")
        _exiger(("domaine" in trait) == ("sens" in trait), f"traits.{nom}.sens")
        _exiger("domaine" not in trait or (trait["domaine"] in competences["noms"] and trait["sens"] in (1, -1)),
                f"traits.{nom}.domaine")
        _exiger("part" not in trait or _part(trait["part"]), f"traits.{nom}.part")
        _exiger("contraire" not in trait or trait["contraire"] in traits, f"traits.{nom}.contraire")
        for effet in _EFFETS_DES_TRAITS:
            valeur = trait.get(effet, 1)
            _exiger(isinstance(valeur, (int, float)) and not isinstance(valeur, bool) and valeur > 0, f"traits.{nom}.{effet}")
    for place, fiche in document["conseil"].items():
        _exiger(all(_texte(fiche.get(k)) for k in ("nom", "dit", "reserve")), f"conseil.{place}")
    _exiger(set(document["lois"]) == set(_LOIS_ATTENDUES), "lois")
    for nom, loi in document["lois"].items():
        _exiger(_texte(loi.get("nom")) and _texte(loi.get("dit")) and isinstance(loi.get("filles"), bool)
                and isinstance(loi.get("partage"), bool), f"lois.{nom}")
    _exiger(all(_accords(document["charges"].get(k)) for k in ("chef", "regent")), "charges")
    _exiger(set(document["titres"]) == set(_TITRES) and all(map(_accords, document["titres"].values())), "titres")
    regne = document["titres_du_regne"]
    _exiger(set(regne) == set(_TITRES_DU_REGNE) and all(map(_accords, regne.values())), "titres_du_regne")
    _lire_la_vie(document)
    _lire_le_mariage(document)
    _lire_le_conseil(document)
    _lire_la_succession(document)
    _lire_a_l_armee(document)
    return document


def charger_regles(chemin=None) -> dict:
    return lire_regles(lire_toml(chemin if chemin is not None else CHEMIN_REGLES))


@functools.lru_cache(maxsize=None)
def regles_de_la_famille() -> dict:
    """Les règles, lues une fois : le mois des jauges les relit pour chaque maison."""
    return charger_regles()


def charger_donnees(chemin=None) -> dict:
    try:
        return json.loads(pathlib.Path(chemin or CHEMIN_DONNEES).read_text(encoding="utf-8"))
    except (OSError, ValueError) as erreur:
        raise FamilleInvalide(f"famille : fichier absent ou illisible : {erreur}") from erreur


@functools.lru_cache(maxsize=None)
def donnees_de_1400() -> dict:
    """Les compléments des sources, lus une fois : la succession et le service les relisent."""
    return charger_donnees()


def _fiches_de_1400(document, personnages) -> dict:
    """id → ce que les sources disent d'une personne, catalogue et compléments réunis, liens et unions posés."""
    from sim.personnages import FORMATS

    fiches = {}
    for p in personnages:
        fiches[p["id"]] = {"id": p["id"], "maison": p["maison"], "nom": p["nom"], "naissance": p["naissance"],
                           "pere": p.get("pere"), "mere": p.get("mere"), "conjoints": list(p.get("conjoints") or ()),
                           "presence": p.get("presence", VIVANTE), "mort": None, "sexe": None,
                           "origine": p["origine"]}
    for c in document["complements"]:
        _exiger(isinstance(c, dict) and set(c) == _CHAMPS_D_UN_COMPLEMENT, "complements : ses clés")
        _exiger(c["id"] not in fiches, f"complements : id {c['id']} déjà pris")
        _exiger(c["sexe"] in SEXES and _texte(c["nom"]), f"complements : {c['id']}")
        _exiger(c["mort"] is None or (isinstance(c["mort"], str) and re.fullmatch(FORMATS["jour"][0], c["mort"])),
                f"complements.mort : {c['id']}")
        fiches[c["id"]] = {**{k: c[k] for k in ("id", "maison", "nom", "naissance", "pere", "mere", "mort", "sexe")},
                           "conjoints": [], "presence": VIVANTE, "origine": HISTORIQUE}
    femmes, batards = document["femmes"], document["batards"]
    _exiger(set(femmes) <= set(fiches), "femmes : personne inconnue")
    _exiger(set(batards) <= set(fiches), "batards : personne inconnue")
    for i, fiche in fiches.items():
        fiche["sexe"] = fiche["sexe"] or (FEMME if i in femmes else HOMME)
        fiche["batard"] = i in batards
    for i, lien in document["liens"].items():
        _exiger(i in fiches and set(lien) <= {"pere", "mere"}, f"liens : {i}")
        for role, parent in lien.items():
            _exiger(parent in fiches and fiches[i][role] in (None, parent), f"liens.{role} : {i}")
            fiches[i][role] = parent
    for union in document["unions"]:
        couple = union.get("conjoints")
        _exiger(set(union) == {"conjoints", "source"} and isinstance(couple, list) and len(couple) == len(SEXES)
                and len(set(couple)) == len(couple) and set(couple) <= set(fiches), f"unions.conjoints : {couple}")
        for un, autre in (couple, couple[::-1]):
            _exiger(fiches[un]["mort"] is None and fiches[un]["presence"] == VIVANTE, f"unions.conjoints : {un} mort")
            if autre not in fiches[un]["conjoints"]:
                fiches[un]["conjoints"].append(autre)
    return fiches


def valider_donnees(document, personnages, maisons, regles) -> dict:
    """Valide `familles-1400.json` contre le catalogue et le registre ; rend les fiches réunies des personnes."""
    from sim.personnages import valider_liens_familiaux

    _exiger(isinstance(document, dict) and set(document) == _CHAMPS_DES_DONNEES, "familles-1400.json : ses clés")
    connues = {m.id for m in maisons}
    for culture, prenoms in document["prenoms"].items():
        _exiger(set(prenoms) == set(SEXES) and all(prenoms.values()), f"prenoms.{culture}")
    for i, maison in document["maisons"].items():
        _exiger(i in connues, f"maisons : {i} inconnue")
        _exiger(set(maison) == {"nom", "culture", "loi"}, f"maisons.{i} : ses clés")
        _exiger(maison["loi"] in regles["lois"], f"maisons.{i}.loi")
        _exiger(maison["culture"] in document["prenoms"], f"maisons.{i}.culture")
    _exiger(set(document["sans_famille"]) <= set(document["maisons"]), "sans_famille : maison inconnue")
    institutions = document["institutions"]
    # Chaque institution du registre dit comment son élu se titre et de quelle culture il est.
    _exiger(set(institutions) == {m.id for m in maisons if m.sorte == INSTITUTION}, "institutions : le registre")
    for i, fiche in institutions.items():
        _exiger(set(fiche) == {"titre", "culture"} and _texte(fiche["titre"]), f"institutions.{i}.titre")
        _exiger(fiche["culture"] in document["prenoms"], f"institutions.{i}.culture")
    fiches = _fiches_de_1400(document, personnages)
    for c in document["complements"]:
        _exiger(c["maison"] in connues, f"complements.maison : {c['id']}")
    try:
        valider_liens_familiaux([fiches[i] for i in sorted(fiches)])
    except ValueError as erreur:
        raise FamilleInvalide(f"famille : liens : {erreur}") from erreur
    return fiches


# ---------- Le temps ----------

def tirage(graine, *cles) -> float:
    """Un tirage stable dans [0, 1[ : les mêmes clés rendent le même nombre, partout."""
    octets = ":".join(str(cle) for cle in (graine, *cles)).encode("utf-8")
    entier = int.from_bytes(hashlib.blake2b(octets, digest_size=_OCTETS_DU_TIRAGE).digest(), "big")
    return (entier >> _BITS_ECARTES) / _ECHELLE


def _entre(bas, haut, *cles) -> int:
    """Un entier tiré de `bas` à `haut` compris."""
    return bas + int(tirage(GRAINE_DE_1400, *cles) * (haut - bas + 1))


def _annees(nombre) -> int:
    return nombre * _constantes.CALENDAR_DAYS_PER_YEAR // _constantes.TICK_DURATION_DAYS


def annees_entre(debut, fin) -> int:
    """Les années révolues d'un tick à un autre."""
    return (fin - debut) * _constantes.TICK_DURATION_DAYS // _constantes.CALENDAR_DAYS_PER_YEAR


def _tick_du_jour(annee, rang) -> int:
    jours = (annee - _constantes.ANNEE_INITIALE) * _constantes.CALENDAR_DAYS_PER_YEAR + rang
    return jours // _constantes.TICK_DURATION_DAYS


def tick_de_naissance(naissance) -> int:
    """Le tick d'une date du catalogue ; une année ou un mois prennent leur milieu, « vers » et « intervalle » la
    moyenne des années que leur texte cite."""
    valeur, precision = naissance["valeur"], naissance["precision"]
    milieu = _constantes.CALENDAR_DAYS_PER_YEAR // _MOITIE
    if precision in ("jour", "mois"):
        annee, mois, *jour = (int(morceau) for morceau in valeur.split("-"))
        date = datetime.date(_ANNEE_COMMUNE, mois, 1)
        jour = jour[0] if jour else _MILIEU_DU_MOIS
        rang = date.timetuple().tm_yday - 1 + jour - 1
        return _tick_du_jour(annee, rang)
    if precision == "annee":
        return _tick_du_jour(int(valeur), milieu)
    annees = [int(a) for a in _ANNEE_CITEE.findall(valeur)]
    _exiger(annees, f"naissance : aucune année dans {valeur!r}")
    jours = (sum(annees) / len(annees) - _constantes.ANNEE_INITIALE) * _constantes.CALENDAR_DAYS_PER_YEAR + milieu
    return round(jours / _constantes.TICK_DURATION_DAYS)


def date_de(tick) -> dict:
    """La date d'un tick, d'avant 1400 compris (`constants.date_de_tick` refuse les ticks négatifs)."""
    annees, rang = divmod(tick * _constantes.TICK_DURATION_DAYS, _constantes.CALENDAR_DAYS_PER_YEAR)
    return {"annee": _constantes.ANNEE_INITIALE + annees, "jour_de_l_annee": rang + 1}


def date_iso(tick) -> str:
    """La date d'un tick au format du catalogue."""
    date = date_de(tick)
    jour = datetime.date(_ANNEE_COMMUNE, 1, 1) + datetime.timedelta(days=date["jour_de_l_annee"] - 1)
    return f"{date['annee']:04d}-{jour.month:02d}-{jour.day:02d}"


# ---------- L'installation ----------

def _prenom_de(nom) -> str:
    mots = nom.split()
    pris = mots[:len(SEXES)] if mots[0] in _PREMIERS_MOTS_LIES else mots[:1]
    return " ".join(pris).rstrip(",")


def _estimer_les_naissances(fiches, enfants, chefs, regles):
    """Pose `tick` sur chaque fiche : sa date, ou une estimation qui respecte les parents, les enfants et le conjoint
    déjà datés. Les chefs s'estiment d'abord."""
    from sim.personnages import AGE_MATERNEL_MAX_EXCLU, AGE_MATERNEL_MIN

    for fiche in fiches.values():
        fiche["tick"] = None if fiche["naissance"] is None else min(0, tick_de_naissance(fiche["naissance"]))
    estimation = regles["naissances_estimees"]
    age_chef, ecart = estimation["chef_age"], estimation["ecart_parent_enfant"]
    epoux = _annees(regles["familles_plausibles"]["ecart_d_age_des_epoux"])
    tot, tard = _annees(AGE_MATERNEL_MIN), _annees(AGE_MATERNEL_MAX_EXCLU - 1)

    def datee(identifiant):
        return None if identifiant is None else fiches[identifiant]["tick"]

    for i in sorted((i for i, f in fiches.items() if f["tick"] is None), key=lambda i: (i not in chefs, i)):
        fiche = fiches[i]
        mort = None if fiche["mort"] is None else tick_de_naissance({"valeur": fiche["mort"], "precision": "jour"})
        bas, haut = None, 0 if mort is None else mort
        for role in ("pere", "mere"):
            parent = datee(fiche[role])
            if parent is None:
                continue
            bas = parent + tot if bas is None else max(bas, parent + tot)
            if role == "mere":
                haut = min(haut, parent + tard)
        nes = [t for t in (datee(e) for e in enfants.get(i, ())) if t is not None]
        if nes:
            haut = min(haut, min(nes) - tot)
            if fiche["sexe"] == FEMME:
                bas = max(nes) - tard if bas is None else max(bas, max(nes) - tard)
        parents = [t for t in (datee(fiche["pere"]), datee(fiche["mere"])) if t is not None]
        conjoints = [t for t in map(datee, fiche["conjoints"]) if t is not None]
        if i not in chefs and nes:
            voulu = min(nes) - _annees(ecart[-1]), min(nes) - _annees(ecart[0])
        elif i not in chefs and parents:
            voulu = max(parents) + _annees(ecart[0]), max(parents) + _annees(ecart[-1])
        elif i not in chefs and conjoints:
            voulu = conjoints[0] - epoux, conjoints[0] + epoux
        else:
            voulu = -_annees(age_chef[-1]), -_annees(age_chef[0])
        debut = voulu[0] if bas is None else max(voulu[0], bas)
        fin = min(voulu[-1], haut)
        if debut <= fin:
            fiche["tick"] = _entre(debut, fin, "naissance", i)
        else:
            fiche["tick"] = bas if bas is not None and bas > voulu[-1] and bas <= haut else haut


def _talents(identifiant, jauges) -> tuple:
    """Les talents d'une personne (niveau 2), tirés de son identifiant."""
    etendue = int(jauges.competence_max - jauges.competence_min) + 1
    return tuple(float(int(jauges.competence_min) + zlib.crc32(f"{identifiant}:{domaine}".encode("utf-8")) % etendue)
                 for domaine in jauges.domaines)


def traits_de_competence(talents, domaines, regles) -> list:
    """Les traits que les talents montrent, haut ou bas."""
    haut, bas = regles["competences"]["trait_a_partir_de"], regles["competences"]["defaut_jusqu_a"]
    montres = {(t["domaine"], t["sens"]): nom for nom, t in regles["traits"].items() if "domaine" in t}
    traits = []
    for domaine, talent in zip(domaines, talents):
        sens = 1 if talent >= haut else -1 if talent <= bas else 0
        if (domaine, sens) in montres:
            traits.append(montres[domaine, sens])
    return traits


def _traits(identifiant, batard, talents, domaines, regles) -> tuple:
    traits = ([BATARD] if batard else []) + traits_de_competence(talents, domaines, regles)
    for nom, trait in regles["traits"].items():
        if "part" not in trait or trait.get("contraire") in traits:
            continue
        if tirage(GRAINE_DE_1400, "trait", identifiant, nom) < trait["part"]:
            traits.append(nom)
    return tuple(traits)


def fiche_de_famille(famille, maison) -> dict | None:
    """`{nom, culture, loi}` d'une maison dont la famille vit : celle des sources, celle qu'un apanage tient de son tronc ou
    celle de la maison qu'un joueur a prise, sa loi changée comprise ; None pour les autres."""
    fiche = donnees_de_1400()["maisons"].get(maison)
    if fiche is None and famille is not None:
        recue = famille.apanages.get(maison) or famille.entrees.get(maison)
        if recue is not None:
            fiche = {"nom": recue["nom"], "culture": recue["culture"], "loi": _LOI_PAR_DEFAUT}
    changee = None if famille is None else famille.lois.get(maison)
    return fiche if fiche is None or changee is None else {**fiche, "loi": changee["loi"]}


def nom_d_enfant(donnees, maison, sexe, prenom, pere) -> str:
    """Le nom qu'on porte dans une maison de `familles-1400.json` : son nom de famille, sinon l'usage de sa culture."""
    return nom_selon(donnees["maisons"][maison], sexe, prenom, pere)


def nom_selon(fiche, sexe, prenom, pere) -> str:
    """De même, d'après la fiche d'une maison (`fiche_de_famille`)."""
    if fiche["nom"] is not None:
        return f"{prenom} {fiche['nom']}"
    if fiche["culture"] in _CULTURES_TURQUES:
        return f"{prenom} {_SURNOMS_TURCS[sexe]}"
    if fiche["culture"] in _CULTURES_A_FILIATION and pere is not None:
        return f"{prenom} {_FILIATIONS[sexe]} {pere.prenom}"
    return prenom


class _Installation:
    """Ce que l'installation lit pour faire naître les personnes d'une famille, au tick `tick`."""

    def __init__(self, donnees, regles, jauges, famille=None, tick=0):
        self.donnees, self.regles, self.jauges, self.tick = donnees, regles, jauges, tick
        self.famille = Famille({}, {}, (), {}, []) if famille is None else famille

    def personne(self, identifiant, nom, maison, nee, sexe, naissance, precision, origine, pere=None, mere=None,
                 conjoints=(), batard=False, mort=None, prenom=None):
        talents = _talents(identifiant, self.jauges)
        ecrire(self.famille, Personne(
            identifiant, prenom or _prenom_de(nom), nom, maison, nee, sexe, naissance, precision, pere, mere,
            tuple(conjoints), origine, _traits(identifiant, batard, talents, self.jauges.domaines, self.regles),
            talents, mort=mort))
        return self.famille.personnes[identifiant]

    def prenom(self, maison, sexe, pris, *cles) -> str:
        liste = self.donnees["prenoms"][self.donnees["maisons"][maison]["culture"]][sexe]
        libres = [p for p in liste if p not in pris] or liste
        return libres[_entre(0, len(libres) - 1, "prenom", *cles)]

    def completer(self, maison, chef_id, etat, enfants_connus):
        """La famille plausible d'une maison dont le chef est un homme : une épouse et des enfants là où les
        sources se taisent, un frère quand elles ne nomment personne d'autre que lui."""
        regles, famille = self.regles["familles_plausibles"], self.famille
        chef = famille.personnes[chef_id]
        if chef.sexe != HOMME or maison in self.donnees["sans_famille"]:
            return
        seul = famille.membres.get(maison) == (chef_id,)
        adulte = annees_entre(chef.naissance, self.tick) >= regles["age_du_chef_marie"]
        inventer = etat["enfants"] == "lacune" if etat else not enfants_connus
        epouse = famille.personnes[chef.conjoints[0]] if chef.conjoints else None
        if (epouse is None and adulte and not (etat and etat["conjoints"] == "veuvage")
                and tirage(GRAINE_DE_1400, "marie", maison) < regles["part_des_chefs_maries"]):
            identifiant = f"personne-{maison}-epouse"
            naissance = min(chef.naissance + _annees(regles["ecart_d_age_des_epoux"]),
                            self.tick - _annees(self.regles["ages"]["mariage_fille"]))
            prenom = self.prenom(maison, FEMME, (), identifiant)
            epouse = self.personne(identifiant, prenom, maison, None, FEMME, naissance, ESTIMEE, PLAUSIBLE,
                                   conjoints=(chef_id,), prenom=prenom)
            chef = dataclasses.replace(chef, conjoints=(identifiant,))
            ecrire(famille, chef)
        if epouse is not None and inventer:
            self._enfants(maison, chef, epouse)
        if seul and adulte and tirage(GRAINE_DE_1400, "frere", maison) < regles["part_des_chefs_avec_un_frere"]:
            self._frere(maison, chef)

    def _enfants(self, maison, pere, mere):
        from sim.personnages import AGE_MATERNEL_MAX_EXCLU, AGE_MATERNEL_MIN

        regles = self.regles["familles_plausibles"]
        limite = min(AGE_MATERNEL_MAX_EXCLU - 1, self.regles["ages"]["derniere_naissance"])
        pris = set()
        for rang in range(regles["enfants_au_plus"]):
            identifiant = f"personne-{maison}-enfant-{rang + 1}"
            age = regles["age_du_premier_enfant"] + rang * regles["annees_entre_enfants"]
            naissance = pere.naissance + _annees(age) + _entre(0, _annees(1) - 1, "naissance", identifiant)
            if naissance >= self.tick:
                break
            if not AGE_MATERNEL_MIN <= annees_entre(mere.naissance, naissance) <= limite:
                continue
            if tirage(GRAINE_DE_1400, "vivant", identifiant) >= regles["part_des_enfants_vivants"]:
                continue
            sexe = SEXES[_entre(0, len(SEXES) - 1, "sexe", identifiant)]
            prenom = self.prenom(maison, sexe, pris, identifiant)
            pris.add(prenom)
            self.personne(identifiant, nom_d_enfant(self.donnees, maison, sexe, prenom, pere), maison, maison, sexe,
                          naissance, ESTIMEE, PLAUSIBLE, pere=pere.id, mere=mere.id, prenom=prenom)

    def _frere(self, maison, chef):
        """Un frère cadet. Sans père connu, le chef et lui reçoivent un père plausible, déjà mort."""
        from sim.personnages import AGE_MATERNEL_MAX_EXCLU, AGE_MATERNEL_MIN

        ecart = self.regles["naissances_estimees"]["ecart_parent_enfant"]
        identifiant = f"personne-{maison}-frere"
        naissance = min(self.tick + MORT_SANS_DATE, chef.naissance + _entre(
            _annees(1), _annees(self.regles["familles_plausibles"]["annees_entre_freres"]), "naissance", identifiant))
        pris = {chef.prenom}
        pere = self.famille.personnes.get(chef.pere)
        if pere is None:
            du_pere = f"personne-{maison}-pere"
            ne = chef.naissance - _entre(_annees(ecart[0]), _annees(ecart[-1]), "naissance", du_pere)
            prenom = self.prenom(maison, HOMME, pris, du_pere)
            pris.add(prenom)
            pere = self.personne(du_pere, nom_d_enfant(self.donnees, maison, HOMME, prenom, None), maison, maison, HOMME, ne,
                                 ESTIMEE, PLAUSIBLE, mort=MORT_SANS_DATE, prenom=prenom)
            chef = dataclasses.replace(chef, pere=du_pere)
            ecrire(self.famille, chef)
        elif pere.mort is not None and pere.mort != MORT_SANS_DATE:
            naissance = min(naissance, pere.mort)
        mere = self.famille.personnes.get(chef.mere)
        if mere is not None and not AGE_MATERNEL_MIN <= annees_entre(mere.naissance, naissance) < AGE_MATERNEL_MAX_EXCLU:
            mere = None
        prenom = self.prenom(maison, HOMME, pris, identifiant)
        self.personne(identifiant, nom_d_enfant(self.donnees, maison, HOMME, prenom, pere), maison, pere.maison, HOMME,
                      naissance, ESTIMEE, PLAUSIBLE, pere=pere.id, mere=None if mere is None else mere.id,
                      prenom=prenom)


def installer(monde):
    """Pose `monde.famille` : toutes les personnes de 1400, puis les familles plausibles des maisons suivies."""
    from sim import jauges

    regles, donnees = regles_de_la_famille(), donnees_de_1400()
    fiches = valider_donnees(donnees, monde.personnages, monde.maisons, regles)
    par_id = {m.id: m for m in monde.maisons}
    chefs = {lien["personnage"]: maison for maison, lien in monde.chefs.items() if lien["personnage"]}
    enfants = {}
    for i in sorted(fiches):
        for role in ("pere", "mere"):
            if fiches[i][role] is not None:
                enfants.setdefault(fiches[i][role], []).append(i)
    _estimer_les_naissances(fiches, enfants, chefs, regles)
    installation = _Installation(donnees, regles, jauges.charger_regles())
    for i in sorted(fiches):
        fiche = fiches[i]
        mariee = fiche["sexe"] == FEMME and i not in chefs
        maison = fiches[fiche["conjoints"][0]]["maison"] if mariee and fiche["conjoints"] else fiche["maison"]
        if fiche["pere"] is not None:
            nee = fiches[fiche["pere"]]["maison"]
        else:
            nee = None if mariee and (fiche["conjoints"] or i in enfants) else fiche["maison"]
        mort = None
        if fiche["mort"] is not None:
            mort = tick_de_naissance({"valeur": fiche["mort"], "precision": "jour"})
        elif fiche["presence"] != VIVANTE:
            mort = MORT_SANS_DATE
        naissance = fiche["naissance"]
        installation.personne(i, fiche["nom"], maison, nee, fiche["sexe"], fiche["tick"],
                              ESTIMEE if naissance is None else naissance["precision"], fiche["origine"],
                              pere=fiche["pere"], mere=fiche["mere"], conjoints=sorted(fiche["conjoints"]),
                              batard=fiche["batard"], mort=mort)
    etats = {p["maison"]: p["etat_familial"] for p in monde.personnages if "etat_familial" in p}
    suivies = []
    for maison in sorted(donnees["maisons"]):
        lien = monde.chefs.get(maison)
        chef = lien["personnage"] if lien else None
        if chef is None:
            continue
        suivies.append(maison)
        if par_id[maison].sorte != INSTITUTION:
            installation.completer(maison, chef, etats.get(maison), enfants.get(chef, ()))
    installation.famille.suivies = tuple(suivies)
    monde.famille = installation.famille


# ---------- La maison du joueur ----------

def _culture_de(monde, fiche) -> str:
    """La culture d'une maison que les sources ne disent pas : celle de la terre de son siège, sinon de la première terre
    qu'elle tient."""
    cell_id = fiche.cell_id
    if cell_id is None:
        cell_id = min(cid for cid, cellule in monde.cells.items() if any(l.maitre == fiche.id for l in cellule.lieux))
    aire = monde.aires_des_terres.get(cell_id)
    if aire is None:
        from sim.noms import aire_de_cellule, sources_des_noms

        noms, table, vue = sources_des_noms(monde)
        aire = aire_de_cellule(cell_id, monde.carte[cell_id], vue[cell_id], table, noms)
    return aire


def _chef_plausible(monde, installation, fiche, terre):
    """Le chef d'une maison qui n'en a pas de connu : « Prénom, seigneur de … » dans sa terre, « Prénom, <maison> » sinon."""
    from sim.noms import nom_de_seigneur, noms_depuis_monde

    identifiant = f"personne-{fiche.id}-chef"
    bornes = installation.regles["naissances_estimees"]["chef_age"]
    naissance = installation.tick - _annees(_entre(*bornes, "naissance", identifiant))
    prenom = installation.prenom(fiche.id, HOMME, (), identifiant)
    if terre is not None:
        lieu = next(l["nom"] for l in noms_depuis_monde(monde)[fiche.cell_id]["lieux"] if l["rang"] == fiche.rang)
        titre = nom_de_seigneur(lieu)
        nom = f"{prenom}, {titre[:1].lower()}{titre[1:]}"
    else:
        nom = f"{prenom}, {fiche.nom}"
    chef = installation.personne(identifiant, nom, fiche.id, fiche.id, HOMME, naissance, ESTIMEE, PLAUSIBLE, prenom=prenom)
    monde.chefs = {**monde.chefs, fiche.id: {"personnage": identifiant, "lacune": None}}
    return chef


def suivre_la_maison(monde, maison) -> None:
    """La maison que le joueur prend vit comme les autres : un chef s'il lui manque, une épouse et des enfants plausibles
    (`[familles_plausibles]`), la culture de sa terre et la loi des mâles. Sans effet sur une maison déjà suivie."""
    famille = famille_de(monde)
    if famille is None or maison in famille.suivies:
        return
    from sim import jauges
    from sim.famille_vie import SEIGNEUR

    fiche = next(m for m in monde.maisons if m.id == maison)
    if fiche.sorte == INSTITUTION:
        return
    donnees, regles = donnees_de_1400(), regles_de_la_famille()
    chef = chef_de(monde, maison)
    petit = fiche.sorte == "plausible"
    if maison not in donnees["maisons"]:
        _avant, _virgule, terre = chef.nom.partition(SEIGNEUR) if chef is not None else ("", "", "")
        famille.entrees[maison] = {"nom": terre or None, "culture": _culture_de(monde, fiche)}
    lue = donnees["maisons"].get(maison) or famille.entrees[maison]
    installation = _Installation({**donnees, "maisons": {**donnees["maisons"], maison: lue}}, regles,
                                 jauges.charger_regles(), famille, monde.ticks_ecoules)
    if chef is None:
        chef = _chef_plausible(monde, installation, fiche, "" if petit else None)
        if petit and maison in famille.entrees:
            _avant, _virgule, famille.entrees[maison]["nom"] = chef.nom.partition(SEIGNEUR)
    etats = {p["maison"]: p["etat_familial"] for p in monde.personnages if "etat_familial" in p}
    installation.completer(maison, chef.id, etats.get(maison), index_des_enfants(famille).get(chef.id, ()))
    famille.suivies = tuple(sorted({*famille.suivies, maison}))


# ---------- La lecture ----------

def famille_de(monde):
    """La famille du monde ; None pour un monde construit à la main."""
    return getattr(monde, "famille", None)


def ecartes(monde) -> dict:
    """identifiant → qui a été éloigné ou mis au cachot (`sim.complot`) ; vide dans un monde sans cour."""
    return getattr(getattr(monde, "cour", None), "ecartes", {})


def prisonnier(monde, identifiant) -> bool:
    return ecartes(monde).get(identifiant, {}).get("comment") == ARRETER


def personne(monde, identifiant):
    famille = famille_de(monde)
    return None if famille is None else famille.personnes.get(identifiant)


def chef_de(monde, maison):
    lien = (getattr(monde, "chefs", None) or {}).get(maison)
    return None if not isinstance(lien, dict) else personne(monde, lien.get("personnage"))


def age(individu, tick) -> int:
    """Les années révolues au tick ; pour un mort, à sa mort."""
    fin = tick if individu.mort is None else min(tick, individu.mort)
    return annees_entre(individu.naissance, fin)


def vivants(monde, maison) -> list:
    famille = famille_de(monde)
    return [] if famille is None else [famille.personnes[i] for i in famille.membres.get(maison, ())]


def index_des_enfants(famille) -> dict:
    """parent → ses enfants, morts compris, de l'aîné au plus jeune."""
    index = {}
    # Seuls se trient ceux qui ont un parent connu : les milliers de chefs sans parents n'y sont pour rien.
    nes = (p for p in famille.personnes.values() if p.pere is not None or p.mere is not None)
    for p in sorted(nes, key=lambda p: (p.naissance, p.id)):
        for parent in (p.pere, p.mere):
            if parent is not None:
                index.setdefault(parent, []).append(p.id)
    return index


def enfants(famille, identifiant) -> list:
    return sorted((p.id for p in famille.personnes.values() if identifiant in (p.pere, p.mere)),
                  key=lambda i: (famille.personnes[i].naissance, i))


def lignee_paternelle(famille, identifiant) -> list:
    """La personne, son père, le père de son père…"""
    lignee = []
    while identifiant is not None and identifiant not in lignee:
        lignee.append(identifiant)
        identifiant = famille.personnes[identifiant].pere
    return lignee


def du_sang(famille, maison, chef, individu) -> bool:
    """Né de la maison, ou d'un aïeul du chef par les pères."""
    return individu.nee == maison or not set(lignee_paternelle(famille, chef.id)).isdisjoint(
        lignee_paternelle(famille, individu.id))


def des_siens(famille, maison, chef, individu) -> bool:
    """Qui, vivant dans la maison, peut la gouverner pour son chef ou siéger à son conseil : un parent par le sang, par
    mariage ou par un enfant, ou une veuve ; jamais qui n'y est que parce qu'il a suivi un exil."""
    if du_sang(famille, maison, chef, individu):
        return True
    if any(du_sang(famille, maison, chef, famille.personnes[i]) for i in individu.conjoints):
        return True
    leurs = (famille.personnes[i] for i in famille.membres.get(maison, ()))
    if individu.id in (chef.pere, chef.mere) or any(
            individu.id in (p.pere, p.mere) and du_sang(famille, maison, chef, p) for p in leurs):
        return True
    # Venue par mariage et restée seule : une veuve de la maison.
    return individu.sexe == FEMME and not individu.conjoints and individu.id not in famille.exiles


def gouvernant(monde, maison):
    """Le chef s'il a la majorité, sinon son régent : sa mère si elle vit dans la maison, sinon le plus âgé des
    majeurs des siens (`des_siens`), sinon lui-même."""
    chef = chef_de(monde, maison)
    return None if chef is None else qui_gouverne(monde, maison, chef)


def qui_gouverne(monde, maison, chef, sans=()):
    """`gouvernant` pour ce chef-là ; `sans` : les identifiants qui ne sont plus de la maison."""
    tick, majorite = monde.ticks_ecoules, regles_de_la_famille()["ages"]["majorite"]
    if age(chef, tick) >= majorite:
        return chef
    ecartes_ = ecartes(monde)
    majeurs = [p for p in vivants(monde, maison)
               if p.id != chef.id and p.id not in sans and p.id not in ecartes_ and age(p, tick) >= majorite]
    mere = next((p for p in majeurs if p.id == chef.mere), None)
    if mere is not None:
        return mere
    famille = famille_de(monde)
    return next((p for p in sorted(majeurs, key=lambda p: (p.naissance, p.id)) if des_siens(famille, maison, chef, p)), chef)


def competences(individu, tick, regles_jauges) -> dict:
    """domaine → entier : le talent, réduit à la part de la majorité atteinte et à ce que son mal lui laisse, dans les
    bornes des jauges."""
    regles = regles_de_la_famille()
    majorite = regles["ages"]["majorite"]
    part = min(age(individu, tick), majorite) / majorite
    if individu.mal is not None:
        part *= 1 - regles["maux"][individu.mal]["affaiblit"]
    return {domaine: int(min(regles_jauges.competence_max, max(regles_jauges.competence_min, round(talent * part))))
            for domaine, talent in zip(regles_jauges.domaines, individu.talents)}
