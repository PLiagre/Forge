"""Les gestes d'une maison envers les siens : confier l'éducation d'un enfant, donner une charge au conseil, proposer un
mariage et y répondre, changer sa loi de succession, mettre le chef à la tête d'une armée et l'en retirer.

`verifier` juge une intention sans rien écrire : le dépôt, l'écran et l'IA la jugent à l'identique. Un enfant redonné à un
autre tuteur, une charge à un autre titulaire, ou un autre ordre au chef pour la même armée, avant le tick remplace le
geste qui attend. Chaque geste s'applique au tick suivant. Les règles du conseil sont dans `sim.conseil` ; celles du
mariage dans `sim.mariage`, lu dans les fonctions : il lit la diplomatie, qui se lit d'après ce module ; de même la loi,
dans `sim.heritage`, et les armées, dans `sim.guerre`.
"""
from dataclasses import dataclass, replace

from sim import conseil as _conseil
from sim import famille as _famille
from sim.raisons import index_des_maisons

CONFIER_L_EDUCATION = "confier_l_education"
PROPOSER_UN_MARIAGE = "proposer_un_mariage"
REPONDRE_A_UN_MARIAGE = "repondre_a_un_mariage"
NOMMER_AU_CONSEIL = "nommer_au_conseil"
CHANGER_LA_LOI = "changer_la_loi"
MENER_L_ARMEE = "mener_l_armee"

CHAMPS = {
    # `tuteur` : la personne qui élèvera l'enfant, ou null pour le rendre à ses parents.
    CONFIER_L_EDUCATION: ("type", "maison", "personne", "tuteur"),
    # `parti` : une personne, ou « petit:<maison> » ; `dot` : null, ou un seul de florins, grain_kg, cell.
    PROPOSER_UN_MARIAGE: ("type", "maison", "personne", "parti", "dot"),
    REPONDRE_A_UN_MARIAGE: ("type", "maison", "demande", "accepte"),
    # `personne` : qui prend la charge, ou null pour la reprendre.
    NOMMER_AU_CONSEIL: ("type", "maison", "place", "personne"),
    CHANGER_LA_LOI: ("type", "maison", "loi"),
    # `mene` : vrai, le chef en prend la tête ; faux, il rentre.
    MENER_L_ARMEE: ("type", "maison", "armee", "mene"),
}


@dataclass(frozen=True)
class ConfierLEducation:
    maison: str
    personne: str
    tuteur: str | None

    def appliquer(self, monde):
        """Sans effet si, depuis le dépôt, l'enfant ou le tuteur est mort ou l'enfant devenu majeur."""
        famille, majorite = _famille.famille_de(monde), _famille.regles_de_la_famille()["ages"]["majorite"]
        enfant, tuteur = famille.personnes.get(self.personne), famille.personnes.get(self.tuteur)
        if (enfant is None or enfant.mort is not None or _famille.age(enfant, monde.ticks_ecoules) >= majorite
                or (self.tuteur is not None and (tuteur is None or tuteur.mort is not None))):
            return
        _famille.ecrire(famille, replace(enfant, tuteur=self.tuteur))


@dataclass(frozen=True)
class NommerAuConseil:
    maison: str
    place: str
    personne: str | None

    def appliquer(self, monde):
        _conseil.nommer(monde, self.maison, self.place, self.personne)


@dataclass(frozen=True)
class ChangerLaLoi:
    maison: str
    loi: str

    def appliquer(self, monde):
        from sim import heritage
        heritage.changer_la_loi(monde, self.maison, self.loi)


@dataclass(frozen=True)
class ProposerUnMariage:
    """`florins` et `kg` : ce que la maison qui propose donne en dot, engagé jusqu'au tick."""

    maison: str
    personne: str
    parti: str
    dot: dict | None
    florins: int = 0
    kg: float = 0.0

    def appliquer(self, monde):
        from sim import mariage
        mariage.proposer(monde, self.maison, self.personne, self.parti, self.dot)


@dataclass(frozen=True)
class RepondreAUnMariage:
    """`florins` et `kg` : ce que le oui donne en dot, quand c'est la maison qui répond qui paie."""

    maison: str
    demande: int
    accepte: bool
    florins: int = 0
    kg: float = 0.0

    def appliquer(self, monde):
        from sim import mariage
        mariage.repondre(monde, self.maison, self.demande, self.accepte)


@dataclass(frozen=True)
class MenerLArmee:
    """`chef` : celui qui l'était au dépôt ; son héritier ne prend pas l'armée à sa place."""

    maison: str
    armee: int
    mene: bool
    chef: str

    def appliquer(self, monde):
        """Sans effet si, depuis le dépôt, le chef a changé ou le geste serait refusé."""
        famille, chef = _famille.famille_de(monde), _famille.chef_de(monde, self.maison)
        if chef.id != self.chef or refus_de_mener(monde, self.maison, self.armee, self.mene, en_attente=False) is not None:
            return
        if self.mene:
            famille.meneurs[self.armee] = chef.id
        else:
            del famille.meneurs[self.armee]


def _menees(monde, maison, chef, en_attente) -> set:
    """Les armées que le chef mène, les gestes en attente compris avec `en_attente`."""
    menees = {armee for armee, meneur in _famille.famille_de(monde).meneurs.items() if meneur == chef.id}
    if en_attente:
        for geste in monde.intentions_en_attente:
            if isinstance(geste, MenerLArmee) and geste.maison == maison:
                (menees.add if geste.mene else menees.discard)(geste.armee)
    return menees


def refus_de_mener(monde, maison, armee, mene, en_attente=True) -> str | None:
    """Pourquoi le chef de la maison ne peut pas prendre la tête de cette armée (`mene`), ou la quitter : le dépôt,
    l'écran et l'IA le jugent à l'identique."""
    from sim import guerre
    from sim.famille_vie import index_du_registre

    par_id = index_du_registre(monde)
    if not isinstance(maison, str) or maison not in par_id:
        return f"maison inconnue ou mal formée : {maison!r}"
    famille, chef = _famille.famille_de(monde), _famille.chef_de(monde, maison)
    if famille is None or chef is None:
        return "cette maison n'a pas de chef"
    if not isinstance(mene, bool):
        return f"mene : vrai ou faux attendu, reçu {mene!r}"
    trouvee, refus = guerre._armee(monde, maison, armee)
    if refus is not None:
        return refus
    menees = _menees(monde, maison, chef, en_attente)
    if not mene:
        return None if armee in menees else f"{chef.nom} ne mène pas cette armée"
    regles = _famille.regles_de_la_famille()
    if _famille.age(chef, monde.ticks_ecoules) < regles["ages"]["majorite"]:
        return f"{chef.nom} n'a pas sa majorité"
    if chef.mal is not None:
        return f"{chef.nom} est malade : {regles['maux'][chef.mal]['nom'].lower()}"
    if armee in menees:
        return f"{chef.nom} mène déjà cette armée"
    if menees:
        return f"{chef.nom} mène déjà une autre armée"
    if trouvee.cell_id != par_id[maison].cell_id:
        return f"cette armée n'est pas au siège de la maison : {chef.nom} ne peut en prendre la tête que là"
    return None


def tuteurs_deposes(monde) -> dict:
    """enfant → le tuteur que les gestes en attente lui donneront."""
    return {i.personne: i.tuteur for i in monde.intentions_en_attente if isinstance(i, ConfierLEducation)}


def nominations_deposees(monde) -> dict:
    """(maison, place) → le titulaire que les gestes en attente lui donneront, None pour une charge reprise."""
    return {(i.maison, i.place): i.personne for i in monde.intentions_en_attente if isinstance(i, NommerAuConseil)}


def _confies(monde) -> dict:
    """enfant vivant → son tuteur, les gestes en attente compris."""
    confies = {p.id: p.tuteur for p in _famille.famille_de(monde).personnes.values()
               if p.tuteur is not None and p.mort is None}
    return confies | tuteurs_deposes(monde)


def a_portee(monde, maison) -> dict:
    """id → personne qui peut élever un enfant de la maison ou siéger à son conseil : ses majeurs, et les chefs majeurs de
    ses vassaux directs."""
    tick, majorite = monde.ticks_ecoules, _famille.regles_de_la_famille()["ages"]["majorite"]
    from sim.famille_vie import vassaux_directs

    chefs = (_famille.chef_de(monde, m.id) for m in vassaux_directs(monde, maison))
    return {p.id: p for p in (*_famille.vivants(monde, maison), *(c for c in chefs if c is not None))
            if p.mort is None and _famille.age(p, tick) >= majorite}


def tuteurs_possibles(monde, maison, regles_jauges) -> list:
    """`[(personne, élèves)]` de ceux à qui la maison peut confier un enfant de plus, les plus compétents d'abord."""
    if _famille.chef_de(monde, maison) is None:
        return []
    au_plus = _famille.regles_de_la_famille()["education"]["eleves_au_plus"]
    eleves = list(_confies(monde).values())
    libres = [p for p in a_portee(monde, maison).values() if eleves.count(p.id) < au_plus]
    libres.sort(key=lambda p: (-sum(_famille.competences(p, monde.ticks_ecoules, regles_jauges).values()), p.naissance, p.id))
    return [(p, eleves.count(p.id)) for p in libres]


def _refus(monde, maison, identifiant, choisi) -> str | None:
    famille = _famille.famille_de(monde)
    if not isinstance(maison, str) or maison not in index_des_maisons(monde):
        return f"maison inconnue ou mal formée : {maison!r}"
    if famille is None or _famille.chef_de(monde, maison) is None:
        return f"maison sans chef : {maison}"
    regles, tick = _famille.regles_de_la_famille(), monde.ticks_ecoules
    majorite = regles["ages"]["majorite"]
    enfant = famille.personnes.get(identifiant) if isinstance(identifiant, str) else None
    if enfant is None or enfant.maison != maison or enfant.mort is not None:
        return "cette personne n'est pas un enfant de la maison"
    if _famille.age(enfant, tick) >= majorite:
        return f"{enfant.nom} a déjà sa majorité"
    confies = _confies(monde)
    if choisi is None:
        return f"{enfant.nom} est déjà élevé par les siens" if confies.get(identifiant) is None else None
    tuteur = famille.personnes.get(choisi) if isinstance(choisi, str) else None
    if tuteur is None:
        return f"tuteur inconnu : {choisi!r}"
    if tuteur.mort is not None:
        return f"{tuteur.nom} n'est plus de ce monde"
    if _famille.age(tuteur, tick) < majorite:
        return f"{tuteur.nom} est lui-même mineur"
    if tuteur.id not in a_portee(monde, maison):
        return f"{tuteur.nom} n'est pas à portée : ni de la maison, ni chef d'un de ses vassaux"
    if confies.get(identifiant) == tuteur.id:
        return f"{tuteur.nom} élève déjà {enfant.nom}"
    au_plus = regles["education"]["eleves_au_plus"]
    if sum(t == tuteur.id for enfant_confie, t in confies.items() if enfant_confie != identifiant) >= au_plus:
        return f"{tuteur.nom} élève déjà {au_plus} enfants"
    return None


def _verifier_un_mariage(monde, intention) -> tuple:
    from sim import mariage

    maison = intention["maison"]
    if intention["type"] == PROPOSER_UN_MARIAGE:
        personne, parti, dot = intention["personne"], intention["parti"], intention["dot"]
        refus, florins, kg = mariage.verifier_proposition(monde, maison, personne, parti, dot)
        if refus is not None:
            return refus, None
        return None, ProposerUnMariage(maison, personne, parti, None if dot is None else dict(dot), florins, kg)
    demande, accepte = intention["demande"], intention["accepte"]
    if not isinstance(accepte, bool):
        return f"accepte : vrai ou faux attendu, reçu {accepte!r}", None
    refus, florins, kg = mariage.verifier_reponse(monde, maison, demande, accepte)
    return refus, None if refus is not None else RepondreAUnMariage(maison, demande, accepte, florins, kg)


def refus_de_changer_la_loi(monde, maison, loi) -> str | None:
    """Pourquoi la maison ne peut pas changer maintenant de loi, ce qu'elle a déjà déposé pour le tick compris : le dépôt,
    l'écran et l'IA le jugent à l'identique."""
    from sim import heritage, intentions, jauges

    refus = heritage.refus_de_la_loi(monde, maison, loi)
    if refus is not None:
        return refus
    if any(isinstance(g, ChangerLaLoi) and g.maison == maison for g in monde.intentions_en_attente):
        return "votre loi change déjà demain"
    regles = jauges.charger_regles()
    geste_de_jauge = [g.geste for g in intentions.gestes_de_diplomatie(monde, maison, intentions.DepenserJauge)]
    ameliorations = [g.cell_id for g in intentions.gestes_de_diplomatie(monde, maison, intentions.AmeliorerUneProvince)]
    libre = (jauges.etat(monde, maison, regles)[heritage.PLUME]
             - sum(regles.gestes[g]["cout"].get(heritage.PLUME, 0) for g in geste_de_jauge)
             - jauges._cout_des_ameliorations(monde, regles, ameliorations))
    cout = heritage.plume_de_la_loi()
    return None if libre >= cout else jauges.refus_faute_de_points(regles, heritage.PLUME, cout, libre)


def verifier(monde, intention) -> tuple:
    """`(refus, geste)` d'une intention de la maisonnée, ses champs déjà lus."""
    if intention["type"] == MENER_L_ARMEE:
        maison, armee, mene = intention["maison"], intention["armee"], intention["mene"]
        refus = refus_de_mener(monde, maison, armee, mene)
        return refus, None if refus is not None else MenerLArmee(maison, armee, mene,
                                                                 _famille.chef_de(monde, maison).id)
    if intention["type"] == CHANGER_LA_LOI:
        maison, loi = intention["maison"], intention["loi"]
        refus = refus_de_changer_la_loi(monde, maison, loi)
        return refus, None if refus is not None else ChangerLaLoi(maison, loi)
    if intention["type"] == NOMMER_AU_CONSEIL:
        maison, place, personne = intention["maison"], intention["place"], intention["personne"]
        refus = _conseil.refus(monde, maison, place, personne)
        return refus, None if refus is not None else NommerAuConseil(maison, place, personne)
    if intention["type"] != CONFIER_L_EDUCATION:
        return _verifier_un_mariage(monde, intention)
    maison, personne, tuteur = intention["maison"], intention["personne"], intention["tuteur"]
    refus = _refus(monde, maison, personne, tuteur)
    return refus, None if refus is not None else ConfierLEducation(maison, personne, tuteur)


def _remplace(geste, precedent) -> bool:
    """Un geste redonné avant le tick pour le même enfant, la même charge ou la même armée remplace celui qui attend."""
    if isinstance(geste, MenerLArmee):
        return isinstance(precedent, MenerLArmee) and (precedent.maison, precedent.armee) == (geste.maison, geste.armee)
    if isinstance(geste, ConfierLEducation):
        return isinstance(precedent, ConfierLEducation) and precedent.personne == geste.personne
    return (isinstance(geste, NommerAuConseil) and isinstance(precedent, NommerAuConseil)
            and (precedent.maison, precedent.place) == (geste.maison, geste.place))


def deposer(monde, intention) -> tuple:
    """`(refus, geste)` : le geste jugé, puis mis en attente s'il n'est pas refusé."""
    refus, geste = verifier(monde, intention)
    if refus is not None:
        return refus, None
    for rang, precedent in enumerate(monde.intentions_en_attente):
        if _remplace(geste, precedent):
            monde.intentions_en_attente[rang] = geste
            return None, geste
    monde.intentions_en_attente.append(geste)
    return None, geste
