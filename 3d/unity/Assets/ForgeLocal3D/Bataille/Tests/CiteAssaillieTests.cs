using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using Forge.Montagne;
using Forge.Montagne.Tests;
using Forge.Pont;
using Forge.Pont.Tests;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;

namespace Forge.Bataille.Tests
{
    // Ce qu'une armée trouve devant une ville : une campagne où rien ne l'enferme, et, quand le jeu ne dessine pas cette ville, un site composé de ce que le monde en sert.
    public sealed class CiteAssaillieTests
    {
        static ReglagesDeBataille reglages; static KitCharge kit; static readonly List<Texture2D> images = new List<Texture2D>(); static SiteCompose composee;
        static BatailleLue Lue => ClientBatailleTests.VilleTracee; static PlaceAssaillie Place => Lue.Champ.Place; static SiteLu Site => composee.Site;

        [OneTimeSetUp] public void Ouvrir() { reglages = AssetDatabase.LoadAssetAtPath<ReglagesDeBataille>(FabriqueDeBataille.RACINE + "Reglages/Bataille.asset"); Assert.IsNotNull(reglages); kit = new KitCharge(reglages.montagne.kit); composee = Composer(Lue); }
        [OneTimeTearDown] public void Fermer() { foreach (var i in images) UnityEngine.Object.DestroyImmediate(i); images.Clear(); kit.Dispose(); composee = null; }
        static SiteCompose Composer(BatailleLue b) { var alentours = Alentours.Image(b.Champ.Relief, (int)b.CellId, 0, reglages.montagne.lointain); images.Add(alentours); return new SiteCompose(b, alentours); }
        static float2 P(Vector2 v) => new float2(v.x, v.y);
        static float2 P(Vector3 v) => new float2(v.x, v.y);
        static float2[] Contour(PlaceAssaillie p) => p.Contour.Select(P).ToArray();
        static Emprise Pied(LotDuSite l, float fond) => new Emprise { origine = P(l.A), sens = P(l.Vers), bornes = new float4(0, 0, l.Largeur, fond) };
        static Emprise Pied(in MaisonTracee m) => new Emprise { origine = P(m.Milieu), sens = math.normalize(P(m.Sens)), bornes = new float4(-m.Facade, -m.Profondeur, m.Facade, m.Profondeur) / 2 };
        // La maison du monde que ce lot porte.
        static int Portee(LotDuSite l) { var milieu = (l.A + l.B + l.VersLeFond * l.Profondeur) / 2; int m = Enumerable.Range(0, Place.Maisons.Length).OrderBy(k => Vector2.Distance(Place.Maisons[k].Milieu, milieu)).First(); Assert.Less(Vector2.Distance(Place.Maisons[m].Milieu, milieu), 2, "le lot " + l.Rang); return m; }
        // Un point tous les `pas` mètres, le long de cette ligne.
        static IEnumerable<float2> Le_long(IReadOnlyList<float2> ligne, float pas) { for (int i = 0; i + 1 < ligne.Count; i++) { int n = math.max(1, (int)math.ceil(math.distance(ligne[i], ligne[i + 1]) / pas)); for (int k = 0; k <= n; k++) yield return math.lerp(ligne[i], ligne[i + 1], k / (float)n); } }

        // ---------- Devant les murs ----------

        // De partout, à soixante mètres des murs d'une ville assiégée, un soldat gagne la campagne ; en paix, les prés clos l'arrêteraient.
        [Test] public void Aucun_enclos_ne_retient_une_troupe_devant_les_murs()
        {
            const float MAILLE = 0.5f, MARGE = 60, PASSE = 0.35f; const int GRAND = 16; // un homme s'y retourne, et n'en sort pas
            var murs = CiteDeMontagneTests.Site().Enceintes[0].Contour.Select(P).ToArray(); var details = CiteDeMontagneTests.Ranger(kit).Details; float2 bas = murs.Aggregate(math.min) - MARGE, haut = murs.Aggregate(math.max) + MARGE; var n = (int2)math.ceil((haut - bas) / MAILLE); float2 Au(int c) => bas + (new float2(c % n.x, c / n.x) + 0.5f) * MAILLE;
            // Les poches du dehors d'où rien ne mène au bord du champ, une fois ces objets posés : combien de cases, et entre quoi.
            List<(int cases, string ou)> Poches(IEnumerable<Detail> poses)
            {
                var pris = new bool[n.x * n.y]; foreach (var d in poses)
                {
                    if (d.mural || !(CiteAssaillie.Arret(kit, d.piece, d.ou, d.cap, d.taille) is Emprise e)) continue; e.Bords(out float2 b, out float2 h); int2 de = math.max(0, (int2)math.floor((b - PASSE - bas) / MAILLE)), a = math.min(n - 1, (int2)math.ceil((h + PASSE - bas) / MAILLE));
                    for (int y = de.y; y <= a.y; y++) for (int x = de.x; x <= a.x; x++) if (e.Distance(Au(y * n.x + x)) < PASSE) pris[y * n.x + x] = true;
                }
                var pile = new Stack<int>(); int Vider() { int vus = 0; while (pile.Count > 0) { int c = pile.Pop(), x = c % n.x, y = c / n.x; vus++; Voir(x - 1, y); Voir(x + 1, y); Voir(x, y - 1); Voir(x, y + 1); } return vus; } void Voir(int x, int y) { if (x < 0 || y < 0 || x >= n.x || y >= n.y || pris[y * n.x + x]) return; pris[y * n.x + x] = true; pile.Push(y * n.x + x); }
                for (int x = 0; x < n.x; x++) { Voir(x, 0); Voir(x, n.y - 1); } for (int y = 0; y < n.y; y++) { Voir(0, y); Voir(n.x - 1, y); } Vider(); var poches = new List<(int, string)>();
                for (int c = 0; c < pris.Length; c++) if (!pris[c] && !SolLibre.Dedans(murs, Au(c))) { float2 ici = Au(c); Voir(c % n.x, c / n.x); int vus = Vider(); poches.Add((vus, vus + " cases en " + ici + " entre " + string.Join(", ", poses.Where(d => math.distance(d.ou.xz, ici) < 3).Select(d => d.piece).Distinct()))); } return poches;
            }
            Assert.Greater(Poches(details).Count(p => p.cases >= GRAND), 5, "en paix, aucun pré n'est clos : la preuve ne prouve rien"); var siege = Poches(details.Where(d => CiteDeMontagne.Reste(d.piece, d.ou.xz, murs))).Where(p => p.cases >= GRAND).ToArray(); Assert.IsEmpty(siege, string.Join(" ; ", siege.Select(p => p.ou)));
        }

        // La ville suit le calendrier, le champ suit le sol que le monde y a mis : quand la neige est sur les toits, la boue et le gel en laissent des plaques dans les prés. Aux beaux jours, aucun des deux n'en fait tomber.
        [Test] public void Le_champ_a_l_hiver_de_la_ville()
        {
            foreach (float jour in new[] { 1f, 20, 45, 362 })
            {
                Saison ville = Saison.DuJour(jour), neige = TerrainDeBataille.SaisonDuChamp(jour, "neige"), boue = TerrainDeBataille.SaisonDuChamp(jour, "boue"), sec = TerrainDeBataille.SaisonDuChamp(jour, "sec"); Assert.Greater(ville.couverture, 0.7f, "échantillon faussé : la ville n'est pas sous la neige le jour " + jour); Assert.Greater(neige.couverture, 0.7f, "jour " + jour);
                Assert.That(boue.couverture, Is.InRange(0.2f, 0.45f), "jour " + jour); Assert.That(sec.couverture, Is.InRange(0.1f, boue.couverture - 0.05f), "jour " + jour); Assert.Greater(boue.humidite, 0.8f); Assert.Less(sec.humidite, 0.3f); foreach (var s in new[] { boue, sec }) Assert.Less(s.branches, 0.01f, "les arbres d'un champ sans neige en portent, jour " + jour);
            }
            foreach (float jour in new[] { 135f, 172, 232 }) foreach (string sol in new[] { "boue", "sec" }) Assert.AreEqual(0, TerrainDeBataille.SaisonDuChamp(jour, sol).couverture, sol + ", jour " + jour);
        }

        // Ce que l'écran mesure de lui-même vaut ce que le moteur en compte : une brèche plus étroite n'aurait pas la place des hommes qu'il y fait passer.
        [TestCase("breche_m", Remparts.BRECHE)] [TestCase("metres_par_echelle", AssautEnScene.ENTRE_ECHELLES)] public void Une_mesure_du_mur_est_celle_du_moteur(string cle, float ecran)
        {
            var lue = Regex.Match(File.ReadAllText(Path.Combine(Path.GetFullPath("../.."), "jeu/data/bataille.toml")), "^" + cle + " = ([0-9.]+)", RegexOptions.Multiline); Assert.IsTrue(lue.Success, cle + " n'est plus dans data/bataille.toml"); Assert.AreEqual(float.Parse(lue.Groups[1].Value, CultureInfo.InvariantCulture), ecran);
        }

        // ---------- Une ville que le jeu ne dessine pas ----------

        // Ce sur quoi l'on se bat est au monde : chaque mur, chaque porte, chaque rue et chaque maison est où il le dit, et le sol monte comme il le sert.
        [Test] public void La_ville_composee_est_celle_que_le_monde_sert()
        {
            var murs = Site.Enceintes.Single(); Assert.IsTrue(murs.Fermee); Assert.AreEqual(Place.Pans.Length, murs.Contour.Length - 1); for (int k = 0; k < Place.Pans.Length; k++) { Assert.AreEqual(k, Place.Pans[k].Rang); Assert.Less(Vector2.Distance(murs.Contour[k], Place.Pans[k].A), 0.01f, "le mur " + k); Assert.Less(Vector2.Distance(murs.Contour[k + 1], Place.Pans[k].B), 0.01f, "le mur " + k); }
            CollectionAssert.AreEqual(Place.Portes.Select(q => (q.Nom, q.Point)), murs.Portes); var rues = Place.Voies.Where(v => v.Genre == GenreDeVoie.Rue).ToArray(); Assert.Greater(rues.Length, 10); foreach (var v in rues) Assert.IsTrue(Site.Rues.Any(r => r.LargeurM == v.Largeur && r.Axe.Select(q => (Vector2)q).SequenceEqual(v.Points)), "la rue " + v.Rang);
            // Une église prend la place de quelques maisons ; toutes les autres y sont, chacune à la sienne.
            var prises = new HashSet<int>(); foreach (var l in Site.Lots) { int m = Portee(l); Assert.IsTrue(prises.Add(m), "deux lots pour une maison"); Assert.AreEqual(Place.Maisons[m].Etages, l.Etages); }
            Assert.Greater(prises.Count, Place.Maisons.Length * 0.85f); Assert.AreEqual(prises.Count, composee.Plan.Base.Maisons.Count);
            var c = Lue.Champ; var eau = Site.Eau.Select(P).ToArray(); var ecarts = new List<float>(); for (int j = 0; j < c.Lignes; j++) for (int i = 0; i < c.Colonnes; i++) { float2 p = new float2(i * c.PasM - c.Largeur / 2, j * c.PasM - c.Profondeur / 2); if (Le_long(eau, 5).Min(q => math.distance(p, q)) < 175) continue; int2 g = (int2)math.round((p - P(Site.Coin)) / Site.Pas); ecarts.Add(Site.Hauteurs[g.y * Site.Cote + g.x] - c.Altitudes[j * c.Colonnes + i]); }
            Assert.Greater(ecarts.Count, 300); Assert.Less(ecarts.Max() - ecarts.Min(), 0.05f, "le relief n'est pas celui du champ");
        }

        // Ce que l'écran ajoute ne barre rien : ni une cour, ni une église ne mord sur une voie, une maison pas plus que le monde ne l'y pose, et aucune n'entre dans une autre.
        [Test] public void Ce_qu_on_ajoute_ne_barre_rien()
        {
            const float MITOYEN = 0.3f; // l'épaisseur d'un mur
            Assert.IsTrue(Site.Lots.Any(l => l.Fond > l.Profondeur + 3), "aucune cour"); var mur = Contour(Place); foreach (var l in Site.Lots) { var pied = Pied(l, l.Fond); var maison = Pied(Place.Maisons[Portee(l)]); foreach (var v in Place.Voies) foreach (float2 p in Le_long(v.Points.Select(P).ToArray(), 1)) Assert.Greater(pied.Distance(p), math.min(v.Largeur / 2 - 0.35f, maison.Distance(p) - 0.1f), "le lot " + l.Rang + " mord sur la voie " + v.Rang + " en " + p); foreach (float2 coin in new[] { pied.Ou(0, 0), pied.Ou(l.Largeur, 0), pied.Ou(0, l.Fond), pied.Ou(l.Largeur, l.Fond) }) Assert.IsTrue(SolLibre.Dedans(mur, coin), "le lot " + l.Rang + " sort des murs"); }
            for (int i = 0; i < Site.Lots.Count; i++) for (int j = 0; j < Site.Lots.Count; j++) if (i != j) { var l = Pied(Site.Lots[j], Site.Lots[j].Profondeur); l.bornes += new float4(MITOYEN, MITOYEN, -MITOYEN, -MITOYEN); Assert.IsFalse(Emprise.Touchent(Pied(Site.Lots[i], Site.Lots[i].Profondeur), l), "la maison " + i + " entre dans la maison " + j + ", en " + Site.Lots[j].A); }
            var eglises = Site.Communs.Where(o => o.Sorte == "eglise").ToArray(); Assert.IsNotEmpty(eglises); foreach (var e in eglises) { var nef = Emprise.De(P(e.Milieu), e.Cap, new float2(-4, -e.Travees * 1.5f), new float2(4, e.Travees * 1.5f)); foreach (var l in Site.Lots) Assert.IsFalse(Emprise.Touchent(nef, Pied(l, l.Fond)), e.Nom + " dans le lot " + l.Rang); foreach (var v in Place.Voies) foreach (float2 p in Le_long(v.Points.Select(P).ToArray(), 1)) Assert.Greater(nef.Distance(p), v.Largeur / 2, e.Nom + " sur la voie " + v.Rang); }
        }

        // De chaque porte part un chemin : il sort sans repasser le mur, gagne le bord du site, et un pont l'attend là où il passe l'eau.
        [Test] public void De_chaque_porte_un_chemin_gagne_la_campagne()
        {
            var mur = Contour(Place); int passent = 0; foreach (var porte in Place.Portes)
            {
                var chemin = Site.Rues.Where(r => r.Sorte == "chemin" && Vector2.Distance((Vector2)r.Axe[0], porte.Point) < 0.1f).Select(r => r.Axe.Select(P).ToArray()).Single(); foreach (float2 p in Le_long(chemin, 2)) if (math.distance(p, P(porte.Point)) > 3) Assert.IsFalse(SolLibre.Dedans(mur, p), "le chemin de « " + porte.Nom + " » rentre dans la ville"); Assert.Greater(math.cmax(math.abs(chemin[^1])), Lue.Champ.Largeur / 2 + 100, "il s'arrête en route");
                var eau = Le_long(Site.Eau.Select(P).ToArray(), 1).ToArray(); var gue = Le_long(chemin, 1).Where(p => math.cmax(math.abs(p)) < -Site.Coin.x && eau.Min(q => math.distance(p, q)) < 1.5f).ToArray(); if (gue.Length == 0) continue; passent++; Assert.IsTrue(Site.Ponts.Any(t => math.distance(P(t.Milieu), gue[0]) < 6), "« " + porte.Nom + " » : aucun pont en " + gue[0]);
            }
            Assert.Greater(passent, 0, "aucun chemin ne passe l'eau : la preuve ne prouve rien");
        }

        // La même place a toujours le même site ; une autre a le sien. Le nom, que le monde ne sait pas, reste vide.
        [Test] public void La_meme_place_a_toujours_le_meme_site()
        {
            string Dire(SiteLu s) { var t = new StringBuilder(); foreach (float h in s.Hauteurs) t.Append(h).Append(' '); foreach (var l in s.Lots) t.Append(l.A).Append(l.B).Append(l.Profondeur).Append(l.Fond).Append(l.Usage).Append(l.Classe).Append(l.Niveau).Append(l.Pignon); foreach (var r in s.Rues) t.Append(r.Sorte).Append(string.Join(" ", r.Axe)); foreach (var o in s.Communs) t.Append(o.Nom).Append(o.Milieu).Append(o.Cap); foreach (var c in s.Champs) t.Append(c.Culture).Append(string.Join(" ", c.Contour)); foreach (string c in s.Couvert) t.Append(c); return t.ToString(); }
            string dit = Dire(Site); Assert.AreEqual(dit, Dire(Composer(Lue).Site)); Assert.AreNotEqual(dit, Dire(Composer(ClientBatailleTests.Assaut).Site)); Assert.AreEqual("", Site.Nom); Assert.AreEqual(Lue.Camps.Single(c => !c.Assaillant).Maison, composee.Cite.Maitre);
        }
    }
}
