using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // Les gens de Chambéry : par où ils marchent, qui ils sont, ce qu'ils font. Le site est celui du dépôt, les maisons celles du premier
    // jour, et chaque pas se juge contre les murs et la rivière du site, pas contre la grille qui l'a tracé.
    public sealed partial class GensDeLaCiteTests
    {
        const string RACINE = "Assets/ForgeLocal3D/Montagne/";
        static KitCharge kit; static LieuxDeLaCite lieux; static List<BatiPose> poses; static RangementDeLaCite rangement; static Itineraires chemins; static List<IReadOnlyDictionary<string, float>> vitesses; static PeupleDeLaCite peuple; static Func<float, float, float> sol; static CiteDeMontagne.Voisinage voisins;

        static MetiersLus Metiers() { var l = ClientMetiers.Relire(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/metiers-chambery.json")); Assert.IsTrue(l.Presente, l.Absence); return l.Donnees; }

        [OneTimeSetUp] public void Dresser()
        {
            sol = CiteDeMontagneTests.Terrain(); kit = new KitCharge(AssetDatabase.LoadAssetAtPath<KitDeMontagne>(RACINE + "Reglages/Kit.asset")); var s = CiteDeMontagneTests.Site(); var metiers = Metiers(); var batis = metiers.Logis.Select(l => s.Lots[l.Lot].Avec(l.Usage, l.Niveau, s.Lots[l.Lot].Etages)).OrderBy(l => l.Rang).ToList(); voisins = new CiteDeMontagne.Voisinage(batis);
            var maisons = batis.ToDictionary(l => l.Rang, l => CompositionDeMaison.Composer(kit, CiteDeMontagne.Fiche(l, l.Niveau, voisins, sol)));
            rangement = new RangementDeLaCite(s, kit, batis, voisins, l => maisons[l.Rang], sol, ScenesDeLaCiteTests.Arbres(), ScenesDeLaCiteTests.Occupes(), ScenesDeLaCiteTests.Scenes().Sentiers).Ranger(1, 1); poses = new List<BatiPose>();
            foreach (var l in batis) poses.Add(new BatiPose { maison = maisons[l.Rang], ou = new float3(l.A.x, CiteDeMontagne.Seuil(l, sol), l.A.y), lacet = CiteDeMontagne.Lacet(l.Vers), etire = 1, lot = l.Rang });
            for (int i = 0; i < s.Communs.Count; i++)
            {
                var o = s.Communs[i]; if (CiteDeMontagne.OBJETS.Contains(o.Sorte)) continue; uint g = CiteDeMontagne.Graine(i, 90);
                if (o.Sorte == "moulin") { var f = CiteDeMontagne.FicheDuMoulin(o, g, sol, out var coin); poses.Add(new BatiPose { maison = CompositionDeMaison.Composer(kit, f), ou = coin, lacet = o.Cap, etire = 1, lot = -1, nom = o.Nom }); continue; }
                var m = CiteDeMontagne.Ouvrage(kit, o, g, out var centre); float2 ou = CiteDeMontagne.Origine(m, o.Milieu, o.Cap, centre); poses.Add(new BatiPose { maison = m, ou = new float3(ou.x, sol(ou.x, ou.y), ou.y), lacet = o.Cap, etire = 1, lot = -1, nom = o.Nom });
            }
            // L'enceinte du premier jour : ses pans, et ses portes percées dedans.
            var e = s.Enceintes[0]; bool Porte(int i) => e.Portes.Any(p => Vector2.Distance(p.ou, e.Contour[i]) < 1);
            for (int i = 0; i < e.Contour.Length; i++)
            {
                float2 p = e.Contour[i], d = math.normalize((float2)e.Contour[math.min(i + 1, e.Contour.Length - 1)] - (float2)e.Contour[math.max(i - 1, 0)]);
                if (Porte(i)) { var m = Ouvrages.Porte(kit, 1, 3, false, true); float2 ou = CiteDeMontagne.Origine(m, p - new float2(-d.y, d.x) * -1.4f, CiteDeMontagne.Lacet(d)); poses.Add(new BatiPose { maison = m, ou = new float3(ou.x, 0, ou.y), lacet = CiteDeMontagne.Lacet(d), etire = 1, lot = -1, porte = e.Portes.First(x => Vector2.Distance(x.ou, e.Contour[i]) < 1).nom }); }
                if (i + 1 == e.Contour.Length) break; float2 q = e.Contour[i + 1], v = math.normalize(q - p); float de = Porte(i) ? 3.6f : 0, a = math.distance(p, q) - (Porte(i + 1) ? 3.6f : 0);
                poses.Add(new BatiPose { maison = new MaisonComposee { emprise = new float4(0, 0, a - de, Ouvrages.EPAISSEUR) }, ou = new float3(p.x + v.x * de, 0, p.y + v.y * de), lacet = CiteDeMontagne.Lacet(v), etire = 1, lot = -1 });
            }
            var montre = System.Diagnostics.Stopwatch.StartNew(); lieux = new LieuxDeLaCite(s, kit, poses, rangement.Details, rangement.Postes, new ChantierVu[0], sol, null, ScenesDeLaCiteTests.Scenes().Sentiers.Traces, ScenesDeLaCiteTests.Occupes()); double places = montre.Elapsed.TotalMilliseconds; chemins = new Itineraires(lieux); double champs = montre.Elapsed.TotalMilliseconds;
            vitesses = PeupleDeLaCite.CORPS.Select(id => (IReadOnlyDictionary<string, float>)AssetDatabase.LoadAssetAtPath<CorpsDeMontagne>(RACINE + "Corps/" + id + ".corps").liste.ToDictionary(g => g.nom, g => g.vitesse)).ToList();
            double avant = montre.Elapsed.TotalMilliseconds; peuple = new PeupleDeLaCite(chemins, metiers, vitesses); double premiere = montre.Elapsed.TotalMilliseconds; new PeupleDeLaCite(chemins, metiers, vitesses);
            Debug.Log("CALCULS : " + chemins.Nombre + " chemins, " + lieux.Etablis.Count + " établis (" + string.Join(", ", metiers.Ateliers.Where(a => a.Commun == null).GroupBy(a => a.Usage).Select(g => g.Key + " " + g.Count(a => lieux.Etablis.ContainsKey(a.Lot)) + " sur " + g.Count())) + ") ; lieux " + places.ToString("0") + " ms, champs " + (champs - places).ToString("0") + " ms, première journée " + (premiere - avant).ToString("0") + " ms, la suivante " + (montre.Elapsed.TotalMilliseconds - premiere).ToString("0") + " ms");
        }
        [OneTimeTearDown] public void Rendre() { kit?.Dispose(); kit = null; }

        // De toute maison on gagne la place, l'eau, l'église, la halle et la route.
        [Test]
        public void Toute_porte_mene_a_la_place()
        {
            Debug.Log("VOIES : " + lieux.Voies.Nombre + " cases ; " + lieux.Seuils.Count + " portes, " + lieux.Voies.Perdues.Count + " perdues ; puits " + lieux.Puits.Count + ", étals " + lieux.Etals.Count + ", chalands " + lieux.Chalands.Count + ", halle " + lieux.Halle.Count + ", églises " + lieux.Eglises.Count + ", routes " + lieux.Sorties.Count
                + ", champs " + lieux.Champs.Count + ", bancs " + lieux.Bancs.Count + ", causettes " + lieux.Causettes.Count + ", jeux " + lieux.Jeux.Count + ", aumônes " + lieux.Aumones.Count + ", comptoirs " + lieux.Comptoirs.Count + " ; " + string.Join(", ", lieux.Communs.Select(c => c.Key + " " + c.Value.Count)));
            Assert.Greater(lieux.Voies.Nombre, 50000); Assert.Greater(lieux.Seuils.Count, 400); Assert.IsEmpty(lieux.Voies.Perdues, "des portes que rien ne relie à la place");
        }

        // Le château n'est pas coupé de la ville : on y monte, on passe son pont et ses portes, on arrive à la cour et au pied du donjon.
        [TestCase(1)] [TestCase(2)] [TestCase(4)] [TestCase(5)]
        public void On_monte_de_la_place_a_la_cour_du_chateau(int etape)
        {
            var s = CiteDeMontagneTests.Site(); var batis = new List<BatiPose>(); int portes = 0;
            foreach (var o in s.Ouvrages) if (o.Points == null && o.Tient(etape)) { var m = CiteDeMontagne.Ouvrage(kit, o, 7, out var centre); var ou = CiteDeMontagne.Origine(m, new float2(o.Milieu.x, o.Milieu.y), o.Cap, centre); batis.Add(new BatiPose { maison = m, ou = new float3(ou.x, 325, ou.y), lacet = o.Cap, etire = 1, lot = -1 }); if (o.Sorte == "porte") portes++; }
            Assert.AreEqual(etape == 1 ? 0 : etape == 5 ? 2 : 1, portes); var ici = new LieuxDeLaCite(s, kit, batis, new List<Detail>(), new List<Poste>(), new ChantierVu[0], sol);
            foreach (var q in new[] { new float2(-247, -250), new float2(-247, -241.5f), new float2(-247, -233), new float2(-248.8f, -208), new float2(-241.3f, -149.2f) }) if (etape < 4 || q.y < -200) Assert.IsTrue(ici.Voies.Libre(q), "étape " + etape + " : on n'arrive pas à " + q);
            Assert.AreEqual(325, ici.Altitude(new float2(-247, -241.5f)), 0.05f, "on passe dans le fossé, sous le pont");
            // Quand on y bâtit, la cour s'ouvre d'un mur à l'autre : un donjon posé sur l'allée ne coupe pas ceux qui travaillent derrière lui.
            ici = new LieuxDeLaCite(s, kit, batis, new List<Detail>(), new List<Poste>(), new[] { new ChantierVu { ouvrage = ClientCite.FORTERESSE, etape = "murs", lot = -1 } }, sol); var coins = s.Cour.Select(p => (float2)p).ToArray(); float2 milieu = coins.Aggregate((a, b) => a + b) / coins.Length; Assert.Greater(coins.Length, 6);
            foreach (var p in coins) { float2 q = p + math.normalize(milieu - p) * 11; Assert.IsTrue(ici.Voies.Approcher(q, 5, out _), "étape " + etape + " : la cour est coupée, on n'arrive pas à " + q); }
        }

        // Le regard s'arrête au mur du rez-de-chaussée, et à l'étage qui s'avance : la souris atteint celui qui passe dessous.
        [Test]
        public void On_voit_qui_passe_sous_un_etage_en_encorbellement()
        {
            var m = poses.Where(p => p.lot >= 0 && p.maison.pleins != null).Select(p => p.maison).First(); float avance = -m.emprise.y, x = m.emprise.z / 2; Assert.Greater(avance, 0.3f); float Vers(float3 oeil, float3 but) => CiteDeMontagne.Arret(m, oeil, math.normalize(but - oeil));
            var oeil = new float3(x, 6, -9); var dessous = new float3(x, 1.2f, -avance / 2); Assert.Greater(Vers(oeil, dessous), math.distance(oeil, dessous), "l'étage cache celui qui passe dessous");
            var mur = new float3(x, 1.2f, 0); Assert.AreEqual(math.distance(oeil, mur), Vers(oeil, mur), 0.01f, "le regard traverse le mur"); var etage = new float3(x, KitDeMontagne.RDC + 1, -avance); Assert.AreEqual(math.distance(oeil, etage), Vers(oeil, etage), 0.01f, "le regard traverse l'étage");
            var derriere = new float3(x, 1.2f, m.emprise.w + 2); Assert.Less(Vers(oeil, derriere), math.distance(oeil, derriere), "on voit à travers la maison"); Assert.AreEqual(float.MaxValue, Vers(oeil, new float3(-20, 1.2f, 4)), "le regard passe à côté");
        }

        // Pendant que la porte du château monte, on passe dessous : sans quoi personne n'irait bâtir l'enceinte derrière elle.
        [Test]
        public void On_passe_sous_une_porte_qui_monte()
        {
            var s = CiteDeMontagneTests.Site(); var o = s.Ouvrages.Find(g => g.Sorte == "porte" && g.Etape == 2); var m = CiteDeMontagne.Ouvrage(kit, o, 7, out var centre); var ou = CiteDeMontagne.Origine(m, new float2(o.Milieu.x, o.Milieu.y), o.Cap, centre); var pose = new float3(ou.x, 325, ou.y);
            foreach (string etape in CiteDeMontagne.ETAPES)
            {
                var d = new ChantierDresse { ouvrage = ClientCite.FORTERESSE, etape = etape }; d.aires.Add(Emprise.De(new float2(o.Milieu.x, o.Milieu.y), o.Cap, new float2(-6, -6), new float2(6, 6))); foreach (var e in m.pleins) d.murs.Add(Emprise.De(ou, o.Cap, e.xy, e.zw));
                var c = new Ouvrages.Composeur(kit, 5); Ouvrages.EchafauderAutour(c, m, false, m.hauteurDuMur, _ => 0, null); d.Echafauder(c.m, pose, o.Cap, new float2(325.7f, 325 + m.hauteurDuMur), new float2(324.4f, 325 + m.hauteurDuMur + 0.4f)); Assert.Greater(d.planchers.Count, 12);
                var chantier = OuvriersDeLaCite.Placer(d, kit, p => sol(p.x, p.y)); var ici = new LieuxDeLaCite(s, kit, new BatiPose[0], new List<Detail>(), new List<Poste>(), new[] { chantier }, sol);
                Assert.IsTrue(ici.Voies.Libre(new float2(-248.8f, -208)), etape + " : la porte est bouchée"); Assert.Greater(chantier.postes.Count, 5, etape + " : ses ouvriers n'ont pas où se tenir");
            }
        }

        // Tous ceux qui sont dehors à cet instant.
        static List<(Personne p, Instant i)> Dehors(PeupleDeLaCite ville, float t) { var vus = new List<(Personne, Instant)>(); foreach (var p in ville.Gens) { int k = 0; var i = PeupleDeLaCite.Voir(p, t, ref k); if (i.dehors) vus.Add((p, i)); } return vus; }

        // Les murs vrais autour d'un point : les bâtiments tels qu'ils sont posés, sans la marge que la grille leur donne.
        static Dictionary<int2, List<(Emprise e, BatiPose b)>> Murs(IEnumerable<BatiPose> batis)
        {
            var cases = new Dictionary<int2, List<(Emprise, BatiPose)>>();
            foreach (var b in batis) foreach (var q in b.maison.pleins ?? new[] { b.maison.emprise })
            {
                var e = Emprise.De(b.ou.xz, b.lacet, new float2(q.x * b.etire, q.y), new float2(q.z * b.etire, q.w)); float2 bas = float.MaxValue, haut = float.MinValue; for (int k = 0; k < 4; k++) { float2 p = e.Ou((k & 1) == 0 ? e.bornes.x : e.bornes.z, (k >> 1) == 0 ? e.bornes.y : e.bornes.w); bas = math.min(bas, p); haut = math.max(haut, p); }
                int2 c0 = (int2)math.floor(bas / 8), c1 = (int2)math.floor(haut / 8); for (int y = c0.y; y <= c1.y; y++) for (int x = c0.x; x <= c1.x; x++) { var c = new int2(x, y); if (!cases.TryGetValue(c, out var l)) cases[c] = l = new List<(Emprise, BatiPose)>(); l.Add((e, b)); }
            }
            return cases;
        }

        // Où quelqu'un passe dans sa journée : un point tous les trente centimètres d'une marche, un seul là où il se tient. Quand il mène une
        // charrette ou qu'il en laisse passer une, il n'est plus sur son chemin : un point tous les quarts de seconde.
        static IEnumerable<(float t, Instant i)> Pas(Personne p)
        {
            int k = 0; var faits = new HashSet<(Chemin, bool)>(); for (int e = 0; e < p.journee.Length; e++) { var q = p.journee[e]; if (!q.dehors || q.chemin != null && !faits.Add((q.chemin, q.retour))) continue; // le même chemin, repris, ne se rejuge pas
                float fin = e + 1 < p.journee.Length ? p.journee[e + 1].debut : PeupleDeLaCite.JOUR, pas = q.mene != null ? 0.25f : q.chemin != null ? 0.3f / q.allure : fin - q.debut; for (float t = q.debut + pas / 2; t < fin; t += pas) yield return (t, PeupleDeLaCite.Voir(p, t, ref k)); }
            if (p.ecarts != null) foreach (var x in p.ecarts) for (float t = x.debut; t < x.fin; t += 0.25f) { var i = PeupleDeLaCite.Voir(p, t, ref k); if (i.dehors) yield return (t, i); }
        }

        // Toute la journée, chacun est dehors : ni dans un mur, sauf à sa porte et à son comptoir, ni dans la rivière, sauf sur un pont.
        static List<string> Traverses(PeupleDeLaCite ville, LieuxDeLaCite lieux, IEnumerable<BatiPose> batis, out int positions)
        {
            var murs = Murs(batis); var site = CiteDeMontagneTests.Site(); var fautes = new List<string>(); positions = 0; var ateliers = Metiers().Ateliers; var eau = site.Eau.Select(p => new float2(p.x, p.y)).ToArray(); var communes = lieux.Communs.Values.SelectMany(l => l).Concat(lieux.Eglises).Where(h => h.dedans).ToList();
            var ponts = site.Ponts.Select(p => Emprise.De(new float2(p.Milieu.x, p.Milieu.y), p.Cap, new float2(-p.Arches * Ouvrages.ARCHE / 2 - 1, -2.4f), new float2(p.Arches * Ouvrages.ARCHE / 2 + 1, 2.4f))).ToList(); bool Seuil(float2[] c, float2 ou) { float2 e = c[1] - c[0]; return math.distance(ou, c[0] + e * math.saturate(math.dot(ou - c[0], e) / math.lengthsq(e))) < 0.08f; }
            foreach (var p in ville.Gens.Where(Juge))
            {
                // Les seules places qu'il ait dans un mur : le pas de sa porte, celui d'un bâtiment où il va travailler ou que sert sa charrette, et l'autre côté de son comptoir.
                var passages = communes.Select(h => new[] { h.ou.xz, h.abord }).ToList(); foreach (int lot in new[] { p.lot, p.poste == "renfort" ? ateliers[p.atelier].Lot : -1, p.chantier?.lot ?? -1 }.Concat(p.charrette?.portees.Select(x => x.porte.lot) ?? new int[0])) if (lieux.Seuils.TryGetValue(lot, out var s)) passages.Add(new[] { s.sortie[0].xz, s.pied }); lieux.Comptoirs.TryGetValue(p.lot, out var comptoir);
                foreach (var (t, i) in Pas(p))
                {
                    float2 ou = i.ou.xz; positions++; string mur = null;
                    if (murs.TryGetValue((int2)math.floor(ou / 8), out var pres)) foreach (var (e, b) in pres) if (e.Distance(ou) < -0.02f && !(comptoir != null && p.poste == "comptoir" && math.distance(comptoir.ou.xz, ou) < 0.01f) && !passages.Any(c => Seuil(c, ou))) { mur = "dans un mur de " + (b.nom ?? b.lot.ToString()) + ", à " + -e.Distance(ou) + " m"; break; }
                    if (mur == null) for (int j = 0; j + 1 < eau.Length; j++) { float2 a = eau[j], v = eau[j + 1] - a; if (math.distance(ou, a + v * math.saturate(math.dot(ou - a, v) / math.lengthsq(v))) < site.LargeurDeLEau / 2 && !ponts.Any(q => q.Distance(ou) <= 0)) { mur = "dans la rivière"; break; } }
                    if (mur != null) fautes.Add(mur + " : " + p.role + " " + p.metier + " du lot " + p.lot + " à " + t.ToString("0") + " s en " + ou + " : " + i.dit);
                }
            }
            return fautes;
        }

        [Test]
        public void Nul_ne_traverse_un_mur_ni_ne_marche_sur_l_eau()
        {
            var fautes = Traverses(peuple, lieux, poses, out int positions); Debug.Log("PAS : " + positions + " positions, " + fautes.Count + " fautes"); Assert.Greater(positions, 200000); Assert.IsEmpty(fautes.Take(12), fautes.Count + " positions fautives");
        }

        // Le jour se joue en boucle : à ses deux bouts, la rue est vide. Personne ne disparaît en chemin, et chacun dit ce qu'il fait dehors.
        [Test]
        public void Chacun_est_chez_soi_aux_deux_bouts_du_jour()
        {
            Assert.IsEmpty(Dehors(Eux, 0.01f).Select(v => v.i.dit)); Assert.IsEmpty(Dehors(Eux, PeupleDeLaCite.JOUR - 0.5f).Select(v => v.p.poste + " " + v.i.dit)); foreach (var p in Eux.Gens) for (int k = 1; k < p.journee.Length; k++) Assert.GreaterOrEqual(p.journee[k].debut, p.journee[k - 1].debut, "une étape commence avant la précédente");
            Assert.IsEmpty(Eux.Gens.Where(p => p.journee.Any(e => e.dehors && string.IsNullOrWhiteSpace(e.dit))).Select(p => p.metier + " au " + p.poste).Distinct(), "dehors sans rien dire");
        }

        // Une marche mène là où commence l'étape d'après : personne ne saute d'un endroit à un autre.
        [Test]
        public void Personne_ne_saute()
        {
            var sauts = new List<string>(); int pas = 0;
            foreach (var p in Eux.Gens.Where(Juge))
            {
                int k = 0; float3? avant = null; for (float t = 0; t < PeupleDeLaCite.JOUR; t += 0.5f) { var i = PeupleDeLaCite.Voir(p, t, ref k); if (!i.dehors || i.presence < 0.05f) { avant = null; if (k + 1 < p.journee.Length) t = math.max(t, p.journee[k + 1].debut - 0.5f); else break; continue; } if (avant.HasValue) { pas++; if (math.distance(avant.Value, i.ou) > 1.9f) sauts.Add(p.role + " " + p.poste + " " + i.dit + " : " + math.distance(avant.Value, i.ou).ToString("0.0") + " m à " + t.ToString("0") + " s, de " + avant.Value + " à " + i.ou); } avant = i.ou; }
            }
            Assert.Greater(pas, Eux.Gens.Count(Juge) * 250); Assert.IsEmpty(sauts.Take(12), sauts.Count + " sauts");
        }

        // Deux personnes ne se tiennent jamais à la même place.
        [Test]
        public void Nul_ne_prend_la_place_d_un_autre()
        {
            int vus = 0; var fautes = new List<string>();
            for (float t = 60; t < PeupleDeLaCite.JOUR; t += 90)
            {
                var la = Dehors(Eux, t).Where(v => vitesses[v.p.corps][v.i.geste] == 0).ToList(); vus += la.Count; var cases = new Dictionary<int2, List<(Personne p, Instant i)>>();
                foreach (var v in la) { var c = (int2)math.floor(v.i.ou.xz); for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) if (cases.TryGetValue(c + new int2(x, y), out var l)) foreach (var w in l) if (math.distance(w.i.ou.xz, v.i.ou.xz) < 0.4f && math.abs(w.i.ou.y - v.i.ou.y) < 1) fautes.Add(t + " s : " + v.i.dit + " / " + w.i.dit); if (!cases.TryGetValue(c, out var ici)) cases[c] = ici = new List<(Personne, Instant)>(); ici.Add(v); }
            }
            Assert.Greater(vus, 3000); Assert.IsEmpty(fautes.Take(12), fautes.Count + " places prises deux fois");
        }

        // Chaque atelier ouvert a les bras que le monde lui donne, un atelier fermé n'en a aucun ; de même pour les boutiques. Ses artisans y
        // logent ; ceux que la ville lui prête sont des paysans.
        static void Compter(PeupleDeLaCite ville, MetiersLus m)
        {
            var bras = ville.Gens.Where(p => p.atelier >= 0).GroupBy(p => p.atelier).ToDictionary(g => g.Key, g => g.ToList()); int comptes = 0;
            for (int k = 0; k < m.Ateliers.Count; k++) { var a = m.Ateliers[k]; bras.TryGetValue(k, out var eux); Assert.AreEqual(a.Ouvert ? a.Bras : 0, eux?.Count ?? 0, a.Usage + " " + (a.Commun ?? a.Lot.ToString())); if (eux == null) continue; comptes += eux.Count; var prets = eux.Where(p => p.metier != a.Metier).ToList(); Assert.AreEqual(a.Renfort * 2, prets.Count, a.Usage + " : les bras que la ville lui prête"); Assert.IsTrue(prets.All(p => p.metier == PeupleDeLaCite.PAYSANS)); if (a.Commun == null) Assert.IsTrue(eux.Except(prets).All(p => p.lot == a.Lot), "un artisan loge ailleurs qu'à son atelier"); }
            for (int k = 0; k < m.Boutiques.Count; k++) { var b = m.Boutiques[k]; bras.TryGetValue(m.Ateliers.Count + k, out var eux); Assert.AreEqual(b.Ouverte ? b.Foyers * 2 : 0, eux?.Count ?? 0, "boutique " + b.Lot); comptes += eux?.Count ?? 0; }
            Assert.AreEqual(m.Metiers.Sum(x => x.Bras), comptes, "les bras de tous les métiers"); Assert.Greater(comptes, 200);
        }

        [Test]
        public void Les_metiers_a_l_ecran_sont_ceux_du_monde()
        {
            var m = Metiers(); Compter(peuple, m); var dix = Dehors(peuple, PeupleDeLaCite.A(10));
            // À dix heures, chaque atelier ouvert qui a un établi ou un comptoir y montre quelqu'un, avec l'outil de son métier.
            var outils = new Dictionary<string, string> { { "forge", "forge" }, { "tannerie", "racloir" }, { "scierie", "scie" }, { "four", "hache" }, { "tissage", "quenouille" } }; int etablis = 0;
            foreach (var a in m.Ateliers.Where(a => a.Ouvert && a.Commun == null && lieux.Etablis.ContainsKey(a.Lot))) { var lui = peuple.Gens.Single(p => p.lot == a.Lot && p.poste == "établi"); etablis++; Assert.IsTrue(lui.journee.Any(e => e.charge == outils[a.Usage]), a.Usage + " sans son outil"); }
            Assert.Greater(etablis, 15, "des artisans devant leur porte"); Assert.Greater(dix.Count(v => v.p.poste == "comptoir"), 40); Assert.Greater(dix.Count(v => v.p.poste == "étal"), 15);
        }

        // Ce qui a fermé hier renvoie ses gens aux champs ; le reste de la ville ne change pas sa journée pour autant.
        [Test]
        public void Un_atelier_ferme_n_a_plus_ses_artisans()
        {
            var m = Metiers(); int k = m.Ateliers.FindIndex(a => a.Usage == "forge" && a.Ouvert && lieux.Etablis.ContainsKey(a.Lot)); Assert.GreaterOrEqual(k, 0); var forge = m.Ateliers[k]; m.Metiers.Find(x => x.Usage == "forge").Bras -= forge.Bras; forge.Ouvert = false; forge.Arret = "sans_matiere";
            var apres = new PeupleDeLaCite(chemins, m, vitesses); Compter(apres, m); Assert.IsFalse(apres.Gens.Any(p => p.lot == forge.Lot && p.poste == "établi")); Assert.IsTrue(peuple.Gens.Any(p => p.lot == forge.Lot && p.poste == "établi"));
            var avant = peuple.Gens.ToDictionary(p => p.Cle, p => p.empreinte); int memes = apres.Gens.Count(p => avant.TryGetValue(p.Cle, out uint e) && e == p.empreinte); Debug.Log("STABLES : " + memes + " journées sur " + apres.Gens.Count); Assert.Greater(memes, apres.Gens.Count * 0.9f, "un atelier qui ferme bouleverse la rue");
        }

        // Un moulin bâti dans une maison : ses gens ne tiennent pas boutique, ils vont et viennent de ses meules à la halle, le meunier comme les autres.
        [Test]
        public void Le_meunier_d_une_maison_porte_sa_farine()
        {
            var m = Metiers(); var close = m.Boutiques.First(b => !b.Ouverte && b.Foyers > 0 && lieux.Comptoirs.ContainsKey(b.Lot)); m.Boutiques.Remove(close); m.Ateliers.Add(new AtelierLu { Usage = "moulin", Metier = "meuniers", Lot = close.Lot, Foyers = 1, Bras = 2, Ouvert = true, FaitKg = 1347, PleinKg = 1347 }); m.Metiers.Find(x => x.Usage == "moulin").Bras += 2;
            var ville = new PeupleDeLaCite(chemins, m, vitesses); Compter(ville, m); var eux = ville.Gens.Where(p => p.atelier == m.Ateliers.Count - 1).ToList(); Assert.AreEqual("homme", eux[0].role);
            foreach (var p in eux) { Assert.AreEqual("halle", p.poste, p.role); var dits = p.journee.Where(e => e.dehors).Select(e => e.dit).ToList(); CollectionAssert.AreEqual(new[] { "Porte la farine à la halle", "À la halle, à la pesée", "Apporte du grain au moulin" }, dits.Take(3)); Assert.IsTrue(p.journee.Any(e => !e.dehors && e.dit == "Au moulin")); }
            peuples = new[] { ville }; try { Chacun_est_chez_soi_aux_deux_bouts_du_jour(); } finally { peuples = null; }
        }

        // La ville sert un métier d'abord : des paysans d'à côté viennent le matin chez ses artisans, y portent jusqu'au soir, et rentrent.
        static MetiersLus Servis(out AtelierLu forge, out AtelierLu moulin)
        {
            var m = Metiers(); forge = m.Ateliers.Where(a => a.Usage == "forge" && a.Ouvert).OrderByDescending(a => a.Foyers).First(); moulin = m.Ateliers.Find(a => a.Usage == "moulin");
            foreach (var (a, n) in new[] { (forge, 2), (moulin, 3) }) { Assert.AreEqual(0, a.Renfort); a.Foyers += n; a.Renfort = n; a.Bras += 2 * n; m.Metiers.Find(x => x.Metier == a.Metier).Bras += 2 * n; } return m;
        }
        [Test]
        public void Les_bras_que_la_ville_prete_viennent_des_maisons_voisines()
        {
            var m = Servis(out var forge, out var moulin); var ville = new PeupleDeLaCite(chemins, m, vitesses); Compter(ville, m); var porte = lieux.Portes[(int)forge.Lot]; int k = m.Ateliers.IndexOf(forge), portees = 0;
            var eux = ville.Gens.Where(p => p.atelier == k && p.metier == PeupleDeLaCite.PAYSANS).ToList(); Assert.AreEqual(4, eux.Count); Assert.AreEqual(2, eux.Select(p => (p.lot, p.foyer)).Distinct().Count()); Assert.AreEqual(forge.Foyers - forge.Renfort, ville.Foyers((int)forge.Lot).Where(f => f.metier == "forgerons").Sum(f => f.foyers), "ceux qu'on prête à la forge n'y logent pas"); Assert.IsTrue(eux.All(p => p.poste == "renfort"));
            foreach (var p in eux)
            {
                Assert.Less(math.distance(lieux.Seuils[p.lot].pied, porte.abord), 90, "la ville les fait venir de loin"); var sorties = p.journee.Where(e => e.dehors).ToList();
                if (p.lot != forge.Lot) { Assert.Less(math.distance(sorties.First().chemin.Fin, porte.ou.xz), 0.1f, "son premier chemin ne mène pas à l'atelier"); Assert.AreEqual("Rentre chez soi", sorties.Last().dit); Assert.AreSame(sorties.First().chemin, sorties.Last().chemin); }
                Assert.IsTrue(p.journee.Any(e => !e.dehors && e.dit == "À la forge, au soufflet"), "il n'y entre pas"); if (p.journee.Any(e => e.dit == "Porte des outils à la halle")) portees++; Assert.IsFalse(p.journee.Any(e => e.geste == "piocher"));
            }
            Assert.Greater(portees, 1, "aucun ne porte"); Assert.IsTrue(ville.Gens.Where(p => p.atelier == m.Ateliers.IndexOf(moulin)).All(p => p.journee.Any(e => e.dehors)), "le moulin n'a pas de logis : chacun y vient");
            peuples = new[] { ville }; try { var fautes = Traverses(ville, lieux, poses, out int positions); Assert.Greater(positions, 300); Assert.IsEmpty(fautes.Take(12), fautes.Count + " positions fautives"); Chacun_est_chez_soi_aux_deux_bouts_du_jour(); } finally { peuples = null; }
            // Le reste de la ville garde sa journée.
            var avant = peuple.Gens.ToDictionary(p => p.Cle, p => p.empreinte); int memes = ville.Gens.Count(p => avant.TryGetValue(p.Cle, out uint e) && e == p.empreinte); Assert.Greater(memes, ville.Gens.Count * 0.9f);
            // Il le dit, et sa maison aussi ; sa femme, restée au logis, dit que c'est son foyer.
            var s = CiteDeMontagneTests.Site(); var c = Cite(); string Dire(Personne p) => Passant(p, null, m, s, c); string ouvrage = "Forge : " + forge.Bras + " bras au travail hier, "; StringAssert.Contains("\nPrête ses bras à un métier que la ville sert d'abord.\n" + ouvrage, Dire(eux[0]));
            var femme = new Personne { lot = eux[0].lot, foyer = eux[0].foyer, membre = 1, metier = eux[0].metier, role = "femme", ouvrage = k }; StringAssert.Contains("\nSon foyer prête ses bras à un métier que la ville sert d'abord.\n" + ouvrage, Dire(femme));
            int n = ville.Foyers(eux[0].lot).Where(f => f.metier == PeupleDeLaCite.PAYSANS && f.ouvrage == k).Sum(f => f.foyers); string maison = LignesLues.Lire(MotsDesGens.DUneMaison(eux[0].lot, ville.Foyers(eux[0].lot), m, c));
            StringAssert.Contains("\nPaysans : " + (n > 1 ? n + " foyers\nPrêtés" : "1 foyer\nPrêté") + " à un atelier.\n" + ouvrage, maison);
        }

        // ---------- Ceux qui bâtissent ----------

        // Une maison à cette étape, telle que le décor la dresse : son sol foulé, ses tas, ses planchers.
        static ChantierDresse UneMaison(LotDuSite l, string etape)
        {
            var d = new ChantierDresse { ouvrage = ClientCite.MAISON, etape = etape, lot = l.Rang }; var a = CiteDeMontagne.AireDUneMaison(l); d.aires.Add(new Emprise { origine = a.coin, sens = a.sens, bornes = new float4(0, 0, a.largeur, a.fond) }); float2 u = l.Vers, v = l.VersLeFond, o = l.A;
            d.murs.Add(new Emprise { origine = o, sens = u, bornes = new float4(0, 0, l.Largeur, l.Profondeur) }); var f = CiteDeMontagne.Fiche(l, l.Niveau, voisins, sol); var m = CompositionDeMaison.Composer(kit, f); float y = CiteDeMontagne.Seuil(l, sol), lacet = CiteDeMontagne.Lacet(l.Vers); var ou = new Vector3(l.A.x, y, l.A.y);
            d.Echafauder(CiteDeMontagne.Echafaudage(kit, l.Rang, f, m, ou, lacet, sol), ou, lacet, new float2(y + 0.35f, y + m.hauteurDuFaite), new float2(y - 1, y + m.hauteurDuMur + 0.3f));
            d.objets.Add(("equarris", o + u * 2 + v * (l.Profondeur + 3), lacet, 1)); d.objets.Add(("blocs", o + u * 2 - v * 2.35f, lacet, 1)); d.objets.Add(("chevalets", o + u * (l.Largeur - 1.5f) - v * 2.35f, lacet, 1)); return d;
        }
        // Les pans neufs de l'enceinte, leurs échafaudages dedans, leurs tas à leur pied.
        static ChantierDresse LesMurs(SiteLu s, string etape)
        {
            var d = new ChantierDresse { ouvrage = ClientCite.ENCEINTE, etape = etape };
            foreach (var (a, b) in CiteDeMontagne.PansNeufs(s, 2))
            {
                float2 v = math.normalize(b - a), z = new float2(-v.y, v.x); float l = math.distance(a, b), lacet = CiteDeMontagne.Lacet(v), bas = sol((a.x + b.x) / 2, (a.y + b.y) / 2); var ou = new float3(a.x, bas, a.y); d.aires.Add(new Emprise { origine = a, sens = v, bornes = new float4(0, 0, l, CiteDeMontagne.SOL_D_UN_PAN) }); d.murs.Add(new Emprise { origine = a, sens = v, bornes = new float4(0, 0, l, Ouvrages.EPAISSEUR) });
                float Terrain(float3 q) { float2 p = a + v * q.x + z * q.z; return sol(p.x, p.y) - bas; } var c = new Ouvrages.Composeur(kit, 5); Ouvrages.Echafauder(c, new float3(l, 0, Ouvrages.EPAISSEUR + 0.06f), math.PI, l, _ => Ouvrages.CHEMIN, Terrain); d.Echafauder(c.m, ou, lacet, new float2(bas + 0.7f, bas + Ouvrages.CHEMIN + 1.8f), new float2(bas - 0.6f, bas + Ouvrages.CHEMIN + 0.4f));
                for (float x = 8; x < l - 5; x += 16) d.objets.Add((((int)x / 16) % 2 == 0 ? "blocs" : "equarris", a + v * x + z * CiteDeMontagne.RECUL_DES_TAS, lacet, 1.6f));
            }
            return d;
        }

        // Un chantier a les bras que le monde y paie, ni plus ni moins ; ils y font ce que veut l'étape, et n'y traversent aucun mur.
        [Test]
        public void Un_chantier_a_les_bras_que_le_monde_y_paie()
        {
            var s = CiteDeMontagneTests.Site(); float2 P(Vector2 v) => new float2(v.x, v.y); var libres = s.Lots.Where(l => !lieux.Seuils.ContainsKey(l.Rang) && l.Largeur > 6 && l.Profondeur > 7 && lieux.Voies.Libre(P(l.A + l.B) / 2 - P(l.VersLeFond) * 1.8f) && lieux.Voies.Libre(P(l.A + l.B) / 2 - P(l.VersLeFond) * 3)).ToList(); Assert.Greater(libres.Count, 10);
            var chantiers = new List<ChantierVu>(); var batis = poses.ToList(); var outils = new Dictionary<string, string[]> { { "fondations", new[] { "piocher", "maconner" } }, { "charpente", new[] { "scier", "marteler" } }, { "echafaudage", new[] { "marteler" } }, { "murs", new[] { "maconner" } }, { "toit", new[] { "maconner" } } };
            for (int e = 0; e < CiteDeMontagne.ETAPES.Length; e++)
            {
                var l = e == 2 ? libres.OrderByDescending(x => x.Largeur * x.Fond).First() : libres[e * (libres.Count - 1) / 4]; l = l.Avec("logis", 1 + e % 3, 1); var d = UneMaison(l, CiteDeMontagne.ETAPES[e]); if (e == 2) d.objets.Clear(); // le premier jour de l'échafaudage : la charpente a pris tout le bois, et l'on ne monte encore nulle part
                var c = OuvriersDeLaCite.Placer(d, kit, p => sol(p.x, p.y)); c.bras = 12; c.part = e == 2 ? 0 : 0.5f; chantiers.Add(c); if (e >= 3) batis.Add(new BatiPose { maison = new MaisonComposee { emprise = new float4(0, 0, l.Largeur, l.Profondeur) }, ou = new float3(l.A.x, 0, l.A.y), lacet = CiteDeMontagne.Lacet(l.Vers), etire = 1, lot = -1, nom = "chantier " + CiteDeMontagne.ETAPES[e] });
            }
            var murs = OuvriersDeLaCite.Placer(LesMurs(s, "murs"), kit, p => sol(p.x, p.y)); murs.bras = 120; murs.part = 0.36f; chantiers.Add(murs); foreach (var m in LesMurs(s, "murs").murs) batis.Add(new BatiPose { maison = new MaisonComposee { emprise = m.bornes }, ou = new float3(m.origine.x, 0, m.origine.y), lacet = CiteDeMontagne.Lacet(m.sens), etire = 1, lot = -1, nom = "pan neuf" });

            var places = new LieuxDeLaCite(s, kit, poses, rangement.Details, rangement.Postes, chantiers, sol, null, ScenesDeLaCiteTests.Scenes().Sentiers.Traces, ScenesDeLaCiteTests.Occupes()); var ville = new PeupleDeLaCite(new Itineraires(places), Metiers(), vitesses); var log = new System.Text.StringBuilder("CHANTIERS :");
            var ouvriers = ville.Gens.Where(p => p.poste == "chantier").ToList(); Assert.AreEqual(chantiers.Sum(c => c.bras), ouvriers.Count); foreach (var c in chantiers)
            {
                // À dix heures, les siens sont chez lui : à une place, en haut d'un plancher, ou en route d'un tas à l'ouvrage.
                bool Ici(float2 p) => c.aires.Any(a => a.Distance(p) < 3); var vus = new List<Instant>(); float t = PeupleDeLaCite.A(10); foreach (var p in ouvriers) { int k = 0; var i = PeupleDeLaCite.Voir(p, t, ref k); if (i.dehors && Ici(i.ou.xz)) vus.Add(i); }
                Assert.LessOrEqual(c.postes.GroupBy(h => (int3)math.round(h.ou * 20)).Max(g => g.First().dedans ? 1 : g.Count()), 1, c.etape + " : deux places au même endroit"); int hauts = vus.Count(i => i.ou.y > sol(i.ou.x, i.ou.z) + 0.6f), arrives = ouvriers.Count(p => p.journee.Any(e => e.chemin != null && Ici(e.chemin.Fin))); log.Append("\n  " + c.ouvrage + " " + c.etape + " : " + c.bras + " bras, " + c.postes.Count + " places, " + c.tas.Count + " tas ; à dix heures " + vus.Count + " dehors, dont " + hauts + " en haut : " + string.Join(", ", vus.GroupBy(i => i.geste + (i.charge == null ? "" : " " + i.charge)).OrderByDescending(g => g.Count()).Select(g => g.Key + " " + g.Count())));
                Assert.AreEqual(c.bras, arrives, c.etape + " : ils n'y viennent pas tous"); Assert.Greater(vus.Count, c.bras * 0.6f, c.etape); foreach (string g in outils[c.etape]) Assert.IsTrue(vus.Any(i => i.geste == g), c.etape + " sans personne à " + g); if (c.etape == "murs" || c.etape == "toit") Assert.Greater(hauts, c.bras * 0.2f, c.etape + " : personne sur les planchers");
            }
            Debug.Log(log.ToString()); peuples = new[] { ville }; try { var fautes = Traverses(ville, places, batis, out int positions); Assert.Greater(positions, 20000); Assert.IsEmpty(fautes.Take(12), fautes.Count + " positions fautives"); Personne_ne_saute(); Nul_ne_prend_la_place_d_un_autre(); Chacun_est_chez_soi_aux_deux_bouts_du_jour(); } finally { peuples = null; }
            // Sans grain pour les payer, le chantier est désert.
            foreach (var c in chantiers) c.bras = 0; Assert.IsFalse(new PeupleDeLaCite(new Itineraires(places), Metiers(), vitesses).Gens.Any(p => p.poste == "chantier"));
        }
        // Tant qu'une maison est debout, on n'y monte rien et l'on n'y creuse pas : ceux qui l'agrandiront ouvrent ses fondations du dehors, et
        // ceux qui l'aménagent préparent les pièces devant elle, puis entrent par sa porte. On y vit toujours. `seule` : rien ne la touche ;
        // sinon, elle tient à ses voisines.
        [TestCase(true, true)] [TestCase(true, false)] [TestCase(false, true)]
        public void On_travaille_autour_d_une_maison_encore_debout(bool amenagement, bool seule)
        {
            var s = CiteDeMontagneTests.Site(); float2 P(Vector2 v) => new float2(v.x, v.y); var m = Metiers();
            // Combien de places libres à un mètre de ses murs.
            int Autour(LotDuSite l) => Enumerable.Range(0, 40).Count(k => { float t = k % 10 / 9f, x = k < 20 ? t * l.Largeur : k < 30 ? -1 : l.Largeur + 1, z = k < 10 ? -1 : k < 20 ? l.Profondeur + 1 : t * l.Profondeur; return lieux.Voies.Libre(P(l.A) + P(l.Vers) * x + P(l.VersLeFond) * z); });
            var chez = m.Logis.Where(q => lieux.Portes.ContainsKey(q.Lot) && s.Lots[q.Lot].Largeur > 6 && (seule || q.Usage == "echoppe" && lieux.Voies.Libre(P(s.Lots[q.Lot].A + s.Lots[q.Lot].B) / 2 - P(s.Lots[q.Lot].VersLeFond) * 3))).OrderByDescending(q => seule ? Autour(s.Lots[q.Lot]) : s.Lots[q.Lot].Largeur).First(); var l = s.Lots[chez.Lot].Avec("forge", chez.Niveau, s.Lots[chez.Lot].Etages);
            var d = UneMaison(l, "fondations"); d.planchers.Clear(); d.debout = true; d.amenagement = amenagement; var chantier = OuvriersDeLaCite.Placer(d, kit, p => sol(p.x, p.y)); chantier.bras = 12; chantier.part = 0.5f;
            var places = new LieuxDeLaCite(s, kit, poses, rangement.Details, rangement.Postes, new[] { chantier }, sol, null, ScenesDeLaCiteTests.Scenes().Sentiers.Traces, ScenesDeLaCiteTests.Occupes()); var ville = new PeupleDeLaCite(new Itineraires(places), m, vitesses); var eux = ville.Gens.Where(p => p.poste == "chantier").ToList(); Assert.AreEqual(12, eux.Count);
            var vus = new List<Instant>(); int dedans = 0; foreach (var p in eux) { int k = 0; var i = PeupleDeLaCite.Voir(p, PeupleDeLaCite.A(10), ref k); if (i.dehors) vus.Add(i); else if (p.journee[k].dit == "Refait le dedans d'une maison") dedans++; }
            Debug.Log("DEBOUT : lot " + l.Rang + ", " + Autour(l) + " places libres autour, " + chantier.postes.Count + " places, " + chantier.tas.Count + " tas ; à dix heures " + dedans + " dedans, " + vus.Count + " dehors : " + string.Join(", ", vus.GroupBy(i => i.geste + (i.charge == null ? "" : " " + i.charge)).Select(g => g.Key + " " + g.Count())));
            Assert.IsTrue(vus.All(i => i.ou.y < sol(i.ou.x, i.ou.z) + 0.6f), "quelqu'un est en l'air"); Assert.IsTrue(vus.All(i => d.murs[0].Distance(i.ou.xz) > -0.02f || math.distance(i.ou.xz, places.Portes[l.Rang].ou.xz) < 1.2f), "quelqu'un travaille dans les murs"); Assert.AreEqual(!amenagement, eux.Any(p => p.journee.Any(e => e.geste == "piocher"))); int pics = chantier.postes.Count(h => h.geste == "piocher" && d.murs[0].Distance(h.ou.xz) > 0 && d.murs[0].Distance(h.ou.xz + new float2(math.sin(h.cap), math.cos(h.cap))) < 0); if (!amenagement) Assert.Greater(pics, 2, "nul n'ouvre ses fondations du dehors");
            Assert.Greater(vus.Count, amenagement ? 2 : 7); if (amenagement) Assert.Greater(dedans, 2, "personne n'y entre"); else Assert.AreEqual(0, dedans); Assert.IsNotEmpty(ville.Foyers(l.Rang), "ceux qui l'habitent sont partis"); Assert.IsTrue(chantier.postes.Where(h => !h.dedans).Concat(chantier.tas).All(h => math.distance(h.ou.xz, places.Portes[l.Rang].abord) > 1), "la porte est encombrée");
            peuples = new[] { ville }; try { var fautes = Traverses(ville, places, poses, out int positions); Assert.Greater(positions, 1000); Assert.IsEmpty(fautes.Take(12), fautes.Count + " positions fautives"); Personne_ne_saute(); Nul_ne_prend_la_place_d_un_autre(); Chacun_est_chez_soi_aux_deux_bouts_du_jour(); } finally { peuples = null; }
        }

        // La ville que jugent les épreuves de marche, et ceux dont elles suivent les pas : tous, ou les seuls ouvriers d'une ville en chantier et
        // les seuls bras qu'elle prête.
        static PeupleDeLaCite[] peuples; static PeupleDeLaCite Eux => peuples == null ? peuple : peuples[0]; static bool Juge(Personne p) => peuples == null || p.poste == "chantier" || p.poste == "renfort";

        [Test]
        public void La_meme_ville_a_la_meme_journee()
        {
            var encore = new PeupleDeLaCite(new Itineraires(lieux), Metiers(), vitesses); CollectionAssert.AreEqual(peuple.Gens.Select(p => (p.Cle, p.empreinte)), encore.Gens.Select(p => (p.Cle, p.empreinte)));
        }

        // La faim que sert le monde se voit : des gens maigres qui traînent le pas et mendient, des étals vides, des enfants qui ne courent plus.
        [Test]
        public void Une_ville_affamee_se_distingue()
        {
            var m = Metiers(); Assert.AreEqual(0, m.Vivres.FaimJours, "la ville d'essai mange à sa faim"); m.Vivres.FaimJours = 20; m.Vivres.DetteJours = 9; m.Vivres.ReserveJours = -9; var faim = new PeupleDeLaCite(chemins, m, vitesses); Assert.Greater(faim.Faim, 0.8f);
            int De(PeupleDeLaCite v, Func<(Personne p, Instant i), bool> quoi) => Enumerable.Range(8, 9).Sum(h => Dehors(v, PeupleDeLaCite.A(h)).Count(quoi));
            int mendient = De(faim, v => v.i.geste == "mendier"), avant = De(peuple, v => v.i.geste == "mendier"), etals = De(faim, v => v.p.poste == "étal"), dits = De(peuple, v => v.p.poste == "étal"), courent = De(faim, v => v.i.geste == "course"), jouaient = De(peuple, v => v.i.geste == "course");
            Debug.Log("FAIM : mendiants " + avant + " → " + mendient + ", étals " + dits + " → " + etals + ", enfants qui courent " + jouaient + " → " + courent + ", maigreur " + peuple.Gens.Average(p => p.maigreur) + " → " + faim.Gens.Average(p => p.maigreur));
            Assert.Greater(avant, 0); Assert.Greater(mendient, avant * 5); Assert.Less(etals, dits * 0.7f); Assert.Greater(jouaient, 0); Assert.Less(courent, jouaient * 0.4f); Assert.AreEqual(0, peuple.Gens.Where(p => p.poste != "aumône").Max(p => p.maigreur)); Assert.Greater(faim.Gens.Average(p => p.maigreur), 0.5f); Assert.IsTrue(faim.Gens.Any(p => p.journee.Any(e => e.geste == "trainer")));
        }

        // À chaque heure du jour, combien sont dehors, et ce qu'ils font : cinq cents au moins au milieu du jour.
        [Test]
        public void Cinq_cents_passants_au_milieu_du_jour()
        {
            var t = new System.Text.StringBuilder("JOURNÉE : " + peuple.Gens.Count + " personnes, " + chemins.Nombre + " chemins\n");
            foreach (float heure in new[] { 6.2f, 6.6f, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 19.7f })
            {
                var vus = Dehors(peuple, PeupleDeLaCite.A(heure)); t.Append(heure.ToString("0.00")).Append(" h : ").Append(vus.Count).Append(" dehors ; ").Append(string.Join(", ", vus.GroupBy(v => v.i.dit).OrderByDescending(g => g.Count()).Take(20).Select(g => g.Key + " " + g.Count()))).Append('\n');
            }
            Debug.Log(t.ToString()); foreach (int heure in new[] { 10, 11, 12, 14 }) Assert.GreaterOrEqual(Dehors(peuple, PeupleDeLaCite.A(heure)).Count, 500, heure + " h");
        }

        // L'ennemi devant les murs, les portes sont closes : personne ne marche dehors de la journée, et la ville vit entre ses murs.
        [Test]
        public void Une_ville_assiegee_garde_ses_gens_dedans()
        {
            var s = CiteDeMontagneTests.Site(); var e = s.Enceintes[0]; var portes = poses.Where(p => p.lot < 0 && p.nom == null && p.maison.pleins != null && e.Portes.Any(q => math.distance((float2)q.ou, p.ou.xz) < 12)).ToList(); Assert.AreEqual(e.Portes.Count, portes.Count);
            bool Dedans(float2 p) { bool dedans = false; for (int i = 0, j = e.Contour.Length - 1; i < e.Contour.Length; j = i++) { Vector2 a = e.Contour[i], b = e.Contour[j]; if (a.y > p.y != b.y > p.y && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x) dedans = !dedans; } return dedans; }
            PeupleDeLaCite Peupler(IEnumerable<BatiPose> murs) => new PeupleDeLaCite(new Itineraires(new LieuxDeLaCite(s, kit, murs.ToList(), rangement.Details, rangement.Postes, new ChantierVu[0], sol, null, ScenesDeLaCiteTests.Scenes().Sentiers.Traces, ScenesDeLaCiteTests.Occupes())), Metiers(), vitesses);
            var heures = new[] { 7f, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19 }; int Hors(PeupleDeLaCite ville) => heures.Sum(h => Dehors(ville, PeupleDeLaCite.A(h)).Count(v => !Dedans(v.i.ou.xz)));
            var assiegee = Peupler(poses.Concat(portes.Select(p => new BatiPose { maison = Ouvrages.Vantaux(kit, 7, EtatDePorte.Close), ou = p.ou, lacet = p.lacet, etire = 1, lot = -1 })));
            Debug.Log("SIÈGE : hors des murs dans la journée, " + Hors(peuple) + " passages en paix, " + Hors(assiegee) + " portes closes ; dehors à dix heures, " + Dehors(peuple, PeupleDeLaCite.A(10)).Count + " puis " + Dehors(assiegee, PeupleDeLaCite.A(10)).Count);
            Assert.Greater(Hors(peuple), 100, "en paix, personne ne sort des murs : la preuve ne dit rien"); Assert.AreEqual(0, Hors(assiegee), "on sort d'une ville assiégée"); Assert.Greater(Dehors(assiegee, PeupleDeLaCite.A(10)).Count, 300, "la ville assiégée ne vit plus");
        }

        // ---------- Le marché, le lavoir et les cours ----------

        // Le marché, les tréteaux, le lavoir et les cours ont leur monde à l'heure où l'on y est, et plus personne à la nuit.
        [Test]
        public void Chaque_lieu_a_son_monde_a_son_heure()
        {
            var lieuxDuJour = new (string nom, List<Halte> places, float part)[] { ("étals", lieux.Etals, 0.9f), ("étalages", lieux.Etalages, 0.6f), ("planches", lieux.Planches, 1), ("public", lieux.Public, 0.5f), ("lavoir", lieux.Lavoirs, 0.5f), ("cours", lieux.Besognes, 0.4f), ("camps", lieux.Besognes.Where(h => h.nom == "camp").ToList(), 0.5f) }; var dit = new System.Text.StringBuilder("LEUR MONDE :");
            int Tenus(List<Halte> places, List<(Personne p, Instant i)> la) => places.Count(h => la.Any(v => vitesses[v.p.corps][v.i.geste] == 0 && math.distance(v.i.ou, h.ou) < 0.3f));
            var heures = Enumerable.Range(0, 21).Select(k => 7.5f + k * 0.5f).Select(h => (h, la: Dehors(peuple, PeupleDeLaCite.A(h)))).ToList(); var nuit = Dehors(peuple, PeupleDeLaCite.A(19.7f));
            foreach (var (nom, places, part) in lieuxDuJour)
            {
                Assert.Greater(places.Count, 2, nom); var mieux = heures.Select(q => (q.h, n: Tenus(places, q.la))).OrderByDescending(q => q.n).First(); dit.Append(" " + nom + " " + mieux.n + "/" + places.Count + " à " + mieux.h + " h ;");
                Assert.GreaterOrEqual(mieux.n, places.Count * part - 0.01f, nom + " : personne n'y est"); Assert.AreEqual(0, Tenus(places, nuit), nom + " : on y est encore la nuit");
            }
            Debug.Log(dit.ToString()); foreach (var farceur in peuple.Gens.Where(p => p.poste == "planches")) Assert.AreEqual(1, peuple.Gens.Count(p => p.poste == "planches" && p.robe == farceur.robe), "deux farceurs vêtus de même");
        }

        // On bêche chez soi ou chez son voisin ; à une cuve de tan ne vont que des tanneurs, à une enclume que des forgerons.
        [Test]
        public void Qui_travaille_dans_une_cour_vit_a_cote_et_en_a_le_metier()
        {
            var eux = peuple.Gens.Where(p => p.poste == "cour").ToList(); Assert.Greater(eux.Count, 60); int duMetier = 0;
            foreach (var p in eux)
            {
                var la = p.journee.First(e => e.dehors && e.chemin == null); var h = lieux.Besognes.OrderBy(q => math.distancesq(q.ou, la.ou)).First(); var tache = lieux.Tache(h); Assert.Less(math.distance(h.ou, la.ou), 0.1f); Assert.AreEqual(tache.dit, la.dit); float loin = math.distance(lieux.Seuils[p.lot].pied, h.abord);
                Assert.Less(loin, tache.loin ? 200 : 90, tache.dit + " loin de chez soi"); if (tache.metier == null) continue; duMetier++; Assert.AreEqual(tache.metier, p.metier, tache.dit);
            }
            Assert.Greater(duMetier, 5, "aucun atelier ne déborde dans sa cour");
        }

        // Les couleurs franches chez le noble et le marchand, le noir et le gris autour des Prêcheurs, la boue là où la rue n'est pas pavée.
        [Test]
        public void L_habit_dit_le_quartier()
        {
            List<Personne> De(string classe) { var eux = peuple.Gens.Where(p => lieux.Classe(p.lot) == classe).ToList(); Assert.Greater(eux.Count, 20, classe); return eux; }
            float Vif(string classe) => De(classe).Average(p => Mathf.Max(p.robe.r, p.robe.g, p.robe.b) - Mathf.Min(p.robe.r, p.robe.g, p.robe.b)); float Boue(string classe) => De(classe).Average(p => p.boue);
            Assert.Greater(Vif("nobles"), Vif("marchands") + 0.01f); Assert.Greater(Vif("marchands"), Vif("artisans") + 0.005f); Assert.Greater(Vif("marchands"), Vif("petites gens") + 0.005f); foreach (string autre in new[] { "nobles", "marchands", "artisans", "tanneurs", "petites gens", "paysans" }) Assert.Less(Vif("clercs"), Vif(autre) * 0.8f, autre);
            foreach (string sale in new[] { "tanneurs", "petites gens", "paysans" }) Assert.Greater(Boue(sale), Boue("nobles") * 2, sale); Assert.Greater(peuple.Gens.Select(p => p.robe).Distinct().Count(), 24, "la foule est en uniforme");
        }

        // Un marchand, un frère, un gentilhomme, une dame et un homme du guet ont chacun leur corps, là où le site et le monde les logent ; aucun ne peine en robe longue.
        [Test]
        public void Chaque_corps_est_celui_de_son_etat()
        {
            int Rang(string id) => System.Array.IndexOf(PeupleDeLaCite.CORPS, id); var m = Metiers(); List<Personne> De(string id, int au_moins) { int k = Rang(id); Assert.GreaterOrEqual(k, 0, id); var eux = peuple.Gens.Where(p => p.corps == k).ToList(); Assert.GreaterOrEqual(eux.Count, au_moins, id); return eux; }
            var marchands = De("marchand", 100); var freres = De("moine", 15); var nobles = De("noble", 15); var dames = De("dame", 15); var guet = De("soldat", 1); var dit = new System.Text.StringBuilder("LEUR ÉTAT :");
            Assert.IsTrue(marchands.All(p => p.metier == PeupleDeLaCite.MARCHANDS)); Assert.IsTrue(freres.All(p => lieux.Classe(p.lot) == "clercs" && p.ouvrage < 0)); Assert.IsTrue(nobles.Concat(dames).All(p => lieux.Classe(p.lot) == "nobles" && p.ouvrage < 0));
            Assert.IsTrue(nobles.Concat(freres).Concat(marchands).Concat(guet).All(p => p.role == "homme" || p.role == "grand fils" || p.role == "ancien")); Assert.IsTrue(dames.All(p => p.role == "femme" || p.role == "grande fille" || p.role == "ancienne"));
            var maisons = freres.Select(p => (p.lot, p.foyer)).ToHashSet(); Assert.IsTrue(peuple.Gens.Where(p => maisons.Contains((p.lot, p.foyer))).All(p => p.role != "femme" && p.role != "enfant" && p.role != "grande fille" && p.role != "ancienne"), "une femme ou un enfant dans une maison de frères");
            foreach (var p in marchands.Concat(freres).Concat(nobles).Concat(dames)) { Assert.IsFalse(p.chantier != null || p.charrette != null || p.poste == "champ" || p.poste == "route" || p.poste == "cour", p.role + " du lot " + p.lot + " à un ouvrage de force : " + p.poste); foreach (var e in p.journee) Assert.IsFalse(p.corps != Rang("marchand") && (e.charge == "sac" || e.charge == "houe" || e.geste == "seaux" || e.geste == "balayer"), p.role + " porte " + e.charge); }
            foreach (var (eux, noms) in new[] { (freres, "Frère cordelier"), (nobles, "Gentilhomme|Jeune gentilhomme"), (dames, "Dame|Demoiselle"), (guet, "Homme du guet"), (marchands, "Marchand|Père de marchand") }) CollectionAssert.IsSubsetOf(eux.Select(p => MotsDesGens.Nommer(p, m)).Distinct(), noms.Split('|'));
            Assert.IsTrue(peuple.Gens.Any(p => MotsDesGens.Nommer(p, m) == "Servante")); foreach (string id in new[] { "marchand", "moine", "noble", "dame", "soldat" }) { int k = Rang(id), vus = Enumerable.Range(7, 12).Max(h => Dehors(peuple, PeupleDeLaCite.A(h)).Count(v => v.p.corps == k)); dit.Append(" " + id + " " + peuple.Gens.Count(p => p.corps == k) + ", " + vus + " dehors au plus fort ;"); Assert.Greater(vus, id == "marchand" ? 40 : 3, id + " : on ne le voit pas"); } Debug.Log(dit.ToString());
        }

        // À chaque porte de la ville, deux hommes du voisinage veillent du matin au soir, hors du passage, et sont relevés à midi.
        [Test]
        public void Chaque_porte_a_son_guet()
        {
            var portes = poses.Where(p => p.porte != null).ToList(); Assert.AreEqual(CiteDeMontagneTests.Site().Enceintes[0].Portes.Count, portes.Count); Assert.AreEqual(portes.Count * 2, lieux.Guets.Count, "une porte sans ses deux places"); var releves = new HashSet<long>();
            foreach (float heure in new[] { 7.5f, 11f, 13.5f, 17f })
            {
                var la = Dehors(peuple, PeupleDeLaCite.A(heure)).Where(v => v.p.poste == "guet" && vitesses[v.p.corps][v.i.geste] == 0).ToList(); Assert.AreEqual(lieux.Guets.Count, la.Count, "à " + heure + " h"); releves.UnionWith(la.Select(v => v.p.Cle));
                foreach (var b in portes) { var siens = la.Where(v => v.i.dit == "Garde la " + char.ToLowerInvariant(b.porte[0]) + b.porte.Substring(1)).ToList(); Assert.AreEqual(2, siens.Count, b.porte + " à " + heure + " h"); foreach (var v in siens) { Assert.Less(math.distance(v.i.ou.xz, b.ou.xz), 10, b.porte); var passage = Emprise.De(b.ou.xz, b.lacet, new float2(KitDeMontagne.TRAVEE, -3), new float2(Ouvrages.PORTE_LARGE - KitDeMontagne.TRAVEE, Ouvrages.PORTE_PROFONDE + 3)); Assert.Greater(passage.Distance(v.i.ou.xz), 0.3f, b.porte + " : le guet est dans le passage"); } }
            }
            Assert.AreEqual(lieux.Guets.Count * 2, releves.Count, "on veille sans relève"); foreach (var p in peuple.Gens.Where(p => p.poste == "guet")) { Assert.AreEqual(PeupleDeLaCite.PAYSANS, p.metier); Assert.Less(p.ouvrage, 0); StringAssert.Contains("\nTravaille : au guet\nLes habitants gardent leurs portes à tour de rôle.\n", Passant(p, "En chemin", Metiers(), CiteDeMontagneTests.Site(), Cite())); }
        }

        // On va au lavoir et aux barques par leur escalier, un pied sur chaque marche.
        [Test]
        public void On_descend_a_l_eau_par_les_marches()
        {
            var escaliers = ScenesDeLaCiteTests.Scenes().Scenes.Where(q => q.descente.HasValue).Select(q => q.descente.Value).ToList(); Assert.GreaterOrEqual(escaliers.Count, 3); int pas = 0;
            foreach (var e in escaliers)
            {
                float avant = lieux.Altitude(e.haut - e.vers * 0.5f); Assert.AreEqual(sol(e.haut.x - e.vers.x * 1.2f, e.haut.y - e.vers.y * 1.2f), avant, 0.2f, "le palier n'est pas au niveau du chemin");
                for (float z = -0.4f; z < e.Longueur + 0.4f; z += 0.1f) { float2 p = e.haut + e.vers * z; float y = lieux.Altitude(p); Assert.LessOrEqual(y, avant + 0.03f, "on remonte en " + p); Assert.Greater(y, avant - 0.25f, "un trou en " + p); Assert.Greater(y, sol(p.x, p.y) - 0.03f, "les pieds s'enfoncent en " + p); avant = y; }
            }
            foreach (var p in peuple.Gens.Where(p => p.journee.Any(j => j.chemin != null && j.chemin.points.Any(q => escaliers.Any(e => math.distance(q.xz, e.haut) < 2))))) foreach (var (_, i) in Pas(p)) foreach (var e in escaliers) if (e.Porte(i.ou.xz, out float h)) { pas++; Assert.AreEqual(h, i.ou.y, 0.12f, "les pieds ne touchent pas la marche en " + i.ou); }
            Assert.Greater(pas, 60, "personne ne descend à l'eau");
        }

        // ---------- Ce qu'on dit d'eux ----------

        static CiteLue Cite() => VilleFigee.Cite();
        static string Passant(Personne p, string fait, MetiersLus m, SiteLu s, CiteLue c) => LignesLues.Propre("\n" + MotsDesGens.Nommer(p, m) + LignesLues.Lire(MotsDesGens.DUnPassant(p, fait, m, s, c)));
        const string TABLE = "\nOn mange à sa faim : 0,75 kg de grain par tête et par jour. ";

        // Chaque passant de la ville dit son métier, son logis, son atelier et sa table. Les nombres sont ceux que sert le monde.
        [Test]
        public void Un_passant_dit_son_metier_son_logis_son_atelier_et_sa_table()
        {
            var m = Metiers(); var s = CiteDeMontagneTests.Site(); var c = Cite(); var logis = m.Logis.ToDictionary(l => l.Lot); string Dire(Personne p) => Passant(p, "En chemin", m, s, c); var dits = peuple.Gens.ToDictionary(p => p, Dire); Assert.Greater(dits.Count, 1500);
            foreach (var (p, dit) in dits) { var l = logis[p.lot]; string toit = c.Niveaux[l.Niveau - 1], ici = l.Usage == "logis" ? toit : toit + "\n" + toit + ", " + c.Usages[l.Usage].ToLowerInvariant() + "."; StringAssert.Contains("\nÀ cette heure : En chemin\nVit " + MotsDesTravaux.Quartier(s, s.Lots[p.lot]) + " : " + ici + "\nMène à cette maison.\n", dit); StringAssert.Contains(TABLE + "Du pain pour ", dit); }
            string De(Func<Personne, bool> qui) => dits.First(d => qui(d.Key)).Value; AtelierLu A(Personne p) => p.ouvrage < 0 || p.ouvrage >= m.Ateliers.Count ? null : m.Ateliers[p.ouvrage]; string Kg(AtelierLu a) => TexteDuMonde.Masse(Math.Round(a.FaitKg, a.FaitKg < 10 ? 1 : 0));
            var forge = m.Ateliers.Find(a => a.Usage == "forge" && a.Ouvert); string forgeron = De(p => A(p) == forge && p.role == "homme"); StringAssert.StartsWith("\nForgeron\n", forgeron); StringAssert.Contains("\nTravaille : Forge\nForge : " + forge.Bras + " bras au travail hier, " + Kg(forge) + " d'outils.\nMène à cette maison.\n", forgeron); StringAssert.IsMatch(@"hier, \d+,\d kg d'outils", forgeron);
            var moulin = m.Ateliers.Find(a => a.Usage == "moulin"); string meunier = De(p => A(p) == moulin && p.role == "grand fils"); StringAssert.StartsWith("\nFils de meunier\n", meunier); StringAssert.Contains("\n" + moulin.Commun + " : " + moulin.Bras + " bras au travail hier, " + Kg(moulin) + " de farine.\n", meunier);
            StringAssert.Contains("\nFour : pas d'ouvrage hier, faute de farine.\n", De(p => A(p) is AtelierLu a && a.Usage == "four" && !a.Ouvert && a.Commun == null)); int n = m.Ateliers.Count;
            StringAssert.Contains("\nTravaille : à la boutique\nLa boutique était ouverte hier.\n", De(p => p.ouvrage >= n && m.Boutiques[p.ouvrage - n].Ouverte)); StringAssert.Contains("\nTravaille : à la boutique\nLa boutique n'a pas ouvert hier : trop peu de chalands.\n", De(p => p.ouvrage >= n && !m.Boutiques[p.ouvrage - n].Ouverte));
            StringAssert.Contains("\nTravaille : la terre du bourg\n", De(p => p.metier == PeupleDeLaCite.PAYSANS && p.poste == "champ")); StringAssert.IsMatch("^\n(Mendiant|Mendiante)\n", De(p => p.poste == "aumône")); StringAssert.Contains("\nTravaille : au charroi\nSa charrette porte aujourd'hui du bois, puis des planches.\n", De(p => p.charrette != null && p.charrette.portees.Any(x => x.quoi == "bois")));
            foreach (string debut in new[] { "Paysan\n", "Femme de paysan\n", "Femme de tisserand\n", "Fille de ", "Enfant de ", "Père de paysan\n", "Mère de " }) Assert.IsTrue(dits.Values.Any(d => d.StartsWith("\n" + debut, StringComparison.Ordinal)), "personne n'est « " + debut.Trim() + " »");
            // Celui qu'un chantier a embauché le dit, quel que soit son métier. Une maison qui monte se rejoint d'un clic ; le château et les murs n'ont pas de lot où mener.
            var lui = peuple.Gens.First(p => p.metier == PeupleDeLaCite.PAYSANS && p.role == "homme"); try { foreach (var (ouvrage, lot, mot) in new[] { (ClientCite.FORTERESSE, -1, "du château\nPayé en grain à la journée.\n"), (ClientCite.ENCEINTE, -1, "des murs\nPayé en grain à la journée.\n"), (ClientCite.MAISON, 205, "d'une maison\nPayé en grain à la journée.\nMène à ce chantier.\n") }) { lui.chantier = new ChantierVu { ouvrage = ouvrage, lot = lot }; string dit = Dire(lui); StringAssert.Contains("\nTravaille au chantier : " + mot, dit); StringAssert.DoesNotContain("la terre du bourg", dit); Assert.AreEqual(lot >= 0, dit.Contains("Mène à ce chantier.")); } } finally { lui.chantier = null; }
        }

        // Qui que soit le passant, où qu'il aille, sa page et celle de sa maison s'écrivent sans couper un mot : chaque ligne qu'elles peuvent montrer passe par le vrai volet.
        [Test]
        public void Aucun_mot_des_gens_ne_se_coupe_dans_le_volet()
        {
            var v = VilleFigee.Etat(); var objet = new GameObject("Toile de contrôle", typeof(RectTransform), typeof(Canvas)); objet.GetComponent<Canvas>().renderMode = RenderMode.WorldSpace; var toile = (RectTransform)objet.transform; toile.sizeDelta = new Vector2(1920, 1080);
            try
            {
                var pages = new PagesDeLaVille(v, new MainDansLaVille()); var volet = new Volet(toile, new[] { pages.Passant, pages.Maison }); var vus = new HashSet<string>(); var coupes = new SortedSet<string>(); var dehors = new Dictionary<string, (Personne p, string dit)>();
                void Juger(Page page) { volet.Montrer(page); volet.Recrire(); volet.Afficher(); Assert.Greater(DefautsDeLEcran.Textes(volet.Cadre).Count(), 5); coupes.UnionWith(DefautsDeLEcran.Coupes(volet.Cadre)); }
                foreach (var p in peuple.Gens) foreach (string dit in p.journee.Where(e => e.dehors).Select(e => e.dit).Distinct())
                {
                    string nom = MotsDesGens.Nommer(p, v.Metiers); dehors[nom + "|" + dit] = (p, dit); bool neuf = vus.Add(nom); foreach (var l in MotsDesGens.DUnPassant(p, dit, v.Metiers, v.Site, v.Cite)) neuf |= vus.Add(l.Libelle + "|" + string.Join("|", l.Mesures));
                    if (neuf) { v.Suivre(p.Cle); v.Suivi = _ => (p, dit); Juger(pages.Passant); }
                }
                // Ceux que la rue montre un autre jour : chaque métier du monde, à chaque place de son foyer.
                foreach (var metier in v.Metiers.Metiers) foreach (string role in new[] { "homme", "femme", "grand fils", "grande fille", "enfant", "ancien", "ancienne" }) { var q = new Personne { lot = peuple.Gens[0].lot, metier = metier.Metier, role = role, poste = "cour", ouvrage = -1, atelier = -1 }; if (!vus.Add(MotsDesGens.Nommer(q, v.Metiers))) continue; v.Suivre(peuple.Gens[0].Cle); v.Suivi = _ => (q, "En chemin"); Juger(pages.Passant); }
                v.Viser((ClientCite.MAISON, VilleFigee.Forge(v))); volet.Ouvrir(pages.Maison.Nom, PagesDeLaVille.HABITANTS); for (int i = 0; i < dehors.Count; i += 20) { var ceux = dehors.Values.Skip(i).Take(20).ToList(); v.Dehors = _ => ceux; Juger(pages.Maison); }
                Debug.Log("LIGNES : " + vus.Count + " d'un passant, " + dehors.Count + " d'une maison"); Assert.Greater(vus.Count, 60); Assert.Greater(dehors.Count, 100); CollectionAssert.IsEmpty(coupes);
            }
            finally { UnityEngine.Object.DestroyImmediate(objet); }
        }

        // Chaque raison de fermer que donne le monde a ses mots ; celui qui travaille au four banal la connaît, même s'il loge ailleurs.
        [Test]
        public void Un_atelier_ferme_dit_pourquoi()
        {
            var m = Metiers(); int k = m.Ateliers.FindIndex(a => a.Usage == "four" && a.Commun != null); Assert.IsTrue(k >= 0 && m.Ateliers[k].Ouvert); var four = m.Ateliers[k]; four.Ouvert = false; four.FaitKg = 0; four.Arret = "sans_matiere"; var ville = new PeupleDeLaCite(chemins, m, vitesses); var s = CiteDeMontagneTests.Site(); var c = Cite();
            var eux = ville.Gens.Where(p => p.ouvrage == k).ToList(); Assert.IsNotEmpty(eux); Assert.IsTrue(eux.All(p => p.atelier < 0 && p.lot >= 0)); var dits = new HashSet<string>();
            foreach (var (arret, matiere, mots) in new[] { ("sans_matiere", "farine", "faute de farine"), ("sans_matiere", "fagots", "faute de fagots"), ("sans_matiere", null, "faute de matière"), ("halle_pleine", null, "la halle a déjà assez de pain"), ("sans_bras", null, "faute de bras"), ("hors_les_murs", null, "la place est assiégée"), (null, null, "l'atelier est resté fermé") })
            {
                four.Arret = arret; m.Metiers.Find(x => x.Usage == "four").ArretMatiere = matiere; string dit = Passant(eux[0], null, m, s, c); StringAssert.Contains("\n" + four.Commun + " : pas d'ouvrage hier, " + mots + ".\n", dit); StringAssert.Contains("\nÀ cette heure : Au logis\n", dit); dits.Add(dit);
            }
            Assert.AreEqual(7, dits.Count);
        }

        [Test]
        public void La_table_dit_la_ration_le_pain_et_la_faim()
        {
            var m = Metiers(); var pain = m.Biens.Find(b => b.Bien == PeupleDeLaCite.PAIN); string Dire() => LignesLues.Lire(MotsDesGens.DeLaTable(m));
            foreach (var (part, plat, mots) in new[] { (0.315, "du pain ou de la bouillie", "Du pain pour 31\u00A0% des habitants, de la bouillie pour les autres."), (0.997, "du pain ou de la bouillie", "Du pain pour 99\u00A0% des habitants, de la bouillie pour les autres."), (1.0, "du pain", "Tous ont du pain."), (0.0, "de la bouillie", "Point de pain au four : on mange de la bouillie."), (-1.0, "de la bouillie", "Point de pain au four : on mange de la bouillie.") }) { pain.Couverture = part; Assert.AreEqual("\nSa table : " + plat + TABLE + mots + "\n", Dire()); }
            foreach (var (faim, dette, mots) in new[] { (20, 9.0, "Tout le bourg a faim depuis 20 jours : il manque à chacun 9 jours de grain."), (1, 0.2, "Tout le bourg a faim depuis 1 jour : il manque à chacun 1 jour de grain."), (0, 2.6, "Tout le bourg a faim : il manque à chacun 3 jours de grain."), (3, 0.0, "Tout le bourg a faim depuis 3 jours.") }) { m.Vivres.FaimJours = faim; m.Vivres.DetteJours = dette; Assert.AreEqual("\nSa table : la faim\n" + mots + "\n", Dire()); Assert.IsNotNull(MotsDesGens.DeLaTable(m)[0].Faute); }
            m.Vivres.Habite = false; Assert.IsEmpty(MotsDesGens.DeLaTable(m));
        }

        // Une maison dit tous ses foyers, chacun avec son métier et son atelier, puis ses malades et sa table.
        [Test]
        public void Une_maison_dit_ses_foyers_ses_malades_et_sa_table()
        {
            var m = Metiers(); var c = Cite(); string Dire(LogisLu l) => LignesLues.Lire(MotsDesGens.DUneMaison(l.Lot, peuple.Foyers(l.Lot), m, c)); Assert.Greater(m.Logis.Count, 400); int plusieurs = 0, malades = 0;
            foreach (var l in m.Logis)
            {
                var foyers = peuple.Foyers(l.Lot); Assert.AreEqual(l.Foyers, foyers.Sum(f => f.foyers)); Assert.AreEqual((l.Foyers + (l.Foyers > 1 ? " foyers" : " foyer"), l.Foyers * 5 + " habitants"), MotsDesGens.Compter((int)l.Foyers, m)); string dit = Dire(l); StringAssert.Contains(TABLE, dit);
                foreach (var f in foyers) StringAssert.Contains("\n" + m.Metiers.Find(x => x.Metier == f.metier)?.Nom + (f.metier == PeupleDeLaCite.PAYSANS ? "Paysans" : "") + " : " + f.foyers + " foyer", dit); if (foyers.Count > 1) plusieurs++;
                if (l.Malades > 0) { malades++; StringAssert.Contains("\nAu lit, de fièvre : " + l.Malades + (l.Malades > 1 ? " personnes" : " personne") + "\n", dit); } else StringAssert.DoesNotContain("fièvre", dit);
            }
            Assert.Greater(plusieurs, 40); Assert.Greater(malades, 0); var forge = m.Ateliers.Find(a => a.Usage == "forge" && a.Ouvert); StringAssert.Contains("\nForgerons : " + forge.Foyers + " foyers\nForge : " + forge.Bras + " bras au travail hier, ", Dire(m.Logis.Find(l => l.Lot == forge.Lot)));
            var banal = m.Ateliers.FindIndex(a => a.Usage == "four" && a.Commun != null); StringAssert.Contains(" foyers\n" + m.Ateliers[banal].Commun + " : ", Dire(m.Logis.Find(l => peuple.Foyers(l.Lot).Any(f => f.ouvrage == banal && f.foyers > 1)))); Assert.IsEmpty(MotsDesGens.DUneMaison(0, new List<(string, int, int)>(), m, c), "personne n'y loge encore");
        }

        // ---------- Leurs corps ----------

        // Ce qu'Unity a importé est ce que Blender a cuit, d'un seul tirage : les images, les gestes, les prises et les tailles de `corps.json`.
        [Test]
        public void Les_corps_sont_ceux_que_blender_a_cuits()
        {
            var fiches = LecteurJson.LireObjet(File.ReadAllText("../local3d/gens/corps.json")); var mannequins = ((List<object>)fiches["mannequins"]).Concat((List<object>)fiches["modeles"]).Cast<Dictionary<string, object>>().ToDictionary(o => (string)o["id"]); var prises = ((List<object>)fiches["prises"]).Cast<Dictionary<string, object>>().Select(o => (string)o["nom"]).ToHashSet(); CollectionAssert.AreEquivalent(PeupleDeLaCite.CORPS, mannequins.Keys); Assert.Greater(prises.Count, 15);
            var faits = peuple.Gens.SelectMany(p => p.journee.Where(e => e.dehors).Select(e => (p.corps, e.geste, e.charge))).Distinct().ToList();
            for (int k = 0; k < PeupleDeLaCite.CORPS.Length; k++)
            {
                string id = PeupleDeLaCite.CORPS[k]; byte[] brut = File.ReadAllBytes(RACINE + "Corps/" + id + ".corps"); Assert.AreEqual("CORPS001", System.Text.Encoding.ASCII.GetString(brut, 0, 8), id + " : pas un corps"); var tete = LecteurJson.LireObjet(System.Text.Encoding.UTF8.GetString(brut, 12, BitConverter.ToInt32(brut, 8)));
                var images = (Dictionary<string, object>)tete["images"]; CollectionAssert.AreEquivalent(new[] { "c", "n", "s", "r" }, images.Keys); using (var sha = System.Security.Cryptography.SHA256.Create()) foreach (var (canal, empreinte) in images) Assert.AreEqual(empreinte, string.Concat(sha.ComputeHash(File.ReadAllBytes(RACINE + "Corps~/" + id + "_" + canal + (canal == "r" ? ".png" : ".jpg"))).Take(10).Select(b => b.ToString("x2"))), id + " : l'image " + canal + " n'est pas de ce tirage");
                var c = AssetDatabase.LoadAssetAtPath<CorpsDeMontagne>(RACINE + "Corps/" + id + ".corps"); Assert.AreEqual((double)mannequins[id]["taille_m"], c.taille, 0.001); Assert.AreEqual(c.taille, (float)(double)tete["taille_m"], 0.001f); var gestes = ((List<object>)tete["gestes"]).Cast<Dictionary<string, object>>().ToList();
                CollectionAssert.AreEqual(gestes.Select(g => (string)g["nom"]), c.liste.Select(g => g.nom)); foreach (var (g, i) in gestes.Zip(c.liste, (g, i) => (g, i))) { Assert.AreEqual((float)(double)g["vitesse_m_s"], i.vitesse, 1e-4f, id + " " + i.nom); var main = ((List<object>)g["main_m"]).Select(x => (float)Convert.ToDouble(x)).ToArray(); Assert.Less(Vector3.Distance(new Vector3(main[0], main[1], main[2]), i.main), 1e-4f, id + " " + i.nom); }
                // Qui mène une bête a la main haute, devant lui et à sa droite ; qui marche a le bras pendant.
                Vector3 mene = c.Trouver(PeupleDeLaCite.MENER).main / c.taille, marche = c.Trouver("marche").main / c.taille; Assert.AreEqual(0.69f, mene.y, 0.03f, id); Assert.Greater(mene.z, 0.24f, id); Assert.Greater(mene.x, 0.12f, id); Assert.Less(marche.y, 0.55f, id); Assert.Less(marche.z, 0.15f, id);
                var tenus = ((List<object>)tete["prises"]).Cast<Dictionary<string, object>>().Select(o => (string)o["nom"]).ToHashSet(); foreach (var (_, geste, charge) in faits.Where(f => f.corps == k)) { Assert.IsTrue(c.liste.Any(g => g.nom == geste), id + " ne sait pas « " + geste + " »"); if (charge != null) Assert.IsTrue(tenus.Contains(charge) && prises.Contains(charge), id + " ne sait pas tenir « " + charge + " »"); }
            }
            Assert.Greater(faits.Count, 45);
        }
    }
}
