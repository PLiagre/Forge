"""Les pages de la maison qui gouverne : son conseil, sa famille, et chacun des siens.

Une vue dérivée (`sim/pages.py`) : elle lit les familles (`sim.famille`, `sim.succession`, `sim.mariage`), la cour
(`sim.cour`), le conseil (`sim.conseil`, `sim.gages`) et ce que donnerait la mort du chef (`sim.heritage.prevoir`), et
n'écrit rien. Chaque refus est
celui que le dépôt rendrait ; un parti qui dirait non le dit avant qu'on le demande.
"""
import functools

from sim import complot as _complot
from sim import complot_servi as _complot_servi
from sim import conseil as _conseil
from sim import cour as _cour
from sim import famille as _famille
from sim import famille_vie as _vie
from sim import gages as _gages
from sim import gestes_de_la_cour as _gestes_de_la_cour
from sim import gestes_de_la_famille as _gestes
from sim import heritage as _heritage
from sim import jauges as _jauges
from sim import mariage as _mariage
from sim import ordres as _ordres
from sim import succession as _succession
from sim.constants import date_de_tick, dire_date
from sim.diplomatie_servie import I_ALLIANCE, I_DEFI, I_NON, I_OPINION, pesee
from sim.famille_pages import PERSONNE, ce_qu_il_pense_de_vous, ce_qu_il_vaut, competences, place_dans_sa_maison, sa_page, visage
from sim.famille_servie import _pesee as peser_un_parti
from sim.guerre import ecrire_nombre
from sim.ordres_servis import dire_la_reserve
from sim.pages import (ATTENTION, BON, MAUVAIS, REGLAGE, SOURD, TITRE, UNE_DECISION, UNE_PAGE, UNE_TERRE, PageInconnue, bulle,
                       case, compte, dire_jours, dire_signe, geste, ligne, rangee, section, signe, ton_du_signe, vers)
from sim.phrases import de

CONSEIL, FAMILLE = "conseil", "famille"
I_CONSEIL, I_LIGNEE, I_FLORINS = "Etat/conseil", "Famille/lignee", "BarreDuPays/tresor"
_I_AGE, _I_PLACE, _I_MAL, _I_MAITRE = "Grandeurs/berceau", "Cabinet/couronne", "AlertesEtOrdres/fievre", "Cabinet/livre"
_I_DROIT, _I_TERRE, _I_LOI, _I_ENFANTS, _I_ARMEE = "BarreDuPays/droit", "Cabinet/ceder", "Etat/lois", "Famille/garcon", "Bataille/capitaine"
# Au plus tant de noms dans une liste de la famille, tant de partis à marier, dont tant qui diraient non aujourd'hui ; une
# page tient dans le volet.
_NOMS_AU_PLUS, _PARTIS_AU_PLUS, _QUI_DIRAIENT_NON = 8, 10, 3
_POUR_CENT, _DECIMALE = 100, 1
_REFUSERAIT = "cette maison refuserait aujourd'hui"
_I_DON = "Diplomatie/cadeau"
# Écarter quelqu'un, le rappeler, faire enquêter : l'icône du geste et son libellé.
_ECARTER = {_complot.ELOIGNER: ("Cabinet/chemins", "Éloigner"), _complot.ARRETER: ("AlertesEtOrdres/cadenas", "Arrêter")}
_I_RAPPEL, _I_ENQUETE = "Cabinet/recevoir", "Cabinet/loupe"
# Où est un écarté.
_OU_IL_EST = {_complot.ELOIGNER: "loin de la cour", _complot.ARRETER: "au cachot"}
# Ce qu'on peut promettre : l'icône du geste et son libellé, court.
_PROMESSES = {_cour.UNE_CHARGE: ("Etat/conseil", "Promettre une charge"), _cour.UN_MARIAGE: (I_ALLIANCE, "Promettre un mariage")}
# La famille montre au plus tant de gens de la cour, ceux qui pensent le plus de mal d'abord.
_A_LA_COUR_AU_PLUS = 6
# Une personne montre, hors de ses liens, tant de gens qu'elle aime le mieux et tant qu'elle aime le moins, quand son opinion
# d'eux passe ce seuil d'un côté ou de l'autre.
_PROCHES_AU_PLUS, _SEUIL_DES_PROCHES = 2, 10


class _Maison:
    """La maison lue une fois pour une page."""

    def __init__(self, c):
        self.c, self.monde, self.maison, self.tick = c, c.monde, c.maison, c.tick
        self.famille, self.regles = _famille.famille_de(c.monde), _famille.regles_de_la_famille()
        self.jauges = _vie.regles_des_jauges()
        self.chef = None if self.famille is None else _famille.chef_de(c.monde, c.maison)

    @functools.cached_property
    def gouvernant(self):
        return _famille.gouvernant(self.monde, self.maison)

    @functools.cached_property
    def examen(self):
        return _mariage.Examen(self.monde, self.c.lecture)

    @functools.cached_property
    def recettes(self) -> float:
        return _gages.recettes_du_mois(self.monde, self.maison)

    @functools.cached_property
    def cour(self):
        """La cour de la maison, lue une fois."""
        return _cour.Lecture(self.monde, self.maison)

    @functools.cached_property
    def de_la_cour(self) -> dict:
        """id → personne de la cour ; vide quand personne ne gouverne ou dans un monde sans cour."""
        if self.chef is None or _cour.cour_de(self.monde) is None:
            return {}
        return {p.id: p for p in self.cour.gens}

    def causes(self, de, vers) -> list:
        """Ce que l'un pense de l'autre, la cause la plus lourde d'abord."""
        return sorted(self.cour.raisons(de, vers), key=lambda r: (-abs(r["points"]), r["cause"]))

    def avis(self, individu) -> list:
        """La ligne de ce qu'il pense de qui gouverne, quand il est de la cour."""
        if individu.id not in self.de_la_cour or individu.id == self.gouvernant.id:
            return []
        return [compte(ce_qu_il_pense_de_vous(individu), self.cour.opinion(individu.id, self.gouvernant.id))]

    def age(self, individu) -> int:
        return _famille.age(individu, self.tick)

    def majeur(self, individu) -> bool:
        return self.age(individu) >= self.regles["ages"]["majorite"]

    def dire(self, individu) -> list:
        """Les lignes de son infobulle : son âge, ce qu'il sait faire, ses qualités et ses défauts."""
        traits = self.regles["traits"]
        return [ligne("Âge", dire_l_age(self.age(individu))),
                *(ligne(nom, str(valeur)) for nom, valeur in competences(individu, self.tick).values()),
                *(ligne(traits[t]["noms"][individu.sexe], traits[t]["dit"], BON if traits[t]["qualite"] else MAUVAIS) for t in individu.traits)]


def dire_l_age(annees) -> str:
    return f"{annees} an{'' if annees <= 1 else 's'}"


# --- Le conseil -----------------------------------------------------------------------------

def _ce_qu_on_en_pense(c, individu) -> tuple:
    """`(points, lignes)` : ce que les ordres du pays pensent de lui au conseil, et son propre gré s'il est un vassal."""
    regles, noms = _gages.charger_regles(), _ordres.charger_regles().ordres
    lus = {o: points for o, points in _gages.loyaute_d_un_conseiller(individu).items() if o in c.lecture.poids_des_ordres(c.maison)}
    lignes = [compte(noms[ordre].nom, points) for ordre, points in lus.items()]
    if individu.maison != c.maison:
        lignes.append(compte(f"L'humeur {de(c.nom(individu.maison))}", regles.vassal.humeur))
    return sum(lus.values()), lignes


def _un_homme_du_conseil(c, m, place, individu, *cases, **plus) -> dict:
    """Ce qu'il rapporte et ce qu'il coûte chaque mois ; ses défauts qui fâchent le pays avant."""
    reserve = m.regles["conseil"][place]["reserve"]
    points, florins = _conseil.rapporte(m.monde, individu, place, m.jauges), _gages.gages(m.monde, individu, place, m.recettes)
    pensee, lignes = _ce_qu_on_en_pense(c, individu)
    nom = m.jauges.points[reserve]["nom"]
    dits = [compte(f"{nom} par mois", points, decimales=_DECIMALE), compte("Florins par mois", -florins), *lignes, *m.dire(individu),
            *m.avis(individu)]
    return rangee(f"{place}:{individu.id}", individu.nom, *cases, *([signe(pensee, I_OPINION)] if pensee else []),
                  signe(points, f"BarreDuPays/{reserve}", decimales=_DECIMALE), signe(-florins, I_FLORINS), icone=visage(individu, c.tick),
                  **{champ: valeur(dits) if callable(valeur) else valeur for champ, valeur in plus.items()})


def _nommer(c, m, place, choisi, nom, lignes=()) -> dict:
    """Donner la charge à quelqu'un, ou la reprendre : `choisi` None."""
    charge = m.regles["conseil"][place]
    dit = f"{charge['nom']} : {nom}" if choisi is not None else f"Reprendre la charge de {charge['nom'].lower()}"
    intention = {"type": _gestes.NOMMER_AU_CONSEIL, "maison": c.maison, "place": place, "personne": choisi}
    return geste(dit, f"Etat/{place}" if choisi is not None else I_NON, intention, engage=True,
                 infobulle=bulle(dit, *lignes, phrase=f"{nom} {charge['dit']}." if choisi is not None else None),
                 refus=_gestes.verifier(c.monde, intention)[0])


def _une_charge(c, m, place, tenant, attendu, disponibles) -> dict:
    """Une charge : qui la tient, ou qui pourrait la tenir ; un clic sur un nom le nomme."""
    rangees, nommes = [], _gestes.nominations_deposees(c.monde)
    if (c.maison, place) in nommes:
        if attendu is not None:
            rangees.append(_un_homme_du_conseil(c, m, place, attendu, case("demain", SOURD), choisie=True,
                                                infobulle=lambda dits: bulle(attendu.nom, *dits), mene=sa_page(attendu)))
    elif tenant is not None:
        depuis = m.famille.conseils[c.maison][place]["depuis"]
        rangees.append(_un_homme_du_conseil(
            c, m, place, tenant, choisie=True, mene=sa_page(tenant), gestes=[_nommer(c, m, place, None, tenant.nom)],
            infobulle=lambda dits: bulle(tenant.nom, ligne("Au conseil depuis le", dire_date(depuis)), *dits)))
    for candidat in _conseil.candidats(c.monde, c.maison, place, m.jauges, disponibles):
        rangees.append(_un_homme_du_conseil(c, m, place, candidat, infobulle=lambda dits, qui=candidat: bulle(qui.nom, *dits),
                                            agir=lambda dits, qui=candidat: _nommer(c, m, place, qui.id, qui.nom, dits)))
    return section(m.regles["conseil"][place]["nom"], rangees, droite="par mois", vide="Personne à nommer.")


def page_du_conseil(c) -> dict:
    """Une section par charge, avec ce que chacun rapporterait, ce qu'il demande et ce que le pays en pense."""
    entete, m = {"titre": "Le conseil", "icone": I_CONSEIL}, _Maison(c)
    if m.chef is None:
        return entete | {"sections": [section(None, vide="Personne ne gouverne cette maison.")]}
    tenues, nommes = _conseil.titulaires(c.monde, c.maison), _gestes.nominations_deposees(c.monde)
    disponibles = _conseil.libres(c.monde, c.maison)
    return entete | {"sections": [
        _une_charge(c, m, place, tenues.get(place), m.famille.personnes.get(nommes.get((c.maison, place))), disponibles)
        for place in m.regles["conseil"]]}


# --- La famille -----------------------------------------------------------------------------

def _un_des_siens(m, individu, dit=None) -> dict:
    """Son nom, ce qu'il est, son âge, et le mal qui le tient ; un clic ouvre sa page."""
    cases = [] if dit is None else [case(dit, SOURD)]
    if individu.mal is not None:
        cases.append(case(None, MAUVAIS, _I_MAL))
    lignes = [*m.dire(individu), *m.avis(individu)]
    if individu.mal is not None:
        lignes.insert(0, ligne("Malade", m.regles["maux"][individu.mal]["nom"].lower(), MAUVAIS))
    return rangee(individu.id, individu.nom, *cases, case(dire_l_age(m.age(individu))), icone=visage(individu, m.tick),
                  infobulle=bulle(individu.nom, *lignes), mene=sa_page(individu))


def _ce_qu_il_est(m, individu) -> str:
    """Un des siens qui n'hérite pas : le conjoint de quelqu'un, ou simplement de la maison."""
    for conjoint in (m.famille.personnes.get(i) for i in individu.conjoints):
        if conjoint is not None and conjoint.maison == m.maison and individu.nee != m.maison:
            femme = individu.sexe == _famille.FEMME
            return f"{'épouse' if femme else 'époux'} {de(conjoint.prenom)}"
    return "hors de la succession"


def _a_sa_mort(c, m, suite) -> dict:
    """Ce que donnerait aujourd'hui la mort du chef : qui prendrait la place, le Droit, les terres perdues, qui réclamerait."""
    personnes, releve = m.famille.personnes, c.releve
    noms = m.regles["titres_du_regne"] | m.regles["titres"]
    heritier = None if suite["heritier"] is None else personnes[suite["heritier"]]
    titre = noms[suite["titre"]][_famille.HOMME if heritier is None else heritier.sexe]
    avant = _jauges.etat(c.monde, c.maison, m.jauges)[_heritage.DROIT]
    droit = f"{ecrire_nombre(avant, 0)} → {ecrire_nombre(suite['droit'], 0)}"
    rangees = [
        rangee("heritier", titre, case("un inconnu", MAUVAIS), icone=I_LIGNEE) if heritier is None
        else rangee("heritier", heritier.nom, case(titre, SOURD), icone=visage(heritier, c.tick), mene=sa_page(heritier)),
        rangee("droit", m.jauges.jauges[_heritage.DROIT]["nom"], case(droit, ton_du_signe(suite["droit"] - avant)), icone=_I_DROIT)]
    for qui, ou, terre, _pourquoi in suite["terres"]:
        nom = releve.terres(terre.cell_id, terre.rangs)
        gagnant = personnes[qui].prenom if ou is None or ou == terre.maison else c.nom(ou)
        rangees.append(rangee(f"terre:{terre.cell_id}:{'-'.join(map(str, terre.rangs))}", nom, case(f"à {gagnant}", MAUVAIS), icone=_I_TERRE,
                              infobulle=bulle(nom, ligne("Habitants", ecrire_nombre(terre.habitants, 0)), ligne("Irait à", personnes[qui].nom))))
    if suite["contestation"] is not None:
        qui, chance = suite["contestation"]
        rangees.append(rangee("contestation", personnes[qui].nom, case(f"{ecrire_nombre(chance * _POUR_CENT, 0)} % de le contester", MAUVAIS),
                              icone=I_DEFI, mene=sa_page(personnes[qui])))
    return section(f"Si {m.chef.prenom} mourait aujourd'hui", rangees)


def _les_lois(c, m, loi) -> dict:
    """La loi de succession de la maison, et celles qu'elle pourrait se donner."""
    from sim.intentions import points_libres
    chiffres = _heritage.regles()["changer_la_loi"]
    plume, droit = (m.jauges.points[_heritage.PLUME]["nom"], m.jauges.jauges[_heritage.DROIT]["nom"])
    rangees = []
    for autre in _heritage.LOIS_A_CHOISIR:
        fiche, tenue = m.regles["lois"][autre], autre == loi
        lignes = [] if tenue else [ligne("Coûte", dire_la_reserve(chiffres["plume"], plume)), compte(droit, chiffres["droit"])]
        infobulle = bulle(fiche["nom"], *lignes, phrase=f"{fiche['dit'][:1].upper()}{fiche['dit'][1:]}.")
        intention = {"type": _gestes.CHANGER_LA_LOI, "maison": c.maison, "loi": autre}
        rangees.append(rangee(f"loi:{autre}", fiche["nom"], icone=_I_LOI, choisie=tenue, infobulle=infobulle, agir=None if tenue else geste(
            f"Loi de succession : {fiche['nom'].lower()}", _I_LOI, intention, engage=True, infobulle=infobulle, refus=_gestes.verifier(c.monde, intention)[0])))
    libres = points_libres(c.monde, c.maison)[_heritage.PLUME]
    return section("Loi de succession", rangees, droite=dire_la_reserve(libres, plume), forme=REGLAGE)


def _a_votre_cour(m) -> dict:
    """Ceux de la cour, qui gouverne excepté, ceux qui en pensent le plus de mal d'abord."""
    siens = (p for p in m.de_la_cour.values() if p.id != m.gouvernant.id)
    lus = sorted(((m.cour.opinion(p.id, m.gouvernant.id), p) for p in siens), key=lambda lu: (lu[0], lu[1].naissance, lu[1].id))
    attendent = {i for i, p in _cour.cour_de(m.monde).promesses.items() if p["maison"] == m.maison} if lus else set()
    rangees = []
    for total, individu in lus[:_A_LA_COUR_AU_PLUS]:
        causes = [compte(r["nom"], r["points"]) for r in m.causes(individu.id, m.gouvernant.id)]
        cases = ([case("promesse", SOURD)] if individu.id in attendent else []) + [signe(total, I_OPINION)]
        rangees.append(rangee(f"cour:{individu.id}", individu.nom, *cases, icone=visage(individu, m.tick),
                              infobulle=bulle(individu.nom, *causes), mene=sa_page(individu)))
    return section("À votre cour", rangees, droite="ce qu'on pense de vous")


def _qui_vise(m, identifiant, noms) -> str:
    return "contre vous" if identifiant == m.gouvernant.id else f"contre {noms[identifiant]}"


def _de_qui(m, identifiant) -> dict:
    """Le visage et la page de quelqu'un ; qui est sorti du monde n'a pas de page."""
    individu = m.famille.personnes.get(identifiant)
    return {"icone": "Famille/homme" if individu is None else visage(individu, m.tick),
            "mene": None if individu is None else sa_page(individu)}


def _la_rumeur(m, complot) -> list:
    """Le complot qui court, dès son premier signe ; nommé au soupçon. Les signes se lisent datés au survol."""
    if complot is None:
        return []
    signes = _complot_servi.signes_dates(complot["signes"])
    combien = case(f"{len(signes)} signe{'' if len(signes) <= 1 else 's'}", ATTENTION)
    titre = "On parle bas à votre cour"
    if complot["meneur"] is None:
        return [rangee("trame:complot", titre, combien, icone=_complot_servi.I_BROUILLE, infobulle=bulle(titre, *signes))]
    nom = complot["noms"][complot["meneur"]]
    return [rangee("trame:complot", nom, case(_qui_vise(m, complot["cible"], complot["noms"]), MAUVAIS), combien,
                   infobulle=bulle(titre, ligne("On soupçonne", nom), *signes), **_de_qui(m, complot["meneur"]))]


def _les_affaires_qui_attendent(m, su) -> list:
    """Les complots pris dont la maison n'a rien fait : un clic mène à la décision, ou à la personne avant qu'elle ne se
    pose."""
    regles, rangees = _complot.charger_regles(), []
    for affaire, cle in _complot_servi.a_trancher(m.monde, m.maison, su, m.de_la_cour):
        sorte, nom = regles.sortes[affaire["sorte"]], affaire["noms"][affaire["meneur"]]
        vise = _qui_vise(m, affaire["cible"], affaire["noms"])
        lu = _de_qui(m, affaire["meneur"])
        if cle is not None:
            lu["mene"] = vers(UNE_DECISION, cle)
        rangees.append(rangee(
            f"trame:affaire:{affaire['identifiant']}", nom, case("à trancher" if cle is not None else "preuve faite", ATTENTION),
            infobulle=bulle(nom, ligne(sorte.nom, regles.issues[affaire["issue"]]), ligne(f"{vise[:1].upper()}{vise[1:]}")),
            **lu))
    return rangees


def _les_ecartes(m) -> list:
    rangees = []
    for ecarte in _complot_servi.ecartes_de(m.monde, m.maison)[:_NOMS_AU_PLUS]:
        individu, ou = ecarte["individu"], _OU_IL_EST[ecarte["comment"]]
        depuis = dire_date(ecarte["depuis"])
        rangees.append(rangee(f"ecarte:{individu.id}", individu.nom, case(ou, SOURD), case(f"depuis le {depuis}", SOURD),
                              icone=visage(individu, m.tick), mene=sa_page(individu),
                              infobulle=bulle(individu.nom, ligne(ou.capitalize()), ligne("Depuis le", depuis))))
    return rangees


def _enqueter(c, m) -> dict:
    """Toujours offert : sa présence ne dit rien de ce qui se trame."""
    regles, sceau = _complot.charger_regles().enquete, m.jauges.points["sceau"]["nom"]
    intention = {"type": _gestes_de_la_cour.ENQUETER, "maison": c.maison}
    infobulle = bulle("Faire enquêter", ligne("Coûte", dire_la_reserve(regles["sceau"], sceau)),
                      ligne("Dure", dire_jours(regles["jours"])),
                      ligne("Signes d'un complot", f"{ecrire_nombre(regles['facteur'], _DECIMALE)} fois plus fréquents", BON),
                      phrase="Des yeux et des oreilles à votre cour, s'il s'y trame quelque chose.")
    return geste("Faire enquêter à votre cour", _I_ENQUETE, intention, libelle="Faire enquêter", engage=True,
                 infobulle=infobulle, refus=_gestes_de_la_cour.verifier(c.monde, intention)[0])


def _ce_qui_se_trame(c, m) -> list:
    """Le complot qu'on sent, les complots pris qui attendent, les écartés et l'enquête ; rien dans un monde sans cour."""
    if _cour.cour_de(c.monde) is None:
        return []
    su = _complot_servi.ce_qu_on_sait(c.monde, c.maison)
    rangees = [*_la_rumeur(m, su.complot), *_les_affaires_qui_attendent(m, su), *_les_ecartes(m)]
    return [section("Ce qui se trame", rangees, vide="Rien ne s'y dit.", gestes=[_enqueter(c, m)])]


def page_de_la_famille(c) -> dict:
    """Qui gouverne, qui lui succéderait, les autres de la maison, ce que donnerait sa mort, et la loi qui en décide."""
    entete, m = {"titre": "Votre maison", "icone": I_LIGNEE}, _Maison(c)
    if m.chef is None:
        return entete | {"sections": [section(None, vide="Personne ne gouverne cette maison.")]}
    charges, titres, loi = m.regles["charges"], m.regles["titres"], _succession.loi(c.monde, c.maison)
    en_haut = [_un_des_siens(m, m.chef, charges["chef"][m.chef.sexe])]
    if m.gouvernant.id != m.chef.id:
        en_haut.append(_un_des_siens(m, m.gouvernant, charges["regent"][m.gouvernant.sexe]))
    ordre = _succession.ordre(c.monde, c.maison, m.jauges)
    lus = {m.chef.id, m.gouvernant.id} | {i for i, _titre in ordre}
    autres = [p for p in _famille.vivants(c.monde, c.maison) if p.id not in lus]
    sections = [section("Qui gouverne", en_haut), _a_votre_cour(m), *_ce_qui_se_trame(c, m),
                section("Qui lui succéderait", [_un_des_siens(m, m.famille.personnes[i], titres[t][m.famille.personnes[i].sexe])
                                                for i, t in ordre[:_NOMS_AU_PLUS]], droite=m.regles["lois"][loi]["nom"],
                        vide="Aucun des siens." if loi != _succession.ELECTION else "Celui que les siens éliront."),
                section("Les autres", [_un_des_siens(m, p, _ce_qu_il_est(m, p)) for p in autres[:_NOMS_AU_PLUS]])]
    suite = _heritage.prevoir(c.monde, c.maison)
    if loi != _succession.ELECTION and suite is not None:
        sections += [_a_sa_mort(c, m, suite), _les_lois(c, m, loi)]
    return entete | {"sections": sections}


# --- Une personne ---------------------------------------------------------------------------

def _qui_il_est(c, m, individu) -> dict:
    """Son âge, sa place, son mal, les siens et celui qui l'élève."""
    personnes, siens = m.famille.personnes, individu.maison == c.maison
    rangees = [rangee("age", "Âge", case(dire_l_age(m.age(individu))), icone=_I_AGE),
               rangee("place", "Dans sa maison", case(place_dans_sa_maison(c, individu)), icone=_I_PLACE)]
    if not siens:
        rangees.append(c.pays("maison", c.lecture.tete(individu.maison), case("son pays", SOURD),
                              mene=vers(UNE_PAGE, "pays", individu.maison) if c.lecture.tete(individu.maison) != c.maison else None))
    if individu.mal is not None:
        mal, depuis = m.regles["maux"][individu.mal], c.depuis(individu.mal_depuis)
        rangees.append(rangee("mal", mal["nom"], case(f"depuis {dire_jours(depuis)}", MAUVAIS), icone=_I_MAL, infobulle=bulle(mal["nom"], phrase=f"{mal['dit'][:1].upper()}{mal['dit'][1:]}.")))
    menee = next((a for a in c.monde.armees if m.famille.meneurs.get(a.identifiant) == individu.id), None)
    if menee is not None:
        rangees.append(rangee("armee", "Mène ses hommes", case(c.releve.lieu(menee.cell_id, menee.rang)), icone=_I_ARMEE, mene=vers(UNE_TERRE, menee.cell_id)))
    for place, tenant in _conseil.titulaires(c.monde, c.maison).items():
        if tenant.id == individu.id:
            rangees.append(rangee("conseil", "Au conseil", case(m.regles["conseil"][place]["nom"]), icone=f"Etat/{place}", mene=vers(UNE_PAGE, CONSEIL)))
    for conjoint in (personnes[i] for i in individu.conjoints if i in personnes and personnes[i].mort is None):
        rangees.append(rangee(f"conjoint:{conjoint.id}", conjoint.nom, case("son épouse" if conjoint.sexe == _famille.FEMME else "son époux", SOURD),
                              case(dire_l_age(m.age(conjoint))), icone=visage(conjoint, c.tick), mene=sa_page(conjoint)))
    enfants = [p for p in (personnes[i] for i in _famille.enfants(m.famille, individu.id)) if p.mort is None]
    if enfants:
        rangees.append(rangee("enfants", "Enfants", case(str(len(enfants))), icone=_I_ENFANTS,
                              infobulle=bulle("Enfants", *(ligne(p.nom, dire_l_age(m.age(p))) for p in enfants))))
    if individu.terme is not None:
        rangees.append(rangee("terme", "Attend un enfant", icone=_I_AGE, ton=BON))
    return section(None, rangees)


def _son_education(c, m, enfant) -> dict:
    """Celui qui l'élève, et à qui le confier : ses compétences seront à peu près les siennes."""
    personnes, confies = m.famille.personnes, _gestes.tuteurs_deposes(c.monde)
    tuteur = personnes.get(confies.get(enfant.id, enfant.tuteur))
    parent = _vie.eleveur(m.famille, enfant)
    possibles = [p for p, _eleves in _gestes.tuteurs_possibles(c.monde, c.maison, m.jauges)][:m.regles["education"]["tuteurs_proposes"]]
    if tuteur is not None and tuteur.id not in {p.id for p in possibles}:
        possibles.insert(0, tuteur)

    def choix(cle, nom, qui, choisi, maitre) -> dict:
        intention = {"type": _gestes.CONFIER_L_EDUCATION, "maison": c.maison, "personne": enfant.id, "tuteur": maitre}
        dit = f"{enfant.nom} : élevé{'e' if enfant.sexe == _famille.FEMME else ''} par {nom[:1].lower() + nom[1:] if maitre is None else nom}"
        infobulle = bulle(dit, *([] if qui is None else m.dire(qui)))
        cases = [] if qui is None else [case(str(valeur), icone=f"BarreDuPays/{reserve}") for reserve, (_nom, valeur) in competences(qui, c.tick).items()]
        return rangee(cle, nom, *cases, icone=I_LIGNEE if maitre is None else visage(qui, c.tick), choisie=choisi, infobulle=infobulle,
                      agir=None if choisi else geste(dit, _I_MAITRE, intention, infobulle=infobulle, refus=_gestes.verifier(c.monde, intention)[0]))

    return section("Son éducation", [choix("parents", "Ses parents", parent, tuteur is None, None),
                                     *(choix(f"tuteur:{p.id}", p.nom, p, tuteur is not None and p.id == tuteur.id, p.id) for p in possibles if p.id != enfant.id)],
                   forme=REGLAGE)


def _un_parti(c, m, individu, parti) -> tuple:
    """`(ce qui le range dans la liste, sa rangée)` : son pays, son âge, la dot de coutume et ce que sa maison en dirait."""
    petit, dot, florins = parti.id.startswith(_mariage.PETIT), None, 0
    epouse = individu if individu.sexe == _famille.FEMME else parti
    if not petit:
        coutume = m.examen.coutume(epouse.maison)
        if coutume is not None:
            dot, florins = {_mariage.FLORINS: coutume}, -coutume if epouse.maison == c.maison else coutume
    refus = _mariage.verifier_proposition(c.monde, c.maison, individu.id, parti.id, dot, m.examen)[0]
    avis = {"accepte": True, "total": 0, "raisons": []}
    if not petit:
        lue = peser_un_parti(m.examen, c.maison, individu, parti, dot)
        avis = lue | {"accepte": lue["accepterait"]}
    pays, nom = c.lecture.tete(parti.maison), c.nom(parti.maison)
    dit = f"{individu.nom} et {parti.nom}"
    lignes = [ligne("Maison", nom), *m.dire(parti), *([compte("Dot", florins, " florins")] if florins else [ligne("Dot", "aucune", SOURD)]),
              *([] if petit else [ligne("Ce que sa maison en pense", None, TITRE), *pesee(avis)])]
    intention = {"type": _gestes.PROPOSER_UN_MARIAGE, "maison": c.maison, "personne": individu.id, "parti": parti.id, "dot": dot}
    infobulle = bulle(dit, *lignes)
    ecu = None if petit else c.ecus.get(pays)
    return (not avis["accepte"] or refus is not None, 0 if petit else -c.lecture.hommes(pays), parti.id), rangee(
        f"parti:{parti.id}", parti.nom, case(dire_l_age(m.age(parti)), SOURD), *([signe(florins, I_FLORINS)] if florins else []),
        *([] if petit else [signe(avis["total"], I_OPINION)]), icone=visage(parti, c.tick) if ecu is None else None, ecu=ecu, infobulle=infobulle,
        agir=geste(f"Mariage : {dit}", I_ALLIANCE, intention, engage=True, infobulle=infobulle,
                   refus=_REFUSERAIT if refus is None and not avis["accepte"] else refus))


def _le_marier(c, m, individu) -> dict | None:
    """Les partis de son âge et de sa foi : les plus forts de ceux qui diraient oui, puis les plus grands qui diraient non, pour
    qu'on sache qui gagner ; None s'il ne se marie plus."""
    titre = "La marier" if individu.sexe == _famille.FEMME else "Le marier"
    if _mariage.refus_du_sujet(c.monde, c.maison, individu) is not None:
        return None
    trop_jeune = _mariage.refus_d_age(individu, c.tick)
    if trop_jeune is not None:
        return section(titre, vide=f"{trop_jeune}.")
    ranges = sorted((_un_parti(c, m, individu, p) for p in _mariage.partis(c.monde, c.maison, individu, m.examen)), key=lambda lu: lu[0])
    non = [lu for lu in ranges if lu[1]["agir"]["refus"] is not None][:_QUI_DIRAIENT_NON]
    oui = [lu for lu in ranges if lu[1]["agir"]["refus"] is None][:_PARTIS_AU_PLUS - len(non)]
    petits = (_un_parti(c, m, individu, p) for p in _mariage.petits_partis(m.examen, c.maison, individu))
    return section(titre, [parti for _ordre, parti in (*oui, *non, *petits)], droite="dot · avis", vide="Aucun parti de son âge.")


def _le_don(c, m, individu) -> dict:
    regle = _cour.charger_regles().souvenirs[_cour.DON]
    intention = {"type": _gestes_de_la_cour.FAIRE_UN_DON, "maison": c.maison, "personne": individu.id}
    dit = f"Un don à {individu.nom}"
    infobulle = bulle(dit, compte("Florins", -_gestes_de_la_cour.prix_d_un_don(c.monde, c.maison)),
                      compte(ce_qu_il_pense_de_vous(individu), regle["points"]),
                      ligne("S'efface en", f"{regle['annees']} an{'' if regle['annees'] <= 1 else 's'}"))
    return geste(dit, _I_DON, intention, libelle="Faire un don", engage=True, infobulle=infobulle,
                 refus=_gestes_de_la_cour.verifier(c.monde, intention, m.cour)[0])


def _la_promesse(c, m, individu, quoi) -> dict:
    regles = _cour.charger_regles()
    icone, libelle = _PROMESSES[quoi]
    intention = {"type": _gestes_de_la_cour.PROMETTRE, "maison": c.maison, "personne": individu.id, "quoi": quoi}
    dit = f"Promesse à {individu.nom} : {regles.promesse['quoi'][quoi].lower()}"
    faite, tenue, oubliee = (regles.souvenirs[s]["points"]
                             for s in (_cour.PROMESSE, _cour.PROMESSE_TENUE, _cour.PROMESSE_ROMPUE))
    infobulle = bulle(dit, compte(ce_qu_il_pense_de_vous(individu), faite), ligne("À tenir en", dire_jours(regles.promesse["jours"])),
                      compte("Promesse tenue", tenue), compte("Promesse oubliée", oubliee))
    return geste(dit, icone, intention, libelle=libelle, engage=True, infobulle=infobulle,
                 refus=_gestes_de_la_cour.verifier(c.monde, intention, m.cour)[0])


def _ce_qu_il_pense(c, m, individu) -> dict:
    """Ce que quelqu'un de la cour pense de qui gouverne, cause par cause, et ce qu'on peut y faire."""
    rangees = []
    for raison in m.causes(individu.id, m.gouvernant.id):
        dates = [] if raison["depuis"] is None else [ligne("Depuis le", dire_date(raison["depuis"])),
                                                     ligne("Jusqu'au", dire_date(raison["fin"]))]
        rangees.append(rangee(f"cause:{raison['cause']}", raison["nom"], signe(raison["points"]), icone=I_OPINION,
                              infobulle=bulle(raison["nom"], compte("Points", raison["points"]), *dates)))
    promesses = [_la_promesse(c, m, individu, quoi) for quoi in _PROMESSES
                 if _gestes_de_la_cour.interdite_par_nature(c.monde, c.maison, individu, quoi) is None]
    return section(ce_qu_il_pense_de_vous(individu), rangees, droite=dire_signe(m.cour.opinion(individu.id, m.gouvernant.id)),
                   gestes=[_le_don(c, m, individu), *promesses])


def _l_ecarter(c, m, individu, comment) -> dict:
    """Ce que ce geste coûte : le Droit, et ce qu'en penseront qui part, les siens et, sans preuve, toute la cour."""
    regles, souvenirs = _complot.charger_regles().ecarter, _cour.charger_regles().souvenirs
    icone, libelle = _ECARTER[comment]
    intention = {"type": _gestes_de_la_cour.ECARTER, "maison": c.maison, "personne": individu.id, "comment": comment}
    preuve = _complot.preuve(c.monde, c.maison, individu.id) is not None
    droit = regles["droit_avec_preuve" if preuve else "droit_sans_preuve"][comment]
    laisses = _complot.souvenirs_d_un_ecart(m.cour, individu, comment, preuve)
    pensees = {}
    for de, cause in laisses:
        pensees[de] = pensees.get(de, 0) + _cour.apport(c.monde, de, m.gouvernant.id, cause)
    proches = [de for de, cause in laisses if cause == _cour.PROCHE_FRAPPE]
    autres = [de for de in pensees if de != individu.id and de not in proches]
    elle = individu.sexe == _famille.FEMME
    soi = "d'elle-même" if elle else "de lui-même"
    duree = (ligne(f"Revient {soi} dans", dire_jours(regles["eloigne_jours"])) if comment == _complot.ELOIGNER
             else ligne("Au cachot", "tant que gouverne qui l'arrête"))
    lignes = [ligne("Preuve", "vous en avez une" if preuve else "aucune", BON if preuve else MAUVAIS),
              compte(m.jauges.jauges[_heritage.DROIT]["nom"], droit), duree,
              compte(ce_qu_il_pense_de_vous(individu), pensees[individu.id]),
              *(compte(m.famille.personnes[de].nom, pensees[de]) for de in proches)]
    if autres:
        lignes.append(compte(f"Le reste de la cour ({len(autres)}), chacun", souvenirs[_cour.INJUSTICE]["points"]))
    dit = f"{regles[comment]} : {individu.nom}" if comment == _complot.ELOIGNER else f"{regles[comment]} {individu.nom}"
    return geste(dit, icone, intention, libelle=libelle, engage=True,
                 infobulle=bulle(dit, *lignes, phrase="Sa charge, son armée et ce qui se préparait avec cette personne tombent."),
                 refus=_gestes_de_la_cour.verifier(c.monde, intention, m.cour)[0])


def _ce_que_vous_pouvez_en_faire(c, m, individu) -> dict:
    return section("Ce que vous pouvez en faire", gestes=[_l_ecarter(c, m, individu, comment) for comment in _complot.COMMENT])


def _loin_de_la_cour(c, m, individu, entree) -> dict:
    """Où est un écarté des vôtres, depuis quand, jusqu'à quand, et le geste qui le rappelle."""
    ecarte = next(e for e in _complot_servi.ecartes_de(c.monde, c.maison) if e["individu"].id == individu.id)
    ou, elle = _OU_IL_EST[entree["comment"]], individu.sexe == _famille.FEMME
    rangees = [rangee("ecarte", "Où", case(ou, MAUVAIS), icone=_ECARTER[entree["comment"]][0]),
               rangee("depuis", "Depuis le", case(dire_date(ecarte["depuis"])), icone=_I_AGE),
               rangee("retour", "Reviendra", case(
                   "quand qui l'a fait arrêter ne gouvernera plus" if ecarte["jours"] is None
                   else f"dans {dire_jours(ecarte['jours'])}", SOURD), icone=_I_RAPPEL)]
    intention = {"type": _gestes_de_la_cour.RAPPELER, "maison": c.maison, "personne": individu.id}
    libelle = f"{'La' if elle else 'Le'} rappeler"
    grace = _cour.apport(c.monde, individu.id, m.gouvernant.id, _cour.GRACE)
    infobulle = bulle(f"Rappeler {individu.nom}", compte(ce_qu_il_pense_de_vous(individu), grace),
                      ligne("La preuve d'avant", "ne vaudra plus"))
    retour = geste(f"Rappeler {individu.nom}", _I_RAPPEL, intention, libelle=libelle, engage=True, infobulle=infobulle,
                   refus=_gestes_de_la_cour.verifier(c.monde, intention)[0])
    return section(ou.capitalize(), rangees, gestes=[retour])


def _ses_proches(c, m, individu) -> dict:
    """Ses liens, puis ceux de la cour qu'il aime le mieux et le moins."""
    personnes, regles = m.famille.personnes, _cour.charger_regles()
    lies, rangees = set(), []
    for paire, lien in sorted(_cour.cour_de(c.monde).liens.items()):
        if individu.id not in paire:
            continue
        autre = personnes.get(next(i for i in paire if i != individu.id))
        if autre is None or autre.mort is not None:
            continue
        lies.add(autre.id)
        nom, ton = regles.liens[lien["sorte"]]["noms"][autre.sexe], MAUVAIS if lien["sorte"] == _cour.RIVALITE else BON
        rangees.append(rangee(f"lien:{autre.id}", autre.nom, case(nom, ton), case(f"depuis {date_de_tick(lien['depuis'])['annee']}", SOURD),
                              icone=visage(autre, c.tick), mene=sa_page(autre),
                              infobulle=bulle(autre.nom, ligne(nom, None, ton), ligne("Depuis le", dire_date(lien["depuis"])))))
    autres = (p for i, p in m.de_la_cour.items() if i not in lies and i not in (individu.id, m.gouvernant.id))
    lus = sorted(((m.cour.opinion(individu.id, p.id), p) for p in autres), key=lambda lu: (-lu[0], lu[1].id))
    aimes = [lu for lu in lus if lu[0] > _SEUIL_DES_PROCHES][:_PROCHES_AU_PLUS]
    hais = [lu for lu in reversed(lus) if lu[0] < -_SEUIL_DES_PROCHES][:_PROCHES_AU_PLUS]
    for total, autre in (*aimes, *hais):
        causes = [compte(r["nom"], r["points"]) for r in m.causes(individu.id, autre.id)]
        rangees.append(rangee(f"proche:{autre.id}", autre.nom, signe(total, I_OPINION), icone=visage(autre, c.tick),
                              infobulle=bulle(autre.nom, *causes), mene=sa_page(autre)))
    return section("Ses proches et ses rivaux", rangees)


def page_d_une_personne(c) -> dict:
    """Quelqu'un du monde : qui il est, ce qu'il sait faire ; quelqu'un de la cour, ce qu'il pense et de qui ; un des siens,
    qui l'élève et qui il pourrait épouser."""
    m = _Maison(c)
    individu = None if m.famille is None or not isinstance(c.sujet, str) else m.famille.personnes.get(c.sujet)
    if individu is None:
        raise PageInconnue(f"personne inconnue : reçu {c.sujet!r}")
    entete = {"titre": individu.nom, "icone": visage(individu, c.tick)}
    if individu.mort is not None:
        return entete | {"sections": [section(None, vide=f"{individu.nom} n'est plus de ce monde.")]}
    sections = [_qui_il_est(c, m, individu), section("Compétences", list(ce_qu_il_vaut(individu, c.tick)))]
    if individu.id in m.de_la_cour:
        if individu.id != m.gouvernant.id:
            sections.append(_ce_qu_il_pense(c, m, individu))
            if individu.maison == c.maison:
                sections.append(_ce_que_vous_pouvez_en_faire(c, m, individu))
        sections.append(_ses_proches(c, m, individu))
    if individu.maison == c.maison and m.chef is not None:
        entree = _famille.ecartes(c.monde).get(individu.id)
        if entree is not None and entree["maison"] == c.maison:
            sections.append(_loin_de_la_cour(c, m, individu, entree))
        if not m.majeur(individu):
            sections.append(_son_education(c, m, individu))
        noces = _le_marier(c, m, individu)
        sections += [] if noces is None else [noces]
    return entete | {"sections": sections}


PAGES = {CONSEIL: page_du_conseil, FAMILLE: page_de_la_famille, PERSONNE: page_d_une_personne}
