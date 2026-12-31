"""Le registre des modificateurs : définir, poser, faire expirer, additionner, détailler.

Un modificateur a un nom, une source, une
cible, une grandeur du moteur, une valeur et une durée. Ses définitions vivent
dans `data/modificateurs.toml` ; une pose vit dans `World.modificateurs`, et
rien d'autre ne se garde : la cible est un pays (identifiant de maison), une
cellule (`cell_id`, la province à l'échelle d'EU4) ou un lieu (`cell_id`,
`rang`), jamais une seconde clé spatiale. Un pays se vise de quatre façons :
« pays », les lieux que la maison tient elle-même ; « royaume », tous ceux du
pays dont elle est la tête, vassaux compris ; « bourgs », les bourgs de ce
royaume ; « fiefs », les lieux de ses vassaux.

Pour une grandeur, un lieu reçoit un facteur `1 + somme des valeurs` de toutes
les poses qui le touchent : celles de son pays, de sa cellule et du lieu
lui-même, additionnées dans un ordre fixé. Le moteur
multiplie son taux par ce facteur ; sans pose sur une grandeur, il ne lit rien
et calcule exactement comme avant. Un modificateur change un taux, jamais un
stock : il n'existe pas de grandeur « kilos ».
"""
from dataclasses import dataclass
import functools
import math
from pathlib import Path
from types import SimpleNamespace

import sim.constants as _constantes
from sim import tenures as _tenures
from sim.lecture_toml import lire_toml

_CHEMIN = Path(__file__).parents[1] / "data" / "modificateurs.toml"
ROYAUME, BOURGS, FIEFS = "royaume", "bourgs", "fiefs"
PORTEES = ("pays", "cellule", "lieu", ROYAUME, BOURGS, FIEFS)
_DU_ROYAUME = frozenset({ROYAUME, BOURGS, FIEFS})  # leurs lieux se lisent sur les maîtres et sur le registre
DES_MAITRES = _DU_ROYAUME | {"pays"}               # ... et tous ceux-là, au moins sur les maîtres
_CHAMPS_DEFINITION = {"nom", "grandeur", "valeur", "portee", "duree_jours"}
_CHAMPS_GRANDEUR = {"nom", "dit", "lue", "raison"}
_CHAMPS_D_UN_LIEU = ("cell_id", "rang")


class ModificateurInvalide(ValueError):
    """Une définition ou une pose que le registre refuse, avec sa raison."""


@dataclass(frozen=True)
class Grandeur:
    identifiant: str
    nom: str
    dit: str
    lue: bool
    raison: str | None = None


@dataclass(frozen=True)
class Definition:
    identifiant: str
    nom: str
    grandeur: str
    valeur: float
    portee: str
    duree_jours: int


@dataclass(frozen=True)
class Donnees:
    sources: tuple
    grandeurs: dict
    definitions: dict


@dataclass(frozen=True)
class Pose:
    """Un modificateur posé : sa définition recopiée, sa source, sa cible, ses dates."""

    identifiant: str
    nom: str
    grandeur: str
    valeur: float
    source: str
    cible: tuple
    debut: int
    fin: int | None

    def en_document(self) -> dict:
        return {
            "identifiant": self.identifiant, "nom": self.nom, "grandeur": self.grandeur,
            "valeur": self.valeur, "source": self.source, "cible": cible_en_document(self.cible),
            "debut": self.debut, "fin": self.fin,
        }


def _texte(valeur, ou):
    if not isinstance(valeur, str) or not valeur.strip():
        raise ModificateurInvalide(f"{ou} : texte non vide attendu")
    return valeur


def _nombre(valeur, ou):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
        raise ModificateurInvalide(f"{ou} : nombre fini attendu")
    return float(valeur)


def lire_donnees(document: dict) -> Donnees:
    """Valide un document déjà lu ; refuse ce qui ne serait pas un taux."""
    if not isinstance(document, dict):
        raise ModificateurInvalide("document des modificateurs : table attendue")
    sources = document.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ModificateurInvalide("sources : liste non vide attendue")
    sources = tuple(_texte(s, "sources") for s in sources)
    grandeurs = {}
    for identifiant, brute in sorted((document.get("grandeurs") or {}).items()):
        if not isinstance(brute, dict) or set(brute) - _CHAMPS_GRANDEUR:
            raise ModificateurInvalide(f"grandeur {identifiant} : champs inconnus {sorted(set(brute) - _CHAMPS_GRANDEUR)}")
        lue = brute.get("lue")
        if not isinstance(lue, bool):
            raise ModificateurInvalide(f"grandeur {identifiant}, lue : vrai ou faux attendu")
        raison = brute.get("raison")
        if not lue:
            _texte(raison, f"grandeur {identifiant}, raison")
        grandeurs[identifiant] = Grandeur(identifiant, _texte(brute.get("nom"), f"grandeur {identifiant}, nom"),
                                          _texte(brute.get("dit"), f"grandeur {identifiant}, dit"), lue, raison)
    if not grandeurs:
        raise ModificateurInvalide("grandeurs : aucune grandeur du moteur déclarée")
    definitions = {}
    for identifiant, brute in sorted((document.get("modificateurs") or {}).items()):
        if not isinstance(brute, dict):
            raise ModificateurInvalide(f"modificateur {identifiant} : table attendue")
        inconnus = set(brute) - _CHAMPS_DEFINITION
        if inconnus:
            raise ModificateurInvalide(
                f"modificateur {identifiant} : champs inconnus {sorted(inconnus)} ; "
                "un modificateur ne porte qu'un taux, jamais des kilos ou des pièces")
        grandeur = brute.get("grandeur")
        if grandeur not in grandeurs:
            raise ModificateurInvalide(
                f"modificateur {identifiant} : grandeur {grandeur!r} inconnue ; le moteur ne lit que "
                f"des taux ({', '.join(sorted(grandeurs))})")
        valeur = _nombre(brute.get("valeur"), f"modificateur {identifiant}, valeur")
        if valeur <= -1:
            raise ModificateurInvalide(f"modificateur {identifiant}, valeur : au-dessus de −100 % attendu")
        portee = brute.get("portee")
        if portee not in PORTEES:
            raise ModificateurInvalide(f"modificateur {identifiant}, portee : {', '.join(PORTEES)} attendu")
        duree = brute.get("duree_jours")
        if isinstance(duree, bool) or not isinstance(duree, int) or duree < 0:
            raise ModificateurInvalide(f"modificateur {identifiant}, duree_jours : entier positif ou nul attendu")
        definitions[identifiant] = Definition(identifiant, _texte(brute.get("nom"), f"modificateur {identifiant}, nom"),
                                              grandeur, valeur, portee, duree)
    lire_mots_des_sources(document)
    return Donnees(sources, grandeurs, definitions)


def lire_mots_des_sources(document: dict) -> dict:
    """sorte de source → son mot (« bâtiment ») ; chaque source admise en a un, et seulement elles."""
    sources = document.get("sources") if isinstance(document, dict) else None
    mots = document.get("mots_des_sources") if isinstance(document, dict) else None
    if not isinstance(sources, list) or not isinstance(mots, dict):
        raise ModificateurInvalide("mots_des_sources : table attendue, avec un mot par source admise")
    for sorte in sources:
        if sorte not in mots:
            raise ModificateurInvalide(f"mots_des_sources : pas de mot pour la source {sorte!r}")
    for sorte in sorted(set(mots) - set(sources)):
        raise ModificateurInvalide(f"mots_des_sources : un mot pour la source {sorte!r}, qui n'est pas admise")
    return {sorte: _texte(mot, f"mots_des_sources, {sorte}") for sorte, mot in mots.items()}


def _lire_fichier(chemin=None) -> dict:
    return lire_toml(chemin if chemin is not None else _CHEMIN)


@functools.lru_cache(maxsize=None)
def _donnees_du_jeu() -> Donnees:
    return lire_donnees(_lire_fichier())


def charger_donnees(chemin=None) -> Donnees:
    """Les données de `data/modificateurs.toml`, jugées une fois ; ou celles du fichier donné, jugées à chaque appel."""
    return _donnees_du_jeu() if chemin is None else lire_donnees(_lire_fichier(chemin))


def charger_mots_des_sources(chemin=None) -> dict:
    """Les mots des sources de `data/modificateurs.toml`, lus à part des données."""
    return lire_mots_des_sources(_lire_fichier(chemin))


def cible_en_document(cible: tuple) -> dict:
    sorte, *cle = cible
    if sorte == "lieu":
        return {"lieu": list(cle)}
    return {sorte: cle[0]}


def lire_cible(monde, brute) -> tuple:
    """Une cible du joueur, de l'IA ou d'une donnée : {"pays": id} (ou « royaume », « bourgs », « fiefs »), {"cellule": cid}
    ou {"lieu": [cid, rang]}."""
    if not isinstance(brute, dict) or len(brute) != 1:
        raise ModificateurInvalide(f"cible : une seule clé parmi {', '.join(PORTEES)} attendue")
    (sorte, valeur), = brute.items()
    if sorte in DES_MAITRES:
        connues = {m.id for m in getattr(monde, "maisons", ())}
        if not isinstance(valeur, str) or valeur not in connues:
            raise ModificateurInvalide(f"cible {sorte} {valeur!r} : maison inconnue du registre")
        return (sorte, valeur)
    if sorte == "cellule":
        if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur not in monde.cells:
            raise ModificateurInvalide(f"cible cellule {valeur!r} : cell_id inconnu")
        return ("cellule", valeur)
    if sorte == "lieu":
        if (not isinstance(valeur, (list, tuple)) or len(valeur) != len(_CHAMPS_D_UN_LIEU)
                or any(isinstance(v, bool) or not isinstance(v, int) for v in valeur)):
            raise ModificateurInvalide(f"cible lieu {valeur!r} : [cell_id, rang] attendu")
        cid, rang = valeur
        cellule = monde.cells.get(cid)
        if cellule is None or not any(lieu.rang == rang for lieu in cellule.lieux):
            raise ModificateurInvalide(f"cible lieu {valeur!r} : lieu inconnu")
        return ("lieu", cid, rang)
    raise ModificateurInvalide(f"cible {sorte!r} : {', '.join(PORTEES)} attendu")


def poser(monde, identifiant, source, cible, donnees=None) -> Pose:
    """Pose une définition sur une cible au tick courant ; refuse sans source ni grandeur lue."""
    donnees = charger_donnees() if donnees is None else donnees
    definition = donnees.definitions.get(identifiant)
    if definition is None:
        raise ModificateurInvalide(f"modificateur {identifiant!r} : inconnu des données")
    if not isinstance(source, str) or ":" not in source:
        raise ModificateurInvalide(f"modificateur {identifiant} : sans source (« sorte:identifiant » attendu)")
    sorte, _, quoi = source.partition(":")
    if sorte not in donnees.sources or not quoi.strip():
        raise ModificateurInvalide(
            f"modificateur {identifiant} : source {source!r} inconnue ({', '.join(donnees.sources)})")
    grandeur = donnees.grandeurs[definition.grandeur]
    if not grandeur.lue:
        raise ModificateurInvalide(f"modificateur {identifiant} : {grandeur.raison}")
    lue = lire_cible(monde, cible) if isinstance(cible, dict) else lire_cible(monde, cible_en_document(cible))
    if lue[0] != definition.portee:
        raise ModificateurInvalide(
            f"modificateur {identifiant} : se pose sur un {definition.portee}, pas sur un {lue[0]}")
    debut = monde.ticks_ecoules
    fin = debut + definition.duree_jours // _constantes.TICK_DURATION_DAYS if definition.duree_jours else None
    pose = Pose(definition.identifiant, definition.nom, definition.grandeur, definition.valeur,
                source, lue, debut, fin)
    monde.modificateurs = sorted([*monde.modificateurs, pose], key=_ordre)
    return pose


def poses_d_un_choix(monde, identifiant, nom, source, maison, par_portee) -> None:
    """Pose les taux qu'un privilège ou une loi change dans le pays de cette maison, portée → {grandeur: valeur}, jusqu'à ce que
    leur source se retire."""
    neuves = [Pose(identifiant, nom, grandeur, valeur, source, (portee, maison), monde.ticks_ecoules, None)
              for portee, taux in par_portee.items() for grandeur, valeur in taux.items()]
    if neuves:
        monde.modificateurs = sorted((*monde.modificateurs, *neuves), key=_ordre)


def remplacer_les_poses(monde, prefixes, neuves) -> None:
    """Remplace en une fois toutes les poses dont la source commence par un de ces préfixes ; rien à changer, rien ne bouge."""
    autres = [p for p in monde.modificateurs if not p.source.startswith(prefixes)]
    rangees = sorted((*autres, *neuves), key=_ordre)
    if rangees != monde.modificateurs:
        monde.modificateurs = rangees


def retirer(monde, source) -> int:
    """Retire toutes les poses d'une source (un bâtiment détruit, une loi abolie)."""
    restantes = [p for p in monde.modificateurs if p.source != source]
    retirees = len(monde.modificateurs) - len(restantes)
    monde.modificateurs = restantes
    return retirees


def expirer(monde) -> list:
    """Au début du tick : retire les poses dont la fin est atteinte, et les rend."""
    if not getattr(monde, "modificateurs", None):
        return []
    t = monde.ticks_ecoules
    parties = [p for p in monde.modificateurs if p.fin is not None and p.fin <= t]
    if parties:
        monde.modificateurs = [p for p in monde.modificateurs if p.fin is None or p.fin > t]
    return parties


def _ordre(pose):
    """L'ordre fixé de l'addition et du détail : grandeur, portée, cible, source, nom, début."""
    return (pose.grandeur, PORTEES.index(pose.cible[0]), tuple(str(x) for x in pose.cible[1:]),
            pose.source, pose.identifiant, pose.debut)


def _lieux_touches(monde, cible, tenus=None):
    """`tenus` : les lieux de chaque cible qui se lit sur les maîtres (`_tenus`)."""
    sorte, *cle = cible
    if sorte == "lieu":
        return [tuple(cle)]
    if sorte == "cellule":
        return [(cible[1], lieu.rang) for lieu in monde.cells[cible[1]].lieux]
    return list((tenus or {}).get(cible, ()))


def _cibles_du_maitre(maitre, tete, au_bourg) -> tuple:
    """Les cibles qui touchent un lieu par son maître : la maison, le pays dont `tete` est la tête, ses bourgs, ses fiefs."""
    return (("pays", maitre), (ROYAUME, tete), *(((BOURGS, tete),) if au_bourg else ()), *(((FIEFS, tete),) if tete != maitre else ()))


def _tenus(monde, poses) -> dict | None:
    """Les lieux des cibles de ces poses qui se lisent sur les maîtres (le maître est porté par le lieu) ; None quand aucune ne
    s'y lit. La tête d'un pays se lit sur le registre."""
    visees = {p.cible for p in poses if p.cible[0] in DES_MAITRES}
    if not visees:
        return None
    tetes = _tenures.registre(monde).tetes if any(sorte in _DU_ROYAUME for sorte, _maison in visees) else {}
    tenus = {}
    for maitre, lieux in _tenures.lieux_tenus(monde).items():
        for cid, rang in lieux:
            for cible in _cibles_du_maitre(maitre, tetes.get(maitre, maitre), rang == 0):
                if cible in visees:
                    tenus.setdefault(cible, []).append((cid, rang))
    return tenus


def _ranger_les_poses(monde) -> SimpleNamespace:
    """`taux` : grandeur → (cible → les valeurs qui s'y posent, les sortes de ces cibles) ; `facteurs` : grandeur → les terres
    lues et les facteurs que ces taux y font, None tant que personne ne les a demandés. Gardé au monde, hors sauvegarde : la
    liste des poses se remplace, elle ne se retouche jamais. L'ordre est celui des noms, jamais celui des demandes."""
    poses, gardes = monde.modificateurs, vars(monde).get("_facteurs_des_poses")
    if gardes is None or gardes.poses is not poses:
        taux = {}
        for pose in poses:
            taux.setdefault(pose.grandeur, {}).setdefault(pose.cible, []).append(pose.valeur)
        taux = {grandeur: (cibles, {sorte for sorte, *_cle in cibles}) for grandeur, cibles in sorted(taux.items())}
        anciens = {} if gardes is None else {g: faits for g, faits in gardes.facteurs.items() if taux.get(g) == gardes.taux[g]}
        gardes = vars(monde)["_facteurs_des_poses"] = SimpleNamespace(
            poses=poses, taux=taux, facteurs={grandeur: anciens.get(grandeur) for grandeur in taux})
    return gardes


def facteurs_du_monde(monde, grandeurs=None) -> dict:
    """grandeur → {(cell_id, rang) → facteur}, pour toutes ou pour ces seules `grandeurs` ; vide sans pose.

    Le moteur, l'impôt et le négoce les lisent plusieurs fois par jour : ceux d'une grandeur se gardent tant que ni ses
    taux, ni le maître d'un lieu, ni le registre ne changent. Sans pose sur un pays, aucun maître ne se lit, et le registre
    seulement pour un royaume, ses bourgs ou ses fiefs."""
    if not getattr(monde, "modificateurs", None):
        return {}
    gardes, tenus, terres, rendus = _ranger_les_poses(monde), None, None, {}
    for grandeur, (cibles, sortes) in gardes.taux.items():
        if grandeurs is not None and grandeur not in grandeurs:
            continue
        if terres is None and sortes & _DU_ROYAUME:
            terres = _tenures.terres(monde)
            tenus = terres.tenus
        if tenus is None and sortes & DES_MAITRES:
            tenus = _tenures.lieux_tenus(monde)
        siens, du_pays = tenus if sortes & DES_MAITRES else None, terres if sortes & _DU_ROYAUME else None
        faits = gardes.facteurs[grandeur]
        if faits is None or faits.tenus is not siens or faits.terres is not du_pays:
            faits = gardes.facteurs[grandeur] = SimpleNamespace(
                tenus=siens, terres=du_pays, facteurs=_calculer_les_facteurs(monde, cibles, siens, du_pays))
        rendus[grandeur] = faits.facteurs
    return rendus


def _calculer_les_facteurs(monde, cibles, tenus, terres) -> dict:
    """`(cell_id, rang)` → le facteur de chaque lieu que touchent ces cibles d'une grandeur. Une somme sert à tous les lieux que
    les mêmes cibles touchent : d'abord les fiefs d'un pays, puis les lieux d'une maison que l'une nomme, puis ceux qui en ont
    une à eux, chacun remplaçant ce que le plus grand disait de lui. Les bourgs se comptent à part des autres lieux."""
    registre, facteurs = None if terres is None else terres.registre, {}

    def poser_partout(maitre, tete, bourgs, autres):
        for lieux, au_bourg in ((bourgs, True), (autres, False)):
            valeurs = [v for cible in _cibles_du_maitre(maitre, tete, au_bourg) for v in cibles.get(cible, ())]
            if valeurs:
                facteurs.update(dict.fromkeys(lieux, 1 + math.fsum(valeurs)))

    if terres is not None:
        for tete in dict.fromkeys(maison for sorte, maison, *_reste in cibles if sorte in _DU_ROYAUME):
            poser_partout(None, tete, *terres.fiefs.get(tete, ((), ())))
    if tenus is not None:
        for maitre in dict.fromkeys(maison for sorte, maison, *_reste in cibles if sorte in DES_MAITRES):
            siens = tenus.get(maitre, ())
            poser_partout(maitre, maitre if registre is None else registre.tetes.get(maitre, maitre),
                          [lieu for lieu in siens if not lieu[-1]], [lieu for lieu in siens if lieu[-1]])
    for cible in cibles:
        if cible[0] not in DES_MAITRES:
            facteurs.update((lieu, _facteur_d_un_lieu(monde, cibles, tenus is not None, registre, *lieu))
                            for lieu in _lieux_touches(monde, cible))
    return facteurs


def _facteur_d_un_lieu(monde, cibles, au_maitre, registre, cell_id, rang) -> float:
    """1 et la somme des taux des cibles qui touchent ce lieu ; son maître ne se lit que si `au_maitre`."""
    cellule, valeurs = monde.cells.get(cell_id), [*cibles.get(("lieu", cell_id, rang), ())]
    lieu = None if cellule is None else next((l for l in cellule.lieux if l.rang == rang), None)
    if lieu is not None:
        valeurs += cibles.get(("cellule", cell_id), ())
        maitre = lieu.maitre if au_maitre else None
        if maitre is not None:
            tete = maitre if registre is None else registre.tetes.get(maitre, maitre)
            for cible in _cibles_du_maitre(maitre, tete, rang == 0):
                valeurs += cibles.get(cible, ())
    return 1 + math.fsum(valeurs) if valeurs else 1.0


def cellules_touchees(facteurs) -> frozenset:
    """Les cellules que touchent ces facteurs, `(cell_id, rang)` → facteur : les autres n'ont rien à y chercher."""
    return frozenset(cell_id for cell_id, _rang in facteurs or ())


def facteur(monde, grandeur, cell_id, rang) -> float:
    """Le facteur d'un lieu pour une grandeur, lu aux seules cibles qui le touchent : 1.0 sans pose."""
    cibles, sortes = _ranger_les_poses(monde).taux.get(grandeur, (None, ())) if getattr(monde, "modificateurs", None) else (None, ())
    if not cibles:
        return 1.0
    return _facteur_d_un_lieu(monde, cibles, not DES_MAITRES.isdisjoint(sortes),
                              None if _DU_ROYAUME.isdisjoint(sortes) else _tenures.registre(monde), cell_id, rang)


def ajuster_journees(monde, cell_id, journees):
    """Les journées d'un chantier posé au bourg de `cell_id`, avec sa durée modifiée."""
    f = facteur(monde, "duree_chantier", cell_id, 0)
    if f == 1.0:
        return journees
    return max(1, math.ceil(journees * f))


def detail(monde, cell_id, rang, tenus=None) -> dict:
    """L'infobulle d'un lieu : par grandeur, chaque pose qui le touche, dans l'ordre, et le total.

    `tenus` : les lieux des pays visés (`_tenus`), si l'appelant les a déjà lus ; sans lui, on les lit ici."""
    poses = getattr(monde, "modificateurs", ())
    tenus = _tenus(monde, poses) if tenus is None else tenus
    lignes = {}
    for pose in sorted(poses, key=_ordre):
        if (cell_id, rang) in _lieux_touches(monde, pose.cible, tenus):
            lignes.setdefault(pose.grandeur, []).append(pose.en_document())
    return _grandeurs_d_un_lieu(lignes)


def _grandeurs_d_un_lieu(lignes: dict) -> dict:
    """Par grandeur triée : les lignes d'un lieu dans l'ordre de l'addition, leur total et le facteur."""
    return {grandeur: {"lignes": liste, "total": math.fsum(ligne["valeur"] for ligne in liste),
                       "facteur": 1 + math.fsum(ligne["valeur"] for ligne in liste)}
            for grandeur, liste in sorted(lignes.items())}


def document_des_modificateurs(monde) -> dict:
    """Pour le service et la photographie : les poses, et le détail de chaque lieu touché."""
    poses = sorted(getattr(monde, "modificateurs", ()), key=_ordre)
    # Les lieux des pays visés se lisent une seule fois, et seulement si une pose en vise un.
    tenus = _tenus(monde, poses)
    # Une seule passe sur les poses triées : chaque lieu touché reçoit ses lignes dans l'ordre de
    # l'addition, comme `detail` les lui donnerait, sans retrier les poses pour chacun.
    lignes = {}
    for pose in poses:
        for cle in dict.fromkeys(_lieux_touches(monde, pose.cible, tenus)):
            lignes.setdefault(cle, {}).setdefault(pose.grandeur, []).append(pose.en_document())
    lieux = [{"cell_id": cid, "rang": rang, "grandeurs": _grandeurs_d_un_lieu(lignes[cid, rang])}
             for cid, rang in sorted(lignes)]
    if lieux:
        fichier = _lire_fichier()
        noms = {identifiant: g.nom for identifiant, g in lire_donnees(fichier).grandeurs.items()}
        mots = lire_mots_des_sources(fichier)
        for lieu in lieux:
            for identifiant, grandeur in lieu["grandeurs"].items():
                grandeur["nom"] = noms[identifiant]
                for ligne in grandeur["lignes"]:
                    ligne["source_dite"] = mots[ligne["source"].partition(":")[0]]
                    ligne["reste_jours"] = (None if ligne["fin"] is None
                                            else (ligne["fin"] - monde.ticks_ecoules) * _constantes.TICK_DURATION_DAYS)
                    ligne["fin_date"] = (None if ligne["fin"] is None
                                         else _constantes.date_de_tick(ligne["fin"]))
    return {
        "tick": monde.ticks_ecoules,
        "poses": [p.en_document() for p in poses],
        "lieux": lieux,
    }
