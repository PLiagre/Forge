"""La famille servie : `GET /famille`, `/famille/partis`, `/famille/devis` et `/famille/personne`, vues dérivées sans
écriture.

Aucune mort à venir n'est servie. Une mort d'avant 1400 dont les données ne disent pas la date n'en sert aucune, et
son âge se déclare absent (`None`). Aucune phrase ne porte d'identifiant.
"""
import sim.constants as _constantes
from sim import complot as _complot
from sim import conseil as _conseil
from sim import cour as _cour
from sim import famille as _famille
from sim import famille_vie as _vie
from sim import foncier as _foncier
from sim import gages as _gages
from sim import gestes_de_la_famille as _gestes
from sim import heritage as _heritage
from sim import jauges as _jauges
from sim.diplomatie import EN_ATTENTE
from sim import mariage as _mariage
from sim import monnaie as _monnaie
from sim import succession as _succession
from sim.maisons_servies import MaisonInconnue
from sim.noms import noms_depuis_monde
from sim.phrases import de
from sim.pays_servis import noms_des_pays_tenus
from sim.province_servie import ecrire_masse
from sim.raisons import index_des_maisons
from sim.registre import Releve, nom_ecrit

SANTE_BONNE, SANTE_MALADE = "bonne", "malade"


def dire_la_dot(dot, terre="une terre") -> str:
    """Ce qu'une dot donne, comme le joueur le lit ; `terre` : le nom de la terre, à qui le sait."""
    if _mariage.FLORINS in dot:
        return _monnaie.dire_florins(dot[_mariage.FLORINS])
    if _mariage.GRAIN in dot:
        return f"{ecrire_masse(dot[_mariage.GRAIN])} de grain"
    return terre


def dire_la_cause(cle, sexe) -> str | None:
    """Le nom d'une cause de mort : celui du mal, ou de `[causes]` accordé au mort, sinon le texte tel quel."""
    regles = _famille.regles_de_la_famille()
    mal, cause = regles["maux"].get(cle), regles["causes"].get(cle)
    if cause is not None:
        return cause[sexe]
    return cle if mal is None else mal["nom"]


def dire_le_fait(famille, fait) -> str:
    """Ce qu'un fait de la chronique raconte, avec les noms d'aujourd'hui."""
    personnes = famille.personnes
    if fait["sorte"] == _mariage.MARIAGE:
        # Un époux sorti du monde garde le nom qu'il avait à ses noces.
        epoux, epouse = (personnes[i].nom if i in personnes else nom for i, nom in zip(fait["couple"], fait["noms"]))
        dot = "" if fait["dot"] is None else f" Dot : {dire_la_dot(fait['dot'])}."
        return f"{epoux} épouse {epouse}.{dot}"
    if fait["sorte"] in _cour.LIENS:
        return _dire_le_lien(personnes, fait)
    if fait["sorte"] in _complot.FAITS:
        return _dire_le_fait_de_cour(personnes, fait)
    qui, autre = personnes.get(fait["personne"]), personnes.get(fait["autre"])
    sorte = fait["sorte"]
    if sorte == _vie.NAISSANCE:
        enfant = "une fille" if qui.sexe == _famille.FEMME else "un fils"
        return f"{autre.nom} met au monde {enfant}, {qui.prenom}."
    if sorte == _vie.MORT_NE:
        return f"{autre.nom} accouche d'un enfant mort-né."
    if sorte == _vie.MORT:
        return f"{qui.nom} meurt : {dire_la_cause(fait['cause'], qui.sexe).lower()}."
    if sorte == _vie.BLESSURE:
        return f"{qui.nom} est {'blessée' if qui.sexe == _famille.FEMME else 'blessé'} à la bataille."
    if sorte == _vie.MAJORITE:
        return f"{qui.nom} atteint sa majorité."
    if sorte == _heritage.APANAGE:
        return f"{qui.nom} reçoit une terre en apanage{_seigneurie(fait)}."
    if sorte == _heritage.RETOUR:
        return f"La terre donnée en apanage à {qui.nom} revient à la maison{_seigneurie(fait)}."
    if sorte == _heritage.HERITAGE:
        return f"{qui.nom} a sa part de l'héritage {de(autre.nom)} : une terre passe à la maison de son époux."
    if sorte == _heritage.CONTESTATION:
        return f"{qui.nom} conteste la succession."
    if sorte == _heritage.PRETENDANT:
        return f"{qui.nom} part demander des armes : {fait['hote']}."
    if sorte == _gages.DEPART:
        return f"{fait['nom'] if qui is None else qui.nom} quitte le conseil : ses gages ne sont plus payés."
    if sorte == _heritage.LOI:
        loi = _famille.regles_de_la_famille()["lois"][fait["loi"]]["nom"]
        return f"{qui.nom} change la loi de succession de sa maison : {loi.lower()}."
    return f"{qui.nom} succède à {autre.nom}."


def _dire_le_lien(personnes, fait) -> str:
    """La naissance d'une amitié, d'un amour ou d'une rivalité. Un petit seigneur sorti du monde garde son nom."""
    lus = [personnes.get(fait[qui]) for qui in ("personne", "autre")]
    noms = " et ".join(nom if p is None else p.nom for p, nom in zip(lus, fait["noms"]))
    if fait["sorte"] == _cour.AMOUR:
        return f"{noms} s'aiment."
    if fait["sorte"] == _cour.RIVALITE:
        return f"{noms} ne se pardonnent plus rien."
    amies = all(p is not None and p.sexe == _famille.FEMME for p in lus)
    return f"{noms} deviennent {'amies' if amies else 'amis'}."


def _dire_le_fait_de_cour(personnes, fait) -> str:
    """Un complot qu'on a pris ou qui a manqué, quelqu'un qu'on écarte ou qui revient. Qui est sorti du monde garde son nom."""
    lus = [personnes.get(fait[qui]) for qui in ("personne", "autre")]
    noms = [nom if p is None else p.nom for p, nom in zip(lus, fait["noms"])]
    if fait["sorte"] == _complot.COMPLOT:
        meneur, cible = noms
        return f"Le complot de {meneur} contre {cible} {_complot.charger_regles().issues[fait['issue']]}."
    nom, = noms
    e = "e" if lus[0] is not None and lus[0].sexe == _famille.FEMME else ""
    if fait["sorte"] == _complot.ELOIGNEMENT:
        return f"{nom} est éloigné{e} de la cour."
    if fait["sorte"] == _complot.ARRESTATION:
        return f"{nom} est arrêté{e}."
    return f"{nom} revient à la cour."


def _seigneurie(fait) -> str:
    """« , la seigneurie de … » quand la terre en porte le nom."""
    return f", la seigneurie {fait['terre']}" if fait["terre"] else ""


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
        meneurs = self.famille.meneurs
        self.campagnes = {meneurs[a.identifiant]: {"armee": a.identifiant, "cell_id": a.cell_id}
                          for a in getattr(monde, "armees", ()) if a.identifiant in meneurs}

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
        for place, tenue in sorted(self.famille.conseils.get(maison, {}).items()):
            if tenue["personne"] == individu.id:
                return {"id": place, "nom": self.regles["conseil"][place]["nom"]}
        return None

    def sante(self, individu) -> dict:
        if individu.mal is None:
            return {"etat": SANTE_BONNE, "nom": None, "dit": None, "depuis_jours": None}
        mal = self.regles["maux"][individu.mal]
        return {"etat": SANTE_MALADE, "nom": mal["nom"], "dit": mal["dit"],
                "depuis_jours": (self.tick - individu.mal_depuis) * _constantes.TICK_DURATION_DAYS}

    def chronique(self, maison) -> list:
        """Les faits de la maison, du plus récent au plus ancien."""
        faits = [fait for fait in reversed(self.famille.chronique) if fait["maison"] == maison]
        return [dict(fait) | {"date": _famille.date_de(fait["tick"]), "dit": dire_le_fait(self.famille, fait)}
                for fait in faits[:self.regles["vie"]["chronique_au_plus"]]]

    def regne(self, maison, chef) -> dict | None:
        """Depuis quand le chef gouverne, à quel titre et après qui ; None pour une maison sans chef."""
        if chef is None:
            return None
        regne = self.famille.regnes.get(maison, {"depuis": None, "titre": _vie.FONDATEUR, "avant": None})
        noms = self.regles["titres_du_regne"] | self.regles["titres"]
        return {"depuis": None if regne["depuis"] is None else _famille.date_de(regne["depuis"]),
                "titre": regne["titre"], "titre_nom": noms[regne["titre"]][chef.sexe], "avant": regne["avant"]}

    def conseil(self, maison) -> list:
        """Les charges : qui les tient et depuis quand, ce qu'elles rapportent par mois et qui pourrait les prendre."""
        monde, titulaires = self.monde, _conseil.titulaires(self.monde, maison)
        disponibles, recettes = _conseil.libres(monde, maison), _gages.recettes_du_mois(monde, maison)
        places = []
        for place, fiche in self.regles["conseil"].items():
            reserve, tenant = self.jauges.points[fiche["reserve"]], titulaires.get(place)
            depuis = None if tenant is None else _famille.date_de(self.famille.conseils[maison][place]["depuis"])
            places.append({
                "place": place, "nom": fiche["nom"], "dit": fiche["dit"], "reserve": fiche["reserve"],
                "reserve_nom": reserve["nom"], "domaine": reserve["domaine"],
                "personne": None if tenant is None else tenant.id, "depuis": depuis,
                "par_mois": 0.0 if tenant is None else _conseil.rapporte(monde, tenant, place, self.jauges),
                "gages": 0.0 if tenant is None else _gages.gages(monde, tenant, place, recettes),
                "reprise_dans_jours": _conseil.reprise_dans_jours(monde, maison, place),
                "candidats": [{"personne": self.fiche(p), "par_mois": _conseil.rapporte(monde, p, place, self.jauges),
                               "gages": _gages.gages(monde, p, place, recettes), "refus": _conseil.refus(monde, maison, place, p.id)}
                              for p in _conseil.candidats(monde, maison, place, self.jauges, disponibles)]})
        return places

    def tuteurs(self, maison) -> list:
        au_plus = self.regles["education"]["tuteurs_proposes"]
        return [{"personne": self.personne(p.id), "eleves": eleves, "refus": None}
                for p, eleves in _gestes.tuteurs_possibles(self.monde, maison, self.jauges)[:au_plus]]

    def personne(self, identifiant) -> dict:
        return self.fiche(self.personne_connue(identifiant))

    def fiche(self, p) -> dict:
        """Une personne servie : une du monde, ou un petit parti qui n'y est pas encore."""
        valeur, source = self._sources(p.id)
        datee = p.mort != _famille.MORT_SANS_DATE
        mort = None if p.mort is None else {"date": _famille.date_de(p.mort) if datee else None, "cause": p.cause,
                                            "cause_nom": dire_la_cause(p.cause, p.sexe)}
        return {
            "id": p.id, "nom": p.nom, "maison": p.maison, "maison_nom": self.nom_de_maison(p.maison), "sexe": p.sexe,
            "vivante": p.mort is None, "age": _famille.age(p, self.tick) if datee else None,
            "naissance": {"valeur": valeur, "precision": p.precision, "date": _famille.date_de(p.naissance)},
            "mort": mort, "pere": p.pere, "mere": p.mere, "conjoints": list(p.conjoints),
            "enfants": list(self.enfants.get(p.id, ())),
            "traits": [{"id": t, "nom": self.regles["traits"][t]["noms"][p.sexe], "dit": self.regles["traits"][t]["dit"]}
                       for t in p.traits],
            "competences": _famille.competences(p, self.tick, self.jauges),
            "sante": self.sante(p),
            "charge": self.charge(p), "en_campagne": self.campagnes.get(p.id), "tuteur": p.tuteur, "enceinte": p.terme is not None, "origine": p.origine,
            "source": source,
        }

    def dot_dite(self, maison, donneur, dot) -> dict:
        """`dit` d'une dot, et, pour une terre, les `rangs` des lieux qu'elle désigne, nommés."""
        if _mariage.TERRE not in dot:
            return {"dit": dire_la_dot(dot)}
        cid = dot[_mariage.TERRE]
        rangs = _foncier.lot_d_une_dot(self.monde, self.par_id[donneur], cid)
        releve = Releve(self.monde, maison, self.noms, self.pays)
        return {"dit": releve.terres(cid, rangs) if rangs else dire_la_dot(dot), "rangs": list(rangs)}

    def demandes(self, maison) -> list:
        """Les demandes en mariage que la maison a reçues ou envoyées et qui attendent."""
        regles, personnes = self.regles["mariage"], self.famille.personnes
        lues = []
        for d in self.famille.demandes:
            if d.etat != EN_ATTENTE or maison not in (d.de, d.a):
                continue
            sujet, parti = personnes[d.personne], personnes[d.parti]
            donneur = (sujet if sujet.sexe == _famille.FEMME else parti).maison
            lues.append({
                "identifiant": d.identifiant, "recue": d.a == maison, "de": d.de, "de_nom": self.nom_de_maison(d.de),
                "a": d.a, "a_nom": self.nom_de_maison(d.a), "personne": self.fiche(sujet), "parti": self.fiche(parti),
                "dot": None if d.dot is None else {**d.dot, "donnee_par": donneur, **self.dot_dite(maison, donneur, d.dot)},
                "date": _famille.date_de(d.tick),
                "jours": max(0, regles["jours_pour_repondre"] - (self.tick - d.tick) * _constantes.TICK_DURATION_DAYS)})
        return lues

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
    # Un chef de vassal qui siège se lit avec les siens.
    proches.update(p.id for p in _conseil.titulaires(monde, maison).values())
    regne = lecture.regne(maison, chef)
    if regne is not None and regne["avant"] is not None:
        proches.add(regne["avant"])
    succession, contestation = _succession_a_venir(lecture, maison), _contestation(lecture, maison)
    if succession is not None:
        # Qui hériterait d'une terre ou la réclamerait se lit avec les siens, où qu'il vive.
        proches.update(t["personne"] for t in succession["terres"])
        if succession["contestation"] is not None:
            proches.add(succession["contestation"]["personne"])
    if contestation is not None:
        proches.add(contestation["personne"])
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
        "conseil": lecture.conseil(maison),
        "competences": dict(regles["competences"]["noms"]),
        "personnes": [lecture.personne(i) for i in sorted(proches)],
        "regne": regne, "chronique": lecture.chronique(maison), "tuteurs": lecture.tuteurs(maison),
        "demandes": lecture.demandes(maison), "absents": absents,
        "succession": succession, "lois": _lois(lecture, maison), "contestation": contestation,
        "apanage": _apanage(lecture, maison),
    }


def _succession_a_venir(lecture, maison) -> dict | None:
    """Ce que donnerait aujourd'hui la mort du chef (`heritage.prevoir`), les noms en plus."""
    suite = _heritage.prevoir(lecture.monde, maison)
    if suite is None:
        return None
    heritier, titre = suite["heritier"], suite["titre"]
    sexe = _famille.HOMME if heritier is None else lecture.famille.personnes[heritier].sexe
    noms = lecture.regles["titres_du_regne"] | lecture.regles["titres"]
    releve = Releve(lecture.monde, maison, lecture.noms, lecture.pays) if suite["terres"] else None
    contestation = suite["contestation"]
    return {
        "heritier": heritier, "titre": titre, "titre_nom": noms[titre][sexe], "droit": suite["droit"],
        "terres": [{"personne": qui, "maison": ou, "cell_id": t.cell_id, "rangs": list(t.rangs),
                    "nom": releve.terres(t.cell_id, t.rangs), "habitants": t.habitants, "pourquoi": pourquoi}
                   for qui, ou, t, pourquoi in suite["terres"]],
        "contestation": None if contestation is None else {"personne": contestation[0], "chance": contestation[1]}}


def _lois(lecture, maison) -> list:
    """Les lois que la maison pourrait se donner, leur prix et leur refus ; aucune pour une institution."""
    if lecture.par_id[maison].sorte == _famille.INSTITUTION:
        return []
    chiffres = _heritage.regles()["changer_la_loi"]
    return [{"id": loi, "nom": lecture.regles["lois"][loi]["nom"], "dit": lecture.regles["lois"][loi]["dit"],
             "cout": {_heritage.PLUME: chiffres["plume"]}, "droit": chiffres["droit"],
             "refus": _gestes.refus_de_changer_la_loi(lecture.monde, maison, loi)}
            for loi in _heritage.LOIS_A_CHOISIR]


def _contestation(lecture, maison) -> dict | None:
    pretendant = _heritage.contestation_de(lecture.monde, maison)
    if pretendant is None:
        return None
    return {"personne": pretendant.id, "depuis": _famille.date_de(lecture.famille.contestations[maison]["depuis"])}


def _apanage(lecture, maison) -> dict | None:
    """De qui la maison tient sa terre en apanage, ou None."""
    apanage = lecture.famille.apanages.get(maison)
    if apanage is None:
        return None
    return {"tronc": apanage["tronc"], "tronc_nom": lecture.nom_de_maison(apanage["tronc"])}


def _pesee(examen, maison, sujet, parti, dot) -> dict:
    """`accepterait`, `total` et `raisons` de la maison du parti ; un petit seigneur accepte sans peser."""
    if parti.id.startswith(_mariage.PETIT):
        return {"accepterait": True, "total": 0.0, "raisons": []}
    demande = _famille.DemandeDeMariage(-1, maison, parti.maison, sujet.id, parti.id, dot, examen.tick)
    pesee = _mariage.peser(examen.monde, examen.lecture, demande, examen)
    return {"accepterait": pesee["accepte"], "total": pesee["total"], "raisons": pesee["raisons"]}


def document_des_partis(monde, maison, identifiant, noms=None, pays=None) -> dict:
    """`GET /famille/partis?maison=M&personne=P` : qui cette personne pourrait épouser, avec la dot de coutume et ce que
    l'autre maison en dirait ; les petits partis à la fin."""
    lecture = _Lecture(monde, noms, pays)
    if maison not in lecture.par_id:
        raise MaisonInconnue(maison)
    individu = lecture.personne_connue(identifiant)
    examen = _mariage.Examen(monde)
    partis = []
    for parti in (*_mariage.partis(monde, maison, individu, examen), *_mariage.petits_partis(examen, maison, individu)):
        dot, offre = None, None
        if not parti.id.startswith(_mariage.PETIT):
            donneur = (individu if individu.sexe == _famille.FEMME else parti).maison
            coutume = examen.coutume(donneur)
            dot = {"donnee_par": donneur, "florins": coutume}
            offre = None if coutume is None else {_mariage.FLORINS: coutume}
        refus = _mariage.verifier_proposition(monde, maison, identifiant, parti.id, offre, examen)[0]
        partis.append({"personne": lecture.fiche(parti), "dot": dot, **_pesee(examen, maison, individu, parti, offre),
                       "refus": refus})
    return {
        "maison": maison, "personne": identifiant, **lecture.entete(), "refus": _mariage.refus(monde, maison, individu),
        "partis": partis,
    }


def document_du_devis(monde, maison, identifiant, parti, dot, noms=None, pays=None) -> dict:
    """`GET /famille/devis?maison=M&personne=P&parti=Q[&florins=n|&grain_kg=n|&cell=c]` : la proposition composée, jugée et
    pesée comme son dépôt."""
    lecture = _Lecture(monde, noms, pays)
    if maison not in lecture.par_id:
        raise MaisonInconnue(maison)
    individu, examen = lecture.personne_connue(identifiant), _mariage.Examen(monde)
    if parti.startswith(_mariage.PETIT):
        conjoint = next((p for p in _mariage.petits_partis(examen, maison, individu) if p.id == parti), None)
    else:
        conjoint = lecture.personne_connue(parti)
    refus = _mariage.verifier_proposition(monde, maison, identifiant, parti, dot, examen)[0]
    devis = {"maison": maison, "personne": identifiant, "parti": parti, **lecture.entete(), "refus": refus,
             "donnee_par": None, "dot": dot, "accepterait": False, "total": 0.0, "raisons": [], "terres": [],
             "florins_au_plus": 0, "grain_kg_au_plus": 0.0}
    if conjoint is None or conjoint.sexe == individu.sexe:
        return devis
    epouse, epoux = (individu, conjoint) if individu.sexe == _famille.FEMME else (conjoint, individu)
    # Une dot mal formée se refuse et ne se pèse pas.
    if refus is None or _mariage.dot_bien_formee(monde, dot):
        devis |= _pesee(examen, maison, individu, conjoint, dot)
    if not parti.startswith(_mariage.PETIT):
        from sim.intentions import grain_libre_de, pieces_libres

        donneur, receveur = epouse.maison, epoux.maison
        releve = Releve(monde, maison, lecture.noms, lecture.pays)
        terres = [(cid, _foncier.lot_d_une_dot(monde, examen.par_id[donneur], cid))
                  for cid in _mariage.terres_a_donner(examen, donneur, receveur)]
        devis |= {
            "donnee_par": donneur,
            "terres": [{"cell_id": cid, "rangs": list(rangs), "nom": releve.terres(cid, rangs)} for cid, rangs in terres],
            "florins_au_plus": int(max(0.0, pieces_libres(monde, donneur))),
            "grain_kg_au_plus": max(0.0, grain_libre_de(monde, donneur))}
    return devis
