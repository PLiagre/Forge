"""Le mariage entre deux maisons (MODELE.md, « La famille ») : qui peut épouser qui, ce que vaut la dot, ce que pèse la
demande et ce qu'un mariage écrit au monde.

Le service, le dépôt d'une intention et l'IA jugent par les mêmes fonctions (`refus_du_couple`, `peser`). La dot va toujours
de la maison de l'épouse à celle de l'époux. L'épouse rejoint la maison de l'époux ; quand elle est le chef de la sienne,
c'est lui qui vient, et un chef ne quitte jamais sa maison.
"""
import functools
import math
from dataclasses import replace

import sim.constants as _constantes
from sim import conseil as _conseil
from sim import diplomatie as _diplomatie
from sim import famille as _famille
from sim import famille_vie as _vie
from sim import foncier as _foncier
from sim import marche as _marche
from sim import monnaie as _monnaie
from sim import succession as _succession
from sim.raisons import chaine, index_des_maisons

FLORINS, GRAIN, TERRE = "florins", "grain_kg", "cell"
SORTES_DE_DOT = (FLORINS, GRAIN, TERRE)
PETIT = "petit:"  # « petit:<maison> » : le fils ou la fille d'un petit seigneur, pas encore au monde
MARIAGE = "mariage"  # la sorte d'un fait de la chronique
CADUQUE = "caduque"
_PLAUSIBLE = "plausible"  # la sorte d'un petit seigneur au registre
_MAL_FORMEE = f"dot mal formée : rien, ou un seul de {', '.join(SORTES_DE_DOT)}"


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
    if _famille.prisonnier(monde, individu.id):
        return f"{individu.nom} est au cachot : {'elle' if individu.sexe == _famille.FEMME else 'il'} ne se marie pas"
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


def _ticks(jours) -> int:
    return math.ceil(jours / _constantes.TICK_DURATION_DAYS)


def _couple(un, autre) -> tuple:
    """`(l'épouse, l'époux)`."""
    return (un, autre) if un.sexe == _famille.FEMME else (autre, un)


class Examen:
    """Le monde d'un instant lu pour les mariages : chaque maison n'y est lue qu'une fois. Un `Examen` ne survit pas à un
    changement du monde. `prises` : maison → les pièces que prennent les gestes déjà décidés ce jour-là, et pas encore déposés."""

    def __init__(self, monde, lecture=None, prises=None):
        self.monde, self.famille, self.tick = monde, _famille.famille_de(monde), monde.ticks_ecoules
        self.regles = _famille.regles_de_la_famille()
        self._lecture, self.prises = lecture, dict(prises or {})
        self._fois, self._heritiers, self._coutumes, self._aieux = {}, {}, {}, {}

    @functools.cached_property
    def par_id(self) -> dict:
        return _vie.index_du_registre(self.monde)

    @functools.cached_property
    def libres(self) -> dict:
        """`(sexe, foi)` → les personnes des maisons suivies en âge et sans conjoint."""
        lus = {}
        for maison in self.famille.suivies:
            la_sienne = self.foi(maison)
            for p in _famille.vivants(self.monde, maison):
                if (not p.conjoints and _famille.age(p, self.tick) >= _age_requis(p.sexe)
                        and not _famille.prisonnier(self.monde, p.id)):
                    lus.setdefault((p.sexe, la_sienne), []).append(p)
        return lus

    @property
    def lecture(self):
        """La diplomatie du même instant, lue à la première question."""
        if self._lecture is None:
            self._lecture = _diplomatie.Lecture(self.monde, self.par_id)
        return self._lecture

    @functools.cached_property
    def index_des_enfants(self) -> dict:
        return _famille.index_des_enfants(self.famille)

    def foi(self, maison) -> str | None:
        if maison not in self._fois:
            self._fois[maison] = foi(self.monde, self.par_id, maison)
        return self._fois[maison]

    def est_chef(self, individu) -> bool:
        return (self.monde.chefs.get(individu.maison) or {}).get("personnage") == individu.id

    def heritiers(self, maison) -> list:
        """`succession.ordre` de la maison."""
        if maison not in self._heritiers:
            self._heritiers[maison] = _succession.ordre(self.monde, maison, _vie.regles_des_jauges(),
                                                          self.index_des_enfants)
        return self._heritiers[maison]

    def heritier(self, maison) -> str | None:
        """Le premier héritier de la maison."""
        return next((identifiant for identifiant, _titre in self.heritiers(maison)), None)

    def proches(self, un, autre) -> bool:
        """`trop_proches`, les aïeux de chacun lus une fois."""
        generations = self.regles["mariage"]["generations_de_parente"]
        lus = []
        for individu in (un, autre):
            if individu.id not in self._aieux:
                self._aieux[individu.id] = _aieux(self.famille, individu, generations)
            lus.append(self._aieux[individu.id])
        return not lus[0].isdisjoint(lus[1])

    def coutume(self, maison) -> int | None:
        if maison not in self._coutumes:
            self._coutumes[maison] = dot_de_coutume(self.monde, maison, self.prises.get(maison, 0))
        return self._coutumes[maison]


def _refus_de_venir(examen, epouse, epoux) -> str | None:
    """Ce qui retient l'époux chez lui quand l'épouse, chef de sa maison, l'appelle chez elle."""
    if not examen.est_chef(epouse):
        return None
    if examen.est_chef(epoux):
        return f"{epoux.nom} est le chef de sa maison : il ne peut la quitter pour {epouse.nom}"
    if examen.heritier(epoux.maison) == epoux.id:
        return f"{epoux.nom} est le premier héritier de sa maison : il ne peut la quitter pour {epouse.nom}"
    if epoux.conjoints:
        return f"{epoux.nom} a déjà une épouse chez lui : il ne peut la quitter pour {epouse.nom}"
    return None


# ---------- La dot ----------

def dot_de_coutume(monde, maison, pris=0) -> int | None:
    """Les florins ronds qu'une maison donne d'ordinaire avec une des siennes : tant d'années de ses recettes ordinaires,
    jamais plus qu'une part de son trésor libre, moins les pièces déjà prises ; None quand il n'y a rien à donner."""
    from sim import intentions

    etat = _monnaie.monnaie_de(monde)
    if etat is None:
        return None
    regles = _famille.regles_de_la_famille()["mariage"]
    libre = (intentions.pieces_libres(monde, maison) - pris) * regles["dot_part_du_tresor"]
    if libre < 1:
        return None
    # Avant le premier mois clos, la prévision tient lieu de recettes ; après lui, un mois sans recettes en est un.
    recettes = (_monnaie.recettes_ordinaires(etat, maison) if monde.ticks_ecoules >= _constantes.FENETRE_FLUX_TICKS
                else _monnaie.recettes_prevues(monde, maison))
    florins = min(libre, regles["dot_annees"] * recettes / _monnaie.part_du_mois())
    if florins < 1:
        return None
    pas = _foncier._pas_d_un_prix(florins)
    return int(florins) // pas * pas


def _lot(monde, fiche, cell_id) -> tuple:
    return () if fiche is None else _foncier.lot_d_une_dot(monde, fiche, cell_id)


def valeur_de_la_dot(examen, donneur, dot) -> float:
    """En florins : les pièces, le grain à son prix au siège de qui le donne, la terre à son prix ordinaire."""
    monde = examen.monde
    if dot is None:
        return 0.0
    if FLORINS in dot:
        return float(dot[FLORINS])
    if GRAIN in dot:
        marche, siege = _marche.marche_de(monde), examen.par_id[donneur].cell_id
        tonne = None if marche is None else marche.prix.get(siege)
        if tonne is None:
            tonne = _marche.charger_regles().prix["florins_par_tonne"]
        return dot[GRAIN] / _marche.KG_PAR_TONNE * tonne
    rangs = _lot(monde, examen.par_id.get(donneur), dot[TERRE])
    if not rangs or _monnaie.monnaie_de(monde) is None:
        return 0.0
    return _foncier.revenu_annuel(monde, dot[TERRE], rangs) * _foncier.charger_regles().prix["annees"]


def _a_un_grenier(monde, maison) -> bool:
    return maison in getattr(monde.routes_des_lieux, "noms", ()) and maison in monde.greniers


def refus_de_la_terre(examen, cell_id, donneur, receveur, enclave=False) -> str | None:
    """Pourquoi la maison `donneur` ne donne pas ce qu'elle tient dans cette terre à la maison `receveur`. `enclave` : un
    héritage peut tomber loin des terres de qui le reçoit, à portée de marche ; une dot, non."""
    from sim.engine import _topologie

    monde, fiche = examen.monde, examen.par_id[donneur]
    if isinstance(cell_id, bool) or not isinstance(cell_id, int) or cell_id not in monde.cells:
        return f"terre inconnue : {cell_id!r}"
    if examen.par_id[receveur].cell_id is None or not _a_un_grenier(monde, receveur):
        return "la maison de l'époux est hors de la carte : aucune terre ne peut lui revenir"
    if not _foncier.lot_d_une_dot(monde, fiche, cell_id):
        # Dans la cellule du siège, il reste toujours le siège et le bourg : seuls les villages se donnent.
        return ("la terre du siège ne se donne pas" if cell_id == fiche.cell_id
                else "la maison de l'épouse n'a pas de terre à donner là")
    retenue = _foncier.retenue(monde, donneur, cell_id)
    if retenue is not None:
        return retenue
    autour = {cell_id, *_topologie(monde)["voisines"].get(cell_id, ())}
    ici, la = examen.lecture.tete(receveur), examen.lecture.tete(donneur)
    if autour.isdisjoint(examen.lecture.cellules(ici)) and not (enclave and examen.lecture.a_portee(ici, la)):
        return "cette terre ne touche rien de ce que tient l'époux"
    return None


def terres_a_donner(examen, donneur, receveur) -> list:
    """Les terres que la maison de l'épouse pourrait donner à celle de l'époux, par `cell_id`."""
    noms = getattr(examen.monde.routes_des_lieux, "noms", ())
    if donneur not in noms:
        return []
    siennes = {cid for cid, _rang, _jours in examen.monde.routes_des_lieux.lieux_du_maitre(noms.index(donneur))}
    return [cid for cid in sorted(siennes) if refus_de_la_terre(examen, cid, donneur, receveur) is None]


def dot_bien_formee(monde, dot) -> bool:
    """Vrai pour une dot que `peser` sait évaluer : rien, des florins ou des kilos au-dessus de zéro, une terre du monde."""
    if dot is None:
        return True
    if not isinstance(dot, dict) or len(dot) != 1 or not set(dot) <= set(SORTES_DE_DOT):
        return False
    (sorte, valeur), = dot.items()
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return False
    if sorte == TERRE:
        return isinstance(valeur, int) and valeur in monde.cells
    return 0 < valeur < math.inf and (sorte == GRAIN or isinstance(valeur, int))


def _refus_de_la_dot(examen, dot, donneur, receveur, tient) -> str | None:
    """`tient(maison, sorte)` : les florins ou les kilos dont la maison dispose."""
    monde = examen.monde
    if dot is None:
        return None
    if not isinstance(dot, dict) or len(dot) != 1 or not set(dot) <= set(SORTES_DE_DOT):
        return _MAL_FORMEE
    (sorte, valeur), = dot.items()
    if sorte == TERRE:
        return refus_de_la_terre(examen, valeur, donneur, receveur)
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not 0 < valeur < math.inf:
        return f"dot mal formée : une quantité au-dessus de zéro attendue, reçu {valeur!r}"
    if sorte == FLORINS:
        if not isinstance(valeur, int):
            return f"dot mal formée : des florins entiers attendus, reçu {valeur!r}"
        if _monnaie.monnaie_de(monde) is None:
            return "ce monde n'a pas de monnaie"
        libres = max(0.0, tient(donneur, FLORINS))
        return None if valeur <= libres else (
            f"la maison de l'épouse n'a que {_monnaie.dire_florins(libres)} à donner")
    if examen.par_id[receveur].cell_id is None or not _a_un_grenier(monde, receveur):
        return "la maison de l'époux est hors de la carte : aucun grain ne peut lui parvenir"
    if not _a_un_grenier(monde, donneur) or valeur > tient(donneur, GRAIN):
        return "le grenier de la maison de l'épouse n'a pas ce grain"
    return None


def _soldes(monde):
    """Ce que chaque maison tient : au moment d'appliquer, chaque geste d'avant a déjà payé."""
    def tient(maison, sorte):
        if sorte == FLORINS:
            return _monnaie.tresor_de(monde, maison)
        return monde.greniers.get(maison, {}).get(_constantes.MARCHANDISE_NOURRITURE, 0.0)
    return tient


def _libres(examen):
    """Au dépôt : ce que les gestes déjà déposés n'engagent pas, ni ceux que l'examen sait décidés."""
    from sim import intentions

    def tient(maison, sorte):
        if sorte == FLORINS:
            return intentions.pieces_libres(examen.monde, maison) - examen.prises.get(maison, 0)
        return intentions.grain_libre_de(examen.monde, maison)
    return tient


# ---------- Qui peut épouser qui ----------

def partis(monde, maison, individu, examen=None) -> list:
    """Les personnes à marier des autres maisons suivies, par écart d'âge ; vide si le sujet ne se marie pas.

    L'âge du sujet n'est pas jugé ici : ses partis se lisent avant qu'il ait l'âge (`refus_d_age`). Une femme chef n'est un
    parti que pour qui peut venir chez elle, et n'en trouve que parmi ceux-là.
    """
    if refus_du_sujet(monde, maison, individu) is not None:
        return []
    examen = Examen(monde) if examen is None else examen
    par_id = examen.par_id
    la_sienne, institution = examen.foi(maison), par_id[maison].sorte == _famille.INSTITUTION
    sexe = _famille.HOMME if individu.sexe == _famille.FEMME else _famille.FEMME
    trouves = [] if la_sienne is None else [
        candidat for candidat in examen.libres.get((sexe, la_sienne), ())
        if candidat.maison != maison and not (institution and par_id[candidat.maison].sorte == _famille.INSTITUTION)
        and not examen.proches(individu, candidat)
        and _refus_de_venir(examen, *_couple(individu, candidat)) is None]
    trouves.sort(key=lambda p: (abs(p.naissance - individu.naissance), p.id))
    return trouves[:examen.regles["mariage"]["partis_au_plus"]]


def _petit(examen, fiche, sexe):
    """Le fils ou la fille qu'un petit seigneur a cette année : le même toute l'année, pas encore au monde. `(la personne
    qu'il sera, son identifiant)` ; None sans seigneur ou quand elle est déjà partie."""
    monde, regles = examen.monde, examen.regles
    chef = _famille.chef_de(monde, fiche.id)
    aire = (getattr(monde, "aires_des_terres", None) or {}).get(fiche.cell_id)
    an = _ticks(_constantes.CALENDAR_DAYS_PER_YEAR)
    annee = examen.tick // an
    identifiant = f"personne-{fiche.id}-a{annee}-{sexe}"
    if chef is None or aire is None or identifiant in examen.famille.personnes:
        return None

    def tirer(mot):
        return _famille.tirage(monde.graine_de_la_famille, mot, identifiant)

    bas, haut = regles["mariage"]["ages_d_un_petit_parti"]
    # L'âge au premier jour de l'année est sous la borne haute : il ne la dépasse pas avant la fin.
    age = bas + int(tirer("age") * (haut - bas))
    naissance = annee * an - _ticks(age * _constantes.CALENDAR_DAYS_PER_YEAR) - int(tirer("jour") * an)
    prenoms = _famille.donnees_de_1400()["prenoms"][aire][sexe]
    prenom = prenoms[int(tirer("prenom") * len(prenoms))]
    _avant, separe, terre = chef.nom.partition(_vie.SEIGNEUR)
    enfant = "fille" if sexe == _famille.FEMME else "fils"
    nom = f"{prenom}, {enfant} du seigneur {terre}" if separe else f"{prenom}, {enfant} de {chef.nom}"
    talents, traits = _vie.talents_et_traits(monde, identifiant, regles)
    return _famille.Personne(PETIT + fiche.id, prenom, nom, fiche.id, fiche.id, sexe, naissance, _famille.ESTIMEE, None, None,
                             (), _vie.DU_JEU, traits, talents), identifiant


def petits_partis(examen, maison, individu) -> list:
    """Ceux que les vassaux directs de la maison lui donneraient, ou les autres vassaux de son suzerain quand elle n'en a
    pas : des personnes d'identifiant « petit:<maison> », les mêmes toute l'année. Une institution n'en a pas."""
    monde = examen.monde
    if examen.par_id[maison].sorte == _famille.INSTITUTION or refus_du_sujet(monde, maison, individu) is not None:
        return []
    sexe = _famille.HOMME if individu.sexe == _famille.FEMME else _famille.FEMME
    # Une petite maison suivie (un apanage, celle du joueur) a des partis en chair et en os.
    def petits_de(seigneur):
        return [m for m in _vie.vassaux_directs(monde, seigneur)
                if m.sorte == _PLAUSIBLE and m.id != maison and m.id not in examen.famille.suivies]

    suzerain = examen.par_id[maison].suzerain
    vassaux = petits_de(maison) or ([] if suzerain is None else petits_de(suzerain))
    vassaux.sort(key=lambda m: (_famille.tirage(monde.graine_de_la_famille, PETIT, m.id, sexe,
                                                examen.tick // _ticks(_constantes.CALENDAR_DAYS_PER_YEAR)), m.id))
    trouves = []
    for fiche in vassaux:
        if len(trouves) >= examen.regles["mariage"]["petits_partis"]:
            break
        petit = _petit(examen, fiche, sexe)
        if petit is None or examen.foi(fiche.id) != examen.foi(maison):
            continue
        if _refus_de_venir(examen, *_couple(individu, petit[0])) is None:
            trouves.append(petit[0])
    return trouves


def refus_du_couple(examen, maison, personne, parti, dot, tient) -> tuple:
    """`(refus, sujet, conjoint)` d'un mariage que `maison` propose pour `personne` avec `parti`. Les deux personnes sont
    None quand le refus tombe avant qu'on les lise. Les demandes qui attendent ne sont pas jugées ici."""
    monde, famille = examen.monde, examen.famille
    if famille is None:
        return "ce monde n'a pas de familles", None, None
    if not isinstance(maison, str) or maison not in examen.par_id:
        return f"maison inconnue ou mal formée : {maison!r}", None, None
    if _famille.chef_de(monde, maison) is None:
        return "cette maison n'a pas de chef", None, None
    sujet = famille.personnes.get(personne) if isinstance(personne, str) else None
    if sujet is None:
        return "cette personne n'est pas de la maison", None, None
    refuse = refus(monde, maison, sujet)
    if refuse is not None:
        return refuse, None, None
    petit = isinstance(parti, str) and parti.startswith(PETIT)
    if petit:
        conjoint = next((p for p in petits_partis(examen, maison, sujet) if p.id == parti), None)
    else:
        conjoint = famille.personnes.get(parti) if isinstance(parti, str) else None
    if conjoint is None:
        return "parti inconnu" if not petit else "ce petit seigneur n'a personne à vous donner", None, None
    return _refus_des_deux(examen, maison, sujet, conjoint, dot, tient, petit), sujet, conjoint


def _refus_des_deux(examen, maison, sujet, conjoint, dot, tient, petit) -> str | None:
    monde, sien = examen.monde, conjoint.maison
    if sien == maison:
        return f"{conjoint.nom} est de la même maison"
    if sien not in examen.famille.suivies and sien != monde.maison_du_joueur and not petit:
        return f"la maison de {conjoint.nom} ne se marie pas ici"
    refuse = refus(monde, sien, conjoint)
    if refuse is not None:
        return refuse
    if conjoint.sexe == sujet.sexe:
        return f"{sujet.nom} et {conjoint.nom} sont du même sexe"
    if examen.proches(sujet, conjoint):
        return f"{sujet.nom} et {conjoint.nom} sont de trop proche parenté"
    la_sienne = examen.foi(maison)
    if la_sienne is None or examen.foi(sien) != la_sienne:
        return f"{conjoint.nom} n'est pas de la même foi"
    if all(examen.par_id[m].sorte == _famille.INSTITUTION for m in (maison, sien)):
        return "deux institutions ne se marient pas entre elles"
    lecture = examen.lecture
    if lecture.tete(sien) in lecture.ennemis(lecture.tete(maison)):
        return "vos pays sont en guerre"
    epouse, epoux = _couple(sujet, conjoint)
    retenu = _refus_de_venir(examen, epouse, epoux)
    if retenu is not None:
        return retenu
    if petit:
        return None if dot is None else "un petit seigneur ne donne ni ne reçoit de dot"
    return _refus_de_la_dot(examen, dot, epouse.maison, epoux.maison, tient)


def _attendus(famille, sauf=None) -> set:
    """Les personnes qu'une demande sans réponse retient."""
    return {i for d in famille.demandes if d.etat == _diplomatie.EN_ATTENTE and d.identifiant != sauf
            for i in (d.personne, d.parti)}


def attendus(monde) -> set:
    """Les personnes, et les petits partis, qu'une demande en attente ou un geste déposé retiennent."""
    from sim.gestes_de_la_famille import ProposerUnMariage

    deposes = {i for geste in monde.intentions_en_attente if isinstance(geste, ProposerUnMariage)
               for i in (geste.personne, geste.parti)}
    return _attendus(_famille.famille_de(monde)) | deposes


def verifier_proposition(monde, maison, personne, parti, dot, examen=None) -> tuple:
    """`(refus, florins, kg)` au dépôt : les florins et les kilos sont ce que le geste engage quand la maison qui le dépose
    est celle qui paie."""
    examen = Examen(monde) if examen is None else examen
    refuse, sujet, conjoint = refus_du_couple(examen, maison, personne, parti, dot, _libres(examen))
    if refuse is None:
        retenus = attendus(monde)
        qui = next((p for p in (sujet, conjoint) if p.id in retenus), None)
        refuse = None if qui is None else f"une demande attend déjà pour {qui.nom}"
    if refuse is not None:
        return refuse, 0, 0.0
    paie = dot is not None and _couple(sujet, conjoint)[0].maison == maison
    return None, dot.get(FLORINS, 0) if paie else 0, dot.get(GRAIN, 0.0) if paie else 0.0


def verifier_reponse(monde, maison, identifiant, accepte, examen=None) -> tuple:
    """`(refus, florins, kg)` de la réponse de `maison` à une demande : un oui exige que tout tienne encore."""
    from sim.gestes_de_la_famille import RepondreAUnMariage

    famille = _famille.famille_de(monde)
    if isinstance(identifiant, bool) or not isinstance(identifiant, int) or famille is None:
        return f"demande invalide : entier attendu, reçu {identifiant!r}", 0, 0.0
    demande = next((d for d in famille.demandes if d.identifiant == identifiant), None)
    if demande is None:
        return "cette demande n'existe plus", 0, 0.0
    if demande.a != maison:
        return "cette demande ne vous est pas adressée", 0, 0.0
    if demande.etat != _diplomatie.EN_ATTENTE:
        return "cette demande n'attend plus de réponse", 0, 0.0
    if any(isinstance(g, RepondreAUnMariage) and g.demande == identifiant for g in monde.intentions_en_attente):
        return "votre réponse est déjà partie", 0, 0.0
    if not accepte:
        return None, 0, 0.0
    examen = Examen(monde) if examen is None else examen
    refuse, sujet, conjoint = refus_du_couple(examen, demande.de, demande.personne, demande.parti, demande.dot,
                                              _libres(examen))
    if refuse is None and conjoint.maison != maison:
        refuse = f"{conjoint.nom} n'est plus de la maison"
    if refuse is not None:
        return refuse, 0, 0.0
    paie = demande.dot is not None and _couple(sujet, conjoint)[0].maison == maison
    return None, demande.dot.get(FLORINS, 0) if paie else 0, demande.dot.get(GRAIN, 0.0) if paie else 0.0


# ---------- Ce que pèse une demande ----------

def peser(monde, lecture, demande, examen=None) -> dict:
    """`{accepte, total, raisons: [{regle, nom, points}]}` pour la maison à qui la demande s'adresse : ce qui ne pèse rien
    n'y est pas, et elle accepte à zéro ou plus."""
    examen = Examen(monde, lecture) if examen is None else examen
    poids = examen.regles["poids_du_mariage"]
    sujet, conjoint = (examen.famille.personnes[i] for i in (demande.personne, demande.parti))
    de, a = demande.de, demande.a
    ici, la = lecture.tete(a), lecture.tete(de)
    ecart_d_age = abs(_famille.age(sujet, examen.tick) - _famille.age(conjoint, examen.tick))
    chef = examen.est_chef(sujet)
    pesees = [("engagement", poids["engagement"]),
              ("opinion", 0 if ici == la else poids["opinion"] * lecture.opinion(ici, la)),
              ("rang", poids["rang"] * lecture.ecart(de, a)),
              ("epoux_chef", poids["epoux_chef"] * chef),
              ("epoux_heritier", poids["epoux_heritier"] * (not chef and examen.heritier(de) == sujet.id)),
              ("age", poids["age"] * max(0, ecart_d_age - poids["ecart_libre"]))]
    epouse, _epoux = _couple(sujet, conjoint)
    donneur = epouse.maison
    valeur = valeur_de_la_dot(examen, donneur, demande.dot)
    if valeur > 0:
        coutume = examen.coutume(donneur)
        part = poids["dot_au_plus"] if not coutume else min(poids["dot_au_plus"], valeur / coutume)
        regle = "dot_recue" if donneur == de else "dot_donnee"
        pesees.append((regle, poids[regle] * part))
    else:
        # L'épouse qui vient les mains vides.
        pesees.append(("sans_dot", poids["sans_dot"] * (donneur == de and not examen.est_chef(epouse))))
    raisons = [{"regle": regle, "nom": poids["noms"][regle], "points": points} for regle, points in pesees if points]
    total = math.fsum(r["points"] for r in raisons)
    return {"accepte": total >= 0, "total": total, "raisons": raisons}


# ---------- Ce qui s'écrit ----------

def _payer(examen, dot, donneur, receveur) -> None:
    from sim import guerre, paix

    monde = examen.monde
    if dot is None:
        return
    if FLORINS in dot:
        _monnaie.offrir(monde, donneur, receveur, dot[FLORINS], _monnaie.DOTS)
    elif GRAIN in dot:
        paix.envoyer_le_grain(monde, donneur, receveur, dot[GRAIN])
    else:
        rangs = _foncier.lot_d_une_dot(monde, examen.par_id[donneur], dot[TERRE])
        guerre.transmettre(monde, dot[TERRE], donneur, receveur, rangs)


def _chroniquer(monde, maison, personne, autre, dot, epoux, epouse) -> None:
    """Le fait garde les noms : un petit seigneur mort sort du monde, sa fiche avec lui."""
    famille = _famille.famille_de(monde)
    if maison in famille.suivies or maison == monde.maison_du_joueur:
        famille.chronique.append({
            "tick": monde.ticks_ecoules, "sorte": MARIAGE, "maison": maison, "personne": personne, "autre": autre,
            "dot": None if dot is None else dict(dot), "couple": [epoux.id, epouse.id], "noms": [epoux.nom, epouse.nom]})


def _partir(monde, partant) -> None:
    """Qui quitte sa maison y laisse sa place au conseil, ses élèves et son tuteur."""
    famille = _famille.famille_de(monde)
    _conseil.quitter(famille, partant.id)
    for eleve in [p for p in famille.personnes.values() if p.tuteur == partant.id]:
        _famille.ecrire(famille, replace(eleve, tuteur=None))


def _s_en_souvenir(monde, sujet, conjoint, gouvernants, petit) -> None:
    """Les époux gardent leurs noces ; qui a été marié par un autre le retient envers lui. `petit` : `conjoint` vient d'un
    petit parti, que `sujet` n'épouse pas sans déchoir."""
    from sim import cour

    for un, autre in ((sujet, conjoint), (conjoint, sujet)):
        cour.retenir(monde, un.id, autre.id, cour.NOCES)
    for individu, gouvernant in zip((sujet,) if petit else (sujet, conjoint), gouvernants):
        # Qui gouverne et se marie ne retient rien de soi (`cour.retenir`).
        if gouvernant is not None:
            cour.retenir(monde, individu.id, gouvernant.id, cour.MESALLIANCE if petit else cour.MARIAGE_ARRANGE)


def conclure(examen, sujet, conjoint, dot, petit=False) -> None:
    """La dot part, les époux se marient, l'un rejoint la maison de l'autre, et les demandes qui les retenaient tombent."""
    monde, famille = examen.monde, examen.famille
    epouse, epoux = _couple(sujet, conjoint)
    # Lus avant que l'un des deux change de maison.
    gouvernants = [_famille.gouvernant(monde, p.maison) for p in (sujet, conjoint)]
    _payer(examen, dot, epouse.maison, epoux.maison)
    vient, hote = (epoux, epouse) if examen.est_chef(epouse) else (epouse, epoux)
    _partir(monde, vient)
    # Un mariage fait d'un exilé quelqu'un de sa nouvelle maison.
    famille.exiles = tuple(i for i in famille.exiles if i != vient.id)
    _famille.ecrire(famille, replace(vient, maison=hote.maison, tuteur=None,
                                     conjoints=tuple(sorted((*vient.conjoints, hote.id)))))
    _famille.ecrire(famille, replace(hote, conjoints=tuple(sorted((*hote.conjoints, vient.id)))))
    _s_en_souvenir(monde, sujet, conjoint, gouvernants, petit)
    for un, autre in ((sujet, conjoint), (conjoint, sujet)):
        _chroniquer(monde, un.maison, un.id, autre.id, dot, epoux, epouse)
    maries = {sujet.id, conjoint.id}
    famille.demandes = [replace(d, etat=CADUQUE) if d.etat == _diplomatie.EN_ATTENTE and maries & {d.personne, d.parti}
                        else d for d in famille.demandes]


def proposer(monde, maison, personne, parti, dot) -> None:
    """La demande entre, caduque si elle ne tient plus ; avec un petit parti, le mariage se fait aussitôt."""
    examen = Examen(monde)
    refuse, sujet, conjoint = refus_du_couple(examen, maison, personne, parti, dot, _soldes(monde))
    famille = examen.famille
    if isinstance(parti, str) and parti.startswith(PETIT):
        if refuse is not None:
            return
        ne = replace(conjoint, id=_petit(examen, examen.par_id[conjoint.maison], conjoint.sexe)[1])
        _famille.ecrire(famille, ne)
        conclure(examen, sujet, ne, None, petit=True)
        return
    autre = famille.personnes.get(parti)
    if sujet is None:
        sujet = famille.personnes.get(personne)
    if sujet is None or autre is None:
        return
    tient = refuse is None and not {sujet.id, autre.id} & _attendus(famille)
    identifiant = famille.demandes_deposees
    famille.demandes_deposees += 1
    famille.demandes = [*famille.demandes, _famille.DemandeDeMariage(
        identifiant, maison, autre.maison, sujet.id, autre.id, None if dot is None else dict(dot), monde.ticks_ecoules,
        _diplomatie.EN_ATTENTE if tient else CADUQUE)]


def repondre(monde, maison, identifiant, accepte) -> None:
    """Le oui marie si tout tient encore, sinon la demande devient caduque."""
    famille = _famille.famille_de(monde)
    demande = next((d for d in famille.demandes
                    if d.identifiant == identifiant and d.a == maison and d.etat == _diplomatie.EN_ATTENTE), None)
    if demande is None:
        return
    examen = Examen(monde)
    refuse, sujet, conjoint = refus_du_couple(examen, demande.de, demande.personne, demande.parti, demande.dot,
                                              _soldes(monde))
    tient = refuse is None and conjoint.maison == maison
    if accepte and not tient:
        close = replace(demande, etat=CADUQUE)
    else:
        pesee = peser(monde, examen.lecture, demande, examen)
        close = replace(demande, etat=_diplomatie.ACCEPTEE if accepte else _diplomatie.REFUSEE,
                        reponse={"tick": monde.ticks_ecoules, "total": pesee["total"], "raisons": pesee["raisons"]})
    famille.demandes = [close if d.identifiant == identifiant else d for d in famille.demandes]
    if close.etat == _diplomatie.ACCEPTEE:
        conclure(examen, sujet, conjoint, demande.dot)


def avancer(monde) -> None:
    """Une fois par jour : une demande dont une personne meurt tombe, une demande sans réponse s'éteint, les vieilles
    sortent du monde."""
    famille = _famille.famille_de(monde)
    regles, tick = _famille.regles_de_la_famille()["mariage"], monde.ticks_ecoules
    delai, garde = _ticks(regles["jours_pour_repondre"]), _ticks(regles["demandes_gardees_jours"])
    gardees = []
    for demande in famille.demandes:
        if demande.etat == _diplomatie.EN_ATTENTE:
            if any(famille.personnes[i].mort is not None for i in (demande.personne, demande.parti)):
                demande = replace(demande, etat=CADUQUE)
            elif tick - demande.tick >= delai:
                demande = replace(demande, etat=_diplomatie.SANS_REPONSE)
        if demande.etat == _diplomatie.EN_ATTENTE or tick - demande.tick < garde:
            gardees.append(demande)
    famille.demandes = gardees
