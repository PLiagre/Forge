using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using NUnit.Framework;
using UnityEditor;
using UnityEngine;

namespace Forge.Montagne.Tests
{
    // La saison suit la date : l'hiver est blanc, l'automne roux, le reste de l'année reprend le décor d'automne, reverdi. D'un jour
    // au suivant rien ne saute, ni dans l'année, ni quand le jeu revient d'une longue absence.
    public sealed class SaisonTests
    {
        const int JOURS = Saison.JOURS;

        [Test]
        public void L_annee_a_ses_saisons()
        {
            foreach (int j in new[] { 1, 15, 36, 52, 360 }) { var s = Saison.DuJour(j); Assert.Greater(s.couverture, 0.75f, "jour " + j + " : sans neige"); Assert.Greater(s.fenetres, 0.4f, "jour " + j + " : des fenêtres froides"); Assert.Less(s.ciel, 0.05f, "jour " + j + " : un ciel haut"); }
            foreach (int j in new[] { 288, 295, 302 }) { var s = Saison.DuJour(j); Assert.Less(s.verdure, 0.35f, "jour " + j + " : pas encore roux"); Assert.Greater(s.feuillage, 0.8f); Assert.Greater(s.feuilles, 0.4f, "jour " + j + " : rien au sol"); Assert.Greater(s.nappe, 0.7f, "jour " + j + " : pas de brume"); Assert.AreEqual(1, s.moisson, 1e-3f, "jour " + j + " : des blés debout"); Assert.AreEqual(0, s.couverture); }
            foreach (int j in new[] { 135, 172, 196, 230 })
            {
                var s = Saison.DuJour(j); Assert.AreEqual(0, s.couverture, "jour " + j + " : de la neige"); Assert.AreEqual(1, s.verdure, 1e-3f, "jour " + j + " : des feuilles rousses"); Assert.Greater(s.verdeur, 0.7f, "jour " + j + " : une herbe sèche"); Assert.Greater(s.feuillage, 0.9f);
                Assert.AreEqual(Saison.Automne.ciel, s.ciel, 1e-3f, "jour " + j + " : un autre ciel que celui d'automne");
            }
            // Les blés montent, blondissent, puis se coupent.
            Assert.Greater(Saison.DuJour(172).epis, Saison.DuJour(120).epis + 0.3f); Assert.Greater(Saison.DuJour(196).blondeur, Saison.DuJour(150).blondeur + 0.6f); Assert.Less(Saison.DuJour(190).moisson, 0.01f); Assert.AreEqual(1, Saison.DuJour(233).moisson, 0.01f);
        }

        // Chaque nombre du décor, tel qu'on le voit : la hauteur d'un blé coupé ne se voit pas.
        static IEnumerable<(string nom, float valeur)> Nombres(Saison s)
        {
            object o = s;
            foreach (var c in typeof(Saison).GetFields(BindingFlags.Instance | BindingFlags.Public))
            {
                if (c.Name == "epis") yield return ("blés debout", s.epis * (1 - s.moisson));
                else if (c.FieldType == typeof(float)) yield return (c.Name, (float)c.GetValue(o));
                else { var t = (Color)c.GetValue(o); yield return (c.Name + ".r", t.r); yield return (c.Name + ".g", t.g); yield return (c.Name + ".b", t.b); }
            }
        }

        [Test]
        public void Aucun_nombre_du_decor_ne_saute_d_un_jour_a_l_autre()
        {
            var annee = Enumerable.Range(0, JOURS).Select(j => Nombres(Saison.DuJour(j + 1)).ToArray()).ToArray(); int bouge = 0;
            for (int k = 0; k < annee[0].Length; k++)
            {
                float bas = annee.Min(j => j[k].valeur), haut = annee.Max(j => j[k].valeur); if (haut - bas < 1e-6f) continue; bouge++;
                for (int j = 0; j < JOURS; j++) { float pas = Mathf.Abs(annee[(j + 1) % JOURS][k].valeur - annee[j][k].valeur) / (haut - bas); Assert.Less(pas, 0.09f, annee[0][k].nom + " saute de " + pas.ToString("P0") + " de son année entre le jour " + (j + 1) + " et le suivant"); }
            }
            Assert.Greater(bouge, 30, "une année sans saisons");
        }

        // Une fraction de jour est entre deux jours : le décor glisse, il ne fait pas de marches.
        [Test]
        public void Une_fraction_de_jour_est_entre_deux_jours()
        {
            int bouge = 0;
            for (int j = 1; j < JOURS; j += 7)
            {
                var a = Nombres(Saison.DuJour(j)).ToArray(); var b = Nombres(Saison.DuJour(j + 1)).ToArray(); var m = Nombres(Saison.DuJour(j + 0.5f)).ToArray();
                for (int k = 0; k < a.Length; k++) { float pas = Mathf.Abs(b[k].valeur - a[k].valeur); if (pas > 0.02f) bouge++; Assert.AreEqual((a[k].valeur + b[k].valeur) / 2, m[k].valeur, 0.3f * pas + 2e-3f, a[k].nom + " au milieu du jour " + j); }
            }
            Assert.Greater(bouge, 50, "presque rien ne bouge : rien de jugé");
        }

        [Test]
        public void Le_decor_rejoint_la_date_servie_sans_saut_ni_retour()
        {
            const double DT = 1 / 60.0;
            foreach (double vitesse in new[] { 0.0, 1.0, 10.0 })
            {
                double montre = 100, servi = 100, vrai = 100, lu = 0;
                for (double t = 0; t < 20; t += DT)
                {
                    vrai += vitesse * DT; if (t - lu > 0.7) { lu = t; servi = Math.Floor(vrai); } // le monde ne sert que des jours entiers
                    double avant = montre; montre = SaisonDeLaCite.Avancer(montre, servi, vitesse, t - lu, DT);
                    Assert.Less(montre - avant, Math.Max(vitesse * 2.5, 1.5) * DT, "un saut à " + vitesse + " jours par seconde"); Assert.Greater(montre - avant, -0.5 * Math.Max(1, vitesse) * DT * 3.5, "un retour en arrière à " + vitesse);
                }
                Assert.AreEqual(vrai, montre, Math.Max(1.2, vitesse), "le décor traîne à " + vitesse + " jours par seconde");
            }
            // Revenu d'une longue absence, il traverse les saisons en quelques secondes, sans en sauter une.
            double loin = 10, but = 210; int images = 0; while (Math.Abs(loin - but) > 0.5 && images < 60 * 40) { double avant = loin; loin = SaisonDeLaCite.Avancer(loin, but, 0, 0, DT); Assert.Less(loin - avant, 2, "une saison sautée"); images++; }
            Assert.Less(images, 60 * 20, "la date se fait attendre"); Assert.Greater(images, 60 * 2, "un changement brutal");
        }

        // Un glaçon dit à quelle distance de l'égout pend chacun de ses points : rentré, il n'en reste rien.
        [Test]
        public void Un_glacon_rentre_tout_entier_sous_son_egout()
        {
            using (var kit = new KitCharge(AssetDatabase.LoadAssetAtPath<KitDeMontagne>("Assets/ForgeLocal3D/Montagne/Reglages/Kit.asset")))
            {
                int couleurs = kit.Matieres.Indice("couleurs");
                foreach (string piece in new[] { "glacons_0", "glacons_1", "glacons_2" })
                {
                    var t = kit.Lire(kit.Rang(piece), 0); float bas = 0; Assert.Greater(t.sommets, 100, piece);
                    for (int v = t.sommet; v < t.sommet + t.sommets; v++)
                    {
                        Assert.AreEqual(couleurs, kit.couches[v]); Assert.AreEqual(255, kit.etats[v].b, piece + " : un point que l'hiver ne commande pas"); bas = Mathf.Min(bas, kit.positions[v].y);
                        Assert.AreEqual(-kit.positions[v].y, kit.etats[v].a / 255f, 0.004f, piece + " : rentré, un point resterait dehors");
                    }
                    Assert.Less(bas, -0.12f, piece + " : trop courts pour se voir"); Assert.AreEqual(0, kit.Lire(kit.Rang(piece), 2).sommets, piece + " se dessine encore de loin");
                }
            }
        }
    }
}
