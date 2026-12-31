"""La famille servie : `GET /famille`, `/famille/partis` et `/famille/personne`, vues dérivées sans écriture.

Aucune mort à venir n'est servie. Une mort d'avant 1400 dont les données ne disent pas la date n'en sert aucune, et
son âge se déclare absent (`None`).
"""
from sim import famille as _famille
from sim import jauges as _jauges
from sim import mariage as _mariage
from sim import succession as _succession
from sim.maisons_servies import MaisonInconnue
from sim.noms import noms_depuis_monde
from sim.pays_servis import noms_des_pays_tenus
from sim.raisons import index_des_maisons
from sim.registre import nom_ecrit

SANTE_BONNE = "bonne"


class PersonneInconnue(KeyError):
    """Identifiant d'aucune personne du monde."""


class _Lecture:
    """Ce que plusieurs documents d'une même réponse lisent une seule fois."""

    def __init__(self, monde, noms=None, pays=None):
        self.monde, self.famille, self.par_id = monde, _famille.famille_de(monde), index_des_maisons(monde)
        self.noms = noms_depuis_monde(monde) if noms is None else noms
        self.pays = noms_des_pays_tenus(monde) if pays is None else pays
        self.regles, self.jauges = _famille.regles_de_la_famille(), _jauges.charger_regles()
        self.enfants = _famille.index_des_enfants(self.famille)
        self.table = {p["id"]: p for p in monde.personnages}
        self.complements = {c["id"]: c for c in _famille.donnees_de_1400()["complements"]}
        self.tick = monde.ticks_ecoules

    def personne_connue(self, identifiant):
        individu = self.famille.personnes.get(identifiant)
        if individu is None:
            raise PersonneInconnue(identifiant)
        return individu

    def nom_de_maison(self, maison):
        return None if maison is None else nom_ecrit(self.par_id, self.noms, self.pays, maison)

    def _sources(self, identifiant) -> tuple:
        """(le texte de la naissance, la source de l'identité), ou None quand les données n'en disent rien."""
        fiche, complement = self.table.get(identifiant), self.complements.get(identifiant)
        if fiche is not None:
            naissance, source = fiche["naissance"], fiche["sources"]["identite"]
        elif complement is not None:
            naissance, source = complement["naissance"], complement["source"]
        else:
            naissance, source = None, None
        return None if naissance is None else naissance["valeur"], None if source is None else dict(source)

    def charge(self, individu) -> dict | None:
        if individu.mort is not None:
            return None
        maison, sexe = individu.maison, individu.sexe
        chef = _famille.chef_de(self.monde, maison)
        if chef is not None and chef.id == individu.id:
            return {"id": "chef", "nom": self.regles["charges"]["chef"][sexe]}
        regent = _famille.gouvernant(self.monde, maison)
        if regent is not None and regent.id == individu.id:
            return {"id": "regent", "nom": self.regles["charges"]["regent"][sexe]}
        for place, identifiant in sorted(self.famille.conseils.get(maison, {}).items()):
            if identifiant == individu.id:
                return {"id": place, "nom": self.regles["conseil"][place]["nom"]}
        return None

    def personne(self, identifiant) -> dict:
        p = self.personne_connue(identifiant)
        valeur, source = self._sources(p.id)
        datee = p.mort != _famille.MORT_SANS_DATE
        mort = None if p.mort is None else {"date": _famille.date_de(p.mort) if datee else None, "cause": p.cause}
        return {
            "id": p.id, "nom": p.nom, "maison": p.maison, "maison_nom": self.nom_de_maison(p.maison), "sexe": p.sexe,
            "vivante": p.mort is None, "age": _famille.age(p, self.tick) if datee else None,
            "naissance": {"valeur": valeur, "precision": p.precision, "date": _famille.date_de(p.naissance)},
            "mort": mort, "pere": p.pere, "mere": p.mere, "conjoints": list(p.conjoints),
            "enfants": list(self.enfants.get(p.id, ())),
            "traits": [{"id": t, "nom": self.regles["traits"][t]["noms"][p.sexe], "dit": self.regles["traits"][t]["dit"]}
                       for t in p.traits],
            "competences": _famille.competences(p, self.tick, self.jauges),
            "sante": {"etat": SANTE_BONNE, "nom": None, "depuis_jours": None},  # personne ne tombe encore malade
            "charge": self.charge(p), "tuteur": p.tuteur, "enceinte": p.terme is not None, "origine": p.origine,
            "source": source,
        }

    def entete(self) -> dict:
        return {"tick": self.tick, "date": self.monde.date_simulation}


def document_de_la_personne(monde, identifiant, noms=None, pays=None) -> dict:
    """Une personne du monde ; `noms` et `pays` : comme pour le registre (`sim.registre.document_du_registre`)."""
    return _Lecture(monde, noms, pays).personne(identifiant)


def document_d_une_personne(monde, identifiant, noms=None, pays=None) -> dict:
    """`GET /famille/personne?id=P` : la personne, au tick courant."""
    lecture = _Lecture(monde, noms, pays)
    return lecture.personne(identifiant) | lecture.entete()


def document_de_la_famille(monde, maison, noms=None, pays=None) -> dict:
    """`GET /famille?maison=M` : qui gouverne, la loi, les héritiers, le conseil et les proches de la maison."""
    lecture = _Lecture(monde, noms, pays)
    if maison not in lecture.par_id:
        raise MaisonInconnue(maison)
    famille, regles, jauges = lecture.famille, lecture.regles, lecture.jauges
    chef, gouvernant = _famille.chef_de(monde, maison), _famille.gouvernant(monde, maison)
    membres = famille.membres.get(maison, ())
    proches = set(membres)
    for identifiant in membres:
        p = famille.personnes[identifiant]
        proches.update(i for i in (p.pere, p.mere, *p.conjoints, *lecture.enfants.get(identifiant, ())) if i is not None)
    absents = {}
    if chef is None:
        absents["chef"] = (monde.chefs.get(maison) or {}).get("lacune") or "aucun chef connu pour cette maison"
    loi = _succession.loi(monde, maison)
    return {
        "maison": maison, "nom": lecture.nom_de_maison(maison), **lecture.entete(), "suivie": maison in famille.suivies,
        "chef": None if chef is None else chef.id,
        "regent": None if chef is None or gouvernant.id == chef.id else gouvernant.id,
        "loi": {"id": loi, "nom": regles["lois"][loi]["nom"], "dit": regles["lois"][loi]["dit"]},
        "heritiers": [{"personne": i, "titre": titre, "titre_nom": regles["titres"][titre][famille.personnes[i].sexe]}
                      for i, titre in _succession.ordre(monde, maison, jauges)],
        "conseil": [{"place": place, "nom": fiche["nom"], "dit": fiche["dit"], "reserve": fiche["reserve"],
                     "reserve_nom": jauges.points[fiche["reserve"]]["nom"],
                     "domaine": jauges.points[fiche["reserve"]]["domaine"],
                     "personne": famille.conseils.get(maison, {}).get(place)}
                    for place, fiche in regles["conseil"].items()],
        "competences": dict(regles["competences"]["noms"]),
        "personnes": [lecture.personne(i) for i in sorted(proches)],
        "absents": absents,
    }


def document_des_partis(monde, maison, identifiant, noms=None, pays=None) -> dict:
    """`GET /famille/partis?maison=M&personne=P` : qui cette personne pourrait épouser, ou pourquoi personne."""
    lecture = _Lecture(monde, noms, pays)
    if maison not in lecture.par_id:
        raise MaisonInconnue(maison)
    individu = lecture.personne_connue(identifiant)
    return {
        "maison": maison, "personne": identifiant, **lecture.entete(), "refus": _mariage.refus(monde, maison, individu),
        "partis": [{"personne": lecture.personne(p.id), "refus": None} for p in _mariage.partis(monde, maison, individu)],
    }
