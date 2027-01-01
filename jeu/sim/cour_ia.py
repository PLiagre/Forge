"""Ce que l'IA fait de sa cour, par les intentions du joueur : au jour du mois d'une maison, au plus un geste envers qui
gronde contre qui gouverne (`data/cour.toml`, `ia`).

`sim.famille_ia` l'appelle, après le geste du mois de la maison.
"""
from sim import cour as _cour
from sim import famille as _famille
from sim import gestes_de_la_cour as _gestes

REGLE_DU_DON = "un_don_a_qui_gronde"
REGLE_DE_LA_PROMESSE = "une_promesse_a_qui_gronde"


def _amers(lecture) -> list:
    """`[(personne, opinion)]` de ceux qui pensent trop de mal de qui gouverne : l'ambitieux d'abord, puis le mieux placé
    pour hériter, puis le plus amer."""
    chef, seuil = lecture.gouvernant, lecture.regles.ia["amer"]
    lus = [(p, lecture.opinion(p.id, chef.id)) for p in lecture.gens if p.id != chef.id]
    lus = [(p, opinion) for p, opinion in lus if opinion <= seuil]
    if not lus:
        return []
    rangs = {identifiant: rang for rang, identifiant in enumerate(lecture.ordre)}
    return sorted(lus, key=lambda lu: (_cour.AMBITIEUX not in lu[0].traits, rangs.get(lu[0].id, len(rangs)), lu[1], lu[0].id))


def decider(monde, maison, libres, index=None) -> tuple | None:
    """`(intention, raison)` du geste de la maison envers sa cour, ou None. `libres` : les pièces que ses autres gestes du
    jour ne prennent pas ; `index` : `famille.index_des_enfants`, à qui le lit déjà."""
    if _cour.cour_de(monde) is None or _famille.chef_de(monde, maison) is None:
        return None
    lecture = _cour.Lecture(monde, maison, index)
    regles = lecture.regles.ia
    if not set(lecture.gouvernant.traits).isdisjoint(regles["neglige"]):
        return None
    for individu, opinion in _amers(lecture):
        voulus = []
        if libres >= regles["dons_au_tresor"] * _gestes.prix_d_un_don(monde, maison):
            voulus.append(({"type": _gestes.FAIRE_UN_DON, "maison": maison, "personne": individu.id}, REGLE_DU_DON))
        charge_vide = any(place not in lecture.conseil for place in _famille.regles_de_la_famille()["conseil"])
        for quoi in (_cour.UNE_CHARGE, _cour.UN_MARIAGE) if charge_vide else (_cour.UN_MARIAGE,):
            voulus.append(({"type": _gestes.PROMETTRE, "maison": maison, "personne": individu.id, "quoi": quoi},
                           REGLE_DE_LA_PROMESSE))
        for intention, regle in voulus:
            if _gestes.verifier(monde, intention)[0] is None:
                return intention, {"regle": regle, "opinion": opinion}
    return None
