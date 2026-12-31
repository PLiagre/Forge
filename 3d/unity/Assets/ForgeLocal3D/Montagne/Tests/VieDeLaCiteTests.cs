using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // Les objets qui font vivre la cité : le marché, ce qui pend aux façades, les bêtes, le bord de l'eau, les marchands de passage. Tout
    // se juge sur les pièces telles que Blender les a faites et sur le site tel que le monde le sert.
    public sealed class VieDeLaCiteTests
    {
        const string RACINE = "Assets/ForgeLocal3D/Montagne/";
        static KitCharge kit; static IReadOnlyList<Detail> objets; static List<LotDuSite> batis; static SiteLu site;

        [OneTimeSetUp] public void Ranger() { site = CiteDeMontagneTests.Site(); batis = CiteDeMontagneTests.Batis(); kit = new KitCharge(AssetDatabase.LoadAssetAtPath<KitDeMontagne>(RACINE + "Reglages/Kit.asset")); objets = CiteDeMontagneTests.Ranger(kit).Details; }
        [OneTimeTearDown] public void Rendre() { kit?.Dispose(); kit = null; }

        static float2 P(Vector2 v) => new float2(v.x, v.y);
        static float2 P(Vector3 v) => new float2(v.x, v.y);
        static float Sol(float2 p) => CiteDeMontagneTests.Sol(p.x, p.y);
        static float Loin(float2 p, float2 a, float2 b) { float2 e = b - a; return math.distance(p, a + e * math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e)))); }
        static bool Dedans(IReadOnlyList<Vector2> c, float2 p) { bool d = false; for (int i = 0, j = c.Count - 1; i < c.Count; j = i++) if (c[i].y > p.y != c[j].y > p.y && p.x < (c[j].x - c[i].x) * (p.y - c[i].y) / (c[j].y - c[i].y) + c[i].x) d = !d; return d; }
        static float Un(float echelle) => echelle == 0 ? 1 : echelle;
        static KitDeMontagne.Piece Piece(Detail d) => kit.Piece(kit.Rang(d.piece));
        // Ce qu'un objet posé prend au sol, d'après les bornes de sa pièce.
        static Emprise Pied(Detail d) { var p = Piece(d); float z = Un(d.taille), x = z * Un(d.etire); return Emprise.De(d.ou.xz, d.cap, new float2(p.bas.x * x, p.bas.z * z), new float2(p.haut.x * x, p.haut.z * z)); }
        // Les classes des maisons dont la façade est à portée d'un point.
        static HashSet<string> Chez(float2 p, float portee) => new HashSet<string>(batis.Where(l => Loin(p, P(l.A), P(l.B)) < portee).Select(l => l.Classe));
        // La rivière au plus près d'un point : sa distance à l'axe, et le niveau de l'eau.
        static (float loin, float niveau) Riviere(float2 p)
        {
            (float loin, float niveau) mieux = (1e9f, 0);
            for (int i = 0; i + 1 < site.Eau.Length; i++) { float2 a = P(site.Eau[i]), e = P(site.Eau[i + 1]) - a; float t = math.saturate(math.dot(p - a, e) / math.max(1e-6f, math.lengthsq(e))), d = math.distance(p, a + e * t); if (d < mieux.loin) mieux = (d, math.lerp(site.Eau[i].z, site.Eau[i + 1].z, t)); }
            return mieux;
        }

        // ---------- Les bêtes ----------

        // Le code qui fait remuer une tête et une queue n'est sur aucune autre pièce : un linge ou un drapeau qui l'aurait par hasard
        // brouterait. Chaque bête l'a, sauf le porc couché.
        [Test]
        public void Seules_les_betes_bougent_comme_des_betes()
        {
            var betes = new HashSet<string>(Regex.Matches(File.ReadAllText(RACINE + "Modeles/kit.json"), "\"(\\w+)\": \\{\\s*\"famille\": \"betes\"").Cast<Match>().Select(m => m.Groups[1].Value)); Assert.Greater(betes.Count, 15); int couleurs = kit.Matieres.Indice("couleurs"), pieces = kit.tranches.Length / KitDeMontagne.NIVEAUX; Assert.Greater(pieces, 400);
            for (int r = 0; r < pieces; r++)
                for (int k = 0; k < KitDeMontagne.NIVEAUX - 1; k++) // de loin, plus rien ne bouge qui se voie
                {
                    var t = kit.Lire(r, k); int vifs = 0; string nom = kit.Piece(r).nom;
                    for (int v = t.sommet; v < t.sommet + t.sommets; v++) if (kit.couches[v] == couleurs && kit.etats[v].a > 1) { float b = kit.etats[v].b / 255f; if (math.abs(b - 0.75f) < 0.012f || math.abs(b - 0.8f) < 0.012f) vifs++; }
                    if (!betes.Contains(nom)) Assert.AreEqual(0, vifs, nom + " " + k + " bouge comme une bête"); else if (nom != "porc_1") Assert.Greater(vifs, 3, nom + " " + k + " est figée");
                }
        }

        // Une bête attachée, un tas de bois, un tonneau : en travers de chaque rue, il reste toujours de quoi faire passer une charrette.
        [Test]
        public void Une_charrette_passe_dans_toutes_les_rues()
        {
            float large = new[] { "charrette", "chariot_bache", "charrette_de_foin" }.Max(n => { var p = kit.Piece(kit.Rang(n)); return p.haut.x - p.bas.x; }); Assert.Greater(large, 1.5f); var cases = new Dictionary<int2, List<Emprise>>(); int poses = 0;
            foreach (var d in objets.Where(d => !d.mural)) { var e = Pied(d); poses++; var c = (int2)math.floor(d.ou.xz / 8); for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { var q = c + new int2(x, y); if (!cases.TryGetValue(q, out var l)) cases[q] = l = new List<Emprise>(); l.Add(e); } }
            Assert.Greater(poses, 5000); int points = 0, genes = 0;
            foreach (var r in site.Rues) for (int i = 0; i + 1 < r.Axe.Length; i++)
            {
                float2 a = P(r.Axe[i]), e = P(r.Axe[i + 1]) - a; float longueur = math.length(e), demi = r.LargeurM / 2; if (longueur < 0.5f) continue; float2 u = e / longueur, v = new float2(-u.y, u.x);
                for (float x = 0; x <= longueur; x += 1)
                {
                    float2 p = a + u * x; points++; if (!cases.TryGetValue((int2)math.floor(p / 8), out var pres)) continue; var pris = new List<float2>();
                    foreach (var o in pres)
                    {
                        // Où la coupe de la rue traverse ce rectangle.
                        var coins = new[] { o.Ou(o.bornes.x, o.bornes.y), o.Ou(o.bornes.z, o.bornes.y), o.Ou(o.bornes.z, o.bornes.w), o.Ou(o.bornes.x, o.bornes.w) }.Select(q => new float2(math.dot(q - p, u), math.dot(q - p, v))).ToArray(); float bas = 1e9f, haut = -1e9f;
                        for (int k = 0; k < 4; k++) { float2 m = coins[k], n = coins[(k + 1) % 4]; if (m.x <= 0 == n.x <= 0) continue; float y = m.y + (n.y - m.y) * -m.x / (n.x - m.x); bas = math.min(bas, y); haut = math.max(haut, y); }
                        if (haut > -demi && bas < demi) pris.Add(new float2(bas, haut));
                    }
                    float fin = -demi, libre = 0; foreach (var q in pris.OrderBy(q => q.x)) { libre = math.max(libre, q.x - fin); fin = math.max(fin, q.y); } libre = math.max(libre, demi - fin); if (pris.Count > 0) genes++;
                    Assert.Greater(libre, large, r.Nom + " en " + p + " : " + libre.ToString("0.00") + " m de libre");
                }
            }
            Assert.Greater(points, 5000); Assert.Greater(genes, 400, "aucun objet au bord des rues");
        }

        // ---------- Les façades ----------

        // Un quartier se reconnaît à ce qu'il montre : les couleurs du noble et du marchand, les saints du clerc, le linge de ceux qui n'ont
        // pas de cour. Rien ne pend à hauteur de tête, ni une corde à hauteur de charrette.
        [Test]
        public void Ce_qui_pend_dit_le_quartier_et_laisse_passer()
        {
            var pendus = objets.Where(d => Regex.IsMatch(d.piece, "^(tenture_|banniere_|niche$|guirlande$|linge_de_rue$)")).ToList(); Assert.Greater(pendus.Count, 100);
            foreach (var d in pendus) { float libre = d.ou.y + Piece(d).bas.y * Un(d.taille) - Sol(d.ou.xz); Assert.Greater(libre, d.raison == "rue" ? RangementDeLaCite.SOUS_LA_CORDE - 0.1f : 2.4f, d.piece + " en " + d.ou + " : " + libre.ToString("0.00") + " m dessous"); }
            // La part des maisons d'une classe qui en montrent.
            float Part(string classe, string debut) { var eux = batis.Where(l => l.Classe == classe).ToList(); Assert.Greater(eux.Count, 10, classe); return eux.Count(l => pendus.Any(d => d.piece.StartsWith(debut) && Loin(d.ou.xz, P(l.A), P(l.B)) < 0.9f)) / (float)eux.Count; }
            float nobles = Part("nobles", "tenture_"), marchands = Part("marchands", "tenture_"), artisans = Part("artisans", "tenture_"); Assert.Greater(nobles, marchands); Assert.Greater(marchands, artisans); Assert.Greater(artisans, 0);
            foreach (string pauvre in new[] { "tanneurs", "petites gens", "paysans" }) { Assert.Less(Part(pauvre, "tenture_"), 0.05f, pauvre); Assert.Less(Part(pauvre, "banniere_"), 0.05f, pauvre); }
            foreach (string autre in new[] { "nobles", "marchands", "artisans", "petites gens" }) Assert.Greater(Part("clercs", "niche"), Part(autre, "niche"), autre);
            foreach (var d in pendus.Where(d => d.raison == "rue"))
            {
                var p = Piece(d); float demi = (p.haut.x - p.bas.x) * Un(d.taille) * Un(d.etire) / 2; math.sincos(math.radians(d.cap), out float s, out float c); float2 u = new float2(c, -s) * demi; var chez = Chez(d.ou.xz + u, 1); chez.UnionWith(Chez(d.ou.xz - u, 1));
                Assert.IsTrue(d.piece == "guirlande" ? chez.Contains("marchands") : chez.Overlaps(new[] { "artisans", "tanneurs", "petites gens" }), d.piece + " en " + d.ou + " entre " + string.Join(" et ", chez));
            }
            Assert.Greater(pendus.Count(d => d.piece == "guirlande"), 5); Assert.Greater(pendus.Count(d => d.piece == "linge_de_rue"), 15);
        }

        // La croix de Savoie pend dehors et dedans, au-dessus de chaque porte, et flotte au donjon, tant que la ville est à elle. Prise, elle n'en montre plus une seule, et rien d'autre ne bouge.
        [Test]
        public void Une_ville_prise_ne_porte_plus_la_croix_de_Savoie()
        {
            bool Croix(Detail d) => d.piece == "etendard" || d.piece == "drapeau"; string Dire(Detail d) => d.piece + d.ou + d.cap; Assert.GreaterOrEqual(objets.Count(d => d.piece == "etendard"), 2 * site.Enceintes[0].Portes.Count); Assert.IsTrue(objets.Any(d => d.piece == "drapeau"));
            var prise = CiteDeMontagneTests.Ranger(kit, croix: false).Details; Assert.IsFalse(prise.Any(Croix)); CollectionAssert.AreEqual(objets.Where(d => !Croix(d)).Select(Dire), prise.Select(Dire));
        }

        // Ce qui attend devant une porte est de la maison : le cheval sellé chez le noble, les oies chez le paysan, le porc chez le tanneur ou le pauvre.
        [Test]
        public void Chaque_porte_a_ce_qui_va_a_son_rang()
        {
            foreach (var (debut, eux) in new[] { ("cheval_1", new[] { "nobles" }), ("montoir", new[] { "nobles" }), ("barre_d_attache", new[] { "marchands" }), ("porc_1", new[] { "tanneurs", "petites gens" }), ("oie_", new[] { "paysans" }), ("poule_", new[] { "artisans", "tanneurs", "petites gens", "paysans" }) })
            {
                var ici = objets.Where(d => d.raison == "porte" && d.piece.StartsWith(debut)).ToList(); Assert.Greater(ici.Count, 2, debut + " : absent des portes");
                foreach (var d in ici) Assert.IsTrue(Chez(d.ou.xz, 1.4f).Overlaps(eux), debut + " en " + d.ou + " devant " + string.Join(", ", Chez(d.ou.xz, 1.4f)));
            }
        }

        // ---------- Le marché ----------

        // Chaque denrée a son bout de la place, la viande et le poisson près de l'eau, le drap et les épices près de la halle ; au milieu, les
        // tréteaux, le pilori, le mât, les changeurs, et le parc où les bêtes à vendre sont enfermées.
        [Test]
        public void Le_marche_a_ses_coins()
        {
            var halle = P(site.Communs.First(c => c.Sorte == "halle").Milieu); var la = objets.Where(d => d.raison == "marché" || d.raison == "halle").ToList(); int Compte(string debut) => la.Count(d => d.piece.StartsWith(debut)); foreach (string seul in new[] { "treteaux", "mat_de_foire", "pilori", "balance" }) Assert.AreEqual(1, Compte(seul), seul);
            Assert.AreEqual(2, Compte("table_de_changeur")); Assert.Greater(Compte("etal_a_terre_"), 5); var etals = la.Where(d => d.piece.StartsWith("etal_") && !d.piece.StartsWith("etal_a_terre")).ToList(); Assert.Greater(etals.Count, 20); Assert.Greater(etals.Select(d => d.piece).Distinct().Count(), 7);
            float De(params string[] eux) => etals.Where(d => eux.Contains(d.piece)).Average(d => math.distance(d.ou.xz, halle)); Assert.Greater(De("etal_boucher", "etal_poisson"), De("etal_fripier", "etal_epices", "etal_2") + 20, "la viande et le drap se mêlent");
            // Un étal tourne son devant vers le milieu de la place : ses chalands n'ont pas le mur dans le dos.
            float2 milieu = site.Place.Aggregate(default(float2), (s, p) => s + P(p)) / site.Place.Length; foreach (var d in etals) { math.sincos(math.radians(d.cap), out float s, out float c); float2 devant = d.ou.xz - new float2(s, c) * 3; Assert.IsTrue(Dedans(site.Place, devant), d.piece + " en " + d.ou + " tourne le dos à la place"); }
            // Le parc : ses bêtes ont une claie de chaque côté.
            var claies = la.Where(d => d.piece == "claie").Select(d => d.ou.xz).ToList(); var parquees = la.Where(d => d.piece.StartsWith("mouton_") || d.piece.StartsWith("chevre_")).ToList(); Assert.Greater(parquees.Count, 4); Assert.Greater(claies.Count, 9); float2 centre = parquees.Aggregate(default(float2), (s, d) => s + d.ou.xz) / parquees.Count;
            foreach (var d in parquees) { math.sincos(math.radians(d.cap), out float s, out float c); foreach (float2 v in new[] { new float2(s, c), new float2(-s, -c), new float2(c, -s), new float2(-c, s) }) Assert.IsTrue(claies.Any(q => math.dot(q - d.ou.xz, v) > 0.2f && math.abs(math.dot(q - d.ou.xz, new float2(-v.y, v.x))) < 1.6f), "une bête sans clôture en " + d.ou); }
        }

        // On lève la tête sous la halle : partout des voliges, pas le jour ni le dessus des tuiles, de près comme de loin.
        [Test]
        public void La_halle_est_couverte_vue_d_en_dessous()
        {
            var o = site.Communs.First(c => c.Sorte == "halle"); var m = CiteDeMontagne.Ouvrage(kit, o, 7, out _); int rang = kit.Rang("halle_voliges"); var la = m.poses.Where(p => p.piece == rang).ToList(); Assert.AreEqual(o.Fermes * 2, la.Count); Assert.AreEqual(la.Count, la.Select(p => math.round(p.ou.z * 10)).Distinct().Count(), "deux voliges à la même place");
            var piece = kit.Piece(rang); float plan = (piece.haut.x - piece.bas.x) * (piece.haut.z - piece.bas.z); Assert.Greater(plan, 8);
            for (int k = 0; k < KitDeMontagne.NIVEAUX; k++)
            {
                var t = kit.Lire(rang, k); float couvert = 0; for (int i = t.triangle; i < t.triangle + t.indices; i += 3) { float3 a = kit.positions[t.sommet + kit.indices[i]], b = kit.positions[t.sommet + kit.indices[i + 1]], c = kit.positions[t.sommet + kit.indices[i + 2]], n = math.cross(b - a, c - a); if (n.y < -0.3f * math.length(n)) couvert -= n.y / 2; }
                Assert.Greater(couvert, plan * 0.85f, "niveau " + k + " : on voit le ciel entre les chevrons");
            }
        }

        // ---------- Le bord de l'eau ----------

        // Deux quais et un lavoir : un ponton qui part de la berge et finit sur l'eau, des barques qui flottent, le bassin au sec.
        [Test]
        public void La_riviere_a_ses_quais_ses_barques_et_son_lavoir()
        {
            var scenes = ScenesDeLaCiteTests.Scenes().Scenes; var quais = scenes.Where(q => q.sorte == "débarcadère").ToList(); Assert.GreaterOrEqual(quais.Count, 2); Assert.AreEqual(1, scenes.Count(q => q.sorte == "lavoir" && q.choses.Any(c => c.piece == "lavoir"))); float demi = site.LargeurDeLEau / 2;
            foreach (var q in quais)
            {
                var pres = objets.Where(d => d.raison == "rivière" && math.distance(d.ou.xz, q.Milieu) < 15).ToList(); var pontons = pres.Where(d => d.piece == "ponton").OrderByDescending(d => Riviere(d.ou.xz).loin).ToList(); string ou = "le quai en " + q.Milieu; Assert.AreEqual(2, pontons.Count, ou);
                Assert.Less(math.abs(Sol(pontons[0].ou.xz) - pontons[0].ou.y), 0.5f, ou + " : une marche entre la berge et le ponton"); Assert.Less(Riviere(pontons[1].ou.xz).loin, demi, ou + " : le ponton n'atteint pas l'eau"); Assert.IsTrue(pontons.All(d => d.ou.y > Riviere(d.ou.xz).niveau + 0.2f), ou + " : le ponton est noyé");
                var barques = pres.Where(d => d.piece == "barque").ToList(); Assert.Greater(barques.Count, 0, ou); foreach (var b in barques) { var (loin, niveau) = Riviere(b.ou.xz); Assert.Less(loin, demi, ou + " : une barque échouée"); Assert.AreEqual(niveau, b.ou.y, 0.12f, ou + " : une barque ne flotte pas"); Assert.Less(Sol(b.ou.xz), b.ou.y + Piece(b).bas.y + 0.1f, ou + " : une barque touche le fond"); }
            }
            Assert.IsTrue(quais.Concat(scenes.Where(q => q.sorte == "lavoir")).All(q => q.descente.HasValue), "on n'y descend pas"); int secs = 0;
            foreach (var d in objets.Where(d => !d.mural && d.raison != "rivière")) { secs++; Assert.Greater(Riviere(d.ou.xz).loin, demi, d.piece + " (" + d.raison + ") trempe dans la rivière en " + d.ou); } Assert.Greater(secs, 5000);
        }

        // Un escalier part du bord du chemin et finit sur le sol foulé ; la pièce de Blender a les marches que suivent les pieds, et la terre ne
        // les recouvre nulle part.
        [Test]
        public void Un_escalier_de_berge_va_du_chemin_au_sol_foule()
        {
            var t = kit.Lire(kit.Rang(Descente.PIECE), 0); int marches = 0;
            for (int v = t.sommet; v < t.sommet + t.sommets; v++) { var q = kit.positions[v]; float avant = -q.z; if (math.abs(q.x) > Descente.DEMI - 0.05f || avant < 0.05f || kit.normales[v].y < 0.9f) continue; marches++; float voulu = -Descente.PENTE * (avant - 0.03f); Assert.Less(math.abs(q.y - voulu), Descente.MARCHE + 0.02f, "une marche en " + q + " n'est pas sous le pied"); }
            Assert.Greater(marches, 40); var scenes = ScenesDeLaCiteTests.Scenes().Scenes.Where(q => q.descente.HasValue).ToList(); Assert.GreaterOrEqual(scenes.Count, 3);
            foreach (var q in scenes)
            {
                var e = q.descente.Value; string qui = q.sorte + " en " + q.Milieu; Assert.AreEqual(1, objets.Count(d => d.piece == Descente.PIECE && math.distance(d.ou.xz, e.haut) < 0.01f), qui); float2 cote = new float2(e.vers.y, -e.vers.x), route = e.haut - e.vers * 1.2f, pied = e.haut + e.vers * (e.Longueur + 0.3f);
                Assert.Less(site.Rues.Min(r => Enumerable.Range(0, r.Axe.Length - 1).Min(i => Loin(e.haut, P(r.Axe[i]), P(r.Axe[i + 1]))) - r.LargeurM / 2), 1f, qui + " : l'escalier ne part pas d'un chemin"); Assert.AreEqual(Sol(route), e.niveau, 0.16f, qui + " : une marche entre le chemin et le palier"); Assert.AreEqual(Sol(pied), e.bas, 0.16f, qui + " : la dernière marche est en l'air"); Assert.Greater(e.niveau - e.bas, 1, qui); int points = 0;
                for (float z = 0.1f; z < e.Longueur; z += 0.1f) for (float x = -0.8f; x <= 0.8f; x += 0.2f) { float2 p = e.haut + e.vers * z + cote * x; Assert.IsTrue(e.Porte(p, out float h)); points++; Assert.Less(Sol(p), h + 0.03f, qui + " : la terre recouvre une marche en " + p); }
                Assert.Greater(points, 200);
            }
        }

        // Le muret d'une rue en surplomb s'ouvre devant l'entrée d'un jardin et devant un escalier, et ne s'ouvre que là.
        [Test]
        public void Un_muret_laisse_entrer()
        {
            var entrees = CiteDeMontagne.Entrees(ScenesDeLaCiteTests.Scenes().Scenes).ToList(); var murets = CiteDeMontagne.Murets(site, CiteDeMontagneTests.Sol, entrees); var sans = CiteDeMontagne.Murets(site, CiteDeMontagneTests.Sol); int fermees = entrees.Count(e => sans.Any(m => Loin(e.ou, m.a, m.b) < e.demi)); Assert.Greater(fermees, 2, "aucune entrée n'est au bord d'une rue en surplomb : rien à juger");
            foreach (var (ou, demi) in entrees) Assert.IsFalse(murets.Any(m => Loin(ou, m.a, m.b) < demi - 0.06f), "un muret ferme l'entrée en " + ou);
            // Un bout de moins de trois travées qui reste seul près d'une entrée ne se bâtit pas.
            foreach (var m in sans.Where(m => !murets.Any(q => Loin((m.a + m.b) / 2, q.a, q.b) < 0.3f))) Assert.IsTrue(entrees.Any(e => Loin(e.ou, m.a, m.b) < e.demi + 3 * KitDeMontagne.TRAVEE), "le muret s'interrompt pour rien en " + (m.a + m.b) / 2);
        }

        // ---------- Les routes ----------

        // Des marchands de passage dorment hors les murs, à côté de la route : un feu, deux tentes, un chariot, les bêtes dételées. Ils ne
        // campent ni dans un champ, ni dans le jardin d'un autre.
        [Test]
        public void Des_marchands_de_passage_campent_hors_des_murs()
        {
            var camp = objets.Where(d => d.raison == "camp").ToList(); var feux = camp.Where(d => d.piece == "feu_de_camp").ToList(); Assert.Greater(feux.Count, 0);
            foreach (var f in feux) { int Autour(string debut) => camp.Count(d => d.piece.StartsWith(debut) && math.distance(d.ou.xz, f.ou.xz) < 7); Assert.AreEqual(2, Autour("tente"), "les tentes du camp en " + f.ou); Assert.AreEqual(1, Autour("chariot_bache")); Assert.Greater(Autour("cheval_") + Autour("mulet_"), 0); float route = site.Rues.Min(r => Enumerable.Range(0, r.Axe.Length - 1).Min(i => Loin(f.ou.xz, P(r.Axe[i]), P(r.Axe[i + 1]))) - r.LargeurM / 2); Assert.Less(route, 9, "un camp loin de toute route"); }
            foreach (var d in camp) { float2 p = d.ou.xz; Assert.IsFalse(Dedans(site.Enceintes[0].Contour, p), d.piece + " campe dans la ville"); Assert.IsFalse(site.Champs.Any(c => Dedans(c.Contour, p)), d.piece + " campe dans un champ"); foreach (var s in ScenesDeLaCiteTests.Scenes().Scenes) { float2 q = p - s.coin; float x = math.dot(q, s.sens), z = math.dot(q, s.VersLeFond); Assert.IsFalse(x > 0 && x < s.largeur && z > 0 && z < s.fond, d.piece + " campe dans " + s.sorte); } }
        }
    }
}
