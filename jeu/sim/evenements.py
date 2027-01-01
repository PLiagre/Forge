"""Les événements du monde : la famine qui pose un modificateur, et les événements à choix qu'elle ouvre.

Un événement ne décide ni un kilo ni une mort : il lit un état que le tick a
déjà calculé (ici, la faim d'un lieu) et pose, dans le registre des
modificateurs (`sim/modificateurs.py`), une pose datée que `expirer` ôtera
seule. La faim, elle, tue toujours par la dette (`engine._apply_mortality`).

Un événement à choix (`data/evenements.toml`) naît d'une cause du
monde, lue au mois (la famine sur le registre des modificateurs, la succession
contestée dans la famille), et attend la réponse de sa
maison : une intention, du joueur ou de l'IA, par le même chemin
(`intentions.RepondreEvenement`). Sans réponse au bout de son délai, le choix
par défaut s'applique. Aucun choix n'écrit un stock, ne tue ni ne finit la
famine : il pose des modificateurs, déplace une jauge, verse une part du
grenier aux lieux de la maison ou dit ce qu'on fait d'un prétendant
(`sim.heritage`), qui ne tue ni ne crée rien.

Les affaires de la cour (un complot pris, un vol, deux rivaux ; `sim.complot`) ont leur propre
place, `World.cour.evenements` : une maison peut en avoir une en même temps qu'une famine ou une
succession. Leur choix dit ce qu'on fait des gens en cause. Les identifiants des choix sont
uniques à travers tous les événements : la réponse d'une maison nomme son événement par son choix.
"""
import dataclasses
import math
from pathlib import Path

import sim.constants as _constantes
import sim.modificateurs as _modificateurs
from sim.lecture_toml import lire_toml

IDENTIFIANT_FAMINE = "famine"
SOURCE_FAMINE = "evenement:famine"
SOURCE_DES_CHOIX = "evenement"  # « evenement:<modificateur>:<maison> » : la pose d'un choix, qu'une seconde réponse renouvelle

_CHEMIN = Path(__file__).parents[1] / "data" / "evenements.toml"
CAUSE_FAMINE = "famine"
CAUSE_SUCCESSION = "succession"
CAUSE_COMPLOT, CAUSE_VOL, CAUSE_QUERELLE = "complot", "vol", "querelle"
CAUSES_DE_LA_COUR = (CAUSE_COMPLOT, CAUSE_VOL, CAUSE_QUERELLE)
# Les seules que le code sait lire ; la révolte viendra avec son lot.
CAUSES = (CAUSE_FAMINE, CAUSE_SUCCESSION, *CAUSES_DE_LA_COUR)
# Ce qu'un choix d'une affaire de cour fait des gens en cause (`sim.complot`), par cause.
CHOIX_DE_LA_COUR = {CAUSE_COMPLOT: ("gagner", "eloigner", "arreter"), CAUSE_VOL: ("rendre", "renvoyer", "pardonner"),
                    CAUSE_QUERELLE: ("raison", "raison_a_l_autre", "laisser")}
_NOMS_DANS_LE_TEXTE = ("personne", "autre")  # « {personne} » et « {autre} », dans les textes d'une affaire de cour
PRETENDANT_CHOIX = ("terre", "silence", "exil")  # ce qu'un choix d'une succession fait du prétendant (`sim.heritage`)
CHOIX_MIN, CHOIX_MAX = 2, 3
_CHAMPS_EVENEMENT = frozenset({"nom", "dit", "cause", "delai_jours", "par_defaut", "choix"})
_CHAMPS_CHOIX = frozenset({"id", "nom", "dit", "grenier", "modificateurs", "jauges", "pretendant", "cour"})


class EvenementInvalide(ValueError):
    """Une donnée des événements que le monde refuse, avec le champ qu'elle nomme."""


@dataclasses.dataclass(frozen=True)
class Choix:
    identifiant: str
    nom: str
    dit: str
    grenier: float | None
    jauges: dict
    modificateurs: tuple
    pretendant: str | None = None
    cour: str | None = None


@dataclasses.dataclass(frozen=True)
class Evenement:
    identifiant: str
    nom: str
    dit: str
    cause: str
    delai_jours: int
    par_defaut: str
    choix: tuple

    def choix_de(self, identifiant) -> Choix | None:
        return next((c for c in self.choix if c.identifiant == identifiant), None)


def _lieu(monde, cid, rang):
    return next(lieu for lieu in monde.cells[cid].lieux if lieu.rang == rang)


def _famine_du_lieu(monde, cible):
    """L'indice de la pose `famine` d'un lieu dans `monde.modificateurs`, ou None."""
    return next((i for i, pose in enumerate(getattr(monde, "modificateurs", ()))
                 if pose.identifiant == IDENTIFIANT_FAMINE and pose.cible == cible), None)


def _fin(definition, tick):
    """La fin d'une pose, comme `modificateurs.poser` la compte ; aucune sans durée."""
    if not definition.duree_jours:
        return None
    return tick + definition.duree_jours // _constantes.TICK_DURATION_DAYS


def poser_les_famines(monde, affames, donnees=None) -> list:
    """Au tick courant : pose la famine au lieu dont la faim dépasse le seuil du secours, la prolonge sinon.

    `affames` : les lieux `(cell_id, rang)` dont la population est positive, la
    pénurie aussi et la faim déjà comptée. Un lieu qui porte la famine voit sa
    fin repoussée de sa durée entière, son début restant celui du premier jour ;
    un lieu qui n'en porte pas la reçoit quand sa faim dépasse
    `FAIM_AVANT_SECOURS_JOURS` ; un lieu qui a faim depuis moins longtemps n'a
    rien. Rend les lieux où une famine commence. Les données ne se lisent que
    si une pose se fait ou se prolonge.
    """
    if not affames:
        return []
    t = monde.ticks_ecoules
    seuil = _constantes.FAIM_AVANT_SECOURS_JOURS
    jour = _constantes.TICK_DURATION_DAYS
    commencent = []
    for cid, rang in sorted(affames):
        i = _famine_du_lieu(monde, ("lieu", cid, rang))
        if i is None and _lieu(monde, cid, rang).duree_faim_ticks * jour <= seuil:
            continue
        donnees = _modificateurs.charger_donnees() if donnees is None else donnees
        if i is not None:
            poses = list(monde.modificateurs)
            poses[i] = dataclasses.replace(poses[i], fin=_fin(donnees.definitions[IDENTIFIANT_FAMINE], t))
            monde.modificateurs = poses
        else:
            _modificateurs.poser(monde, IDENTIFIANT_FAMINE, SOURCE_FAMINE, {"lieu": [cid, rang]}, donnees)
            commencent.append((cid, rang))
    return commencent


def _texte(valeur, ou):
    if not isinstance(valeur, str) or not valeur.strip():
        raise EvenementInvalide(f"{ou} : texte non vide attendu")
    return valeur


def _nombre(valeur, ou):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
        raise EvenementInvalide(f"{ou} : nombre fini attendu")
    return valeur


def _texte_dit(valeur, ou, cause):
    """Un texte qui, pour une affaire de cour seulement, peut nommer « {personne} » et « {autre} »."""
    reste = _texte(valeur, ou)
    for nom in _NOMS_DANS_LE_TEXTE if cause in CAUSES_DE_LA_COUR else ():
        reste = reste.replace("{" + nom + "}", "")
    if "{" in reste or "}" in reste:
        raise EvenementInvalide(f"{ou} : seule une affaire de cour nomme « {{personne}} » ou « {{autre}} »")
    return valeur


def dire(texte, attente, monde, court=False) -> str:
    """Le texte d'une affaire de cour, ses gens nommés ; qui est sorti du monde garde le nom de l'attente. `court` : par leur
    prénom, tant qu'il les distingue."""
    famille = getattr(monde, "famille", None)
    personnes = {} if famille is None else famille.personnes
    individus = {qui: personnes.get(attente.get(qui)) for qui in _NOMS_DANS_LE_TEXTE}
    prenoms = {qui: None if individu is None else individu.prenom for qui, individu in individus.items()}
    court = court and len(set(prenoms.values())) == len(prenoms)
    for qui, individu in individus.items():
        nom = (attente.get("noms", {}).get(attente.get(qui)) if individu is None else prenoms[qui] if court else individu.nom)
        if nom is not None:
            texte = texte.replace("{" + qui + "}", nom)
    return texte


def _lire_choix(ou, brute, donnees, regles, cause) -> Choix:
    if not isinstance(brute, dict):
        raise EvenementInvalide(f"{ou} : table attendue")
    for champ in sorted(set(brute) - _CHAMPS_CHOIX):
        raise EvenementInvalide(
            f"{ou} : champ inconnu {champ!r} ; un choix ne peut ni écrire un stock, ni tuer, ni finir une famine")
    identifiant = _texte(brute.get("id"), f"{ou}.id")
    nom, dit = _texte_dit(brute.get("nom"), f"{ou}.nom", cause), _texte_dit(brute.get("dit"), f"{ou}.dit", cause)
    modificateurs = brute.get("modificateurs", [])
    if not isinstance(modificateurs, list):
        raise EvenementInvalide(f"{ou}.modificateurs : liste attendue")
    for numero, cle in enumerate(modificateurs):
        place = f"{ou}.modificateurs[{numero}]"
        definition = donnees.definitions.get(cle) if isinstance(cle, str) else None
        if definition is None:
            raise EvenementInvalide(f"{place} : {cle!r} absent des données des modificateurs")
        if not donnees.grandeurs[definition.grandeur].lue:
            raise EvenementInvalide(f"{place} : grandeur {definition.grandeur!r} que le moteur ne lit pas")
        if definition.portee != "pays":
            raise EvenementInvalide(f"{place} : {cle} se pose sur un {definition.portee}, un pays attendu")
        if modificateurs.count(cle) > 1:
            raise EvenementInvalide(f"{place} : {cle} deux fois")
    ecarts = brute.get("jauges", {})
    if not isinstance(ecarts, dict):
        raise EvenementInvalide(f"{ou}.jauges : table attendue")
    for jauge, ecart in sorted(ecarts.items()):
        if jauge not in regles.jauges:
            raise EvenementInvalide(f"{ou}.jauges : {jauge!r} absente des jauges ({', '.join(sorted(regles.jauges))})")
        if _nombre(ecart, f"{ou}.jauges.{jauge}") == 0:
            raise EvenementInvalide(f"{ou}.jauges.{jauge} : écart non nul attendu")
    grenier = brute.get("grenier")
    if grenier is not None and not 0 < _nombre(grenier, f"{ou}.grenier") <= 1:
        raise EvenementInvalide(f"{ou}.grenier : part du grenier dans ]0, 1] attendue, reçu {grenier!r}")
    pretendant = brute.get("pretendant")
    if cause == CAUSE_SUCCESSION and pretendant not in PRETENDANT_CHOIX:
        raise EvenementInvalide(f"{ou}.pretendant : {', '.join(PRETENDANT_CHOIX)} attendu, reçu {pretendant!r}")
    if cause != CAUSE_SUCCESSION and pretendant is not None:
        raise EvenementInvalide(f"{ou}.pretendant : seul un choix d'une succession dit ce qu'on fait d'un prétendant")
    cour = brute.get("cour")
    if cause in CAUSES_DE_LA_COUR and cour not in CHOIX_DE_LA_COUR[cause]:
        raise EvenementInvalide(f"{ou}.cour : {', '.join(CHOIX_DE_LA_COUR[cause])} attendu, reçu {cour!r}")
    if cause not in CAUSES_DE_LA_COUR and cour is not None:
        raise EvenementInvalide(f"{ou}.cour : seul un choix d'une affaire de cour dit ce qu'on fait des gens")
    if not modificateurs and not ecarts and pretendant is None and cour is None:
        raise EvenementInvalide(f"{ou} : ni modificateur ni jauge ; un choix pose des modificateurs ou dépense une jauge")
    return Choix(identifiant, nom, dit, None if grenier is None else float(grenier), dict(ecarts), tuple(modificateurs),
                 pretendant, cour)


def lire_evenements(document, modificateurs=None, regles=None) -> dict:
    """Valide un document déjà lu : identifiant → `Evenement`. Chaque refus nomme son champ."""
    from sim import jauges
    if not isinstance(document, dict) or not isinstance(document.get("evenements"), dict) or not document["evenements"]:
        raise EvenementInvalide("evenements : table d'événements attendue")
    donnees = modificateurs or _modificateurs.charger_donnees()
    regles = jauges.charger_regles() if regles is None else regles
    lus, causes, des_choix = {}, {}, {}
    for identifiant, brute in sorted(document["evenements"].items()):
        ou = f"evenements.{identifiant}"
        if not isinstance(brute, dict):
            raise EvenementInvalide(f"{ou} : table attendue")
        for champ in sorted(set(brute) - _CHAMPS_EVENEMENT):
            raise EvenementInvalide(f"{ou} : champ inconnu {champ!r}")
        cause = brute.get("cause")
        nom, dit = _texte_dit(brute.get("nom"), f"{ou}.nom", cause), _texte_dit(brute.get("dit"), f"{ou}.dit", cause)
        if cause not in CAUSES:
            raise EvenementInvalide(f"{ou}.cause : {cause!r} inconnue ({', '.join(CAUSES)})")
        if cause in causes:
            raise EvenementInvalide(f"{ou}.cause : {cause!r} est déjà celle de {causes[cause]}")
        causes[cause] = identifiant
        delai = brute.get("delai_jours")
        if isinstance(delai, bool) or not isinstance(delai, int) or delai < 1:
            raise EvenementInvalide(f"{ou}.delai_jours : entier ≥ 1 attendu, reçu {delai!r}")
        liste = brute.get("choix")
        if not isinstance(liste, list) or not CHOIX_MIN <= len(liste) <= CHOIX_MAX:
            raise EvenementInvalide(
                f"{ou}.choix : de {CHOIX_MIN} à {CHOIX_MAX} choix attendus, reçu "
                f"{len(liste) if isinstance(liste, list) else repr(liste)}")
        choix = []
        for numero, brut in enumerate(liste):
            lu = _lire_choix(f"{ou}.choix[{numero}]", brut, donnees, regles, cause)
            if any(lu.identifiant == autre.identifiant for autre in choix):
                raise EvenementInvalide(f"{ou}.choix[{numero}].id : {lu.identifiant!r} déjà pris par un autre choix")
            choix.append(lu)
        par_defaut = brute.get("par_defaut")
        if par_defaut not in [c.identifiant for c in choix]:
            raise EvenementInvalide(
                f"{ou}.par_defaut : un des choix attendu ({', '.join(c.identifiant for c in choix)}), reçu {par_defaut!r}")
        for numero, lu in enumerate(choix):
            if lu.identifiant in des_choix:
                raise EvenementInvalide(f"{ou}.choix[{numero}].id : {lu.identifiant!r} est déjà un choix de "
                                        f"{des_choix[lu.identifiant]}")
            des_choix[lu.identifiant] = identifiant
        lus[identifiant] = Evenement(identifiant, nom, dit, cause, delai, par_defaut, tuple(choix))
    return lus


def charger_evenements(chemin=None, modificateurs=None, regles=None) -> dict:
    """Lit `data/evenements.toml` (ou le fichier donné), à chaque appel."""
    return lire_evenements(lire_toml(chemin if chemin is not None else _CHEMIN), modificateurs, regles)


def _jours_en_ticks(jours) -> int:
    return jours // _constantes.TICK_DURATION_DAYS


def lieux_en_cause(monde, donnees=None) -> dict:
    """maison → ses lieux `[cell_id, rang]`, triés, dont la famine a eu son dernier jour de faim dans le mois écoulé.

    Lit le registre des modificateurs, jamais la faim brute : un lieu affamé depuis sept
    jours ou moins n'a pas de pose et ne fait pas la cause. La pose finit 365 jours après
    le dernier jour de faim : `fin − durée ≥ t − FENETRE_FLUX_TICKS`.
    """
    donnees = _modificateurs.charger_donnees() if donnees is None else donnees
    duree = _jours_en_ticks(donnees.definitions[IDENTIFIANT_FAMINE].duree_jours)
    debut = monde.ticks_ecoules - _constantes.FENETRE_FLUX_TICKS
    par_maison = {}
    for pose in monde.modificateurs:
        if (pose.identifiant != IDENTIFIANT_FAMINE or pose.cible[0] != "lieu"
                or pose.fin is None or pose.fin - duree < debut):
            continue
        _, cid, rang = pose.cible
        maitre = _lieu(monde, cid, rang).maitre
        if maitre is not None:
            par_maison.setdefault(maitre, []).append([cid, rang])
    return {maison: sorted(lieux) for maison, lieux in par_maison.items()}


def lieux_contestes(monde, donnees=None) -> dict:
    """maison dont la succession est contestée → son siège `[[cell_id, rang]]`, vide quand il est hors de la carte."""
    famille = getattr(monde, "famille", None)
    if famille is None or not famille.contestations:
        return {}
    from sim import heritage

    contestees = {}
    for fiche in monde.maisons:
        if fiche.id in famille.contestations and heritage.contestation_de(monde, fiche.id) is not None:
            contestees[fiche.id] = [[fiche.cell_id, fiche.rang]] if fiche.cell_id in monde.cells else []
    return contestees


# Une clé par cause de `CAUSES`, dans l'ordre où elles s'ouvrent : la succession, qui ne se présente qu'une fois, passe
# avant la famine, qui revient tant que la faim dure.
_LECTEURS_DE_CAUSE = {CAUSE_SUCCESSION: lieux_contestes, CAUSE_FAMINE: lieux_en_cause}


def attentes(monde, maison) -> list:
    """Ce qui attend la réponse de la maison : sa famine ou sa succession, et son affaire de cour."""
    cour = getattr(monde, "cour", None)
    lues = (monde.evenements.get(maison), None if cour is None else cour.evenements.get(maison))
    return [attente for attente in lues if attente is not None]


def choix_attendu(monde, maison, choix, definitions=None) -> Choix | None:
    """Le choix `choix` d'un des événements en attente de la maison, ou None."""
    lues = attentes(monde, maison)
    if not lues:
        return None
    definitions = charger_evenements() if definitions is None else definitions
    return next((retenu for attente in lues
                 if (retenu := definitions[attente["identifiant"]].choix_de(choix)) is not None), None)


def _appliquer_a_la_cour(monde, maison, definition, choix, regles, florins):
    """Joue le choix d'une affaire de cour : ôte l'événement, déplace les jauges, puis fait des gens ce qu'il dit. Une affaire
    close depuis le dépôt, ou dont les gens ne sont plus là, ne change rien ; gagner quelqu'un que le trésor ne paie plus
    vaut le choix par défaut."""
    from sim import complot, jauges, monnaie

    attente = monde.cour.evenements.get(maison)
    if attente is None or attente["identifiant"] != definition.identifiant:
        return
    del monde.cour.evenements[maison]
    if not complot.tient(monde, maison, definition.cause, attente):
        return
    retenu = definition.choix_de(choix)
    if retenu.cour == complot.GAGNER:
        florins = florins or complot.prix_pour_gagner(monde, maison)
        libres = monnaie.tresor_de(monde, maison)
        if complot.refus_du_choix(monde, maison, attente, retenu.cour, libres) is not None or libres < florins:
            retenu = definition.choix_de(definition.par_defaut)
    if retenu.jauges:
        jauges.deplacer_les_jauges(monde, maison, retenu.jauges, regles)
    complot.trancher(monde, maison, attente, retenu.cour, florins)


def _est_le_pretendant(monde, maison, attente) -> bool:
    """Vrai tant que l'événement nomme le prétendant d'aujourd'hui."""
    from sim import heritage

    individu = heritage.contestation_de(monde, maison)
    return individu is not None and individu.id == attente["personne"]


def appliquer_choix(monde, maison, choix, kg, regles=None, donnees=None, definitions=None, florins=0):
    """Joue le choix d'une maison : ôte l'événement, déplace les jauges, pose les modificateurs, ouvre le grenier, puis
    fait du prétendant ce qu'il dit.

    Dans cet ordre (MODELE.md, « Les événements à choix ») ; `kg` est la part du grenier
    déjà comptée au dépôt, et n'ouvre rien s'il n'est pas positif, `florins` ce que coûte
    le silence d'un prétendant (0 : compté ici). Une seconde pose du même modificateur
    renouvelle la première au lieu de s'y ajouter. Une succession dont le prétendant n'est
    plus là se clôt sans rien faire ; un choix qui ne se peut plus vaut l'exil.
    """
    from sim import jauges
    from sim.intentions import OuvrirGrenier
    regles = jauges.charger_regles() if regles is None else regles
    donnees = _modificateurs.charger_donnees() if donnees is None else donnees
    definitions = charger_evenements(modificateurs=donnees, regles=regles) if definitions is None else definitions
    de_la_cour = next((d for d in definitions.values() if d.cause in CAUSES_DE_LA_COUR and d.choix_de(choix)), None)
    if de_la_cour is not None:
        _appliquer_a_la_cour(monde, maison, de_la_cour, choix, regles, florins)
        return
    attente = monde.evenements.pop(maison, None)
    if attente is None:
        raise EvenementInvalide(f"aucun événement en attente : {maison}")
    definition = definitions[attente["identifiant"]]
    retenu = definition.choix_de(choix)
    if retenu is None:
        raise EvenementInvalide(f"choix inconnu : {choix!r}")
    if definition.cause == CAUSE_SUCCESSION:
        from sim import heritage

        if not _est_le_pretendant(monde, maison, attente):
            return
        if not heritage.tient_encore(monde, maison, retenu.pretendant, florins):
            retenu = next((c for c in definition.choix if c.pretendant == heritage.EXIL), retenu)
    if retenu.jauges:
        jauges.deplacer_les_jauges(monde, maison, retenu.jauges, regles)
    for identifiant in retenu.modificateurs:
        source = f"{SOURCE_DES_CHOIX}:{identifiant}:{maison}"
        _modificateurs.retirer(monde, source)
        _modificateurs.poser(monde, identifiant, source, {"pays": maison}, donnees)
    if kg > 0:
        OuvrirGrenier(maison, kg).appliquer(monde)
    if retenu.pretendant is not None:
        from sim import heritage

        heritage.trancher(monde, maison, retenu.pretendant, florins)


def au_mois(monde, regles=None):
    """Aux bornes de mois (`jauges.avant_le_tick`) : ferme par défaut, puis ouvre, maison par maison triée.

    1. **Fermer** : un événement ouvert depuis son délai, dont aucune réponse n'attend, se ferme
       par son choix par défaut, par la même fonction que la réponse déposée ; une succession dont
       le prétendant n'est plus là se ferme sans rien faire.
    2. **Ouvrir** : une maison sans événement en attente, qui a une cause, en reçoit un, la
       succession avant la famine. Hors de la carte, une succession se tranche aussitôt par son
       choix par défaut.
    Toutes les maisons du registre, celles que personne ne joue comprises. Un monde sans
    événement, sans famine, sans succession contestée et sans affaire de cour ne lit aucun fichier.
    Puis de même les affaires de la cour, à leur place (`_au_mois_de_la_cour`).
    """
    table = getattr(monde, "evenements", None)
    if table is None:
        return
    famille = getattr(monde, "famille", None)
    du_monde = bool(table or (famille is not None and famille.contestations)
                    or any(p.identifiant == IDENTIFIANT_FAMINE for p in monde.modificateurs))
    de_la_cour = set()
    if getattr(monde, "cour", None) is not None:
        from sim import complot
        de_la_cour = complot.maisons_a_juger(monde)
    if not (du_monde or de_la_cour):
        return
    from sim import jauges
    from sim.intentions import RepondreEvenement, IntentionRefusee, kilos_du_grenier
    regles = jauges.charger_regles() if regles is None else regles
    donnees = _modificateurs.charger_donnees()
    definitions = charger_evenements(modificateurs=donnees, regles=regles)
    par_cause = {e.cause: e for e in definitions.values()}
    ouvertes = [(par_cause[cause], lire(monde, donnees)) for cause, lire in _LECTEURS_DE_CAUSE.items() if cause in par_cause]
    # Une réponse à une affaire de cour ne retient pas la famine ou la succession de la même maison, ni l'inverse.
    reponses = [(i.maison, i.choix) for i in monde.intentions_en_attente if isinstance(i, RepondreEvenement)]
    attendent = {maison for maison, choix in reponses
                 if maison in table and definitions[table[maison]["identifiant"]].choix_de(choix)}
    t = monde.ticks_ecoules
    for maison in sorted(m.id for m in monde.maisons) if du_monde else ():
        courant = table.get(maison)
        if courant is not None:
            definition = definitions[courant["identifiant"]]
            if (definition.cause == CAUSE_SUCCESSION and maison not in attendent
                    and not _est_le_pretendant(monde, maison, courant)):
                del table[maison]
            elif t - courant["ouvert"] >= _jours_en_ticks(definition.delai_jours) and maison not in attendent:
                part = definition.choix_de(definition.par_defaut).grenier
                try:
                    kg = 0 if part is None else kilos_du_grenier(monde, maison, part)
                except IntentionRefusee:
                    kg = 0  # le choix par défaut n'est jamais refusé : sans grain à verser, il ne verse rien
                appliquer_choix(monde, maison, definition.par_defaut, kg, regles, donnees, definitions)
        if maison in table:
            continue
        for evenement, causes in ouvertes:
            lieux = causes.get(maison)
            # La fermeture qui précède a pu trancher la contestation lue au début du mois.
            if lieux is None or (evenement.cause == CAUSE_SUCCESSION and maison not in famille.contestations):
                continue
            table[maison] = {"identifiant": evenement.identifiant, "ouvert": t, "lieux": lieux}
            if evenement.cause == CAUSE_SUCCESSION:
                table[maison]["personne"] = famille.contestations[maison]["pretendant"]
                if not lieux:
                    appliquer_choix(monde, maison, evenement.par_defaut, 0, regles, donnees, definitions)
            break
    _au_mois_de_la_cour(monde, sorted(de_la_cour), reponses, regles, donnees, definitions)


def _au_mois_de_la_cour(monde, maisons, reponses, regles, donnees, definitions):
    """Les affaires de la cour, maison par maison : fermer celle dont les gens ne sont plus là, ou par défaut au bout de son
    délai, puis ouvrir la suivante (`complot.affaire_a_trancher`). Hors de la carte, elle se tranche aussitôt par le défaut."""
    from sim import complot

    par_cause, t = {e.cause: e for e in definitions.values()}, monde.ticks_ecoules
    fiches = {m.id: m for m in monde.maisons}
    for maison in maisons:
        cour = monde.cour
        attente = cour.evenements.get(maison)
        if attente is not None:
            definition = definitions[attente["identifiant"]]
            repondu = any(m == maison and definition.choix_de(c) for m, c in reponses)
            if not complot.tient(monde, maison, definition.cause, attente):
                del cour.evenements[maison]
            elif t - attente["ouvert"] >= _jours_en_ticks(definition.delai_jours) and not repondu:
                appliquer_choix(monde, maison, definition.par_defaut, 0, regles, donnees, definitions)
        if maison in cour.evenements:
            continue
        trouve = complot.affaire_a_trancher(monde, maison)
        if trouve is None or trouve[0] not in par_cause:
            continue
        cause, lue = trouve
        evenement, fiche = par_cause[cause], fiches[maison]
        lieux = [[fiche.cell_id, fiche.rang]] if fiche.cell_id in monde.cells else []
        cour.evenements[maison] = {"identifiant": evenement.identifiant, "ouvert": t, "lieux": lieux, **lue}
        derniers = cour.derniers_evenements.get(maison, {})
        cour.derniers_evenements = {**cour.derniers_evenements, maison: {**derniers, evenement.identifiant: t}}
        if not lieux:
            appliquer_choix(monde, maison, evenement.par_defaut, 0, regles, donnees, definitions)


def _prix_du_choix(choix, refus, kg, donnees) -> dict:
    return {
        "id": choix.identifiant, "nom": choix.nom, "dit": choix.dit,
        "grenier_kg": None if choix.grenier is None else max(kg, 0.0),
        "jauges": dict(choix.jauges),
        "modificateurs": [
            {"nom": d.nom, "grandeur": d.grandeur, "grandeur_nom": donnees.grandeurs[d.grandeur].nom,
             "valeur": d.valeur, "portee": d.portee, "duree_jours": d.duree_jours}
            for d in (donnees.definitions[cle] for cle in choix.modificateurs)],
        "refus": refus,
    }


def _ajouter_la_succession(monde, maison_id, document, definition, noms):
    """Qui réclame, et par choix la terre, les florins ou le prince qu'il coûterait."""
    from sim import diplomatie, famille as _famille, famille_vie, heritage
    from sim.noms import noms_depuis_monde
    from sim.registre import Releve

    individu = heritage.contestation_de(monde, maison_id)
    document["personne"] = None
    for choix in document["choix"]:
        choix.update(terre=None, florins=None, hote=None)
    if individu is None:
        return
    regles = _famille.regles_de_la_famille()
    jauges = famille_vie.regles_des_jauges()
    document["personne"] = {
        "id": individu.id, "nom": individu.nom, "age": _famille.age(individu, monde.ticks_ecoules),
        "lien": heritage.lien_au_chef(monde, maison_id, individu),
        "competences": _famille.competences(individu, monde.ticks_ecoules, jauges),
        "traits": [{"id": t, "nom": regles["traits"][t]["noms"][individu.sexe]} for t in individu.traits]}
    lecture = diplomatie.Lecture(monde)
    for choix in document["choix"]:
        action = definition.choix_de(choix["id"]).pretendant
        if action == heritage.TERRE:
            terre = heritage.terre_du_pretendant(monde, maison_id, individu.id)
            if terre is not None:
                noms = noms_depuis_monde(monde) if noms is None else noms
                releve = Releve(monde, maison_id, noms, {})  # des lieux seuls : aucun pays à nommer
                choix["terre"] = {"cell_id": terre.cell_id, "rangs": list(terre.rangs),
                                  "nom": releve.terres(terre.cell_id, terre.rangs)}
        elif action == heritage.SILENCE:
            choix["florins"] = heritage.prix_du_silence(monde, maison_id)
        else:
            hote = heritage.hote_du_pretendant(lecture, maison_id)
            if hote is not None:
                choix["hote"] = {"id": hote, "nom": heritage.nom_du_pays(monde, hote)}


def _une_personne_de_cour(monde, identifiant, regles_des_jauges) -> dict | None:
    """Qui est en cause dans une affaire de cour ; None pour qui est sorti du monde."""
    from sim import famille as _famille

    individu = _famille.famille_de(monde).personnes.get(identifiant)
    if individu is None:
        return None
    traits = _famille.regles_de_la_famille()["traits"]
    return {"id": individu.id, "nom": individu.nom, "age": _famille.age(individu, monde.ticks_ecoules),
            "competences": _famille.competences(individu, monde.ticks_ecoules, regles_des_jauges),
            "traits": [{"id": t, "nom": traits[t]["noms"][individu.sexe]} for t in individu.traits]}


def _ajouter_la_cour(monde, maison_id, document, definition, attente):
    """Les textes avec les noms, qui est en cause, et ce que coûte de le gagner."""
    from sim import complot, famille_vie

    regles = famille_vie.regles_des_jauges()
    for champ in ("nom", "dit"):
        document[champ] = dire(document[champ], attente, monde)
    for qui in _NOMS_DANS_LE_TEXTE:
        document[qui] = _une_personne_de_cour(monde, attente[qui], regles)
    for choix in document["choix"]:
        gagne = definition.choix_de(choix["id"]).cour == complot.GAGNER
        choix.update(nom=dire(choix["nom"], attente, monde, court=True), dit=dire(choix["dit"], attente, monde),
                     florins=complot.prix_pour_gagner(monde, maison_id) if gagne else None)


def document_de_l_evenement(monde, maison_id, noms=None) -> dict:
    """Pour `GET /evenement` : ce qui attend la réponse de la maison, choix par choix, avec leurs prix, leurs effets et leurs
    refus. `evenements` : tout ce qui attend, celui du monde d'abord, puis l'affaire de cour ; `evenement` : le premier, ou
    None. `noms` : les noms servis des lieux, à qui les lit déjà ; seule une succession s'en sert."""
    from sim.intentions import verifier_reponse
    document = {"maison": maison_id, "tick": monde.ticks_ecoules, "date": monde.date_simulation, "evenement": None,
                "evenements": []}
    lues = attentes(monde, maison_id)
    if not lues:
        return document
    donnees = _modificateurs.charger_donnees()
    definitions = charger_evenements(modificateurs=donnees)
    fenetre = _constantes.FENETRE_FLUX_TICKS
    for attente in lues:
        definition = definitions[attente["identifiant"]]
        echeance = attente["ouvert"] + _jours_en_ticks(definition.delai_jours)
        servi = {
            "identifiant": definition.identifiant, "nom": definition.nom, "dit": definition.dit,
            "ouvert": attente["ouvert"], "ouvert_date": _constantes.date_de_tick(attente["ouvert"]),
            "ferme_au_tick": -(-echeance // fenetre) * fenetre,  # le premier mois qui suit le délai
            "par_defaut": definition.par_defaut, "lieux": [list(lieu) for lieu in attente["lieux"]],
            "choix": [_prix_du_choix(c, *verifier_reponse(monde, maison_id, c.identifiant), donnees)
                      for c in definition.choix],
        }
        if definition.cause == CAUSE_SUCCESSION:
            _ajouter_la_succession(monde, maison_id, servi, definition, noms)
        elif definition.cause in CAUSES_DE_LA_COUR:
            _ajouter_la_cour(monde, maison_id, servi, definition, attente)
        document["evenements"].append(servi)
    document["evenement"] = document["evenements"][0]
    return document
