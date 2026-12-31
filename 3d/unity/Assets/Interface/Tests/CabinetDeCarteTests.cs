using System; using Object = UnityEngine.Object;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.TestTools;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    public sealed class CabinetDeCarteTests
    {
        // Un port que rien n'écoute : un test ne lit, ne règle ni n'avance jamais le monde d'un service ouvert à côté.
        const int PORT_MORT = 1;
        GameObject racine;
        CabinetDeCarte cabinet;
        [SetUp] public void Ouvrir()
        {
            racine = new GameObject("Carte de contrôle", typeof(CarteDessinee), typeof(HorlogeDeCarte), typeof(FicheDeCellule), typeof(ReperesDeDepart));
            racine.GetComponent<CarteDessinee>().port = PORT_MORT; cabinet = racine.AddComponent<CabinetDeCarte>();
            cabinet.Construire();
        }
        [TearDown] public void Fermer() { if (ecran != null) { camera.targetTexture = null; Object.DestroyImmediate(ecran); ecran = null; } racine.GetComponent<CarteDessinee>().Arreter(); Object.DestroyImmediate(racine); }

        [Test] public void LeChoixDirectDuPrototypeEstArrete()
        {
            var prototype = racine.GetComponent<ReperesDeDepart>();
            Assert.That(prototype.enabled, Is.False);
            prototype.Choisir(Vector2.zero);
            Assert.That(prototype.ChoixEnVol, Is.False);
        }

        RectTransform Toile => cabinet.Ecran.Cadre;
        // Le monde a servi la maison du joueur : l'accueil est fermé, l'écran du pays est ouvert.
        void Jouer() { Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher(); Assert.That(cabinet.Accueil.Ouvert, Is.False, "l'accueil reste ouvert sur une maison servie"); }
        // La Savoie telle que le vrai service la rend. Ses décisions s'ouvrent d'elles-mêmes, l'une après l'autre ; elles se remettent à plus tard.
        void JouerLaSavoie() { cabinet.Partie = PartieFigee.Lire(PartieFigee.Lecture(null, null, PartieFigee.Flux)); PartieFigee.Remettre(cabinet.Ecran, cabinet.Afficher); Assert.That(cabinet.Ecran.Etat.Maison, Is.EqualTo(PartieFigee.SAVOIE)); }
        // Ce que l'écran a demandé au monde en s'écrivant lui revient, une réponse par image.
        void Ramasser(Func<bool> pret) { double t = 1; var avant = System.Threading.SynchronizationContext.Current; System.Threading.SynchronizationContext.SetSynchronizationContext(null); try { PartieFigee.Attendre(() => { cabinet.Ecran.Lire(t += .001); cabinet.Afficher(); return pret(); }); } finally { System.Threading.SynchronizationContext.SetSynchronizationContext(avant); } }
        static object VitesseDemandee(HorlogeDeCarte horloge) => typeof(HorlogeDeCarte).GetField("vitesseDemandee", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance).GetValue(horloge);
        RectTransform[] Feuillets() => Toile.GetComponentsInChildren<RectTransform>().Where(t => t.name == "Infobulle").ToArray();
        static void Survoler(Component sur, Vector2 point) => ExecuteEvents.Execute(sur.gameObject, new PointerEventData(null) { position = point }, ExecuteEvents.pointerEnterHandler);
        static void Quitter(Component sur, Vector2 point) => ExecuteEvents.Execute(sur.gameObject, new PointerEventData(null) { position = point }, ExecuteEvents.pointerExitHandler);

        // Ce qui se pose sur la carte arrête les clics, pour qu'elle ne les reçoive pas au travers. L'écran ne se construit qu'une fois.
        [Test] public void Ce_qui_couvre_la_carte_arrete_les_clics()
        {
            Jouer(); cabinet.Garder(Terre(7, "Ville test")); cabinet.Afficher(); Assert.That(cabinet.Volet.Montree, Is.SameAs(cabinet.Province.Page), "la terre gardée n'ouvre pas sa province");
            var rail = cabinet.Volet.Rail.Cast<RectTransform>().ToArray(); Assert.That(rail, Is.Not.Empty); // le rail est fait de groupes, chacun son panneau
            foreach (var panneau in new[] { cabinet.Volet.Cadre, cabinet.Ecran.Bandeau.Cadre, cabinet.Ecran.Temps.Cadre }.Concat(rail))
            {
                Assert.That(panneau.gameObject.activeInHierarchy, Is.True, panneau.name + " ne se montre pas"); if (!panneau.TryGetComponent<Image>(out var surface)) surface = panneau.Find("Fond").GetComponent<Image>();
                Assert.That(surface.raycastTarget, Is.True, panneau.name + " laisse passer le clic"); Assert.That(panneau.GetComponentInParent<GraphicRaycaster>(), Is.Not.Null);
            }
            cabinet.Construire(); Assert.That(racine.GetComponentsInChildren<Canvas>().Length, Is.EqualTo(1));
        }

        // Le temps ne se règle ni sans monde, ni avant qu'un pays soit pris ; le bouton dit pourquoi, et l'horloge refuse aussi les touches.
        [Test] public void Le_temps_ne_se_regle_ni_sans_monde_ni_sans_pays()
        {
            var temps = cabinet.Ecran.Temps; var horloge = racine.GetComponent<HorlogeDeCarte>(); cabinet.Afficher(); Assert.That(temps.Pause.Geste.Refus, Is.EqualTo(CabinetDeCarte.SANS_MONDE)); Assert.That(temps.Pause.Clic.interactable, Is.False);
            Poser(horloge, "Lue", Horloge(0)); cabinet.Afficher(); Assert.That(temps.Pause.Geste.Refus, Is.EqualTo(AccueilDuPays.SANS_PAYS)); Assert.That(temps.Pause.Clic.interactable, Is.False); horloge.Basculer(); JugesDeLEcran.Commande(Toile, "Vitesse 2").onClick.Invoke(); Assert.That(VitesseDemandee(horloge), Is.Null, "le temps part sans pays");
            Jouer(); Assert.That(temps.Pause.Geste.Refus, Is.Null); Assert.That(temps.Pause.Clic.interactable, Is.True); JugesDeLEcran.Commande(Toile, "Vitesse 2").onClick.Invoke(); Assert.That(VitesseDemandee(horloge), Is.EqualTo(HorlogeDeCarte.PALIERS[2]), "un pays pris, la vitesse se règle");
        }

        [Test] public void La_terre_gardee_survit_a_la_fin_du_survol()
        {
            Jouer(); cabinet.Garder(Terre(7, "Ville test")); racine.GetComponent<FicheDeCellule>().Quitter(); cabinet.Afficher();
            Assert.That(cabinet.Retenue?.CellId, Is.EqualTo(7), "la terre gardée tombe avec le survol"); Assert.That(cabinet.Volet.Montree, Is.SameAs(cabinet.Province.Page)); Assert.That(cabinet.Volet.Cadre.gameObject.activeInHierarchy, Is.True);
        }

        // Le rail : une icône par page, dans l'ordre de leurs touches ; la même icône rouvre et referme. La province choisie prend la place d'une page, et une page la sienne.
        [Test] public void Chaque_icone_du_rail_ouvre_sa_page_et_la_referme()
        {
            JouerLaSavoie(); string[] noms = { PagesDuPays.PAYS, PagesDuPays.ECONOMIE, PagesDuPays.TERRES, PagesDuPays.ARMEES, PagesDuPays.DIPLOMATIE, PagesDuPays.CHANTIERS, PagesDuPays.CHRONIQUE, PagesDuPays.MISSIONS }; var volet = cabinet.Volet;
            var icones = volet.Rail.GetComponentsInChildren<Button>(); Assert.That(icones.Select(b => b.name), Is.EqualTo(noms)); Assert.That(volet.Rail.GetComponentsInChildren<Text>(), Is.Empty, "le rail écrit au lieu de montrer"); Assert.That(icones.Select(b => b.transform.Find("Icône").GetComponent<RawImage>().texture).Distinct().Count(), Is.EqualTo(noms.Length), "deux pages ont la même icône");
            for (int i = 0; i < icones.Length; i++)
            {
                Assert.That(icones[i].GetComponent<Infobulle>().Phrase, Is.EqualTo(noms[i] + "\nTouche F" + (i + 1))); icones[i].onClick.Invoke(); cabinet.Afficher(); Assert.That(volet.Montree?.Nom, Is.EqualTo(noms[i])); Assert.That(volet.Cadre.gameObject.activeInHierarchy, Is.True);
                icones[i].onClick.Invoke(); cabinet.Afficher(); Assert.That(volet.Montree, Is.Null, noms[i] + " reste ouverte au second clic"); Assert.That(volet.Cadre.gameObject.activeSelf, Is.False);
            }
            volet.Ouvrir(PagesDuPays.ECONOMIE); cabinet.Garder(Terre(7, "Ville test")); Assert.That(volet.Montree, Is.SameAs(cabinet.Province.Page)); icones[1].onClick.Invoke(); Assert.That(volet.Montree.Nom, Is.EqualTo(PagesDuPays.ECONOMIE)); Assert.That(cabinet.Retenue, Is.Null, "la terre reste choisie derrière une autre page");
        }

        // Tout ouvert à la fois, aucune pièce n'en couvre une autre ni ne sort de l'écran : à chaque page, à chaque forme d'écran, et à la plus grande taille du menu.
        [TestCase(1920, 1080, 100)] [TestCase(1280, 720, 100)] [TestCase(2560, 1080, 100)] [TestCase(1280, 1024, 100)] [TestCase(1920, 1080, 120)] [TestCase(1920, 1080, 140)] public void Rien_ne_se_recouvre(int largeur, int hauteur, int taille)
        {
            JouerLaSavoie(); var ecran = cabinet.Ecran; var legende = racine.GetComponent<CalquesCarte>().Legende; var vue = new GameObject("caméra de la toile").AddComponent<Camera>(); var texture = new RenderTexture(largeur, hauteur, 16);
            try
            {
                vue.targetTexture = texture; ecran.Toile.renderMode = RenderMode.ScreenSpaceCamera; ecran.Toile.worldCamera = vue; var echelle = ecran.Objet.GetComponent<CanvasScaler>(); echelle.enabled = false; echelle.referenceResolution = EcranDuPays.REFERENCE * 100 / taille; echelle.enabled = true; Canvas.ForceUpdateCanvases();
                Assert.That(Toile.rect.width / Toile.rect.height, Is.EqualTo(largeur / (float)hauteur).Within(.01f), "la toile n'a pas la forme de l'écran jugé"); cabinet.Armee.Choisir(9); legende.Ecrire(ModeDeCarte.Relief, new EchelleDuMode(true, ReliefDesTerres.Paliers, "Bas", "Moyen", "Haut"), null); int jugees = 0;
                var pieces = new[] { cabinet.Volet.Rail, cabinet.Volet.Cadre, cabinet.Affaires.Cadre, cabinet.Armee.Cadre, ecran.Alertes.Cadre, ecran.Temps.Cadre, legende.Cadre, legende.Bande, (RectTransform)cabinet.Ville.Bouton.transform };
                foreach (var (page, onglet) in new PagesDuPays(ecran.Etat, ecran.Main).Pages.SelectMany(p => p.Onglets.Select(o => (p.Nom, o.Nom))))
                {
                    cabinet.Volet.Ouvrir(page, onglet); cabinet.Afficher(); Canvas.ForceUpdateCanvases(); cabinet.Afficher(); Canvas.ForceUpdateCanvases(); foreach (var p in pieces) Assert.That(p.gameObject.activeInHierarchy, Is.True, "échantillon vide : « " + p.name + " » ne se montre pas");
                    Assert.That(DefautsDeLEcran.Recouvrements(pieces), Is.Empty, page + " / " + onglet); Rect tout = DefautsDeLEcran.Place(Toile); float jeu = tout.width * 1e-4f; foreach (var p in pieces) { Rect r = DefautsDeLEcran.Place(p); Assert.That(r.xMin >= tout.xMin - jeu && r.xMax <= tout.xMax + jeu && r.yMin >= tout.yMin - jeu && r.yMax <= tout.yMax + jeu, Is.True, "« " + p.name + " » " + r + " sort de l'écran " + tout); } jugees++;
                    // La page la plus longue que le volet puisse porter.
                    cabinet.Volet.Cadre.sizeDelta = new Vector2(Volet.LARGEUR, Toile.rect.height - Volet.Y - Volet.BAS); Assert.That(DefautsDeLEcran.Recouvrements(pieces), Is.Empty, page + " / " + onglet + ", volet plein");
                }
                Assert.That(jugees, Is.GreaterThanOrEqualTo(7)); cabinet.Armee.Cadre.position += (Vector3)(DefautsDeLEcran.Place(cabinet.Volet.Cadre).center - DefautsDeLEcran.Place(cabinet.Armee.Cadre).center); Assert.That(DefautsDeLEcran.Recouvrements(pieces), Is.Not.Empty, "contre-épreuve : l'armée posée sur le volet ne se voit pas");
            }
            finally { ecran.Toile.worldCamera = null; ecran.Toile.renderMode = RenderMode.ScreenSpaceOverlay; vue.targetTexture = null; Object.DestroyImmediate(texture); Object.DestroyImmediate(vue.gameObject); }
        }

        const string JOUEUR = "maison-joueur", B = "maison-b", C = "maison-c";
        LieuxDeCarte lieux; CarteDessinee carte; LecturePartie partie; Camera camera; double horloge;
        [Test] public void LeCabinetConstruitUneSeuleVueDesLieux() { int avant = racine.GetComponents<MonoBehaviour>().Length; Assert.That(racine.GetComponents<LieuxDeCarte>(), Has.Length.EqualTo(1)); cabinet.Construire(); Assert.That(racine.GetComponents<LieuxDeCarte>(), Has.Length.EqualTo(1)); Assert.That(racine.GetComponents<MonoBehaviour>().Length, Is.EqualTo(avant)); }
        [Test] public void LesLieuxDesCellulesTenuesSontLusSansRienPoser()
        {
            Preparer(); Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(10, 1), new LieuTenu(20, 0)); var vus = new List<long>();
            Servir(cell => { vus.Add(cell); return Reponse(cell, 4, false, 3); }); Assert.That(vus, Is.EquivalentTo(new[] { 10L, 20L }), lieux.TexteLegende); Assert.That(lieux.TexteLegende, Does.Contain("\nAlba · relevé au 5 janvier 1400").And.Contain("\nDara · relevé au 5 janvier 1400").And.Contain(LieuxDeCarte.ENTETE));
            // Les lieux du joueur (10-0 et 20-1) voient partir plus de gens qu'il n'en arrive : eux seuls sont en alerte, pas ceux de B ni de C ; et rien n'est posé sur la carte.
            Assert.That(Alertes(), Is.EqualTo("10-0,20-1")); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(1)); Assert.That(Posees(), Is.Empty, "la lecture des lieux a posé quelque chose sur la carte");
            // Chaque lieu en alerte porte une marque, une seule, à côté de sa place servie pour ne pas cacher ce qui y est bâti ; elle se cache hors de la carte politique.
            Assert.That(Marques(), Is.EqualTo("10-0,20-1"), "les marques des départs ne sont pas celles des lieux en alerte");
            foreach (var paire in lieux.Marques) Assert.That(paire.Value.GetComponent<MeshFilter>().sharedMesh.name, Is.EqualTo("Marque des départs"));
            Voir(60f); lieux.SuivreLaVue(); Vector2 marque = camera.WorldToScreenPoint(lieux.Marques[(10, 0)].position), place = camera.WorldToScreenPoint(carte.PositionSurLaCarte(new PointCarte(1000, 2000), LieuxDeCarte.HAUTEUR_DE_LA_MARQUE).Value);
            Assert.That(marque.x - place.x, Is.EqualTo(LieuxDeCarte.A_COTE_PX.x).Within(.5f), "la marque n'est pas à droite de son lieu"); Assert.That(marque.y - place.y, Is.EqualTo(LieuxDeCarte.A_COTE_PX.y).Within(.5f), "la marque n'est pas au-dessus de son lieu");
            lieux.MontrerLesMarques(false); Assert.That(lieux.Marques.Values.All(m => !m.gameObject.activeInHierarchy), Is.True, "une marque se montre hors de la carte politique"); lieux.MontrerLesMarques(true);
            // Servie renversée, la même réponse donne le même ensemble trié et la même version.
            Servir(cell => Reponse(cell, 11, true, 3)); Assert.That(lieux.TexteLegende, Does.Contain("relevé au 12 janvier 1400")); Assert.That(Alertes(), Is.EqualTo("10-0,20-1")); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(1), "une relecture identique change la version"); Assert.That(Posees(), Is.Empty);
            Assert.That(Marques(), Is.EqualTo("10-0,20-1"), "une relecture identique change les marques");
            Servir(cell => Reponse(cell, 12, false, 1)); Assert.That(lieux.TexteLegende, Does.Contain("relevé au 13 janvier 1400")); Assert.That(Alertes(), Is.Empty); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(2)); Assert.That(Posees(), Is.Empty);
            Assert.That(Marques(), Is.Empty, "une marque reste sur un lieu qui n'est plus en alerte");
        }
        string Marques() => string.Join(",", lieux.Marques.Keys.OrderBy(k => k).Select(k => k.cell + "-" + k.rang));
        [TestCase(JOUEUR, 7L, 2L, true)] [TestCase(JOUEUR, 9L, 2L, true)] [TestCase(JOUEUR, 2L, 7L, false)] [TestCase(JOUEUR, 7L, 7L, false)] [TestCase(JOUEUR, 0L, 0L, false)] [TestCase(B, 7L, 2L, false)] [TestCase(B, 9L, 2L, false)] [TestCase(B, 2L, 7L, false)] [TestCase(B, 7L, 7L, false)] [TestCase(B, 0L, 0L, false)] public void LAlerteSuitLeSoldeDesLieuxDuJoueur(string maitre, long partis, long arrives, bool alerte)
        {
            Preparer(); Publier(JOUEUR, new LieuTenu(10, 0)); Servir(_ => LectureLieu.De(Cellule(10, 3, Place(10, 0, 1000, 2000, maitre, partis, arrives))));
            Assert.That(Alertes(), Is.EqualTo(alerte ? "10-0" : ""), maitre + " " + partis + "/" + arrives); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(alerte ? 1 : 0)); Assert.That(Posees(), Is.Empty);
            if (partis == 0 && arrives == 0) Assert.That(lieux.TexteLegende.Contains("absent"), Is.False, lieux.TexteLegende);
        }
        [Test] public void LAlertePeutDisparaitreEtReparaitre()
        {
            Preparer(); Publier(JOUEUR, new LieuTenu(10, 0)); long tick = 4; FluxDeLieu flux = new FluxDeLieu(0, 7, 2); string cause = null;
            void Lire() => Servir(_ => LectureLieu.De(Cellule(10, tick, new LieuPlace(0, new PointCarte(1000, 2000), JOUEUR, flux, cause, nom: NomDe(10, 0)))));
            void Passer() { lieux.Pas(horloge); var fin = DateTime.UtcNow.AddSeconds(5); while (lieux.LectureEnVol && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5); lieux.Pas(horloge); horloge += LieuxDeCarte.PERIODE_S; }
            Lire(); Assert.That(Alertes(), Is.EqualTo("10-0")); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(1));
            tick = 5; Lire(); Assert.That(lieux.TexteLegende, Does.Contain("relevé au 6 janvier 1400")); Assert.That(Alertes(), Is.EqualTo("10-0")); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(1), "une relecture identique change la version");
            flux = new FluxDeLieu(0, 7, 7); tick = 6; Lire(); Assert.That(Alertes(), Is.Empty); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(2));
            flux = null; cause = "flux non fournis"; tick = 7; Lire(); Assert.That(lieux.TexteLegende, Does.Contain("\nAlba : flux non fournis").And.Contain("relevé au 8 janvier 1400")); Assert.That(Alertes(), Is.Empty, "un lieu sans flux servi est en alerte"); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(2));
            flux = new FluxDeLieu(0, 7, 2); cause = null; tick = 8; Lire(); Assert.That(lieux.TexteLegende, Does.Not.Contain("flux non fournis").And.Contain("relevé au 9 janvier 1400")); Assert.That(Alertes(), Is.EqualTo("10-0")); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(3));
            // La maison change : l'alerte de l'ancienne ne reste pas.
            Publier(C, new LieuTenu(10, 0)); Passer(); Assert.That(Alertes(), Is.Empty); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(4)); Assert.That(lieux.Peint, Is.True);
            Publier(JOUEUR, new LieuTenu(10, 0)); Passer(); tick = 9; Lire(); Assert.That(Alertes(), Is.EqualTo("10-0")); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(5));
            // La maison se vide : plus d'alerte, plus de lieux peints.
            Poser(partie, "Monde", null); Passer(); Assert.That(Alertes(), Is.Empty); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(6)); Assert.That(lieux.Peint, Is.False);
        }
        [Test] public void LesAbsencesEtLaNavigationRestentHonnetes()
        {
            Preparer(); int n = 0; lieux.Lecteur = _ => { n++; return null; }; lieux.Pas(0); lieux.Pas(3); Assert.That(n == 0 && Alertes() == "" && Posees().Length == 0, Is.True);
            var porte = new System.Threading.Tasks.TaskCompletionSource<bool>(); lieux.Lecteur = cell => { System.Threading.Interlocked.Increment(ref n); porte.Task.Wait(8000); return Complet(cell, 3); };
            Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(20, 0)); lieux.Pas(0); var fin = DateTime.UtcNow.AddSeconds(5); while (n < 1 && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5); lieux.Pas(1); Assert.That(n, Is.EqualTo(1), lieux.TexteLegende);
            Publier("maison-ancienne", new LieuTenu(10, 0), new LieuTenu(20, 0)); porte.TrySetResult(true); fin = DateTime.UtcNow.AddSeconds(5); while (lieux.LectureEnVol && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5); lieux.Pas(1);
            Assert.That(Alertes() == "" && n == 2 && !lieux.LectureEnVol, Is.True, lieux.TexteLegende); horloge = 2; Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(10, 1), new LieuTenu(20, 0)); Servir(cell => Complet(cell, 8)); Assert.That(Alertes(), Is.EqualTo("10-0,20-0"));
            void Reprise(Func<long, LectureLieu> mauvais, string alertes, string texte) { Servir(mauvais); Assert.That(Alertes(), Is.EqualTo(alertes), lieux.TexteLegende); Assert.That(lieux.TexteLegende, Does.Contain(texte)); Servir(cell => Complet(cell, 8)); Assert.That(Alertes(), Is.EqualTo("10-0,20-0")); }
            Reprise(cell => cell == 10 ? LectureLieu.Absent("lecture refusée") : Complet(cell, 8), "20-0", "\nTerre sans lieux lus : lecture refusée");
            Reprise(cell => cell == 10 ? LectureLieu.De(Cellule(10, 8)) : Complet(cell, 8), "20-0", "\nTerre sans lieux lus : liste vide");
            Reprise(cell => cell == 10 ? LectureLieu.De(new Lieu(10, 8, 1400, 1, 1, new Dictionary<string, double>(), 0, 0, lieux: null, absenceDesLieux: "clé absente : lieux")) : Complet(cell, 8), "20-0", "\nTerre sans lieux lus : clé absente : lieux");
            // Un lieu du joueur sans point reste en alerte : son flux est servi ; son point absent se dit dans le relevé.
            Reprise(cell => cell == 10 ? LectureLieu.De(Cellule(10, 8, Place(10, 0, 1000, 2000, JOUEUR, 2, 1), new LieuPlace(1, null, JOUEUR, new FluxDeLieu(0, 2, 1), nom: NomDe(10, 1)))) : Complet(cell, 8), "10-0,10-1,20-0", "\nAlba · Brivas : point absent");
            Reprise(cell => cell == 10 ? LectureLieu.De(Cellule(10, 8, Place(10, 0, 1000, 2000, JOUEUR, 2, 1), new LieuPlace(1, new PointCarte(4000, 2000), null, new FluxDeLieu(0, 2, 1), nom: NomDe(10, 1)))) : Complet(cell, 8), "10-0,20-0", "\nAlba · Brivas : maître absent");
            Vector2 centre = carte.Vue.Centre; float echelle = carte.Vue.Echelle; Vector3 pos = camera.transform.position; Color teinte = carte.TeinteDe(10).Value; string alertes = Alertes(); int version = lieux.VersionDesAlertes; Servir(cell => Complet(cell, 9)); Servir(cell => Complet(cell, 10)); Servir(cell => Complet(cell, 11));
            Assert.That(Alertes() == alertes && lieux.VersionDesAlertes == version && carte.Vue.Centre == centre && carte.Vue.Echelle == echelle && camera.transform.position == pos && carte.TeinteDe(10) == teinte, Is.True); Assert.That(Posees(), Is.Empty);
        }
        // Flèches du prélèvement et du dû.
        FlechesDeCarte fleches;
        [Test] public void LeCabinetConstruitUneSeuleVueDesFleches() { Assert.That(racine.GetComponents<FlechesDeCarte>(), Has.Length.EqualTo(1)); cabinet.Construire(); Assert.That(racine.GetComponents<FlechesDeCarte>(), Has.Length.EqualTo(1)); }
        [TestCase(0d, 0f)] [TestCase(1000d, 4f)] [TestCase(200000d, 4f)] [TestCase(218086d, 4.36172f)] [TestCase(300000d, 6f)] [TestCase(400000d, 8f)] [TestCase(10000000d, 8f)] public void LEpaisseurEstAbsolueEtPlafonnee(double kg, float km) => Assert.That(FlechesDeCarte.Epaisseur(kg), Is.EqualTo(km).Within(1e-4f));
        [Test] public void UneFlecheParLieuTenuVersLeSiege()
        {
            Preparer(); fleches = racine.GetComponent<FlechesDeCarte>(); Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(10, 1), new LieuTenu(20, 0));
            Func<long, LectureLieu> Lu(double a, FluxDeLieu f20) => cell => LectureLieu.De(cell == 10 ? Cellule(10, 5, new LieuPlace(0, new PointCarte(1, 2), JOUEUR, new FluxDeLieu(1234.4, 0, 0), nom: NomDe(10, 0)), new LieuPlace(1, new PointCarte(30001, 2), JOUEUR, new FluxDeLieu(a, 0, 0), nom: NomDe(10, 1)), new LieuPlace(2, new PointCarte(-29999, 2), B, new FluxDeLieu(90000, 0, 0), nom: NomDe(10, 2)))
                : Cellule(20, 5, new LieuPlace(0, new PointCarte(1, 40002), JOUEUR, f20, f20 == null ? "flux non fournis" : null, nom: NomDe(20, 0))));
            foreach (var (a, b) in new[] { (100000d, 218086d), (25000d, 400000d) })
            {
                Servir(Lu(a, new FluxDeLieu(b, 0, 0))); string t = fleches.TexteLegende; Assert.That(Fleches(), Is.EquivalentTo(new[] { "Flèche 10-1", "Flèche 20-0" }), t); Fleche("10-1", new PointCarte(30001, 2), a); Fleche("20-0", new PointCarte(1, 40002), b);
                Assert.That(t, Does.Contain(FlechesDeCarte.ENTETE).And.Contain("\nSiège : 1,23 t prélevés sur place, sans flèche").And.Contain("\nAlba · Brivas → Siège : " + TexteDuMonde.Masse(a)).And.Contain("\nDara → Siège : " + TexteDuMonde.Masse(b)).And.Not.Contain("10-2").And.Not.Contain("Cerda"));
            }
            Servir(Lu(0, null)); Assert.That(Fleches(), Is.Empty); Assert.That(fleches.TexteLegende, Does.Contain("\nAlba · Brivas → Siège : 0 kg").And.Contain("\nDara → Siège : flux non fournis"));
            Servir(Lu(100000, new FluxDeLieu(1, 0, 0))); Assert.That(Fleches(), Has.Length.EqualTo(2)); Servir(cell => cell == 10 ? LectureLieu.Absent("refus témoin") : LectureLieu.De(new Lieu(20, 5, 1400, 1, 1, new Dictionary<string, double>(), 0, 0, absenceDesLieux: "lieux non servis"))); Assert.That(Fleches(), Is.Empty); Assert.That(fleches.TexteLegende, Does.Contain("\nAucune flèche d'une terre sans lieux lus : refus témoin").And.Contain("\nAucune flèche d'une terre sans lieux lus : lieux non servis").And.Not.Contain("Brivas").And.Not.Contain("Dara"));
            Servir(Lu(100000, new FluxDeLieu(1, 0, 0))); Assert.That(Fleches(), Has.Length.EqualTo(2)); Publier(C, new LieuTenu(10, 0)); lieux.Pas(horloge); Assert.That(Fleches(), Is.Empty); Assert.That(fleches.TexteLegende, Does.Not.Contain("Brivas"));
        }
        [Test] public void LeDuPartVersLeSiegeDuSuzerain()
        {
            Preparer(); fleches = racine.GetComponent<FlechesDeCarte>(); int n = 0; fleches.Lecteur = _ => { n++; return null; }; fleches.Pas(0); Assert.That(n == 0 && !fleches.LectureEnVol, Is.True); Publier(JOUEUR, new LieuTenu(10, 0));
            MaisonLue M(string id, PointCarte? p, string raison = null) => new MaisonLue(id, id, new SiegeDeMaison(p == null ? (long?)null : 30, p == null ? (long?)null : 0, id == JOUEUR ? "Siège" : "Capitale", p), new LieuTenu[0], raison == null ? new Dictionary<string, string>() : new Dictionary<string, string> { ["siege"] = raison });
            Lecture<ComptesDeMaison> Comptes(string id, PointCarte? p, string suzerain, string raison = null) => Lecture<ComptesDeMaison>.De(new ComptesDeMaison(M(id, p, raison), suzerain, 0.6, null, new FluxDeMaison(999999, 0, id == JOUEUR ? 76788.18 : 5, 0, 0, 0, 0, null)));
            PointCarte haut = new PointCarte(60001, 50002), siege = new PointCarte(1, 2); Func<string, Lecture<ComptesDeMaison>> bon = id => id == JOUEUR ? Comptes(JOUEUR, siege, B) : Comptes(B, haut, null);
            var etapes = new (Func<string, Lecture<ComptesDeMaison>>, string)[] { (bon, "\nSiège → Capitale : 76,8 t de dû"), (_ => Comptes(JOUEUR, siege, null), "\nDû au suzerain : sans suzerain : aucun dû"),
                (id => id == JOUEUR ? Comptes(JOUEUR, siege, B) : Comptes(B, null, null, "siège non servi"), "\nDû au suzerain : siège du suzerain hors carte : siège non servi"), (_ => Lecture<ComptesDeMaison>.Absent("refus témoin"), "\nDû au suzerain : lecture refusée : refus témoin"), (bon, "Capitale : ") };
            foreach (var (lire, texte) in etapes) { Du(lire); bool vue = lire == bon; Assert.That(fleches.TexteLegende, Does.Contain(texte)); Assert.That(Fleches(), Is.EqualTo(vue ? new[] { FlechesDeCarte.DU } : new string[0]), texte); if (vue) Fleche("du dû", siege, 76788.18, haut); }
            var porte = new System.Threading.Tasks.TaskCompletionSource<Lecture<ComptesDeMaison>>(); Du(_ => Comptes(JOUEUR, siege, null)); fleches.Lecteur = id => id == JOUEUR ? porte.Task.Result : bon(id); fleches.Pas(horloge); Assert.That(fleches.LectureEnVol, Is.True);
            Publier(C, new LieuTenu(10, 0)); fleches.Pas(horloge); porte.SetResult(Comptes(JOUEUR, siege, B)); var fin = DateTime.UtcNow.AddSeconds(5); while (fleches.LectureEnVol && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5); fleches.Pas(horloge);
            Assert.That(Fleches(), Is.Empty); Assert.That(fleches.TexteLegende, Does.Not.Contain("de dû"));
        }
        // Les deux légendes nomment chaque terre par son bourg, chaque lieu par son nom servi, et pèsent en tonnes.
        const string ABSENT = "TexteDuMonde : absence déclarée par le monde : ";
        [Test] public void La_legende_des_lieux_nomme_date_et_declare_l_absent()
        {
            Preparer(); Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(10, 1), new LieuTenu(10, 2), new LieuTenu(20, 0), new LieuTenu(30, 0));
            LogAssert.Expect(LogType.Log, ABSENT + "nom absent pour 10-0"); LogAssert.Expect(LogType.Log, ABSENT + "flux absents au tick 4"); LogAssert.Expect(LogType.Log, ABSENT + "lieu 30 : délai dépassé");
            Servir(cell => cell == 30 ? LectureLieu.Absent("lieu 30 : délai dépassé") : LectureLieu.De(cell == 20 ? Cellule(20, 4, Place(20, 0, 8000, 3000, B, 1, 1))
                : Cellule(10, 4, new LieuPlace(0, new PointCarte(1000, 2000), JOUEUR, new FluxDeLieu(0, 1, 1), absenceDuNom: "nom absent pour 10-0"), new LieuPlace(1, new PointCarte(4000, 2000), JOUEUR, null, "flux absents au tick 4", nom: "Brivas"), new LieuPlace(2, null, JOUEUR, new FluxDeLieu(0, 1, 1)))));
            string t = lieux.TexteLegende; const string SANS = "\nBourg sans nom (déclaré absent par le monde)";
            Assert.That(t, Does.Contain(SANS + " · relevé au 5 janvier 1400").And.Contain(SANS + " · Brivas : déclaré absent par le monde").And.Contain(SANS + " · lieu sans nom (nom non fourni) : point absent").And.Contain("\nDara · relevé au 5 janvier 1400").And.Contain("\nTerre sans lieux lus : déclaré absent par le monde"));
            Assert.That(TexteDuMonde.Interdit(t, JOUEUR, B, C) ?? TexteDuMonde.SansUnite(t), Is.Null, t); Assert.That(Posees(), Is.Empty, "le relevé est dit, mais rien n'est posé");
        }
        [Test] public void La_legende_des_fleches_nomme_et_pese()
        {
            Preparer(); fleches = racine.GetComponent<FlechesDeCarte>(); Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(10, 1), new LieuTenu(10, 2)); const string HAUT = "grande-15";
            void Propre(string etape) { string t = fleches.TexteLegende; Assert.That(TexteDuMonde.Interdit(t, JOUEUR, B, C, HAUT) ?? TexteDuMonde.SansUnite(t), Is.Null, etape + " : " + t); Assert.That(Fleches(), Does.Contain("Flèche 10-1").And.Contain("Flèche 10-2"), etape); }
            Servir(_ => LectureLieu.De(Cellule(10, 4, new LieuPlace(0, new PointCarte(1, 2), JOUEUR, new FluxDeLieu(1234.4, 0, 0), nom: "Alba"), new LieuPlace(1, new PointCarte(30001, 2), JOUEUR, new FluxDeLieu(570982.18, 0, 0), nom: "Brivas"), new LieuPlace(2, new PointCarte(-29999, 2), JOUEUR, new FluxDeLieu(90000, 0, 0)))));
            Assert.That(fleches.TexteLegende, Does.Contain("\nSiège : 1,23 t prélevés sur place, sans flèche").And.Contain("\nAlba · Brivas → Siège : 571 t").And.Contain("\nAlba · lieu sans nom (nom non fourni) → Siège : 90,0 t")); Propre("lieux");
            MaisonLue M(string id, PointCarte p) => new MaisonLue(id, id, new SiegeDeMaison(30, 0, id == JOUEUR ? "Siège" : "Capitale", p), new LieuTenu[0], new Dictionary<string, string>());
            Lecture<ComptesDeMaison> Comptes(string id, PointCarte p, string suzerain) => Lecture<ComptesDeMaison>.De(new ComptesDeMaison(M(id, p), suzerain, 0.6, null, new FluxDeMaison(999999, 0, id == JOUEUR ? 76788.18 : 5, 0, 0, 0, 0, null)));
            Du(id => id == JOUEUR ? Comptes(JOUEUR, new PointCarte(1, 2), HAUT) : Comptes(HAUT, new PointCarte(60001, 50002), null)); Assert.That(fleches.TexteLegende, Does.Contain("\nSiège → Capitale : 76,8 t de dû")); Propre("dû");
            LogAssert.Expect(LogType.Log, ABSENT + "maison grande-15 : délai dépassé");
            Du(id => id == JOUEUR ? Comptes(JOUEUR, new PointCarte(1, 2), HAUT) : Lecture<ComptesDeMaison>.Absent("maison grande-15 : délai dépassé")); Assert.That(fleches.TexteLegende, Does.Contain("\nDû au suzerain : suzerain non lu : déclaré absent par le monde")); Propre("suzerain");
        }
        // Les pays se nomment sur la carte : leur mode n'a de légende que pour dire ce qui lui manque. Ce qu'il signale se lit au survol de son bouton, et aucun relevé ne s'écrit à l'écran.
        [Test] public void La_carte_politique_n_a_de_legende_que_sans_ses_pays()
        {
            Preparer(); var calques = racine.GetComponent<CalquesCarte>(); var guerre = racine.GetComponent<CarteDeLaGuerre>(); Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(10, 1), new LieuTenu(20, 0)); Servir(cell => Reponse(cell, 4, false)); Assert.That(lieux.Peint, Is.True); Peindre(calques);
            Assert.That(calques.Legende.Cadre.gameObject.activeSelf, Is.True, "les pays non lus ne se disent pas"); Assert.That(calques.Legende.Message.text, Is.EqualTo(CalquesCarte.PAYS_NON_LUS));
            Armees(guerre, calques); Peindre(calques); Assert.That(calques.Legende.Cadre.gameObject.activeSelf, Is.False, "les pays lus, la légende reste");
            string phrase = calques.Legende.BoutonDu(ModeDeCarte.Politique).Bulle.Phrase; Assert.That(phrase, Does.StartWith("Politique\n").And.Contain("Flèche : plus de départs que d'arrivées")); Assert.That(TexteDuMonde.Interdit(phrase, JOUEUR, B, C), Is.Null, phrase);
            Assert.That(DefautsDeLEcran.Textes(Toile), Is.Not.Empty); foreach (string entete in new[] { LieuxDeCarte.ENTETE, FlechesDeCarte.ENTETE }) Assert.That(DefautsDeLEcran.Textes(Toile).Where(t => t.text.Contains(entete)).Select(t => t.name), Is.Empty, "un relevé s'écrit à l'écran");
        }
        // Le survol d'un bouton de mode : son infobulle ne recouvre pas la légende, qu'elle masquerait sans la zone à éviter.
        [Test] public void L_infobulle_d_un_mode_ne_recouvre_pas_la_legende()
        {
            var legende = racine.GetComponent<CalquesCarte>().Legende; legende.Ecrire(ModeDeCarte.Relief, new EchelleDuMode(true, ReliefDesTerres.Paliers, "Bas", "Moyen", "Haut"), null); Canvas.ForceUpdateCanvases(); int jugees = 0;
            foreach (ModeDeCarte mode in Enum.GetValues(typeof(ModeDeCarte)))
            {
                var bouton = legende.BoutonDu(mode); Vector2 point = DefautsDeLEcran.Place(bouton.Cadre).center; Rect zone = DefautsDeLEcran.Place(legende.Cadre); Assert.That(bouton.Bulle.eviter, Is.SameAs(legende.Cadre), mode + " : la légende n'est pas la zone à éviter");
                Survoler(bouton.Clic, point); Rect avec = DefautsDeLEcran.Place(Feuillets().Single()); Assert.That(avec.Overlaps(zone), Is.False, mode + " : l'infobulle " + avec + " recouvre la légende " + zone); Quitter(bouton.Clic, point);
                bouton.Bulle.eviter = null; Survoler(bouton.Clic, point); Rect sans = DefautsDeLEcran.Place(Feuillets().Single()); Assert.That(sans.Overlaps(zone), Is.True, mode + " : contre-épreuve, sans zone l'infobulle " + sans + " ne recouvre pas la légende " + zone); Quitter(bouton.Clic, point); bouton.Bulle.eviter = legende.Cadre; jugees++;
            }
            Assert.That(jugees, Is.EqualTo(6), "boutons jugés");
        }
        [Test] public void Les_fleches_ne_se_montrent_qu_en_mode_Vivres()
        {
            Preparer(); fleches = racine.GetComponent<FlechesDeCarte>(); var calques = racine.GetComponent<CalquesCarte>(); Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(10, 1), new LieuTenu(20, 0)); const double a = 100000, b = 218086;
            fleches.Lecteur = _ => Lecture<ComptesDeMaison>.De(new ComptesDeMaison(new MaisonLue(JOUEUR, "Maison", new SiegeDeMaison(10, 0, "Siège", new PointCarte(1, 2)), new LieuTenu[0], new Dictionary<string, string>()), null, 0.6, null, new FluxDeMaison(0, 0, 0, 0, 0, 0, 0, null)));
            Servir(cell => LectureLieu.De(cell == 10 ? Cellule(10, 5, new LieuPlace(0, new PointCarte(1, 2), JOUEUR, new FluxDeLieu(1234.4, 0, 0), nom: NomDe(10, 0)), new LieuPlace(1, new PointCarte(30001, 2), JOUEUR, new FluxDeLieu(a, 0, 0), nom: NomDe(10, 1)), new LieuPlace(2, new PointCarte(-29999, 2), B, new FluxDeLieu(90000, 0, 0), nom: NomDe(10, 2)))
                : Cellule(20, 5, new LieuPlace(0, new PointCarte(1, 40002), JOUEUR, new FluxDeLieu(b, 0, 0), nom: NomDe(20, 0)))));
            var noms = new[] { "Flèche 10-1", "Flèche 20-0" }; var tige = racine.transform.Find(FlechesDeCarte.RACINE); Assert.That(Fleches(), Is.EquivalentTo(noms)); Assert.That(tige.gameObject.activeSelf, Is.False, "le cabinet s'ouvre sur la carte politique : flèches cachées");
            foreach (var (mode, visibles) in new[] { (ModeDeCarte.Vivres, true), (ModeDeCarte.Population, false), (ModeDeCarte.Relief, false), (ModeDeCarte.Commerce, false), (ModeDeCarte.Guerres, false), (ModeDeCarte.Politique, false), (ModeDeCarte.Vivres, true) }) { calques.Legende.BoutonDu(mode).Clic.onClick.Invoke(); fleches.Pas(horloge); Assert.That(tige.gameObject.activeSelf, Is.EqualTo(visibles), mode.ToString()); Assert.That(Fleches(), Is.EquivalentTo(noms), mode.ToString()); }
            // Leurs couleurs se disent au survol du mode, et seulement quand il se montre.
            string vivres = calques.Dire(ModeDeCarte.Vivres).EnTexte; Assert.That(vivres, Does.Contain("Flèche orange : prélevé pour votre siège").And.Contain("Flèche violette : dû à votre suzerain")); calques.Choisir(ModeDeCarte.Politique); Assert.That(calques.Dire(ModeDeCarte.Vivres).EnTexte, Does.Not.Contain("Flèche"));
        }
        void Du(Func<string, Lecture<ComptesDeMaison>> lire) { fleches.Lecteur = lire; fleches.Pas(horloge); var fin = DateTime.UtcNow.AddSeconds(5); while (fleches.LectureEnVol && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5); Assert.That(fleches.LectureEnVol, Is.False); fleches.Pas(horloge); horloge += FlechesDeCarte.PERIODE_S; }
        string[] Fleches() { var r = racine.transform.Find(FlechesDeCarte.RACINE); return r == null ? new string[0] : r.Cast<Transform>().Select(e => e.name).ToArray(); }
        void Fleche(string nom, PointCarte depart, double kg, PointCarte? arrivee = null)
        {
            var f = fleches.FlecheDe("Flèche " + nom); Assert.That(f != null && f.Montree, Is.True, nom + " n'est pas dessinée"); Vector3[] v = f.Maillage.vertices; Vector3 a = carte.PositionSurLaCarte(depart, FlechesDeCarte.HAUTEUR).Value, b = carte.PositionSurLaCarte(arrivee ?? new PointCarte(1, 2), FlechesDeCarte.HAUTEUR).Value;
            // Du lieu au siège, posée sur le sol, elle s'arrête au bord de leurs signes : un trait plus court que sa pointe n'est que sa pointe.
            Assert.That((f.Point(0f) - new Vector2(a.x, a.z)).magnitude + (f.Point(f.Longueur) - new Vector2(b.x, b.z)).magnitude, Is.LessThan(1e-2f), nom + " ne va pas du lieu au siège"); Assert.That(f.Objet.GetComponent<Collider>(), Is.Null);
            // De près puis de loin : l'épaisseur de ce qui est envoyé, en km, et jamais plus que sa part de la plus grosse flèche, en pixels.
            float epaisseur = FlechesDeCarte.Epaisseur(kg); var larges = new List<float>();
            foreach (float demi in new[] { 40f, 400f })
            {
                Voir(demi); fleches.SuivreLaVue(); v = f.Maillage.vertices; float km = FormesDeCarte.KmParPixel(carte.camera, a), retrait = FlechesDeCarte.RETRAIT_PX * km, dePres = FlechesDeCarte.EPAISSEUR_MAX_PX * epaisseur / FlechesDeCarte.EPAISSEUR_MAX_KM * km; larges.Add(f.Largeur);
                Assert.That(f.Largeur, Is.EqualTo(Mathf.Min(epaisseur, dePres)).Within(1e-2f), nom + " : la hampe n'a pas l'épaisseur de ce qui est envoyé"); Assert.That(f.Debut >= 0f && f.Fin > f.Debut && f.Fin <= f.Longueur, Is.True, nom + " de " + f.Debut + " à " + f.Fin + " sur " + f.Longueur);
                if (f.Longueur - 2f * retrait > RouteDeCarte.LONGUEUR_DE_POINTE * f.Largeur) Assert.That((Mathf.Abs(f.Debut - retrait) < 1e-2f, Mathf.Abs(f.Longueur - f.Fin - retrait) < 1e-2f), Is.EqualTo((true, true)), nom + " ne s'arrête pas au bord des deux signes");
                Assert.That(v, Is.Not.Empty); Assert.That(v.All(p => Mathf.Abs(p.y - carte.SurLeSol(p.x, p.z, FlechesDeCarte.HAUTEUR).y) < 1e-4f), Is.True, nom + " : un sommet de la flèche n'est pas posé sur le sol");
            }
            Assert.That((larges[0] < epaisseur, Mathf.Abs(larges[1] - epaisseur) < 1e-2f), Is.EqualTo((true, true)), "échantillon vide : les deux vues donnent la même épaisseur");
            Assert.That((Color32)f.Objet.GetComponent<MeshRenderer>().sharedMaterial.color, Is.EqualTo((Color32)(nom == "du dû" ? FlechesDeCarte.VIOLET : FlechesDeCarte.ORANGE)));
        }
        // L'alerte se lit sur les lieux servis : de près, de loin, sous une armée ou sous le nombre de ses hommes, c'est le même ensemble trié et la même version.
        [Test] public void L_alerte_ne_depend_ni_de_la_vue_ni_des_armees()
        {
            // Trois lieux du joueur en alerte, servis dans le désordre, un sans alerte ; un lieu d'un autre maître en alerte, qui ne compte pas.
            Preparer(); Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(20, 0)); var guerre = racine.GetComponent<CarteDeLaGuerre>(); var calques = racine.GetComponent<CalquesCarte>();
            Servir(cell => LectureLieu.De(cell == 10 ? Cellule(10, 3, Place(10, 2, 81000, 2000, JOUEUR, 7, 2), Place(10, 1, 41000, 2000, JOUEUR, 1, 2), Place(10, 0, 1000, 2000, JOUEUR, 9, 2)) : Cellule(20, 3, Place(20, 1, 61000, 2000, B, 9, 2), Place(20, 0, 21000, 2000, JOUEUR, 3, 1))));
            Assert.That(Alertes(), Is.EqualTo("10-0,10-2,20-0")); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(1));
            void Inchange(string vue) { Assert.That(Alertes(), Is.EqualTo("10-0,10-2,20-0"), vue); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(1), vue); Assert.That(Posees(), Is.Empty, vue); }
            foreach (float demi in new[] { 60f, 1000f, 2000f }) { Voir(demi); Inchange("demi " + demi + " km"); }
            // L'armée arrive sur un lieu : sa figurine et le nombre de ses hommes ne cachent aucune alerte.
            Armees(guerre, calques, new ArmeeLue(0, JOUEUR, 10, 0, 1200, 500, 10L, null, new long[0], new PointCarte(81000, 2000), new PointCarte[0])); Voir(1000); Assert.That(calques.PlacesDesNombres, Has.Count.EqualTo(1), "échantillon vide : le nombre de l'armée n'est pas montré"); Inchange("sous l'armée");
            // Une relecture identique garde la version ; un lieu de moins en alerte la change.
            Servir(cell => LectureLieu.De(cell == 10 ? Cellule(10, 4, Place(10, 2, 81000, 2000, JOUEUR, 7, 2), Place(10, 1, 41000, 2000, JOUEUR, 1, 2), Place(10, 0, 1000, 2000, JOUEUR, 9, 2)) : Cellule(20, 4, Place(20, 1, 61000, 2000, B, 9, 2), Place(20, 0, 21000, 2000, JOUEUR, 3, 1)))); Inchange("relecture identique");
            Servir(cell => LectureLieu.De(cell == 10 ? Cellule(10, 5, Place(10, 2, 81000, 2000, JOUEUR, 7, 2), Place(10, 1, 41000, 2000, JOUEUR, 1, 2), Place(10, 0, 1000, 2000, JOUEUR, 9, 2)) : Cellule(20, 5, Place(20, 1, 61000, 2000, B, 9, 2), Place(20, 0, 21000, 2000, JOUEUR, 1, 3))));
            Assert.That(Alertes(), Is.EqualTo("10-0,10-2")); Assert.That(lieux.VersionDesAlertes, Is.EqualTo(2));
        }
        // La caméra témoin regarde d'en haut le point (41000, 2000) : `demi` km de part et d'autre sur un écran de 900 pixels de haut, et les armées s'y règlent.
        const int ECRAN_PX = 900; RenderTexture ecran;
        void Voir(float demi)
        {
            if (ecran == null) { ecran = new RenderTexture(1600, ECRAN_PX, 16); camera.targetTexture = ecran; camera.orthographic = true; }
            camera.transform.SetPositionAndRotation(carte.PositionSurLaCarte(new PointCarte(41000, 2000), 0f).Value + Vector3.up * 100f, Quaternion.Euler(90, 0, 0)); camera.orthographicSize = demi;
            // Dans l'ordre d'une image : les armées et leurs nombres se règlent sur la vue, puis les étiquettes se posent.
            racine.GetComponent<CarteDeLaGuerre>().SuivreLaVue(); var calques = racine.GetComponent<CalquesCarte>(); Peindre(calques); Peindre(calques);
        }
        static void Peindre(CalquesCarte calques) => typeof(CalquesCarte).GetMethod("LateUpdate", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic).Invoke(calques, null);
        // Les armées que la carte de la guerre lit et pose, sur la terre 10 tenue par le joueur.
        void Armees(CarteDeLaGuerre guerre, CalquesCarte calques, params ArmeeLue[] armees)
        {
            guerre.LecteurTerres = () => Lecture<TerresDeLaCarte>.De(new TerresDeLaCarte(5, new DateDuMonde(1400, 6), new[] { new PaysDeLaCarte("a", "Avalon") }, new[] { new TerreLue(10, JOUEUR, "a") }));
            guerre.LecteurGuerres = () => Lecture<GuerresLues>.De(new GuerresLues(5, new DateDuMonde(1400, 6), new GuerreLue[0], armees, new PriseLue[0], 0));
            for (int passe = 0; passe < 4; passe++)
            {
                guerre.Pas(horlogeDeGuerre); var fin = DateTime.UtcNow.AddSeconds(10); while (guerre.LectureEnVol && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5);
                Assert.That(guerre.LectureEnVol, Is.False, "lecture de la guerre encore en vol"); guerre.Pas(horlogeDeGuerre); horlogeDeGuerre += CarteDeLaGuerre.PERIODE_S;
            }
            Assert.That(guerre.NombresDesArmees.Count(n => n != null), Is.EqualTo(armees.Length), "les armées témoins ne sont pas posées : " + guerre.AbsenceDesGuerres + " " + guerre.AbsenceDesTerres);
        }
        double horlogeDeGuerre;
        // La terre 10 est posée pour de bon ; l'origine et la vue sont ensuite celles que les lieux témoins attendent.
        void Preparer() { horloge = 0; lieux = racine.GetComponent<LieuxDeCarte>(); Dessiner(10); typeof(CarteDessinee).GetField("origine", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic).SetValue(carte, (PointCarte?)new PointCarte(3000000, 1500000)); Poser(carte, "Vue", new VueDeCarte(new Bounds(Vector3.zero, new Vector3(8000f, 1f, 6000f)), 1.6f)); camera = new GameObject("caméra témoin").AddComponent<Camera>(); camera.transform.SetParent(racine.transform, false); camera.transform.position = new Vector3(3, 4, 5); carte.camera = camera; Assert.That(carte.Vue != null && carte.PositionSurLaCarte(new PointCarte(1, 1), 0f) != null, Is.True); }
        void Publier(string id, params LieuTenu[] tenus) { if (partie == null) partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie; Poser(partie, "Monde", Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(1, new DateDuMonde(1400, 1), 0, new CelluleDuMonde[0]), id))); Poser(partie, "Maison", Lecture<MaisonLue>.De(new MaisonLue(id, "Maison", new SiegeDeMaison(tenus[0].CellId, tenus[0].Rang, "Siège", new PointCarte(1, 2)), tenus, new Dictionary<string, string>()))); }
        // Une lecture posée à la main compte comme un passage de plus : un écran ne se récrit que si son numéro change.
        static void Poser(object cible, string nom, object valeur) { cible.GetType().GetProperty(nom).GetSetMethod(true).Invoke(cible, new[] { valeur }); if (cible is LecturePartie lue) typeof(LecturePartie).GetProperty("Version").GetSetMethod(true).Invoke(lue, new object[] { lue.Version + 1 }); }
        void Servir(Func<long, LectureLieu> lire) { lieux.Lecteur = lire; lieux.Pas(horloge); var fin = DateTime.UtcNow.AddSeconds(5); while (lieux.LectureEnVol && DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5); Assert.That(lieux.LectureEnVol, Is.False, lieux.TexteLegende); lieux.Pas(horloge); horloge += LieuxDeCarte.PERIODE_S; }
        static (long, long, double, double, string)[] Attendu() => new[] { (10L, 0L, 1000d, 2000d, JOUEUR), (10L, 1L, 5000d, 2500d, B), (10L, 2L, 1500d, 7000d, C), (20L, 0L, 9000d, 1000d, B), (20L, 1L, 12000d, 4000d, JOUEUR) };
        static LectureLieu Reponse(long cell, long tick, bool inverse, long partis = 1) { var tous = Attendu().Where(p => p.Item1 == cell).Select(p => Place(cell, p.Item2, p.Item3, p.Item4, p.Item5, partis, 2)).ToArray(); if (inverse) Array.Reverse(tous); return LectureLieu.De(Cellule(cell, tick, tous)); }
        static LectureLieu Complet(long cell, long tick) => cell == 20 ? LectureLieu.De(Cellule(20, tick, Place(20, 0, 8000, 3000, JOUEUR, 2, 1))) : cell == 10 ? LectureLieu.De(Cellule(10, tick, Place(10, 0, 1000, 2000, JOUEUR, 2, 1), Place(10, 1, 4000, 2000, B, 1, 1))) : LectureLieu.Absent("cellule extérieure " + cell);
        static Lieu Cellule(long cell, long tick, params LieuPlace[] places) => new Lieu(cell, tick, 1400, (int)tick + 1, 1, new Dictionary<string, double>(), 0, 0, lieux: places); // le service sert le jour tick + 1
        static LieuPlace Place(long cell, long rang, double x, double y, string maitre, long partis, long arrives) => new LieuPlace(rang, new PointCarte(x, y), maitre, new FluxDeLieu(0, partis, arrives), nom: NomDe(cell, rang));
        static string NomDe(long cell, long rang) => (cell, rang) switch { (10, 0) => "Alba", (10, 1) => "Brivas", (10, 2) => "Cerda", (20, 0) => "Dara", (20, 1) => "Elne", _ => throw new ArgumentOutOfRangeException(nameof(rang), "aucun nom pour " + cell + "-" + rang) };
        // Les lieux en alerte, « cellule-rang » séparés par des virgules ; et ce que la lecture des lieux aurait posé sur la carte (rien).
        string Alertes() => string.Join(",", lieux.EnAlerte.Select(a => a.cell + "-" + a.rang));
        string[] Posees() => racine.GetComponentsInChildren<Transform>(true).Select(t => t.name).Where(n => n == "Lieux de la carte" || n.StartsWith("Lieu ", StringComparison.Ordinal)).ToArray();
        // Un clic gauche court garde la terre, un glisser ne choisit rien, Échap ferme le dossier avant d'ouvrir le menu.
        static readonly Vector2 O = new Vector2(400, 300);
        static CelluleDeCarte Terre(long id, string ville) => new CelluleDeCarte(id, new PolygoneDeCarte[0], new IdentiteDeCarte(1, "Puissance test"), null, new[] { new VilleDeCarte(ville, 12, new PointCarte(0, 0)) });
        // Une carte témoin posée pour de bon, sans service : une terre carrée de 10 km par numéro, d'ouest en est.
        void Dessiner(params long[] ids)
        {
            carte = racine.GetComponent<CarteDessinee>(); var lue = new CarteLue(ids.Length, ids.Select((id, rang) => Carre(id, rang * 10000d)).ToArray()); carte.Montrer(lue, new FormesLues(null, lue.Cellules.Select(c => new FormeDeCellule(c.CellId, c.Contour, new[] { new FormeDeLieu(0, c.Contour) }))));
            Assert.That(carte.CellulesPosees, Is.EqualTo(ids.Length), "la carte témoin n'est pas posée");
        }
        static CelluleDeCarte Carre(long id, double x)
        {
            var anneau = new[] { new PointCarte(x, 0), new PointCarte(x + 10000, 0), new PointCarte(x + 10000, 10000), new PointCarte(x, 10000), new PointCarte(x, 0) };
            return new CelluleDeCarte(id, new[] { new PolygoneDeCarte(anneau, new IEnumerable<PointCarte>[0]) }, null, null, new VilleDeCarte[0]);
        }
        bool Geste(CelluleDeCarte sous, params Vector2[] chemin) { bool garde = cabinet.Noter(chemin[0], true, false, false, sous); for (int i = 1; i < chemin.Length; i++) garde |= cabinet.Noter(chemin[i], false, i == chemin.Length - 1, false, sous); return garde; }
        [Test] public void UnClicSansMouvementGardeLaTerre()
        {
            Dessiner(7, 8); Jouer(); var sept = Terre(7, "Ville test"); Color teinte = carte.TeinteDe(7).Value; Assert.That(carte.Marquee, Is.Null);
            Assert.That(Geste(sept, O, O), Is.True); Assert.That(cabinet.Retenue, Is.SameAs(sept)); cabinet.Afficher();
            Assert.That(cabinet.Volet.Montree, Is.SameAs(cabinet.Province.Page), "la province de la terre gardée ne s'ouvre pas"); Assert.That(DefautsDeLEcran.Textes(cabinet.Volet.Cadre), Is.Not.Empty);
            Assert.That(carte.Marquee, Is.EqualTo(7), "la terre gardée n'est pas marquée");
            cabinet.Relacher(); Assert.That(carte.Marquee, Is.Null, "la terre relâchée reste marquée"); Assert.That(cabinet.Volet.Montree, Is.Null, "la province reste ouverte sans sa terre"); Assert.That(cabinet.Noter(O, true, true, false, sept) && cabinet.Retenue == sept, Is.True, "appui et relâché dans la même image");
            cabinet.Relacher(); Assert.That(Geste(sept, O, O + new Vector2(6, 0)) && cabinet.Retenue == sept, Is.True, "relâché à 6 px");
            Assert.That(carte.Marquee, Is.EqualTo(7)); Assert.That(carte.TeinteDe(7), Is.EqualTo(teinte), "la marque couvre la teinte de la terre, elle ne la change pas");
            // Une terre que la carte ne dessine pas se garde sans marque, et la marque d'avant tombe.
            var absente = Terre(9, "Ville neuve"); Assert.That(Geste(absente, O, O) && cabinet.Retenue == absente, Is.True); Assert.That(carte.Marquee, Is.Null);
        }
        [Test] public void UnGlisserNeChangePasLaTerreGardee()
        {
            Dessiner(7); Jouer(); var sept = Terre(7, "Ville test"); var neuf = Terre(9, "Ville neuve"); Assert.That(Geste(sept, O, O), Is.True);
            foreach (var chemin in new[] { new[] { O, O + new Vector2(40, 0), O + new Vector2(40, 0) }, new[] { O, O + new Vector2(100, 0), O }, new[] { O, O + new Vector2(7, 0) } })
                Assert.That(!Geste(neuf, chemin) && cabinet.Retenue == sept, Is.True, "glisser par " + string.Join(" → ", chemin.Select(p => p.ToString())));
        }
        [Test] public void UnClicSurUnPanneauNeTraversePas()
        {
            var sept = Terre(7, "Ville test");
            Assert.That(cabinet.Noter(O, true, false, true, sept) | cabinet.Noter(O, false, true, false, sept), Is.False, "appui sur un panneau");
            Assert.That(cabinet.Noter(O, true, false, false, sept) | cabinet.Noter(O, false, true, true, sept), Is.False, "relâché sur un panneau");
            Assert.That(cabinet.Noter(O, false, true, false, sept), Is.False, "relâché sans appui");
            Assert.That(cabinet.Retenue, Is.Null); Assert.That(cabinet.HorsCarte(O), Is.True, "sans caméra, tout est hors de la carte");
        }
        // Le clic droit fait viser l'armée tenue ; sans armée, il ne fait rien.
        [Test] public void Le_clic_droit_vise_pour_l_armee_tenue()
        {
            Dessiner(7); JouerLaSavoie(); var sept = Terre(7, "Ville test"); cabinet.Diriger(sept); Assert.That(cabinet.Armee.Visee, Is.Null); Assert.That(cabinet.Retenue, Is.Null, "un clic droit choisit une terre");
            cabinet.Armee.Choisir(9); cabinet.Diriger(null); Assert.That(cabinet.Armee.Visee, Is.Null); cabinet.Diriger(sept); Assert.That(cabinet.Armee.Visee, Is.EqualTo(7)); Assert.That(cabinet.Retenue, Is.Null);
            Assert.That(carte.EclatDe(7), Is.Null); cabinet.Afficher(); Assert.That(carte.EclatDe(7), Is.Not.Null, "la terre visée ne s'éclaire pas"); cabinet.Armee.Renoncer(); cabinet.Afficher(); Assert.That(carte.EclatDe(7), Is.Null, "elle reste éclairée une fois la marche renoncée");
        }
        // Échap ferme une chose à la fois, celle qui est devant ; quand il ne reste rien, il ouvre le menu.
        [Test] public void Echap_ferme_ce_qui_est_devant_une_chose_a_la_fois()
        {
            Dessiner(7); JouerLaSavoie(); var ecran = cabinet.Ecran; cabinet.Garder(Terre(7, "Ville test")); cabinet.Armee.Choisir(9); cabinet.Armee.Viser(10322); cabinet.Bourg.Ouvrir(PartieFigee.CHAMBERY); ecran.Menu.Ouvrir(); ecran.Fenetre.Demander(new Demande("essai", "Essai", "AlertesEtOrdres/defi", null, new Geste("Confirmer", "AlertesEtOrdres/coche", () => { }, "Essai.").Avec("Confirmer")));
            string[] Ouverts() => new[] { (ecran.Fenetre.Ouverte, "fenêtre"), (ecran.Menu.Ouvert, "menu"), (cabinet.Bourg.Ouvert, "plan"), (cabinet.Armee.Visee != null, "marche"), (cabinet.Armee.Choisie != null, "armée"), (cabinet.Volet.Montree != null, "volet") }.Where(x => x.Item1).Select(x => x.Item2).ToArray();
            string[] tout = { "fenêtre", "menu", "plan", "marche", "armée", "volet" }; Assert.That(Ouverts(), Is.EqualTo(tout), "échantillon vide : tout n'est pas ouvert"); Assert.That(carte.Marquee, Is.EqualTo(7));
            for (int i = 1; i <= tout.Length; i++) { cabinet.Reculer(); cabinet.Afficher(); Assert.That(Ouverts(), Is.EqualTo(tout.Skip(i)), "le " + i + "e Échap"); }
            Assert.That(cabinet.Retenue, Is.Null, "le volet fermé garde la terre"); Assert.That(carte.Marquee, Is.Null); cabinet.Reculer(); Assert.That(ecran.Menu.Ouvert, Is.True, "Échap n'ouvre pas le menu"); cabinet.Reculer(); Assert.That(ecran.Menu.Ouvert, Is.False);
        }
        // Un clic compte au même écart pour choisir une terre et pour le double-clic du survol.
        [Test] public void Un_clic_et_le_double_clic_ont_le_meme_ecart()
        {
            var survol = AppDomain.CurrentDomain.GetAssemblies().Select(a => a.GetType("ForgeLocal3D.SurvolDeCarte")).First(t => t != null); Assert.That(CabinetDeCarte.SEUIL_CLIC_PX, Is.EqualTo((float)survol.GetField("SEUIL_CLIC_PX").GetValue(null)));
        }
        // Le bandeau nomme le pays comme le monde le nomme, et chaque cellule porte une valeur servie ; ce qui n'est pas servi s'écrit « — ».
        [Test] public void Le_bandeau_dit_le_pays_et_ce_qu_il_possede()
        {
            JouerLaSavoie(); var bandeau = cabinet.Ecran.Bandeau; var etat = cabinet.Ecran.Etat; Assert.That(etat.Nom, Is.Not.Null.And.Not.Empty); Assert.That(bandeau.NomEcrit, Is.EqualTo(etat.Nom)); Assert.That(BandeauDuMonde.CELLULES.Count(), Is.EqualTo(10)); Ramasser(() => bandeau.Valeur("Trésor") != MotsDuPays.ABSENTE);
            foreach (string cellule in BandeauDuMonde.CELLULES) Assert.That(bandeau.Valeur(cellule), Is.Not.EqualTo(MotsDuPays.ABSENTE).And.Not.Empty, cellule + " sans valeur"); Assert.That(bandeau.Valeur("Habitants"), Is.EqualTo(TexteDuMonde.Nombre(etat.Terres.Habitants)));
            Jouer(); foreach (string cellule in BandeauDuMonde.CELLULES) Assert.That(bandeau.Valeur(cellule), Is.EqualTo(MotsDuPays.ABSENTE), cellule + " garde la valeur d'un autre pays");
        }
        // Une fiche servie par `/jouables`, de pays « Despotat témoin » ; sa ville est bâtie ou non.
        static FicheJouable Jouable(string id, long cell, bool batie = false) => new FicheJouable(id, "Maison témoin", "seigneurie", 3, new IdentiteDePays(id, "Despotat témoin"),
            new[] { new IdentiteDePays(id, "Despotat témoin") }, new SiegeJouable("Mistra", "Mistra", cell), null,
            batie ? new VilleJouable(true, "3d/unity/Assets/Ville témoin.unity", null) : new VilleJouable(false, null, "la ville de Mistra n'est pas encore bâtie en 3D ; seule Biskra l'est"));
        static Lecture<JouablesLus> JouablesDe(params FicheJouable[] fiches) => Lecture<JouablesLus>.De(new JouablesLus(1, new DateDuMonde(1400, 1), fiches));
        static Lecture<MondeAvecMaisonLu> MondeDe(string maison) => Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(1, new DateDuMonde(1400, 1), 0, new CelluleDuMonde[0]), maison));
        // L'accueil ouvert sur un départ conseillé, puis ce départ pris dans la liste.
        void Proposer()
        {
            partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie; Poser(partie, "Monde", MondeDe(null));
            Poser(partie, "Jouables", JouablesDe(Jouable("seigneurie-42", 10340)));
            cabinet.Afficher(); racine.GetComponentsInChildren<Button>(true).Single(b => b.name == "Despotat témoin").onClick.Invoke(); cabinet.Afficher();
        }
        static HorlogeLue Horloge(double joursParSeconde) => new HorlogeLue(7, new DateDuMonde(1400, 8), joursParSeconde);
        // Le choix accepté ne lance pas le temps : l'horloge reste en pause, rien ne lui est demandé, et le bouton du temps porte la matière d'engagement tant que le
        // monde attend. Le bandeau nomme le pays pris avant même que le monde n'ait servi sa maison.
        [Test] public async System.Threading.Tasks.Task Apres_le_choix_le_temps_reste_en_pause_et_sa_commande_est_mise_en_avant()
        {
            partie = new LecturePartie(() => null, _ => null, () => null, _ => RecuIntention.AccepteeAu(7)); cabinet.Partie = partie; Poser(partie, "Monde", MondeDe(null)); Poser(partie, "Jouables", JouablesDe(Jouable("seigneurie-42", 10340)));
            var horloge = racine.GetComponent<HorlogeDeCarte>(); Poser(horloge, "Lue", Horloge(0)); var pause = cabinet.Ecran.Temps.Pause;
            cabinet.Afficher(); JugesDeLEcran.Commande(Toile, "Despotat témoin").onClick.Invoke(); cabinet.Afficher(); Assert.That(pause.Geste.Refus, Is.EqualTo(AccueilDuPays.SANS_PAYS), "le temps se règle avant le choix");
            await cabinet.Accueil.Lancer(); cabinet.Afficher(); Assert.That(partie.Recu?.Acceptee, Is.True, "le choix n'est pas reçu : échantillon vide");
            Assert.That(cabinet.Accueil.Ouvert, Is.False, "l'accueil reste ouvert après le reçu"); Assert.That(cabinet.Accueil.Panneau.gameObject.activeSelf, Is.False); Assert.That(cabinet.Ecran.Bandeau.NomEcrit, Is.EqualTo("Despotat témoin"));
            Assert.That(VitesseDemandee(horloge), Is.Null, "le choix a demandé une vitesse à l'horloge"); Assert.That(horloge.EnPause, Is.True); Assert.That(pause.Geste.Refus, Is.Null); Assert.That(pause.Geste.Engage, Is.True, "le bouton du temps n'est pas mis en avant après le choix");
            Poser(horloge, "Lue", Horloge(6)); cabinet.Afficher(); Assert.That(pause.Geste.Engage, Is.False, "le bouton reste mis en avant quand le temps file"); Poser(horloge, "Lue", Horloge(0)); cabinet.Afficher(); Assert.That(pause.Geste.Engage, Is.True);
            pause.Clic.onClick.Invoke(); Assert.That(VitesseDemandee(horloge), Is.Not.Null, "contre-épreuve : le bouton lance le temps");
        }
        // À l'accueil, un clic sur une terre montre son pays, que la carte désigne tout entier : la terre elle-même ne se marque ni ne se garde. Les sièges des départs conseillés s'éclairent, sauf
        // celui du pays montré, déjà cerné.
        [Test] public void Les_terres_conseillees_s_eclairent_et_un_clic_montre_leur_pays()
        {
            // La carte dessine les terres 10340, 20 et 77 ; la fiche 43 conseille une terre (9999) qu'elle ne dessine pas.
            Dessiner(10340, 20, 77); Color teinte = carte.TeinteDe(10340).Value; Material terrain = racine.transform.Find(CarteDessinee.TERRAIN).GetComponent<MeshRenderer>().sharedMaterial;
            partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie; Poser(partie, "Monde", MondeDe(null)); Poser(partie, "Jouables", JouablesDe(Jouable("seigneurie-42", 10340), Jouable("seigneurie-43", 9999), Jouable("seigneurie-44", 20)));
            cabinet.Afficher();
            // La surbrillance n'est pas un maillage plat posé au-dessus du terrain, qui cacherait le relief et que les montagnes
            // traverseraient : c'est le terrain lui-même qui s'éclaire, à l'or du socle.
            long[] Eclairees() => new long[] { 10340, 20, 77, 9999 }.Where(c => carte.EclatDe(c).HasValue).ToArray();
            Assert.That(Eclairees(), Is.EqualTo(new[] { 10340L, 20L }), "une surbrillance par départ conseillé dont la carte dessine le siège");
            Color or = SocleInterface.Couleur("or"); or.a = 1f; Assert.That((Color32)carte.EclatDe(10340).Value, Is.EqualTo((Color32)or));
            Assert.That(racine.GetComponentsInChildren<MeshFilter>(true).Count(f => f.name != CarteDessinee.TERRAIN), Is.Zero, "la surbrillance pose un maillage au-dessus du terrain");
            Assert.That(racine.transform.Find(CarteDessinee.TERRAIN).GetComponent<MeshRenderer>().sharedMaterial, Is.SameAs(terrain));
            Assert.That(carte.TeinteDe(10340), Is.EqualTo(teinte), "la surbrillance couvre la teinte de la terre, elle ne la change pas"); Assert.That(carte.Marquee, Is.Null);
            cabinet.Afficher(); Assert.That(Eclairees(), Is.EqualTo(new[] { 10340L, 20L }), "un second Afficher éteint ou déplace la surbrillance");

            var commencer = cabinet.Accueil.Commencer; Assert.That(commencer.interactable, Is.False, "sans pays choisi, « Commencer » est inactif");
            Assert.That(Geste(Terre(10340, "Ville test"), O, O), Is.True); cabinet.Afficher(); Assert.That(cabinet.Retenue, Is.Null, "l'accueil garde une terre"); Assert.That(cabinet.Volet.Montree, Is.Null, "l'accueil ouvre une province");
            Assert.That(carte.Marquee, Is.Null, "l'accueil marque une terre au lieu d'un pays"); Assert.That(carte.PaysDesigne, Is.Null, "un pays désigné avant que les terres soient lues");
            var terres = new TerresDeLaCarte(1, new DateDuMonde(1400, 1), new[] { new PaysDeLaCarte("seigneurie-42", "Despotat témoin") }, new[] { new TerreLue(10340, "seigneurie-42", "seigneurie-42"), new TerreLue(77, "m77", null) }); Poser(racine.GetComponent<CarteDeLaGuerre>(), "Terres", terres); Assert.That(carte.Rattacher(10340, "seigneurie-42", Color.gray), Is.True);
            cabinet.Afficher(); Assert.That(carte.PaysDesigne, Is.EqualTo("seigneurie-42"), "la carte ne désigne pas le pays montré"); Assert.That(Eclairees(), Is.EqualTo(new[] { 20L }), "le pays montré, déjà cerné, s'éclaire encore");
            Assert.That(cabinet.Accueil.Montree.Id, Is.EqualTo("seigneurie-42"), "le siège cliqué montre son pays"); Assert.That(cabinet.Accueil.TexteDuNom, Is.EqualTo("Despotat témoin"));
            Assert.That(commencer.interactable, Is.True); Assert.That(cabinet.Relacher(), Is.False);
            Assert.That(Geste(Terre(77, "Ville sans fiche"), O, O), Is.True); cabinet.Afficher(); Assert.That(cabinet.Accueil.Montree.Id, Is.EqualTo("seigneurie-42"), "une terre sans pays ne change pas le pays montré"); Assert.That(Eclairees(), Is.EqualTo(new[] { 20L }));
            Jouer(); Assert.That(Eclairees(), Is.Empty, "une maison choisie : plus de terre éclairée"); Assert.That((carte.Marquee, carte.PaysDesigne), Is.EqualTo(((long?)null, (string)null)), "le pays reste désigné une fois pris");
            Assert.That(cabinet.Accueil.Panneau.gameObject.activeSelf, Is.False, "l'accueil se ferme quand la maison est servie");
            Poser(partie, "Monde", MondeDe(null)); cabinet.Afficher(); Assert.That(cabinet.Accueil.Ouvert, Is.False, "l'accueil ne revient pas"); Assert.That(Eclairees(), Is.Empty);
        }

        // Quand la maison du joueur est servie, la vue se pose une fois sur son siège, au milieu de ce que l'interface laisse ; le joueur la mène ensuite.
        [Test] public void La_carte_se_centre_une_fois_sur_le_siege_de_la_maison_servie()
        {
            Preparer(); partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie;
            void Servir(string id, PointCarte siege)
            {
                Poser(partie, "Monde", MondeDe(id));
                Poser(partie, "Maison", Lecture<MaisonLue>.De(new MaisonLue(id, "Maison", new SiegeDeMaison(10, 0, "Siège", siege), new[] { new LieuTenu(10, 0) }, new Dictionary<string, string>())));
                cabinet.Afficher();
            }
            Vector2 Attendu(PointCarte p) { Vector3 ici = carte.PositionSurLaCarte(p, 0f).Value; return new Vector2(ici.x, ici.z); }
            Poser(partie, "Monde", MondeDe(null)); cabinet.Afficher(); var avant = carte.Vue.Centre; cabinet.Afficher(); Assert.That(carte.Vue.Centre, Is.EqualTo(avant), "la vue bouge sans maison");
            var siege = new PointCarte(3001000, 1502000); Servir(JOUEUR, siege);
            Assert.That(Vector2.Distance(carte.Vue.Vise, Attendu(siege)), Is.LessThan(.05f), "la vue ne vise pas le siège : " + carte.Vue.Vise);
            Assert.That(carte.Vue.Demi, Is.EqualTo(CabinetDeCarte.DEMI_SUR_LE_SIEGE_KM).Within(1e-3f));
            Assert.That(camera.transform.position, Is.EqualTo(carte.Vue.Position), "la caméra n'est pas posée sur la vue");
            carte.Vue.Centrer(new Vector2(-500, 300), 900); cabinet.Afficher(); Assert.That(carte.Vue.Centre, Is.EqualTo(new Vector2(-500, 300)), "la vue est reprise au joueur à chaque image");
            var autre = new PointCarte(2999000, 1499000); Servir(B, autre); Assert.That(Vector2.Distance(carte.Vue.Vise, Attendu(autre)), Is.LessThan(.05f), "une autre maison ne recentre pas");
        }

        // Revenu de sa ville, le joueur retrouve la carte où il l'avait laissée ; une fois, et pour sa maison seule. Sans descente, elle s'ouvre sur le siège.
        [Test] public void Au_retour_de_la_ville_la_carte_se_rouvre_ou_le_joueur_l_avait_laissee()
        {
            var laissee = new Vector2(-500, 300); var siege = new PointCarte(3001000, 1502000);
            void Rouvrir(string id)
            {
                Fermer(); Ouvrir(); Preparer(); partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie; Poser(partie, "Monde", MondeDe(id));
                Poser(partie, "Maison", Lecture<MaisonLue>.De(new MaisonLue(id, "Maison", new SiegeDeMaison(10, 0, "Siège", siege), new[] { new LieuTenu(10, 0) }, new Dictionary<string, string>()))); cabinet.Afficher();
            }
            bool SurLeSiege() { Vector3 ici = carte.PositionSurLaCarte(siege, 0f).Value; return Vector2.Distance(carte.Vue.Vise, new Vector2(ici.x, ici.z)) < .05f && Mathf.Abs(carte.Vue.Demi - CabinetDeCarte.DEMI_SUR_LE_SIEGE_KM) < 1e-2f; }
            void Descendre() { var passage = racine.GetComponent<PassageALaCapitale>(); if (passage == null) passage = racine.AddComponent<PassageALaCapitale>(); passage.ChargerScene = _ => { }; Assert.That(passage.Entrer("Ville témoin", 10), Is.True); cabinet.Afficher(); }
            Rouvrir(JOUEUR); Assert.That(SurLeSiege(), Is.True, "à la première ouverture, la vue n'est pas sur le siège"); carte.Vue.Centrer(laissee, 60);
            Rouvrir(JOUEUR); Assert.That(SurLeSiege(), Is.True, "sans être descendue dans la ville, la vue se rouvre ailleurs que sur le siège");
            carte.Vue.Centrer(laissee, 60); Descendre(); Rouvrir(JOUEUR); Assert.That(Vector2.Distance(carte.Vue.Centre, laissee), Is.LessThan(.05f), "la carte ne se rouvre pas où le joueur l'avait laissée : " + carte.Vue.Centre); Assert.That(carte.Vue.Demi, Is.EqualTo(60).Within(1e-2f)); Assert.That(camera.transform.position, Is.EqualTo(carte.Vue.Position), "la caméra n'est pas posée sur la vue");
            cabinet.Ecran.Vue.Clic.onClick.Invoke(); Assert.That(SurLeSiege(), Is.True, "« Ma capitale » ne ramène plus au siège"); Rouvrir(JOUEUR); Assert.That(SurLeSiege(), Is.True, "la même descente sert deux fois");
            carte.Vue.Centrer(laissee, 60); Descendre(); Rouvrir(B); Assert.That(SurLeSiege(), Is.True, "une autre maison s'ouvre sur la vue de la première");
        }

        // Le bandeau tient le haut de l'écran, l'accueil ou le volet sa gauche : la vue de la carte ne compte que le reste, en parts de la fenêtre.
        [Test] public void La_vue_de_la_carte_connait_la_partie_que_l_interface_lui_laisse()
        {
            void Egal(Rect attendu, Rect lu, string quand) => Assert.That(Mathf.Abs(lu.xMin - attendu.xMin) + Mathf.Abs(lu.yMin - attendu.yMin) + Mathf.Abs(lu.xMax - attendu.xMax) + Mathf.Abs(lu.yMax - attendu.yMax), Is.LessThan(1e-4f), quand + " : " + lu + " au lieu de " + attendu);
            Egal(Rect.MinMaxRect(.25f, 0, 1, .9f), CabinetDeCarte.PartieLibre(new Vector2(1600, 1000), 400, 100), "un volet et un bandeau"); Egal(Rect.MinMaxRect(0, 0, 1, .9f), CabinetDeCarte.PartieLibre(new Vector2(1600, 1000), 0, 100), "le bandeau seul");
            Egal(Rect.MinMaxRect(.9f, 0, 1, .2f), CabinetDeCarte.PartieLibre(new Vector2(100, 100), 400, 400), "un écran trop petit garde un coin de carte");
            Preparer(); var texture = new RenderTexture(1920, 1080, 16); camera.targetTexture = texture; Vector2 points = cabinet.Ecran.EnPoints(new Vector2(1920, 1080)); Rect Attendue(float gauche) => Rect.MinMaxRect(gauche / points.x, 0, 1, 1 - BandeauDuMonde.HAUTEUR / points.y);
            try
            {
                Proposer(); Assert.That(cabinet.Accueil.Ouvert, Is.True, "échantillon vide : l'accueil n'est pas ouvert"); Egal(Attendue(AccueilDuPays.X + AccueilDuPays.LARGEUR), carte.Vue.Libre, "l'accueil ouvert");
                Jouer(); Egal(Attendue(0), carte.Vue.Libre, "l'accueil fermé, la vue ne reprend pas la largeur");
                cabinet.Garder(Terre(7, "Ville test")); cabinet.Afficher(); Egal(Attendue(Volet.X + Volet.LARGEUR), carte.Vue.Libre, "la province ouverte, la vue compte la carte qu'elle cache");
                cabinet.Relacher(); cabinet.Afficher(); Egal(Attendue(0), carte.Vue.Libre, "le volet refermé, la vue ne reprend pas la largeur"); Assert.That(camera.transform.position, Is.EqualTo(carte.Vue.Position), "la caméra n'est pas posée sur la vue");
            }
            finally { camera.targetTexture = null; Object.DestroyImmediate(texture); }
        }

        // L'accueil tient seul la gauche de l'écran : ni rail, ni volet, ni rien d'un pays qu'on n'a pas encore.
        [Test] public void L_accueil_tient_seul_la_gauche_de_l_ecran()
        {
            Proposer(); var accueil = cabinet.Accueil.Panneau; Assert.That(accueil.gameObject.activeSelf, Is.True); Assert.That(accueil.parent, Is.SameAs(Toile)); var duPays = new[] { cabinet.Volet.Rail, cabinet.Volet.Cadre, cabinet.Affaires.Cadre, cabinet.Armee.Cadre, cabinet.Bourg.Cadre, (RectTransform)cabinet.Ville.Bouton.transform, cabinet.Ecran.Vue.Cadre };
            Assert.That(duPays.Where(p => p.gameObject.activeSelf).Select(p => p.name), Is.Empty, "un panneau du pays se montre à l'accueil"); Jouer(); Assert.That(accueil.gameObject.activeSelf, Is.False); Assert.That(cabinet.Volet.Rail.gameObject.activeSelf, Is.True, "le rail ne paraît pas avec le pays");
            Assert.That(System.IO.File.ReadAllText("Assets/Interface/CabinetDeCarte.cs"), Does.Not.Contain("PassageALaCapitale").And.Not.Contain("SiegeLu"));
        }

        // Chaque commande de l'écran a son icône et dit ce qu'elle fait, celles qui sont cachées comprises ; aucun texte ne sort de sa boîte.
        [TestCase(false)] [TestCase(true)] public void Chaque_commande_a_son_icone_et_son_infobulle(bool enPartie)
        {
            if (enPartie) JouerLaSavoie(); else Proposer(); Canvas.ForceUpdateCanvases(); cabinet.Afficher(); JugesDeLEcran.Juger(Toile, PartieFigee.SAVOIE, "puissance-20", "10433", "10340", "seigneurie-42"); if (enPartie) foreach (var p in new PagesDuPays(cabinet.Ecran.Etat, cabinet.Ecran.Main).Pages) foreach (var o in p.Onglets) { cabinet.Volet.Ouvrir(p.Nom, o.Nom); cabinet.Afficher(); JugesDeLEcran.Juger(Toile, PartieFigee.SAVOIE, "puissance-20", "10433"); }
            var muette = SocleInterface.Cadre(Toile, "Témoin muet", 0, 0, 40, 40).gameObject.AddComponent<Button>(); Assert.That(EcranDuPays.CommandesMuettes(Toile), Is.EqualTo(new[] { "Témoin muet" }), "contre-épreuve : une commande nue passe"); Object.DestroyImmediate(muette.gameObject);
            var vide = new GameObject("Toile vide"); try { Assert.Throws<ArgumentException>(() => EcranDuPays.CommandesMuettes(vide.transform)); } finally { Object.DestroyImmediate(vide); }
        }
        // Survolée, chaque commande montre une seule infobulle, entière dans l'écran, qui part avec la souris et ne vole pas le survol.
        [TestCase(false)] [TestCase(true)] public void Chaque_commande_survolee_montre_son_infobulle_entiere(bool enPartie)
        {
            if (enPartie) { JouerLaSavoie(); cabinet.Volet.Ouvrir(PagesDuPays.PAYS); } else Proposer(); Canvas.ForceUpdateCanvases(); cabinet.Afficher(); Canvas.ForceUpdateCanvases(); Rect ecran = cabinet.Ecran.Toile.pixelRect;
            Button[] actifs = Toile.GetComponentsInChildren<Button>().Where(b => b.TryGetComponent<Infobulle>(out var i) && i.Contenu != null).ToArray(); Assert.That(actifs.Length, Is.GreaterThan(enPartie ? 30 : 5), "échantillon vide");
            foreach (var bouton in actifs)
            {
                Vector2 point = DefautsDeLEcran.Place((RectTransform)bouton.transform).center; Survoler(bouton, point); var feuillets = Feuillets(); Assert.That(feuillets.Length, Is.EqualTo(1), bouton.name + " ne montre pas un seul feuillet"); Assert.That(DefautsDeLEcran.Textes(feuillets[0]), Is.Not.Empty, bouton.name + " montre un feuillet vide");
                Rect r = DefautsDeLEcran.Place(feuillets[0]); Assert.That(r.xMin >= ecran.xMin - .5f && r.xMax <= ecran.xMax + .5f && r.yMin >= ecran.yMin - .5f && r.yMax <= ecran.yMax + .5f, Is.True, bouton.name + " : l'infobulle " + r + " sort de " + ecran); Assert.That(DefautsDeLEcran.Debordent(feuillets[0]), Is.Empty);
                Assert.That(feuillets[0].GetComponentsInChildren<Graphic>(true).Where(g => g.raycastTarget).Select(g => g.name), Is.Empty, "l'infobulle vole le survol"); Quitter(bouton, point); Assert.That(Feuillets(), Is.Empty, bouton.name + " : le feuillet reste après la sortie");
            }
            Assert.That(racine.GetComponentsInChildren<Canvas>(true).Length, Is.EqualTo(1));
        }
        // L'infobulle d'un lieu dit d'abord son pays, puis le lieu et ce qu'on en sait, et n'efface pas celle d'un bouton.
        static DocumentDuMonde DocTerre(long cell, string nom, int tick = 8, int jour = 9) => new DocumentDuMonde("{\"tick\":" + tick + ",\"cell_id\":" + cell + ",\"date\":{\"annee\":1400,\"jour_de_l_annee\":" + jour + "},\"population\":12345,\"noms\":{\"maisons\":{\"grande-60\":{\"nom\":\"Wittelsbach-Straubing\",\"prenom_chef\":null,\"sorte\":\"grande maison\"}}},\"lieux\":[{\"rang\":0,\"nom\":\"" + nom + "\",\"population\":12000,\"surface_km2\":12,\"maitre\":\"grande-60\",\"stocks\":{\"nourriture\":1234.5},\"flux_30j\":null}]}");
        static async System.Threading.Tasks.Task Fin(LectureDossier lecture) { for (int i = 0; i < 40 && lecture.EnCours; i++) await System.Threading.Tasks.Task.Yield(); Assert.That(lecture.EnCours, Is.False, lecture.Cle); }
        async System.Threading.Tasks.Task<(InfobulleDeTerre bulle, CelluleDeCarte terre)> Montrer20()
        {
            var bulle = racine.GetComponent<InfobulleDeTerre>(); bulle.automatique = true; var terre = Terre(20, "Bourg témoin"); bulle.Terres = DossierTerritoireTests.Terres;
            var porte = new System.Threading.Tasks.TaskCompletionSource<DocumentDuMonde>(); bulle.Lecture = new LectureDossier(_ => porte.Task);
            bulle.Pas(O, terre, 0); porte.SetResult(DocTerre(20, "Bourg témoin")); await Fin(bulle.Lecture); bulle.Pas(O, terre, 0.5);
            Assert.That(bulle.TexteAffiche, Does.StartWith("Hainaut\n")); return (bulle, terre);
        }
        [Test] public async System.Threading.Tasks.Task LInfobulleDUnLieuDitSonPaysPuisLeLieuSaProvinceEtSonSeigneur()
        {
            Assert.That(racine.GetComponents<InfobulleDeTerre>(), Has.Length.EqualTo(1)); cabinet.Construire(); Assert.That(racine.GetComponents<InfobulleDeTerre>(), Has.Length.EqualTo(1));
            var bulle = racine.GetComponent<InfobulleDeTerre>(); bulle.automatique = true; var chemins = new System.Collections.Generic.List<string>(); var portes = new System.Collections.Generic.List<System.Threading.Tasks.TaskCompletionSource<DocumentDuMonde>>();
            bulle.Lecture = new LectureDossier(chemin => { chemins.Add(chemin); var porte = new System.Threading.Tasks.TaskCompletionSource<DocumentDuMonde>(); portes.Add(porte); return porte.Task; });
            bulle.Terres = () => null; string attente = DossierTerritoire.PAYS_EN_LECTURE + "\n" + DossierTerritoire.ATTENTE;
            var t10 = Terre(10, "Bourg dix"); var t20 = Terre(20, "Bourg témoin"); bulle.Pas(O, t10, 0);
            Assert.That(chemins, Is.EqualTo(new[] { "/lieu?cell=10" })); Assert.That(bulle.TexteAffiche, Is.EqualTo(attente));
            bulle.Pas(O, t20, 0.1); Assert.That(chemins, Has.Count.EqualTo(1)); Assert.That(bulle.TexteAffiche, Is.EqualTo(attente));
            portes[0].SetResult(DocTerre(10, "Bourg dix")); await Fin(bulle.Lecture); bulle.Pas(O, t20, 0.2);
            Assert.That(chemins, Is.EqualTo(new[] { "/lieu?cell=10", "/lieu?cell=20" })); Assert.That(bulle.TexteAffiche, Is.EqualTo(attente)); Assert.That(bulle.TexteAffiche, Does.Not.Contain("Bourg dix").And.Not.Contain("Dossier incomplet"));
            var doc20 = DocTerre(20, "Bourg témoin"); portes[1].SetResult(doc20); await Fin(bulle.Lecture); bulle.Pas(O, t20, 0.5);
            Assert.That(bulle.TexteAffiche, Does.StartWith(DossierTerritoire.PAYS_EN_LECTURE + "\nBourg témoin\n"), "le lieu attend les terres");
            // Les terres lues, le pays du lieu passe devant ; son seigneur vient en dernier.
            bulle.Terres = DossierTerritoireTests.Terres; bulle.Pas(O, t20, 0.6);
            string attendu = string.Join("\n", "Hainaut", "Bourg témoin", "Ensemble : Saint-Empire", "Habitants du lieu : " + TexteDuMonde.Nombre(12000), "Habitants de la province : " + TexteDuMonde.Nombre(12345), "Habitants du pays : " + TexteDuMonde.Nombre(250000), "Seigneur : Maison de Wittelsbach-Straubing");
            Assert.That(bulle.TexteAffiche, Is.EqualTo(attendu)); var feuillet = Feuillets().Single(); foreach (var (libelle, valeur) in attendu.Split('\n').Skip(2).Select(l => (l.Split(new[] { " : " }, StringSplitOptions.None)[0], l.Split(new[] { " : " }, StringSplitOptions.None)[1]))) Assert.That(JugesDeLEcran.Montre(feuillet, libelle) && JugesDeLEcran.Montre(feuillet, valeur), Is.True, libelle + " n'est pas écrit au feuillet");
            int n = chemins.Count; bulle.Pas(O, t20, 1); Assert.That(chemins, Has.Count.EqualTo(n)); bulle.Pas(O, t20, 2.3); Assert.That(chemins, Is.EqualTo(new[] { "/lieu?cell=10", "/lieu?cell=20", "/lieu?cell=20" }));
        }
        // Le rang survolé passe à l'infobulle, qui se récrit quand il change sans changer de terre : dans la terre partagée de Pampelune, le lieu castillan dit la Castille.
        [Test] public void LInfobulleParleAuGrainDuLieu()
        {
            var terres = DossierTerritoireTests.Terres(); var pampelune = DossierTerritoireTests.Lieu(DossierTerritoireTests.PAMPELUNE, "Pampelune"); var bulle = racine.GetComponent<InfobulleDeTerre>(); bulle.automatique = true; bulle.Terres = () => terres;
            bulle.Lecture = new LectureDossier(_ => System.Threading.Tasks.Task.FromResult(pampelune)); var terre = Terre(DossierTerritoireTests.PAMPELUNE, "Pampelune");
            bulle.Pas(O, terre, 0, 2); for (int i = 0; i < 40 && bulle.Lecture.EnCours; i++) System.Threading.Thread.Sleep(5); bulle.Pas(O, terre, 0.1, 2);
            Assert.That(bulle.TexteAffiche, Does.StartWith("Castille\nHameau témoin\n")); bulle.Pas(O, terre, 0.2, 0); Assert.That(bulle.TexteAffiche, Does.StartWith("Navarre\nPampelune\n"));
        }
        // Ce que l'écran sait de plus d'un lieu se lit dans son infobulle : l'armée qui s'y tient, et ce que le monde y signale.
        [Test] public void L_infobulle_d_un_lieu_dit_ses_armees_et_ses_alertes()
        {
            Preparer(); JouerLaSavoie(); var calques = racine.GetComponent<CalquesCarte>(); Armees(racine.GetComponent<CarteDeLaGuerre>(), calques, new ArmeeLue(0, PartieFigee.SAVOIE, 20, 0, 1200, 500, null, null, new long[0], new PointCarte(41000, 2000), new PointCarte[0])); cabinet.Afficher();
            var bulle = racine.GetComponent<InfobulleDeTerre>(); bulle.automatique = true; bulle.Lecture = new LectureDossier(_ => System.Threading.Tasks.Task.FromResult(DocTerre(20, "Bourg témoin"))); bulle.Pas(O, Terre(20, "Bourg témoin"), 0); bulle.Pas(O, Terre(20, "Bourg témoin"), 0.1);
            Assert.That(bulle.TexteAffiche, Does.Contain("\nArmée ").And.Contain(MotsDuPays.Hommes(1200)), bulle.TexteAffiche); bulle.Pas(O, Terre(21, "Autre"), 3); Assert.That(bulle.TexteAffiche, Does.Not.Contain("Armée"), "l'armée se dit d'une terre où elle n'est pas");
            var cas = cabinet.Ecran.Etat.Alertes.Alertes.SelectMany(a => a.Cas.Select(c => (a, c))).First(x => x.c.CellId != null); var signalee = new Bulle("témoin"); bulle.Completer(signalee, cas.c.CellId.Value, cas.c.Rang ?? 0); Assert.That(signalee.Lignes.Select(l => l.libelle), Does.Contain(cas.a.Nom), "l'alerte de cette terre ne se dit pas à son survol");
        }
        [Test] public async System.Threading.Tasks.Task LInfobulleDeLaTerreLaisseCelleDUnBouton()
        {
            var (bulle, terre) = await Montrer20(); Canvas.ForceUpdateCanvases(); Button bouton = cabinet.Ecran.Temps.Pause.Clic; Vector2 centre = DefautsDeLEcran.Place((RectTransform)bouton.transform).center; string titre = cabinet.Ecran.Temps.Pause.Geste.Bulle.Titre;
            Survoler(bouton, centre); bulle.Pas(centre, null, 1); Assert.That(bulle.TexteAffiche, Is.Null); Assert.That(JugesDeLEcran.Montre(Feuillets().Single(), titre), Is.True, "la terre quittée ferme l'infobulle du bouton");
            Quitter(bouton, centre); Assert.That(Feuillets(), Is.Empty); bulle.Pas(O, terre, 1); Assert.That(bulle.TexteAffiche, Does.StartWith("Hainaut\n")); Assert.That(Feuillets().Length, Is.EqualTo(1)); bulle.Pas(O, null, 1);
            Assert.That(Feuillets(), Is.Empty); Assert.That(racine.GetComponentsInChildren<Canvas>().Length, Is.EqualTo(1));
        }
        [Test] public void LaVieilleBoiteDeSurvolSEteintSousLeCabinet()
        {
            var camera = new GameObject("caméra neuve").AddComponent<Camera>();
            try
            {
                racine.GetComponent<CarteDessinee>().camera = camera; var fiche = racine.GetComponent<FicheDeCellule>(); fiche.Demarrer();
                var toile = racine.transform.Find("Toile de la fiche"); Assert.That(toile != null && toile.gameObject.activeInHierarchy, Is.True, "la fiche démarrée après le cabinet doit d'abord être active");
                cabinet.Afficher(); Assert.That(toile.gameObject.activeInHierarchy, Is.False); var actives = racine.GetComponentsInChildren<Canvas>();
                Assert.That(actives.Length == 1 && actives[0].name == "Cabinet", Is.True, string.Join(", ", actives.Select(c => c.name))); fiche.Arreter();
            }
            finally { Object.DestroyImmediate(camera.gameObject); }
        }
        // La bande des modes et sa légende : une icône par mode, sans texte ; au-dessus, l'échelle du mode montré, dont les étiquettes tiennent côte à côte.
        [Test] public void La_bande_des_modes_et_sa_legende_restent_a_leur_place()
        {
            var legende = racine.GetComponent<CalquesCarte>().Legende; var modes = (ModeDeCarte[])Enum.GetValues(typeof(ModeDeCarte)); Canvas.ForceUpdateCanvases(); Rect ecran = cabinet.Ecran.Toile.pixelRect;
            foreach (var mode in modes)
            {
                var bouton = legende.BoutonDu(mode); Assert.That(bouton.Cadre.parent, Is.SameAs(legende.Bande)); Assert.That(bouton.Cadre.GetComponentsInChildren<Text>(), Is.Empty, mode + " écrit son nom"); Assert.That(bouton.Icone.texture, Is.Not.Null.And.SameAs(SocleInterface.Planche(LegendeDeCarte.Planche(mode))), mode + " sans son icône");
                Assert.That(bouton.Bulle.Phrase, Does.StartWith(mode + "\n").And.StartWith(CalquesCarte.DuMode(mode).EnTexte));
            }
            Assert.That(modes.Length, Is.EqualTo(6)); Assert.That(legende.Bande.childCount, Is.EqualTo(6)); Assert.That(modes.Select(m => legende.BoutonDu(m).Icone.texture).Distinct().Count(), Is.EqualTo(6), "deux modes ont la même icône");
            var servis = new LieuxLus(364, new DateDuMonde(1400, 365), 2, new[] { new CelluleServie(10, new[] { new LieuServi(0, 1, 7400, 0) }), new CelluleServie(20, new[] { new LieuServi(0, 275000, 900, 12345), new LieuServi(1, 3, 28000, -40) }) });
            var terres = new TerresDeLaCarte(364, new DateDuMonde(1400, 365), new[] { new PaysDeLaCarte("pays-a", "Avalon") }, new[] { new TerreLue(10, "m10", "pays-a") });
            var guerres = new GuerresLues(364, new DateDuMonde(1400, 365), new[] { new GuerreLue(1, "m10", "m20", 3) }, new[] { new ArmeeLue(0, "m10", 10, 0, 1200, 500, 10, null, new long[0], new PointCarte(0, 0), new PointCarte[0]) }, new PriseLue[0], 0);
            var carteLue = new CarteLue(2, new[] { new CelluleDeCarte(10, new PolygoneDeCarte[0], null, null, new VilleDeCarte[0], "marais", 7400), new CelluleDeCarte(20, new PolygoneDeCarte[0], null, null, new VilleDeCarte[0], null, 28900) }); int jugees = 0;
            foreach (var mode in modes)
            {
                var lecture = new LectureDuMode(mode, servis, carteLue, terres, guerres, commerce: Forge.Pont.Tests.EuropeDeTest.CommerceEurope); var echelle = lecture.Echelle; legende.Ecrire(mode, echelle, lecture.Message); if (mode == ModeDeCarte.Politique) { Assert.That(legende.Cadre.gameObject.activeSelf, Is.False, "la carte politique garde une légende"); continue; }
                Assert.That(legende.Cadre.gameObject.activeSelf, Is.True, mode + " sans légende"); Assert.That(legende.Titre.text, Is.EqualTo(mode.ToString())); Assert.That(legende.EchelleMontree, Is.Not.Null.And.SameAs(echelle)); Assert.That(legende.Etiquettes, Is.Not.Empty); Assert.That(legende.Tient(), Is.True, mode + " : " + string.Join(" | ", legende.Etiquettes.Select(e => e.text)));
                Rect cadre = DefautsDeLEcran.Place(legende.Cadre), bande = DefautsDeLEcran.Place(legende.Bande); Assert.That(cadre.Overlaps(bande), Is.False, mode + " : la légende couvre les modes"); foreach (var r in new[] { cadre, bande }) Assert.That(r.xMin >= ecran.xMin && r.yMin >= ecran.yMin && r.xMax <= ecran.xMax && r.yMax <= ecran.yMax, Is.True, mode + " : " + r + " sort de " + ecran); jugees++;
            }
            Assert.That(jugees, Is.EqualTo(5)); legende.Ecrire(ModeDeCarte.Relief, new EchelleDuMode(true, ReliefDesTerres.Paliers, "Une étiquette beaucoup trop longue", "Moyen", "Haut"), null); Assert.That(legende.Tient(), Is.False, "contre-épreuve : une étiquette trop longue passe");
        }
        // Le bouton du mode en cours est tenu, et lui seul ; en changer ne bouge ni la vue, ni la caméra, ni la terre gardée.
        [Test] public void Le_mode_en_cours_est_tenu_et_en_changer_ne_bouge_ni_la_vue_ni_la_terre_gardee()
        {
            Preparer(); Jouer(); var sept = Terre(7, "Ville test"); cabinet.Garder(sept); cabinet.Afficher();
            var calques = racine.GetComponent<CalquesCarte>(); var modes = (ModeDeCarte[])Enum.GetValues(typeof(ModeDeCarte)); ModeDeCarte[] Tenus() => modes.Where(m => calques.Legende.BoutonDu(m).Geste.Choisi).ToArray();
            Assert.That(Tenus(), Is.EqualTo(new[] { ModeDeCarte.Politique }), "le cabinet ne s'ouvre pas sur la carte politique");
            Vector2 centre = carte.Vue.Centre; float demi = carte.Vue.Demi; Vector3 place = camera.transform.position;
            foreach (var mode in new[] { ModeDeCarte.Relief, ModeDeCarte.Guerres, ModeDeCarte.Vivres, ModeDeCarte.Commerce, ModeDeCarte.Population, ModeDeCarte.Politique, ModeDeCarte.Vivres })
            {
                calques.Legende.BoutonDu(mode).Clic.onClick.Invoke(); Peindre(calques); cabinet.Afficher();
                Assert.That(calques.Mode, Is.EqualTo(mode)); Assert.That(Tenus(), Is.EqualTo(new[] { mode }), "un seul bouton tenu, celui du mode cliqué");
                Assert.That((carte.Vue.Centre, carte.Vue.Demi, camera.transform.position, cabinet.Retenue), Is.EqualTo((centre, demi, place, sept)), mode + " a bougé la vue ou lâché la terre gardée");
            }
            // Contre-épreuve : un geste de la vue la change bien.
            carte.Vue.Centrer(centre + new Vector2(40, -30), demi / 2); cabinet.Afficher();
            Assert.That(carte.Vue.Centre == centre || carte.Vue.Demi == demi, Is.False, "échantillon vide : la vue ne bouge pas");
        }
        [Test] public void Changer_de_mode_ne_touche_ni_l_horloge_ni_les_lectures()
        {
            // La lecture du monde attend la porte : la contre-épreuve voit la partie occupée, quel que soit le fil qui reprend la tâche.
            using var porte = new System.Threading.ManualResetEventSlim(false);
            int appels = 0; partie = new LecturePartie(() => { appels++; porte.Wait(5000); return Lecture<MondeAvecMaisonLu>.Absent("lecture témoin"); }, _ => { appels++; return null; }, () => { appels++; return null; }, _ => { appels++; return null; }); cabinet.Partie = partie;
            var monde = Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(1, new DateDuMonde(1400, 1), 0, new CelluleDuMonde[0]), null)); Poser(partie, "Monde", monde);
            var horlogeDeCarte = racine.GetComponent<HorlogeDeCarte>(); var lue = new HorlogeLue(7, new DateDuMonde(1400, 8), 2); Poser(horlogeDeCarte, "Lue", lue); var calques = racine.GetComponent<CalquesCarte>();
            foreach (var mode in new[] { ModeDeCarte.Vivres, ModeDeCarte.Population, ModeDeCarte.Relief, ModeDeCarte.Commerce, ModeDeCarte.Guerres, ModeDeCarte.Politique }) { calques.Legende.BoutonDu(mode).Clic.onClick.Invoke(); Assert.That(calques.Mode, Is.EqualTo(mode)); }
            Assert.That(appels == 0 && !partie.Occupee && ReferenceEquals(partie.Monde, monde) && !horlogeDeCarte.RequeteEnVol && ReferenceEquals(horlogeDeCarte.Lue, lue), Is.True, appels + " lecture(s), occupée " + partie.Occupee);
            _ = partie.Actualiser(); Assert.That(partie.Occupee, Is.True, "contre-épreuve : une lecture lancée occupe la partie"); porte.Set();
        }
        // Tant que la carte n'est pas dessinée, une feuille couvre tout l'écran, sous ses pièces, sans arrêter un clic ; elle dit ce qu'on attend, jamais une adresse. Un monde
        // qui ne répond pas s'y lit à la place.
        [Test] public void Une_feuille_couvre_la_carte_tant_qu_elle_n_est_pas_dessinee()
        {
            var dessinee = racine.GetComponent<CarteDessinee>(); var feuille = (RectTransform)Toile.Find(FeuilleDAttente.NOM); var etat = feuille.Find(CabinetDeCarte.ETAT).GetComponent<Text>(); Canvas.ForceUpdateCanvases();
            Poser(dessinee, "CellulesServies", -1); cabinet.Afficher(); Assert.That(cabinet.Feuille.Montree, Is.True); Assert.That(cabinet.Feuille.Reste, Is.EqualTo(1)); Assert.That(etat.text, Is.EqualTo(FeuilleDAttente.EN_CHEMIN));
            Rect tout = DefautsDeLEcran.Place(Toile), place = DefautsDeLEcran.Place(feuille), ecrit = DefautsDeLEcran.Place(etat.rectTransform); Assert.That(Vector2.Distance(place.min, tout.min) + Vector2.Distance(place.max, tout.max), Is.LessThan(1f), "la feuille ne couvre pas l'écran");
            Assert.That(ecrit.center.x, Is.EqualTo(tout.center.x).Within(1f), "l'état n'est pas au milieu"); Assert.That(ecrit.xMin >= tout.xMin && ecrit.yMin >= tout.yMin && ecrit.yMax < tout.center.y, Is.True, "l'état n'est pas sous la rose, dans l'écran");
            Assert.That(feuille.GetSiblingIndex(), Is.EqualTo(0), "la feuille couvre une pièce de l'écran"); Assert.That(feuille.GetComponentsInChildren<Graphic>(true).Where(g => g.raycastTarget), Is.Empty, "la feuille arrête un clic");
            foreach (var planche in feuille.GetComponentsInChildren<RawImage>(true)) Assert.That(planche.texture != null && planche.enabled, Is.True, planche.name + " sans son dessin");
            Poser(dessinee, "Absence", CarteDessinee.MESSAGE_ABSENCE); cabinet.Afficher(); Assert.That(etat.text, Is.EqualTo(CarteDessinee.MESSAGE_ABSENCE)); Poser(dessinee, "Absence", null); cabinet.Afficher(); Assert.That(etat.text, Is.EqualTo(FeuilleDAttente.EN_CHEMIN));
        }
        // La carte dessinée, la feuille attend que les pays aient leurs couleurs, puis s'efface ; des pays qui ne viennent pas ne la retiennent pas longtemps. Une carte retirée la ramène.
        [Test] public void La_feuille_s_efface_quand_les_pays_sont_colories()
        {
            var feuille = cabinet.Feuille; double t = 100; feuille.Afficher(false, false, null, t); feuille.Afficher(true, false, null, t += 1); feuille.Afficher(true, false, null, t += 1); Assert.That(feuille.Reste, Is.EqualTo(1), "la feuille se lève sur des pays sans couleurs");
            feuille.Afficher(true, true, null, t += 1); feuille.Afficher(true, true, null, t += FeuilleDAttente.LEVER_S / 2); Assert.That(feuille.Reste, Is.EqualTo(.5f).Within(.01f)); feuille.Afficher(true, true, null, t += FeuilleDAttente.LEVER_S); Assert.That(feuille.Montree, Is.False);
            feuille.Afficher(false, false, null, t += 1); Assert.That(feuille.Reste, Is.EqualTo(1), "la carte retirée, la feuille ne revient pas");
            feuille.Afficher(true, false, null, t += 1); feuille.Afficher(true, false, null, t += FeuilleDAttente.PATIENCE_S); feuille.Afficher(true, false, null, t += FeuilleDAttente.LEVER_S); Assert.That(feuille.Montree, Is.False, "des pays absents gardent la carte couverte");
        }

        // La carte va d'un bord à l'autre de l'écran : sa caméra le couvre tout, même une caméra de scène qui en gardait une part,
        // et aucun fond de colonne n'est posé sur elle.
        [Test] public void La_camera_de_la_carte_couvre_tout_l_ecran()
        {
            var dessinee = racine.GetComponent<CarteDessinee>(); var scene = new GameObject("caméra de scène").AddComponent<Camera>(); var texture = new RenderTexture(1920, 1080, 16);
            try
            {
                scene.targetTexture = texture; scene.rect = new Rect(0, 0, .67f, 1); dessinee.camera = scene; cabinet.Afficher();
                Assert.That(scene.rect, Is.EqualTo(new Rect(0, 0, 1, 1)), "la caméra de la carte ne couvre pas tout l'écran");
                Assert.That(racine.transform.Find("Cabinet/Fond des dossiers"), Is.Null, "le fond de la colonne de droite est encore posé");
                foreach (var ici in new[] { new Vector2(960, 540), new Vector2(1900, 540), new Vector2(1300, 1060), new Vector2(1919, 1079), new Vector2(2, 2) })
                    Assert.That(cabinet.HorsCarte(ici), Is.False, "le point " + ici + " de l'écran est hors de la carte");
                Assert.That(cabinet.HorsCarte(new Vector2(2000, 540)), Is.True, "contre-épreuve : un point hors de l'écran est sur la carte");
            }
            finally { dessinee.camera = null; scene.targetTexture = null; Object.DestroyImmediate(texture); Object.DestroyImmediate(scene.gameObject); }
        }

        // Hors l'accueil, rien ne s'ouvre sans un clic du joueur : la maison servie ne pose aucun panneau sur la carte, et la croix du volet le ferme pour de bon.
        [Test] public void Rien_ne_s_ouvre_sans_un_clic_et_la_croix_ferme()
        {
            string[] Ouverts() => new[] { cabinet.Accueil.Panneau, cabinet.Volet.Cadre, cabinet.Armee.Cadre, cabinet.Bourg.Cadre, cabinet.Ecran.Menu.Cadre, cabinet.Ecran.Fenetre.Cadre }.Where(p => p.gameObject.activeInHierarchy).Select(p => p.name).ToArray();
            Proposer(); Assert.That(Ouverts(), Is.EqualTo(new[] { AccueilDuPays.TITRE })); Jouer(); cabinet.Afficher(); Assert.That(Ouverts(), Is.Empty, "maison servie, un panneau s'ouvre sans clic");
            cabinet.Garder(Terre(7, "Ville test")); cabinet.Afficher(); Assert.That(Ouverts(), Is.EqualTo(new[] { Volet.NOM })); JugesDeLEcran.Commande(cabinet.Volet.Cadre, "Fermer").onClick.Invoke(); Assert.That(Ouverts(), Is.Empty, "la croix ne ferme pas le volet"); Assert.That(cabinet.Retenue, Is.Null, "la croix garde la terre"); cabinet.Afficher(); Assert.That(Ouverts(), Is.Empty, "le volet se rouvre après sa croix");
        }

        // « Ma capitale » ramène la vue sur le siège servi de la maison du joueur, où que le joueur l'ait menée ; sans maison, ou sans siège placé, elle ne se montre pas.
        [Test] public void Ma_capitale_recentre_sur_le_siege_servi()
        {
            Preparer(); partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie;
            void Servir(string id, PointCarte? siege)
            {
                Poser(partie, "Monde", MondeDe(id));
                Poser(partie, "Maison", Lecture<MaisonLue>.De(new MaisonLue(id, "Maison", new SiegeDeMaison(10, 0, "Siège", siege), new[] { new LieuTenu(10, 0) }, new Dictionary<string, string>())));
                cabinet.Afficher();
            }
            Vector2 Attendu(PointCarte p) { Vector3 ici = carte.PositionSurLaCarte(p, 0f).Value; return new Vector2(ici.x, ici.z); }
            Poser(partie, "Monde", MondeDe(null)); cabinet.Afficher(); Button capitale = cabinet.Ecran.Vue.Clic; Assert.That(capitale.name, Is.EqualTo(CabinetDeCarte.CAPITALE)); Assert.That(cabinet.Ecran.Vue.Bulle.Phrase, Does.StartWith(CabinetDeCarte.CAPITALE + "\n").And.EndWith("\nTouche C"));
            Assert.That(capitale.gameObject.activeSelf, Is.False, "« Ma capitale » se montre sans maison");
            Servir(JOUEUR, null); Assert.That(capitale.gameObject.activeSelf, Is.False, "« Ma capitale » se montre pour un siège sans position");
            var siege = new PointCarte(3001000, 1502000); Servir(JOUEUR, siege); Assert.That(capitale.gameObject.activeSelf, Is.True, "« Ma capitale » cachée avec un siège placé");
            carte.Vue.Centrer(new Vector2(-500, 300), 900); cabinet.Afficher(); Assert.That(carte.Vue.Centre, Is.EqualTo(new Vector2(-500, 300)), "la vue est reprise au joueur sans clic");
            capitale.onClick.Invoke(); Assert.That(Vector2.Distance(carte.Vue.Vise, Attendu(siege)), Is.LessThan(.05f), "la vue ne revient pas sur le siège : " + carte.Vue.Vise);
            Assert.That(carte.Vue.Demi, Is.EqualTo(CabinetDeCarte.DEMI_SUR_LE_SIEGE_KM).Within(1e-3f)); Assert.That(camera.transform.position, Is.EqualTo(carte.Vue.Position), "la caméra n'est pas posée sur la vue");
            var autre = new PointCarte(2999000, 1499000); Servir(B, autre); carte.Vue.Centrer(new Vector2(-500, 300), 900); capitale.onClick.Invoke(); Assert.That(Vector2.Distance(carte.Vue.Vise, Attendu(autre)), Is.LessThan(.05f), "la vue ne suit pas le siège servi de la maison : " + carte.Vue.Vise);
            Assert.That(Vector2.Distance(Attendu(autre), Attendu(siege)), Is.GreaterThan(1f), "contre-épreuve : les deux sièges se confondent");
        }
    }
}
