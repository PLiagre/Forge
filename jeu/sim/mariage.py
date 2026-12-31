"""Qui peut épouser qui (MODELE.md, « La famille ») : lu par le service aujourd'hui, par le dépôt d'un mariage ensuite.

Rien ne s'écrit ici.
"""
from sim import diplomatie as _diplomatie
from sim import famille as _famille
from sim.raisons import chaine, index_des_maisons


def foi(monde, par_id, maison) -> str | None:
    """La foi de la maison, ou celle du premier suzerain dont on la connaît : un vassal prie comme son prince."""
    religions = _diplomatie._religions()
    return next((religions[m] for m in chaine(monde, par_id, maison) if m in religions), None)


def refus_du_sujet(monde, maison, individu) -> str | None:
    """Pourquoi cette personne ne se marie pas, son âge mis à part."""
    if individu.maison != maison:
        return f"{individu.nom} n'est pas de la maison"
    if individu.mort is not None:
        return f"{individu.nom} n'est plus de ce monde"
    if individu.conjoints:
        regles = _famille.regles_de_la_famille()["mariage"]
        plusieurs = (individu.sexe == _famille.HOMME and len(individu.conjoints) < regles["epouses_au_plus"]
                     and foi(monde, index_des_maisons(monde), maison) == regles["foi_a_plusieurs_epouses"])
        if not plusieurs:
            return f"{individu.nom} a déjà un conjoint"
    return None


def _age_requis(sexe) -> int:
    return _famille.regles_de_la_famille()["ages"]["mariage_fille" if sexe == _famille.FEMME else "mariage_garcon"]


def refus_d_age(individu, tick) -> str | None:
    requis = _age_requis(individu.sexe)
    if _famille.age(individu, tick) >= requis:
        return None
    qui = "une fille" if individu.sexe == _famille.FEMME else "un garçon"
    return f"{individu.nom} est trop jeune : {qui} se marie à {requis} ans"


def refus(monde, maison, individu) -> str | None:
    return refus_du_sujet(monde, maison, individu) or refus_d_age(individu, monde.ticks_ecoules)


def _aieux(famille, individu, generations) -> set:
    """La personne et ses aïeux jusqu'à tant de générations."""
    lus, rang = {individu.id}, [individu]
    for _ in range(generations):
        parents = [i for p in rang for i in (p.pere, p.mere) if i is not None]
        lus.update(parents)
        rang = [famille.personnes[i] for i in parents]
    return lus


def trop_proches(famille, un, autre) -> bool:
    """Vrai pour la ligne directe, les frères et sœurs, les oncles et les cousins germains."""
    generations = _famille.regles_de_la_famille()["mariage"]["generations_de_parente"]
    return not _aieux(famille, un, generations).isdisjoint(_aieux(famille, autre, generations))


def partis(monde, maison, individu) -> list:
    """Les personnes à marier des autres maisons suivies, par écart d'âge ; vide si le sujet ne se marie pas.

    L'âge du sujet n'est pas jugé ici : ses partis se lisent avant qu'il ait l'âge (`refus_d_age`).
    """
    if refus_du_sujet(monde, maison, individu) is not None:
        return []
    famille, tick = _famille.famille_de(monde), monde.ticks_ecoules
    par_id = index_des_maisons(monde)
    la_sienne, institution = foi(monde, par_id, maison), par_id[maison].sorte == _famille.INSTITUTION
    chefs = {lien["personnage"] for lien in monde.chefs.values()}
    trouves = []
    for autre in famille.suivies:
        if autre == maison or la_sienne is None or foi(monde, par_id, autre) != la_sienne:
            continue
        if institution and par_id[autre].sorte == _famille.INSTITUTION:
            continue
        for candidat in _famille.vivants(monde, autre):
            if (candidat.sexe == individu.sexe or candidat.conjoints or _famille.age(candidat, tick) < _age_requis(candidat.sexe)
                    or (candidat.sexe == _famille.FEMME and candidat.id in chefs)
                    or trop_proches(famille, individu, candidat)):
                continue
            trouves.append(candidat)
    trouves.sort(key=lambda p: (abs(p.naissance - individu.naissance), p.id))
    return trouves[:_famille.regles_de_la_famille()["mariage"]["partis_au_plus"]]
