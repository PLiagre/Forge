using System;
using System.Collections.Generic;
using System.Linq;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Des gens à leur poste, au camp comme aux murs : chacun refait le même tour, d'une étape à la suivante, à pied entre les deux, et chaque geste se fond dans le suivant. Il ne sait ni l'heure qu'il est dans
    // leur tour, ni la hauteur du sol sous eux : on les lui dit.
    public sealed class GensAPoste
    {
        const float MARCHE = 1.15f, PRESSE = 2.3f, GESTE = 0.4f; // leur pas, celui d'un homme pressé, en m/s ; les secondes qu'il faut pour passer d'un geste à l'autre

        // Où quelqu'un en est : `s` secondes de son tour, qui en dure `tour` et dont la première étape prend au moins `prelude`.
        public struct Moment { public float s, tour, prelude; }
        sealed class Gars { public PlanDuSiege.Homme h; public FouleDeMontagne.Passant habit; public float taille, decale; public CorpsDeMontagne.Geste[] ici, pas; public int[] charges, portees; }

        readonly FouleDeMontagne foule; readonly CorpsDeMontagne[] corps; readonly List<FouleDeMontagne.Montre>[] montres; readonly List<Gars> gens = new List<Gars>();
        readonly Func<PlanDuSiege.Homme, double, Moment> moment; readonly Func<PlanDuSiege.Homme, float2, float> hauteur;
        public int Nombre => gens.Count;

        // `chez` porte leur foule ; `moment` : où chacun en est de son tour ; `hauteur` : celle du sol sous lui, là où il passe.
        public GensAPoste(GameObject chez, VilleDeMontagne ville, CorpsDeMontagne[] corps, Func<PlanDuSiege.Homme, double, Moment> moment, Func<PlanDuSiege.Homme, float2, float> hauteur)
        {
            this.corps = corps; this.moment = moment; this.hauteur = hauteur; foule = chez.AddComponent<FouleDeMontagne>(); foule.Preparer(ville.reglages.shaderGens, ville.reglages.shaderAccessoires, corps, ville); montres = corps.Select(_ => new List<FouleDeMontagne.Montre>()).ToArray();
        }

        // Met ces gens à la place des précédents. `vetir` : l'habit d'un corps, d'après un hasard à lui.
        public void Placer(IReadOnlyList<PlanDuSiege.Homme> hommes, Func<int, uint, FouleDeMontagne.Passant> vetir)
        {
            gens.Clear(); int Rang(string charge) => charge == null ? -1 : foule.Charge(charge);
            foreach (var h in hommes)
            {
                var c = corps[h.corps]; uint graine = math.hash(new float3(h.etapes[0].ou.xz, h.corps)) | 1; var r = new Unity.Mathematics.Random(graine);
                gens.Add(new Gars { h = h, habit = vetir(h.corps, graine), taille = r.NextFloat(0.94f, 1.05f), decale = r.NextFloat(0, 20), ici = h.etapes.Select(e => c.Trouver(e.geste)).ToArray(), pas = h.etapes.Select(e => c.Trouver(e.pas ?? "marche")).ToArray(), charges = h.etapes.Select(e => Rang(e.charge)).ToArray(), portees = h.etapes.Select(e => Rang(e.porte)).ToArray() });
            }
        }

        // L'heure d'un tour qui n'attend personne.
        public static Moment AuTour(PlanDuSiege.Homme h, double temps) => new Moment { s = (float)(math.frac(temps / h.tour + h.phase) * h.tour), tour = h.tour };

        public void Animer(double temps)
        {
            foreach (var l in montres) l.Clear(); foreach (var g in gens)
            {
                var h = g.h; var e = h.etapes; int n = e.Length, j = 0; var m = moment(h, temps); float Debut(int k) => k == 0 ? 0 : m.prelude + e[k].quand * (m.tour - m.prelude); while (j + 1 < n && Debut(j + 1) <= m.s) j++;
                int avant = j > 0 ? j - 1 : n - 1; float d = m.s - Debut(j), reste = (j + 1 < n ? Debut(j + 1) : m.tour) - Debut(j); float2 de = e[avant].ou.xz, a = e[j].ou.xz; float loin = math.distance(de, a), marche = loin < 0.3f ? 0 : math.max(loin / PRESSE, math.min(loin / MARCHE, reste * 0.7f));
                var p = g.habit; int charge; float2 ou = a; float cap = e[j].cap; float horloge = (float)(temps % 3600) + g.decale;
                if (d < marche)
                {
                    float part = d / marche, vers = math.atan2(a.x - de.x, a.y - de.y); ou = math.lerp(de, a, part); cap = Tourner(e[avant].cap, vers, d / GESTE); var pas = g.pas[j]; p.geste = FouleDeMontagne.Image(pas, pas.vitesse > 0 ? part * loin / pas.vitesse : horloge, g.taille); charge = g.portees[j];
                    p.avant = d < GESTE ? Fondu(g.ici[avant], horloge, g.taille, d / GESTE) : new Vector4(0, 0, 0, 1);
                }
                else
                {
                    // Il arrive, ou il change de geste sans bouger : il se tourne, et l'ancien s'efface.
                    float la = d - marche; bool change = la < GESTE && (marche > 0 || n > 1); p.geste = FouleDeMontagne.Image(g.ici[j], horloge, g.taille); charge = g.charges[j];
                    if (change) cap = Tourner(marche > 0 ? math.atan2(a.x - de.x, a.y - de.y) : e[avant].cap, cap, la / GESTE); p.avant = change ? marche > 0 ? Fondu(g.pas[j], 0, g.taille, la / GESTE) : Fondu(g.ici[avant], horloge, g.taille, la / GESTE) : new Vector4(0, 0, 0, 1);
                }
                p.place = new Vector4(ou.x, hauteur(h, ou), ou.y, cap); montres[h.corps].Add(new FouleDeMontagne.Montre { passant = p, charge = charge });
            }
            for (int k = 0; k < montres.Length; k++) foule.Montrer(k, montres[k]);
        }
        static Vector4 Fondu(CorpsDeMontagne.Geste g, float temps, float taille, float neuf) { var v = FouleDeMontagne.Image(g, temps, taille); v.w = math.saturate(neuf); return v; }
        static float Tourner(float de, float a, float part) { float d = a - de; d -= 2 * math.PI * math.round(d / (2 * math.PI)); return de + d * math.smoothstep(0, 1, part); }
    }
}
