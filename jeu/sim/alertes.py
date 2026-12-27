"""Ce qui réclame l'œil d'une maison : ses alertes du jour, et les nouvelles de l'année.

Une vue dérivée, lue sur l'état du monde au tick courant : rien ne se stocke, rien ne s'écrit. Une alerte dure tant que
sa cause dure, ou quelques jours après un fait d'un jour, puis se tait. Une nouvelle est un fait daté que le monde garde
déjà : une guerre, une place prise, une bataille, une paix, un hommage, un feu, une fièvre, une famine, un chantier achevé.

Les seuils, les durées et les noms sont ceux de `data/alertes.toml`. Une maison veille sur ses lieux et sur ceux de ses
vassaux : la guerre et la famine s'y signalent partout, le grain et les chantiers chez elle seule.
"""
import functools
import math
from pathlib import Path
import tomllib
from types import SimpleNamespace
from typing import NamedTuple

import sim.constants as _constantes
from sim import batiments as _batiments, cite as _cite, evenements as _evenements, guerre as _guerre
from sim import paix as _paix, quartiers as _quartiers, rencontres as _rencontres
from sim.chantiers import salaire_journee_kg
from sim.departs import ration_journaliere, reserve_en_jours
from sim.maisons import charger_maisons
from sim.model import lire_stock_marchandise
from sim.noms import nom_de_seigneur
from sim.pays_servis import noms_des_pays_tenus
from sim.province_servie import A_UN_VASSAL, A_VOUS, ecrire_masse
from sim.puissances import charger_table
from sim.raisons import chaine, en_conflit, index_des_maisons, lignee_du_registre
from sim.site1400 import villes_dessinees

_CHEMIN = Path(__file__).parents[1] / "data" / "alertes.toml"
DANGER, ATTENTION, INFORMATION, BONNE = "danger", "attention", "information", "bonne"
GRAVITES = (DANGER, ATTENTION, INFORMATION, BONNE)
SIEGE, ATTAQUE, BATAILLE, FAMINE, FIEVRE, INCENDIE = "siege", "attaque", "bataille", "famine", "fievre", "incendie"
GUERRE, PERTE, DEFAITE, EVENEMENT, VIVRES, GRENIER = "guerre", "perte", "defaite", "evenement", "vivres", "grenier"
RESERVE, CHANTIER, OFFRE, PAIX, HOMMAGE = "reserve", "chantier", "offre", "paix", "hommage"
VICTOIRE, PRISE, ACHEVE = "victoire", "prise", "acheve"
SORTES = (SIEGE, ATTAQUE, BATAILLE, FAMINE, FIEVRE, INCENDIE, GUERRE, PERTE, DEFAITE, EVENEMENT, VIVRES, GRENIER,
          RESERVE, CHANTIER, OFFRE, PAIX, HOMMAGE, VICTOIRE, PRISE, ACHEVE)
_SEUILS = ("reserve_jours", "vivres_jours")
_FAITS_D_UN_JOUR = (INCENDIE, GUERRE, PERTE, DEFAITE, VICTOIRE, PRISE, ACHEVE)
# Pourquoi personne n'a travaillé à un chantier, dans les mots du joueur.
_ARRETS = {"sans_grain": "sans grain", "sans_bras": "sans bras", "reserve": "grain gardé en réserve",
           "place_assiegee": "place assiégée", "payeur_absent": "sans grenier", "metiers_non_calcules": "en attente"}


class AlertesInvalides(ValueError):
    """Une donnée des alertes que le monde refuse, avec le champ qu'elle nomme."""


def lire_regles(document) -> SimpleNamespace:
    """Valide un document déjà lu : des jours entiers, et chaque sorte que le code connaît, dans l'ordre où elle presse."""
    def entier(table, cle, ou, minimum=1):
        valeur = table.get(cle) if isinstance(table, dict) else None
        if type(valeur) is not int or valeur < minimum:
            raise AlertesInvalides(f"{ou}.{cle} : entier d'au moins {minimum} attendu ; reçu {valeur!r}")
    for ou, cles in (("seuils", _SEUILS), ("jours", _FAITS_D_UN_JOUR), ("cas", ("au_plus",)), ("nouvelles", ("jours", "au_plus"))):
        for cle in cles:
            entier(document.get(ou), cle, ou)
    sortes = document.get("sortes")
    if not isinstance(sortes, dict) or set(sortes) != set(SORTES):
        raise AlertesInvalides(f"sortes : {', '.join(SORTES)} attendues")
    for sorte, table in sortes.items():
        if not isinstance(table.get("nom"), str) or not table["nom"].strip():
            raise AlertesInvalides(f"sortes.{sorte}.nom : un nom attendu")
        if table.get("gravite") not in GRAVITES:
            raise AlertesInvalides(f"sortes.{sorte}.gravite : {', '.join(GRAVITES)} attendues ; reçu {table.get('gravite')!r}")
    rangs = [GRAVITES.index(table["gravite"]) for table in sortes.values()]
    if rangs != sorted(rangs):
        raise AlertesInvalides("sortes : de la plus grave à la moins grave, attendu")
    return SimpleNamespace(**document)


@functools.lru_cache(maxsize=None)
def charger_regles() -> SimpleNamespace:
    with open(_CHEMIN, "rb") as fichier:
        return lire_regles(tomllib.load(fichier))


# ---------- Ce qu'on lit une fois ----------

def _jours(nombre) -> str:
    return f"{nombre} jour" if nombre <= 1 else f"{nombre} jours"


def _hommes(nombre) -> str:
    return f"{_guerre.ecrire_nombre(nombre, 0)} homme" + ("" if nombre <= 1 else "s")


class _Releve:
    """Une lecture du monde pour une maison : ses lieux et ceux de ses vassaux, et comment chacun s'appelle."""

    def __init__(self, monde, maison, noms, pays):
        self.monde, self.maison, self.noms, self.pays, self.regles = monde, maison, noms, pays, charger_regles()
        self.tick, self.par_id = monde.ticks_ecoules, index_des_maisons(monde)
        self._des_miens = {}
        self.chaine = set(chaine(monde, self.par_id, maison))
        self.lieux = {(cid, lieu.rang): lieu for cid, cellule in monde.cells.items() for lieu in cellule.lieux
                      if lieu.maitre is not None and self.est_des_miens(lieu.maitre)}

    def est_des_miens(self, maison) -> bool:
        """La maison elle-même, ou un de ses vassaux à n'importe quel degré."""
        if maison not in self._des_miens:
            self._des_miens[maison] = self.maison in lignee_du_registre(self.par_id, maison)
        return self._des_miens[maison]

    def tenue(self, lieu) -> str:
        return A_VOUS if lieu.maitre == self.maison else A_UN_VASSAL

    def a_moi(self) -> list:
        return [(cle, lieu) for cle, lieu in sorted(self.lieux.items()) if lieu.maitre == self.maison]

    def lieu(self, cell_id, rang=0) -> str:
        return next(l["nom"] for l in self.noms[cell_id]["lieux"] if l["rang"] == rang)

    def nom(self, maison) -> str:
        """Le nom que la carte écrit pour une maison : celui de son pays si elle en tient un, celui de son siège si elle
        est plausible. Les noms servis oublient un seigneur qui n'y tient plus rien : son siège le nomme encore."""
        fiche = self.par_id.get(maison)
        if maison in self.pays or fiche is None:
            return self.pays.get(maison, maison)
        if fiche.sorte != "plausible":
            return fiche.nom
        servie = self.noms[fiche.cell_id]["maisons"].get(maison)
        return nom_de_seigneur(self.lieu(fiche.cell_id, fiche.rang)) if servie is None else servie["nom"]

    def prend(self, prise) -> str:
        """« Osman prend Constantinople à Paléologue » ; une ville qui portait le nom de son maître ne se dit pas deux fois."""
        lieu, de = self.lieu(prise["cell_id"]), self.nom(prise["de"])
        return f"{self.nom(prise['a'])} prend {lieu}" + ("" if de == lieu else f" à {de}")

    def il_y_a(self, tick) -> int:
        return (self.tick - tick) * _constantes.TICK_DURATION_DAYS

    def recent(self, sorte, tick) -> bool:
        return self.il_y_a(tick) < self.regles.jours[sorte]


def _cas(cle, dit, lieu, mesure, cell_id=None, rang=None, depuis=None, tri=0, **plus) -> dict:
    """Un cas d'une alerte. `dit` : la phrase entière ; `lieu` et `mesure` : la même chose en deux mots, pour une liste.
    `tri` range les cas d'une sorte, le plus pressant d'abord, et n'est pas servi."""
    return {"cle": cle, "dit": dit, "lieu": lieu, "mesure": mesure, "cell_id": cell_id, "rang": rang, "depuis": depuis,
            "tri": tri} | plus


# ---------- Les alertes ----------

def _sieges(r):
    for cid, siege in sorted(getattr(r.monde, "sieges", {}).items()):
        if (cid, 0) in r.lieux:
            hommes, jours = sum(a.hommes for a in r.monde.armees if a.siege == cid), r.il_y_a(siege.debut)
            yield SIEGE, _cas(f"{SIEGE}:{cid}:{siege.debut}",
                              f"Siège de {r.lieu(cid)} par {r.nom(siege.assiegeant)} : {_hommes(hommes)}, depuis {_jours(jours)}",
                              r.lieu(cid), _hommes(hommes), cid, 0, siege.debut, -jours, tenue=r.tenue(r.lieux[cid, 0]))


def _attaques(r):
    """Une armée ennemie qui marche sur un de nos lieux, ou qui s'y tient sans l'assiéger."""
    vitesse = None
    for armee in sorted(getattr(r.monde, "armees", ()), key=lambda a: a.identifiant):
        if armee.siege is not None or r.est_des_miens(armee.maison):
            continue
        marche = armee.destination is not None and tuple(armee.destination) in r.lieux
        ou = tuple(armee.destination) if marche else (armee.cell_id, armee.rang)
        if ou not in r.lieux or not _guerre.en_guerre(r.monde, r.lieux[ou].maitre, armee.maison, par_id=r.par_id):
            continue
        qui, combien, lieu, jours = r.nom(armee.maison), _hommes(armee.hommes), r.lieu(*ou), 0
        if marche:
            vitesse = _guerre.charger_regles().vitesse_marche_km_par_jour if vitesse is None else vitesse
            jours = max(1, math.ceil((_guerre.km_de_marche(r.monde, armee, armee.route) - armee.avance_km) / vitesse))
        dit = f"{combien} de {qui} marchent sur {lieu} : {_jours(jours)}" if marche else f"{combien} de {qui} campent à {lieu}"
        yield ATTAQUE, _cas(f"{ATTAQUE}:{armee.identifiant}:{ou[0]}", dit, lieu, _jours(jours) if marche else "sur place",
                            *ou, None, jours, tenue=r.tenue(r.lieux[ou]), armee=armee.identifiant)


def _batailles(r):
    for engagement in getattr(r.monde, "batailles", ()):
        notre = next((n for n, camp in enumerate(engagement.camps) if r.est_des_miens(camp.maison)), None)
        if notre is None:
            continue
        lieu, rivale = r.lieu(engagement.cell_id, engagement.rang), r.nom(engagement.camps[1 - notre].maison)
        nous, eux = (sum(engagement.camps[n].hommes_par_arme().values()) for n in (notre, 1 - notre))
        ou = (engagement.cell_id, engagement.rang, engagement.tick)
        if engagement.bataille is not None:
            yield BATAILLE, _cas(f"{BATAILLE}:{engagement.identifiant}", f"Bataille à {lieu} contre {rivale} : {_hommes(nous)} contre {_hommes(eux)}",
                                 lieu, f"contre {rivale}", *ou, bataille=engagement.identifiant)
        elif engagement.etat == _rencontres.FINIE:
            sorte = VICTOIRE if engagement.issue["vainqueur"] == notre else DEFAITE
            if r.recent(sorte, engagement.tick):
                yield sorte, _cas(f"{sorte}:{engagement.identifiant}", f"{r.regles.sortes[sorte]['nom']} à {lieu} contre {rivale}",
                                  lieu, f"contre {rivale}", *ou, r.il_y_a(engagement.tick), bataille=engagement.identifiant)


def _famines(r):
    """La faim qui dure, partout ; chez la maison, le lieu qui commence à manquer et celui dont la réserve s'épuise."""
    ration = ration_journaliere()
    for (cid, rang), lieu in sorted(r.lieux.items()):
        if lieu.population <= 0:
            continue
        faim, nom = lieu.duree_faim_ticks * _constantes.TICK_DURATION_DAYS, r.lieu(cid, rang)
        if faim > _constantes.FAIM_AVANT_SECOURS_JOURS:
            yield FAMINE, _cas(f"{FAMINE}:{cid}:{rang}", f"On meurt de faim à {nom} depuis {_jours(faim)}", nom, _jours(faim), cid, rang,
                               r.tick - lieu.duree_faim_ticks, -faim, tenue=r.tenue(lieu))
        elif lieu.maitre == r.maison:
            stock = lire_stock_marchandise(lieu, _constantes.MARCHANDISE_NOURRITURE)
            reste = 0 if faim else math.floor(reserve_en_jours(lieu.population, max(0.0, stock), lieu.dette_alimentaire_kg, ration))
            if reste < r.regles.seuils["reserve_jours"]:
                dit = f"{nom} manque de grain depuis {_jours(faim)}" if faim else f"{nom} n'a plus que {_jours(reste)} de grain"
                yield RESERVE, _cas(f"{RESERVE}:{cid}:{rang}", dit, nom, _jours(reste), cid, rang, None, (reste, -faim))


def _malheurs_des_villes(r):
    """Le feu et la fièvre d'une ville dessinée : le feu quelques jours, la fièvre tant qu'elle couche quelqu'un."""
    for cid in villes_dessinees():
        lieu = r.lieux.get((cid, 0))
        if lieu is None:
            continue
        etat, site = getattr(r.monde, "quartiers", {}).get(cid, _quartiers.Quartiers()), _quartiers.site_de(cid)
        nom, tenue = r.lieu(cid), r.tenue(lieu)
        for feu in etat.incendies:
            if r.recent(INCENDIE, feu.tick):
                maisons = f"{len(feu.lots)} maison" + ("" if len(feu.lots) <= 1 else "s")
                yield INCENDIE, _cas(f"{INCENDIE}:{cid}:{feu.tick}", f"Le feu a pris {maisons} à {nom}, {_quartiers.rue_de(site, feu.lot)}",
                                     nom, maisons, cid, 0, feu.tick, r.il_y_a(feu.tick), tenue=tenue)
        for fievre in etat.fievres:
            if r.tick < fievre.fin:
                yield FIEVRE, _cas(f"{FIEVRE}:{cid}:{fievre.tick}", f"Fièvre à {nom} : {fievre.malades} malades, {_quartiers._nom_du_point(site, fievre.place)}",
                                   nom, f"{fievre.malades} malades", cid, 0, fievre.tick, -fievre.malades, tenue=tenue)


def _guerres(r):
    for guerre in getattr(r.monde, "guerres", ()):
        # Le jour du départ, les guerres de 1400 durent déjà : elles ne se déclarent pas.
        if guerre.debut > 0 and r.recent(GUERRE, guerre.debut) and not r.est_des_miens(guerre.agresseur) \
                and en_conflit([(guerre.agresseur, guerre.defenseur)], r.chaine, {guerre.agresseur}):
            nom = r.nom(guerre.agresseur)
            siege = r.par_id[guerre.agresseur] if guerre.agresseur in r.par_id else None
            yield GUERRE, _cas(f"{GUERRE}:{guerre.identifiant}", f"{nom} déclare la guerre à {r.nom(guerre.defenseur)}", nom,
                               f"il y a {_jours(r.il_y_a(guerre.debut))}", getattr(siege, "cell_id", None), getattr(siege, "rang", None),
                               guerre.debut, r.il_y_a(guerre.debut), guerre=guerre.identifiant)


def _places(r):
    for prise in getattr(r.monde, "prises", ()):
        for sorte, cle in ((PERTE, "de"), (PRISE, "a")):
            if r.est_des_miens(prise[cle]) and r.recent(sorte, prise["tick"]):
                jours = r.il_y_a(prise["tick"])
                yield sorte, _cas(f"{sorte}:{prise['cell_id']}:{prise['tick']}", r.prend(prise), r.lieu(prise["cell_id"]),
                                  f"il y a {_jours(jours)}", prise["cell_id"], 0, prise["tick"], jours)


def _evenement(r):
    evenement = _evenements.document_de_l_evenement(r.monde, r.maison)["evenement"]
    if evenement is not None:
        jours = (evenement["ferme_au_tick"] - r.tick) * _constantes.TICK_DURATION_DAYS
        lieu = evenement["lieux"][0] if evenement["lieux"] else (None, None)
        yield EVENEMENT, _cas(f"{EVENEMENT}:{evenement['identifiant']}:{evenement['ouvert']}", f"{evenement['nom']} : {_jours(jours)} pour décider",
                              evenement["nom"], _jours(jours), *lieu, evenement["ouvert"], jours)


def _grenier_et_vivres(r):
    """Le grenier qui ne paiera pas les chantiers ouverts, et les armées au bout de leurs vivres."""
    kg = _batiments.grain_du_grenier_kg(r.monde, r.maison)
    fiche = r.par_id[r.maison]
    if kg is not None:
        promis = _cite.salaires_promis_kg(r.monde, r.maison, [
            journees * salaire_journee_kg(r.monde, cid) for cid, journees in _batiments.journees_restantes(r.monde, r.maison).items()])
        if kg <= 0 or promis > kg:
            manque = f"manque {ecrire_masse(promis - kg)}"
            dit = "Votre grenier est vide" if kg <= 0 else f"Il {manque} à votre grenier pour payer les chantiers ouverts"
            yield GRENIER, _cas(GRENIER, dit, "Votre grenier", "vide" if kg <= 0 else manque, fiche.cell_id, fiche.rang)
    ration = _guerre.charger_regles().ration_kg_par_homme_par_jour
    for armee in sorted(getattr(r.monde, "armees", ()), key=lambda a: a.identifiant):
        if armee.maison != r.maison or not armee.hommes:
            continue
        reste = 0 if armee.dette_kg > 0 else math.floor(armee.vivres_kg / (armee.hommes * ration))
        if reste < r.regles.seuils["vivres_jours"]:
            lieu = r.lieu(armee.cell_id, armee.rang)
            yield VIVRES, _cas(f"{VIVRES}:{armee.identifiant}", f"{_hommes(armee.hommes)} à {lieu} : {_jours(reste)} de vivres", lieu, _jours(reste),
                               armee.cell_id, armee.rang, None, reste, armee=armee.identifiant)


def _chantiers_arretes(r):
    for cid, cite in sorted(getattr(r.monde, "cites", {}).items()):
        arretes = [c for c in cite.chantiers if c.maison == r.maison and c.arret]
        site = _quartiers.site_de(cid) if arretes else None
        for c in arretes:
            quoi = _cite.usages()[c.usage]["nom"] if c.ouvrage == _cite.MAISON else _cite._nom_de_l_etape(site, c.ouvrage, c.vers)
            yield CHANTIER, _cas(f"{CHANTIER}:{cid}:{c.identifiant}", f"Chantier arrêté à {r.lieu(cid)} : {quoi}, {_ARRETS[c.arret]}",
                                 f"{quoi}, {r.lieu(cid)}", _ARRETS[c.arret], cid, 0, None, c.identifiant, lot=c.lot)
    ouverts = [b for b in getattr(r.monde, "batiments_de_province", ()) if b.en_chantier and b.maison == r.maison]
    if not ouverts:
        return
    assiegees, types = _guerre.places_assiegees(r.monde), _batiments.charger_types()
    kg = _batiments.grain_du_grenier_kg(r.monde, r.maison) or 0
    for b in sorted(ouverts, key=lambda b: b.identifiant):
        arret = "place_assiegee" if b.cell_id in assiegees else "sans_grain" if kg < salaire_journee_kg(r.monde, b.cell_id) else None
        if arret is not None:
            yield CHANTIER, _cas(f"{CHANTIER}:{b.cell_id}:p{b.identifiant}", f"Chantier arrêté à {r.lieu(b.cell_id)} : {types[b.nature].nom}, {_ARRETS[arret]}",
                                 f"{types[b.nature].nom}, {r.lieu(b.cell_id)}", _ARRETS[arret], b.cell_id, 0, None, b.identifiant)


def _acheves(r):
    types = None
    for b in getattr(r.monde, "batiments_de_province", ()):
        if b.maison == r.maison and b.fin is not None and r.recent(ACHEVE, b.fin):
            types = _batiments.charger_types() if types is None else types
            nom = types[b.nature].nom
            yield ACHEVE, _cas(f"{ACHEVE}:{b.identifiant}", f"{nom} : chantier achevé à {r.lieu(b.cell_id)}", f"{nom}, {r.lieu(b.cell_id)}",
                               f"il y a {_jours(r.il_y_a(b.fin))}", b.cell_id, 0, b.fin, r.il_y_a(b.fin))


def _offres(r):
    for p in getattr(r.monde, "propositions", ()):
        if p.a == r.maison and p.etat == _paix.EN_ATTENTE:
            jours = _paix.charger_regles().proposition_jours - r.il_y_a(p.tick)
            fiche = r.par_id.get(p.de)
            yield OFFRE, _cas(f"{OFFRE}:{p.identifiant}", f"{r.nom(p.de)} propose la paix : {_jours(jours)} pour répondre", r.nom(p.de), _jours(jours),
                              getattr(fiche, "cell_id", None), getattr(fiche, "rang", None), p.tick, jours, proposition=p.identifiant)


_LECTEURS = (_sieges, _attaques, _batailles, _famines, _malheurs_des_villes, _guerres, _places, _evenement,
             _grenier_et_vivres, _chantiers_arretes, _offres, _acheves)


def _alertes(r) -> list:
    """Une entrée par sorte présente, dans l'ordre des données, ses cas du plus au moins pressant."""
    par_sorte = {}
    for lecteur in _LECTEURS:
        for sorte, cas in lecteur(r):
            par_sorte.setdefault(sorte, []).append(cas)
    alertes = []
    for sorte, table in r.regles.sortes.items():
        cas = sorted(par_sorte.get(sorte, ()), key=lambda c: (c["tri"], c["cle"]))
        if cas:
            alertes.append({"sorte": sorte, "nom": table["nom"], "gravite": table["gravite"], "nombre": len(cas),
                            "cas": [{k: v for k, v in c.items() if k != "tri"} for c in cas[:r.regles.cas["au_plus"]]]})
    return alertes


# ---------- Les nouvelles ----------

class _Fait(NamedTuple):
    """Un fait daté du monde, sa phrase et le lieu où il mène. `chez_vous` : la maison ou un de ses vassaux y est mêlé."""

    tick: int
    sorte: str
    cle: str
    dit: str
    cell_id: int | None
    rang: int | None
    chez_vous: bool


def _faits(r):
    """Les faits datés que le monde garde, sans ordre."""
    monde, des_miens = r.monde, r.est_des_miens

    def declaration(guerre):
        agresseur, defenseur = guerre["agresseur"], guerre["defenseur"]
        fiche = r.par_id.get(agresseur)
        return _Fait(guerre["debut"], GUERRE, f"{GUERRE}:{guerre['identifiant']}", f"{r.nom(agresseur)} déclare la guerre à {r.nom(defenseur)}",
                     getattr(fiche, "cell_id", None), getattr(fiche, "rang", None), des_miens(agresseur) or des_miens(defenseur) or defenseur in r.chaine)

    for guerre in (*(g.en_document() for g in getattr(monde, "guerres", ())), *(p["guerre"] for p in getattr(monde, "paix", ()))):
        if guerre["debut"] > 0:
            yield declaration(guerre)
    for paix in getattr(monde, "paix", ()):
        a, b = paix["guerre"]["agresseur"], paix["guerre"]["defenseur"]
        fiche = r.par_id.get(b)
        yield _Fait(paix["tick"], PAIX, f"{PAIX}:{paix['guerre']['identifiant']}", f"{r.nom(a)} et {r.nom(b)} font la paix",
                    getattr(fiche, "cell_id", None), getattr(fiche, "rang", None), des_miens(a) or des_miens(b))
    for h in getattr(monde, "hommages", ()):
        fiche = r.par_id.get(h["vassal"])
        yield _Fait(h["tick"], HOMMAGE, f"{HOMMAGE}:{h['vassal']}:{h['tick']}", f"{r.nom(h['vassal'])} prête hommage à {r.nom(h['suzerain'])}",
                    getattr(fiche, "cell_id", None), getattr(fiche, "rang", None), des_miens(h["vassal"]) or des_miens(h["suzerain"]))
    for p in getattr(monde, "prises", ()):
        sorte = PERTE if des_miens(p["de"]) else PRISE
        yield _Fait(p["tick"], sorte, f"{PRISE}:{p['cell_id']}:{p['tick']}", r.prend(p), p["cell_id"], 0, des_miens(p["de"]) or des_miens(p["a"]))
    for e in getattr(monde, "batailles", ()):
        if e.etat == _rencontres.FINIE:
            gagne, perd = (e.camps[n].maison for n in (e.issue["vainqueur"], 1 - e.issue["vainqueur"]))
            sorte = DEFAITE if des_miens(perd) else VICTOIRE if des_miens(gagne) else BATAILLE
            yield _Fait(e.tick, sorte, f"{BATAILLE}:{e.identifiant}", f"{r.nom(gagne)} bat {r.nom(perd)} à {r.lieu(e.cell_id, e.rang)}",
                        e.cell_id, e.rang, sorte != BATAILLE)
    for cid in villes_dessinees():
        if (cid, 0) not in r.lieux:
            continue
        etat, site = getattr(monde, "quartiers", {}).get(cid, _quartiers.Quartiers()), _quartiers.site_de(cid)
        for feu in etat.incendies:
            yield _Fait(feu.tick, INCENDIE, f"{INCENDIE}:{cid}:{feu.tick}",
                        f"Incendie à {r.lieu(cid)}, {_quartiers.rue_de(site, feu.lot)} : {len(feu.lots)} maison{'' if len(feu.lots) <= 1 else 's'}, {feu.morts} mort{'' if feu.morts <= 1 else 's'}",
                        cid, 0, True)
        for f in etat.fievres:
            yield _Fait(f.tick, FIEVRE, f"{FIEVRE}:{cid}:{f.tick}", f"Fièvre à {r.lieu(cid)}, {_quartiers._nom_du_point(site, f.place)} : {f.malades} malades, {f.morts} morts",
                        cid, 0, True)
    for pose in getattr(monde, "modificateurs", ()):
        if pose.identifiant == _evenements.IDENTIFIANT_FAMINE and pose.cible[0] == "lieu" and pose.cible[1:] in r.lieux:
            cid, rang = pose.cible[1:]
            yield _Fait(pose.debut, FAMINE, f"{FAMINE}:{cid}:{rang}:{pose.debut}", f"La famine prend {r.lieu(cid, rang)}", cid, rang, True)
    achevees = [b for b in getattr(monde, "batiments_de_province", ()) if b.maison == r.maison and b.fin is not None]
    types = _batiments.charger_types() if achevees else {}
    for b in achevees:
        yield _Fait(b.fin, ACHEVE, f"{ACHEVE}:{b.identifiant}", f"{types[b.nature].nom} : chantier achevé à {r.lieu(b.cell_id)}", b.cell_id, 0, True)


def _nouvelles(r) -> list:
    """Les faits de l'année écoulée, du plus récent au plus ancien ; le même jour, le plus grave d'abord."""
    ordre = {sorte: rang for rang, sorte in enumerate(r.regles.sortes)}
    faits = sorted((f for f in _faits(r) if r.il_y_a(f.tick) < r.regles.nouvelles["jours"]), key=lambda f: (-f.tick, ordre[f.sorte], f.cle))
    return [f._asdict() | {"nom": r.regles.sortes[f.sorte]["nom"], "gravite": r.regles.sortes[f.sorte]["gravite"],
                           "date": _constantes.date_de_tick(f.tick)} for f in faits[:r.regles.nouvelles["au_plus"]]]


def document_des_alertes(monde, maison, noms, pays=None) -> dict:
    """`GET /alertes?maison=M` : ce qui réclame l'œil de la maison au tick courant, et les nouvelles de son année.

    `noms` : les noms servis des lieux, par cellule (`sim.noms.noms_depuis_monde`). `pays` : le nom du pays de chaque
    maison qui règne (`pays_servis.noms_des_pays_tenus`), lu dans les tables quand il n'est pas donné.
    """
    releve = _Releve(monde, maison, noms, noms_des_pays_tenus(charger_table(), charger_maisons()) if pays is None else pays)
    return {"maison": maison, "tick": monde.ticks_ecoules, "date": monde.date_simulation,
            "alertes": _alertes(releve), "nouvelles": _nouvelles(releve)}
