"""Rangement réversible en foyers et répartition des habitants par métier."""

from dataclasses import dataclass

import sim.constants as _constantes


class FoyersInvalides(ValueError):
    """Un compte, une taille ou une déclaration de métiers est incohérent."""


def besoin_bras(km2_cultives):
    """Bras demandés par une surface cultivée ; la constante est relue à chaque appel."""
    return km2_cultives * _constantes.BRAS_AUX_CHAMPS_PAR_KM2


def facteur_bras(metiers, km2_cultives):
    """Part de récolte permise par les paysans ; métiers non calculés inchangés."""
    requis = besoin_bras(km2_cultives)
    if metiers == -1 or requis == 0:
        return 1.0
    return min(1.0, metiers.get(_constantes.METIER_PAYSANS, 0) / requis)


def _entier(valeur, nom, minimum=0):
    if type(valeur) is not int or valeur < minimum:
        raise FoyersInvalides(f"{nom} doit être un entier ≥ {minimum}, reçu : {valeur!r}")


def valider_metiers(habitants_par_metier):
    """Refuse les métiers sans nom ou sans personne entière positive."""
    for metier, personnes in habitants_par_metier.items():
        if not isinstance(metier, str) or not metier.strip():
            raise FoyersInvalides("Le nom du métier manque ou est vide")
        # Le message du refus ne se compose que pour un compte refusé.
        if type(personnes) is not int or personnes < 1:
            _entier(personnes, f"Compte du métier {metier!r}", minimum=1)


def metiers_d_amorcage(population, gisements):
    """Amorçage A : les mineurs suivent les gisements, les autres sont paysans."""
    _entier(population, "Population")
    mineurs = int(population * _constantes.part_miniere_de(
        gisements, _constantes.facteurs_richesse_extraction()
    ))
    return {metier: n for metier, n in (
        (_constantes.METIER_MINEURS, mineurs),
        (_constantes.METIER_PAYSANS, population - mineurs),
    ) if n > 0}


@dataclass(frozen=True)
class Foyers:
    taille: int
    complets: int
    dernier: int

    def __post_init__(self):
        _entier(self.taille, "taille du foyer", minimum=1)
        _entier(self.complets, "Nombre de foyers complets")
        _entier(self.dernier, "Personnes du dernier foyer")
        if self.dernier >= self.taille:
            raise FoyersInvalides("Le dernier foyer doit être plus petit que la taille")

    @property
    def nombre(self):
        return self.complets + (1 if self.dernier > 0 else 0)


def ranger_en_foyers(personnes):
    """Relit la taille constante et conserve l'éventuel foyer incomplet."""
    _entier(personnes, "Nombre de personnes")
    taille = _constantes.TAILLE_FOYER
    _entier(taille, "taille du foyer", minimum=1)
    complets, dernier = divmod(personnes, taille)
    return Foyers(taille, complets, dernier)


def nombre_de_foyers(personnes) -> int:
    """`ranger_en_foyers(personnes).nombre`, sans les ranger."""
    _entier(personnes, "Nombre de personnes")
    taille = _constantes.TAILLE_FOYER
    _entier(taille, "taille du foyer", minimum=1)
    complets, dernier = divmod(personnes, taille)
    return complets + 1 if dernier else complets


def rendre_les_personnes(foyers):
    """Désagrège sans perdre les personnes du dernier foyer."""
    return foyers.complets * foyers.taille + foyers.dernier


def repartir(habitants_par_metier, population):
    """Répartit en entiers ; le métier majoritaire reçoit tout le reste."""
    _entier(population, "Population")
    valider_metiers(habitants_par_metier)
    somme = sum(habitants_par_metier.values())
    if population == somme:
        return dict(habitants_par_metier)
    if not habitants_par_metier:
        return {_constantes.METIER_PAYSANS: population} if population else {}
    parts = {metier: population * n // somme
             for metier, n in habitants_par_metier.items()}
    majoritaire = min(habitants_par_metier,
                      key=lambda metier: (-habitants_par_metier[metier], metier))
    parts[majoritaire] += population - sum(parts.values())
    return {metier: n for metier, n in parts.items() if n > 0}


def au_prorata(n, habitants_par_metier):
    """Parts entières, puis une personne aux plus forts restes. Somme exacte `n`."""
    _entier(n, "Nombre de personnes")
    if n == 0:
        return {}
    somme = sum(habitants_par_metier.values()) if habitants_par_metier else 0
    if somme <= 0:
        raise FoyersInvalides("Aucun métier pour répartir des personnes")
    if len(habitants_par_metier) == 1:
        # Un seul métier prend tout : ni division ni reste.
        return dict.fromkeys(habitants_par_metier, n)
    parts = {}
    for metier, compte in habitants_par_metier.items():
        quotient = n * compte // somme
        if quotient > 0:
            parts[metier] = quotient
    restant = n - sum(parts.values())
    if not restant:
        return parts
    ordre = sorted(
        habitants_par_metier,
        key=lambda metier: (-(n * habitants_par_metier[metier] % somme), metier),
    )
    for metier in ordre[:restant]:
        parts[metier] = parts.get(metier, 0) + 1
    return parts


def retirer(habitants_par_metier, n):
    """Retire `n` personnes au prorata. Un métier tombé à zéro disparaît."""
    _entier(n, "Retrait")
    if n == 0:
        return dict(habitants_par_metier)
    somme = sum(habitants_par_metier.values())
    if n > somme:
        raise FoyersInvalides(f"Retrait de {n} supérieur à la somme {somme}")
    if len(habitants_par_metier) == 1:
        # Un seul métier perd tout : la part que rendrait `au_prorata`.
        return {metier: compte - n for metier, compte in habitants_par_metier.items() if compte > n}
    parts = au_prorata(n, habitants_par_metier)
    return {
        metier: compte - parts.get(metier, 0)
        for metier, compte in habitants_par_metier.items()
        if compte > parts.get(metier, 0)
    }


def ajouter(habitants_par_metier, n):
    """Ajoute `n` personnes au prorata. Sans métier, ce sont des paysans."""
    _entier(n, "Ajout")
    if n == 0:
        return dict(habitants_par_metier)
    if not habitants_par_metier:
        return {_constantes.METIER_PAYSANS: n}
    if len(habitants_par_metier) == 1:
        # Un seul métier prend tout : la part que rendrait `au_prorata`.
        return {metier: compte + n for metier, compte in habitants_par_metier.items()}
    resultat = dict(habitants_par_metier)
    for metier, part in au_prorata(n, habitants_par_metier).items():
        resultat[metier] = resultat[metier] + part
    return resultat
