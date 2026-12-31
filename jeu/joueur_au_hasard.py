"""Un joueur au hasard : il fait ce que les pages lui offrent, et le monde doit accepter tout ce qu'elles offrent.

    cd jeu && py joueur_au_hasard.py                          # la Savoie, un an
    cd jeu && py joueur_au_hasard.py --jours 1100 --graine 7
    cd jeu && py joueur_au_hasard.py --maison grande-10 --riche
    cd jeu && py joueur_au_hasard.py --reponses <dossier>     # ce que le service répond aux écrans, un jour sur trente

Tous les cinq jours, il tire deux gestes parmi ceux que servent les pages, les décisions, les provinces et les jauges de
sa maison : la sorte d'abord, puis le geste, pour que le plus rare vienne aussi. Il compte les gestes offerts que le monde
refuse et les pages en erreur, et sort 1 s'il y en a : le bouton allumé et le dépôt doivent dire la même chose.

`--riche` remplit son trésor, son grenier et ses réserves tous les trois mois, par des pièces et des kilos ajoutés au
monde : une épreuve, pas une partie. Un pauvre ne voit pas ce qu'un riche peut faire, et l'inverse.

`--reponses` écrit ce qu'`Forge.Interface.Editor.RelectureDuMonde` relit et dessine dans Unity : les réponses figées des
tests viennent d'un monde choisi, celles-ci d'un monde qui a vécu.

Bibliothèque standard seule.
"""

from __future__ import annotations

import argparse
import collections
import json
import random
import sys
import time
from pathlib import Path

from sim import jauges, monnaie, pages, service
from sim.constants import MARCHANDISE_NOURRITURE
from sim.intentions import IntentionRefusee, recevoir_intention
from sim.raisons import gouverne, index_des_maisons

SAVOIE = "grande-12"
JOURS = 365
JOURS_ENTRE_GESTES, GESTES = 5, 2
JOURS_ENTRE_REPONSES, PROVINCES_DES_AUTRES = 30, 12
PAYS_TIRES = 3
JOURS_ENTRE_DONS, FLORINS_DONNES, KG_DONNES, POINTS_DONNES = 90, 40_000.0, 200_000.0, 80.0
JOURS_ENTRE_LIGNES = 120


class Joueur:
    """Une partie du service menée au hasard. `offerts` et `faits` : par `(d'où vient l'offre, type du geste)` ; `refuses` : les gestes
    offerts que le monde a refusés ; `erreurs` : les pages qui n'ont pas su répondre."""

    def __init__(self, maison=SAVOIE, graine=1, riche=False):
        self.service = service.ServeurMonde(("127.0.0.1", 0), 0, 0, ia=True)
        self.monde, self.maison, self.riche, self.hasard = self.service.world, maison, riche, random.Random(graine)
        self.monde.maison_du_joueur = maison
        self.offerts, self.faits, self.refuses, self.erreurs = collections.Counter(), collections.Counter(), [], []

    def fermer(self) -> None:
        self.service.server_close()

    # Ce que l'écran lirait.

    def _page(self, nom, sujet=None):
        try:
            return json.loads(self.service.octets_de_la_page(self.maison, nom, sujet))
        except Exception as erreur:  # la page fautive se note, et la partie continue
            self.erreurs.append((self.monde.ticks_ecoules, nom, sujet, repr(erreur)))
            return {"sections": []}

    def _sujets(self) -> dict:
        """page → les sujets qu'on peut y ouvrir, lus là où les autres pages y mènent."""
        sujets = {}
        for nom in self._sans_sujet():
            for section in self._page(nom)["sections"]:
                for r in section["rangees"]:
                    if r["vers"] and r["vers"]["ou"] == pages.UNE_PAGE and r["vers"]["sujet"]:
                        sujets.setdefault(r["vers"]["quoi"], {})[r["vers"]["sujet"]] = None
        return {page: list(vus) for page, vus in sujets.items()}

    def _sans_sujet(self) -> list:
        return [nom for nom in pages.noms_des_pages() if nom not in pages.PAGES_D_UN_SUJET]

    def _provinces(self) -> list:
        par_id = index_des_maisons(self.monde)
        return [cid for cid in sorted(self.monde.cells) if gouverne(self.monde, self.maison, cid, par_id)]

    def offres(self):
        """`(d'où vient l'offre, l'intention)` de tout ce qu'un clic peut faire maintenant."""
        tirees = [(nom, None) for nom in self._sans_sujet()]
        for page, sujets in self._sujets().items():
            tirees += [(page, sujet) for sujet in self.hasard.sample(sujets, min(PAYS_TIRES, len(sujets)))]
        for nom, sujet in tirees:
            for section in self._page(nom, sujet)["sections"]:
                for geste in [*section["gestes"], *(g for r in section["rangees"] for g in (*r["gestes"], r["agir"]))]:
                    if geste and geste["refus"] is None and geste["intention"]:
                        yield f"page {nom}", json.loads(geste["intention"])
        for decision in json.loads(self.service.octets_des_decisions(self.maison))["decisions"]:
            for choix in decision["choix"]:
                if choix["geste"]["refus"] is None and choix["geste"]["intention"]:
                    yield f"décision {decision['cle'].partition(':')[0]}", json.loads(choix["geste"]["intention"])
        for cid in self._provinces():
            province = json.loads(self.service.octets_de_la_province(cid, self.maison))
            for b in province["batiments"]:
                if b["etat"] == "absent" and b["refus"] is None and b["cout_kg"] is not None:
                    yield "province", {"type": "batir_dans_une_province", "maison": self.maison, "cell": cid, "nature": b["nature"]}
            if province["amelioration"] and province["amelioration"]["refus"] is None:
                yield "province", {"type": "ameliorer_une_province", "maison": self.maison, "cell": cid}
        for cle, geste in json.loads(self.service.octets_du_pays(self.maison))["jauges"]["gestes"].items():
            if geste["refus"] is None:
                yield "pays", {"type": "depenser_jauge", "maison": self.maison, "geste": cle}

    def reponses(self) -> dict:
        """Ce que le service répond à chaque écran, rangé comme `partie-savoie.json`, plus ce que ce fichier n'a pas."""
        lire, etat, maison = json.loads, self.service.etat_publie, self.maison
        capitale = index_des_maisons(self.monde)[maison].cell_id
        siennes = self._provinces()
        autres = [cid for cid in sorted(self.monde.cells) if cid not in siennes]
        lues = {"maison": lire(self.service.octets_de_maison(etat, maison)), "pays": lire(self.service.octets_du_pays(maison)),
                "decisions": lire(self.service.octets_des_decisions(maison)), "alertes": lire(self.service.octets_des_alertes(maison)),
                "registre": lire(self.service.octets_du_registre(maison)), "temps": lire(self.service.octets_du_temps(capitale)),
                "ordres": lire(self.service.octets_des_ordres(maison)), "guerres": lire(etat.guerres.octets()),
                "commerce": lire(self.service.octets_du_commerce(maison)),
                "provinces": {str(cid): lire(self.service.octets_de_la_province(cid, maison))
                              for cid in siennes + self.hasard.sample(autres, PROVINCES_DES_AUTRES)}}
        lues |= {f"page_{nom}": self._page(nom) for nom in self._sans_sujet()}
        return lues | {f"des_{page}": {sujet: self._page(page, sujet) for sujet in sujets} for page, sujets in self._sujets().items()}

    # Ce qu'il fait.

    def _combler(self) -> None:
        monde, maison = self.monde, self.maison
        monde.monnaie.tresors[maison] = monnaie.tresor_de(monde, maison) + FLORINS_DONNES
        monde.monnaie.depart += FLORINS_DONNES
        panier = monde.greniers.setdefault(maison, {})
        panier[MARCHANDISE_NOURRITURE] = panier.get(MARCHANDISE_NOURRITURE, 0.0) + KG_DONNES
        regles = jauges.charger_regles()
        monde.jauges = {**monde.jauges, maison: jauges.etat(monde, maison, regles) | dict.fromkeys(regles.points, POINTS_DONNES)}

    def jouer(self) -> None:
        """Un geste au hasard parmi ceux offerts à cet instant : d'abord sa sorte, puis lequel."""
        offertes = {}
        for d_ou, intention in self.offres():
            offertes.setdefault((d_ou, intention["type"]), []).append(intention)
        self.offerts.update({cle: len(liste) for cle, liste in offertes.items()})
        for cle in self.hasard.sample(sorted(offertes), min(1, len(offertes))):
            intention = self.hasard.choice(offertes[cle])
            try:
                with self.service.verrou_tick:
                    recevoir_intention(self.monde, intention)
                self.faits[cle] += 1
            except IntentionRefusee as refus:
                self.refuses.append((self.monde.ticks_ecoules, intention, str(refus)))

    def un_jour(self) -> None:
        jour = self.monde.ticks_ecoules
        if self.riche and jour % JOURS_ENTRE_DONS == 0:
            self._combler()
        if jour % JOURS_ENTRE_GESTES == 0:
            for _ in range(GESTES):
                self.jouer()
        self.service.jouer_un_tick()


def main(arguments=None) -> int:
    lecteur = argparse.ArgumentParser(description="Un joueur au hasard, et ce que le monde lui refuse à tort.")
    lecteur.add_argument("--jours", type=int, default=JOURS)
    lecteur.add_argument("--graine", type=int, default=1)
    lecteur.add_argument("--maison", default=SAVOIE)
    lecteur.add_argument("--riche", action="store_true")
    lecteur.add_argument("--reponses", type=Path, help="le dossier où écrire, un jour sur trente, ce que le service répond")
    args = lecteur.parse_args(arguments)
    joueur, debut = Joueur(args.maison, args.graine, args.riche), time.time()
    if args.reponses is not None:
        args.reponses.mkdir(parents=True, exist_ok=True)
    for j in range(args.jours):
        joueur.un_jour()
        if args.reponses is not None and j % JOURS_ENTRE_REPONSES == 0:
            chemin = args.reponses / f"{args.maison}-g{args.graine}-{joueur.monde.ticks_ecoules:05d}.json"
            chemin.write_text(json.dumps(joueur.reponses(), ensure_ascii=False), encoding="utf-8")
        if j % JOURS_ENTRE_LIGNES == 0:
            print(f"jour {joueur.monde.ticks_ecoules} : {monnaie.dire_florins(monnaie.tresor_de(joueur.monde, args.maison))}, "
                  f"{sum(joueur.faits.values())} gestes, {len(joueur.refuses)} refusés, {len(joueur.erreurs)} pages en erreur, "
                  f"{time.time() - debut:.0f} s", flush=True)
    joueur.fermer()
    print("\nGestes faits, sur ceux offerts :")
    for (d_ou, sorte), n in sorted(joueur.faits.items()):
        print(f"  {n:4d} sur {joueur.offerts[d_ou, sorte]:6d}   {d_ou} : {sorte}")
    print("Offerts, jamais faits :", ", ".join(f"{d_ou} : {sorte}" for d_ou, sorte in sorted(set(joueur.offerts) - set(joueur.faits))) or "aucun")
    for tick, intention, refus in joueur.refuses:
        print(f"REFUS au jour {tick} : {json.dumps(intention, ensure_ascii=False)} : {refus}")
    for tick, nom, sujet, erreur in joueur.erreurs:
        print(f"ERREUR au jour {tick} : page {nom} {sujet or ''} : {erreur}")
    return 1 if joueur.refuses or joueur.erreurs or not joueur.faits else 0


if __name__ == "__main__":
    sys.exit(main())
