"""La paix de l'IA : répondre aux propositions et en faire, par les gestes du joueur. Ni écriture ni aléa.

Elle parcourt les guerres, pas les maisons de l'IA : un pays hors carte ou hors de leur vue (un seigneur sans
suzerain) traite aussi, sans quoi ses guerres ne finiraient jamais par un traité. La maison du joueur n'y décide
rien. Une maison ne dépose qu'un geste de paix de chaque sorte par jour : le relevé n'en porte qu'un, le reste attend le
lendemain. Les chiffres vivent dans `data/paix.toml`, sections `poids` et `ia`.
"""
import sim.constants as _constantes
from sim import guerre as _guerre
from sim import paix as _paix
from sim.capitales import cle_du_registre
from sim.ia import CHOIX_OUVRIR_LES_GRENIERS, _jour_de_la_part
from sim.intentions import (
    TYPE_ACCEPTER_PAIX, TYPE_PROPOSER_PAIX, TYPE_REFUSER_PAIX, grain_libre_de, propositions_en_attente,
    reponses_en_attente,
)
from sim.raisons import REGLE_REVENDICATION, index_des_maisons, tete_du_pays

# La raison d'une proposition : ce qui presse le plus la maison de traiter, hors des termes.
_REGLES_DE_PROPOSITION = {"places_perdues": "des_places_perdues", "places_prises": "un_gain_a_garder",
                          "batailles_perdues": "d_une_bataille_perdue", "batailles_gagnees": "d_un_gain",
                          "capitale_perdue": "une_capitale_en_peril"}


def _grain_engage(du_jour) -> dict:
    """maison → le grain que ses gestes déjà décidés ce jour prendront à son grenier au dépôt."""
    engage = {}
    for proposition in du_jour:
        intention = proposition["intention"]
        kg = intention.get("kg", intention.get("vivres_kg", 0))
        if intention.get("choix") == CHOIX_OUVRIR_LES_GRENIERS:
            kg = proposition["raison"]["part_du_grenier"] * proposition["raison"]["grenier_nourriture_kg"]
        if kg:
            engage[intention["maison"]] = engage.get(intention["maison"], 0) + kg
    return engage


def _disponible(monde, engage):
    return lambda maison: grain_libre_de(monde, maison) - engage.get(maison, 0)


def _repondre(monde, guerre, proposition, regles, engage):
    """`(type, raison)` de la réponse : accepter ce qui pèse assez et que le dépôt accepterait, sinon refuser."""
    avis = _paix.peser(monde, guerre, proposition.a, proposition.termes.inverses(), regles)
    if _paix.verifier_acceptation(monde, proposition, _disponible(monde, engage)) is not None:
        geste, regle = TYPE_REFUSER_PAIX, "les_termes_ne_tiennent_plus"
    elif avis["accepte"]:
        geste, regle = TYPE_ACCEPTER_PAIX, "la_paix_pese_assez"
    else:
        geste, regle = TYPE_REFUSER_PAIX, "la_paix_ne_pese_pas_assez"
    return geste, {"regle": regle, "cible": proposition.de, "guerre": guerre.identifiant,
                   "proposition": proposition.identifiant, "total": avis["total"], "raisons": avis["raisons"]}


def _trop_tot(monde, maison, guerre, regles) -> bool:
    """Vrai si sa dernière proposition de cette guerre, refusée ou caduque, est trop récente."""
    return any(p.guerre == guerre.identifiant and p.de == maison and p.etat in (_paix.REFUSEE, _paix.CADUQUE)
               and (monde.ticks_ecoules - p.tick) * _constantes.TICK_DURATION_DAYS < regles.ia_jours_entre_propositions
               for p in monde.propositions)


def _terre_demandee(monde, guerre, maison, autre, par_id, balance):
    """La terre adverse qu'elle demande, jamais celle de la capitale : la première qu'une de ses armées
    assiège, sinon la terre en cause de la guerre, sinon la place adverse la plus proche de sa capitale."""
    capitale = par_id[maison].cell_id
    if capitale not in monde.cells:
        return None
    leur_capitale = par_id[autre].cell_id
    cessibles = set(balance.terres[autre]) - {leur_capitale}
    for armee in sorted(monde.armees, key=lambda a: a.identifiant):
        if armee.maison == maison and armee.siege in cessibles:
            return armee.siege
    if guerre.raison is not None and guerre.raison.cell_id in cessibles:
        return guerre.raison.cell_id
    place = _guerre.place_a_prendre(monde, maison, capitale, _guerre.charger_regles(),
                                    lambda maitre: tete_du_pays(par_id, maitre) == autre, sauf=leur_capitale)
    return None if place is None else place[0]


def _terre_a_rendre(monde, guerre, maison, autre, par_id, balance):
    """La dernière terre qu'elle a prise à l'adversaire dans cette guerre et qu'elle peut céder, ou None."""
    camp = _paix._camps(monde, par_id, guerre)
    cessibles = set(balance.terres[maison]) - {par_id[maison].cell_id}
    prises = [prise["cell_id"] for prise, de, a in _paix._prises_de_la_guerre(monde, guerre, camp)
              if (de, a) == (autre, maison) and prise["cell_id"] in cessibles]
    return prises[-1] if prises else None


def _candidats(monde, guerre, maison, autre, par_id, balance, disponible) -> list:
    """La liste fermée des termes qu'elle essaie, vus d'elle : la paix blanche, ce qu'elle demande, puis ce
    qu'elle offre."""
    regles = balance.regles
    hommes = next(r["valeur"] for r in balance.raisons if r["regle"] == "hommes")
    miens, siens = hommes["miens"], hommes["siens"]
    rapport = regles.ia_hommage_rapport_des_hommes

    def parts(kg):
        return [part * kg for part in regles.ia_parts_du_grenier] if kg > 0 else []

    terre = _terre_demandee(monde, guerre, maison, autre, par_id, balance)
    # Qui a déclaré la guerre pour une revendication sans terre réclame l'hommage dès qu'il tient plus d'hommes.
    reclame = (maison == guerre.agresseur and guerre.raison is not None and guerre.raison.cell_id is None
               and guerre.raison.regle == REGLE_REVENDICATION)
    hommage = miens > 0 and miens >= rapport * siens or reclame and miens > siens
    leur_grain = parts(_paix._grenier(monde, autre))
    demandes = []
    if terre is not None:
        demandes.append(_paix.Part((terre,)))
    if hommage:
        demandes.append(_paix.Part(hommage=True))
    demandes += [_paix.Part(grain_kg=kg) for kg in leur_grain]
    if terre is not None:
        demandes += [_paix.Part((terre,), kg) for kg in leur_grain]
        if hommage:
            demandes.append(_paix.Part((terre,), hommage=True))
    offres = [_paix.Part(grain_kg=kg) for kg in parts(disponible(maison))]
    rendue = _terre_a_rendre(monde, guerre, maison, autre, par_id, balance)
    if rendue is not None:
        offres.append(_paix.Part((rendue,)))
    if siens > 0 and siens >= rapport * miens:
        offres.append(_paix.Part(hommage=True))
    rien, annees = _paix.Part(), regles.ia_treve_annees
    return [_paix.Termes(rien, rien, annees), *(_paix.Termes(rien, part, annees) for part in demandes),
            *(_paix.Termes(part, rien, annees) for part in offres)]


def _proposer(monde, guerre, maison, par_id, regles, engage, deposees):
    """`(intention, raison)` de la paix qu'elle propose, ou None.

    Parmi les termes que le dépôt accepterait et qui pèsent au moins 0 pour les deux, ceux qui pèsent le plus
    pour elle ; à égalité, les premiers de la liste. Contre le joueur, le même calcul estime ce qu'il
    accepterait.
    """
    autre = guerre.defenseur if maison == guerre.agresseur else guerre.agresseur
    if tete_du_pays(par_id, maison) != maison:
        return None
    mienne = _paix.lire_la_balance(monde, guerre, maison, regles)
    sienne = _paix.lire_la_balance(monde, guerre, autre, regles)
    disponible = _disponible(monde, engage)
    gardes = []
    for termes in _candidats(monde, guerre, maison, autre, par_id, mienne, disponible):
        pour_elle = _paix.peser_les_termes(mienne, termes)
        if not pour_elle["accepte"]:
            continue
        pour_l_autre = _paix.peser_les_termes(sienne, termes.inverses())
        if pour_l_autre["accepte"]:
            gardes.append((termes, pour_elle, pour_l_autre))
    # Le grain de l'autre se juge à son grenier, comme au dépôt.
    au_depot = lambda m: disponible(m) if m == maison else _paix._grenier(monde, m)
    # Le tri est stable : à égalité, l'ordre de la liste.
    for termes, pour_elle, pour_l_autre in sorted(gardes, key=lambda g: -g[1]["total"]):
        document = termes.en_document()
        if _paix.verifier_proposition(monde, maison, autre, document, au_depot, deposees)[0] is not None:
            continue
        forte = max((r for r in mienne.raisons if r["points"] > 0), key=lambda r: r["points"], default=None)
        regle = _REGLES_DE_PROPOSITION.get(None if forte is None else forte["regle"], "la_guerre_n_avance_plus")
        return ({"type": TYPE_PROPOSER_PAIX, "maison": maison, "cible": autre, "termes": document},
                {"regle": regle, "cible": autre, "guerre": guerre.identifiant, "total": pour_elle["total"],
                 "raisons": pour_elle["raisons"],
                 "avis": {"total": pour_l_autre["total"], "raisons": pour_l_autre["raisons"]}})
    return None


def decider(monde, maisons, joueur, du_jour=()) -> list:
    """Les gestes de paix du jour, guerre par guerre dans l'ordre des identifiants.

    Une proposition en attente reçoit sa réponse dès le lendemain de son entrée. Sans proposition en attente
    ni déposée, l'agresseur puis le défenseur, chacun au jour du mois de sa part, ou chaque jour quand sa capitale
    est assiégée, peut en faire une.
    `maisons` : la vue des maisons de l'IA, qui donne la forme de leurs gestes au relevé ; `joueur` : la
    maison choisie ou None ; `du_jour` : les propositions déjà décidées, dont le grain est engagé.
    """
    if not monde.guerres:
        return []
    regles = _paix.charger_regles()
    par_id = index_des_maisons(monde)
    fiches = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}
    engage = _grain_engage(du_jour)
    deposees, repondues = propositions_en_attente(monde), reponses_en_attente(monde)
    faits, gestes = set(), []

    def noter(maison, intention, raison):
        faits.add((maison, intention["type"]))
        # Hors de la vue de l'IA (un seigneur ou un vassal sans suzerain), la fiche du registre nomme le pays.
        fiche = fiches.get(maison) or {"sorte": par_id[maison].sorte, "id": maison}
        gestes.append({"maison": dict(fiche), "intention": intention, "raison": raison})

    for guerre in sorted(monde.guerres, key=lambda g: g.identifiant):
        attente = sorted((p for p in monde.propositions
                          if p.guerre == guerre.identifiant and p.etat == _paix.EN_ATTENTE),
                         key=lambda p: p.identifiant)
        for proposition in attente:
            if (proposition.a == joueur or proposition.tick >= monde.ticks_ecoules
                    or proposition.identifiant in repondues):
                continue
            geste, raison = _repondre(monde, guerre, proposition, regles, engage)
            if (proposition.a, geste) in faits:
                continue
            if geste == TYPE_ACCEPTER_PAIX:
                payeur, kg = _paix.paiement(proposition)
                engage[payeur] = engage.get(payeur, 0) + kg
            noter(proposition.a, {"type": geste, "maison": proposition.a, "proposition": proposition.identifiant},
                  raison)
        camps = (guerre.agresseur, guerre.defenseur)
        if attente or any(set(couple) == set(camps) for couple in deposees):
            continue
        for maison in camps:
            presse = par_id[maison].cell_id in monde.sieges
            if (maison == joueur or not (presse or _jour_de_la_part(maison, monde.ticks_ecoules))
                    or (maison, TYPE_PROPOSER_PAIX) in faits or _trop_tot(monde, maison, guerre, regles)):
                continue
            proposee = _proposer(monde, guerre, maison, par_id, regles, engage, deposees)
            if proposee is not None:
                noter(maison, *proposee)
                break
    return gestes
