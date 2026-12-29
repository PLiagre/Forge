using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Ce qui pend aux façades et ce qui attend devant les portes, selon la classe de la maison. Le noble et le marchand mettent leurs
    // couleurs à la fenêtre, le clerc un saint dans sa niche ; l'artisan et les petites gens tendent leur linge d'un mur à l'autre, le
    // marchand des guirlandes. Rien ne pend plus bas qu'une charrette bâchée.
    public sealed partial class RangementDeLaCite
    {
        public const float SOUS_LA_CORDE = 3;                          // ce qui reste libre sous un linge ou une bannière, au-dessus de la rue
        const float ENTRE_DEUX_CORDES = 6.5f, CORDE = 5;               // d'une corde à la suivante ; la longueur de celle du kit
        const float TOMBEE_DU_LINGE = 1.42f, TOMBEE_DE_LA_GUIRLANDE = 0.97f;

        // Ce qui dépasse déjà d'une façade, vu d'en haut : une corde ne s'accroche pas dessus.
        readonly List<float2> saillies = new List<float2>();

        // Un étage de la façade sur rue : son plancher, son plan, et le milieu de chacune de ses travées.
        sealed class EtageSurRue { public float y, z; public bool galerie; public readonly List<(float x, string piece)> travees = new List<(float x, string piece)>(); }

        List<EtageSurRue> Etages(MaisonComposee m)
        {
            var etages = new List<EtageSurRue>();
            foreach (var p in m.poses)
            {
                if (p.angle != 0 || p.ou.z > 0.01f || p.ou.y < KitDeMontagne.RDC) continue; var piece = kit.Piece(p.piece); bool galerie = piece.nom == "galerie"; if (piece.travees != 1 || !galerie && !piece.nom.StartsWith("etage_", StringComparison.Ordinal)) continue;
                var e = etages.Find(q => math.abs(q.y - p.ou.y) < 0.05f); if (e == null) etages.Add(e = new EtageSurRue { y = p.ou.y, z = p.ou.z });
                if (galerie) e.galerie = true; else e.travees.Add((p.ou.x + KitDeMontagne.TRAVEE / 2 * p.echelle.x, piece.nom));
            }
            foreach (var e in etages) e.travees.Sort((a, b) => a.x.CompareTo(b.x)); etages.Sort((a, b) => a.y.CompareTo(b.y)); return etages;
        }

        // La hauteur de l'appui d'une fenêtre au-dessus de son plancher, celle de `kit.py` ; nulle, la travée est pleine.
        static float Appui(string piece)
        {
            if (piece.Contains("_meneaux")) return 0.95f; if (!piece.Contains("_fenetre")) return 0;
            return piece.StartsWith("etage_colombage", StringComparison.Ordinal) ? 1.12f : piece.StartsWith("etage_planches", StringComparison.Ordinal) ? 1.2f : piece.StartsWith("etage_torchis", StringComparison.Ordinal) ? 1.25f : 1;
        }

        // Un point d'une maison, dans la cité ; la maison a joué avec les ans, il a bougé avec elle.
        float3 DansLaCite(LotDuSite l, MaisonComposee m, float3 p) { var w = m.gauchissement.Tordre(p); float2 q = P(l.A) + P(l.Vers) * w.x + P(l.VersLeFond) * w.z; return new float3(q.x, CiteDeMontagne.Seuil(l, sol) + w.y, q.y); }

        // Ce qu'une classe montre sur la rue : la part de ses fenêtres à tenture, celle de ses maisons à bannière, celle de ses maisons à
        // niche. Les autres ne montrent rien.
        static readonly Dictionary<string, float3> PAVOIS = new Dictionary<string, float3>
        {
            ["nobles"] = new float3(0.7f, 0.6f, 0.25f), ["marchands"] = new float3(0.36f, 0.32f, 0.14f), ["clercs"] = new float3(0.14f, 0, 0.42f), ["artisans"] = new float3(0.06f, 0.16f, 0.07f),
        };

        void Pavoiser(LotDuSite l, MaisonComposee m)
        {
            if (!float.IsNaN(m.enseigne.x)) saillies.Add(DansLaCite(l, m, m.enseigne).xz);
            if (l.Classe == null || !PAVOIS.TryGetValue(l.Classe, out var part)) return; var etages = Etages(m); if (etages.Count == 0) return;
            var r = new Random(Graine(l.Rang, 61)); int couleurs = r.NextInt(3); float cap = Cap(P(l.Vers)); var premier = etages[0]; // une maison n'a que ses couleurs
            foreach (var (x, piece) in premier.travees) { bool voulue = r.NextFloat() < part.x; if (voulue && !premier.galerie && Appui(piece) > 0) Pendre("tenture_" + couleurs, DansLaCite(l, m, new float3(x, premier.y + Appui(piece), premier.z)), cap, "façade"); }
            if (r.NextFloat() < part.y)
            {
                // Sur le poteau entre deux travées, loin de l'enseigne.
                var e = etages[r.NextInt(etages.Count)]; var poteaux = Enumerable.Range(0, math.max(0, e.travees.Count - 1)).Select(k => (e.travees[k].x + e.travees[k + 1].x) / 2).Where(x => float.IsNaN(m.enseigne.x) || e != premier || math.abs(x - m.enseigne.x) > 0.9f).ToList();
                if (!e.galerie && poteaux.Count > 0) { var ou = DansLaCite(l, m, new float3(poteaux[r.NextInt(poteaux.Count)], e.y + 1.75f, e.z - 0.02f)); Pendre("banniere_" + couleurs, ou, cap, "façade"); saillies.Add(ou.xz); }
            }
            if (r.NextFloat() < part.z)
            {
                var pleines = premier.travees.Where(t => Appui(t.piece) == 0).ToList(); if (premier.galerie || pleines.Count == 0) return;
                var ou = DansLaCite(l, m, new float3(pleines[r.NextInt(pleines.Count)].x, premier.y + 0.55f, premier.z - 0.01f)); Pendre("niche", ou, cap, "façade"); saillies.Add(ou.xz);
            }
        }

        // ---------- D'un mur à l'autre ----------

        // Ce qu'une classe tend en travers de sa rue, et la part de ses maisons qui y tendent quelque chose.
        static readonly Dictionary<string, (string piece, float part)> CORDES = new Dictionary<string, (string piece, float part)>
        {
            ["marchands"] = ("guirlande", 0.5f), ["artisans"] = ("linge_de_rue", 0.5f), ["tanneurs"] = ("linge_de_rue", 0.45f), ["petites gens"] = ("linge_de_rue", 0.7f),
        };

        void Tendre()
        {
            var cordes = new List<float2>();
            foreach (var l in batis)
            {
                if (l.Classe == null || !CORDES.TryGetValue(l.Classe, out var sorte)) continue; var r = new Random(Graine(l.Rang, 62)); if (r.NextFloat() > sorte.part) continue;
                float2 v = P(l.VersLeFond), de = P(l.A) + P(l.Vers) * (l.Largeur * r.NextFloat(0.3f, 0.7f)); LotDuSite face = null; float loin = 8, la = 0;
                foreach (var e in batis)
                {
                    float2 a = P(e.A), u = P(e.Vers); if (math.distancesq(a, de) > 400 || math.dot(P(e.VersLeFond), v) > -0.94f) continue;
                    // Le mur d'en face, là où la corde y arrive droit devant elle.
                    float t = math.dot(de - a, P(e.VersLeFond)) / math.dot(v, P(e.VersLeFond)), x = math.dot(de - v * t - a, u); if (t > 2.6f && t < loin && x > 0.6f && x < e.Largeur - 0.6f) { face = e; loin = t; la = x; }
                }
                if (face == null) continue; var ici = maison(l); var autre = maison(face); var miens = Etages(ici); var siens = Etages(autre); if (miens.Count == 0 || siens.Count == 0) continue;
                // Au même étage des deux côtés, sous l'égout du plus bas.
                int k = math.min(miens.Count, siens.Count) > 1 && r.NextFloat() < 0.4f ? 1 : 0; if (miens[k].galerie || siens[k].galerie) continue; float haut = math.min(2.2f, math.min(ici.hauteurDuMur - miens[k].y, autre.hauteurDuMur - siens[k].y) - 0.5f);
                float3 p = DansLaCite(l, ici, new float3(math.dot(de - P(l.A), P(l.Vers)), miens[k].y + haut, miens[k].z)), q = DansLaCite(face, autre, new float3(la, siens[k].y + haut, siens[k].z));
                float2 milieu = (p.xz + q.xz) / 2; float d = math.distance(p.xz, q.xz) + 0.06f, taille = math.clamp(d / CORDE, 0.72f, 1.3f), y = math.min(p.y, q.y), tombee = (sorte.piece == "guirlande" ? TOMBEE_DE_LA_GUIRLANDE : TOMBEE_DU_LINGE) * taille;
                if (d < 1.8f || y - tombee < sol(milieu.x, milieu.y) + SOUS_LA_CORDE || cordes.Any(c => math.distance(c, milieu) < ENTRE_DEUX_CORDES) || saillies.Any(s => math.min(math.distance(s, p.xz), math.distance(s, q.xz)) < 1.3f)) continue;
                Pendre(sorte.piece, new float3(milieu.x, y, milieu.y), Cap(math.normalize(q.xz - p.xz)), "rue", taille, d / CORDE / taille); cordes.Add(milieu);
            }
        }

        // ---------- Devant les portes ----------

        delegate bool Adossement(string piece, float w, float avance, float x, string raison, float tour = 0, float decale = 0);

        // Ce qui attend devant une porte, selon qui y vit : un cheval sellé et son montoir, un chien, des poules. Tout tient dans ce qu'une
        // façade prend sur sa rue.
        void Attendre(LotDuSite l, float porte, Adossement adosser)
        {
            var r = new Random(Graine(l.Rang, 63)); bool Chance(float part) => r.NextFloat() < part;
            // Une bête se tient le long du mur, la tête d'un côté ou de l'autre ; `pivot` : de combien son corps dépasse en avant de son point d'appui.
            void Garder(string bete, float w, float avance, float pivot) { int sens = r.NextBool() ? 1 : -1; adosser(bete, w, avance, porte, "porte", 90 * sens, pivot * sens); }
            void Picorer(string coq, string poule, int n) { for (int k = 0; k < n; k++) adosser(k == 1 ? coq : poule + r.NextInt(2), 0.46f, r.NextFloat(0.42f, 0.62f), porte + r.NextFloat(-2.5f, 2.5f), "porte", r.NextFloat(0, 360)); }
            switch (l.Classe)
            {
                case "nobles":
                    if (Chance(0.6f)) adosser("montoir", 1.15f, 0.34f, porte, "porte"); if (Chance(0.85f)) Garder("cheval_1", 2.5f, 0.52f, 0.28f);
                    if (Chance(0.5f)) { adosser("buis_cone", 0.95f, 0.47f, porte - 1.3f, "porte"); adosser("buis_cone", 0.95f, 0.47f, porte + 1.3f, "porte"); } else if (Chance(0.5f)) adosser("banc_de_pierre", 1.6f, 0.34f, porte, "porte");
                    if (Chance(0.35f)) Garder("chien_1", 1.1f, 0.45f, 0.04f); break;
                case "marchands":
                    if (l.Boutique && Chance(0.3f)) adosser("coffre", 1, 0.32f, porte, "échoppe", r.NextFloat(-6, 6)); if (Chance(0.14f)) adosser("barre_d_attache", 2.3f, 0.42f, porte, "porte"); else if (Chance(0.14f)) adosser("banc_de_pierre", 1.6f, 0.34f, porte, "porte");
                    if (Chance(0.14f)) Garder("chien_0", 1, 0.4f, 0.08f); if (Chance(0.16f)) adosser("chat", 0.45f, 0.24f, porte, "porte", r.NextFloat(-60, 60)); break;
                case "clercs":
                    if (Chance(0.32f)) adosser("banc_de_pierre", 1.6f, 0.34f, porte, "porte"); if (Chance(0.3f)) adosser("buis_boule", 1, 0.47f, porte, "porte"); if (Chance(0.16f)) adosser("chat", 0.45f, 0.24f, porte, "porte", r.NextFloat(-60, 60)); break;
                case "artisans":
                    if (Chance(0.15f)) Garder("chien_0", 1, 0.4f, 0.08f); if (Chance(0.14f)) adosser("chat", 0.45f, 0.24f, porte, "porte", r.NextFloat(-60, 60)); if (Chance(0.1f)) Picorer("coq", "poule_", r.NextInt(2, 4)); break;
                case "tanneurs":
                    if (Chance(0.2f)) Garder("chien_0", 1, 0.4f, 0.08f); if (Chance(0.14f)) Garder("porc_1", 1.4f, 0.45f, 0.12f); if (Chance(0.1f)) Picorer("coq", "poule_", 2); break;
                case "petites gens":
                    if (Chance(0.32f)) Picorer("coq", "poule_", r.NextInt(2, 5)); if (Chance(0.15f)) Garder("porc_1", 1.4f, 0.45f, 0.12f); if (Chance(0.12f)) Garder("chien_0", 1, 0.4f, 0.08f); if (Chance(0.12f)) adosser("chat", 0.45f, 0.24f, porte, "porte", r.NextFloat(-60, 60)); break;
                case "paysans":
                    if (Chance(0.4f)) Picorer("coq", "poule_", r.NextInt(2, 5)); if (Chance(0.2f)) Picorer("oie_0", "oie_", r.NextInt(2, 4)); if (Chance(0.18f)) Garder("chien_0", 1, 0.4f, 0.08f); if (Chance(0.12f)) Garder("chevre_0", 1.2f, 0.45f, 0.08f); break;
            }
        }
    }
}
