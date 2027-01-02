"""Des années du monde entier menées par l'IA seule, et ce qu'on en note : la mesure dont se juge un monde qui dure.

Chaque année : les habitants de chaque grande région, les plus gros bourgs, les greniers et les pays qui tiennent encore une
terre. Chaque jour : les guerres en cours, les famines, qui entre dans les grands bourgs et qui en sort, et le dernier geste
de chaque maison. À la fin : chaque guerre avec son issue, chaque bataille, chaque place tombée.
"""
import collections
import json
import random

import sim.constants as c
from sim import diplomatie, diplomatie_ia, engine, guerre, ia, intentions, jauges, monnaie, raisons, regions
from sim.capitales import cle_du_registre, toutes_les_maisons_de_l_ia
from sim.evenements import IDENTIFIANT_FAMINE
from sim.noms import noms_depuis_monde
from sim.world import World

SAVOIE = "grande-12"
GRANDS_BOURGS = 20
BOURGS_SUIVIS = 60
GESTES_DE_GUERRE = frozenset({"declarer_guerre", "lever_armee", "donner_l_assaut", "renvoyer_armee", "proposer_paix", "accepter_paix",
                              "refuser_paix", "appeler_aux_armes"})


def bourgs(monde) -> list:
    """`(cell_id, habitants)` de chaque bourg, le plus gros d'abord."""
    return sorted(((cid, lieu.population) for cid, cellule in monde.cells.items() for lieu in cellule.lieux if lieu.rang == 0),
                  key=lambda b: (-b[1], b[0]))


class MesureDesAnnees:
    """Le monde au bout de `annees` ans, et ce qu'on en a noté en chemin."""

    def __init__(self, graine, annees, dire=None):
        self.graine, self.annees, self.dire = graine, annees, dire or (lambda _texte: None)
        self.monde = monde = World.charger(rng_seed=graine)
        self.regions_des_lieux = regions.regions_des_lieux(monde)
        self.noms = {cid: nom for cid, nom in noms_depuis_monde(monde).items()}
        self.maisons = toutes_les_maisons_de_l_ia(monde)
        self.suivis = [cid for cid, _h in bourgs(monde)[:BOURGS_SUIVIS]]
        self.par_an = []
        self.guerres_par_jour, self.guerres, self.sieges_poses = [], {}, 0
        # (an, région) → lieux-jours de famine ; (an, cellule) → jours où son bourg la porte.
        self.famines, self.famines_des_bourgs = collections.Counter(), collections.Counter()
        # (an, cellule) → partis, arrivés, jours de faim, jours de siège du bourg.
        self.mouvements = collections.defaultdict(collections.Counter)
        self.gestes = collections.Counter()
        self.gestes_de_savoie, self.refus = [], collections.Counter()
        self.dernier_geste = {cle_du_registre(m): 0 for m in self.maisons}
        self.silences, self.silences_de_tout = collections.Counter(), collections.Counter()
        self.dernier_tout = dict(self.dernier_geste)
        self.de_famine, self.de_mieux = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
        self.depart = {cid: (h, monde.cells[cid].population) for cid, h in bourgs(monde)}
        self.faims = collections.Counter()
        self.libres, self.muettes, self.derniers = [], [], {}
        self.retenues, self.freins, self.gestes_de_guerre = collections.Counter(), collections.Counter(), []
        self._noter_l_annee(0)
        self._jouer()

    def _jouer(self):
        from sim import departs, flux
        vrai_engine, vrai_departs = engine._flux, departs._flux
        def espion(comptes):
            class Espion:
                def __getattr__(_s, nom):
                    return getattr(flux, nom)
                def noter_personnes(_s, monde, partis, arrives):
                    for cle, n in partis.items():
                        comptes[cle[0], min(1, cle[1])]["partis"] += n
                    for cle, n in arrives.items():
                        comptes[cle[0], min(1, cle[1])]["arrives"] += n
                    return flux.noter_personnes(monde, partis, arrives)
            return Espion()
        engine._flux, departs._flux = espion(self.de_famine), espion(self.de_mieux)
        try:
            self._jouer_les_jours()
        finally:
            engine._flux, departs._flux = vrai_engine, vrai_departs

    def _jouer_les_jours(self):
        monde, rng = self.monde, random.Random(self.graine)
        for jour in range(self.annees * c.CALENDAR_DAYS_PER_YEAR):
            releve, an = [], jour // c.CALENDAR_DAYS_PER_YEAR
            jauges.avant_le_tick(monde)
            ia.jouer_ia(monde, releve, self.maisons)
            engine.tick(monde, rng, monde.ticks_ecoules)
            self._noter_les_gestes(an, jour, releve)
            self._noter_le_jour(an, jour)
            if jour % 90 == 45:
                self._noter_les_retenues(an)
            if (jour + 1) % c.CALENDAR_DAYS_PER_YEAR == 0:
                self._noter_l_annee(an + 1)
                self.dire(json.dumps({"graine": self.graine, **self.par_an[-1]}, ensure_ascii=False))

    def _noter_les_gestes(self, an, jour, releve):
        for entree in releve:
            intention = entree["intention"]
            maison, sorte = intention.get("maison"), intention["type"]
            if "refus" in entree:
                self.refus[sorte, entree["refus"]] += 1
                continue
            self.gestes[an, sorte] += 1
            if sorte in GESTES_DE_GUERRE:
                raison = entree["raison"]
                self.gestes_de_guerre.append([jour, sorte, maison, raison.get("regle"), raison.get("cible") or raison.get("place"), raison.get("hommes"),
                                              raison.get("total"), {r["regle"]: round(r["points"], 1) for r in raison.get("raisons", ())},
                                              (intention.get("termes"), {r["regle"]: round(r["points"], 1) for r in raison["avis"]["raisons"]}) if "avis" in raison else None])
            if maison == SAVOIE:
                self.gestes_de_savoie.append([jour, sorte, entree["raison"].get("regle"),
                                              intention.get("nature") or intention.get("cible") or intention.get("ouvrage")
                                              or intention.get("choix") or intention.get("cell")])
            if maison in self.dernier_tout and "syndics" not in entree:
                self.silences_de_tout[maison] = max(self.silences_de_tout[maison], jour - self.dernier_tout[maison])
                self.dernier_tout[maison] = jour
            if maison in self.dernier_geste and sorte not in ia._GESTES_DE_FAMILLE and "syndics" not in entree:
                self.silences[maison] = max(self.silences[maison], jour - self.dernier_geste[maison])
                self.dernier_geste[maison] = jour
                self.derniers[maison] = [jour, sorte, entree["raison"].get("regle")]

    def _pourquoi_pas(self, lecture, fiche, autre):
        from sim import batiments
        monde, pays, regles = self.monde, fiche.id, lecture.regles_de_guerre
        if fiche.cell_id not in monde.cells:
            return ["hors carte"]
        place = guerre.place_a_prendre(monde, pays, fiche.cell_id, regles, lambda maitre: raisons.tete_du_pays(lecture.par_id, maitre) == autre)
        ferme = guerre.raison_levee_fermee(monde, pays, regles)
        types, cap = batiments.charger_types(), fiche.cell_id
        deja = [b.nature + ("*" if b.en_chantier else "") for b in monde.batiments_de_province if b.cell_id == cap]
        pieces = ia._pieces_au_dela_de_la_reserve(monde, pays, monnaie.charger_regles())
        reserve = ia._reserve_voulue(monde, ia._lieux_de_la_maison(monde, pays))["reserve_voulue_kg"] if pays in monde.routes_des_lieux.noms else 0
        return [place and place[:2], ferme and ferme[:60], batiments.verifier(monde, pays, cap, "caserne", types), deja, batiments.places_de_la_province(monde, cap),
                round(pieces or 0), batiments.cout_pieces(monde, types["caserne"], cap), round(monde.greniers.get(pays, {}).get(c.MARCHANDISE_NOURRITURE, 0) - reserve),
                ia._batit_deja(monde, pays), any(a.maison == pays for a in monde.armees)]

    def _noter_les_retenues(self, an):
        """Ce qui retient chaque pays de la guerre dont il a une raison ; sans retenue, ce qui l'empêche de lever."""
        monde = self.monde
        lecture = diplomatie.Lecture(monde)
        for pays in lecture.pays:
            fiche = lecture.par_id[pays]
            for autre, raison in raisons.rivaux(monde, pays, lecture.par_id).items():
                tout = [r["regle"] for r in diplomatie_ia.retenues(lecture, pays, autre, raison)]
                self.retenues[an, raison.regle, "+".join(tout)] += 1
                if not tout:
                    self.libres.append([monde.ticks_ecoules, pays, autre, self._pourquoi_pas(lecture, fiche, autre)])
            if fiche.cell_id in monde.cells:
                ferme = guerre.raison_levee_fermee(monde, pays, lecture.regles_de_guerre)
                lieux = ia._lieux_de_la_maison(monde, pays) if pays in monde.routes_des_lieux.noms else ()
                grain = monde.greniers.get(pays, {}).get(c.MARCHANDISE_NOURRITURE, 0) - (ia._reserve_voulue(monde, lieux)["reserve_voulue_kg"] if lieux else 0)
                comptes = monnaie.charger_regles()
                par_homme = monnaie.solde_d_un_homme(monde, pays, comptes) * comptes.ia["mois_de_solde"]
                payes = int(max(0, intentions.pieces_libres(monde, pays)) // par_homme) if par_homme else -1
                self.freins[an, "levee fermee" if ferme else "ouverte"] += 1
                if not ferme:
                    pleine = lecture.hommes(pays)
                    nourris = int(max(0, grain) // (lecture.regles_de_guerre.ration_kg_par_homme_par_jour * 50))
                    levables = sum(guerre.levee_maximale(monde, fiche.cell_id, l.rang, lecture.regles_de_guerre) for l in monde.cells[fiche.cell_id].lieux if l.maitre == pays)
                    for nom, n in (("nourris", nourris), ("payes", payes), ("levables", levables)):
                        self.freins[an, f"{nom} < 200"] += n < 200
                        self.freins[an, f"{nom} < tiers"] += n * 3 < pleine

    def _noter_le_jour(self, an, jour):
        monde = self.monde
        if jour % 30 == 0:
            tiennent = {lieu.maitre for cellule in monde.cells.values() for lieu in cellule.lieux}
            for maison in self.dernier_geste:
                if maison not in tiennent:
                    self.dernier_geste[maison] = self.dernier_tout[maison] = jour
                elif 330 <= jour - self.dernier_geste[maison] < 360:
                    from sim import batiments
                    fiche = raisons.index_des_maisons(monde)[maison]
                    lieux = ia._lieux_de_la_maison(monde, maison)
                    self.muettes.append([jour, maison, self.derniers.get(maison), {k: round(v) for k, v in jauges.etat(monde, maison, jauges.charger_regles()).items() if isinstance(v, (int, float))},
                                         round(monnaie.tresor_de(monde, maison)), round(monnaie.depenses_courantes(monde, maison, monnaie.charger_regles())),
                                         round(monde.greniers[maison].get(c.MARCHANDISE_NOURRITURE, 0) / 1000), round(ia._reserve_voulue(monde, lieux)["reserve_voulue_kg"] / 1000) if lieux else None,
                                         None if fiche.cell_id not in monde.cells else [batiments.places_de_la_province(monde, fiche.cell_id), jauges.niveau_de_province(monde, fiche.cell_id),
                                                                                       monde.cells[fiche.cell_id].lieux[0].maitre], len(lieux)])
        self.guerres_par_jour.append(len(monde.guerres))
        for g in monde.guerres:
            self.guerres.setdefault(g.identifiant, {
                "debut": g.debut, "agresseur": g.agresseur, "defenseur": g.defenseur,
                "raison": None if g.raison is None else g.raison.regle,
                "source": None if g.raison is None else str(g.raison.source)[:40]})
        self.sieges_poses += sum(s.debut == jour for s in monde.sieges.values())
        for pose in monde.modificateurs:
            if pose.identifiant == IDENTIFIANT_FAMINE:
                _sorte, cid, rang = pose.cible
                self.famines[an, self.regions_des_lieux[cid, rang]] += 1
                if rang == 0:
                    self.famines_des_bourgs[an, cid] += 1
        flux = monde.flux.jours[jour]
        self.faims.update(cle[0] for cle in flux.affames)
        for cid in self.suivis:
            compte, cle = self.mouvements[an, cid], (cid, 0)
            compte["partis"] += flux.partis.get(cle, 0)
            compte["arrives"] += flux.arrives.get(cle, 0)
            compte["faim"] += cle in flux.affames
            compte["siege"] += cid in monde.sieges

    def _noter_l_annee(self, an):
        monde = self.monde
        par_region = collections.Counter()
        for cid, cellule in monde.cells.items():
            for lieu in cellule.lieux:
                par_region[self.regions_des_lieux[cid, lieu.rang]] += lieu.population
        par_id = raisons.index_des_maisons(monde)
        terres = collections.Counter(raisons.tete_du_pays(par_id, lieu.maitre) for cellule in monde.cells.values()
                                     for lieu in cellule.lieux if lieu.rang == 0 and lieu.maitre in par_id)
        greniers = {}
        for maison in self.maisons:
            cle = cle_du_registre(maison)
            if cle in monde.greniers and cle in monde.routes_des_lieux.noms:
                lieux = ia._lieux_de_la_maison(monde, cle)
                greniers[cle] = [round(monde.greniers[cle].get(c.MARCHANDISE_NOURRITURE, 0) / 1000),
                                 round(ia._reserve_voulue(monde, lieux)["reserve_voulue_kg"] / 1000), monde.parts[cle],
                                 round(monnaie.tresor_de(monde, cle))]
        tous = dict(bourgs(monde))
        self.par_an.append({
            "an": an, "regions": dict(sorted(par_region.items())), "habitants": sum(par_region.values()),
            "sous_les_armes": sum(a.hommes for a in monde.armees), "morts_des_armees": monde.morts_des_armees,
            "bourgs": [[cid, h] for cid, h in bourgs(monde)[:GRANDS_BOURGS]],
            "suivis": {cid: tous[cid] for cid in self.suivis},
            "reserves": {cid: round(next(l for l in monde.cells[cid].lieux if l.rang == 0).stocks.get(c.MARCHANDISE_NOURRITURE, 0)
                                    / max(1, tous[cid]) / 0.75) for cid in self.suivis},
            "reserves_des_champs": {cid: max((round(l.stocks.get(c.MARCHANDISE_NOURRITURE, 0) / l.population / 0.75)
                                              for l in monde.cells[cid].lieux if l.rang and l.population), default=None)
                                    for cid in self.suivis},
            "pays": dict(sorted(terres.items())), "greniers": greniers,
            "guerres": [[g.identifiant, g.agresseur, g.defenseur, g.debut] for g in monde.guerres],
            "prises": len(monde.prises), "alliances": len(monde.alliances)})

    def document(self) -> dict:
        monde = self.monde
        fin = self.annees * c.CALENDAR_DAYS_PER_YEAR
        for maison, jour in self.dernier_geste.items():
            self.silences[maison] = max(self.silences[maison], fin - jour)
        paix = []
        for p in monde.paix:
            finie = p["guerre"]
            paix.append({"tick": p["tick"], "issue": p["issue"], "guerre": finie["identifiant"], "debut": finie["debut"],
                         "agresseur": finie["agresseur"], "defenseur": finie["defenseur"],
                         "termes": None if not p.get("proposition") else p["proposition"]})
        return {
            "graine": self.graine, "noms_des_maisons": {m.id: m.nom for m in monde.maisons if m.suzerain is None or m.id in self.dernier_geste},
            "noms": {str(cid): self.noms[cid]["lieux"][0]["nom"] for cid in set(self.suivis) | {b[0] for an in self.par_an for b in an["bourgs"]}},
            "par_an": self.par_an, "guerres_par_jour": self.guerres_par_jour[::15],
            "guerres_min_max": [[min(t), max(t)] for a in range(self.annees)
                                for t in [self.guerres_par_jour[a * 365:(a + 1) * 365]]],
            "guerres": self.guerres, "paix": paix, "sieges_poses": self.sieges_poses,
            "batailles": [{"tick": b.tick, "cell_id": b.cell_id, "etat": b.etat, "guerre": b.guerre,
                           "assaut": b.assaut is not None} for b in monde.batailles],
            "prises": [{k: p[k] for k in ("tick", "cell_id", "de", "a")} for p in monde.prises],
            "famines": [[*cle, n] for cle, n in sorted(self.famines.items())],
            "famines_des_bourgs": [[*cle, n] for cle, n in sorted(self.famines_des_bourgs.items())],
            "mouvements": [[*cle, dict(n)] for cle, n in sorted(self.mouvements.items())],
            "silences_de_tout": dict((self.silences_de_tout | collections.Counter({m: fin - j for m, j in self.dernier_tout.items()})).most_common(12)),
            "silences": dict(self.silences.most_common(25)),
            "gestes": [[*cle, n] for cle, n in sorted(self.gestes.items())],
            "tous_les_bourgs": [[cid, self.noms[cid]["lieux"][0]["nom"], self.depart[cid], [h, monde.cells[cid].population],
                                 round(monde.populations_soutenables[cid]), self.faims[cid],
                                 [dict(d[cid, r]) for d in (self.de_famine, self.de_mieux) for r in (0, 1)]] for cid, h in bourgs(monde)],
            "libres": self.libres, "muettes": self.muettes,
            "retenues": [[*cle, n] for cle, n in sorted(self.retenues.items())], "freins": [[*cle, n] for cle, n in sorted(self.freins.items())],
            "gestes_de_guerre": self.gestes_de_guerre,
            "savoie": self.gestes_de_savoie, "refus": [[*cle, n] for cle, n in self.refus.most_common(30)]}
