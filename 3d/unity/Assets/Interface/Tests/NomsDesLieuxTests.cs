using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Forge.Pont.Tests;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace Forge.Interface.Tests
{
    // Les noms des lieux sur trois terres carrées de 10 km côte à côte : une ville nommée, un bourg nommé, un village que le monde ne nomme pas.
    public sealed class NomsDesLieuxTests
    {
        const string VILLE = "Avalon-la-Grande", BOURG = "Brume-sur-Mer"; const int LARGE_PX = 1600, HAUT_PX = 900;
        // La demi-hauteur vue, en km : tout près, où dix kilomètres écartent assez deux noms ; plus haut, où les bourgs se dessinent encore et où ils ne les écartent plus ; de loin.
        const float PRES = 8f, PLUS_HAUT = 80f, LOIN = 300f;
        GameObject racine, toile; CarteDessinee carte; RenderTexture ecran; NomsDesLieux noms;

        static CelluleDeCarte Carre(long id, double x, params VilleDeCarte[] villes)
        {
            var anneau = new[] { new PointCarte(x, 0), new PointCarte(x + 10000, 0), new PointCarte(x + 10000, 10000), new PointCarte(x, 10000), new PointCarte(x, 0) };
            return new CelluleDeCarte(id, new[] { new PolygoneDeCarte(anneau, new IEnumerable<PointCarte>[0]) }, null, null, villes, null, 100);
        }
        [SetUp] public void Ouvrir()
        {
            racine = new GameObject("Carte témoin des noms", typeof(CarteDessinee)); carte = racine.GetComponent<CarteDessinee>(); ecran = new RenderTexture(LARGE_PX, HAUT_PX, 16);
            var camera = new GameObject("Caméra témoin").AddComponent<Camera>(); camera.transform.SetParent(racine.transform, false); camera.orthographic = true; camera.targetTexture = ecran;
            camera.transform.SetPositionAndRotation(new Vector3(0, 100, 0), Quaternion.Euler(90, 0, 0)); carte.camera = camera; var lue = new CarteLue(3, new[] { Carre(10, 0), Carre(20, 10000, new VilleDeCarte(VILLE, 60000, new PointCarte(15000, 5000))), Carre(30, 20000) });
            carte.Montrer(lue, new FormesLues(null, lue.Cellules.Select(c => new FormeDeCellule(c.CellId, c.Contour, new[] { new FormeDeLieu(0, c.Contour) }))), null, null, PaysageDeTest.De(
                new PaysageDeTest.Lieu(10, 5000, 5000, BOURG, PaysageLu.BOURG, maisons: 24), new PaysageDeTest.Lieu(20, 15000, 5000, VILLE, PaysageLu.VILLE, maisons: 30), new PaysageDeTest.Lieu(30, 25000, 5000)));
            Assert.That(carte.CellulesPosees, Is.EqualTo(3), "la carte témoin n'est pas posée"); toile = new GameObject("Toile témoin", typeof(Canvas)); noms = new NomsDesLieux(carte, () => toile.transform);
        }
        [TearDown] public void Fermer() { carte.camera.targetTexture = null; carte.Arreter(); Object.DestroyImmediate(racine); Object.DestroyImmediate(toile); Object.DestroyImmediate(ecran); }

        // Ce que la caméra écrit à cette hauteur, les places déjà prises données ; et les textes que la toile montre.
        string[] Ecrits(float demi, params Rect[] prises)
        {
            carte.camera.orthographicSize = demi; var places = prises.ToList(); noms.Ecrire(carte.camera, places); Assert.That(places, Is.EqualTo(prises.Concat(noms.Montres.Select(m => m.place))), "un nom ne garde pas sa place pour lui");
            string[] ecrits = noms.Montres.Select(m => m.nom).ToArray(); Assert.That(toile.GetComponentsInChildren<Text>().Where(t => t.enabled).Select(t => t.text), Is.EquivalentTo(ecrits), "la toile montre d'autres noms"); return ecrits;
        }
        (PlanDeBourg bourg, float rayon) Dessine(double x) { Vector3 ici = carte.PositionSurLaCarte(new PointCarte(x, 5000), 0f).Value; return carte.BourgDessineEn(ici.x, ici.z).Value; }

        [Test] public void Chaque_lieu_nomme_a_son_nom_sous_son_bourg_et_les_autres_n_en_ont_pas()
        {
            Assert.That(Ecrits(PRES), Is.EqualTo(new[] { VILLE, BOURG }), "du plus grand au plus petit"); Assert.That(Dessine(25000).bourg.Maisons, Is.GreaterThan(0), "échantillon vide : le village sans nom n'est pas dessiné");
            foreach (var (nom, x) in new[] { (VILLE, 15000), (BOURG, 5000) })
            {
                PlanDeBourg bourg = Dessine(x).bourg; Rect place = noms.Montres.Single(m => m.nom == nom).place; Vector3 pied = carte.camera.WorldToScreenPoint(carte.transform.TransformPoint(carte.SurLeSol(bourg.X, bourg.Z - bourg.Sud * BourgsDeCarte.Echelle(PRES), 0f)));
                Assert.That(place.yMax, Is.LessThan(pied.y), nom + " s'écrit sur ses maisons"); Assert.That(place.center.x, Is.EqualTo(pied.x).Within(1f), nom + " n'est pas au milieu de son bourg"); Assert.That(pied.y - place.yMax, Is.LessThan(HAUT_PX / 20f), nom + " est loin de son bourg");
            }
        }

        [Test] public void Deux_noms_ne_s_ecrivent_jamais_l_un_sur_l_autre_et_le_plus_grand_passe()
        {
            Assert.That(Dessine(5000).bourg.Sud, Is.EqualTo(Dessine(15000).bourg.Sud).Within(1f), "échantillon faussé : les deux bourgs ne finissent pas à la même hauteur, leurs noms ne se gênent pas");
            Assert.That(Ecrits(PLUS_HAUT), Is.EqualTo(new[] { VILLE })); Assert.That(Dessine(5000).rayon, Is.GreaterThan(0f), "échantillon vide : le bourg tu n'est pas dessiné");
            // Une place prise par autre chose, le nom d'un pays ou le nombre d'une armée : le nom se tait, et laisse la sienne à l'autre.
            Assert.That(Ecrits(PLUS_HAUT, noms.Montres.Single().place), Is.Empty.Or.EqualTo(new[] { BOURG })); Rect large = new Rect(0, 0, LARGE_PX, HAUT_PX); Assert.That(Ecrits(PRES, large), Is.Empty, "un nom s'écrit sur une place prise");
            Assert.That(Ecrits(PRES), Is.EqualTo(new[] { VILLE, BOURG }), "un nom tu ne revient pas");
        }

        // Le lieu choisi et celui que la souris désigne sont cernés au sol ; leur nom passe avant tous les autres, sous leur cercle.
        [Test] public void Un_lieu_choisi_ou_designe_est_cerne_et_son_nom_passe_devant()
        {
            Assert.That(Ecrits(PLUS_HAUT), Is.EqualTo(new[] { VILLE })); carte.DesignerLeLieu((10, 0)); Assert.That(Ecrits(PLUS_HAUT), Is.EqualTo(new[] { BOURG }), "le nom du lieu désigné ne passe pas devant");
            carte.CernerLeLieu((20, 0)); Assert.That(Ecrits(PLUS_HAUT), Is.EqualTo(new[] { VILLE }), "le nom du lieu choisi ne passe pas devant"); Assert.That(Ecrits(PRES), Is.EqualTo(new[] { VILLE, BOURG }));
            Vector4[] cercles = Shader.GetGlobalVectorArray("_TerreCercles"); foreach (var (nom, x, cercle) in new[] { (VILLE, 15000, cercles[0]), (BOURG, 5000, cercles[1]) })
            {
                PlanDeBourg bourg = Dessine(x).bourg; Assert.That((new Vector2(cercle.x, cercle.y) - new Vector2(bourg.X, bourg.Z)).magnitude, Is.LessThan(1e-3f), nom + " : le cercle est ailleurs"); Assert.That((cercle.z, cercle.w), Is.EqualTo((bourg.Rayon + CarteDessinee.MARGE_DU_CERCLE_KM, 1f)), nom + " : le cercle coupe ses maisons");
                float bas = carte.camera.WorldToScreenPoint(carte.transform.TransformPoint(carte.SurLeSol(bourg.X, bourg.Z - cercle.z * BourgsDeCarte.Echelle(PRES), 0f))).y; Assert.That(noms.Montres.Single(m => m.nom == nom).place.yMax, Is.LessThan(bas), nom + " s'écrit sur son cercle");
            }
            carte.CernerLeLieu(null); carte.DesignerLeLieu(null); cercles = Shader.GetGlobalVectorArray("_TerreCercles"); Assert.That((cercles[0].w, cercles[1].w), Is.EqualTo((0f, 0f)), "un lieu quitté reste cerné");
        }

        // Quand la vue monte, la ville passe de son bourg à sa miniature, et son nom avec elle : écrit par l'un puis par l'autre, jamais par les deux.
        [Test] public void Le_nom_d_une_ville_passe_de_son_bourg_a_sa_miniature_sans_s_ecrire_deux_fois()
        {
            var villes = racine.AddComponent<VillesDeCarte>(); villes.Installer(); int duBourg = 0, deLaMiniature = 0;
            for (float demi = 60f; demi <= 140f; demi += 1f)
            {
                bool bourg = Ecrits(demi).Contains(VILLE); villes.Pas(); Transform nom = racine.transform.Find(VillesDeCarte.NOMS + "/Ville " + VILLE); Assert.That(nom, Is.Not.Null, "la carte n'a pas posé le nom de la ville"); bool miniature = nom.gameObject.activeSelf && villes.ForceDesNoms > 0f;
                Assert.That(bourg && miniature, Is.False, "à " + demi + " km, le nom s'écrit deux fois"); if (bourg) { duBourg++; Assert.That(deLaMiniature, Is.Zero, "à " + demi + " km, le nom revient au bourg"); } if (miniature) deLaMiniature++;
            }
            Assert.That(duBourg, Is.GreaterThan(10), "échantillon vide : le bourg ne porte jamais son nom"); Assert.That(deLaMiniature, Is.GreaterThan(10), "échantillon vide : la miniature ne porte jamais son nom"); Assert.That(duBourg + deLaMiniature, Is.GreaterThan(70), "le nom se tait trop longtemps entre les deux");
        }

        [Test] public void Les_noms_des_lieux_paraissent_et_s_effacent_avec_leurs_bourgs()
        {
            Assert.That(Ecrits(LOIN), Is.Empty); Assert.That(carte.Sol.DePres, Is.Zero, "échantillon vide : les bourgs se dessinent encore de loin"); Assert.That(Ecrits(PRES), Is.Not.Empty); Assert.That(Ecrits(LOIN), Is.Empty, "de loin, un nom de lieu reste écrit");
        }
    }
}
