using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests {
    // Le vrai relief : chaque montagne et chaque plaine à sa place et à sa hauteur, une surface lisse que l'on lit entre les
    // cases, un fichier abîmé refusé en disant pourquoi. Il dit le même pays que les classes de relief du monde, qui restent la
    // seule vérité du jeu.
    public sealed class ReliefDeCarteTests {
        private static ReliefDeCarte livre;
        private static ReliefDeCarte Livre => livre ?? (livre = ReliefDeCarte.Lire(ReliefDeCarte.Octets()));

        // Des lieux connus, à leur place en mètres (EPSG:3035) : la plus haute case à six kilomètres à la ronde.
        [TestCase("le Mont Blanc", 4077194, 2529559, 4000, 4809)]
        [TestCase("l'Aneto", 3554406, 2217149, 2800, 3404)]
        [TestCase("l'Etna", 4764011, 1644815, 2800, 3357)]
        [TestCase("le Galdhøpiggen", 4231202, 4282778, 1900, 2469)]
        [TestCase("Lyon", 3919079, 2530754, 200, 500)]
        [TestCase("Milan", 4257558, 2483884, 100, 200)]
        [TestCase("Le Caire", 6378370, 1066037, 20, 300)]
        [TestCase("Amsterdam", 3973637, 3263379, 1, 30)]
        [TestCase("la Manche", 3535656, 3046540, 0, 0)]
        public void Un_lieu_connu_a_sa_hauteur(string nom, double x, double y, double bas, double haut) {
            float cime = 0f; for (int j = -6; j <= 6; j++) for (int i = -6; i <= 6; i++) cime = Mathf.Max(cime, Livre.Pres(x + 1000 * i, y + 1000 * j));
            Assert.That(cime, Is.InRange((float)bas, (float)haut), nom);
        }

        // Les cinq classes que le monde sert ne se lisent pas ici, mais les deux disent le même pays : la moyenne du vrai relief
        // monte avec la classe, de la plaine à la haute montagne.
        [Test] public void Le_vrai_relief_monte_avec_la_classe_servie() {
            TerrainDeCarte t = EuropeDeTest.TerrainEurope; CarteLue carte = EuropeDeTest.CarteEurope; var sommes = new Dictionary<string, double>(); var comptes = new Dictionary<string, int>();
            for (int j = 2; j < t.Hauteur; j += 5) for (int i = 2; i < t.Largeur; i += 5) {
                int l = t.Lieux[j * t.Largeur + i]; if (l == 0) continue; string classe = carte.Cellules[t.CelluleDuLieu(l - 1)].Relief; if (classe == null) continue;
                double x = t.Origine.X + 1000 * (t.Coin.x + (i + .5) * t.Pas), y = t.Origine.Y + 1000 * (t.Coin.y + (j + .5) * t.Pas);
                sommes.TryGetValue(classe, out double s); comptes.TryGetValue(classe, out int n); sommes[classe] = s + Livre.Pres(x, y); comptes[classe] = n + 1;
            }
            string[] ordre = { "plaine", "colline", "montagne", "haute_montagne" }; foreach (string c in ordre) Assert.IsTrue(comptes.TryGetValue(c, out int n) && n > 200, "échantillon vide : presque aucune terre de " + c);
            string lu = string.Join(", ", ordre.Select(c => c + " " + (sommes[c] / comptes[c]).ToString("0") + " m")); TestContext.Out.WriteLine(lu);
            for (int k = 0; k + 1 < ordre.Length; k++) Assert.Less(sommes[ordre[k]] / comptes[ordre[k]], sommes[ordre[k + 1]] / comptes[ordre[k + 1]], lu);
        }

        // Le relevé d'altitude a des points faux, seuls et bien plus hauts que tout ce qui les entoure : aucun n'est resté au fichier livré. Une
        // aiguille dépasse ses huit voisines de 300 m et, en plus, de tout leur écart : une vraie cime a des épaules.
        [Test] public void Aucune_aiguille_ne_sort_du_relief() {
            var (l, h, cotes) = Livre.Niveaux()[0]; const float SEUIL_M = 300f; int seuil = (int)(SEUIL_M * ReliefDeCarte.UNITES_PAR_METRE);
            List<string> Aiguilles(ushort[] c) {
                var trouvees = new List<string>();
                for (int j = 1; j < h - 1; j++) for (int i = 1, k = j * l + 1; i < l - 1; i++, k++) {
                    int ici = c[k]; if (ici < c[k - 1] + seuil || ici < c[k + 1] + seuil) continue; int bas = int.MaxValue, haut = 0;
                    for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) if (a != 0 || b != 0) { int v = c[k + b * l + a]; bas = Math.Min(bas, v); haut = Math.Max(haut, v); }
                    if (ici - haut > seuil + haut - bas) trouvees.Add((ici / ReliefDeCarte.UNITES_PAR_METRE).ToString("0") + " m à (" + (Livre.X0 / 1000 + i) + " ; " + (Livre.Y0 / 1000 + j) + ")");
                }
                return trouvees;
            }
            Assert.Greater(l * h, 1000000, "échantillon vide"); var vues = Aiguilles(cotes); Assert.IsEmpty(vues, string.Join(", ", vues));
            var fausse = (ushort[])cotes.Clone(); fausse[h / 2 * l + l / 2] = (ushort)Math.Min(ushort.MaxValue, fausse[h / 2 * l + l / 2] + 4 * seuil); Assert.AreEqual(1, Aiguilles(fausse).Count, "une aiguille remise ne se voit pas");
        }

        // La surface passe entre les cases sans casser sa pente, et la pente annoncée est celle que l'on marche.
        [Test] public void La_surface_est_lisse_et_sa_pente_est_celle_que_l_on_marche() {
            var metres = new float[40 * 40]; for (int j = 0; j < 40; j++) for (int i = 0; i < 40; i++) metres[j * 40 + i] = 900f + 600f * Mathf.Sin(i * .5f) * Mathf.Cos(j * .4f);
            ReliefDeCarte r = ReliefDeCarte.Des(40, 40, 0, 0, 1000, metres); int vus = 0; float pire = 0f;
            for (double y = 5130; y < 35000; y += 1370) for (double x = 5070; x < 35000; x += 1210) {
                float h = r.Altitude(x, y, out float est, out float nord); Assert.AreEqual(r.Altitude(x, y), h, 1e-3f, "deux lectures du même point");
                pire = Mathf.Max(pire, Mathf.Abs((r.Altitude(x + 5, y) - r.Altitude(x - 5, y)) / 10f - est)); pire = Mathf.Max(pire, Mathf.Abs((r.Altitude(x, y + 5) - r.Altitude(x, y - 5)) / 10f - nord)); vus++;
            }
            Assert.Greater(vus, 300); Assert.Less(pire, 1e-3f, "la pente annoncée n'est pas celle du sol");
            Assert.AreEqual(r.Pres(500, 500), r.Pres(-9000, -9000), "hors de la grille, l'altitude n'est pas celle du bord");
        }

        [Test] public void Un_fichier_abime_est_refuse() {
            byte[] bon = ReliefDeCarte.Octets(); Assert.IsNotNull(bon, "le relief manque au projet");
            Assert.Throws<ArgumentException>(() => ReliefDeCarte.Lire(null)); Assert.Throws<ArgumentException>(() => ReliefDeCarte.Lire(new byte[10]));
            var marque = (byte[])bon.Clone(); marque[0] = (byte)'X'; StringAssert.Contains("marque", Assert.Throws<ArgumentException>(() => ReliefDeCarte.Lire(marque)).Message);
            var vide = (byte[])bon.Clone(); for (int k = 4; k < 8; k++) vide[k] = 0; StringAssert.Contains("grille", Assert.Throws<ArgumentException>(() => ReliefDeCarte.Lire(vide)).Message);
        }

        // De loin, une case est la moyenne de celles qu'elle couvre : la dernière est la moyenne de toutes. Une terre plate ne porte
        // aucune ombre ; un mur en porte une à l'est, sur le côté que la lumière de l'ouest ne voit pas.
        [Test] public void De_loin_le_relief_garde_sa_moyenne_et_un_mur_porte_son_ombre() {
            var metres = new float[64 * 64]; for (int j = 0; j < 64; j++) for (int i = 0; i < 64; i++) metres[j * 64 + i] = i + j;
            ReliefDeCarte rampe = ReliefDeCarte.Des(64, 64, 0, 0, 1000, metres); var niveaux = rampe.Niveaux(); var dernier = niveaux[niveaux.Count - 1];
            Assert.IsTrue(dernier.largeur == 1 && dernier.hauteur == 1 && niveaux[0].largeur == 64); Assert.AreEqual(63f, dernier.cotes[0] / ReliefDeCarte.UNITES_PAR_METRE, .5f);
            Assert.IsTrue(ReliefDeCarte.Des(64, 64, 0, 0, 1000, new float[64 * 64]).Ombres(ReliefDeCarte.Des(64, 64, 0, 0, 1000, new float[64 * 64]).Niveaux(), .1, out int _, out int _).All(o => o == 255), "une terre plate porte une ombre");
            for (int j = 0; j < 64; j++) for (int i = 0; i < 64; i++) metres[j * 64 + i] = i > 28 && i < 34 ? 3000f : 0f; // un mur du sud au nord
            ReliefDeCarte mur = ReliefDeCarte.Des(64, 64, 0, 0, 1000, metres); byte[] ombres = mur.Ombres(mur.Niveaux(), .2, out int l, out int h);
            Assert.IsTrue(l == 32 && h == 32); Assert.Less(ombres[16 * l + 18], 60, "à l'est du mur, la lumière passe"); Assert.AreEqual(255, ombres[16 * l + 8], "à l'ouest du mur, il fait de l'ombre");
        }
    }
}
