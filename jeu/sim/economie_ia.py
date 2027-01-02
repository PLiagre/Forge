"""L'économie de l'IA : son péage, ses foires, son grenier, ses dettes et ses terres, par les gestes du joueur. Ni écriture
ni aléa.

Elle parcourt les pays qui traitent, comme la diplomatie (`sim.diplomatie_ia`) ; la maison du joueur n'y décide rien. Un
pays répond aux marchés qu'on lui propose dès le lendemain, ou dès qu'il a réuni les pièces. Une fois par mois, au jour
de sa part, il règle son grenier, puis fait au plus un geste d'argent, le premier qui a une raison. Il ne repense son
péage, ses foires et ses terres qu'une fois par an, chacun son mois.

Les seuils vivent dans les données de chaque sujet, section `ia` : `negoce.toml`, `marche.toml`, `dette.toml`,
`foncier.toml` ; la gêne et la réserve, dans `monnaie.toml`.
"""
import math
import zlib

import sim.constants as _constantes
from sim import dette as _dette
from sim import diplomatie as _diplomatie
from sim import foncier as _foncier
from sim import gestes_d_economie as _gestes
from sim import jauges as _jauges
from sim import marche as _marche
from sim import monnaie as _monnaie
from sim import negoce as _negoce
from sim.capitales import cle_du_registre
from sim.ia import _jour_de_la_part

MOIS_DE_L_ANNEE = 12


class _Bureau:
    """Ce qu'un pays sait de son argent ce mois-ci, lu une question à la fois. `pris` : les pièces que ses autres gestes du
    jour prennent."""

    def __init__(self, lecture, maison, joueur, comptes, pris=0):
        from sim.intentions import pieces_libres
        self.lecture, self.monde, self.maison, self.joueur, self.comptes = lecture, lecture.monde, maison, joueur, comptes
        self.libres = pieces_libres(self.monde, maison) - pris
        self.depenses = _monnaie.depenses_courantes(self.monde, maison, comptes)
        self.fiche = lecture.par_id[maison]

    @property
    def a_court(self) -> bool:
        return self.depenses > 0 and self.libres < self.comptes.ia["mois_a_court"] * self.depenses

    @property
    def au_large(self) -> bool:
        return self.libres > self.comptes.ia["mois_de_reserve"] * self.depenses

    @property
    def concorde(self) -> float:
        return _jauges.etat(self.monde, self.maison, self.lecture._regles_des_jauges)["concorde"]

    def voir(self, sorte, **champs):
        """L'intention si le dépôt l'accepterait aujourd'hui, sinon None."""
        intention = {"type": sorte, "maison": self.maison, **champs}
        return intention if _gestes.verifier(self.monde, intention, self.lecture, self.libres)[0] is None else None

    def mois_de(self, sujet) -> bool:
        """Vrai le mois de l'année où ce pays pense à ce sujet, dérivé de son identifiant sans hash salé."""
        mois = self.monde.ticks_ecoules // _constantes.FENETRE_FLUX_TICKS
        return mois % MOIS_DE_L_ANNEE == zlib.crc32(f"{sujet}:{self.maison}".encode("utf-8")) % MOIS_DE_L_ANNEE


# --- Le grenier -------------------------------------------------------------------------------

def _regler_le_grain(b):
    """À court de pièces, elle vend ce qui dépasse quelques mois de pain ; le grain très cher, ce qui dépasse l'année.
    Son grenier presque vide et son trésor au large, elle achète. Sinon elle garde."""
    regles = _marche.charger_regles()
    if _marche.refus_du_marche(b.monde, b.fiche) is not None:
        return None
    pain = _marche.pain_du_mois_kg(b.monde, b.maison)
    if pain <= 0:
        return None
    from sim.intentions import grain_libre
    mois = max(0.0, grain_libre(b.monde, b.maison)) / pain
    prix = b.monde.marche.prix[b.fiche.cell_id]
    from sim.departs import S4
    avant = _marche.ordre_du_grenier(b.monde, b.maison, regles).id
    cher = prix >= regles.ia["cher"] * regles.prix["florins_par_tonne"]
    if b.a_court:
        voulu, regle = "vendre", "elle_vend_son_grain_faute_de_pieces"
    elif cher:
        voulu, regle = "vendre_le_surplus", "elle_vend_son_grain_cher"
    elif mois < regles.ia["mois_au_plus_bas"] and b.au_large:
        voulu, regle = "acheter", "elle_remplit_son_grenier"
    elif S4['vendre'] and (mois > S4['vendre'] or (avant == "vendre_au_dela_d_un_mois" and mois > 1)):
        voulu, regle = "vendre_au_dela_d_un_mois", "elle_vend_ce_qui_dort"
    else:
        voulu, regle = regles.grenier["par_defaut"], "elle_garde_son_grain"
    avant = _marche.ordre_du_grenier(b.monde, b.maison, regles).id
    intention = b.voir(_gestes.REGLER_LE_GRAIN, ordre=voulu) if voulu != avant else None
    return intention and (intention, {"regle": regle, "avant": avant, "mois_de_pain": mois, "florins_la_tonne": prix})


# --- Les dettes ----------------------------------------------------------------------------------

def _rendre(b):
    """Elle rend son prêt le plus cher dès qu'il lui resterait de quoi tenir."""
    prets = sorted(_dette.prets_de(b.monde, b.maison), key=lambda p: (-p.taux, p.principal, p.identifiant))
    reserve = _dette.charger_regles()["ia"]["mois_apres_avoir_rendu"] * b.depenses if prets else 0
    for pret in prets:
        intention = b.voir(_gestes.REMBOURSER, pret=pret.identifiant) if b.libres - pret.principal >= reserve else None
        if intention is not None:
            return intention, {"regle": "elle_rend_un_pret", "florins": pret.principal, "taux": pret.taux}
    return None


def _trouver_des_pieces(b):
    """Une guerre vide son trésor : elle emprunte de quoi tenir ; quand nul ne lui prête, elle affaiblit sa monnaie."""
    if not b.a_court or not b.lecture.guerres(b.maison):
        return None
    voulu = _dette.charger_regles()["ia"]["mois_a_tenir"] * b.depenses - b.libres
    for cid, florins in _dette.offres(b.monde, b.lecture, b.maison):
        intention = b.voir(_gestes.EMPRUNTER, cell=cid, florins=max(1, min(florins, int(voulu))))
        if intention is not None:
            return intention, {"regle": "elle_emprunte_pour_sa_guerre", "voulus": voulu, "tresor_florins": b.libres}
    intention = b.voir(_gestes.AFFAIBLIR_LA_MONNAIE)
    return intention and (intention, {"regle": "elle_affaiblit_sa_monnaie", "voulus": voulu, "tresor_florins": b.libres})


# --- Le négoce -------------------------------------------------------------------------------------

def _regler_le_peage(b):
    """Le péage qui rapporte le plus parmi ceux qui ne fâchent pas ses gens, quand il rapporte nettement mieux que le
    sien ; à court de pièces, et si sa Concorde le permet, parmi tous."""
    if not b.mois_de("peage"):
        return None
    prevision = _negoce.Prevision(b.monde, b.maison, lecture=b.lecture)
    niveaux, avant = prevision.regles.niveaux, _negoce.niveau_du_peage(b.monde, b.maison, prevision.regles)
    if not any(passent for _florins, passent in prevision.niveaux.values()):
        return None
    presse = b.a_court and b.concorde > b.comptes.ia["concorde_basse"]
    permis = [n for n in niveaux.values() if n.concorde >= 0 or presse]
    choisi = max(permis, key=lambda n: (prevision.niveaux[n.id][0], -n.part))
    florins, actuels = prevision.niveaux[choisi.id][0], prevision.niveaux[avant.id][0]
    if choisi == avant or (avant in permis and florins < actuels * prevision.regles.ia["gain_pour_changer"]):
        return None
    intention = b.voir(_gestes.FIXER_PEAGE, niveau=choisi.id)
    return intention and (intention, {"regle": "elle_regle_son_peage", "avant": avant.id, "florins_par_mois": florins,
                                      "florins_par_mois_avant": actuels})


def _ouvrir_une_foire(b):
    """Une foire au bourg le plus peuplé de ses routes, si ses péages la remboursent assez vite."""
    if not b.mois_de("foire") or not b.au_large:
        return None
    regles = _negoce.charger_regles()
    prix = _negoce.prix_d_une_foire(b.lecture, b.maison, regles)
    if b.libres - prix < b.comptes.ia["mois_de_reserve"] * b.depenses:
        return None
    prevision, foires = _negoce.Prevision(b.monde, b.maison, regles, b.lecture), b.monde.negoce.foires
    passent = {cid for p in b.monde.negoce.passages.values() for cid in p.chemin} & prevision.places
    bourgs = sorted((cid for cid in passent if cid not in foires),
                    key=lambda cid: (-b.monde.cells[cid].lieux[0].population, cid))
    for cid in bourgs[:1]:
        peages, _au_bourg, gagnes = prevision.foire(cid)
        net = (peages - regles.foires["par_mois_florins"]) * MOIS_DE_L_ANNEE
        if net * regles.ia["annees_pour_une_foire"] < prix:
            return None
        intention = b.voir(_gestes.TENIR_UNE_FOIRE, cell=cid, ouvre=True)
        return intention and (intention, {"regle": "elle_ouvre_une_foire", "florins": prix, "florins_par_an": net,
                                          "courants_gagnes": gagnes})
    return None


# --- Les terres ---------------------------------------------------------------------------------------

def _a_deranger(b, pays, rare=False) -> bool:
    """Vrai si l'on peut proposer un marché à ce pays : le dernier entre nous est assez ancien, et le joueur n'a pas déjà
    une demande sur sa table. `rare` : une occasion qui n'attend que derrière un autre marché."""
    from sim.diplomatie_ia import _joueur_a_deranger
    jours = _foncier.charger_regles().ia["jours_entre_offres"]
    marches = [d for d in b.monde.demandes if d.sorte in _diplomatie.MARCHES]
    if any({d.de, d.a} == {b.maison, pays} and (b.lecture.tick - d.tick) * _constantes.TICK_DURATION_DAYS < jours
           for d in marches):
        return False
    if rare:
        return not any(d.a == pays and d.etat == _diplomatie.EN_ATTENTE for d in marches)
    return pays != b.joueur or _joueur_a_deranger(b.lecture, b.joueur)


def _reprendre_une_terre(b):
    """Elle reprend une terre engagée dès que son trésor le permet."""
    for gage in sorted(b.monde.foncier.gages, key=lambda g: (g.fin, g.identifiant)):
        if gage.de == b.maison and b.libres - gage.florins >= b.comptes.ia["mois_de_reserve"] * b.depenses:
            intention = b.voir(_gestes.REPRENDRE_UNE_TERRE, gage=gage.identifiant)
            if intention is not None:
                return intention, {"regle": "elle_reprend_une_terre", "florins": gage.florins}
    return None


def _terres_a_vendre(b, pays) -> list:
    """Les provinces où ce pays tient des lieux que `b` convoite : celles où `b` en tient aussi."""
    return sorted(b.lecture.cellules(b.maison) & b.lecture.cellules(pays))


def _acheter_une_terre(b):
    """La terre d'un voisin mêlée aux siennes, quand le prix demandé vaut ce qu'elle en donnerait."""
    if not b.mois_de("terre") or not b.au_large:
        return None
    regles, offres = _foncier.charger_regles(), []
    pieces = _foncier.pieces_a_placer(b.lecture, b.maison, regles)
    for pays in b.lecture.pays:
        if pays == b.maison or not (communes := _terres_a_vendre(b, pays)) or not _a_deranger(b, pays):
            continue
        for cid in communes:
            demande = _foncier.prix_demande(b.lecture, pays, b.maison, cid, regles=regles)
            if demande.refus is not None or not 0 < demande.florins <= pieces:
                continue
            donne = _foncier.prix_offert(b.lecture, b.maison, pays, cid, regles=regles)
            if donne.refus is None and demande.florins <= donne.florins * regles.ia["prix_au_plus"]:
                offres.append((demande.florins / donne.florins, cid, pays, demande.florins))
    for _rapport, cid, pays, florins in sorted(offres):
        intention = b.voir(_gestes.ACHETER_UNE_TERRE, cible=pays, cell=cid, rachat=False)
        if intention is not None:
            return intention, {"regle": "elle_achete_une_terre", "cible": pays, "florins": florins}
    return None


def _acheteurs(b, cid, rachat) -> list:
    """`(florins, pays)` de ceux qui paieraient la terre, le mieux disant d'abord."""
    regles, trouves = _foncier.charger_regles(), []
    for pays in sorted(b.lecture.voisins(cid)):
        if pays != b.maison and _a_deranger(b, pays, rare=not rachat):
            offre = _foncier.prix_offert(b.lecture, pays, b.maison, cid, rachat, regles)
            if offre.refus is None and offre.florins > 0:
                trouves.append((offre.florins, pays))
    return sorted(trouves, key=lambda o: (-o[0], o[1]))


def _chercher_un_acheteur(b):
    """Un prince sans héritier offre ses terres au voisin qui en donne le plus ; un pays en guerre et à court, que nul
    ne sert plus, engage la moindre des siennes."""
    regles = _foncier.charger_regles()
    fait = _foncier.sans_heritier(b.monde, b.maison, regles)
    if fait is None and not (b.a_court and b.lecture.guerres(b.maison)):
        return None
    terres = [(_foncier.revenu_annuel(b.monde, cid, rangs), cid) for cid in sorted(b.lecture.cellules(b.maison))
              if (rangs := _foncier.lot_a_vendre(b.monde, b.fiche, cid, regles))]
    for _revenu, cid in sorted(terres, reverse=fait is not None):
        for florins, pays in _acheteurs(b, cid, rachat=fait is None):
            intention = b.voir(_gestes.VENDRE_UNE_TERRE, cible=pays, cell=cid, rachat=fait is None)
            if intention is not None:
                return intention, {"regle": "elle_engage_une_terre" if fait is None else "elle_vend_faute_d_heritier",
                                   "cible": pays, "florins": florins}
    return None


def _repondre_au_marche(b, demande):
    """Elle conclut un marché dont le prix lui va. Pour une terre qu'on lui vend, elle emprunte ce qui lui manque, et de quoi
    tenir ensuite, puis répond quand les pièces sont là."""
    from sim.intentions import TYPE_REPONDRE_A_UNE_DEMANDE, verifier_diplomatie
    avis, florins = _foncier.peser_un_marche(b.lecture, demande), demande.terre["florins"]
    raison = {"cible": demande.de, "florins": florins, "total": avis["total"], "raisons": avis["raisons"]}
    accepte = avis["accepte"]
    if accepte and demande.sorte == _foncier.VENTE and b.libres < florins:
        en_route = _monnaie.en_route_vers(b.monde, b.maison, _monnaie.EMPRUNTS)
        voulus = florins + _foncier.charger_regles().ia["mois_gardes"] * b.depenses - b.libres - en_route
        for cid, offerts in _dette.offres(b.monde, b.lecture, b.maison) if voulus > 0 else ():
            intention = b.voir(_gestes.EMPRUNTER, cell=cid, florins=min(offerts, math.ceil(voulus)))
            if intention is not None:
                return intention, {"regle": "elle_emprunte_pour_une_terre", "voulus": voulus, "tresor_florins": b.libres}
        if b.libres + en_route >= florins:
            return None
        accepte = False
    intention = {"type": TYPE_REPONDRE_A_UNE_DEMANDE, "maison": b.maison, "demande": demande.identifiant,
                 "accepte": accepte}
    if accepte and verifier_diplomatie(b.monde, intention, b.lecture)[0] is not None:
        intention |= {"accepte": False}
    return intention, {"regle": "le_prix_lui_va" if intention["accepte"] else "le_prix_ne_lui_va_pas"} | raison


# Au plus un par mois, le premier qui a une raison.
_GESTES_D_ARGENT = (_trouver_des_pieces, _chercher_un_acheteur, _rendre, _reprendre_une_terre, _regler_le_peage,
                    _ouvrir_une_foire, _acheter_une_terre)


def decider(lecture, maisons, joueur, pleine, propositions=()) -> list:
    """Les gestes d'économie du jour. `maisons` : la vue des maisons de l'IA, qui donne la forme de leurs gestes au
    relevé ; `joueur` : la maison choisie ou None ; `pleine` : l'IA agit, et ne fait pas que répondre ; `propositions` : ce
    qu'elle a déjà décidé ce jour."""
    from sim.intentions import pieces_prises
    monde, gestes = lecture.monde, []
    if None in (monde.negoce, monde.marche, monde.dettes, monde.foncier, monde.monnaie):
        return gestes
    fiches = {cle_du_registre(m): {"sorte": m.sorte, "id": m.id} for m in maisons}
    comptes, pays, marches = _monnaie.charger_regles(), set(lecture.pays), {}
    for demande in monde.demandes:
        if (demande.sorte in _diplomatie.MARCHES and demande.etat == _diplomatie.EN_ATTENTE and demande.a in pays
                and demande.a != joueur and demande.tick < monde.ticks_ecoules):
            marches.setdefault(demande.a, demande)
    prises = pieces_prises(monde, propositions, lecture)
    for maison in (m.id for m in monde.maisons):
        du_mois = pleine and maison in pays and maison != joueur and _jour_de_la_part(maison, monde.ticks_ecoules)
        if not du_mois and maison not in marches:
            continue
        bureau = _Bureau(lecture, maison, joueur, comptes, prises.get(maison, 0))
        # Un seul geste d'argent par jour : son trésor ne paie pas deux fois.
        argent = _repondre_au_marche(bureau, marches[maison]) if maison in marches else None
        if argent is None and du_mois:
            argent = next(filter(None, (geste(bureau) for geste in _GESTES_D_ARGENT)), None)
        fiche = fiches.get(maison) or {"sorte": lecture.par_id[maison].sorte, "id": maison}
        gestes += [{"maison": dict(fiche), "intention": intention, "raison": raison}
                   for intention, raison in filter(None, (_regler_le_grain(bureau) if du_mois else None, argent))]
    return gestes
