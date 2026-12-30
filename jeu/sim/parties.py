"""Les parties sur le disque : le dossier du joueur, ses fichiers `<identifiant>.forge`, leurs noms.

Les octets d'une partie viennent de `sim.sauvegarde` ; ici, on ne fait que les ranger. Un fichier s'écrit à côté puis
prend sa place d'un coup : un arrêt de la machine laisse l'ancien ou le neuf, jamais un morceau.
"""
import errno
import hashlib
import json
import os
import pathlib
import re
import secrets
import sys
import threading
import time
import unicodedata
from datetime import datetime, timezone

from sim import sauvegarde

# La fiche d'une partie, telle qu'elle est servie ; avec elle, la taille du fichier et son refus.
CHAMPS_DE_LA_FICHE = ("id", "nom", "automatique", "partie", "tick", "date", "maison", "graine", "ia",
                      "jours_par_seconde", "ecrite_le")
AUTOMATIQUES_PAR_PARTIE = 3
_SUFFIXE = ".forge"
_LONGUEUR_D_UN_NOM = 60
_LONGUEUR_DU_NOM_COURT = 40
_CHIFFRES_DE_L_EMPREINTE = 12
_OCTETS_DE_LA_MARQUE = 4
_OCTETS_D_UN_TEMPORAIRE = 8
_IDENTIFIANT = re.compile(r"[a-z0-9-]{1,64}")
_MARQUE_DE_PARTIE = re.compile(r"[0-9a-f]{%d}" % (2 * _OCTETS_DE_LA_MARQUE))
# Les seuls temporaires qu'on ôte sont les nôtres, et quand plus aucune écriture ne peut les tenir.
_TEMPORAIRE = re.compile(r"[a-z0-9-]{1,64}\.[0-9a-f]{%d}\.tmp" % (2 * _OCTETS_D_UN_TEMPORAIRE))
_AGE_D_UN_VIEUX_TEMPORAIRE_S = 3600
# Windows refuse un instant de remplacer un fichier qu'un antivirus ou un lecteur tient ouvert.
_ESSAIS_DE_REMPLACEMENT = 5
_ATTENTE_ENTRE_DEUX_ESSAIS_S = 0.05
# Windows ouvre un périphérique, et non un fichier, sous ces noms, quelle que soit l'extension.
_PERIPHERIQUES = frozenset(("con", "prn", "aux", "nul")) | {f"{port}{n}" for port in ("com", "lpt") for n in range(10)}
# Les systèmes de fichiers qui ne savent pas synchroniser un dossier le disent par ces erreurs.
_SANS_SYNCHRONISATION = (errno.EINVAL, errno.ENOTSUP, errno.EBADF)
_ILLISIBLE = "Ce fichier de partie ne se lit pas."
_ABIMEE = "Ce fichier de partie est abîmé ou incomplet."


class NomInvalide(ValueError):
    """Un nom de partie refusé ; le texte, montrable au joueur, dit pourquoi."""


class PartieInconnue(KeyError):
    """Un identifiant sans fichier."""


def dossier_du_joueur() -> pathlib.Path:
    """Où le joueur garde ses parties : `FORGE_PARTIES`, sinon le dossier de données de son système. Ne crée rien."""
    pose = os.environ.get("FORGE_PARTIES")
    if pose:
        return pathlib.Path(pose)
    if sys.platform == "win32":
        return _base("LOCALAPPDATA", "AppData", "Local") / "Forge" / "parties"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "Forge" / "parties"
    return _base("XDG_DATA_HOME", ".local", "share") / "forge" / "parties"


def _base(variable, *repli) -> pathlib.Path:
    # Une valeur relative dépendrait du dossier courant, qui peut être le dépôt.
    valeur = os.environ.get(variable)
    if valeur and os.path.isabs(valeur):
        return pathlib.Path(valeur)
    return pathlib.Path.home().joinpath(*repli)


def nom_valide(nom) -> str:
    """Le nom, sans les blancs du bord."""
    nom = nom.strip() if isinstance(nom, str) else ""
    if not nom:
        raise NomInvalide("Donnez un nom à la partie.")
    if len(nom) > _LONGUEUR_D_UN_NOM:
        raise NomInvalide(f"Ce nom est trop long : {_LONGUEUR_D_UN_NOM} caractères au plus.")
    if any(unicodedata.category(c) in ("Cc", "Cs") for c in nom):
        raise NomInvalide("Ce nom porte un caractère de contrôle.")
    return nom


def identifiant_de(nom) -> str:
    """Le nom en minuscules sans accents, puis une empreinte du nom exact : deux noms différents ne tombent pas sur le
    même fichier, même sur un disque qui ignore la casse. L'empreinte, longue, n'est pas le rang d'une automatique."""
    nom = nom_valide(nom)
    sans_accents = "".join(c for c in unicodedata.normalize("NFKD", nom) if not unicodedata.combining(c))
    court = re.sub(r"[^a-z0-9]+", "-", sans_accents.lower()).strip("-")[:_LONGUEUR_DU_NOM_COURT].rstrip("-")
    empreinte = hashlib.sha256(nom.encode("utf-8")).hexdigest()[:_CHIFFRES_DE_L_EMPREINTE]
    return f"{court}-{empreinte}" if court else empreinte


def marque_neuve() -> str:
    """L'identité d'une partie : hors du monde et de son hasard."""
    return secrets.token_hex(_OCTETS_DE_LA_MARQUE)


def est_une_marque(valeur) -> bool:
    return isinstance(valeur, str) and _MARQUE_DE_PARTIE.fullmatch(valeur) is not None


def fiche_servie(identifiant, fiche, taille, refus=None) -> dict:
    """La fiche d'un fichier : ses seuls champs connus, ceux qui manquent à null. L'identifiant est celui du fichier."""
    servie = {champ: fiche.get(champ) for champ in CHAMPS_DE_LA_FICHE}
    return servie | {"id": identifiant, "octets": taille, "refus": refus}


def _instant(secondes) -> str:
    return datetime.fromtimestamp(secondes, timezone.utc).isoformat(timespec="milliseconds")


def maintenant() -> str:
    """L'instant d'écriture d'une fiche, ISO 8601 en UTC, à la milliseconde."""
    return _instant(time.time())


class Parties:
    """Les parties d'un dossier. Le verrou range les écritures ; les lectures ne l'attendent pas, un fichier n'étant
    jamais à moitié écrit."""

    def __init__(self, dossier):
        self.dossier = pathlib.Path(dossier)
        self._verrou = threading.Lock()

    def _chemin(self, identifiant) -> pathlib.Path:
        if (not isinstance(identifiant, str) or _IDENTIFIANT.fullmatch(identifiant) is None
                or identifiant in _PERIPHERIQUES):
            raise PartieInconnue(identifiant)
        return self.dossier / f"{identifiant}{_SUFFIXE}"

    def ecrire(self, identifiant, octets) -> None:
        """Écrit la partie entière, durable au retour ; à l'échec, l'ancienne partie reste intacte."""
        chemin = self._chemin(identifiant)
        with self._verrou:
            self.dossier.mkdir(parents=True, exist_ok=True)
            self._oter_les_vieux_temporaires()
            temporaire = self.dossier / f"{identifiant}.{secrets.token_hex(_OCTETS_D_UN_TEMPORAIRE)}.tmp"
            try:
                with open(temporaire, "xb") as fichier:
                    fichier.write(octets)
                    fichier.flush()
                    os.fsync(fichier.fileno())
                self._remplacer(temporaire, chemin)
            except BaseException:
                try:
                    temporaire.unlink(missing_ok=True)
                except OSError:
                    pass
                raise
            self._synchroniser_le_dossier()

    def _remplacer(self, temporaire, chemin) -> None:
        for _ in range(_ESSAIS_DE_REMPLACEMENT - 1):
            try:
                return os.replace(temporaire, chemin)
            except PermissionError:
                time.sleep(_ATTENTE_ENTRE_DEUX_ESSAIS_S)
        os.replace(temporaire, chemin)

    def _synchroniser_le_dossier(self) -> None:
        """Rend le remplacement lui-même durable ; Windows n'ouvre pas un dossier."""
        if os.name != "posix":
            return
        descripteur = os.open(self.dossier, os.O_RDONLY)
        try:
            os.fsync(descripteur)
        except OSError as erreur:
            if erreur.errno not in _SANS_SYNCHRONISATION:
                raise
        finally:
            os.close(descripteur)

    def _oter_les_vieux_temporaires(self) -> None:
        """Ceux qu'un arrêt brutal a laissés ; un échec n'empêche pas d'écrire."""
        limite = time.time() - _AGE_D_UN_VIEUX_TEMPORAIRE_S
        for chemin in self.dossier.glob("*.tmp"):
            try:
                if _TEMPORAIRE.fullmatch(chemin.name) and chemin.stat().st_mtime < limite:
                    chemin.unlink()
            except OSError:
                pass

    def lire(self, identifiant) -> bytes:
        try:
            return self._chemin(identifiant).read_bytes()
        except FileNotFoundError as absente:
            raise PartieInconnue(identifiant) from absente

    def effacer(self, identifiant) -> None:
        chemin = self._chemin(identifiant)
        with self._verrou:
            try:
                chemin.unlink()
            except FileNotFoundError as absente:
                raise PartieInconnue(identifiant) from absente
            self._synchroniser_le_dossier()

    def _fiche(self, identifiant) -> dict | None:
        """La fiche d'un fichier, lue sans son corps ; None quand il n'est pas là. Un fichier refusé a la sienne."""
        fiche, taille, refus, modifie = {}, None, None, 0
        try:
            with open(self._chemin(identifiant), "rb") as fichier:
                etat = os.fstat(fichier.fileno())
                taille, modifie = etat.st_size, etat.st_mtime
                try:
                    fiche = sauvegarde.lire_entete(fichier, taille)["fiche"]
                except sauvegarde.PartieIllisible as illisible:
                    # L'en-tête d'une autre version ou d'une autre carte dit quand même quelle partie c'est.
                    fiche, refus = illisible.fiche or {}, str(illisible)
            # La fiche vient du fichier : ce qui ne se servirait pas en JSON le refuse.
            json.dumps(fiche, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (FileNotFoundError, PartieInconnue):
            return None
        except OSError:
            fiche, refus = {}, _ILLISIBLE
        except ValueError:
            fiche, refus = {}, _ABIMEE
        servie = fiche_servie(identifiant, fiche, taille, refus)
        if not isinstance(servie["ecrite_le"], str):
            # Sans fiche, la date du fichier range la partie parmi les autres.
            servie["rangement"] = _instant(modifie)
        return servie

    def lister(self) -> list:
        """Les fiches du dossier, la plus récemment écrite d'abord, puis par identifiant. Dossier absent : aucune."""
        try:
            noms = os.listdir(self.dossier)
        except FileNotFoundError:
            return []
        identifiants = sorted(nom.removesuffix(_SUFFIXE) for nom in noms if nom.endswith(_SUFFIXE))
        fiches = [fiche for fiche in map(self._fiche, identifiants) if fiche is not None]
        # Le tri garde l'ordre des identifiants à date égale.
        fiches.sort(key=lambda fiche: fiche.get("rangement") or fiche["ecrite_le"], reverse=True)
        for fiche in fiches:
            fiche.pop("rangement", None)
        return fiches

    def prochaine_automatique(self, partie) -> str:
        """Le fichier que prend la prochaine sauvegarde automatique de cette partie : un des trois qui manque ou ne se
        lit pas, sinon le plus ancien."""
        fiches = []
        for rang in range(1, AUTOMATIQUES_PAR_PARTIE + 1):
            identifiant = f"auto-{partie}-{rang}"
            fiche = self._fiche(identifiant)
            if fiche is None or fiche["refus"] is not None:
                return identifiant
            fiches.append((str(fiche["ecrite_le"]), identifiant))
        return min(fiches)[1]
