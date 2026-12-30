using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Ce qui ferme une cour et garde une rue : une clôture de bois chez le paysan et l'artisan, un mur coiffé de pierres chez le noble
    // et le clerc, un mur enduit chez le riche marchand, et un muret de pierre sèche là où une rue domine le vide.
    public sealed partial class CiteDeMontagne
    {
        const float CARREAU_DES_CLOTURES = 40;

        // De quoi se ferme la cour d'une maison ; un module sur deux change de dessin. `tete` : ce qui tient un mur à ses angles et à sa
        // porte, nul d'une clôture de bois.
        static (string piece, string tete) Cloture(LotDuSite l, uint g)
        {
            switch (l.Classe)
            {
                case "nobles": return ("mur_de_clos_", "pilier_de_clos");
                case "clercs": return l.Niveau > 1 ? ("mur_de_clos_", "pilier_de_clos") : ("muret_", "tete_de_muret");
                case "marchands": if (l.Niveau == 3) return ("mur_enduit_", "pilier_de_clos"); break;
                case "paysans": if (g % 3 == 0) return ("muret_", "tete_de_muret"); break;
            }
            return ("cloture_" + (l.Niveau == 1 ? g % 3 == 1 ? "perches" : "osier" : g % 4 == 0 ? "osier" : "pieux") + "_", null);
        }

        // Le portillon qui ouvre une cour par le fond, une fois sur trois : la travée qu'il prend, et le pas de sa porte au-dehors.
        const int TRAVEE_DU_PORTILLON = 1;
        static bool OuvreAuFond(LotDuSite l, uint g) => g % 3 == 0 && (Cloture(l, g).tete != null || g % 9 != 0) && l.Fond - l.Profondeur >= 2.5f;
        public static float2? PorteDeLaCour(LotDuSite l)
        {
            if (!OuvreAuFond(l, Graine(l.Rang, 21))) return null; int n = math.max(1, (int)math.round(l.Largeur / KitDeMontagne.TRAVEE)); return P(l.A) + P(l.Vers) * ((TRAVEE_DU_PORTILLON + 0.5f) * l.Largeur / n) + P(l.VersLeFond) * (l.Fond + 0.8f);
        }

        // Autour des cours, là où aucune maison ne les ferme, et au bord des rues en surplomb. Ce que porte un même carreau de ville se
        // fond ensemble. `murs` : ceux qu'on assiège, hors desquels aucune cour n'est plus close ; nuls en paix.
        Dictionary<int2, Carreau> Clotures(List<LotDuSite> batis, Voisinage voisins, float2[] murs)
        {
            const float CARREAU = CARREAU_DES_CLOTURES, T = KitDeMontagne.TRAVEE; var carreaux = new Dictionary<int2, Carreau>();
            void Poser(string piece, float2 o, float y, float angle, float etire = 1, float pente = 0)
            {
                var c = (int2)math.floor(o / CARREAU);
                if (!carreaux.TryGetValue(c, out var f)) { float2 m = (new float2(c) + 0.5f) * CARREAU; carreaux[c] = f = new Carreau { origine = new float3(m.x, Sol(m), m.y), c = new Ouvrages.Composeur(ville.Kit, Graine(c.x * 97 + c.y, 22), 1) }; }
                f.c.Poser(piece, new float3(o.x, y, o.y) - f.origine, angle, new float3(etire, 1, 1), pente: pente);
            }
            foreach (var l in batis)
            {
                float reste = l.Fond - l.Profondeur; if (reste < 2.5f || murs != null && !SolLibre.Dedans(murs, (P(l.A) + P(l.B)) / 2)) continue;
                uint g = Graine(l.Rang, 21); var (sorte, tete) = Cloture(l, g); if (tete == null && g % 9 == 0) continue; // quelques cours restent ouvertes
                float2 a = P(l.A), b = P(l.B), v = P(l.VersLeFond);
                void Ligne(float2 p, float2 q, int portillon)
                {
                    float long_ = math.distance(p, q); int n = math.max(1, (int)math.round(long_ / T)); float2 d = (q - p) / n; float angle = math.radians(Lacet(math.normalize(q - p)));
                    for (int k = 0; k < n; k++)
                    {
                        // Un portillon reste de niveau ; tout le reste suit la terre.
                        float2 o = p + d * k; float y = Sol(o), monte = Sol(o + d) - y; if (k == portillon) Poser("portillon", o, y + monte * (monte > 0 ? 0.4f : 0.6f), angle, long_ / n / T); else Poser(sorte + ((k + (int)g) & 1), o, y, angle, long_ / n / T, monte * n / long_);
                        if (tete != null && (k == portillon || k == portillon + 1) && k > 0) Poser(tete, o, y, angle);
                    }
                }
                // Le fond toujours ; un côté seulement s'il n'est pas déjà la clôture du voisin.
                float2 fa = a + v * (l.Fond - 0.15f), fb = b + v * (l.Fond - 0.15f); Ligne(fa, fb, OuvreAuFond(l, g) ? TRAVEE_DU_PORTILLON : -1);
                var gauche = voisins.Gauche(l); if (gauche == null || gauche.Rang > l.Rang || gauche.Fond < l.Fond - 3) Ligne(a + v * (l.Profondeur + 0.1f), fa, -1);
                var droite = voisins.Droite(l); if (droite == null || droite.Rang > l.Rang || droite.Fond < l.Fond - 3) Ligne(fb, b + v * (l.Profondeur + 0.1f), -1);
                if (tete != null) foreach (var coin in new[] { fa, fb }) Poser(tete, coin, Sol(coin), math.radians(Lacet(P(l.Vers))));
            }
            var murets = Murets(Site, Sol, Entrees(scenes.Scenes)); var bouts = new Dictionary<int2, (float2 ou, float y, float angle, int fois)>(); int rang = 0;
            foreach (var m in murets)
            {
                float longueur = math.distance(m.a, m.b), angle = math.radians(Lacet((m.b - m.a) / longueur)); Poser("muret_" + (rang++ & 1), m.a, m.ya, angle, longueur / T, (m.yb - m.ya) / longueur);
                foreach (var (ou, y) in new[] { (m.a, m.ya), (m.b, m.yb) }) { var cle = (int2)math.round(ou * 20); bouts[cle] = (ou, y, angle, bouts.TryGetValue(cle, out var deja) ? deja.fois + 1 : 1); }
            }
            foreach (var b in bouts.Values) if (b.fois == 1) Poser("tete_de_muret", b.ou, b.y, b.angle); // là où il s'arrête
            foreach (var q in carreaux.Values) q.Signer(); return carreaux;
        }

        // Un bout de muret, de `a` vers `b`, et la hauteur de son pied à chaque bout.
        public struct Muret { public float2 a, b; public float ya, yb; }

        // Ce qui garde les rues en surplomb : à une main de la chaussée, partout où le sol tombe de plus d'un mètre en trois pas. Il
        // s'ouvre devant une autre rue, un pont, la place, un lot, libre ou bâti, et l'entrée d'un jardin ou d'un débarcadère.
        // `entrees` : où sont ces entrées, et la demi-largeur de chacune.
        public const float PASSAGE = 1.7f; const float BORD_DU_MURET = 0.35f, SURPLOMB = 1.2f;
        public static IEnumerable<(float2 ou, float demi)> Entrees(IEnumerable<Scene> scenes) => scenes.Select(s => (s.Seuil, s.descente.HasValue ? Descente.DEHORS + 0.05f : PASSAGE));
        public static List<Muret> Murets(SiteLu site, Func<float, float, float> sol, IEnumerable<(float2 ou, float demi)> entrees = null)
        {
            var passages = entrees?.ToList() ?? new List<(float2 ou, float demi)>();
            const float T = KitDeMontagne.TRAVEE; var rend = new List<Muret>(); var place = site.Place; var ponts = LieuxDeLaCite.Ponts(site).ToList(); float S(float2 p) => sol(p.x, p.y); float2 Plan(Vector3 p) => new float2(p.x, p.y);
            bool Libre(float2 p, RueDuSite ici)
            {
                foreach (var e in passages) if (math.distance(e.ou, p) < e.demi) return false;
                foreach (var pont in ponts) { math.sincos(math.radians(pont.Cap), out float s, out float c); float2 q = p - Plan(pont.Milieu); if (math.abs(math.dot(q, new float2(c, -s))) < pont.Arches * Ouvrages.ARCHE / 2 + 0.6f && math.abs(math.dot(q, new float2(s, c))) < 3.2f) return false; }
                foreach (var r in site.Rues) if (r != ici) for (int i = 0; i + 1 < r.Axe.Length; i++) { float2 a = Plan(r.Axe[i]), e = Plan(r.Axe[i + 1]) - a; if (math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.lengthsq(e))) < r.LargeurM / 2 + 0.2f) return false; }
                foreach (var l in site.Lots) { float2 q = p - P(l.A); float x = math.dot(q, P(l.Vers)), z = math.dot(q, P(l.VersLeFond)); if (x > -0.5f && x < l.Largeur + 0.5f && z > -0.6f && z < l.Fond + 0.3f) return false; }
                return !Dedans(place, new Vector2(p.x, p.y));
            }
            foreach (var r in site.Rues)
                foreach (float cote in new[] { -1f, 1f })
                {
                    // Le bord de la rue : son axe, écarté sur la bissectrice de chacun de ses angles.
                    int n = r.Axe.Length; var bord = new float2[n]; float loin = r.LargeurM / 2 + BORD_DU_MURET;
                    for (int i = 0; i < n; i++)
                    {
                        float2 d0 = i > 0 ? math.normalizesafe(Plan(r.Axe[i]) - Plan(r.Axe[i - 1])) : default, d1 = i + 1 < n ? math.normalizesafe(Plan(r.Axe[i + 1]) - Plan(r.Axe[i])) : default; if (i == 0) d0 = d1; if (i + 1 == n) d1 = d0;
                        float2 n0 = new float2(-d0.y, d0.x), n1 = new float2(-d1.y, d1.x); bord[i] = Plan(r.Axe[i]) + (n0 + n1) * cote * loin / math.max(0.6f, 1 + math.dot(n0, n1));
                    }
                    for (int i = 0; i + 1 < n; i++)
                    {
                        float2 a = bord[i], e = bord[i + 1] - a; float longueur = math.length(e); if (longueur < T * 0.6f) continue; float2 d = e / longueur, dehors = new float2(-d.y, d.x) * cote; int m = math.max(1, (int)math.round(longueur / T)); var garde = new bool[m]; var libre = new bool[m];
                        float Pied(float2 q) => math.min(S(q - dehors * 0.6f), S(q) + 0.5f); // au niveau de la rue, sans jamais quitter la terre
                        for (int k = 0; k < m; k++)
                        {
                            float2 q = a + e * ((k + 0.5f) / m); float ici = S(q - dehors * 0.6f); bool tombe = ici - S(q + dehors * 3) > SURPLOMB || ici - S(q + dehors * 1.6f) > SURPLOMB * 0.7f;
                            bool pres = tombe || ici - S(q + dehors * 3) > SURPLOMB * 0.5f; float2 p0 = a + e * (k / (float)m), p1 = a + e * ((k + 1f) / m); libre[k] = pres && math.abs(Pied(p1) - Pied(p0)) < longueur / m * 0.5f && Libre(p0, r) && Libre(p1, r); garde[k] = tombe && libre[k];
                        }
                        // Un trou d'un pas se ferme ; un bout tout seul ne garde rien.
                        for (int k = 1; k + 1 < m; k++) if (!garde[k] && libre[k] && garde[k - 1] && garde[k + 1]) garde[k] = true;
                        for (int k = 0; k < m; k++)
                        {
                            if (!garde[k]) continue; int fin = k; while (fin < m && garde[fin]) fin++;
                            if (fin - k >= 3 || k == 0 && i > 0 || fin == m && i + 2 < n) for (int q = k; q < fin; q++) { float2 p0 = a + e * (q / (float)m), p1 = a + e * ((q + 1f) / m); rend.Add(new Muret { a = p0, b = p1, ya = Pied(p0), yb = Pied(p1) }); }
                            k = fin;
                        }
                    }
                }
            return rend;
        }
    }
}
