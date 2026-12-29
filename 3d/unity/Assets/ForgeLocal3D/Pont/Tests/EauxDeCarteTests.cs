using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests {
    // Les eaux servies sont dans le sol, à leur place et à leur largeur : sur le tracé d'un cours on est dans l'eau, sur sa rive on en sort, au
    // loin il n'y en a pas ; un lac tient dans son contour. Le sol ne garde par texel que le morceau de cours le plus proche : on compare ce
    // qu'il en lit à la mesure de tous les morceaux. Une terre témoin de 60 km de côté, puis les eaux relevées du vrai service.
    public sealed class EauxDeCarteTests {
        private const double COTE_M = 60000;
        private static readonly PointCarte ORIGINE = new PointCarte(COTE_M / 2, COTE_M / 2);
        private static CarteLue Terre() {
            var anneau = new[] { new PointCarte(0, 0), new PointCarte(COTE_M, 0), new PointCarte(COTE_M, COTE_M), new PointCarte(0, COTE_M), new PointCarte(0, 0) };
            return new CarteLue(1, new[] { new CelluleDeCarte(7, new[] { new PolygoneDeCarte(anneau, new IEnumerable<PointCarte>[0]) }, null, null, new VilleDeCarte[0]) });
        }
        private static TerrainDeCarte terrain; private static TerrainDeCarte Terrain => terrain ?? (terrain = FormesDeTest.Lever(Terre()));
        // Un cours dont les points se donnent en km autour du milieu de la terre témoin, et ses largeurs en mètres.
        private static CoursDeLAtlas Cours(string nom, params (double est, double nord, double largeur)[] points) =>
            new CoursDeLAtlas(nom, points.Select(p => new PointCarte(ORIGINE.X + 1000 * p.est, ORIGINE.Y + 1000 * p.nord)), points.Select(p => p.largeur));
        private static LacDeLAtlas Lac(params (double est, double nord)[] points) => new LacDeLAtlas(null, 200, points.Select(p => new PointCarte(ORIGINE.X + 1000 * p.est, ORIGINE.Y + 1000 * p.nord)));
        private static readonly LacDeLAtlas[] SANS_LAC = new LacDeLAtlas[0]; private static readonly CoursDeLAtlas[] SANS_COURS = new CoursDeLAtlas[0];
        // La même distance, mesurée à tous les morceaux de tous les cours.
        private static double AuPlusProche(IEnumerable<CoursDeLAtlas> cours, PointCarte origine, double x, double z) {
            double proche = double.MaxValue;
            foreach (CoursDeLAtlas c in cours)
                for (int k = 0; k + 1 < c.Points.Count; k++) {
                    double ax = (c.Points[k].X - origine.X) / 1000, az = (c.Points[k].Y - origine.Y) / 1000, dx = (c.Points[k + 1].X - origine.X) / 1000 - ax, dz = (c.Points[k + 1].Y - origine.Y) / 1000 - az;
                    double t = Math.Min(Math.Max(((x - ax) * dx + (z - az) * dz) / Math.Max(dx * dx + dz * dz, 1e-12), 0), 1), ex = x - ax - t * dx, ez = z - az - t * dz;
                    proche = Math.Min(proche, Math.Sqrt(ex * ex + ez * ez) - (c.Largeurs[k] + (c.Largeurs[k + 1] - c.Largeurs[k]) * t) / 2000);
                }
            return proche;
        }

        // Le long d'un cours coudé qui s'élargit vers l'aval : l'eau tient entre ses deux rives, larges de ce que le service dit.
        [Test] public void Un_cours_tient_entre_ses_rives_a_la_largeur_servie() {
            CoursDeLAtlas cours = Cours("Témoin", (-20, -8, 400), (-4, 2, 1000), (6, 1, 1200), (18, 14, 2400)); var eaux = EauxDeCarte.Ranger(Terrain, new[] { cours }, SANS_LAC); int juges = 0;
            for (int k = 0; k + 1 < cours.Points.Count; k++) {
                Vector2 a = Ici(cours.Points[k]), b = Ici(cours.Points[k + 1]), sens = (b - a).normalized, travers = new Vector2(-sens.y, sens.x);
                foreach (float t in new[] { .2f, .5f, .8f }) {
                    Vector2 p = Vector2.Lerp(a, b, t); float demi = (float)(cours.Largeurs[k] + (cours.Largeurs[k + 1] - cours.Largeurs[k]) * t) / 2000f; juges++;
                    Assert.AreEqual(-demi, eaux.AuCours(Terrain, p.x, p.y), .02, "morceau " + k + " : au milieu du lit, l'eau n'a pas sa demi-largeur");
                    foreach (float cote in new[] { -1f, 1f }) {
                        Vector2 rive = p + travers * cote * demi, auSec = p + travers * cote * (demi + .8f);
                        Assert.AreEqual(0, eaux.AuCours(Terrain, rive.x, rive.y), .03, "morceau " + k + " : la rive n'est pas à la largeur servie"); Assert.AreEqual(.8, eaux.AuCours(Terrain, auSec.x, auSec.y), .05, "morceau " + k + " : à 800 m de la rive");
                    }
                }
            }
            Assert.AreEqual(9, juges); Assert.AreEqual(EauxDeCarte.PORTEE_KM, eaux.AuCours(Terrain, -20, 25), "au loin, un cours est encore mesuré");
            // Au bout d'un cours, aucun morceau n'en part vers le premier point du suivant.
            var deux = EauxDeCarte.Ranger(Terrain, new[] { Cours("un", (-20, -20, 500), (-10, -20, 500)), Cours("deux", (10, 20, 500), (20, 20, 500)) }, SANS_LAC);
            Assert.Greater(deux.AuCours(Terrain, 0, 0), 5, "un trait relie deux cours sans rapport"); Assert.Less(deux.AuCours(Terrain, -15, -20), 0); Assert.Less(deux.AuCours(Terrain, 15, 20), 0);
        }
        private static Vector2 Ici(PointCarte p) => new Vector2((float)((p.X - ORIGINE.X) / 1000), (float)((p.Y - ORIGINE.Y) / 1000));

        // Un lac : l'eau dedans, la terre dehors, la rive à un texel près ; et la distance à l'eau douce s'en souvient.
        [Test] public void Un_lac_tient_dans_son_contour() {
            var eaux = EauxDeCarte.Ranger(Terrain, SANS_COURS, new[] { Lac((-8, -6), (8, -6), (8, 6), (-8, 6)) }); double pas = Terrain.Pas;
            Assert.AreEqual(-EauxDeCarte.PORTEE_DE_LA_RIVE_KM, eaux.AuLac(Terrain, 0, 0), .05, "le milieu du lac n'est pas dans l'eau"); Assert.AreEqual(EauxDeCarte.PORTEE_DE_LA_RIVE_KM, eaux.AuLac(Terrain, 20, 20), .05, "au loin, un lac est encore mesuré");
            foreach (float est in new[] { -7f, -5f, 5f, 7f }) { double d = Math.Min(8 - Math.Abs(est), 6); Assert.AreEqual(-Math.Min(d, EauxDeCarte.PORTEE_DE_LA_RIVE_KM), eaux.AuLac(Terrain, est, 0), pas, "à " + est + " km à l'est du milieu"); }
            foreach (float est in new[] { -10f, 10f }) Assert.AreEqual(2, eaux.AuLac(Terrain, est, 0), pas, "à 2 km de la rive");
            double AuDoux(float x, float z) { int i = (int)((x - Terrain.Coin.x) / Terrain.Pas), j = (int)((z - Terrain.Coin.y) / Terrain.Pas); return EauxDeCarte.Distance(eaux.Rives[2 * (j * Terrain.Largeur + i) + 1]); }
            Assert.AreEqual(0, AuDoux(0, 0), .01); Assert.AreEqual(4, AuDoux(12, 0), pas, "l'eau douce à 4 km"); Assert.AreEqual(EauxDeCarte.PORTEE_KM, AuDoux(-28, 28), .01, "au loin, l'eau douce est encore mesurée");
        }

        // Une mer que la terre enferme est une eau fermée, comme un lac ; une baie ouverte sur le large n'en est pas une. Sur l'Europe servie, le Léman, découpé dans la terre, en est une ;
        // la Méditerranée, la Manche et la Baltique, non.
        [Test] public void Une_mer_que_la_terre_enferme_est_une_eau_fermee() {
            PointCarte A(double est, double nord) => new PointCarte(ORIGINE.X + 1000 * est, ORIGINE.Y + 1000 * nord); double Part(EauxDeCarte e, TerrainDeCarte t, double x, double z) => e.Fermees[(int)((z - t.Coin.y) / t.PasDuLarge) * t.LargeurDuLarge + (int)((x - t.Coin.x) / t.PasDuLarge)] / 255.0;
            var cote = new[] { A(-30, -30), A(30, -30), A(30, -4), A(14, -4), A(14, 4), A(30, 4), A(30, 30), A(-30, 30), A(-30, -30) }; var trou = new[] { A(-17, -6), A(-5, -6), A(-5, 6), A(-17, 6), A(-17, -6) };
            TerrainDeCarte percee = FormesDeTest.Lever(new CarteLue(1, new[] { new CelluleDeCarte(7, new[] { new PolygoneDeCarte(cote, new IEnumerable<PointCarte>[] { trou }) }, null, null, new VilleDeCarte[0]) }));
            double dx = (ORIGINE.X - percee.Origine.X) / 1000, dz = (ORIGINE.Y - percee.Origine.Y) / 1000; var eaux = EauxDeCarte.Ranger(percee, SANS_COURS, new[] { Lac((-6, 14), (6, 14), (6, 24), (-6, 24)) }); double Ici(double est, double nord) => Part(eaux, percee, dx + est, dz + nord);
            Assert.IsTrue(percee.LieuEn((float)(dx - 12), (float)dz) == 0 && percee.LieuEn((float)(dx + 22), (float)dz) == 0 && percee.LieuEn((float)dx, (float)(dz + 19)) != 0, "échantillon vide : ni trou, ni baie, ou un lac hors de la terre");
            Assert.AreEqual((1.0, 1.0, 0.0, 0.0, 0.0), (Ici(-12, 0), Ici(0, 19), Ici(22, 0), Ici(-24, -24), Ici(60, 0)), "la mer enfermée, le lac, la baie, la terre, le large"); Assert.Greater(eaux.Fermees.Count(o => o > 0 && o < 255), 0, "aucune rive n'est partagée");
            TerrainDeCarte europe = EuropeDeTest.TerrainEurope; var servies = EauxDeCarte.Ranger(europe, SANS_COURS, SANS_LAC);
            foreach (var (nom, est, nord, part) in new[] { ("le Léman", 4055.0, 2600.0, 1.0), ("la Méditerranée", 3950.0, 2120.0, 0.0), ("la Manche", 3560.0, 3030.0, 0.0), ("la Baltique", 4900.0, 3750.0, 0.0) }) {
                double x = est - europe.Origine.X / 1000, z = nord - europe.Origine.Y / 1000; Assert.Zero(europe.LieuEn((float)x, (float)z), "échantillon vide : " + nom + " n'est pas en mer"); Assert.AreEqual(part, Part(servies, europe, x, z), nom);
            }
        }

        // Les eaux du vrai service, sur le terrain de l'Europe : autour de chaque point servi, ce que le sol lit de ses quatre texels voisins est ce que
        // donne la mesure de tous les morceaux ; et chaque lac est dans l'eau en son cœur.
        [Test] public void Les_eaux_servies_se_lisent_a_leur_place() {
            TerrainDeCarte t = EuropeDeTest.TerrainEurope; AtlasLu atlas = EuropeDeTest.AtlasEurope; Assert.IsTrue(atlas.Cours.Count > 20 && atlas.Lacs.Count > 5, "échantillon vide : " + atlas.Cours.Count + " cours, " + atlas.Lacs.Count + " lacs");
            Assert.IsTrue(atlas.Cours.Any(c => c.Nom == "Rhône"), "échantillon vide : le Rhône n'est pas servi");
            var eaux = EauxDeCarte.Ranger(t, atlas.Cours, atlas.Lacs); int juges = 0, faux = 0; double pire = 0;
            foreach (CoursDeLAtlas c in atlas.Cours)
                for (int k = 0; k < c.Points.Count; k += 3)
                    foreach (var (est, nord) in new[] { (0.0, 0.0), (.4, .1), (-.2, .5), (-.6, -.6) }) {
                        double x = (c.Points[k].X - t.Origine.X) / 1000 + est, z = (c.Points[k].Y - t.Origine.Y) / 1000 + nord, attendu = AuPlusProche(atlas.Cours, t.Origine, x, z), lu = eaux.AuCours(t, x, z); juges++;
                        if (Math.Abs(lu - attendu) > .05) faux++; pire = Math.Max(pire, lu - attendu);
                        if (est == 0 && nord == 0) Assert.LessOrEqual(lu, 0, (c.Nom ?? "un cours sans nom") + " : son point " + k + " n'est pas dans l'eau");
                    }
            TestContext.Out.WriteLine(juges + " points jugés, " + faux + " mal lus, le pire de " + pire.ToString("0.00") + " km");
            Assert.Greater(juges, 500, "échantillon vide"); Assert.LessOrEqual(faux, juges / 100, faux + " points sur " + juges + " ne lisent pas le cours le plus proche");
            foreach (LacDeLAtlas lac in atlas.Lacs) {
                // Le point du lac le plus loin de sa rive, parmi les centres de texels de sa boîte.
                double mieux = double.MaxValue; double gauche = lac.Contour.Min(p => p.X), droite = lac.Contour.Max(p => p.X), bas = lac.Contour.Min(p => p.Y), haut = lac.Contour.Max(p => p.Y);
                for (double x = gauche; x <= droite; x += 500) for (double y = bas; y <= haut; y += 500) mieux = Math.Min(mieux, eaux.AuLac(t, (x - t.Origine.X) / 1000, (y - t.Origine.Y) / 1000));
                Assert.Less(mieux, 0, (lac.Nom ?? "un lac sans nom") + " n'est nulle part dans l'eau");
            }
        }
    }
}
