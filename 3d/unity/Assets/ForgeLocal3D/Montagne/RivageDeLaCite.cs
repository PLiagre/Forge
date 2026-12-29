using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Le bord de l'eau et celui des routes : les pontons et les barques, l'auge et les seaux autour des puits ; hors des murs, un calvaire
    // en vue de chaque porte, un oratoire sur les autres chemins, et des marchands de passage qui campent.
    public sealed partial class RangementDeLaCite
    {
        const float FLOTTAISON = 0.05f; // ce qu'une barque à fond plat enfonce ; plus bas, l'eau passerait par-dessus son plancher
        const float QUAI = 0.45f;       // le tablier d'un ponton au-dessus de l'eau

        // Vrai si la terre ne monte ni ne descend de plus de `jeu` mètres, d'un bout à l'autre de ce disque.
        bool Plat(float2 p, float rayon, float jeu)
        {
            float bas = sol(p.x, p.y), haut = bas;
            for (int k = 0; k < 8; k++) { math.sincos(k * math.PI / 4, out float s, out float c); float y = sol(p.x + c * rayon, p.y + s * rayon); bas = math.min(bas, y); haut = math.max(haut, y); }
            return haut - bas <= jeu;
        }

        // La rivière au plus près d'un point : à combien il est de son axe, dans quel sens elle va, et son niveau.
        (float loin, float2 cours, float niveau) Riviere(float2 p)
        {
            (float loin, float2 cours, float niveau) mieux = (1e9f, default, 0);
            for (int i = 0; i + 1 < site.Eau.Length; i++) { float2 a = new float2(site.Eau[i].x, site.Eau[i].y), e = new float2(site.Eau[i + 1].x, site.Eau[i + 1].y) - a; float t = math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e))), d = math.distance(p, a + e * t); if (d < mieux.loin) mieux = (d, math.normalizesafe(e), math.lerp(site.Eau[i].z, site.Eau[i + 1].z, t)); }
            return mieux;
        }
        bool AuSec(float2 p, float marge) => Riviere(p).loin > site.LargeurDeLEau / 2 + 3 + marge;
        // Vrai si quelqu'un tient déjà cette terre : un jardin, un enclos, un étendage.
        bool Occupee(float2 p, float marge) => scenes.Any(s => { float2 q = p - s.coin; float x = math.dot(q, s.sens), z = math.dot(q, s.VersLeFond); return x > -marge && x < s.largeur + marge && z > -marge && z < s.fond + marge; });

        void Rivage()
        {
            foreach (var c in site.Communs) if (c.Sorte == "puits" || c.Sorte == "fontaine") Abreuver(c);
            foreach (var s in scenes) { if (s.sorte == "débarcadère") Accoster(s); if (s.descente is Descente e) Pendre(Descente.PIECE, new float3(e.haut.x, e.niveau, e.haut.y), Face(e.vers), "berge"); }
        }

        // Devant un débarcadère, deux travées de ponton dont le tablier affleure à la berge ; une barque à son bout, une autre contre la rive.
        void Accoster(Scene s)
        {
            var r = new Random(s.graine); float2 rive = -s.VersLeFond, berge = s.Ici(s.porte, s.fond); var (_, cours, niveau) = Riviere(berge); for (int k = 0; k < 80 && sol(berge.x, berge.y) > niveau + QUAI; k++) berge -= rive * 0.1f;
            float cote = r.NextBool() ? 1 : -1; for (int k = 0; k < 2; k++) { float2 p = berge - rive * (1.6f * k); Pendre("ponton", new float3(p.x, niveau + QUAI, p.y), Face(-rive), "rivière"); }
            void Amarrer(float2 p, float tour) => Pendre("barque", new float3(p.x, niveau - FLOTTAISON, p.y), Face(cours) + tour, "rivière");
            Amarrer(berge - rive * 4.25f + cours * r.NextFloat(-0.6f, 0.6f), r.NextFloat(-5, 5)); if (r.NextFloat() < 0.75f) Amarrer(berge - rive * 2.4f - cours * (3.6f * cote), r.NextFloat(-9, 9));
        }

        // Autour d'une eau, l'auge des bêtes, des seaux qu'on emplit, un banc où l'on attend son tour. Devant elle, on passe.
        void Abreuver(OuvrageDuSite c)
        {
            var r = new Random(Graine((int)math.round(c.Milieu.x * 7 + c.Milieu.y * 13), 65)); float2 m = P(c.Milieu); bool surLaPlace = Dedans(site.Place.Select(P).ToArray(), m);
            void Autour(string piece, float loin, float rayon, float tour) // `tour` : de combien elle tourne, le dos à l'eau d'abord
            {
                float debut = r.NextFloat(0, 2 * math.PI);
                for (int k = 0; k < 12; k++) { math.sincos(debut + k * math.PI / 6, out float s, out float co); float2 d = new float2(co, s), p = m + d * loin; if (PresDUneEntree(p, rayon) || Occupee(p, rayon) || !Plat(p, rayon, 0.4f)) continue; if (Mettre(piece, p, Face(d) + tour, rayon, surLaPlace ? "marché" : "eau", null, surLaPlace)) return; }
            }
            Autour("auge", 2.75f, 0.72f, r.NextFloat(-8, 8)); Autour("banc", 3.1f, 0.72f, r.NextFloat(-10, 10)); for (int k = r.NextInt(1, 4); k > 0; k--) Autour("seau", r.NextFloat(2.2f, 2.7f), 0.24f, r.NextFloat(0, 360));
        }

        // ---------- Au bord des routes ----------

        delegate bool Halter(float2 ou, float2 vers, float2 le); // `vers` : la route ; `le` : où elle va

        // Suit une route de `debut` à `fin` mètres, à `ecart` de son axe, d'un côté puis de l'autre, jusqu'à ce qu'un endroit convienne.
        static void Longer(RueDuSite route, float debut, float fin, float ecart, Halter ici)
        {
            float fait = 0;
            for (int i = 0; i + 1 < route.Axe.Length && fait < fin; i++)
            {
                float2 a = new float2(route.Axe[i].x, route.Axe[i].y), b = new float2(route.Axe[i + 1].x, route.Axe[i + 1].y); float long_ = math.distance(a, b); if (long_ < 0.01f) continue; float2 d = (b - a) / long_;
                for (float x = 0; x < long_; x += 3) if (fait + x >= debut && fait + x <= fin) foreach (int cote in new[] { 1, -1 }) { float2 n = new float2(-d.y, d.x) * cote; if (ici(a + d * x + n * ecart, -n, d)) return; }
                fait += long_;
            }
        }

        void LongDesRoutes()
        {
            var r = new Random(Graine(4, 64)); var croix = site.Communs.Where(c => c.Sorte == "croix").Select(c => P(c.Milieu)).ToList(); var portes = site.Enceintes.SelectMany(e => e.Portes).Select(p => P(p.ou)).ToList(); var champs = site.Champs.Select(c => c.Contour.Select(P).ToArray()).ToList();
            foreach (var route in site.Rues)
            {
                if (route.Sorte != "chemin") continue; bool dUnePorte = portes.Any(p => math.distance(p, new float2(route.Axe[0].x, route.Axe[0].y)) < 4); string piece = dUnePorte ? "calvaire" : "oratoire"; float rayon = dUnePorte ? 1.4f : 0.9f;
                Longer(route, dUnePorte ? 42 : 26, 200, route.LargeurM / 2 + rayon + 0.5f, (p, vers, le) => { if (croix.Any(q => math.distance(q, p) < 60) || !AuSec(p, 1) || Occupee(p, rayon) || !Plat(p, rayon, 0.45f) || !Mettre(piece, p, Face(vers), rayon, "route", null, false, rayon * 0.7f)) return false; croix.Add(p); return true; });
                if (dUnePorte) Longer(route, 44, 200, route.LargeurM / 2 + 7, (p, vers, le) => AuSec(p, 9) && !Occupee(p, 6) && Plat(p, 4.6f, 0.8f) && Tient(p, 4.8f) && !champs.Any(c => Dedans(c, p) || Bord(c, p) < 5) && Camper(p, vers, le, ref r));
            }
        }

        // Des marchands de passage : le feu et sa marmite, deux tentes ouvertes vers lui, le chariot, les bêtes dételées, les ballots. Le côté
        // de la route reste ouvert : c'est par là qu'on vient aux nouvelles.
        bool Camper(float2 c, float2 vers, float2 le, ref Random r)
        {
            void Poser(string piece, float x, float z, float cap, float rayon) => Mettre(piece, c + le * x + vers * z, cap, rayon, "camp", null, false, rayon * 0.5f);
            Poser("feu_de_camp", 0, 0, Face(vers), 0.65f); foreach (float2 q in new[] { new float2(-2.5f, -2.2f), new float2(2.3f, -2.5f) }) Poser("tente", q.x, q.y, Face(-math.normalize(le * q.x + vers * q.y)) + r.NextFloat(-16, 16), 1.25f);
            Poser("chariot_bache", 4.4f, 1.3f, Face(vers) + r.NextFloat(-30, 30), 1.9f); Poser("cheval_0", -3.9f, 2.2f, r.NextFloat(0, 360), 1.1f); Poser("mulet_bate", -4.6f, -0.5f, r.NextFloat(0, 360), 1.1f); Poser("ballots", 1.9f, 3, r.NextFloat(0, 360), 0.8f); Poser("seau", -2.5f, 1.3f, 0, 0.25f); Poser("tonneau", 0, -3, 0, 0.36f);
            return true;
        }
    }
}
