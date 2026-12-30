"""Les gestes de guerre : comment un homme de 1400 garde son rang, marche, charge, frappe, pare, tire, grimpe, fuit et tombe.

Tout se dit comme dans `gestes.py`, sur l'homme de référence : x vers la gauche du corps, y vers son dos, z vers le haut, en
mètres et en degrés. Un geste place d'abord le bassin, le dos et les pieds ; puis l'arme ; les mains viennent la tenir. L'écu, lui, suit
l'avant-bras gauche. Une arme absente d'un geste (l'homme qui fuit a tout jeté) n'est pas nommée dans sa pose : sa matrice est nulle.

`FAMILLES` donne, pour chaque façon d'être armé, le même jeu de gestes sous les mêmes noms.
"""

from __future__ import annotations

import json
import math
import struct

import numpy as np

import armes
import gestes
from gestes import OS, PAUME, RANG, REPOS, Pose, onde, repere, rx, ry, rz, unite

V = lambda *c: np.array(c, float)
ENNEMI = V(0, -1.0, -0.03)  # où regarde un homme qui se bat


# ---------- Doser ----------

def suite(t, *cles):
    """La valeur au temps t d'une suite de clés (temps, valeur) : une courbe douce qui passe par toutes et n'en dépasse aucune."""
    T = np.array([c[0] for c in cles], float)
    Y = np.array([np.atleast_1d(np.asarray(c[1], float)) for c in cles])
    if t <= T[0]:
        r = Y[0]
    elif t >= T[-1]:
        r = Y[-1]
    else:
        h = np.diff(T)
        d = np.diff(Y, axis=0) / h[:, None]
        m = np.zeros_like(Y)
        for i in range(1, len(T) - 1):
            meme = d[i - 1] * d[i] > 0
            a, b = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            with np.errstate(divide="ignore", invalid="ignore"):
                m[i] = np.where(meme, (a + b) / (a / np.where(meme, d[i - 1], 1) + b / np.where(meme, d[i], 1)), 0)
        i = min(int(np.searchsorted(T, t, side="right")) - 1, len(h) - 1)
        u = (t - T[i]) / h[i]
        r = (2 * u ** 3 - 3 * u ** 2 + 1) * Y[i] + (u ** 3 - 2 * u ** 2 + u) * h[i] * m[i] + (3 * u ** 2 - 2 * u ** 3) * Y[i + 1] + (u ** 3 - u ** 2) * h[i] * m[i + 1]
    return float(r[0]) if np.ndim(cles[0][1]) == 0 else r


def ronde(t, *cles):
    """La même, pour un geste qui boucle : la dernière clé rejoint la première."""
    t %= 1.0
    avant = [(c[0] - 1, c[1]) for c in cles[-2:]]
    apres = [(c[0] + 1, c[1]) for c in cles[:2]]
    return suite(t, *avant, *cles, *apres)


def tour_de(m):
    """L'axe et l'angle (radians) d'une rotation, en un seul vecteur."""
    c = np.clip((np.trace(m) - 1) / 2, -1, 1)
    a = math.acos(c)
    if a < 1e-6:
        return np.zeros(3)
    if a > math.pi - 1e-3:
        d = np.sqrt(np.maximum(np.diag(m) + 1, 0) / 2)
        k = int(d.argmax())
        axe = (m[:, k] + np.eye(3)[:, k]) / (2 * d[k])
        return unite(axe) * a
    return np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]]) / (2 * math.sin(a)) * a


def tourner_de(r):
    """La rotation d'un vecteur axe-angle."""
    a = float(np.linalg.norm(r))
    if a < 1e-9:
        return np.eye(3)
    x, y, z = np.asarray(r) / a
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k


def entre(a, b, u):
    """La rotation à la part u du chemin de a à b."""
    return a @ tourner_de(tour_de(a.T @ b) * u)


# ---------- Un homme en armes ----------

class Guerrier(Pose):
    """Une pose, et ce qu'elle tient : pour chaque arme, son tour et la place de son origine."""

    def __init__(self, d_apres=None):
        super().__init__()
        self.objets, self.ecarts = {}, []
        self.corde, self.trait = 0.0, None  # d'une arme de trait : de 0, au repos, à 1, bandée ; où est le trait
        self.passe = None                   # d'un arc passé dans le dos : où sa corde s'appuie sur le corps, de haut en bas
        if d_apres is not None:
            self.tours, self.bassin = d_apres.tours, np.asarray(d_apres.bassin, float)

    # ---------- Le corps ----------

    def hanches(self, ou, devant=0.0, cote=0.0, tour=0.0):
        """Le bassin : de combien il quitte sa place, et ses trois tours (vers l'avant, vers sa gauche, tourné vers sa gauche)."""
        self.bassin = np.asarray(ou, float)
        self.tours[0] = rz(tour) @ rx(devant) @ ry(cote)
        return self

    def dos(self, devant=0.0, cote=0.0, tour=0.0):
        for o, part in (("Spine", 0.30), ("Spine1", 0.35), ("Spine2", 0.35)):
            self.tourner(o, rz(tour * part) @ rx(devant * part) @ ry(cote * part))
        return self

    def fixer(self, vers=ENNEMI, roule=0.0, part=1.0, plus_bas=0.0, borne=78):
        """La tête se tourne vers une direction du monde, où que soit la poitrine ; le cou en prend sa part."""
        vers = unite(vers)
        cap, bas = math.degrees(math.atan2(vers[0], -vers[1])), math.degrees(math.asin(np.clip(-vers[2], -1, 1))) + plus_bas
        r, _ = self.monde()
        d = tour_de(r[RANG["Spine2"]].T @ (rz(cap) @ rx(bas) @ ry(roule))) * part
        a = math.degrees(np.linalg.norm(d))
        if a > borne:
            d *= borne / a
        self.tours[RANG["Neck"]], self.tours[RANG["Head"]] = tourner_de(d * 0.45), tourner_de(d * 0.55)
        return self

    def pied(self, cote, x, y, leve=0.0, ouvre=8.0, pique=0.0, genou=None, orteils=None, pose=None):
        """Pose un pied à plat, sa cheville en (x vers l'extérieur, y) ; `pique` : le talon se lève et la pointe reste au sol ; `pose` :
        l'ouverture qu'il avait en se posant là, s'il a tourné depuis sur sa pointe."""
        s = 1 if cote == "Left" else -1
        cap = rz(s * ouvre)
        boule = V(0, -0.120, -0.088)
        cible = V(s * x, y, REPOS["LeftFoot"][2] + leve) + rz(s * (ouvre if pose is None else pose)) @ boule - cap @ rx(max(0.0, pique)) @ boule
        vers = cap @ V(s * 0.16, -1, 0) if genou is None else V(s * genou[0], *genou[1:])
        return self.poser_un_pied(cote, cible, cap @ rx(pique), vers, max(0.0, pique) * 0.85 if orteils is None else orteils)

    def du_buste(self, x, y, z):
        """Un point donné comme si l'homme était au repos, emmené par sa poitrine."""
        r, p = self.monde()
        k = RANG["Spine2"]
        return p[k] + r[k] @ (V(x, y, z) - REPOS["Spine2"])

    def du_bassin(self, x, y, z):
        """Le même, emmené par ses hanches."""
        r, p = self.monde()
        return p[0] + r[0] @ (V(x, y, z) - REPOS["Hips"])

    def sens_du_buste(self, x, y, z):
        return self.monde()[0][RANG["Spine2"]] @ V(x, y, z)

    # ---------- Les bras ----------

    def clavicule(self, cote, cible):
        """L'épaule accompagne un bras qui se lève ou qui va loin devant."""
        s = 1 if cote == "Left" else -1
        k = RANG[cote + "Shoulder"]
        self.tours[k] = np.eye(3)
        r, p = self.monde()
        buste = r[RANG["Spine2"]].T
        d = buste @ (np.asarray(cible, float) - p[RANG[cote + "Arm"]])
        l = max(np.linalg.norm(d), 1e-6)
        monte = np.clip(math.degrees(math.asin(np.clip(d[2] / l, -1, 1))), -20, 80)
        loin = np.clip((l - 0.36) / 0.17, 0, 1)
        avance = np.clip(-d[1] / l, -0.6, 1) * loin
        self.tours[k] = rz(-s * 16 * avance) @ ry(-s * (max(0, monte + 12) * 0.32))
        return self

    def empoigner(self, cote, ou, pouce, coude=(0.7, 0.5, -0.5), vers=None, biais=42.0, part=1.0):
        """Ferme un poing sur une hampe, au point `ou` ; `pouce` : où elle va du côté du pouce. La main tourne autour d'elle jusqu'à
        ce que le poignet soit le plus droit possible, sauf si `vers` dit où pointent les doigts (`part` : de combien il l'emporte, de 0 à 1).
        Quand la hampe file le long de l'avant-bras, elle traverse la paume de biais, de `biais` degrés au plus, comme dans une vraie main."""
        ou, pouce, s = np.asarray(ou, float), unite(pouce), 1 if cote == "Left" else -1

        def en_travers(suit, dessous):
            d = suit - pouce * (suit @ pouce) + dessous * (V(0, 0, -1) + pouce * pouce[2])
            return unite(d) if np.linalg.norm(d) > 1e-6 else unite(np.cross(pouce, [1.0, 0, 0]))
        self.clavicule(cote, ou)
        r, p = self.monde()
        bras = ou - p[RANG[cote + "Arm"]]
        for _ in range(8):
            # Les doigts en travers de la hampe ; sans rien pour les guider, ils passent dessous.
            d = en_travers(unite(bras), 0.12)
            if vers is not None:
                d = unite(d * (1 - part) + en_travers(unite(np.asarray(vers, float)), 0) * part)
            paume = np.cross(d, pouce) * s
            avant = unite(bras)
            penche = math.atan2(avant @ pouce, max(1e-6, math.hypot(avant @ d, avant @ paume)))
            penche = np.clip(penche * 0.60, -math.radians(biais), math.radians(biais))
            d = d * math.cos(penche) + pouce * math.sin(penche)
            poignet = ou - d * PAUME[0] - paume * PAUME[1]
            self.tendre(cote, poignet, self._ou_va_le_coude(cote, poignet, d, coude), d, paume)
            r, p = self.monde()
            bras = p[RANG[cote + "Hand"]] - p[RANG[cote + "ForeArm"]]
        self._detordre(cote)
        # Ce qui sépare le creux du poing du point qu'il devait tenir : un bras trop court le dit ici.
        r, p = self.monde()
        self.ecarts.append((cote, float(np.linalg.norm(gestes.paume(r, p, cote, 1.0) - ou)), self.plie_du_poignet(cote)))
        return self

    def enchainer(self, cote, t, cles, prises):
        """Une main qui va d'une prise à l'autre. `cles` : (nom, depuis quand, jusqu'à quand) ; `prises` : ce qui pose le bras sur chacune.
        Entre deux, chaque articulation fait le chemin."""
        os_ = [RANG[cote + o] for o in ("Shoulder", "Arm", "ForeArm", "Hand")]
        k = next((k for k, c in enumerate(cles) if t <= c[2]), len(cles) - 1)
        nom, depuis, _ = cles[k]
        if t >= depuis:
            prises[nom]()
            return self
        notes, bras = len(self.ecarts), []
        for lequel in (cles[k - 1][0], nom):
            prises[lequel]()
            bras.append([self.tours[o] for o in os_])
        del self.ecarts[notes:]  # une main en l'air ne manque rien
        u = (t - cles[k - 1][2]) / (depuis - cles[k - 1][2])
        for o, a, b in zip(os_, *bras):
            self.tours[o] = entre(a, b, u * u * (3 - 2 * u))
        return self

    def creux_du_poing(self, cote):
        """Le milieu d'un poing fermé, et où va ce qu'il serre, du côté du pouce."""
        s = 1 if cote == "Left" else -1
        r, p = self.monde()
        return gestes.paume(r, p, cote, 1.0), r[RANG[cote + "Hand"]] @ unite(np.cross([-s, 0, 0], DOIGTS_AU_REPOS[cote])) * s

    def _ou_va_le_coude(self, cote, poignet, doigts, voulu):
        """Le coude tourne autour de la ligne de l'épaule au poignet : il va vers `voulu` (x vers l'extérieur) autant que le poignet le
        supporte."""
        s = 1 if cote == "Left" else -1
        _, p = self.monde()
        e, l1, l2 = p[RANG[cote + "Arm"]], LONGS_DU_BRAS[0], LONGS_DU_BRAS[1]
        ligne = np.asarray(poignet, float) - e
        l = np.clip(np.linalg.norm(ligne), abs(l1 - l2) * 1.02, (l1 + l2) * 0.9995)
        axe = unite(ligne)
        a = (l1 * l1 - l2 * l2 + l * l) / (2 * l)
        rayon = math.sqrt(max(0.0, l1 * l1 - a * a))
        voulu = np.array([s * voulu[0], voulu[1], voulu[2]], float)
        u = unite(voulu - axe * (voulu @ axe))
        w = np.cross(axe, u)
        meilleur, prix = 0.0, 1e9
        for angle in np.radians(np.arange(-105, 106, 7)):
            coude = axe * a + (u * math.cos(angle) + w * math.sin(angle)) * rayon
            plie = math.acos(np.clip(unite(axe * l - coude) @ doigts, -1, 1))
            cout = max(0.0, plie - 0.45) ** 2 + 0.22 * angle * angle
            if cout < prix:
                meilleur, prix = angle, cout
        # Entre deux essais, la meilleure place se devine par une parabole : le coude glisse, il ne saute pas.
        pas_, cout = math.radians(7), []
        for angle in (meilleur - pas_, meilleur, meilleur + pas_):
            coude = axe * a + (u * math.cos(angle) + w * math.sin(angle)) * rayon
            cout.append(max(0.0, math.acos(np.clip(unite(axe * l - coude) @ doigts, -1, 1)) - 0.45) ** 2 + 0.22 * angle * angle)
        creux = cout[0] - 2 * cout[1] + cout[2]
        if creux > 1e-9:
            meilleur += pas_ * np.clip(0.5 * (cout[0] - cout[2]) / creux, -1, 1)
        d = u * math.cos(meilleur) + w * math.sin(meilleur)
        return np.array([s * d[0], d[1], d[2]])

    def _detordre(self, cote):
        """L'avant-bras prend la moitié du tour de la main sur lui-même : le poignet ne se tord pas seul."""
        s = "Left" if cote == "Left" else "Right"
        f, m = RANG[s + "ForeArm"], RANG[s + "Hand"]
        axe = unite(REPOS[s + "Hand"] - REPOS[s + "ForeArm"])
        d = self.tours[m]
        w = math.sqrt(max(0.0, 1 + np.trace(d))) / 2
        q = np.array([d[2, 1] - d[1, 2], d[0, 2] - d[2, 0], d[1, 0] - d[0, 1]]) / (4 * max(w, 1e-6))
        a = 2 * math.atan2(float(q @ axe), w)
        a = (a + math.pi) % (2 * math.pi) - math.pi
        demi = tourner_de(axe * a * 0.5)
        self.tours[f] = self.tours[f] @ demi
        self.tours[m] = demi.T @ self.tours[m]

    def plie_du_poignet(self, cote):
        r, p = self.monde()
        axe = unite(REPOS[cote + "Hand"] - REPOS[cote + "ForeArm"])
        return math.degrees(math.acos(np.clip((r[RANG[cote + "Hand"]] @ axe) @ (r[RANG[cote + "ForeArm"]] @ axe), -1, 1)))

    def lacher(self, cote, poignet, coude=(0.7, 0.5, -0.4), doigts=None, paume=None):
        """Un bras libre : son poignet va là, la main suit l'avant-bras, ou pointe où l'on dit."""
        self.clavicule(cote, poignet)
        self.tendre(cote, poignet, coude, doigts, paume)
        if doigts is not None:
            self._detordre(cote)
        return self

    # ---------- Ce qu'il tient ----------

    def tenir(self, nom, ou, axe, travaille=(0, -1, 0)):
        """Place une arme : son origine, où va son axe, de quel côté elle travaille."""
        z = unite(axe)
        y = -np.asarray(travaille, float)
        y = unite(y - z * (y @ z)) if np.linalg.norm(y - z * (y @ z)) > 1e-6 else unite(np.cross(z, [1.0, 0, 0]))
        self.objets[nom] = np.column_stack([np.cross(y, z), y, z]), np.asarray(ou, float)
        return self

    def brandir(self, nom, main, axe, coude=(0.5, 0.8, -0.4), vers=None, cote="Right", prise=0.089, biais=26.0, part=1.0):
        """Une épée dans un poing : la lame suit `axe`, son tranchant va où pointent les doigts (`vers`)."""
        axe = unite(axe)
        self.empoigner(cote, main, axe, coude, vers, biais, part)
        r, _ = self.monde()
        return self.tenir(nom, np.asarray(main, float) - axe * prise, axe, r[RANG[cote + "Hand"]] @ DOIGTS_AU_REPOS[cote])

    def ceindre(self, lame="Arme2", longue=0.72, ample=0.0, recul=0.0, bouche=0.155):
        """Le fourreau pend à la hanche gauche et suit un peu la cuisse ; l'épée y est, si aucune main ne l'a tirée, ou si elle n'en sort jamais
        (`lame` : aucune). Son bout pèse toujours vers la terre, et un homme couché le laisse à plat sur elle. `ample` : ce que ses pans ont de
        plus large qu'une cotte ; `recul` : de combien il pend plus en arrière ; `bouche` : où la ceinture le tient, depuis le pommeau."""
        r, q = self.monde()
        h, c = RANG["Hips"], RANG["LeftUpLeg"]
        tour = r[h] @ tourner_de(tour_de(r[h].T @ r[c]) * 0.30)
        t, o = tour @ PEND, q[h] + r[h] @ (ATTACHE + V(ample, recul, 0) - REPOS["Hips"]) - tour @ PEND @ V(0, 0, bouche)
        bas = float(np.clip((0.34 - o[2]) / 0.16, 0, 1))  # à terre, il glisse hors de la cuisse, sa garde à plat
        o = o + r[h][:, 0] * V(1, 1, 0) * 0.055 * bas
        o = o + V(0, 0, max(0.0, 0.026 - o[2]))
        z = max(min(t[2, 2], -0.55), (0.024 - o[2]) / longue)
        if abs(z - t[2, 2]) > 1e-9 or bas > 0:
            axe = unite(unite(t[:, 2] * V(1, 1, 0)) + r[h][:, 0] * V(1, 1, 0) * 0.16 * bas) * math.sqrt(max(0.0, 1 - z * z)) + V(0, 0, z)
            a_plat = np.cross(axe, [0, 0, 1.0])
            t = couche(axe, -t[:, 1] * (1 - bas) + a_plat * (bas * (1 if a_plat @ -t[:, 1] > 0 else -1)))
        self.objets["Fourreau"] = t, o
        if lame:
            self.objets.setdefault(lame, (t, o))
        return self

    def sur(self, nom, h, x=0.0, y=0.0):
        """Un point d'une arme, à la hauteur h le long d'elle, dans le monde."""
        r, o = self.objets[nom]
        return o + r @ V(x, y, h)

    def axe(self, nom):
        return self.objets[nom][0][:, 2]

    def porter_l_ecu(self, x, z, cap=0.0, penche=0.0, roule=0.0, monte=0.12):
        """L'écu au bras gauche. `x` : où va le poignet, à gauche du milieu du corps ; `z` : sa hauteur, comme si la poitrine était au
        repos ; `cap` : de combien la face se tourne vers sa gauche, `penche` : de combien le chef revient vers lui, `roule` : de combien le flanc du coude monte. L'avant-bras est lié à l'écu,
        en biais, `monte` au-dessus de son milieu : c'est la profondeur du poignet qui se plie à la longueur du bras."""
        tour = rz(cap) @ rx(-penche) @ ry(-roule)
        axe, devant = tour @ BIAIS, rz(cap) @ V(0, -1, 0)
        poignet = self.du_buste(0, 0, z) + V(x, -0.25, 0)
        self.clavicule("Left", poignet)
        _, p = self.monde()
        e, c, m = p[RANG["LeftArm"]], REPOS["LeftForeArm"], REPOS["LeftHand"]
        haut, bas = np.linalg.norm(c - REPOS["LeftArm"]), np.linalg.norm(m - c)
        q = poignet + axe * bas - e
        au_loin = q - devant * (q @ devant)
        l = np.linalg.norm(au_loin)
        if l > haut * 0.985:
            poignet = poignet - au_loin * (1 - haut * 0.985 / l)
            q = poignet + axe * bas - e
        d = q @ devant
        poignet = poignet + devant * (math.sqrt(max(0.0, d * d - q @ q + haut * haut)) - d)
        coude = poignet + axe * bas
        self.tendre("Left", poignet, coude - e, -axe, tour @ V(0, 1, 0))
        self._detordre("Left")
        self.objets["Ecu"] = tour, coude + (poignet - coude) * MILIEU - tour @ V(0, RECUL, monte)
        return self

    def au_sol(self):
        """Aucune semelle ne passe sous terre : un pied qui s'enfoncerait se lève d'autant."""
        r, p = self.monde()
        for cote in ("Left", "Right"):
            f, o = RANG[cote + "Foot"], RANG[cote + "ToeBase"]
            bas = min((p[f] + r[f] @ V(0, 0.062, -0.088))[2], (p[f] + r[f] @ V(0, -0.115, -0.088))[2], (p[o] + r[o] @ V(0, -0.086, -0.022))[2])
            if bas < -0.0005:
                genou = p[RANG[cote + "Leg"]] - (p[RANG[cote + "UpLeg"]] + p[f]) / 2
                self.poser_un_pied(cote, p[f] - V(0, 0, bas), r[f], genou, math.degrees(tour_de(self.tours[o])[0]) * -1)
        return self


DOIGTS_AU_REPOS = {c: unite(REPOS[c + "Hand"] - REPOS[c + "ForeArm"]) for c in ("Left", "Right")}
LONGS_DU_BRAS = [float(np.linalg.norm(REPOS[b] - REPOS[a])) for a, b in (("LeftArm", "LeftForeArm"), ("LeftForeArm", "LeftHand"))]
BIAIS = unite(V(1.0, 0, -0.22))     # l'avant-bras dans l'écu : le coude un peu plus bas que le poing
MILIEU, RECUL = 0.52, 0.115         # quelle part de l'avant-bras est au milieu de l'écu, et à combien derrière sa face


# ---------- Le corps de chaque geste ----------

def au_repos(t):
    """En rang : le poids passe d'une jambe à l'autre, la poitrine respire, la tête tourne un peu."""
    p = Guerrier()
    c = 0.5 * onde(t)
    p.hanches(V(c * 0.050, 0.006, -0.014 - 0.007 * abs(onde(t))), 1.0, -5 * c, 3 * c)
    p.dos(1.5 + 0.9 * onde(t, 0, 2), 6.5 * c, 2 * onde(t, 0.3))
    p.pied("Left", 0.125, -0.035, ouvre=12).pied("Right", 0.125, 0.045, ouvre=19)
    cap = math.radians(float(ronde(t, (0.0, 0.0), (0.16, 11.0), (0.34, 10.0), (0.52, -3.0), (0.70, -15.0), (0.86, -12.0))))
    p.fixer(V(math.sin(cap), -math.cos(cap), -0.06 - 0.02 * onde(t, 0.2)))
    return p


PRET = {"bassin": (0.0, 0.015, -0.085), "hanches": -26.0, "dos": (9.0, 0.0, -8.0), "gauche": (0.125, -0.250, 3.0), "droite": (0.150, 0.250, 46.0)}


def campe(p, bassin=PRET["bassin"], devant=5.0, cote=0.0, tour=PRET["hanches"], dos=PRET["dos"], gauche=(*PRET["gauche"], 0.0, 0.0), droite=(*PRET["droite"], 0.0, 0.0), vers=ENNEMI, part=1.0):
    """Un homme campé, le pied gauche devant. Un pied : sa place (x vers l'extérieur, y), son ouverture, sa hauteur, son talon levé."""
    p.hanches(V(*bassin), devant, cote, tour)
    p.dos(*dos)
    for nom, (x, y, ouvre, leve, pique) in (("Left", gauche), ("Right", droite)):
        p.pied(nom, x, y, leve, ouvre, pique, pose=(PRET["gauche"] if nom == "Left" else PRET["droite"])[2])
    return p.au_sol().fixer(vers, part=part)


def en_garde(t):
    """Face à l'ennemi : genoux fléchis, il se balance d'un rien et respire."""
    a, b = onde(t), onde(t, 0.25)
    p = Guerrier()
    return campe(p, V(0.0, 0.015 - 0.016 * a, -0.085 - 0.010 * b), 5 + 1.0 * a, dos=(9 + 1.6 * b, 0.8 * a, -8 + 1.5 * a))


def au_pas(t, v=1.30, cycle=1.04, **options):
    return Guerrier(gestes.avancer(t, v, cycle, **{"penche": 3.0, "contre": 3.0, "tour": 4.5, "ecart": 0.010, "leve": 0.045, **options})).au_sol()


def a_la_course(t, v=3.2, cycle=0.70, penche=13.0, contre=6.0, tour=8.0, bas=0.075, **options):
    return Guerrier(gestes.avancer(t, v, cycle, appui=0.36, avant=0.33, leve=0.17, talon=3, pousse=52, bas=bas, rebond=0.050, tour=tour, roule=2, penche=penche, contre=contre, ecart=0.008, **options)).au_sol()


def en_fuite(t):
    """Il a tout jeté et court, penché ; en trois foulées, il se retourne une fois."""
    f = (t * 3) % 1.0
    p = a_la_course(f, 3.4, 0.64, penche=19, contre=9)
    peur = float(ronde(t, (0.0, 0.0), (0.18, 0.0), (0.36, 1.0), (0.56, 1.0), (0.74, 0.0)))
    p.dos(-4 * peur, 0, -20 * peur)
    cap = math.radians(-118 * peur)
    p.fixer(V(math.sin(cap), -math.cos(cap), -0.10 + 0.05 * peur), borne=84)
    for cote, s in (("Left", 1), ("Right", -1)):
        a = s * math.cos(2 * math.pi * f)  # 1 : ce bras est derrière
        p.lacher(cote, p.du_buste(s * (0.235 + 0.060 * a), -0.110 + 0.175 * a, 1.120 - 0.125 * a + 0.015 * onde(f, 0, 2)), coude=(0.60, 1.0, -0.45))
    return p


def en_joie(t):
    """Il se dresse deux fois sur la pointe des pieds, la tête haute. Rend la pose, ce qu'il a de dressé, de 0 à 1, et son balancement."""
    p, saut, c = Guerrier(), 0.5 - 0.5 * math.cos(4 * math.pi * t), onde(t)
    p.hanches(V(0.012 * c, 0.0, -0.060 + 0.055 * saut), -2, 2 * c, 4 * c)
    p.dos(-3 - 6 * saut, -2 * c, 4 * c)
    p.pied("Left", 0.165, -0.070, ouvre=16, pique=10 * saut).pied("Right", 0.165, 0.060, ouvre=24, pique=12 * saut)
    return p.fixer(V(0.10 * c, -1, 0.12 + 0.16 * saut)), saut, c


def en_poussant(t):
    """Au pas, arc-bouté, les deux mains sur une poutre devant lui, à hauteur de hanche."""
    p = Guerrier(gestes.avancer(t, 0.62, 1.30, appui=0.68, avant=-0.02, leve=0.045, talon=2, pousse=44, bas=0.120, rebond=0.012, hanche=0.022, tour=5, roule=3, penche=40, contre=4, ecart=0.012)).au_sol()
    p.fixer(V(0, -1, -0.35))
    for cote, s in (("Left", 1), ("Right", -1)):
        p.empoigner(cote, POUTRE * V(s, 1, 1), V(-s, 0, 0), coude=(0.75, 0.6, -0.4))
    return p


POUTRE = V(0.21, -0.66, 0.96)       # où ses mains tiennent la poutre d'un bélier
ECHELLE, BARREAU = -0.36, 0.30      # à combien l'échelle est devant lui ; l'écart de ses barreaux
V_GRIMPE, C_GRIMPE = 0.46, 2 * BARREAU / 0.46


def en_grimpant(t):
    """À l'échelle, qui monte droite devant lui : une main et le pied d'en face, puis les deux autres ; chacun monte de deux barreaux."""
    p = Guerrier()
    c = onde(t, 0.05)
    p.hanches(V(-0.030 * c, 0.105, -0.035 + 0.012 * onde(t, 0.1, 2)), 7, 5 * c, -7 * c)
    p.dos(7, -6 * c, 11 * c)
    p.fixer(V(0, -0.86, 0.50))
    for cote, s, phase in (("Left", 1, 0.0), ("Right", -1, 0.5)):
        u = (t + phase) % 1.0
        z, recule, ferme = barreau(u, 0.42)
        p.pied(cote, 0.105, ECHELLE + 0.115 + 0.075 * recule, z - 0.015 + 0.10 * recule, 6, 6 - 16 * recule, genou=(0.55, -1, 0.1))
        u = (t + phase + 0.5) % 1.0
        z, recule, ferme = barreau(u, 1.62)
        p.empoigner(cote, V(s * 0.170, ECHELLE + 0.060 * recule, z + 0.02 * recule), V(-s, 0, 0), coude=(0.55, 0.75, -0.6))
    return p


def barreau(u, haut, appui=0.64):
    """La hauteur d'un barreau tenu, qui descend avec la montée ; puis le chemin jusqu'à celui, deux plus haut, qu'on prend ensuite."""
    pas_ = 2 * BARREAU
    if u < appui:
        return haut - pas_ * u, 0.0, 1.0
    w = (u - appui) / (1 - appui)
    e = w * w * (3 - 2 * w)
    return (haut - pas_ * appui) * (1 - e) + haut * e, math.sin(math.pi * w), 0.0


# ---------- Tomber ----------

CHUTE = {True: 1.75, False: 1.70}  # combien de secondes dure une mort, en avant, en arrière


def tomber_devant(t, leve=0.0, nuque=0.0):
    """Touché au ventre : il se casse en deux, ses genoux lâchent, il s'abat face contre terre. `t` de 0 à 1 ; `leve` : ce qui manque à son
    bassin pour que son corps ne passe pas sous terre ; `nuque` : de combien elle plie encore pour que sa tête y touche. Rend la pose et
    les secondes passées."""
    s = t * CHUTE[True]
    p = Guerrier()
    b = suite(s, (0, PRET["bassin"]), (0.12, (0.0, 0.055, -0.105)), (0.30, (0.0, 0.010, -0.210)), (0.46, (0.0, -0.060, -0.380)), (0.56, (0.0, -0.110, -0.455)), (0.66, (0.0, -0.170, -0.470)), (0.82, (0.0, -0.300, -0.600)), (0.97, (0.0, -0.410, -0.765)),
              (1.06, (0.0, -0.420, -0.752)), (1.18, (0.0, -0.425, -0.772)), (1.75, (0.0, -0.425, -0.772)))
    penche = suite(s, (0, 5.0), (0.12, 14.0), (0.30, 18.0), (0.56, 16.0), (0.70, 34.0), (0.84, 63.0), (0.97, 87.0), (1.75, 89.0))
    cap = suite(s, (0, PRET["hanches"]), (0.30, -16.0), (0.60, -4.0), (1.0, 6.0), (1.75, 6.0))
    p.hanches(b + V(0, 0, leve), penche, 0, cap)
    p.dos(suite(s, (0, 9.0), (0.13, 38.0), (0.32, 44.0), (0.56, 36.0), (0.72, 26.0), (0.90, 6.0), (0.99, -7.0), (1.10, 1.0), (1.75, 1.0)), suite(s, (0, 0.0), (0.4, 5.0), (1.0, 3.0)), suite(s, (0, -8.0), (0.3, 6.0), (1.0, 0.0)))
    # Les pieds restent où ils étaient ; les genoux touchent terre, puis les jambes s'allongent.
    for cote, x, y, ouvre, plus in (("Left", 0.125, -0.250, 3.0, 0.0), ("Right", 0.150, 0.250, 46.0, 0.05)):
        S = 1 if cote == "Left" else -1
        ou = suite(s, (0, (x, y, 0.088)), (0.18, (x, y, 0.088)), (0.34 + plus, (x, y + (0.10 if S > 0 else 0.0), 0.120)), (0.54 + plus, (0.125, 0.265, 0.135)), (0.80, (0.130, 0.300, 0.120)), (1.0, (0.135 + 0.03 * (S < 0), 0.392, 0.085)), (1.75, (0.135 + 0.03 * (S < 0), 0.395, 0.070)))
        pique = suite(s, (0, 0.0), (0.18, 6.0), (0.34 + plus, 45.0), (0.54 + plus, 84.0), (0.80, 112.0), (1.0, 146.0), (1.75, 150.0))
        dehors = suite(s, (0, ouvre), (0.5, 8.0), (1.0, 14.0 + 10 * (S < 0)), (1.75, 16.0 + 12 * (S < 0)))
        p.poser_un_pied(cote, V(S * ou[0], ou[1], ou[2]), rz(S * dehors) @ rx(pique), V(S * 0.12, -1, -0.10 if s > 0.5 else 0.0), suite(s, (0, 0.0), (0.5, 40.0), (1.0, 18.0)))
    p.au_sol()
    r, q = p.monde()
    buste = r[RANG["Spine2"]]
    mou = suite(s, (0, 0.0), (0.10, 0.0), (0.45, 1.0))
    cote_ = suite(s, (0, 0.0), (0.7, 12.0), (1.02, 52.0), (1.75, 56.0))
    plie = suite(s, (0, 0.0), (0.14, 24.0), (0.50, 34.0), (0.86, 6.0), (0.99, -24.0), (1.08, -8.0), (1.75, -13.0)) * mou + nuque
    d = tour_de(buste.T @ rx(5)) * (1 - mou)
    p.tours[RANG["Neck"]] = tourner_de(d * 0.45) @ rx(plie * 0.5) @ rz(cote_ * 0.45)
    p.tours[RANG["Head"]] = tourner_de(d * 0.55) @ rx(plie * 0.5) @ rz(cote_ * 0.55)
    return p, s


def tomber_derriere(t, leve=0.0, nuque=0.0):
    """Touché à la poitrine : elle part en arrière, il recule d'un pas, tombe assis, puis sur le dos, bras ouverts."""
    s = t * CHUTE[False]
    p = Guerrier()
    b = suite(s, (0, PRET["bassin"]), (0.10, (0.0, 0.070, -0.075)), (0.28, (0.0, 0.230, -0.120)), (0.44, (0.0, 0.390, -0.300)), (0.58, (0.0, 0.520, -0.590)), (0.67, (0.0, 0.575, -0.775)), (0.76, (0.0, 0.590, -0.752)), (0.88, (0.0, 0.600, -0.782)), (1.70, (0.0, 0.600, -0.785)))
    p.hanches(b + V(0, 0, leve), suite(s, (0, 5.0), (0.10, -6.0), (0.28, -12.0), (0.46, -20.0), (0.62, -44.0), (0.76, -76.0), (0.88, -88.0), (1.70, -89.0)), suite(s, (0, 0.0), (0.5, 4.0), (0.9, 0.0)), suite(s, (0, PRET["hanches"]), (0.30, -34.0), (0.65, -14.0), (0.90, -6.0), (1.70, -6.0)))
    p.dos(suite(s, (0, 9.0), (0.09, -16.0), (0.28, -10.0), (0.46, 16.0), (0.62, 24.0), (0.78, 8.0), (0.90, -4.0), (1.02, 1.0), (1.70, 0.0)), 0, suite(s, (0, -8.0), (0.12, -20.0), (0.5, -6.0), (0.9, 0.0)))
    # Le pied droit cède ; le gauche recule d'un pas, puis les jambes partent devant, une droite, l'autre pliée.
    g = suite(s, (0, (0.125, -0.250, 0.088)), (0.10, (0.125, -0.250, 0.088)), (0.20, (0.130, -0.090, 0.165)), (0.32, (0.140, 0.040, 0.088)), (0.52, (0.150, 0.030, 0.088)), (0.68, (0.150, 0.000, 0.120)), (0.84, (0.160, -0.150, 0.170)), (0.96, (0.165, -0.200, 0.075)), (1.70, (0.165, -0.205, 0.071)))
    p.poser_un_pied("Left", V(*g), rz(suite(s, (0, 3.0), (0.3, 12.0), (0.9, 38.0), (1.70, 46.0))) @ rx(suite(s, (0, 0.0), (0.18, 20.0), (0.32, 0.0), (0.54, 0.0), (0.70, -30.0), (0.90, -72.0), (1.70, -76.0))), V(0.30, -1, 0.5 if s > 0.5 else 0.1))
    d = suite(s, (0, (0.150, 0.250, 0.088)), (0.40, (0.150, 0.250, 0.088)), (0.58, (0.160, 0.200, 0.092)), (0.74, (0.190, 0.140, 0.120)), (0.88, (0.215, 0.050, 0.088)), (1.70, (0.225, 0.030, 0.082)))
    p.poser_un_pied("Right", V(-d[0], d[1], d[2]), rz(-suite(s, (0, 46.0), (0.5, 40.0), (0.9, 58.0), (1.70, 64.0))) @ rx(suite(s, (0, 0.0), (0.5, 0.0), (0.72, -14.0), (0.9, -6.0), (1.70, -4.0))) @ ry(suite(s, (0, 0.0), (0.7, 0.0), (0.95, -26.0), (1.70, -34.0))), V(-0.75, -0.6, suite(s, (0, 0.0), (0.6, 0.6), (0.9, 0.9), (1.70, 0.8))))
    r, _ = p.monde()
    mou = suite(s, (0, 0.0), (0.12, 0.6), (0.40, 1.0))
    e = tour_de(r[RANG["Spine2"]].T @ rx(4)) * (1 - mou)
    bas = suite(s, (0, 0.0), (0.09, 22.0), (0.26, -14.0), (0.60, 30.0), (0.80, 22.0), (0.90, 2.0), (1.00, 8.0), (1.70, 2.0)) + nuque
    cote = suite(s, (0, 0.0), (0.8, 0.0), (1.05, -24.0), (1.70, -28.0))
    p.tours[RANG["Neck"]] = tourner_de(e * 0.45) @ rx(bas * 0.5) @ rz(cote * 0.45)
    p.tours[RANG["Head"]] = tourner_de(e * 0.55) @ rx(bas * 0.5) @ rz(cote * 0.55)
    return p, s


def choir(s, quand, depart, arrivee, dure=0.42, rebond=0.05):
    """Un objet lâché à l'instant `quand` : il quitte sa place de départ, tombe et se pose, avec un petit rebond. Rend (tour, place)."""
    (r0, o0), (r1, o1) = depart, arrivee
    u = np.clip((s - quand) / dure, 0, 1)
    a_plat, chute = 1 - (1 - u) ** 1.6, u * u
    o = o0 + (o1 - o0) * V(a_plat, a_plat, chute)
    apres = s - quand - dure
    saut = rebond * max(0.0, math.sin(math.pi * np.clip(apres / 0.20, 0, 1))) + 0.25 * rebond * max(0.0, math.sin(math.pi * np.clip((apres - 0.20) / 0.13, 0, 1)))
    return entre(r0, r1, 0.35 * a_plat + 0.65 * chute), o + V(0, 0, saut)


def couche(axe, travaille):
    """Le tour d'un objet posé : son axe, le côté qui travaille."""
    z = unite(axe)
    y = -np.asarray(travaille, float)
    y = unite(y - z * (y @ z))
    return np.column_stack([np.cross(y, z), y, z])


ATTACHE = V(0.212, -0.050, 1.005)                       # où la ceinture tient le fourreau
PEND = couche((0.13, 0.50, -0.86), (0, -0.86, -0.50))   # comment il pend, un homme debout


# ---------- Ce que tous partagent ----------

def sur_le_dos(p, nom="Ecu", haut=1.05, recul=0.268, penche=-3.0):
    """L'écu pend au dos, sa face dehors."""
    r, q = p.monde()
    k = RANG["Spine2"]
    b = r[k] @ rx(penche)
    p.objets[nom] = np.column_stack([-b[:, 0], -b[:, 1], b[:, 2]]), p.du_buste(0.0, recul, haut)
    return p


def bras_qui_tombent(p, s, famille, devant, lache=0.0, depart=None):
    """Les bras d'un homme qui meurt : à l'instant `lache`, ses mains quittent ce qu'elles tenaient en `depart` (sans lui, ce que la famille
    tient quand elle est prête), battent l'air et se posent."""
    depart = {c: famille.pret(0.0).monde()[1][RANG[c + "Hand"]] for c in ("Left", "Right")} if depart is None else depart
    if devant:
        cles = {"Left": [(lache, depart["Left"]), (0.42, V(0.22, -0.34, 0.76)), (0.58, V(0.26, -0.42, 0.52)), (0.78, V(0.37, -0.62, 0.34)), (0.97, V(0.460, -0.70, 0.098)), (1.75, V(0.465, -0.70, 0.095))],
                "Right": [(lache, depart["Right"]), (lache + 0.09, depart["Right"] + V(-0.09, -0.05, -0.12)), (0.42, V(-0.30, -0.40, 0.82)), (0.58, V(-0.30, -0.52, 0.62)), (0.78, V(-0.33, -0.86, 0.36)), (0.96, V(-0.300, -1.10, 0.095)), (1.06, V(-0.300, -1.11, 0.105)), (1.75, V(-0.300, -1.11, 0.090))]}
        coudes = {"Left": [(0, (1.0, 0.25, -0.35)), (0.5, (0.9, 0.5, -0.1)), (0.90, (0.4, 1.0, -0.30)), (1.75, (0.3, 1.0, -0.40))], "Right": [(0, (0.55, 0.9, 0.1)), (0.5, (0.9, 0.4, 0.0)), (0.95, (1.0, 0.3, 0.12)), (1.75, (1.0, 0.3, 0.06))]}
        if famille.au_cote:  # sa main se pose devant son épaule, et non sur la poignée de l'épée
            cles["Left"][3:] = [(0.78, V(0.40, -0.84, 0.36)), (0.97, V(0.480, -1.00, 0.100)), (1.07, V(0.480, -1.01, 0.112)), (1.75, V(0.480, -1.01, 0.095))]
            coudes["Left"][2:] = [(0.90, (1.0, 0.45, 0.05)), (1.75, (1.0, 0.45, 0.06))]
        a_plat = suite(s, (0, 0.0), (0.7, 0.0), (0.98, 1.0))
        paumes = {"Left": V(0, 0, -1), "Right": V(0, 0, -1)}
    else:
        cles = {"Left": [(lache, depart["Left"]), (0.36, V(0.55, -0.02, 1.40)), (0.52, V(0.56, 0.30, 0.98)), (0.70, V(0.58, 0.62, 0.55)), (0.86, V(0.600, 0.88, 0.075)), (0.95, V(0.605, 0.89, 0.11)), (1.05, V(0.605, 0.89, 0.070)), (1.70, V(0.605, 0.89, 0.066))],
                "Right": [(lache, depart["Right"]), (0.36, V(-0.56, 0.18, 1.36)), (0.52, V(-0.52, 0.46, 1.10)), (0.70, V(-0.52, 0.88, 0.62)), (0.88, V(-0.510, 1.27, 0.080)), (0.97, V(-0.51, 1.28, 0.115)), (1.07, V(-0.51, 1.28, 0.072)), (1.70, V(-0.51, 1.28, 0.066))]}
        coudes = {"Left": [(0, (1.0, 0.25, -0.35)), (0.4, (0.7, 0.6, -0.5)), (0.9, (0.6, -0.5, 0.05)), (1.70, (0.6, -0.5, 0.0))], "Right": [(0, (0.55, 0.9, 0.1)), (0.4, (0.7, 0.6, -0.5)), (0.9, (0.9, -0.3, 0.05)), (1.70, (0.9, -0.3, 0.0))]}
        a_plat = suite(s, (0, 0.0), (0.6, 0.0), (0.9, 1.0))
        paumes = {"Left": V(0, 0, 1), "Right": V(0, 0, 1)}
    for c in ("Left", "Right"):
        cible, coude = suite(s, *cles[c]), suite(s, *coudes[c])
        p.lacher(c, cible, coude)
        if a_plat > 0.01:
            r, q = p.monde()
            bras = r[RANG[c + "ForeArm"]]
            axe = q[RANG[c + "Hand"]] - q[RANG[c + "ForeArm"]]
            au_sol = unite(axe * V(1, 1, 0.15))
            au_repos_ = p.tetes[RANG[c + "Hand"]] - p.tetes[RANG[c + "ForeArm"]]
            voulu = repere(au_sol, paumes[c]) @ repere(au_repos_, [-1 if c == "Left" else 1, 0, 0]).T
            p.tours[RANG[c + "Hand"]] = entre(np.eye(3), bras.T @ voulu, a_plat)
            p._detordre(c)
    return p


SOUS = V(0.30, 0, -1.0)  # une hampe serrée sous le bras droit : les doigts passent dessous, la paume contre soi


class Famille:
    """Ce que toutes les façons d'être armé ont en commun : mourir, fuir, monter à l'échelle, pousser un bélier."""

    leve = nuque = staticmethod(lambda t: 0.0)  # de combien le bassin d'un mort se lève, et sa nuque plie : `coucher` le mesure sur sa peau
    au_cote = False                     # une épée ou une dague pend à sa hanche gauche
    LACHE = {True: 0.24, False: 0.20}   # combien de secondes un homme touché tient encore ses armes, s'il tombe en avant, en arrière
    INSTANTS = {"frappe": 0.46, "frappe2": 0.45, "pare": 0.24}

    def achever(self, p, nom):
        """Ce que chaque pose reçoit pour finir : ce qui pend, ce qui suit une arme."""
        return p

    def _mort(self, t, tomber, devant):
        p, s = tomber(t, self.leve(t), self.nuque(t))
        lache = self.LACHE[devant]
        if s < lache:
            return self._touche(p, suite(s, (0, 0.0), (lache, 1.0)), devant)
        q = self._touche(tomber(lache / CHUTE[devant])[0], 1.0, devant)
        bras_qui_tombent(p, s, self, devant, lache, {c: q.monde()[1][RANG[c + "Hand"]] for c in ("Left", "Right")})
        for nom, (axe, travaille, ou, dure, rebond) in self.A_TERRE[devant].items():
            p.objets[nom] = choir(s, lache, q.objets[nom], (couche(axe, travaille), V(*ou)), dure, rebond)
        return p

    def mort1(self, t):
        return self._mort(t, tomber_devant, True)

    def mort2(self, t):
        return self._mort(t, tomber_derriere, False)

    def fuite(self, t):
        return en_fuite(t)

    def grimpe(self, t):
        return en_grimpant(t)

    def pousse(self, t):
        return en_poussant(t)


# ---------- La pique et le grand écu ----------

class PiqueEtEcu(Famille):
    """La pique dans la main droite, le grand écu au bras gauche."""

    PRISE = 1.20            # où la main droite tient la hampe, depuis son talon

    def _ecu(self, p, x=-0.005, z=1.140, cap=8.0, penche=9.0, roule=2.0):
        return p.porter_l_ecu(x, z, cap, penche, roule, armes.MONTE["grand"])

    def garde(self, t):
        p = au_repos(t)
        c = 0.5 * onde(t)
        p.tenir("Arme", V(-0.335, -0.175, 0.0), V(0.016 + 0.010 * c, 0.022 + 0.004 * onde(t, 0.3), 1.0), (0, -1, 0))
        p.empoigner("Right", p.sur("Arme", 1.235), p.axe("Arme"), coude=(0.42, 0.55, -0.85))
        return self._ecu(p, 0.050, 1.168 + 0.003 * onde(t, 0.1, 2), 28 + 2 * c, 7, 5)

    def pret(self, t):
        p = en_garde(t)
        a, b = onde(t), onde(t, 0.25)
        axe = unite(V(0.050 + 0.006 * b, -1.0, 0.035 + 0.010 * a))
        main = V(-0.300, 0.030 - 0.020 * a, 1.060 - 0.012 * b)
        p.tenir("Arme", main - axe * self.PRISE, axe, (0, 0, -1))
        p.empoigner("Right", main, axe, coude=(0.30, 1.0, -0.15), vers=SOUS)
        return self._ecu(p, z=1.140 + 0.006 * b, cap=8 + 1.5 * a)

    def marche(self, t):
        p = au_pas(t)
        axe = unite(V(0.010, 0.36, 0.93))
        _, q = p.monde()
        epaule = q[RANG["RightArm"]] + V(-0.030, -0.020, 0.122)
        p.tenir("Arme", epaule - axe * 0.90, axe, (0, -0.92, 0.40))
        p.empoigner("Right", epaule - axe * 0.40, axe, coude=(0.45, 0.6, -0.8))
        return self._ecu(p, 0.200, 1.170 + 0.006 * onde(t, 0.1, 2), 52 + 2 * onde(t), 9, 4)

    def course(self, t):
        p = a_la_course(t)
        p.fixer(V(0, -1, -0.05))
        s = math.cos(2 * math.pi * t)
        axe = unite(V(0.040, -0.90, 0.40 + 0.03 * onde(t, 0.1, 2)))
        main = p.du_buste(-0.290, 0.010 + 0.045 * s, 0.955)
        p.tenir("Arme", main - axe * 1.16, axe, (0, 0, -1))
        p.empoigner("Right", main, axe, coude=(0.40, 1.0, -0.2))
        return self._ecu(p, 0.085, 1.120 + 0.010 * onde(t, 0.2, 2), 32 - 3 * s, 8, 20 + 4 * s)

    def charge(self, t):
        p = a_la_course(t, penche=17, contre=5)
        p.dos(0, 0, -13)
        p.fixer(V(0, -1, -0.03))
        s = math.cos(2 * math.pi * t)
        axe = unite(V(0.055, -1.0, 0.020 + 0.012 * onde(t, 0.1, 2)))
        main = p.du_buste(-0.285, -0.035 + 0.018 * s, 1.120) * V(1, 1, 0) + V(0, 0, 1.040 + 0.012 * onde(t, 0.05, 2))
        p.tenir("Arme", main - axe * self.PRISE, axe, (0, 0, -1))
        p.empoigner("Right", main, axe, coude=(0.35, 1.0, -0.1), vers=SOUS)
        return self._ecu(p, 0.030, 1.150, 14 - 2 * s, 9, 18 + 3 * s)

    def frappe(self, t):
        """Un coup d'estoc, la hampe sous le bras : le pied gauche avance, le bassin et l'épaule droite poussent la pique."""
        p = Guerrier()
        k = [(0, 0.0), (0.27, -0.45), (0.46, 1.0), (0.56, 1.0), (1.0, 0.0)]
        pousse = suite(t, *k)
        campe(p, suite(t, (0, PRET["bassin"]), (0.26, (0.0, 0.085, -0.095)), (0.45, (0.0, -0.205, -0.170)), (0.57, (0.0, -0.215, -0.175)), (0.86, (0.0, 0.000, -0.090)), (1.0, PRET["bassin"])),
              suite(t, (0, 5.0), (0.26, 1.0), (0.46, 13.0), (0.58, 13.0), (1.0, 5.0)), 0, suite(t, (0, -26.0), (0.26, -40.0), (0.46, 4.0), (0.58, 3.0), (1.0, -26.0)),
              (suite(t, (0, 9.0), (0.26, 4.0), (0.46, 16.0), (0.58, 16.0), (1.0, 9.0)), 0, suite(t, (0, -8.0), (0.26, -19.0), (0.47, 15.0), (0.58, 14.0), (1.0, -8.0))),
              (0.125, suite(t, (0, -0.250), (0.24, -0.250), (0.43, -0.500), (0.62, -0.500), (0.86, -0.250), (1.0, -0.250)), 3.0, suite(t, (0, 0.0), (0.24, 0.0), (0.34, 0.055), (0.43, 0.0), (0.62, 0.0), (0.74, 0.050), (0.86, 0.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.26, 0.0), (0.34, -12.0), (0.43, 0.0), (1.0, 0.0))),
              (0.150, 0.250, suite(t, (0, 46.0), (0.26, 50.0), (0.46, 34.0), (0.60, 34.0), (1.0, 46.0)), 0.0, suite(t, (0, 0.0), (0.28, 0.0), (0.46, 27.0), (0.58, 27.0), (0.86, 0.0), (1.0, 0.0))))
        axe = unite(suite(t, (0, (0.050, -1.0, 0.035)), (0.27, (0.050, -1.0, 0.060)), (0.46, (0.055, -1.0, 0.020)), (0.58, (0.055, -1.0, 0.015)), (1.0, (0.050, -1.0, 0.035))))
        main = suite(t, (0, (-0.300, 0.030, 1.060)), (0.27, (-0.325, 0.215, 1.045)), (0.46, (-0.205, -0.800, 1.120)), (0.56, (-0.205, -0.815, 1.115)), (0.82, (-0.290, -0.060, 1.065)), (1.0, (-0.300, 0.030, 1.060)))
        p.tenir("Arme", main - axe * self.PRISE, axe, (0, 0, -1))
        p.empoigner("Right", main, axe, coude=(0.35 + 0.3 * max(0, pousse), 0.9 - 0.4 * max(0, pousse), -0.15 - 0.45 * max(0, pousse)), vers=SOUS)
        ouvert = suite(t, (0, 0.0), (0.16, 0.0), (0.38, 1.0), (0.62, 1.0), (0.92, 0.0), (1.0, 0.0))
        return self._ecu(p, -0.005 + 0.170 * ouvert, 1.140 + 0.055 * ouvert, 8 + 30 * ouvert, 9 + 13 * ouvert, 2 + 14 * ouvert)

    def frappe2(self, t):
        """Un coup d'estoc haut, au visage : la hampe monte à hauteur d'épaule, et tout le corps la pousse par-dessus l'écu d'en face."""
        p = Guerrier()
        campe(p, suite(t, (0, PRET["bassin"]), (0.25, (0.0, 0.080, -0.050)), (0.44, (0.0, -0.150, -0.110)), (0.55, (0.0, -0.160, -0.115)), (1.0, PRET["bassin"])),
              suite(t, (0, 5.0), (0.25, -3.0), (0.44, 9.0), (0.56, 9.0), (1.0, 5.0)), 0, suite(t, (0, -26.0), (0.25, -38.0), (0.44, 2.0), (0.56, 1.0), (1.0, -26.0)),
              (suite(t, (0, 9.0), (0.25, -5.0), (0.44, 14.0), (0.56, 14.0), (1.0, 9.0)), suite(t, (0, 0.0), (0.25, 5.0), (0.44, -4.0), (1.0, 0.0)), suite(t, (0, -8.0), (0.25, -14.0), (0.45, 15.0), (0.56, 14.0), (1.0, -8.0))),
              (0.125, suite(t, (0, -0.250), (0.22, -0.250), (0.41, -0.420), (0.62, -0.420), (0.84, -0.250), (1.0, -0.250)), 3.0, suite(t, (0, 0.0), (0.22, 0.0), (0.32, 0.045), (0.41, 0.0), (0.62, 0.0), (0.73, 0.040), (0.84, 0.0), (1.0, 0.0)), 0.0),
              (0.150, 0.250, suite(t, (0, 46.0), (0.26, 48.0), (0.46, 34.0), (0.60, 34.0), (1.0, 46.0)), 0.0, suite(t, (0, 0.0), (0.26, 0.0), (0.45, 25.0), (0.57, 25.0), (0.85, 0.0), (1.0, 0.0))))
        axe = unite(suite(t, (0, (0.050, -1.0, 0.035)), (0.25, (0.060, -1.0, -0.045)), (0.45, (0.060, -1.0, 0.030)), (0.57, (0.060, -1.0, 0.030)), (1.0, (0.050, -1.0, 0.035))))
        main = suite(t, (0, (-0.300, 0.030, 1.060)), (0.13, (-0.345, 0.050, 1.290)), (0.27, (-0.255, 0.095, 1.495)), (0.45, (-0.190, -0.660, 1.460)), (0.55, (-0.190, -0.675, 1.450)), (0.80, (-0.330, -0.060, 1.200)), (1.0, (-0.300, 0.030, 1.060)))
        haut, coup = suite(t, (0, 0.0), (0.04, 0.0), (0.24, 1.0), (0.58, 1.0), (0.86, 0.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.27, 0.0), (0.45, 1.0), (0.56, 1.0), (0.90, 0.0), (1.0, 0.0))
        p.tenir("Arme", main - axe * self.PRISE, axe, (0, 0, -1))
        p.empoigner("Right", main, axe, coude=(0.30 + 0.45 * haut, 1.0 - 0.5 * haut, -0.15 - 0.55 * haut), vers=SOUS * (1 - haut) + V(1.0, 0, 0.30) * haut)
        avance = suite(t, (0, 0.0), (0.18, 0.0), (0.36, 1.0), (0.66, 1.0), (0.92, 0.0), (1.0, 0.0))
        return self._ecu(p, -0.005 + 0.030 * haut + 0.120 * coup, 1.140 - 0.030 * haut + 0.050 * avance, 8 + 8 * haut + 18 * coup, 9 + 11 * avance, 2 + 8 * haut + 4 * coup)

    def pare(self, t):
        """Il reçoit le coup sur l'écu : l'écu monte, tout le corps se tasse derrière et recule d'un demi-pas."""
        p = Guerrier()
        choc = corps_qui_pare(p, t)
        leve = suite(t, (0, 0.0), (0.18, 1.0), (0.55, 0.9), (1.0, 0.0))
        axe = unite(V(0.050 + 0.03 * leve, -1.0, 0.035 + 0.13 * leve))
        main = V(-0.300 - 0.015 * leve, 0.030 + 0.080 * choc, 1.060 - 0.03 * leve)
        p.tenir("Arme", main - axe * self.PRISE, axe, (0, 0, -1))
        p.empoigner("Right", main, axe, coude=(0.30, 1.0, -0.15), vers=SOUS)
        return self._ecu(p, -0.005 - 0.010 * leve, 1.140 + 0.075 * leve, 8 - 6 * leve, 9 - 3 * leve + 6 * choc, 2 - 4 * choc)

    # Où ses armes se posent : leur axe, le côté qui travaille, la place, combien de temps elles tombent, de combien elles rebondissent.
    A_TERRE = {True: {"Arme": ((-0.22, -0.97, 0.0), (0, 0, -1), (-0.50, 0.62, 0.021), 0.46, 0.05), "Ecu": ((0.35, 0.94, 0.0), (0, 0, 1), (0.66, -0.62, 0.146), 0.44, 0.03)},
               False: {"Arme": ((0.30, -0.95, 0.0), (0, 0, -1), (-0.78, 1.10, 0.021), 0.46, 0.05), "Ecu": ((0.30, 0.95, 0.0), (0, 0, 1), (0.62, 0.10, 0.146), 0.44, 0.03)}}

    def _touche(self, p, u, devant):
        """Le coup l'a touché, il tient encore : la pique pique du nez ou se lève, l'écu bascule loin de lui. `u` : de 0 à 1."""
        main = V(-0.300, 0.030, 1.060) + u * (V(-0.02, -0.10, -0.13) if devant else V(-0.05, 0.13, 0.10))
        axe = unite(V(0.050, -1.0, 0.035 + u * (-0.16 if devant else 0.22)))
        p.tenir("Arme", main - axe * self.PRISE, axe, (0, 0, -1))
        p.empoigner("Right", main, axe, coude=(0.30, 1.0, -0.15), vers=SOUS)
        if devant:
            return self._ecu(p, -0.005 + 0.10 * u, 1.140 - 0.05 * u, 8 + 20 * u, 9 - 58 * u, 2 + 6 * u)
        return self._ecu(p, -0.005 + 0.16 * u, 1.140 + 0.04 * u, 8 + 34 * u, 9 + 12 * u, 2 + 14 * u)

    def joie(self, t):
        """La pique brandie à bout de bras, deux fois ; l'écu écarté, la tête haute."""
        p, saut, c = en_joie(t)
        axe = unite(V(0.10 + 0.03 * c, -0.10, 1.0))
        main = V(-0.300, -0.150, 1.610 + 0.215 * saut)
        p.tenir("Arme", main - axe * 1.16, axe, (0, -1, 0))
        p.empoigner("Right", main, axe, coude=(0.9, 0.25, -0.5))
        return self._ecu(p, 0.215, 1.130 + 0.05 * saut, 52, 9, 12 + 6 * saut)

    def grimpe(self, t):
        p = en_grimpant(t)
        sur_le_dos(p)
        return p


# ---------- L'épée ----------

def corps_de_taille(p, t):
    """Tout le corps d'un coup de taille : le poids recule et les épaules se tordent, puis le pied gauche s'élance, le bassin tourne, la
    lame suit."""
    return campe(p, suite(t, (0, PRET["bassin"]), (0.27, (-0.015, 0.080, -0.065)), (0.45, (0.010, -0.170, -0.150)), (0.60, (0.015, -0.185, -0.165)), (0.86, (0.0, 0.000, -0.090)), (1.0, PRET["bassin"])),
                 suite(t, (0, 5.0), (0.27, -1.0), (0.46, 12.0), (0.60, 13.0), (1.0, 5.0)), 0, suite(t, (0, -26.0), (0.27, -45.0), (0.46, 5.0), (0.60, 9.0), (1.0, -26.0)),
                 (suite(t, (0, 9.0), (0.27, -1.0), (0.46, 16.0), (0.60, 20.0), (1.0, 9.0)), suite(t, (0, 0.0), (0.27, -7.0), (0.46, 4.0), (0.60, 5.0), (1.0, 0.0)), suite(t, (0, -8.0), (0.27, -24.0), (0.47, 18.0), (0.60, 24.0), (1.0, -8.0))),
                 (0.125, suite(t, (0, -0.250), (0.24, -0.250), (0.43, -0.460), (0.64, -0.460), (0.87, -0.250), (1.0, -0.250)), 3.0, suite(t, (0, 0.0), (0.24, 0.0), (0.34, 0.055), (0.43, 0.0), (0.64, 0.0), (0.76, 0.050), (0.87, 0.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.26, 0.0), (0.34, -12.0), (0.43, 0.0), (1.0, 0.0))),
                 (0.150, 0.250, suite(t, (0, 46.0), (0.27, 50.0), (0.46, 34.0), (0.62, 34.0), (1.0, 46.0)), 0.0, suite(t, (0, 0.0), (0.28, 0.0), (0.46, 26.0), (0.60, 28.0), (0.87, 0.0), (1.0, 0.0))))


def corps_d_estoc(p, t, bassin=4.0, epaule=20.0):
    """Tout le corps d'un coup d'estoc : il se ramasse, puis se fend droit devant. `bassin`, `epaule` : de combien ils ont tourné, la pointe au
    but ; qui pousse à deux mains reste de profil, l'épaule gauche devant."""
    return campe(p, suite(t, (0, PRET["bassin"]), (0.26, (0.0, 0.070, -0.105)), (0.44, (0.0, -0.215, -0.175)), (0.56, (0.0, -0.225, -0.180)), (0.85, (0.0, 0.000, -0.090)), (1.0, PRET["bassin"])),
                 suite(t, (0, 5.0), (0.26, 3.0), (0.45, 13.0), (0.57, 13.0), (1.0, 5.0)), 0, suite(t, (0, -26.0), (0.26, -42.0), (0.45, bassin), (0.57, bassin - 1.0), (1.0, -26.0)),
                 (suite(t, (0, 9.0), (0.26, 8.0), (0.45, 13.0), (0.57, 13.0), (1.0, 9.0)), 0, suite(t, (0, -8.0), (0.26, -20.0), (0.46, epaule), (0.57, epaule - 1.0), (1.0, -8.0))),
                 (0.125, suite(t, (0, -0.250), (0.23, -0.250), (0.42, -0.510), (0.61, -0.510), (0.85, -0.250), (1.0, -0.250)), 3.0, suite(t, (0, 0.0), (0.23, 0.0), (0.33, 0.050), (0.42, 0.0), (0.61, 0.0), (0.73, 0.050), (0.85, 0.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.25, 0.0), (0.33, -12.0), (0.42, 0.0), (1.0, 0.0))),
                 (0.150, 0.250, suite(t, (0, 46.0), (0.26, 50.0), (0.45, 34.0), (0.59, 34.0), (1.0, 46.0)), 0.0, suite(t, (0, 0.0), (0.27, 0.0), (0.45, 28.0), (0.57, 28.0), (0.85, 0.0), (1.0, 0.0))))


def corps_qui_pare(p, t):
    """Tout le corps de qui encaisse : il se tasse, recule d'un demi-pas, revient."""
    choc = suite(t, (0, 0.0), (0.16, 0.35), (0.24, 1.0), (0.40, 0.75), (0.60, 0.45), (1.0, 0.0))
    campe(p, suite(t, (0, PRET["bassin"]), (0.18, (0.0, 0.000, -0.120)), (0.27, (0.0, 0.095, -0.150)), (0.45, (0.0, 0.105, -0.135)), (1.0, PRET["bassin"])),
          suite(t, (0, 5.0), (0.18, 9.0), (0.27, 1.0), (0.5, 4.0), (1.0, 5.0)), 0, suite(t, (0, -26.0), (0.27, -33.0), (1.0, -26.0)),
          (suite(t, (0, 9.0), (0.18, 18.0), (0.27, 11.0), (0.5, 15.0), (1.0, 9.0)), 0, suite(t, (0, -8.0), (0.27, -14.0), (1.0, -8.0))),
          (0.125, suite(t, (0, -0.250), (0.20, -0.250), (0.36, -0.130), (0.62, -0.130), (0.84, -0.250), (1.0, -0.250)), 3.0, suite(t, (0, 0.0), (0.20, 0.0), (0.28, 0.022), (0.36, 0.0), (0.62, 0.0), (0.73, 0.035), (0.84, 0.0), (1.0, 0.0)), 0.0),
          (0.150, 0.250, 46.0, 0.0, 0.0), vers=V(0, -1, -0.06))
    return choc


class AlEpee(Famille):
    """Une épée à une main : la garde, deux coups, la parade, la charge. `LAME` : l'arme qu'elle est ; `_gauche` : ce que fait l'autre bras."""

    LAME, PRISE, LONGUE, AMPLE = "Arme2", 0.089, 0.72, 0.0  # sa main, depuis le pommeau ; où finit son fourreau ; l'ampleur de ses pans
    RECUL, BOUCHE = 0.0, 0.155                              # de combien il pend en arrière ; où la ceinture le tient, depuis le pommeau
    au_cote = True

    def _gauche(self, p, nom, t):
        raise NotImplementedError

    def _au_fourreau(self, p, nom):
        p.ceindre(self.LAME, self.LONGUE, self.AMPLE, self.RECUL, self.BOUCHE)
        if nom == "fuite":
            del p.objets[self.LAME]  # son bras y battrait ; et qui fuit a tout jeté
        return p

    def pret(self, t):
        p = en_garde(t)
        a, b = onde(t), onde(t, 0.25)
        p.brandir(self.LAME, V(-0.285 + 0.006 * b, -0.150 - 0.018 * a, 1.095 + 0.010 * b), V(0.16 + 0.02 * a, -0.62, 0.76), coude=(0.45, 0.8, -0.5), prise=self.PRISE)
        return self._gauche(p, "pret", t)

    def frappe(self, t):
        """Un coup de taille, de l'épaule droite au genou gauche."""
        p = corps_de_taille(Guerrier(), t)
        main = suite(t, (0, (-0.285, -0.150, 1.095)), (0.15, (-0.350, 0.010, 1.350)), (0.29, (-0.285, 0.075, 1.520)), (0.39, (-0.225, -0.330, 1.490)), (0.47, (-0.055, -0.740, 1.250)), (0.58, (0.140, -0.690, 0.990)), (0.68, (0.175, -0.600, 0.930)), (0.84, (-0.080, -0.400, 1.030)), (1.0, (-0.285, -0.150, 1.095)))
        axe = suite(t, (0, (0.16, -0.62, 0.76)), (0.15, (-0.10, 0.05, 1.0)), (0.29, (-0.30, 0.66, 0.68)), (0.38, (-0.42, 0.10, 0.90)), (0.47, (0.18, -0.93, 0.30)), (0.57, (0.66, -0.70, -0.30)), (0.68, (0.74, -0.58, -0.32)), (0.84, (0.40, -0.74, 0.54)), (1.0, (0.16, -0.62, 0.76)))
        vers = suite(t, (0, (0.0, -0.76, -0.60)), (0.29, (0.10, -0.60, 0.60)), (0.40, (0.50, -0.85, 0.10)), (0.50, (0.72, -0.35, -0.60)), (0.66, (0.78, -0.30, -0.55)), (1.0, (0.0, -0.76, -0.60)))
        haut = suite(t, (0, 0.0), (0.20, 1.0), (0.40, 0.8), (0.55, 0.0), (1.0, 0.0))
        p.brandir(self.LAME, main, axe, coude=(0.55 + 0.35 * haut, 0.8 - 0.5 * haut, -0.45 - 0.1 * haut), vers=vers, prise=self.PRISE)
        return self._gauche(p, "frappe", t)

    def frappe2(self, t):
        """Un coup d'estoc, au corps : le bras se détend avec la fente."""
        p = corps_d_estoc(Guerrier(), t)
        main = suite(t, (0, (-0.285, -0.150, 1.095)), (0.26, (-0.330, 0.150, 1.080)), (0.45, (-0.115, -0.880, 1.215)), (0.56, (-0.115, -0.890, 1.205)), (0.82, (-0.270, -0.230, 1.090)), (1.0, (-0.285, -0.150, 1.095)))
        axe = suite(t, (0, (0.16, -0.62, 0.76)), (0.24, (0.12, -0.98, 0.14)), (0.45, (0.07, -0.99, 0.10)), (0.57, (0.07, -0.99, 0.08)), (0.80, (0.14, -0.85, 0.48)), (1.0, (0.16, -0.62, 0.76)))
        vers = suite(t, (0, (0.0, -0.76, -0.60)), (0.24, (0.15, -0.20, -1.0)), (0.45, (0.10, -0.30, -1.0)), (0.80, (0.0, -0.60, -0.80)), (1.0, (0.0, -0.76, -0.60)))
        p.brandir(self.LAME, main, axe, coude=(0.40, 0.8, -0.55), vers=vers, prise=self.PRISE, biais=40)
        return self._gauche(p, "frappe2", t)

    def pare(self, t):
        """La lame monte en travers, la pointe vers la gauche : elle reçoit le coup."""
        p = Guerrier()
        choc = corps_qui_pare(p, t)
        leve = suite(t, (0, 0.0), (0.20, 1.0), (0.55, 0.9), (1.0, 0.0))
        main = V(-0.285, -0.150, 1.095) + leve * V(0.045, -0.170, 0.260) + choc * V(0, 0.070, -0.020)
        axe = unite(V(0.16, -0.62, 0.76) * (1 - leve) + V(0.88, -0.36, 0.30) * leve)
        p.brandir(self.LAME, main, axe, coude=(0.45 + 0.35 * leve, 0.8 - 0.5 * leve, -0.5 - 0.1 * leve), vers=V(0.1, -0.75, 0.65), prise=self.PRISE, part=leve)
        return self._gauche(p, "pare", t)

    def charge(self, t):
        """On court à eux, l'épée haute."""
        p = a_la_course(t, penche=16, contre=5)
        p.fixer(V(0, -1, -0.03))
        s = math.cos(2 * math.pi * t)
        main = p.du_buste(-0.345, 0.020 + 0.040 * s, 1.440 + 0.018 * onde(t, 0.1, 2))
        p.brandir(self.LAME, main, unite(V(-0.10, 0.12 - 0.08 * s, 0.98)), coude=(0.9, 0.5, -0.5), prise=self.PRISE)
        return self._gauche(p, "charge", t)


class EpeeEtEcu(AlEpee):
    """L'épée à la main droite, un écu court au bras gauche."""

    LAME, PRISE, LONGUE, AMPLE = "Arme", 0.092, 0.90, 0.022
    A_TERRE = {True: {"Arme": ((-0.50, -0.86, 0.0), (0.86, -0.50, 0.0), (-0.46, -1.06, 0.020), 0.42, 0.05), "Ecu": ((0.35, 0.94, 0.0), (0, 0, 1), (0.78, -0.50, 0.100), 0.44, 0.03)},
               False: {"Arme": ((-0.80, 0.60, 0.0), (-0.60, -0.80, 0.0), (-0.72, 0.95, 0.020), 0.44, 0.05), "Ecu": ((0.30, 0.95, 0.0), (0, 0, 1), (0.74, 0.02, 0.100), 0.44, 0.03)}}

    def achever(self, p, nom):
        return self._au_fourreau(p, nom)

    def _ecu(self, p, x=0.020, z=1.185, cap=10.0, penche=8.0, roule=4.0):
        return p.porter_l_ecu(x, z, cap, penche, roule, armes.MONTE["petit"])

    def _gauche(self, p, nom, t):
        a, b = onde(t), onde(t, 0.25)
        if nom == "frappe":  # l'écu s'écarte : la lame passe devant lui, de droite à gauche
            ouvert = suite(t, (0, 0.0), (0.22, 0.15), (0.42, 1.0), (0.78, 1.0), (0.98, 0.0), (1.0, 0.0))
            return self._ecu(p, 0.020 + 0.235 * ouvert, 1.185 + 0.020 * ouvert, 10 + 50 * ouvert, 8 + 4 * ouvert, 4 + 10 * ouvert)
        if nom == "frappe2":
            ouvert = suite(t, (0, 0.0), (0.16, 0.0), (0.38, 1.0), (0.62, 1.0), (0.92, 0.0), (1.0, 0.0))
            return self._ecu(p, 0.020 + 0.170 * ouvert, 1.185 + 0.055 * ouvert, 10 + 32 * ouvert, 8 + 9 * ouvert, 4 + 12 * ouvert)
        if nom == "charge":
            s = math.cos(2 * math.pi * t)
            return self._ecu(p, 0.045, 1.200, 16 - 2 * s, 8, 16 + 3 * s)
        return self._ecu(p, z=1.185 + 0.006 * b, cap=10 + 1.5 * a)

    def _a_l_epaule(self, p, main, axe):
        """La lame repose sur l'épaule droite, le plat contre elle."""
        return p.brandir(self.LAME, main, axe, coude=(0.42, 0.65, -0.80), vers=V(0.35, -0.90, -0.10), prise=self.PRISE, biais=20)

    def garde(self, t):
        p = au_repos(t)
        c = 0.5 * onde(t)
        self._a_l_epaule(p, p.du_buste(-0.292, -0.185, 1.065), unite(V(0.055 + 0.01 * c, 0.33, 0.94)))
        return self._ecu(p, 0.060, 1.170 + 0.003 * onde(t, 0.1, 2), 28 + 2 * c, 6, 6)

    def marche(self, t):
        p = au_pas(t)
        s = math.cos(2 * math.pi * t)
        self._a_l_epaule(p, p.du_buste(-0.295, -0.190 + 0.012 * s, 1.065), unite(V(0.055, 0.33, 0.94)))
        return self._ecu(p, 0.200, 1.172 + 0.006 * onde(t, 0.1, 2), 54 + 2 * onde(t), 7, 4)

    def course(self, t):
        p = a_la_course(t)
        p.fixer(V(0, -1, -0.05))
        s = math.cos(2 * math.pi * t)
        p.brandir(self.LAME, p.du_buste(-0.305, -0.120 + 0.050 * s, 1.050), unite(V(-0.02, -0.30 - 0.06 * s, 0.95)), coude=(0.45, 0.9, -0.5), prise=self.PRISE)
        return self._ecu(p, 0.105, 1.140 + 0.010 * onde(t, 0.2, 2), 34 - 3 * s, 7, 14 + 4 * s)

    def pare(self, t):
        """Il reçoit le coup sur l'écu, la lame en arrière, prête à répondre."""
        p = Guerrier()
        choc = corps_qui_pare(p, t)
        leve = suite(t, (0, 0.0), (0.18, 1.0), (0.55, 0.9), (1.0, 0.0))
        main = V(-0.285, -0.150, 1.095) + leve * V(-0.030, 0.110, 0.080) + choc * V(0, 0.060, -0.020)
        axe = unite(V(0.16, -0.62, 0.76) * (1 - leve) + V(0.02, -0.18, 0.98) * leve)
        p.brandir(self.LAME, main, axe, coude=(0.55, 0.8, -0.5), prise=self.PRISE)
        return self._ecu(p, 0.020 - 0.030 * leve, 1.185 + 0.180 * leve, 10 - 6 * leve, 8 - 2 * leve + 8 * choc, 4 - 4 * choc)

    def _touche(self, p, u, devant):
        main = V(-0.285, -0.150, 1.095) + u * (V(0.02, -0.10, -0.14) if devant else V(-0.07, 0.12, 0.12))
        axe = unite(V(0.16, -0.62, 0.76) + u * (V(0.10, -0.30, -0.60) if devant else V(-0.25, 0.40, 0.15)))
        p.brandir(self.LAME, main, axe, coude=(0.45, 0.8, -0.5), prise=self.PRISE)
        if devant:
            return self._ecu(p, 0.020 + 0.10 * u, 1.185 - 0.05 * u, 10 + 20 * u, 8 - 50 * u, 4 + 6 * u)
        return self._ecu(p, 0.020 + 0.16 * u, 1.185 + 0.04 * u, 10 + 34 * u, 8 + 12 * u, 4 + 14 * u)

    def joie(self, t):
        """L'épée brandie à bout de bras, deux fois ; l'écu écarté, la tête haute."""
        p, saut, c = en_joie(t)
        p.brandir(self.LAME, V(-0.300, -0.150, 1.640 + 0.215 * saut), unite(V(0.16 + 0.05 * c, -0.12, 0.97)), coude=(0.9, 0.25, -0.5), prise=self.PRISE)
        return self._ecu(p, 0.225, 1.170 + 0.05 * saut, 52, 7, 12 + 6 * saut)

    def grimpe(self, t):
        return sur_le_dos(en_grimpant(t), haut=1.16, recul=0.235)


# ---------- Les gens de trait ----------

class Tireur(AlEpee):
    """Un homme de trait en mêlée : son arme est dans son dos, sa main gauche est libre. `_au_dos` : comment il la porte ; `POINTE` : sa lame."""

    POINTE = "épée courte"

    def _au_dos(self, p):
        raise NotImplementedError

    def _gauche(self, p, nom, t):
        """La main libre : devant la poitrine en garde ; elle s'ouvre et recule quand l'autre frappe, et couvre le visage à la parade."""
        r = V(0.205, -0.330, 1.170)
        if nom in ("frappe", "frappe2"):
            k = suite(t, (0, 0.0), (0.26, -0.25), (0.47, 1.0), (0.62, 1.0), (1.0, 0.0))
            p.lacher("Left", r + k * (V(0.150, 0.170, -0.060) if k > 0 else V(0.02, 0.24, -0.02)), coude=(0.8, 0.5, -0.5))
        elif nom == "pare":
            k = suite(t, (0, 0.0), (0.20, 1.0), (0.55, 0.9), (1.0, 0.0))
            p.lacher("Left", r + k * V(-0.030, 0.010, 0.190), coude=(0.9, -0.1, -0.6))
        elif nom == "charge":
            s = math.cos(2 * math.pi * t)
            p.lacher("Left", p.du_buste(0.215, -0.170 + 0.130 * s, 1.110 - 0.050 * s), coude=(0.35, 1.0, -0.4))
        else:
            p.lacher("Left", r + V(0, 0.010 * onde(t), 0.012 * onde(t, 0.25)), coude=(0.8, 0.3, -0.6), doigts=V(-0.42, -0.85, 0.30), paume=V(-0.85, 0.40, -0.05))
        return self._au_dos(p)

    def grimpe(self, t):
        return self._au_dos(en_grimpant(t))

    def _lame(self, p):
        """Où est la pointe de sa lame ; sans elle, sa main."""
        return p.sur(self.LAME, armes.POINTES[self.POINTE]) if self.LAME in p.objets else p.monde()[1][RANG["RightHand"]]


# ---------- L'arbalète ----------

class Arbalete(Tireur):
    """L'arbalète à étrier. En rang, à l'épaule ; en mêlée, au dos, et l'épée courte sort du fourreau. `vise` : prêt à tirer, l'arme chargée ;
    c'est là qu'un tireur attend entre deux traits."""

    MESURES = {"vise": (2.4, 15, 0, True), "tire": (1.8, 24, 0, False), "recharge": (4.0, 20, 0, False)}
    INSTANTS = {**Famille.INSTANTS, "tire": 0.50}
    POING, DEVANT = 0.245, 0.600        # où ses mains tiennent l'arbrier : la droite sur la clé, la gauche devant la noix
    # Le talon, où elle pointe, où va son dessus : à la hanche, en joue, baissée, le nez à terre.
    HANCHE = V(-0.205, 0.060, 1.175), V(0.085, -0.985, -0.045), V(-0.10, 0, 1.0)
    JOUE = V(-0.148, 0.045, 1.432), V(0.095, -0.985, 0.075), V(-0.06, 0, 1.0)
    BASSE = V(-0.215, 0.055, 1.090), V(0.20, -0.92, -0.33), V(-0.10, -0.30, 0.92)
    TERRE = V(0.240, -0.540, 0.868), V(-0.155, 0.075, -0.856), V(-0.08, -0.99, -0.08)

    LACHE = {True: 0.22, False: 0.18}
    A_TERRE = {True: {"Arme": ((0.12, -0.99, 0.0), (0, 0, 1), (0.80, -0.50, 0.060), 0.44, 0.04)}, False: {"Arme": ((0.30, -0.95, 0.0), (0, 0, 1), (-0.52, -0.38, 0.060), 0.46, 0.04)}}

    def achever(self, p, nom):
        if "Arme" in p.objets:
            r, o = p.objets["Arme"]
            A, tend = armes.ARBALETE, p.corde
            p.objets["Corde"] = r, o + r @ V(0, 0, (A["noix"] - A["repos"]) * tend)
            for s, bras in ((1, "Bras1"), (-1, "Bras2")):
                tour, pivot = ry(s * A["plie"] * tend ** 1.25), V(s * A["bras"], 0.004, A["arc"])
                p.objets[bras] = r @ tour, o + r @ (pivot - tour @ pivot)
            if p.trait == "couché":
                p.objets["Trait"] = r, o
        return self._au_fourreau(p, nom)

    def fer(self, p, nom):
        """D'où part le trait, où porte la lame."""
        return p.sur("Arme", armes.ARBALETE["etrier"]) if nom == "tire" else self._lame(p)

    def _porter(self, p, talon, axe, dessus, corde=0.0, trait=None):
        """L'arbalète, et les mains qui la tiennent."""
        p.tenir("Arme", talon, axe, dessus)
        p.corde, p.trait = corde, trait
        self._serrer(p)
        return self._porter_dessous(p)

    def _serrer(self, p):
        """La main droite sur la clé."""
        return p.empoigner("Right", p.sur("Arme", self.POING, y=0.014), p.axe("Arme"), coude=(0.75, 0.55, -0.45))

    def _porter_dessous(self, p):
        """La main gauche sous l'arbrier, la paume en l'air."""
        r = p.objets["Arme"][0]
        return p.empoigner("Left", p.sur("Arme", self.DEVANT, y=0.010), r[:, 2], coude=(0.25, 0.30, -1.0), vers=r[:, 0] - 0.25 * r[:, 1])

    def _au_dos(self, p):
        """Pendue en travers du dos, l'arc à hauteur des épaules."""
        r, _ = p.monde()
        b, axe = r[RANG["Spine2"]], unite(V(0.20, 0.05, 0.97))
        p.objets["Arme"] = b @ couche(axe, (0, 1, 0)), p.du_buste(*(V(0.045, 0.246, 1.375) - axe * armes.ARBALETE["arc"]))
        return p

    def garde(self, t):
        """L'arbalète à l'épaule, l'autre main sur le pommeau."""
        p = au_repos(t)
        return self._a_l_epaule(p, 0.006 * onde(t, 0.1, 2))

    def _a_l_epaule(self, p, souffle=0.0):
        _, q = p.monde()
        dessus_de_l_epaule = q[RANG["RightArm"]] + V(0.010, 0.010, 0.122 + souffle)
        axe = unite(V(-0.115, 0.70, 0.62))
        p.tenir("Arme", dessus_de_l_epaule - axe * 0.420, axe, V(0.0, -0.62, 0.70))
        p.corde, p.trait = 0.0, None
        p.empoigner("Right", p.sur("Arme", 0.060, y=0.004), p.axe("Arme"), coude=(0.40, 0.45, -0.95))
        p.ceindre(self.LAME)
        p.empoigner("Left", p.sur(self.LAME, 0.080), -p.axe(self.LAME), coude=(0.95, 0.55, -0.35))
        return p

    def marche(self, t):
        p = au_pas(t)
        self._a_l_epaule(p, 0.006 * onde(t, 0.1, 2))
        return p

    def course(self, t):
        """On court, l'arbalète en travers de la poitrine, dans les deux mains."""
        p = a_la_course(t)
        p.fixer(V(0, -1, -0.05))
        s = math.cos(2 * math.pi * t)
        b = p.monde()[0][RANG["Spine2"]]
        axe = unite(b @ V(0.66, -0.42 + 0.03 * s, 0.62))
        talon = p.du_buste(-0.265, -0.165 + 0.020 * s, 0.985 + 0.010 * onde(t, 0.1, 2))
        return self._porter(p, talon, axe, b @ V(-0.25, -0.95, -0.35))

    def _corps_du_tireur(self, p, joue, bassin=(0.0, 0.015, -0.075), recul=0.0):
        """Le corps, de l'arme à la hanche (`joue` = 0) à la joue contre l'arbrier (1)."""
        campe(p, V(*bassin) + V(0, 0.018 * joue + 0.030 * recul, 0.030 * joue), 4 - 1 * joue - 3 * recul, 0, -30 - 6 * joue, (8 - 1 * joue - 4 * recul, -3 * joue, -10 - 6 * joue))
        return p.fixer(V(0, -1, -0.02 - 0.02 * joue), roule=-13 * joue, plus_bas=7 * joue)

    @staticmethod
    def _entre(a, b, u):
        return tuple(x + (y - x) * u for x, y in zip(a, b))

    def vise(self, t):
        """Prêt à tirer : chargée, à la hanche, il guette."""
        a, b = onde(t), onde(t, 0.25)
        p = self._corps_du_tireur(Guerrier(), 0.0, (0.0, 0.015 - 0.010 * a, -0.075 - 0.008 * b))
        talon, axe, dessus = self.HANCHE
        return self._porter(p, talon + V(0, -0.006 * a, 0.007 * b), axe + V(0.012 * a, 0, 0.010 * b), dessus, 1.0, "couché")

    def tire(self, t):
        """Il épaule, vise, serre la clé ; l'arc claque, l'arme saute et il la baisse."""
        joue = suite(t, (0, 0.0), (0.22, 1.0), (0.64, 1.0), (0.92, 0.0), (1.0, 0.0))
        recul = suite(t, (0, 0.0), (0.50, 0.0), (0.535, 1.0), (0.66, 0.15), (0.80, 0.0), (1.0, 0.0))
        p = self._corps_du_tireur(Guerrier(), joue, recul=recul)
        bas = suite(t, (0, 0.0), (0.64, 0.0), (0.98, 1.0), (1.0, 1.0))
        etat = self._entre(self._entre(self.HANCHE, self.BASSE, bas), self.JOUE, joue)
        tremble = suite(t, (0, 0.0), (0.26, 0.0), (0.34, 1.0), (0.46, 0.3), (0.50, 0.0), (1.0, 0.0))
        talon = etat[0] + recul * V(0, 0.032, 0.008) + tremble * V(0, 0, 0.004)
        axe = etat[1] + recul * V(0, 0, 0.055) + tremble * V(0.006, 0, 0.012)
        tendue = 1.0 if t <= 0.50 else max(0.0, 1 - (t - 0.50) / 0.012) + 0.10 * math.exp(-(t - 0.51) * 60) * math.cos((t - 0.51) * 260)
        return self._porter(p, talon, axe, etat[2], max(0.0, tendue), "couché" if t <= 0.50 else None)

    def recharge(self, t):
        """Le pied dans l'étrier, il se courbe, prend la corde à deux mains et se redresse jusqu'à la noix ; puis il pose un trait."""
        p, A = Guerrier(), armes.ARBALETE
        # Le corps : il plonge, tire la corde de tout son dos, puis se redresse avec l'arme.
        plie = suite(t, (0, 0.0), (0.115, 0.62), (0.20, 1.0), (0.275, 1.0), (0.42, 0.80), (0.475, 0.78), (0.64, 0.0), (1.0, 0.0))
        carre = suite(t, (0, 0.0), (0.12, 1.0), (0.50, 1.0), (0.64, 0.0), (1.0, 0.0))  # les épaules face à l'arme
        pose = suite(t, (0, 0.0), (0.765, 0.0), (0.865, 1.0), (0.905, 1.0), (0.985, 0.0), (1.0, 0.0))  # l'épaule droite avance quand il pose le trait
        campe(p, V(0.0, 0.015, -0.075) + plie * V(0.012, 0.030, -0.262), 4 + 45 * plie, 0, -30 + 26 * carre + 6 * pose, (8 + 33 * plie + 3 * pose, 0, -10 + 10 * carre + 20 * pose),
              (suite(t, (0, 0.125), (0.12, 0.100), (0.50, 0.100), (0.61, 0.125)), suite(t, (0, -0.250), (0.04, -0.250), (0.125, -0.335), (0.50, -0.335), (0.61, -0.250)), 3.0,
               suite(t, (0, 0.0), (0.035, 0.0), (0.085, 0.085), (0.13, 0.012), (0.50, 0.012), (0.555, 0.085), (0.61, 0.0), (1.0, 0.0)), 0.0),
              vers=V(0, -1, -0.02) + suite(t, (0, 0.0), (0.12, 1.0), (0.46, 1.0), (0.58, 0.30), (0.76, 0.20), (0.86, 0.60), (0.93, 0.45), (1.0, 0.0)) * V(0.10, 0.55, -0.95), part=1.0)
        # L'arme : le nez à terre, puis de nouveau à la hanche.
        a, b = suite(t, (0, 0.0), (0.125, 1.0), (1.0, 1.0)), suite(t, (0, 0.0), (0.50, 0.0), (0.64, 1.0), (1.0, 1.0))
        talon, axe, dessus = self._entre(self._entre(self.BASSE, self.TERRE, a), self.HANCHE, b)
        talon = talon + math.sin(math.pi * a) * V(-0.02, 0.07, 0.10) + math.sin(math.pi * b) * V(-0.06, 0.02, 0.05) + pose * V(0.020, 0.045, -0.010)
        corde = suite(t, (0, 0.0), (0.275, 0.0), (0.42, 1.0), (1.0, 1.0))
        p.tenir("Arme", talon, unite(axe), dessus)
        p.corde, p.trait = corde, "couché" if t >= 0.905 else None
        r = p.objets["Arme"][0]
        x, axe_, dos_ = r[:, 0], p.axe("Arme"), r[:, 1]
        tenue, qui_tire = A["repos"] + (A["noix"] - A["repos"]) * corde, axe_ * 0.9 + dos_ * 0.3  # où est la corde, où pointent les doigts qui la prennent
        etui, trait = p.du_bassin(-0.262, 0.035, 1.055), suite(t, (0, 0.27), (0.76, 0.27), (0.86, 0.070), (1.0, 0.070))
        bas = (0.55, 0.35, -0.6)
        p.enchainer("Left", t, [("bois", 0, 0.03), ("corde", 0.19, 0.46), ("bois", 0.61, 1)], {
            "bois": lambda: self._porter_dessous(p), "corde": lambda: p.empoigner("Left", p.sur("Arme", tenue, x=-0.075, y=-0.022), x, coude=bas, vers=qui_tire)})
        p.enchainer("Right", t, [("cle", 0, 0.12), ("corde", 0.20, 0.435), ("cle", 0.50, 0.635), ("etui", 0.715, 0.755), ("gorge", 0.865, 0.905), ("cle", 0.98, 1)], {
            "cle": lambda: self._serrer(p), "corde": lambda: p.empoigner("Right", p.sur("Arme", tenue, x=0.075, y=-0.022), -x, coude=bas, vers=qui_tire),
            "etui": lambda: p.empoigner("Right", etui, V(0.0, -0.10, 1.0), coude=(0.75, 0.75, -0.35), vers=V(0.35, -0.75, -0.2)),
            "gorge": lambda: p.empoigner("Right", p.sur("Arme", A["noix"] + 0.012 + trait, y=-0.034), axe_, coude=(0.75, 0.75, -0.35), vers=x * -0.75 + dos_ * 0.55)})
        if 0.735 <= t < 0.905:
            # Le trait est dans son poing, le fer du côté du pouce ; il y glisse jusqu'à l'empenne.
            ou, pouce = p.creux_du_poing("Right")
            tour = couche(pouce, dos_ * -1)
            p.objets["Trait"] = tour, ou - tour @ V(0, -0.0265, A["noix"] + 0.012 + trait)
        return p

    def joie(self, t):
        """L'arbalète brandie, le poing gauche en l'air."""
        p, saut, c = en_joie(t)
        axe = unite(V(0.16 + 0.03 * c, -0.22, 0.95))
        main = V(-0.320, -0.120, 1.640 + 0.190 * saut)
        p.tenir("Arme", main - axe * 0.330, axe, (0, -1, 0.1))
        p.corde, p.trait = 0.0, None
        p.empoigner("Right", main, axe, coude=(0.9, 0.25, -0.5))
        p.lacher("Left", V(0.330, -0.110, 1.560 + 0.200 * (0.5 - 0.5 * math.cos(4 * math.pi * t - 0.5))), coude=(0.9, 0.2, -0.4))
        return p

    def _touche(self, p, u, devant):
        """Touché, l'arme à la hanche : elle pique du nez, ou lui saute des mains."""
        talon, axe, dessus = self.HANCHE
        k = V(0.05, -0.10, -0.12) if devant else V(-0.03, 0.10, 0.10)
        return self._porter(p, talon + k * u, axe + V(0.05, 0, -0.45 if devant else 0.40) * u, dessus, 1.0 - u, None)


# ---------- L'arc ----------

class Arc(Tireur):
    """L'arc long. En rang, debout contre lui dans la main gauche ; en mêlée, passé en travers du dos, sa corde sur la poitrine, et la dague sort.
    `vise` : une flèche encochée, l'arc bas ; c'est là qu'un archer attend entre deux traits."""

    PRISE, LONGUE, POINTE = 0.076, 0.50, "dague"
    AMPLE, RECUL, BOUCHE = 0.008, 0.075, 0.118
    MESURES = {"vise": (2.4, 15, 0, True), "tire": (1.8, 24, 0, False), "recharge": (3.2, 20, 0, False)}
    INSTANTS = {**Famille.INSTANTS, "tire": 0.50}
    TENDUE, PLEINE = 0.215, 0.700       # à combien la corde est du bois : une flèche encochée ; bandé à l'oreille
    HAUSSE = 22.0                       # de combien de degrés il tire au-dessus de l'horizon
    # La main gauche, où irait la flèche, de combien le haut de l'arc penche à droite : à l'affût ; la flèche partie, l'arc baissé ; en encochant.
    AFFUT = V(-0.080, -0.515, 1.075), V(0.02, -0.88, -0.47), 42.0
    BASSE = V(-0.045, -0.465, 1.010), V(0.06, -0.78, -0.62), 40.0
    TRAVERS = V(-0.120, -0.430, 1.050), V(0.10, -0.80, -0.59), 58.0

    APPUIS = V(0.043, -0.160, 1.330), V(-0.003, -0.160, 1.230), V(-0.045, -0.157, 1.145)  # sur la poitrine, où sa corde touche la cape, la jaque

    LACHE = {True: 0.22, False: 0.18}
    A_TERRE = {True: {"Arme": ((0.35, -0.94, 0.0), (0.94, 0.35, 0.0), (0.62, 0.30, 0.022), 0.46, 0.04), "Trait": ((-0.25, -0.97, 0.0), (0, 0, 1), (-0.55, -0.30, 0.012), 0.40, 0.03)},
               False: {"Arme": ((0.25, -0.97, 0.0), (0.97, 0.25, 0.0), (0.74, 0.55, 0.022), 0.48, 0.04), "Trait": ((0.60, -0.80, 0.0), (0, 0, 1), (-0.48, -0.25, 0.012), 0.42, 0.03)}}

    def achever(self, p, nom):
        if "Arme" in p.objets:
            r, o = p.objets["Arme"]
            A = armes.ARC
            if p.passe is None:  # la corde fait deux brins droits, des bouts de l'arc à la flèche
                tire = max(p.corde, A["bande"])
                plis, milieu = armes.plis_de_l_arc(tire), V(0, tire, A["prise"] + A["encoche"])
            else:                # elle s'appuie sur la poitrine : l'arc plie de ce qu'il lui manque
                appuis = [r.T @ (q - o) for q in p.passe]
                plis, milieu = (armes.pli_de_l_arc_passe(appuis),) * 2, appuis[1]
            repos = V(0, A["bande"], A["prise"] + A["encoche"])
            p.objets["Corde"] = r, o + r @ (milieu - repos)
            for s, bras, brin, pli, k in ((1, "Bras1", "Corde1", plis[0], 0), (-1, "Bras2", "Corde2", plis[1], 2)):
                tour, pivot, bout = rx(-s * pli), V(0, 0, A["prise"] + s * A["pivot"]), armes.bout_de_l_arc(s)
                p.objets[bras] = r @ tour, o + r @ (pivot - tour @ pivot)
                ici = appuis[k] if p.passe is not None else (pivot + tour @ (bout - pivot) + milieu) / 2
                p.objets[brin] = r, o + r @ (ici - (bout + repos) / 2)
        return self._au_fourreau(p, nom)

    def fer(self, p, nom):
        """D'où part la flèche, où porte la lame."""
        return p.sur("Arme", armes.ARC["prise"] + armes.ARC["encoche"]) if nom == "tire" else self._lame(p)

    # ---------- Tenir l'arc ----------

    def _arc(self, p, main, vise, penche, corde=0.0, coude=(0.90, 0.30, -0.55), bascule=0.0):
        """L'arc dans la main gauche. `vise` : où irait la flèche ; `penche` : de combien son haut va vers la droite de l'archer ; `corde` : à combien
        elle est du bois ; `bascule` : de combien son haut tombe vers l'avant."""
        d = unite(vise)
        z = tourner_de(d * math.radians(penche)) @ unite(V(0, 0, 1) - d * d[2])
        if bascule:
            tour = tourner_de(np.cross(z, d) * math.radians(bascule))
            d, z = tour @ d, tour @ z
        p.tenir("Arme", np.asarray(main, float) - z * armes.ARC["prise"], z, d)
        p.corde = corde
        return p.empoigner("Left", main, z, coude=coude, vers=d)

    def _encoche(self, p):
        """Où est l'encoche de la flèche sur la corde, et où elle pointe : elle passe à gauche du bois, au-dessus de la main."""
        r, o = p.objets["Arme"]
        A = armes.ARC
        corde, bois = V(0, max(p.corde, A["bande"]), A["prise"] + A["encoche"]), V(0.0215, 0, A["prise"] + A["encoche"] + 0.003)
        return o + r @ corde, r @ unite(bois - corde)

    def _encocher(self, p):
        ou, axe = self._encoche(p)
        p.objets["Trait"] = couche(axe, p.axe("Arme")), ou
        return p

    def _sur_la_corde(self, p, coude=(0.75, 0.95, 0.10)):
        ou, axe = self._encoche(p)
        return p.empoigner("Right", ou, p.axe("Arme"), coude=coude, vers=axe)

    def _de_profil(self, leve=0.0, tire=0.0, bas=0.0, regard=(0, -1, -0.06), souffle=0.0, fouille=0.0):
        """Un archer se tient de côté, le pied gauche vers l'ennemi. `leve` : l'arc monte ; `tire` : il s'ouvre et s'appuie en arrière ; `bas` : il se
        penche sur son arc ; `fouille` : son épaule droite recule vers la trousse."""
        p = Guerrier()
        p.hanches(V(-0.012, 0.004 + 0.022 * tire, -0.052 - 0.012 * tire - 0.012 * bas + 0.004 * souffle), 3 + 3 * bas, -1 - 3 * leve, -58 - 6 * tire)
        p.dos(8 + 14 * bas - 2 * leve + 1.0 * souffle - 3 * fouille, -2 - 9 * leve - 5 * fouille, -14 - 8 * tire + 8 * bas - 12 * fouille)
        p.pied("Left", 0.070, -0.235, ouvre=-26).pied("Right", 0.080, 0.235, ouvre=74)
        return p.au_sol().fixer(V(*regard) + V(0, 0, 0.34 * leve), roule=4 * leve)

    def _a_l_oreille(self, p, hausse=1.0):
        """La main gauche et la direction de la flèche quand l'arc est bandé, la corde à l'oreille droite."""
        r, q = p.monde()
        k, h = RANG["Head"], math.radians(self.HAUSSE * hausse)
        d, oreille = V(0, -math.cos(h), math.sin(h)), q[k] + r[k] @ (V(-0.112, 0.010, 1.548) - REPOS["Head"])
        z = tourner_de(d * math.radians(10.0)) @ unite(V(0, 0, 1) - d * d[2])
        return oreille + d * self.PLEINE - z * armes.ARC["encoche"], d

    def vise(self, t):
        """Prêt à tirer : la flèche encochée, l'arc bas, il guette."""
        a, b = onde(t), onde(t, 0.25)
        p = self._de_profil(souffle=b)
        main, d, penche = self.AFFUT
        self._arc(p, main + V(0, -0.005 * a, 0.006 * b), d + V(0, 0, 0.012 * b), penche + 1.2 * a, self.TENDUE)
        return self._sur_la_corde(self._encocher(p))

    def tire(self, t):
        """Il lève l'arc en le bandant, le tient à l'oreille, lâche ; la corde claque, la main droite file en arrière, puis l'arc s'abaisse."""
        leve = suite(t, (0, 0.0), (0.24, 1.0), (0.68, 1.0), (0.97, 0.0), (1.0, 0.0))
        bande = suite(t, (0, 0.0), (0.09, 0.10), (0.37, 1.0), (0.50, 1.0), (0.80, 0.35), (1.0, 0.0))
        p = self._de_profil(leve, bande)
        haute, d_haute = self._a_l_oreille(p)
        bas = suite(t, (0, 0.0), (0.62, 0.0), (0.97, 1.0), (1.0, 1.0))
        main, d, penche = (x + (y - x) * bas for x, y in zip(self.AFFUT, self.BASSE))
        parti = suite(t, (0, 0.0), (0.50, 0.0), (0.56, 1.0), (0.70, 0.6), (0.92, 0.0), (1.0, 0.0))
        tremble = suite(t, (0, 0.0), (0.36, 0.0), (0.43, 1.0), (0.50, 0.4), (0.51, 0.0), (1.0, 0.0))
        monte = math.sin(math.pi * leve) * (1 if t < 0.4 else 0.4)  # il monte devant lui, il ne coupe pas au plus court
        main = main * (1 - leve) + haute * leve + V(-0.02, -0.02, 0.0) * monte + V(0.012, -0.014, 0.004) * parti + V(0, 0, 0.004) * tremble
        d = unite(unite(d) * (1 - leve) + d_haute * leve)
        tenue = t <= 0.50
        corde = self.TENDUE + (self.PLEINE - self.TENDUE) * bande if tenue else armes.ARC["bande"] + 0.030 * math.exp(-(t - 0.51) * 60) * math.cos((t - 0.51) * 260)
        self._arc(p, main, d, penche * (1 - leve) + 10.0 * leve, corde, coude=(0.90, 0.30, -0.55 + 0.25 * leve), bascule=11.0 * parti)
        if tenue:
            return self._sur_la_corde(self._encocher(p), coude=(0.75, 0.95, 0.10 + 0.35 * leve))
        z, oreille = p.axe("Arme"), haute - d_haute * self.PLEINE
        p.enchainer("Right", t, [("part", 0, 0.505), ("recule", 0.565, 0.61), ("libre", 0.95, 1)], {
            "part": lambda: p.empoigner("Right", oreille, z, coude=(0.75, 0.95, 0.45), vers=d_haute),
            "recule": lambda: p.empoigner("Right", oreille - d_haute * 0.085 + V(-0.045, 0, 0.010), z, coude=(0.75, 0.95, 0.35), vers=d_haute + V(-0.10, 0, 0.30)),
            "libre": lambda: self._main_vide(p)})
        return p

    def _main_vide(self, p):
        """La main droite, la flèche partie : au-dessus de la trousse."""
        return p.lacher("Right", p.du_bassin(-0.300, -0.060, 1.120), coude=(0.65, 0.95, -0.25))

    def recharge(self, t):
        """Il prend une flèche à sa trousse, la couche sur l'arc penché, la pousse et ramène l'encoche sur la corde."""
        A = armes.ARC
        bas = suite(t, (0, 0.0), (0.20, 0.35), (0.48, 0.9), (0.70, 1.0), (0.98, 0.0), (1.0, 0.0))
        fouille = suite(t, (0, 0.0), (0.19, 1.0), (0.27, 1.0), (0.42, 0.0), (1.0, 0.0))
        regard = V(0, -1, -0.06) + suite(t, (0, 0.0), (0.12, 0.6), (0.24, 0.5), (0.44, 1.0), (0.72, 1.0), (0.92, 0.0), (1.0, 0.0)) * V(-0.30, 0.42, -0.62)
        p = self._de_profil(bas=bas, regard=regard, fouille=fouille)
        a, b = suite(t, (0, 0.0), (0.40, 1.0), (1.0, 1.0)), suite(t, (0, 0.0), (0.72, 0.0), (0.98, 1.0), (1.0, 1.0))
        etat = [x + (y - x) * a for x, y in zip(self.BASSE, self.TRAVERS)]
        main, d, penche = (x + (y - x) * b for x, y in zip(etat, self.AFFUT))
        corde = suite(t, (0, A["bande"]), (0.725, A["bande"]), (0.90, self.TENDUE), (1.0, self.TENDUE))
        self._arc(p, main, d, penche, corde, coude=V(0.90, 0.30, -0.55) + math.sin(math.pi * t) * V(0.15, -0.20, 0.40))
        encoche, axe = self._encoche(p)
        dessus = p.objets["Arme"][0][:, 0]                                 # le côté gauche de l'arc : il est en haut quand l'arc penche
        plume, sort = p.du_bassin(*armes.PLUME), p.monde()[0][0] @ armes.SORT  # le bout d'une flèche dans la trousse, et où elle y pointe
        en_travers = lambda ou, vers: (lambda: p.empoigner("Right", ou, unite(p.axe("Arme") - unite(vers) * (p.axe("Arme") @ unite(vers))), coude=(0.75, 0.90, -0.15), vers=vers))
        devant = p.sens_du_buste(0, -1, 0)
        p.enchainer("Right", t, [("libre", 0, 0.03), ("trousse", 0.20, 0.245), ("sortie", 0.375, 0.385), ("couche", 0.505, 0.52), ("poussee", 0.635, 0.65), ("corde", 0.700, 1)], {
            "libre": lambda: self._main_vide(p),
            "trousse": lambda: p.empoigner("Right", plume - sort * 0.012, unite(devant - sort * (devant @ sort)), coude=(0.60, 1.0, 0.10), vers=sort),
            "sortie": lambda: p.empoigner("Right", p.du_buste(-0.330, -0.150, 1.330), p.sens_du_buste(0.55, -0.60, 0.55), coude=(0.95, 0.60, 0.05), vers=p.sens_du_buste(0.35, -0.55, -0.75)),
            "couche": en_travers(encoche + axe * 0.055 + dessus * 0.170, axe - dessus * 0.16),
            "poussee": en_travers(encoche + axe * 0.030 + dessus * 0.004, axe),
            "corde": lambda: self._sur_la_corde(p)})
        if t >= 0.225:
            # La flèche sort de son poing dans le sens de ses doigts, puis se couche sur l'arc et prend la corde.
            r, q = p.monde()
            ou = gestes.paume(r, q, "Right", 1.0)
            vers = r[RANG["RightHand"]] @ DOIGTS_AU_REPOS["Right"]
            prise_, pose = suite(t, (0, 1.0), (0.225, 1.0), (0.30, 0.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.42, 0.0), (0.505, 1.0), (1.0, 1.0))
            vers = unite(unite(vers * (1 - prise_) + sort * prise_) * (1 - pose) + unite(axe - dessus * 0.16 * suite(t, (0, 1.0), (0.505, 1.0), (0.62, 0.0), (1.0, 0.0))) * pose)
            finie = suite(t, (0, 0.0), (0.62, 0.0), (0.700, 1.0), (1.0, 1.0))
            p.objets["Trait"] = couche(vers, p.axe("Arme")), (ou + vers * 0.008) * (1 - finie) + encoche * finie
        return p

    # ---------- Le reste ----------

    def _au_dos(self, p):
        """Passé en travers du dos, la corde devant : elle monte vers l'épaule gauche et descend sous le bras droit."""
        b, axe = p.monde()[0][RANG["Spine2"]], unite(V(0.43, 0.02, 0.90))
        p.objets["Arme"] = b @ couche(axe, (0, 1, 0)), p.du_buste(*(V(0.0, 0.212, 1.240) - axe * armes.ARC["prise"]))
        p.passe = [p.du_buste(*q) for q in self.APPUIS]
        return p

    def garde(self, t):
        """L'arc debout, son bout à terre ; l'autre main sur la trousse."""
        p = au_repos(t)
        c = 0.5 * onde(t)
        p.tenir("Arme", V(0.335, -0.165, 0.004), V(0.020 + 0.010 * c, 0.020 + 0.004 * onde(t, 0.3), 1.0), V(0.45, -0.89, 0))
        p.empoigner("Left", p.sur("Arme", 1.170, y=armes.bois_de_l_arc(1.170)), p.axe("Arme"), coude=(0.55, 0.50, -0.85))
        r = p.monde()[0][0]
        return p.lacher("Right", p.du_bassin(-0.292, 0.020, 0.985), coude=(0.55, 1.0, -0.20), doigts=r @ V(0.10, -0.35, -0.93), paume=r @ V(0.95, 0.10, 0.05))

    def marche(self, t):
        """L'arc à l'épaule gauche, la corde au-dessus."""
        p = au_pas(t)
        _, q = p.monde()
        axe = unite(V(0.04, 0.58, 0.81))
        epaule = q[RANG["LeftArm"]] + V(0.004, -0.010, 0.122)
        p.tenir("Arme", epaule - axe * 0.880, axe, V(0, 0.81, -0.58))
        p.empoigner("Left", p.sur("Arme", 0.440, y=armes.bois_de_l_arc(0.440)), axe, coude=(0.95, 0.45, -0.60))
        return gestes.balancer(p, t, "Right", ecart=18)

    def course(self, t):
        """On court, l'arc au bout du bras."""
        p = a_la_course(t)
        p.fixer(V(0, -1, -0.05))
        s = math.cos(2 * math.pi * t)
        axe = unite(V(0.10, -0.86, 0.46 + 0.05 * s))
        main = p.du_buste(0.315, -0.060 + 0.090 * s, 0.985)
        p.tenir("Arme", main - axe * armes.ARC["prise"], axe, V(0.10, -0.45, -0.90))
        p.empoigner("Left", main, axe, coude=(0.35, 1.0, -0.4))
        return p.lacher("Right", p.du_buste(-0.240 + 0.055 * s, -0.110 - 0.165 * s, 1.120 + 0.115 * s), coude=(0.60, 1.0, -0.45))

    def joie(self, t):
        """L'arc brandi, le poing droit en l'air."""
        p, saut, c = en_joie(t)
        axe = unite(V(-0.20 + 0.03 * c, -0.16, 0.95))
        main = V(0.330, -0.130, 1.640 + 0.190 * saut)
        p.tenir("Arme", main - axe * armes.ARC["prise"], axe, V(0.6, -0.8, 0))
        p.empoigner("Left", main, axe, coude=(0.9, 0.25, -0.5))
        return p.lacher("Right", V(-0.330, -0.110, 1.560 + 0.200 * (0.5 - 0.5 * math.cos(4 * math.pi * t - 0.5))), coude=(0.9, 0.2, -0.4))

    def _touche(self, p, u, devant):
        """Touché, une flèche encochée : l'arc pique du nez, ou se lève."""
        main = V(0.075, -0.560, 1.080) + u * (V(0.03, -0.04, -0.12) if devant else V(0.03, 0.15, 0.10))
        self._arc(p, main, V(0.02, -0.82, -0.40 + u * (-0.45 if devant else 0.50)), 34.0, self.TENDUE + (armes.ARC["bande"] - self.TENDUE) * u)
        return self._sur_la_corde(self._encocher(p))


# ---------- L'arme d'hast à deux mains ----------

def corps_de_haut(p, t):
    """Tout le corps d'un coup de haut en bas : il se grandit, l'arme derrière la tête, puis s'abat sur le pied gauche qui avance."""
    return campe(p, suite(t, (0, PRET["bassin"]), (0.28, (0.0, 0.065, -0.035)), (0.46, (0.0, -0.165, -0.150)), (0.60, (0.0, -0.185, -0.190)), (0.86, (0.0, 0.000, -0.095)), (1.0, PRET["bassin"])),
                 suite(t, (0, 5.0), (0.28, -4.0), (0.46, 13.0), (0.60, 19.0), (1.0, 5.0)), 0, suite(t, (0, -26.0), (0.28, -36.0), (0.46, -14.0), (0.60, -9.0), (1.0, -26.0)),
                 (suite(t, (0, 9.0), (0.28, -11.0), (0.46, 17.0), (0.60, 25.0), (1.0, 9.0)), 0, suite(t, (0, -8.0), (0.28, -12.0), (0.46, 2.0), (0.60, 6.0), (1.0, -8.0))),
                 (0.125, suite(t, (0, -0.250), (0.24, -0.250), (0.43, -0.455), (0.66, -0.455), (0.88, -0.250), (1.0, -0.250)), 3.0, suite(t, (0, 0.0), (0.24, 0.0), (0.34, 0.060), (0.43, 0.0), (0.66, 0.0), (0.77, 0.050), (0.88, 0.0), (1.0, 0.0)), suite(t, (0, 0.0), (0.26, 0.0), (0.34, -12.0), (0.43, 0.0), (1.0, 0.0))),
                 (0.150, 0.250, suite(t, (0, 46.0), (0.28, 50.0), (0.46, 36.0), (0.62, 36.0), (1.0, 46.0)), 0.0, suite(t, (0, 0.0), (0.28, 0.0), (0.46, 24.0), (0.62, 28.0), (0.88, 0.0), (1.0, 0.0))), part=1.0)


class Hast(Famille):
    """Une hache d'armes ou une vouge, dans les deux mains : la gauche devant, la droite à la hanche. `arriere`, `devant` : où elles tiennent
    le bois, depuis son talon ; `droite` : où la droite le tient quand l'arme est debout ; `epaule` : ce que l'homme a d'épais sur l'épaule ;
    `epee` : il en a une au côté."""

    PRETE = V(-0.265, 0.020, 1.020), V(0.10, -0.86, 0.50)      # la main droite, où pointe le fer

    def __init__(self, arriere, devant, droite, epaule=0.0, epee=False):
        self.arriere, self.devant, self.droite, self.epaule, self.au_cote = arriere, devant, droite, epaule, epee
        a_plat = (0, 0, 1)
        self.A_TERRE = {True: {"Arme": ((-0.30, -0.95, 0.0), (0.95, -0.30, 0.0), (-0.42, 0.40, 0.024), 0.46, 0.05)},
                        False: {"Arme": ((0.42, -0.90, 0.0), (0.90, 0.42, 0.0), (-0.86, 0.55, 0.024), 0.46, 0.05)}}

    def achever(self, p, nom):
        if self.au_cote and nom != "fuite":
            p.ceindre(None, 0.92)
        return p

    def _tenir(self, p, main, axe, arriere=None, devant=None, roule=0.0, droit=(0.50, 0.90, -0.35), gauche=(0.60, 0.30, -0.80), vers_d=None, part_d=1.0):
        """L'arme, sa main droite en `main`, et les deux poings dessus. Le fer travaille vers le bas et l'avant ; `roule` le tourne autour du bois."""
        axe = unite(axe)
        a, d = self.arriere if arriere is None else arriere, self.devant if devant is None else devant
        p.tenir("Arme", np.asarray(main, float) - axe * a, axe, tourner_de(axe * math.radians(roule)) @ np.cross([1.0, 0, 0], axe))
        p.empoigner("Right", p.sur("Arme", a), axe, coude=droit, vers=vers_d, part=part_d)
        return p.empoigner("Left", p.sur("Arme", d), axe, coude=gauche)

    def _main_libre(self, p):
        """La gauche se repose : sur le pommeau, ou le poing à la hanche."""
        if self.au_cote:
            p.ceindre(None, 0.92)
            return p.empoigner("Left", p.sur("Fourreau", 0.090), -p.axe("Fourreau"), coude=(0.95, 0.55, -0.35))
        r = p.monde()[0][0]
        return p.lacher("Left", p.du_bassin(0.274, -0.045, 1.080), coude=(1.0, 0.55, -0.10), doigts=r @ V(-0.88, -0.05, -0.45), paume=r @ V(-0.45, 0.10, 0.88) * -1)

    def garde(self, t):
        p = au_repos(t)
        c = 0.5 * onde(t)
        p.tenir("Arme", V(-0.350, -0.165, 0.0), V(0.018 + 0.010 * c, 0.024 + 0.004 * onde(t, 0.3), 1.0), (0, -1, 0))
        p.empoigner("Right", p.sur("Arme", self.droite), p.axe("Arme"), coude=(0.42, 0.55, -0.85))
        return self._main_libre(p)

    def pret(self, t):
        p = en_garde(t)
        a, b = onde(t), onde(t, 0.25)
        main, axe = self.PRETE
        return self._tenir(p, main + V(0.004 * b, -0.016 * a, 0.010 * b), axe + V(0.012 * a, 0, 0.022 * b))

    def marche(self, t):
        p = au_pas(t)
        _, q = p.monde()
        axe = unite(V(-0.05, 0.62, 0.78))
        sur_l_epaule = q[RANG["RightArm"]] + V(-0.010, -0.010, 0.122 + self.epaule)
        p.tenir("Arme", sur_l_epaule - axe * 0.74, axe, V(0.0, -0.78, 0.62))
        p.empoigner("Right", p.sur("Arme", 0.30), axe, coude=(0.40, 0.50, -0.90))
        return self._main_libre(p) if self.au_cote else gestes.balancer(p, t, "Left", ecart=16)

    def course(self, t):
        """On court, l'arme en travers de la poitrine."""
        p = a_la_course(t)
        p.fixer(V(0, -1, -0.05))
        s = math.cos(2 * math.pi * t)
        b = p.monde()[0][RANG["Spine2"]]
        axe = unite(b @ V(0.62, -0.40 + 0.04 * s, 0.67))
        return self._tenir(p, p.du_buste(-0.225, -0.250 + 0.022 * s, 0.995 + 0.012 * onde(t, 0.1, 2)), axe, self.arriere + 0.05, self.devant - 0.05, roule=38, gauche=(1.0, 0.10, -0.30))

    def charge(self, t):
        p = a_la_course(t, penche=17, contre=5)
        p.dos(0, 0, -11)
        p.fixer(V(0, -1, -0.03))
        s = math.cos(2 * math.pi * t)
        axe = unite(V(0.09, -0.96, 0.25 + 0.015 * onde(t, 0.1, 2)))
        main = p.du_buste(-0.265, 0.010 + 0.020 * s, 1.060) * V(1, 1, 0) + V(0, 0, 1.000 + 0.012 * onde(t, 0.05, 2))
        return self._tenir(p, main, axe)

    def frappe(self, t):
        """Un coup de haut en bas : le fer passe derrière la tête et s'abat au bout des bras. La main de devant glisse vers l'autre en montant,
        et repart le long du bois quand il le relève."""
        p = corps_de_haut(Guerrier(), t)
        m, x = self.PRETE
        main = suite(t, (0, m), (0.14, (-0.270, 0.030, 1.185)), (0.28, (-0.235, 0.020, 1.370)), (0.37, (-0.215, -0.300, 1.330)), (0.46, (-0.200, -0.520, 1.010)), (0.58, (-0.205, -0.470, 0.850)), (0.68, (-0.210, -0.430, 0.860)), (0.86, (-0.250, -0.100, 0.980)), (1.0, m))
        axe = suite(t, (0, x), (0.14, (0.09, -0.32, 0.94)), (0.28, (0.10, 0.46, 0.88)), (0.37, (0.08, -0.30, 0.95)), (0.46, (0.080, -0.95, 0.30)), (0.57, (0.09, -0.97, -0.20)), (0.68, (0.09, -0.97, -0.18)), (0.86, (0.09, -0.94, 0.32)), (1.0, x))
        serre = suite(t, (0, 0.0), (0.28, 0.12), (0.46, 0.16), (0.66, 0.16), (0.90, 0.0), (1.0, 0.0))
        haut = suite(t, (0, 0.0), (0.18, 1.0), (0.36, 1.0), (0.48, 0.0), (1.0, 0.0))
        return self._tenir(p, main, axe, devant=self.devant - serre, droit=(0.50 + 0.30 * haut, 0.90 - 0.50 * haut, -0.35 - 0.20 * haut), gauche=(0.60 + 0.20 * haut, 0.30 - 0.45 * haut, -0.80 + 0.30 * haut))

    def frappe2(self, t):
        """Un coup d'estoc, à deux mains : la pointe part de la hanche et monte à la gorge."""
        p = corps_d_estoc(Guerrier(), t, bassin=-14.0, epaule=-2.0)
        m, x = self.PRETE
        main = suite(t, (0, m), (0.26, (-0.300, 0.165, 1.045)), (0.45, (-0.190, -0.630, 1.060)), (0.56, (-0.190, -0.640, 1.055)), (0.82, (-0.250, -0.100, 1.030)), (1.0, m))
        axe = suite(t, (0, x), (0.24, (0.09, -0.98, 0.20)), (0.45, (0.065, -0.985, 0.150)), (0.57, (0.065, -0.985, 0.140)), (0.80, (0.10, -0.92, 0.38)), (1.0, x))
        k = suite(t, (0, 0.0), (0.20, 0.0), (0.44, 1.0), (0.58, 1.0), (0.84, 0.0), (1.0, 0.0))  # il pousse : la paume droite passe derrière le bois
        return self._tenir(p, main, axe, devant=self.devant - 0.24 * k, droit=(0.50 + 0.40 * k, 0.90 - 0.20 * k, -0.35 - 0.30 * k), vers_d=V(0.45, -0.30, -1.0), part_d=k)

    def pare(self, t):
        """Le bois en travers, devant le visage : il reçoit le coup."""
        p = Guerrier()
        choc = corps_qui_pare(p, t)
        leve = suite(t, (0, 0.0), (0.20, 1.0), (0.55, 0.9), (1.0, 0.0))
        m, x = self.PRETE
        main = m * (1 - leve) + V(-0.320, -0.345, 1.300) * leve + choc * V(0, 0.085, -0.030) + V(0, -0.30, -0.10) * leve * (1 - leve)
        axe = unite(x) * (1 - leve) + V(0.88, -0.26, 0.40) * leve
        return self._tenir(p, main, axe, devant=self.devant + 0.08 * leve, roule=0, droit=(0.50 + 0.30 * leve, 0.90 - 0.65 * leve, -0.35 - 0.35 * leve), gauche=(0.60 + 0.20 * leve, 0.30 - 0.20 * leve, -0.80))

    def joie(self, t):
        """L'arme brandie à bout de bras, deux fois ; le poing gauche en l'air."""
        p, saut, c = en_joie(t)
        axe = unite(V(0.16 + 0.03 * c, -0.16, 0.97))
        main = V(-0.310, -0.140, 1.620 + 0.200 * saut)
        p.tenir("Arme", main - axe * (self.arriere + 0.35), axe, (0, -1, 0.1))
        p.empoigner("Right", main, axe, coude=(0.9, 0.25, -0.5))
        return p.lacher("Left", V(0.330, -0.110, 1.560 + 0.200 * (0.5 - 0.5 * math.cos(4 * math.pi * t - 0.5))), coude=(0.9, 0.2, -0.4))

    def grimpe(self, t):
        """L'arme passée dans le dos, en travers."""
        p = en_grimpant(t)
        b, axe = p.monde()[0][RANG["Spine2"]], unite(V(0.46, 0.05, 0.89))
        p.objets["Arme"] = b @ couche(axe, (0.89, 0, -0.46)), p.du_buste(*(V(0.020, 0.215 + self.epaule, 1.240) - axe * (self.devant + 0.16)))
        return p

    def _touche(self, p, u, devant):
        main, axe = self.PRETE
        return self._tenir(p, main + u * (V(0.02, -0.10, -0.13) if devant else V(-0.02, 0.10, 0.12)), unite(axe) + V(0.0, 0.0, u * (-0.42 if devant else 0.36)))


# ---------- Les familles ----------

FAMILLES = {"pique_et_ecu": PiqueEtEcu(), "épée et écu": EpeeEtEcu(), "arbalète": Arbalete(), "arc": Arc(), "hache d'armes": Hast(0.50, 1.02, 1.12, epaule=0.022, epee=True), "vouge": Hast(0.62, 1.16, 1.24)}

# nom → durée en secondes, images par seconde, vitesse où il avance, s'il boucle
MESURES = {
    "garde": (5.0, 15, 0, True), "pret": (2.0, 15, 0, True), "marche": (1.04, 24, 1.30, True), "course": (0.70, 30, 3.2, True), "charge": (0.70, 30, 3.2, True),
    "frappe": (1.15, 24, 0, False), "frappe2": (1.10, 24, 0, False), "pare": (0.80, 24, 0, False), "mort1": (1.75, 24, 0, False), "mort2": (1.70, 24, 0, False),
    "fuite": (1.92, 24, 3.4, True), "joie": (2.2, 18, 0, True), "tire": (1.8, 24, 0, False), "recharge": (3.6, 20, 0, False), "grimpe": (C_GRIMPE, 20, V_GRIMPE, True), "pousse": (1.30, 20, 0.62, True),
}


def jouer(fiche, nom, peau=None):
    """Les poses d'un geste, image par image, sa cadence, sa vitesse, son instant. `peau` : des points du corps au repos, leurs os et leurs
    parts ; un mort s'y mesure pour toucher terre sans la traverser."""
    famille = FAMILLES[fiche["tient"]]
    duree, cadence, vitesse, boucle = mesures(famille)[nom]
    n = max(2, round(duree * cadence))
    geste_ = getattr(famille, nom)
    instants = [k / n for k in range(n if boucle else n + 1)]
    if nom in ("mort1", "mort2") and peau is not None:
        coucher(famille, geste_, np.array(instants), duree, peau, nom == "mort1")
    poses = [famille.achever(p, nom) for p in adoucir([geste_(u) for u in instants], boucle, n / duree, nom.startswith("mort"))]
    for ce in ("leve", "nuque"):
        famille.__dict__.pop(ce, None)
    return poses, n / duree, vitesse, 0.0 if boucle else famille.INSTANTS.get(nom, 0.0)


def adoucir(poses, boucle, cadence, tombe=False, dure=0.075):
    """Un coude tourne autour de la ligne de l'épaule au poignet. Choisi image par image, il peut sauter d'un côté à l'autre : ici il glisse, en
    `dure` secondes environ, et la main ne bouge pas. Aux deux bouts d'un geste qui ne boucle pas, il reste où il était. Un bras qui porte
    l'écu n'est pas touché, car l'écu est lié à son avant-bras ; celui d'un homme qui `tombe` l'a lâché."""
    n, large = len(poses), max(1, round(3 * dure * cadence))
    for cote in ("Left", "Right"):
        if cote == "Left" and not tombe and any("Ecu" in p.objets for p in poses):
            continue
        h, b, m = (RANG[cote + o] for o in ("Arm", "ForeArm", "Hand"))
        mondes = [p.monde() for p in poses]
        epaule, coude, poignet = (np.array([q[k] for _, q in mondes]) for k in (h, b, m))
        axe = np.array([unite(x) for x in poignet - epaule])
        vers = coude - epaule
        vers = vers - axe * (vers * axe).sum(1)[:, None]
        rayon = np.linalg.norm(vers, axis=1)
        # L'angle du coude, dans un repère emmené d'une image à l'autre par le plus court chemin.
        u = [unite(vers[0])]
        for k in range(1, n):
            u.append(unite(gestes.mener(axe[k - 1], axe[k]) @ u[-1]))
        u = np.array(u)
        w = np.cross(axe, u)
        angle = np.unwrap(np.arctan2((vers * w).sum(1), (vers * u).sum(1)))
        poids = rayon ** 2 + 1e-5  # un bras tendu n'a pas de coude à placer
        if boucle:
            fin = gestes.mener(axe[-1], axe[0]) @ u[-1]
            tour = angle[0] - math.atan2(fin @ w[0], fin @ u[0])
            tour += 2 * math.pi * round((angle[-1] - tour) / (2 * math.pi)) - angle[0]
            k = np.arange(-large, n + large)
            avant, parts = angle[k % n] + tour * (k // n), poids[k % n]
        else:
            k = np.abs(np.arange(-large, 0)), np.arange(n), 2 * (n - 1) - np.arange(n, n + large)
            k = [np.clip(x, 0, n - 1) for x in k]
            avant, parts = np.concatenate([2 * angle[0] - angle[k[0]], angle, 2 * angle[-1] - angle[k[2]]]), np.concatenate([poids[x] for x in k])
        cloche = np.exp(-0.5 * (np.arange(-large, large + 1) / (dure * cadence)) ** 2)
        doux_ = np.convolve(avant * parts, cloche, mode="valid") / np.convolve(parts, cloche, mode="valid")
        if (np.abs(doux_ - angle) * rayon).max() < 0.008:
            continue
        for k, p in enumerate(poses):
            main = mondes[k][0][m]
            avant_bras = p._plier(cote + "Arm", cote + "ForeArm", cote + "Hand", poignet[k], u[k] * math.cos(doux_[k]) + w[k] * math.sin(doux_[k]))
            p.tours[m] = avant_bras.T @ main
            p._detordre(cote)
    return poses


def coucher(famille, geste_, instants, duree, peau, devant):
    """Un mort se pose : son tronc touche la terre sans la traverser, puis sa nuque lâche jusqu'à ce que sa tête y touche aussi. Le bras
    et le pied tombent où leur geste les envoie, la jupe s'écrase : c'est le tronc qui porte."""
    points, os_, _ = peau
    qui = lambda *noms: np.isin(os_[:, 0], [RANG[o] for o in noms])
    tronc, tete = qui("Hips", "Spine", "Spine1", "Spine2") & (points[:, 2] > 0.92), qui("Head")
    genoux = qui("LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg") & (np.abs(points[:, 2] - REPOS["LeftLeg"][2]) < 0.13)
    a_terre = np.array([suite(u * duree, (0, 0.0), (0.83, 0.0), (0.98, 1.0), (duree, 1.0)) for u in instants])
    leve, nuque = np.zeros(len(instants)), np.zeros(len(instants))
    famille.leve, famille.nuque = (lambda u: float(np.interp(u, instants, leve))), (lambda u: float(np.interp(u, instants, nuque)))
    for tour in range(7):
        poses = [geste_(u) for u in instants]
        bas = np.array([plus_bas(p, *(x[tronc] for x in peau)) for p in poses])
        a_genoux = np.array([plus_bas(p, *(x[genoux] for x in peau)) for p in poses])  # il y tombe avant de s'abattre
        leve = leve + np.maximum(np.maximum(-bas, -a_genoux - 0.012), 0) * (1 - a_terre) - bas * a_terre
        lisse = np.convolve(np.pad(leve, 2, mode="edge"), [0.12, 0.23, 0.30, 0.23, 0.12], mode="valid")
        leve = np.where(a_terre > 0.5, leve, np.maximum(leve, lisse))
        if tour > 1:
            bas = np.array([plus_bas(p, *(x[tete] for x in peau)) for p in poses])
            nuque = nuque + (1 if devant else -1) * np.degrees(np.clip(bas / 0.24, -0.3, 0.3)) * np.where(bas < 0, 1, a_terre)
            nuque = np.convolve(np.pad(np.clip(nuque, -45, 45), 1, mode="edge"), [0.2, 0.6, 0.2], mode="valid")


def plus_bas(p, points, os_, parts):
    """La hauteur du point le plus bas d'une peau dans une pose."""
    r, q = p.monde()
    r, q = np.array(r), np.array(q)
    z = np.zeros(len(points))
    for k in range(os_.shape[1]):
        z += parts[:, k] * (np.einsum("nj,nj->n", r[os_[:, k], 2], points - p.tetes[os_[:, k]]) + q[os_[:, k], 2])
    return float(np.partition(z, 3)[3])  # trois points perdus dans l'herbe ne soulèvent pas un homme


def mesures(famille):
    return {**MESURES, **getattr(famille, "MESURES", {})}


def noms_des_gestes(fiche):
    famille = FAMILLES[fiche["tient"]]
    return [nom for nom in mesures(famille) if hasattr(famille, nom)]


def cuire(fiche, tetes, vers_unity, peau=None):
    """Chaque geste, pour chaque image et chaque os, les trois lignes de sa matrice dans le repère d'Unity ; et où est la main, ou le fer."""
    tetes = np.asarray(tetes)
    objets = armes.os_de_plus(fiche)
    echelle = tetes[0][2] / REPOS["Hips"][2]
    famille, cuits = FAMILLES[fiche["tient"]], []
    for nom in noms_des_gestes(fiche):
        poses, cadence, vitesse, instant = jouer(fiche, nom, peau)
        images, mains, fers = [], [], []
        for p in poses:
            monde, places = gestes.poser(tetes, np.array(p.tours), p.bassin / p.hanche)
            lignes = [np.column_stack([vers_unity @ m @ vers_unity.T, vers_unity @ (q - m @ t)]) for m, q, t in zip(monde, places, tetes)]
            for o in objets:
                if o in p.objets:
                    r, ou = p.objets[o]
                    lignes.append(np.column_stack([vers_unity @ r @ vers_unity.T, vers_unity @ (np.asarray(ou) * echelle - r @ armes.AU_REPOS[o])]))
                else:
                    lignes.append(np.zeros((3, 4)))
            images.append(lignes)
            mains.append(gestes.paume(monde, places, "Right", echelle))
            fers.append(famille.fer(p, nom) if hasattr(famille, "fer") else p.sur("Arme", armes.POINTES[fiche["arme"]]) if "Arme" in p.objets else mains[-1])
        k = round(instant * (len(poses) - 1))
        main = fers[k] if nom in ("frappe", "frappe2", "tire") else np.mean(mains, axis=0)
        trop = max((e for p in poses for _, e, _ in p.ecarts), default=0.0)
        plie = max((a for p in poses for _, _, a in p.ecarts), default=0.0)
        if trop > 0.006 or plie > 62:
            print(f"   {fiche['id']} / {nom} : un poing manque sa prise de {trop * 1000:.0f} mm, un poignet plie à {plie:.0f}°")
        cuits.append({"nom": nom, "matrices": np.array(images), "cadence": cadence, "vitesse": vitesse * echelle, "main": vers_unity @ np.asarray(main), "instant": instant})
    return cuits


def ecrire(chemin, fiche, tetes, niveaux, cuits, empreintes, noms_d_os):
    """Le fichier `.corps`, au format de `corps.ecrire`, avec quatre niveaux, les os des armes et l'instant de chaque geste."""
    blocs, place = [], 0

    def poser(a):
        nonlocal place
        octets = a.tobytes()
        octets += b"\0" * (-len(octets) % 4)
        ici = place
        blocs.append(octets)
        place += len(octets)
        return ici
    entete = {"id": fiche["id"], "taille_m": fiche["taille_m"], "os": len(noms_d_os), "images": empreintes, "niveaux": [], "gestes": [], "prises": []}
    for n in niveaux:
        entete["niveaux"].append({
            "sommets": len(n["v"]), "indices": int(n["triangles"].size),
            "position": poser(n["v"].astype("<f4")), "normale": poser(np.column_stack([n["n"], np.zeros(len(n["n"]))]).astype("<f4")), "tangente": poser(n["t"].astype("<f4")), "uv": poser(n["uv"].astype("<f4")),
            "rangs": poser(n["os"].astype("u1")), "poids": poser(n["poids"].astype("u1")), "triangles": poser(n["triangles"].astype("<i4"))})
    debut = 0
    for c in cuits:
        entete["gestes"].append({"nom": c["nom"], "debut": debut, "images": len(c["matrices"]), "cadence": round(c["cadence"], 4), "vitesse_m_s": round(c["vitesse"], 4), "main_m": [round(float(x), 4) for x in c["main"]], "instant": c["instant"]})
        debut += len(c["matrices"])
    entete["images_de_gestes"] = debut
    entete["animation"] = poser(np.concatenate([c["matrices"] for c in cuits]).astype("<f4"))
    texte = json.dumps(entete, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    texte += b" " * (-len(texte) % 4)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(b"CORPS001" + struct.pack("<I", len(texte)) + texte + b"".join(blocs))
    print(f"{chemin.name} : " + ", ".join(f"{n['triangles'].size // 3} triangles et {len(n['v'])} sommets" for n in niveaux) + f" ; {len(cuits)} gestes, {debut} images ; {chemin.stat().st_size // 1024} Ko")
