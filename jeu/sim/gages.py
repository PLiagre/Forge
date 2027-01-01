"""Ce qu'un conseil coûte au prince, et ce que le pays en pense.

Chaque mois, le trésor paie chaque conseiller (`monnaie.au_mois`) là où le prince tient sa cour : une part de ce qu'un mois
ordinaire rapporte, au carré du talent de l'homme pour sa charge, que son caractère augmente ou diminue. Celui que le trésor
ne paie pas quitte le conseil. Ses qualités et ses défauts se lisent dans la loyauté des ordres (`sim.ordres`), et le vassal qui
siège estime mieux son suzerain (`sim.vassalite`).

Qui peut siéger et ce qu'il rapporte sont à `sim.conseil`. Rien ne se garde ici : tout se lit sur les charges tenues. Les
chiffres vivent dans `data/conseil.toml` (niveau 2).

Les modules qui lisent celui-ci s'importent dans ses fonctions.
"""
import functools
from pathlib import Path
from types import SimpleNamespace

from sim import conseil as _conseil
from sim import famille as _famille
from sim.lecture_toml import lire_toml

_CHEMIN = Path(__file__).parents[1] / "data" / "conseil.toml"
SOURCE = "conseil"
# Le fait que la chronique retient d'un conseiller que nul ne paie plus.
DEPART = "depart"
_TALENT_ENTIER, _AU_CARRE = 10, 2


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : champs exacts, traits et ordres qui existent."""
    from sim import ordres
    ordres.table(document, "conseil", ("gages", "traits", "vassal", "ia"))
    gages = ordres.table(document["gages"], "gages", ("des_recettes", "mois_d_avance"))
    if not 0 <= ordres.nombre(gages["des_recettes"], "gages.des_recettes", 0) <= 1:
        raise ordres.OrdreInvalide("gages.des_recettes : une part, au plus 1")
    ordres.nombre(gages["mois_d_avance"], "gages.mois_d_avance", 0)
    traits, connus = {}, _famille.regles_de_la_famille()["traits"]
    for trait, brute in document["traits"].items():
        ou = f"traits.{trait}"
        if trait not in connus:
            raise ordres.OrdreInvalide(f"{ou} : trait inconnu")
        if not ordres.table(brute, ou, (), ("gages", "loyaute")):
            raise ordres.OrdreInvalide(f"{ou} : un trait du conseil change au moins une chose")
        traits[trait] = SimpleNamespace(gages=ordres.nombre(brute.get("gages", 1), f"{ou}.gages", 0),
                                        loyaute=ordres.lire_la_loyaute(brute.get("loyaute", {}), ou))
    vassal = ordres.table(document["vassal"], "vassal", ("nom", "humeur"))
    ia = ordres.table(document["ia"], "ia", ("mois_d_avance",))
    return SimpleNamespace(
        gages=SimpleNamespace(**gages), traits=traits,
        vassal=SimpleNamespace(nom=ordres.mot(vassal["nom"], "vassal.nom"), humeur=ordres.nombre(vassal["humeur"], "vassal.humeur")),
        ia=SimpleNamespace(mois_d_avance=ordres.nombre(ia["mois_d_avance"], "ia.mois_d_avance", 0)))


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    """`data/conseil.toml`, lu une fois par processus : nul ne change ce qu'il rend."""
    return lire_regles(lire_toml(_CHEMIN))


# --- Ce qu'il demande --------------------------------------------------------------------

def recettes_du_mois(monde, maison) -> float:
    """Les recettes sur lesquelles les gages se comptent : celles d'un mois ordinaire, que la route des pièces ne change pas,
    pour qu'un homme demande le mois prochain ce qu'il demandait le jour où on l'a nommé."""
    from sim import monnaie
    return 0.0 if monnaie.monnaie_de(monde) is None else monnaie.recettes_prevues(monde, maison)


def recettes_d_un_jour(monde):
    """`recettes_du_mois`, le monde lu une fois pour toutes les maisons, et seulement si l'on en demande une : à qui juge
    plusieurs maisons sans rien écrire entre elles."""
    from sim import monnaie

    lire = functools.cache(lambda: monnaie.lire_les_recettes_prevues(monde))

    @functools.cache
    def recettes(maison) -> float:
        return 0.0 if monnaie.monnaie_de(monde) is None else lire()(maison)

    return lambda _monde, maison: recettes(maison)


def talent(monde, individu, place) -> int:
    """Sa compétence dans le domaine de la charge."""
    from sim.famille_vie import regles_des_jauges
    regles_jauges = regles_des_jauges()
    domaine = regles_jauges.points[_famille.regles_de_la_famille()["conseil"][place]["reserve"]]["domaine"]
    return _famille.competences(individu, monde.ticks_ecoules, regles_jauges)[domaine]


def ce_que_vaut_son_caractere(individu) -> float:
    """Par combien ses qualités et ses défauts multiplient ce qu'il demande."""
    facteur, traits = 1, charger_regles().traits
    for trait in individu.traits:
        facteur *= traits[trait].gages if trait in traits else 1
    return facteur


def gages(monde, individu, place, recettes) -> float:
    """Les pièces qu'il demande par mois à un prince qui a ces recettes."""
    part = charger_regles().gages.des_recettes * (talent(monde, individu, place) / _TALENT_ENTIER) ** _AU_CARRE
    return recettes * part * ce_que_vaut_son_caractere(individu)


def du_mois(monde, maison, recettes=None) -> float:
    """Ce que le conseil de la maison lui coûte par mois."""
    tenues = _conseil.titulaires(monde, maison)
    if not tenues:
        return 0.0
    recettes = recettes_du_mois(monde, maison) if recettes is None else recettes
    return sum(gages(monde, individu, place, recettes) for place, individu in tenues.items())


def refus_faute_de_gages(monde, maison, individu, place) -> str | None:
    """Pourquoi la maison ne peut pas payer cet homme à cette charge ; None quand elle le peut, ou sans monnaie."""
    from sim import intentions, monnaie
    if monnaie.monnaie_de(monde) is None:
        return None
    voulues = charger_regles().gages.mois_d_avance * gages(monde, individu, place, recettes_du_mois(monde, maison))
    libres = intentions.pieces_libres(monde, maison)
    return None if voulues <= max(0.0, libres) else monnaie.refus_faute_de_pieces(voulues, libres)


def payer_les_conseils(monde, etat, engagees) -> None:
    """Chaque prince paie son conseil à sa cour, sur ce que ses gestes déjà déposés laissent libre. Celui qu'il ne peut pas
    payer en entier s'en va, sans rien prendre."""
    from sim import famille_vie, monnaie
    famille = _famille.famille_de(monde)
    if famille is None:
        return
    par_id, recettes = famille_vie.index_du_registre(monde), functools.cache(monnaie.lire_les_recettes_prevues(monde))
    for maison in sorted(famille.conseils):
        fiche, tenues = par_id.get(maison), _conseil.titulaires(monde, maison)
        lieu = None if fiche is None or not tenues else monnaie._lieu_de_depense(monde, fiche)
        if lieu is None:
            continue
        for place, individu in tenues.items():
            du = gages(monde, individu, place, recettes(maison))
            if du <= max(0.0, etat.tresors.get(maison, 0.0) - engagees.get(maison, 0)):
                monnaie.payer(monde, maison, du, monnaie.GAGES, *lieu)
            else:
                _conseil.quitter(famille, individu.id)
                # Le nom reste au fait : un petit seigneur mort sort du monde.
                famille_vie._noter(famille, monde.ticks_ecoules, DEPART, maison, individu.id, place=place, nom=individu.nom)


# --- Ce qu'on en pense -------------------------------------------------------------------

def loyaute_d_un_conseiller(individu) -> dict:
    """ordre du pays → les points que son caractère y ajoute."""
    from sim.ordres import sommer
    traits = charger_regles().traits
    return {ordre: points for ordre, points in sommer(traits[t].loyaute for t in individu.traits if t in traits).items() if points}


def raisons(monde, maison, ordre) -> list:
    """Ce qu'un ordre pense de chaque conseiller du prince, au nom de sa charge."""
    from sim.vassalite import _raison
    places = _famille.regles_de_la_famille()["conseil"]
    return [_raison(f"{SOURCE}:{place}", f"Votre {places[place]['nom'].lower()}", loyaute_d_un_conseiller(individu).get(ordre, 0))
            for place, individu in _conseil.titulaires(monde, maison).items()]


def siege(monde, vassal, suzerain) -> bool:
    """Vrai quand le chef de ce vassal tient une charge au conseil de son suzerain."""
    return any(individu.maison == vassal for individu in _conseil.titulaires(monde, suzerain).values())
