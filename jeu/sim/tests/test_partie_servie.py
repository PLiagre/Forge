"""Une partie telle que l'interface la lit : les réponses du service pour une seule Savoie, le même jour, où tout arrive à la fois.

Chaque route a ses preuves ailleurs. Ici, leurs réponses sont figées ensemble : elles remplissent les écrans d'Unity, dans ses
tests et dans sa galerie.
"""
from dataclasses import replace
import json
from pathlib import Path

from sim import (batiments as B, conseil as CS, constants as C, diplomatie as D, empire as EM, famille as F, guerre as G, intrigue as N, jauges as J, lois as L, mariage as MA,
                 ordres as O, paix as P, papes as PP, raisons as R, requetes as RQ, vassalite as V)
from sim.pages import noms_des_pages
from sim.tests.test_alertes import (BAVIERE, BOURGOGNE, CHAMBERY, FRANCE, JOUR, MILAN, MOUDON, PARIS, SAVOIE, _affamee, _appelee, _assiegee, _calme, _chantier,
                                    _endettee, _engagee, _evenement, _malade, _refusee, _revoltee, _route, _terre_offerte)
from sim.tests.test_carte_servie import _service_local
from sim.tests.test_empire import PALATINAT, SAXE
from sim.tests.test_famille_vie import _changer
from sim.tests.test_mariage import BONNE
from sim.tests.test_monde import requete_service
from sim.tests.test_registre import _mur_en_chantier
from sim.tests.test_vassalite import BOURG, CHALLANT, GENEVE, GRUYERE, NICE, PIEMONT, PIGNEROL, SALUCES, TERRE_DE_BOURG

MONTFERRAT = "grande-73"
FIGEE = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/partie-savoie.json"
CIBLES = {
    "maison": f"/maison?id={SAVOIE}",
    "pays": f"/pays?maison={SAVOIE}",
    "guerres": "/guerres",
    "ordres": f"/guerres/ordres?maison={SAVOIE}&cell={PARIS}",
    "paix": f"/guerres/paix?maison={SAVOIE}&cible={FRANCE}",
    "decisions": f"/decisions?maison={SAVOIE}",
    "alertes": f"/alertes?maison={SAVOIE}",
    "registre": f"/registre?maison={SAVOIE}",
    "temps": f"/temps?cell={CHAMBERY}",
    "page_affaires": f"/page?maison={SAVOIE}&nom=affaires",
    "page_pays_du_monde": f"/page?maison={SAVOIE}&nom=pays_du_monde",
    "page_pays": f"/page?maison={SAVOIE}&nom=pays&sujet={MILAN}",
    "page_personne": f"/page?maison={SAVOIE}&nom=personne&sujet={BONNE}",
    "page_tresor": f"/page?maison={SAVOIE}&nom=tresor",
    "page_bandeau": f"/page?maison={SAVOIE}&nom=bandeau",
    "page_commerce": f"/page?maison={SAVOIE}&nom=commerce",
    "page_conseil": f"/page?maison={SAVOIE}&nom=conseil",
    "page_dettes": f"/page?maison={SAVOIE}&nom=dettes",
    "page_eglise": f"/page?maison={SAVOIE}&nom=eglise",
    "page_empire": f"/page?maison={SAVOIE}&nom=empire",
    "page_famille": f"/page?maison={SAVOIE}&nom=famille",
    "page_intrigue": f"/page?maison={SAVOIE}&nom=intrigue",
    "page_intriguer": f"/page?maison={SAVOIE}&nom=intriguer&sujet={MILAN}",
    "page_missions": f"/page?maison={SAVOIE}&nom=missions",
    "page_ordres": f"/page?maison={SAVOIE}&nom=ordres",
    "page_lois": f"/page?maison={SAVOIE}&nom=lois",
    "page_vassaux": f"/page?maison={SAVOIE}&nom=vassaux",
    "page_vassal": f"/page?maison={SAVOIE}&nom=vassal&sujet={MOUDON}",
}


def _partie(depart):
    """Une caserne debout, une armée levée, des points à dépenser ; la France, en guerre pour une terre disputée, assiège un vassal,
    marche sur Chambéry et offre la paix ; la Bourgogne, alliée, appelle contre Milan ; Chambéry a faim et la fièvre court ; le mur du
    château monte, une forge attend des bras. Le comte de Genève offre sa terre, Lyon a prêté, un lieu d'Aoste est en gage à Milan,
    Chambéry tient sa foire, une route de marchands vient et une autre s'en va. Tous les vassaux sont pressés ; celui de Moudon
    se révolte, celui du Piémont refuse ses devoirs, celui de Gruyère tient deux privilèges, et l'on reprend les terres de Challant.
    Les villes, à qui l'on a repris deux privilèges, sont mécontentes et s'opposent à une loi ; le clergé juge ses clercs ; une loi est
    donnée ; Chambéry demande une charte. Le comte de Gruyère est trésorier, les deux autres charges attendent quelqu'un. Milan demande
    la main de Bonne de Savoie, qui vient d'avoir douze ans, et une dot. La Savoie a un homme à Milan et se forge un droit sur
    Bourg-en-Bresse ; le Montferrat l'a surprise chez lui ; un agent de Saluces, pris à Chambéry, poussait le comte de Gruyère.
    Les électeurs ont déposé l'empereur et trois princes veulent sa couronne ; un concile siège à Pise ; le pape d'Avignon a
    excommunié le comte."""
    monde = _calme(depart)
    monde.maison_du_joueur = SAVOIE
    _au_jour(monde, 10, lambda: N._placer_un_homme(monde, SAVOIE, N.Affaire(N.HOMME, MILAN, 0, 10, 0, 0)))
    _au_jour(monde, 32, lambda: _decouverte(monde, SAVOIE, N.Affaire(N.DROIT, MONTFERRAT, 0, 700, 60, 0.01, PIGNEROL)))
    _au_jour(monde, 34, lambda: N.commencer(monde, SAVOIE, N.DROIT, GENEVE, TERRE_DE_BOURG))
    _au_jour(monde, JOUR - 7, lambda: _decouverte(monde, SALUCES, N.Affaire(N.MECONTENT, SAVOIE, 0, 360, 40, 0.02, None, GRUYERE)))
    regles = J.charger_regles()
    monde.jauges = {SAVOIE: J.etat(monde, SAVOIE, regles) | {"concorde": 1, "renom": 22, "droit": 56, "plume": 162.4, "sceau": 64, "epee": 18.5}}
    J.poser_les_modificateurs(monde, regles)
    monde.batiments_de_province = [B.BatimentDeProvince(0, "caserne", CHAMBERY, SAVOIE, 800, 800, False, 10, JOUR - 10)]
    _assiegee(monde)
    monde.guerres = [replace(g, raison=R.raison_de_guerre(monde, FRANCE, SAVOIE)) if g.defenseur == SAVOIE else g for g in monde.guerres]
    monde.armees = [*monde.armees, G.Armee(8, FRANCE, PARIS, 0, ((PARIS, 0, 2500),), 1e5, 50, (CHAMBERY, 0), G.chemin(monde, PARIS, CHAMBERY)),
                    G.Armee(9, SAVOIE, CHAMBERY, 0, ((CHAMBERY, 0, 1400),), 1400 * 2.5 * 18, 50)]
    monde.propositions = [P.Proposition(0, 90, FRANCE, SAVOIE, P.Termes(P.Part(grain_kg=30000.0), P.Part(), 5), JOUR - 3)]
    _appelee(monde)
    _malade(monde)
    _mur_en_chantier(monde)
    _chantier(monde, "sans_bras")
    _affamee(monde, 9)
    _evenement(monde)
    _terre_offerte(monde)
    _endettee(monde, 0)
    _engagee(monde)
    monde.negoce.foires = {**monde.negoce.foires, CHAMBERY: 20}
    _route(monde, True)
    _route(monde, False)
    monde.vassalite.niveaux, monde.vassalite.regles = {SAVOIE: "presses"}, {SAVOIE: JOUR - 25}
    _revoltee(monde, MOUDON)
    _refusee(monde, PIEMONT)
    V._ecrire(monde, GRUYERE, privileges=("haute_justice", "exemption_d_ost"), devoirs="menages", regle=JOUR - 40)
    V._ecrire(monde, CHALLANT, absorbe=JOUR - 20, reste=2.5)
    _au_jour(monde, 20, lambda: O.accorder(monde, SAVOIE, "juge_des_clercs", True))
    _au_jour(monde, 30, lambda: L.donner(monde, SAVOIE, "comptes", 0.0))
    monde.famille.conseils[SAVOIE] = {}
    _au_jour(monde, 20, lambda: CS.nommer(monde, SAVOIE, "tresorier", F.chef_de(monde, GRUYERE).id))
    _au_jour(monde, 40, lambda: [O.accorder(monde, SAVOIE, privilege, accorde) for privilege in ("milice", "marches_francs") for accorde in (True, False)])
    _au_jour(monde, 45, lambda: O.juger(D.Lecture(monde)))
    monde.requetes.ouvertes = {SAVOIE: RQ.Requete("charte", JOUR - 5, 2200.0, CHAMBERY, 0)}
    _changer(monde, BONNE, naissance=JOUR - 9 - 12 * C.CALENDAR_DAYS_PER_YEAR)
    _au_jour(monde, JOUR - 9, lambda: MA.proposer(monde, MILAN, "personne-gabriele-maria", BONNE, {"florins": 3000}))
    monde.empire.empereur = monde.empire.personne = None
    monde.empire.election = EM.Election(JOUR - 50, JOUR + 40, EM.DEPOSITION, {PALATINAT: JOUR - 45, SAXE: JOUR - 38, BAVIERE: JOUR - 20})
    monde.eglise.concile = PP.Concile("pise", JOUR - 6, JOUR + 90, {BOURGOGNE: True, MILAN: False})
    _au_jour(monde, JOUR - 2, lambda: PP._excommunier(monde, SAVOIE, PP.COLERE))
    # Ses vassaux l'en estiment moins ; deux d'entre eux gardent la mémoire de ses faveurs, et ses seigneurs ne s'opposent pas aux lois.
    D._retenir(monde, [(vassal, SAVOIE, D.FAVEUR) for vassal in (NICE, BOURG) for _fois in range(2)])
    return monde


def _decouverte(monde, maison, affaire):
    """L'intrigue de cette maison est surprise ce jour."""
    en_cours, monde.intrigues.affaires = monde.intrigues.affaires, {**monde.intrigues.affaires, maison: affaire}
    N._clore(monde, maison, N.DECOUVERTE)
    N._decouvrir(monde, maison, affaire)
    monde.intrigues.affaires = en_cours


def _au_jour(monde, tick, faire):
    """Un geste fait un autre jour que celui où la partie est lue."""
    present, monde.ticks_ecoules = monde.ticks_ecoules, tick
    faire()
    monde.ticks_ecoules = present


def reponses():
    with _service_local() as (serveur, port):
        serveur.world = _partie(serveur.world)
        serveur.etat_publie = serveur._construire_etat(0, -1)
        lues = {}
        for nom, cible in CIBLES.items():
            statut, lues[nom], _ = requete_service(port, cible)
            assert statut == 200, (cible, lues[nom])
        return lues


def test_les_reponses_figees_des_tests_d_unity_sont_celles_du_service():
    """Elles se refont par `py -c "from sim.tests.test_partie_servie import figer; figer()"`, depuis `jeu/`."""
    lues = reponses()
    assert {lue["tick"] for lue in lues.values()} == {JOUR}
    guerres, ordres = lues["guerres"], lues["ordres"]
    assert [(s["assiegeant"], s["defenseur"]) for s in guerres["sieges"]] == [(FRANCE, "plausible-10434-0")]
    assert [(p["de"], p["a"], p["etat"]) for p in guerres["propositions"]] == [(FRANCE, SAVOIE, P.EN_ATTENTE)]
    # Une guerre déclarée en jeu n'a pas de nom, seulement une raison : la table de 1400 nomme les siennes.
    assert [(g["raison"]["nom"], g["raison"]["regle"]) for g in guerres["guerres"] if g["defenseur"] == SAVOIE] == [(None, R.REGLE_TERRE_DISPUTEE)]
    assert guerres["treves"] and lues["paix"]["avis"]["raisons"]
    decisions = {d["cle"].partition(":")[0]: d for d in lues["decisions"]["decisions"]}
    assert set(decisions) == {"evenement", "offre", "demande", "revolte", "guerre", "requete", "mariage", "intrigue", "election", "concile", "excommunie"} and all(len(d["choix"]) > 1 for d in decisions.values())
    assert {lues[p]["page"] for p in lues if p.startswith("page_")} == set(noms_des_pages())
    for nom in (p for p in lues if p.startswith("page_")):
        assert any(s["rangees"] for s in lues[nom]["sections"]), nom
    assert ordres["levee"]["refus"] is None and ordres["armees"][0]["marche"]["refus"] is None
    assert {x["arret"] for x in lues["registre"]["chantiers"]} == {None, "sans bras"}
    assert {"siege", "attaque", "famine", "fievre", "chantier", "offre", "evenement", "appel", "terre", "route_perdue", "route_gagnee", "revolte", "refus", "ordre", "agent", "election", "concile", "excommunie"} <= {a["sorte"] for a in lues["alertes"]["alertes"]}
    assert json.loads(FIGEE.read_text(encoding="utf-8")) == lues


def figer():
    FIGEE.write_text(json.dumps(reponses(), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
