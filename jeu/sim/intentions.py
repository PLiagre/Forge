"""Dépôt des intentions du joueur, appliquées au tick suivant ; les gestes d'une bataille, au dépôt."""

from dataclasses import dataclass
import math
from operator import attrgetter

import sim.constants as _constantes
from sim import flux as _flux
import sim.ville1400 as _ville1400
from sim.site1400 import site_de
from sim import modificateurs as _modificateurs
from sim import evenements as _evenements
from sim import famille as _famille
from sim import gestes_de_la_cour as _cour
from sim import gestes_d_economie as _economie
from sim import gestes_de_la_famille as _maisonnee
from sim import gestes_d_etat as _etat
from sim import gestes_d_empire as _honneurs
from sim import gestes_d_intrigue as _intrigues
from sim import requetes as _requetes
from sim.chantiers import travail_requis_de_batiment, travail_requis_de_enceinte, travail_requis_de_parcelle, travail_requis_de_route
from sim.plan import Batiment, Enceinte, Parcelle, Plan, PlanInvalide, Rue, _points
from sim.puissances import PuissanceInvalide
from sim.lieux import partager
from sim.jouables import raison_de_refus
from sim.seigneuries import cellule_du_siege, charger_seigneuries, identifiant_de_seigneurie, numero_de_seigneurie

TYPE_CHOISIR_DEPART = "choisir_depart"
TYPE_FIXER_PART = "fixer_part"
TYPE_FIXER_IMPOT = "fixer_impot"
TYPE_TENIR_LA_COUR = "tenir_la_cour"
TYPE_OUVRIR_GRENIER = "ouvrir_grenier"
TYPE_TRACER_ROUTE = "tracer_route"
TYPE_DECOUPER_PARCELLE = "decouper_parcelle"
TYPE_POSER_BATIMENT = "poser_batiment"
TYPE_TRACER_ENCEINTE = "tracer_enceinte"
TYPE_DEPENSER_JAUGE = "depenser_jauge"
TYPE_BATIR_DANS_UNE_PROVINCE = "batir_dans_une_province"
TYPE_AMELIORER_UNE_PROVINCE = "ameliorer_une_province"
TYPE_ACCOMPLIR_MISSION = "accomplir_mission"
TYPE_FERMER_UNE_PROVINCE = "fermer_une_province"
TYPE_REPONDRE_EVENEMENT = "repondre_evenement"
TYPE_DECLARER_GUERRE = "declarer_guerre"
TYPE_LEVER_ARMEE = "lever_armee"
TYPE_MARCHER = "marcher"
TYPE_ASSIEGER = "assieger"
TYPE_DONNER_L_ASSAUT = "donner_l_assaut"
TYPE_RENVOYER_ARMEE = "renvoyer_armee"
TYPE_PROPOSER_PAIX = "proposer_paix"
TYPE_ACCEPTER_PAIX = "accepter_paix"
TYPE_REFUSER_PAIX = "refuser_paix"
TYPE_ENVOYER_UN_CADEAU = "envoyer_un_cadeau"
TYPE_PROPOSER_ALLIANCE = "proposer_alliance"
TYPE_GARANTIR = "garantir"
TYPE_ROMPRE_ALLIANCE = "rompre_alliance"
TYPE_APPELER_AUX_ARMES = "appeler_aux_armes"
TYPE_SE_RETIRER = "se_retirer"
TYPE_REPONDRE_A_UNE_DEMANDE = "repondre_a_une_demande"
TYPE_BATIR_SUR_UN_LOT = "batir_sur_un_lot"
TYPE_AMELIORER_UNE_MAISON = "ameliorer_une_maison"
TYPE_AGRANDIR_LA_VILLE = "agrandir_la_ville"
TYPE_AMENAGER_UNE_MAISON = "amenager_une_maison"
TYPE_REPARER_LES_MURS = "reparer_les_murs"
TYPE_DONNER_UNE_CONSIGNE = "donner_une_consigne"
TYPE_COMMANDER_SES_BATAILLES = "commander_ses_batailles"
TYPE_LIVRER_BATAILLE = "livrer_bataille"
TYPE_SE_DEROBER = "se_derober"
TYPE_ORDONNER_AUX_TROUPES = "ordonner_aux_troupes"
TYPE_CONFIER_BATAILLE = "confier_bataille"
TYPES_DE_BATAILLE = (TYPE_COMMANDER_SES_BATAILLES, TYPE_LIVRER_BATAILLE, TYPE_SE_DEROBER, TYPE_ORDONNER_AUX_TROUPES,
                     TYPE_CONFIER_BATAILLE)
TYPES_DE_LA_CITE = (TYPE_BATIR_SUR_UN_LOT, TYPE_AMELIORER_UNE_MAISON, TYPE_AMENAGER_UNE_MAISON, TYPE_AGRANDIR_LA_VILLE,
                    TYPE_REPARER_LES_MURS)
NATURES_BATIMENT = ("maison", "scierie", "four")

CHAMPS_OBLIGATOIRES = {
    TYPE_OUVRIR_GRENIER: ("type", "maison", "kg"),
    TYPE_FIXER_PART: ("type", "maison", "part"),
    TYPE_FIXER_IMPOT: ("type", "maison", "niveau"),
    TYPE_TENIR_LA_COUR: ("type", "maison", "train"),
    TYPE_TRACER_ROUTE: ("type", "cell", "points", "largeur_m", "maison"),
    TYPE_DECOUPER_PARCELLE: ("type", "cell", "rue", "segment", "debut_m", "facade_m", "profondeur_m", "cote", "maison"),
    TYPE_POSER_BATIMENT: ("type", "cell", "parcelle", "nature", "maison"),
    TYPE_TRACER_ENCEINTE: ("type", "cell", "points", "maison"),
    TYPE_DEPENSER_JAUGE: ("type", "maison", "geste"),
    TYPE_BATIR_DANS_UNE_PROVINCE: ("type", "maison", "cell", "nature"),
    TYPE_AMELIORER_UNE_PROVINCE: ("type", "maison", "cell"),
    TYPE_FERMER_UNE_PROVINCE: ("type", "maison", "cell", "fermee"),
    TYPE_REPONDRE_EVENEMENT: ("type", "maison", "choix"),
    TYPE_DECLARER_GUERRE: ("type", "maison", "cible"),
    TYPE_LEVER_ARMEE: ("type", "maison", "lieux", "vivres_kg"),
    TYPE_MARCHER: ("type", "maison", "armee", "cell", "rang"),
    TYPE_ASSIEGER: ("type", "maison", "armee"),
    TYPE_DONNER_L_ASSAUT: ("type", "maison", "armee"),
    TYPE_RENVOYER_ARMEE: ("type", "maison", "armee"),
    TYPE_PROPOSER_PAIX: ("type", "maison", "cible", "termes"),
    TYPE_ACCEPTER_PAIX: ("type", "maison", "proposition"),
    TYPE_REFUSER_PAIX: ("type", "maison", "proposition"),
    TYPE_ENVOYER_UN_CADEAU: ("type", "maison", "cible"),
    TYPE_PROPOSER_ALLIANCE: ("type", "maison", "cible"),
    TYPE_GARANTIR: ("type", "maison", "cible"),
    TYPE_ROMPRE_ALLIANCE: ("type", "maison", "cible"),
    TYPE_APPELER_AUX_ARMES: ("type", "maison", "cible", "guerre"),
    TYPE_SE_RETIRER: ("type", "maison", "guerre"),
    TYPE_REPONDRE_A_UNE_DEMANDE: ("type", "maison", "demande", "accepte"),
    TYPE_BATIR_SUR_UN_LOT: ("type", "maison", "cell", "lot", "usage"),
    TYPE_AMELIORER_UNE_MAISON: ("type", "maison", "cell", "lot"),
    TYPE_AMENAGER_UNE_MAISON: ("type", "maison", "cell", "lot", "usage"),
    TYPE_AGRANDIR_LA_VILLE: ("type", "maison", "cell", "ouvrage"),
    TYPE_REPARER_LES_MURS: ("type", "maison", "cell"),
    TYPE_DONNER_UNE_CONSIGNE: ("type", "maison", "cell", "consigne", "valeur"),
    TYPE_COMMANDER_SES_BATAILLES: ("type", "maison", "valeur"),
    TYPE_LIVRER_BATAILLE: ("type", "maison", "bataille"),
    TYPE_SE_DEROBER: ("type", "maison", "bataille"),
    TYPE_ORDONNER_AUX_TROUPES: ("type", "maison", "bataille", "ordres"),
    TYPE_CONFIER_BATAILLE: ("type", "maison", "bataille", "confiee"),
    TYPE_ACCOMPLIR_MISSION: ("type", "maison", "mission"),
    **_economie.CHAMPS,
    **_maisonnee.CHAMPS,
    **_cour.CHAMPS,
    **_etat.CHAMPS,
    **_requetes.CHAMPS,
    **_intrigues.CHAMPS,
    **_honneurs.CHAMPS,
}


class IntentionRefusee(ValueError):
    """Intention impossible à jouer, refusée avant toute mise en attente."""


@dataclass(frozen=True)
class ChoixDepart:
    identifiant: int

    def appliquer(self, monde):
        monde.maison_du_joueur = identifiant_de_seigneurie(self.identifiant)
        _famille.suivre_la_maison(monde, monde.maison_du_joueur)


@dataclass(frozen=True)
class ChoixDeMaison:
    """Le choix d'une maison jouable autre qu'une seigneurie de départ."""
    maison: str

    def appliquer(self, monde):
        monde.maison_du_joueur = self.maison
        _famille.suivre_la_maison(monde, self.maison)


@dataclass(frozen=True)
class FixerPart:
    maison: str
    part: int | float

    def appliquer(self, monde):
        monde.parts[self.maison] = self.part


@dataclass(frozen=True)
class FixerImpot:
    maison: str
    niveau: str

    def appliquer(self, monde):
        """L'impôt en pièces de la maison (sim.monnaie), au tick suivant le dépôt."""
        from sim import monnaie
        monnaie.fixer_impot(monde, self.maison, self.niveau)


@dataclass(frozen=True)
class TenirLaCour:
    maison: str
    train: str

    def appliquer(self, monde):
        """Le train de l'hôtel du prince (sim.monnaie), au tick suivant le dépôt."""
        from sim import monnaie
        monnaie.tenir_la_cour(monde, self.maison, self.train)


def _lieux_de_la_maison(monde, maison, indice=None):
    """Relit l'index des routes, dans l'ordre de la table, sans registre."""
    routes = monde.routes_des_lieux
    if indice is None:
        indice = routes.noms.index(maison)
    return routes.lieux_du_maitre(indice)


def _poids_des_lieux(monde, entrees):
    lieux = [monde.cells[cid].lieux[rang] for cid, rang, _ in entrees]
    dettes = [lieu.dette_alimentaire_kg for lieu in lieux]
    return dettes if any(dettes) else [lieu.population for lieu in lieux]


@dataclass(frozen=True)
class OuvrirGrenier:
    maison: str
    kg: int | float

    def appliquer(self, monde):
        nourriture = _constantes.MARCHANDISE_NOURRITURE
        panier = monde.greniers[self.maison]
        panier[nourriture] = panier.get(nourriture, 0.0) - self.kg
        indice = monde.routes_des_lieux.noms.index(self.maison)
        entrees = _lieux_de_la_maison(monde, self.maison, indice)
        parts = partager(self.kg, _poids_des_lieux(monde, entrees))
        jour = _flux.jour_courant(monde)
        if jour is not None:
            jour.rendu[indice] += self.kg
        for (cid, rang, jours), part in zip(entrees, parts):
            if part:
                arrivee = monde.ticks_ecoules + jours - 1
                charges = monde.secours.setdefault(arrivee, {})
                cle = (cid, rang)
                charges[cle] = charges.get(cle, 0.0) + part


# Les gestes de la maisonnée qui donnent une dot : leurs `florins` et leurs `kg` sont engagés jusqu'au tick.
_GESTES_A_DOT = (_maisonnee.ProposerUnMariage, _maisonnee.RepondreAUnMariage)


def grain_libre(monde, maison):
    """Le grain du grenier de la maison, moins celui que ses ouvertures déjà déposées pour le tick ont engagé.

    Les `OuvrirGrenier`, les `RepondreEvenement`, les vivres des `LeverArmee`, les rançons que les
    `AccepterPaix` en attente font verser à la maison et ses dots comptent : le grenier ne paie jamais deux fois.
    """
    reste = monde.greniers[maison].get(_constantes.MARCHANDISE_NOURRITURE, 0.0)
    for precedent in monde.intentions_en_attente:
        if isinstance(precedent, (OuvrirGrenier, RepondreEvenement)) and precedent.maison == maison:
            reste -= precedent.kg
        elif isinstance(precedent, LeverArmee) and precedent.maison == maison:
            reste -= precedent.vivres_kg
        elif isinstance(precedent, AccepterPaix) and precedent.payeur == maison:
            reste -= precedent.kg
        elif isinstance(precedent, _GESTES_A_DOT) and precedent.maison == maison:
            reste -= precedent.kg
    return reste


def _pieces_d_un_geste(monde, geste) -> float:
    """Les pièces que ce geste prendra au trésor de sa maison."""
    from sim import batiments
    if isinstance(geste, BatirDansUneProvince):
        return batiments.cout_pieces(monde, batiments.charger_types()[geste.nature], geste.cell_id)
    if isinstance(geste, (EnvoyerUnCadeau, RepondreAUneDemande, RepondreEvenement, _requetes.RepondreAUneRequete, *_honneurs.QUI_PAIENT,
                          _cour.FaireUnDon, *_GESTES_A_DOT)):
        return geste.florins
    return _economie.florins_engages(geste)


def pieces_engagees(monde) -> dict:
    """maison → les pièces que ses gestes déjà déposés pour le tick prendront à son trésor."""
    engagees = {}
    for depose in monde.intentions_en_attente:
        if florins := _pieces_d_un_geste(monde, depose):
            engagees[depose.maison] = engagees.get(depose.maison, 0) + florins
    return engagees


def pieces_libres(monde, maison) -> float:
    """Les pièces au trésor de la maison que rien n'engage encore : le trésor ne paie jamais deux fois."""
    from sim import monnaie
    return monnaie.tresor_de(monde, maison) - pieces_engagees(monde).get(maison, 0)


def kilos_du_grenier(monde, maison, part):
    """Les kilos que verserait une ouverture de `part` du grain libre ; refuse une maison que le secours ne sert pas."""
    if maison not in getattr(monde.routes_des_lieux, "noms", ()):
        raise IntentionRefusee(f"maison sans lieu : {maison}")
    if not any(_poids_des_lieux(monde, _lieux_de_la_maison(monde, maison))):
        raise IntentionRefusee(f"lieux sans dette ni habitants : {maison}")
    return part * grain_libre(monde, maison)


def _ouvrir_grenier(monde, intention):
    maison, kg = intention["maison"], intention["kg"]
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        raise IntentionRefusee(f"maison inconnue ou mal formée : {maison!r}")
    if maison not in getattr(monde.routes_des_lieux, "noms", ()):
        raise IntentionRefusee(f"maison sans lieu : {maison}")
    if (isinstance(kg, bool) or not isinstance(kg, (int, float))
            or (isinstance(kg, float) and not math.isfinite(kg)) or kg <= 0):
        raise IntentionRefusee(f"kg invalide : {kg!r}")
    reste = grain_libre(monde, maison)
    if kg > reste:
        raise IntentionRefusee(f"grenier insuffisant : {kg} kg demandés, {reste} kg disponibles")
    if not any(_poids_des_lieux(monde, _lieux_de_la_maison(monde, maison))):
        raise IntentionRefusee(f"lieux sans dette ni habitants : {maison}")
    geste = OuvrirGrenier(maison, kg)
    monde.intentions_en_attente.append(geste)
    return geste


@dataclass(frozen=True)
class DepenserJauge:
    maison: str
    geste: str

    def appliquer(self, monde):
        """Dépense les points du geste et déplace sa jauge (sim.jauges), au tick suivant le dépôt."""
        from sim import jauges
        jauges.appliquer_geste(monde, self.maison, self.geste)


def refus_d_une_depense(monde, maison, geste, regles=None) -> str | None:
    """Pourquoi la maison ne peut pas faire maintenant ce geste payé en points, ce qu'elle a déjà déposé pour le tick compris :
    le dépôt et l'écran le jugent à l'identique."""
    from sim import jauges
    engages, effets = [], []
    for i in monde.intentions_en_attente:
        if isinstance(i, DepenserJauge) and i.maison == maison:
            engages.append(i.geste)
        elif isinstance(i, RepondreEvenement) and i.maison == maison:
            # La réponse déposée a déjà son effet sur les jauges, à son rang dans l'ordre du dépôt ; celle d'une affaire de
            # cour close entre-temps n'en aura aucun.
            retenu = _evenements.choix_attendu(monde, maison, i.choix)
            if retenu is not None:
                effets.append((len(engages), dict(retenu.jauges)))
    ameliorations = [i.cell_id for i in monde.intentions_en_attente
                     if isinstance(i, AmeliorerUneProvince) and i.maison == maison]
    return jauges.verifier_geste(monde, maison, geste, jauges.charger_regles() if regles is None else regles, engages,
                                 ameliorations=ameliorations, effets=effets,
                                 depenses=points_des_gestes(monde, maison))


def _depenser_jauge(monde, intention):
    """Le geste qui dépense une jauge, refusé avec sa raison s'il n'est pas payable au dépôt."""
    maison, geste = intention["maison"], intention["geste"]
    raison = refus_d_une_depense(monde, maison, geste)
    if raison is not None:
        raise IntentionRefusee(raison)
    depense = DepenserJauge(maison, geste)
    monde.intentions_en_attente.append(depense)
    return depense


@dataclass(frozen=True)
class RepondreEvenement:
    maison: str
    choix: str
    kg: int | float  # les kilos de l'ouverture, comptés au dépôt ; 0 pour un choix sans part du grenier
    florins: int = 0  # ce que coûte le silence d'un prétendant, engagé jusqu'au tick

    def appliquer(self, monde):
        """Joue le choix (sim.evenements.appliquer_choix), à l'étape des intentions du tick suivant le dépôt."""
        _evenements.appliquer_choix(monde, self.maison, self.choix, self.kg, florins=self.florins)


def verifier_reponse(monde, maison, choix):
    """`(refus, kg)` : la raison du dépôt d'une réponse à l'événement de la maison, ou None, et ses kilos.

    Ne lit et n'écrit rien d'autre : le dépôt, `GET /evenement` et l'IA le jouent à l'identique.
    Le choix par défaut n'est jamais refusé pour sa jauge, il est borné ; une hausse au-delà
    du maximum l'est aussi.
    """
    from sim import jauges
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        return f"maison inconnue ou mal formée : {maison!r}", 0
    lues = _evenements.attentes(monde, maison)
    if not lues:
        return f"aucun événement en attente : {maison}", 0
    definitions = _evenements.charger_evenements()
    # Les identifiants des choix sont uniques : le choix dit à quel événement il répond.
    attente, definition, retenu = next(
        ((a, d, r) for a in lues for d in (definitions[a["identifiant"]],) if isinstance(choix, str)
         and (r := d.choix_de(choix)) is not None), (None, None, None))
    if retenu is None:
        ids = ", ".join(sorted(c.identifiant for a in lues for c in definitions[a["identifiant"]].choix))
        return f"choix inconnu : {choix!r} ({ids})", 0
    if any(isinstance(i, RepondreEvenement) and i.maison == maison and definition.choix_de(i.choix)
           for i in monde.intentions_en_attente):
        return f"réponse déjà déposée : {maison}", 0
    if retenu.cour is not None:
        from sim import complot

        refus = complot.refus_du_choix(monde, maison, attente, retenu.cour, pieces_libres(monde, maison))
        if refus is not None:
            return refus, 0
    if retenu.pretendant is not None:
        from sim import heritage

        individu = heritage.contestation_de(monde, maison)
        if individu is None or individu.id != attente["personne"]:
            return "votre prétendant n'est plus là : l'affaire se clôt d'elle-même", 0
        refus = heritage.refus_du_choix(monde, maison, individu.id, retenu.pretendant, pieces_libres(monde, maison))
        if refus is not None:
            return refus, 0
    kg = 0
    if retenu.grenier is not None:
        try:
            kg = kilos_du_grenier(monde, maison, retenu.grenier)
        except IntentionRefusee as refus:
            return str(refus), 0
        if kg <= 0:
            return "votre grenier est vide : rien à ouvrir", kg
    if retenu.jauges and retenu.identifiant != definition.par_defaut:
        engages = [i.geste for i in monde.intentions_en_attente
                   if isinstance(i, DepenserJauge) and i.maison == maison]
        refus = jauges.verifier_baisses(monde, maison, retenu.jauges, jauges.charger_regles(), engages)
        if refus is not None:
            return refus, kg
    return None, kg


def _repondre_evenement(monde, intention):
    """La réponse à un événement à choix : refusée avec sa raison, sans rien écrire, ou mise en attente."""
    maison, choix = intention["maison"], intention["choix"]
    refus, kg = verifier_reponse(monde, maison, choix)
    if refus is not None:
        raise IntentionRefusee(refus)
    florins = 0
    retenu = _evenements.choix_attendu(monde, maison, choix)
    if retenu.pretendant is not None:
        from sim import heritage

        if retenu.pretendant == heritage.SILENCE:
            florins = heritage.prix_du_silence(monde, maison)
    if retenu.cour is not None:
        from sim import complot

        if retenu.cour == complot.GAGNER:
            florins = complot.prix_pour_gagner(monde, maison)
    reponse = RepondreEvenement(maison, choix, kg, florins)
    monde.intentions_en_attente.append(reponse)
    return reponse


@dataclass(frozen=True)
class AmeliorerUneProvince:
    maison: str
    cell_id: int

    def appliquer(self, monde):
        """Dépense la Plume, monte le niveau de la cellule et pose son modificateur (sim.jauges), au tick suivant le dépôt."""
        from sim import jauges
        jauges.appliquer_amelioration(monde, self.maison, self.cell_id)


@dataclass(frozen=True)
class AccomplirMission:
    maison: str
    mission: str

    def appliquer(self, monde):
        """Prend la mission et donne sa récompense (sim.missions), si ses buts tiennent encore ce jour-là."""
        from sim import missions
        missions.accomplir(monde, self.maison, self.mission)


def refus_d_une_mission(lecture, maison, mission) -> str | None:
    """Pourquoi la maison ne prend pas cette mission, ou None : ses buts ne sont pas atteints, ou elle l'a déjà prise ce
    jour. Le dépôt et l'écran le jugent à l'identique."""
    from sim import missions
    raison = missions.verifier(lecture, maison, mission)
    if raison is None and any(isinstance(i, AccomplirMission) and (i.maison, i.mission) == (maison, mission)
                              for i in lecture.monde.intentions_en_attente):
        raison = "cette mission est déjà prise : sa récompense arrive demain"
    return raison


def _accomplir_mission(monde, intention):
    """Une mission dont les buts sont atteints, refusée avec sa raison sinon ; un seul dépôt par mission."""
    from sim.diplomatie import Lecture
    maison, mission = intention["maison"], intention["mission"]
    raison = refus_d_une_mission(Lecture(monde), maison, mission)
    if raison is not None:
        raise IntentionRefusee(raison)
    prise = AccomplirMission(maison, mission)
    monde.intentions_en_attente.append(prise)
    return prise


def refus_d_une_amelioration(monde, maison, cell_id, regles=None) -> str | None:
    """Pourquoi la maison ne peut pas améliorer maintenant cette province, ce qu'elle a déjà déposé pour le tick compris :
    le dépôt et l'écran le jugent à l'identique."""
    from sim import jauges
    engages = [i.geste for i in monde.intentions_en_attente
               if isinstance(i, DepenserJauge) and i.maison == maison]
    cellules = [i.cell_id for i in monde.intentions_en_attente
                if isinstance(i, AmeliorerUneProvince) and i.maison == maison]
    return jauges.verifier_amelioration(monde, maison, cell_id, jauges.charger_regles() if regles is None else regles, engages, cellules,
                                        depenses=points_des_gestes(monde, maison))


def _ameliorer_une_province(monde, intention):
    """Une province de plus au niveau suivant, refusée avec sa raison si elle n'est pas à la maison ou pas payable."""
    maison, cell_id = intention["maison"], intention["cell"]
    raison = refus_d_une_amelioration(monde, maison, cell_id)
    if raison is not None:
        raise IntentionRefusee(raison)
    amelioration = AmeliorerUneProvince(maison, cell_id)
    monde.intentions_en_attente.append(amelioration)
    return amelioration


@dataclass(frozen=True)
class FermerUneProvince:
    maison: str
    cell_id: int
    fermee: bool

    def appliquer(self, monde):
        """Ferme la province contre la peste, ou la rouvre (sim.peste), au tick suivant le dépôt."""
        from sim import peste
        (peste.fermer if self.fermee else peste.rouvrir)(monde, self.cell_id)


def fermeture_en_attente(monde, cell_id):
    """Ce que le geste déposé pour le tick fera de la province : vrai, elle ferme ; faux, elle rouvre ; None, rien n'attend."""
    return next((i.fermee for i in monde.intentions_en_attente
                 if isinstance(i, FermerUneProvince) and i.cell_id == cell_id), None)


def _fermer_une_province(monde, intention):
    """Fermer une province contre la peste, ou la rouvrir ; redonné avant le tick, le geste remplace celui qui attend."""
    from sim import peste
    maison, cell_id, fermee = intention["maison"], intention["cell"], intention["fermee"]
    raison = peste.verifier_fermeture(monde, maison, cell_id, fermee)
    if raison is not None:
        raise IntentionRefusee(raison)
    geste = FermerUneProvince(maison, cell_id, fermee)
    for rang, precedent in enumerate(monde.intentions_en_attente):
        if isinstance(precedent, FermerUneProvince) and precedent.cell_id == cell_id:
            monde.intentions_en_attente[rang] = geste
            return geste
    monde.intentions_en_attente.append(geste)
    return geste


@dataclass(frozen=True)
class BatirDansUneProvince:
    maison: str
    cell_id: int
    nature: str
    parcelle: int | None = None

    def appliquer(self, monde):
        """Ouvre le chantier du bâtiment (sim.batiments), au tick suivant le dépôt."""
        from sim import batiments
        batiments.poser(monde, self.maison, self.cell_id, self.nature, parcelle=self.parcelle)


def parcelles_prises(monde, cell_id) -> dict:
    """identifiant de parcelle → « bâtie » ou « promise », pour le plan de `cell_id`.

    Bâtie : un bâtiment du plan ou un bâtiment de province s'y tient. Promise : une pose ou un bâtiment
    de province déposés pour le tick suivant la désignent. C'est la seule lecture de ce qu'une parcelle
    porte : la pose d'un bâtiment, celle d'un bâtiment de province et l'ouverture des maisons la partagent.
    """
    prises = {b.parcelle: "bâtie" for b in monde.plans[cell_id].batiments}
    for b in getattr(monde, "batiments_de_province", ()):
        if b.cell_id == cell_id and b.parcelle is not None:
            prises[b.parcelle] = "bâtie"
    for i in monde.intentions_en_attente:
        if (isinstance(i, (PoseBatiment, BatirDansUneProvince)) and i.cell_id == cell_id
                and i.parcelle is not None):
            prises.setdefault(i.parcelle, "promise")
    return prises


def _parcelle_de_province(monde, cell_id, identifiant):
    """Refuse la parcelle d'un bâtiment de province si elle n'est pas au plan, pas achevée ou déjà prise."""
    if isinstance(identifiant, bool) or not isinstance(identifiant, int):
        raise IntentionRefusee(f"parcelle invalide : entier attendu, reçu {identifiant!r}")
    parcelle = next((p for p in monde.plans[cell_id].parcelles if p.identifiant == identifiant), None)
    if parcelle is None:
        raise IntentionRefusee(f"parcelle absente du plan : {identifiant!r}")
    if parcelle.en_chantier:
        raise IntentionRefusee(f"parcelle en chantier : {identifiant} ({parcelle.travail_fourni}/"
                               f"{parcelle.travail_requis} journées)")
    prise = parcelles_prises(monde, cell_id).get(identifiant)
    if prise is not None:
        raise IntentionRefusee(f"parcelle déjà {prise} : {identifiant}")


def batiments_engages(monde, maison) -> tuple:
    """Les (cellule, nature) des bâtiments de province que `maison` a déjà déposés pour le tick suivant."""
    return tuple((i.cell_id, i.nature) for i in monde.intentions_en_attente
                 if isinstance(i, BatirDansUneProvince) and i.maison == maison)


def _batir_dans_une_province(monde, intention):
    """Un bâtiment de la carte, ou de la ville sur une parcelle : refusé avec sa raison, sans rien écrire."""
    from sim import batiments
    maison, cell_id, nature = intention["maison"], intention["cell"], intention["nature"]
    if isinstance(cell_id, bool) or not isinstance(cell_id, int):
        raise IntentionRefusee(f"cell invalide : entier attendu, reçu {cell_id!r}")
    engages = batiments_engages(monde, maison)
    raison = batiments.verifier(monde, maison, cell_id, nature, batiments.charger_types(), engages)
    if raison is not None:
        raise IntentionRefusee(raison)
    parcelle = intention.get("parcelle")
    if parcelle is not None:
        _parcelle_de_province(monde, cell_id, parcelle)
    batir = BatirDansUneProvince(maison, cell_id, nature, parcelle)
    monde.intentions_en_attente.append(batir)
    return batir


@dataclass(frozen=True)
class OuvrirUnChantier:
    """Un chantier de la ville dessinée : une maison neuve, améliorée ou aménagée, la forteresse ou l'enceinte agrandie."""
    maison: str
    cell_id: int
    ouvrage: str
    lot: int | None
    usage: str | None
    geste: str  # ce qu'on fait du lot : `sim.cite.BATIR`, `AMELIORER` ou `AMENAGER`
    avance_kg: float  # le grain d'avance compté au dépôt, que les dépôts suivants ne comptent plus
    planches_kg: float  # les planches de la halle comptées au dépôt, de même

    def appliquer(self, monde):
        """Ouvre le chantier (sim.cite), au tick suivant le dépôt."""
        from sim import cite
        cite.ouvrir(monde, self.maison, self.cell_id, self.ouvrage, self.lot, self.usage, self.geste)


def chantiers_deposes(monde) -> tuple:
    """Les chantiers de ville déposés pour le tick suivant (`OuvrirUnChantier`), dans l'ordre du dépôt."""
    return tuple(i for i in monde.intentions_en_attente if isinstance(i, OuvrirUnChantier))


def le_plan_touche(monde, cell_id, emprise) -> bool:
    """Vrai si une rue ou une parcelle tracée à la main dans cette ville, déposée comprise, touche cette emprise."""
    plan, emprises = monde.plans[cell_id], []
    rues = [(r.points, r.largeur_m) for r in plan.rues]
    contours = [p.contour for p in plan.parcelles]
    for i in monde.intentions_en_attente:
        if isinstance(i, TraceRoute) and i.cell_id == cell_id:
            rues.append((i.points, i.largeur_m))
        elif isinstance(i, DecoupeParcelle) and i.cell_id == cell_id:
            contours.append(i.contour)
    for points, largeur_m in rues:
        emprises += [_ville1400.emprise_de_rue((a, b), largeur_m) for a, b in zip(points, points[1:]) if a != b]
    return _ville1400.maison_touchee({"maisons": [{"emprise": emprise}]}, emprises + contours) is not None


def _ouvrir_un_chantier(monde, intention):
    """Bâtir sur un lot, améliorer ou aménager une maison, agrandir la forteresse ou l'enceinte, réparer les murs : refusé avec
    sa raison, sans rien écrire."""
    from sim import cite
    type_intention, maison, cell_id = intention["type"], intention["maison"], intention["cell"]
    ouvrage, lot, usage = cite.MAISON, intention.get("lot"), intention.get("usage")
    geste = {TYPE_BATIR_SUR_UN_LOT: cite.BATIR, TYPE_AMENAGER_UNE_MAISON: cite.AMENAGER}.get(type_intention, cite.AMELIORER)
    if type_intention == TYPE_AGRANDIR_LA_VILLE:
        ouvrage = intention["ouvrage"]
        if ouvrage not in cite.OUVRAGES:
            raise IntentionRefusee(f"ouvrage inconnu : {ouvrage!r} ({', '.join(cite.OUVRAGES)})")
    elif type_intention == TYPE_REPARER_LES_MURS:
        ouvrage = cite.REPARATION
    refus, projet = cite.juger(monde, maison, cell_id, ouvrage, lot, usage, geste, chantiers_deposes(monde))
    if refus is not None:
        raise IntentionRefusee(refus)
    chantier = OuvrirUnChantier(maison, cell_id, ouvrage, lot, usage, geste, cite.avance_kg(monde, cell_id, projet), projet.kg[cite.PLANCHES])
    monde.intentions_en_attente.append(chantier)
    return chantier


@dataclass(frozen=True)
class DonnerUneConsigne:
    """Ce qu'un maître demande à sa ville pour les jours où il n'y est pas (`sim.consignes`)."""
    maison: str
    cell_id: int
    consigne: str
    valeur: object  # un usage d'atelier, des jours, ou ce que font les syndics

    def appliquer(self, monde):
        from sim import consignes
        consignes.donner(monde, self.cell_id, self.consigne, self.valeur)


def _donner_une_consigne(monde, intention):
    """Une consigne à la fois ; redonnée avant le tick, elle remplace celle qui attend."""
    from sim import consignes
    maison, cell_id, consigne, valeur = (intention[cle] for cle in ("maison", "cell", "consigne", "valeur"))
    raison = consignes.verifier(monde, maison, cell_id, consigne, valeur)
    if raison is not None:
        raise IntentionRefusee(raison)
    geste = DonnerUneConsigne(maison, cell_id, consigne, tuple(valeur) if isinstance(valeur, list) else valeur)
    for rang, precedent in enumerate(monde.intentions_en_attente):
        if isinstance(precedent, DonnerUneConsigne) and (precedent.cell_id, precedent.consigne) == (cell_id, consigne):
            monde.intentions_en_attente[rang] = geste
            return geste
    monde.intentions_en_attente.append(geste)
    return geste


@dataclass(frozen=True)
class DeclarerGuerre:
    maison: str
    cible: str

    def appliquer(self, monde):
        """Ouvre la guerre (sim.guerre), au tick suivant le dépôt."""
        from sim import guerre
        guerre.declarer(monde, self.maison, self.cible)


@dataclass(frozen=True)
class LeverArmee:
    maison: str
    lieux: tuple  # ((cell_id, rang, hommes), …), triés
    vivres_kg: int | float

    def appliquer(self, monde):
        """Retire les hommes des lieux et les vivres du grenier ; l'armée naît au bourg de la capitale."""
        from sim import guerre
        guerre.lever(monde, self.maison, self.lieux, self.vivres_kg)


@dataclass(frozen=True)
class Marcher:
    maison: str
    armee: int
    cell_id: int
    rang: int

    def appliquer(self, monde):
        """Donne à l'armée sa destination et sa route ; elle marche au maillon de la guerre."""
        from sim import guerre
        guerre.marcher(monde, self.armee, self.cell_id, self.rang)


@dataclass(frozen=True)
class Assieger:
    maison: str
    armee: int

    def appliquer(self, monde):
        """Pose le siège, sauf si une paix signée plus tôt dans le jour a fini la guerre : le bourg ne fuit pas."""
        from sim import guerre
        armee = next(a for a in monde.armees if a.identifiant == self.armee)
        if guerre.en_guerre(monde, self.maison, monde.cells[armee.cell_id].lieux[0].maitre):
            guerre.assieger(monde, self.armee)


@dataclass(frozen=True)
class DonnerLAssaut:
    maison: str
    armee: int

    def appliquer(self, monde):
        """L'assaut se donne après la marche et les rencontres du jour (`guerre.avancer`), s'il tient encore."""
        monde.assauts_ordonnes = [*monde.assauts_ordonnes, self.armee]


@dataclass(frozen=True)
class RenvoyerArmee:
    maison: str
    armee: int

    def appliquer(self, monde):
        """Les vivants rentrent dans leurs lieux, les vivres restants au grenier."""
        from sim import guerre
        guerre.renvoyer(monde, self.armee)


@dataclass(frozen=True)
class ProposerPaix:
    maison: str
    cible: str
    termes: object  # `sim.paix.Termes`, vus de `maison`

    def appliquer(self, monde):
        """La proposition entre au monde si elle tient encore (sim.paix), au tick suivant le dépôt."""
        from sim import paix
        paix.deposer(monde, self.maison, self.cible, self.termes)


@dataclass(frozen=True)
class AccepterPaix:
    maison: str
    proposition: int
    payeur: str | None  # qui versera la rançon, et combien, lus au dépôt ; None et 0 sans rançon
    kg: int | float

    def appliquer(self, monde):
        """Signe la paix si ses termes tiennent encore (sim.paix)."""
        from sim import paix
        paix.accepter(monde, self.maison, self.proposition)


@dataclass(frozen=True)
class RefuserPaix:
    maison: str
    proposition: int

    def appliquer(self, monde):
        from sim import paix
        paix.refuser(monde, self.maison, self.proposition)


@dataclass(frozen=True)
class EnvoyerUnCadeau:
    maison: str
    cible: str
    florins: int  # comptés au dépôt

    def appliquer(self, monde):
        """Les florins partent (sim.diplomatie), au tick suivant le dépôt."""
        from sim import diplomatie
        diplomatie.envoyer_un_cadeau(monde, self.maison, self.cible, self.florins)


@dataclass(frozen=True)
class ProposerAlliance:
    maison: str
    cible: str

    def appliquer(self, monde):
        from sim import diplomatie
        diplomatie.proposer_alliance(monde, self.maison, self.cible)


@dataclass(frozen=True)
class Garantir:
    maison: str
    cible: str

    def appliquer(self, monde):
        from sim import diplomatie
        diplomatie.garantir(monde, self.maison, self.cible)


@dataclass(frozen=True)
class RompreAlliance:
    """Une alliance, ou la garantie que la maison donne."""
    maison: str
    cible: str

    def appliquer(self, monde):
        from sim import diplomatie
        diplomatie.rompre(monde, self.maison, self.cible)


@dataclass(frozen=True)
class AppelerAuxArmes:
    maison: str
    cible: str
    guerre: int

    def appliquer(self, monde):
        from sim import diplomatie
        diplomatie.appeler(monde, self.maison, self.cible, self.guerre)


@dataclass(frozen=True)
class SeRetirer:
    maison: str
    guerre: int

    def appliquer(self, monde):
        from sim import diplomatie
        diplomatie.se_retirer(monde, self.maison, self.guerre)


@dataclass(frozen=True)
class RepondreAUneDemande:
    maison: str
    demande: int
    accepte: bool
    florins: int = 0  # ce que la réponse prendra au trésor de la maison : le prix d'une terre qu'elle achète

    def appliquer(self, monde):
        from sim import diplomatie
        diplomatie.repondre(monde, self.maison, self.demande, self.accepte)


_GESTES_D_UNE_ARMEE = (Marcher, Assieger, DonnerLAssaut, RenvoyerArmee)


def propositions_en_attente(monde):
    """Les couples (maison, cible) des propositions de paix déposées pour le tick."""
    return [(i.maison, i.cible) for i in monde.intentions_en_attente if isinstance(i, ProposerPaix)]


def reponses_en_attente(monde):
    """Les identifiants des propositions de paix auxquelles une réponse est déposée pour le tick."""
    return [i.proposition for i in monde.intentions_en_attente if isinstance(i, (AccepterPaix, RefuserPaix))]


def declarations_en_attente(monde):
    """Les couples (maison, cible) des déclarations déposées pour le tick."""
    return [(i.maison, i.cible) for i in monde.intentions_en_attente if isinstance(i, DeclarerGuerre)]


def levees_en_attente(monde):
    """Les `(cell_id, rang, hommes)` des levées déposées pour le tick."""
    return [entree for i in monde.intentions_en_attente if isinstance(i, LeverArmee) for entree in i.lieux]


def gestes_de_diplomatie(monde, maison, classe) -> list:
    """Les gestes de diplomatie de cette sorte que la maison a déposés pour le tick."""
    return [i for i in monde.intentions_en_attente if isinstance(i, classe) and i.maison == maison]


def points_des_gestes(monde, maison) -> dict:
    """réserve → les points que lui prendront les gestes déjà déposés par la maison, hors de ses jauges et de ses provinces :
    une alliance, une garantie, et chaque geste qui dit ce qu'il en coûte (`points`) : une loi, une réponse, une intrigue, un titre."""
    from sim import diplomatie
    couts = diplomatie.charger_regles().gestes
    lus = {diplomatie.SCEAU: couts["alliance_sceau"] * len(gestes_de_diplomatie(monde, maison, ProposerAlliance))
           + couts["garantie_sceau"] * len(gestes_de_diplomatie(monde, maison, Garantir))}
    for geste in gestes_de_diplomatie(monde, maison, (*_etat.QUI_COUTENT, *_intrigues.QUI_COUTENT, *_honneurs.QUI_COUTENT, *_cour.QUI_COUTENT,
                                                        _maisonnee.ChangerLaLoi,
                                                        _requetes.RepondreAUneRequete)):
        for reserve, points in geste.points().items():
            lus[reserve] = lus.get(reserve, 0) + points
    return lus


def points_libres(monde, maison) -> dict:
    """réserve → les points de la maison qu'aucun geste déjà déposé n'engage : une réserve ne paie jamais deux fois."""
    from sim import jauges
    regles = jauges.charger_regles()
    valeurs = jauges.etat(monde, maison, regles)
    couts = [regles.gestes[i.geste]["cout"] for i in gestes_de_diplomatie(monde, maison, DepenserJauge)]
    provinces = [i.cell_id for i in gestes_de_diplomatie(monde, maison, AmeliorerUneProvince)]
    couts += [{regles.amelioration["reserve"]: jauges._cout_des_ameliorations(monde, regles, provinces)}, points_des_gestes(monde, maison)]
    return {reserve: valeurs[reserve] - sum(cout.get(reserve, 0) for cout in couts) for reserve in regles.points}


def points_d_une_intention(monde, intention) -> dict:
    """réserve → les points que prendra cette intention, avant son dépôt : l'IA décide de tous ses gestes du jour avant d'en
    déposer un."""
    from sim import diplomatie, jauges
    regles, couts, sorte = jauges.charger_regles(), diplomatie.charger_regles().gestes, intention["type"]
    if sorte == TYPE_DEPENSER_JAUGE:
        return regles.gestes[intention["geste"]]["cout"]
    if sorte == TYPE_AMELIORER_UNE_PROVINCE:
        return {regles.amelioration["reserve"]: jauges.cout_du_niveau_suivant(monde, intention["cell"], regles)}
    if sorte == _maisonnee.CHANGER_LA_LOI:
        return _maisonnee.points_de_la_loi()
    if sorte in _intrigues.CHAMPS:
        return _intrigues.points_demandes(intention)
    if sorte in _honneurs.CHAMPS:
        return _honneurs.points_demandes(intention)
    if sorte in _cour.CHAMPS:
        return _cour.points_demandes(intention)
    if sorte == _etat.DONNER_UNE_LOI:
        return _etat.points_demandes(monde, intention)
    if sorte == _requetes.REPONDRE:
        requete = _requetes.requete_de(monde, intention["maison"])
        return _requetes.points_demandes(_requetes.charger_regles().requetes[requete.identifiant].choix[intention["choix"]])
    sceau = {TYPE_PROPOSER_ALLIANCE: couts["alliance_sceau"], TYPE_GARANTIR: couts["garantie_sceau"]}.get(sorte)
    return {} if sceau is None else {diplomatie.SCEAU: sceau}


def points_pris(monde, propositions) -> dict:
    """maison → {réserve: ce qu'y prendront les gestes que l'IA a déjà décidés ce jour-là}."""
    pris = {}
    for intention in (p["intention"] for p in propositions):
        for reserve, points in points_d_une_intention(monde, intention).items():
            siens = pris.setdefault(intention["maison"], {})
            siens[reserve] = siens.get(reserve, 0) + points
    return pris


def pieces_prises(monde, propositions, lecture=None) -> dict:
    """maison → les pièces qu'y prendront les gestes que l'IA a déjà décidés ce jour-là, chacun lu par le juge de son dépôt."""
    from sim import batiments
    prises = {}
    for intention in (p["intention"] for p in propositions):
        sorte, maison = intention["type"], intention["maison"]
        if sorte == TYPE_BATIR_DANS_UNE_PROVINCE:
            florins = batiments.cout_pieces(monde, batiments.charger_types()[intention["nature"]], intention["cell"])
        else:
            juger = next((juge for types, juge in ((TYPES_DE_DIPLOMATIE, verifier_diplomatie), (_economie.CHAMPS, _economie.verifier),
                                                   (_requetes.CHAMPS, _requetes.verifier), (_honneurs.CHAMPS, _honneurs.verifier))
                          if sorte in types), None)
            florins = 0 if juger is None else _pieces_d_un_geste(monde, juger(monde, intention, lecture)[1])
        if florins:
            prises[maison] = prises.get(maison, 0) + florins
    return prises


def sceau_libre(monde, maison) -> float:
    """Les points de Sceau de la maison qu'aucun geste déjà déposé n'engage."""
    from sim import diplomatie
    return points_libres(monde, maison)[diplomatie.SCEAU]


def verifier_diplomatie(monde, intention, lecture=None) -> tuple:
    """`(refus, geste)` d'une intention de diplomatie, ses champs déjà lus : le dépôt et l'écran la jugent à l'identique."""
    from sim import diplomatie, empire, foncier, vassalite
    lecture = diplomatie.Lecture(monde) if lecture is None else lecture
    type_intention, maison = intention["type"], intention["maison"]

    def deposes(classe) -> list:
        return gestes_de_diplomatie(monde, maison, classe)

    if type_intention == TYPE_REPONDRE_A_UNE_DEMANDE:
        accepte, florins = _booleen(intention, "accepte"), 0
        refus, demande = diplomatie.verifier_reponse(monde, maison, intention["demande"],
                                                     [i.demande for i in deposes(RepondreAUneDemande)])
        if refus is None and accepte and demande.sorte in diplomatie.MARCHES:
            refus, florins = foncier.verifier_reponse(lecture, demande, pieces_libres(monde, maison))
        elif refus is None and accepte and demande.sorte == vassalite.HOMMAGE:
            refus = vassalite.refus_de_l_hommage(lecture, demande.de, maison)
        elif refus is None and accepte and demande.sorte == empire.TITRE:
            refus = empire.refus_de_l_accorder(lecture, demande)
        return refus, RepondreAUneDemande(maison, intention["demande"], accepte, florins)
    if type_intention == TYPE_SE_RETIRER:
        refus = diplomatie.verifier_retrait(lecture, maison, intention["guerre"], [i.guerre for i in deposes(SeRetirer)])
        return refus, SeRetirer(maison, intention["guerre"])
    cible = intention["cible"]
    if type_intention == TYPE_ENVOYER_UN_CADEAU:
        libres = pieces_libres(monde, maison) if isinstance(maison, str) else 0
        refus, florins = diplomatie.verifier_cadeau(lecture, maison, cible, libres, [i.cible for i in deposes(EnvoyerUnCadeau)])
        return refus, EnvoyerUnCadeau(maison, cible, florins)
    if type_intention == TYPE_ROMPRE_ALLIANCE:
        refus = diplomatie.verifier_rupture(lecture, maison, cible, [i.cible for i in deposes(RompreAlliance)])
        return refus, RompreAlliance(maison, cible)
    if type_intention == TYPE_APPELER_AUX_ARMES:
        refus = diplomatie.verifier_appel(lecture, maison, cible, intention["guerre"],
                                          [(i.cible, i.guerre) for i in deposes(AppelerAuxArmes)])
        return refus, AppelerAuxArmes(maison, cible, intention["guerre"])
    classe, verifier = ((ProposerAlliance, diplomatie.verifier_alliance) if type_intention == TYPE_PROPOSER_ALLIANCE
                        else (Garantir, diplomatie.verifier_garantie))
    refus = verifier(lecture, maison, cible, sceau_libre(monde, maison) if isinstance(maison, str) else 0,
                     [i.cible for i in deposes(classe)])
    return refus, classe(maison, cible)


def _geste_de_diplomatie(monde, intention):
    """Les gestes de la diplomatie : refusés avec leur raison, sans rien écrire, ou mis en attente."""
    refus, geste = verifier_diplomatie(monde, intention)
    if refus is not None:
        raise IntentionRefusee(refus)
    monde.intentions_en_attente.append(geste)
    return geste


def grain_libre_de(monde, maison):
    """Le grain libre d'une maison qui a un grenier ; 0 pour une maison inconnue ou mal formée."""
    return grain_libre(monde, maison) if isinstance(maison, str) and maison in monde.greniers else 0.0


def ordre_du_jour(monde, identifiant):
    """Le geste déposé pour cette armée et pas encore appliqué, ou None : il n'y en a qu'un, le suivant le remplace."""
    return next((i for i in monde.intentions_en_attente
                 if isinstance(i, _GESTES_D_UNE_ARMEE) and i.armee == identifiant), None)


def document_de_l_ordre(monde, identifiant) -> dict | None:
    """L'ordre du jour d'une armée tel que l'écran le redit : son type, et où elle marchera ; None sans ordre."""
    geste = ordre_du_jour(monde, identifiant)
    if geste is None:
        return None
    if isinstance(geste, Marcher):
        return {"type": TYPE_MARCHER, "destination": [geste.cell_id, geste.rang]}
    types = {Assieger: TYPE_ASSIEGER, DonnerLAssaut: TYPE_DONNER_L_ASSAUT, RenvoyerArmee: TYPE_RENVOYER_ARMEE}
    return {"type": types[type(geste)], "destination": None}


def verifier_reponse_a_la_paix(monde, maison, identifiant, accepte) -> tuple:
    """`(refus, proposition)` d'une réponse à une paix proposée : le dépôt et l'écran la jugent à l'identique."""
    from sim import paix
    refus, proposition = paix.verifier_reponse(monde, maison, identifiant, reponses_en_attente(monde))
    if accepte and refus is None:
        # Le grain que le payeur a déjà engagé pour le tick ne paie pas la rançon.
        refus = paix.verifier_acceptation(monde, proposition, lambda m: grain_libre_de(monde, m))
    return refus, proposition


def _geste_de_paix(monde, intention):
    """Proposer, accepter, refuser une paix : refusés avec leur raison, sans rien écrire, ou mis en attente."""
    from sim import paix
    type_intention, maison = intention["type"], intention["maison"]
    if type_intention == TYPE_PROPOSER_PAIX:
        raison, _guerre, termes = paix.verifier_proposition(
            monde, maison, intention["cible"], intention["termes"], paix.au_depot(monde, maison),
            propositions_en_attente(monde))
        geste = None if raison is not None else ProposerPaix(maison, intention["cible"], termes)
    else:
        identifiant = intention["proposition"]
        accepte = type_intention == TYPE_ACCEPTER_PAIX
        raison, proposition = verifier_reponse_a_la_paix(monde, maison, identifiant, accepte)
        geste = (None if raison is not None else AccepterPaix(maison, identifiant, *paix.paiement(proposition)) if accepte
                 else RefuserPaix(maison, identifiant))
    if raison is not None:
        raise IntentionRefusee(raison)
    monde.intentions_en_attente.append(geste)
    return geste


def _geste_de_guerre(monde, intention):
    """Les gestes de la guerre et de la paix : refusés avec leur raison, sans rien écrire, ou mis en attente."""
    from sim import guerre
    type_intention, maison = intention["type"], intention["maison"]
    if type_intention in _TYPES_DE_PAIX:
        return _geste_de_paix(monde, intention)
    if type_intention == TYPE_DECLARER_GUERRE:
        raison = guerre.verifier_declaration(monde, maison, intention["cible"], declarations_en_attente(monde))
        geste = None if raison is not None else DeclarerGuerre(maison, intention["cible"])
    elif type_intention == TYPE_LEVER_ARMEE:
        lieux, raison = guerre.lire_lieux_de_levee(intention["lieux"])
        if raison is None:
            raison = guerre.verifier_levee(monde, maison, lieux, intention["vivres_kg"], guerre.charger_regles(),
                                           grain_libre_de(monde, maison), levees_en_attente(monde))
        geste = None if raison is not None else LeverArmee(maison, lieux, intention["vivres_kg"])
    else:
        identifiant = intention["armee"]
        if type_intention == TYPE_MARCHER:
            raison = guerre.verifier_marche(monde, maison, identifiant, intention["cell"], intention["rang"])
            geste = None if raison is not None else Marcher(maison, identifiant, intention["cell"], intention["rang"])
        elif type_intention == TYPE_ASSIEGER:
            raison = guerre.verifier_siege(monde, maison, identifiant, declarations_en_attente(monde))
            geste = None if raison is not None else Assieger(maison, identifiant)
        elif type_intention == TYPE_DONNER_L_ASSAUT:
            raison = guerre.verifier_assaut(monde, maison, identifiant)
            geste = None if raison is not None else DonnerLAssaut(maison, identifiant)
        else:
            raison = guerre.verifier_renvoi(monde, maison, identifiant)
            geste = None if raison is not None else RenvoyerArmee(maison, identifiant)
    if raison is not None:
        raise IntentionRefusee(raison)
    if isinstance(geste, _GESTES_D_UNE_ARMEE):
        # Un seul geste par armée et par jour, le dernier donné. Il passe en fin de file : un siège suit la
        # déclaration de guerre qui l'ouvre, même s'il remplace un ordre plus ancien qu'elle.
        precedent = ordre_du_jour(monde, identifiant)
        if precedent is not None:
            monde.intentions_en_attente.remove(precedent)
    monde.intentions_en_attente.append(geste)
    return geste


_TYPES_DE_PAIX = (TYPE_PROPOSER_PAIX, TYPE_ACCEPTER_PAIX, TYPE_REFUSER_PAIX)
_TYPES_DE_GUERRE = (TYPE_DECLARER_GUERRE, TYPE_LEVER_ARMEE, TYPE_MARCHER, TYPE_ASSIEGER, TYPE_DONNER_L_ASSAUT, TYPE_RENVOYER_ARMEE,
                    *_TYPES_DE_PAIX)
TYPES_DE_DIPLOMATIE = (TYPE_ENVOYER_UN_CADEAU, TYPE_PROPOSER_ALLIANCE, TYPE_GARANTIR, TYPE_ROMPRE_ALLIANCE, TYPE_APPELER_AUX_ARMES,
                       TYPE_SE_RETIRER, TYPE_REPONDRE_A_UNE_DEMANDE)


# Les gestes d'une bataille s'appliquent au dépôt et n'entrent pas dans la file du tick : la bataille retient le
# jour, et le tick qui les jouerait ne viendrait qu'après elle. Seule la maison du joueur commande les siennes.

def _bataille_du_joueur(monde, maison, identifiant):
    """`(engagement, camp)` de la bataille ouverte que la maison commande, ou le refus."""
    from sim import rencontres
    ouvert = rencontres.engagement(monde, identifiant)
    if ouvert is None:
        raise IntentionRefusee("cette bataille n'existe pas")
    if ouvert.bataille is None:
        raise IntentionRefusee("la bataille est finie")
    camp = next((n for n, c in enumerate(ouvert.camps) if c.maison == maison), None)
    if camp is None or maison != monde.maison_du_joueur:
        raise IntentionRefusee("cette bataille n'est pas la vôtre")
    return ouvert, camp


def _booleen(intention, champ):
    valeur = intention[champ]
    if not isinstance(valeur, bool):
        raise IntentionRefusee(f"{champ} : vrai ou faux attendu, reçu {valeur!r}")
    return valeur


def _ordres_aux_troupes(monde, ouvert, camp, ordres):
    """Tout ou rien : un ordre refusé et aucun ne passe."""
    from sim import bataille, rencontres
    if ouvert.etat != rencontres.EN_COURS:
        raise IntentionRefusee("livrez d'abord la bataille")
    if ouvert.camps[camp].commande != bataille.JOUEUR:
        raise IntentionRefusee("votre capitaine mène la bataille : reprenez-la pour donner des ordres")
    if not isinstance(ordres, list) or not ordres:
        raise IntentionRefusee("ordres : liste non vide attendue")
    for rang, ordre in enumerate(ordres, 1):
        refus, _ordre = bataille.verifier_ordre(ouvert.bataille, camp, ordre)
        if refus is not None:
            raise IntentionRefusee(f"ordre {rang} : {refus}")
    bataille.ordonner(ouvert.bataille, camp, ordres, bataille.JOUEUR)


def _geste_de_bataille(monde, intention):
    """Les gestes de la bataille : refusés avec leur raison, sans rien écrire, ou appliqués aussitôt."""
    from sim import rencontres
    type_intention, maison = intention["type"], intention["maison"]
    if type_intention == TYPE_COMMANDER_SES_BATAILLES:
        valeur = _booleen(intention, "valeur")
        if maison is None or maison != monde.maison_du_joueur:
            raise IntentionRefusee("maison interdite : seule la maison du joueur commande ses batailles")
        monde.commande_ses_batailles = valeur
        return intention
    ouvert, camp = _bataille_du_joueur(monde, maison, intention["bataille"])
    if type_intention == TYPE_LIVRER_BATAILLE:
        if ouvert.etat != rencontres.RENCONTRE:
            raise IntentionRefusee("la bataille est déjà engagée")
        rencontres.livrer(monde, ouvert)
    elif type_intention == TYPE_SE_DEROBER:
        if ouvert.etat != rencontres.RENCONTRE:
            raise IntentionRefusee("la bataille est engagée : on ne se dérobe plus")
        refus = rencontres.se_derober(monde, ouvert, camp)
        if refus is not None:
            raise IntentionRefusee(refus)
    elif type_intention == TYPE_ORDONNER_AUX_TROUPES:
        _ordres_aux_troupes(monde, ouvert, camp, intention["ordres"])
    else:
        rencontres.confier(monde, ouvert, camp, _booleen(intention, "confiee"))
    return intention


def _fixer_part(monde, intention):
    maison, part = intention["maison"], intention["part"]
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        raise IntentionRefusee(f"maison inconnue ou mal formée : {maison!r}")
    if (isinstance(part, bool) or not isinstance(part, (int, float))
            or (isinstance(part, float) and not math.isfinite(part))
            or not 0 <= part <= _constantes.PART_MAXIMALE):
        raise IntentionRefusee(f"part invalide : attendu un nombre fini entre 0 et {_constantes.PART_MAXIMALE}")
    geste = FixerPart(maison, part)
    for rang, precedent in enumerate(monde.intentions_en_attente):
        if isinstance(precedent, FixerPart) and precedent.maison == maison:
            monde.intentions_en_attente[rang] = geste
            return geste
    monde.intentions_en_attente.append(geste)
    return geste


def _regler_les_comptes(monde, intention):
    """L'impôt ou le train de la cour d'une maison ; redonné avant le tick, le réglage remplace celui qui attend."""
    from sim import monnaie
    maison = intention["maison"]
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        raise IntentionRefusee(f"maison inconnue ou mal formée : {maison!r}")
    if monnaie.monnaie_de(monde) is None:
        raise IntentionRefusee("ce monde n'a pas de monnaie")
    regles = monnaie.charger_regles()
    classe, champ, choix = ((FixerImpot, "niveau", regles.niveaux) if intention["type"] == TYPE_FIXER_IMPOT
                            else (TenirLaCour, "train", regles.trains))
    voulu = intention[champ]
    if not isinstance(voulu, str) or voulu not in choix:
        raise IntentionRefusee(f"{champ} invalide : {', '.join(choix)} attendu, reçu {voulu!r}")
    geste = classe(maison, voulu)
    for rang, precedent in enumerate(monde.intentions_en_attente):
        if isinstance(precedent, classe) and precedent.maison == maison:
            monde.intentions_en_attente[rang] = geste
            return geste
    monde.intentions_en_attente.append(geste)
    return geste


@dataclass(frozen=True)
class TraceRoute:
    cell_id: int
    points: tuple[tuple[float, float], ...]
    largeur_m: float
    foyers: int = 1
    porte_cell_id: int | None = None

    def appliquer(self, monde):
        """Ajoute la rue en chantier en reconstruisant et revalidant le plan."""
        plan = monde.plans[self.cell_id]
        identifiant = max((rue.identifiant for rue in plan.rues), default=-1) + 1
        rue = Rue(identifiant, self.points, self.largeur_m, en_chantier=True,
                  foyers=self.foyers,
                  travail_requis=_modificateurs.ajuster_journees(
                      monde, self.cell_id, travail_requis_de_route(self.points, self.largeur_m)),
                  porte_cell_id=self.porte_cell_id)
        monde.plans[self.cell_id] = Plan(
            rues=[*plan.rues, rue], parcelles=plan.parcelles, batiments=plan.batiments,
            enceinte=plan.enceinte,
        )


@dataclass(frozen=True)
class DecoupeParcelle:
    cell_id: int
    contour: tuple[tuple[float, float], ...]
    facade_m: float
    profondeur_m: float
    foyers: int = 1

    def appliquer(self, monde):
        """Ajoute une parcelle en chantier, en relisant son coût à l’application."""
        plan = monde.plans[self.cell_id]
        identifiant = max((p.identifiant for p in plan.parcelles), default=-1) + 1
        parcelle = Parcelle(identifiant, self.contour, en_chantier=True,
                            foyers=self.foyers,
                            travail_requis=_modificateurs.ajuster_journees(
                                monde, self.cell_id, travail_requis_de_parcelle(self.facade_m, self.profondeur_m)))
        monde.plans[self.cell_id] = Plan(
            rues=plan.rues, parcelles=[*plan.parcelles, parcelle], batiments=plan.batiments,
            enceinte=plan.enceinte,
        )


@dataclass(frozen=True)
class PoseBatiment:
    cell_id: int
    parcelle: int
    nature: str
    foyers: int = 1

    def appliquer(self, monde):
        """Relit l’emprise et le coût puis ajoute un bâtiment en chantier."""
        plan = monde.plans[self.cell_id]
        parcelle = next(p for p in plan.parcelles if p.identifiant == self.parcelle)
        emprise = tuple(tuple(point) for point in parcelle.contour)
        identifiant = max((b.identifiant for b in plan.batiments), default=-1) + 1
        batiment = Batiment(identifiant, self.parcelle, self.nature, emprise,
                            en_chantier=True, foyers=self.foyers,
                            travail_requis=_modificateurs.ajuster_journees(
                                monde, self.cell_id, travail_requis_de_batiment(emprise)))
        monde.plans[self.cell_id] = Plan(
            rues=plan.rues, parcelles=plan.parcelles, batiments=[*plan.batiments, batiment],
            enceinte=plan.enceinte,
        )


@dataclass(frozen=True)
class TracerEnceinte:
    cell_id: int
    points: tuple[tuple[float, float], ...]
    foyers: int = 1
    def appliquer(self, monde):
        plan = monde.plans[self.cell_id]
        monde.plans[self.cell_id] = Plan(rues=plan.rues, parcelles=plan.parcelles, batiments=plan.batiments,
            enceinte=Enceinte(self.points, True, self.foyers, _modificateurs.ajuster_journees(
                monde, self.cell_id, travail_requis_de_enceinte(self.points)), 0))


def _foyers(intention):
    foyers = intention.get("foyers", 1)
    if isinstance(foyers, bool) or not isinstance(foyers, int) or foyers < 1:
        raise IntentionRefusee(f"foyers invalide : attendu un entier ≥ 1, reçu {foyers!r}")
    return foyers


def _cellule(monde, intention):
    cell_id = intention["cell"]
    if isinstance(cell_id, bool) or not isinstance(cell_id, int) or cell_id not in monde.plans:
        raise IntentionRefusee(f"cell inconnu : {cell_id!r}")
    return cell_id


# L'identifiant d'une maison, sans appel Python par maison.
_IDENTIFIANT = attrgetter("id")


def maitre_du_bourg(monde, cell_id):
    """Relit le maître actuel, sans déduire un droit de la puissance."""
    cellule = monde.cells.get(cell_id)
    if cellule is None:
        raise IntentionRefusee(f"cellule absente : {cell_id}")
    bourg = next((lieu for lieu in cellule.lieux if lieu.rang == 0), None)
    if bourg is None:
        raise IntentionRefusee(f"bourg absent : {cell_id}")
    maitre = bourg.maitre
    if not isinstance(maitre, str) or maitre not in map(_IDENTIFIANT, monde.maisons):
        raise IntentionRefusee(f"maître absent ou inconnu : {maitre!r}")
    return maitre


def _verifier_terres(monde, intention):
    maison = intention["maison"]
    if not isinstance(maison, str) or not any(m.id == maison for m in monde.maisons):
        raise IntentionRefusee(f"maison inconnue ou mal formée : {maison!r}")
    maitre = maitre_du_bourg(monde, intention["cell"])
    if maison != maitre:
        raise IntentionRefusee(f"ce lieu n'est pas à toi : {maitre}")


def _decoupe_parcelle(monde, intention):
    cell_id = _cellule(monde, intention)
    identifiant = intention["rue"]
    rue = next((r for r in monde.plans[cell_id].rues if r.identifiant == identifiant), None)
    if isinstance(identifiant, bool) or not isinstance(identifiant, int) or rue is None:
        raise IntentionRefusee(f"rue absente du plan : {identifiant!r}")
    segment = intention["segment"]
    if (isinstance(segment, bool) or not isinstance(segment, int)
            or not 0 <= segment < len(rue.points) - 1):
        raise IntentionRefusee(f"segment hors de la rue : {segment!r}")
    for champ in ("debut_m", "facade_m", "profondeur_m"):
        valeur = intention[champ]
        if (isinstance(valeur, bool) or not isinstance(valeur, (int, float))
                or (isinstance(valeur, float) and not math.isfinite(valeur))
                or valeur < 0 or (champ != "debut_m" and valeur == 0)):
            raise IntentionRefusee(f"{champ} invalide : {valeur!r}")
    debut, facade, profondeur = (intention[c] for c in ("debut_m", "facade_m", "profondeur_m"))
    a, b = rue.points[segment], rue.points[segment + 1]
    longueur = math.dist(a, b)
    if debut + facade > longueur:
        raise IntentionRefusee(f"façade dépasse le segment : {debut} + {facade} > {longueur}")
    cote = intention["cote"]
    if cote not in ("gauche", "droite"):
        raise IntentionRefusee(f"cote invalide : {cote!r}")
    ux, uy = (b[0] - a[0]) / longueur, (b[1] - a[1]) / longueur
    nx, ny = (-uy, ux) if cote == "gauche" else (uy, -ux)
    d = rue.largeur_m * _constantes.DEMI_LARGEUR_PAR_LARGEUR
    c0 = (a[0] + ux * debut + nx * d, a[1] + uy * debut + ny * d)
    c1 = (a[0] + ux * (debut + facade) + nx * d, a[1] + uy * (debut + facade) + ny * d)
    contour = (c0, c1, (c1[0] + nx * profondeur, c1[1] + ny * profondeur),
               (c0[0] + nx * profondeur, c0[1] + ny * profondeur))
    try:
        Parcelle(0, contour)
    except PlanInvalide as exc:
        raise IntentionRefusee(f"parcelle invalide : {exc}") from exc
    return DecoupeParcelle(cell_id, contour, facade, profondeur, _foyers(intention))


def _pose_batiment(monde, intention):
    cell_id = _cellule(monde, intention)
    identifiant = intention["parcelle"]
    plan = monde.plans[cell_id]
    if (isinstance(identifiant, bool) or not isinstance(identifiant, int)
            or not any(p.identifiant == identifiant for p in plan.parcelles)):
        raise IntentionRefusee(f"parcelle absente du plan : {identifiant!r}")
    prise = parcelles_prises(monde, cell_id).get(identifiant)
    if prise is not None:
        raise IntentionRefusee(f"parcelle déjà {prise} : {identifiant}")
    nature = intention["nature"]
    if nature not in NATURES_BATIMENT:
        raise IntentionRefusee(f"nature inconnue : {nature!r}")
    return PoseBatiment(cell_id, identifiant, nature, _foyers(intention))


def _cotes(points): return tuple((points[i], points[(i + 1) % len(points)]) for i in range(len(points)))
def _produit(a, b, c): return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
def _sur(a, b, p): return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
def _touche(a, b, c, d):
    o1, o2, o3, o4 = _produit(a, b, c), _produit(a, b, d), _produit(c, d, a), _produit(c, d, b)
    return any(o == 0 and _sur(p, q, r) for o, p, q, r in ((o1, a, b, c), (o2, a, b, d), (o3, c, d, a), (o4, c, d, b))) or o1 * o2 < 0 and o3 * o4 < 0
def _se_croise(points):
    cotes, n = _cotes(points), len(points)
    return any(_touche(*cotes[i], *cotes[j]) for i in range(n) for j in range(i + 1, n) if min((i - j) % n, (j - i) % n) > 1)
def _dans(point, polygone, strict):
    if any(_produit(a, b, point) == 0 and _sur(a, b, point) for a, b in _cotes(polygone)):
        return not strict
    x, y, dedans = point[0], point[1], False
    for a, b in _cotes(polygone):
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            dedans = not dedans
    return dedans
def _emprises(points, largeur): return [_ville1400.emprise_de_rue((a, b), largeur) for a, b in _cotes(points) if a != b]
def _tracer_enceinte(monde, intention):
    foyers, cell_id, points = _foyers(intention), _cellule(monde, intention), intention["points"]
    try:
        _points(points, _constantes.POINTS_MIN_CONTOUR, "enceinte.contour")
    except PlanInvalide as exc:
        raise IntentionRefusee(str(exc)) from exc
    if _se_croise(points):
        raise IntentionRefusee("enceinte : contour qui se croise")
    try:
        base = _ville1400.base_de_cellule(monde, cell_id)
    except _ville1400.BaseAbsente as exc:
        raise IntentionRefusee(str(exc)) from exc
    place, cotes = base["place"], _cotes(points)
    if (any(_dans(p, place, False) or _dans(q, place, False) or any(_touche(p, q, a, b) for a, b in _cotes(place))
            for p, q in cotes) or not all(_dans(sommet, points, True) for sommet in place)):
        raise IntentionRefusee("enceinte : place de 1400 non entourée")
    rang = _ville1400.maison_touchee(base, _emprises(points, _constantes.ASSISE_ENCEINTE_M))
    if rang is not None:
        raise IntentionRefusee(f"cellule {cell_id} : maison de 1400 {rang} ({base['maisons'][rang]['foyers']} foyers) touchée")
    _verifier_terres(monde, intention)
    if monde.plans[cell_id].enceinte is not None:
        raise IntentionRefusee("enceinte déjà tracée")
    if any(isinstance(geste, TracerEnceinte) and geste.cell_id == cell_id for geste in monde.intentions_en_attente):
        raise IntentionRefusee("enceinte déjà promise")
    geste = TracerEnceinte(cell_id, tuple(tuple(point) for point in points), foyers)
    monde.intentions_en_attente.append(geste)
    return geste


def verifier_base(monde, cell_id, points=None, largeur_m=None, contour=None):
    """Garde commune du dépôt et de l'IA, sans écriture au monde."""
    if monde.populations_bourg_amorcage is None:
        return
    emprises = [contour] if contour is not None else [
        _ville1400.emprise_de_rue((a, b), largeur_m)
        for a, b in zip(points, points[1:]) if a != b]
    try:
        touchee = _ville1400.maison_de_1400_touchee(monde, cell_id, emprises)
    except _ville1400.BaseAbsente as exc:
        raise IntentionRefusee(str(exc)) from exc
    if touchee is not None:
        rang, foyers = touchee
        raise IntentionRefusee(f"cellule {cell_id} : maison de 1400 {rang} ({foyers} foyers) touchée")
    from sim.cite import lots_pris
    neuves = lots_pris(monde, cell_id, chantiers_deposes(monde))
    rang = _ville1400.maison_touchee({"maisons": [{"emprise": e} for e in neuves.values()]}, emprises) if neuves else None
    if rang is not None:
        raise IntentionRefusee(f"cellule {cell_id} : maison neuve du lot {list(neuves)[rang]} touchée")
    site = site_de(cell_id)
    if site is not None:
        refus = site.refus_du_terrain(contour or points, contour is not None)
        if refus is not None:
            raise IntentionRefusee(f"cellule {cell_id} : {refus}")


def depart_hors_du_bourg(monde, cell_id, angle, largeur_m):
    """D'où une route neuve quitte une ville dessinée dans cette direction, et sa direction ; None pour une ville abstraite."""
    site = site_de(cell_id)
    if site is None or monde.populations_bourg_amorcage is None:
        return None
    return site.sortie(_ville1400.base_de_cellule(monde, cell_id), angle, largeur_m)


def recevoir_intention(monde, intention):
    """Point d'entrée commun : seuls les types connus peuvent être déposés."""
    type_intention = intention.get("type") if isinstance(intention, dict) else None
    if type_intention == TYPE_CHOISIR_DEPART:
        return deposer_intention(monde, intention)
    if isinstance(intention, dict) and "type" not in intention and "rue" in intention:
        raise IntentionRefusee("champ manquant : type")
    if type_intention not in tuple(CHAMPS_OBLIGATOIRES):
        raise IntentionRefusee(f"type d'intention inconnu : {type_intention!r}")
    champs = CHAMPS_OBLIGATOIRES[type_intention]
    for champ in champs:
        if champ not in intention:
            raise IntentionRefusee(f"champ manquant : {champ}")
    for champ in intention:
        if (champ not in champs and not (type_intention in (
                TYPE_TRACER_ROUTE, TYPE_DECOUPER_PARCELLE, TYPE_POSER_BATIMENT,
                TYPE_TRACER_ENCEINTE) and champ == "foyers")
                and not (type_intention == TYPE_TRACER_ROUTE and champ == "porte_cell_id")
                and not (type_intention == TYPE_BATIR_DANS_UNE_PROVINCE and champ == "parcelle")):
            raise IntentionRefusee(f"champ inconnu : {champ}")
    if type_intention == TYPE_FIXER_PART:
        return _fixer_part(monde, intention)
    if type_intention in (TYPE_FIXER_IMPOT, TYPE_TENIR_LA_COUR):
        return _regler_les_comptes(monde, intention)
    for gestes in (_economie, _etat, _maisonnee, _cour, _requetes, _intrigues, _honneurs):
        if type_intention in gestes.CHAMPS:
            refus, geste = gestes.deposer(monde, intention)
            if refus is not None:
                raise IntentionRefusee(refus)
            return geste
    if type_intention == TYPE_OUVRIR_GRENIER:
        return _ouvrir_grenier(monde, intention)
    if type_intention == TYPE_DEPENSER_JAUGE:
        return _depenser_jauge(monde, intention)
    if type_intention == TYPE_REPONDRE_EVENEMENT:
        return _repondre_evenement(monde, intention)
    if type_intention == TYPE_BATIR_DANS_UNE_PROVINCE:
        return _batir_dans_une_province(monde, intention)
    if type_intention == TYPE_AMELIORER_UNE_PROVINCE:
        return _ameliorer_une_province(monde, intention)
    if type_intention == TYPE_ACCOMPLIR_MISSION:
        return _accomplir_mission(monde, intention)
    if type_intention == TYPE_FERMER_UNE_PROVINCE:
        return _fermer_une_province(monde, intention)
    if type_intention in _TYPES_DE_GUERRE:
        return _geste_de_guerre(monde, intention)
    if type_intention in TYPES_DE_DIPLOMATIE:
        return _geste_de_diplomatie(monde, intention)
    if type_intention in TYPES_DE_LA_CITE:
        return _ouvrir_un_chantier(monde, intention)
    if type_intention == TYPE_DONNER_UNE_CONSIGNE:
        return _donner_une_consigne(monde, intention)
    if type_intention in TYPES_DE_BATAILLE:
        return _geste_de_bataille(monde, intention)
    if type_intention == TYPE_POSER_BATIMENT:
        pose = _pose_batiment(monde, intention)
        contour = next(p.contour for p in monde.plans[pose.cell_id].parcelles if p.identifiant == pose.parcelle)
        verifier_base(monde, pose.cell_id, contour=contour)
        _verifier_terres(monde, intention)
        monde.intentions_en_attente.append(pose)
        return pose
    if type_intention == TYPE_DECOUPER_PARCELLE:
        decoupe = _decoupe_parcelle(monde, intention)
        verifier_base(monde, decoupe.cell_id, contour=decoupe.contour)
        _verifier_terres(monde, intention)
        monde.intentions_en_attente.append(decoupe)
        return decoupe
    if type_intention == TYPE_TRACER_ENCEINTE:
        return _tracer_enceinte(monde, intention)
    foyers = _foyers(intention)
    cell_id = _cellule(monde, intention)
    try:
        rue = Rue(0, intention["points"], intention["largeur_m"],
                  porte_cell_id=intention.get("porte_cell_id"))
    except PlanInvalide as exc:
        raise IntentionRefusee(f"route invalide : {exc}") from exc
    porte = rue.porte_cell_id
    if porte is not None and (cell_id not in monde.cells or porte not in monde.cells
            or porte == cell_id or not any(
                (edge["a"] == cell_id and edge["b"] == porte)
                or (edge["b"] == cell_id and edge["a"] == porte) for edge in monde.adjacency)):
        raise IntentionRefusee(f"porte_cell_id : voisine terrestre attendue, reçu {porte!r}")
    route = TraceRoute(cell_id, tuple(tuple(point) for point in rue.points), rue.largeur_m, foyers, porte)
    verifier_base(monde, cell_id, points=route.points, largeur_m=route.largeur_m)
    _verifier_terres(monde, intention)
    monde.intentions_en_attente.append(route)
    return route


def maison_choisie(monde):
    """Clé du registre du choix appliqué, sinon de celui en attente, sinon None."""
    if monde.maison_du_joueur is not None:
        return monde.maison_du_joueur
    for choix in monde.intentions_en_attente:
        if isinstance(choix, ChoixDepart):
            return identifiant_de_seigneurie(choix.identifiant)
        if isinstance(choix, ChoixDeMaison):
            return choix.maison
    return None


def _choisir_une_maison(monde, maison, seigneuries):
    """Le choix par la clé du registre : une seigneurie suit l'ancien chemin."""
    raison = raison_de_refus(monde, maison)
    if raison is not None:
        raise IntentionRefusee(raison)
    if any(m.id == maison and m.sorte == "seigneurie" for m in monde.maisons):
        return deposer_intention(
            monde, {"type": TYPE_CHOISIR_DEPART, "seigneurie": numero_de_seigneurie(maison)}, seigneuries)
    retenu = maison_choisie(monde)
    if retenu is not None:
        raise IntentionRefusee(f"départ déjà choisi : {retenu}")
    choix = ChoixDeMaison(maison)
    monde.intentions_en_attente.append(choix)
    return choix


def deposer_intention(monde, intention, seigneuries=None) -> ChoixDepart | ChoixDeMaison:
    """Valide la terre et l'unicité du choix sans modifier le monde visible."""
    if "maison" in intention:
        if "seigneurie" in intention:
            raise IntentionRefusee("choisir_depart : seigneurie ou maison, pas les deux")
        return _choisir_une_maison(monde, intention["maison"], seigneuries)
    identifiant = intention.get("seigneurie")
    if isinstance(identifiant, bool) or not isinstance(identifiant, int):
        raise IntentionRefusee(f"seigneurie inconnue : {identifiant!r}")
    if seigneuries is None:
        seigneuries = charger_seigneuries()
    terre = next((s for s in seigneuries if s.id == identifiant), None)
    if terre is None:
        raise IntentionRefusee(f"seigneurie inconnue : {identifiant!r}")
    try:
        cellule_du_siege(terre, monde.carte)
    except PuissanceInvalide as exc:
        raise IntentionRefusee(str(exc)) from exc
    if not any(m.id == identifiant_de_seigneurie(identifiant) and m.sorte == "seigneurie"
               for m in monde.maisons):
        raise IntentionRefusee(f"seigneurie inconnue : {identifiant!r}")
    retenu = maison_choisie(monde)
    if retenu is not None:
        raise IntentionRefusee(f"départ déjà choisi : {retenu}")
    choix = ChoixDepart(identifiant)
    monde.intentions_en_attente.append(choix)
    return choix
