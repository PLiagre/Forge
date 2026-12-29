using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Le marché de la grand-place. Chaque denrée a son bout : la viande et le poisson près de l'eau, le drap et les épices près de la
    // halle, le reste entre les deux. Au milieu, ce qui se vend à même le sol, les changeurs, les tréteaux des farceurs, le pilori, le mât
    // de la foire et le parc des bêtes à vendre. Devant chaque étal, la place des chalands reste libre.
    public sealed partial class RangementDeLaCite
    {
        // Ce qu'on vend au bord de l'eau, au milieu de la place, sous la halle et autour.
        static readonly string[][] DENREES =
        {
            new[] { "etal_boucher", "etal_poisson", "etal_fromage" },
            new[] { "etal_1", "etal_poterie", "etal_0", "etal_3", "etal_fromage" },
            new[] { "etal_2", "etal_epices", "etal_fripier", "etal_0" },
        };
        static readonly string[] RESERVES = { "casier_0", "tonneau", "caisse_0", "panier_1", "casier_1", "sac_0", "caisse_1", "sac_1" };

        // Le lacet qui tourne vers `d` le devant d'une pièce.
        static float Face(float2 d) => Cap(new float2(-d.y, d.x));

        void Marche()
        {
            var r = new Random(Graine(1, 34)); var place = site.Place.Select(P).ToArray(); if (place.Length < 4) return;
            var halle = site.Communs.FirstOrDefault(c => c.Sorte == "halle"); const float PAS = 3.35f, RETRAIT = 6.3f, RAYON = 1.45f;
            var bords = Enumerable.Range(0, place.Length).Select(i => (a: place[i], b: place[(i + 1) % place.Length])).OrderByDescending(c => math.distance(c.a, c.b)).Take(2).ToArray(); float2 milieu = place.Aggregate(default(float2), (s, p) => s + p) / place.Length;
            float2 drap = halle != null ? P(halle.Milieu) : milieu; var eaux = site.Communs.Where(c => (c.Sorte == "fontaine" || c.Sorte == "puits") && Dedans(place, P(c.Milieu))).Select(c => P(c.Milieu)).OrderByDescending(p => math.distance(p, drap)).ToList(); float2 eau = eaux.Count > 0 ? eaux[0] : milieu;

            // Deux rangées d'étals le long des grands côtés, tournés vers le milieu : de deux pareils, le plus loin l'un de l'autre qu'il se peut.
            var etals = new List<(string piece, float2 ou)>();
            string Denree(float2 p)
            {
                float t = math.dot(p - eau, drap - eau) / math.max(1, math.distancesq(drap, eau)); var choix = DENREES[t < 0.3f ? 0 : t < 0.72f ? 1 : 2]; string mieux = null; float loin = -1; int debut = r.NextInt(choix.Length);
                for (int k = 0; k < choix.Length; k++) { string e = choix[(debut + k) % choix.Length]; float d = 1e9f; foreach (var (piece, ou) in etals) if (piece == e) d = math.min(d, math.distance(ou, p)); if (d > loin) { loin = d; mieux = e; } }
                return mieux;
            }
            foreach (var (a, b) in bords)
            {
                float2 d = math.normalize(b - a), dedans = new float2(-d.y, d.x); if (math.dot(milieu - a, dedans) < 0) dedans = -dedans; float cap = Face(dedans), n = math.floor((math.distance(a, b) - 12) / PAS); // l'acheteur du côté du milieu
                for (int k = 0; k < n; k++)
                {
                    float2 p = a + d * (7.5f + k * PAS) + dedans * RETRAIT; if (k % 5 == 4 || r.NextFloat() < 0.08f || PresDUnCommun(p, 2.6f) || PresDUneEntree(p, 1.7f)) continue; // un passage entre deux groupes
                    string denree = Denree(p); if (!Mettre(denree, p, cap + r.NextFloat(-3, 3), RAYON, "marché", null, true, 0.8f)) continue; etals.Add((denree, p)); Occuper(p + dedans * 2, 0.8f);
                    float2 dos = p - dedans * 1.75f; for (int q = r.NextInt(1, 4); q > 0; q--) { string piece = RESERVES[r.NextInt(RESERVES.Length)]; Mettre(piece, dos + d * r.NextFloat(-1.1f, 1.1f) - dedans * r.NextFloat(0, 0.5f), r.NextFloat(0, 360), piece.StartsWith("casier", StringComparison.Ordinal) ? 0.62f : 0.4f, "marché", null, true); }
                }
            }
            float2 axe = math.normalize(drap - eau), long_ = math.normalize(bords[0].b - bords[0].a); axe = math.abs(math.dot(axe, long_)) > 0.5f ? long_ * math.sign(math.dot(axe, long_)) : long_; // le long de la place, de l'eau vers la halle
            if (halle != null) SousLaHalle(halle, axe, ref r);
            AuMilieu(place, milieu, axe, eaux, ref r);

            // Les bêtes que l'étal attire.
            foreach (var (piece, ou) in etals) if (piece == "etal_boucher" && r.NextFloat() < 0.7f) Planter("chien_1", ou, 3.2f, r.NextFloat(0, 360), 0.5f, ref r); else if (piece == "etal_poisson" && r.NextFloat() < 0.7f) Planter("chat", ou, 2.8f, r.NextFloat(0, 360), 0.3f, ref r);
        }

        // La marchandise en vrac entre les poteaux, une charrette au bout ; devant, les changeurs et le poids de la ville.
        void SousLaHalle(OuvrageDuSite halle, float2 axe, ref Random r)
        {
            math.sincos(math.radians(halle.Cap), out float s, out float c); float2 x = new float2(c, -s), z = new float2(s, c), o = P(halle.Milieu); float demi = halle.Fermes * 1.5f; // z suit la halle
            string[] vrac = { "sac_0", "casier_0", "tonneau", "sac_1", "caisse_0", "casier_1", "panier_0", "pots" };
            for (int f = 0; f < halle.Fermes; f++)
                foreach (float cote in new[] { -3.1f, 3.1f })
                    for (int q = 0; q < 2; q++)
                    {
                        string piece = vrac[r.NextInt(vrac.Length)]; if (r.NextFloat() < 0.18f) continue;
                        Mettre(piece, o + x * (cote + r.NextFloat(-0.4f, 0.4f)) + z * (-demi + f * 3 + 0.9f + q * 1.25f + r.NextFloat(-0.15f, 0.15f)), r.NextFloat(0, 360), piece.StartsWith("casier", StringComparison.Ordinal) ? 0.6f : piece == "pots" ? 0.55f : 0.36f, "halle", null, true);
                    }
            Mettre("charrette", o + z * (demi + 3.4f), Cap(x) + 12, 1.7f, "halle", null, true, 0.8f);
            float2 devant = o - axe * ((math.abs(math.dot(axe, z)) > 0.7f ? demi : 4.5f) + 4), travers = new float2(-axe.y, axe.x); Planter("balance", devant, 5, Face(-axe), 1.3f, ref r); foreach (float cote in new[] { -3.4f, 3.4f }) Planter("table_de_changeur", devant + travers * cote, 4, Face(-axe), 0.9f, ref r, true);
        }

        // Entre les deux rangées : ce qui rassemble, puis ceux qui n'ont pour étal qu'un drap par terre.
        void AuMilieu(float2[] place, float2 milieu, float2 axe, List<float2> eaux, ref Random r)
        {
            float2 travers = new float2(-axe.y, axe.x);
            // Les tréteaux entre deux points d'eau, ou à défaut là où la place commence ; le public se tient devant.
            float2 scene = eaux.Count > 1 ? (eaux[0] + eaux[1]) / 2 : milieu - axe * 26; if (Planter("treteaux", scene, 7, Face(axe), 2.2f, ref r) is float2 t) for (int k = 0; k < 3; k++) Occuper(t + axe * (3 + 1.3f * k), 1.3f);
            Planter("mat_de_foire", milieu - axe * 6, 6, r.NextFloat(0, 360), 1.3f, ref r); if (Planter("pilori", milieu + axe * 7, 7, Face(-travers) + r.NextFloat(-20, 20), 1.45f, ref r) is float2 pilori) Planter("corbeaux", pilori, 4, r.NextFloat(0, 360), 0.65f, ref r);
            Parquer(milieu - axe * 15, 8, axe, 4, 2, new[] { "mouton_1", "mouton_0", "mouton_1", "mouton_2", "chevre_0", "mouton_0" }, 7, ref r);
            if (Planter("chariot_bache", milieu + axe * 40, 16, Cap(axe) + 90 + r.NextFloat(-25, 25), 2.3f, ref r) is float2 chariot) { Planter("mulet_bate", chariot, 5, r.NextFloat(0, 360), 1.35f, ref r); Planter("ballots", chariot, 4, r.NextFloat(0, 360), 0.9f, ref r); }
            Planter("charrette_de_tonneaux", milieu + axe * 12, 14, r.NextFloat(0, 360), 2.2f, ref r); for (int k = 0; k < 2; k++) Planter(k == 0 ? "charrette_de_foin" : "charrette", milieu + axe * r.NextFloat(-40, 40), 9, r.NextFloat(0, 360), 1.8f, ref r);
            for (int i = -9; i <= 9; i++)
                foreach (int cote in new[] { -1, 1 })
                {
                    float2 d = travers * cote, p = milieu + axe * (i * 4.3f + r.NextFloat(-0.6f, 0.6f)) + d * r.NextFloat(2.1f, 3.2f); if (r.NextFloat() < 0.3f || !Dedans(place, p)) continue;
                    if (Planter("etal_a_terre_" + r.NextInt(2), p, 0.5f, Face(d) + r.NextFloat(-14, 14), 1.1f, ref r) is float2 ou) { Occuper(ou + d * 1.5f, 0.5f); if (r.NextFloat() < 0.6f) Planter(RESERVES[r.NextInt(RESERVES.Length)], ou - d * 1.6f + axe * 0.9f, 0.6f, r.NextFloat(0, 360), 0.45f, ref r); }
                }
            for (int k = 0; k < 5; k++) Planter("pigeons", milieu + axe * r.NextFloat(-44, 44) + travers * r.NextFloat(-5, 5), 6, r.NextFloat(0, 360), 0.65f, ref r);
        }

        // Pose une pièce sur la place, au plus près d'un point voulu, à `portee` au plus : là où elle tient sans fermer une rue ni toucher
        // un bâtiment. Rend où elle est ; nul, elle n'a pas trouvé. `droit` : on cherche
        // toujours dans le même ordre, ce qui garde deux pièces symétriques.
        float2? Planter(string piece, float2 voulu, float portee, float cap, float rayon, ref Random r, bool droit = false)
        {
            const int ESSAIS = 70; var place = site.Place.Select(P).ToArray(); float tour = droit ? 0 : r.NextFloat(0, 2 * math.PI);
            for (int k = 0; k < ESSAIS; k++)
            {
                math.sincos(tour + k * 2.39996f, out float s, out float c); float2 p = voulu + new float2(c, s) * (portee * math.sqrt(k / (float)ESSAIS)); // une spirale qui couvre le disque
                if (!Dedans(place, p) || Bord(place, p) < rayon || PresDUnCommun(p, rayon + 0.3f) || PresDUneEntree(p, rayon * 0.6f)) continue; if (Mettre(piece, p, cap, rayon, "marché", null, true, math.min(0.8f, rayon * 0.6f))) return p;
            }
            return null;
        }

        // Un parc de claies de `n` travées sur `m`, le long de `u`, et dedans les bêtes à vendre.
        void Parquer(float2 voulu, float portee, float2 u, int n, int m, string[] betes, int combien, ref Random r)
        {
            const float T = KitDeMontagne.TRAVEE; const int ESSAIS = 70; var place = site.Place.Select(P).ToArray(); float2 v = new float2(-u.y, u.x), demi = new float2(n, m) * T / 2; float rayon = math.length(demi) + 0.2f, tour = r.NextFloat(0, 2 * math.PI);
            for (int k = 0; k < ESSAIS; k++)
            {
                math.sincos(tour + k * 2.39996f, out float s, out float c); float2 p = voulu + new float2(c, s) * (portee * math.sqrt(k / (float)ESSAIS)); if (!Dedans(place, p) || Bord(place, p) < rayon || PresDUnCommun(p, rayon) || PresDUneEntree(p, rayon * 0.7f) || !Tient(p, rayon, null, true)) continue;
                for (int i = 0; i < n; i++) foreach (int cote in new[] { -1, 1 }) Aligner("claie", p + u * ((i + 0.5f) * T - demi.x) + v * (demi.y * cote), Cap(u) + (cote > 0 ? 180 : 0), 0.4f, "marché");
                for (int i = 0; i < m; i++) foreach (int cote in new[] { -1, 1 }) Aligner("claie", p + v * ((i + 0.5f) * T - demi.y) + u * (demi.x * cote), Cap(u) + (cote > 0 ? 90 : -90), 0.4f, "marché");
                var eux = new List<float2>();
                for (int essai = 0; essai < 60 && eux.Count < combien; essai++) { float2 q = p + u * r.NextFloat(-demi.x + 0.75f, demi.x - 0.75f) + v * r.NextFloat(-demi.y + 0.62f, demi.y - 0.62f); if (eux.Any(e => math.distance(e, q) < 0.92f)) continue; Details.Add(new Detail { piece = betes[eux.Count % betes.Length], ou = new float3(q.x, Assise(q, 0.3f), q.y), cap = Cap(u) + (r.NextBool() ? 90 : -90) + r.NextFloat(-28, 28), rayon = 0.45f, raison = "marché" }); eux.Add(q); }
                Occuper(p, rayon); return;
            }
        }

        bool PresDUnCommun(float2 p, float marge)
        {
            foreach (var c in site.Communs)
            {
                float2 q = p - P(c.Milieu); math.sincos(math.radians(c.Cap), out float s, out float co); float2 l = math.abs(new float2(q.x * co - q.y * s, q.x * s + q.y * co));
                float2 demi = c.Sorte == "halle" ? new float2(4.5f, c.Fermes * 1.5f) : c.Sorte == "eglise" ? new float2(4.5f, c.Travees * 1.5f + 3) : c.Sorte == "clocher" ? new float2(c.Travees * 0.75f) : c.Sorte == "grenier" ? new float2(2.6f, 3) : new float2(1.5f);
                if (math.all(l < demi + marge)) return true;
            }
            return false;
        }

        // Dans le passage que garde une rue qui débouche sur la place, à `marge` près.
        bool PresDUneEntree(float2 p, float marge)
        {
            var place = site.Place.Select(P).ToArray();
            foreach (var r in site.Rues)
            {
                float2 a = new float2(r.Axe[0].x, r.Axe[0].y), d = math.normalize(a - new float2(r.Axe[1].x, r.Axe[1].y)); if (!Dedans(place, a) && Bord(place, a) > 3) continue;
                float t = math.dot(p - a, d); if (t > -2 && t < 15 && math.distance(p, a + d * t) < r.LargeurM / 2 + marge) return true;
            }
            return false;
        }
    }
}
