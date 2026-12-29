"""Le capitaine devant une place : les ordres que l'IA donne dans un assaut (`sim/assaut.py`).

Pur, déterministe, sans aléa et sans mémoire : il ne lit que ce que la bataille sert, et les ordres en cours de ses
propres troupes. L'assaillant passe par ce qui est ouvert ; sinon il enfonce la porte la plus faible et escalade, par
vagues, les pans les moins gardés, sous le couvert de ses tireurs. Le défenseur garde les pans devant l'ennemi, porte
sa réserve où l'on monte, ferme les brèches de ses hommes, et se replie au château quand la ville est perdue. Les
seuils sont dans `[capitaine_d_assaut]` de `data/bataille.toml`.

Il ne mène que les troupes auxquelles le joueur n'a rien ordonné, et ne redonne pas un ordre identique à l'ordre en
cours.
"""
import math

from sim.bataille import (
    AVANCER, CHARGER, ENFONCER, ESCALADER, GARNIR, JOUEUR, SE_REPLIER, TENIR, TIREURS, TIRER, Ordre, tenir_dans)
from sim.place import DEDANS, DEHORS, MUR

_MOITIE = 0.5
_DEUX = 2
_ASSAILLANT = 0
# Un ordre de marche vers le même point, à tant de mètres près, ne se redonne pas.
_MEME_POINT_M = 12.0


def _ecart(a, b) -> float:
    return math.sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y))


def _du_point(t, point) -> float:
    return math.sqrt((t.x - point[0]) * (t.x - point[0]) + (t.y - point[1]) * (t.y - point[1]))


class _Plan:
    """Les ordres d'un camp en train de se décider."""

    def __init__(self, bataille, camp):
        self.bataille, self.assaut, self.place = bataille, bataille.assaut, bataille.assaut.place
        self.r = bataille.regles.capitaine_d_assaut
        self.ordres, self.pris = [], set()
        du_joueur = {ligne["troupe"] for ligne in bataille.ordres[bataille.lus:] if ligne["de"] == JOUEUR}
        self.siennes = [t for t in bataille.troupes if t.camp == camp and t.en_ordre]
        self.adverses = [t for t in bataille.troupes if t.camp != camp and t.en_ordre]
        self.miennes = [t for t in self.siennes if not t.du_joueur and t.identifiant not in du_joueur]
        self.force = sum(t.hommes for t in self.siennes)
        self.force_adverse = sum(t.hommes for t in self.adverses)
        # Ceux qui sont en déroute sur le champ peuvent se rallier : ils ne sont pas perdus.
        toutes = [t for t in bataille.troupes if t.camp == camp]
        self.perdus = 1.0 - sum(t.hommes for t in toutes) / sum(t.hommes_au_depart for t in toutes)
        # Vrai quand il ne reste que des tireurs, sans piéton en fuite qui puisse revenir.
        self.sans_pietons = not any(t.en_champ and t.hommes and t.arme != TIREURS for t in toutes)

    def libres(self) -> list:
        """Celles qui n'ont pas encore d'ordre à ce tour et ne sont pas au contact."""
        return [t for t in self.miennes if t.identifiant not in self.pris and not t.melee]

    def donner(self, t, ordre, cible=None, point=None, encore=False):
        """Inscrit l'ordre s'il change quelque chose à ce que la troupe fait, ou s'il faut le lui redire (`encore`)."""
        self.pris.add(t.identifiant)
        if (not encore and t.ordre == ordre and t.ocible == cible
                and (point is None or t.ox is not None and _au_meme_point((t.ox, t.oy), point))):
            return
        x, y = (None, None) if point is None else point
        self.ordres.append(Ordre(t.identifiant, ordre, x, y, cible=cible))

    def aller(self, t, noeud, encore=False):
        self.donner(t, AVANCER, point=self.place.noeuds[noeud], encore=encore)

    def garder(self, t):
        """Laisse la troupe à ce qu'elle fait."""
        self.pris.add(t.identifiant)

    def par_les_rues(self, t, noeud) -> float:
        """Le chemin d'une troupe de la ville à un nœud, à vol d'oiseau pour qui est dehors."""
        lieu = self.assaut.lieu_de(t)
        if lieu[0] == DEHORS:
            return _du_point(t, self.place.noeuds[noeud])
        return self.place.distance_dedans(lieu[1], lieu[-1], noeud)


def _au_meme_point(a, b) -> bool:
    return abs(a[0] - b[0]) < _MEME_POINT_M and abs(a[1] - b[1]) < _MEME_POINT_M


def ordres_d_assaut(bataille, camp) -> list:
    """Les ordres que le capitaine du camp `camp` (0 ou 1) donne à ses troupes à ce pas."""
    plan = _Plan(bataille, camp)
    if plan.miennes:
        (_assaillir if camp == _ASSAILLANT else _defendre)(plan)
    return plan.ordres


# --- Assaillir ----------------------------------------------------------------------------

def _assaillir(plan):
    assaut, r = plan.assaut, plan.r
    dedans = [t for t in plan.siennes if t.lieu == DEDANS]
    # Le repli ordonné ne se reprend pas. On renonce quand les pertes sont lourdes et que rien n'est ouvert, pas même un
    # bout de rempart où des siens ont pris pied, quand on n'a plus le nombre, ou quand il ne reste que des tireurs devant
    # des murs entiers.
    rien_d_ouvert = not dedans and not assaut.passages and not any(t.franchis for t in plan.siennes)
    renonce = (rien_d_ouvert and (plan.perdus > r["renonce_si_pertes"] or plan.sans_pietons)
               or plan.force < plan.force_adverse and (plan.perdus > r["renonce_au_plus_tard"] or plan.sans_pietons))
    if renonce or any(t.ordre == SE_REPLIER for t in plan.miennes):
        for t in plan.miennes:
            plan.donner(t, SE_REPLIER)
        return
    if dedans:
        _prendre_la_ville(plan, dedans)
    if assaut.passages:
        _entrer(plan)
    if assaut.muree:
        _forcer_les_murs(plan)
    _tireurs_dehors(plan)


def _entrer(plan):
    """La ville est ouverte : l'infanterie de dehors se répartit entre les passages, d'après leur largeur, leur
    éloignement et ceux qui y sont déjà. Ce que les passages ne prennent pas reste aux échelles. Sans plus un piéton, ce
    sont les tireurs qui entrent."""
    assaut, place, r = plan.assaut, plan.place, plan.r
    passages = [p for p in assaut.passages if _loin(p.dehors, assaut.camp) <= r["secteur_m"]] or assaut.passages
    charges = dict.fromkeys(range(len(passages)), 0)
    libres = []
    for t in plan.siennes:
        if t.lieu != DEHORS or t.arme == TIREURS and not plan.sans_pietons:
            continue
        # Qui s'est arrêté dehors derrière l'un des siens attend qu'on le renvoie : le passage a pu se libérer.
        vers = next((k for k, p in enumerate(passages) if t.ordre == AVANCER and t.route != [] and _au_meme_point((t.ox, t.oy), place.noeuds[p.noeud])), None)
        if vers is not None:
            charges[vers] += t.hommes
            plan.pris.add(t.identifiant)
        elif t.echelles and t.franchis:
            plan.pris.add(t.identifiant)
        elif t in plan.miennes and t.identifiant not in plan.pris and not t.melee:
            libres.append(t)
    for t in libres:
        choix = []
        for k, p in enumerate(passages):
            place_prise = charges[k] / (p.largeur * r["hommes_par_metre_ouvert"])
            if place_prise < 1:
                choix.append((place_prise + _du_point(t, p.dehors) / r["detour_qui_double_m"], k))
        if not choix:
            return
        k = min(choix)[1]
        charges[k] += t.hommes
        plan.aller(t, passages[k].noeud, encore=t.route == [])


def _prendre_la_ville(plan, dedans):
    """Dans les rues : l'ennemi en vue, puis une porte à ouvrir aux siens, puis l'ennemi le plus proche par les rues,
    la place, et la porte du château."""
    assaut, place, bataille, r = plan.assaut, plan.place, plan.bataille, plan.r
    dans_les_rues = [e for e in plan.adverses if e.lieu == DEDANS and not (assaut.chateau_clos() and assaut.au_chateau(e))]
    # Qui charge derrière un des siens à l'arrêt n'y arrivera pas : il ne compte pas, et on lui redonne un ordre.
    chargent = {t.identifiant for t in dedans if t.ordre == CHARGER and (t.melee or t.route != [])}
    vises = {}
    for t in dedans:
        if t.identifiant in chargent:
            vises[t.ocible] = vises.get(t.ocible, 0) + 1
    fermees = [p for p in assaut.portes_de_la_ville() if assaut.portes[p.rang] > 0 and not assaut.ouvertes[p.rang]]
    dehors = any(t.lieu == DEHORS and t.arme != TIREURS for t in plan.siennes)
    ouvreuse = any(t.ordre == AVANCER and t.route and any(_au_meme_point((t.ox, t.oy), place.noeuds[p.noeud]) for p in fermees) for t in dedans)
    # La plus proche du cœur le garde ; les autres vont où l'on se bat encore.
    gardienne = min((t for t in dedans if not t.melee and t.arme != TIREURS),
                    key=lambda t: (_du_point(t, place.noeuds[place.coeur]), t.identifiant), default=None)
    if gardienne in plan.miennes and (assaut.coeur_tenu_s or not dans_les_rues):
        plan.aller(gardienne, place.coeur)
    sur_la_place = any(_du_point(t, place.noeuds[place.coeur]) < place.demi_place for t in dedans)
    au_chateau = sum(1 for t in dedans if t.ordre == ENFONCER)
    au_chateau = r["troupes_au_chateau"] - au_chateau if assaut.chateau_clos() and any(assaut.au_chateau(e) for e in plan.adverses) else 0
    # Le plus près de l'ennemi choisit d'abord : c'est lui qui a la rue libre.
    for t in sorted((t for t in plan.libres() if t.lieu == DEDANS),
                    key=lambda t: (min((_ecart(t, e) for e in dans_les_rues), default=0.0), t.identifiant)):
        if t.identifiant in chargent and bataille.troupes[t.ocible].en_ordre:
            plan.garder(t)
            continue
        en_vue = [(_ecart(t, e), e.identifiant) for e in dans_les_rues
                  if vises.get(e.identifiant, 0) < r["contre_une_troupe"] and assaut.se_voient(t, e)]
        en_vue += [(_ecart(t, e), e.identifiant) for e in plan.adverses if e.lieu == MUR and t.voie in assaut.couloirs[e.pan]]
        if en_vue and min(en_vue)[0] < r["charge_en_vue_m"]:
            if t.arme == TIREURS:
                plan.donner(t, TIRER, cible=min(en_vue)[1])
                continue
            cible = min(en_vue)[1]
            vises[cible] = vises.get(cible, 0) + 1
            plan.donner(t, CHARGER, cible=cible)
            continue
        if fermees and dehors and not ouvreuse and not assaut.passages and t.arme != TIREURS:
            ouvreuse = True
            plan.aller(t, min(fermees, key=lambda p: (plan.par_les_rues(t, p.noeud), p.rang)).noeud)
            continue
        if t.ordre == AVANCER and t.route and fermees and any(_au_meme_point((t.ox, t.oy), place.noeuds[p.noeud]) for p in fermees):
            plan.garder(t)
            continue
        proches = [(_ecart(t, e), e.identifiant) for e in dans_les_rues if vises.get(e.identifiant, 0) < r["contre_une_troupe"]]
        if proches and t.arme != TIREURS and (assaut.coeur_tenu_s or sur_la_place):
            cible = min(proches)[1]
            vises[cible] = vises.get(cible, 0) + 1
            plan.donner(t, CHARGER, cible=cible)
        elif assaut.coeur_tenu_s and t.arme != TIREURS and (t.ordre == ENFONCER or au_chateau > 0):
            au_chateau -= t.ordre != ENFONCER
            plan.donner(t, ENFONCER, cible=place.porte_du_chateau.rang)
        elif not assaut.coeur_tenu_s or t.arme == TIREURS:
            plan.aller(t, place.coeur)
        else:
            _vers_les_murs(plan, t)


def _vers_les_murs(plan, t):
    """La place est prise : on va prendre à revers ceux qui tiennent encore un pan, sinon on la garde."""
    restent = [(_ecart(t, e), e.identifiant) for e in plan.adverses if e.lieu == MUR]
    if restent:
        plan.donner(t, CHARGER, cible=min(restent)[1])
    else:
        plan.aller(t, plan.place.coeur)


def _garde_des_pans(plan) -> dict:
    """Par pan, les hommes en ordre qu'on y voit."""
    garde = {}
    for e in (plan.adverses if plan.siennes[0].camp == _ASSAILLANT else plan.siennes):
        if e.lieu == MUR:
            garde[e.pan] = garde.get(e.pan, 0) + e.hommes
    return garde


def _forcer_les_murs(plan):
    """Rien n'est ouvert : le bélier à la porte la plus faible, les échelles aux pans les moins gardés, une réserve."""
    assaut, place, r = plan.assaut, plan.place, plan.r
    garde = _garde_des_pans(plan)
    fantassins = [t for t in plan.libres() if t.lieu == DEHORS and t.arme != TIREURS]
    if not fantassins:
        return
    a_l_ouvrage = 0
    portes = [p for p in assaut.portes_de_la_ville()
              if assaut.portes[p.rang] > 0 and _loin(p.dehors, assaut.camp) <= r["secteur_m"]]
    enfoncees = {t.ocible for t in plan.siennes if t.ordre == ENFONCER}
    beliers = max(1, assaut.beliers)
    for t in fantassins:
        if t.ordre == ENFONCER:
            plan.garder(t)
            a_l_ouvrage += 1
    while portes and len(enfoncees) < min(beliers, len(portes)):
        libres = [t for t in fantassins if t.identifiant not in plan.pris and t.ordre != ESCALADER]
        if not libres:
            break
        def valeur(p):
            pans = place.portes[p.rang].pans
            return (assaut.tenue_d_une_porte(p.rang) + sum(garde.get(k, 0) for k in pans) / r["hommes_qui_doublent_une_porte"]
                    + _loin(p.dehors, assaut.camp) / r["detour_qui_double_m"], p.rang)
        porte = min((p for p in portes if p.rang not in enfoncees), key=valeur)
        t = min(libres, key=lambda t: (_du_point(t, porte.dehors), t.identifiant))
        enfoncees.add(porte.rang)
        plan.donner(t, ENFONCER, cible=porte.rang)
        a_l_ouvrage += 1
    # Les échelles : on remplit les pans choisis, le reste attend derrière les tireurs.
    en_place, montent = {}, 0
    for t in plan.siennes:
        if t.ordre == ESCALADER:
            en_place[t.ocible] = en_place.get(t.ocible, 0) + 1
            montent += 1
    for t in fantassins:
        if t.ordre == ESCALADER:
            plan.garder(t)
    # Une troupe qui faiblit au pied du mur appelle la suivante avant de rompre.
    faiblissent = sum(1 for t in plan.siennes if t.ordre == ESCALADER and t.peur > r["peur_qui_appelle"])
    voulues = max(1, int(len(fantassins) * r["part_a_l_echelle"])) - montent + faiblissent
    choix, attaques = _pans_a_escalader(plan, garde), [place.pans[k].milieu for k in en_place] + [place.portes[k].seuil for k in enfoncees]
    for t in sorted((t for t in fantassins if t.identifiant not in plan.pris), key=lambda t: (t.reserve, t.identifiant)):
        pan = _pan_suivant(plan, choix, en_place, attaques) if voulues > 0 else None
        if pan is None or not assaut.echelles and not assaut.au_pied[pan.rang]:
            _attendre(plan, t)
            continue
        if pan.rang not in en_place:
            attaques.append(pan.milieu)
        en_place[pan.rang] = en_place.get(pan.rang, 0) + 1
        voulues -= 1
        plan.donner(t, ESCALADER, cible=pan.rang)


def _loin(a, b) -> float:
    return math.sqrt((a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]))


def _capacite(plan, pan) -> int:
    return max(1, int(pan.longueur / plan.assaut.r["front_au_mur_m"]))


def _pan_suivant(plan, choix, en_place, attaques):
    """Le pan où dresser les échelles suivantes : on finit de remplir celui qu'on attaque, puis on en prend un autre, loin
    des points déjà attaqués, pour que la garnison ait à se partager. None quand tous sont pleins."""
    r = plan.r
    libres = [(valeur, p) for valeur, _rang, p in choix if en_place.get(p.rang, 0) < _capacite(plan, p)]
    entames = [(valeur, p.rang, p) for valeur, p in libres if en_place.get(p.rang)]
    if entames:
        return min(entames)[-1]
    def serre(p):
        return sum(max(0.0, 1.0 - _loin(p.milieu, a) / r["ecart_des_attaques_m"]) for a in attaques)
    return min(((valeur + serre(p), p.rang, p) for valeur, p in libres), default=(None,))[-1]


def _pans_a_escalader(plan, garde) -> list:
    """`[(valeur, rang, pan), …]` des pans abordables, du plus facile au plus dur : sa garde par mètre, ses tours, son
    éloignement du camp."""
    assaut, r = plan.assaut, plan.r
    choix = []
    for pan in plan.place.pans:
        if not pan.abordable or assaut.pans[pan.rang] <= 0:
            continue
        loin = _loin(pan.milieu, assaut.camp)
        if loin > r["secteur_m"]:
            continue
        valeur = (garde.get(pan.rang, 0) / pan.longueur + pan.tours * assaut.r["avantage_d_une_tour"] + loin / r["detour_qui_double_m"]
                  + max(0.0, pan.pente))
        choix.append((valeur, pan.rang, pan))
    return sorted(choix)


def _attendre(plan, t):
    """La réserve suit à distance, devant le côté choisi, chacune à sa place dans la ligne."""
    pan = plan.place.pans[plan.assaut.cote]
    if t.ordre == AVANCER and t.route:
        plan.garder(t)
        return
    dx, dy = t.x - pan.milieu[0], t.y - pan.milieu[1]
    recul, travers = dx * pan.nx + dy * pan.ny, tenir_dans(dy * pan.nx - dx * pan.ny, plan.r["ligne_de_reserve_m"])
    loin = plan.r["reserve_au_mur_m"]
    if abs(recul - loin) < _DEUX * _MEME_POINT_M:
        plan.donner(t, TENIR)
    else:
        plan.donner(t, AVANCER, point=(pan.milieu[0] + pan.nx * loin - pan.ny * travers, pan.milieu[1] + pan.ny * loin + pan.nx * travers))


def _tireurs_dehors(plan):
    """Les tireurs vont à portée des pans qu'on escalade ou de la porte qu'on enfonce, et visent ceux qui les gardent."""
    assaut, place, r = plan.assaut, plan.place, plan.r
    vises = [place.pans[t.ocible] for t in plan.siennes if t.ordre == ESCALADER]
    vises += [place.pans[k] for t in plan.siennes if t.ordre == ENFONCER and t.lieu == DEHORS for k in place.portes[t.ocible].pans]
    vises += [place.pans[o.cible] for o in plan.ordres if o.ordre == ESCALADER]
    vises += [place.pans[k] for o in plan.ordres if o.ordre == ENFONCER and not place.portes[o.cible].chateau for k in place.portes[o.cible].pans]
    if not vises:
        vises = [place.pans[assaut.cote]]
    vises = list({p.rang: p for p in vises}.values())
    sur_les_pans = {}
    for e in plan.adverses:
        if e.lieu == MUR:
            sur_les_pans.setdefault(e.pan, []).append(e)
    postes = {}
    for t in plan.libres():
        if t.lieu != DEHORS or t.arme != TIREURS:
            continue
        if assaut.passages and assaut.coeur_tenu_s:
            # La ville est entamée : les tireurs suivent.
            plan.aller(t, place.coeur)
            continue
        if t.traits <= 0:
            _attendre(plan, t)
            continue
        pan = min(vises, key=lambda p: (postes.get(p.rang, 0), _loin(p.milieu, (t.x, t.y)), p.rang))
        rang = postes[pan.rang] = postes.get(pan.rang, 0) + 1
        portee = plan.bataille.regles.tir["portee_m"] * plan.assaut.r["tir_a_la_part_de_portee"]
        proches = [e for e in sur_les_pans.get(pan.rang, ()) if _ecart(t, e) <= portee + _MEME_POINT_M]
        if proches:
            plan.donner(t, TIRER, cible=min(proches, key=lambda e: (_ecart(t, e), e.identifiant)).identifiant)
            continue
        # Côte à côte devant le pan, à portée.
        u = rang // _DEUX * r["ecart_des_tireurs_m"] * (1.0 if rang % _DEUX else -1.0)
        point = (pan.milieu[0] + pan.nx * portee - pan.ny * u, pan.milieu[1] + pan.ny * portee + pan.nx * u)
        if _du_point(t, point) > _MEME_POINT_M:
            plan.donner(t, AVANCER, point=point)
        else:
            plan.donner(t, TIRER)


# --- Défendre -------------------------------------------------------------------------------

def _defendre(plan):
    assaut, place, r = plan.assaut, plan.place, plan.r
    dedans = [e for e in plan.adverses if e.lieu == DEDANS]
    force_dedans = sum(e.hommes for e in dedans)
    clos = assaut.chateau_clos()
    if clos:
        # La garde du château n'en sort pas, quoi qu'il arrive à la ville.
        for t in plan.miennes:
            if t.identifiant == assaut.garde:
                plan.garder(t)
    if clos and (force_dedans > r["repli_au_chateau"] * plan.force or any(t.ordre == SE_REPLIER for t in plan.miennes)):
        for t in plan.libres():
            plan.donner(t, SE_REPLIER)
        return
    for t in plan.libres():
        # Nul ne suit l'ennemi dans la campagne : qui est sorti derrière lui rentre.
        if t.lieu == DEHORS:
            plan.aller(t, place.coeur)
    menaces = _menaces(plan)
    if not dedans and not assaut.passages:
        # Le guet reste à son poste tant que nul n'est entré : l'ennemi peut venir de partout.
        for t in plan.miennes:
            if t.identifiant in assaut.guet and t.lieu == MUR:
                plan.garder(t)
    # Contre qui est entré : la réserve, et les gardes des pans que rien ne menace.
    reserve = [t for t in plan.libres() if t.lieu == DEDANS or t.lieu == MUR and not menaces.get(t.pan)]
    # Les brèches et les portes ouvertes d'abord, de ceux qui sont le plus près : deux troupes derrière chacune.
    a_fermer = list(assaut.passages)
    a_fermer += [p for p in assaut.portes_de_la_ville()
                 if 0 < assaut.portes[p.rang] < r["porte_a_garder"] and not assaut.ouvertes[p.rang]]
    if not assaut.muree:
        # Une ville ouverte ne se garde pas partout : aux entrées devant lesquelles l'ennemi se présente.
        a_fermer = [p for p in a_fermer if any(e.lieu == DEHORS and _du_point(e, p.dehors) < r["entree_menacee_m"] for e in plan.adverses)]
        a_fermer.sort(key=lambda p: (min(_du_point(e, p.dehors) for e in plan.adverses), p.genre, p.rang))
        a_fermer = a_fermer[:max(1, len(plan.siennes) // r["par_passage"])]
    if dedans:
        _contre_attaquer(plan, reserve, dedans)
    for p in a_fermer:
        deja = [t for t in plan.siennes if t.lieu == DEDANS and _du_point(t, place.noeuds[p.noeud]) < r["pres_du_passage_m"]
                or t.ordre == AVANCER and t.ox is not None and _au_meme_point((t.ox, t.oy), place.noeuds[p.noeud])]
        for t in deja:
            plan.garder(t)
        manque = r["par_passage"] - len(deja)
        libres = [t for t in plan.libres() if t.arme != TIREURS and (t.lieu == DEDANS or not menaces.get(t.pan))]
        libres.sort(key=lambda t: (plan.par_les_rues(t, p.noeud), t.identifiant))
        for t in libres[:max(0, manque)]:
            plan.aller(t, p.noeud)
    if assaut.muree:
        _tenir_les_murs(plan, menaces)
    for t in plan.libres():
        if t.ordre == CHARGER and plan.bataille.troupes[t.ocible].lieu == DEHORS:
            plan.aller(t, place.coeur)


def _menaces(plan) -> dict:
    """Par pan, les ennemis à son pied ou tout près : les plus proches comptent entiers."""
    r, menaces = plan.r, {}
    loin, pres = r["menace_a_m"], r["menace_entiere_m"]
    for e in plan.adverses:
        if e.lieu != DEHORS or e.arme == TIREURS:
            continue
        for pan in plan.place.pans:
            dx, dy = e.x - pan.pied[0], e.y - pan.pied[1]
            limite = loin + pan.longueur * _MOITIE
            if dx * dx + dy * dy < limite * limite:
                d = math.sqrt(dx * dx + dy * dy)
                part = 1.0 if d < pres else (limite - d) / (limite - pres) if limite > pres else 0.0
                menaces[pan.rang] = menaces.get(pan.rang, 0.0) + e.hommes * max(0.0, part)
    return menaces


def _contre_attaquer(plan, reserve, dedans):
    """La réserve tombe sur ceux qui sont entrés, tant qu'elle n'y va pas à un contre trop."""
    r, assaut, place = plan.r, plan.assaut, plan.place
    for t in reserve:
        if t.identifiant in plan.pris:
            continue
        cible = min(dedans, key=lambda e: (_ecart(t, e), e.identifiant))
        distance = _ecart(t, cible)
        if t.arme == TIREURS:
            if t.lieu == DEDANS:
                if assaut.se_voient(t, cible) or distance > r["charge_en_vue_m"]:
                    plan.donner(t, TENIR)
                else:
                    plan.aller(t, place.refuge)
            continue
        autour = sum(e.hommes for e in dedans if _ecart(e, cible) < r["charge_en_vue_m"])
        notres = sum(a.hommes for a in reserve if a.arme != TIREURS and _ecart(a, cible) < r["charge_en_vue_m"] + distance)
        if notres >= r["contre_attaque_a"] * autour:
            plan.donner(t, CHARGER, cible=cible.identifiant)
        elif t.lieu == DEDANS:
            if distance > r["charge_en_vue_m"]:
                plan.aller(t, place.coeur)
            else:
                plan.donner(t, TENIR)


def _tenir_les_murs(plan, menaces):
    """Porte la réserve, puis les gardes que rien ne menace, aux pans les plus menacés."""
    r, assaut, place = plan.r, plan.assaut, plan.place
    garde, attendus = {}, {}
    for t in plan.siennes:
        if t.ordre == GARNIR and t.ocible is not None:
            attendus[t.ocible] = attendus.get(t.ocible, 0) + t.hommes
        elif t.lieu == MUR:
            garde[t.pan] = garde.get(t.pan, 0) + t.hommes
    besoins = []
    for rang, menace in menaces.items():
        if assaut.pans[rang] <= 0:
            continue
        manque = menace / r["assaillants_par_garde"] - garde.get(rang, 0) - attendus.get(rang, 0)
        if manque > 0:
            besoins.append((-manque, rang))
    for _manque, rang in sorted(besoins):
        pan = place.pans[rang]
        libres = [t for t in plan.libres() if not t.route and (t.lieu == DEDANS and t.arme != TIREURS or t.lieu == MUR and not menaces.get(t.pan))]
        if not libres:
            break
        t = min(libres, key=lambda t: (_du_point(t, pan.milieu), t.identifiant))
        plan.donner(t, GARNIR, cible=rang)
