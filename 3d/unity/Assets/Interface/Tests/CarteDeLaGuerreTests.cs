using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Forge.Pont;
using Forge.Pont.Tests;
using NUnit.Framework;
using UnityEngine;
using Object = UnityEngine.Object;

namespace Forge.Interface.Tests
{
    // La carte de la guerre sur trois terres carrées de 10 km côte à côte (10, 20, 30, d'ouest en est), lues par des lectures dictées.
    // La carte témoin est posée par `Montrer` : ses km locaux partent du centre des trois terres, (15 km, 5 km), et les
    // terres, sans puissance servie, y prennent la teinte des cellules sans puissance.
    public sealed class CarteDeLaGuerreTests
    {
        const string A = "pays-a", B = "pays-b";
        GameObject racine, toile; CarteDessinee carte; CarteDeLaGuerre guerre; CalquesCarte calques; double horloge; RenderTexture ecran;

        [SetUp] public void Ouvrir() { paysage = null; Monter(false); }
        PaysageLu paysage; // le paysage servi à la carte témoin ; nul, sa terre est nue et sans bourg
        // La carte témoin ; `terre20Coupee` coupe la terre 20 en deux lieux côte à côte : le bourg à l'ouest (rang 0), un lieu à l'est (rang 1).
        // `reliefs` : la classe de relief servie des terres 10, 20 et 30 ; sans elle, aucune n'a de relief servi.
        void Monter(bool terre20Coupee, params string[] reliefs)
        {
            horloge = 0;
            racine = new GameObject("Carte de la guerre témoin", typeof(CarteDessinee)); carte = racine.GetComponent<CarteDessinee>();
            var camera = new GameObject("Caméra témoin").AddComponent<Camera>(); camera.transform.SetParent(racine.transform, false);
            camera.orthographic = true; camera.orthographicSize = 20; camera.transform.SetPositionAndRotation(new Vector3(0, 100, 0), Quaternion.Euler(90, 0, 0)); carte.camera = camera;
            string Relief(int k) => reliefs.Length > k ? reliefs[k] : null;
            var lue = new CarteLue(3, new[] { Carre(10, 0, Relief(0)), Carre(20, 10000, Relief(1)), Carre(30, 20000, Relief(2)) }); carte.Montrer(lue, new FormesLues(null, lue.Cellules.Select(c => new FormeDeCellule(c.CellId, c.Contour,
                terre20Coupee && c.CellId == 20 ? new[] { new FormeDeLieu(0, new[] { Moitie(10000) }), new FormeDeLieu(1, new[] { Moitie(15000) }) } : new[] { new FormeDeLieu(0, c.Contour) }))), null, null, paysage);
            Assert.That(carte.CellulesPosees, Is.EqualTo(3), "la carte témoin n'est pas posée");
            if (terre20Coupee) Assert.That((carte.TeinteDuLieu(20, 0).HasValue, carte.TeinteDuLieu(20, 1).HasValue, carte.TeinteDuLieu(20, 2).HasValue), Is.EqualTo((true, true, false)), "la terre 20 n'a pas deux lieux");
            toile = new GameObject("Toile témoin", typeof(Canvas));
            calques = racine.AddComponent<CalquesCarte>(); calques.Initialiser(carte, toile.transform);
            guerre = racine.AddComponent<CarteDeLaGuerre>(); guerre.Installer(); calques.Brancher(null, null, guerre);
            calques.LecteurDesLieux = () => Lecture<LieuxLus>.Absent("lieux : service coupé"); // sans lieux servis, sauf quand un cas en sert
        }
        [TearDown] public void Fermer() { carte.camera.targetTexture = null; carte.Arreter(); Object.DestroyImmediate(racine); Object.DestroyImmediate(toile); if (ecran != null) Object.DestroyImmediate(ecran); ecran = null; }

        static CelluleDeCarte Carre(long id, double x, string relief = null)
        {
            var anneau = new[] { new PointCarte(x, 0), new PointCarte(x + 10000, 0), new PointCarte(x + 10000, 10000), new PointCarte(x, 10000), new PointCarte(x, 0) };
            return new CelluleDeCarte(id, new[] { new PolygoneDeCarte(anneau, new IEnumerable<PointCarte>[0]) }, null, null, new VilleDeCarte[0], relief, 100); // 10 km × 10 km
        }
        // Le mode choisi d'un clic sur son bouton, puis la carte repeinte.
        // Population et Vivres attendent que leur lecture des lieux ait rendu.
        void Choisir(ModeDeCarte mode) { toile.transform.Find(LegendeDeCarte.BANDE + "/" + mode).GetComponent<UnityEngine.UI.Button>().onClick.Invoke(); Assert.That(calques.Mode, Is.EqualTo(mode)); Peindre(); var fin = DateTime.UtcNow.AddSeconds(10); while (calques.LieuxEnVol && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5); Peindre(); }
        float ForceDesPays => racine.transform.Find(CarteDessinee.TERRAIN).GetComponent<MeshRenderer>().sharedMaterial.GetFloat("_ForceDesPays");
        float LiseresDuTerrain => racine.transform.Find(CarteDessinee.TERRAIN).GetComponent<MeshRenderer>().sharedMaterial.GetFloat("_ForceDesLiseres");
        static GuerresLues EnGuerre(string agresseur, string defenseur, long? siege = null) => new GuerresLues(5, new DateDuMonde(1400, 6), new[] { new GuerreLue(1, agresseur, defenseur, 2) },
            siege == null ? new ArmeeLue[0] : new[] { new ArmeeLue(0, agresseur, siege.Value, 0, 1200, 500, siege, null, new long[0], new PointCarte(25000, 5000), new PointCarte[0]) }, new PriseLue[0], 0);
        // Les pays des terres 10, 20 et 30, nommés « Avalon » et « Brume » ; le maître de chaque terre est « m » suivi de son numéro.
        static TerresDeLaCarte Terres(string p10, string p20, string p30, long jour = 6) => new TerresDeLaCarte(jour - 1, new DateDuMonde(1400, jour),
            new[] { new PaysDeLaCarte(A, "Avalon"), new PaysDeLaCarte(B, "Brume") }.Where(p => new[] { p10, p20, p30 }.Contains(p.Id)),
            new[] { new TerreLue(10, "m10", p10), new TerreLue(20, "m20", p20), new TerreLue(30, "m30", p30) });
        // Les mêmes terres, la terre 20 portant en plus un lieu de rang 1 d'un autre pays (`lieuDe20` nul : aucun lieu d'un autre pays).
        static TerresDeLaCarte TerresPartagees(string p10, string p20, string p30, string lieuDe20, long jour = 6) => new TerresDeLaCarte(jour - 1, new DateDuMonde(1400, jour),
            new[] { new PaysDeLaCarte(A, "Avalon"), new PaysDeLaCarte(B, "Brume") }, // les deux pays toujours servis : seul le lieu change
            new[] { new TerreLue(10, "m10", p10), new TerreLue(20, "m20", p20, null, lieuDe20 == null ? null : new[] { new LieuDAutrePays(1, "m20-1", lieuDe20) }), new TerreLue(30, "m30", p30) });
        // La moitié, large de 5 km, d'une terre carrée de 10 km, de x0 à x0 + 5 km.
        static PolygoneDeCarte Moitie(double x0) => new PolygoneDeCarte(new[] { new PointCarte(x0, 0), new PointCarte(x0 + 5000, 0), new PointCarte(x0 + 5000, 10000), new PointCarte(x0, 10000), new PointCarte(x0, 0) }, new IEnumerable<PointCarte>[0]);
        // Une carte neuve où la terre 20 est coupée en deux lieux.
        void CouperLaTerre20() { Fermer(); Monter(true); }
        static GuerresLues Guerres(params ArmeeLue[] armees) => new GuerresLues(5, new DateDuMonde(1400, 6), new GuerreLue[0], armees, new PriseLue[0], 0);
        static ArmeeLue Armee(long? siege, params PointCarte[] etapes) => new ArmeeLue(0, "m20", 20, 0, 1200, 500, siege,
            siege == null ? new LieuDuPays(30, 0) : null, siege == null ? new[] { 30L } : new long[0], new PointCarte(15000, 5000), etapes);

        void Servir(Func<Lecture<TerresDeLaCarte>> terres, Func<Lecture<GuerresLues>> guerres = null)
        {
            guerre.LecteurTerres = terres; guerre.LecteurGuerres = guerres ?? (() => Lecture<GuerresLues>.De(Guerres()));
            guerre.Pas(horloge); var fin = DateTime.UtcNow.AddSeconds(10); while (guerre.LectureEnVol && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5);
            Assert.That(guerre.LectureEnVol, Is.False, "lecture encore en vol"); guerre.Pas(horloge); horloge += CarteDeLaGuerre.PERIODE_S;
        }
        void Servir(TerresDeLaCarte terres, params ArmeeLue[] armees) => Servir(() => Lecture<TerresDeLaCarte>.De(terres), () => Lecture<GuerresLues>.De(Guerres(armees)));
        // La caméra témoin montre `demi` km de part et d'autre du centre sur un écran de 900 pixels de haut, et les noms s'y règlent.
        const int ECRAN_PX = 900;
        void Voir(float demi)
        {
            if (ecran == null) { ecran = new RenderTexture(1600, ECRAN_PX, 16); carte.camera.targetTexture = ecran; }
            carte.camera.orthographicSize = demi; guerre.SuivreLaVue();
        }
        // Ce que la légende montre : ses étiquettes, sinon son message ; rien quand elle est cachée. Et ce que l'infobulle du mode montré en dit.
        string Legende => !calques.Legende.Cadre.gameObject.activeSelf ? "" : calques.Legende.EchelleMontree != null ? string.Join(" · ", calques.Legende.Etiquettes.Select(e => e.text)) : calques.Legende.Message.text;
        string Dit => calques.Legende.BoutonDu(calques.Mode).Bulle.Phrase;
        const string A_LA_PLACE = ". La carte des pays se montre à la place.";
        void Peindre() => typeof(CalquesCarte).GetMethod("LateUpdate", BindingFlags.Instance | BindingFlags.NonPublic).Invoke(calques, null);
        Color32 Teinte(long id) => carte.TeinteDe(id).Value;
        static Color32 Depart => SocleInterface.Pigment(MaillageDeCarte.CouleurSansPuissance);
        Color32 DuPays(string pays) => guerre.CouleurDuPays(pays);

        [Test] public void La_terre_prend_la_teinte_de_son_pays_servi_et_la_change_avec_lui()
        {
            Peindre(); Assert.That(Legende, Is.EqualTo(CalquesCarte.PAYS_NON_LUS), "les pays pas encore lus ne se disent pas");
            Assert.That(new[] { Teinte(10), Teinte(20), Teinte(30) }, Is.All.EqualTo(Depart), "sans terres lues : la puissance relevée au dessin");
            var terrain = racine.transform.Find(CarteDessinee.TERRAIN).GetComponent<MeshRenderer>(); Material matiere = terrain.sharedMaterial;
            Servir(Terres(A, A, B)); Peindre();
            Assert.That((Teinte(10), Teinte(20), Teinte(30)), Is.EqualTo((DuPays(A), DuPays(A), DuPays(B))));
            Assert.That(DuPays(A), Is.Not.EqualTo(DuPays(B)), "deux pays de même teinte : échantillon vide");
            Assert.That(Legende, Is.Empty, "les pays se nomment sur la carte : aucune légende ne les répète"); Assert.That(Dit, Does.StartWith("Politique\nLe pays de chaque terre."));
            // La terre 30 est prise par le pays A : elle seule change de teinte.
            int version = guerre.Version; Servir(Terres(A, A, A, 7)); Assert.That(guerre.Version, Is.EqualTo(version + 1)); Peindre();
            Assert.That((Teinte(10), Teinte(20), Teinte(30)), Is.EqualTo((DuPays(A), DuPays(A), DuPays(A))));
            Assert.That(terrain.sharedMaterial, Is.SameAs(matiere), "une terre prise ne change pas le matériau du terrain"); Assert.That(racine.GetComponentsInChildren<MeshFilter>(true).Count(f => f.name == CarteDessinee.TERRAIN), Is.EqualTo(1));
            // Contre-épreuve : les mêmes pays relus ne recolorent rien.
            Servir(Terres(A, A, A, 8)); Assert.That(guerre.Version, Is.EqualTo(version + 1), "mêmes pays : pas de nouvelle version");
        }

        // Un pays garde sa couleur quand la carte se ferme puis se rouvre sur un monde qui a changé, et quand les terres manquent entre deux lectures. Les deux pays d'essai ont le même
        // pigment de départ : voisins, l'un d'eux en prend un autre ; séparés, une carte qui n'aurait rien gardé le lui rendrait.
        [Test] public void Un_pays_garde_sa_couleur_d_une_carte_a_l_autre()
        {
            string jumeau = Enumerable.Range(0, 200).Select(k => "pays-" + k).First(id => CouleursDesPays.Repli(id) == CouleursDesPays.Repli(A)); Assert.That(jumeau, Is.Not.EqualTo(A)); var pays = new[] { new PaysDeLaCarte(A, "Avalon"), new PaysDeLaCarte(jumeau, "Jumeau") };
            TerresDeLaCarte Monde(string p20, long jour) => new TerresDeLaCarte(jour - 1, new DateDuMonde(1400, jour), pays, new[] { new TerreLue(10, "m10", A), new TerreLue(20, "m20", p20), new TerreLue(30, "m30", jumeau) }); (Color32, Color32) Couleurs() => (guerre.CouleurDuPays(A), guerre.CouleurDuPays(jumeau));
            Servir(Monde(jumeau, 6)); var avant = Couleurs(); Assert.That(avant.Item1, Is.Not.EqualTo(avant.Item2), "échantillon vide : deux voisins de même couleur"); var gardees = guerre.Dernieres; Assert.That(gardees, Is.Not.Null);
            Servir(() => Lecture<TerresDeLaCarte>.Absent("muet")); Servir(Monde(null, 7)); Assert.That(Couleurs(), Is.EqualTo(avant), "les terres relues ont changé la couleur d'un pays");
            Fermer(); Monter(false); guerre.Dernieres = gardees; Servir(Monde(null, 8)); Assert.That(Couleurs(), Is.EqualTo(avant), "la carte rouverte a changé la couleur d'un pays");
            Fermer(); Monter(false); Servir(Monde(null, 8)); Assert.That(Couleurs(), Is.Not.EqualTo(avant), "contre-épreuve : sans les couleurs d'avant, rien ne change");
        }

        // Un lieu qui change seul de pays change la clé des terres : la version monte, et le terrain se retrace.
        [Test] public void Un_lieu_qui_change_seul_de_pays_fait_monter_la_version()
        {
            CouperLaTerre20();
            Servir(TerresPartagees(A, A, A, null)); int version = guerre.Version;
            Servir(TerresPartagees(A, A, A, B, 7)); Assert.That(guerre.Version, Is.EqualTo(version + 1), "un lieu pris par un autre pays n'a pas changé la version");
            Servir(TerresPartagees(A, A, A, B, 8)); Assert.That(guerre.Version, Is.EqualTo(version + 1), "mêmes lieux relus : pas de nouvelle version");
            Servir(TerresPartagees(A, A, A, null, 9)); Assert.That(guerre.Version, Is.EqualTo(version + 2), "un lieu rendu à son pays n'a pas changé la version");
        }

        // Un lieu d'un autre pays que sa terre prend la teinte et le pays du sien, dans chaque mode ; le bourg de la terre garde les siens.
        [Test] public void Un_lieu_d_un_autre_pays_prend_la_teinte_et_le_pays_du_sien_dans_chaque_mode()
        {
            CouperLaTerre20();
            Servir(TerresPartagees(A, A, A, B)); Peindre();
            Assert.That(DuPays(A), Is.Not.EqualTo(DuPays(B)), "deux pays de même teinte : échantillon vide");
            Assert.That((carte.PaysDuLieu(20, 0), carte.PaysDuLieu(20, 1)), Is.EqualTo((A, B)), "le lieu n'est pas rattaché au pays de autres_pays");
            Assert.That((Color32)carte.TeinteDuLieu(20, 0).Value, Is.EqualTo(DuPays(A)), "le bourg de la terre a perdu la teinte de son pays");
            Assert.That((Color32)carte.TeinteDuLieu(20, 1).Value, Is.EqualTo(DuPays(B)), "le lieu n'a pas la teinte de son pays");
            Assert.That((Teinte(10), Teinte(30)), Is.EqualTo((DuPays(A), DuPays(A))), "une terre voisine a changé de teinte");
            // Même en mode Population : chaque lieu prend la teinte de ses habitants servis, et garde son pays.
            var lieux = new LieuxLus(8, new DateDuMonde(1400, 9), 3, new[] { new CelluleServie(10, new[] { new LieuServi(0, 0, 100, null) }),
                new CelluleServie(20, new[] { new LieuServi(0, 9000, 50, 3), new LieuServi(1, 90, 50, 3) }), new CelluleServie(30, new[] { new LieuServi(0, 900, 100, 3) }) });
            var toileHabitants = new GameObject("Toile des habitants", typeof(Canvas));
            try
            {
                var habitants = racine.AddComponent<CalquesCarte>(); habitants.Initialiser(carte, toileHabitants.transform); habitants.Brancher(null, null, guerre);
                habitants.LecteurDesLieux = () => Lecture<LieuxLus>.De(lieux);
                habitants.Legende.BoutonDu(ModeDeCarte.Population).Clic.onClick.Invoke();
                Assert.That(habitants.Mode, Is.EqualTo(ModeDeCarte.Population));
                var peindre = typeof(CalquesCarte).GetMethod("LateUpdate", BindingFlags.Instance | BindingFlags.NonPublic); peindre.Invoke(habitants, null);
                var fin = DateTime.UtcNow.AddSeconds(10); while (habitants.LieuxEnVol && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5); peindre.Invoke(habitants, null);
                var lecture = new LectureDuMode(ModeDeCarte.Population, lieux, carte.Lue, guerre.Terres, null);
                Color32 bourg = lecture.Teinte(20, 0, A, guerre.CouleurDuPays(A)), lieu = lecture.Teinte(20, 1, B, guerre.CouleurDuPays(B));
                Assert.That((Color32)carte.TeinteDuLieu(20, 1).Value, Is.EqualTo(lieu), "le lieu n'a pas la teinte de ses habitants");
                Assert.That((Color32)carte.TeinteDuLieu(20, 0).Value, Is.EqualTo(bourg), "le bourg n'a pas la teinte de ses habitants");
                Assert.That(bourg, Is.Not.EqualTo(lieu), "échantillon vide : le bourg et le lieu de la terre 20 ont la même densité");
                Assert.That((carte.PaysDuLieu(20, 0), carte.PaysDuLieu(20, 1)), Is.EqualTo((A, B)), "le mode Population a perdu le pays du lieu");
                Assert.That((carte.LiseresMontres, LiseresDuTerrain), Is.EqualTo((false, 0f)), "en mode Population, le liseré teint encore les pays de leur couleur");
                Assert.That((carte.PaysMontres, ForceDesPays), Is.EqualTo((true, 1f)), "contre-épreuve : les frontières restent en mode Population");
            }
            finally { Object.DestroyImmediate(toileHabitants); }
        }

        // Le relief montre le terrain nu : la teinte de la classe servie de chaque terre, ni pigment, ni liseré, ni frontière,
        // ni nom de pays. Les terres restent à leur pays : rien ne se remesure, et la carte politique revient telle quelle.
        [Test] public void Le_relief_montre_le_terrain_nu_et_rend_la_carte_politique_intacte()
        {
            // Sans relief servi, le mode le dit, et la carte politique reste.
            Servir(Terres(A, A, B)); Peindre(); Choisir(ModeDeCarte.Relief);
            Assert.That(Legende, Is.EqualTo("Indisponible : relief non servi par la carte" + A_LA_PLACE)); Assert.That(Dit, Does.EndWith(Legende));
            Assert.That((Teinte(10), Teinte(30), carte.PaysMontres), Is.EqualTo((DuPays(A), DuPays(B), true)), "sans relief servi, la carte n'est plus la carte politique");
            Fermer(); Monter(false, "plaine", "montagne", "marais"); Servir(Terres(A, A, B)); Peindre(); Voir(30f);
            var places = new List<Rect>(); guerre.Ecriture.Reserver(carte.camera, places); Assert.That(places, Is.Not.Empty, "échantillon vide : aucun nom de pays lisible");
            Assert.That((ForceDesPays, carte.PaysMontres, guerre.NomsMontres), Is.EqualTo((1f, true, true)));
            Assert.That(carte.DistanceALaFrontiere(5.5f, .5f), Is.EqualTo(.5f).Within(.1f), "échantillon vide : aucune frontière entre Avalon et Brume"); int mesures = carte.MesuresDesFrontieres;
            Choisir(ModeDeCarte.Relief); var relief = SocleInterface.TeintesDuRelief;
            Assert.That((Teinte(10), Teinte(20), Teinte(30)), Is.EqualTo(((Color32)relief[1].teinte, (Color32)relief[3].teinte, (Color32)relief[0].teinte)), "le relief ne suit pas la classe servie");
            Assert.That(new[] { Teinte(10), Teinte(20), Teinte(30) }.Any(t => t.Equals(DuPays(A)) || t.Equals(DuPays(B))), Is.False, "une terre garde la teinte de son pays");
            Assert.That((ForceDesPays, carte.PaysMontres), Is.EqualTo((0f, false)), "les liserés et les frontières se voient encore");
            Assert.That((guerre.NomsMontres, guerre.Ecriture.Racine.gameObject.activeSelf), Is.EqualTo((false, false)), "les noms des pays se voient encore");
            places.Clear(); guerre.ReserverLesNoms(carte.camera, places); Assert.That(places, Is.Empty, "un nom de pays caché réserve encore ses lettres");
            Assert.That(carte.DistanceALaFrontiere(5.5f, .5f), Is.EqualTo(.5f).Within(.1f), "la frontière cachée a été effacée du champ");
            Assert.That((carte.PaysDe(30), carte.MesuresDesFrontieres), Is.EqualTo((B, mesures)), "le relief a changé le pays d'une terre ou remesuré les frontières");
            Assert.That(Legende, Is.EqualTo("marais · colline · haute montagne")); Assert.That(carte.TerreCouverte, Is.True, "de près, la teinte du relief ne se lit plus");
            // Retour à la carte politique : les pays, leurs frontières et leurs noms, sans rien remesurer.
            Choisir(ModeDeCarte.Politique);
            Assert.That((Teinte(10), Teinte(30), ForceDesPays, carte.PaysMontres, guerre.NomsMontres, guerre.Ecriture.Racine.gameObject.activeSelf), Is.EqualTo((DuPays(A), DuPays(B), 1f, true, true, true)));
            Assert.That((carte.LiseresMontres, LiseresDuTerrain), Is.EqualTo((true, 1f)), "la carte politique n'a pas retrouvé le liseré des pays"); Assert.That(carte.TerreCouverte, Is.False, "de près, la carte politique couvre encore la terre");
            Assert.That(carte.DistanceALaFrontiere(5.5f, .5f), Is.EqualTo(.5f).Within(.1f)); Assert.That(carte.MesuresDesFrontieres, Is.EqualTo(mesures)); Assert.That(Legende, Is.Empty);
        }

        // Le mode Guerres ne marque que les pays que les guerres servies nomment, et la terre qu'une armée assiège ; il suit chaque lecture des guerres.
        [Test] public void Le_mode_Guerres_ne_marque_que_les_pays_que_les_guerres_servies_nomment()
        {
            // Avalon (m10) attaque une maison sans terre : Brume reste en paix.
            Servir(() => Lecture<TerresDeLaCarte>.De(Terres(A, A, B)), () => Lecture<GuerresLues>.De(EnGuerre("m10", "maison-sans-terre"))); Choisir(ModeDeCarte.Guerres);
            Assert.That((Teinte(10), Teinte(20), Teinte(30)), Is.EqualTo((DuPays(A), DuPays(A), (Color32)BelligerantsDesPays.EN_PAIX)), "Brume, en paix, est marquée");
            Assert.That(Legende, Is.EqualTo("en guerre · en paix · assiégée")); Assert.That(Dit, Does.Contain("\nRelevé au : 6 janvier 1400"));
            // Contre-épreuve : Brume (m30) attaque Avalon ; les pays n'ont pas changé, la nouvelle guerre lue suffit à repeindre.
            int version = guerre.Version; Servir(() => Lecture<TerresDeLaCarte>.De(Terres(A, A, B)), () => Lecture<GuerresLues>.De(EnGuerre("m30", "m10"))); Peindre();
            Assert.That(guerre.Version, Is.EqualTo(version), "échantillon faussé : les pays ont changé"); Assert.That(Teinte(30), Is.EqualTo(DuPays(B)), "la guerre servie de plus ne marque pas Brume");
            // L'armée d'Avalon assiège la terre 30 : elle prend la teinte du siège, que la légende nomme.
            Servir(() => Lecture<TerresDeLaCarte>.De(Terres(A, A, B)), () => Lecture<GuerresLues>.De(EnGuerre("m10", "m30", 30))); Peindre();
            Assert.That((Teinte(10), Teinte(30)), Is.EqualTo((DuPays(A), (Color32)BelligerantsDesPays.ASSIEGEE))); Assert.That(calques.Legende.EchelleMontree.Teintes[2], Is.EqualTo(BelligerantsDesPays.ASSIEGEE), "l'échelle ne montre pas la teinte du siège");
            Assert.That(Dit, Does.Contain("\nAvalon : contre Brume\n").And.Contain("\nTerres assiégées : 1\n"));
        }

        // Un mode dont la donnée manque le dit dans sa légende, et la carte politique se montre à sa place.
        [Test] public void Un_mode_sans_sa_donnee_le_dit_et_montre_la_carte_politique()
        {
            Servir(Terres(A, A, B)); Choisir(ModeDeCarte.Vivres); // les lieux ne sont pas servis
            Assert.That(Legende, Is.EqualTo("Indisponible : lieux : service coupé" + A_LA_PLACE));
            Assert.That((Teinte(10), Teinte(30)), Is.EqualTo((DuPays(A), DuPays(B))));
            Choisir(ModeDeCarte.Population); Assert.That(Legende, Is.EqualTo("Indisponible : lieux : service coupé" + A_LA_PLACE));
            Servir(() => Lecture<TerresDeLaCarte>.De(Terres(A, A, B)), () => Lecture<GuerresLues>.Absent("délai dépassé")); Choisir(ModeDeCarte.Guerres);
            Assert.That(Legende, Is.EqualTo("Indisponible : délai dépassé" + A_LA_PLACE));
            Assert.That((Teinte(10), Teinte(30)), Is.EqualTo((DuPays(A), DuPays(B))), "sans guerres lues, la carte n'est plus la carte politique");
            // Contre-épreuve : les guerres lues, le mode se peint.
            Servir(() => Lecture<TerresDeLaCarte>.De(Terres(A, A, B)), () => Lecture<GuerresLues>.De(EnGuerre("m10", "maison-sans-terre"))); Peindre();
            Assert.That(Teinte(30), Is.EqualTo((Color32)BelligerantsDesPays.EN_PAIX));
        }

        [Test] public void Une_frontiere_entre_deux_pays_aucune_dans_un_meme_pays()
        {
            float loin = TerrainDeCarte.PORTEE_DES_FRONTIERES_KM;
            Servir(Terres(A, A, B)); Peindre();
            // Le côté commun de 20 et 30 (x = 5), compté depuis chacune des deux ; le côté commun de 10 et 20 est dans le même pays.
            // Le terrain trace la frontière : la distance qu'il en donne est celle de ce côté, lue au centre d'un texel d'un km.
            Assert.That(guerre.CotesDeFrontiere, Is.EqualTo(2)); Assert.That((carte.PaysDe(10), carte.PaysDe(20), carte.PaysDe(30)), Is.EqualTo((A, A, B)));
            Assert.That(carte.DistanceALaFrontiere(4.5f, .5f), Is.EqualTo(.5f).Within(.1f)); Assert.That(carte.DistanceALaFrontiere(5.5f, .5f), Is.EqualTo(.5f).Within(.1f));
            Assert.That(carte.DistanceALaFrontiere(-4.5f, .5f), Is.EqualTo(9.5f).Within(.1f), "une frontière sur le côté de 10 et 20, dans le même pays");
            Servir(Terres(A, A, A)); Peindre(); Assert.That(guerre.CotesDeFrontiere, Is.Zero, "contre-épreuve : un seul pays, aucune frontière"); Assert.That(carte.DistanceALaFrontiere(4.5f, .5f), Is.EqualTo(loin));
            Servir(Terres(A, B, B)); Peindre(); Assert.That(guerre.CotesDeFrontiere, Is.EqualTo(2));
            Assert.That(carte.DistanceALaFrontiere(-4.5f, .5f), Is.EqualTo(.5f).Within(.1f), "la frontière n'a pas suivi la terre prise"); Assert.That(carte.DistanceALaFrontiere(-5.5f, .5f), Is.EqualTo(.5f).Within(.1f));
            Assert.That(carte.DistanceALaFrontiere(4.5f, .5f), Is.EqualTo(9.5f).Within(.1f), "l'ancienne frontière est restée");
            Assert.That(racine.transform.Find("Frontières des pays"), Is.Null, "la guerre pose encore un tracé de frontières au-dessus du terrain");
        }

        // Un nom n'est plus un texte droit posé au centre d'une terre : il est couché sur le grand axe du territoire de
        // son pays, à la taille de son étendue. Le cas juge donc son tracé, son corps et ses lettres, plus la place d'un texte.
        [Test] public void Un_nom_par_pays_couche_sur_sa_terre_a_la_taille_de_son_etendue()
        {
            Servir(Terres(A, A, B)); var noms = guerre.NomsDesPays;
            Assert.That(noms.Select(n => n.Texte), Is.EquivalentTo(new[] { "Avalon", "Brume" }));
            NomCourbe avalon = noms.Single(n => n.Texte == "Avalon"), brume = noms.Single(n => n.Texte == "Brume");
            Assert.That((avalon.Pays, brume.Pays, avalon.Ecrit), Is.EqualTo((A, B, "AVALON")));
            // Avalon tient les terres 10 et 20 (x de -15 à 5 km), Brume la terre 30 (x de 5 à 15 km).
            Assert.That((avalon.Trace.Centre - new Vector2(-5, 0)).magnitude < .1f && (brume.Trace.Centre - new Vector2(10, 0)).magnitude < .1f, Is.True, avalon.Trace.Centre + " / " + brume.Trace.Centre);
            Assert.That(avalon.Trace.Axe.x, Is.EqualTo(1f).Within(1e-3f), "le nom n'est pas couché sur le grand axe de ses deux terres");
            Assert.That(avalon.Corps, Is.GreaterThan(1.3f * brume.Corps), "le nom du pays le plus étendu n'est pas écrit plus grand");
            Assert.That(guerre.Ecriture.Police, Is.SameAs(SocleInterface.Police(titre: true)), "les noms ne sont pas dans la police du socle");
            Color encre = SocleInterface.Couleur("encre"); encre.a = NomsCourbes.FORCE;
            Assert.That((Color32)guerre.Ecriture.Encre.GetColor("_Teinte"), Is.EqualTo((Color32)encre), "les noms ne sont pas à l'encre du socle");
            Assert.That((Color32)guerre.Ecriture.MatiereDuHalo.GetColor("_Teinte"), Is.EqualTo((Color32)SocleInterface.Couleur("papier")), "le halo des noms n'est pas au papier du socle");
            // Vus d'assez près pour se lire : un carré par lettre, tous sur la terre du pays, juste au-dessus du terrain.
            Voir(30f);
            Assert.That((avalon.Opacite, brume.Opacite), Is.EqualTo((1f, 1f))); Assert.That(avalon.Rendu.enabled && brume.Rendu.enabled, Is.True);
            Assert.That((avalon.Maillage.vertexCount, brume.Maillage.vertexCount), Is.EqualTo((4 * 6, 4 * 5)), "un carré par lettre");
            Bounds boite = avalon.Maillage.bounds;
            Assert.That(boite.min.x >= -15f && boite.max.x <= 5f && boite.min.z >= -5f && boite.max.z <= 5f, Is.True, "le nom déborde de sa terre : " + boite);
            Assert.That(avalon.Maillage.vertices.All(p => Mathf.Abs(p.y - carte.SurLeSol(p.x, p.z, NomsCourbes.HAUTEUR).y) < 1e-4f), Is.True, "une lettre n'est pas posée sur le sol");
            Assert.That(avalon.Maillage.colors32.All(c => c.a == 255), Is.True, "un nom lisible n'est pas à pleine encre");
            // Le halo d'abord, l'encre ensuite, sur le même maillage ; deux noms partagent leurs matériaux.
            Assert.That(avalon.Rendu.sharedMaterials, Is.EqualTo(new[] { guerre.Ecriture.MatiereDuHalo, guerre.Ecriture.Encre })); Assert.That(brume.Rendu.sharedMaterials, Is.EqualTo(avalon.Rendu.sharedMaterials));
            Assert.That(guerre.Ecriture.MatiereDuHalo.renderQueue, Is.LessThan(guerre.Ecriture.Encre.renderQueue), "le halo se dessine après l'encre");
            Assert.That((avalon.Maillage.subMeshCount, guerre.Ecriture.MatiereDuHalo.GetFloat("_Halo"), guerre.Ecriture.Encre.GetFloat("_Halo")), Is.EqualTo((2, 1f, 0f)));
            Assert.That(avalon.Maillage.GetTriangles(0), Is.EqualTo(avalon.Maillage.GetTriangles(1)), "le halo et l'encre ne dessinent pas les mêmes carrés");
            // La terre 30 est prise par Avalon : Brume perd son nom, celui d'Avalon s'étend sur les trois terres et grandit.
            float avant = avalon.Corps; Servir(Terres(A, A, A)); Voir(30f);
            Assert.That(guerre.NomsDesPays.Select(n => n.Texte), Is.EqualTo(new[] { "Avalon" }), "le pays qui n'a plus de terre garde son nom");
            NomCourbe etendu = guerre.NomsDesPays.Single();
            Assert.That(etendu.Trace.Centre.x, Is.EqualTo(0f).Within(.1f), "le nom n'a pas suivi la conquête"); Assert.That(etendu.Corps, Is.GreaterThan(1.1f * avant), "le nom n'a pas grandi avec le pays");
            Assert.That(etendu.Maillage.bounds.max.x, Is.GreaterThan(5f), "le nom ne s'étend pas sur la terre prise");
            Assert.That(racine.GetComponentsInChildren<MeshFilter>(true).Count(f => f.name.StartsWith("Pays ")), Is.EqualTo(1), "un nom d'avant reste dessiné");
            // Contre-épreuve : les mêmes pays relus ne récrivent rien.
            Servir(Terres(A, A, A, 8)); Assert.That(guerre.NomsDesPays.Single(), Is.SameAs(etendu), "mêmes pays : le nom est récrit");
        }

        // Le pays servi garde son nom ; sa maison, quand elle en porte un autre, s'écrit en petit sous lui. La légende et les teintes n'en changent pas.
        [Test] public void La_maison_s_ecrit_sous_le_pays_qui_porte_un_autre_nom()
        {
            var terres = new TerresDeLaCarte(5, new DateDuMonde(1400, 6), new[] { new PaysDeLaCarte(A, "Bohême", new IdentiteDeMaison("grande-9", "Luxembourg")), new PaysDeLaCarte(B, "Brume", new IdentiteDeMaison(B, "Brume")) },
                new[] { new TerreLue(10, "m10", A, "grande-9"), new TerreLue(20, "m20", A, "grande-9"), new TerreLue(30, "m30", B, B) });
            Servir(terres); Peindre();
            Assert.That(guerre.NomsDesPays.Select(n => n.Texte), Is.EquivalentTo(new[] { "Bohême", "Brume" }), "les noms des pays ne sont plus ceux servis");
            NomCourbe boheme = guerre.NomsDesPays.Single(n => n.Texte == "Bohême"), brume = guerre.NomsDesPays.Single(n => n.Texte == "Brume");
            Assert.That(boheme.Maison?.Texte, Is.EqualTo("Luxembourg")); Assert.That(brume.Maison, Is.Null, "un pays qui est sa propre maison l'écrit deux fois");
            Assert.That(boheme.Maison.Corps, Is.LessThan(boheme.Corps)); Assert.That(boheme.Maison.Compose.Lettres.Max(l => l.Point.y), Is.LessThan(boheme.Compose.Lettres.Min(l => l.Point.y)), "la maison n'est pas au sud du nom");
            Assert.That((Teinte(10), Teinte(30)), Is.EqualTo((DuPays(A), DuPays(B))), "la maison change la teinte du pays");
            Assert.That(Legende, Is.Empty);
            // Une autre maison pour le même pays récrit sa seconde ligne.
            int version = guerre.Version;
            Servir(new TerresDeLaCarte(6, new DateDuMonde(1400, 7), new[] { new PaysDeLaCarte(A, "Bohême", new IdentiteDeMaison("grande-29", "Wittelsbach")), new PaysDeLaCarte(B, "Brume", new IdentiteDeMaison(B, "Brume")) }, terres.Terres));
            Assert.That(guerre.Version, Is.EqualTo(version + 1)); Assert.That(guerre.NomsDesPays.Single(n => n.Texte == "Bohême").Maison.Texte, Is.EqualTo("Wittelsbach"));
        }

        // Brume, vassale d'Avalon, en porte la teinte plus claire ; toutes deux membres du Saint-Empire, elles en partagent le liseré, sur la carte comme dans la légende.
        [Test] public void Un_vassal_porte_la_teinte_de_son_suzerain_et_un_ensemble_son_lisere()
        {
            var terres = new TerresDeLaCarte(5, new DateDuMonde(1400, 6), new[] { new PaysDeLaCarte(A, "Avalon", null, null, "Saint-Empire"), new PaysDeLaCarte(B, "Brume", null, A, "Saint-Empire") },
                new[] { new TerreLue(10, "m10", A), new TerreLue(20, "m20", A), new TerreLue(30, "m30", B) });
            Servir(terres); Peindre();
            Color avalon = guerre.CouleurDuPays(A), brume = guerre.CouleurDuPays(B);
            Color.RGBToHSV(avalon, out float ha, out _, out float va); Color.RGBToHSV(brume, out float hb, out _, out float vb);
            Assert.That(Mathf.Min(Mathf.Abs(ha - hb), 1f - Mathf.Abs(ha - hb)) * 360f, Is.LessThan(3f), "la vassale n'a pas la teinte de sa suzeraine"); Assert.That(vb, Is.GreaterThan(va), "la vassale n'est pas plus claire que sa suzeraine");
            Assert.That((Teinte(10), Teinte(30)), Is.EqualTo(((Color32)avalon, (Color32)brume)), "la carte ne peint pas les couleurs des pays");
            Color or = SocleInterface.LisereDeLEnsemble("Saint-Empire");
            Assert.That(((Color32)guerre.LisereDuPays(A), (Color32)guerre.LisereDuPays(B)), Is.EqualTo(((Color32)or, (Color32)or)), "les membres de l'ensemble n'en ont pas le liseré");
            Assert.That(Dit, Does.Contain("\nLiseré " + SocleInterface.MotDuLisere("Saint-Empire") + " : Saint-Empire"));
            // Contre-épreuve : sans suzerain ni ensemble, les deux pays voisins ont deux teintes et deux liserés à eux.
            Servir(new TerresDeLaCarte(6, new DateDuMonde(1400, 7), new[] { new PaysDeLaCarte(A, "Avalon"), new PaysDeLaCarte(B, "Brume") }, terres.Terres)); Peindre();
            Assert.That(CouleursDesPays.Ecart(guerre.CouleurDuPays(A), guerre.CouleurDuPays(B)), Is.GreaterThanOrEqualTo(CouleursDesPays.ECART_MIN));
            Assert.That((Color32)guerre.LisereDuPays(A), Is.Not.EqualTo((Color32)or));
        }

        [Test] public void Un_nom_se_cache_de_trop_loin_et_s_efface_de_trop_pres()
        {
            float lisible = NomsCourbes.LISIBLE_PX, proche = NomsCourbes.PROCHE * ECRAN_PX, disparu = NomsCourbes.DISPARU * ECRAN_PX;
            Assert.That(lisible, Is.LessThan(proche), "échantillon vide : aucune taille où un nom se lit");
            Assert.That(NomsCourbes.Opacite(lisible - NomsCourbes.FONDU_PX, ECRAN_PX), Is.Zero, "un nom trop petit pour se lire se montre");
            Assert.That(NomsCourbes.Opacite(lisible, ECRAN_PX), Is.EqualTo(1f)); Assert.That(NomsCourbes.Opacite(proche, ECRAN_PX), Is.EqualTo(1f), "un nom lisible n'est pas à pleine encre");
            Assert.That(NomsCourbes.Opacite((proche + disparu) / 2f, ECRAN_PX), Is.EqualTo(.5f).Within(.01f)); Assert.That(NomsCourbes.Opacite(disparu, ECRAN_PX), Is.Zero, "un nom qui remplit la vue ne s'efface pas");
            Assert.That((NomsCourbes.TaillePour(9f), NomsCourbes.TaillePour(33f), NomsCourbes.TaillePour(500f)), Is.EqualTo((12, 48, 128)));
            Servir(Terres(A, A, B)); NomCourbe avalon = guerre.NomsDesPays.Single(n => n.Texte == "Avalon");
            float PxPour(float demi) => avalon.Corps * ECRAN_PX / (2f * demi);
            // À mi-distance le nom se lit ; ses lettres sont tirées de la police à la taille de l'écran.
            Voir(25f); Assert.That(guerre.Ecriture.CorpsALEcran(carte.camera, avalon), Is.EqualTo(PxPour(25f)).Within(.5f));
            Assert.That((avalon.Opacite, avalon.Rendu.enabled, avalon.Taille), Is.EqualTo((1f, true, NomsCourbes.TaillePour(PxPour(25f)))));
            // De très loin il ne se lirait plus : il se cache. De très près il remplirait la vue : il s'efface.
            Voir(2000f); Assert.That(PxPour(2000f), Is.LessThan(lisible - NomsCourbes.FONDU_PX)); Assert.That((avalon.Opacite, avalon.Rendu.enabled), Is.EqualTo((0f, false)), "le nom illisible reste montré");
            Voir(4f); Assert.That(PxPour(4f), Is.GreaterThan(disparu)); Assert.That((avalon.Opacite, avalon.Rendu.enabled), Is.EqualTo((0f, false)), "le nom reste devant une vue rapprochée");
            // Entre les deux il pâlit, et son encre avec lui ; puis il revient quand la vue recule.
            float demi = avalon.Corps * ECRAN_PX / (proche + disparu); Voir(demi);
            Assert.That(avalon.Opacite, Is.EqualTo(.5f).Within(.02f)); Assert.That(avalon.Rendu.enabled, Is.True);
            Assert.That(avalon.Maillage.colors32.All(c => c.a == Mathf.RoundToInt(255f * avalon.Opacite)), Is.True, "l'encre ne pâlit pas avec le nom");
            Voir(60f); Assert.That((avalon.Opacite, avalon.Rendu.enabled, avalon.Taille), Is.EqualTo((1f, true, NomsCourbes.TaillePour(PxPour(60f)))), "le nom ne revient pas quand la vue recule");
            Assert.That(NomsCourbes.TaillePour(PxPour(60f)), Is.LessThan(NomsCourbes.TaillePour(PxPour(25f))), "échantillon vide : la même taille de lettres aux deux distances");
            Assert.That(avalon.Maillage.vertexCount, Is.EqualTo(4 * 6));
            // Le halo est fort sous un petit nom, léger sous un grand, et suit la vue comme l'opacité.
            Assert.That((NomsCourbes.ForceDuHalo(NomsCourbes.PETIT_PX), NomsCourbes.ForceDuHalo(NomsCourbes.GRAND_PX)), Is.EqualTo((NomsCourbes.HALO_PETIT, NomsCourbes.HALO_GRAND)));
            Assert.That(avalon.Halo, Is.EqualTo(NomsCourbes.ForceDuHalo(PxPour(60f))).Within(.01f)); Assert.That(avalon.Maillage.colors32.All(c => c.r == Mathf.RoundToInt(255f * avalon.Halo)), Is.True, "le halo ne suit pas la vue");
        }

        // La police est dynamique : quand son atlas est refait, les lettres y changent de place, et un nom qui garderait
        // ses anciens carrés montrerait des morceaux d'autres lettres.
        [Test] public void Les_noms_se_remaillent_quand_l_atlas_de_la_police_est_refait()
        {
            Servir(Terres(A, A, B)); NomCourbe avalon = guerre.NomsDesPays.Single(n => n.Texte == "Avalon"); Voir(30f);
            Font police = guerre.Ecriture.Police; int refaits = 0; Action<Font> compter = f => { if (f == police) refaits++; };
            Vector2 Milieu(int lettre) { var uv = new List<Vector2>(); avalon.Maillage.GetUVs(0, uv); return (uv[4 * lettre] + uv[4 * lettre + 1] + uv[4 * lettre + 2] + uv[4 * lettre + 3]) / 4f; }
            Vector2 avant = Milieu(0);
            Font.textureRebuilt += compter;
            try
            {
                // Des centaines de lettres jamais demandées, en grand : l'atlas ne peut les loger sans se refaire.
                var lettres = new System.Text.StringBuilder(); for (char c = (char)0x100; c < 0x100 + 400; c++) lettres.Append(c);
                for (int taille = 150; taille <= 500 && refaits == 0; taille += 50) police.RequestCharactersInTexture(lettres.ToString(), taille);
            }
            finally { Font.textureRebuilt -= compter; }
            Assert.That(refaits, Is.GreaterThan(0), "échantillon vide : l'atlas de la police n'a pas été refait");
            guerre.SuivreLaVue();
            Assert.That(guerre.Ecriture.Encre.mainTexture, Is.SameAs(police.material.mainTexture)); Assert.That(guerre.Ecriture.MatiereDuHalo.mainTexture, Is.SameAs(police.material.mainTexture));
            Assert.That(avalon.Maillage.vertexCount, Is.EqualTo(4 * 6), "une lettre s'est perdue quand l'atlas a été refait");
            for (int i = 0; i < 6; i++)
            {
                Assert.That(police.GetCharacterInfo(avalon.Ecrit[i], out CharacterInfo lettre, avalon.Taille), Is.True, "la lettre " + avalon.Ecrit[i] + " n'est plus dans l'atlas");
                Assert.That((Milieu(i) - (lettre.uvBottomLeft + lettre.uvTopRight) / 2f).magnitude, Is.LessThan(1e-4f), "la lettre " + avalon.Ecrit[i] + " ne lit pas sa place dans l'atlas refait");
            }
            Assert.That((Milieu(0) - avant).magnitude, Is.GreaterThan(1e-4f), "échantillon vide : la première lettre n'a pas changé de place dans l'atlas");
        }

        // Un nom de ville ne se lit pas sur un texte couché sur la carte, à une taille en km : sous une caméra en perspective
        // il se lit sur une étiquette d'écran, au même corps quelle que soit la distance.
        [Test] public void Une_etiquette_se_lit_a_l_ecran_au_meme_corps_a_toute_distance()
        {
            Camera camera = carte.camera; ecran = new RenderTexture(1600, ECRAN_PX, 16); camera.targetTexture = ecran; camera.orthographic = false; camera.fieldOfView = 30f; camera.nearClipPlane = 1f; camera.farClipPlane = 5000f;
            camera.transform.position = new Vector3(0, 100, -60); camera.transform.LookAt(Vector3.zero, Vector3.forward);
            // Le premier passage rend leurs noms aux pays : on les cache ensuite, ils réserveraient la place de la ville.
            Servir(Terres(A, A, B)); TextMesh nom = Ville("Avalonne", new Vector3(0f, CarteDessinee.HAUTEUR_NOM, 0f)); Peindre(); guerre.MontrerLesNoms(false); Peindre();
            MeshRenderer pose = nom.GetComponent<MeshRenderer>(); UnityEngine.UI.Text lue = calques.EtiquetteDe(nom);
            Assert.That(lue, Is.Not.Null, "la ville n'a pas d'étiquette"); int points = Mathf.RoundToInt(CalquesCarte.CORPS_DE_VILLE_PX * ECRAN_PX / CalquesCarte.ECRAN_DE_REFERENCE_PX);
            Assert.That((lue.text, lue.enabled, lue.fontSize, lue.font), Is.EqualTo((nom.text, true, points, SocleInterface.Police(titre: true))));
            Assert.That((Color32)lue.color, Is.EqualTo((Color32)SocleInterface.Couleur("encre"))); Color papier = SocleInterface.Couleur("papier"); papier.a = CalquesCarte.FORCE_DU_PAPIER;
            Assert.That((Color32)lue.GetComponent<UnityEngine.UI.Outline>().effectColor, Is.EqualTo((Color32)papier), "l'étiquette n'a pas son liseré au papier du socle");
            Assert.That((pose.forceRenderingOff, pose.enabled), Is.EqualTo((true, true)), "le texte posé se dessine encore, ou ne dit plus qu'il est montré");
            Canvas toile = lue.GetComponentInParent<Canvas>(); Assert.That((toile.transform.parent.name, toile.renderMode, toile.worldCamera), Is.EqualTo((CalquesCarte.ETIQUETTES, RenderMode.ScreenSpaceCamera, camera)), "les étiquettes ne sont pas sur la caméra de la carte");
            Assert.That(toile.transform.parent.parent, Is.SameAs(racine.transform)); Assert.That(toile.transform.parent.GetComponent<Canvas>(), Is.Null, "la toile des étiquettes est un enfant direct de la carte : le cabinet l'éteindrait");
            // L'étiquette est centrée sur le point de l'écran où le texte posé se trouve, d'où que la caméra regarde, au même corps.
            foreach (var (place, vise) in new[] { (new Vector3(0, 100, -60), Vector3.zero), (new Vector3(40, 400, -300), new Vector3(10, 0, 20)), (new Vector3(-5, 30, -25), new Vector3(3, 1, -2)) })
            {
                camera.transform.position = place; camera.transform.LookAt(vise, Vector3.forward); Peindre();
                Vector2 attendu = camera.WorldToScreenPoint(nom.transform.position);
                Assert.That((lue.rectTransform.anchoredPosition - attendu).magnitude, Is.LessThan(0.5f), "l'étiquette n'est pas sur son texte, depuis " + place);
                Assert.That((lue.fontSize, lue.enabled), Is.EqualTo((points, true)), "le corps de l'étiquette change avec la distance, depuis " + place);
            }
            // Derrière la caméra, rien ne se montre.
            camera.transform.position = new Vector3(0f, -50f, 0f); camera.transform.rotation = Quaternion.Euler(90, 0, 0); Peindre();
            Assert.That((lue.enabled, pose.enabled), Is.EqualTo((false, false)), "une étiquette derrière la caméra se montre");
            // Une ville retirée emporte son étiquette.
            camera.transform.position = new Vector3(0, 100, -60); camera.transform.LookAt(Vector3.zero, Vector3.forward);
            Object.DestroyImmediate(nom.gameObject); Peindre(); Assert.That(toile.GetComponentsInChildren<UnityEngine.UI.Text>(true), Is.Empty, "l'étiquette d'une ville retirée reste à l'écran");
        }

        // Une armée se lit à sa plaque : la couleur de son pays, le signe de ce qu'elle fait et le nombre de ses hommes, à la même taille à toute distance.
        [Test] public void La_plaque_d_une_armee_dit_son_pays_ce_qu_elle_fait_et_son_nombre()
        {
            Camera camera = carte.camera; ecran = new RenderTexture(1600, ECRAN_PX, 16); camera.targetTexture = ecran; camera.orthographic = false; camera.fieldOfView = 30f; camera.nearClipPlane = 1f; camera.farClipPlane = 5000f;
            Servir(Terres(A, A, B), Armee(null, new PointCarte(25000, 5000))); PlaqueDArmee plaque = null; var signes = new List<Texture>();
            int points = Mathf.RoundToInt(CalquesCarte.CORPS_DE_NOMBRE_PX * ECRAN_PX / CalquesCarte.ECRAN_DE_REFERENCE_PX); float haut = PlaqueDArmee.HAUTEUR * ECRAN_PX / CalquesCarte.ECRAN_DE_REFERENCE_PX;
            foreach (float loin in new[] { 100f, 400f, 900f })
            {
                camera.transform.position = new Vector3(0, loin, -loin * .6f); camera.transform.LookAt(Vector3.zero, Vector3.forward); Peindre(); Peindre(); plaque = calques.PlaqueDe(0); Assert.That(plaque, Is.Not.Null, "l'armée n'a pas de plaque, de " + loin + " km");
                Assert.That((plaque.Nombre.text, plaque.Nombre.fontSize), Is.EqualTo(("1 200", points))); Assert.That(plaque.Cadre.sizeDelta.y, Is.EqualTo(haut).Within(.01f), "la plaque change de taille avec la distance"); Assert.That(plaque.Cadre.sizeDelta.x, Is.GreaterThan(plaque.Nombre.preferredWidth + PlaqueDArmee.SIGNE));
                Vector2 point = camera.WorldToScreenPoint(guerre.NombresDesArmees.Single().transform.position), pied = camera.WorldToScreenPoint(racine.transform.Find(CarteDeLaGuerre.ARMEES + "/Armée 0").position); Assert.That((plaque.Cadre.anchoredPosition - point).magnitude, Is.LessThan(.5f), "la plaque n'est pas sur son point");
                Assert.That(point.y, Is.GreaterThan(pied.y), "la plaque n'est pas au nord de l'armée : elle cache le nom du bourg"); Assert.That(guerre.Plaques[0].Contains(point), Is.True); Assert.That(guerre.ArmeeSous(camera, point), Is.EqualTo(0L), "un clic sur la plaque ne prend pas l'armée");
            }
            Assert.That((Color32)plaque.Cadre.Find("Pays").GetComponent<UnityEngine.UI.Image>().color, Is.EqualTo((Color32)guerre.CouleurDuPays(A)), "la plaque n'a pas la couleur de son pays"); Assert.That(plaque.Cadre.Find("Écu").GetComponent<UnityEngine.UI.RawImage>().texture, Is.SameAs(Blasons.De(null, A, guerre.CouleurDuPays(A))), "la plaque n'a pas l'écu de son pays"); Texture Signe() => plaque.Cadre.GetComponentInChildren<UnityEngine.UI.RawImage>().texture; signes.Add(Signe());
            // L'armée tenue est cerclée, comme celle sous la souris ; les autres non.
            Sprite Fond() => plaque.Cadre.GetComponent<UnityEngine.UI.Image>().sprite; Sprite ordinaire = Fond(); guerre.Tenue = 0; Peindre(); Assert.That(Fond(), Is.Not.SameAs(ordinaire), "l'armée tenue ne se distingue pas"); guerre.Tenue = 1; Peindre(); Assert.That(Fond(), Is.SameAs(ordinaire)); guerre.SousLaSouris = 0; Peindre(); Assert.That(Fond(), Is.Not.SameAs(ordinaire), "l'armée sous la souris ne se distingue pas"); guerre.SousLaSouris = null; Peindre(); Assert.That(Fond(), Is.SameAs(ordinaire));
            // Au siège puis au camp, un autre signe.
            Servir(Terres(A, A, B), Armee(30)); Peindre(); signes.Add(Signe()); Servir(Terres(A, A, B), new ArmeeLue(0, "m10", 20, 0, 1200, 500, null, null, new long[0], new PointCarte(15000, 5000), new PointCarte[0])); Peindre(); signes.Add(Signe()); Assert.That(signes.Distinct().Count(), Is.EqualTo(3), "le même signe en marche, au siège et au camp");
            // Deux armées au même endroit : deux plaques, l'une au-dessus de l'autre.
            ArmeeLue Autre(long id) => new ArmeeLue(id, "m10", 20, 0, 1200 + id, 500, null, null, new long[0], new PointCarte(15000, 5000), new PointCarte[0]); Servir(Terres(A, A, B), Autre(0), Autre(1)); Peindre(); Assert.That(guerre.Plaques, Has.Count.EqualTo(2)); Assert.That(guerre.Plaques[0].Overlaps(guerre.Plaques[1]), Is.False, "deux plaques se recouvrent");
            // Derrière la caméra, aucune plaque ; l'armée partie emporte la sienne.
            camera.transform.SetPositionAndRotation(new Vector3(0f, -50f, 0f), Quaternion.Euler(90, 0, 0)); Peindre(); Assert.That(calques.PlaqueDe(0), Is.Null); Assert.That(guerre.Plaques, Is.Empty); camera.transform.position = new Vector3(0, 100, -60); camera.transform.LookAt(Vector3.zero, Vector3.forward);
            Peindre(); Assert.That(calques.PlaqueDe(1), Is.Not.Null, "échantillon vide : la plaque ne revient pas"); Servir(Terres(A, A, B)); Peindre(); Assert.That(racine.GetComponentsInChildren<UnityEngine.UI.Text>(false), Is.Empty, "la plaque d'une armée partie reste à l'écran");
        }

        // Une route part du bord de l'armée, s'arrête au bord du signe de son but, garde sa largeur à l'écran et suit le sol ; son trait est de la couleur donnée, son bord à l'encre, sa pointe au bout.
        void JugerLaRoute(RouteDeCarte route, PointCarte[] par, Color teinte, float largeurPx, float hauteur)
        {
            float km = FormesDeCarte.KmParPixel(carte.camera, carte.PositionSurLaCarte(par[0], 0f).Value); Vector2 Sol(PointCarte p) { var ici = carte.PositionSurLaCarte(p, 0f).Value; return new Vector2(ici.x, ici.z); } var points = par.Select(Sol).ToArray();
            Assert.That(route.Longueur, Is.EqualTo(points.Zip(points.Skip(1), Vector2.Distance).Sum()).Within(1e-3f), "la route ne passe pas par ses étapes"); Assert.That((route.Point(0f) - points[0]).magnitude + (route.Point(route.Longueur) - points[points.Length - 1]).magnitude, Is.LessThan(1e-3f), "elle ne va pas de l'armée à son but");
            Assert.That(route.Debut, Is.EqualTo(Mathf.Max(CarteDeLaGuerre.DEPART_PX * km, DemiLargeurDuDessin(out _))).Within(1e-2f), "elle ne part pas du bord de l'armée"); Assert.That(route.Fin, Is.EqualTo(route.Longueur - CarteDeLaGuerre.RETRAIT_PX * km).Within(1e-3f), "elle ne s'arrête pas au bord du signe de son but"); Assert.That(route.Largeur, Is.EqualTo(largeurPx * km).Within(1e-3f), "sa largeur ne suit pas l'écran");
            var rendu = route.Objet.GetComponent<MeshRenderer>(); Assert.That((rendu.enabled, (Color32)rendu.sharedMaterial.color, rendu.sharedMaterial.shader.name), Is.EqualTo((true, (Color32)teinte, FormesDeCarte.SHADER)));
            Vector3[] sommets = route.Maillage.vertices; Color32[] couleurs = route.Maillage.colors32; Assert.That(sommets, Is.Not.Empty); int dedans = 0, bords = 0; float pointe = RouteDeCarte.DEMI_POINTE * route.Largeur;
            Vector2 but = route.Point(route.Fin), avant = (route.Point(route.Longueur) - route.Point(route.Longueur - .5f)).normalized; float bout = float.NegativeInfinity;
            for (int i = 0; i < sommets.Length; i++)
            {
                Vector3 p = sommets[i] + route.Objet.parent.localPosition; Assert.That(p.y, Is.EqualTo(carte.SurLeSol(p.x, p.z, hauteur).y).Within(1e-3f), "le coin " + i + " n'est pas sur le sol"); if (couleurs[i].a < 128) { bords++; Assert.That((couleurs[i].r, couleurs[i].g, couleurs[i].b), Is.EqualTo((((Color32)SocleInterface.Couleur("encre")).r, ((Color32)SocleInterface.Couleur("encre")).g, ((Color32)SocleInterface.Couleur("encre")).b))); continue; }
                dedans++; var ici = new Vector2(p.x, p.z); float ecart = Enumerable.Range(1, points.Length - 1).Min(k => AuTroncon(ici, points[k - 1], points[k])); Assert.That(ecart, Is.LessThanOrEqualTo(pointe + 1e-3f), "la couleur sort de la route"); if (Vector2.Distance(ici, but) < 2f * RouteDeCarte.LONGUEUR_DE_POINTE * route.Largeur) bout = Mathf.Max(bout, Vector2.Dot(ici - but, avant));
            }
            Assert.That((dedans > 0, bords > 0), Is.EqualTo((true, true)), "échantillon vide : ni trait ni bord"); Assert.That(bout, Is.EqualTo(0f).Within(1e-3f), "la pointe ne finit pas là où elle le dit");
        }
        // Ce que le dessin de l'armée 0 couvre de chaque côté de son pied, et sa hauteur, en km.
        float DemiLargeurDuDessin(out float haut)
        {
            Transform dessin = racine.transform.Find(CarteDeLaGuerre.ARMEES + "/Armée 0/" + ArmeePosee.DESSIN); Mesh image = dessin.GetComponent<MeshFilter>().sharedMesh; var troupes = TroupesDeCarte.Lever();
            try
            {
                foreach (EtatDArmee etat in new[] { EtatDArmee.Marche, EtatDArmee.Camp, EtatDArmee.Siege }) foreach (bool est in new[] { true, false }) for (int force = 0; force < TroupesDeCarte.FORCES; force++)
                    if (troupes.ALaPlume(etat, force, est) is TroupesDeCarte.Dessin d && d.Image.name == image.name) { haut = d.Haut * dessin.localScale.x; return Mathf.Max(d.Gauche, d.Droite) * dessin.localScale.x; }
            }
            finally { troupes.Dispose(); }
            Assert.Fail("le dessin de l'armée n'est pas de la planche : " + image.name); haut = 0f; return 0f;
        }
        static float AuTroncon(Vector2 p, Vector2 a, Vector2 b) => Vector2.Distance(p, Vector2.Lerp(a, b, Vector2.Dot(p - a, b - a) / (b - a).sqrMagnitude));

        // La marche visée se voit avant de partir : de l'armée aux étapes que le monde en dit, sur le sol, à l'or ; refusée, ou sans armée, elle ne se dessine pas.
        [Test] public void La_marche_visee_se_dessine_avant_de_partir()
        {
            var au20 = new PointCarte(15000, 5000); var au30 = new PointCarte(25000, 5000); Servir(Terres(A, A, B), new ArmeeLue(0, "m10", 20, 0, 1200, 500, null, null, new long[0], au20, new PointCarte[0]));
            Voir(8f); guerre.Viser(0, new MarcheLue("la mer coupe la route", new long[0], new PointCarte[0], 0, 0)); Assert.That(guerre.EnVisee, Is.False, "une marche refusée se dessine");
            guerre.Viser(0, new MarcheLue(null, new[] { 30L }, new[] { au30 }, 10, 1)); Assert.That(guerre.EnVisee, Is.True, "la marche visée ne se dessine pas"); JugerLaRoute(guerre.RouteVisee, new[] { au20, au30 }, SocleInterface.Couleur("or"), CarteDeLaGuerre.LARGEUR_VISEE_PX, CarteDeLaGuerre.HAUTEUR_VISEE);
            // De plus loin, la même route garde sa largeur à l'écran ; trop courte pour se dessiner entière, il en reste la pointe.
            float large = guerre.RouteVisee.Largeur; Voir(12f); JugerLaRoute(guerre.RouteVisee, new[] { au20, au30 }, SocleInterface.Couleur("or"), CarteDeLaGuerre.LARGEUR_VISEE_PX, CarteDeLaGuerre.HAUTEUR_VISEE); Assert.That(guerre.RouteVisee.Largeur, Is.EqualTo(1.5f * large).Within(1e-3f));
            Voir(150f); var courte = guerre.RouteVisee; Assert.That(courte.Fin - courte.Debut, Is.EqualTo(RouteDeCarte.LONGUEUR_DE_POINTE * courte.Largeur).Within(1e-3f), "vue de loin, la marche n'est pas sa pointe"); Assert.That((courte.Debut >= 0f, courte.Fin <= courte.Longueur, courte.Maillage.vertexCount > 0), Is.EqualTo((true, true, true))); Voir(8f);
            guerre.Viser(0, null); Assert.That(guerre.EnVisee, Is.False, "la marche reste dessinée une fois renoncée"); guerre.Viser(7, new MarcheLue(null, new[] { 30L }, new[] { au30 }, 10, 1)); Assert.That(guerre.EnVisee, Is.False, "une armée absente a une marche");
        }
        TextMesh Ville(string nom, Vector3 ici) { var t = new GameObject(nom).AddComponent<TextMesh>(); t.text = nom; t.transform.SetParent(racine.transform, false); t.transform.localPosition = ici; return t; }

        // Un nom de pays ne passe plus par l'espacement des étiquettes : chacune de ses lettres y réserve sa place.
        [Test] public void Un_nom_de_ville_ne_s_ecrit_pas_sur_les_lettres_d_un_pays()
        {
            Servir(Terres(A, A, B)); NomCourbe avalon = guerre.NomsDesPays.Single(n => n.Texte == "Avalon"); Voir(30f);
            // Une ville sur la deuxième lettre d'Avalon, une autre au nord de la terre, loin de toute lettre.
            Vector2 lettre = avalon.Compose.Lettres[1].Point;
            MeshRenderer dessus = Ville("Ville sur la lettre", new Vector3(lettre.x, CarteDessinee.HAUTEUR_NOM, lettre.y)).GetComponent<MeshRenderer>(), ailleurs = Ville("Ville au nord", new Vector3(lettre.x, CarteDessinee.HAUTEUR_NOM, 4.5f)).GetComponent<MeshRenderer>();
            var places = new List<Rect>(); guerre.Ecriture.Reserver(carte.camera, places);
            Assert.That(places, Has.Count.EqualTo(6 + 5), "une place par lettre des deux noms lisibles");
            Vector2 ecranDeLaLettre = carte.camera.WorldToScreenPoint(racine.transform.TransformPoint(new Vector3(lettre.x, NomsCourbes.HAUTEUR, lettre.y)));
            Assert.That(places.Count(p => p.Contains(ecranDeLaLettre)), Is.EqualTo(1), "la place de la lettre n'est pas autour d'elle");
            Peindre(); Peindre(); // les étiquettes sont relevées au premier passage, espacées à partir du suivant
            Assert.That((dessus.enabled, ailleurs.enabled), Is.EqualTo((false, true)), "le nom de ville sur la lettre se montre, ou celui d'à côté se cache");
            // De près, le nom du pays s'efface : il ne réserve plus rien, et la ville revient.
            Voir(10f); Assert.That(avalon.Opacite, Is.Zero, "échantillon vide : le nom du pays ne s'est pas effacé"); places.Clear(); guerre.Ecriture.Reserver(carte.camera, places);
            ecranDeLaLettre = carte.camera.WorldToScreenPoint(racine.transform.TransformPoint(new Vector3(lettre.x, NomsCourbes.HAUTEUR, lettre.y)));
            Assert.That(places, Has.Count.EqualTo(5), "seul le nom encore lisible, Brume, réserve ses lettres"); Assert.That(places.Any(p => p.Contains(ecranDeLaLettre)), Is.False, "un nom effacé réserve encore sa place");
            Peindre(); Assert.That(dessus.enabled, Is.True, "le nom de ville ne revient pas quand le nom du pays s'efface");
        }

        [Test] public void Une_armee_dessinee_avec_son_nombre_et_sa_route_puis_retiree()
        {
            Servir(Terres(A, A, B), Armee(null, new PointCarte(25000, 5000)));
            var objet = racine.transform.Find(CarteDeLaGuerre.ARMEES + "/Armée 0"); Assert.That(objet, Is.Not.Null, "l'armée n'est pas dessinée");
            Assert.That((objet.localPosition - carte.SurLeSol(0f, 0f, CarteDeLaGuerre.HAUTEUR_ARMEE)).magnitude, Is.LessThan(1e-3f), "l'armée n'est pas posée sur le sol");
            Assert.That(objet.Find("Nombre").GetComponent<TextMesh>().text, Is.EqualTo("1 200"));
            // Tant qu'aucun bourg ne se dessine, c'est un dessin à la plume, les siens en marche vers l'est, sous une bannière à ses armes ; inconnues, elle est unie, à la couleur de son pays.
            Transform dessin = objet.Find(ArmeePosee.DESSIN), figurines = objet.Find(ArmeePosee.FIGURINE); Assert.That((dessin.gameObject.activeSelf, figurines.gameObject.activeSelf), Is.EqualTo((true, false)), "de loin, l'armée n'est pas son dessin"); string EnMarche() => dessin.GetComponent<MeshFilter>().sharedMesh.name; string versLEst = EnMarche();
            var bloc = new MaterialPropertyBlock(); dessin.Find(ArmeePosee.BANNIERE).GetComponent<MeshRenderer>().GetPropertyBlock(bloc); Assert.That(bloc.GetTexture(VignettesDeCarte.IMAGE), Is.SameAs(Blasons.Banniere(null, A, guerre.CouleurDuPays(A))), "l'armée ne porte pas la bannière de son pays"); Assert.That(Blasons.Banniere(null, A, guerre.CouleurDuPays(A)), Is.Not.SameAs(Blasons.Banniere(null, B, guerre.CouleurDuPays(B))), "deux pays, la même bannière");
            // Il garde sa taille à l'écran, et son nombre se range au-dessus : au sud, le nom du bourg reste lisible.
            float orthographique = carte.camera.orthographicSize, ecranEnPlus = carte.camera.pixelHeight / CalquesCarte.ECRAN_DE_REFERENCE_PX; float Px() => dessin.localScale.x / FormesDeCarte.KmParPixel(carte.camera, objet.position) / ecranEnPlus;
            Assert.That(Px(), Is.EqualTo(CarteDeLaGuerre.COTE_PX).Within(.1f), "le dessin de l'armée n'est pas réglé sur la vue"); DemiLargeurDuDessin(out float haut);
            Assert.That(objet.Find("Nombre").localPosition.z, Is.EqualTo(haut + CarteDeLaGuerre.MARGE_DU_NOMBRE_PX * ecranEnPlus * FormesDeCarte.KmParPixel(carte.camera, objet.position)).Within(1e-2f), "le nombre n'est pas au-dessus de la bannière");
            carte.camera.orthographicSize = 2000f; guerre.SuivreLaVue(); Assert.That(Px(), Is.InRange(VillesDeCarte.PART_DE_LOIN * CarteDeLaGuerre.COTE_PX - .1f, CarteDeLaGuerre.COTE_PX), "de loin, l'armée n'est pas à la taille des villes"); carte.camera.orthographicSize = orthographique; guerre.SuivreLaVue();
            // Sa route, à la couleur de son pays, de l'armée à l'étape servie, à 10 km ; puis par un tournant.
            var ici20 = new PointCarte(15000, 5000); var au30 = new PointCarte(25000, 5000); Voir(8f); JugerLaRoute(guerre.RouteDe(0), new[] { ici20, au30 }, guerre.CouleurDuPays(A), CarteDeLaGuerre.LARGEUR_ROUTE_PX, CarteDeLaGuerre.HAUTEUR_ROUTE);
            Servir(Terres(A, A, B), Armee(null, new PointCarte(5000, 5000))); Assert.That(EnMarche(), Is.Not.EqualTo(versLEst), "l'armée marche vers l'ouest à reculons");
            Assert.That(guerre.RouteDe(0).Objet.parent, Is.SameAs(objet)); var angle = new PointCarte(25000, 1000); Servir(Terres(A, A, B), Armee(null, angle, au30)); JugerLaRoute(guerre.RouteDe(0), new[] { ici20, angle, au30 }, guerre.CouleurDuPays(A), CarteDeLaGuerre.LARGEUR_ROUTE_PX, CarteDeLaGuerre.HAUTEUR_ROUTE);
            carte.camera.orthographicSize = orthographique; guerre.SuivreLaVue();
            Assert.That(guerre.TexteLegende, Does.Contain("\nAvalon : 1 200 hommes, en marche"));
            Assert.That(TexteDuMonde.Interdit(guerre.TexteLegende, A, B, "m20") ?? TexteDuMonde.SansUnite(guerre.TexteLegende), Is.Null, guerre.TexteLegende);
            Assert.That(objet.GetComponentsInChildren<Collider>(true), Is.Empty);
            // L'espacement des noms ne cache jamais le nombre d'une armée.
            Peindre(); objet.Find("Nombre").GetComponent<MeshRenderer>().enabled = false; Peindre(); Assert.That(objet.Find("Nombre").GetComponent<MeshRenderer>().enabled, Is.True);
            Servir(Terres(A, A, B), Armee(30)); objet = racine.transform.Find(CarteDeLaGuerre.ARMEES + "/Armée 0");
            Assert.That(objet, Is.SameAs(dessin.parent), "l'armée relue est une autre"); Assert.That(EnMarche(), Is.Not.EqualTo(versLEst), "au siège, l'armée marche encore"); Assert.That(guerre.ArmeesPosees.Single().Etat, Is.EqualTo(EtatDArmee.Siege));
            Assert.That((objet.Find("Nombre").GetComponent<TextMesh>().text, guerre.ArmeesPosees.Single().Signe), Is.EqualTo(("1 200", "AlertesEtOrdres/siege"))); Assert.That((guerre.RouteDe(0).Montree, guerre.RouteDe(0).Objet.GetComponent<MeshRenderer>().enabled), Is.EqualTo((false, false)), "au siège, l'armée garde sa route");
            Assert.That(guerre.NombresDesArmees, Has.Count.EqualTo(1));
            Servir(Terres(A, A, B)); Assert.That(racine.transform.Find(CarteDeLaGuerre.ARMEES).childCount, Is.Zero, "l'armée qui n'est plus servie reste dessinée"); Assert.That(guerre.NombresDesArmees, Is.Empty); Assert.That(guerre.RouteDe(0), Is.Null);
        }

        // De près, les bourgs sont dessinés : l'armée est faite de figurines, au bord du sien, sur le sol même, et ce qui la désigne la suit. Une seconde campe en face. De loin, son
        // dessin se tient là où le monde la met.
        [Test] public void De_pres_une_armee_campe_au_bord_de_son_bourg()
        {
            var au10 = new PointCarte(5000, 5000); var au30 = new PointCarte(25000, 5000); Vector2 Sol(PointCarte p) { var ici = carte.PositionSurLaCarte(p, 0f).Value; return new Vector2(ici.x, ici.z); }
            Fermer(); paysage = PaysageDeTest.De(new PaysageDeTest.Lieu(10, 5000, 5000, "Avalon", PaysageLu.VILLE, true, 120), new PaysageDeTest.Lieu(20, 15000, 5000), new PaysageDeTest.Lieu(30, 25000, 5000)); Monter(false);
            ArmeeLue Une(long id) => new ArmeeLue(id, "m10", 10, 0, 1200, 500, null, new LieuDuPays(30, 0), new[] { 30L }, au10, new[] { au30 }); Servir(Terres(A, A, B), Une(0), Une(1)); Voir(8f);
            Assert.That(carte.Sol.DePres, Is.EqualTo(1f), "échantillon vide : les bourgs ne sont pas dessinés"); var (bourg, couvert) = carte.BourgDessineEn(Sol(au10).x, Sol(au10).y).Value; Assert.That((couvert > 1f, bourg.Motif.est != 0f), Is.EqualTo((true, true)), "échantillon vide : ni bourg ni château");
            Vector2 Camp(int id, out float metre)
            {
                Transform objet = racine.transform.Find(CarteDeLaGuerre.ARMEES + "/Armée " + id), figurines = objet.Find(ArmeePosee.FIGURINE); Vector3 ici = objet.localPosition + figurines.localPosition; metre = figurines.localScale.x;
                Assert.That((objet.localPosition - carte.SurLeSol(Sol(au10).x, Sol(au10).y, CarteDeLaGuerre.HAUTEUR_ARMEE)).magnitude, Is.LessThan(1e-3f), "la place que le monde sert a bougé"); Assert.That(ici.y, Is.EqualTo(carte.SurLeSol(ici.x, ici.z, CarteDeLaGuerre.HAUTEUR_ARMEE).y).Within(1e-3f), "l'armée ne pose pas sur le sol");
                Assert.That((figurines.GetComponent<MeshFilter>().sharedMesh.name, figurines.gameObject.activeSelf, objet.Find(ArmeePosee.DESSIN).gameObject.activeSelf), Is.EqualTo((TroupesDeCarte.Nom(EtatDArmee.Marche), true, false))); Assert.That(metre / FormesDeCarte.KmParPixel(carte.camera, objet.position), Is.EqualTo(TroupesDeCarte.PX_PAR_METRE * ECRAN_PX / CalquesCarte.ECRAN_DE_REFERENCE_PX).Within(.1f), "un homme n'a pas sa taille à l'écran");
                Assert.That(guerre.ArmeeSous(carte.camera, carte.camera.WorldToScreenPoint(figurines.position)), Is.EqualTo((long?)id), "l'armée ne se prend pas là où elle se voit"); return new Vector2(ici.x, ici.z);
            }
            var troupes = TroupesDeCarte.Lever(); float demi = troupes.Dresser(EtatDArmee.Marche, TroupesDeCarte.Force(1200), 0).Demi; troupes.Dispose(); var centre = new Vector2(bourg.X, bourg.Z); Vector2 premier = Camp(0, out float taille), second = Camp(1, out _);
            foreach (Vector2 camp in new[] { premier, second }) Assert.That(Vector2.Distance(camp, centre), Is.EqualTo(couvert + demi * taille).Within(1e-2f), "l'armée n'est pas au bord du bourg"); Assert.That((Mathf.Sign(premier.x - centre.x), Mathf.Sign(second.x - centre.x)), Is.EqualTo((-Mathf.Sign(bourg.Motif.est), Mathf.Sign(bourg.Motif.est))), "les deux armées ne se font pas face");
            Assert.That(guerre.ArmeeSous(carte.camera, carte.camera.WorldToScreenPoint(carte.transform.TransformPoint(carte.SurLeSol(centre.x, centre.y, 0f)))), Is.Null, "une armée se prend sur les maisons du bourg");
            // Sa route part d'elle et s'arrête au bord du bourg où elle va.
            RouteDeCarte route = guerre.RouteDe(0); float laBas = carte.BourgDessineEn(Sol(au30).x, Sol(au30).y).Value.rayon; Assert.That(((route.Point(0f) - premier).magnitude < 1e-2f, (route.Point(route.Longueur) - Sol(au30)).magnitude < 1e-3f), Is.EqualTo((true, true)), "la route ne va pas de l'armée à son but");
            Assert.That(route.Longueur, Is.GreaterThan(laBas + 1f), "échantillon vide : le bourg du but couvre toute la route"); Assert.That(route.Fin, Is.EqualTo(route.Longueur - laBas).Within(1e-2f), "la route ne s'arrête pas au bord du bourg de son but");
            // De loin, plus de bourg : son dessin, là où le monde la met.
            Voir(300f); Assert.That(carte.Sol.DePres, Is.Zero); Transform loin = racine.transform.Find(CarteDeLaGuerre.ARMEES + "/Armée 0"); Assert.That((loin.Find(ArmeePosee.FIGURINE).gameObject.activeSelf, loin.Find(ArmeePosee.DESSIN).gameObject.activeSelf, loin.Find(ArmeePosee.DESSIN).localPosition.magnitude < 1e-3f), Is.EqualTo((false, true, true)), "de loin, l'armée n'est pas à la place que le monde sert");
        }

        [Test] public void Une_lecture_absente_se_dit_et_rend_les_couleurs_du_depart()
        {
            Servir(Terres(A, A, B)); Peindre(); Assert.That(Teinte(30), Is.EqualTo(DuPays(B))); int version = guerre.Version;
            Assert.That(carte.PaysDe(30), Is.EqualTo(B)); Assert.That(carte.DistanceALaFrontiere(5.5f, .5f), Is.EqualTo(.5f).Within(.1f));
            Servir(() => Lecture<TerresDeLaCarte>.Absent("service coupé"), () => Lecture<GuerresLues>.Absent("délai dépassé")); Peindre();
            Assert.That(guerre.Version, Is.EqualTo(version + 1)); Assert.That(guerre.CouleurDe(30), Is.Null); Assert.That(Teinte(30), Is.EqualTo(Depart));
            // Les terres témoin n'ont pas de puissance servie : au départ elles ne sont à aucun pays, et rien ne les sépare.
            Assert.That(carte.PaysDe(30), Is.Null, "sans pays lus, la terre garde un pays servi"); Assert.That(carte.DistanceALaFrontiere(5.5f, .5f), Is.EqualTo(TerrainDeCarte.PORTEE_DES_FRONTIERES_KM), "sans pays lus, une frontière reste tracée");
            Assert.That(guerre.TexteLegende, Does.Contain("\nPays non lus : service coupé").And.Contain("\nArmées non lues : délai dépassé"));
            Assert.That(guerre.CotesDeFrontiere, Is.Zero); Assert.That(guerre.NomsDesPays, Is.Empty);
            Servir(() => throw new InvalidOperationException("lecteur en panne")); Assert.That(guerre.AbsenceDesTerres, Is.EqualTo("terres : lecteur en panne"));
        }
    }
}
