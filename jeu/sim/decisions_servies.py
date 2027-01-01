"""Ce qu'un pays doit trancher : un événement, une paix, une alliance, un appel aux armes, une terre ou un hommage qu'on lui
propose, un mariage ou un titre qu'on lui demande, une requête de ses gens, une intrigue découverte, un vassal qui se révolte, une
guerre qu'on lui déclare, l'élection d'un empereur, un concile, une excommunication.

Une vue dérivée (`sim/pages.py`) : chaque source écrit ses décisions, et l'écran n'a qu'une fenêtre pour toutes. Une
réponse est un geste du dépôt, avec ce qu'elle change écrit à côté ; elle se refuse comme lui. Rien n'est décidé ici.
"""
import sim.constants as _constantes
from sim import complot_servi as _complot_servi
from sim import diplomatie as _diplomatie
from sim import empire as _empire
from sim import evenements as _evenements
from sim import famille as _famille
from sim import famille_pages as _famille_pages
from sim import monnaie as _monnaie
from sim import paix as _paix
from sim import vassalite as _vassalite
from sim.diplomatie_servie import (I_ALLIANCE, I_APPEL, I_DEFI, I_GUERRE, I_HOMMES, I_MARCHE, I_NON, I_OPINION, I_OUI, I_TREVE, RIEN,
                                   alliances_a_appeler, appeler, ce_qui_se_cede, dire_annees, dire_hommes, dire_la_marche,
                                   dire_la_raison, forces, guerre_de, jours_pour_repondre, les_deux_camps, nombre)
from sim.empire_servi import concile_a_trancher, election_a_trancher, excommunication_a_trancher, titre_a_trancher
from sim.intentions import (TYPE_ACCEPTER_PAIX, TYPE_REFUSER_PAIX, TYPE_REPONDRE_A_UNE_DEMANDE, TYPE_REPONDRE_EVENEMENT,
                            verifier_diplomatie, verifier_reponse_a_la_paix)
from sim.intrigue_servie import intrigue_a_trancher
from sim.pages import (ATTENTION, BON, MAUVAIS, SOURD, TITRE, UN_VOLET, UNE_TERRE, VOLET_DE_LA_DIPLOMATIE, VOLET_DES_ARMEES, bulle, case,
                       compte, decision, dire_jours, geste, icone_de_la_grandeur, jauge, ligne, pour_cent, rangee, signe, vers)
from sim.phrases import accorde, le, sujet
from sim.province_servie import ecrire_masse
from sim.requetes_servies import requete_a_trancher
from sim.terres_servies import decision_du_marche
from sim.vassaux_servis import hommage_a_trancher, revolte_a_trancher

# Une guerre qu'on vient de déclarer au pays se présente pendant tant de jours.
_JOURS_D_UNE_DECLARATION = 10
I_EVENEMENT, I_SABLIER = "AlertesEtOrdres/evenement", "AlertesEtOrdres/sablier"
# Ce qu'un choix d'une succession coûte, sous sa clé dans le document : le mot de la ligne et l'icône.
_PRIX_D_UN_PRETENDANT = (("terre", "Vous donnez", "Cabinet/terres"), ("florins", "Vous payez", "BarreDuPays/tresor"),
                         ("hote", "Il part chez", I_NON))


def _phrase(texte) -> str:
    """Une capitale devant, un point au bout."""
    return f"{texte[:1].upper()}{texte[1:]}{'' if texte.endswith('.') else '.'}"


# --- L'événement --------------------------------------------------------------------------

def _choix_d_un_evenement(c, evenement, choix) -> tuple:
    """`(geste, cases)` : ce qu'une réponse prend au grenier, fait aux jauges et pose au pays."""
    cases, lignes = [], []
    if choix["grenier_kg"]:
        verse = f"−{ecrire_masse(choix['grenier_kg'])}"
        cases.append(case(verse, MAUVAIS, "BarreDuPays/grain"))
        lignes.append(ligne("Grenier", verse, MAUVAIS))
    noms = c.lecture._regles_des_jauges
    for cle, points in choix["jauges"].items():
        cases.append(jauge(cle, points))
        lignes.append(compte({**noms.jauges, **noms.points}[cle]["nom"], points))
    for effet in choix["modificateurs"]:
        texte, ton = pour_cent(effet["grandeur"], effet["valeur"])
        cases.append(case(texte, ton, icone_de_la_grandeur(effet["grandeur"])))
        duree = f" · {dire_jours(effet['duree_jours'])}" if effet["duree_jours"] else ""
        lignes.append(ligne(effet["grandeur_nom"], texte + duree, ton))
    du_pretendant = None
    for cle, mot, image in _PRIX_D_UN_PRETENDANT:
        prix = choix.get(cle)
        if not prix:
            continue
        dit = _monnaie.dire_florins(prix) if cle == "florins" else prix["nom"]
        ton = SOURD if cle == "hote" else MAUVAIS
        cases.append(case(dit if cle == "hote" else f"−{dit}", ton, image))
        lignes.append(ligne(mot, dit, ton))
        du_pretendant = image
    icone = I_SABLIER if choix["id"] == evenement["par_defaut"] else "AlertesEtOrdres/grenier" if choix["grenier_kg"] \
        else du_pretendant if du_pretendant else "Cabinet/sceau_cire" if choix["modificateurs"] else I_OUI
    return geste(choix["nom"], icone, {"type": TYPE_REPONDRE_EVENEMENT, "maison": c.maison, "choix": choix["id"]}, libelle=choix["nom"],
                 refus=choix["refus"], infobulle=bulle(choix["nom"], *lignes, phrase=_phrase(choix["dit"]))), cases


def _le_pretendant(c, personne) -> list:
    """Qui réclame : ce qu'il est au chef, son âge, ce qu'il sait faire, ses qualités et ses défauts."""
    individu = _famille.famille_de(c.monde).personnes[personne["id"]]
    return [rangee("pretendant", personne["nom"], case(personne["lien"], TITRE), icone=_famille_pages.visage(individu, c.tick),
                   mene=_famille_pages.sa_page(individu)),
            rangee("age", "Âge", case(f"{personne['age']} ans"), icone="Grandeurs/berceau"),
            *_famille_pages.ce_qu_il_vaut(individu, c.tick)]


def _evenements_a_trancher(c):
    """Une décision par événement qui attend ; une affaire de cour nomme deux personnes, et a la sienne."""
    for evenement in _evenements.document_de_l_evenement(c.monde, c.maison, c._noms)["evenements"]:
        yield _complot_servi.decision_de_cour(c, evenement) if "autre" in evenement else _decision_d_un_evenement(c, evenement)


def _decision_d_un_evenement(c, evenement) -> dict:
    defaut = next(x["nom"] for x in evenement["choix"] if x["id"] == evenement["par_defaut"])
    lieux = [rangee(f"lieu:{cid}:{rang}", c.releve.lieu(cid, rang), icone="Cabinet/bourg", mene=vers(UNE_TERRE, cid))
             for cid, rang in evenement["lieux"]]
    return decision(f"evenement:{evenement['identifiant']}:{evenement['ouvert']}", evenement["nom"], _phrase(evenement["dit"]),
                   max(0, (evenement["ferme_au_tick"] - c.tick) * _constantes.TICK_DURATION_DAYS),
                   [*(_le_pretendant(c, evenement["personne"]) if evenement.get("personne") else []), *lieux],
                   [_choix_d_un_evenement(c, evenement, x) for x in evenement["choix"]], icone=I_EVENEMENT, sinon=defaut)


# --- La paix --------------------------------------------------------------------------------

def _paix_proposees(c):
    for offre in c.monde.propositions:
        if offre.a != c.maison or offre.etat != _paix.EN_ATTENTE:
            continue
        nom = c.nom(offre.de)
        rangees = [rangee(cle, dit, case(cede, SOURD if cede == RIEN else ton), icone=icone, infobulle=bulle(dit, phrase=_phrase(cede)))
                   for cle, dit, icone, ton, cede in (
                       ("recoit", "Vous recevez", "Cabinet/recevoir", BON, ce_qui_se_cede(c, offre.termes.donne, offre.de)),
                       ("cede", "Vous cédez", "Cabinet/ceder", MAUVAIS, ce_qui_se_cede(c, offre.termes.recoit, c.maison)))]
        rangees.append(rangee("treve", "Trêve", case(dire_annees(offre.termes.treve_annees)), icone=I_TREVE))

        def reponse(sorte, dit, icone, phrase, engage=False):
            intention = {"type": sorte, "maison": c.maison, "proposition": offre.identifiant}
            return geste(dit, icone, intention, libelle=dit, engage=engage, infobulle=bulle(dit, phrase=phrase),
                         refus=verifier_reponse_a_la_paix(c.monde, c.maison, offre.identifiant, sorte == TYPE_ACCEPTER_PAIX)[0]), []
        yield decision(f"offre:{offre.identifiant}", "Paix proposée", f"{sujet(nom)} vous {accorde(nom, 'propose', 'proposent')} la paix.",
                       max(0, _paix.charger_regles().proposition_jours - c.depuis(offre.tick)), rangees, [
                           reponse(TYPE_ACCEPTER_PAIX, "Accepter la paix", I_OUI, "La guerre finit demain.", True),
                           reponse(TYPE_REFUSER_PAIX, "Refuser la paix", I_NON, "La guerre continue.")],
                       ecu=c.ecus.get(offre.de), icone=I_TREVE)


# --- Les demandes d'un autre pays ---------------------------------------------------------------

def _repondre(c, demande, accepte, dit, icone, *lignes, engage=False) -> dict:
    intention = {"type": TYPE_REPONDRE_A_UNE_DEMANDE, "maison": c.maison, "demande": demande.identifiant, "accepte": accepte}
    return geste(dit, icone, intention, libelle=dit, refus=verifier_diplomatie(c.monde, intention, c.lecture)[0], engage=engage,
                 infobulle=bulle(dit, *lignes))


def _alliance_proposee(c, demande) -> dict:
    """Ce qu'un allié apporte et ce qu'il amène : ses hommes, sa distance, ses ennemis et les menaces communes."""
    lecture, eux, nom = c.lecture, demande.de, c.nom(demande.de)
    ennemis = [m for m in sorted(lecture.ennemis(eux)) if lecture.traite(m)]
    communes = [m for m in lecture.menaces(c.maison) if m in {*lecture.menaces(eux), *lecture.ennemis(eux)}]
    points = lecture.regles.raisons["alliance"].points
    rangees = [rangee("opinion", "Vous estime", signe(lecture.opinion(eux, c.maison)), icone=I_OPINION),
               rangee("hommes", "Ses hommes", case(f"vous {nombre(lecture.hommes(c.maison))}", SOURD), forces(c, eux, TITRE), icone=I_HOMMES),
               rangee("marche", "Marche jusqu'à vous", case(dire_la_marche(lecture.jours(eux, c.maison))), icone=I_MARCHE),
               *(c.pays(f"menace:{m}", m, case("vous menace tous deux", ATTENTION)) for m in communes),
               *(c.pays(f"guerre:{m}", m, case("en guerre avec lui", MAUVAIS, I_GUERRE)) for m in ennemis)]
    return decision(f"demande:{demande.identifiant}", "Alliance proposée",
                    f"{sujet(nom)} vous {accorde(nom, 'propose', 'proposent')} une alliance : chacun vient quand l'autre est attaqué.",
                    jours_pour_repondre(c, demande), rangees, [
                        (_repondre(c, demande, True, "Jurer l'alliance", I_ALLIANCE, compte("Son opinion de vous", points),
                                   ligne("S'il est attaqué", "il vous appelle")), [signe(points, I_OPINION)]),
                        (_repondre(c, demande, False, "Décliner", I_NON), [])], ecu=c.ecus.get(eux), icone=I_ALLIANCE)


def _les_camps(c, guerre, tete) -> list:
    """Les deux camps d'une guerre, vus de `tete` : leurs hommes, puis chaque pays quand il n'est pas seul."""
    rangees = []
    noms = ("Votre camp" if tete == c.maison else "Son camp", "En face")
    for cle, nom, cote in zip(("avec", "contre"), noms, les_deux_camps(guerre, tete)):
        rangees.append(rangee(cle, nom, case(dire_hommes(sum(map(c.lecture.hommes, cote))), TITRE), icone=I_HOMMES))
        rangees += [c.pays(f"{cle}:{m}", m, forces(c, m)) for m in cote]
    return rangees


def _appel_aux_armes(c, demande, guerre) -> dict:
    """Pour défendre, la parole est donnée et la manquer se paie ; pour attaquer, rien n'est promis."""
    lecture, eux, nom = c.lecture, demande.de, c.nom(demande.de)
    attaque, regles = eux == guerre.agresseur, c.lecture.regles
    ennemi = guerre.defenseur if attaque else guerre.agresseur
    honore = regles.souvenirs[_diplomatie.APPEL_HONORE].points
    manque = regles.souvenirs[_diplomatie.APPEL_DECLINE if attaque else _diplomatie.APPEL_REFUSE].points
    cases, lignes = [signe(manque, I_OPINION)], [compte("Son opinion de vous", manque)]
    if not attaque:
        renom = regles.gestes["refus_renom"]
        cases, lignes = [jauge("renom", renom), *cases], [compte("Renom", renom), *lignes, ligne("Votre alliance", "finit", MAUVAIS)]
    dit = (f"{sujet(nom)} {accorde(nom, 'attaque', 'attaquent')} {le(c.nom(ennemi))} et vous {accorde(nom, 'demande', 'demandent')} de venir."
           if attaque else
           f"{sujet(nom)} {accorde(nom, 'doit', 'doivent')} se défendre contre {le(c.nom(ennemi))} et vous {accorde(nom, 'appelle', 'appellent')} aux armes.")
    _ici, en_face = les_deux_camps(guerre, eux)
    return decision(f"demande:{demande.identifiant}", "Appel aux armes", dit, jours_pour_repondre(c, demande), [
        *_les_camps(c, guerre, eux), rangee("opinion", "L'ennemi pense de vous", signe(lecture.opinion(ennemi, c.maison)), icone=I_OPINION)], [
            (_repondre(c, demande, True, "Prendre les armes", I_APPEL, compte("Son opinion de vous", honore),
                       ligne("En guerre contre", ", ".join(map(c.nom, en_face)), MAUVAIS), engage=True), [signe(honore, I_OPINION)]),
            (_repondre(c, demande, False, "Rester chez soi", I_NON, *lignes), cases)], ecu=c.ecus.get(eux), icone=I_APPEL)


def _demandes(c):
    for demande in c.monde.demandes:
        if demande.a != c.maison or demande.etat != _diplomatie.EN_ATTENTE:
            continue
        if demande.sorte in _diplomatie.MARCHES:
            yield decision_du_marche(c, demande, jours_pour_repondre(c, demande))
        elif demande.sorte == _vassalite.HOMMAGE:
            if _vassalite.vassal_de(c.monde, demande.de).revolte is not None:
                yield hommage_a_trancher(c, demande, _repondre, jours_pour_repondre(c, demande))
        elif demande.sorte == _diplomatie.ALLIANCE:
            yield _alliance_proposee(c, demande)
        elif demande.sorte == _empire.TITRE:
            yield titre_a_trancher(c, demande, _repondre, jours_pour_repondre(c, demande))
        elif (guerre := guerre_de(c, demande)) is not None:
            yield _appel_aux_armes(c, demande, guerre)


# --- Un vassal qui s'en va -------------------------------------------------------------------------

def _vassaux_revoltes(c):
    """Il se pose jusqu'à ce que le vassal offre son hommage à un voisin ; l'alerte mène ensuite à sa page."""
    delai = _vassalite.charger_regles().revolte["jours_avant_l_offre"]
    for vassal in c.lecture.vassaux(c.maison):
        depuis = _vassalite.vassal_de(c.monde, vassal).revolte
        if depuis is not None and c.depuis(depuis) < delai:
            yield revolte_a_trancher(c, vassal)


# --- La guerre qu'on nous déclare --------------------------------------------------------------------

def _guerres_declarees(c):
    """Qui attaque, avec combien d'hommes et pour quelle raison ; et ceux qu'on peut appeler."""
    for guerre in c.monde.guerres:
        passes = c.depuis(guerre.debut)
        if guerre.defenseur != c.maison or guerre.debut == 0 or passes >= _JOURS_D_UNE_DECLARATION:
            continue
        nom, raison = c.nom(guerre.agresseur), guerre.raison
        rangees = [*_les_camps(c, guerre, c.maison), *(appeler(c, guerre, m) for m in alliances_a_appeler(c, guerre))]
        if raison is not None:
            rangees.append(rangee("raison", dire_la_raison(c, raison), case("sa raison", SOURD), icone=I_DEFI,
                                  infobulle=bulle("Sa raison", phrase=raison.texte)))
        yield decision(f"guerre:{guerre.identifiant}", "Guerre déclarée", f"{sujet(nom)} vous {accorde(nom, 'déclare', 'déclarent')} la guerre.",
                       _JOURS_D_UNE_DECLARATION - passes, rangees, [
                           (geste("Lever des hommes", I_HOMMES, libelle="Lever des hommes", mene=vers(UN_VOLET, VOLET_DES_ARMEES)), []),
                           (geste("Voir la guerre", I_GUERRE, libelle="Voir la guerre", mene=vers(UN_VOLET, VOLET_DE_LA_DIPLOMATIE)), [])],
                       ecu=c.ecus.get(guerre.agresseur), icone=I_GUERRE)


SOURCES = (_evenements_a_trancher, _paix_proposees, _demandes, _famille_pages.mariages_proposes, requete_a_trancher, intrigue_a_trancher,
           _vassaux_revoltes, _guerres_declarees, election_a_trancher, concile_a_trancher, excommunication_a_trancher)


def decisions(c) -> list:
    return [lue for source in SOURCES for lue in source(c)]
