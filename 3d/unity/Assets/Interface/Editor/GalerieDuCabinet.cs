using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Pont;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.UI;

namespace Forge.Interface.Editor
{
    // La galerie du cabinet : chaque pièce, dans chacun de ses états, puis les écrans remplis des réponses figées du service. Elle se photographie
    // sans jouer et sans service, en quelques secondes : c'est là qu'une matière ou une mesure se juge avant les captures du vrai écran.
    // Unity -batchmode -executeMethod Forge.Interface.Editor.GalerieDuCabinet.Photographier -forgeSortie <dossier absolu> [-forgeSeulement <nom>] [-forgeFond <image de carte>]
    public static class GalerieDuCabinet
    {
        const int LARGEUR = 1920, HAUTEUR = 1080;
        static readonly Dictionary<string, Action<RectTransform>> Planches = new Dictionary<string, Action<RectTransform>>
        {
            { "pieces", LesPieces }, { "icones", LesIcones }, { "accueil", LAccueil }, { "carte", t => LaCarte(t, 100) }, { "carte-140", t => LaCarte(t, 140) }, { "bourg", LeBourg }, { "alertes", LesAlertes }, { "pages-1", t => LesPages(t, 0) }, { "pages-2", t => LesPages(t, 4) }, { "pages-3", t => LesPages(t, 8) }, { "pages-4", t => LesPages(t, 12) }, { "pages-5", t => LesPages(t, 16) }, { "pages-6", t => LesPages(t, 20) }, { "pages-7", t => LesPages(t, 24) },
            { "province", LaProvince }, { "province-batir", CeQuiSeBatit }, { "decisions-1", t => LesDecisions(t, 0) }, { "decisions-2", t => LesDecisions(t, 4) }, { "decisions-3", t => LesDecisions(t, 8) }, { "decisions-4", t => LesDecisions(t, 12) }, { "confirmer", CeQuiSeConfirme }, { "paix", LaPaix },
        };

        public static void Photographier() => Photographier(Planches);
        // Photographie ces planches, puis quitte Unity ; une planche qui échoue n'arrête pas les autres.
        public static void Photographier(IReadOnlyDictionary<string, Action<RectTransform>> planches)
        {
            string dossier = Argument("-forgeSortie") ?? throw new ArgumentException("-forgeSortie <dossier absolu> manque"), seul = Argument("-forgeSeulement"); Directory.CreateDirectory(dossier); int code = 0;
            foreach (var planche in planches.Where(p => seul == null || p.Key.StartsWith(seul, StringComparison.Ordinal)))
                try { Photographier(planche.Value, Path.Combine(dossier, planche.Key + ".png")); Debug.Log("GALERIE : " + planche.Key); }
                catch (Exception e) { code = 1; Debug.LogError("GALERIE : " + planche.Key + " a échoué : " + e); }
            EditorApplication.Exit(code);
        }
        static string Argument(string nom) { var a = Environment.GetCommandLineArgs(); int i = Array.IndexOf(a, nom); return i >= 0 && i + 1 < a.Length ? a[i + 1] : null; }

        // Le jeu dessine son interface à la finesse de l'écran, par-dessus l'image ; la caméra de la galerie, elle, suit la finesse réglée pour le rendu. Le temps d'une photo, elle prend celle de l'écran.
        static void Rendre(Camera camera)
        {
            var rendu = GraphicsSettings.currentRenderPipeline; var finesse = rendu == null ? null : rendu.GetType().GetProperty("renderScale"); object reglee = finesse?.GetValue(rendu); try { finesse?.SetValue(rendu, 1f); camera.Render(); } finally { finesse?.SetValue(rendu, reglee); }
        }
        static void Photographier(Action<RectTransform> dessiner, string chemin)
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene); var camera = new GameObject("Caméra").AddComponent<Camera>(); camera.clearFlags = CameraClearFlags.SolidColor; camera.backgroundColor = new Color(.44f, .47f, .40f); camera.orthographic = true;
            var cible = new RenderTexture(LARGEUR, HAUTEUR, 24, RenderTextureFormat.ARGB32); camera.targetTexture = cible;
            var toile = new GameObject("Galerie", typeof(RectTransform), typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster)); var canvas = toile.GetComponent<Canvas>(); canvas.renderMode = RenderMode.ScreenSpaceCamera; canvas.worldCamera = camera; canvas.planeDistance = 1;
            var echelle = toile.GetComponent<CanvasScaler>(); echelle.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize; echelle.referenceResolution = new Vector2(LARGEUR, HAUTEUR);
            Canvas.ForceUpdateCanvases(); dessiner((RectTransform)toile.transform); for (int i = 0; i < 3; i++) Canvas.ForceUpdateCanvases();
            Rendre(camera); var avant = RenderTexture.active; RenderTexture.active = cible; var photo = new Texture2D(LARGEUR, HAUTEUR, TextureFormat.RGB24, false); photo.ReadPixels(new Rect(0, 0, LARGEUR, HAUTEUR), 0, 0); photo.Apply(); RenderTexture.active = avant;
            File.WriteAllBytes(chemin, photo.EncodeToPNG()); camera.targetTexture = null; UnityEngine.Object.DestroyImmediate(cible); UnityEngine.Object.DestroyImmediate(photo);
        }

        static void LesPieces(RectTransform toile)
        {
            var bandeau = SocleInterface.Cadre(toile, "Bandeau", 0, 0, LARGEUR, 44); Pieces.Habiller(bandeau, Plaque.Bandeau, true);
            var volet = Pieces.Panneau(toile, "Volet", Pieces.HAUT_GAUCHE, 50, 84, 420, 560); Pieces.Entete(volet, "BarreDuPays/tresor", "Économie", () => { }, "Ferme le volet.");
            var page = new Feuille(SocleInterface.Cadre(volet, "Page", 10, 44, 400, 0), 400); page.Commencer();
            page.Section("Grenier", "30 jours"); page.Mesure("Grenier", "AlertesEtOrdres/grenier", "44,6 t", "+42,4 t", Ton.Bon, .34f);
            page.Ligne("BarreDuPays/grain", "Prélevé sur les terres", "+129,4 t", Ton.Bon, new Bulle("Prélevé", "x")); page.Ligne("Cabinet/charrette", "Reçu des vassaux", "+3,1 t", Ton.Bon); page.Ligne("AlertesEtOrdres/marche", "Mangé en route", "−1,2 t", Ton.Mauvais); page.Ligne("Cabinet/couronne", "Dû au suzerain", "0 kg", Ton.Sourd);
            page.Section("Prélèvement"); page.Rangee("Part", null, null, Case.Icone("BarreDuPays/tresor"), Case.Libelle("Part de la récolte"), Case.Bouton(new Geste("Moins", "Cabinet/moins", () => { }, "x")), Case.Valeur("5 %", Ton.Normal, 44), Case.Bouton(new Geste("Plus", "Cabinet/plus", () => { }, "x")));
            page.Section("Terres", "réserve"); page.Jauge(null, "Chambéry", .8f, "7 mois"); page.Jauge(null, "Montmélian", .14f, "23 j", Ton.Mauvais); page.Jauge("Cabinet/capitale", "Un nom beaucoup trop long pour tenir dans sa ligne", .5f, "4 mois", Ton.Attention);
            page.Gestes(new Geste("Bâtir", "Cabinet/construire", () => { }, "x").Avec("Bâtir"), new Geste("Déclarer", "AlertesEtOrdres/defi", () => { }, "x").Avec("Déclarer la guerre").Grave(), new Geste("Centrer", "Cabinet/centrer", () => { }, "x"), new Geste("Assiéger", "AlertesEtOrdres/siege", () => { }, "x").Si("Aucune armée ici."), new Geste("Vivres", "ModesDeCarte/vivres", () => { }, "x").Tenu(true));
            page.Quantite("Paysans", "Cabinet/terres", 120, 400, v => TexteDe(v) + " hommes", v => { }, null); page.Note("Aucune armée levée."); page.Finir(); volet.sizeDelta = new Vector2(420, 44 + page.Hauteur + 10);

            var cartes = Pieces.Panneau(toile, "Bâtiments", Pieces.HAUT_GAUCHE, 500, 84, 420, 300); Pieces.Entete(cartes, "Cabinet/capitale", "Chambéry", () => { }, "Ferme."); var p2 = new Feuille(SocleInterface.Cadre(cartes, "Page", 10, 44, 400, 0), 400); p2.Commencer();
            p2.Cartes(new[] { new Carte { Geste = new Geste("Moulin", "Cabinet/moulin", () => { }, "x"), Etat = "bâti", Ton = Ton.Bon }, new Carte { Geste = new Geste("Marché", "Cabinet/echoppe", () => { }, "x"), Etat = "24 t · 62 j" }, new Carte { Geste = new Geste("Grange", "AlertesEtOrdres/grenier", () => { }, "x"), Part = .62f }, new Carte { Geste = new Geste("Caserne", "BarreDuPays/hommes", () => { }, "x").Si("Le grenier manque de 12 t."), Etat = "manque 12 t", Ton = Ton.Mauvais } }); p2.Finir(); cartes.sizeDelta = new Vector2(420, 44 + p2.Hauteur + 10);

            float x = 960; foreach (Plaque p in new[] { Plaque.FanionDanger, Plaque.FanionAttention, Plaque.FanionInformation, Plaque.FanionBonne }) { var f = Pieces.Habiller(SocleInterface.Cadre(toile, "Fanion", x, 50, 44, 48), p); f.type = Image.Type.Simple; SocleInterface.Icone(f.transform, "AlertesEtOrdres/incendie", 7, 5, 30); x += 50; }
            for (int i = 0; i < 5; i++) { var f = Pieces.Habiller(SocleInterface.Cadre(toile, "Pointe", 1300 + 17 * i, 12, 14, 20), Plaque.Pointe); f.type = Image.Type.Simple; f.color = SocleInterface.Couleur(i < 2 ? "or-clair" : "trait"); }
            x = 960; foreach (var g in new[] { new Geste("a", "Cabinet/rouage", null, "x"), new Geste("b", "Cabinet/rouage", null, "x").Tenu(true), new Geste("c", "Cabinet/rouage", null, "x").Grave(), new Geste("d", "Cabinet/rouage", null, "x").Si("Non.") }) { new BoutonIcone(toile, 46, 42, 28).Placer(x, 120).Regler(g); x += 52; }
            x = 960; foreach (var p in new[] { Plaque.Bouton, Plaque.Survol, Plaque.Presse, Plaque.Choisi, Plaque.Eteint, Plaque.Engagement, Plaque.EngagementSurvol, Plaque.Foyer }) { Pieces.Habiller(SocleInterface.Cadre(toile, p.ToString(), x, 180, 60, 34), p); x += 66; }
            var bulle = new Bulle("Prélevé sur les terres", "5 % de la récolte des trente derniers jours", "F2").Ligne("Chambéry", "+96,0 t", Ton.Bon).Ligne("Aix", "+21,7 t", Ton.Bon).Ligne("Montmélian", "−11,7 t", Ton.Mauvais).Ligne("Modificateurs").Ligne("Concorde tenue", "+5 %", Ton.Bon).Non("Le grenier manque de 12 t.");
            Infobulle.Montrer(toile.GetComponent<Canvas>(), bulle, new Vector2(960, 700));
        }
        static string TexteDe(float v) => Mathf.RoundToInt(v).ToString();

        // Une image de carte derrière les écrans, si on en donne une : un contraste ne se juge pas sur un fond uni.
        public static void Fond(RectTransform toile)
        {
            string chemin = Argument("-forgeFond"); if (chemin == null || !File.Exists(chemin)) return; var image = new Texture2D(2, 2); image.LoadImage(File.ReadAllBytes(chemin)); Pieces.Couvrir(toile, "Fond").gameObject.AddComponent<RawImage>().texture = image;
        }
        static ReglageDuTemps Temps(double vitesse) => new ReglageDuTemps { JoursParSeconde = () => vitesse };

        static readonly Color DU_PAYS = new Color(.56f, .53f, .72f);

        // L'écran du pays sur sa propre toile, montrée par la caméra de la galerie, et ce que la carte y ajoute : le rail, les affaires, les modes et la ville.
        static (EcranDuPays ecran, Volet volet) Ecran(RectTransform toile, LecturePartie partie, double vitesse, int taille = 100) { var ecran = Poser(toile, partie, vitesse, taille); return (ecran, new Volet(ecran.Cadre, new PagesDuPays(ecran.Etat, ecran.Main).Pages)); }
        public static EcranDuPays Poser(RectTransform toile, LecturePartie partie, double vitesse, int taille = 100)
        {
            Fond(toile); var ecran = new EcranDuPays(null, partie, Temps(vitesse)); var ici = toile.GetComponent<Canvas>(); ecran.Toile.renderMode = RenderMode.ScreenSpaceCamera; ecran.Toile.worldCamera = ici.worldCamera; ecran.Toile.planeDistance = ici.planeDistance / 2; var echelle = ecran.Objet.GetComponent<CanvasScaler>(); echelle.enabled = false; echelle.referenceResolution = EcranDuPays.REFERENCE * 100 / taille; echelle.enabled = true; Canvas.ForceUpdateCanvases();
            ecran.Etat.LireLeNom = PartieFigee.NomDuLieu; ecran.Vue.Regler(new Geste("Ma capitale", "Cabinet/centrer", () => { }, "x")); ecran.Vue.Montrer(true); ecran.Main.Page = PartieFigee.Page; return ecran;
        }

        // Le choix du pays, avant toute partie.
        static void LAccueil(RectTransform toile)
        {
            var partie = PartieFigee.Lire(PartieFigee.SansPays()); var (ecran, volet) = Ecran(toile, partie, 0); volet.Rail.gameObject.SetActive(false); ecran.Vue.Montrer(false); ecran.Afficher(PartieFigee.Carte());
            var accueil = new AccueilDuPays(ecran.Cadre, () => partie, PartieFigee.Carte, PartieFigee.Terres, null, id => Color.HSVToRGB((id.GetHashCode() & 255) / 255f, .4f, .7f)); accueil.Afficher(); PartieFigee.Attendre(() => { accueil.Afficher(); return !accueil.LectureEnVol; });
        }

        // La carte au jeu : l'écran du pays et une page, les affaires en cours, l'armée tenue, la légende du mode et la ville ; à sa taille ordinaire, et à la plus grande du menu.
        static void LaCarte(RectTransform toile, int taille)
        {
            var partie = PartieFigee.Lire(PartieFigee.Lecture(null, null, PartieFigee.Flux)); var (ecran, volet) = Ecran(toile, partie, 2, taille); var terres = PartieFigee.Carte(); var armees = PartieFigee.Armees(); PartieFigee.Remettre(ecran, () => ecran.Afficher(terres, armees, DU_PAYS));
            ecran.Alertes.Annoncer("AlertesEtOrdres/incendie", "Incendie", "Incendie à Chambéry : 3 maisons brûlées", Ton.Mauvais, null); ecran.Alertes.Afficher(1); volet.Ouvrir(PagesDuPays.PAYS); new ListeDesAffaires(ecran.Cadre, ecran.Etat, ecran.Main).Afficher();
            var legende = new LegendeDeCarte(ecran.Cadre, _ => { }, m => new Bulle(m.ToString())); legende.Tenir(ModeDeCarte.Vivres); legende.Ecrire(ModeDeCarte.Vivres, new EchelleDuMode(true, new[] { SocleInterface.Couleur("braise"), SocleInterface.Couleur("ambre"), SocleInterface.Couleur("mousse") }, "0", "6 mois", "1 an"), null); new BoutonDeLaVille(ecran.Cadre, () => partie, (_, __) => true).Afficher();
            if (taille > 100) { var fiche = new FicheDArmee(ecran.Cadre, ecran.Etat, ecran.Main, (maison, cellule) => PartieFigee.Ordres()); fiche.Choisir(9); fiche.Afficher(); }
        }

        // Le plan d'un bourg du pays, une rue en cours de tracé.
        static void LeBourg(RectTransform toile)
        {
            Fond(toile); var etat = PartieFigee.Etat(); var plan = PartieFigee.Plan(PartieFigee.CHAMBERY); var bourg = new DossierBourg(toile, etat, new MainDuJoueur(), new LectureDossier(_ => System.Threading.Tasks.Task.FromResult(plan))); bourg.Ouvrir(PartieFigee.CHAMBERY); bourg.Afficher(0); Canvas.ForceUpdateCanvases(); bourg.Afficher(0);
            bourg.Cadre.GetComponentsInChildren<Button>().First(b => b.name == DossierBourg.TRACER).onClick.Invoke(); foreach (var p in new[] { new Vector2(-90, 40), new Vector2(-20, 60), new Vector2(60, 30) }) bourg.Poser(p); bourg.Afficher(0);
        }

        // Toutes les sortes d'alertes à la fois, l'infobulle d'une d'elles, et celle d'un mois.
        static void LesAlertes(RectTransform toile)
        {
            Fond(toile); var etat = PartieFigee.Etat(null, (Dictionary<string, object>)PartieFigee.Document("alertes-savoie")["tout"]); var rangee = new RangeeDAlertes(toile, etat, new MainDuJoueur(), null); rangee.Afficher(0); float y = 200; var canvas = toile.GetComponent<Canvas>();
            foreach (var a in rangee.Montrees) { SocleInterface.Icone(toile, MotsDuPays.IconeDAlerte(a.Sorte), 40, y, 30); Pieces.Ecrire(toile, a.Sorte, a.Nom + " · " + a.Nombre + " · " + RangeeDAlertes.Dire(a).EnTexte.Replace("\n", " / "), 80, y, 1200, 30); y += 34; }
            new BlocDuTemps(toile, etat, Temps(0)).Afficher(); Infobulle.Montrer(canvas, RangeeDAlertes.Dire(rangee.Montrees.OrderByDescending(a => a.Nombre).First()), new Vector2(1400, 700));
        }

        static Page UneProvince(string nom, EtatDuPays etat, MainDuJoueur main) { var lecture = new LectureDeProvince((c, m) => PartieFigee.Province(nom)); lecture.Choisir(PartieFigee.Province(nom).Donnees.CellId); PartieFigee.Attendre(() => { lecture.Pas(PartieFigee.SAVOIE, 0); return lecture.Montree != null; }); return new PageDeProvince(etat, main, lecture, _ => "montagne", _ => new Color(.56f, .53f, .72f)).Page; }
        // Ce qui se bâtit dans la province de la capitale, les spécialités qu'elle peut prendre, puis la province d'un vassal qui a la sienne.
        static void CeQuiSeBatit(RectTransform toile)
        {
            Fond(toile); var etat = PartieFigee.Etat(); int i = 0; foreach (var (nom, ouvrir) in new[] { ("chambery", PageDeProvince.BATIR), ("chambery", PageDeProvince.SPECIALITE), ("vassal", null), ("vassal", PageDeProvince.BATIR) })
            {
                var cadre = SocleInterface.Cadre(toile, nom + " " + i, i++ * 478, 0, 470, HAUTEUR); var main = PartieFigee.Main(); var page = UneProvince(nom, etat, main); var volet = new Volet(cadre, new[] { page }); main.Recrire = volet.Recrire; volet.Montrer(page); if (ouvrir == null) continue; cadre.GetComponentsInChildren<Button>().Single(b => b.name == ouvrir).onClick.Invoke(); volet.Afficher();
            }
        }

        // La province de la capitale et une terre d'ailleurs, l'armée tenue et sa marche, les affaires en cours.
        static void LaProvince(RectTransform toile)
        {
            Fond(toile); var etat = PartieFigee.Etat(); var main = PartieFigee.Main(); new BandeauDuMonde(toile, etat, main).Afficher(new Color(.56f, .53f, .72f)); new BlocDuTemps(toile, etat, Temps(0)).Afficher(); new ListeDesAffaires(toile, etat, main).Afficher(9);
            Page Province(string nom) => UneProvince(nom, etat, main);
            new Volet(toile, new PagesDuPays(etat, main).Pages).Montrer(Province("chambery")); var autre = SocleInterface.Cadre(toile, "Ailleurs", 440, 0, 470, HAUTEUR); var seconde = Province("france"); new Volet(autre, new[] { seconde }).Montrer(seconde);
            var troisieme = SocleInterface.Cadre(toile, "Ses lieux", 880, 0, 470, HAUTEUR); var lieux = Province("vassal"); var volet = new Volet(troisieme, new[] { lieux }); volet.Montrer(lieux); volet.Choisir(1);
            var fiche = new FicheDArmee(toile, etat, main, (maison, cellule) => PartieFigee.Ordres()); fiche.Choisir(9); fiche.Viser(10322); PartieFigee.Attendre(() => { fiche.Afficher(); return fiche.Marche != null; });
        }

        // Ce que le pays doit trancher, quatre fenêtres côte à côte.
        static void LesDecisions(RectTransform toile, int premiere)
        {
            Fond(toile); var etat = PartieFigee.Etat(); var main = PartieFigee.Main(); int i = 0; foreach (var d in etat.Decisions.Decisions.Skip(premiere).Take(4)) new FenetreAChoix(SocleInterface.Cadre(toile, d.Titre, 5 + i++ * 478, 0, 470, HAUTEUR), etat, main).Decider(d.Cle);
        }
        // Une guerre à confirmer, et le menu.
        static void CeQuiSeConfirme(RectTransform toile)
        {
            Fond(toile); var etat = PartieFigee.Etat(); var main = PartieFigee.Main(); var guerre = new FenetreAChoix(SocleInterface.Cadre(toile, "Guerre", 5, 0, 470, HAUTEUR), etat, main); main.Demander = guerre.Demander; main.Confirmer("g", PageDeProvince.DECLARER, "AlertesEtOrdres/defi", null, "{}", "Guerre", null, new Bulle("Milan").Ligne("Habitants", "1 210 400").Ligne("Hommes à lever", "9 800"));
            var menu = new MenuDuJeu(toile, _ => { }, () => { }); menu.Ouvrir();
        }

        // La paix à composer : ses termes et l'avis de l'autre, ce qu'on en reçoit, ce qu'on cède.
        static void LaPaix(RectTransform toile)
        {
            Fond(toile); var etat = PartieFigee.Etat(); for (int i = 0; i < 3; i++) { var main = new MainDuJoueur(); var paix = new PageDePaix(etat, main, (m, c, t) => PartieFigee.DevisDePaix()); paix.Ouvrir(PartieFigee.FRANCE); PartieFigee.Attendre(() => { paix.Pas(0); return paix.Devis != null; }); if (i == 2) paix.Basculer(paix.Devis.MesTerres[0].CellId); var volet = new Volet(SocleInterface.Cadre(toile, "Paix " + i, i * 480, 0, 470, HAUTEUR), new[] { paix.Page }); volet.Montrer(paix.Page); volet.Choisir(i); }
        }

        // Quatre pages côte à côte, chacune dans une toile de sa largeur.
        static void LesPages(RectTransform toile, int premiere)
        {
            Fond(toile); var etat = PartieFigee.Etat(); var pages = new PagesDuPays(etat, PartieFigee.Main()); var tout = pages.Pages.Append(pages.Regarder(PageServie.PAYS, PartieFigee.MILAN)).Append(pages.Regarder(PageServie.VASSAL, PartieFigee.MOUDON)).Append(pages.Regarder(PageServie.PERSONNE, PartieFigee.BONNE)).Append(pages.Regarder(PageServie.INTRIGUER, PartieFigee.MILAN)).SelectMany(p => p.Onglets.Select(o => (p, o))).Skip(premiere).Take(4).ToList();
            for (int i = 0; i < tout.Count; i++) { var (page, onglet) = tout[i]; var cadre = SocleInterface.Cadre(toile, page.Nom, i * 478, 0, 470, HAUTEUR); new Volet(cadre, new[] { page }).Ouvrir(page.Nom, onglet.Nom); }
        }

        static void LesIcones(RectTransform toile)
        {
            float x = 20, y = 20; string racine = "Assets/Interface/Resources/" + SocleInterface.ICONES; foreach (var chemin in AssetDatabase.FindAssets("t:Texture2D", new[] { racine.TrimEnd('/') }).Select(AssetDatabase.GUIDToAssetPath).OrderBy(c => c, StringComparer.Ordinal))
            {
                string nom = chemin.Substring(racine.Length).Replace(".png", ""); new BoutonIcone(toile, 38, 38, 26).Placer(x, y).Regler(new Geste(nom, nom, null, "x")); Pieces.Ecrire(toile, nom, nom, x + 46, y, 150, 38, 12); y += 44; if (y > HAUTEUR - 50) { y = 20; x += 225; }
            }
        }
    }
}
