"""La guerre telle que la carte la lit : ce que le service rend autour des batailles et des sièges d'une Savoie d'épreuve, moment par
moment.

Chaque règle a ses preuves ailleurs. Ici, les réponses de vraies parties sont figées ensemble : elles remplissent la fenêtre de
bataille, les alertes et les pages du siège d'Unity, dans ses tests et dans sa galerie.
"""
import json
import math
from pathlib import Path

import pytest

from sim.tests.test_monde import _service_epreuve, requete_service

FIGEE = Path(__file__).parents[3] / "3d/unity/Assets/ForgeLocal3D/Pont/Tests/batailles-savoie.json"
SAVOIE = "grande-12"
# Ce que le service a mis à calculer change d'une machine à l'autre : le document garde la même durée partout, et le temps y est arrêté.
HORLOGE = {"duree_dernier_jour_ms": 50.0, "duree_dernier_tick_ms": 50.0, "jours_par_seconde": 0.0}


class Partie:
    """Une partie neuve sur un service d'épreuve : la Savoie commande ses batailles, un jour est joué."""

    def __init__(self, port):
        self.port = port
        self.deposer(type="choisir_depart", maison=SAVOIE)
        self.jouer()
        self.deposer(type="commander_ses_batailles", maison=SAVOIE, valeur=True)

    def demander(self, chemin, methode="GET", corps=None):
        statut, document, _octets = requete_service(self.port, chemin, methode, corps)
        assert statut == 200, (chemin, document)
        return document

    def poster(self, chemin):
        return self.demander(chemin, "POST")

    def deposer(self, **champs):
        return self.demander("/intention", "POST", json.dumps(champs).encode("utf-8"))

    def jouer(self):
        return self.poster("/tick?n=1")

    def guerres(self):
        """`/guerres`, moins les guerres où la Savoie n'est pas et ce qui ne parle pas de batailles."""
        lues = self.demander("/guerres")
        siennes = [g for g in lues["guerres"] if SAVOIE in (g["agresseur"], g["defenseur"])]
        return {c: lues[c] for c in ("tick", "date", "sieges", "batailles", "armees")} | {"guerres": siennes, "treves": [], "propositions": []}

    def ordres(self):
        lus = self.demander(f"/guerres/ordres?maison={SAVOIE}")
        return {c: lus[c] for c in ("maison", "tick", "date", "levee", "cible", "armees")}

    def ouverte(self):
        (bataille,) = [b["identifiant"] for b in self.guerres()["batailles"] if b["retient"]]
        return bataille

    def lieu(self, bataille):
        champ = self.demander(f"/bataille?id={bataille}")["champ"]
        return {c: champ[c] for c in ("saison", "sol", "relief", "eau", "collines", "bois")}

    def confier(self, bataille):
        self.deposer(type="livrer_bataille", maison=SAVOIE, bataille=bataille)
        self.deposer(type="confier_bataille", maison=SAVOIE, bataille=bataille, confiee=True)
        self.poster(f"/bataille/avancer?id={bataille}&pas=1080")

    def donner_l_assaut(self):
        (armee,) = [a["identifiant"] for a in self.ordres()["armees"] if a["siege"] is not None]
        self.deposer(type="donner_l_assaut", maison=SAVOIE, armee=armee)

    def moment(self, *parts, **suite):
        """Ce que l'écran lit à cet instant : l'horloge, les guerres, le nom et le chef de chaque maison en cause, les alertes."""
        guerres = self.guerres()
        maisons = {c["maison"] for b in guerres["batailles"] for c in b["camps"]} | {s[q] for s in guerres["sieges"] for q in ("assiegeant", "defenseur") if s[q]}
        lues = {m: self.demander(f"/maison?id={m}") for m in sorted(maisons)}
        fait = {"horloge": self.demander("/horloge") | HORLOGE, "guerres": guerres, "alertes": self.demander(f"/alertes?maison={SAVOIE}"),
                "maisons": {m: {"nom": lue["nom"], "chef": (lue["chef"] or {}).get("nom")} for m, lue in lues.items()}}
        if "ordres" in parts:
            fait["ordres"] = self.ordres()
        return fait | suite


def _bataille_offerte(p):
    p.poster("/epreuve/bataille?hommes=1500&adversaires=1400&ennemie=grande-3")
    p.jouer()
    n = p.ouverte()
    rencontre = p.moment("ordres", lieu=p.lieu(n))
    p.confier(n)
    return {"rase_campagne": rencontre, "gagnee": p.moment("ordres", lieu=p.lieu(n))}


def _bataille_subie(p):
    p.poster("/epreuve/bataille?hommes=1500&adversaires=1900&role=defenseur&ennemie=grande-3")
    p.jouer()
    n = p.ouverte()
    rencontre = p.moment(lieu=p.lieu(n))
    p.confier(n)
    return {"attaquee": rencontre, "perdue": p.moment(lieu=p.lieu(n))}


def _place_prise(p):
    p.poster("/epreuve/siege?assaillants=3500&jours=20&role=assaillant")
    faits = {"siege": p.moment("ordres")}
    p.donner_l_assaut()
    faits["ordre_d_assaut"] = p.moment("ordres")
    p.jouer()
    n = p.ouverte()
    faits["place"] = p.moment("ordres", lieu=p.lieu(n))
    p.confier(n)
    return faits | {"prise": p.moment("ordres", lieu=p.lieu(n))}


def _place_tenue(p):
    p.poster("/epreuve/siege?assaillants=4000&jours=14&role=assaillant")
    faits = {"travaux": p.moment("ordres")}
    p.donner_l_assaut()
    p.jouer()
    n = p.ouverte()
    p.confier(n)
    faits["repoussee"] = p.moment("ordres", lieu=p.lieu(n))
    p.jouer()
    return faits | {"relevee": p.moment("ordres")}


def _ville_defendue(p):
    cellule = p.poster("/epreuve/siege?assaillants=2500&jours=30&role=defenseur&defenseurs=2200")["cell_id"]
    faits = {"assiegee": p.moment(devis=p.demander(f"/cite/devis?cell={cellule}&maison={SAVOIE}&ouvrage=reparation"))}
    p.jouer()
    n = p.ouverte()
    faits["defense"] = p.moment(lieu=p.lieu(n))
    p.confier(n)
    return faits | {"perte": p.moment(lieu=p.lieu(n))}


PARTIES = (_bataille_offerte, _bataille_subie, _place_prise, _place_tenue, _ville_defendue)


def reponses(jouee):
    with _service_epreuve(epreuve=True) as (_serveur, port):
        return jouee(Partie(port))


def _verifier(lu, fige, chemin):
    """Les mêmes clés, les mêmes entiers, les mêmes mots ; un nombre à virgule peut changer de ses derniers bits d'un système à l'autre."""
    assert type(lu) is type(fige), chemin
    if isinstance(lu, dict):
        assert lu.keys() == fige.keys(), chemin
        for cle in lu:
            _verifier(lu[cle], fige[cle], f"{chemin}.{cle}")
    elif isinstance(lu, list):
        assert len(lu) == len(fige), chemin
        for rang, (un, autre) in enumerate(zip(lu, fige)):
            _verifier(un, autre, f"{chemin}[{rang}]")
    elif isinstance(lu, float):
        assert math.isclose(lu, fige, rel_tol=1e-9, abs_tol=1e-9), (chemin, lu, fige)
    else:
        assert lu == fige, (chemin, lu, fige)


@pytest.mark.parametrize("jouee", PARTIES, ids=lambda f: f.__name__.strip("_"))
def test_les_reponses_figees_des_tests_d_unity_sont_celles_du_service(jouee):
    """Elles se refont par `py -c "from sim.tests.test_batailles_servies import figer; figer()"`, depuis `jeu/`."""
    figee, moments = json.loads(FIGEE.read_text(encoding="utf-8")), reponses(jouee)
    for nom, moment in moments.items():
        assert moment["guerres"]["guerres"] and (moment["guerres"]["batailles"] or moment["guerres"]["sieges"]), nom
        _verifier(moment, figee[nom], nom)


def test_chaque_moment_fige_dit_bien_ce_que_son_nom_annonce():
    figee = json.loads(FIGEE.read_text(encoding="utf-8"))
    retenues = {nom for nom, moment in figee.items() if any(b["retient"] for b in moment["guerres"]["batailles"])}
    assert retenues == {"rase_campagne", "attaquee", "place", "defense"}
    issues = {nom: moment["guerres"]["batailles"][-1]["issue"]["vainqueur"] for nom, moment in figee.items() if nom in ("gagnee", "perdue", "prise", "repoussee", "perte")}
    # L'assaillant est le camp 0 : la Savoie l'est en rase campagne offerte et devant la place, elle ne l'est ni attaquée ni assiégée.
    assert issues == {"gagnee": 0, "perdue": 0, "prise": 0, "repoussee": 1, "perte": 0}
    assert set(figee) == retenues | set(issues) | {"siege", "ordre_d_assaut", "travaux", "relevee", "assiegee"}


def figer():
    figes = {nom: moment for jouee in PARTIES for nom, moment in reponses(jouee).items()}
    FIGEE.write_text(json.dumps(figes, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
