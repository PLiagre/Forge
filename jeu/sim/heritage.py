"""Ce qu'une succession entraîne (MODELE.md, « La famille ») : le Droit, le partage entre les fils, les parts des femmes, le
prétendant, les revendications qui en naissent et la loi qu'une maison change. Les chiffres sont la table `succession` de
`data/famille.toml`.

`plan` ne fait que lire ; `executer` écrit ce qu'il a prévu. `prevoir` sert le même plan avant que le chef meure.

`sim.mariage` et `sim.diplomatie` s'importent dans les fonctions : ils lisent la vie des familles, qui lit ce module.
"""
import math
from dataclasses import dataclass, replace

import sim.constants as _constantes
from sim import conseil as _conseil
from sim import famille as _famille
from sim import famille_vie as _vie
from sim import foncier as _foncier
from sim import jauges as _jauges
from sim import monnaie as _monnaie
from sim import succession as _succession
from sim.model import _NoBadSpatialField
from sim.phrases import de, le, sujet
from sim.raisons import REGLE_HERITAGE, REGLE_PRETENDANT, Raison, Revendication

# Les sortes de faits de la chronique.
APANAGE, HERITAGE, RETOUR, CONTESTATION, PRETENDANT, LOI = ("apanage", "heritage", "retour", "contestation", "pretendant",
                                                            "loi")
SOURCE = "famille"  # la source des revendications nées des siens
# Ce qu'une réponse fait du prétendant.
TERRE, SILENCE, EXIL = "terre", "silence", "exil"
# Les lois qu'une maison peut se donner : l'élection est aux institutions.
LOIS_A_CHOISIR = ("males", "ainesse", "partage", "aptitude")
DROIT, PLUME = "droit", "plume"
_AMBITIEUX, _LOYAL = "ambitieux", "loyal"
_PLAUSIBLE, _SEIGNEURIE = "plausible", "seigneurie"
_FILS, _PETIT_ENFANT = "fils", "petit_enfant"


@dataclass(frozen=True)
class Terre(_NoBadSpatialField):
    """Une terre qui peut changer de maison : les lieux que la maison tient dans la cellule, leurs habitants et, pour un
    apanage, la petite maison dont le cadet prendrait la tête."""

    cell_id: int
    rangs: tuple
    habitants: int
    maison: str | None = None


def regles() -> dict:
    return _famille.regles_de_la_famille()["succession"]


def _majeur(monde, individu) -> bool:
    return _famille.age(individu, monde.ticks_ecoules) >= _famille.regles_de_la_famille()["ages"]["majorite"]


def _par_age(personnes) -> list:
    return sorted(personnes, key=lambda p: (p.naissance, p.id))


def _noter(monde, sorte, maison, personne, autre=None, **plus):
    _vie._noter(monde.famille, monde.ticks_ecoules, sorte, maison, personne, autre, **plus)


def nom_du_pays(monde, maison) -> str:
    """Le nom du pays que la maison tient (`pays_servis.noms_des_pays_tenus`), sinon le sien. Il se lit dans les tables ;
    les places du monde, une demi-seconde, ne se relisent que pour une maison qui règne sur plusieurs pays."""
    from sim.maisons import charger_maisons
    from sim.pays_servis import identifiant_de_puissance, noms_des_pays_tenus, regne
    from sim.puissances import charger_table
    from sim.seigneuries import charger_seigneuries, numero_de_seigneurie

    fiche, table = _vie.index_du_registre(monde)[maison], charger_table()
    if fiche.sorte == _SEIGNEURIE:
        numero = numero_de_seigneurie(maison)
        return next(s.nom for s in charger_seigneuries(table=table) if s.id == numero)
    regnes = regne(maison, None, charger_maisons())
    if len(regnes) > 1:
        return noms_des_pays_tenus(monde).get(maison) or fiche.nom
    noms = {identifiant_de_puissance(p.id): p.nom for p in table.puissances}
    return noms[regnes[0]] if regnes else fiche.nom


# ---------- Le Droit ----------

def droit_a_la_succession(monde, maison, titre, nouveau) -> float:
    """Le Droit de qui hérite à ce titre ; `nouveau` None : un homme fait, que personne ne connaît encore."""
    chiffres, regles_jauges = regles(), _vie.regles_des_jauges()
    jauge = regles_jauges.jauges[DROIT]
    avant = _jauges.etat(monde, maison, regles_jauges)[DROIT]
    droit = chiffres["droit"][titre] + chiffres["part_du_droit_ancien"] * (avant - jauge["neutre"])
    if nouveau is not None:
        droit += 0 if _majeur(monde, nouveau) else chiffres["mineur"]
        droit += chiffres["femme"] if nouveau.sexe == _famille.FEMME else 0
    return min(jauge["maximum"], max(jauge["minimum"], droit))


def droit_releve(monde, maison, droit, regles_jauges) -> float:
    """Le Droit d'une maison suivie après un mois : sous son neutre, et sous un chef majeur, le temps l'assoit."""
    neutre = regles_jauges.jauges[DROIT]["neutre"]
    if droit >= neutre:
        return droit
    chef = _famille.chef_de(monde, maison)
    if chef is None or not _majeur(monde, chef):
        return droit
    return min(neutre, droit + regles()["droit_par_mois"])


# ---------- Les terres ----------

def _lieux_tenus(monde, maison) -> list:
    """Les `(cell_id, rang)` que la maison tient elle-même."""
    noms = getattr(monde.routes_des_lieux, "noms", ())
    if maison not in noms:
        return []
    return [(cid, rang) for cid, rang, _jours in monde.routes_des_lieux.lieux_du_maitre(noms.index(maison))]


def habitants_tenus(monde, maison) -> int:
    return sum(monde.cells[cid].lieux[rang].population for cid, rang in _lieux_tenus(monde, maison))


def _lots(monde, maison) -> list:
    """Les terres que la maison peut détacher (`foncier.detachables`, `foncier.retenue`) : d'un seul tenant par cellule hors
    de celle de son siège, village par village dans celle-ci."""
    fiche = _vie.index_du_registre(monde)[maison]
    lots = []
    for cid in sorted({cid for cid, _rang in _lieux_tenus(monde, maison)}):
        rangs = _foncier.detachables(monde, fiche, cid)
        if not rangs or _foncier.retenue(monde, maison, cid) is not None:
            continue
        for part in [(rang,) for rang in rangs] if cid == fiche.cell_id else [rangs]:
            lots.append(Terre(cid, part, _foncier.habitants_du_lot(monde, cid, part)))
    return lots


def lieux_detachables(monde, maison) -> int:
    """Le nombre de lieux que la maison peut détacher."""
    return sum(len(terre.rangs) for terre in _lots(monde, maison))


def _personnes_retenues(monde) -> set:
    """Les personnes que le monde nomme encore ailleurs : parents, époux, tuteurs, conseillers, partis, chroniqués. Les liens
    d'une cour et les complots ne retiennent personne : leur fait garde les noms."""
    from sim.complot import FAITS
    from sim.cour import LIENS

    famille = monde.famille
    retenues = set()
    for p in famille.personnes.values():
        retenues.update((p.pere, p.mere, p.tuteur, p.pere_attendu, *p.conjoints))
    retenues.update(t["personne"] for places in famille.conseils.values() for t in places.values())
    retenues.update(i for d in famille.demandes for i in (d.personne, d.parti))
    retenues.update(f[champ] for f in famille.chronique if f["sorte"] not in (*LIENS, *FAITS) for champ in ("personne", "autre"))
    retenues.update(famille.meneurs.values())
    return retenues


def _maisons_libres(monde, maison) -> list:
    """Les fiches des petites maisons dont un cadet peut prendre la tête : vassales directes, que rien ne suit, que le
    joueur n'a pas, où ne vit que leur seigneur et que le monde ne nomme pas ailleurs."""
    famille = monde.famille
    candidates = [v for v in _vie.vassaux_directs(monde, maison)
                  if v.sorte == _PLAUSIBLE and v.cell_id is not None and v.id not in famille.suivies
                  and v.id != monde.maison_du_joueur]
    if not candidates:
        return []
    retenues, libres = _personnes_retenues(monde), []
    for v in candidates:
        chef = _famille.chef_de(monde, v.id)
        if chef is not None and chef.id not in retenues and famille.membres.get(v.id) == (chef.id,):
            libres.append(v)
    return libres


def _la_maison(monde, libres, cell_id) -> str:
    """La petite maison que la terre d'une cellule appelle : celle qui y siège, à défaut dans une cellule voisine, à défaut
    n'importe laquelle ; à plusieurs, la plus petite par identifiant."""
    from sim.engine import _topologie

    voisines = _topologie(monde)["voisines"].get(cell_id, ())
    return min(libres, key=lambda v: (v.cell_id != cell_id, v.cell_id not in voisines, v.id)).id


def terres_possibles(monde, maison) -> list:
    """Les terres que la maison peut donner en apanage à un cadet (`Terre`, la petite maison qu'il prendrait nommée)."""
    if _vie.index_du_registre(monde)[maison].sorte == _famille.INSTITUTION:
        return []
    lots = _lots(monde, maison)
    libres = _maisons_libres(monde, maison) if lots else []
    return [replace(t, maison=_la_maison(monde, libres, t.cell_id)) for t in lots] if libres else []


def _la_plus_petite(terres):
    return min(terres, key=lambda t: (t.habitants, t.cell_id, t.rangs), default=None)


def _des_villages(villages, part) -> Terre | None:
    """Les villages de la cellule du siège qu'un cadet reçoit ensemble : du moins peuplé au plus peuplé, tant que leurs
    habitants tiennent dans sa `part`, au moins un."""
    retenus, habitants = [], 0
    for village in sorted(villages, key=lambda t: (t.habitants, t.rangs)):
        if retenus and habitants + village.habitants > part:
            break
        retenus.append(village)
        habitants += village.habitants
    if not retenus:
        return None
    return Terre(retenus[0].cell_id, tuple(rang for v in retenus for rang in v.rangs), habitants)


def _terre_du_partage(terres, habitants):
    """La plus peuplée de celles qui ne dépassent pas la part d'une terre, à défaut la plus petite."""
    petites = [t for t in terres if t.habitants <= regles()["part_d_une_terre"] * habitants]
    return min(petites, key=lambda t: (-t.habitants, t.cell_id)) if petites else _la_plus_petite(terres)


def _apanage_de(monde, maison, identifiant) -> str | None:
    """La petite maison que cette personne tient de `maison`, ou None."""
    famille = monde.famille
    sienne = famille.personnes[identifiant].maison
    apanage = famille.apanages.get(sienne)
    if apanage is None or apanage["tronc"] != maison or monde.chefs[sienne]["personnage"] != identifiant:
        return None
    return sienne


def terre_du_pretendant(monde, maison, identifiant) -> Terre | None:
    """La plus petite terre qu'on donnerait à ce prétendant ; qui tient déjà un apanage la reçoit chez lui."""
    sienne = _apanage_de(monde, maison, identifiant)
    if sienne is None:
        return _la_plus_petite(terres_possibles(monde, maison))
    terre = _la_plus_petite(_lots(monde, maison))
    return None if terre is None else replace(terre, maison=sienne)


def _retirer(famille, individu):
    """La personne sort du monde sans mourir."""
    restants = tuple(i for i in famille.membres.get(individu.maison, ()) if i != individu.id)
    if restants:
        famille.membres[individu.maison] = restants
    else:
        famille.membres.pop(individu.maison, None)
    del famille.personnes[individu.id]


def _les_siens(monde, individu) -> list:
    """La personne, ses époux et ses enfants non mariés qui vivent dans sa maison."""
    famille = monde.famille
    partent = [p for p in _famille.vivants(monde, individu.maison)
               if p.id == individu.id or individu.id in p.conjoints
               or (not p.conjoints and individu.id in (p.pere, p.mere))]
    return [famille.personnes[individu.id], *(p for p in _par_age(partent) if p.id != individu.id)]


def _donner(monde, maison, identifiant, terre):
    """Le cadet et les siens prennent la tête de la petite maison de `terre`, ou la terre rejoint l'apanage qu'il tient."""
    from sim import cour, guerre

    famille, tick = monde.famille, monde.ticks_ecoules
    recue = terre.maison
    # Qui gouverne au moment du geste est celui qui donne.
    donneur = _famille.gouvernant(monde, maison)
    if _apanage_de(monde, maison, identifiant) == recue:
        ligne = famille.apanages[recue]
        famille.apanages[recue] = {**ligne, "autres": [*ligne["autres"], [terre.cell_id, list(terre.rangs)]]}
    else:
        ancien = _famille.chef_de(monde, recue)
        _avant, _virgule, seigneurie = ancien.nom.partition(_vie.SEIGNEUR)
        _retirer(famille, ancien)
        tronc = _famille.fiche_de_famille(famille, maison)
        for p in _les_siens(monde, famille.personnes[identifiant]):
            _famille.ecrire(famille, replace(p, maison=recue, tuteur=None))
        monde.chefs = {**monde.chefs, recue: {"personnage": identifiant, "lacune": None}}
        famille.regnes[recue] = {"depuis": tick, "titre": _vie.FONDATEUR, "avant": None}
        famille.apanages[recue] = {"tronc": maison, "cell_id": terre.cell_id, "rangs": list(terre.rangs), "autres": [],
                                   "nom": tronc["nom"], "culture": tronc["culture"], "terre": seigneurie, "depuis": tick}
        famille.suivies = tuple(sorted({*famille.suivies, recue}))
    guerre.transmettre(monde, terre.cell_id, maison, recue, terre.rangs)
    cour.retenir(monde, identifiant, donneur.id, cour.TERRE_DONNEE)
    _noter(monde, APANAGE, maison, identifiant, cell_id=terre.cell_id, terre=famille.apanages[recue]["terre"], chez=recue)


def apanager(monde, maison, identifiant, cell_id) -> bool:
    """La maison donne à l'un des siens ce qu'elle détache de cette cellule (dans celle de son siège, un village) ; faux
    quand elle ne le peut pas."""
    sienne = _apanage_de(monde, maison, identifiant)
    terres = terres_possibles(monde, maison) if sienne is None else [replace(t, maison=sienne) for t in _lots(monde, maison)]
    terre = _la_plus_petite([t for t in terres if t.cell_id == cell_id])
    if terre is None:
        return False
    _donner(monde, maison, identifiant, terre)
    return True


def rendre_l_apanage(monde, maison):
    """Une maison apanagée qui s'éteint, ou dont le seigneur s'en va : les lieux de l'apanage qu'elle tient encore
    reviennent au tronc, un petit seigneur la reprend et elle n'est plus suivie."""
    from sim import guerre

    famille, tick = monde.famille, monde.ticks_ecoules
    apanage = famille.apanages.pop(maison)
    defunt = _famille.chef_de(monde, maison)
    rendues = False
    for cid, rangs in ((apanage["cell_id"], apanage["rangs"]), *apanage["autres"]):
        tenus = [rang for rang in rangs if monde.cells[cid].lieux[rang].maitre == maison]
        if tenus:
            guerre.transmettre(monde, cid, maison, apanage["tronc"], tenus)
            rendues = True
    if rendues:
        _noter(monde, RETOUR, apanage["tronc"], defunt.id, cell_id=apanage["cell_id"], terre=apanage["terre"])
    famille.suivies = tuple(m for m in famille.suivies if m != maison)
    # Parti en exil ou mort, il ne mène plus les armées de la maison.
    _famille.quitter_l_armee(famille, personne=defunt.id)
    for table in (famille.lois, famille.contestations, famille.conseils):
        table.pop(maison, None)
    fiche = _vie.index_du_registre(monde)[maison]
    identifiant = _vie._nouvel_identifiant(famille, maison)
    liste = _vie._noms()["aires"][monde.aires_des_terres[fiche.cell_id]]["prenoms"]
    prenom = _vie._choisir(monde, liste, "prenom", identifiant)
    nom = f"{prenom}{_vie.SEIGNEUR}{apanage['terre']}" if apanage["terre"] else prenom
    ages = _famille.regles_de_la_famille()["inconnus"]["age_du_fils_d_un_petit_seigneur"]
    _famille.ecrire(famille, _vie._adulte_neuf(monde, maison, identifiant, prenom, nom, ages,
                                               _famille.regles_de_la_famille()))
    monde.chefs = {**monde.chefs, maison: {"personnage": identifiant, "lacune": None}}
    famille.regnes[maison] = {"depuis": tick, "titre": _vie.FILS, "avant": defunt.id}


# ---------- Ce qu'une succession donnerait ----------

def _fils_du_partage(monde, maison, defunt, nouveau) -> list:
    """Les fils majeurs du mort qui vivent dans la maison et n'en sont pas le chef, par âge."""
    fils = [p for p in _famille.vivants(monde, maison)
            if p.id not in (defunt.id, nouveau) and p.sexe == _famille.HOMME and _famille.BATARD not in p.traits
            and defunt.id in (p.pere, p.mere) and _majeur(monde, p)]
    return _par_age(fils)[:regles()["freres_au_plus"]]


def _le_partage(monde, maison, defunt, nouveau) -> list:
    """[(fils, `Terre`, la petite maison qu'il prend nommée)] quand la loi partage."""
    if not _famille.regles_de_la_famille()["lois"][_succession.loi(monde, maison)]["partage"]:
        return []
    fils = _fils_du_partage(monde, maison, defunt, nouveau)
    lots = _lots(monde, maison) if fils else []
    libres = _maisons_libres(monde, maison) if lots else []
    if not libres:
        return []
    siege = _vie.index_du_registre(monde)[maison].cell_id
    habitants = habitants_tenus(monde, maison)
    # Les villages de la cellule du siège se partagent entre les cadets servis.
    part = regles()["part_d_une_terre"] * habitants / min(len(fils), len(libres))
    partage = []
    for cadet in fils[:len(libres)]:
        villages = _des_villages([t for t in lots if t.cell_id == siege], part)
        terres = [t for t in lots if t.cell_id != siege] + ([] if villages is None else [villages])
        terre = _terre_du_partage(terres, habitants)
        if terre is None:
            break
        recue = _la_maison(monde, libres, terre.cell_id)
        partage.append((cadet.id, replace(terre, maison=recue)))
        libres = [v for v in libres if v.id != recue]
        lots = [t for t in lots if t.cell_id != terre.cell_id or set(t.rangs).isdisjoint(terre.rangs)]
    return partage


def _femmes_a_part(monde, maison, defunt, nouveau) -> list:
    """Les filles puis les sœurs du mort, par âge, qui vivent par mariage dans une autre maison suivie."""
    famille = monde.famille

    def parente(femmes) -> list:
        return _par_age([p for p in famille.personnes.values()
                         if p.mort is None and p.sexe == _famille.FEMME and p.id not in (defunt.id, nouveau)
                         and _famille.BATARD not in p.traits and femmes(p)])

    filles = parente(lambda p: defunt.id in (p.pere, p.mere))
    soeurs = parente(lambda p: (defunt.pere is not None and p.pere == defunt.pere)
                     or (defunt.mere is not None and p.mere == defunt.mere))
    retenues = []
    for femme, lien in [*((p, "fille") for p in filles), *((p, "sœur") for p in soeurs if p not in filles)]:
        chez = femme.maison
        if (chez != maison and chez in famille.suivies and monde.chefs[chez]["personnage"] != femme.id
                and any(famille.personnes[i].maison == chez for i in femme.conjoints)):
            retenues.append((femme, lien))
    return retenues[:regles()["parts_des_femmes_au_plus"]]


def _les_parts(monde, maison, defunt, nouveau, heritiers, prises) -> tuple:
    """`(héritages, réclamations)` des femmes quand le mort ne laisse ni fils ni petit-fils : `[(femme, maison, Terre ou
    None)]` et `[(femme, hôte, cible, lien)]`. `prises` : les `(cell_id, rang)` déjà partis au partage. Chacune reçoit un
    seul lieu dans la cellule du siège, la terre d'une cellule ailleurs."""
    from sim import mariage

    famille = monde.famille
    if nouveau is not None and famille.personnes[nouveau].sexe == _famille.FEMME:
        return [], []
    if any(titre in (_FILS, _PETIT_ENFANT) and famille.personnes[i].sexe == _famille.HOMME for i, titre in heritiers):
        return [], []
    femmes = _femmes_a_part(monde, maison, defunt, nouveau)
    if not femmes:
        return [], []
    examen, prises = mariage.Examen(monde), set(prises)
    heritages, reclamations = [], []
    for femme, lien in femmes:
        chez = femme.maison
        terre = _la_plus_petite([t for t in _lots(monde, maison)
                                 if prises.isdisjoint((t.cell_id, rang) for rang in t.rangs)
                                 and mariage.refus_de_la_terre(examen, t.cell_id, maison, chez, enclave=True) is None])
        if terre is not None:
            prises.update((terre.cell_id, rang) for rang in terre.rangs)
        heritages.append((femme.id, chez, terre))
        lecture = examen.lecture
        ici, la = lecture.tete(chez), lecture.tete(maison)
        if lecture.traite(ici) and lecture.traite(la) and ici != la and not lecture.lies(ici, la):
            reclamations.append((femme.id, ici, la, lien))
    return heritages, reclamations


def _contestants(monde, maison, defunt, nouveau, titre, droit, apanages) -> list:
    """`[(personne, chance)]` des majeurs mâles du sang qui pourraient réclamer la place, dans l'ordre où ils la tirent ;
    `apanages` : ceux qui viennent de recevoir une terre. Ce que chacun pense du nouveau chef compte, sans ce qui tient aux
    charges, aux héritiers et au Droit : il n'est pas encore le chef quand le plan se lit."""
    from sim import cour

    if nouveau is None or titre == _vie.LOINTAIN:
        return []
    famille, chiffres = monde.famille, regles()["contestation"]
    chef = famille.personnes[nouveau]
    mineur = not _majeur(monde, chef)
    socle = (chiffres["base"]
             + chiffres["par_point"] * max(0, _vie.regles_des_jauges().jauges[DROIT]["neutre"] - droit)
             + (chiffres["mineur"] if mineur else 0)
             + (chiffres["aptitude"] if _succession.loi(monde, maison) == _succession.APTITUDE else 0))
    conseil = {t["personne"] for t in famille.conseils.get(maison, {}).values()}
    # Qui tient la régence ne siège pas.
    if mineur:
        conseil.discard(_famille.qui_gouverne(monde, maison, chef, (defunt.id,)).id)
    lus, lecture = [], cour.Lecture(monde, maison)
    borne = lecture.regles.regles["borne"]
    for identifiant, _titre in _succession.ordre(monde, maison, _vie.regles_des_jauges(), chef=chef, sans=(defunt.id,)):
        individu = famille.personnes[identifiant]
        if (individu.sexe != _famille.HOMME or not _majeur(monde, individu)
                or _famille.prisonnier(monde, identifiant)):
            continue
        chance = socle
        for trait in (_AMBITIEUX, _LOYAL):
            chance *= chiffres[trait] if trait in individu.traits else 1
        chance *= chiffres["conseiller"] if identifiant in conseil else 1
        chance *= chiffres["apanage"] if identifiant in apanages else 1
        avis = 1 - lecture.opinion(identifiant, nouveau, rang=False) / borne
        chance *= min(chiffres["opinion_au_plus"], max(chiffres["opinion_au_moins"], avis))
        lus.append((identifiant, min(chiffres["au_plus"], chance)))
    return lus


def plan(monde, maison, defunt, nouveau, titre, heritiers) -> dict:
    """Ce que la mort de `defunt` entraîne dans une maison suivie, sans rien écrire. `nouveau` : l'identifiant de
    l'héritier, None pour un inconnu ; `heritiers` : `succession.ordre` lu du mort."""
    droit = droit_a_la_succession(monde, maison, titre, None if nouveau is None else monde.famille.personnes[nouveau])
    lu = {"droit": droit, "partage": [], "heritages": [], "reclamations": [], "contestants": []}
    if _vie.index_du_registre(monde)[maison].sorte == _famille.INSTITUTION:
        return lu
    lu["partage"] = _le_partage(monde, maison, defunt, nouveau)
    lu["heritages"], lu["reclamations"] = _les_parts(monde, maison, defunt, nouveau, heritiers,
                                                     [(t.cell_id, rang) for _fils, t in lu["partage"] for rang in t.rangs])
    lu["contestants"] = _contestants(monde, maison, defunt, nouveau, titre, droit, {f for f, _t in lu["partage"]})
    return lu


def executer(monde, maison, defunt, lu):
    """Écrit le plan d'une succession, le nouveau chef posé."""
    from sim import guerre

    famille, tick = monde.famille, monde.ticks_ecoules
    regles_jauges = _vie.regles_des_jauges()
    ecart = lu["droit"] - _jauges.etat(monde, maison, regles_jauges)[DROIT]
    if ecart:
        _jauges.deplacer_les_jauges(monde, maison, {DROIT: ecart}, regles_jauges)
    for cadet, terre in lu["partage"]:
        _donner(monde, maison, cadet, terre)
    for femme, chez, terre in lu["heritages"]:
        if terre is None:
            continue
        guerre.transmettre(monde, terre.cell_id, maison, chez, terre.rangs)
        for ou in (maison, chez):
            _noter(monde, HERITAGE, ou, femme, defunt.id, cell_id=terre.cell_id)
    for femme, hote, cible, lien in lu["reclamations"]:
        individu = famille.personnes[femme]
        texte = f"{individu.nom}, {lien} {de(defunt.nom)}, avait sa part {de(nom_du_pays(monde, cible))}"
        _reclamer(monde, femme, hote, cible, REGLE_HERITAGE, texte, "Héritage")
    for identifiant, chance in lu["contestants"]:
        if _famille.tirage(monde.graine_de_la_famille, CONTESTATION, maison, identifiant, tick) < chance:
            famille.contestations[maison] = {"pretendant": identifiant, "depuis": tick}
            _noter(monde, CONTESTATION, maison, identifiant)
            return


def prevoir(monde, maison) -> dict | None:
    """Ce que donnerait aujourd'hui la mort du chef, par les fonctions mêmes de la succession ; None sans chef.
    `heritier` None : un inconnu prendrait la place. `terres` : `[(personne, maison qui reçoit, Terre, pourquoi)]`.
    `contestation` : `(personne, chance)` la plus probable, ou None."""
    famille, chef = _famille.famille_de(monde), _famille.chef_de(monde, maison)
    if chef is None:
        return None
    fiche = _vie.index_du_registre(monde)[maison]
    heritiers = _succession.ordre(monde, maison, _vie.regles_des_jauges()) if famille.membres.get(maison) else []
    nouveau, titre = heritiers[0] if heritiers else (None, _vie.titre_a_defaut(monde, fiche))
    lu = {"heritier": nouveau, "titre": titre, "terres": [], "contestation": None,
          "droit": _jauges.etat(monde, maison, _vie.regles_des_jauges())[DROIT]}
    if maison not in famille.suivies or (not heritiers and _vie.s_eteint(monde, maison)):
        return lu
    suite = plan(monde, maison, chef, nouveau, titre, heritiers)
    lu["droit"] = suite["droit"]
    lu["terres"] = ([(fils, t.maison, t, "partage") for fils, t in suite["partage"]]
                    + [(femme, chez, t, "heritage") for femme, chez, t in suite["heritages"] if t is not None])
    lu["contestation"] = max(suite["contestants"], key=lambda c: c[1], default=None)
    return lu


# ---------- Les revendications ----------

def _reclamer(monde, personne, hote, cible, regle, texte, nom):
    famille, tick = monde.famille, monde.ticks_ecoules
    fin = tick + regles()["pretendant"]["annees"] * _constantes.CALENDAR_DAYS_PER_YEAR // _constantes.TICK_DURATION_DAYS
    famille.droits = [*famille.droits, {"personne": personne, "maison": hote, "cible": cible, "regle": regle,
                                        "debut": tick, "fin": fin, "texte": texte}]
    raison = Raison(regle, texte, nom, _constantes.date_de_tick(tick)["annee"], SOURCE)
    monde.revendications = (*monde.revendications, Revendication(hote, cible, raison))


def _cle_d_un_droit(droit) -> tuple:
    return droit["maison"], droit["cible"], droit["regle"], droit["texte"]


def avancer_les_droits(monde):
    """Retire les revendications dont la personne est morte ou le terme passé, et elles seules."""
    famille, tick = monde.famille, monde.ticks_ecoules

    def tient(droit):
        individu = famille.personnes.get(droit["personne"])
        return droit["fin"] > tick and individu is not None and individu.mort is None

    gardes = [d for d in famille.droits if tient(d)]
    if len(gardes) == len(famille.droits):
        return
    perdues = {_cle_d_un_droit(d) for d in famille.droits} - {_cle_d_un_droit(d) for d in gardes}
    famille.droits = gardes
    monde.revendications = tuple(
        r for r in monde.revendications
        if r.raison.source != SOURCE or (r.maison, r.cible, r.raison.regle, r.raison.texte) not in perdues)


# ---------- Le prétendant ----------

def contestation_de(monde, maison):
    """Le prétendant de la maison, tant qu'il vit chez elle ou dans un apanage d'elle et n'en est pas le chef ; sinon
    None."""
    famille = _famille.famille_de(monde)
    lue = None if famille is None else famille.contestations.get(maison)
    if lue is None:
        return None
    individu = famille.personnes.get(lue["pretendant"])
    if (individu is None or individu.mort is not None or individu.id == monde.chefs[maison]["personnage"]
            or _famille.prisonnier(monde, individu.id)):
        return None
    apanage = famille.apanages.get(individu.maison)
    du_lignage = individu.maison == maison or (apanage is not None and apanage["tronc"] == maison)
    return individu if du_lignage else None


def verifier_les_contestations(monde):
    famille = monde.famille
    for maison in [m for m in famille.contestations if contestation_de(monde, m) is None]:
        del famille.contestations[maison]


def lien_au_chef(monde, maison, individu) -> str:
    """Ce que le prétendant est au chef : « son frère », « son oncle »…"""
    famille, chef = monde.famille, _famille.chef_de(monde, maison)
    pere = None if chef.pere is None else famille.personnes[chef.pere]
    if pere is not None and pere.pere is not None and individu.pere == pere.pere and individu.id != pere.id:
        return "son oncle"
    titres = _famille.regles_de_la_famille()["titres"]
    titre = _succession._Parente(famille, chef, False).titre(individu)
    nom = titres[titre][individu.sexe].lower()
    return f"son {nom}" if titre != "parent" else "un parent"


def prix_du_silence(monde, maison) -> int:
    """Les florins qui achètent un prétendant : tant de mois de recettes ordinaires, au moins tant, en nombre rond."""
    chiffres, etat = regles()["pretendant"], _monnaie.monnaie_de(monde)
    recettes = 0.0
    if etat is not None:
        # Avant le premier mois clos, la prévision tient lieu de recettes.
        recettes = (_monnaie.recettes_ordinaires(etat, maison) if monde.ticks_ecoules >= _constantes.FENETRE_FLUX_TICKS
                    else _monnaie.recettes_prevues(monde, maison))
    return _foncier._arrondi(max(chiffres["florins_au_moins"], chiffres["mois_de_recettes"] * recettes))


def hote_du_pretendant(lecture, maison) -> str | None:
    """Le prince chez qui un prétendant chassé de cette maison irait : un pays qui traite, de même foi, voisin ou à
    portée, que ni l'alliance, ni l'hommage, ni un suzerain commun ne lient à elle ; celui qui l'a poussé à réclamer, sinon
    le plus fort de ceux qui l'estiment le moins."""
    from sim import mariage

    monde, par_id = lecture.monde, lecture.par_id
    ici = lecture.tete(maison)
    foi = mariage.foi(monde, par_id, maison)
    if foi is None:
        return None
    princes = [m for m in lecture.pays
               if m != ici and _famille.chef_de(monde, m) is not None and mariage.foi(monde, par_id, m) == foi
               and m not in lecture.allies(ici) and not lecture.lies(m, ici) and not lecture.du_meme_suzerain(m, ici)
               and (lecture.se_touchent(m, ici) or lecture.a_portee(m, ici))]
    appui = _famille.famille_de(monde).contestations.get(maison, {}).get("appui")
    return min(princes, key=lambda m: (m != appui, lecture.opinion(m, ici), -lecture.hommes(m), m), default=None)


def refus_du_choix(monde, maison, identifiant, action, libres) -> str | None:
    """Pourquoi la maison ne peut pas faire cela de son prétendant ; `libres` : ses pièces que rien n'engage."""
    if action == TERRE and terre_du_pretendant(monde, maison, identifiant) is None:
        return "vous n'avez pas de terre à lui donner"
    if action == SILENCE:
        siege = _vie.index_du_registre(monde)[maison].cell_id
        if _monnaie.monnaie_de(monde) is None or siege not in monde.cells:
            return "votre siège est hors de la carte : aucune pièce ne peut lui être comptée"
        prix = prix_du_silence(monde, maison)
        if libres < prix:
            return _monnaie.refus_faute_de_pieces(prix, max(0.0, libres))
    return None


def _exiler(monde, maison, individu):
    """Le prétendant et les siens partent chez un prince, qui soutiendra son droit ; sans prince, il reste."""
    from sim import diplomatie, mariage

    famille = monde.famille
    hote = hote_du_pretendant(diplomatie.Lecture(monde), maison)
    if hote is None:
        return
    ancienne = individu.maison
    cible = diplomatie.Lecture(monde).tete(maison)
    seigneur = ancienne in famille.apanages and monde.chefs[ancienne]["personnage"] == individu.id
    partants = _les_siens(monde, individu)
    famille.exiles = tuple(sorted({*famille.exiles, *(p.id for p in partants)}))
    for p in partants:
        mariage._partir(monde, p)
        _famille.ecrire(famille, replace(famille.personnes[p.id], maison=hote, tuteur=None))
    if seigneur:
        rendre_l_apanage(monde, ancienne)
    pays, chez = nom_du_pays(monde, cible), nom_du_pays(monde, hote)
    texte = f"{individu.nom} réclame {le(pays)} : {sujet(chez)} soutient son droit"
    _reclamer(monde, individu.id, hote, cible, REGLE_PRETENDANT, texte, "Prétendant")
    _noter(monde, PRETENDANT, maison, individu.id, hote=chez)


def trancher(monde, maison, action, florins=0):
    """La maison a répondu de son prétendant : la terre, les florins comptés au dépôt (`florins`) ou l'exil. L'affaire
    est close."""
    individu = contestation_de(monde, maison)
    if individu is None:
        return
    famille = monde.famille
    if action == TERRE:
        _donner(monde, maison, individu.id, terre_du_pretendant(monde, maison, individu.id))
    elif action == SILENCE:
        fiche = _vie.index_du_registre(monde)[maison]
        _monnaie.payer(monde, maison, florins or prix_du_silence(monde, maison), _monnaie.SUCCESSION, fiche.cell_id)
        _famille.ecrire(famille, replace(individu, traits=tuple(t for t in individu.traits if t != _AMBITIEUX)))
        from sim import cour
        cour.retenir(monde, individu.id, _famille.gouvernant(monde, maison).id, cour.SILENCE_PAYE)
    else:
        _exiler(monde, maison, individu)
    famille.contestations.pop(maison, None)


def tient_encore(monde, maison, action, florins=0) -> bool:
    """Vrai si la réponse déposée peut encore se faire."""
    individu = contestation_de(monde, maison)
    if action == TERRE:
        return terre_du_pretendant(monde, maison, individu.id) is not None
    if action == SILENCE:
        libres = _monnaie.tresor_de(monde, maison)
        return (refus_du_choix(monde, maison, individu.id, action, libres) is None
                and libres >= (florins or prix_du_silence(monde, maison)))
    return True


# ---------- La loi ----------

def plume_de_la_loi() -> float:
    return regles()["changer_la_loi"]["plume"]


def refus_de_la_loi(monde, maison, loi) -> str | None:
    """Pourquoi la maison ne se donne pas cette loi, la Plume mise à part."""
    famille = _famille.famille_de(monde)
    fiche = _vie.index_du_registre(monde).get(maison) if isinstance(maison, str) else None
    if fiche is None:
        return f"maison inconnue ou mal formée : {maison!r}"
    chef = None if famille is None else _famille.chef_de(monde, maison)
    if chef is None:
        return f"maison sans chef : {maison}"
    if fiche.sorte == _famille.INSTITUTION:
        return "une institution élit son chef : elle n'a pas de loi à changer"
    if maison not in famille.suivies:
        return "la famille de cette maison n'est pas connue"
    if loi not in LOIS_A_CHOISIR:
        return f"loi de succession inconnue : {loi!r} ({', '.join(LOIS_A_CHOISIR)})"
    if _succession.loi(monde, maison) == loi:
        return "c'est déjà la loi de votre maison"
    if not _majeur(monde, chef):
        return f"{chef.nom} est mineur : il ne change pas la loi de sa maison"
    changee = famille.lois.get(maison)
    if changee is not None and changee["chef"] == chef.id:
        return "la loi a déjà changé sous ce règne"
    # Un règne d'avant 1400 se compte depuis le premier jour.
    depuis = famille.regnes.get(maison, {}).get("depuis", 0)
    annees = regles()["changer_la_loi"]["annees_de_regne"]
    reste = math.ceil(annees * _constantes.CALENDAR_DAYS_PER_YEAR
                      - (monde.ticks_ecoules - depuis) * _constantes.TICK_DURATION_DAYS)
    if reste > 0:
        return f"{chef.nom} règne depuis trop peu : la loi ne changera que dans {reste} jour{'' if reste <= 1 else 's'}"
    cout = {DROIT: regles()["changer_la_loi"]["droit"]}
    return _jauges.verifier_baisses(monde, maison, cout, _vie.regles_des_jauges())


def changer_la_loi(monde, maison, loi):
    """Au tick : sans effet si la maison ne le peut plus ou si sa Plume n'y suffit plus."""
    regles_jauges, chiffres = _vie.regles_des_jauges(), regles()["changer_la_loi"]
    if (refus_de_la_loi(monde, maison, loi) is not None
            or _jauges.etat(monde, maison, regles_jauges)[PLUME] < chiffres["plume"]):
        return
    famille, chef = monde.famille, _famille.chef_de(monde, maison)
    _jauges.depenser(monde, maison, {PLUME: chiffres["plume"]}, regles_jauges)
    _jauges.deplacer_les_jauges(monde, maison, {DROIT: chiffres["droit"]}, regles_jauges)
    famille.lois[maison] = {"loi": loi, "chef": chef.id, "depuis": monde.ticks_ecoules}
    _noter(monde, LOI, maison, chef.id, loi=loi)
