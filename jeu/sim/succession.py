"""La succession d'une maison : sa loi et l'ordre de ses héritiers, sans rien écrire (MODELE.md, « La famille »).

Un héritier est vivant, vit dans la maison et est de son sang ; un bâtard ne l'est jamais, ni sa descendance.
"""
from sim import famille as _famille
from sim import jauges as _jauges
from sim.raisons import index_des_maisons

ELECTION, APTITUDE, MALES, PARTAGE = "election", "aptitude", "males", "partage"


def loi(monde, maison) -> str:
    """La loi que la maison s'est donnée, sinon celle des sources pour une maison qu'elles nomment ; l'élection pour une
    institution, les mâles sinon."""
    famille = _famille.famille_de(monde)
    fiche = _famille.fiche_de_famille(famille, maison)
    if fiche is not None:
        return fiche["loi"]
    changee = None if famille is None else famille.lois.get(maison)
    if changee is not None:
        return changee["loi"]
    return ELECTION if index_des_maisons(monde)[maison].sorte == _famille.INSTITUTION else MALES


def _batard(individu) -> bool:
    return _famille.BATARD in individu.traits


def _homme(individu) -> bool:
    return individu.sexe == _famille.HOMME


class _Parente:
    """La parenté d'un chef, telle que les lois la parcourent."""

    def __init__(self, famille, chef, filles, index=None):
        self.famille, self.chef, self.filles = famille, chef, filles
        self.index = _famille.index_des_enfants(famille) if index is None else index

    def enfants(self, identifiant) -> list:
        """Les enfants légitimes que la loi suit : les fils d'abord, de l'aîné au plus jeune, puis les filles si elle en veut."""
        nes = [self.famille.personnes[i] for i in self.index.get(identifiant, ())]
        nes = [p for p in nes if not _batard(p)]
        return [p.id for p in nes if _homme(p)] + [p.id for p in nes if self.filles and not _homme(p)]

    def descendance(self, identifiant):
        """Chaque enfant suivi des siens : ceux d'un mort prennent son rang."""
        for enfant in self.enfants(identifiant):
            yield enfant
            yield from self.descendance(enfant)

    def fratrie(self) -> list:
        """Les frères (puis les sœurs, si la loi en veut) par le père."""
        if self.chef.pere is None:
            return []
        return [i for i in self.enfants(self.chef.pere)
                if i != self.chef.id and self.famille.personnes[i].pere == self.chef.pere]

    def plus_loin(self):
        """Les autres parents par les pères, de l'ancêtre le plus proche au plus lointain, puis par âge."""
        for ancetre in _famille.lignee_paternelle(self.famille, self.chef.id)[1:]:
            branche = [ancetre, *self.descendance(ancetre)]
            yield from sorted(branche, key=lambda i: (self.famille.personnes[i].naissance, i))

    def dans_l_ordre(self):
        yield from self.descendance(self.chef.id)
        fratrie = self.fratrie()
        if self.filles:
            yield from fratrie
            for frere in fratrie:
                yield from self.descendance(frere)
        else:
            for frere in fratrie:
                yield frere
                yield from self.descendance(frere)
        yield from self.plus_loin()

    def titre(self, individu) -> str:
        fratrie = set(self.fratrie())
        if self.chef.id in (individu.pere, individu.mere):
            return "fils"
        if individu.id in set(self.descendance(self.chef.id)):
            return "petit_enfant"
        if individu.id in fratrie:
            return "frere"
        if any(individu.id in set(self.descendance(i)) for i in fratrie):
            return "neveu"
        return "parent"


def ordre(monde, maison, regles_jauges=None, index=None, chef=None, sans=()) -> list:
    """[(id de personne, titre)], du premier héritier au dernier, chef exclu ; les titres sont ceux de `famille.toml`.
    `index` : `famille.index_des_enfants`, à qui le lit déjà. `chef` : qui le serait, pour lire l'ordre d'après lui ;
    `sans` : les identifiants qui ne seraient plus de la maison."""
    famille = _famille.famille_de(monde)
    chef = _famille.chef_de(monde, maison) if chef is None else chef
    if chef is None:
        return []
    nom = loi(monde, maison)
    if nom == ELECTION:
        return []
    regles = _famille.regles_de_la_famille()
    parente = _Parente(famille, chef, regles["lois"][nom]["filles"], index)
    ici = [p for p in _famille.vivants(monde, maison) if p.id != chef.id and p.id not in sans and not _batard(p)]
    du_sang = [p for p in sorted(ici, key=lambda p: (p.naissance, p.id)) if _famille.du_sang(famille, maison, chef, p)]
    if nom == APTITUDE:
        regles_jauges = _jauges.charger_regles() if regles_jauges is None else regles_jauges
        tick, majorite = monde.ticks_ecoules, regles["ages"]["majorite"]
        hommes = [p for p in du_sang if _homme(p)]
        majeurs = [p for p in hommes if _famille.age(p, tick) >= majorite]
        majeurs.sort(key=lambda p: (-sum(_famille.competences(p, tick, regles_jauges).values()), p.naissance, p.id))
        choisis = [p.id for p in majeurs] + [p.id for p in hommes if p not in majeurs]
    else:
        admis = {p.id for p in ici if parente.filles or _homme(p)}
        reste = [p.id for p in du_sang if p.id in admis]
        choisis = [i for i in dict.fromkeys([*parente.dans_l_ordre(), *reste]) if i in admis]
    return [(i, parente.titre(famille.personnes[i])) for i in choisis]
