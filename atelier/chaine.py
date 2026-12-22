"""Un passage d'une chaîne : trouver ce qu'elle doit mener, et rappeler sa session.

Le réveil (la crontab du VPS, `chaine-pc.yml` sur le PC) appelle ce module
plusieurs fois par heure. Un passage fait au plus un appel, qui dure jusqu'à
quatre heures ; les réveils qui tombent pendant ce temps s'en vont. Ce qui est
fini se lit sur master : la ligne d'état de CAP.md, que la session change dans
sa dernière PR. Le reste (la session en cours, les appels du jour) tient dans
un petit fichier de la machine, et le perdre ne coûte qu'une session neuve.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import tomllib
from typing import Callable
import uuid
from zoneinfo import ZoneInfo

from . import agents, consignes, feuille
from .verrous import Verrous

ETIQUETTE_ARRET = "chaine-arretee"


class CommandeEchouee(RuntimeError):
    pass


def lancer(commande: list[str], cwd: Path) -> str:
    fini = subprocess.run(commande, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600)
    if fini.returncode:
        raise CommandeEchouee(f"{' '.join(commande[:4])} : {agents.derniere_ligne(fini.stderr) or fini.returncode}")
    return fini.stdout


def a_paris() -> datetime:
    return datetime.now(ZoneInfo("Europe/Paris"))


class Passage:
    """Une chaîne sur sa machine. `depot` : la copie principale, d'où partent
    les worktrees ; `etat` : le dossier local (état, verrous, traces)."""

    def __init__(self, reglages: dict, nom: str, depot: Path, etat: Path, *,
                 lancer: Callable[[list[str], Path], str] = lancer, invoquer=agents.invoquer,
                 maintenant: Callable[[], datetime] = a_paris):
        self.projet, self.rythme = reglages["projet"], reglages["rythme"]
        self.nom = nom
        self.chaine = reglages["feuille"] if nom == "feuille" else reglages["chaines"][nom]
        self.depot, self.dossier_etat = Path(depot), Path(etat)
        self.chantier = self.depot / self.chaine["dossier"]
        self.base = self.projet["branche_base"]
        self.lancer, self.invoquer, self.maintenant = lancer, invoquer, maintenant
        self.fichier = self.dossier_etat / f"{nom}.json"
        self.etat: dict = {}

    # --- l'état local -----------------------------------------------------

    def _lire_etat(self) -> None:
        try:
            self.etat = json.loads(self.fichier.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.etat = {}
        jour = f"{self.maintenant():%Y-%m-%d}"
        if self.etat.get("jour") != jour:
            self.etat |= {"jour": jour, "appels": 0, "livrees": []}

    def _garder(self) -> None:
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        neuf = self.fichier.with_suffix(".neuf")
        neuf.write_text(json.dumps(self.etat, ensure_ascii=False, indent=1), encoding="utf-8")
        neuf.replace(self.fichier)

    # --- GitHub et git ----------------------------------------------------

    def _gh(self, *arguments: str) -> str:
        return self.lancer(["gh", *arguments], self.depot)

    def _git(self, *arguments: str, ou: Path | None = None) -> str:
        return self.lancer(["git", *arguments], ou or self.depot)

    def en_pause(self) -> bool:
        """L'interrupteur du propriétaire. Une variable absente laisse travailler."""
        variables = json.loads(self._gh("api", f"repos/{self.projet['depot']}/actions/variables?per_page=100"))
        valeurs = {v["name"]: v["value"].strip().lower() for v in variables["variables"]}
        return valeurs.get(self.chaine["interrupteur"]) == "non"

    def _arretees(self) -> set[str]:
        """Les fonctionnalités sur lesquelles une chaîne s'est arrêtée. Fermer
        l'issue relance la fonctionnalité."""
        issues = json.loads(self._gh("issue", "list", "-R", self.projet["depot"], "--state", "open", "--author",
                                     self.projet["proprietaire"], "--label", ETIQUETTE_ARRET, "--limit", "100",
                                     "--json", "title"))
        return {i["title"].split(" ")[0] for i in issues}

    def _fusions(self, branche: str) -> int:
        """Les PR fusionnées dont la branche commence ainsi."""
        prs = json.loads(self._gh("pr", "list", "-R", self.projet["depot"], "--state", "merged", "--search",
                                  f"head:{branche}", "--limit", "100", "--json", "headRefName"))
        return sum(p["headRefName"].startswith(branche) for p in prs)

    def _preparer(self, neuve: bool) -> None:
        """Le worktree de la chaîne. Pour une fonctionnalité neuve, il repart
        de master ; ce qu'il portait de non enregistré est gardé sur une
        branche locale `secours/…`."""
        if not (self.chantier / ".git").exists():
            self.chantier.parent.mkdir(parents=True, exist_ok=True)
            self._git("worktree", "prune")
            self._git("worktree", "add", "--force", "--detach", str(self.chantier), f"origin/{self.base}")
            return
        if not neuve:
            return
        if self._git("status", "--porcelain", ou=self.chantier).strip():
            self._git("checkout", "-b", f"secours/{self.nom}-{self.maintenant():%Y%m%d-%H%M%S}", ou=self.chantier)
            self._git("add", "-A", ou=self.chantier)
            self._git("commit", "--no-verify", "-m", "Travail laissé en route, gardé avant de changer de fonctionnalité",
                      ou=self.chantier)
        self._git("checkout", "--detach", f"origin/{self.base}", ou=self.chantier)

    # --- un passage -------------------------------------------------------

    def passer(self) -> str:
        """Un passage. Rend la ligne qui dit ce qui s'est passé."""
        if f"{self.maintenant():%H:%M}" < self.rythme["debut"]:
            return "RIEN — la journée n'a pas commencé"
        verrous = Verrous(self.dossier_etat / "verrous")
        if not verrous.prendre(self.nom):
            return "RIEN — un passage tourne encore"
        try:
            if self.en_pause():
                return f"RIEN — en pause ({self.chaine['interrupteur']} = non)"
            # Les deux chaînes du VPS partagent un dépôt : un fetch à la fois.
            with verrous.tenir("git"):
                self._git("fetch", "--quiet", "--prune", "origin")
            self._lire_etat()
            return self._feuille() if self.nom == "feuille" else self._fonctionnalite()
        finally:
            if self.etat:
                self._garder()
            verrous.lacher(self.nom)

    def _fonctionnalite(self) -> str:
        lues = feuille.lire(self._git("show", f"origin/{self.base}:CAP.md"))
        en_cours = self.etat.get("cle", "")
        if en_cours and not any(f.cle == en_cours and f.etat == feuille.A_FAIRE for f in lues):
            # Livrée, ou retirée de la feuille par la mise à jour de la semaine.
            if any(f.cle == en_cours for f in lues) and self.etat.get("dernier_jour") == self.etat["jour"]:
                self.etat["livrees"].append(en_cours)
            self._oublier()
        if len(self.etat["livrees"]) >= self.rythme["par_jour"]:
            return f"RIEN — livré aujourd'hui : {', '.join(self.etat['livrees'])}"
        arretees = self._arretees()
        f = feuille.suivante(lues, self.chaine["lettre"], arretees, self.etat.get("cle", ""))
        if f is None:
            return "RIEN — plus aucune fonctionnalité à faire"
        branche = f"direct/{f.cle.lower()}-"
        neuve = f.cle != self.etat.get("cle")
        if neuve:
            self._oublier()
            self.etat |= {"cle": f.cle, "session": str(uuid.uuid4()), "ouverte": False, "jours": [],
                          "fusions": self._fusions(branche)}
        else:
            fusions = self._fusions(branche)
            if fusions > self.etat["fusions"]:
                self.etat |= {"fusions": fusions, "jours": []}
            jours = self.etat["jours"]
            if len(jours) >= self.rythme["jours_sans_avancer"] and self.etat["jour"] not in jours:
                self._prevenir(f)
                self._oublier()
                return f"ARRÊT — {f.cle} n'avance plus depuis {len(jours)} jours : le propriétaire est prévenu"
        sous_agent = self.chaine.get("sous_agent", "")
        return self._appeler(
            f.cle, neuve, consignes.fonctionnalite(f, self.nom, self.projet["proprietaire"]), consignes.reprise(f),
            sous_agents=consignes.developpeur(sous_agent) if sous_agent else {},
            # Sans sous-agent déclaré, un outil interne du harnais ne descend pas de modèle.
            modele_sous_agents=sous_agent or self.chaine["modele"])

    def _feuille(self) -> str:
        """Le dimanche, ou le lundi si le dimanche n'a pas suffi."""
        maintenant = self.maintenant()
        if maintenant.isoweekday() not in (7, 1):
            return "RIEN — la feuille de route se met à jour le dimanche"
        semaine = f"{maintenant - timedelta(days=maintenant.isoweekday() % 7):%Y-%m-%d}"
        if self.etat.get("faite") == semaine or self._fusions(f"roadmap/{semaine}"):
            self.etat["faite"] = semaine
            return f"RIEN — la feuille de route du {semaine} est fusionnée"
        neuve = self.etat.get("cle") != semaine
        if neuve:
            self._oublier()
            self.etat |= {"cle": semaine, "session": str(uuid.uuid4()), "ouverte": False, "jours": []}
        return self._appeler("feuille", neuve, consignes.feuille(semaine, self.projet["proprietaire"]),
                             consignes.REPRISE_FEUILLE, modele_sous_agents=self.chaine["modele"])

    def _appeler(self, quoi: str, neuve: bool, consigne: str, suite: str, **sous) -> str:
        if self.etat["appels"] >= self.rythme["appels_max"]:
            return f"RIEN — {self.etat['appels']} appels aujourd'hui sur {quoi}, la suite demain"
        self._preparer(neuve)
        # La session se garde avant l'appel : un PC qu'on éteint la retrouve.
        self._garder()
        appel = agents.Appel(modele=self.chaine["modele"], effort=self.chaine["effort"], consigne=consigne, suite=suite,
                             session=self.etat["session"], reprendre=self.etat["ouverte"], **sous)
        rendu = self.invoquer(appel, self.chantier, self.rythme["delai"],
                              agents.nom_de_trace(self.dossier_etat / "appels", quoi))
        if rendu.attente:
            return f"ATTENTE — {quoi} : {rendu.raison}"
        jour = self.etat["jour"]
        self.etat |= {"ouverte": True, "appels": self.etat["appels"] + 1, "dernier_jour": jour}
        if jour not in self.etat["jours"]:
            self.etat["jours"].append(jour)
        dit = agents.derniere_ligne(rendu.texte, 300) or rendu.raison
        fin = {0: "a rendu la main", agents.CODE_COUPE: "coupée par son délai"}.get(rendu.code, f"code {rendu.code}")
        return f"APPEL — {quoi} : {fin} · {json.dumps(rendu.mesure, ensure_ascii=False)}\n{dit}"

    def _oublier(self) -> None:
        for cle in ("cle", "session", "ouverte", "jours", "fusions"):
            self.etat.pop(cle, None)

    def _prevenir(self, f: feuille.Fonctionnalite) -> None:
        depot = self.projet["depot"]
        self._gh("label", "create", ETIQUETTE_ARRET, "-R", depot, "--force", "--description",
                 "Une chaîne n'avance plus sur cette fonctionnalité")
        self._gh("issue", "create", "-R", depot, "--label", ETIQUETTE_ARRET, "--title", f"{f.cle} n'avance plus",
                 "--body", f"@{self.projet['proprietaire']} La chaîne {self.nom} a travaillé "
                 f"{len(self.etat['jours'])} jours sur « {f.titre} » sans fusionner une seule PR. Elle passe à la "
                 "suivante.\n\nCe qui existe : "
                 f"https://github.com/{depot}/pulls?q=is%3Apr+head%3Adirect%2F{f.cle.lower()}-\n\nFermer cette issue "
                 "relance la fonctionnalité. Sinon, la mise à jour de dimanche la réécrira.")


def charger(racine: Path) -> dict:
    return tomllib.loads((racine / "atelier.toml").read_text(encoding="utf-8"))
