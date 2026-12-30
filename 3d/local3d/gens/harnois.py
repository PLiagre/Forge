"""Le harnois d'un homme d'armes à pied : les plates, le jupon, le camail et le bassinet à bec du cavalier, qui a mis pied à terre.

Les tôles et l'étoffe se dessinent dans `cavalier.py`. Ici, ce qu'il en garde à pied, ce que sa peau y perd (ce qu'une tôle couvre n'existe
pas), et de quoi le dessiner de loin, plates comprises.
"""

from __future__ import annotations

import numpy as np

import armes
import cavalier
import corps
import gestes
from tenues import ACIER, BRAS, CUIR, DOIGTS, EPAULE, LAITON, LIVREE, LONG_DU_BRAS, MAILLES, POIGNET, SECONDE


class Souple(cavalier.Gendarme):
    """Son jupon, son camail, ses mailles et ses gants, en champ."""

    def __init__(self, fiche):
        super().__init__(fiche)
        self.sans_manches, self.libre = (LIVREE, SECONDE, LAITON), (0.13, 0.21)


def liste(q):
    return [x for x in (q if isinstance(q, list) else [q]) if x.faces]


def soleret_de_pieton(q):
    """Le soleret d'un homme qui marche : la pointe courte, et des lames qui plient avec les orteils."""
    orteils = float(gestes.REPOS["LeftToeBase"][1])
    for k, p in enumerate(q.points):
        x, y, z = p
        part = float(np.clip((orteils + 0.028 - y) / 0.056, 0, 1))
        q.poids[k] = [("LeftFoot", 1 - part), ("LeftToeBase", part)]
        q.points[k] = np.array([x, y if y > orteils else orteils + (y - orteils) * 0.74, z])
    return q


def casque(n):
    return liste(cavalier.bassinet(n))


def plates(n):
    """Ses tôles et sa ceinture, à ce niveau de détail. `habille` : de loin, elles se fondent dans son corps."""
    r = liste(cavalier.ceinture_de_plaques(n))
    for f in (cavalier.spalliere, cavalier.brassard, cavalier.gantelet, cavalier.cuissard, cavalier.jambiere):
        for q in liste(f(n)):
            if q.nom != "éperon":
                q = soleret_de_pieton(q) if q.nom == "soleret" else q
                r += [q, cavalier.miroir(q)]
    for q in r:
        q.habille = True
    return r


def decouvrir(h, p, f):
    """La peau sans ce que les tôles couvrent, ni le haut du camail, qui est dans le bassinet, ni le poignet, dans sa manchette."""
    nor = corps.normales(p, np.concatenate([f[:, :3], f[:, [0, 2, 3]]]))
    os_ = np.array(gestes.OS)[h.poids(p)[0][:, 0]]
    cache = cavalier.sous_le_dur(p, nor, os_, cavalier.arbres_du_dur(plates(0)), 0.055)
    cache |= p[:, 2] > 1.530
    s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]]) - POIGNET
    cache |= (np.abs(s @ DOIGTS + 0.045) < 0.066) & (np.linalg.norm(np.cross(s, DOIGTS), axis=1) < 0.07)
    cache = cavalier.retrecir(cache, f, 3)
    return cavalier.compacter(p, f[~cache[f].all(1)])


def tendre(p, t, os_, poids, matiere):
    """Les mailles de l'aisselle : elles tiennent au jupon d'un côté, au bord des tôles du bras de l'autre, et se partagent le chemin entre les
    deux. Sans cela leur bord libre pend hors du brassard dès que le bras se lève."""
    n = len(p)
    w = np.zeros((n, len(gestes.OS)))
    np.put_along_axis(w, os_, poids, 1)
    a = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1)
    a, combien = np.unique(a, axis=0, return_counts=True)
    au_bord = np.zeros(n, bool)
    au_bord[a[combien == 1]] = True
    s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]])
    t_ = (s - EPAULE) @ BRAS
    loin = np.linalg.norm(s - EPAULE - np.clip(t_, 0, LONG_DU_BRAS)[:, None] * BRAS, axis=1)
    ici = (matiere == MAILLES) & (t_ > -0.02) & (t_ < LONG_DU_BRAS - 0.02) & (loin < 0.10)
    tenus = ici & au_bord & (t_ > 0.015)
    for cote, la in (("Left", p[:, 0] > 0), ("Right", p[:, 0] < 0)):
        w[tenus & la] = np.eye(len(gestes.OS))[gestes.RANG[cote + "Arm"]]
    libres = ici & ~tenus
    a = np.concatenate([a, a[:, ::-1]])
    a = a[libres[a[:, 0]]]
    tient = 1 / np.maximum(np.linalg.norm(p[a[:, 0]] - p[a[:, 1]], axis=1), 0.003)
    total = np.bincount(a[:, 0], tient, n)
    libres &= total > 0
    for _ in range(120):
        moyen = np.zeros_like(w)
        np.add.at(moyen, a[:, 0], w[a[:, 1]] * tient[:, None])
        w[libres] = moyen[libres] / np.maximum(total[libres], 1e-9)[:, None]
    ordre = np.argsort(-w, 1)[:, :4]
    part = np.take_along_axis(w, ordre, 1)
    return ordre, part / part.sum(1, keepdims=True)


def a_retenir(h, points):
    """Les mains et l'ourlet découpé gardent leurs triangles."""
    matiere = h.champ(points, False)[1]
    return np.where(np.isin(matiere, (ACIER, CUIR)), 0.8, np.where(matiere == SECONDE, 0.55, np.where(matiere == LAITON, 0.4, 0.0)))


MEMBRES = {"bras": ("LeftArm", "LeftForeArm", "LeftHand"), "jambes": ("LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase")}


def arbres(tab, noms_d_os):
    """De quoi mesurer son premier niveau, plates comprises : le tronc, le bras gauche, la jambe gauche. `tab` : ses triangles."""
    os_ = np.array(noms_d_os)[tab["os"][:, 0, 0]]
    membre = np.full(len(os_), "tronc", dtype="<U6")
    for nom, ses_os in MEMBRES.items():
        membre[np.isin(os_, ses_os)] = nom
    membre[np.isin(os_, [o.replace("Left", "Right") for l in MEMBRES.values() for o in l])] = "droite"
    # L'ourlet du jupon pend des hanches, même s'il suit les cuisses.
    membre[(tab["piece"] < 0) & np.isin(tab["matiere_du_corps"], (LIVREE, SECONDE, LAITON))] = "tronc"
    return {nom: cavalier.arbre_de(tab["p"][tab["vetu"] & (membre == nom)]) for nom in ("tronc", *MEMBRES)}
