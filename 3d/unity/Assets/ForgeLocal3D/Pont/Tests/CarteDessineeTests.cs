using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Threading;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Pont.Tests {
    // La carte servie se pose en un terrain d'un seul tenant, levé de la carte et de la forme de ses lieux, où chaque
    // lieu a sa teinte, au départ la couleur de la puissance de sa cellule ; sans carte, le message et rien d'autre ;
    // sans formes, la carte dit pourquoi elle ne se dessine pas. L'attendu vient de la fixture, lue par ClientCarte :
    // les couleurs par Mailler, le terrain par celui que la carte expose. La carte entière se sert avec des formes d'un
    // lieu par cellule, tirées de ses contours ; les lieux eux-mêmes se jugent sur les réponses figées de l'Ouest. Sans
    // atlas ni paysage servis, la carte se pose quand même : sa terre est nue et sans eaux douces.
    public sealed class CarteDessineeTests {
        private const int DELAI_MAX_PAS_MS = 100, ATTENTE_LECTURE_MS = 20000, LENTEUR_MS = 2000;
        private int port, requetes; private volatile int statutDesFormes; private volatile byte[] formes;
        private readonly ConcurrentDictionary<string, int> demandes = new ConcurrentDictionary<string, int>(); // les requêtes reçues, par route
        private int Demandes(string route) => demandes.TryGetValue(route, out int n) ? n : 0;
        private void Oublier() { Interlocked.Exchange(ref requetes, 0); demandes.Clear(); }
        private readonly ConcurrentDictionary<string, byte[]> autres = new ConcurrentDictionary<string, byte[]>(); // ce que le faux service rend aux autres routes ; sans rien ici, 404
        private HttpListener ecoute; private Thread fil; private GameObject objet; private CarteDessinee carte;
        private static byte[] Fixture => File.ReadAllBytes(Application.dataPath + "/ForgeLocal3D/Pont/Tests/carte-graine0.json");
        private static byte[] formesDuFixture; // les formes d'un lieu par cellule de la fixture, tirées une fois
        private static byte[] FormesDuFixture => formesDuFixture ?? (formesDuFixture = FormesDeTest.UnLieuParCelluleServi(Fixture));
        [SetUp] public void PortLibre() {
            var sonde = new TcpListener(IPAddress.Loopback, 0);
            sonde.Start(); port = ((IPEndPoint)sonde.LocalEndpoint).Port; sonde.Stop(); Oublier(); autres.Clear(); statutDesFormes = 200; formes = FormesDuFixture;
        }
        [TearDown] public void Fermer() {
            if (carte != null) carte.Arreter(); if (objet != null) UnityEngine.Object.DestroyImmediate(objet);
            ecoute?.Close(); ecoute = null; fil?.Join(TimeSpan.FromSeconds(5)); fil = null;
        }
        // Rend toujours la même réponse à `/carte`, et `formes` à `/formes` avec `statutDesFormes`, `lenteur` ms après
        // avoir compté la requête ; à toute autre route, ce que `autres` lui donne, sinon 404.
        private void Servir(int lenteur, int statut, byte[] carteServie) {
            ecoute = new HttpListener(); ecoute.Prefixes.Add("http://127.0.0.1:" + port + "/"); ecoute.Start();
            HttpListener auditeur = ecoute;
            fil = new Thread(() => {
                try { while (true) {
                    HttpListenerContext ctx = auditeur.GetContext();
                    string route = ctx.Request.Url.AbsolutePath; demandes.AddOrUpdate(route, 1, (_, n) => n + 1); Interlocked.Increment(ref requetes); Thread.Sleep(lenteur);
                    bool desLieux = route == "/formes", connue = desLieux || route == "/carte", autre = autres.TryGetValue(route, out byte[] rendue); byte[] octets = desLieux ? formes : connue ? carteServie : autre ? rendue : new byte[0];
                    ctx.Response.StatusCode = desLieux ? statutDesFormes : connue ? statut : autre ? 200 : 404; ctx.Response.ContentLength64 = octets.Length;
                    ctx.Response.OutputStream.Write(octets, 0, octets.Length); ctx.Response.Close();
                } } catch (Exception) { }
            }) { IsBackground = true };
            fil.Start();
        }
        // L'attendu, lu au faux service avant de poser le composant ; le compteur repart ensuite de zéro.
        private CarteMaillee Attendue(out int servies) {
            LectureCarte lecture; using (var client = new ClientCarte(port, ClientCarte.DelaiMinimal)) lecture = client.Lire();
            Assert.IsTrue(lecture.Presente, lecture.Absence);
            Oublier(); servies = lecture.Carte.Cellules.Count;
            return MaillageDeCarte.Mailler(lecture.Carte);
        }
        private void Poser() { objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>(); carte.port = port; carte.Demarrer(); }
        // La carte demande une fois chaque route dont elle se dessine, et rien d'autre.
        private void UneFoisChaqueRoute() {
            foreach (string route in new[] { "/carte", "/formes", "/atlas", "/paysage" }) Assert.AreEqual(1, Demandes(route), "demandes de " + route);
            Assert.AreEqual(4, Volatile.Read(ref requetes), "la carte demande autre chose : " + string.Join(", ", demandes.Keys));
        }
        private int TerrainsSousLaCarte => objet.GetComponentsInChildren<MeshFilter>(true).Length; // toutes racines confondues : une double pose se voit
        private Material Matiere => objet.transform.Find(CarteDessinee.TERRAIN).GetComponent<MeshRenderer>().sharedMaterial;
        // La teinte versée au shader pour le lieu de ce numéro : la case lieu + 1 de la palette, la case 0 étant la mer.
        // Sur la carte entière, d'un lieu par cellule, le lieu d'une cellule a le numéro de son rang servi.
        private Color32 Versee(int lieu) { var palette = (Texture2D)Matiere.GetTexture("_Palette"); return palette.GetPixel((lieu + 1) % palette.width, (lieu + 1) / palette.width); }
        // À un cran près par canal : la palette garde huit bits par canal.
        private static bool Proches(Color32 a, Color32 b) => Math.Abs(a.r - b.r) <= 1 && Math.Abs(a.g - b.g) <= 1 && Math.Abs(a.b - b.b) <= 1 && Math.Abs(a.a - b.a) <= 1;
        // Une terre carrée de 10 km, sans puissance ni ville, son coin sud-ouest en (x, 0).
        private static CelluleDeCarte Carre(long id, double x) {
            var anneau = new[] { new PointCarte(x, 0), new PointCarte(x + 10000, 0), new PointCarte(x + 10000, 10000), new PointCarte(x, 10000), new PointCarte(x, 0) };
            return new CelluleDeCarte(id, new[] { new PolygoneDeCarte(anneau, new IEnumerable<PointCarte>[0]) }, null, null, new VilleDeCarte[0]);
        }
        // Une lecture complète : le pas la lance, elle finit hors du fil, un pas au même instant l'applique.
        private void Lire(double instant) {
            carte.Pas(instant); var montre = Stopwatch.StartNew();
            while (carte.LectureEnVol && montre.ElapsedMilliseconds < ATTENTE_LECTURE_MS) Thread.Sleep(10);
            Assert.IsFalse(carte.LectureEnVol, "la lecture n'a pas fini"); carte.Pas(instant);
        }
        private void Absence(string cause) {
            string[] l = carte.TexteAffiche.Split('\n'); Text texte = objet.GetComponentInChildren<Text>();
            Assert.IsTrue(carte.CellulesPosees == 0 && carte.CellulesServies == -1, carte.TexteAffiche);
            Assert.AreEqual(CarteDessinee.MESSAGE_ABSENCE, l[0]); StringAssert.Contains(cause, l[1]);
            Assert.IsTrue(texte != null && texte.gameObject.activeInHierarchy && texte.text == carte.TexteAffiche);
        }
        [Test] public void La_carte_servie_pose_un_terrain_ou_chaque_cellule_servie_a_sa_teinte() {
            Servir(0, 200, Fixture); CarteMaillee attendue = Attendue(out int servies); Poser();
            Lire(1);
            UneFoisChaqueRoute();
            Assert.IsTrue(servies == 596 && attendue.Cellules.Count == servies && carte.CellulesServies == servies && carte.CellulesPosees == servies && TerrainsSousLaCarte == 1, carte.CellulesPosees + " posées, " + TerrainsSousLaCarte + " terrain(s)");
            Transform sol = objet.transform.Find(CarteDessinee.TERRAIN); Assert.IsNotNull(sol, "le terrain n'est pas un enfant direct de la carte");
            TerrainDeCarte terrain = carte.Terrain; Assert.IsNotNull(terrain, "la carte posée n'expose pas son terrain");
            // Le maillage posé est la grille du sol, la même à toute hauteur : ses nœuds portent leur rang, d'ouest en est puis du sud au
            // nord, et le shader les pose sous ce que la caméra regarde. Ses bornes couvrent tout : aucune caméra ne l'écarte.
            Mesh m = sol.GetComponent<MeshFilter>().sharedMesh; Vector3[] s = m.vertices; int[] t = m.triangles; int noeuds = SolDeCarte.MAILLES_EN_LARGEUR + 1, rangees = SolDeCarte.MAILLES_EN_HAUTEUR + 1, ecarts = 0;
            Assert.AreSame(carte.Sol.Grille, m, "le sol posé n'est pas la grille de la carte"); Assert.AreEqual(SolDeCarte.COUCHE, sol.gameObject.layer, "le sol n'est pas sur la couche de la terre");
            Assert.IsTrue(sol.localPosition == Vector3.zero && sol.localRotation == Quaternion.identity && sol.localScale == Vector3.one, "le sol n'est pas posé la mer au niveau 0, à son échelle");
            Assert.IsTrue(s.Length == noeuds * rangees && t.Length == 6 * SolDeCarte.MAILLES_EN_LARGEUR * SolDeCarte.MAILLES_EN_HAUTEUR, s.Length + " nœuds, " + t.Length + " indices");
            for (int k = 0; k < s.Length; k++) if (!Egal(s[k], new Vector3(k % noeuds, 0f, k / noeuds))) ecarts++;
            for (int k = 0; k < t.Length; k += 3) if (Vector3.Cross(s[t[k + 1]] - s[t[k]], s[t[k + 2]] - s[t[k]]).y <= 0f) ecarts++;
            Assert.AreEqual(0, ecarts, "nœuds mal rangés, ou mailles tournées vers le bas"); Assert.IsTrue(m.bounds.Contains(new Vector3(20000f, 0f, 20000f)) && m.bounds.Contains(new Vector3(-20000f, 0f, -20000f)), "une caméra peut écarter le sol : " + m.bounds);
            // Le terrain porte le relief livré, et les shaders de la terre le lisent dès qu'une caméra regarde la carte.
            Assert.AreNotSame(ReliefDeCarte.PLAT, terrain.Relief, "la carte se pose sans son relief"); carte.Sol.Regler(carte.camera); Texture relief = Shader.GetGlobalTexture("_TerreRelief");
            Assert.IsTrue(relief != null && relief.width == terrain.Relief.Largeur && relief.height == terrain.Relief.Hauteur && relief.width > 1000, "les shaders ne lisent pas le relief du terrain");
            // Un seul matériau, au shader du sol, qui reçoit les grilles du terrain, ses distances aux traits et les tables des pays.
            MeshRenderer rendu = sol.GetComponent<MeshRenderer>(); Material mat = rendu.sharedMaterial;
            Assert.IsTrue(rendu.sharedMaterials.Length == 1 && mat.shader.name == CarteDessinee.SHADER_DU_TERRAIN, mat.shader.name);
            Texture lieux = mat.GetTexture("_Lieux"); var palette = mat.GetTexture("_Palette") as Texture2D;
            Assert.IsTrue(lieux != null && lieux.width == terrain.Largeur && lieux.height == terrain.Hauteur && lieux.filterMode == FilterMode.Point, "la grille des lieux n'est pas celle du terrain");
            Assert.IsTrue(palette != null && palette.width * palette.height > terrain.NombreDeLieux && terrain.NombreDeLieux == servies && palette.filterMode == FilterMode.Point, "la palette n'a pas une case par lieu, plus la mer");
            Assert.AreEqual(0, ((Color32)palette.GetPixel(0, 0)).a, "la case de la mer a une teinte");
            Texture bords = mat.GetTexture("_Bords"), frontieres = mat.GetTexture("_Frontieres"), desPays = mat.GetTexture("_Pays"), teintesDesPays = mat.GetTexture("_TeintesDesPays");
            Assert.IsTrue(bords != null && bords.width == terrain.Largeur && bords.height == terrain.Hauteur && bords.filterMode == FilterMode.Point, "les distances aux bords n'ont pas un texel par texel du terrain");
            Assert.IsTrue(frontieres != null && frontieres.width == terrain.Largeur && frontieres.height == terrain.Hauteur && frontieres.filterMode == FilterMode.Point, "les distances aux frontières n'ont pas un texel par texel du terrain");
            Assert.IsTrue(desPays != null && desPays.width == palette.width && desPays.height == palette.height && desPays.filterMode == FilterMode.Point, "la table des pays n'a pas une case par case de la palette");
            Assert.IsTrue(teintesDesPays != null && teintesDesPays.width == palette.width && teintesDesPays.height == palette.height && teintesDesPays.filterMode == FilterMode.Point, "la table des liserés n'a pas la taille de la palette");
            Assert.IsTrue(mat.GetFloat("_Pas") == terrain.Pas && mat.GetFloat("_PorteeDesBords") == TerrainDeCarte.PORTEE_DES_BORDS_KM && mat.GetFloat("_PorteeDesFrontieres") == TerrainDeCarte.PORTEE_DES_FRONTIERES_KM, "le shader n'a pas le pas du terrain ni les portées de ses distances");
            // Chaque cellule servie a la couleur de sa puissance, lue par son numéro et versée à son rang.
            var couleurs = new HashSet<Color>(); int fausses = 0, sansPuissance = 0, avecPuissance = 0, malRattachees = 0;
            for (int i = 0; i < servies; i++) {
                MaillageDeCellule c = attendue.Cellules[i]; Color? teinte = carte.TeinteDe(c.CellId);
                Assert.IsTrue(teinte.HasValue, "cellule " + c.CellId + " sans teinte"); Assert.AreEqual((Color32)c.Couleur, (Color32)teinte.Value, "cellule " + c.CellId);
                if (!Proches(Versee(i), c.Couleur)) fausses++; couleurs.Add(c.Couleur);
                CelluleDeCarte servie = carte.Lue.Cellules[i]; string pays = carte.PaysDe(c.CellId);
                if (servie.CellId != c.CellId) malRattachees++;
                else if (servie.Puissance == null) { sansPuissance++; if (pays != null) malRattachees++; }
                else { avecPuissance++; if (pays != "puissance " + servie.Puissance.Id) malRattachees++; }
            }
            Assert.AreEqual(0, fausses, "teintes versées différentes des couleurs attendues");
            Assert.AreEqual(40, couleurs.Count, "couleurs de puissance");
            // À la pose, chaque cellule est au pays de sa puissance servie ; sans puissance, à aucun.
            Assert.IsTrue(sansPuissance == 31 && avecPuissance == 565 && malRattachees == 0, sansPuissance + " sans puissance, " + avecPuissance + " avec, " + malRattachees + " mal rattachées");
            // Les frontières se mesurent sur ce rattachement : à terre, des points en sont proches et d'autres hors de portée ; en mer, aucune.
            int pres = 0, loin = 0, enMer = 0, merMesuree = 0;
            for (int j = 8; j < terrain.Hauteur; j += 16)
                for (int i = 8; i < terrain.Largeur; i += 16) {
                    float x = terrain.Coin.x + (i + .5f) * terrain.Pas, z = terrain.Coin.y + (j + .5f) * terrain.Pas, d = carte.DistanceALaFrontiere(x, z);
                    if (terrain.CelluleEn(x, z) == 0) { enMer++; if (d != TerrainDeCarte.PORTEE_DES_FRONTIERES_KM) merMesuree++; }
                    else if (d < 2f) pres++; else if (d == TerrainDeCarte.PORTEE_DES_FRONTIERES_KM) loin++;
                }
            TestContext.Out.WriteLine(pres + " points à moins de 2 km d'une frontière, " + loin + " hors de portée, " + enMer + " en mer");
            Assert.IsTrue(pres > 100 && loin > 100 && enMer > 1000, pres + " près d'une frontière, " + loin + " hors de portée, " + enMer + " en mer : l'échantillon ne juge rien");
            Assert.AreEqual(0, merMesuree, "une frontière est mesurée en mer");
            Assert.IsTrue(carte.TexteAffiche == "" && !objet.GetComponentInChildren<Text>(true).gameObject.activeSelf);
            for (int i = 1; i <= 20; i++) { carte.Pas(1 + 10 * i); Assert.IsFalse(carte.LectureEnVol); }
            Assert.IsTrue(Volatile.Read(ref requetes) == 4 && carte.CellulesPosees == servies && TerrainsSousLaCarte == 1 && carte.Terrain == terrain, TerrainsSousLaCarte + " terrain(s), " + requetes + " requêtes");
        }
        // Une vue change la teinte d'une cellule par son numéro, sans toucher à sa voisine ; une cellule retirée rend la mer.
        [Test] public void Une_cellule_se_reteint_et_se_retire_par_son_numero() {
            Servir(0, 200, Fixture); CarteLue lue = Lue(out PointCarte o); Poser();
            long une = lue.Cellules[3].CellId, voisine = lue.Cellules[4].CellId; var neuve = new Color(0.2f, 0.4f, 0.6f, 0.3f); var opaque = new Color(0.2f, 0.4f, 0.6f, 1f);
            Assert.IsTrue(carte.TeinteDe(une) == null && !carte.Teinter(une, neuve) && !carte.Retirer(une), "une teinte avant la pose");
            Lire(1);
            Color avant = carte.TeinteDe(une).Value, celleDeLaVoisine = carte.TeinteDe(voisine).Value;
            Assert.IsTrue(Proches(Versee(3), avant) && !Proches(avant, opaque), "la teinte de départ n'est pas versée, ou c'est déjà la neuve");
            Assert.IsTrue(carte.TeinteDe(-5) == null && !carte.Teinter(-5, neuve) && !carte.Retirer(-5), "une cellule que le service ne sert pas a une teinte");
            Assert.IsTrue(carte.Teinter(une, neuve)); Assert.AreEqual((Color32)opaque, (Color32)carte.TeinteDe(une).Value, "une teinte se garde opaque");
            carte.Pas(2);
            Assert.IsTrue(Proches(Versee(3), opaque), "la teinte neuve n'est pas versée au shader");
            Assert.IsTrue(Proches(Versee(4), celleDeLaVoisine) && carte.TeinteDe(voisine) == celleDeLaVoisine, "la voisine a changé de teinte");
            Assert.IsTrue(carte.Retirer(une) && carte.CellulesPosees == 595 && carte.CellulesServies == 596, carte.CellulesPosees + " posées");
            Assert.IsTrue(carte.TeinteDe(une) == null && !carte.Teinter(une, neuve) && !carte.Retirer(une), "une cellule retirée se reteint ou se retire encore");
            carte.Pas(3);
            Assert.AreEqual(0, Versee(3).a, "une cellule retirée garde une teinte : son sol ne rend pas la mer");
            Assert.IsTrue(Proches(Versee(4), celleDeLaVoisine) && carte.CellulesPosees == 595);
        }
        // Les distances à la marque, en km, de chaque texel de la zone d'une cellule élargie de `marge` texels, avec la cellule de chaque texel.
        private List<(float distance, int cellule)> AutourDe(int rang, int marge) {
            TerrainDeCarte t = carte.Terrain; RectInt z = t.ZoneDe(rang); var vus = new List<(float, int)>();
            for (int j = Math.Max(0, z.yMin - marge); j < Math.Min(t.Hauteur, z.yMax + marge); j++)
                for (int i = Math.Max(0, z.xMin - marge); i < Math.Min(t.Largeur, z.xMax + marge); i++) {
                    float x = t.Coin.x + (i + .5f) * t.Pas, y = t.Coin.y + (j + .5f) * t.Pas; vus.Add((carte.DistanceALaMarque(x, y), t.CelluleEn(x, y) - 1));
                }
            return vus;
        }
        // La marque cerne une seule cellule à la fois d'un trait tiré de ses côtés, côte comprise ; elle ne touche ni à sa
        // teinte ni à la palette, et la grille du trait revient au loin quand elle part.
        [Test] public void La_marque_cerne_une_cellule_sans_toucher_a_la_palette() {
            Servir(0, 200, Fixture); CarteLue lue = Lue(out PointCarte o); Poser();
            long une = lue.Cellules[10].CellId, autre = lue.Cellules[300].CellId; var rouge = new Color(0.9f, 0.1f, 0.1f, 0.5f); var bleu = new Color(0.1f, 0.1f, 0.9f, 1f);
            Assert.IsTrue(!carte.Marquer(une, rouge) && carte.Marquee == null && carte.DistanceALaMarque(0, 0) == -1f, "une marque avant la pose");
            Lire(1); TerrainDeCarte t = carte.Terrain; float portee = TerrainDeCarte.PORTEE_DE_LA_MARQUE_KM; int marge = Mathf.CeilToInt(portee / t.Pas) + 2;
            Color teinte = carte.TeinteDe(une).Value, teinteDeLAutre = carte.TeinteDe(autre).Value; Assert.IsNull(carte.Marquee);
            Assert.IsTrue(AutourDe(10, marge).All(v => v.distance == portee), "sans marque, une distance à la marque est mesurée");
            Assert.IsTrue(carte.Marquer(une, rouge) && carte.Marquee == une); carte.Pas(2);
            Assert.IsTrue(Proches(Versee(10), teinte) && Proches(Versee(20), carte.TeinteDe(lue.Cellules[20].CellId).Value), "la marque a touché la palette");
            Assert.AreEqual(new Vector4(t.PremierLieuDe(10) + 1, t.PremierLieuDe(10) + t.LieuxDe(10), 0, 0), Matiere.GetVector("_LieuxMarques"), "le shader ne sait pas quels lieux cerner");
            Assert.IsTrue(Proches(Matiere.GetColor("_CouleurDeLaMarque"), new Color(0.9f, 0.1f, 0.1f, 1f)), "le trait n'a pas la couleur de la marque, opaque");
            // Près du trait : des texels de la cellule et de la mer qui la borde ; plus loin, la portée.
            var autour = AutourDe(10, marge); int dedans = autour.Count(v => v.distance < 1f && v.cellule == 10), enMer = autour.Count(v => v.distance < 1f && v.cellule == -1);
            Assert.IsTrue(dedans > 5 && enMer > 5, dedans + " texels de la cellule et " + enMer + " de mer près du trait : la côte n'est pas cernée");
            Assert.IsTrue(autour.Any(v => v.distance == portee), "échantillon vide : tout est près du trait");
            Assert.IsTrue(AutourDe(300, marge).All(v => v.distance == portee), "une cellule lointaine a une distance à la marque");
            Assert.IsTrue(carte.Marquer(autre, bleu) && carte.Marquee == autre); carte.Pas(3);
            Assert.IsTrue(AutourDe(10, marge).All(v => v.distance == portee), "la cellule d'avant garde le trait : deux marques à la fois");
            Assert.IsTrue(AutourDe(300, marge).Any(v => v.distance < 1f && v.cellule == 300), "la cellule neuve n'est pas cernée");
            Assert.IsTrue(!carte.Marquer(-5, rouge) && carte.Marquee == autre, "un refus a fait tomber la marque d'avant");
            Assert.IsTrue(Proches(Versee(300), teinteDeLAutre), "la marque a couvert la teinte de la cellule");
            carte.Demarquer(); Assert.IsNull(carte.Marquee); carte.Pas(5);
            Assert.IsTrue(AutourDe(300, marge).All(v => v.distance == portee) && Matiere.GetVector("_LieuxMarques").x == -1f, "la marque partie laisse son trait");
            // Une cellule retirée perd sa marque : la mer ne se marque pas.
            Assert.IsTrue(carte.Marquer(une, rouge) && carte.Retirer(une) && carte.Marquee == null && !carte.Marquer(une, rouge), "une cellule retirée reste marquée"); carte.Pas(6);
            Assert.IsTrue(AutourDe(10, marge).All(v => v.distance == portee), "la marque d'une cellule retirée se dessine encore");
        }
        // La cellule sous la souris se dit au shader par ses numéros de texel, une seule à la fois : ni sa teinte ni la marque ne changent. Une cellule que
        // la carte ne dessine pas ne se survole pas.
        [Test] public void Le_survol_dit_une_cellule_sans_toucher_a_la_palette_ni_a_la_marque() {
            Servir(0, 200, Fixture); CarteLue lue = Lue(out PointCarte o); Poser(); long une = lue.Cellules[10].CellId, autre = lue.Cellules[300].CellId; var loin = new Vector4(-1, -1, 0, 0);
            carte.Survoler(une); Assert.IsNull(carte.SousLaSouris, "un survol avant la pose");
            Lire(1); TerrainDeCarte t = carte.Terrain; Vector4 Lieux(int rang) => new Vector4(t.PremierLieuDe(rang) + 1, t.PremierLieuDe(rang) + t.LieuxDe(rang), 0, 0); Color teinte = carte.TeinteDe(une).Value;
            Assert.AreEqual(loin, Matiere.GetVector("_LieuxSurvoles")); Assert.IsTrue(carte.Marquer(autre, Color.red)); carte.Pas(2);
            carte.Survoler(une); carte.Pas(3); Assert.IsTrue(carte.SousLaSouris == une && carte.Marquee == autre); Assert.AreEqual(Lieux(10), Matiere.GetVector("_LieuxSurvoles"), "le shader ne sait pas quels lieux éclaircir"); Assert.AreEqual(Lieux(300), Matiere.GetVector("_LieuxMarques"));
            Assert.IsTrue(Proches(Versee(10), teinte) && carte.TeinteDe(une) == teinte, "le survol a touché la palette");
            carte.Survoler(autre); Assert.AreEqual(Lieux(300), Matiere.GetVector("_LieuxSurvoles")); carte.Survoler(-5); Assert.IsTrue(carte.SousLaSouris == null && Matiere.GetVector("_LieuxSurvoles") == loin, "une cellule que la carte ne dessine pas laisse survolée celle d'avant");
            carte.Survoler(une); Assert.IsTrue(carte.Retirer(une) && carte.SousLaSouris == null && Matiere.GetVector("_LieuxSurvoles") == loin, "une cellule retirée reste survolée");
            carte.Survoler(autre); carte.Survoler(null); Assert.IsTrue(carte.SousLaSouris == null && Matiere.GetVector("_LieuxSurvoles") == loin, "la souris partie, la cellule reste éclaircie");
        }
        // Ce que le joueur voit, à l'image : la terre sous la souris plus claire qu'un instant plus tôt, la marque qui la cerne de sa couleur, le pays désigné éclairci tout entier et
        // bordé en deçà de sa frontière. La terre d'à côté ne change jamais. Vrai de la terre nue, vue de près, comme de celle qu'un mode couvre de ses teintes.
        [TestCase(false)] [TestCase(true)] public void Le_survol_la_marque_et_le_pays_designe_se_voient_a_l_image(bool couverte) {
            const int COTE = 480; objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>(); var cam = new GameObject("Caméra du test").AddComponent<Camera>(); cam.transform.SetParent(objet.transform, false); carte.camera = cam;
            cam.orthographic = true; cam.orthographicSize = 12; cam.nearClipPlane = 1; cam.farClipPlane = 500; cam.transform.SetPositionAndRotation(new Vector3(0, 100, 0), Quaternion.Euler(90, 0, 0)); var ecran = new RenderTexture(COTE, COTE, 24); cam.targetTexture = ecran; cam.aspect = 1;
            try {
                var deux = new CarteLue(2, new[] { Carre(7, 0), Carre(8, 10000) }); carte.Montrer(deux, FormesDeTest.UnLieuParCellule(deux)); var gris = new Color(.3f, .3f, .3f, 1f); carte.Habiller(gris, gris); carte.MontrerLesLiseres(false); carte.CouvrirLaTerre(couverte);
                foreach (long id in new[] { 7L, 8L }) Assert.IsTrue(carte.Teinter(id, gris) && carte.Rattacher(id, id == 7 ? "a" : "b", gris));
                Color[] Image() { Verser(); cam.Render(); var lu = new Texture2D(COTE, COTE, TextureFormat.RGBA32, false); RenderTexture.active = ecran; try { lu.ReadPixels(new Rect(0, 0, COTE, COTE), 0, 0); lu.Apply(); return lu.GetPixels(); } finally { RenderTexture.active = null; UnityEngine.Object.DestroyImmediate(lu); } }
                float En(Color[] image, float x) { Vector3 e = cam.WorldToScreenPoint(new Vector3(x, 0, 0)); return image[(int)e.y * COTE + (int)e.x].grayscale; }
                // Les pixels verts, à l'ouest puis à l'est du côté commun.
                (int ouest, int est) Verts(Color[] image) { int milieu = Mathf.RoundToInt(cam.WorldToScreenPoint(Vector3.zero).x), o = 0, e = 0; for (int k = 0; k < image.Length; k++) if (image[k].g > .45f && image[k].r < .25f && image[k].b < .25f) { if (k % COTE < milieu) o++; else e++; } return (o, e); }
                Color[] nue = Image(); float sept = En(nue, -5), huit = En(nue, 5); Assert.IsTrue(sept > .1f && sept < .7f && Verts(nue) == (0, 0), "échantillon faussé : " + sept + ", " + Verts(nue));
                carte.Survoler(7); Color[] survolee = Image(); Assert.Greater(En(survolee, -5), sept + .05f, "la terre sous la souris ne s'éclaircit pas"); Assert.AreEqual(huit, En(survolee, 5), .01f, "la terre d'à côté a changé");
                carte.Survoler(null); Assert.AreEqual(sept, En(Image(), -5), .01f, "la souris partie, la terre reste éclaircie");
                var vert = new Color(0f, .9f, 0f, 1f); Assert.IsTrue(carte.Marquer(7, vert)); Color[] marquee = Image(); var (o, e) = Verts(marquee); Assert.Greater(o, 4 * COTE / 4, "la terre choisie n'est pas cernée : " + o + " pixels"); Assert.Greater(En(marquee, -5), sept + .02f, "la terre choisie ne s'éclaircit pas"); Assert.AreEqual(huit, En(marquee, 5), .01f, "la terre d'à côté a changé");
                carte.Demarquer(); Assert.AreEqual((0, 0), Verts(Image()), "la marque partie laisse son trait");
                carte.Designer(7, vert); Assert.AreEqual("a", carte.PaysDesigne); Color[] designe = Image(); (o, e) = Verts(designe); Assert.IsTrue(o > COTE / 4 && e == 0, "le pays désigné n'est pas bordé de son côté de la frontière : " + o + " et " + e + " pixels"); Assert.Greater(En(designe, -5), sept + .02f, "le pays désigné ne s'éclaircit pas"); Assert.AreEqual(huit, En(designe, 5), .01f, "le pays d'à côté a changé");
                // Le bord ne suit que la frontière : le long de l'eau, à plus de deux km d'elle, il n'en reste rien.
                int aDeuxKm = Mathf.RoundToInt(cam.WorldToScreenPoint(new Vector3(-2, 0, 0)).x), surLaCote = Enumerable.Range(0, designe.Length).Count(k => k % COTE < aDeuxKm && designe[k].g > .45f && designe[k].r < .25f && designe[k].b < .25f);
                Assert.AreEqual(0, surLaCote, "le bord du pays désigné déborde le long de la côte");
                // Désigné par une terre, le pays est celui qui la tient à l'instant : la terre d'à côté le rejoint, elle s'éclaircit avec lui.
                Assert.IsTrue(carte.Rattacher(8, "a", gris)); Assert.Greater(En(Image(), 5), huit + .02f, "une terre qui rejoint le pays désigné ne s'éclaircit pas");
                carte.Designer(null, vert); Assert.IsNull(carte.PaysDesigne); Color[] rien = Image(); Assert.IsTrue(Verts(rien) == (0, 0) && Mathf.Abs(En(rien, -5) - sept) < .01f, "le pays reste désigné");
            } finally { cam.targetTexture = null; UnityEngine.Object.DestroyImmediate(ecran); }
        }
        // Un éclat couvre la teinte d'autant de cellules qu'on veut, sans la changer, à l'opacité qui le dit au shader ; la
        // marque, un trait, ne le touche pas.
        [Test] public void Un_eclat_couvre_des_cellules_sans_changer_leur_teinte_et_la_marque_ne_le_touche_pas() {
            Servir(0, 200, Fixture); CarteLue lue = Lue(out PointCarte o); Poser();
            long une = lue.Cellules[10].CellId, autre = lue.Cellules[20].CellId; var or = new Color(0.8f, 0.6f, 0.2f, 0.4f); var orOpaque = new Color(0.8f, 0.6f, 0.2f, 1f); var rouge = new Color(0.9f, 0.1f, 0.1f, 1f);
            var orVerse = new Color(0.8f, 0.6f, 0.2f, CarteDessinee.OPACITE_D_ECLAT);
            Assert.IsTrue(!carte.Eclairer(une, or) && carte.EclatDe(une) == null, "un éclat avant la pose");
            Lire(1); Color teinte = carte.TeinteDe(une).Value, teinteDeLAutre = carte.TeinteDe(autre).Value; int maillages = objet.GetComponentsInChildren<MeshFilter>(true).Length;
            Assert.IsTrue(carte.Eclairer(une, or) && carte.Eclairer(autre, or) && !carte.Eclairer(-5, or)); carte.Pas(2);
            Assert.IsTrue(Proches(Versee(10), orVerse) && Proches(Versee(20), orVerse), "deux cellules éclairées ne sont pas versées à la couleur de l'éclat, moins opaque qu'une teinte");
            Assert.IsTrue(carte.TeinteDe(une) == teinte && carte.TeinteDe(autre) == teinteDeLAutre && carte.EclatDe(une) == orOpaque && carte.EclatDe(lue.Cellules[30].CellId) == null, "l'éclat a changé une teinte, ou ne se relit pas");
            Assert.AreEqual(maillages, objet.GetComponentsInChildren<MeshFilter>(true).Length, "un éclat pose un maillage au-dessus du terrain");
            Assert.IsTrue(carte.Marquer(une, rouge)); carte.Pas(3); Assert.IsTrue(Proches(Versee(10), orVerse) && Proches(Versee(20), orVerse), "la marque a touché l'éclat");
            carte.Demarquer(); carte.Pas(4); Assert.IsTrue(Proches(Versee(10), orVerse), "l'éclat ne reste pas quand la marque part");
            carte.Eteindre(une); carte.Pas(5); Assert.IsTrue(Proches(Versee(10), teinte) && Proches(Versee(20), orVerse) && carte.EclatDe(une) == null, "l'éclat éteint ne rend pas la teinte, ou éteint l'autre");
            Assert.IsTrue(carte.Retirer(autre) && carte.EclatDe(autre) == null && !carte.Eclairer(autre, or), "une cellule retirée reste éclairée"); carte.Pas(6);
            Assert.AreEqual(0, Versee(20).a, "l'éclat d'une cellule retirée se dessine encore");
        }
        // Les bornes de la vue : la boîte des cellules, élargie d'une marge de mer, toute dans le terrain levé. Rien ne s'y
        // dessine : ni table, ni filet ; au bord, la mer continue.
        [Test] public void Les_bornes_de_la_vue_tiennent_dans_le_terrain_et_rien_ne_les_dessine() {
            Servir(0, 200, Fixture); Lue(out PointCarte o); Poser(); Assert.AreEqual(new Rect(), carte.Cadre, "des bornes avant la pose");
            Lire(1); TerrainDeCarte t = carte.Terrain; Bounds cellules = t.Boite; float marge = CarteDessinee.MARGE_DU_CADRE_KM; Rect cadre = carte.Cadre;
            Assert.IsTrue(Mathf.Abs(cadre.xMin - (cellules.min.x - marge)) < 1e-3f && Mathf.Abs(cadre.yMin - (cellules.min.z - marge)) < 1e-3f && Mathf.Abs(cadre.xMax - (cellules.max.x + marge)) < 1e-3f && Mathf.Abs(cadre.yMax - (cellules.max.z + marge)) < 1e-3f, "les bornes ne sont pas à leur marge des cellules : " + cadre);
            Assert.IsTrue(cadre.xMin > t.Coin.x && cadre.yMin > t.Coin.y && cadre.xMax < t.Coin.x + t.Largeur * t.Pas && cadre.yMax < t.Coin.y + t.Hauteur * t.Pas, "les bornes de la vue sortent du terrain : la vue montrerait le vide");
            foreach (string disparue in new[] { "_Table", "_Filet", "_Cadre" }) Assert.IsFalse(Matiere.HasProperty(disparue), "le terrain dessine encore " + disparue);
            // Glissé au loin, le point visé s'arrête au coin des bornes ; au plus loin, il revient au milieu de la carte.
            carte.Vue.Zoomer(10, new Vector2(.5f, .5f)); carte.Vue.Glisser(new Vector2(-1e7f, -1e7f), 900f);
            Assert.Less((carte.Vue.Vise - cadre.max).magnitude, 1e-2f, "glissé au nord-est, le point visé n'est pas au coin des bornes : " + carte.Vue.Vise);
            carte.Vue.Zoomer(-1000, new Vector2(.5f, .5f));
            Assert.Less((carte.Vue.Vise - cadre.center).magnitude, 1e-2f, "au plus loin, le point visé n'est pas au milieu des bornes : " + carte.Vue.Vise);
        }
        // Une image rendue par la caméra de la carte, en couleurs franches : au-delà de la coupe la plus à l'est (l'Anatolie),
        // le papier nu. De loin, la terre est un lavis à la teinte de ses lieux, sur ce même papier ; de près elle est nue, et un mode
        // qui la couvre lui rend sa teinte. Au large de Lisbonne, aucun papier nu.
        [Test] public void L_image_montre_la_terre_sa_teinte_et_le_papier_hors_carte() {
            Servir(0, 200, Fixture); Lue(out PointCarte o); Poser(); Lire(1);
            TerrainDeCarte t = carte.Terrain; Vector4 coupe = t.Coupes.OrderByDescending(c => c.x + c.z).First();
            const int L = 800, H = 450; const float LOIN_KM = SolDeCarte.DEMI_DE_LA_FEUILLE_KM, PRES_KM = 60f; var ecran = new RenderTexture(L, H, 24); Camera cam = carte.camera; cam.targetTexture = ecran; cam.aspect = (float)L / H;
            try {
                // Ni liseré ni frontière des pays : seule la teinte des lieux peut verdir la terre.
                var mer = new Color(0f, 0f, .5f, 1f); carte.Habiller(mer, mer); carte.PeindreHorsCarte(Color.white); carte.MontrerLesPays(false);
                foreach (CelluleDeCarte c in carte.Lue.Cellules) carte.Teinter(c.CellId, new Color(0f, .9f, 0f, 1f));
                Color[] Rendre() {
                    carte.Pas(2); cam.Render(); var lu = new Texture2D(L, H, TextureFormat.RGBA32, false); RenderTexture.active = ecran;
                    try { lu.ReadPixels(new Rect(0, 0, L, H), 0, 0); lu.Apply(); return lu.GetPixels(); }
                    finally { RenderTexture.active = null; UnityEngine.Object.DestroyImmediate(lu); }
                }
                int Compter(Func<Color, bool> quoi) => Rendre().Count(quoi);
                // Les couleurs rendues autour d'un point du sol, en km locaux : les 5 × 5 pixels dont il est le centre, pour qu'un
                // trait fin qui passe là ne décide pas seul.
                Color[] Autour(Color[] image, Vector2 point) {
                    Vector3 e = cam.WorldToScreenPoint(objet.transform.TransformPoint(carte.SurLeSol(point.x, point.y, 0f))); var lus = new List<Color>();
                    for (int dy = -2; dy <= 2; dy++) for (int dx = -2; dx <= 2; dx++) lus.Add(image[Mathf.Clamp((int)e.y + dy, 0, H - 1) * L + Mathf.Clamp((int)e.x + dx, 0, L - 1)]);
                    return lus.ToArray();
                }
                bool Papier(Color c) => c.r > .8f && c.b > .65f && c.g < c.r + .04f;
                bool Lave(Color c) => c.g > c.r + .1f && c.g > c.b + .1f;
                bool Vert(Color c) => c.g > c.r + .2f && c.g > c.b + .2f;
                carte.Vue.Changer(cam.aspect); carte.Vue.Centrer(new Vector2((coupe.x + coupe.z) / 2f, (coupe.y + coupe.w) / 2f), LOIN_KM);
                int papier = Compter(Papier), vert = Compter(Lave);
                Assert.Greater(papier, L * H / 20, "au-delà de la coupe de l'Anatolie, le papier ne se voit pas : " + papier + " pixels");
                Assert.Greater(vert, L * H / 20, "de loin, la terre n'a pas la teinte de ses lieux : " + vert + " pixels");
                // La terre ne s'arrête pas sur un trait droit : à 3 km de la coupe, elle a presque pris le papier ; à 30 km, elle a sa teinte, pour
                // que les provinces du bord se lisent.
                Vector2 a = new Vector2(coupe.x, coupe.y), b = new Vector2(coupe.z, coupe.w), milieu = (a + b) / 2f, versLaTerre = new Vector2(b.y - a.y, a.x - b.x).normalized;
                if (t.CelluleEn(milieu.x + 5f * versLaTerre.x, milieu.y + 5f * versLaTerre.y) == 0) versLaTerre = -versLaTerre;
                Vector2 pres = milieu + 3f * versLaTerre, loin = milieu + 30f * versLaTerre, auCoeur = milieu + 150f * versLaTerre;
                Assert.IsTrue(t.CelluleEn(pres.x, pres.y) != 0 && t.CelluleEn(loin.x, loin.y) != 0 && t.CelluleEn(auCoeur.x, auCoeur.y) != 0, "échantillon faussé : les points de l'estompe ne sont pas à terre");
                Color[] image = Rendre(); Color[] presDeLaCoupe = Autour(image, pres), auLoin = Autour(image, loin);
                Assert.GreaterOrEqual(presDeLaCoupe.Count(Papier), 20, "à 3 km de la coupe, la terre garde sa teinte au lieu de s'estomper dans le papier : " + presDeLaCoupe[12]);
                Assert.GreaterOrEqual(auLoin.Count(Lave), 20, "à 30 km de la coupe, la terre s'estompe encore : " + auLoin[12]);
                // De près, la même terre est nue ; couverte, elle retrouve sa teinte.
                carte.Vue.Centrer(auCoeur, PRES_KM); int nue = Compter(Vert); carte.CouvrirLaTerre(true); int couverte = Compter(Vert); carte.CouvrirLaTerre(false);
                Assert.Greater(couverte, L * H / 5, "échantillon vide : un mode qui couvre la terre ne la teint pas de près, " + couverte + " pixels");
                Assert.Less(nue, couverte / 50, "de près, la teinte des lieux couvre encore la terre : " + nue + " pixels sur " + couverte);
                // Contre-épreuve : au large de Lisbonne, la mer et le rivage, sans papier.
                Vector2 lisbonne = new Vector2((float)((2670000 - o.X) / 1000), (float)((1940000 - o.Y) / 1000)); carte.Vue.Centrer(lisbonne, LOIN_KM);
                Assert.AreEqual(0, Compter(Papier), "au large de Lisbonne, la mer se peint en papier");
            } finally { cam.targetTexture = null; UnityEngine.Object.DestroyImmediate(ecran); }
        }
        // Un mode qui se lit par ses teintes n'a pas l'ombre des nuages qui passent sur la carte politique : une même teinte y est la même partout.
        [Test] public void Une_teinte_qui_dit_un_nombre_ne_porte_aucune_ombre_de_nuage() {
            const int COTE = 96; const float DEMI_KM = 50f, GRANDE_KM = 1200f; objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>(); var cam = new GameObject("Caméra du test").AddComponent<Camera>(); cam.transform.SetParent(objet.transform, false); carte.camera = cam;
            cam.orthographic = true; cam.orthographicSize = DEMI_KM; cam.nearClipPlane = 1; cam.farClipPlane = 500; var ecran = new RenderTexture(COTE, COTE, 24); cam.targetTexture = ecran; cam.aspect = 1;
            try {
                double cote = GRANDE_KM * 1000; var coins = new[] { new PointCarte(0, 0), new PointCarte(cote, 0), new PointCarte(cote, cote), new PointCarte(0, cote), new PointCarte(0, 0) }; var une = new CarteLue(1, new[] { new CelluleDeCarte(7, new[] { new PolygoneDeCarte(coins, new IEnumerable<PointCarte>[0]) }, null, null, new VilleDeCarte[0]) });
                carte.CouvrirLaTerre(true); carte.Montrer(une, FormesDeTest.UnLieuParCellule(une)); Assert.IsTrue(carte.Teinter(7, new Color(.55f, .5f, .4f, 1f))); int vues = 0;
                for (float x = -400f; x <= 400f; x += 200f) for (float z = -400f; z <= 400f; z += 200f) {
                    cam.transform.SetPositionAndRotation(new Vector3(x, 100, z), Quaternion.Euler(90, 0, 0)); Verser(); cam.Render(); var lu = new Texture2D(COTE, COTE, TextureFormat.RGBA32, false); RenderTexture.active = ecran; float[] clartes;
                    try { lu.ReadPixels(new Rect(0, 0, COTE, COTE), 0, 0); lu.Apply(); clartes = lu.GetPixels().Select(c => c.grayscale).ToArray(); } finally { RenderTexture.active = null; UnityEngine.Object.DestroyImmediate(lu); }
                    vues++; Assert.Greater(clartes.Min(), .1f, "échantillon faussé : la terre ne se dessine pas"); Assert.Less(clartes.Max() - clartes.Min(), .03f, "autour de " + new Vector2(x, z) + ", une même teinte va de " + clartes.Min() + " à " + clartes.Max());
                }
                Assert.AreEqual(25, vues, "échantillon vide"); Assert.Zero(Shader.GetGlobalFloat("_TerreNuages")); carte.CouvrirLaTerre(false); Assert.AreEqual(1f, Shader.GetGlobalFloat("_TerreNuages"), "la carte politique n'a plus ses nuages");
            } finally { cam.targetTexture = null; UnityEngine.Object.DestroyImmediate(ecran); }
        }
        // Ni l'ombre des bois, ni le blanc de la neige, ni un toit : sous un mode qui retire les arbres et les maisons, une même teinte se lit pareil sur un champ et dans la forêt d'à
        // côté, en juillet et sous la neige, à moins de la moitié d'un pas de son échelle. Sur la carte politique, la même forêt est plus sombre que le même champ, et la neige les blanchit.
        [Test] public void Une_teinte_qui_dit_un_nombre_se_lit_pareil_sur_un_champ_dans_un_bois_et_sous_la_neige() {
            const int COTE = 600; const float DEMI_KM = 45f; var ecran = new RenderTexture(COTE, COTE, 24);
            var gele = ClientPaysage.Relire(System.Text.RegularExpressions.Regex.Replace(EuropeDeTest.Corps(FormesDeTest.PAYSAGE), "\"temperatures_c\":\\[[^\\]]*\\]", "\"temperatures_c\":[" + string.Join(",", Enumerable.Repeat("-12.0", 12)) + "]")); Assert.IsTrue(gele.Presente, gele.Absence);
            try {
                List<Vector2> bois = null, champs = null;
                // Une carte à chaque paysage ; la politique d'abord : ce que ses arbres laissent derrière eux se verrait sous le mode.
                (float bois, float champs, float boisCouverts, float champsCouverts) Clartes(PaysageLu paysage) {
                    if (objet != null) { carte.Arreter(); UnityEngine.Object.DestroyImmediate(objet); } objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>(); var cam = new GameObject("Caméra du test").AddComponent<Camera>(); cam.transform.SetParent(objet.transform, false); carte.camera = cam;
                    cam.orthographic = true; cam.orthographicSize = DEMI_KM; cam.nearClipPlane = 1; cam.farClipPlane = 500; cam.targetTexture = ecran; cam.aspect = 1; carte.MontrerLesPays(false); carte.Montrer(FormesDeTest.CarteOuest, FormesDeTest.FormesOuest, null, null, paysage); carte.Dater(new DateDuMonde(1400, 195), 195); foreach (CelluleDeCarte c in carte.Lue.Cellules) Assert.IsTrue(carte.Teinter(c.CellId, new Color(.55f, .5f, .4f, 1f)));
                    TerrainDeCarte t = carte.Terrain; PointCarte ville = paysage.De(FormesDeTest.PAMPELUNE).Lieux[0].Place; float x = (float)((ville.X - t.Origine.X) / 1000), z = (float)((ville.Y - t.Origine.Y) / 1000); cam.transform.SetPositionAndRotation(new Vector3(x, 100, z), Quaternion.Euler(90, 0, 0));
                    // Les places où le sol ne montre que cela, à un km à la ronde.
                    List<Vector2> Partout(int part) { var l = new List<Vector2>(); for (float i = x - .9f * DEMI_KM; i <= x + .9f * DEMI_KM; i += 1f) for (float j = z - .9f * DEMI_KM; j <= z + .9f * DEMI_KM; j += 1f) { bool la = true; for (int a = -1; a <= 1; a++) for (int b = -1; b <= 1; b++) la &= t.LieuEn(i + a, j + b) != 0 && carte.Couvert.En(i + a, j + b) == part; if (la) l.Add(new Vector2(i, j)); } return l; }
                    bois ??= Partout(CouvertDeCarte.BOIS); champs ??= Partout(CouvertDeCarte.CHAMPS); Assert.IsTrue(bois.Count > 50 && champs.Count > 20, "échantillon vide : " + bois.Count + " bois, " + champs.Count + " champs");
                    (float, float) Voir() {
                        Verser(); cam.Render(); var lu = new Texture2D(COTE, COTE, TextureFormat.RGBA32, false); RenderTexture.active = ecran;
                        try { lu.ReadPixels(new Rect(0, 0, COTE, COTE), 0, 0); lu.Apply(); float En(Vector2 p) { Vector3 e = cam.WorldToScreenPoint(new Vector3(p.x, 0, p.y)); return lu.GetPixel((int)e.x, (int)e.y).grayscale; } return (bois.Average(En), champs.Average(En)); } finally { RenderTexture.active = null; UnityEngine.Object.DestroyImmediate(lu); }
                    }
                    var (n, m) = Voir(); carte.CouvrirLaTerre(true, false); var (o, p) = Voir(); return (n, m, o, p);
                }
                var ete = Clartes(FormesDeTest.PaysageOuest); var neige = Clartes(gele.Donnees); string dit = "bois et champ : " + ete + " en juillet, " + neige + " sous la neige"; TestContext.Out.WriteLine(dit);
                Assert.Greater(ete.champs, ete.bois + .08f, "échantillon faussé : " + dit); Assert.Greater(neige.champs, ete.champs + .15f, "échantillon faussé : " + dit); Assert.Greater(ete.boisCouverts, .1f, "échantillon faussé : " + dit);
                float[] lues = { ete.boisCouverts, ete.champsCouverts, neige.boisCouverts, neige.champsCouverts }; Assert.Less(lues.Max() - lues.Min(), .05f, "une même teinte se lit de plusieurs façons ; " + dit);
            } finally { if (carte != null && carte.camera != null) carte.camera.targetTexture = null; UnityEngine.Object.DestroyImmediate(ecran); }
        }
        // La plume laisse voir l'eau : à la plus basse hauteur de la feuille comme plus haut, aucune montagne, aucun bois ne monte sur un lac assez large pour se lire. Cinq lacs témoins
        // dans les vraies Alpes, en montagne et en plaine, sans un village : lui se dessine à sa place, même au bord de l'eau. Puis cinq mers que la terre enferme, comme le Léman que le
        // service découpe dans elle : la Navarre moins cinq de ses lieux.
        [TestCase(SolDeCarte.DEMI_DE_LA_FEUILLE_KM, false)] [TestCase(260f, false)] [TestCase(SolDeCarte.DEMI_DE_LA_FEUILLE_KM, true)] [TestCase(260f, true)] [TestCase(450f, true)] public void Aucun_dessin_de_la_feuille_ne_couvre_un_lac(float demi, bool decoupes) {
            const int COTE = 900; const float AU_LARGE_KM = 1.5f; var ecran = new RenderTexture(COTE, COTE, 24); objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>(); var cam = new GameObject("Caméra du test").AddComponent<Camera>(); cam.transform.SetParent(objet.transform, false);
            carte.camera = cam; cam.orthographic = true; cam.orthographicSize = demi; cam.nearClipPlane = 1; cam.farClipPlane = 500; cam.targetTexture = ecran; cam.aspect = 1;
            var desert = ClientPaysage.Relire(System.Text.RegularExpressions.Regex.Replace(EuropeDeTest.Corps(FormesDeTest.PAYSAGE), "\"maisons\":\\d+", "\"maisons\":0")); Assert.IsTrue(desert.Presente, desert.Absence);
            LacDeLAtlas Lac(double est, double nord) => new LacDeLAtlas(null, 300, Enumerable.Range(0, 32).Select(k => k * Math.PI / 16).Select(a => new PointCarte(1000 * (est + 13 * Math.Cos(a)), 1000 * (nord + 6 * Math.Sin(a)))));
            var lacs = decoupes ? new LacDeLAtlas[0] : new[] { Lac(4120, 2433), Lac(4211, 2542), Lac(4223, 2428), Lac(4119, 2348), Lac(4309, 2477) }; var atlas = new AtlasLu(null, new FleuveDeLAtlas[0], new NomDeLAtlas[0], new NomDeLAtlas[0], new SiegeDeLAtlas[0], new VilleDUnSiege[0], new CoursDeLAtlas[0], lacs);
            var otes = new HashSet<long> { 1, 4, 8, 17, 18 }; FormesLues entieres = FormesDeTest.FormesOuest, formes = decoupes ? new FormesLues(entieres.Version, entieres.Cellules.Select(c => c.CellId != FormesDeTest.PAMPELUNE ? c : new FormeDeCellule(c.CellId, c.Contour, c.Lieux.Where(l => !otes.Contains(l.Rang))))) : entieres;
            try {
                carte.MontrerLesPays(false); carte.Montrer(FormesDeTest.CarteOuest, formes, ReliefDeCarte.Lire(ReliefDeCarte.Octets()), atlas, desert.Donnees); carte.Dater(new DateDuMonde(1400, 195), 195); foreach (CelluleDeCarte c in carte.Lue.Cellules) Assert.IsTrue(carte.Teinter(c.CellId, new Color(.55f, .5f, .4f, 1f)));
                // Les places d'eau, loin des rives.
                TerrainDeCarte t = carte.Terrain; EauxDeCarte eaux = EauxDeCarte.Ranger(t, atlas.Cours, atlas.Lacs); var larges = new List<Vector2>();
                TerrainDeCarte entier = FormesDeTest.TerrainOuest; int cellule = FormesDeTest.CarteOuest.Cellules.ToList().FindIndex(c => c.CellId == FormesDeTest.PAMPELUNE); bool Terre(float x, float z) => t.LieuEn(x, z) != 0;
                bool Otee(float x, float z) { int n = entier.LieuEn(x, z); return n != 0 && entier.CelluleDuLieu(n - 1) == cellule && otes.Contains(entier.RangDuLieu(n - 1)) && !Terre(x, z) && !Terre(x - AU_LARGE_KM, z) && !Terre(x + AU_LARGE_KM, z) && !Terre(x, z - AU_LARGE_KM) && !Terre(x, z + AU_LARGE_KM); }
                for (int j = 0; j < t.Hauteur; j++) for (int i = 0; i < t.Largeur; i++) { float x = t.Coin.x + (i + .5f) * t.Pas, z = t.Coin.y + (j + .5f) * t.Pas; if (decoupes ? Otee(x, z) : Terre(x, z) && eaux.AuLac(t, x, z) < -AU_LARGE_KM) larges.Add(new Vector2(x, z)); }
                Assert.Greater(larges.Count, 400, "échantillon vide : " + larges.Count + " places d'eau"); var milieu = new Vector2(larges.Average(p => p.x), larges.Average(p => p.y)); cam.transform.SetPositionAndRotation(new Vector3(milieu.x, 100, milieu.y), Quaternion.Euler(90, 0, 0));
                Color[] Rendre() {
                    Verser(); cam.Render(); var lu = new Texture2D(COTE, COTE, TextureFormat.RGBA32, false); RenderTexture.active = ecran;
                    try { lu.ReadPixels(new Rect(0, 0, COTE, COTE), 0, 0); lu.Apply(); return lu.GetPixels(); } finally { RenderTexture.active = null; UnityEngine.Object.DestroyImmediate(lu); }
                }
                // La même feuille, puis sans un dessin : une ville y tiendrait toute la place.
                Color[] dessinee = Rendre(); carte.Sol.Dessins.Reserver(new[] { new Vector3(milieu.x, milieu.y, 1e6f) }); Color[] nue = Rendre(); bool Differe(int k) => Mathf.Abs(dessinee[k].grayscale - nue[k].grayscale) > .04f;
                int dessines = Enumerable.Range(0, nue.Length).Count(Differe), vus = 0, couverts = 0; foreach (Vector2 p in larges) { Vector3 e = cam.WorldToScreenPoint(new Vector3(p.x, 0, p.y)); if (e.x < 2 || e.y < 2 || e.x > COTE - 3 || e.y > COTE - 3) continue; vus++; if (Differe((int)e.y * COTE + (int)e.x)) couverts++; }
                string dit = "à " + demi + " km : " + couverts + " places d'eau couvertes sur " + vus + ", " + dessines + " pixels dessinés"; TestContext.Out.WriteLine(dit); Assert.IsTrue(vus > 400 && dessines > COTE * COTE / 40, "échantillon faussé ; " + dit); Assert.LessOrEqual(couverts, vus / 50, "la plume couvre un lac ; " + dit);
            } finally { cam.targetTexture = null; UnityEngine.Object.DestroyImmediate(ecran); }
        }
        // Ce que le joueur choisit, désigne ou survole se lit par-dessus les dessins de la feuille. La plus haute des terres témoins porte des montagnes partout : chaque trait y garde les
        // pixels qu'il a sur la même feuille sans un dessin, la terre survolée s'éclaircit avec ses montagnes, et une frontière s'y devine.
        [TestCase(SolDeCarte.DEMI_DE_LA_FEUILLE_KM)] [TestCase(260f)] [TestCase(450f)] public void Ce_que_l_ecran_trace_se_lit_par_dessus_les_dessins_de_la_feuille(float demi) {
            const int COTE = 900; var ecran = new RenderTexture(COTE, COTE, 24); objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>(); var cam = new GameObject("Caméra du test").AddComponent<Camera>(); cam.transform.SetParent(objet.transform, false);
            carte.camera = cam; cam.orthographic = true; cam.orthographicSize = demi; cam.nearClipPlane = 1; cam.farClipPlane = 500; cam.targetTexture = ecran; cam.aspect = 1;
            try {
                carte.Montrer(FormesDeTest.CarteOuest, FormesDeTest.FormesOuest, ReliefDeCarte.Lire(ReliefDeCarte.Octets()), null, FormesDeTest.PaysageOuest); carte.Dater(new DateDuMonde(1400, 195), 195); TerrainDeCarte t = carte.Terrain;
                // La cellule la plus haute, et son lieu le plus haut perché.
                var places = new List<(int cellule, int lieu, float x, float z, float haut)>();
                for (int j = 0; j < t.Hauteur; j += 3) for (int i = 0; i < t.Largeur; i += 3) { float x = t.Coin.x + (i + .5f) * t.Pas, z = t.Coin.y + (j + .5f) * t.Pas; int n = t.LieuEn(x, z); if (n != 0) places.Add((t.CelluleDuLieu(n - 1), n - 1, x, z, t.Altitude(x, z))); }
                var haute = places.GroupBy(p => p.cellule).Where(g => g.Count() > 200).OrderByDescending(g => g.Average(p => p.haut)).First(); int perche = haute.GroupBy(p => p.lieu).Where(g => g.Count() > 10).OrderByDescending(g => g.Average(p => p.haut)).First().Key;
                long terre = carte.Lue.Cellules[haute.Key].CellId; var milieu = new Vector2(haute.Average(p => p.x), haute.Average(p => p.z)); cam.transform.SetPositionAndRotation(new Vector3(milieu.x, 100, milieu.y), Quaternion.Euler(90, 0, 0));
                Color[] Rendre() {
                    Verser(); cam.Render(); var lu = new Texture2D(COTE, COTE, TextureFormat.RGBA32, false); RenderTexture.active = ecran;
                    try { lu.ReadPixels(new Rect(0, 0, COTE, COTE), 0, 0); lu.Apply(); return lu.GetPixels(); } finally { RenderTexture.active = null; UnityEngine.Object.DestroyImmediate(lu); }
                }
                // La feuille, puis la même sans un dessin : une ville y tiendrait toute la place.
                (Color[] dessinee, Color[] nue) Voir() { carte.Sol.Dessins.Reserver(new Vector3[0]); Color[] dessinee = Rendre(); carte.Sol.Dessins.Reserver(new[] { new Vector3(milieu.x, milieu.y, 1e6f) }); return (dessinee, Rendre()); }
                var (avec, sans) = Voir(); bool Couvert(int k) => Mathf.Abs(avec[k].grayscale - sans[k].grayscale) > .04f; var dit = new List<string>(); var fautes = new List<string>();
                // Un trait d'une encre franche : le cœur du trait sur la feuille nue, ce qu'un dessin en couvre, et ce qui s'en voit quand la feuille est dessinée.
                void Juger(string quoi, Color encre, Action tracer, Action effacer, float lisible = .3f) {
                    float Franchise(Color c) { float porte = 1f, autre = 0f; for (int b = 0; b < 3; b++) if (encre[b] > .5f) porte = Mathf.Min(porte, c[b]); else autre = Mathf.Max(autre, c[b]); return porte - autre; }
                    tracer(); var (dessinee, nue) = Voir(); effacer(); int traces = 0, dessous = 0, vus = 0; for (int k = 0; k < nue.Length; k++) if (Franchise(nue[k]) > .5f && Franchise(sans[k]) < .3f) { traces++; if (Couvert(k)) dessous++; if (Franchise(dessinee[k]) > Mathf.Max(lisible, Franchise(avec[k]) + .1f)) vus++; }
                    string compte = quoi + " : " + vus + " pixels vus sur " + traces + ", dont " + dessous + " sous un dessin"; dit.Add(compte); if (traces < 60 || dessous < traces / 8) fautes.Add("échantillon faussé, " + compte); else if (vus < .97f * traces) fautes.Add(compte);
                }
                Juger("le contour de la terre choisie", new Color(1, 0, 1), () => carte.Marquer(terre, new Color(1, 0, 1)), carte.Demarquer);
                Juger("la bande du pays désigné", new Color(0, 1, 0), () => carte.Designer(terre, new Color(0, 1, 0)), () => carte.Designer(null, Color.white));
                carte.EncrerLesCercles(new Color(0, 1, 1)); Juger("le cercle du lieu survolé", new Color(0, 1, 1), () => carte.DesignerLeLieu((terre, t.RangDuLieu(perche))), () => carte.DesignerLeLieu(null));
                Color noir = Color.black, rouge = new Color(1, 0, 0); carte.Encrer(noir, noir, noir, noir); (avec, sans) = Voir(); Juger("les frontières", rouge, () => carte.Encrer(noir, noir, rouge, noir), () => carte.Encrer(noir, noir, noir, noir), .2f);
                // Ce que gagnent en clarté les pixels de la cellule survolée qu'un dessin couvre, et les mêmes sur la feuille nue.
                carte.Survoler(terre); var (claire, nueClaire) = Voir(); carte.Survoler(null); double gagne = 0, attendu = 0; int pris = 0;
                for (int k = 0; k < avec.Length; k++) { if (!Couvert(k)) continue; Vector3 p = cam.ScreenToWorldPoint(new Vector3(k % COTE + .5f, k / COTE + .5f, 100)); int n = t.LieuEn(p.x, p.z); if (n == 0 || t.CelluleDuLieu(n - 1) != haute.Key) continue; pris++; gagne += claire[k].grayscale - avec[k].grayscale; attendu += nueClaire[k].grayscale - sans[k].grayscale; }
                string clarte = "la terre survolée : " + pris + " pixels dessinés, plus clairs de " + (gagne / Math.Max(1, pris)).ToString("0.000") + ", et de " + (attendu / Math.Max(1, pris)).ToString("0.000") + " sans dessin"; dit.Add(clarte);
                if (pris < 300 || attendu < .02 * pris) fautes.Add("échantillon faussé, " + clarte); else if (gagne < .6 * attendu) fautes.Add(clarte);
                TestContext.Out.WriteLine(string.Join("\n", dit)); Assert.IsEmpty(fautes, "à " + demi + " km, les dessins couvrent ce que l'écran trace ; " + string.Join(" ; ", fautes));
            } finally { cam.targetTexture = null; UnityEngine.Object.DestroyImmediate(ecran); }
        }
        // Des maisons couvrent-elles cette place, ou son bord ?
        private bool SousUnBourg(float x, float z) => carte.BourgDessineEn(x, z) is (PlanDeBourg plan, float rayon) && (new Vector2(plan.X, plan.Z) - new Vector2(x, z)).magnitude < 1.4f * rayon;
        // Au plus près, les labours d'un finage se voient raie par raie sur la carte politique ; sous un mode, ils se liraient comme des courbes de niveau, et la teinte y est unie.
        [Test] public void Une_teinte_qui_dit_un_nombre_ne_montre_aucune_raie_de_labour() {
            const int COTE = 720; const float DEMI_KM = 8f; var ecran = new RenderTexture(COTE, COTE, 24); objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>(); var cam = new GameObject("Caméra du test").AddComponent<Camera>(); cam.transform.SetParent(objet.transform, false);
            carte.camera = cam; cam.orthographic = true; cam.orthographicSize = DEMI_KM; cam.nearClipPlane = 1; cam.farClipPlane = 500; cam.targetTexture = ecran; cam.aspect = 1; PaysageLu paysage = FormesDeTest.PaysageOuest;
            try {
                carte.MontrerLesPays(false); carte.Montrer(FormesDeTest.CarteOuest, FormesDeTest.FormesOuest, null, null, paysage); carte.Dater(new DateDuMonde(1400, 195), 195); foreach (CelluleDeCarte c in carte.Lue.Cellules) Assert.IsTrue(carte.Teinter(c.CellId, new Color(.55f, .5f, .4f, 1f)));
                TerrainDeCarte t = carte.Terrain; var champs = new List<Vector2>();
                foreach (var lieu in paysage.De(FormesDeTest.PAMPELUNE).Lieux) {
                    float x = (float)((lieu.Place.X - t.Origine.X) / 1000), z = (float)((lieu.Place.Y - t.Origine.Y) / 1000);
                    for (float i = x - 12f; i <= x + 12f; i += .5f) for (float j = z - 12f; j <= z + 12f; j += .5f) if (t.LieuEn(i, j) != 0 && carte.Couvert.En(i, j) == CouvertDeCarte.CHAMPS && !SousUnBourg(i, j)) champs.Add(new Vector2(i, j));
                }
                Assert.Greater(champs.Count, 100, "échantillon vide : aucun champ autour de Pampelune"); Vector2 milieu = champs.OrderByDescending(c => champs.Count(d => Mathf.Abs(c.x - d.x) < 3f && Mathf.Abs(c.y - d.y) < 3f)).First();
                cam.transform.SetPositionAndRotation(new Vector3(milieu.x, 100, milieu.y), Quaternion.Euler(90, 0, 0)); var vus = champs.Where(c => Mathf.Abs(c.x - milieu.x) < .8f * DEMI_KM && Mathf.Abs(c.y - milieu.y) < .8f * DEMI_KM).ToList(); Assert.Greater(vus.Count, 40, "échantillon vide : " + vus.Count + " champs vus");
                // Ce qui change d'un pixel à ses voisins, à deux pixels de là : une raie en change, une ombre du relief non.
                float Raies() {
                    Verser(); cam.Render(); var lu = new Texture2D(COTE, COTE, TextureFormat.RGBA32, false); RenderTexture.active = ecran;
                    try {
                        lu.ReadPixels(new Rect(0, 0, COTE, COTE), 0, 0); lu.Apply(); float somme = 0; int n = 0;
                        foreach (Vector2 c in vus) { Vector3 e = cam.WorldToScreenPoint(new Vector3(c.x, 0, c.y)); for (int a = -6; a <= 6; a += 3) for (int b = -6; b <= 6; b += 3) { int u = (int)e.x + a, v = (int)e.y + b; float ici = lu.GetPixel(u, v).grayscale; somme += Mathf.Abs(ici - .5f * (lu.GetPixel(u - 2, v).grayscale + lu.GetPixel(u + 2, v).grayscale)) + Mathf.Abs(ici - .5f * (lu.GetPixel(u, v - 2).grayscale + lu.GetPixel(u, v + 2).grayscale)); n++; } }
                        return somme / n;
                    } finally { RenderTexture.active = null; UnityEngine.Object.DestroyImmediate(lu); }
                }
                float politique = Raies(); carte.CouvrirLaTerre(true, false); float couverte = Raies(); string dit = "raies : " + politique + " sur la carte politique, " + couverte + " sous un mode"; TestContext.Out.WriteLine(dit);
                Assert.Greater(politique, .02f, "échantillon faussé : " + dit); Assert.Less(couverte, .003f, "les labours se lisent sous un mode ; " + dit);
            } finally { cam.targetTexture = null; UnityEngine.Object.DestroyImmediate(ecran); }
        }
        // Teintes à toute hauteur, liseré, papier hors carte : des réglages du terrain, donnés avant ou après la pose.
        [Test] public void Les_modes_du_terrain_se_reglent_avant_comme_apres_la_pose() {
            Servir(0, 200, Fixture); Lue(out PointCarte o); Poser();
            carte.CouvrirLaTerre(true); carte.MontrerLesLiseres(false); carte.PeindreHorsCarte(new Color(.9f, .8f, .7f, .2f));
            Lire(1);
            Assert.IsTrue(carte.TerreCouverte && Matiere.GetFloat("_TeinteToujours") == 1f && Matiere.GetFloat("_ForceDesLiseres") == 0f && !carte.LiseresMontres, "un réglage donné avant la pose est perdu");
            Assert.IsTrue(Proches(Matiere.GetColor("_Papier"), new Color(.9f, .8f, .7f, 1f)), "le papier n'est pas versé, opaque");
            Texture horsCarte = Matiere.GetTexture("_HorsCarte"); Assert.IsTrue(horsCarte != null && horsCarte.width == carte.Terrain.LargeurDuLarge && horsCarte.height == carte.Terrain.HauteurDuLarge, "la mer hors carte n'a pas la grille du large");
            carte.CouvrirLaTerre(false); carte.MontrerLesLiseres(true);
            Assert.IsTrue(!carte.TerreCouverte && Matiere.GetFloat("_TeinteToujours") == 0f && Matiere.GetFloat("_ForceDesLiseres") == 1f && carte.PaysMontres, "la terre nue et le liseré ne reviennent pas");
        }
        // L'habillage donné avant la pose est celui du terrain qui naît ; donné après, il change le terrain posé.
        [Test] public void L_habillage_change_la_mer_et_le_rivage() {
            Servir(0, 200, Fixture); Attendue(out int servies); Poser();
            Color mer = new Color(0.1f, 0.2f, 0.3f, 1f), rivage = new Color(0.4f, 0.5f, 0.6f, 1f);
            carte.Habiller(mer, rivage); Lire(1);
            Material mat = Matiere;
            Assert.IsTrue(mat.GetColor("_Mer") == mer && mat.GetColor("_Rivage") == rivage, "l'habillage donné avant la pose est perdu : " + mat.GetColor("_Mer"));
            carte.Habiller(rivage, mer);
            Assert.IsTrue(Matiere == mat && mat.GetColor("_Mer") == rivage && mat.GetColor("_Rivage") == mer, "l'habillage ne change pas le terrain posé : " + mat.GetColor("_Mer"));
            Assert.IsTrue(carte.CellulesPosees == servies && TerrainsSousLaCarte == 1);
        }
        // Une carte déjà lue se pose sans service ni caméra : le terrain se lève sur place, une seule fois.
        [Test] public void Une_carte_deja_lue_se_pose_sans_service() {
            objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>();
            Assert.IsTrue(carte.CellulesServies == -1 && carte.CellulesPosees == 0 && carte.Terrain == null && carte.Lue == null && carte.Origine == null && TerrainsSousLaCarte == 0, "une carte avant la pose");
            var lue = new CarteLue(2, new[] { Carre(7, 0), Carre(8, 10000) }); carte.Montrer(lue, FormesDeTest.UnLieuParCellule(lue));
            Assert.IsTrue(carte.CellulesServies == 2 && carte.CellulesPosees == 2 && carte.Terrain != null && carte.Lue == lue && carte.Formes != null && TerrainsSousLaCarte == 1, carte.CellulesPosees + " posées, " + TerrainsSousLaCarte + " terrain(s)");
            Assert.IsTrue(carte.Origine.HasValue && carte.Origine.Value.X == 10000 && carte.Origine.Value.Y == 5000, "l'origine n'est pas le centre des deux terres");
            Assert.IsTrue(carte.TexteAffiche == null && carte.Vue == null && carte.camera == null && !carte.LectureEnVol, "une carte montrée a créé une caméra, un texte ou une lecture");
            Assert.AreEqual((Color32)MaillageDeCarte.CouleurSansPuissance, (Color32)carte.TeinteDe(7).Value); Assert.IsTrue(Proches(Versee(0), MaillageDeCarte.CouleurSansPuissance) && Proches(Versee(1), MaillageDeCarte.CouleurSansPuissance));
            Assert.IsTrue(carte.CelluleSous(new Vector3(-5, 0, 0)).CellId == 7 && carte.CelluleSous(new Vector3(5, 0, 0)).CellId == 8 && carte.CelluleSous(new Vector3(50, 0, 0)) == null, "les terres ne sont pas où la carte les dessine");
            Assert.IsTrue(carte.Terrain.CelluleEn(-5, 0) == 1 && carte.Terrain.CelluleEn(5, 0) == 2 && carte.Terrain.CelluleEn(50, 0) == 0, "le terrain ne porte pas les terres à leur rang");
            TerrainDeCarte terrain = carte.Terrain; var seconde = new CarteLue(1, new[] { Carre(9, 0) }); carte.Montrer(seconde, FormesDeTest.UnLieuParCellule(seconde));
            Assert.IsTrue(carte.Terrain == terrain && carte.CellulesServies == 2 && TerrainsSousLaCarte == 1 && carte.TeinteDe(9) == null, "une seconde carte a remplacé la première");
        }
        // Verse au shader ce qui a changé, comme le fait chaque image du jeu.
        private void Verser() => typeof(CarteDessinee).GetMethod("LateUpdate", BindingFlags.Instance | BindingFlags.NonPublic).Invoke(carte, null);
        // L'indice de pays versé au shader pour le lieu de ce numéro, et la couleur de liseré versée à cet indice.
        private int PaysVerse(int lieu) { var table = (Texture2D)Matiere.GetTexture("_Pays"); return Mathf.RoundToInt(table.GetPixel((lieu + 1) % table.width, (lieu + 1) / table.width).r * 65535f); }
        private Color32 LisereVerse(int indice) { var table = (Texture2D)Matiere.GetTexture("_TeintesDesPays"); return table.GetPixel(indice % table.width, indice / table.width); }
        // Deux terres de 10 km accolées, 7 à l'ouest et 8 à l'est : leur côté commun est en x = 0, la terre va de
        // z = -5 à z = 5, et les centres des texels d'un km tombent sur les demi-entiers.
        [Test] public void La_frontiere_suit_le_pays_de_chaque_terre() {
            float loin = TerrainDeCarte.PORTEE_DES_FRONTIERES_KM; Color32 rouge = Color.red, bleu = Color.blue, vert = Color.green;
            objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>();
            Assert.IsTrue(carte.DistanceALaFrontiere(0, 0) == -1f && !carte.Rattacher(7, "a", Color.red) && carte.PaysDe(7) == null, "une carte avant la pose a des pays ou des frontières");
            var deux = new CarteLue(2, new[] { Carre(7, 0), Carre(8, 10000) }); carte.Montrer(deux, FormesDeTest.UnLieuParCellule(deux));
            Assert.IsTrue(carte.PaysDe(7) == null && carte.PaysDe(8) == null && carte.DistanceALaFrontiere(-.5f, .5f) == loin, "deux terres sans puissance ont une frontière : " + carte.DistanceALaFrontiere(-.5f, .5f));
            Assert.IsTrue(carte.Rattacher(7, "a", Color.red) && carte.Rattacher(8, "b", Color.blue) && carte.PaysDe(7) == "a" && carte.PaysDe(8) == "b", "les terres ne sont pas rattachées");
            // La distance à la frontière est celle du côté commun, des deux côtés ; la côte n'est pas une frontière.
            foreach (float x in new[] { -3.5f, -.5f, .5f, 3.5f }) Assert.AreEqual(Mathf.Abs(x), carte.DistanceALaFrontiere(x, .5f), .1f, "en x = " + x);
            Assert.AreEqual(9.5f, carte.DistanceALaFrontiere(-9.5f, .5f), .1f, "au rivage, la frontière n'est pas celle du côté commun");
            Assert.AreEqual(loin, carte.DistanceALaFrontiere(.5f, 5.5f), "une frontière est mesurée en mer");
            // Les tables versées au shader : l'indice du pays à la case de la cellule, la couleur du liseré à la case du pays.
            Verser(); int a = PaysVerse(0), b = PaysVerse(1);
            Assert.IsTrue(a > 0 && b > 0 && a != b, "indices versés : " + a + ", " + b);
            Assert.IsTrue(Proches(LisereVerse(a), rouge) && Proches(LisereVerse(b), bleu) && LisereVerse(0).a == 0, "liserés versés : " + LisereVerse(a) + ", " + LisereVerse(b) + ", sans pays " + LisereVerse(0));
            // Contre-épreuve : un seul pays, aucune frontière ; elle revient avec le second pays.
            Assert.IsTrue(carte.Rattacher(8, "a", Color.red)); Assert.AreEqual(loin, carte.DistanceALaFrontiere(-.5f, .5f), "une frontière au milieu d'un pays");
            Verser(); Assert.AreEqual(PaysVerse(0), PaysVerse(1), "deux terres du même pays n'ont pas le même indice versé");
            Assert.IsTrue(carte.Rattacher(8, "b", Color.blue)); Assert.AreEqual(.5f, carte.DistanceALaFrontiere(-.5f, .5f), .1f, "la frontière n'est pas revenue");
            // Une terre sans pays a une frontière avec celle d'un pays, aucune avec une autre terre sans pays.
            Assert.IsTrue(carte.Rattacher(8, null, Color.clear) && carte.PaysDe(8) == null); Assert.AreEqual(.5f, carte.DistanceALaFrontiere(.5f, .5f), .1f, "pas de frontière entre un pays et une terre sans pays");
            Verser(); Assert.AreEqual(0, PaysVerse(1), "une terre sans pays a un indice de pays");
            Assert.IsTrue(carte.Rattacher(7, "", Color.clear) && carte.PaysDe(7) == null); Assert.AreEqual(loin, carte.DistanceALaFrontiere(.5f, .5f), "une frontière entre deux terres sans pays");
            Assert.IsFalse(carte.Rattacher(-5, "a", Color.red), "une cellule non servie a été rattachée");
            // Plus de pays que la table n'a de cases : elle se resserre sur ceux qui tiennent une terre, sans en mêler deux.
            Assert.IsTrue(carte.Rattacher(7, "a", Color.red)); int cases = Matiere.GetTexture("_Pays").width * Matiere.GetTexture("_Pays").height, pays = cases + 44;
            for (int k = 0; k < pays; k++) Assert.IsTrue(carte.Rattacher(8, "p" + k, Color.green), "p" + k);
            Assert.IsTrue(carte.PaysDe(7) == "a" && carte.PaysDe(8) == "p" + (pays - 1), carte.PaysDe(7) + ", " + carte.PaysDe(8));
            Assert.AreEqual(.5f, carte.DistanceALaFrontiere(-.5f, .5f), .1f, "la table resserrée a perdu la frontière");
            Verser(); a = PaysVerse(0); b = PaysVerse(1);
            Assert.IsTrue(a > 0 && b > 0 && a != b && a < cases && b < cases && Proches(LisereVerse(a), rouge) && Proches(LisereVerse(b), vert), "après " + pays + " pays : indices " + a + " et " + b + ", liserés " + LisereVerse(a) + " et " + LisereVerse(b));
            // Une cellule retirée n'a plus de pays et ne fait plus de frontière.
            Assert.IsTrue(carte.Retirer(8) && carte.PaysDe(8) == null && !carte.Rattacher(8, "b", Color.blue), "une cellule retirée garde un pays");
            Assert.AreEqual(loin, carte.DistanceALaFrontiere(-.5f, .5f), "une frontière avec une cellule retirée");
        }
        // Un shader ne se compile qu'à son premier dessin : une erreur y laisse la carte sans un trait, ou sans un nom, et
        // tous les autres tests verts. Les passes de chaque shader de la carte sont donc compilées ici, et aucune ne rend d'erreur.
        [Test] public void Le_shader_du_terrain_se_compile_sans_erreur() => Compiler(CarteDessinee.SHADER_DU_TERRAIN, 2);
        [Test] public void Le_shader_des_noms_se_compile_sans_erreur() => Compiler("Forge/NomDeCarte", 1);
        [Test] public void Le_shader_des_figurines_se_compile_sans_erreur() => Compiler(FormesDeCarte.SHADER, 2);
        [Test] public void Le_shader_des_arbres_se_compile_sans_erreur() => Compiler(ArbresDeCarte.SHADER, 3);
        [Test] public void Le_shader_des_bourgs_se_compile_sans_erreur() => Compiler(BourgsDeCarte.SHADER, 3);
        [Test] public void Le_shader_des_fumees_se_compile_sans_erreur() => Compiler(BourgsDeCarte.SHADER_DES_FUMEES, 1);
        [Test] public void Le_shader_des_abords_des_bourgs_se_compile_sans_erreur() => Compiler(BourgsDeCarte.SHADER_DES_ABORDS, 1);
        [Test] public void Le_shader_des_dessins_a_la_plume_se_compile_sans_erreur() => Compiler(DessinsDeCarte.SHADER, 1);
        [Test] public void Le_shader_des_traits_de_l_ecran_se_compile_sans_erreur() => Compiler(SolDeCarte.SHADER_DES_TRAITS, 1);
        [Test] public void Le_shader_des_villes_en_miniature_se_compile_sans_erreur() => Compiler(VignettesDeCarte.SHADER, 1);
        [Test] public void Le_shader_des_armees_se_compile_sans_erreur() => Compiler(TroupesDeCarte.SHADER, 4);
        [Test] public void Le_shader_des_routes_des_marchands_se_compile_sans_erreur() => Compiler("Forge/RouteMarchande", 2);
        // Le terrain se dessine d'abord ; les noms des pays s'impriment sur lui, sans épreuve de profondeur ; puis viennent
        // les objets posés sur la carte, qui passent devant eux. C'est l'ordre des files des deux shaders qui le dit.
        [Test] public void Les_noms_s_impriment_apres_le_terrain_et_avant_les_objets() {
            Shader terrain = Resources.Load<Shader>(CarteDessinee.SHADER_DU_TERRAIN), noms = Resources.Load<Shader>("Forge/NomDeCarte"); int objets = (int)UnityEngine.Rendering.RenderQueue.Geometry;
            Assert.IsTrue(terrain.renderQueue < noms.renderQueue && noms.renderQueue < objets, "terrain " + terrain.renderQueue + ", noms " + noms.renderQueue + ", objets " + objets);
            Assert.Less(noms.renderQueue - 1, objets, "le halo des noms, une file avant leur encre"); Assert.Greater(noms.renderQueue - 1, terrain.renderQueue, "le halo des noms passe avant le terrain");
        }
        private static void Compiler(string nom, int passes) {
            Shader shader = Resources.Load<Shader>(nom);
            Assert.IsNotNull(shader, nom);
            var mat = new Material(shader);
            try {
                Assert.AreEqual(passes, mat.passCount, "les passes de " + nom);
                for (int passe = 0; passe < mat.passCount; passe++) UnityEditor.ShaderUtil.CompilePass(mat, passe, true);
                var erreurs = new List<string>();
                foreach (var m in UnityEditor.ShaderUtil.GetShaderMessages(shader))
                    if (m.severity == UnityEditor.Rendering.ShaderCompilerMessageSeverity.Error) erreurs.Add(m.message + " (ligne " + m.line + ")");
                Assert.IsTrue(erreurs.Count == 0 && !UnityEditor.ShaderUtil.ShaderHasError(shader), nom + " : " + erreurs.Count + " erreurs : " + string.Join(" ; ", erreurs));
            } finally { UnityEngine.Object.DestroyImmediate(mat); }
        }
        [Test] public void Le_materiau_de_carte_existe_sans_les_ressources_de_l_editeur() {
            Servir(0, 200, Fixture);
            Attendue(out int servies);
            var global = UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline;
            var qualite = QualitySettings.renderPipeline;
            try {
                UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline = null;
                QualitySettings.renderPipeline = null;
                Poser();
                Lire(1);
                Assert.Greater(servies, 0);
                Assert.AreEqual(servies, carte.CellulesPosees, carte.TexteAffiche);
                Assert.AreEqual(servies, carte.CellulesServies);
                foreach (var rendu in objet.GetComponentsInChildren<MeshRenderer>())
                    Assert.IsNotNull(rendu.sharedMaterial.shader, rendu.name);
            } finally {
                UnityEngine.Rendering.GraphicsSettings.defaultRenderPipeline = global;
                QualitySettings.renderPipeline = qualite;
            }
        }
        [Test] public void Sans_service_aucune_cellule_et_le_message() {
            Poser(); Lire(1);
            Absence("service absent sur 127.0.0.1:" + port);
            Servir(0, 200, Fixture); Attendue(out int servies);
            carte.Pas(2); Assert.IsTrue(!carte.LectureEnVol && Volatile.Read(ref requetes) == 0, "une lecture est partie 1 s après l'absence");
            Lire(3.5);
            UneFoisChaqueRoute(); Assert.IsTrue(servies == 596 && carte.CellulesPosees == servies && carte.CellulesServies == servies, carte.TexteAffiche);
            Assert.IsTrue(carte.TexteAffiche == "" && objet.GetComponentInChildren<Text>() == null);
        }
        [TestCase(404, "statut 404")] [TestCase(200, "JSON invalide")]
        public void Une_reponse_illisible_ne_pose_rien(int statut, string cause) {
            byte[] fixture = Fixture, moitie = new byte[fixture.Length / 2]; Array.Copy(fixture, moitie, moitie.Length);
            Servir(0, statut, statut == 200 ? moitie : System.Text.Encoding.UTF8.GetBytes("{\"erreur\":\"introuvable\"}"));
            Poser(); Lire(1); Absence(cause);
        }
        [Test] public void Le_pas_ne_bloque_pas_pendant_la_lecture() {
            Servir(LENTEUR_MS, 200, Fixture); Poser();
            var montre = Stopwatch.StartNew(); carte.Pas(1); montre.Stop();
            Assert.Less(montre.ElapsedMilliseconds, DELAI_MAX_PAS_MS, "le pas a attendu le service");
            Assert.IsTrue(carte.LectureEnVol);
        }
        // Noms et caméra, avec ou sans caméra donnée. L'attendu : la carte lue par ClientCarte, l'origine de Mailler, et la conversion écrite ici.
        private CarteLue Lue(out PointCarte origine) {
            LectureCarte lecture; using (var client = new ClientCarte(port, ClientCarte.DelaiMinimal)) lecture = client.Lire();
            Assert.IsTrue(lecture.Presente, lecture.Absence); Oublier(); origine = MaillageDeCarte.Mailler(lecture.Carte).Origine; return lecture.Carte;
        }
        private static Vector3 Converti(PointCarte p, PointCarte o, float y) => new Vector3((float)((p.X - o.X) / 1000), y, (float)((p.Y - o.Y) / 1000));
        // Le même point posé à cette hauteur au-dessus du sol dessiné (en mer, au-dessus de l'eau) : là où la carte pose ses noms.
        private Vector3 SurLeSol(PointCarte p, PointCarte o, float hauteur) { Vector3 v = Converti(p, o, 0f); v.y = Mathf.Max(carte.HauteurDuSol(v.x, v.z), 0f) + hauteur; return v; }
        private static bool Egal(Vector3 a, Vector3 b) => a.x == b.x && a.y == b.y && a.z == b.z; // `==` de Vector3 tolère un écart : on compare composante par composante
        private int Nommes(string nom) { int n = 0; foreach (Transform t in objet.GetComponentsInChildren<Transform>(true)) if (t.name == nom) n++; return n; }
        // Les traits de la carte (bords des cellules, côte, frontières) se dessinent dans le terrain, d'après ses
        // distances : aucun contour n'est posé au-dessus de lui, et chaque point servi d'un anneau est près d'un trait.
        // Le service simplifie chaque anneau à part : deux bords voisins ne coïncident pas partout, et le terrain n'en
        // trace qu'un, celui de la cellule servie la première. Un point de l'autre bord en est donc à la largeur de la
        // fente ou du recouvrement, d'où la part tolérée au-delà de deux texels. Les autres points sans trait sont au
        // bout d'une aiguille de terre ou de mer plus fine qu'un texel, dont la grille n'a rien gardé : autour d'eux,
        // elle dit partout la même cellule.
        [Test] public void Les_traits_viennent_du_terrain_sans_aucun_contour_pose() {
            Servir(0, 200, Fixture); CarteLue lue = Lue(out PointCarte o); Poser(); Lire(1);
            Assert.IsTrue(objet.GetComponentsInChildren<LineRenderer>(true).Length == 0 && Nommes("Contours de la carte") == 0, objet.GetComponentsInChildren<LineRenderer>(true).Length + " trait(s) posé(s) au-dessus du terrain");
            TerrainDeCarte t = carte.Terrain;
            Assert.IsTrue(t.Bords.Count == 2 * t.Largeur * t.Hauteur && t.Separations > 0, t.Bords.Count + " distances, " + t.Separations + " séparations");
            int points = 0, anneaux = 0, eloignes = 0, dessinables = 0; float pire = 0f, seuil = 2f * t.Pas;
            foreach (CelluleDeCarte c in lue.Cellules)
                foreach (PolygoneDeCarte p in c.Contour) {
                    var tous = new List<IReadOnlyList<PointCarte>> { p.Exterieur }; tous.AddRange(p.Trous);
                    foreach (IReadOnlyList<PointCarte> a in tous) { anneaux++;
                        foreach (PointCarte q in a) {
                            Vector3 v = Converti(q, o, 0f); float d = Mathf.Min(t.BordEn(v.x, v.z), t.CoteEn(v.x, v.z));
                            points++; if (d > pire) pire = d;
                            if (d <= seuil) continue;
                            eloignes++; int ici = t.CelluleEn(v.x, v.z); bool unie = true;
                            for (int dj = -1; dj <= 1; dj++)
                                for (int di = -1; di <= 1; di++)
                                    if (t.CelluleEn(v.x + di * t.Pas, v.z + dj * t.Pas) != ici) unie = false;
                            if (!unie) dessinables++;
                        }
                    }
                }
            TestContext.Out.WriteLine(points + " points servis sur " + anneaux + " anneaux, " + eloignes + " à plus de " + seuil + " km d'un trait, le pire à " + pire + " km, " + t.Separations + " séparations");
            Assert.IsTrue(anneaux == 746 && points == 19789, anneaux + " anneaux, " + points + " points");
            Assert.LessOrEqual(eloignes, points / 100, eloignes + " points servis sur " + points + " sont à plus de " + seuil + " km d'un trait du terrain");
            Assert.AreEqual(0, dessinables, dessinables + " points servis sans trait ont, à un texel d'eux, deux cellules que la grille distingue");
            // Contre-épreuve : au cœur des terres, des texels sont hors de portée de tout bord.
            int auCoeur = 0;
            for (int j = 8; j < t.Hauteur; j += 16)
                for (int i = 8; i < t.Largeur; i += 16) {
                    float x = t.Coin.x + (i + .5f) * t.Pas, z = t.Coin.y + (j + .5f) * t.Pas;
                    if (t.CelluleEn(x, z) != 0 && t.BordEn(x, z) == TerrainDeCarte.PORTEE_DES_BORDS_KM) auCoeur++;
                }
            Assert.Greater(auCoeur, 100, "aucune terre n'est loin d'un bord : la distance ne juge rien");
            Assert.IsTrue(carte.CellulesPosees == 596 && TerrainsSousLaCarte == 1, TerrainsSousLaCarte + " MeshFilter sous la carte");
        }
        private void Noms(CarteLue lue, PointCarte o) {
            TextMesh[] noms = objet.transform.Find("Villes de la carte").GetComponentsInChildren<TextMesh>(true);
            var vus = new HashSet<string>(); int i = 0;
            foreach (CelluleDeCarte c in lue.Cellules)
                foreach (VilleDeCarte v in c.Villes) {
                    Assert.Less(i, noms.Length, "moins de noms que de villes"); TextMesh n = noms[i++]; vus.Add(v.Nom);
                    Assert.IsTrue(n.text == v.Nom && n.name == "Ville " + v.Nom, n.name + " pour " + v.Nom);
                    Vector3 attendu = SurLeSol(v.Position, o, CarteDessinee.HAUTEUR_NOM); Assert.IsTrue(Egal(n.transform.localPosition, attendu),v.Nom + " en " + n.transform.localPosition.ToString("R") + ", attendu " + attendu.ToString("R"));
                    Assert.IsTrue(n.transform.localRotation == Quaternion.Euler(90, 0, 0), v.Nom + " tourné de " + n.transform.localEulerAngles);
                }
            Assert.IsTrue(i == noms.Length && i == 57 && vus.Count == i && vus.Contains("Constantinople"), i + " villes, " + noms.Length + " noms, " + vus.Count + " distincts");
        }
        [Test] public void Chaque_ville_servie_a_son_nom() { Servir(0, 200, Fixture); CarteLue lue = Lue(out PointCarte o); Poser(); Lire(1); Noms(lue, o);
            Assert.IsNull(objet.GetComponentInChildren<Text>(), "un Text d'UI actif sous la carte");
        }
        // La conversion exposée est celle des noms : rien avant la pose, la place de chaque nom posé ensuite.
        [Test] public void La_position_sur_la_carte_est_celle_des_noms() {
            Servir(0, 200, Fixture); CarteLue lue = Lue(out PointCarte o); Poser(); Assert.IsNull(carte.PositionSurLaCarte(o, CarteDessinee.HAUTEUR_NOM), "une position avant la pose");
            Lire(1); Transform noms = objet.transform.Find("Villes de la carte"); int i = 0;
            foreach (CelluleDeCarte c in lue.Cellules) foreach (VilleDeCarte v in c.Villes) { Vector3? p = carte.PositionSurLaCarte(v.Position, CarteDessinee.HAUTEUR_NOM);
                Assert.IsTrue(p.HasValue && Egal(p.Value, noms.GetChild(i++).localPosition) && Egal(p.Value, SurLeSol(v.Position, o, CarteDessinee.HAUTEUR_NOM)), v.Nom + " en " + p); }
            Assert.IsTrue(i == 57 && i == noms.childCount, i + " villes, " + noms.childCount + " noms");
        }
        // Au plus loin, la caméra de la carte montre toute la carte : quelle que soit la forme de la fenêtre, les quatre
        // coins de ses bornes tombent dans l'écran, et la carte touche le bord de l'écran sur son axe le plus serré.
        [Test] public void Au_plus_loin_la_camera_montre_toute_la_carte() {
            Servir(0, 200, Fixture); CarteMaillee attendue = Attendue(out int servies); Poser(); objet.transform.position = new Vector3(1000, 50, -2000); Lire(1);
            Camera cam = carte.camera; Canvas toile = objet.GetComponentInChildren<Canvas>(true);
            Assert.IsTrue(Nommes("Caméra de la carte") == 1 && cam != null && cam.name == "Caméra de la carte" && cam.transform.parent == objet.transform && !cam.orthographic, "caméra de la carte absente, ou pas en perspective");
            Assert.IsTrue(toile.renderMode == RenderMode.ScreenSpaceCamera && toile.worldCamera == cam, "la toile n'est pas sur la caméra de la carte");
            float minX = float.MaxValue, minZ = float.MaxValue, maxX = float.MinValue, maxZ = float.MinValue;
            foreach (MaillageDeCellule c in attendue.Cellules) foreach (Vector3 s in c.Maillage.Sommets) { minX = Mathf.Min(minX, s.x); maxX = Mathf.Max(maxX, s.x); minZ = Mathf.Min(minZ, s.z); maxZ = Mathf.Max(maxZ, s.z); }
            Rect cadre = carte.Cadre; Assert.IsTrue(cadre.xMin < minX && cadre.yMin < minZ && cadre.xMax > maxX && cadre.yMax > maxZ, "les bornes ne contiennent pas les cellules : " + cadre);
            Vector2 Sol(Vector2 ancre) {
                Ray r = cam.ViewportPointToRay(new Vector3(ancre.x, ancre.y, 0)); Vector3 p = objet.transform.InverseTransformPoint(r.origin), d = objet.transform.InverseTransformDirection(r.direction);
                float t = -p.y / d.y; return new Vector2(p.x + d.x * t, p.z + d.z * t);
            }
            foreach (float aspect in new[] { 16f / 9f, 4f / 3f, 0.5f, 2.4f }) {
                cam.aspect = aspect; carte.Vue.Zoomer(-1000, new Vector2(.5f, .5f)); carte.Pas(2); float touche = 0f;
                foreach (var coin in new[] { Vector2.zero, Vector2.right, Vector2.one, Vector2.up }) {
                    Vector3 f = cam.WorldToViewportPoint(objet.transform.TransformPoint(new Vector3(Mathf.Lerp(cadre.xMin, cadre.xMax, coin.x), 0f, Mathf.Lerp(cadre.yMin, cadre.yMax, coin.y))));
                    Assert.IsTrue(f.x >= -1e-4f && f.x <= 1f + 1e-4f && f.y >= -1e-4f && f.y <= 1f + 1e-4f, "aspect " + aspect + ", le coin " + coin + " de la carte sort de l'écran : " + f);
                    touche = Mathf.Max(touche, Mathf.Abs(f.x - .5f) * 2f, Mathf.Abs(f.y - .5f) * 2f);
                }
                Assert.AreEqual(1f, touche, 1e-3f, "aspect " + aspect + " : au plus loin, la carte ne touche pas le bord de l'écran");
                Assert.Greater(Sol(Vector2.up).y, Sol(Vector2.zero).y, "aspect " + aspect + " : le nord n'est pas en haut");
            }
        }
        // Le rectangle que la grille du sol couvre pour une caméra, en km locaux, tel que le shader la pose.
        private Rect GrilleSous(Camera cam) { carte.Sol.Regler(cam); Vector4 g = Shader.GetGlobalVector("_TerreGrille"); return new Rect(g.x, g.y, SolDeCarte.MAILLES_EN_LARGEUR * g.z, SolDeCarte.MAILLES_EN_HAUTEUR * g.z); }
        // À toute hauteur, quelle que soit la forme de la fenêtre et la part qu'en prend l'accueil, chaque coin de l'écran tombe
        // sur le sol dessiné : au-delà du bord, la mer ou le papier continuent, jamais le vide. Au plus près, la caméra regarde de biais.
        [Test] public void Chaque_coin_de_l_ecran_tombe_sur_le_sol_dessine() {
            Servir(0, 200, Fixture); Poser(); objet.transform.position = new Vector3(1000, 50, -2000); Lire(1);
            Camera cam = carte.camera; int coins = 0; float pasAuPlusLoin = 0f, pasAuPlusPres = float.MaxValue;
            foreach (Rect libre in new[] { new Rect(0f, 0f, 1f, 1f), new Rect(0f, 0f, 1312f / 1920f, 956f / 1080f) })
                foreach (float aspect in new[] { 16f / 9f, 4f / 3f, 0.5f, 2.4f })
                    foreach (float demi in new[] { 1e6f, 400f, 120f, 0f }) {
                        cam.aspect = aspect; carte.Vue.Liberer(libre); carte.Vue.Centrer(carte.Cadre.center, demi); carte.Pas(2); Rect sol = GrilleSous(cam); string quand = "aspect " + aspect + ", libre " + libre + ", demi " + carte.Vue.Demi;
                        float pas = Shader.GetGlobalVector("_TerreGrille").z; pasAuPlusLoin = Mathf.Max(pasAuPlusLoin, pas); pasAuPlusPres = Mathf.Min(pasAuPlusPres, pas);
                        foreach (var coin in new[] { Vector2.zero, Vector2.right, Vector2.one, Vector2.up }) {
                            Vector3? touche = carte.SolSur(cam.ViewportPointToRay(new Vector3(coin.x, coin.y, 0f))); coins++;
                            Assert.IsTrue(touche.HasValue, quand + " : le rayon du coin " + coin + " ne trouve aucun sol");
                            Vector3 ici = objet.transform.InverseTransformPoint(touche.Value);
                            Assert.IsTrue(sol.Contains(new Vector2(ici.x, ici.z)), quand + " : le coin " + coin + " de l'écran tombe en " + ici + ", hors du sol dessiné " + sol);
                        }
                    }
            Assert.AreEqual(2 * 4 * 4 * 4, coins, "échantillon vide"); Assert.Greater(pasAuPlusLoin, 16f * pasAuPlusPres, "échantillon vide : la grille garde le même pas à toute hauteur");
        }
        [Test] public void Sans_carte_ni_contour_ni_nom() {
            Poser(); Lire(1);
            Assert.IsTrue(objet.GetComponentsInChildren<LineRenderer>(true).Length == 0 && objet.GetComponentsInChildren<TextMesh>(true).Length == 0, carte.TexteAffiche);
            Assert.IsTrue(Nommes("Caméra de la carte") == 1 && carte.camera != null && carte.camera.name == "Caméra de la carte", "pas de caméra de la carte sans carte");
        }
        [Test] public void Une_camera_donnee_n_est_pas_cadree() {
            Servir(0, 200, Fixture); CarteLue lue = Lue(out PointCarte o); int servies = lue.Cellules.Count;
            Camera donnee = new GameObject("Caméra donnée du test").AddComponent<Camera>(); Vector3 position = new Vector3(5, 6, 7); Quaternion rotation = Quaternion.Euler(10, 20, 30);
            try {
                donnee.orthographic = false; donnee.transform.SetPositionAndRotation(position, rotation);
                objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>(); carte.port = port; carte.camera = donnee; carte.Demarrer();
                Lire(1); for (int i = 1; i <= 5; i++) carte.Pas(1 + i);
                Assert.IsTrue(carte.CellulesPosees == servies && carte.camera == donnee && Nommes("Caméra de la carte") == 0, carte.CellulesPosees + " cellules, " + Nommes("Caméra de la carte") + " caméra(s) créée(s)");
                Assert.IsTrue(Egal(donnee.transform.position, position) && donnee.transform.rotation == rotation && !donnee.orthographic, "la caméra donnée a été touchée : " + donnee.transform.position + " " + donnee.transform.eulerAngles);
                Noms(lue, o); // avec une caméra donnée aussi, la carte nomme ses villes
            } finally { UnityEngine.Object.DestroyImmediate(donnee.gameObject); }
        }
        // La caméra créée montre la vue que le joueur glisse et zoome : en perspective, nord en haut, à la verticale de loin et
        // de biais de près, sans sortir de la carte servie. Le cas juge sa pose par les rayons de l'écran, qui doivent
        // tomber au sol là où la vue le dit.
        [Test] public void La_camera_de_la_carte_suit_la_vue_sans_sortir_de_la_carte() {
            Servir(0, 200, Fixture); CarteMaillee attendue = Attendue(out int servies); Poser(); objet.transform.position = new Vector3(1000, 50, -2000); Lire(1);
            Camera cam = carte.camera; cam.aspect = 16f / 9f; carte.Pas(2);
            Assert.IsNotNull(carte.Vue, "pas de vue sur une carte posée"); Assert.IsTrue(carte.Vue.Echelle < 1f && (carte.Vue.Centre - carte.Cadre.center).magnitude < 1e-2f,"la carte ne s'ouvre pas centrée, en deçà du plus loin");
            Assert.IsTrue(!cam.orthographic && Mathf.Abs(cam.fieldOfView - VueDeCarte.CHAMP) < 1e-3f, "la caméra de la carte n'est pas en perspective, au champ de la vue");
            float minX = float.MaxValue, minZ = float.MaxValue, maxX = float.MinValue, maxZ = float.MinValue;
            foreach (MaillageDeCellule c in attendue.Cellules) foreach (Vector3 s in c.Maillage.Sommets) { minX = Mathf.Min(minX, s.x); maxX = Mathf.Max(maxX, s.x); minZ = Mathf.Min(minZ, s.z); maxZ = Mathf.Max(maxZ, s.z); }
            // La vue ne sort pas de la planche : les cellules et le cadre autour d'elles.
            (minX, minZ, maxX, maxZ) = (carte.Cadre.xMin, carte.Cadre.yMin, carte.Cadre.xMax, carte.Cadre.yMax);
            // Le point du niveau de la mer que touche le rayon de la caméra par une ancre de l'écran, en local.
            Vector2 Sol(Vector2 ancre) {
                Ray r = cam.ViewportPointToRay(new Vector3(ancre.x, ancre.y, 0)); Vector3 p = objet.transform.InverseTransformPoint(r.origin), d = objet.transform.InverseTransformDirection(r.direction);
                float t = -p.y / d.y; return new Vector2(p.x + d.x * t, p.z + d.z * t);
            }
            // La vue du départ remplit l'écran de la carte : les quatre coins de l'écran tombent dans ses bornes.
            foreach (var coin in new[] { Vector2.zero, Vector2.right, Vector2.one, Vector2.up }) {
                Vector2 sol = Sol(coin);
                Assert.IsTrue(sol.x >= minX - 1e-1f && sol.x <= maxX + 1e-1f && sol.y >= minZ - 1e-1f && sol.y <= maxZ + 1e-1f, "le coin " + coin + " de l'écran tombe hors de la carte : " + sol);
            }
            float loin = carte.Vue.Distance, dePlusEnPlusPres = loin; int deBiais = 0; Assert.Less(Vector3.Angle(cam.transform.forward, Vector3.down), 1e-2f, "sur toute la carte, la caméra ne regarde pas à la verticale");
            foreach (var (crans, glisse) in new[] { (12f, new Vector2(0, 0)), (0f, new Vector2(1e7f, 1e7f)), (0f, new Vector2(-1e7f, -1e7f)), (10f, new Vector2(0, 0)), (0f, new Vector2(1e7f, 1e7f)), (0f, new Vector2(-1e7f, -1e7f)), (-1000f, new Vector2(0, 0)) }) {
                carte.Vue.Zoomer(crans, new Vector2(.3f, .6f)); carte.Vue.Glisser(glisse, 900f); carte.Pas(3);
                string quand = "crans " + crans + ", glissé " + glisse; float tolerance = 3e-4f * carte.Vue.Demi;
                Assert.Less((cam.transform.position - objet.transform.TransformPoint(carte.Vue.Position)).magnitude, 5e-2f, quand + " : la caméra n'est pas là où la vue la met");
                Assert.Less(Vector3.Angle(cam.transform.forward, objet.transform.TransformDirection(carte.Vue.Regard)), 1e-2f, quand + " : la caméra ne regarde pas où la vue regarde");
                Assert.AreEqual(carte.Vue.Biais, Vector3.Angle(cam.transform.forward, Vector3.down), 2e-2f, quand + " : la caméra n'a pas le biais de la vue"); if (carte.Vue.Biais > 5f) deBiais++;
                Assert.Less(Vector3.Angle(cam.transform.right, objet.transform.TransformDirection(Vector3.right)), 1e-2f, quand + " : la droite de l'écran n'est pas l'est de la carte");
                Assert.Greater(cam.transform.up.z, 0f, quand + " : le haut de l'écran n'est pas vers le nord de la carte");
                Assert.Less((Sol(new Vector2(.5f, .5f)) - carte.Vue.Centre).magnitude, tolerance, quand + " : la caméra ne vise pas le centre de la vue");
                foreach (Vector2 ancre in new[] { new Vector2(.3f, .6f), new Vector2(.9f, .1f), new Vector2(.05f, .95f) })
                    Assert.Less((Sol(ancre) - carte.Vue.PointSous(ancre)).magnitude, tolerance, quand + " : le rayon de l'écran en " + ancre + " ne tombe pas où la vue le dit");
                // Le point visé, au sol sous le milieu de la partie libre, reste dans la boîte de la carte ; glissé au loin, il en touche le coin.
                Vector2 vise = Sol(carte.Vue.Libre.center);
                Assert.IsTrue(vise.x >= minX - tolerance && vise.x <= maxX + tolerance && vise.y >= minZ - tolerance && vise.y <= maxZ + tolerance, quand + " : le point visé sort de la carte : " + vise);
                if (crans < 0) { Assert.AreEqual(1f, carte.Vue.Echelle, quand + " : la vue n'est pas au plus loin"); Assert.Greater(carte.Vue.Distance, loin, "au plus loin, la vue ne recule pas au-delà de l'ouverture"); continue; }
                if (glisse.x != 0f) Assert.Less((vise - (glisse.x > 0 ? new Vector2(minX, minZ) : new Vector2(maxX, maxZ))).magnitude, tolerance, quand + " : le point visé ne va pas jusqu'au coin de la carte : " + vise);
                else { Assert.Less(carte.Vue.Distance, dePlusEnPlusPres / 3, quand + " : la vue ne s'est pas approchée"); dePlusEnPlusPres = carte.Vue.Distance; }
            }
            Assert.AreEqual(3, deBiais, "échantillon vide : la vue de près n'est pas de biais");
        }
        // Le terrain se dessine en relief, la mer au niveau 0 : ce que la carte pose se pose sur ce sol, et le rayon de
        // l'écran trouve le point du relief qu'il touche le premier, pas celui d'un plan. Sur les Alpes, en 1600 × 900, vues d'en
        // haut puis de plus près, de biais.
        [TestCase(160f, 120f)] [TestCase(70f, 90f)] public void Le_rayon_de_l_ecran_trouve_le_relief_et_le_geste_y_tient_son_point(float demiVue, float auNord) {
            Servir(0, 200, Fixture); CarteLue lue = Lue(out PointCarte o); Poser(); Lire(1);
            var ecran = new RenderTexture(1600, 900, 16); Camera cam = carte.camera; cam.targetTexture = ecran;
            try {
                TerrainDeCarte t = carte.Terrain;
                VilleDeCarte milan = null; foreach (CelluleDeCarte c in lue.Cellules) foreach (VilleDeCarte v in c.Villes) if (v.Nom == "Milan") milan = v;
                Assert.IsNotNull(milan, "la carte figée ne sert pas Milan"); Vector3 ici = carte.PositionSurLaCarte(milan.Position, 0f).Value;
                Assert.AreEqual(Mathf.Max(carte.HauteurDuSol(ici.x, ici.z), 0f), ici.y, 1e-5f, "un point posé à la hauteur 0 n'est pas sur le sol");
                Assert.AreEqual(t.Altitude(ici.x, ici.z) / 1000f * SolDeCarte.RELEVEMENT, carte.HauteurDuSol(ici.x, ici.z), 1e-5f, "le sol n'est pas à l'altitude du relief, relevée");
                carte.Vue.Changer(16f / 9f); carte.Vue.Centrer(new Vector2(ici.x, ici.z) + new Vector2(0f, auNord), demiVue); carte.Pas(2);
                Vector3 camLocale = objet.transform.InverseTransformPoint(cam.transform.position);
                int points = 0, autreCellule = 0; float pireEcart = 0f, plusHaut = 0f; Vector2 pixelDuPlusHaut = default;
                for (int j = 1; j < 9; j++)
                    for (int i = 1; i < 16; i++) {
                        var pixel = new Vector2(i * 100, j * 100); Vector3? touche = carte.SolSous(pixel);
                        Assert.IsTrue(touche.HasValue, "aucun sol sous le pixel " + pixel); Vector3 local = objet.transform.InverseTransformPoint(touche.Value);
                        Assert.Less(Mathf.Abs(local.y - carte.HauteurDuSol(local.x, local.z)), 0.02f, "le point rendu sous " + pixel + " n'est pas sur le sol");
                        Assert.Less(((Vector2)cam.WorldToScreenPoint(touche.Value) - pixel).magnitude, 0.5f, "le point rendu n'est pas sous le pixel " + pixel);
                        // Premier contact : de la caméra à lui, le rayon reste au-dessus du sol.
                        for (int k = 1; k < 400; k++) { Vector3 p = Vector3.Lerp(camLocale, local, k / 400f); Assert.Greater(p.y, carte.HauteurDuSol(p.x, p.z) - 0.25f, "le rayon du pixel " + pixel + " traverse le relief avant son point"); }
                        Assert.AreSame(carte.CelluleSous(touche.Value), carte.CelluleSous(objet.transform.TransformPoint(new Vector3(local.x, 0f, local.z))), "la cellule ne se lit pas à la verticale du point");
                        // Le même pixel lu sur un plan, au niveau de la mer : plus loin que le relief, parfois dans une autre cellule.
                        Vector2 plat = carte.Vue.PointSous(cam.ScreenToViewportPoint(pixel)); float ecart = (plat - new Vector2(local.x, local.z)).magnitude;
                        if (ecart > pireEcart) pireEcart = ecart; if (t.CelluleEn(plat.x, plat.y) != t.CelluleEn(local.x, local.z)) autreCellule++;
                        if (local.y > plusHaut) { plusHaut = local.y; pixelDuPlusHaut = pixel; }
                        points++;
                    }
                UnityEngine.Debug.Log("SOL SOUS L'ECRAN : " + points + " pixels sur les Alpes ; plus haut point touché " + plusHaut.ToString("0.00") + " km ; écart au plan jusqu'à " + pireEcart.ToString("0.00") + " km ; " + autreCellule + " pixels dans une autre cellule sur un plan");
                Assert.Greater(plusHaut, 3f, "échantillon vide : aucune montagne sous l'écran"); Assert.Greater(pireEcart, 2f, "échantillon vide : le relief ne déplace aucun point");
                Assert.IsNull(carte.SolSur(new Ray(cam.transform.position, Vector3.up)), "un rayon qui monte trouve un sol");

                // Le geste : le point de la montagne saisi reste sous la souris pendant le glissé, jusque près d'un coin de l'écran, puis pendant la molette.
                var geste = new ParcoursDeVue(); Vector2 appui = pixelDuPlusHaut, plusLoin = new Vector2(appui.x < 800 ? 1400 : 200, appui.y < 450 ? 780 : 120);
                Vector3 saisi = carte.SolSous(appui).Value; Vector2 centre = carte.Vue.Centre;
                geste.Pas(carte, appui, true, true, 0f); carte.Pas(3); Assert.IsTrue(geste.Glisse && carte.Vue.Centre == centre, "l'appui a bougé la carte");
                Assert.Less((objet.transform.TransformPoint(geste.Saisi.Value) - saisi).magnitude, 1e-2f, "le point saisi n'est pas celui du sol sous la souris");
                geste.Pas(carte, plusLoin, false, true, 0f); carte.Pas(4);
                Assert.Greater((carte.Vue.Centre - centre).magnitude, demiVue / 8f, "la carte n'a pas suivi la souris");
                Assert.Less((carte.SolSous(plusLoin).Value - saisi).magnitude, 0.3f, "glissé : le point saisi n'est plus sous la souris");
                // Contre-épreuve : le même glissé mesuré sur un plan aurait laissé la montagne ailleurs.
                Assert.Greater((carte.Vue.PointSous(cam.ScreenToViewportPoint(plusLoin)) - new Vector2(objet.transform.InverseTransformPoint(saisi).x, objet.transform.InverseTransformPoint(saisi).z)).magnitude, 1f, "échantillon vide : le point saisi est au niveau de la mer");
                geste.Pas(carte, plusLoin, false, false, 0f); Assert.IsFalse(geste.Glisse, "le bouton relâché tient encore la carte");
                float demi = carte.Vue.Demi; geste.Pas(carte, plusLoin, false, false, 3f); carte.Pas(5);
                Assert.Less(carte.Vue.Demi, demi, "la molette n'a pas rapproché la vue"); Assert.Less((carte.SolSous(plusLoin).Value - saisi).magnitude, 0.5f, "molette : le point sous la souris a bougé");
                // Sans bouton tenu, la souris qui bouge ne déplace rien.
                centre = carte.Vue.Centre; geste.Pas(carte, appui, false, false, 0f); Assert.AreEqual(centre, carte.Vue.Centre, "la carte suit une souris qui ne la tient pas");

                // Une ligne drapée suit le sol, un point tous les six km au plus.
                Vector3 de = carte.SurLeSol(ici.x, ici.z, 0.5f), vers = carte.SurLeSol(ici.x + 40f, ici.z + 110f, 0.5f); List<Vector3> ligne = carte.Draper(de, vers, 0.5f);
                Assert.IsTrue(ligne.Count >= 21 && (ligne[0] - de).magnitude < 1e-3f && (ligne[ligne.Count - 1] - vers).magnitude < 1e-3f, ligne.Count + " points, de " + ligne[0] + " à " + ligne[ligne.Count - 1]);
                float denivele = 0f;
                for (int k = 0; k < ligne.Count; k++) {
                    Assert.AreEqual(Mathf.Max(carte.HauteurDuSol(ligne[k].x, ligne[k].z), 0f) + 0.5f, ligne[k].y, 1e-4f, "le point " + k + " de la ligne n'est pas à sa hauteur au-dessus du sol");
                    if (k > 0) { Assert.LessOrEqual(new Vector2(ligne[k].x - ligne[k - 1].x, ligne[k].z - ligne[k - 1].z).magnitude, CarteDessinee.PAS_DU_DRAPE_KM + 1e-3f); denivele = Mathf.Max(denivele, Mathf.Abs(ligne[k].y - ligne[0].y)); }
                }
                Assert.Greater(denivele, 1f, "échantillon vide : la ligne ne monte ni ne descend");
            } finally { cam.targetTexture = null; UnityEngine.Object.DestroyImmediate(ecran); }
        }
        // Les réponses figées de l'Ouest, chacune à son chemin.
        private void ServirOuest() {
            string dossier = Application.dataPath + "/ForgeLocal3D/Pont/Tests/";
            formes = File.ReadAllBytes(dossier + FormesDeTest.FORMES); Servir(0, 200, File.ReadAllBytes(dossier + FormesDeTest.CARTE));
        }
        // Au retour de la ville, la carte se rouvre sur le même monde : elle le redemande, garde la terre qu'elle avait levée tant que les réponses sont les mêmes,
        // et n'y pose que le paysage du jour. Une seule réponse qui change, et tout se relève.
        [Test] public void Rouverte_sur_le_meme_monde_la_carte_ne_refait_que_son_paysage() {
            string plein = EuropeDeTest.Corps(FormesDeTest.PAYSAGE), vide = System.Text.RegularExpressions.Regex.Replace(plein, "\"maisons\":(\\d+)", m => "\"maisons\":" + int.Parse(m.Groups[1].Value) / 2);
            vide = System.Text.RegularExpressions.Regex.Replace(vide, "\"couvert\":\\[(\\d+),(\\d+),(\\d+),(\\d+),", m => { int champs = int.Parse(m.Groups[1].Value); return "\"couvert\":[" + champs / 2 + "," + m.Groups[2] + "," + m.Groups[3] + "," + (int.Parse(m.Groups[4].Value) + champs - champs / 2) + ","; }).Replace("\"tick\":0", "\"tick\":400"); Assert.AreNotEqual(plein, vide);
            byte[] Octets(string corps) => System.Text.Encoding.UTF8.GetBytes(corps); ServirOuest(); autres["/atlas"] = Octets(EuropeDeTest.Corps(ATLAS)); autres["/paysage"] = Octets(plein);
            void Rouvrir() { if (carte != null) { carte.Arreter(); UnityEngine.Object.DestroyImmediate(objet); } Oublier(); Poser(); Lire(1); UneFoisChaqueRoute(); Assert.AreEqual(16, carte.CellulesPosees, carte.TexteAffiche); }
            int Champs() { TerrainDeCarte t = carte.Terrain; int n = 0; for (int j = 0; j < t.Hauteur; j += 3) for (int i = 0; i < t.Largeur; i += 3) { float x = t.Coin.x + (i + .5f) * t.Pas, z = t.Coin.y + (j + .5f) * t.Pas; if (t.LieuEn(x, z) != 0 && carte.Couvert.En(x, z) == CouvertDeCarte.CHAMPS) n++; } return n; }
            void Bati(string corps) { var servi = ClientPaysage.Relire(corps).Donnees; for (int l = 0; l < carte.Terrain.NombreDeLieux; l++) Assert.AreEqual(servi.De(carte.Lue.Cellules[carte.Terrain.CelluleDuLieu(l)].CellId).Lieux[carte.Terrain.RangDuLieu(l)].Maisons, carte.Sol.Bourgs.Plans[l].Lieu.Maisons, "lieu " + l + " : les maisons d'un autre jour"); }
            Rouvrir(); TerrainDeCarte levee = carte.Terrain; EauxDeCarte eaux = carte.Eaux; int champs = Champs(); Assert.Greater(champs, 1000, "échantillon vide"); Assert.AreEqual(0, carte.Paysage.Tick); Bati(plein);
            autres["/paysage"] = Octets(vide); Rouvrir(); Assert.AreSame(levee, carte.Terrain, "le même monde fait relever la terre"); Assert.AreSame(eaux, carte.Eaux); Assert.AreEqual(400, carte.Paysage.Tick, "le paysage n'est pas celui du jour"); Bati(vide); Assert.Less(Champs(), .7 * champs, "la terre montre les champs d'avant");
            // Un paysage qui ne vient pas laisse la terre nue, comme à la première ouverture ; revenu, il la recouvre.
            autres.TryRemove("/paysage", out _); Rouvrir(); Assert.IsNull(carte.Paysage); Assert.IsNull(carte.Couvert, "sans paysage servi, la terre montre celui d'avant"); autres["/paysage"] = Octets(plein); Rouvrir(); Assert.AreEqual(champs, Champs()); Bati(plein); levee = carte.Terrain;
            autres["/atlas"] = Octets(EuropeDeTest.Corps(ATLAS) + " "); Rouvrir(); Assert.AreNotSame(levee, carte.Terrain, "un atlas qui change ne fait rien relever"); levee = carte.Terrain;
            var autrement = new byte[formes.Length + 1]; formes.CopyTo(autrement, 0); autrement[formes.Length] = (byte)' '; formes = autrement; Rouvrir(); Assert.AreNotSame(levee, carte.Terrain, "des formes qui changent ne font rien relever");
        }
        private const string ATLAS = "atlas-graine0.json";
        private int RangServi(long cellId) { for (int r = 0; r < carte.Lue.Cellules.Count; r++) if (carte.Lue.Cellules[r].CellId == cellId) return r; throw new ArgumentException("cellule " + cellId + " non servie"); }
        // Sans formes, ou avec des formes que le levé refuse, la carte ne se pose pas : elle dit pourquoi elle ne se
        // dessine pas, ne dessine aucune cellule seule, et la lecture repart.
        [Test] public void Sans_formes_la_carte_ne_se_dessine_pas_et_dit_pourquoi() {
            statutDesFormes = 404; formes = System.Text.Encoding.UTF8.GetBytes("{\"erreur\":\"introuvable\"}"); Servir(0, 200, Fixture); Poser(); Lire(1);
            Assert.IsTrue(carte.CellulesPosees == 0 && carte.CellulesServies == -1 && carte.Terrain == null && TerrainsSousLaCarte == 0, carte.CellulesPosees + " posées, " + TerrainsSousLaCarte + " terrain(s)");
            StringAssert.StartsWith(CarteDessinee.NON_DESSINEE + "formes : statut 404", carte.TexteAffiche); Assert.IsTrue(objet.GetComponentInChildren<Text>().text == carte.TexteAffiche);
            Assert.IsTrue(Demandes("/carte") == 1 && Demandes("/formes") == 1, "la carte ne demande pas ses formes après la carte");
            // Des formes qui ne sont pas celles de la carte : le levé les refuse, et la carte le dit à la lecture suivante.
            formes = File.ReadAllBytes(Application.dataPath + "/ForgeLocal3D/Pont/Tests/" + FormesDeTest.FORMES); statutDesFormes = 200; Lire(3.5);
            Assert.IsTrue(carte.CellulesPosees == 0 && carte.Terrain == null, carte.TexteAffiche);
            StringAssert.StartsWith(CarteDessinee.NON_DESSINEE + "formes : des formes de 16 cellules pour une carte de 596", carte.TexteAffiche);
            // Les formes de la carte servies, la lecture qui repart pose la carte.
            formes = FormesDuFixture; Lire(6);
            Assert.IsTrue(carte.CellulesPosees == 596 && carte.TexteAffiche == "" && Demandes("/carte") == 3 && Demandes("/formes") == 3, carte.TexteAffiche + " ; " + Demandes("/carte") + " cartes et " + Demandes("/formes") + " formes demandées");
        }
        // Chaque lieu de la cellule de Pampelune est d'abord à la Navarre, le pays de sa cellule. Ses lieux castillans
        // (`autres_pays` de `/terres`) rattachés à la Castille, une frontière passe entre eux et les autres, à l'intérieur
        // de la cellule ; leur liseré est celui de leur pays. Rejouer le même rattachement, de la cellule puis de ses
        // lieux, ne remesure rien ; un vrai changement remesure.
        [Test] public void Un_lieu_rattache_a_un_autre_pays_fait_naitre_une_frontiere_dans_sa_cellule() {
            ServirOuest(); Poser(); Lire(1); TerrainDeCarte t = carte.Terrain; int rang = RangServi(FormesDeTest.PAMPELUNE), premier = t.PremierLieuDe(rang);
            TerreLue pampelune = FormesDeTest.TerresOuest.Terres.Single(x => x.CellId == FormesDeTest.PAMPELUNE);
            var castillans = new HashSet<long>(pampelune.AutresPays.Select(a => a.Rang));
            string navarre = carte.PaysDe(FormesDeTest.PAMPELUNE), castille = carte.PaysDe(10196); Color rouge = Color.red, bleu = Color.blue;
            Assert.IsTrue(castillans.Count > 0 && !castillans.Contains(0) && navarre != null && castille != null && navarre != castille, "échantillon vide : " + castillans.Count + " lieux castillans, " + navarre + " / " + castille);
            for (int k = 0; k < t.LieuxDe(rang); k++) Assert.AreEqual(navarre, carte.PaysDuLieu(FormesDeTest.PAMPELUNE, t.RangDuLieu(premier + k)), "lieu " + k + " au départ");
            // Les paires de texels voisins de la cellule entre un lieu castillan et un autre.
            var paires = new List<(Vector2, Vector2)>();
            for (int j = 0; j < t.Hauteur; j++)
                for (int i = 0; i + 1 < t.Largeur; i++) {
                    int a = t.Lieux[j * t.Largeur + i] - 1, b = t.Lieux[j * t.Largeur + i + 1] - 1;
                    if (a < 0 || b < 0 || a == b || t.CelluleDuLieu(a) != rang || t.CelluleDuLieu(b) != rang || castillans.Contains(t.RangDuLieu(a)) == castillans.Contains(t.RangDuLieu(b))) continue;
                    paires.Add((t.Coin + new Vector2(i + .5f, j + .5f) * t.Pas, t.Coin + new Vector2(i + 1.5f, j + .5f) * t.Pas));
                }
            float Pire() => paires.Max(q => Mathf.Max(carte.DistanceALaFrontiere(q.Item1.x, q.Item1.y), carte.DistanceALaFrontiere(q.Item2.x, q.Item2.y)));
            Assert.Greater(paires.Count, 20, "échantillon vide : aucun lieu castillan n'en touche un autre");
            Assert.Greater(Pire(), 2f * t.Pas, "une frontière passe déjà entre les lieux castillans et les autres");
            foreach (long r in castillans) Assert.IsTrue(carte.RattacherLieu(FormesDeTest.PAMPELUNE, r, castille, rouge), "lieu " + r);
            Assert.LessOrEqual(Pire(), 2f * t.Pas, "pas de frontière entre les lieux castillans de Pampelune et les autres");
            Assert.IsTrue(carte.PaysDe(FormesDeTest.PAMPELUNE) == navarre && carte.PaysDuLieu(FormesDeTest.PAMPELUNE, castillans.First()) == castille, "le rattachement d'un lieu a changé le pays de la cellule");
            Assert.IsTrue(!carte.RattacherLieu(FormesDeTest.PAMPELUNE, t.LieuxDe(rang), castille, rouge) && !carte.RattacherLieu(-5, 0, castille, rouge) && carte.PaysDuLieu(-5, 0) == null, "un lieu que le service ne sert pas a été rattaché");
            Verser(); int lieuCastillan = t.LieuDe(rang, castillans.First());
            Assert.IsTrue(PaysVerse(lieuCastillan) != PaysVerse(premier) && PaysVerse(lieuCastillan) == PaysVerse(t.PremierLieuDe(RangServi(10196))), "le pays versé d'un lieu castillan n'est pas celui de la Castille");
            Assert.IsTrue(Proches(LisereVerse(PaysVerse(lieuCastillan)), rouge), "le liseré d'un lieu castillan n'est pas celui de son pays");
            // Rejouer : la cellule entière à la Navarre, puis ses lieux castillans à la Castille, comme chaque image.
            int mesures = carte.MesuresDesFrontieres;
            for (int fois = 0; fois < 3; fois++) {
                Assert.IsTrue(carte.Rattacher(FormesDeTest.PAMPELUNE, navarre, bleu)); foreach (long r in castillans) carte.RattacherLieu(FormesDeTest.PAMPELUNE, r, castille, rouge);
                Verser();
            }
            Assert.AreEqual(mesures, carte.MesuresDesFrontieres, "le même rattachement rejoué a remesuré les frontières");
            Assert.IsTrue(carte.RattacherLieu(FormesDeTest.PAMPELUNE, 0, castille, rouge)); Verser();
            Assert.AreEqual(mesures + 1, carte.MesuresDesFrontieres, "un lieu qui change de pays ne remesure pas les frontières");
        }
        // Un éclat demandé pour un pays ne couvre que les lieux qu'il tient dans la cellule, et les suit quand ils changent de main ; sans pays, il les couvre tous.
        [Test] public void Un_eclat_ne_couvre_que_les_lieux_du_pays_demande() {
            ServirOuest(); Poser(); Lire(1); TerrainDeCarte t = carte.Terrain; int rang = RangServi(FormesDeTest.PAMPELUNE), premier = t.PremierLieuDe(rang), n = t.LieuxDe(rang); int instant = 1; void Verser() => carte.Pas(++instant);
            string navarre = carte.PaysDe(FormesDeTest.PAMPELUNE), castille = carte.PaysDe(10196); var or = new Color(0.8f, 0.6f, 0.2f, 1f); var orVerse = new Color(0.8f, 0.6f, 0.2f, CarteDessinee.OPACITE_D_ECLAT);
            int[] Eclaires() => Enumerable.Range(premier, n).Where(l => Proches(Versee(l), orVerse)).Select(l => l - premier).ToArray(); int[] Tenus(string pays) => Enumerable.Range(0, n).Where(k => carte.PaysDuLieu(FormesDeTest.PAMPELUNE, t.RangDuLieu(premier + k)) == pays).ToArray();
            Assert.IsTrue(carte.RattacherLieu(FormesDeTest.PAMPELUNE, 2, castille, Color.red)); Verser(); Assert.IsTrue(Tenus(castille).Length == 1 && Tenus(navarre).Length == n - 1 && n > 3 && Eclaires().Length == 0, "échantillon faussé : " + Tenus(castille).Length + " lieu castillan sur " + n);
            Assert.IsTrue(carte.Eclairer(FormesDeTest.PAMPELUNE, or, castille)); Verser(); CollectionAssert.AreEqual(Tenus(castille), Eclaires(), "l'éclat déborde sur les lieux d'un autre pays");
            Assert.IsTrue(carte.RattacherLieu(FormesDeTest.PAMPELUNE, 3, castille, Color.red)); Verser(); Assert.AreEqual(2, Tenus(castille).Length); CollectionAssert.AreEqual(Tenus(castille), Eclaires(), "l'éclat ne suit pas un lieu qui change de main");
            Assert.IsTrue(carte.Eclairer(FormesDeTest.PAMPELUNE, or)); Verser(); Assert.AreEqual(n, Eclaires().Length, "sans pays, l'éclat ne couvre pas toute la cellule");
        }
        // Un lieu se teint seul ; la cellule entière se teint par son numéro, et la marque cerne tous ses lieux sans les teindre.
        [Test] public void Un_lieu_se_teint_seul_et_la_cellule_entiere_par_son_numero() {
            ServirOuest(); Poser(); Lire(1); TerrainDeCarte t = carte.Terrain; int rang = RangServi(FormesDeTest.PAMPELUNE), premier = t.PremierLieuDe(rang), n = t.LieuxDe(rang);
            var avant = Enumerable.Range(0, t.NombreDeLieux).Select(Versee).ToArray(); Color neuve = new Color(0.2f, 0.7f, 0.3f, 1f), autre = new Color(0.6f, 0.2f, 0.7f, 1f), marque = new Color(0.9f, 0.9f, 0.1f, 1f);
            Assert.IsTrue(n > 2 && Enumerable.Range(premier, n).All(l => Proches(avant[l], avant[premier])), "les lieux d'une cellule n'ont pas, au départ, la teinte de sa puissance");
            Color depart = carte.TeinteDe(FormesDeTest.PAMPELUNE).Value;
            Assert.IsTrue(carte.TeinterLieu(FormesDeTest.PAMPELUNE, 3, neuve)); carte.Pas(2);
            int changees = Enumerable.Range(0, t.NombreDeLieux).Count(l => !Proches(Versee(l), avant[l]));
            Assert.IsTrue(changees == 1 && Proches(Versee(t.LieuDe(rang, 3)), neuve), changees + " lieux ont changé de teinte");
            Assert.IsTrue(carte.TeinteDuLieu(FormesDeTest.PAMPELUNE, 3) == neuve && carte.TeinteDe(FormesDeTest.PAMPELUNE) == depart, "la teinte d'un lieu a changé celle de la cellule");
            Assert.IsTrue(!carte.TeinterLieu(FormesDeTest.PAMPELUNE, n, neuve) && !carte.TeinterLieu(-5, 0, neuve) && carte.TeinteDuLieu(FormesDeTest.PAMPELUNE, n) == null, "un lieu que le service ne sert pas a été teint");
            Assert.IsTrue(carte.Teinter(FormesDeTest.PAMPELUNE, autre)); carte.Pas(3);
            Assert.IsTrue(Enumerable.Range(premier, n).All(l => Proches(Versee(l), autre)), "la cellule entière n'a pas pris sa teinte");
            Assert.IsTrue(Enumerable.Range(0, t.NombreDeLieux).Where(l => l < premier || l >= premier + n).All(l => Proches(Versee(l), avant[l])), "une autre cellule a changé de teinte");
            Assert.IsTrue(carte.Marquer(FormesDeTest.PAMPELUNE, marque)); carte.Pas(4);
            Assert.IsTrue(Enumerable.Range(premier, n).All(l => Proches(Versee(l), autre)) && carte.TeinteDe(FormesDeTest.PAMPELUNE) == autre, "la marque a teint les lieux de la cellule");
            Assert.AreEqual(new Vector4(premier + 1, premier + n, 0, 0), Matiere.GetVector("_LieuxMarques"), "la marque ne cerne pas tous les lieux de la cellule");
            // Le trait suit le bord de la cellule, pas ceux de ses lieux : sur un bord entre deux de ses lieux, il est loin.
            int interieurs = 0, auBord = 0; RectInt zone = t.ZoneDe(rang);
            for (int j = zone.yMin; j < zone.yMax; j++) for (int i = zone.xMin; i < zone.xMax; i++) {
                int k = j * t.Largeur + i, l = t.Lieux[k] - 1; if (l < premier || l >= premier + n) continue;
                float x = t.Coin.x + (i + .5f) * t.Pas, z = t.Coin.y + (j + .5f) * t.Pas; float aLaMarque = carte.DistanceALaMarque(x, z);
                if (t.BordEn(x, z) < .5f && aLaMarque > 3f) interieurs++; else if (aLaMarque < .5f) auBord++;
            }
            Assert.IsTrue(interieurs > 10 && auBord > 10, interieurs + " texels sur un bord intérieur loin du trait, " + auBord + " sur le trait : le trait ne suit pas le bord de la cellule seul");
            Assert.IsTrue(carte.Retirer(FormesDeTest.PAMPELUNE)); carte.Pas(5);
            Assert.IsTrue(Enumerable.Range(premier, n).All(l => Versee(l).a == 0) && carte.TeinteDuLieu(FormesDeTest.PAMPELUNE, 3) == null, "un lieu d'une cellule retirée se dessine encore");
        }
        // Le point le plus loin du bord de chaque lieu, à terre, rend sa terre et le rang de ce lieu ; la mer, rien.
        [Test] public void Le_point_au_coeur_de_chaque_lieu_rend_sa_terre_et_son_rang() {
            ServirOuest(); Poser(); Lire(1); TerrainDeCarte t = carte.Terrain; var coeurs = new int[t.NombreDeLieux]; var loin = new int[t.NombreDeLieux];
            for (int l = 0; l < coeurs.Length; l++) { coeurs[l] = -1; loin[l] = -1; }
            for (int k = 0; k < t.Lieux.Count; k++) { int l = t.Lieux[k] - 1; if (l >= 0 && t.Bords[2 * k] > loin[l]) { loin[l] = t.Bords[2 * k]; coeurs[l] = k; } }
            int justes = 0; var faux = new List<string>();
            for (int l = 0; l < coeurs.Length; l++) {
                int k = coeurs[l]; Vector3 monde = objet.transform.TransformPoint(new Vector3(t.Coin.x + (k % t.Largeur + .5f) * t.Pas, 0f, t.Coin.y + (k / t.Largeur + .5f) * t.Pas));
                long cellId = carte.Lue.Cellules[t.CelluleDuLieu(l)].CellId; var sous = carte.LieuSous(monde);
                if (carte.CelluleSous(monde)?.CellId == cellId && sous.HasValue && sous.Value.cellule.CellId == cellId && sous.Value.rang == t.RangDuLieu(l)) justes++; else faux.Add(cellId + "/" + t.RangDuLieu(l));
            }
            Assert.IsTrue(justes == t.NombreDeLieux && justes > 200, justes + " lieux justes sur " + t.NombreDeLieux + " ; faux : " + string.Join(", ", faux.Take(10)));
            Vector3 auLarge = objet.transform.TransformPoint(new Vector3(t.Coin.x + t.Pas, 0f, t.Coin.y + t.Pas));
            Assert.IsTrue(carte.CelluleSous(auLarge) == null && carte.LieuSous(auLarge) == null, "la mer est sous une terre");
        }
        [Test] public void Une_camera_donnee_n_a_pas_de_vue() {
            Servir(0, 200, Fixture); Attendue(out int servies);
            Camera donnee = new GameObject("Caméra donnée du test").AddComponent<Camera>();
            try {
                objet = new GameObject("Carte du test"); carte = objet.AddComponent<CarteDessinee>(); carte.port = port; carte.camera = donnee; carte.Demarrer(); Lire(1);
                Assert.IsTrue(carte.CellulesPosees == servies && carte.Vue == null, carte.CellulesPosees + " cellules posées, vue " + (carte.Vue == null ? "absente" : "présente"));
            } finally { UnityEngine.Object.DestroyImmediate(donnee.gameObject); }
        }
    }
}
