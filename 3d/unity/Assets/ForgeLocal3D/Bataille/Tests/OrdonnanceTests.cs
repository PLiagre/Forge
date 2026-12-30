using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using NUnit.Framework;
using Unity.Mathematics;

namespace Forge.Bataille.Tests
{
    // Les places d'une troupe, et ce qu'un geste de la souris demande : personne ne perd sa place, une ligne tirée range chaque arme où elle sert, et deux troupes ne se marchent pas dessus.
    public sealed class OrdonnanceTests
    {
        // ---------- Les rangs ----------

        [TestCase(1, 1)] [TestCase(120, 18)] [TestCase(7, 10)] [TestCase(83, 28)] public void Chacun_a_sa_place_autour_du_milieu(int hommes, int files)
        {
            var places = Enumerable.Range(0, hommes).Select(p => Rangs.Place(p, hommes, files, 0.9f, 1.2f)).ToList(); Assert.AreEqual(hommes, places.Distinct().Count(), "deux hommes au même endroit"); Assert.AreEqual(Rangs.Nombre(hommes, files), places.Select(p => p.y).Distinct().Count());
            foreach (var rang in places.GroupBy(p => p.y)) Assert.AreEqual(0, rang.Average(p => p.x), 1e-4f, "un rang centré"); Assert.AreEqual(0, places.Max(p => p.y) + places.Min(p => p.y), 1e-4f); Assert.GreaterOrEqual(places[0].y, places[^1].y, "la première place est devant");
        }

        [Test] public void Un_homme_qui_tombe_se_remplace_sans_trou_et_sans_double()
        {
            var alea = new Unity.Mathematics.Random(7); var ordre = Enumerable.Range(100, 83).ToArray(); int hommes = 83; const int FILES = 12; var tombes = new HashSet<int>();
            while (hommes > 1) { int vide = alea.NextInt(hommes); tombes.Add(ordre[vide]); int reste = Rangs.Fermer(ordre, 0, hommes, FILES, vide); Assert.AreEqual(hommes - 1, reste); hommes = reste; var debout = ordre.Take(hommes).ToList(); Assert.AreEqual(hommes, debout.Distinct().Count()); Assert.IsFalse(debout.Any(tombes.Contains), "un mort garde une place"); }
            Assert.AreEqual(82, tombes.Count);
        }

        [Test] public void Une_troupe_se_range_les_plus_avances_devant_et_de_gauche_a_droite()
        {
            var alea = new Unity.Mathematics.Random(3); var ou = Enumerable.Range(0, 60).Select(_ => alea.NextFloat2(-30, 30)).ToArray(); var ordre = Enumerable.Range(0, 60).ToArray(); float2 face = math.normalize(new float2(1, 2)), droite = Rangs.Droite(face); Rangs.Ranger(ordre, 0, 60, 10, h => ou[h], 0, face);
            CollectionAssert.AreEquivalent(Enumerable.Range(0, 60), ordre); for (int r = 0; r < 6; r++) { var rang = ordre.Skip(r * 10).Take(10).ToList(); if (r < 5) Assert.GreaterOrEqual(rang.Min(h => math.dot(ou[h], face)), ordre.Skip((r + 1) * 10).Take(10).Max(h => math.dot(ou[h], face))); for (int k = 1; k < 10; k++) Assert.LessOrEqual(math.dot(ou[rang[k - 1]], droite), math.dot(ou[rang[k]], droite)); }
        }

        // ---------- Un groupe ----------

        static TroupeEnMain T(int i, ArmeDeTroupe arme, float x, float y, int hommes = 0)
        {
            int n = hommes > 0 ? hommes : arme == ArmeDeTroupe.Pietons ? 120 : arme == ArmeDeTroupe.Tireurs ? 80 : 50, rangs = arme == ArmeDeTroupe.Pietons ? 7 : arme == ArmeDeTroupe.Tireurs ? 3 : 2; float large = arme == ArmeDeTroupe.Pietons ? 0.9f : arme == ArmeDeTroupe.Tireurs ? 1.2f : 1.6f, ecart = arme == ArmeDeTroupe.Pietons ? 1 : arme == ArmeDeTroupe.Tireurs ? 1.5f : 3;
            return new TroupeEnMain { troupe = i, arme = arme, hommes = n, centre = new float2(x, y), face = new float2(0, 1), front = Rangs.Nombre(n, rangs) * large, profondeur = rangs * ecart, espacement = large, ecart = ecart };
        }
        static List<TroupeEnMain> Armee() => new List<TroupeEnMain> { T(0, ArmeDeTroupe.Pietons, -40, 0), T(1, ArmeDeTroupe.Pietons, 0, 0), T(2, ArmeDeTroupe.Pietons, 40, 0), T(3, ArmeDeTroupe.Tireurs, -20, 30), T(4, ArmeDeTroupe.Tireurs, 20, 30), T(5, ArmeDeTroupe.Cavaliers, -90, 0), T(6, ArmeDeTroupe.Cavaliers, 90, 0) };

        [Test] public void Un_groupe_qu_on_envoie_garde_sa_forme_et_regarde_ou_il_va()
        {
            var groupe = Armee(); float2 but = new float2(300, 5); var places = Ordonnance.Deplacer(groupe, but); Assert.AreEqual(groupe.Count, places.Count); Assert.IsTrue(places.All(p => math.distance(p.face, places[0].face) < 1e-4f && !p.large)); Assert.Greater(places[0].face.x, 0.99f, "vers l'est, où il marche");
            for (int i = 0; i < groupe.Count; i++) for (int j = 0; j < i; j++) Assert.AreEqual(math.distance(groupe[i].centre, groupe[j].centre), math.distance(places[i].centre, places[j].centre), 0.01f); float2 milieu = 0; foreach (var p in places) milieu += p.centre / places.Count; Assert.Less(math.distance(milieu, but), 0.01f);
            // Tout près, il ne se retourne pas ; sans troupe, rien ne part.
            Assert.IsTrue(Ordonnance.Deplacer(groupe, new float2(0, 1)).All(p => p.face.y > 0.99f)); Assert.IsEmpty(Ordonnance.Deplacer(new TroupeEnMain[0], but)); Assert.IsEmpty(Ordonnance.Aligner(new TroupeEnMain[0], 0, but));
        }

        // ---------- Un trait ----------

        static float2[] Coins(Rendezvous r) { float2 d = Rangs.Droite(r.face) * r.front / 2, f = r.face * r.profondeur / 2; return new[] { r.centre - d - f, r.centre + d - f, r.centre + d + f, r.centre - d + f }; }
        static bool Separes(Rendezvous a, Rendezvous b)
        {
            foreach (var axe in new[] { a.face, Rangs.Droite(a.face), b.face, Rangs.Droite(b.face) }) { var x = Coins(a).Select(p => math.dot(p, axe)).ToList(); var y = Coins(b).Select(p => math.dot(p, axe)).ToList(); if (x.Max() <= y.Min() + 1e-3f || y.Max() <= x.Min() + 1e-3f) return true; } return false;
        }

        [TestCase(160)] [TestCase(260)] [TestCase(420)] [TestCase(60)] public void Un_trait_range_chaque_arme_a_sa_place_et_personne_l_un_sur_l_autre(float longueur)
        {
            var groupe = Armee(); float2 a = new float2(-longueur / 2, 50), b = new float2(longueur / 2, 50); var places = Ordonnance.Aligner(groupe, a, b).OrderBy(p => p.troupe).ToList(); CollectionAssert.AreEqual(Enumerable.Range(0, 7), places.Select(p => p.troupe));
            Assert.IsTrue(places.All(p => p.face.y > 0.99f), "tiré de gauche à droite, on regarde devant"); for (int i = 0; i < 7; i++) for (int j = 0; j < i; j++) Assert.IsTrue(Separes(places[i], places[j]), "les troupes " + j + " et " + i + " se recouvrent sur un trait de " + longueur + " m");
            Assert.AreEqual(50, places.Take(3).Max(p => p.centre.y), 0.01f, "des piétons sur le trait"); Assert.IsTrue(places.Skip(3).Take(2).All(p => p.centre.y > 50), "les tireurs devant eux"); float gauche = places.Take(5).Min(p => p.centre.x - p.front / 2), droite = places.Take(5).Max(p => p.centre.x + p.front / 2); Assert.Less(places[5].centre.x + places[5].front / 2, gauche); Assert.Greater(places[6].centre.x - places[6].front / 2, droite);
            foreach (var p in places.Take(5)) { int hommes = groupe[p.troupe].hommes, files = (int)math.round(p.front / groupe[p.troupe].espacement), rangs = Rangs.Nombre(hommes, files); Assert.IsTrue(p.large); Assert.That(rangs, Is.InRange(2, 12), "une troupe ne s'étire ni ne s'entasse sans mesure"); }
        }

        [Test] public void Tire_dans_l_autre_sens_le_trait_fait_face_a_l_autre_cote()
        {
            var devant = Ordonnance.Aligner(Armee(), new float2(-100, 0), new float2(100, 0)); var derriere = Ordonnance.Aligner(Armee(), new float2(100, 0), new float2(-100, 0)); Assert.IsTrue(devant.All(p => p.face.y > 0.99f)); Assert.IsTrue(derriere.All(p => p.face.y < -0.99f));
            // Un trait à peine ébauché envoie, il ne range pas.
            Assert.IsTrue(Ordonnance.Aligner(Armee(), 0, new float2(2, 0)).All(p => !p.large)); var seuls = Ordonnance.Aligner(new[] { T(0, ArmeDeTroupe.Cavaliers, 0, 0), T(1, ArmeDeTroupe.Cavaliers, 9, 0) }, new float2(-80, 0), new float2(80, 0)); Assert.IsTrue(seuls.All(p => p.large && math.abs(p.centre.y) < 0.01f), "des cavaliers seuls tiennent le trait");
        }

        // ---------- Ce qui part au monde ----------

        [Test] public void Un_ordre_reste_dans_le_champ_et_ne_dit_un_front_que_s_il_est_choisi()
        {
            var demi = new float2(998, 598); var loin = Ordonnance.Aller(Ordonnance.Deplacer(Armee(), new float2(4000, 4000)), demi); Assert.AreEqual(7, loin.Count); foreach (var o in loin) { Assert.AreEqual(OrdreDeTroupe.AVANCER, o.Ordre); Assert.LessOrEqual(math.abs(o.Vers.Value.x), 998); Assert.LessOrEqual(math.abs(o.Vers.Value.y), 598); Assert.IsNull(o.Front); }
            Assert.IsTrue(Ordonnance.Aller(Ordonnance.Aligner(Armee(), new float2(-130, 0), new float2(130, 0)), demi).Where(o => o.Troupe < 5).All(o => o.Front > 5));
            var tous = Ordonnance.Tous(Armee(), OrdreDeTroupe.TENIR); Assert.IsTrue(tous.All(o => o.Ordre == OrdreDeTroupe.TENIR && o.Vers == null && o.Cible == null)); CollectionAssert.AreEqual(Enumerable.Range(0, 7), tous.Select(o => o.Troupe));
        }
    }
}
