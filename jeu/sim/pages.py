"""Les pages servies : ce qu'un écran du pays montre, écrit par le monde en rangées et en gestes.

Une vue dérivée, lue sur l'état du monde au tick courant : rien ne se stocke. L'écran dessine une page telle qu'elle est
servie, sans décider un nombre, un ton ni un refus, et dépose l'intention d'un geste sans la lire. Une fonctionnalité
neuve ajoute une page à `PAGES`, pas un écran.

Le vocabulaire, du plus grand au plus petit :

- une **page** a un titre, une icône ou l'écu d'un pays, et des sections ;
- une **section** a un titre, ce que ses valeurs mesurent, une forme (`FORMES`), des rangées et des gestes ; vide, elle
  dit pourquoi ou ne se sert pas ;
- une **rangée** nomme une chose, derrière une icône ou un écu, puis aligne des cases (une icône, un texte ou les deux) ;
  elle peut porter une jauge, une infobulle et des gestes, mener ailleurs (`vers`) ou faire un geste au clic (`agir`) ;
- un **geste** porte l'intention à déposer, telle quelle, ou mène ailleurs ; ce qui l'empêche ; et s'il engage : l'écran
  le fait alors confirmer ;
- une **infobulle** a un titre, une phrase et des lignes ;
- une **décision** attend la réponse du pays : ce qu'on lui dit, les jours qui restent, et des gestes avec ce qu'ils changent.

Une icône est un chemin sous `Resources/Forge/Icones` du projet Unity ; un écu, l'identifiant servi d'un pays (`/armes`).
"""
import functools
import json

import sim.constants as _constantes
from sim.guerre import ecrire_nombre

NORMAL, BON, MAUVAIS, ATTENTION, SOURD, TITRE = "normal", "bon", "mauvais", "attention", "sourd", "titre"
TONS = (NORMAL, BON, MAUVAIS, ATTENTION, SOURD, TITRE)
# Une liste de rangées ; la grande mesure d'une page ; un réglage dont une seule rangée vaut.
LISTE, MESURE, REGLAGE, ARBRE = "liste", "mesure", "reglage", "arbre"
FORMES = (LISTE, MESURE, REGLAGE, ARBRE)
# Où mène un clic : une autre page servie, une terre de la carte, la paix à proposer à un pays, une décision, un volet de
# l'écran.
UNE_PAGE, UNE_TERRE, LA_PAIX, UNE_DECISION, UN_VOLET = "page", "terre", "paix", "decision", "volet"
DESTINATIONS = (UNE_PAGE, UNE_TERRE, LA_PAIX, UNE_DECISION, UN_VOLET)
# Les volets où mène une page servie.
VOLET_DES_ARMEES, VOLET_DE_LA_DIPLOMATIE, VOLET_DU_GOUVERNEMENT = "armees", "diplomatie", "gouvernement"
VOLETS = (VOLET_DES_ARMEES, VOLET_DE_LA_DIPLOMATIE, VOLET_DU_GOUVERNEMENT)
_MOIS = (("janvier", 31), ("février", 28), ("mars", 31), ("avril", 30), ("mai", 31), ("juin", 30), ("juillet", 31),
         ("août", 31), ("septembre", 30), ("octobre", 31), ("novembre", 30), ("décembre", 31))
_MOINS = "−"
# Les jauges et les réserves de points ont chacune la leur, de même nom.
_ICONES_DES_JAUGES = "BarreDuPays/"
_ICONES_DES_GRANDEURS = {
    "recolte": "BarreDuPays/grain", "prelevement": "BarreDuPays/tresor", "natalite": "Grandeurs/berceau",
    "mortalite": "Grandeurs/tombe", "mort_ordinaire": "Grandeurs/tombe", "departs": "Grandeurs/baluchon",
    "cout_chantier": "AlertesEtOrdres/chantier", "duree_chantier": "AlertesEtOrdres/sablier", "commerce": "Cabinet/charrette",
    "levee": "BarreDuPays/hommes", "siege": "AlertesEtOrdres/siege", "impot": "Tresor/impot", "voyage": "Cabinet/chemins",
    "ventes": "Commerce/balance"}
# Les grandeurs dont le pays gagne à ce qu'elles baissent.
_MIEUX_BASSES = frozenset({"departs", "mortalite", "mort_ordinaire", "cout_chantier", "duree_chantier", "voyage"})
_POUR_CENT = 100


class PageInconnue(ValueError):
    """Une page que le monde ne sert pas, ou un sujet qu'elle ne connaît pas."""


# --- Les mots -------------------------------------------------------------------------

def dire_date(quand) -> str:
    """« 12 mars 1401 », d'un tick ou d'une date servie : le calendrier du monde n'a pas d'année bissextile."""
    date = quand if isinstance(quand, dict) else _constantes.date_de_tick(quand)
    jour = date["jour_de_l_annee"]
    for mois, jours in _MOIS:
        if jour <= jours:
            return f"{jour}{'er' if jour == 1 else ''} {mois} {date['annee']}"
        jour -= jours
    raise ValueError(f"jour hors de l'année : {date}")


def dire_jours(jours) -> str:
    return f"{ecrire_nombre(jours, 0)} jour{'s' if jours > 1 else ''}"


def dire_signe(valeur, decimales=0) -> str:
    """« +10 », « −15 », « 0 » : le signe devant, jamais un zéro négatif."""
    ecrit = ecrire_nombre(abs(valeur), decimales)
    return ecrit if ecrit == "0" else f"{'+' if valeur > 0 else _MOINS}{ecrit}"


def ton_du_signe(valeur, decimales=0) -> str:
    """Bon au-dessus de zéro, mauvais au-dessous ; sourd pour ce qui s'écrit zéro."""
    ecrit = dire_signe(valeur, decimales)
    return BON if ecrit.startswith("+") else MAUVAIS if ecrit.startswith(_MOINS) else SOURD


# --- Les pièces -------------------------------------------------------------------------

def ligne(libelle, valeur=None, ton=NORMAL) -> dict:
    return {"libelle": libelle, "valeur": valeur, "ton": ton}


def compte(libelle, valeur, unite="", decimales=0) -> dict:
    """Une ligne dont la valeur est signée, au ton de son signe."""
    return ligne(libelle, dire_signe(valeur, decimales) + unite, ton_du_signe(valeur, decimales))


def bulle(titre, *lignes, phrase=None) -> dict:
    return {"titre": titre, "phrase": phrase, "lignes": list(lignes)}


def case(texte=None, ton=NORMAL, icone=None) -> dict:
    return {"icone": icone, "texte": texte, "ton": ton}


def signe(valeur, icone=None, unite="", decimales=0) -> dict:
    """Une grandeur signée, au ton de son signe : « +10 »."""
    return case(dire_signe(valeur, decimales) + unite, ton_du_signe(valeur, decimales), icone)


def jauge(cle, points, decimales=0) -> dict:
    """Ce qu'un geste ajoute ou prend à une jauge ou à une réserve du pays, derrière son icône."""
    return signe(points, _ICONES_DES_JAUGES + cle, decimales=decimales)


def icone_de_la_grandeur(grandeur) -> str:
    return _ICONES_DES_GRANDEURS.get(grandeur, "Cabinet/sceau_cire")


def pour_cent(grandeur, part) -> tuple:
    """`(texte, ton)` de ce qu'un modificateur ajoute à une grandeur du moteur : « +25 % », bon si le pays y gagne."""
    texte = f"{dire_signe(part * _POUR_CENT)} %"
    return texte, SOURD if not part else BON if (part > 0) != (grandeur in _MIEUX_BASSES) else MAUVAIS


def vers(ou, quoi, sujet=None) -> dict:
    return {"ou": ou, "quoi": str(quoi), "sujet": sujet}


def geste(nom, icone, intention=None, *, libelle=None, refus=None, engage=False, infobulle=None, mene=None) -> dict:
    """`nom` : ce que redit le reçu de l'ordre. `libelle` : ce qui s'écrit sur le bouton ; sans lui, l'icône est seule.
    `mene` : où il mène, quand il ne dépose rien."""
    return {"nom": nom, "icone": icone, "libelle": libelle, "refus": refus, "engage": engage, "vers": mene,
            "intention": None if intention is None else json.dumps(intention, ensure_ascii=False, separators=(",", ":")),
            "bulle": bulle(nom) if infobulle is None else infobulle}


def rangee(cle, nom, *cases, icone=None, ecu=None, ton=NORMAL, part=None, infobulle=None, mene=None, agir=None, gestes=(),
           choisie=False, place=None) -> dict:
    """`part` : ce qui est rempli d'une jauge, de 0 à 1, au ton de la rangée. `agir` : le geste que fait un clic. `place` :
    dans une section en arbre, sa colonne, sa ligne et les clés des rangées dont elle descend."""
    return {"cle": cle, "icone": icone, "ecu": ecu, "nom": nom, "ton": ton, "cases": list(cases), "part": part,
            "bulle": bulle(nom) if infobulle is None else infobulle, "vers": mene, "agir": agir, "gestes": list(gestes),
            "choisie": choisie, "place": place}


def place_dans_l_arbre(colonne, ligne, apres=()) -> dict:
    return {"colonne": colonne, "ligne": ligne, "apres": list(apres)}


def section(titre, rangees=(), *, droite=None, vide=None, forme=LISTE, gestes=()) -> dict:
    return {"titre": titre, "droite": droite, "vide": vide, "forme": forme, "rangees": list(rangees), "gestes": list(gestes)}


def decision(cle, titre, dit, jours, rangees, choix, *, icone=None, ecu=None, sinon=None) -> dict:
    """`choix` : des couples `(geste, cases)`, les cases disant ce que la réponse change. `sinon` : ce qui se fait sans
    réponse au bout des jours ; None, rien ne se fait."""
    return {"cle": cle, "titre": titre, "icone": icone, "ecu": ecu, "dit": dit, "jours": jours, "sinon": sinon,
            "rangees": list(rangees), "choix": [{"geste": g, "cases": list(cases)} for g, cases in choix]}


# --- La lecture d'une page ----------------------------------------------------------------

class Lecteur:
    """Le monde lu pour une maison, le temps d'une page : ses noms, ses écus et sa diplomatie, à la demande.

    `noms`, `pays`, `ecus` : les noms servis des lieux, le nom et l'identifiant du pays de chaque maison qui règne, lus
    sur le monde quand ils ne sont pas donnés."""

    def __init__(self, monde, maison, sujet=None, noms=None, pays=None, ecus=None):
        self.monde, self.maison, self.sujet, self.tick = monde, maison, sujet, monde.ticks_ecoules
        self._noms, self._pays, self._ecus = noms, pays, ecus

    @functools.cached_property
    def releve(self):
        from sim.noms import noms_depuis_monde
        from sim.pays_servis import noms_des_pays_tenus
        from sim.registre import Releve
        return Releve(self.monde, self.maison, noms_depuis_monde(self.monde) if self._noms is None else self._noms,
                      noms_des_pays_tenus(self.monde) if self._pays is None else self._pays)

    @functools.cached_property
    def lecture(self):
        from sim.diplomatie import Lecture
        return Lecture(self.monde, self.releve.par_id)

    @functools.cached_property
    def ecus(self) -> dict:
        from sim.pays_servis import pays_tenus
        return pays_tenus(self.monde) if self._ecus is None else self._ecus

    def nom(self, maison) -> str:
        return self.releve.nom(maison)

    def terre(self, maison) -> dict | None:
        """Où mène la capitale d'une maison ; None quand elle siège hors de la carte."""
        fiche = self.releve.par_id.get(maison)
        return None if fiche is None or fiche.cell_id not in self.monde.cells else vers(UNE_TERRE, fiche.cell_id)

    def pays(self, cle, maison, *cases, **plus) -> dict:
        """La rangée d'un pays : son écu, ou l'icône d'un pays quand la carte ne lui en donne pas, et son nom."""
        ecu = self.ecus.get(maison)
        return rangee(cle, self.nom(maison), *cases, ecu=ecu, icone="Cabinet/ecu" if ecu is None else None, **plus)

    def depuis(self, tick) -> int:
        """Les jours passés depuis ce tick."""
        return (self.tick - tick) * _constantes.TICK_DURATION_DAYS


def _pages() -> dict:
    from sim import dette_servie, diplomatie_servie, missions_servies, negoce_servi, tresor_servi
    return {**tresor_servi.PAGES, **negoce_servi.PAGES, **dette_servie.PAGES, **diplomatie_servie.PAGES, **missions_servies.PAGES}


def noms_des_pages() -> tuple:
    return tuple(sorted(_pages()))


def document_de_la_page(monde, maison, nom, sujet=None, **lus) -> dict:
    """`GET /page?maison=M&nom=N[&sujet=S]` : une page du pays de la maison, au tick courant. Lève `PageInconnue`."""
    ecrire = _pages().get(nom)
    if ecrire is None:
        raise PageInconnue(f"page inconnue : reçu {nom!r}, attendu {', '.join(noms_des_pages())}")
    lue = {"icone": None, "ecu": None} | ecrire(Lecteur(monde, maison, sujet, **lus))
    return {"maison": maison, "tick": monde.ticks_ecoules, "date": monde.date_simulation, "page": nom, "sujet": sujet, **lue,
            "sections": [s for s in lue["sections"] if s["rangees"] or s["gestes"] or s["vide"] is not None]}


def document_des_decisions(monde, maison, **lus) -> dict:
    """`GET /decisions?maison=M` : ce que la maison doit trancher, le plus pressé d'abord. La clé d'une décision ne change
    pas tant qu'elle se pose : l'écran l'ouvre une fois."""
    from sim import decisions_servies
    lues = decisions_servies.decisions(Lecteur(monde, maison, **lus))
    return {"maison": maison, "tick": monde.ticks_ecoules, "date": monde.date_simulation,
            "decisions": sorted(lues, key=lambda d: (d["jours"], d["cle"]))}
