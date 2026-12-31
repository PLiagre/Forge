"""Les pages de l'intrigue : celle que mène le pays, ses hommes et ses droits ; ce qu'il peut tenter contre un autre ; et la
fenêtre d'une intrigue découverte chez lui.

Une vue dérivée (`sim/pages.py`) : le prix, la durée et le risque sont ceux du devis (`sim.intrigue.devis`), chaque refus est
celui du dépôt, et rien n'est décidé ici. Ce qu'un pays cache ne s'écrit que si l'on a un homme à sa cour.
"""
import math

import sim.constants as _constantes
from sim import diplomatie as _diplomatie
from sim import famille as _famille
from sim import gestes_d_intrigue as _gestes
from sim import intrigue as _intrigue
from sim import monnaie as _monnaie
from sim import vassalite as _vassalite
from sim.diplomatie_servie import (I_ALLIANCE, I_DEFI, I_HOMMES, I_MENACE, I_NON, I_OPINION, I_RENOM, dire_annees, dire_hommes,
                                   dire_la_raison, la_page_de, nombre)
from sim.famille_pages import competences, place_dans_sa_maison, sa_page, visage
from sim.pages import (ATTENTION, BON, MAUVAIS, NORMAL, SOURD, TITRE, UNE_PAGE, UNE_TERRE, PageInconnue, bulle, case, compte, decision,
                       dire_date, dire_signe, geste, ligne, rangee, section, signe, vers)
from sim.phrases import a, accorde, de, le, sujet

INTRIGUE, INTRIGUER = "intrigue", "intriguer"
I_AGENT, I_MASQUE, I_FLORINS, I_SCEAU, I_GARDE = "Intrigue/homme", "Intrigue/demasque", "BarreDuPays/tresor", "BarreDuPays/sceau", "Cabinet/oeil"
_POUR_CENT, _MOIS_DE_L_ANNEE, _JOURS_DU_MOIS = 100, 12, _constantes.FENETRE_FLUX_TICKS * _constantes.TICK_DURATION_DAYS
# Au plus tant de noms par liste : une page tient dans le volet.
_PAYS_AU_PLUS, _TERRES_AU_PLUS, _VASSAUX_AU_PLUS, _AUTRES_AU_PLUS, _NOMS_AU_PLUS = 10, 4, 3, 2, 3
# Au-delà de cette chance d'être découvert, l'écran le dit en alerte ; au-delà de l'autre, en danger.
_RISQUE_A_VOIR, _RISQUE_FORT = 0.25, 0.5
_DROITE_D_UN_HOMME = "surpris dans l'année · par mois"


def la_page_d_intrigue(maison) -> dict:
    return vers(UNE_PAGE, INTRIGUER, maison)


def _mois(jours) -> str:
    return f"{math.ceil(jours / _JOURS_DU_MOIS)} mois"


def _risque(part) -> tuple:
    """`(texte, ton)` d'une chance d'être découvert."""
    return (f"{nombre(part * _POUR_CENT)} %",
            MAUVAIS if part >= _RISQUE_FORT else ATTENTION if part >= _RISQUE_A_VOIR else NORMAL)


def _personne(c, identifiant):
    famille = _famille.famille_de(c.monde)
    return None if famille is None else famille.personnes.get(identifiant)


def _objet(releve, sorte, cell_id, sujet_) -> str | None:
    """Ce que vise l'intrigue dans ce pays : une terre, un allié, un vassal, un homme du sang ; None pour un homme à placer."""
    if sorte == _intrigue.DROIT:
        return releve.lieu(cell_id)
    if sorte == _intrigue.PRETENDANT:
        personne = _personne(releve, sujet_)
        return None if personne is None else personne.nom
    return None if sujet_ is None else releve.nom(sujet_)


# --- Ce qu'on en apprend (`sim/alertes.py`) ---------------------------------------------------------------

def dire_la_fin(releve, fait) -> str:
    """Comment une intrigue du pays a fini, dite à celui qui la menait."""
    eux, sorte, issue = releve.nom(fait["cible"]), fait["sorte"], fait["issue"]
    if sorte == _intrigue.HOMME:
        cour = f"la cour {de(eux)}"
        return {_intrigue.REUSSIE: f"Votre homme est en place à {cour}", _intrigue.DECOUVERTE: f"Votre homme est surpris à {cour}",
                _intrigue.IMPAYE: f"Votre homme quitte {cour}, faute de gages"}.get(issue, f"Votre homme quitte {cour}")
    if issue != _intrigue.REUSSIE:
        return f"Votre intrigue contre {le(eux)} " + ("est découverte" if issue == _intrigue.DECOUVERTE else "n'a plus d'objet")
    vise = _objet(releve, sorte, fait.get("cell_id"), fait.get("sujet")) or ""
    return {_intrigue.DROIT: f"Vos juristes ont trouvé un droit sur {vise}", _intrigue.BROUILLE: f"{sujet(eux)} et {le(vise)} se brouillent",
            _intrigue.MECONTENT: f"{sujet(vise)} {accorde(vise, 'prend', 'prennent')} vos florins et {accorde(vise, 'tourne', 'tournent')} le dos {a(eux)}",
            _intrigue.PRETENDANT: f"{vise} réclame la place du prince {de(eux)}"}[sorte]


def dire_le_droit(releve, fait) -> str:
    """« Milan retrouve un droit sur Nice » : une revendication est publique, qui qu'elle vise."""
    qui, terre = releve.nom(fait["maison"]), releve.lieu(fait["cell_id"])
    return f"{sujet(qui)} {accorde(qui, 'retrouve', 'retrouvent')} un droit sur {terre}"


def dire_le_masque(releve, trouvee, a_vous) -> str:
    """Une intrigue découverte, dite à sa victime, puis à tous quand elle l'a dénoncée."""
    victime, coupable = releve.nom(trouvee.victime), releve.nom(trouvee.coupable)
    if a_vous:
        return f"Un agent {de(coupable)} est démasqué chez vous"
    return f"{sujet(victime)} {accorde(victime, 'dénonce', 'dénoncent')} une intrigue {de(coupable)}"


# --- L'intrigue en cours, les hommes et les droits ------------------------------------------------------

def _offert(c, nom, icone, intention, **plus) -> dict:
    return geste(nom, icone, intention, refus=_gestes.verifier(c.monde, intention, c.lecture)[0], **plus)


def _la_sienne(c) -> dict:
    affaire = _intrigue.affaire_de(c.monde, c.maison)
    if affaire is None:
        return section("Votre intrigue", vide="Vous n'en menez aucune.")
    sorte, eux = _intrigue.charger_regles().sortes[affaire.sorte], c.nom(affaire.cible)
    faits, tout = c.tick - affaire.debut, affaire.fin - affaire.debut
    reste = _intrigue.risque_en(affaire.risque, math.ceil((affaire.fin - c.tick) / _constantes.FENETRE_FLUX_TICKS))
    vise = _objet(c.releve, affaire.sorte, affaire.cell_id, affaire.sujet)
    lignes = [ligne("Contre", eux), *([] if vise is None else [ligne("Pour", vise)]), ligne("Commencée le", dire_date(affaire.debut)),
              ligne("Aboutit le", dire_date(affaire.fin)), compte("Florins par mois", -affaire.florins), ligne("Découverte d'ici là", *_risque(reste))]
    renoncer = _offert(c, "Renoncer à votre intrigue", I_NON, {"type": _gestes.CESSER_UNE_INTRIGUE, "maison": c.maison}, engage=True,
                       infobulle=bulle("Renoncer", phrase="Le Sceau et les florins déjà dépensés sont perdus."))
    return section("Votre intrigue", [
        rangee("affaire", sorte.nom if vise is None else vise, case(_mois((affaire.fin - c.tick) * _constantes.TICK_DURATION_DAYS), SOURD),
               signe(-affaire.florins), icone=sorte.icone,
               part=min(1, faits / tout), infobulle=bulle(sorte.nom, *lignes, phrase=sorte.dit), gestes=[renoncer]),
        c.pays("contre", affaire.cible, case("d'être découverte", SOURD), case(*_risque(reste)),
               infobulle=bulle(eux, ligne("Découverte chaque mois", *_risque(affaire.risque)), ligne("D'ici la fin", *_risque(reste))),
               mene=la_page_d_intrigue(affaire.cible))], droite="reste · florins par mois")


def _un_homme_en_place(c, eux, homme) -> dict:
    """L'homme que le pays a dans cette cour, ce qu'il coûte et ce qu'il risque ; un agent retourné ne coûte rien, et s'en va."""
    if homme.fin is not None:
        cases, lignes = [case("agent retourné", BON)], [ligne("Vous sert jusqu'au", dire_date(homme.fin))]
    else:
        dans_l_annee = _risque(_intrigue.risque_en(homme.risque, _MOIS_DE_L_ANNEE))
        cases, lignes = [case(*dans_l_annee), signe(-homme.florins)], [
            compte("Florins par mois", -homme.florins), ligne("Surpris dans l'année", *dans_l_annee)]
    rappeler = _offert(c, f"Homme rappelé {de(c.nom(eux))}", I_NON, {"type": _gestes.RAPPELER_UN_HOMME, "maison": c.maison, "cible": eux},
                       infobulle=bulle("Le rappeler"))
    return c.pays(f"homme:{eux}", eux, *cases, gestes=[rappeler], mene=la_page_d_intrigue(eux),
                  infobulle=bulle(f"Votre homme {a(c.nom(eux))}", ligne("En place depuis le", dire_date(homme.depuis)), *lignes))


def _ses_hommes(c) -> dict:
    siens = _intrigue.hommes_de(c.monde, c.maison)
    return section("Vos hommes", [_un_homme_en_place(c, eux, homme) for eux, homme in sorted(siens.items())], droite=_DROITE_D_UN_HOMME)


def _fin_du_droit(revendication) -> str:
    """Jusqu'à quand vaut une revendication : celles que l'histoire ou l'héritage ont données n'ont pas de terme."""
    if revendication.raison.source != _intrigue.SOURCE:
        return "sans terme"
    regles = _intrigue.charger_regles()
    annees = regles.decouverte["offense_annees"] if _intrigue.est_une_offense(revendication) else regles.sortes[_intrigue.DROIT].annees
    return f"jusqu'en {revendication.raison.depuis + annees}"


def _un_droit(c, rang, revendication, autre, ton) -> dict:
    raison = revendication.raison
    dit = "Intrigue" if _intrigue.est_une_offense(revendication) else dire_la_raison(c, raison) if raison.cell_id is None else c.releve.lieu(raison.cell_id)
    return c.pays(f"droit:{rang}", autre, case(dit, ton), case(_fin_du_droit(revendication), SOURD), mene=la_page_de(autre),
                  infobulle=bulle(dire_la_raison(c, raison), ligne("Contre", c.nom(revendication.cible)), ligne("Vaut", _fin_du_droit(revendication)),
                                  phrase=raison.texte))


def _les_droits(c) -> list:
    """Ce que le pays réclame, puis ceux à qui il a donné une raison de guerre en intriguant chez eux."""
    siens = [r for r in c.monde.revendications if r.maison == c.maison and r.cible in c.lecture.pays]
    offenses = [r for r in c.monde.revendications if r.cible == c.maison and _intrigue.est_une_offense(r)]
    return [section("Vos raisons de guerre", [_un_droit(c, rang, r, r.cible, BON) for rang, r in enumerate(siens)]),
            section("Qui vous a surpris", [_un_droit(c, f"contre:{rang}", r, r.maison, MAUVAIS) for rang, r in enumerate(offenses)])]


def _ou_intriguer(c) -> dict:
    """Ceux chez qui il a un homme, ceux qui pourraient l'attaquer, puis ses voisins, du moins aimable au plus aimable."""
    lecture, siens, menaces = c.lecture, _intrigue.hommes_de(c.monde, c.maison), set(c.lecture.menaces(c.maison))
    voulus = sorted((m for m in lecture.pays if m != c.maison and (m in siens or m in menaces or lecture.se_touchent(c.maison, m))
                     and _intrigue.refus_d_une_cible(lecture, c.maison, m) is None),
                    key=lambda m: (m not in siens, m not in menaces, lecture.opinion(m, c.maison), m))[:_PAYS_AU_PLUS]
    rangees = []
    for m in voulus:
        garde, opinion = _intrigue.qui_mene(c.monde, m)[1], lecture.opinion(m, c.maison)
        rangees.append(c.pays(f"ou:{m}", m, *([case(icone=I_AGENT)] if m in siens else []), signe(opinion), case(str(garde), TITRE, I_GARDE),
                              infobulle=bulle(c.nom(m), compte("Vous estime", opinion), ligne("Sa cour est gardée", f"{garde} sur 10")),
                              mene=la_page_d_intrigue(m)))
    return section("Où intriguer", rangees, droite="vous estime · garde")


def page_de_l_intrigue(c) -> dict:
    entete = {"titre": "Vos intrigues", "icone": I_AGENT}
    if _intrigue.intrigues_de(c.monde) is None:
        return entete | {"sections": [section(None, vide="Ce monde n'a pas d'intrigues.")]}
    return entete | {"sections": [_la_sienne(c), _ses_hommes(c), *_les_droits(c), _ou_intriguer(c)]}


# --- Contre un pays ----------------------------------------------------------------------------------------

def _qui_mene(c, eux) -> list:
    """Celui qui mènerait l'intrigue, et celui qui garde la cour visée : le meilleur en diplomatie de qui gouverne et du chancelier."""
    rangees = []
    for cle, maison, dit, autre in (("meneur", c.maison, "la mènerait", "Votre chancellerie"), ("garde", eux, "garde sa cour", "Sa chancellerie")):
        personne, talent = _intrigue.qui_mene(c.monde, maison)
        rangees.append(rangee(cle, autre if personne is None else personne.nom, case(dit, SOURD), case(str(talent), TITRE, I_SCEAU),
                              icone=I_AGENT if personne is None else visage(personne, c.tick), mene=None if personne is None else sa_page(personne),
                              infobulle=bulle(autre if personne is None else personne.nom, ligne("Diplomatie", f"{talent} sur 10"))))
    return rangees


class _Intrigue:
    """Une sorte d'intrigue contre ce pays, au devis du jour."""

    def __init__(self, c, sorte, eux):
        self.c, self.eux, self.regles = c, eux, _intrigue.charger_regles()
        self.sorte, self.devis = self.regles.sortes[sorte], _intrigue.devis(c.lecture, c.maison, sorte, eux)
        self.libre = _points_libres(c)

    @property
    def droite(self) -> str:
        return f"{_mois(self.devis.jours)} · {nombre(self.devis.florins)} par mois · {_risque(self.devis.risque)[0]}"

    def geste(self, nom, objet, *lignes) -> dict:
        """Ce qu'elle coûte et risque, ce qu'elle donne, et ce qu'il en coûterait d'être découvert, avant le clic."""
        c, lu, faute, souvenirs = self.c, self.devis, self.regles.decouverte, self.c.lecture.regles.souvenirs
        espion = self.sorte.identifiant == _intrigue.HOMME
        opinion = souvenirs[_diplomatie.AGENT_SURPRIS if espion else _diplomatie.INTRIGUE_DECOUVERTE].points
        dits = [ligne("Coûte", f"{nombre(lu.sceau)} points de Sceau", NORMAL if self.libre >= lu.sceau else MAUVAIS),
                compte("Florins par mois", -lu.florins), ligne("Dure", _mois(lu.jours)), *lignes, ligne("Découvert avant la fin", *_risque(lu.risque)),
                compte("Alors, son opinion de vous", opinion)]
        if not espion:
            dits += [compte("Votre Renom", faute["renom"]), ligne("Une raison de vous attaquer", dire_annees(faute["offense_annees"]), MAUVAIS)]
        intention = {"type": _gestes.MENER_UNE_INTRIGUE, "maison": c.maison, "sorte": self.sorte.identifiant, "cible": self.eux, "sujet": objet}
        return _offert(c, nom, self.sorte.icone, intention, engage=True, infobulle=bulle(nom, *dits, phrase=self.sorte.dit))


def _points_libres(c) -> float:
    from sim.intentions import points_libres
    return points_libres(c.monde, c.maison)["sceau"]


def _offrir(cle, nom, menee, *cases, **plus) -> dict:
    """La rangée d'un objet : un clic mène l'intrigue, et l'infobulle dit tout ce qu'elle coûte et donne."""
    return rangee(cle, nom, *cases, agir=menee, infobulle=menee["bulle"], ton=NORMAL if menee["refus"] is None else SOURD, **plus)


def _ce_qu_il_voit(c, eux) -> list:
    """Ce que l'homme en place écrit : la bourse du prince, ce qu'il mène en secret, qui il veut attaquer, ceux de ses vassaux qui grondent."""
    from sim.diplomatie_ia import retenues
    lecture, vues = c.lecture, _intrigue.charger_regles().sortes
    affaire, seuil = _intrigue.affaire_de(c.monde, eux), _vassalite.charger_regles().seuils["calme"]
    raisons = {m: lecture.raison_de_guerre(eux, m) for m in lecture.pays if m != eux and not lecture.lies(eux, m)}
    proies = [m for m, raison in raisons.items() if raison is not None and not retenues(lecture, eux, m, raison)][:_NOMS_AU_PLUS]
    vassaux = lecture.vassaux(eux)
    grondent = sum(lecture.humeur(v) < seuil for v in vassaux)
    rangees = [rangee("tresor", "Son trésor", case(_monnaie.dire_florins(_monnaie.tresor_de(c.monde, eux))), icone=I_FLORINS)]
    if affaire is None:
        rangees.append(rangee("secret", "Il n'intrigue contre personne", icone=I_AGENT, ton=SOURD))
    else:
        contre_vous = affaire.cible == c.maison
        rangees.append(rangee("secret", vues[affaire.sorte].nom, case("contre vous" if contre_vous else f"contre {le(c.nom(affaire.cible))}",
                                                                      MAUVAIS if contre_vous else NORMAL), icone=vues[affaire.sorte].icone))
    rangees.append(rangee("proies", "Prêt à attaquer", case(", ".join(map(c.nom, proies)) or "personne", MAUVAIS if c.maison in proies else NORMAL),
                          icone=I_MENACE))
    if vassaux:
        rangees.append(rangee("grondent", "Vassaux mécontents", case(f"{grondent} sur {len(vassaux)}", BON if grondent else SOURD), icone="Diplomatie/rupture"))
    return rangees


def _l_homme(c, eux) -> dict:
    homme = _intrigue.hommes_de(c.monde, c.maison).get(eux)
    if homme is not None:
        en_place = _un_homme_en_place(c, eux, homme)
        ici = rangee("homme", "Votre homme", *en_place["cases"], icone=I_AGENT, gestes=en_place["gestes"], infobulle=en_place["bulle"])
        return section("À sa cour", [ici, *_ce_qu_il_voit(c, eux)], droite=_DROITE_D_UN_HOMME if homme.fin is None else None)
    menee, regles = _Intrigue(c, _intrigue.HOMME, eux), _intrigue.charger_regles().regles
    gain = (1 - regles["homme_risque"]) * _POUR_CENT
    return section("À sa cour", [_offrir("homme", "Placer un homme", menee.geste(
        f"Un homme {a(c.nom(eux))}", None, ligne("Vous écrit", "son trésor, ses secrets", BON),
        ligne("Risque des intrigues suivantes", f"{dire_signe(-gain)} %", BON)), icone=I_AGENT)], droite=menee.droite)


def _un_droit_a_forger(c, eux) -> dict:
    terres = _intrigue.terres_a_reclamer(c.lecture, c.maison, eux)[:_TERRES_AU_PLUS]
    if not terres:
        return section("Un droit sur une terre")
    menee, annees = _Intrigue(c, _intrigue.DROIT, eux), _intrigue.charger_regles().sortes[_intrigue.DROIT].annees
    return section("Un droit sur une terre", [
        _offrir(f"terre:{cid}", c.releve.lieu(cid), menee.geste(f"Un droit sur {le(c.releve.lieu(cid))}", cid, ligne("Une raison de guerre", dire_annees(annees), BON)),
                case(f"{nombre(c.monde.cells[cid].population)} habitants", SOURD), icone=menee.sorte.icone, mene=None) for cid in terres], droite=menee.droite)


def _deux_allies(c, eux) -> dict:
    allies = _intrigue.allies_a_brouiller(c.lecture, c.maison, eux)[:_AUTRES_AU_PLUS]
    if not allies:
        return section("Le brouiller avec un allié")
    menee, souvenir, lecture = _Intrigue(c, _intrigue.BROUILLE, eux), c.lecture.regles.souvenirs[_diplomatie.BROUILLE], c.lecture
    rangees = []
    for m in allies:
        moindre = min(lecture.opinion(eux, m), lecture.opinion(m, eux))
        rompt = moindre + souvenir.points < lecture.regles.ia["opinion_pour_rompre"]
        rangees.append(_offrir(f"allie:{m}", c.nom(m), menee.geste(
            f"Brouille entre {le(c.nom(eux))} et {le(c.nom(m))}", m, compte("L'opinion de chacun", souvenir.points), ligne("S'efface en", dire_annees(souvenir.annees)),
            ligne("Leur alliance", "se romprait" if rompt else "tiendrait", BON if rompt else MAUVAIS)), signe(moindre, I_OPINION),
            case("romprait" if rompt else "tiendrait", BON if rompt else SOURD, I_ALLIANCE), icone=menee.sorte.icone))
    return section("Le brouiller avec un allié", rangees, droite=menee.droite)


def _un_vassal(c, eux) -> dict:
    vassaux = _intrigue.vassaux_a_soutenir(c.lecture, c.maison, eux)[:_VASSAUX_AU_PLUS]
    if not vassaux:
        return section("Soutenir un vassal")
    menee, souvenirs, seuils = _Intrigue(c, _intrigue.MECONTENT, eux), c.lecture.regles.souvenirs, _vassalite.charger_regles().seuils
    appui, rangees = souvenirs[_diplomatie.APPUI_ETRANGER], []
    for v in vassaux:
        humeur, chef = c.lecture.humeur(v), _famille.chef_de(c.monde, v)
        refuserait = humeur + appui.points <= seuils["refuse"]
        rangees.append(_offrir(f"vassal:{v}", c.nom(v) if chef is None else chef.nom, menee.geste(
            f"Appui {a(c.nom(v))}", v, ligne("Ses habitants", nombre(c.lecture.habitants(v))), compte("Son humeur envers son suzerain", appui.points), compte("Vous estime", souvenirs[_diplomatie.FAVEUR].points),
            ligne("Ses devoirs", "il les refuserait" if refuserait else "il les rendrait encore", BON if refuserait else MAUVAIS)),
            signe(humeur, I_OPINION), case("refuserait" if refuserait else "obéirait", BON if refuserait else SOURD), icone=menee.sorte.icone))
    return section("Soutenir un vassal", rangees, droite=menee.droite)


def _un_pretendant(c, eux) -> dict:
    prets = _intrigue.pretendants_a_soutenir(c.lecture, c.maison, eux)[:_AUTRES_AU_PLUS]
    if not prets:
        return section("Soutenir un prétendant")
    menee, chef = _Intrigue(c, _intrigue.PRETENDANT, eux), _famille.chef_de(c.monde, eux)
    return section("Soutenir un prétendant", [
        _offrir(f"pretendant:{p.id}", p.nom, menee.geste(f"Un prétendant : {p.nom}", p.id, ligne("Réclamera la place de", chef.nom, BON)),
                case(place_dans_sa_maison(c, p), SOURD), case(f"{_famille.age(p, c.tick)} ans"), icone=visage(p, c.tick))
        for p in map(lambda i: _personne(c, i), prets)], droite=menee.droite)


def page_contre_un_pays(c) -> dict:
    """Qui mènerait l'intrigue et contre qui, puis ce qu'on peut tenter, du plus simple au plus risqué."""
    lecture = c.lecture
    if not isinstance(c.sujet, str) or c.sujet not in lecture.par_id:
        raise PageInconnue(f"pays inconnu : reçu {c.sujet!r}")
    eux = lecture.tete(c.sujet)
    if eux == c.maison:
        raise PageInconnue("cette page est celle d'un autre pays que le sien")
    entete = {"titre": f"Intriguer contre {le(c.nom(eux))}", "icone": I_AGENT, "ecu": c.ecus.get(eux)}
    refus = _intrigue.refus_d_une_cible(lecture, c.maison, eux)
    if refus is not None:
        return entete | {"sections": [section(None, vide=f"{refus[:1].upper()}{refus[1:]}.")]}
    return entete | {"sections": [section(None, _qui_mene(c, eux), droite=None), _l_homme(c, eux), _un_droit_a_forger(c, eux), _deux_allies(c, eux),
                                  _un_vassal(c, eux), _un_pretendant(c, eux)]}


PAGES = {INTRIGUE: page_de_l_intrigue, INTRIGUER: page_contre_un_pays}


# --- Une intrigue découverte chez soi --------------------------------------------------------------------

def _ce_qu_il_faisait(c, trouvee) -> str:
    """« Un clerc de Milan falsifiait une charte sur Nice. »"""
    lui, vise = de(c.nom(trouvee.coupable)), _objet(c.releve, trouvee.sorte, trouvee.cell_id, trouvee.sujet)
    return {_intrigue.DROIT: f"Un clerc {lui} falsifiait une charte sur {vise}.",
            _intrigue.BROUILLE: f"Un agent {lui} vous brouillait avec {le(vise or '')}.",
            _intrigue.MECONTENT: f"Un agent {lui} portait des florins {a(vise or '')}.",
            _intrigue.PRETENDANT: f"Un agent {lui} promettait votre place à {vise}."}[trouvee.sorte]


def cle(trouvee) -> str:
    return f"intrigue:{trouvee.coupable}:{trouvee.tick}"


def _repondre(c, trouvee, reponse, nom, icone, *lignes, cases=(), phrase=None) -> tuple:
    intention = {"type": _gestes.REPONDRE_A_UNE_INTRIGUE, "maison": c.maison, "coupable": trouvee.coupable, "reponse": reponse}
    return _offert(c, nom, icone, intention, libelle=nom, infobulle=bulle(nom, *lignes, phrase=phrase)), list(cases)


def intrigue_a_trancher(c):
    """Ce qu'on a trouvé, qui l'a voulu, et les trois façons d'y répondre."""
    trouvee = _intrigue.decouverte_a_trancher(c.monde, c.maison)
    if trouvee is None or trouvee.coupable not in c.lecture.par_id:
        return
    lecture, regles, eux = c.lecture, _intrigue.charger_regles().decouverte, trouvee.coupable
    lui, denoncee = c.nom(eux), lecture.regles.souvenirs[_diplomatie.INTRIGUE_DENONCEE]
    florins = _intrigue.florins_d_une_reparation(c.monde, eux)
    rangees = [c.pays("coupable", eux, signe(lecture.opinion(eux, c.maison), I_OPINION), case(nombre(lecture.hommes(eux)), NORMAL, I_HOMMES), mene=la_page_de(eux)),
               rangee("nous", "Vos hommes et vos alliés", case(dire_hommes(lecture.hommes(c.maison) + sum(map(lecture.hommes, lecture.allies(c.maison))))), icone=I_HOMMES),
               rangee("raison", "Une raison de l'attaquer", case(dire_annees(regles["offense_annees"]), BON), icone=I_DEFI)]
    yield decision(cle(trouvee), "Un agent démasqué", _ce_qu_il_faisait(c, trouvee), max(0, _intrigue.jours_pour_repondre(c.monde, trouvee)), rangees, [
        _repondre(c, trouvee, _intrigue.DENONCER, "Le dénoncer", I_RENOM, compte(f"Renom {de(lui)}", regles["denoncee_renom"]),
                  compte("Ses voisins l'estiment", denoncee.points), ligne("Vous gardez", "votre raison de guerre", BON),
                  cases=[case(f"son Renom {dire_signe(regles['denoncee_renom'])}", BON, I_RENOM)]),
        _repondre(c, trouvee, _intrigue.REPARATION, "Exiger réparation", I_FLORINS, compte("Votre trésor", florins, " florins"),
                  ligne("Votre raison de guerre", "s'éteint", MAUVAIS), cases=[signe(florins, I_FLORINS)]),
        _repondre(c, trouvee, _intrigue.RETOURNER, "Retourner l'agent", I_AGENT, ligne("Coûte", f"{nombre(regles['retourne_sceau'])} points de Sceau"),
                  ligne("Un homme à sa cour", dire_annees(regles["retourne_annees"]), BON), ligne("Votre raison de guerre", "s'éteint", MAUVAIS),
                  cases=[signe(-regles["retourne_sceau"], I_SCEAU)], phrase=f"{sujet(lui)} croira ce que vous lui ferez écrire.")],
        icone=I_MASQUE, sinon="Le dénoncer")
