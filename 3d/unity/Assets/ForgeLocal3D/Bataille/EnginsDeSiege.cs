using System;
using System.Collections.Generic;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // Ce qu'un assaut amène au pied des murs, et ce qu'on y a dressé : les échelles, portées à l'épaule puis levées, le bélier qui bat sa porte, les escaliers par où la garnison monte.
    // `AssautEnScene` dit où est chacun ; il ne reste ici qu'à le montrer.
    public sealed class EnginsDeSiege : MonoBehaviour
    {
        const float LONGUE = 9.4f, EPAULE = 1.32f, ENTRE_PORTEURS = 4, APPROCHE = 0.22f; // d'une échelle, sa longueur et la hauteur où on la porte ; d'une à l'autre dans une troupe en marche ; du temps qu'on met à la lever, ce qu'il en faut pour la poser à terre
        const float COURSE = 0.9f, ESCALIER_HAUT = 7.2f;                                 // ce que parcourt le balancier d'un bélier ; la hauteur pour laquelle l'escalier du kit est fait

        sealed class Echelle { public Transform objet; public float3 ou; public quaternion tour; public double tombe; } // `tombe` : quand on l'a lâchée
        sealed class Truie { public Transform toit, poutre; public float3 ou; public quaternion tour; public int coups = -1; }

        public Action<Vector3, Vector3> Coup = (_, __) => { }; // le bélier vient de frapper : où, et d'où vient le coup
        VilleDeMontagne ville; Func<float, float, float> sol; MiseEnScene scene; AssautEnScene assaut; List<Echelle>[] portees; readonly List<Echelle> levees = new List<Echelle>(), aTerre = new List<Echelle>(); readonly Dictionary<AssautEnScene.Belier, Truie> truies = new Dictionary<AssautEnScene.Belier, Truie>(); uint graine;
        public int Portees { get { int n = 0; foreach (var l in portees) n += l.Count; return n; } }
        public int Levees => levees.Count;

        // Prend l'assaut où il en est.
        public void Reprendre(VilleDeMontagne ville, Func<float, float, float> sol, MiseEnScene scene)
        {
            this.ville = ville; this.sol = sol; this.scene = scene; assaut = scene.Assaut; for (int k = transform.childCount - 1; k >= 0; k--) Destroy(transform.GetChild(k).gameObject); levees.Clear(); aTerre.Clear(); truies.Clear(); graine = 1;
            portees = new List<Echelle>[scene.Vues.Count]; for (int i = 0; i < portees.Length; i++) portees[i] = new List<Echelle>();
            if (ville.Kit.Connait("escalier_de_siege")) foreach (var e in assaut.Place.Escaliers) { var t = ville.Mouvoir("escalier_de_siege", transform, graine++); t.SetPositionAndRotation(new Vector3(e.pied.x, e.bas, e.pied.y), Quaternion.LookRotation(new Vector3(-e.sens.y, 0, e.sens.x))); t.localScale = new Vector3(1, (e.sommet - e.bas) / ESCALIER_HAUT, 1); }
            Montrer(0);
        }

        // Les engins à cet instant du film, `duree` secondes de bataille après la dernière image.
        public void Montrer(float duree)
        {
            if (assaut == null) return; double temps = scene.Film.Temps; Porter(temps, duree); Lever(); foreach (var e in aTerre) Lacher(e, temps); Battre(temps, duree);
        }

        // ---------- Les échelles ----------

        // Une troupe qui a l'ordre d'escalader marche au mur avec ses échelles, une tous les quatre mètres de son front ; elle les lâche si elle fuit ou si elle entre par ailleurs.
        void Porter(double temps, float duree)
        {
            int reste = scene.Film.Pas(scene.Film.Intervalle).Place?.Echelles ?? 0;
            for (int i = 0; i < portees.Length; i++)
            {
                var v = scene.Vues[i]; var miennes = portees[i]; bool marche = v.hommes > 0 && v.lieu == LieuDeTroupe.Dehors && v.attitude != Attitude.Deroute && v.attitude != Attitude.Partie && v.attitude != Attitude.Retiree;
                if (marche && v.echelles == 0 && miennes.Count == 0 && assaut.OrdreDe(i, scene.Film.Intervalle)?.Ordre == OrdreDeTroupe.ESCALADER) for (int l = 0, n = math.min(reste, (int)math.ceil(v.front / ENTRE_PORTEURS)); l < n; l++) { var e = Neuve(); (e.ou, e.tour) = AuBras(i, l, n); miennes.Add(e); }
                if (miennes.Count == 0) continue; reste -= miennes.Count; if (!marche) { foreach (var e in miennes) { e.tombe = temps; aTerre.Add(e); } miennes.Clear(); continue; }
                float suit = duree <= 0 ? 1 : 1 - math.exp(-duree * 4); for (int l = 0; l < miennes.Count; l++) { var e = miennes[l]; var (ou, tour) = AuBras(i, l, miennes.Count); e.ou = math.lerp(e.ou, ou, suit); e.tour = math.slerp(e.tour, tour, suit); e.objet.SetPositionAndRotation(e.ou, e.tour); }
            }
        }
        Echelle Neuve() => new Echelle { objet = ville.Mouvoir("echelle_d_assaut_" + (graine * 2654435761u >> 9) % 2, transform, graine++) };

        // Couchée entre deux files, son pied devant : c'est par lui qu'on la pose.
        (float3, quaternion) AuBras(int i, int l, int n)
        {
            var t = scene.Hommes.Troupes[i]; float large = t.files * t.espacement, x = (l - (n - 1) / 2f) * math.min(ENTRE_PORTEURS, large / n); x = (math.round(x / t.espacement + (t.files & 1) * 0.5f) - (t.files & 1) * 0.5f) * t.espacement; float2 droite = Rangs.Droite(t.face), pied = t.centre + droite * x + t.face * (LONGUE / 2 + math.sin(l * 2.7f) * 0.9f), tete = pied - t.face * LONGUE;
            float3 a = new float3(pied.x, sol(pied.x, pied.y) + EPAULE, pied.y), b = new float3(tete.x, sol(tete.x, tete.y) + EPAULE, tete.y); return (a, Debout(math.normalize(b - a), new float3(0, 1, 0)));
        }
        // Une échelle dont les montants vont dans ce sens, et dont les barreaux font face à cet autre.
        static quaternion Debout(float3 montants, float3 face) => quaternion.LookRotationSafe(math.normalizesafe(face - montants * math.dot(face, montants), new float3(0, 0, 1)), montants);

        // Celles qu'une troupe dresse : posées au pied du mur, relevées à bout de bras, puis rabattues contre un créneau.
        void Lever()
        {
            for (int n = levees.Count; n < assaut.Echelles.Count; n++) { int i = assaut.Echelles[n].troupe; Echelle e; if (portees[i].Count > 0) { e = portees[i][0]; portees[i].RemoveAt(0); } else { e = Neuve(); (e.ou, e.tour) = AuPied(assaut.Place.Rampe(assaut.Echelles[n].rampe), 0); } levees.Add(e); }
            for (int i = 0; i < portees.Length; i++) if (scene.Vues[i].echelles > 0 && portees[i].Count > 0) { foreach (var e in portees[i]) { e.tombe = scene.Film.Temps; aTerre.Add(e); } portees[i].Clear(); } // il y en avait de trop : le mur n'avait plus de place
            for (int n = 0; n < levees.Count; n++)
            {
                var e = levees[n]; var r = assaut.Place.Rampe(assaut.Echelles[n].rampe); var (ou, tour) = AuPied(r, math.saturate((r.levee - APPROCHE) / (1 - APPROCHE))); float part = math.smoothstep(0, APPROCHE, r.levee); if (part < 1) { ou = math.lerp(e.ou, ou, part); tour = math.slerp(e.tour, tour, part); } e.objet.SetPositionAndRotation(ou, tour);
            }
        }
        static (float3, quaternion) AuPied(in Rampe r, float part)
        {
            float3 pied = new float3(r.pied.x, r.bas, r.pied.y), haut = r.Creneau - pied, mur = math.normalize(new float3(haut.x, 0, haut.z)); float contre = math.atan2(math.dot(haut, mur), haut.y), droite = -0.03f, angle = part < 0.86f ? math.lerp(-1.5f, droite, math.smoothstep(0, 0.86f, part)) : math.lerp(droite, contre, math.pow((part - 0.86f) / 0.14f, 2));
            math.sincos(angle, out float s, out float c); return (pied, Debout(new float3(0, c, 0) + mur * s, mur * c - new float3(0, s, 0)));
        }

        // Lâchée, elle tombe à plat dans l'herbe.
        void Lacher(Echelle e, double temps)
        {
            float t = (float)(temps - e.tombe); if (t > 2) return; float3 montants = math.mul(e.tour, new float3(0, 1, 0)), a = e.ou, b = e.ou + montants * LONGUE; float chute = 4.9f * t * t; a.y = math.max(sol(a.x, a.z) + 0.05f, a.y - chute); b.y = math.max(sol(b.x, b.z) + 0.05f, b.y - chute); e.objet.SetPositionAndRotation(a, Debout(math.normalize(b - a), new float3(0, 1, 0)));
        }

        // ---------- Le bélier ----------

        void Battre(double temps, float duree)
        {
            foreach (var b in assaut.Beliers)
            {
                if (!truies.TryGetValue(b, out var t)) { truies[b] = t = new Truie { toit = ville.Mouvoir("belier_toit", transform, graine++), poutre = ville.Mouvoir("belier_poutre", transform, graine++) }; (t.ou, t.tour) = SurSesRoues(b); }
                float suit = duree <= 0 ? 1 : 1 - math.exp(-duree * 5); var (ou, tour) = SurSesRoues(b); t.ou = math.lerp(t.ou, ou, suit); t.tour = math.slerp(t.tour, tour, suit); float va = b.frappe ? AssautEnScene.Balancier(temps, b.porte) : 0.4f; t.toit.SetPositionAndRotation(t.ou, t.tour); t.poutre.SetPositionAndRotation(t.ou + math.mul(t.tour, new float3(0, 0.05f * math.abs(va - 0.4f), -(va - 0.4f) * COURSE)), t.tour);
                int coups = b.frappe ? AssautEnScene.Coups(temps, b.porte) : -1; if (coups > t.coups && t.coups >= 0 && duree > 0) Coup(t.ou + math.mul(t.tour, new float3(0, 1.15f, -AssautEnScene.DEMI_BELIER - 0.5f)), math.mul(t.tour, new float3(0, 0, 1))); t.coups = coups;
            }
        }
        // Son avant regarde la porte, et il suit la pente.
        (float3, quaternion) SurSesRoues(AssautEnScene.Belier b)
        {
            float2 devant = b.ou + b.vers * 2.4f, derriere = b.ou - b.vers * 2.4f; float3 a = new float3(devant.x, sol(devant.x, devant.y), devant.y), z = new float3(derriere.x, sol(derriere.x, derriere.y), derriere.y); return ((a + z) / 2, quaternion.LookRotationSafe(math.normalize(z - a), new float3(0, 1, 0)));
        }
    }
}
