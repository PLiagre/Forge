"""Les pages de la diplomatie : les affaires d'un pays, les autres pays, et la fiche de chacun.

Une vue dérivée (`sim/pages.py`) : l'opinion raison par raison, ce qui retient un voisin d'attaquer et ce que pèse une
alliance se lisent là où l'IA les lit (`sim/diplomatie.py`, `sim/diplomatie_ia.py`), et chaque geste se refuse comme au
dépôt. Rien n'est décidé ici.
"""
from sim import diplomatie as _diplomatie
from sim import diplomatie_ia as _diplomatie_ia
from sim import empire as _empire
from sim import guerre as _guerre
from sim import intrigue as _intrigue
from sim import monnaie as _monnaie
from sim import paix as _paix
from sim import papes as _papes
from sim import vassalite as _vassalite
from sim.guerre import ecrire_nombre
from sim.intentions import (TYPE_APPELER_AUX_ARMES, TYPE_DECLARER_GUERRE, TYPE_ENVOYER_UN_CADEAU, TYPE_GARANTIR,
                            TYPE_PROPOSER_ALLIANCE, TYPE_ROMPRE_ALLIANCE, TYPE_SE_RETIRER, declarations_en_attente,
                            verifier_diplomatie)
from sim.pages import (ATTENTION, BON, LA_PAIX, MAUVAIS, MESURE, NORMAL, SOURD, TITRE, UNE_DECISION, UNE_PAGE, PageInconnue, bulle, case, compte, dire_date, dire_jours, dire_signe, geste, ligne, rangee, section,
                       signe, ton_du_signe, vers)
from sim.phrases import a, de, le
from sim.province_servie import ecrire_masse
from sim.raisons import (REGLE_EXCOMMUNIE, REGLE_HERITAGE, REGLE_OFFENSE, REGLE_PLACE_PERDUE, REGLE_PRETENDANT, REGLE_REVENDICATION, REGLE_TERRE_DISPUTEE,
                         camps, treve_entre)
from sim.terres_servies import lieux_du_marche, sections_des_terres, titre_du_marche

AFFAIRES, PAYS_DU_MONDE, PAYS = "affaires", "pays_du_monde", "pays"
# Les grands pays que la liste montre après les voisins, du plus fort au moins fort.
_GRANDS_PAYS = 30
# Une réponse reçue se lit encore tant de jours parmi les demandes envoyées.
_JOURS_D_UNE_REPONSE = 60
_NOMS_DES_RAISONS = {REGLE_REVENDICATION: "Revendication", REGLE_PRETENDANT: "Prétendant", REGLE_HERITAGE: "Héritage",
                     REGLE_PLACE_PERDUE: "Place perdue", REGLE_OFFENSE: "Intrigue découverte", REGLE_EXCOMMUNIE: "Prince excommunié",
                     REGLE_TERRE_DISPUTEE: "Terre disputée"}
REPONSES = {_diplomatie.EN_ATTENTE: ("réponse attendue", ATTENTION), _diplomatie.ACCEPTEE: ("acceptée", BON),
            _diplomatie.REFUSEE: ("refusée", MAUVAIS), _diplomatie.SANS_REPONSE: ("sans réponse", MAUVAIS)}

I_ALLIANCE, I_GARANTIE, I_RUPTURE = "Diplomatie/alliance", "Diplomatie/garantie", "Diplomatie/rupture"
I_CADEAU, I_APPEL, I_OPINION, I_MENACE = "Diplomatie/cadeau", "Diplomatie/appel", "Diplomatie/opinion", "Diplomatie/menace"
I_HOMMES, I_RENOM, I_SUZERAIN = "BarreDuPays/hommes", "BarreDuPays/renom", "Cabinet/couronne"
I_GUERRE, I_TREVE, I_DEFI = "ModesDeCarte/guerres", "AlertesEtOrdres/paix", "AlertesEtOrdres/defi"
I_OUI, I_NON, I_MARCHE = "AlertesEtOrdres/coche", "Cabinet/croix", "AlertesEtOrdres/marche"


# --- Les mots ----------------------------------------------------------------------------

def nombre(valeur) -> str:
    return ecrire_nombre(valeur, 0)


def dire_hommes(hommes) -> str:
    return f"{nombre(hommes)} homme{'s' if hommes > 1 else ''}"


def dire_annees(annees) -> str:
    return f"{nombre(annees)} an{'s' if annees > 1 else ''}"


def dire_la_marche(jours) -> str:
    return "aucune route" if jours is None else dire_jours(jours) if jours >= 1 else "à vos portes"


def dire_la_raison(c, raison) -> str:
    """« Terre disputée, Genève »."""
    nom = _NOMS_DES_RAISONS[raison.regle]
    return nom if raison.cell_id is None else f"{nom}, {c.releve.lieu(raison.cell_id)}"


def pesee(avis) -> list:
    """Ce qui pèse dans une réponse, raison par raison, puis le total."""
    return [*(compte(r["nom"], r["points"]) for r in avis["raisons"]),
            ligne("Total", dire_signe(avis["total"]), BON if avis["accepte"] else MAUVAIS)]


RIEN = "rien"


def ce_qui_se_cede(c, part, cedant) -> str:
    """Ce qu'un côté cède dans une paix : ses terres, son grain, son hommage ; « rien » quand il ne cède rien."""
    dits = [c.releve.lieu(cid) for cid in part.terres]
    if part.grain_kg > 0:
        dits.append(f"{ecrire_masse(part.grain_kg)} de grain")
    if part.hommage:
        dits.append("votre hommage" if cedant == c.maison else "son hommage")
    return ", ".join(dits) or RIEN


def la_page_de(maison) -> dict:
    return vers(UNE_PAGE, PAYS, maison)


def forces(c, maison, ton=SOURD) -> dict:
    return case(nombre(c.lecture.hommes(maison)), ton)


# --- Les affaires --------------------------------------------------------------------------

def jours_pour_repondre(c, demande) -> int:
    return max(0, _diplomatie.jours_pour_repondre(demande.sorte, c.lecture.regles) - c.depuis(demande.tick))


def guerre_de(c, demande):
    """La guerre d'un appel aux armes, ou None si elle est finie."""
    return next((g for g in c.monde.guerres if g.identifiant == demande.guerre), None)


# Ce que demande une demande qui n'est pas un marché.
_TITRES = {_diplomatie.ALLIANCE: ("Alliance proposée", I_ALLIANCE, ATTENTION), _diplomatie.APPEL: ("Appel aux armes", I_APPEL, MAUVAIS),
           _vassalite.HOMMAGE: ("Hommage offert", I_SUZERAIN, ATTENTION), _empire.TITRE: ("Titre demandé", I_SUZERAIN, ATTENTION)}
# Ce que le pays a demandé, dit de son côté.
_DEMANDES = {_diplomatie.ALLIANCE: "Alliance", _diplomatie.APPEL: "Appel aux armes", _vassalite.HOMMAGE: "Hommage", _empire.TITRE: "Titre"}


def _a_repondre(c) -> dict:
    rangees = []
    for demande in c.monde.demandes:
        if demande.a != c.maison or demande.etat != _diplomatie.EN_ATTENTE:
            continue
        reste, lignes = dire_jours(jours_pour_repondre(c, demande)), []
        if demande.sorte in _diplomatie.MARCHES:
            (titre, icone), ton = titre_du_marche(demande), ATTENTION
            lignes = [ligne(lieux_du_marche(c, demande), _monnaie.dire_florins(demande.terre["florins"]))]
        else:
            titre, icone, ton = _TITRES[demande.sorte]
        rangees.append(c.pays(f"demande:{demande.identifiant}", demande.de, case(titre.lower(), ton, icone), case(reste, SOURD),
                              infobulle=bulle(titre, *lignes, ligne("Pour répondre", reste)),
                              mene=vers(UNE_DECISION, f"demande:{demande.identifiant}")))
    for offre in c.monde.propositions:
        if offre.a == c.maison and offre.etat == _paix.EN_ATTENTE:
            rangees.append(c.pays(f"offre:{offre.identifiant}", offre.de, case("paix proposée", ATTENTION, I_TREVE),
                                  mene=vers(UNE_DECISION, f"offre:{offre.identifiant}")))
    return section("À répondre", rangees)


def les_deux_camps(guerre, maison) -> tuple:
    """`(le camp où est la maison, celui d'en face)`."""
    ici, en_face = camps(guerre)
    return (ici, en_face) if maison in ici else (en_face, ici)


def mon_camp(c, guerre) -> tuple | None:
    """`(tête de mon camp, tête d'en face)` d'une guerre où combat le pays, par lui-même ou derrière un suzerain."""
    siens = set(c.lecture.chaine(c.maison))
    tete = next((next(iter(cote)) for cote in camps(guerre) if not siens.isdisjoint(cote)), None)
    return None if tete is None else tuple(next(iter(cote)) for cote in les_deux_camps(guerre, tete))


def _quitter(c, guerre, tete) -> dict:
    intention, couts = {"type": TYPE_SE_RETIRER, "maison": c.maison, "guerre": guerre.identifiant}, c.lecture.regles.gestes
    return geste("Quitter la guerre", I_RUPTURE, intention, engage=True, refus=verifier_diplomatie(c.monde, intention, c.lecture)[0],
                 infobulle=bulle("Quitter la guerre", compte("Renom", couts["retrait_renom"]),
                                 ligne(f"Votre alliance avec {le(c.nom(tete))}", "finit", MAUVAIS),
                                 ligne("Trêve avec l'ennemi", dire_annees(couts["retrait_treve_annees"]))))


def _guerres(c) -> dict:
    rangees, avancees = [], _paix.avancees_des_guerres(c.monde)
    for guerre in c.monde.guerres:
        tetes = mon_camp(c, guerre)
        if tetes is None:
            continue
        tete, adverse = tetes
        ici, en_face = les_deux_camps(guerre, tete)
        nous, eux = (sum(map(c.lecture.hommes, cote)) for cote in (ici, en_face))
        ton = BON if nous >= eux else MAUVAIS
        gestes = []
        if tete == c.maison:
            gestes.append(geste("Proposer la paix", I_TREVE, mene=vers(LA_PAIX, adverse)))
        elif c.maison in ici:
            gestes.append(_quitter(c, guerre, tete))
        depuis = avancees[guerre.identifiant]
        infobulle = bulle(
            f"Guerre contre {le(c.nom(adverse))}",
            ligne("Déclarée", dire_date(guerre.debut) if guerre.debut > 0 else f"avant {dire_date(0)}"),
            ligne("Votre camp", dire_hommes(nous), ton), *(ligne(c.nom(m), nombre(c.lecture.hommes(m)), SOURD) for m in ici if ici[1:]),
            ligne("En face", dire_hommes(eux)), *(ligne(c.nom(m), nombre(c.lecture.hommes(m)), SOURD) for m in en_face if en_face[1:]),
            ligne("S'éteint si rien n'avance", dire_date(depuis["s_epuise_le"])),
            phrase=None if guerre.raison is None else guerre.raison.texte)
        rangees.append(c.pays(f"guerre:{guerre.identifiant}", adverse, case(f"{nombre(nous)} contre {nombre(eux)}", ton),
                              infobulle=infobulle, mene=la_page_de(adverse), gestes=gestes))
    return section("Guerres", rangees, droite="hommes")


def appeler(c, guerre, allie) -> dict:
    """La rangée d'un allié qu'on peut appeler à une guerre qu'on mène : s'il viendrait, et le geste qui l'appelle."""
    intention = {"type": TYPE_APPELER_AUX_ARMES, "maison": c.maison, "cible": allie, "guerre": guerre.identifiant}
    refus = verifier_diplomatie(c.monde, intention, c.lecture)[0]
    appel = next((d for d in c.monde.demandes if (d.de, d.a, d.guerre) == (c.maison, allie, guerre.identifiant)), None)
    avis = _diplomatie.peser_un_appel(c.lecture, allie, c.maison, guerre)
    if appel is not None:
        dit = case(*REPONSES[appel.etat])
    elif refus is not None:
        dit = case("ne peut pas venir", SOURD)
    else:
        dit = case("viendrait", BON) if avis["accepte"] else case("ne viendrait pas", MAUVAIS)
    gestes = [] if appel is not None else [geste("Appeler aux armes", I_APPEL, intention, refus=refus,
                                                 infobulle=bulle("Appeler aux armes", *pesee(avis)))]
    return c.pays(f"appel:{guerre.identifiant}:{allie}", allie, dit, forces(c, allie), infobulle=bulle(c.nom(allie), *pesee(avis)),
                  mene=la_page_de(allie), gestes=gestes)


def alliances_a_appeler(c, guerre) -> list:
    """Ceux qui ont promis quelque chose à la maison, qui mène cette guerre, et qui n'y combattent pas encore."""
    promis = c.lecture.allies(c.maison) if c.maison == guerre.agresseur else c.lecture.protecteurs(c.maison)
    return [m for m in sorted(promis) if not any(m in cote for cote in camps(guerre))]


def _appels(c) -> dict:
    return section("Vos alliés et vos guerres", [
        appeler(c, guerre, allie) for guerre in c.monde.guerres if c.maison in (guerre.agresseur, guerre.defenseur)
        for allie in alliances_a_appeler(c, guerre)], droite="hommes")


def _ligne_d_une_retenue(c, retenue) -> dict:
    return ligne(retenue["nom"], ", ".join(map(c.nom, retenue["maisons"])) or None, BON)


def _convoitises(c) -> dict:
    rangees = []
    for pays, raison, retenues in _diplomatie_ia.convoitises(c.lecture, c.maison):
        retenue = next(iter(retenues), None)
        infobulle = bulle(c.nom(pays), ligne(dire_la_raison(c, raison), None, ATTENTION),
                          ligne("Ses hommes", nombre(c.lecture.hommes(pays))), compte("Vous estime", c.lecture.opinion(pays, c.maison)),
                          *(_ligne_d_une_retenue(c, r) for r in retenues))
        rangees.append(c.pays(f"convoite:{pays}", pays,
                              case("rien ne le retient", MAUVAIS, I_MENACE) if retenue is None else case(retenue["nom"].lower(), SOURD),
                              forces(c, pays, NORMAL), infobulle=infobulle, mene=la_page_de(pays)))
    return section("Qui vous convoite", rangees, droite="ce qui le retient · hommes")


def _promesses(c) -> dict:
    """Ceux qui viendraient, et ceux qu'on a promis d'aider."""
    lecture, rangees = c.lecture, []
    suzerain = {next(iter(lecture.chaine(c.maison)[1:]), None)} - {None}
    for icone, dit, qui in ((I_ALLIANCE, "allié", lecture.allies(c.maison)), (I_GARANTIE, "vous protège", lecture.garants(c.maison)),
                            (I_SUZERAIN, "votre suzerain", suzerain), (I_GARANTIE, "vous le protégez", lecture.proteges(c.maison))):
        for m in sorted(qui):
            rangees.append(c.pays(f"promesse:{m}", m, case(dit, BON, icone), forces(c, m, NORMAL),
                                  infobulle=bulle(c.nom(m), compte("Vous estime", lecture.opinion(m, c.maison)),
                                                  ligne("Ses hommes", nombre(lecture.hommes(m))),
                                                  ligne("Marche jusqu'à vous", dire_la_marche(lecture.jours(m, c.maison)))),
                                  mene=la_page_de(m)))
    return section("Alliances et garanties", rangees, droite="hommes", vide="Aucun pays ne viendrait vous défendre.")


def _treves(c) -> dict:
    rangees = []
    for treve in c.monde.treves:
        if c.tick < treve.fin and c.maison in (treve.a, treve.b):
            autre = treve.b if treve.a == c.maison else treve.a
            rangees.append(c.pays(f"treve:{treve.identifiant}", autre, case(dire_date(treve.fin), NORMAL, I_TREVE),
                                  infobulle=bulle("Trêve", phrase=treve.raison.texte), mene=la_page_de(autre)))
    return section("Trêves", rangees, droite="jusqu'au")


def _demandes_envoyees(c) -> dict:
    rangees = []
    for demande in reversed(c.monde.demandes):
        repondue = demande.reponse
        if demande.de != c.maison or repondue is not None and c.depuis(repondue["tick"]) > _JOURS_D_UNE_REPONSE:
            continue
        lignes = ([] if repondue is None or repondue["raisons"] is None
                  else pesee(repondue | {"accepte": demande.etat == _diplomatie.ACCEPTEE}))
        if demande.sorte in _diplomatie.MARCHES:
            titre, _icone = titre_du_marche(demande, envoyee=True)
            lignes = [ligne(lieux_du_marche(c, demande), _monnaie.dire_florins(demande.terre["florins"]))]
        else:
            titre = _DEMANDES[demande.sorte]
        rangees.append(c.pays(f"envoyee:{demande.identifiant}", demande.a, case(titre.lower(), SOURD), case(*REPONSES[demande.etat]),
                              infobulle=bulle(titre, ligne("Envoyé", dire_date(demande.tick)), *lignes), mene=la_page_de(demande.a)))
    for offre in c.monde.propositions:
        if offre.de == c.maison and offre.etat == _paix.EN_ATTENTE:
            rangees.append(c.pays(f"offre:{offre.identifiant}", offre.a, case("paix", SOURD), case(*REPONSES[_diplomatie.EN_ATTENTE]),
                                  infobulle=bulle("Paix proposée", ligne("Envoyée", dire_date(offre.tick)),
                                                  ligne("Vous recevez", ce_qui_se_cede(c, offre.termes.recoit, offre.a), BON),
                                                  ligne("Vous cédez", ce_qui_se_cede(c, offre.termes.donne, c.maison), MAUVAIS),
                                                  ligne("Trêve", dire_annees(offre.termes.treve_annees))), mene=la_page_de(offre.a)))
    return section("Vos demandes", rangees)


def page_des_affaires(c) -> dict:
    return {"titre": "Vos affaires", "icone": "Cabinet/diplomatie",
            "sections": [_a_repondre(c), _guerres(c), _appels(c), _convoitises(c), _promesses(c), _treves(c), _demandes_envoyees(c)]}


# --- Les pays ---------------------------------------------------------------------------------

def _signes(c, pays) -> list:
    """Ce qui lie un pays à la maison, une icône par lien."""
    lecture = c.lecture
    return [case(icone=icone) for icone, vrai in (
        (I_GUERRE, pays in lecture.ennemis(c.maison)), (I_ALLIANCE, pays in lecture.allies(c.maison)),
        (I_GARANTIE, pays in lecture.garants(c.maison) | lecture.proteges(c.maison)), (I_SUZERAIN, lecture.lies(pays, c.maison)),
        (I_TREVE, treve_entre(c.monde, c.maison, pays, lecture.par_id) is not None)) if vrai]


def _rangee_d_un_pays(c, pays) -> dict:
    lecture = c.lecture
    opinion = lecture.opinion(pays, c.maison)
    return c.pays(pays, pays, *_signes(c, pays), signe(opinion), forces(c, pays),
                  infobulle=bulle(c.nom(pays), *(compte(r["nom"], r["points"]) for r in lecture.raisons(pays, c.maison)),
                                  compte("Vous estime", opinion)),
                  mene=la_page_de(pays))


def page_des_pays(c) -> dict:
    """Les voisins d'abord, puis les plus forts des autres ; pour chacun, ce qu'il pense de la maison et ses hommes."""
    lecture = c.lecture
    autres = sorted((m for m in lecture.pays if m != c.maison), key=lambda m: (-lecture.hommes(m), m))
    voisins = {m for m in autres if lecture.se_touchent(c.maison, m)}
    return {"titre": "Les pays", "icone": "Cabinet/ecu", "sections": [
        section("Vos voisins", [_rangee_d_un_pays(c, m) for m in autres if m in voisins], droite="vous estime · hommes"),
        section("Les grands pays", [_rangee_d_un_pays(c, m) for m in [m for m in autres if m not in voisins][:_GRANDS_PAYS]],
                droite="vous estime · hommes")]}


# --- Un pays ------------------------------------------------------------------------------------

def _cadeau(c, eux) -> dict:
    intention = {"type": TYPE_ENVOYER_UN_CADEAU, "maison": c.maison, "cible": eux}
    refus, depose = verifier_diplomatie(c.monde, intention, c.lecture)
    souvenir = c.lecture.regles.souvenirs[_diplomatie.CADEAU]
    prix = _monnaie.dire_florins(_diplomatie.prix_du_cadeau(c.lecture, eux) if depose is None else depose.florins)
    return geste(f"Cadeau {a(c.nom(eux))}", I_CADEAU, intention, libelle=prix, refus=refus,
                 infobulle=bulle("Envoyer un cadeau", compte("Son opinion de vous", souvenir.points),
                                 ligne("S'efface en", dire_annees(souvenir.annees)), ligne("Coûte", prix)))


def _alliance(c, eux) -> dict:
    """Ce que la proposition pèserait se lit avant de l'envoyer : une alliance dont le pays ne veut pas ne se propose pas."""
    intention = {"type": TYPE_PROPOSER_ALLIANCE, "maison": c.maison, "cible": eux}
    refus = verifier_diplomatie(c.monde, intention, c.lecture)[0]
    avis = _diplomatie.peser_une_alliance(c.lecture, c.maison, eux)
    return geste(f"Alliance avec {le(c.nom(eux))}", I_ALLIANCE, intention, libelle="Alliance",
                 refus="ce pays refuserait aujourd'hui" if refus is None and not avis["accepte"] else refus,
                 infobulle=bulle("Proposer une alliance", *pesee(avis),
                                 ligne("Coûte", f"{nombre(c.lecture.regles.gestes['alliance_sceau'])} de Sceau")))


def _garantie(c, eux) -> dict:
    intention = {"type": TYPE_GARANTIR, "maison": c.maison, "cible": eux}
    return geste(f"Protection {de(c.nom(eux))}", I_GARANTIE, intention, libelle="Protéger",
                 refus=verifier_diplomatie(c.monde, intention, c.lecture)[0],
                 infobulle=bulle("Protéger ce pays", compte("Son opinion de vous", c.lecture.regles.raisons["protection"].points),
                                 ligne("S'il est attaqué", "il vous appelle"),
                                 ligne("Coûte", f"{nombre(c.lecture.regles.gestes['garantie_sceau'])} de Sceau")))


def _rupture(c, eux) -> dict:
    intention, couts = {"type": TYPE_ROMPRE_ALLIANCE, "maison": c.maison, "cible": eux}, c.lecture.regles.gestes
    nom, dit = (("Alliance rompue", "Rompre l'alliance") if eux in c.lecture.allies(c.maison)
                else ("Protection retirée", "Retirer la protection"))
    return geste(nom, I_RUPTURE, intention, libelle=dit, engage=True, refus=verifier_diplomatie(c.monde, intention, c.lecture)[0],
                 infobulle=bulle(dit, compte("Renom", couts["rupture_renom"]),
                                 compte("Son opinion de vous", c.lecture.regles.souvenirs[_diplomatie.ALLIANCE_ROMPUE].points),
                                 ligne("Trêve", dire_annees(couts["rupture_treve_annees"]))))


def _guerre_a_declarer(c, eux) -> dict:
    """Les hommes de chaque camp, avec ceux qui viendraient si la guerre commençait aujourd'hui."""
    lecture = c.lecture
    refus, raison = _guerre.lire_declaration(c.monde, c.maison, eux, declarations_en_attente(c.monde), lecture.par_id)
    avec, contre = ([m for m, avis in lire(lecture, c.maison, eux) if avis["accepte"]]
                    for lire in (_diplomatie.compagnons_d_attaque, _diplomatie.defenseurs))
    lignes = [ligne("Vos hommes", nombre(lecture.hommes(c.maison)), TITRE),
              *(ligne(f"Avec vous, {le(c.nom(m))}", nombre(lecture.hommes(m)), BON) for m in avec),
              ligne("Ses hommes", nombre(lecture.hommes(eux)), TITRE),
              *(ligne(f"Avec lui, {le(c.nom(m))}", nombre(lecture.hommes(m)), MAUVAIS) for m in contre)]
    if raison is not None:
        lignes = [ligne(dire_la_raison(c, raison), None, BON), *lignes]
    if _diplomatie.meme_empire(lecture, c.maison, eux) is not None:
        lignes.append(compte("Paix de l'Empire, Droit", lecture.regles.gestes["empire_droit"]))
    pape = _papes.qui_frapperait(c.monde, c.maison, eux)
    if pape is not None:
        lignes.append(ligne("Vous excommunie", _papes.dire(c.monde, pape), MAUVAIS))
    return geste("Guerre déclarée", I_DEFI, {"type": TYPE_DECLARER_GUERRE, "maison": c.maison, "cible": eux},
                 libelle="Déclarer la guerre", engage=True, refus=refus, infobulle=bulle("Déclarer la guerre", *lignes))


def _gestes(c, eux) -> list:
    if eux in c.lecture.ennemis(c.maison):
        menees = any(eux in (g.agresseur, g.defenseur) and c.maison in (g.agresseur, g.defenseur) for g in c.monde.guerres)
        gestes = [geste("Proposer la paix", I_TREVE, libelle="Proposer la paix", mene=vers(LA_PAIX, eux))] if menees else []
    else:
        promesses = [_rupture(c, eux)] if eux in c.lecture.promis(c.maison) else [_alliance(c, eux), _garantie(c, eux)]
        cadeaux = [] if _monnaie.monnaie_de(c.monde) is None else [_cadeau(c, eux)]
        gestes = [*cadeaux, *promesses, _guerre_a_declarer(c, eux)]
    if _intrigue.refus_d_une_cible(c.lecture, c.maison, eux) is None:
        gestes.append(geste("Intriguer", "Intrigue/homme", libelle="Intriguer", mene=vers(UNE_PAGE, "intriguer", eux)))
    centre = c.terre(eux)
    return gestes if centre is None else [*gestes, geste("Voir ses terres", "Cabinet/centrer", mene=centre)]


def _s_il_attaquait(c, eux) -> dict:
    """Sa raison d'attaquer la maison, et ce qui le retient ; rien d'un pays lié à elle, ou qui la combat."""
    lecture = c.lecture
    raison = None if lecture.lies(eux, c.maison) or eux in lecture.ennemis(c.maison) else lecture.raison_de_guerre(eux, c.maison)
    if raison is None:
        return section("S'il vous attaquait")
    retenues = _diplomatie_ia.retenues(lecture, eux, c.maison, raison)
    rangees = [rangee("raison", dire_la_raison(c, raison), icone=I_DEFI, ton=ATTENTION, infobulle=bulle("Sa raison", phrase=raison.texte))]
    for retenue in retenues:
        qui = ", ".join(map(c.nom, retenue["maisons"]))
        rangees.append(rangee(f"retenue:{retenue['regle']}", retenue["nom"], *([case(qui, SOURD)] if qui else []), icone=I_OUI))
    if not retenues:
        rangees.append(rangee("rien", "Rien ne le retient", icone=I_MENACE, ton=MAUVAIS))
    return section("S'il vous attaquait", rangees, droite="ce qui le retient" if retenues else None)


def _comparer(cle, nom, icone, lire, c, eux) -> dict:
    """Une grandeur du pays, celle de la maison à côté."""
    return rangee(cle, nom, case(f"vous {lire(c.maison)}", SOURD), case(lire(eux), TITRE), icone=icone)


def _liens(c, eux) -> dict:
    """Les liens du pays avec les autres : son titre et son pape, son suzerain, ceux qui viendraient l'aider, ses guerres, sa trêve
    avec la maison."""
    lecture = c.lecture
    suzerain, guerres = {next(iter(lecture.chaine(eux)[1:]), None)} - {None}, [m for m in lecture.ennemis(eux) if lecture.traite(m)]
    rangees = [c.pays(f"{dit}:{m}", m, case(dit, ton, icone), mene=None if m == c.maison else la_page_de(m))
               for icone, dit, ton, qui in ((I_SUZERAIN, "son suzerain", NORMAL, suzerain), (I_ALLIANCE, "son allié", NORMAL, lecture.allies(eux)),
                                            (I_GARANTIE, "le protège", NORMAL, lecture.garants(eux)),
                                            (I_GARANTIE, "son protégé", NORMAL, lecture.proteges(eux)), (I_GUERRE, "en guerre", MAUVAIS, guerres))
               for m in sorted(qui)]
    treve = treve_entre(c.monde, c.maison, eux, lecture.par_id)
    if treve is not None:
        rangees.append(rangee("treve", "Trêve avec vous", case(f"jusqu'au {dire_date(treve.fin)}", BON), icone=I_TREVE,
                              infobulle=bulle("Trêve", phrase=treve.raison.texte)))
    return section("Ses liens", [*_son_rang(c, eux), *rangees])


def _son_rang(c, eux) -> list:
    """Le titre du prince, et le pape qu'il reconnaît, avec ce que cela pèse entre lui et la maison."""
    monde, titre, pape = c.monde, _empire.dire_le_titre(c.monde, eux), _papes.pape_de(c.monde, eux)
    rangees = []
    if titre is not None:
        empereur = _empire.empereur_de(monde) == eux
        rangees.append(rangee("titre", titre, case("son titre", SOURD), *([case("empereur", TITRE)] if empereur else []), icone=I_SUZERAIN))
    if pape is not None:
        pese = lecture_des_papes(c, eux)
        rangees.append(rangee("pape", f"L{_papes.dire(monde, pape)[1:]}", case("son pape", SOURD), *([signe(pese)] if pese else []), icone="Missions/eglise"))
    frappe = _papes.excommunication_de(monde, eux)
    if frappe is not None:
        rangees.append(rangee("excommunie", "Excommunié", case(_papes.dire(monde, frappe.pape), SOURD), icone="Empire/cierge", ton=MAUVAIS))
    return rangees


def lecture_des_papes(c, eux) -> int:
    """Ce que pèse, dans l'opinion de ce pays, de ne pas suivre le même pape que lui."""
    return c.lecture.regles.raisons["autre_obedience"].points * _papes.autre_obedience(c.monde, c.maison, eux)


def page_d_un_pays(c) -> dict:
    """Un pays vu de la maison : ce qu'il pense d'elle, ses forces, ses liens, et ce qu'elle peut faire."""
    lecture = c.lecture
    if not isinstance(c.sujet, str) or c.sujet not in lecture.par_id:
        raise PageInconnue(f"pays inconnu : reçu {c.sujet!r}")
    eux = lecture.tete(c.sujet)
    if eux == c.maison:
        raise PageInconnue("cette page est celle d'un autre pays que le sien")
    opinion = lecture.opinion(eux, c.maison)
    mesure = rangee("opinion", dire_signe(opinion), case("ce qu'il pense de vous", SOURD), icone=I_OPINION, ton=ton_du_signe(opinion),
                    infobulle=bulle("Ce qu'il pense de vous", ligne("Retenu d'attaquer à partir de",
                                                                    dire_signe(lecture.regles.ia["opinion_qui_retient"]), SOURD)))
    raisons = [rangee(f"raison:{r['regle']}", r["nom"], *([] if r["fin"] is None else [case(f"jusqu'au {dire_date(r['fin'])}", SOURD)]),
                      signe(r["points"])) for r in lecture.raisons(eux, c.maison)]
    forces_ = [_comparer("hommes", "Hommes", I_HOMMES, lambda m: nombre(lecture.hommes(m)), c, eux),
               _comparer("habitants", "Habitants", "ModesDeCarte/population", lambda m: nombre(lecture.habitants(m)), c, eux),
               _comparer("renom", "Renom", I_RENOM, lambda m: dire_signe(lecture.renom(m)), c, eux),
               rangee("marche", "Marche jusqu'à vous", case(dire_la_marche(lecture.jours(eux, c.maison)), TITRE), icone=I_MARCHE)]
    return {"titre": c.nom(eux), "icone": "Cabinet/ecu", "ecu": c.ecus.get(eux), "sections": [
        section(None, [mesure], forme=MESURE, gestes=_gestes(c, eux)), section("Pourquoi", raisons, vide="Rien ne vous lie."),
        _s_il_attaquait(c, eux), *sections_des_terres(c, eux), section("Forces", forces_), _liens(c, eux)]}


PAGES = {AFFAIRES: page_des_affaires, PAYS_DU_MONDE: page_des_pays, PAYS: page_d_un_pays}
