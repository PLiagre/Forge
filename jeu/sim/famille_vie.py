"""La vie des personnes, mois par mois : les maux, les morts, les naissances, l'éducation et la succession d'un chef
(MODELE.md, « La famille »).

`avancer` se joue chaque jour, hors du tick (`jauges.avant_le_tick`), et ne joue que les maisons dont c'est le jour du
mois. Tout son hasard vient de `famille.tirage` et de `World.graine_de_la_famille`, jamais du générateur du monde : un
enfant qui naît ne change pas la récolte.

Une personne ne se mute jamais : elle se remplace par `famille.ecrire`.
"""
import functools
import re
import zlib
from dataclasses import replace

import sim.constants as _constantes
from sim import conseil as _conseil
from sim import famille as _famille
from sim import jauges as _jauges
from sim import succession as _succession
from sim.noms import charger_noms
from sim.peste import foyer_actif

NAISSANCE, MORT, SUCCESSION, MAJORITE, MORT_NE = "naissance", "mort", "succession", "majorite", "mort_ne"
BLESSURE = "blessure"
TUE, BLESSE = "tue", "blesse"  # le sort d'un chef après une bataille
FONDATEUR, LOINTAIN, ELU, FILS = "fondateur", "lointain", "elu", "fils"
DU_JEU = "jeu"  # l'origine d'une personne que la partie a fait naître ou paraître
# Ce qui suit le prénom d'un petit seigneur, et de son enfant tant qu'il ne l'est pas.
SEIGNEUR, _FILS_DU_SEIGNEUR = ", seigneur ", ", fils du seigneur "
_PLAUSIBLE = "plausible"  # la sorte d'un petit seigneur au registre
_PREMIER = "Ier"
_ROMAINS = (("L", 50), ("XL", 40), ("X", 10), ("IX", 9), ("V", 5), ("IV", 4), ("I", 1))
_NUMERO = rf"({_PREMIER}|[IVXL]+)(?!\w)"


@functools.lru_cache(maxsize=None)
def regles_des_jauges():
    """Les bornes et les domaines des compétences, lus une fois : la vie les relit pour chaque enfant."""
    return _jauges.charger_regles()


@functools.lru_cache(maxsize=None)
def _noms():
    return charger_noms()


def _ticks(annees) -> int:
    return annees * _constantes.CALENDAR_DAYS_PER_YEAR // _constantes.TICK_DURATION_DAYS


def _mois_par_an() -> int:
    return _constantes.CALENDAR_DAYS_PER_YEAR // (_constantes.FENETRE_FLUX_TICKS * _constantes.TICK_DURATION_DAYS)


def _registre(monde) -> tuple:
    """`(registre, id → fiche, suzerain → ses vassaux directs, fiches par jour du mois)`, gardés au monde avec le registre
    dont ils sortent."""
    garde = vars(monde).get("_maisons_par_jour")
    if garde is None or garde[0] is not monde.maisons:
        jours, vassaux = [[] for _ in range(_constantes.FENETRE_FLUX_TICKS)], {}
        for fiche in sorted(monde.maisons, key=lambda m: m.id):
            jours[zlib.crc32(fiche.id.encode("utf-8")) % _constantes.FENETRE_FLUX_TICKS].append(fiche)
        for fiche in monde.maisons:
            if fiche.suzerain is not None:
                vassaux.setdefault(fiche.suzerain, []).append(fiche)
        garde = vars(monde)["_maisons_par_jour"] = (monde.maisons, {m.id: m for m in monde.maisons}, vassaux, jours)
    return garde


def fiches_du_jour(monde) -> list:
    """Les maisons dont c'est le jour du mois, par identifiant (le même jour que leur part, `ia._jour_de_la_part`)."""
    return _registre(monde)[-1][monde.ticks_ecoules % _constantes.FENETRE_FLUX_TICKS]


def index_du_registre(monde) -> dict:
    """`raisons.index_des_maisons`, gardé avec le registre."""
    return _registre(monde)[1]


def vassaux_directs(monde, maison) -> list:
    """Les fiches des vassaux directs de la maison, dans l'ordre du registre."""
    _maisons, _par_id, vassaux, _jours = _registre(monde)
    return vassaux.get(maison, [])


# ---------- Le hasard ----------

def _tirage(monde, *cles) -> float:
    return _famille.tirage(monde.graine_de_la_famille, *cles)


def _entre(monde, bornes, *cles) -> int:
    """Un entier tiré d'une borne à l'autre, comprises."""
    bas, haut = bornes
    return bas + int(_tirage(monde, *cles) * (haut - bas + 1))


def _choisir(monde, choix, *cles):
    return choix[int(_tirage(monde, *cles) * len(choix))]


def _tranche(bornes, age) -> int:
    """Le rang de la première borne au-dessus de cet âge ; la dernière au-delà."""
    return next((rang for rang, borne in enumerate(bornes) if age < borne), len(bornes) - 1)


# ---------- La santé ----------

def _maux_de(age, regles) -> list:
    """Les maux qui viennent d'eux-mêmes à cet âge, dans l'ordre des données."""
    return [(nom, mal) for nom, mal in regles["maux"].items() if mal["poids"] and mal["ages"][0] <= age <= mal["ages"][-1]]


_DERNIERES_CHANCES = {}  # âge → chance d'un corps ordinaire, pour les dernières règles lues, jugées par identité


def _chance_ordinaire(age, regles) -> float:
    garde = _DERNIERES_CHANCES.get("regles")
    if garde is None or garde[0] is not regles:
        garde = _DERNIERES_CHANCES["regles"] = (regles, {})
    chances = garde[1]
    if age not in chances:
        vie, maux = regles["vie"], _maux_de(age, regles)
        par_mois = vie["meurent_par_an"][_tranche(vie["jusqu_a"], age)] / _mois_par_an()
        poids = sum(mal["poids"] for _nom, mal in maux)
        issue = sum(mal["poids"] * mal["mort"] / (mal["mort"] + mal["guerison"]) for _nom, mal in maux if mal["mort"])
        chances[age] = par_mois * poids / issue if issue else 0
    return chances[age]


def chance_de_mal(age, traits, regles) -> float:
    """La chance de tomber malade en un mois : la mortalité de la table, rapportée à la part des malades de cet âge
    qu'un mal finit par tuer."""
    chance = _chance_ordinaire(age, regles)
    for trait in traits:
        chance *= regles["traits"][trait].get("mortalite", 1)
    return min(1, chance)


def tirer_le_mal(age, hasard, regles) -> str:
    maux = _maux_de(age, regles)
    reste = hasard * sum(mal["poids"] for _nom, mal in maux)
    for nom, mal in maux:
        reste -= mal["poids"]
        if reste < 0:
            return nom
    return maux[-1][0]


def mois_de_sante(mal, age, traits, tirer, regles) -> tuple:
    """`(meurt, mal)` d'une personne après un mois ; `tirer(mot)` rend un tirage dans [0, 1[. Un malade meurt, guérit ou
    reste malade d'un seul tirage ; un bien portant peut tomber malade."""
    if mal is not None:
        fiche, issue = regles["maux"][mal], tirer("issue")
        if issue < fiche["mort"]:
            return True, mal
        return False, None if issue < fiche["mort"] + fiche["guerison"] else mal
    if tirer("sante") >= chance_de_mal(age, traits, regles):
        return False, None
    return False, tirer_le_mal(age, tirer("mal"), regles)


def _soigner(monde, identifiant, peste, regles):
    """Le mois d'une personne : son mal, la peste de son siège, et sa mort s'il l'emporte."""
    famille, tick = _famille.famille_de(monde), monde.ticks_ecoules
    individu = famille.personnes[identifiant]
    meurt, mal = mois_de_sante(individu.mal, _famille.age(individu, tick), individu.traits,
                               lambda mot: _tirage(monde, mot, identifiant, tick), regles)
    la_peste = regles["vie"]["mal_de_la_peste"]
    if not meurt and peste and mal != la_peste and _tirage(monde, la_peste, identifiant, tick) < regles["vie"]["peste_par_mois"]:
        mal = la_peste
    if meurt:
        mourir(monde, identifiant, mal)
    elif mal != individu.mal:
        _famille.ecrire(famille, replace(individu, mal=mal, mal_depuis=None if mal is None else tick))


# ---------- La chronique ----------

def _noter(famille, tick, sorte, maison, personne, autre=None, **plus):
    """Un fait d'une maison suivie ; les petits seigneurs n'en laissent pas."""
    if maison in famille.suivies:
        famille.chronique.append({"tick": tick, "sorte": sorte, "maison": maison, "personne": personne, "autre": autre, **plus})


# ---------- Les naissances ----------

def _fecondite(individu, regles) -> float:
    facteur = 1
    for trait in individu.traits:
        facteur *= regles["traits"][trait].get("fecondite", 1)
    return facteur


def _concevoir(monde, femme, regles):
    """Une épouse dont le mari vit dans la maison peut attendre un enfant."""
    famille, tick, naissances = _famille.famille_de(monde), monde.ticks_ecoules, regles["naissances"]
    age, ecartes = _famille.age(femme, tick), _famille.ecartes(monde)
    if not naissances["des"] <= age < naissances["jusqu_a"][-1] or femme.id in ecartes:
        return
    epoux = (famille.personnes[i] for i in femme.conjoints)
    # Un mari à la tête de son armée, ou écarté de la cour, n'est pas près d'elle.
    mari = next((m for m in epoux if m.sexe == _famille.HOMME and m.mort is None and m.maison == femme.maison
                 and m.id not in famille.meneurs.values() and m.id not in ecartes
                 and _famille.age(m, tick) >= naissances["age_du_pere"]), None)
    if mari is None:
        return
    chance = (naissances["par_mois"][_tranche(naissances["jusqu_a"], age)]
              * _fecondite(femme, regles) * _fecondite(mari, regles))
    from sim import cour
    hasard = _tirage(monde, "conception", femme.id, tick)
    # Ce que les époux pensent l'un de l'autre ne se lit que si la conception en dépend.
    if hasard < chance * cour.facteur_des_epoux_au_plus() and hasard < chance * cour.facteur_des_epoux(monde, femme, mari):
        terme = tick + naissances["jours"] // _constantes.TICK_DURATION_DAYS
        _famille.ecrire(famille, replace(femme, terme=terme, pere_attendu=mari.id))


def _prenom(monde, culture, sexe, pris, *cles) -> str:
    """Un prénom de la culture que personne de `pris` ne porte, tant qu'il en reste."""
    liste = _famille.donnees_de_1400()["prenoms"][culture][sexe]
    return _choisir(monde, [p for p in liste if p not in pris] or liste, "prenom", *cles)


def _prenom_d_enfant(monde, identifiant, maison, sexe, pere, mere, regles) -> str:
    """Souvent celui d'un parent ou d'un aïeul du même sexe, jamais celui d'un frère ou d'une sœur en vie."""
    famille = _famille.famille_de(monde)
    fratrie = {p.prenom for p in famille.personnes.values()
               if p.mort is None and (p.mere == mere.id or (pere is not None and p.pere == pere.id))}
    parents = [p for p in (pere, mere) if p is not None]
    aieux = [famille.personnes[i] for p in parents for i in (p.pere, p.mere) if i is not None]
    repris = [p.prenom for p in (*parents, *aieux) if p.sexe == sexe and p.prenom not in fratrie]
    if repris and _tirage(monde, "repris", identifiant) < regles["naissances"]["part_des_prenoms_repris"]:
        return _choisir(monde, repris, "lequel", identifiant)
    return _prenom(monde, _famille.fiche_de_famille(famille, maison)["culture"], sexe, fratrie, identifiant)


def _talents_neufs(monde, identifiant, parents, regles) -> tuple:
    """Des parents pour leur part, du hasard pour le reste ; sans parents, du hasard seul."""
    jauges = regles_des_jauges()
    part = regles["naissances"]["part_des_parents"] if parents else 0
    talents = []
    for rang, domaine in enumerate(jauges.domaines):
        etendue = jauges.competence_max - jauges.competence_min
        hasard = jauges.competence_min + _tirage(monde, "talent", identifiant, domaine) * etendue
        herite = sum(p.talents[rang] for p in parents) / len(parents) if parents else 0
        talents.append(float(part * herite + (1 - part) * hasard))
    return tuple(talents)


def _traits_du_corps(monde, identifiant, parents, regles) -> list:
    """Les traits qui ne viennent pas d'une compétence ; un parent qui en a un le rend plus probable."""
    traits = []
    for nom, trait in regles["traits"].items():
        if "part" not in trait or trait.get("contraire") in traits:
            continue
        herites = sum(nom in p.traits for p in parents)
        if _tirage(monde, "trait", identifiant, nom) < trait["part"] + herites * regles["naissances"]["trait_par_parent"]:
            traits.append(nom)
    return traits


def talents_et_traits(monde, identifiant, regles) -> tuple:
    """`(talents, traits)` d'un adulte qui paraît sans parents connus."""
    talents = _talents_neufs(monde, identifiant, [], regles)
    traits = (_famille.traits_de_competence(talents, regles_des_jauges().domaines, regles)
              + _traits_du_corps(monde, identifiant, [], regles))
    return talents, tuple(traits)


def _nouvel_identifiant(famille, maison) -> str:
    famille.nes += 1
    return f"personne-{maison}-n{famille.nes}"


def _accoucher(monde, mere, regles):
    """Le terme venu : la mère se relève ou garde la fièvre des couches ; l'enfant naît, ou naît mort."""
    famille, tick, maison = _famille.famille_de(monde), monde.ticks_ecoules, mere.maison
    pere = famille.personnes.get(mere.pere_attendu)
    relevee = replace(mere, terme=None, pere_attendu=None)
    if _tirage(monde, "couches", mere.id, tick) < regles["vie"]["part_des_couches"]:
        relevee = replace(relevee, mal=regles["vie"]["mal_des_couches"], mal_depuis=tick)
    _famille.ecrire(famille, relevee)
    if _tirage(monde, MORT_NE, mere.id, tick) < regles["naissances"]["mort_nes"]:
        _noter(famille, tick, MORT_NE, maison, None, mere.id)
        return
    identifiant = _nouvel_identifiant(famille, maison)
    sexe = _choisir(monde, _famille.SEXES, "sexe", identifiant)
    # L'enfant d'un exilé naît du sang de son père, non de la maison qui les accueille, et reste un exilé chez elle.
    exile = pere is not None and pere.id in famille.exiles
    prenom = _prenom_d_enfant(monde, identifiant, maison, sexe, pere, mere, regles)
    parents = [p for p in (pere, mere) if p is not None]
    sang = maison if pere is None else (pere.nee or pere.maison) if exile else pere.maison
    if exile:
        famille.exiles = tuple(sorted((*famille.exiles, identifiant)))
    # L'enfant posthume d'une veuve remariée porte le nom de la maison de son père.
    lue = _famille.fiche_de_famille(famille, sang) or _famille.fiche_de_famille(famille, maison)
    _famille.ecrire(famille, _famille.Personne(
        identifiant, prenom, _famille.nom_selon(lue, sexe, prenom, pere),
        maison, sang, sexe, tick, "jour", None if pere is None else pere.id, mere.id, (),
        DU_JEU, tuple(_traits_du_corps(monde, identifiant, parents, regles)),
        _talents_neufs(monde, identifiant, parents, regles)))
    _noter(famille, tick, NAISSANCE, maison, identifiant, mere.id)
    if pere is not None and pere.mort is None:
        from sim import cour
        for un, autre in ((mere, pere), (pere, mere)):
            cour.retenir(monde, un.id, autre.id, cour.NAISSANCE)


# ---------- L'éducation ----------

def eleveur(famille, enfant):
    """Qui élève cet enfant : son tuteur s'il vit, sinon son père, sinon sa mère, s'ils vivent dans sa maison."""
    tuteur = famille.personnes.get(enfant.tuteur)
    if tuteur is not None and tuteur.mort is None:
        return tuteur
    for identifiant in (enfant.pere, enfant.mere):
        parent = famille.personnes.get(identifiant)
        if parent is not None and parent.mort is None and parent.maison == enfant.maison:
            return parent
    return None


def _elever(monde, identifiant, regles):
    """Un mois d'enfance : les talents se rapprochent de qui élève ; à la majorité, ils se lisent dans les traits."""
    famille, tick = _famille.famille_de(monde), monde.ticks_ecoules
    enfant = famille.personnes[identifiant]
    majorite, education = regles["ages"]["majorite"], regles["education"]
    age = _famille.age(enfant, tick)
    if age >= majorite:
        # Majeur depuis le dernier mois de sa maison : la majorité ne se note qu'une fois.
        if _famille.annees_entre(enfant.naissance, tick - _constantes.FENETRE_FLUX_TICKS) < majorite:
            jauges = regles_des_jauges()
            gardes = [t for t in enfant.traits if "domaine" not in regles["traits"][t]]
            montres = _famille.traits_de_competence(enfant.talents, jauges.domaines, regles)
            _famille.ecrire(famille, replace(enfant, tuteur=None, traits=tuple(montres + gardes)))
            _noter(famille, tick, MAJORITE, enfant.maison, identifiant)
        return
    maitre = eleveur(famille, enfant) if age >= education["des"] else None
    if maitre is None:
        return
    jauges = regles_des_jauges()
    modele = _famille.competences(maitre, tick, jauges)
    talents = tuple(talent + education["par_mois"] * (modele[domaine] - talent)
                    for domaine, talent in zip(jauges.domaines, enfant.talents))
    _famille.ecrire(famille, replace(enfant, talents=talents))


# ---------- La mort et la succession ----------

def mourir(monde, identifiant, cause):
    """La mort d'une personne, d'un mal (`cause` en est la clé) ou d'autre chose : elle quitte ses conjoints, le conseil,
    ses élèves et la tête de son armée ; un chef mort a son successeur. Un mort ne meurt pas deux fois."""
    famille, tick = _famille.famille_de(monde), monde.ticks_ecoules
    defunt = famille.personnes[identifiant]
    if defunt.mort is not None:
        return
    # Lu avant la succession, qui peut rendre un apanage : ses morts restent nommés.
    suivie = defunt.maison in famille.suivies
    for conjoint in defunt.conjoints:
        autre = famille.personnes[conjoint]
        _famille.ecrire(famille, replace(autre, conjoints=tuple(i for i in autre.conjoints if i != identifiant)))
    eleves = [p for p in famille.personnes.values() if p.tuteur == identifiant]
    for eleve in eleves:
        _famille.ecrire(famille, replace(eleve, tuteur=None))
    _conseil.quitter(famille, identifiant)
    _famille.quitter_l_armee(famille, personne=identifiant)
    _famille.ecrire(famille, replace(defunt, mort=tick, cause=cause, conjoints=(), tuteur=None, mal=None, mal_depuis=None,
                                     terme=None, pere_attendu=None))
    maison = defunt.maison
    _noter(famille, tick, MORT, maison, identifiant, cause=cause)
    lien = monde.chefs.get(maison)
    if lien is None or lien.get("personnage") != identifiant:
        _liberer(monde)
        return
    succeder(monde, maison)
    # Un petit seigneur ne laisse pas de trace, sauf s'il élevait l'enfant d'un autre ou si une demande en mariage le
    # nomme encore.
    if (_registre(monde)[1][maison].sorte == _PLAUSIBLE and not suivie and not eleves
            and not any(identifiant in (d.personne, d.parti) for d in famille.demandes)):
        del famille.personnes[identifiant]
        famille.regnes[maison] = {**famille.regnes[maison], "avant": None}


def _liberer(monde):
    """Les écartés que plus rien ne retient (`sim.complot`)."""
    from sim import complot
    complot.liberer(monde)


def _romain(nombre) -> str:
    if nombre == 1:
        return _PREMIER
    ecrit = []
    for signe, valeur in _ROMAINS:
        fois, nombre = divmod(nombre, valeur)
        ecrit.append(signe * fois)
    return "".join(ecrit)


def _valeur(numero) -> int:
    if numero == _PREMIER:
        return 1
    total, reste = 0, numero
    for signe, valeur in _ROMAINS:
        while reste.startswith(signe):
            total, reste = total + valeur, reste[len(signe):]
    return total


def nom_de_regne(famille, maison, heritier) -> str:
    """Le nom qu'un nouveau chef prend : le numéro suivant celui que sa maison a déjà porté avec ce prénom. Sans numéro
    connu, ou s'il en a déjà un, son nom ne change pas."""
    prenom, nom = heritier.prenom, heritier.nom
    motif = re.compile(rf"{re.escape(prenom)} {_NUMERO}")
    if not nom.startswith(prenom) or motif.match(nom):
        return nom
    numeros = [_valeur(lu.group(1)) for p in famille.personnes.values()
               if maison in (p.nee, p.maison) and p.sexe == heritier.sexe and (lu := motif.match(p.nom))]
    return f"{prenom} {_romain(max(numeros) + 1)}{nom[len(prenom):]}" if numeros else nom


def _adulte_neuf(monde, maison, identifiant, prenom, nom, ages, regles):
    """Un homme que la succession fait paraître, d'un âge tiré, ses talents et ses traits avec."""
    tick = monde.ticks_ecoules
    naissance = tick - _ticks(_entre(monde, ages, "age", identifiant)) - int(_tirage(monde, "jour", identifiant) * _ticks(1))
    talents, traits = talents_et_traits(monde, identifiant, regles)
    return _famille.Personne(identifiant, prenom, nom, maison, maison, _famille.HOMME, naissance, _famille.ESTIMEE, None,
                             None, (), DU_JEU, traits, talents)


def titre_a_defaut(monde, fiche) -> str:
    """À quel titre un inconnu prendrait cette maison sans héritier : un cousin éloigné pour une maison des sources et
    pour celle du joueur, le fils d'un petit seigneur pour les autres."""
    if fiche.sorte == _famille.INSTITUTION:
        return ELU
    famille = _famille.famille_de(monde)
    nommee = fiche.id in _famille.donnees_de_1400()["maisons"]
    if famille is not None:
        nommee = (nommee or fiche.id in famille.entrees
                  or (fiche.id == monde.maison_du_joueur and fiche.id in famille.apanages))
    return LOINTAIN if nommee else FILS


def s_eteint(monde, maison) -> bool:
    """Vrai pour une maison apanagée qu'aucun joueur n'a : sans héritier, sa terre revient à son tronc."""
    return maison in _famille.famille_de(monde).apanages and maison != monde.maison_du_joueur


def _inconnu(monde, fiche, defunt, regles) -> tuple:
    """`(personne, titre)` de qui prend une maison sans héritier : l'élu d'une institution, le cousin éloigné d'une
    maison que les sources nomment, le fils d'un petit seigneur."""
    famille, donnees, maison = _famille.famille_de(monde), _famille.donnees_de_1400(), fiche.id
    identifiant = _nouvel_identifiant(famille, maison)
    vivants = {p.prenom for p in _famille.vivants(monde, maison)}
    if fiche.sorte == _famille.INSTITUTION:
        institution = donnees["institutions"][maison]
        prenom = _prenom(monde, institution["culture"], _famille.HOMME, vivants, identifiant)
        nom, ages, titre = f"{prenom}, {institution['titre']}", regles["inconnus"]["age_de_l_elu"], ELU
    elif titre_a_defaut(monde, fiche) == LOINTAIN:
        lue = _famille.fiche_de_famille(famille, maison)
        prenom = _prenom(monde, lue["culture"], _famille.HOMME, vivants, identifiant)
        nom = _famille.nom_selon(lue, _famille.HOMME, prenom, None)
        ages, titre = regles["inconnus"]["age_du_cousin"], LOINTAIN
    else:
        aire = monde.aires_des_terres[fiche.cell_id]
        liste = _noms()["aires"][aire]["prenoms"]
        prenom = _choisir(monde, [p for p in liste if p != defunt.prenom] or liste, "prenom", identifiant)
        # « Jean, seigneur de … » : le fils garde la terre qui le nomme.
        _avant, virgule, terre = defunt.nom.partition(",")
        nom, ages, titre = prenom + virgule + terre, regles["inconnus"]["age_du_fils_d_un_petit_seigneur"], FILS
    return _adulte_neuf(monde, maison, identifiant, prenom, nom, ages, regles), titre


def succeder(monde, maison):
    """Le premier héritier de la maison, ou un inconnu, prend la place de son chef mort ; dans une maison suivie, avec tout
    ce que cela entraîne (`sim.heritage`). Une maison apanagée sans héritier rend sa terre."""
    from sim import heritage

    famille, defunt = _famille.famille_de(monde), _famille.chef_de(monde, maison)
    regles, fiche = _famille.regles_de_la_famille(), _registre(monde)[1][maison]
    # Sans personne d'autre chez elle, aucun héritier à chercher. L'ordre se lit du chef mort, encore au lien.
    heritiers = _succession.ordre(monde, maison, regles_des_jauges()) if famille.membres.get(maison) else []
    famille.contestations.pop(maison, None)
    # Qui n'est plus le chef ne mène plus d'armée.
    _famille.quitter_l_armee(famille, personne=defunt.id)
    if not heritiers and s_eteint(monde, maison):
        heritage.rendre_l_apanage(monde, maison)
        return
    suite = None
    if heritiers:
        identifiant, titre = heritiers[0]
        nouveau = famille.personnes[identifiant]
    else:
        nouveau, titre = _inconnu(monde, fiche, defunt, regles)
    # La suite se lit entière avant de rien écrire : `heritage.prevoir` la lit de même.
    if maison in famille.suivies:
        suite = heritage.plan(monde, maison, defunt, nouveau.id if heritiers else None, titre, heritiers)
    if fiche.sorte != _PLAUSIBLE:
        nouveau = replace(nouveau, nom=nom_de_regne(famille, maison, nouveau))
    else:
        nouveau = replace(nouveau, nom=nouveau.nom.replace(_FILS_DU_SEIGNEUR, SEIGNEUR))
    _famille.ecrire(famille, nouveau)
    monde.chefs = {**monde.chefs, maison: {"personnage": nouveau.id, "lacune": None}}
    famille.regnes[maison] = {"depuis": monde.ticks_ecoules, "titre": titre, "avant": defunt.id}
    _noter(famille, monde.ticks_ecoules, SUCCESSION, maison, nouveau.id, defunt.id, titre=titre)
    # Qui devient chef est libre, et les prisonniers de qui ne gouverne plus aussi.
    _liberer(monde)
    # Le nouveau chef, et le régent d'un chef mineur, quittent le conseil.
    _conseil.verifier_les_sieges(monde, maison)
    if suite is not None:
        heritage.executer(monde, maison, defunt, suite)


# ---------- À la bataille ----------

def risques_a_la_bataille(chef, vaincu, part_des_pertes=0, assaut=False) -> dict:
    """sort (`tue`, `blesse`) → la chance qu'une bataille le fasse au chef qui y mène ses hommes (`[a_l_armee]`), selon
    l'issue, la part de ses hommes morts ou blessés, un assaut et son caractère."""
    regles, issue = _famille.regles_de_la_famille()["a_l_armee"], "vaincu" if vaincu else "vainqueur"
    facteur = regles["assaut"] if assaut else 1
    for trait in ("vaillant", "craintif"):
        facteur *= regles[trait] if trait in chef.traits else 1
    return {sort: (regles[f"{base}_{issue}"] + regles["par_part_des_pertes"] * part_des_pertes) * facteur
            for sort, base in ((TUE, "meurt"), (BLESSE, "blesse"))}


def a_la_bataille(monde, identifiant, engagement, vaincu, part_des_pertes, assaut) -> str | None:
    """Ce que la bataille de ce numéro fait au chef qui y menait son armée : `tue`, `blesse` ou rien. Le hasard est celui de
    la famille."""
    famille, tick = _famille.famille_de(monde), monde.ticks_ecoules
    chef, regles = famille.personnes[identifiant], _famille.regles_de_la_famille()["a_l_armee"]
    chances = risques_a_la_bataille(chef, vaincu, part_des_pertes, assaut)

    def arrive(sort) -> bool:
        return _tirage(monde, sort, engagement, identifiant) < chances[sort]

    if arrive(TUE):
        mourir(monde, identifiant, _famille.CAUSE_BATAILLE)
        return TUE
    if not arrive(BLESSE):
        return None
    _famille.quitter_l_armee(famille, personne=identifiant)
    _famille.ecrire(famille, replace(chef, mal=regles["mal_de_la_blessure"], mal_depuis=tick))
    _noter(famille, tick, BLESSURE, chef.maison, identifiant)
    return BLESSE


# ---------- Le jour ----------

def avancer(monde):
    """La vie du jour : chaque vivant des maisons dont c'est le jour du mois. Un tick ne se joue qu'une fois ; rien au
    tick 0, ni dans un monde sans famille."""
    famille = _famille.famille_de(monde)
    if famille is None:
        return
    tick = monde.ticks_ecoules
    if tick == 0 or (famille.jour is not None and famille.jour >= tick):
        return
    famille.jour = tick
    regles = _famille.regles_de_la_famille()
    if famille.droits or famille.contestations:
        from sim import heritage
        heritage.avancer_les_droits(monde)
        heritage.verifier_les_contestations(monde)
    if famille.demandes:
        from sim import mariage
        mariage.avancer(monde)
    if _famille.ecartes(monde):
        _liberer(monde)
    for fiche in fiches_du_jour(monde):
        if famille.conseils.get(fiche.id):
            _conseil.verifier_les_sieges(monde, fiche.id)
        membres = famille.membres.get(fiche.id, ())
        if not membres:
            continue
        peste = fiche.cell_id is not None and foyer_actif(monde, fiche.cell_id) is not None
        # Les membres d'avant le tour : un nouveau-né ou un nouveau chef commencent au mois suivant. Qui a changé de maison
        # pendant le tour, à une succession, vit désormais au jour de l'autre.
        for identifiant in membres:
            if not _vit(famille, identifiant) or famille.personnes[identifiant].maison != fiche.id:
                continue
            _soigner(monde, identifiant, peste, regles)
            if fiche.id not in famille.suivies or not _vit(famille, identifiant):
                continue
            individu = famille.personnes[identifiant]
            if individu.sexe == _famille.FEMME:
                if individu.terme is None:
                    _concevoir(monde, individu, regles)
                elif tick >= individu.terme:
                    _accoucher(monde, individu, regles)
            _elever(monde, identifiant, regles)
    # Puis la cour de chaque maison suivie du jour ; la parenté n'y est lue qu'une fois.
    du_jour = [fiche.id for fiche in fiches_du_jour(monde) if fiche.id in famille.suivies]
    if du_jour:
        from sim import cour
        change = True
        for maison in du_jour:
            # Une mort de la main d'un des siens change ce qui est à oublier et la parenté des maisons qui suivent.
            if change:
                index = _famille.index_des_enfants(famille)
            change = cour.un_mois(monde, maison, index, oublier=change)


def _vit(famille, identifiant) -> bool:
    individu = famille.personnes.get(identifiant)
    return individu is not None and individu.mort is None
