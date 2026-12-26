using System; using Object = UnityEngine.Object;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    public sealed class CabinetDeCarteTests
    {
        GameObject racine;
        CabinetDeCarte cabinet;
        [SetUp] public void Ouvrir()
        {
            racine = new GameObject("Carte de contrôle", typeof(CarteDessinee), typeof(HorlogeDeCarte), typeof(FicheDeCellule), typeof(ReperesDeDepart));
            cabinet = racine.AddComponent<CabinetDeCarte>();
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

        [Test] public void LaCommandeDesChantiersNeRecouvreAucuneCommandeVoisine()
        {
            var chantier = racine.GetComponentsInChildren<Button>(true).Single(b => b.name == "Chantiers");
            var cadre = chantier.GetComponent<RectTransform>();
            var zone = new Rect(cadre.anchoredPosition + cadre.rect.position, cadre.rect.size);
            foreach (var autre in chantier.transform.parent.GetComponentsInChildren<Button>(true))
            {
                if (autre == chantier || autre.transform.parent != chantier.transform.parent) continue;
                var rect = autre.GetComponent<RectTransform>();
                Assert.That(zone.Overlaps(new Rect(rect.anchoredPosition + rect.rect.position, rect.rect.size)),
                    Is.False, "Commande masquée : " + autre.name);
            }
        }

        // Une fois la maison servie, l'accueil se ferme ; « Votre maison », ouvert de son icône, et la fiche d'une terre gardée arrêtent les clics.
        [Test] public void Les_dossiers_ouverts_arretent_les_clics()
        {
            Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher();
            foreach (var nom in new[] { "Votre maison", "Territoire conservé" })
            {
                if (nom == "Votre maison") IconeDeLaMaison().onClick.Invoke(); else cabinet.Garder(Terre(7, "Ville test")); cabinet.Afficher();
                var panneau = racine.transform.Find("Cabinet/" + nom).GetComponent<Image>(); // le panneau, enfant de la toile ; l'icône « Votre maison » est dans la barre
                Assert.That(panneau.gameObject.activeInHierarchy, Is.True, nom + " fermé après son clic");
                Assert.That(panneau.raycastTarget, Is.True);
                Assert.That(panneau.GetComponentInParent<GraphicRaycaster>(), Is.Not.Null);
            }
            cabinet.Construire();
            Assert.That(racine.GetComponentsInChildren<Canvas>().Length, Is.EqualTo(1));
        }

        [Test] public void SansHorlogeRecueLesCommandesDuTempsRestentInactives()
        {
            cabinet.Afficher();
            var boutons = racine.GetComponentsInChildren<Button>().Where(b => b.transform.parent.name == "FORGE · Le cabinet").ToArray();
            Assert.That(boutons.Length, Is.EqualTo(3));
            Assert.That(boutons.All(b => !b.interactable), Is.True);
        }

        [Test] public void UnTerritoireConserveSurvitALaFinDuSurvol()
        {
            Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher(); Poser(partie, "Monde", null); // le territoire se lit une fois l'accueil fermé, qui ne revient pas
            cabinet.Garder(new CelluleDeCarte(7, new PolygoneDeCarte[0], new IdentiteDeCarte(1, "Puissance test"),
                null, new[] { new VilleDeCarte("Ville test", 12, new PointCarte(0, 0)) }));
            racine.GetComponent<FicheDeCellule>().Quitter();
            cabinet.Afficher();
            Assert.That(Province(), Is.EqualTo(PanneauDeProvince.EN_LECTURE), "le panneau de la terre gardée ne s'écrit pas");
            Assert.That(carte.Marquee, Is.EqualTo(7), "la terre gardée n'est pas marquée");
            cabinet.Relacher(); Assert.That(carte.Marquee, Is.Null, "la terre relâchée reste marquée"); Assert.That(cabinet.Noter(O, true, true, false, sept) && cabinet.Retenue == sept, Is.True, "appui et relâché dans la même image");
            cabinet.Relacher(); Assert.That(Geste(sept, O, O + new Vector2(6, 0)) && cabinet.Retenue == sept, Is.True, "relâché à 6 px");
            Assert.That(carte.Marquee, Is.EqualTo(7)); Assert.That(carte.TeinteDe(7), Is.EqualTo(teinte), "la marque couvre la teinte de la terre, elle ne la change pas");
            // Une terre que la carte ne dessine pas se garde sans marque, et la marque d'avant tombe.
            var absente = Terre(9, "Ville neuve"); Assert.That(Geste(absente, O, O) && cabinet.Retenue == absente, Is.True); Assert.That(carte.Marquee, Is.Null);
        }
        [Test] public void UnGlisserNeChangePasLaTerreGardee()
        {
            var sept = Terre(7, "Ville test"); var neuf = Terre(9, "Ville neuve"); Assert.That(Geste(sept, O, O), Is.True);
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
        [Test] public void EchapFermeLeDossierAvantDOuvrirLeMenu()
        {
            Dessiner(7); var menu = racine.GetComponent<MenuCabinet>(); Assert.That(Geste(Terre(7, "Ville test"), O, O) && !menu.Ouvert && carte.Marquee == 7, Is.True); cabinet.Afficher();
            menu.Echap(); cabinet.Afficher();
            Assert.That(cabinet.Retenue == null && !menu.Ouvert && carte.Marquee == null, Is.True, "le premier Échap ferme le dossier, pas plus");
            Assert.That(racine.transform.Find("Cabinet/" + CabinetDeCarte.TERRITOIRE).gameObject.activeSelf, Is.False, "le panneau reste ouvert sans terre");
            menu.Echap(); Assert.That(menu.Ouvert, Is.True); menu.Echap(); Assert.That(menu.Ouvert, Is.False);
            menu.Echap(); Assert.That(menu.Ouvert, Is.True, "sans terre gardée, Échap ouvre le menu"); menu.Fermer();
        }
        [Test] public void LesAidesDisentLesNouveauxGestes()
        {
            Assert.That(CabinetDeCarte.AIDE, Does.Contain("Clic").And.Contain("Glisser").And.Contain("Échap").And.Not.Contain("Clic droit").And.Not.Contain("\n"));
            Assert.That(racine.GetComponentsInChildren<Text>(true).Where(t => t.text == CabinetDeCarte.AIDE).Select(t => t.name), Is.Empty, "l'aide s'écrit encore seule dans un texte");
            Canvas toile = racine.transform.Find("Cabinet").GetComponent<Canvas>(); Canvas.ForceUpdateCanvases(); var bouton = (RectTransform)toile.transform.Find("Menu"); string phrase = bouton.GetComponent<Infobulle>().Phrase;
            Assert.That(phrase, Does.StartWith("Ouvre ou ferme le menu").And.EndWith("\n" + CabinetDeCarte.AIDE));
            var coins = new Vector3[4]; bouton.GetWorldCorners(coins); RectTransform feuillet = Infobulle.Montrer(toile, phrase, RectTransformUtility.WorldToScreenPoint(null, (coins[0] + coins[2]) / 2)); Text ecrit = feuillet.GetComponentInChildren<Text>();
            Assert.That(ecrit.text, Is.EqualTo(phrase)); Assert.That(ecrit.preferredHeight, Is.LessThanOrEqualTo(ecrit.rectTransform.rect.height + .5f), "la phrase du Menu déborde de son infobulle");
            Vector2 p = new Vector2(943, 693); Rect rendu = Infobulle.Placer(p, feuillet.sizeDelta * 2f / 3f, new Vector2(1280, 720)); // le centre du Menu en 1280 × 720
            Assert.That(rendu.xMin >= 0 && rendu.yMin >= 0 && rendu.xMax <= 1280 && rendu.yMax <= 720 && !rendu.Contains(p), Is.True, "infobulle du Menu " + rendu + " en 1280 × 720");
            var menu = racine.GetComponentsInChildren<Text>(true).Single(t => t.transform.parent.name == "Menu du cabinet" && t.rectTransform.sizeDelta.y == 410f);
            Assert.That(menu.text, Does.Contain("Clic gauche").And.Contain("Double-clic").And.Contain("Échap").And.Not.Contain("Clic droit"));
            Assert.That(menu.preferredHeight, Is.LessThanOrEqualTo(menu.rectTransform.rect.height));
            Assert.That(System.IO.File.ReadAllText("Assets/Interface/CabinetDeCarte.cs"), Does.Not.Contain("rightButton").And.Not.Contain("PassageALaCapitale"));
            var survol = AppDomain.CurrentDomain.GetAssemblies().Select(a => a.GetType("ForgeLocal3D.SurvolDeCarte")).First(t => t != null);
            Assert.That(CabinetDeCarte.SEUIL_CLIC_PX, Is.EqualTo((float)survol.GetField("SEUIL_CLIC_PX").GetValue(null)));
        }
        // « Votre maison » parle en noms et en dates.
        Text Nomme(string nom) => racine.GetComponentsInChildren<Text>(true).Single(t => t.name == nom);
        string Propre(string nom) { string t = Nomme(nom).text; Assert.That(TexteDuMonde.Interdit(t, "10340") ?? TexteDuMonde.SansUnite(t), Is.Null, t); return t; }
        [Test] public void LaMaisonDuJoueurDitSonNomSonSiegeSesLieuxEtLaDate()
        {
            Publier(JOUEUR, new LieuTenu(10, 0), new LieuTenu(10, 1), new LieuTenu(20, 0)); cabinet.Afficher(); Assert.That(Propre("Lecture de la partie…"), Is.EqualTo("Maison\nSiège : Siège\n3 lieux tenus · relevé au 1er janvier 1400"));
            Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher(); Assert.That(Propre("Lecture de la partie…"), Does.EndWith("\n1 lieu tenu · relevé au 1er janvier 1400"));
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
        // Le choix accepté ne lance pas le temps : l'horloge reste en pause, rien ne lui est demandé, et « Pause / Reprendre » porte
        // l'engagement du socle (comme « Commencer ») tant que le monde attend ; le bandeau dit « En pause ».
        [Test] public async System.Threading.Tasks.Task Apres_le_choix_le_temps_reste_en_pause_et_sa_commande_est_mise_en_avant()
        {
            partie = new LecturePartie(() => null, _ => null, () => null, _ => RecuIntention.AccepteeAu(7)); cabinet.Partie = partie; Poser(partie, "Monde", MondeDe(null));
            Poser(partie, "Jouables", JouablesDe(Jouable("seigneurie-42", 10340)));
            var horloge = racine.GetComponent<HorlogeDeCarte>(); Poser(horloge, "Lue", Horloge(0));
            var bouton = racine.GetComponentsInChildren<Button>(true).Single(b => b.name == "Pause / Reprendre"); var ordinaire = bouton.colors.normalColor;
            cabinet.Afficher(); racine.GetComponentsInChildren<Button>(true).Single(b => b.name == "Despotat témoin").onClick.Invoke(); cabinet.Afficher();
            Assert.That(cabinet.TempsMisEnAvant, Is.False, "le temps est mis en avant avant le choix");
            await cabinet.Accueil.Lancer(); cabinet.Afficher();
            Assert.That(partie.Recu?.Acceptee, Is.True, "le choix n'est pas reçu : échantillon vide");
            // Le monde en pause n'a pas encore joué le jour qui applique le choix : l'accueil est déjà fermé et la barre nomme le pays choisi.
            Assert.That(cabinet.Accueil.Ouvert, Is.False, "l'accueil reste ouvert après le reçu"); Assert.That(cabinet.Accueil.Panneau.gameObject.activeSelf, Is.False);
            Assert.That(Propre(BarreDuPays.NOM_DU_PAYS), Is.EqualTo("Despotat témoin")); Assert.That(Propre(BarreDuPays.SOUS_TITRE), Is.EqualTo(BarreDuPays.CHOIX_RECU));
            var demandee = typeof(HorlogeDeCarte).GetField("vitesseDemandee", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance);
            Assert.That(demandee.GetValue(horloge), Is.Null, "le choix a demandé une vitesse à l'horloge"); Assert.That(horloge.EnPause, Is.True);
            Assert.That(cabinet.TempsMisEnAvant, Is.True, "« Pause / Reprendre » n'est pas mis en avant après le choix");
            Assert.That(bouton.colors.normalColor, Is.EqualTo(SocleInterface.Couleur("alerte")), "la matière d'engagement n'est pas posée");
            Assert.That(Nomme(CabinetDeCarte.ALLURE).text, Is.EqualTo(CabinetDeCarte.EN_PAUSE), "le bandeau ne dit pas la pause");
            // Le temps lancé, la commande redevient ordinaire ; la maison servie et le monde remis en pause, elle revient.
            Poser(horloge, "Lue", Horloge(6)); cabinet.Afficher();
            Assert.That(cabinet.TempsMisEnAvant || bouton.colors.normalColor != ordinaire, Is.False, "la commande reste mise en avant quand le temps file");
            Publier(JOUEUR, new LieuTenu(10, 0)); Poser(horloge, "Lue", Horloge(0)); cabinet.Afficher(); Assert.That(cabinet.TempsMisEnAvant, Is.True, "la maison servie en pause n'appelle pas le temps");
            // Contre-épreuve : basculer l'horloge, ce que faisait le choix, lui demande bien une vitesse.
            horloge.Basculer(); Assert.That(demandee.GetValue(horloge), Is.Not.Null);
        }
        [Test] public void Les_terres_conseillees_s_eclairent_et_un_clic_montre_leur_pays()
        {
            // La carte dessine les terres 10340 et 77 ; la fiche 43 conseille une terre (9999) qu'elle ne dessine pas.
            Dessiner(10340, 77); Color teinte = carte.TeinteDe(10340).Value; Material terrain = racine.transform.Find(CarteDessinee.TERRAIN).GetComponent<MeshRenderer>().sharedMaterial;
            partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie; Poser(partie, "Monde", MondeDe(null)); Poser(partie, "Jouables", JouablesDe(Jouable("seigneurie-42", 10340), Jouable("seigneurie-43", 9999)));
            cabinet.Afficher();
            // La surbrillance n'est pas un maillage plat posé au-dessus du terrain, qui cacherait le relief et que les montagnes
            // traverseraient : c'est le terrain lui-même qui s'éclaire, à l'or du socle.
            long[] Eclairees() => new long[] { 10340, 77, 9999 }.Where(c => carte.EclatDe(c).HasValue).ToArray();
            Assert.That(Eclairees(), Is.EqualTo(new[] { 10340L }), "une surbrillance par départ conseillé dont la carte dessine le siège");
            Color or = SocleInterface.Couleur("or"); or.a = 1f; Assert.That((Color32)carte.EclatDe(10340).Value, Is.EqualTo((Color32)or));
            Assert.That(racine.GetComponentsInChildren<MeshFilter>(true).Count(f => f.name != CarteDessinee.TERRAIN), Is.Zero, "la surbrillance pose un maillage au-dessus du terrain");
            Assert.That(racine.transform.Find(CarteDessinee.TERRAIN).GetComponent<MeshRenderer>().sharedMaterial, Is.SameAs(terrain));
            Assert.That(carte.TeinteDe(10340), Is.EqualTo(teinte), "la surbrillance couvre la teinte de la terre, elle ne la change pas"); Assert.That(carte.Marquee, Is.Null);
            cabinet.Afficher(); Assert.That(Eclairees(), Is.EqualTo(new[] { 10340L }), "un second Afficher éteint ou déplace la surbrillance");

            Button commencer = racine.GetComponentsInChildren<Button>(true).Single(b => b.name == AccueilDuPays.COMMENCER);
            Assert.That(commencer.interactable, Is.False, "sans pays choisi, « Commencer » est inactif");
            Assert.That(Geste(Terre(10340, "Ville test"), O, O), Is.True); cabinet.Afficher();
            Assert.That(carte.Marquee, Is.EqualTo(10340), "la terre gardée garde son rouge : la marque passe devant l'éclat");
            Assert.That(cabinet.Accueil.Montree.Id, Is.EqualTo("seigneurie-42"), "le siège cliqué montre son pays"); Assert.That(cabinet.Accueil.TexteDuNom, Is.EqualTo("Despotat témoin"));
            Assert.That(commencer.interactable, Is.True);
            cabinet.Relacher(); cabinet.Afficher(); Assert.That(Eclairees(), Is.EqualTo(new[] { 10340L })); Assert.That(carte.Marquee, Is.Null); Assert.That(cabinet.Accueil.Montree.Id, Is.EqualTo("seigneurie-42"));
            Assert.That(Geste(Terre(77, "Ville sans fiche"), O, O), Is.True); cabinet.Afficher(); Assert.That(cabinet.Accueil.Montree.Id, Is.EqualTo("seigneurie-42"), "une terre sans pays ne change pas le pays montré");
            Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher(); Assert.That(Eclairees(), Is.Empty, "une maison choisie : plus de terre éclairée");
            Assert.That(cabinet.Accueil.Ouvert, Is.False); Assert.That(cabinet.Accueil.Panneau.gameObject.activeSelf, Is.False, "l'accueil se ferme quand la maison est servie");
            Poser(partie, "Monde", MondeDe(null)); cabinet.Afficher(); Assert.That(cabinet.Accueil.Ouvert, Is.False, "l'accueil ne revient pas"); Assert.That(Eclairees(), Is.Empty);
        }

        // Tant que l'accueil est ouvert, il se tient à la place de « Votre maison » et de la fiche de la terre, qu'il cache, sans laisser l'ancien choix.
        // Quand la maison du joueur est servie, la vue se pose une fois sur son siège ; le joueur la mène ensuite.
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
            var avant = carte.Vue.Centre; Poser(partie, "Monde", MondeDe(null)); cabinet.Afficher(); Assert.That(carte.Vue.Centre, Is.EqualTo(avant), "la vue bouge sans maison");
            var siege = new PointCarte(3001000, 1502000); Servir(JOUEUR, siege);
            Assert.That(Vector2.Distance(carte.Vue.Centre, Attendu(siege)), Is.LessThan(1e-3f), "la vue ne vise pas le siège : " + carte.Vue.Centre);
            Assert.That(carte.Vue.Demi, Is.EqualTo(CabinetDeCarte.DEMI_SUR_LE_SIEGE_KM).Within(1e-3f));
            Assert.That(camera.transform.position, Is.EqualTo(carte.Vue.Position), "la caméra n'est pas posée sur la vue");
            carte.Vue.Centrer(new Vector2(-500, 300), 900); cabinet.Afficher(); Assert.That(carte.Vue.Centre, Is.EqualTo(new Vector2(-500, 300)), "la vue est reprise au joueur à chaque image");
            var autre = new PointCarte(2999000, 1499000); Servir(B, autre); Assert.That(Vector2.Distance(carte.Vue.Centre, Attendu(autre)), Is.LessThan(1e-3f), "une autre maison ne recentre pas");
        }

        // Le bandeau tient le haut de l'écran, l'accueil sa droite tant qu'il est ouvert : la vue de la carte ne compte que le
        // reste, en parts de la fenêtre ; la toile s'échelonne sur la largeur de l'écran.
        [Test] public void La_vue_de_la_carte_connait_la_partie_que_l_interface_lui_laisse()
        {
            void Egal(Rect attendu, Rect lu, string quand) => Assert.That(Mathf.Abs(lu.xMin - attendu.xMin) + Mathf.Abs(lu.yMin - attendu.yMin) + Mathf.Abs(lu.width - attendu.width) + Mathf.Abs(lu.height - attendu.height), Is.LessThan(1e-5f), quand + " : " + lu);
            Egal(new Rect(0, 0, 1312f / 1920f, 956f / 1080f), CabinetDeCarte.PartieLibre(new Vector2(1920, 1080), 124, 1312), "en 1920 × 1080, l'accueil ouvert");
            Egal(new Rect(0, 0, 1, 956f / 1080f), CabinetDeCarte.PartieLibre(new Vector2(3840, 2160), 124, null), "en 3840 × 2160, l'accueil fermé");
            Egal(new Rect(0, 0, 1312f / 1920f, 1f - 124f * (1280f / 1920f) / 1024f), CabinetDeCarte.PartieLibre(new Vector2(1280, 1024), 124, 1312), "en 1280 × 1024, le bandeau garde sa part de la largeur");
            Preparer(); var texture = new RenderTexture(1920, 1080, 16); camera.targetTexture = texture;
            try
            {
                Proposer(); Assert.That(cabinet.Accueil.Ouvert, Is.True, "échantillon vide : l'accueil n'est pas ouvert");
                Egal(new Rect(0, 0, 1312f / 1920f, 1000f / 1080f), carte.Vue.Libre, "l'accueil ouvert, la vue ne connaît pas sa partie libre");
                Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher(); Assert.That(cabinet.Accueil.Ouvert, Is.False);
                Egal(new Rect(0, 0, 1, 1000f / 1080f), carte.Vue.Libre, "l'accueil fermé, la vue ne reprend pas la largeur");
                Assert.That(camera.transform.position, Is.EqualTo(carte.Vue.Position), "la caméra n'est pas posée sur la vue");
            }
            finally { camera.targetTexture = null; Object.DestroyImmediate(texture); }
        }

        [Test] public void L_accueil_remplace_les_deux_dossiers_et_l_ancien_choix()
        {
            Proposer(); Transform toile = racine.transform.Find("Cabinet");
            var accueil = (RectTransform)toile.Find(AccueilDuPays.TITRE); Assert.That(accueil, Is.Not.Null); Assert.That(accueil.gameObject.activeSelf, Is.True);
            Assert.That(accueil.anchoredPosition, Is.EqualTo(new Vector2(1312, -SocleInterface.HAUT_DES_PANNEAUX))); Assert.That(accueil.sizeDelta, Is.EqualTo(new Vector2(584, 960)));
            foreach (var nom in new[] { "Votre maison", "Territoire conservé" }) Assert.That(toile.Find(nom).gameObject.activeSelf, Is.False, nom + " reste visible sous l'accueil");
            foreach (var ancien in new[] { "Choisir cette maison", "Maison témoin", "Maisons proposées", "Consultez une maison avant de vous engager." })
                Assert.That(toile.GetComponentsInChildren<Transform>(true).Where(t => t.name == ancien), Is.Empty, "l'ancien choix reste : " + ancien);
            Assert.That(System.IO.File.ReadAllText("Assets/Interface/CabinetDeCarte.cs"), Does.Not.Contain("PassageALaCapitale").And.Not.Contain("SiegeLu"));
        }

        // Chaque commande du cabinet déclare sa phrase, et le cabinet la montre au survol.
        [Test] public void ChaqueCommandeDuCabinetDitCeQuElleFait()
        {
            Proposer(); Transform toile = racine.transform.Find("Cabinet"); Button[] boutons = toile.GetComponentsInChildren<Button>(true);
            var attendues = new[] { "Ralentir", "Pause / Reprendre", "Accélérer", AccueilDuPays.COMMENCER, "Despotat témoin", "Prélèvement", "Ouvrir le grenier", "Préparer", "Confirmer l’ordre",
                "Annuler / Retour", "Annuler / Retour", "Menu", "Revenir au jeu", "Politique", "Population", "Autres maisons", "Plan du bourg", "Fermer", "Chantiers",
                "Tracer une rue", "Relire le tracé", "Confirmer la rue", "Terres et comptes", "Fermer", "Fermer", "Fermer", "Votre maison", CabinetDeCarte.CAPITALE, "Fermer", "Fermer" };
            Assert.That(attendues.Length == 30 && attendues.Distinct().Count() == 24, Is.True);
            foreach (var nom in attendues.GroupBy(n => n)) Assert.That(boutons.Count(b => b.name == nom.Key), Is.GreaterThanOrEqualTo(nom.Count()), "commande absente du cabinet : " + nom.Key);
            Assert.That(boutons.Length, Is.GreaterThanOrEqualTo(30));
            foreach (var fermer in boutons.Where(b => b.name == "Fermer")) Assert.That(SocleInterfaceTests.CroixDe((RectTransform)fermer.transform.parent), Is.SameAs(fermer), "« Fermer » de « " + fermer.transform.parent.name + " » n'est pas la croix du socle");
            string[] sans = CabinetDeCarte.CommandesSansPhrase(toile); Assert.That(sans, Is.Empty, "commandes sans phrase : " + string.Join(", ", sans));
            Assert.That(boutons.Single(b => b.name == "Confirmer l’ordre").GetComponent<Infobulle>().Phrase, Is.EqualTo("Envoie l'ordre préparé au monde ; il l'applique au jour suivant."));
            SocleInterface.Commande(toile, "Témoin sans phrase", 0, 0, null); Assert.That(CabinetDeCarte.CommandesSansPhrase(toile), Is.EqualTo(new[] { "Témoin sans phrase" }));
            SocleInterface.Commande(toile, "Témoin muet", 0, 0, null, true, "Témoin muet"); Assert.That(CabinetDeCarte.CommandesSansPhrase(toile), Is.EqualTo(new[] { "Témoin sans phrase", "Témoin muet" }));
            var vide = new GameObject("Toile vide"); try { Assert.Throws<ArgumentException>(() => CabinetDeCarte.CommandesSansPhrase(vide.transform)); } finally { Object.DestroyImmediate(vide); }
        }
        [Test] public void LeCabinetMontreLaPhraseDuBoutonSurvole()
        {
            Proposer(); Transform toile = racine.transform.Find("Cabinet"); Canvas canvas = toile.GetComponent<Canvas>(); Canvas.ForceUpdateCanvases(); // la toile prend l'écran, comme dans SocleInterfaceTests
            Button[] actifs = toile.GetComponentsInChildren<Button>().Where(b => b.gameObject.activeInHierarchy).ToArray(); var coins = new Vector3[4];
            foreach (var nom in new[] { "Ralentir", "Pause / Reprendre", "Accélérer", "Menu", "Terres et comptes", "Despotat témoin", AccueilDuPays.COMMENCER, "Politique", "Population", "Autres maisons" })
                Assert.That(actifs.Any(b => b.name == nom), Is.True, "commande active absente : " + nom);
            RectTransform[] Feuillets() => toile.GetComponentsInChildren<RectTransform>().Where(t => t.name == "Infobulle").ToArray();
            Vector2 Centre(Button b) { ((RectTransform)b.transform).GetWorldCorners(coins); return RectTransformUtility.WorldToScreenPoint(null, (coins[0] + coins[2]) / 2); }
            void Survoler(Button b, Vector2 point) => UnityEngine.EventSystems.ExecuteEvents.Execute(b.gameObject, new UnityEngine.EventSystems.PointerEventData(null) { position = point }, UnityEngine.EventSystems.ExecuteEvents.pointerEnterHandler);
            foreach (var bouton in actifs)
            {
                Vector2 point = Centre(bouton); Survoler(bouton, point); RectTransform[] feuillets = Feuillets();
                Assert.That(feuillets.Length, Is.EqualTo(1), bouton.name + " ne montre pas un seul feuillet");
                Assert.That(feuillets[0].GetComponentInChildren<Text>().text, Is.EqualTo(bouton.GetComponent<Infobulle>().Phrase), bouton.name);
                feuillets[0].GetWorldCorners(coins); Rect ecran = canvas.pixelRect;
                foreach (var c in coins.Select(c => RectTransformUtility.WorldToScreenPoint(null, c)))
                    Assert.That(c.x >= ecran.xMin - .5f && c.x <= ecran.xMax + .5f && c.y >= ecran.yMin - .5f && c.y <= ecran.yMax + .5f, Is.True, bouton.name + " : coin " + c + " hors de " + ecran);
                UnityEngine.EventSystems.ExecuteEvents.Execute(bouton.gameObject, new UnityEngine.EventSystems.PointerEventData(null) { position = point }, UnityEngine.EventSystems.ExecuteEvents.pointerExitHandler);
                Assert.That(Feuillets(), Is.Empty, bouton.name + " : le feuillet reste après la sortie");
            }
            Assert.That(racine.GetComponentsInChildren<Canvas>(true).Length, Is.EqualTo(1));
            Assert.That(toile.Find("Infobulle").GetComponentsInChildren<Graphic>(true).Where(g => g.raycastTarget).Select(g => g.name), Is.Empty);
            Button muet = actifs.Single(b => b.name == "Menu"); Object.DestroyImmediate(muet.GetComponent<Infobulle>());
            Survoler(muet, Centre(muet)); Assert.That(Feuillets(), Is.Empty, "un bouton sans Infobulle montre un feuillet");
        }
        // L'infobulle d'un lieu dit d'abord son pays, puis le lieu, sa province et son seigneur, et n'efface pas la phrase d'un bouton.
        static DocumentDuMonde DocTerre(long cell, string nom, int tick = 8, int jour = 9) => new DocumentDuMonde("{\"tick\":" + tick + ",\"cell_id\":" + cell + ",\"date\":{\"annee\":1400,\"jour_de_l_annee\":" + jour + "},\"population\":12345,\"noms\":{\"maisons\":{\"grande-60\":{\"nom\":\"Wittelsbach-Straubing\",\"prenom_chef\":null,\"sorte\":\"grande maison\"}}},\"lieux\":[{\"rang\":0,\"nom\":\"" + nom + "\",\"population\":12000,\"surface_km2\":12,\"maitre\":\"grande-60\",\"stocks\":{\"nourriture\":1234.5},\"flux_30j\":null}]}");
        static async System.Threading.Tasks.Task Fin(LectureDossier lecture) { for (int i = 0; i < 40 && lecture.EnCours; i++) await System.Threading.Tasks.Task.Yield(); Assert.That(lecture.EnCours, Is.False, lecture.Cle); }
        async System.Threading.Tasks.Task<(InfobulleDeTerre bulle, CelluleDeCarte terre)> Montrer20()
        {
            var bulle = racine.GetComponent<InfobulleDeTerre>(); bulle.automatique = true; var terre = Terre(20, "Bourg témoin"); bulle.Terres = DossierTerritoireTests.Terres;
            var porte = new System.Threading.Tasks.TaskCompletionSource<DocumentDuMonde>(); bulle.Lecture = new LectureDossier(_ => porte.Task);
            bulle.Pas(O, terre, 0); porte.SetResult(DocTerre(20, "Bourg témoin")); await Fin(bulle.Lecture); bulle.Pas(O, terre, 0.5);
            Assert.That(bulle.TexteAffiche, Does.StartWith("Hainaut · ")); return (bulle, terre);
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
            Assert.That(bulle.TexteAffiche, Does.StartWith(DossierTerritoire.PAYS_EN_LECTURE + "\nBourg témoin : "), "le lieu attend les terres");
            // Les terres lues : le pays du lieu passe devant, le seigneur local vient en dernier.
            bulle.Terres = DossierTerritoireTests.Terres; bulle.Pas(O, t20, 0.6);
            string attendu = "Hainaut · Saint-Empire · " + TexteDuMonde.Nombre(250000) + " habitants\nBourg témoin : " + TexteDuMonde.Nombre(12000)
                + " habitants dans ce lieu\nProvince de Bourg témoin · " + TexteDuMonde.Nombre(12345) + " habitants\nSeigneur : maison Wittelsbach-Straubing";
            Assert.That(bulle.TexteAffiche, Is.EqualTo(attendu)); Assert.That(bulle.TexteAffiche, Does.Not.Contain("jour 9").And.Not.Contain("Maison").And.Not.Contain("dans le territoire"));
            var toile = racine.transform.Find("Cabinet"); var feuillets = toile.GetComponentsInChildren<RectTransform>().Where(t => t.name == "Infobulle").ToArray();
            Assert.That(feuillets.Length, Is.EqualTo(1)); Assert.That(feuillets[0].GetComponentInChildren<Text>().text, Is.EqualTo(attendu));
            int n = chemins.Count; bulle.Pas(O, t20, 1); Assert.That(chemins, Has.Count.EqualTo(n)); bulle.Pas(O, t20, 2.3); Assert.That(chemins, Is.EqualTo(new[] { "/lieu?cell=10", "/lieu?cell=20", "/lieu?cell=20" }));
        }
        // Le lieu survolé, pas sa terre : dans la terre partagée de Pampelune, le lieu castillan dit la Castille ; une terre sans pays dit qu'on ne la joue pas.
        [Test] public void LInfobulleParleAuGrainDuLieu()
        {
            var terres = DossierTerritoireTests.Terres(); var pampelune = DossierTerritoireTests.Lieu(DossierTerritoireTests.PAMPELUNE, "Pampelune");
            Assert.That(InfobulleDeTerre.Decrire(null, pampelune, terres, DossierTerritoireTests.PAMPELUNE, 2), Does.StartWith("Castille · ").And.Contain("\nHameau témoin : ").And.Contain("\nProvince de Pampelune · partagée : Navarre et Castille · ").And.EndWith(DossierTerritoire.SEIGNEUR_LOCAL));
            Assert.That(InfobulleDeTerre.Decrire(null, pampelune, terres, DossierTerritoireTests.PAMPELUNE, 0), Does.StartWith("Navarre · ").And.EndWith("Seigneur : maison Wittelsbach-Straubing"));
            Assert.That(InfobulleDeTerre.Decrire(null, DossierTerritoireTests.Lieu(DossierTerritoireTests.BORDEAUX, "Bordeaux"), terres, DossierTerritoireTests.BORDEAUX, 0), Does.StartWith("Guyenne · vassal d'Angleterre · "));
            Assert.That(InfobulleDeTerre.Decrire(null, DossierTerritoireTests.Lieu(DossierTerritoireTests.AVIGNON, "Avignon"), terres, DossierTerritoireTests.AVIGNON, 0), Does.StartWith("États de l'Église · ").And.Not.Contain("vassal"));
            Assert.That(InfobulleDeTerre.Decrire(null, DossierTerritoireTests.Lieu(DossierTerritoireTests.SANS_PAYS, "Bourg libre"), terres, DossierTerritoireTests.SANS_PAYS, 0), Does.StartWith(DossierTerritoire.SANS_ETAT + " · " + DossierTerritoire.AUCUN_PAYS + " · " + DossierTerritoire.ON_NE_LA_JOUE_PAS + "\n"));
            Assert.That(InfobulleDeTerre.Decrire(null, DossierTerritoireTests.Lieu(DossierTerritoireTests.DESERT, "Le Souf"), terres, DossierTerritoireTests.DESERT, 0), Does.StartWith("Terre sans État · Tribus du désert · on ne la joue pas\n"));
            // Le rang survolé passe à l'infobulle, qui se récrit quand il change sans changer de terre.
            var bulle = racine.GetComponent<InfobulleDeTerre>(); bulle.automatique = true; bulle.Terres = () => terres;
            bulle.Lecture = new LectureDossier(_ => System.Threading.Tasks.Task.FromResult(pampelune)); var terre = Terre(DossierTerritoireTests.PAMPELUNE, "Pampelune");
            var ici = new Vector2(620, 300); // à droite de l'écran de test : le feuillet du lieu, plus large, se pose à sa gauche
            bulle.Pas(ici, terre, 0, 2); for (int i = 0; i < 40 && bulle.Lecture.EnCours; i++) System.Threading.Thread.Sleep(5); bulle.Pas(ici, terre, 0.1, 2);
            Assert.That(bulle.TexteAffiche, Does.StartWith("Castille · ")); bulle.Pas(ici, terre, 0.2, 0); Assert.That(bulle.TexteAffiche, Does.StartWith("Navarre · "));
        }
        [Test] public async System.Threading.Tasks.Task LInfobulleDeLaTerreLaisseLaPhraseDUnBouton()
        {
            var (bulle, terre) = await Montrer20(); Transform toile = racine.transform.Find("Cabinet"); Canvas.ForceUpdateCanvases();
            Button bouton = toile.GetComponentsInChildren<Button>().Single(b => b.name == "Pause / Reprendre"); var coins = new Vector3[4]; ((RectTransform)bouton.transform).GetWorldCorners(coins);
            Vector2 centre = RectTransformUtility.WorldToScreenPoint(null, (coins[0] + coins[2]) / 2); string phrase = bouton.GetComponent<Infobulle>().Phrase;
            UnityEngine.EventSystems.ExecuteEvents.Execute(bouton.gameObject, new UnityEngine.EventSystems.PointerEventData(null) { position = centre }, UnityEngine.EventSystems.ExecuteEvents.pointerEnterHandler);
            bulle.Pas(centre, null, 1); RectTransform feuillet = toile.GetComponentsInChildren<RectTransform>().Single(t => t.name == "Infobulle");
            Assert.That(feuillet.gameObject.activeInHierarchy && feuillet.GetComponentInChildren<Text>().text == phrase && bulle.TexteAffiche == null, Is.True, feuillet.GetComponentInChildren<Text>().text);
            UnityEngine.EventSystems.ExecuteEvents.Execute(bouton.gameObject, new UnityEngine.EventSystems.PointerEventData(null) { position = centre }, UnityEngine.EventSystems.ExecuteEvents.pointerExitHandler);
            Assert.That(toile.GetComponentsInChildren<RectTransform>().Any(t => t.name == "Infobulle"), Is.False);
            bulle.Pas(O, terre, 1); Assert.That(bulle.TexteAffiche, Does.StartWith("Hainaut · ")); bulle.Pas(O, null, 1);
            Assert.That(toile.GetComponentsInChildren<RectTransform>().Any(t => t.name == "Infobulle"), Is.False); Assert.That(racine.GetComponentsInChildren<Canvas>().Length, Is.EqualTo(1));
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
        // La bande des modes et sa légende, posées sur la carte en bas de l'écran, ne passent sous aucun panneau.
        static Rect Zone(RectTransform t, float k) // en unités d'écran, origine en haut à gauche, pour une toile de 1920 × k de large
        {
            Assert.That(t.anchorMin, Is.EqualTo(t.anchorMax), t.name + " : ancres étirées"); float x = t.anchorMin.x * 1920 + t.anchoredPosition.x - t.pivot.x * t.sizeDelta.x;
            return new Rect(x * k, ((1 - t.anchorMin.y) * 1080 - t.anchoredPosition.y - (1 - t.pivot.y) * t.sizeDelta.y) * k, t.sizeDelta.x * k, t.sizeDelta.y * k);
        }
        static string Recouvert(Transform toile, Rect zone, float k) => toile.Cast<Transform>().Where(e => e.GetComponent<Image>() is Image i && i.raycastTarget
            && !new[] { "Infobulle", CalquesCarte.BANDE, CalquesCarte.LEGENDE }.Contains(e.name)).FirstOrDefault(e => zone.Overlaps(Zone((RectTransform)e, k)))?.name;
        [Test] public void La_bande_des_modes_et_sa_legende_restent_a_leur_place()
        {
            Transform toile = racine.transform.Find("Cabinet"); var bande = (RectTransform)toile.Find(CalquesCarte.BANDE); var fond = (RectTransform)toile.Find(CalquesCarte.LEGENDE);
            var cinq = (ModeDeCarte[])Enum.GetValues(typeof(ModeDeCarte)); string[] noms = cinq.Select(m => m.ToString()).ToArray();
            foreach (var mode in cinq)
            {
                var bouton = bande.Find(mode.ToString())?.GetComponent<Button>(); Assert.That(bouton, Is.Not.Null, mode.ToString()); string phrase = bouton.GetComponent<Infobulle>()?.Phrase;
                Assert.That(phrase, Is.EqualTo(CalquesCarte.PhraseDuMode(mode)).And.StartWith(mode + " : ").And.Not.EqualTo(mode.ToString()), mode + " : phrase « " + phrase + " »");
                // Réduit à son icône : 56 × 44, aucun texte montré, l'image de la planche ou, faute d'elle, le signe gravé.
                string motif = EmblemeCommande.Motif(mode.ToString()); Transform icone = bouton.transform.Find(CalquesCarte.ICONE + motif), signe = bouton.transform.Find("Repère " + motif);
                Assert.That(((RectTransform)bouton.transform).sizeDelta, Is.EqualTo(new Vector2(CalquesCarte.LARGEUR_D_UN_MODE, SocleInterface.HauteurCommande)), mode.ToString());
                Assert.That(bouton.GetComponentsInChildren<Text>(false), Is.Empty, mode + " écrit encore son nom");
                Assert.That(icone != null && icone.gameObject.activeSelf || signe != null && signe.gameObject.activeSelf, Is.True, mode + " sans icône");
                bool livree = Resources.Load<Texture2D>(CalquesCarte.Planche(mode)) != null;
                Assert.That(livree ? icone != null && icone.gameObject.activeSelf && !signe.gameObject.activeSelf : icone == null, Is.True, mode + " : la planche " + (livree ? "livrée n'est pas montrée" : "absente est montrée"));
            }
            Assert.That(Zone(bande, 1).center.x, Is.EqualTo(Zone(fond, 1).center.x).Within(.5f), "la bande n'est pas centrée sous la légende");
            Assert.That(toile.Find("Parcourir le monde"), Is.Null, "le panneau « Parcourir le monde » est encore posé");
            Button[] modes = toile.GetComponentsInChildren<Button>(true).Where(b => noms.Contains(b.name) && b.transform.parent == bande).ToArray();
            Assert.That(modes.Length == 5 && modes.Select(b => b.name).Distinct().Count() == 5 && bande.childCount == 5, Is.True, string.Join(", ", modes.Select(b => b.transform.parent.name + "/" + b.name)));
            Assert.That(bande.Cast<Transform>().All(b => b.name != "Puissances" && b.name != "Habitants" && b.name != "Flux"), Is.True, "un bouton d'hier reste dans la bande");
            var calques = racine.GetComponent<CalquesCarte>();
            var servis = new LieuxLus(364, new DateDuMonde(1400, 365), 2, new[] { new CelluleServie(10, new[] { new LieuServi(0, 1, 7400, 0) }), new CelluleServie(20, new[] { new LieuServi(0, 275000, 900, 12345), new LieuServi(1, 3, 28000, -40) }) });
            var terres = new TerresDeLaCarte(364, new DateDuMonde(1400, 365), new[] { new PaysDeLaCarte("pays-a", "Avalon") }, new[] { new TerreLue(10, "m10", "pays-a") });
            var guerres = new GuerresLues(364, new DateDuMonde(1400, 365), new[] { new GuerreLue(1, "m10", "m20", 3) }, new[] { new ArmeeLue(0, "m10", 10, 0, 1200, 500, 10, null, new long[0], new PointCarte(0, 0), new PointCarte[0]) }, new PriseLue[0], 0);
            var carteLue = new CarteLue(2, new[] { new CelluleDeCarte(10, new PolygoneDeCarte[0], null, null, new VilleDeCarte[0], "marais", 7400), new CelluleDeCarte(20, new PolygoneDeCarte[0], null, null, new VilleDeCarte[0], null, 28900) });
            foreach (var mode in cinq)
            {
                var lecture = new LectureDuMode(mode, servis, carteLue, terres, guerres); string texte = lecture.Legende;
                string detail = lecture.Detail; Assert.That(lecture.Echelle, Is.Not.Null, mode + " sans échelle"); calques.Legender(lecture.Echelle, detail);
                foreach (var etiquette in calques.EtiquettesDeLEchelle) foreach (float echelle in new[] { 1f, 2f / 3f }) Assert.That(CalquesCarte.Lignes(etiquette, etiquette.text, echelle), Is.EqualTo(1), mode + " : « " + etiquette.text + " » à l'échelle " + echelle);
                Assert.That(calques.Legende.text == texte && fond.GetComponent<Infobulle>().Phrase == texte + "\n" + detail && calques.Echelle.transform.parent == fond && calques.Echelle.gameObject.activeSelf, Is.True, mode.ToString());
                Assert.That(Zone(fond, 1).yMax, Is.EqualTo(1004f).Within(.01f), mode + " : le bas de la légende");
                foreach (var (largeur, hauteur) in new[] { (1920f, 1080f), (1280f, 720f) }) foreach (var zone in new[] { bande, fond })
                {
                    Rect r = Zone(zone, largeur / 1920); string sous = Recouvert(toile, r, largeur / 1920); Assert.That(sous, Is.Null, zone.name + " recouvre « " + sous + " » en " + largeur + " × " + hauteur + " (" + mode + ")");
                    Assert.That(r.xMin >= 0 && r.yMin >= 0 && r.xMax <= largeur && r.yMax <= hauteur, Is.True, zone.name + " " + r + " hors de l'écran en " + largeur + " × " + hauteur);
                }
            }
            Assert.That(fond.GetComponent<Image>().raycastTarget && bande.parent == toile && fond.parent == toile, Is.True);
            Assert.That(new Rect(24, 872, 1238, 184).Overlaps(Zone(bande, 1)), Is.True, "contre-épreuve : un guide de 1238 de large recouvre la bande");
            Assert.That(Recouvert(toile, new Rect(16, 104, 1100, 160), 1), Is.Not.Null, "contre-épreuve : l'ancienne légende des lieux recouvre un feuillet");
            var etat = racine.GetComponentsInChildren<Text>(true).Single(t => t.name == CabinetDeCarte.ETAT); Assert.That(etat.text, Is.EqualTo("La carte se prépare…")); Assert.That(etat.preferredWidth, Is.LessThanOrEqualTo(600f));
            foreach (var (largeur, hauteur) in new[] { (1920f, 1080f), (1280f, 720f) }) { float k = largeur / 1920; Rect r = Zone(etat.rectTransform, k);
                Assert.That(r.xMin >= 0 && r.yMin >= 0 && r.xMax <= largeur && r.yMax <= hauteur && !r.Overlaps(Zone(bande, k)) && !r.Overlaps(Zone(fond, k)), Is.True, "l'état " + r + " hors de l'écran, ou sur la bande, en " + largeur + " × " + hauteur); }
        }
        // Le mode en cours est enfoncé, et lui seul ; le choisir ne bouge ni la vue, ni la caméra, ni la terre gardée.
        [Test] public void Le_mode_en_cours_est_enfonce_et_en_changer_ne_bouge_ni_la_vue_ni_la_terre_gardee()
        {
            Preparer(); Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher(); var sept = Terre(7, "Ville test"); cabinet.Garder(sept); cabinet.Afficher();
            var calques = racine.GetComponent<CalquesCarte>(); var cinq = (ModeDeCarte[])Enum.GetValues(typeof(ModeDeCarte));
            ModeDeCarte[] Enfonces() => cinq.Where(calques.Enfonce).ToArray();
            Assert.That(Enfonces(), Is.EqualTo(new[] { ModeDeCarte.Politique }), "le cabinet ne s'ouvre pas sur la carte politique enfoncée");
            Vector2 centre = carte.Vue.Centre; float demi = carte.Vue.Demi; Vector3 place = camera.transform.position;
            foreach (var mode in new[] { ModeDeCarte.Relief, ModeDeCarte.Guerres, ModeDeCarte.Vivres, ModeDeCarte.Population, ModeDeCarte.Politique, ModeDeCarte.Vivres })
            {
                var bouton = calques.BoutonDu(mode); bouton.onClick.Invoke(); Peindre(calques); cabinet.Afficher();
                Assert.That(calques.Mode, Is.EqualTo(mode)); Assert.That(Enfonces(), Is.EqualTo(new[] { mode }), "un seul bouton enfoncé, celui du mode cliqué");
                var filets = bouton.transform.Find(CalquesCarte.TRAIT)?.GetComponentsInChildren<Image>(false) ?? new Image[0];
                Assert.That(filets.Length == 4 && filets.All(f => f.color == SocleInterface.Couleur("or-vieilli") && !f.raycastTarget && Mathf.Min(f.rectTransform.rect.width, f.rectTransform.rect.height) == CalquesCarte.TRAIT_ENFONCE), Is.True, mode + " : sans cadre d'or vieilli de quatre pixels");
                foreach (var autre in cinq.Where(m => m != mode)) Assert.That(calques.BoutonDu(autre).transform.Find(CalquesCarte.TRAIT).gameObject.activeSelf, Is.False, autre + " garde son cadre");
                Assert.That(bouton.colors.normalColor, Is.EqualTo(SocleInterface.Couleur("fond")), mode + " : sa matière n'est pas pressée");
                foreach (var autre in cinq.Where(m => m != mode)) Assert.That(calques.BoutonDu(autre).colors.normalColor, Is.EqualTo(SocleInterface.Couleur("secondaire")), autre + " reste pressé");
                Assert.That((carte.Vue.Centre, carte.Vue.Demi, camera.transform.position, cabinet.Retenue), Is.EqualTo((centre, demi, place, sept)), mode + " a bougé la vue ou lâché la terre gardée");
            }
            // Contre-épreuve : un geste de la vue la change bien, et la caméra la suit.
            carte.Vue.Centrer(centre + new Vector2(40, -30), demi / 2); cabinet.Afficher();
            Assert.That(carte.Vue.Centre == centre || carte.Vue.Demi == demi, Is.False, "échantillon vide : la vue ne bouge pas");
        }
        [Test] public void Changer_de_mode_ne_touche_ni_l_horloge_ni_les_lectures()
        {
            // La lecture du monde attend la porte : la contre-épreuve voit la partie occupée, quel que soit le fil qui reprend la tâche.
            using var porte = new System.Threading.ManualResetEventSlim(false);
            int appels = 0; partie = new LecturePartie(() => { appels++; porte.Wait(5000); return Lecture<MondeAvecMaisonLu>.Absent("lecture témoin"); }, _ => { appels++; return null; }, () => { appels++; return null; }, _ => { appels++; return null; }); cabinet.Partie = partie;
            var monde = Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(1, new DateDuMonde(1400, 1), 0, new CelluleDuMonde[0]), null)); Poser(partie, "Monde", monde);
            var horlogeDeCarte = racine.GetComponent<HorlogeDeCarte>(); var lue = new HorlogeLue(7, new DateDuMonde(1400, 8), 2); Poser(horlogeDeCarte, "Lue", lue);
            var calques = racine.GetComponent<CalquesCarte>(); Transform bande = racine.transform.Find("Cabinet/" + CalquesCarte.BANDE);
            foreach (var mode in new[] { ModeDeCarte.Vivres, ModeDeCarte.Population, ModeDeCarte.Relief, ModeDeCarte.Guerres, ModeDeCarte.Politique }) { bande.Find(mode.ToString()).GetComponent<Button>().onClick.Invoke(); Assert.That(calques.Mode, Is.EqualTo(mode)); }
            Assert.That(appels == 0 && !partie.Occupee && ReferenceEquals(partie.Monde, monde) && !horlogeDeCarte.RequeteEnVol && ReferenceEquals(horlogeDeCarte.Lue, lue), Is.True, appels + " lecture(s), occupée " + partie.Occupee);
            _ = partie.Actualiser(); Assert.That(partie.Occupee, Is.True, "contre-épreuve : une lecture lancée occupe la partie"); porte.Set();
        }
        // « Terres et comptes » et « Autres maisons » sont deux icônes de la barre du haut, chacune avec son motif et sa phrase ; leurs feuillets ne recouvrent jamais la barre.
        static Rect Monde(RectTransform t) { var c = new Vector3[4]; t.GetWorldCorners(c); return Rect.MinMaxRect(c.Min(v => v.x), c.Min(v => v.y), c.Max(v => v.x), c.Max(v => v.y)); }
        [Test] public void Chaque_icone_de_la_barre_a_sa_phrase_et_son_motif()
        {
            Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher(); // l'accueil fermé : « Votre maison » peut s'ouvrir
            Transform toile = racine.transform.Find("Cabinet"), conteneur = toile.Find("FORGE · Le cabinet/" + CabinetDeCarte.DOSSIERS); Assert.That(conteneur, Is.Not.Null, "dossiers de la barre introuvables");
            Button[] icones = conteneur.GetComponentsInChildren<Button>(true).OrderBy(b => ((RectTransform)b.transform).anchoredPosition.x).ToArray();
            Assert.That(icones.Select(b => b.name), Is.EqualTo(new[] { "Votre maison", "Terres et comptes", "Autres maisons" }));
            Assert.That(icones.Select(b => ((RectTransform)b.transform).anchoredPosition.x), Is.EqualTo(new[] { 0f, CabinetDeCarte.PAS_DES_ICONES, 2 * CabinetDeCarte.PAS_DES_ICONES }), "les icônes ne sont pas au pas de la barre");
            Assert.That(((RectTransform)conteneur).sizeDelta.x, Is.EqualTo(2 * CabinetDeCarte.PAS_DES_ICONES + 56), "les dossiers ne tiennent pas leurs trois icônes");
            string[] titres = { "Votre maison", "Terres et comptes", "Les autres maisons" }, motifs = { "ecu", "coffre", "maisons" };
            for (int i = 0; i < 3; i++)
            {
                Button icone = icones[i]; string phrase = icone.GetComponent<Infobulle>()?.Phrase;
                Assert.That(((RectTransform)icone.transform).sizeDelta, Is.EqualTo(new Vector2(56, 44)), icone.name);
                Assert.That(icone.GetComponentsInChildren<Text>().Select(t => t.text), Is.Empty, icone.name + " écrit encore son nom");
                Assert.That(icone.transform.Find("Repère " + motifs[i]) != null && icone.transform.Find("Repère livre") == null, Is.True, icone.name + " : motif absent, ou livre du Menu");
                Assert.That(!string.IsNullOrWhiteSpace(phrase) && phrase != icone.name && icones.Where(b => b != icone).All(b => b.GetComponent<Infobulle>()?.Phrase != phrase) && phrase.StartsWith(titres[i] + " : ", StringComparison.Ordinal), Is.True, icone.name + " : « " + phrase + " »");
                var feuillet = toile.Cast<Transform>().Single(t => t.name == titres[i] && t.Find("Filet") != null).gameObject;
                Assert.That(feuillet.activeSelf, Is.False, titres[i] + " ouvert d'avance"); icone.onClick.Invoke(); Assert.That(feuillet.activeSelf, Is.True, titres[i] + " reste fermé au clic");
                icone.onClick.Invoke(); Assert.That(feuillet.activeSelf, Is.False, titres[i] + " reste ouvert au second clic");
            }
            foreach (var nom in new[] { "Votre maison", "Terres et comptes", "Autres maisons" }) { Assert.That(toile.GetComponentsInChildren<Button>(true).Count(b => b.name == nom), Is.EqualTo(1), nom + " : un seul bouton dans la toile");
                Assert.That(toile.Find("Parcourir le monde"), Is.Null, "le panneau « Parcourir le monde » est encore posé");
                Assert.That(toile.GetComponentsInChildren<Button>(true).Where(b => b.name == nom).All(b => b.transform.parent == conteneur), Is.True, nom + " hors des dossiers de la barre"); }
            Assert.Throws<ArgumentException>(() => EmblemeCommande.Icone(conteneur, "Sans motif", 0, null, "témoin"));
        }
        [Test] public void Aucun_dossier_ne_recouvre_la_barre()
        {
            Proposer(); Transform toile = racine.transform.Find("Cabinet"); var bandeau = (RectTransform)toile.Find("FORGE · Le cabinet"); var conteneur = (RectTransform)bandeau.Find(CabinetDeCarte.DOSSIERS);
            foreach (var icone in conteneur.GetComponentsInChildren<Button>()) icone.onClick.Invoke();
            Button Commande(string nom) => toile.GetComponentsInChildren<Button>(true).Single(b => b.name == nom); Commande("Menu").onClick.Invoke(); Canvas.ForceUpdateCanvases();
            Assert.That(racine.GetComponent<MenuCabinet>().Ouvert && new[] { "Terres et comptes", "Les autres maisons" }.All(n => toile.Cast<Transform>().Any(t => t.name == n && t.gameObject.activeSelf && t.GetComponentInChildren<ScrollRect>(true) != null)), Is.True, "les deux feuillets et le menu doivent être ouverts");
            Rect barre = Monde(bandeau), reduite = Rect.MinMaxRect(barre.xMin + .5f, barre.yMin + .5f, barre.xMax - .5f, barre.yMax - .5f);
            var panneaux = toile.Cast<Transform>().Where(t => t != bandeau && t.Find("Filet") != null).Cast<RectTransform>().ToArray();
            Assert.That(panneaux.Select(p => p.name), Is.SupersetOf(new[] { "Terres et comptes", "Les autres maisons", "Menu du cabinet", "Plan du bourg", "Votre maison", "Territoire conservé" }));
            Assert.That(panneaux.Select(p => p.name), Has.None.EqualTo("Parcourir le monde"), "le panneau « Parcourir le monde » est encore posé");
            foreach (var p in panneaux) Assert.That(Monde(p).Overlaps(reduite), Is.False, "« " + p.name + " » recouvre la barre : " + Monde(p) + " sur " + barre);
            Rect icones = Monde(conteneur); var c = new Vector3[4]; conteneur.GetWorldCorners(c); var cadre = (RectTransform)toile;
            float bas = c.Max(v => cadre.rect.yMax - cadre.InverseTransformPoint(v).y);
            Assert.That(barre.Contains(icones.min) && barre.Contains(icones.max), Is.True, "les icônes " + icones + " (bas " + bas + ") sortent du bandeau " + barre);
            foreach (string nom in new[] { "Menu", BoutonDeLaVille.NOM, "Ralentir", CabinetDeCarte.TEMPS, "Accélérer" })
                Assert.That(icones.Overlaps(Monde((RectTransform)Commande(nom).transform)), Is.False, "les icônes " + icones + " recouvrent « " + nom + " »");
        }
        // Le panneau « Parcourir le monde » quitte le bas de la carte ; ses commandes restent à leur place, son aide passe au Menu, l'état de la carte au centre de sa vue.
        [Test] public void Aucun_panneau_Parcourir_le_monde_ne_reste()
        {
            const string NOM = "Parcourir le monde"; Transform toile = racine.transform.Find("Cabinet");
            Transform[] Restes() => racine.GetComponentsInChildren<Transform>(true).Where(t => t.name == NOM || t.TryGetComponent<Text>(out var texte) && texte.text.Contains(NOM)).ToArray();
            Assert.That(Restes().Select(t => t.name), Is.Empty);
            Assert.That(System.IO.File.ReadAllText("Assets/Interface/CabinetDeCarte.cs"), Does.Not.Contain(NOM));
            Button[] boutons = toile.GetComponentsInChildren<Button>(true);
            Button Seul(string nom) { Button[] trouves = boutons.Where(b => b.name == nom).ToArray(); Assert.That(trouves, Has.Length.EqualTo(1), nom + " : un seul bouton dans la toile"); return trouves[0]; }
            Transform bande = toile.Find(CalquesCarte.BANDE), conteneur = toile.Find("FORGE · Le cabinet/" + CabinetDeCarte.DOSSIERS);
            foreach (var nom in Enum.GetNames(typeof(ModeDeCarte))) Assert.That(Seul(nom).transform.parent, Is.SameAs(bande), nom + " hors de la bande des modes");
            foreach (var nom in new[] { "Terres et comptes", "Autres maisons" }) Assert.That(Seul(nom).transform.parent, Is.SameAs(conteneur), nom + " hors des dossiers de la barre");
            Button menu = Seul("Menu"); Assert.That(menu.transform.parent, Is.SameAs(toile), "le Menu n'est pas un enfant direct de la toile"); Assert.That(menu.GetComponent<Infobulle>().Phrase, Does.EndWith(CabinetDeCarte.AIDE));
            Assert.That(toile.Find(CabinetDeCarte.ETAT)?.GetComponent<Text>(), Is.Not.Null, "l'état de la carte n'est pas un enfant direct de la toile");
            var temoin = SocleInterface.Panneau(toile, NOM, 24, 872, 740, 184); // contre-épreuve : le panneau remis
            try { Assert.That(Restes(), Does.Contain((Transform)temoin), "contre-épreuve : Restes() ne voit pas le panneau remis"); }
            finally { Object.DestroyImmediate(temoin.gameObject); }
            Assert.That(Restes(), Is.Empty);
        }
        [Test] public void L_etat_de_la_carte_parle_au_centre_de_sa_vue()
        {
            var dessinee = racine.GetComponent<CarteDessinee>(); Text etat = racine.transform.Find("Cabinet/" + CabinetDeCarte.ETAT).GetComponent<Text>();
            Poser(dessinee, "CellulesServies", -1); cabinet.Afficher();
            Assert.That(etat.gameObject.activeSelf && etat.text == "La carte se prépare…", Is.True, "carte non servie : « " + etat.text + " »");
            Rect r = Zone(etat.rectTransform, 1); Assert.That(Vector2.Distance(r.center, new Vector2(1920 / 2, 540)), Is.LessThanOrEqualTo(1f), "l'état " + r + " hors du centre de l'écran"); Assert.That(etat.raycastTarget, Is.False); Assert.That(etat.alignment, Is.EqualTo(TextAnchor.MiddleCenter));
            Poser(dessinee, "CellulesServies", 12); cabinet.Afficher(); Assert.That(etat.gameObject.activeSelf, Is.False, "carte servie : l'état reste affiché");
            Poser(dessinee, "CellulesServies", -1); cabinet.Afficher(); Assert.That(etat.gameObject.activeSelf, Is.True, "remise à −1 : l'état ne revient pas");
        }
        // Le feuillet « Le pays » lit la partie du cabinet, et son icône est dans le bandeau, hors des dossiers de la barre.
        [Test] public void Le_feuillet_du_cabinet_lit_la_partie()
        {
            Proposer(); Transform toile = racine.transform.Find("Cabinet");
            toile.GetComponentsInChildren<Button>(true).Single(b => b.name == DossierPays.ICONE).onClick.Invoke();
            var dossier = racine.GetComponent<DossierPays>(); Assert.That(dossier, Is.Not.Null); dossier.Pas(0);
            Assert.That(dossier.TexteAffiche, Is.EqualTo("Choisissez une maison pour lire son pays."));
        }
        [Test] public void L_icone_du_pays_ouvre_son_feuillet_hors_des_dossiers()
        {
            Proposer(); Transform toile = racine.transform.Find("Cabinet"); var bandeau = (RectTransform)toile.Find("FORGE · Le cabinet");
            var conteneur = (RectTransform)bandeau.Find(CabinetDeCarte.PAYS); Assert.That(conteneur, Is.Not.Null, "conteneur du pays introuvable dans le bandeau");
            Assert.That(CabinetDeCarte.PAYS, Is.Not.EqualTo(CabinetDeCarte.DOSSIERS)); Assert.That(conteneur.parent, Is.SameAs(bandeau));
            Assert.That(conteneur.anchoredPosition, Is.EqualTo(new Vector2(12, -8))); Assert.That(conteneur.sizeDelta, Is.EqualTo(new Vector2(56, 64)));
            Button[] boutons = conteneur.GetComponentsInChildren<Button>(true); Assert.That(boutons.Select(b => b.name), Is.EqualTo(new[] { "Le pays" }));
            Button icone = boutons[0]; string phrase = icone.GetComponent<Infobulle>()?.Phrase;
            Assert.That(((RectTransform)icone.transform).sizeDelta, Is.EqualTo(conteneur.sizeDelta), "le bouton du pays n'est pas l'écu entier");
            Assert.That(icone.GetComponentsInChildren<Text>().Select(t => t.text), Is.Empty, "l'icône écrit encore son nom");
            Assert.That(icone.GetComponentsInChildren<RawImage>().Select(i => i.name), Is.EqualTo(new[] { BarreDuPays.ECU }), "le bouton du pays montre autre chose que son écu");
            Assert.That(!string.IsNullOrWhiteSpace(phrase) && phrase != icone.name && phrase.StartsWith("Le pays : ", StringComparison.Ordinal), Is.True, "« " + phrase + " »");
            Assert.That(toile.GetComponentsInChildren<Button>(true).Count(b => b.name == "Le pays"), Is.EqualTo(1), "un seul bouton « Le pays » dans la toile");
            var feuillet = toile.Cast<Transform>().Single(t => t.name == DossierPays.TITRE && t.GetComponentInChildren<ScrollRect>(true) != null).gameObject;
            Assert.That(feuillet.activeSelf, Is.False, "ouvert d'avance"); icone.onClick.Invoke(); Assert.That(feuillet.activeSelf, Is.True, "fermé au clic");
            Canvas.ForceUpdateCanvases(); Rect cadre = Monde(conteneur), barre = Monde(bandeau), reduite = Rect.MinMaxRect(barre.xMin + .5f, barre.yMin + .5f, barre.xMax - .5f, barre.yMax - .5f);
            Assert.That(Monde((RectTransform)feuillet.transform).Overlaps(reduite), Is.False, "le feuillet ouvert recouvre la barre");
            icone.onClick.Invoke(); Assert.That(feuillet.activeSelf, Is.False, "ouvert au second clic");
        }

        // Le panneau des gestes est un enfant du cadre du feuillet « Le pays » ; il s'ouvre et se ferme avec lui, à sa droite, sans toucher un autre panneau.
        static Rect Locale(RectTransform t) // dans son parent, origine en haut à gauche (toutes les ancres sont en haut à gauche)
        {
            Assert.That(t.anchorMin, Is.EqualTo(new Vector2(0, 1)), t.name); Assert.That(t.anchorMax, Is.EqualTo(new Vector2(0, 1)), t.name); Assert.That(t.pivot, Is.EqualTo(new Vector2(0, 1)), t.name);
            return new Rect(t.anchoredPosition.x, -t.anchoredPosition.y, t.sizeDelta.x, t.sizeDelta.y);
        }
        [Test] public void Les_gestes_des_jauges_s_ouvrent_avec_le_feuillet_du_pays()
        {
            Proposer(); Transform toile = racine.transform.Find("Cabinet");
            var gestes = racine.GetComponent<GestesDesJauges>(); Assert.That(gestes, Is.Not.Null, "le cabinet ne porte pas de GestesDesJauges");
            var feuillet = (RectTransform)toile.Cast<Transform>().Single(t => t.name == DossierPays.TITRE && t.GetComponentInChildren<ScrollRect>(true) != null);
            Assert.That(gestes.Panneau.parent, Is.SameAs(feuillet), "le panneau n'est pas dans le cadre du feuillet"); Assert.That(gestes.Panneau.name, Is.EqualTo(GestesDesJauges.TITRE));
            Button icone = toile.GetComponentsInChildren<Button>(true).Single(b => b.name == DossierPays.ICONE);
            Assert.That(gestes.Panneau.gameObject.activeInHierarchy, Is.False, "ouvert d'avance");
            icone.onClick.Invoke(); Canvas.ForceUpdateCanvases(); Assert.That(gestes.Panneau.gameObject.activeInHierarchy, Is.True, "fermé au premier clic");
            icone.onClick.Invoke(); Assert.That(gestes.Panneau.gameObject.activeInHierarchy, Is.False, "ouvert au second clic");
            icone.onClick.Invoke(); Canvas.ForceUpdateCanvases();
            // Rapporté à la toile de 1920 × 1080 : le feuillet est posé en (24, 96), le panneau à 764 de lui.
            Rect page = Locale(gestes.Panneau); page.x += Locale(feuillet).x; page.y += Locale(feuillet).y;
            Assert.That(page.xMin >= 788 && page.xMax <= 1288 && page.yMin >= SocleInterface.HAUT_DES_PANNEAUX && page.yMax <= 736, Is.True, "le panneau " + page + " sort de x 788-1288, y 96-736");
            foreach (string nom in new[] { "Votre maison", "Territoire conservé", "FORGE · Le cabinet" })
                Assert.That(page.Overlaps(Locale((RectTransform)toile.Find(nom))), Is.False, "le panneau recouvre « " + nom + " »");
            var lecture = feuillet.Find("Lecture défilante"); Assert.That(page.Overlaps(new Rect(Locale(feuillet).x + Locale((RectTransform)lecture).x, Locale(feuillet).y + Locale((RectTransform)lecture).y, 692, 620)), Is.False, "le panneau recouvre la lecture du feuillet");
            var contenus = gestes.Panneau.Cast<Transform>().Where(t => (t.GetComponent<Text>() != null || t.GetComponent<Button>() != null) && t.name != "Filet" && t.name != GestesDesJauges.TITRE).Cast<RectTransform>().ToArray();
            Assert.That(contenus.Length, Is.GreaterThanOrEqualTo(8), "état, deux textes, deux gestes, message, retour et confirmer");
            for (int i = 0; i < contenus.Length; i++)
            {
                Rect a = Locale(contenus[i]); Assert.That(a.xMin >= 0 && a.xMax <= 500 && a.yMax <= 640, Is.True, contenus[i].name + " sort du panneau : " + a);
                for (int j = i + 1; j < contenus.Length; j++) Assert.That(a.Overlaps(Locale(contenus[j])), Is.False, contenus[i].name + " recouvre " + contenus[j].name);
            }
            gestes.Pas(); Assert.That(gestes.EtatAffiche, Is.EqualTo("Choisissez une maison pour dépenser ses points."));
            Assert.That(gestes.Panneau.GetComponentsInChildren<Button>(true).Where(b => b.interactable).Select(b => b.name), Is.Empty, "un bouton actif sans maison");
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

        // Les panneaux de la toile ouverts, par leur nom ; le bandeau du haut n'en est pas un.
        static string[] Ouverts(Transform toile) => toile.Cast<Transform>().Where(t => t.name != "FORGE · Le cabinet" && t.Find("Filet") != null && t.gameObject.activeSelf).Select(t => t.name).OrderBy(n => n, StringComparer.Ordinal).ToArray();
        Button IconeDeLaMaison() => racine.transform.Find("Cabinet/FORGE · Le cabinet/" + CabinetDeCarte.DOSSIERS).GetComponentsInChildren<Button>(true).Single(b => b.name == "Votre maison");
        // Hors l'accueil, rien ne s'ouvre sans le clic du joueur : la maison servie ne pose aucun panneau sur la carte (l'encart des
        // premiers gestes, ouvert par « Commencer », mis à part), une terre gardée n'ouvre que sa fiche, l'icône à écu ouvre « Votre maison ».
        [Test] public void Aucun_panneau_ne_s_ouvre_sans_un_clic_hors_l_accueil()
        {
            Proposer(); Transform toile = racine.transform.Find("Cabinet");
            Assert.That(Ouverts(toile), Is.EqualTo(new[] { AccueilDuPays.TITRE }), "à l'ouverture, d'autres panneaux que l'accueil sont ouverts");
            Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher(); cabinet.Afficher();
            Assert.That(cabinet.Accueil.Ouvert, Is.False, "l'accueil reste ouvert sur une maison servie");
            Assert.That(Ouverts(toile).Where(n => n != PremiersGestes.TITRE), Is.Empty, "maison servie, un panneau s'ouvre sans clic");
            cabinet.Garder(Terre(7, "Ville test")); cabinet.Afficher();
            Assert.That(Ouverts(toile).Where(n => n != PremiersGestes.TITRE), Is.EqualTo(new[] { "Territoire conservé" }), "une terre gardée n'ouvre pas sa seule fiche");
            IconeDeLaMaison().onClick.Invoke(); cabinet.Afficher();
            Assert.That(Ouverts(toile).Where(n => n != PremiersGestes.TITRE), Is.EqualTo(new[] { "Votre maison" }), "l'icône n'ouvre pas « Votre maison » à la place de la province");
            IconeDeLaMaison().onClick.Invoke(); cabinet.Afficher(); Assert.That(toile.Find("Votre maison").gameObject.activeSelf, Is.False, "le second clic sur l'icône ne ferme pas « Votre maison »");
            cabinet.Relacher(); cabinet.Afficher(); Assert.That(Ouverts(toile).Where(n => n != PremiersGestes.TITRE), Is.Empty, "la fiche reste ouverte sans terre gardée");
        }

        // Chaque panneau qu'un clic ouvre porte la croix du socle, et la croix le ferme pour de bon : l'image suivante ne le rouvre pas.
        [Test] public void Chaque_panneau_ouvert_a_sa_croix()
        {
            try
            {
                Publier(JOUEUR, new LieuTenu(10, 0)); cabinet.Afficher(); cabinet.Garder(Terre(7, "Ville test")); cabinet.Afficher(); Transform toile = racine.transform.Find("Cabinet");
                var panneaux = toile.Cast<Transform>().Where(t => t.name != "FORGE · Le cabinet" && t.name != AccueilDuPays.TITRE && t.name != "Menu du cabinet" && t.Find("Filet") != null).Cast<RectTransform>().ToArray();
                Assert.That(panneaux.Select(p => p.name), Is.SupersetOf(new[] { "Votre maison", "Territoire conservé", "Plan du bourg", "Terres et comptes", "Les autres maisons", DossierPays.TITRE, DossierGuerre.TITRE, PremiersGestes.TITRE, "Les chantiers du bourg" }));
                foreach (var panneau in panneaux)
                {
                    Button croix = SocleInterfaceTests.CroixDe(panneau); Assert.That(croix, Is.Not.Null, "« " + panneau.name + " » n'a pas sa croix");
                    panneau.gameObject.SetActive(true); croix.onClick.Invoke(); Assert.That(panneau.gameObject.activeSelf, Is.False, "la croix ne ferme pas « " + panneau.name + " »");
                    cabinet.Afficher(); Assert.That(panneau.gameObject.activeSelf, Is.False, "« " + panneau.name + " » se rouvre après sa croix");
                }
                Assert.That(cabinet.Retenue, Is.Null, "la croix de la fiche garde la terre");
            }
            finally { PremiersGestes.OublierLesFermetures(); }
        }

        // « Ma capitale » ramène la vue sur le siège servi de la maison du joueur, où que le joueur l'ait menée ; sans maison, ou
        // sans siège placé, elle ne se montre pas.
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
            Poser(partie, "Monde", MondeDe(null)); cabinet.Afficher();
            Button capitale = racine.GetComponentsInChildren<Button>(true).Single(b => b.name == "Ma capitale");
            Assert.That(capitale.gameObject.activeSelf, Is.False, "« Ma capitale » se montre sans maison");
            Servir(JOUEUR, null); Assert.That(capitale.gameObject.activeSelf, Is.False, "« Ma capitale » se montre pour un siège sans position");
            var siege = new PointCarte(3001000, 1502000); Servir(JOUEUR, siege); Assert.That(capitale.gameObject.activeSelf, Is.True, "« Ma capitale » cachée avec un siège placé");
            string phrase = capitale.GetComponent<Infobulle>()?.Phrase; Assert.That(!string.IsNullOrWhiteSpace(phrase) && phrase != capitale.name, Is.True, "« " + phrase + " »");
            carte.Vue.Centrer(new Vector2(-500, 300), 900); cabinet.Afficher(); Assert.That(carte.Vue.Centre, Is.EqualTo(new Vector2(-500, 300)), "la vue est reprise au joueur sans clic");
            capitale.onClick.Invoke();
            Assert.That(Vector2.Distance(carte.Vue.Centre, Attendu(siege)), Is.LessThan(1e-3f), "la vue ne revient pas sur le siège : " + carte.Vue.Centre);
            Assert.That(carte.Vue.Demi, Is.EqualTo(CabinetDeCarte.DEMI_SUR_LE_SIEGE_KM).Within(1e-3f)); Assert.That(camera.transform.position, Is.EqualTo(carte.Vue.Position), "la caméra n'est pas posée sur la vue");
            var autre = new PointCarte(2999000, 1499000); Servir(B, autre); carte.Vue.Centrer(new Vector2(-500, 300), 900); capitale.onClick.Invoke();
            Assert.That(Vector2.Distance(carte.Vue.Centre, Attendu(autre)), Is.LessThan(1e-3f), "la vue ne suit pas le siège servi de la maison : " + carte.Vue.Centre);
            Assert.That(Vector2.Distance(Attendu(autre), Attendu(siege)), Is.GreaterThan(1f), "contre-épreuve : les deux sièges se confondent");
        }
    }
}
