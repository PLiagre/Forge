using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace Forge.Interface
{
    [DefaultExecutionOrder(100)]
    public sealed class CabinetDeCarte : MonoBehaviour
    {
        public const float SEUIL_CLIC_PX = 6f;
        public const string DOSSIERS = "Dossiers de la barre";
        public const string AIDE ="Clic : choisir une terre · Glisser : déplacer · Molette : zoomer · Échap : fermer";
        public const string PAYS = "Pays de la barre";
        public const string ETAT = "État de la carte";
        // Le nom du bandeau, sa date, la ligne qui dit la pause ou la vitesse, et la commande qui arrête et relance le temps.
        public const string BANDEAU = "FORGE · Le cabinet", DATE = "Date du monde", ALLURE = "Allure du temps", TEMPS = "Pause / Reprendre", CRANS = "Crans de la vitesse";
        public const string EN_PAUSE = "En pause", DATE_ABSENTE = "Date non servie";
        const string INVITATION = "Clic gauche sur une terre pour ouvrir son dossier.";
        public LecturePartie Partie { get; set; }
        public CelluleDeCarte Retenue => retenue;
        public long RangRetenu => rangRetenu;
        // Le nom de l'objet de la fiche de la terre gardée ; son titre écrit est celui de la province.
        public const string TERRITOIRE = "Territoire conservé";
        public AccueilDuPays Accueil => accueil;
        public BoutonDeLaVille Ville => ville;
        public PremiersGestes Gestes => premiersGestes;
        // La demi-hauteur, en km, de la vue posée sur le siège du joueur quand sa maison apparaît : son pays et ses voisins.
        public const float DEMI_SUR_LE_SIEGE_KM = 450f;
        // Le bouton qui ramène la vue sur ce siège ; et le pas des icônes des dossiers de la barre (56 de large, 4 d'écart).
        public const string CAPITALE = "Ma capitale";
        public const float PAS_DES_ICONES = 60f;
        static readonly Rect TOUT_L_ECRAN = new Rect(0, 0, 1, 1);
        Button capitale;
        bool maisonOuverte; // « Votre maison » ouvert par le joueur ; l'accueil le cache tant qu'il est ouvert
        CarteDessinee carte;
        HorlogeDeCarte horloge;
        FicheDeCellule fiche;
        GameObject toile;
        Text date, allure, maison, territoire, etat;
        RawImage pause, reprise; // les deux icônes de « Pause / Reprendre » : une seule se montre
        Image[] crans; // un cran par palier de vitesse, allumés jusqu'à celui que l'horloge sert
        RectTransform bandeau, dossier, lieu;
        AccueilDuPays accueil;
        BoutonDeLaVille ville;
        PremiersGestes premiersGestes;
        string centreSur; // la maison sur le siège de laquelle la vue s'est posée, une fois
        BarreDuPays jauges;
        readonly HashSet<long> terresEclairees = new HashSet<long>(); // les terres de départ que la carte dessine
        string ensembleDesTerres;
        Button[] temps;
        ColorBlock tempsOrdinaire, tempsEngage; // « Pause / Reprendre » sans et avec la matière d'engagement
        CelluleDeCarte retenue; long rangRetenu; // la terre gardée, et le rang du lieu cliqué dans cette terre
        CarteDeLaGuerre laGuerre;
        double prochaineLecture;
        Vector2? depart; bool eloigne;

        void Start() => Construire();
        void Update()
        {
            if (toile == null) return;
            if (!Partie.Occupee && Time.realtimeSinceStartupAsDouble >= prochaineLecture)
            {
                prochaineLecture = Time.realtimeSinceStartupAsDouble + 1;
                _ = Partie.Actualiser();
            }
            var souris = Mouse.current; Vector2 ici = souris?.position.ReadValue() ?? Vector2.zero;
            bool appui = souris?.leftButton.wasPressedThisFrame == true, relache = souris?.leftButton.wasReleasedThisFrame == true, hors = (appui || relache) && HorsCarte(ici);
            if (relache && !hors) fiche.Survoler(ici);
            Noter(ici, appui, relache, hors, relache && !hors ? fiche.Survolee : null, relache && !hors ? RangSous(ici, fiche.Survolee) : 0);
            Afficher();
        }

        public void Construire()
        {
            if (toile != null) return;
            carte = GetComponent<CarteDessinee>(); horloge = GetComponent<HorlogeDeCarte>(); fiche = GetComponent<FicheDeCellule>();
            var prototype = GetComponent<ReperesDeDepart>();
            if (prototype != null) { prototype.enabled = false; prototype.Arreter(); }
            Partie = Partie ?? LecturePartie.Locale(carte.port);
            foreach (var ancien in GetComponentsInChildren<Canvas>()) ancien.gameObject.SetActive(false);
            toile = new GameObject("Cabinet", typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
            toile.transform.SetParent(transform, false);
            toile.GetComponent<Canvas>().renderMode = RenderMode.ScreenSpaceOverlay;
            toile.GetComponent<Canvas>().sortingOrder = 10;
            var echelle = toile.GetComponent<CanvasScaler>();
            echelle.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            echelle.referenceResolution = REFERENCE;
            ConstruireLeBandeau();
            var pays = (RectTransform)bandeau.Find(PAYS); var dossiers = (RectTransform)bandeau.Find(DOSSIERS);
            // « Votre maison » s'ouvre de la première icône des dossiers, et se ferme de sa croix ; l'accueil le cache.
            dossier = SocleInterface.Panneau(toile.transform, "Votre maison", 1312, SocleInterface.HAUT_DES_PANNEAUX, 584, 536);
            SocleInterface.Croix(dossier, () => OuvrirLaMaison(false), "Ferme le panneau de votre maison.");
            EmblemeCommande.Icone(dossiers, "Votre maison", 0, () => OuvrirLaMaison(!maisonOuverte), "Votre maison : ouvre ou ferme le panneau de votre maison : son siège, ses lieux, ses ordres et ses guerres.");
            maison = SocleInterface.Texte(dossier, "Lecture de la partie…", 24, 88, 536);
            gameObject.AddComponent<CommandesMaison>().Initialiser(dossier,
                () => Partie.Monde?.Presente == true ? Partie.Monde.Donnees.MaisonDuJoueur : null,
                LectureDossier.Locale(carte.port), OrdreConfirme.Local(carte.port));
            // La fiche de la terre gardée, sous « Votre maison » ; elle laisse libre le coin d'en bas, où se tient « Ma capitale ».
            // Sa croix relâche la terre, comme Échap.
            // L'objet garde son nom ; son titre écrit prend celui de la province ouverte.
            lieu = SocleInterface.Panneau(toile.transform, TERRITOIRE, 1312, 656, 584, 336);
            SocleInterface.Croix(lieu, () => { Relacher(); lieu.gameObject.SetActive(false); }, "Ferme la fiche de la terre et la relâche sur la carte.");
            territoire = SocleInterface.Texte(lieu, INVITATION, 24, 88, 536);
            territoire.rectTransform.sizeDelta = new Vector2(536, 224);
            gameObject.AddComponent<DossierTerritoire>().Initialiser(territoire, carte.port, () => retenue, () => rangRetenu, TerresLues, lieu.Find(TERRITOIRE).GetComponent<Text>());
            gameObject.AddComponent<DossierBourg>().Initialiser(toile.transform, lieu, carte.port, () => retenue);
            // L'état de la carte s'écrit au centre de l'écran, que la carte couvre tout (960, 540).
            etat = SocleInterface.Texte(toile.transform, "La carte se prépare…", 660, 492, 600); etat.name = ETAT;
            etat.rectTransform.sizeDelta = new Vector2(600, 96); etat.alignment = TextAnchor.MiddleCenter; etat.color = SocleInterface.Couleur("papier"); etat.raycastTarget = false;
            gameObject.AddComponent<CalquesCarte>().Initialiser(carte, toile.transform,
                () => Partie.Monde?.Presente == true ? Partie.Monde.Donnees.Monde : null, () => retenue);
            var menu = gameObject.AddComponent<MenuCabinet>(); menu.Initialiser(toile.transform); menu.AvantDOuvrir = Relacher;
            // Le Menu est la dernière icône du bandeau, après celle de la ville.
            var duMenu = toile.transform.Find("Menu").GetComponent<Button>(); EmblemeCommande.Reduire(duMenu, EmblemeCommande.Motif("Menu"), new Vector2(BoutonDeLaVille.LARGEUR, SocleInterface.HauteurCommande));
            ((RectTransform)duMenu.transform).anchoredPosition = new Vector2(BoutonDeLaVille.X + PAS_DES_ICONES, -BoutonDeLaVille.Y);
            var bulle = toile.transform.Find("Menu").GetComponent<Infobulle>(); bulle.phrase = bulle.Phrase + "\n" + AIDE; // les gestes de la carte, au survol du Menu
            gameObject.AddComponent<DossierVoisins>().Initialiser(toile.transform, dossiers, carte.port, 2 * PAS_DES_ICONES);
            // En bas à droite de la carte, sous la fiche de la terre : la vue revient sur le siège servi.
            capitale = Bouton(toile.transform, CAPITALE, 1696, 1012, 200, () => CentrerSurLeSiege(true), "Ma capitale : recentre la carte sur le siège de votre maison.");
            foreach (var texte in toile.GetComponentsInChildren<Text>()) texte.supportRichText = false;
            gameObject.AddComponent<DossierMaison>().Initialiser(toile.transform,
                () => Partie.Monde?.Presente == true ? Partie.Monde.Donnees.MaisonDuJoueur : null, carte.port, dossiers, PAS_DES_ICONES);
            var dossierPays = gameObject.AddComponent<DossierPays>();
            dossierPays.Initialiser(toile.transform, pays, () => Partie.Monde, () => Partie.Terres, LectureDossier.Locale(carte.port), NomsDesTerres.Local(carte.port));
            var duPays = pays.GetComponentInChildren<Button>(); ((RectTransform)duPays.transform).sizeDelta = pays.sizeDelta; pays.GetComponentInChildren<EmblemeCommande>(true)?.gameObject.SetActive(false);
            duPays.targetGraphic.color = Color.clear; duPays.transition = Selectable.Transition.None; // l'écu est le bouton : aucune matière derrière lui
            var ecu = SocleInterface.Icone(duPays.transform, "Cabinet/ecu", -4, 0, 64); ecu.name = BarreDuPays.ECU;
            foreach (var autre in duPays.GetComponentsInChildren<RawImage>()) if (autre != ecu) autre.gameObject.SetActive(false);
            jauges = new BarreDuPays(bandeau, ecu);
            // À droite du feuillet du pays, ses gestes ; le panneau s'ouvre et se ferme avec lui.
            gameObject.AddComponent<GestesDesJauges>().Initialiser(dossierPays.Cadre, () => Partie.Monde, () => Partie.Gestes, OrdreConfirme.Local(carte.port));
            // Le feuillet de la guerre, ouvert depuis le panneau « Votre maison » ; ses ordres visent la terre gardée sur la carte.
            gameObject.AddComponent<DossierGuerre>().Initialiser(toile.transform, dossier, () => Partie.Monde?.Presente == true ? Partie.Monde.Donnees.MaisonDuJoueur : null,
                () => retenue, OrdreConfirme.Local(carte.port), NomsDesTerres.Local(carte.port), carte.port);
            var villes = gameObject.AddComponent<VillesDeCarte>(); villes.Installer();
            var lieux = gameObject.AddComponent<LieuxDeCarte>(); lieux.Installer();
            var fleches = gameObject.AddComponent<FlechesDeCarte>(); fleches.Installer(lieux);
            var guerre = laGuerre = gameObject.AddComponent<CarteDeLaGuerre>(); guerre.Installer(); var atlas = gameObject.AddComponent<AtlasDeCarte>(); atlas.Installer(guerre);
            var calques = GetComponent<CalquesCarte>(); calques.Brancher(lieux, fleches, guerre, atlas, villes); atlas.Eviter(calques);
            // Les capitales se lisent dans les pays jouables que la partie lit déjà.
            villes.Brancher(() => Partie?.Jouables != null && Partie.Jouables.Presente ? Partie.Jouables.Donnees : null, guerre, atlas); lieux.Eviter(guerre, calques);
            // L'accueil se tient à droite de la carte tant que le monde n'a ni accepté le choix ni servi de maison ; il lit le pays des terres sur la carte de la guerre.
            int port = carte.port;
            accueil = new AccueilDuPays(toile.transform, () => Partie, () => guerre.Terres,
                id => { using (var c = new ClientPays(port, System.TimeSpan.FromSeconds(10))) return c.LireTerres(id); });
            foreach (var texte in accueil.Panneau.GetComponentsInChildren<Text>(true)) texte.supportRichText = false;
            // Les trois premiers gestes, en bas à gauche sous les feuillets ; « Lever une armée » ouvre le feuillet de la guerre comme sa commande de « Votre maison ».
            var dossierDeLaGuerre = GetComponent<DossierGuerre>();
            premiersGestes = new PremiersGestes(toile.transform, () => Partie, () => horloge.Lue, horloge.Basculer, ville,
                () => { if (!dossierDeLaGuerre.Feuillet.Ouvert) dossier.GetComponentsInChildren<Button>(true).First(b => b.name == DossierGuerre.COMMANDE).onClick.Invoke(); },
                () => guerre.Guerres);
            foreach (var texte in premiersGestes.Panneau.GetComponentsInChildren<Text>(true)) texte.supportRichText = false;
            gameObject.AddComponent<InfobulleDeTerre>().Initialiser(toile.GetComponent<Canvas>(), LectureDossier.Locale(carte.port), () => fiche.Survolee, LectureDossier.Locale(carte.port), // la seconde lecture, sur /modificateurs
                () => Mouse.current == null ? 0 : RangSous(Mouse.current.position.ReadValue(), fiche.Survolee), TerresLues);
            Afficher();
        }

        // Le bandeau, de gauche à droite : l'écu du pays et ce qu'il possède (`BarreDuPays`), les icônes qui ouvrent les dossiers, la ville
        // et le menu, puis la date et les commandes du temps.
        void ConstruireLeBandeau()
        {
            bandeau = SocleInterface.Bandeau(toile.transform, BANDEAU, 0, 0, 1920, SocleInterface.HAUTEUR_DU_BANDEAU, true);
            // L'écu : le bouton du pays. Son feuillet y pose son icône, que `BarreDuPays` teint de la couleur du pays.
            SocleInterface.Cadre(bandeau, PAYS, 12, 8, 56, 64);
            SocleInterface.Cadre(bandeau, DOSSIERS, BoutonDeLaVille.X - 3 * PAS_DES_ICONES, BoutonDeLaVille.Y, 2 * PAS_DES_ICONES + 56, SocleInterface.HauteurCommande);
            ville = new BoutonDeLaVille(bandeau, () => Partie, BoutonDeLaVille.Par(gameObject));
            const float x = 1462, largeur = 226;
            date = SocleInterface.Texte(bandeau, "Lecture de la date…", x, 10, largeur, 22); date.name = DATE;
            date.rectTransform.sizeDelta = new Vector2(largeur, 34); date.alignment = TextAnchor.MiddleCenter; date.color = SocleInterface.Couleur("papier");
            allure = SocleInterface.Texte(bandeau, "", x, 44, largeur, 16); allure.name = ALLURE;
            allure.rectTransform.sizeDelta = new Vector2(largeur, 24); allure.alignment = TextAnchor.MiddleCenter; allure.color = SocleInterface.Couleur("or");
            const float cran = 22, entre = 6; int n = HorlogeDeCarte.PALIERS.Length; float debut = (largeur - n * cran - (n - 1) * entre) / 2;
            var rang = SocleInterface.Cadre(bandeau, CRANS, x, 54, largeur, 6);
            crans = Enumerable.Range(0, n).Select(i => SocleInterface.Aplat(SocleInterface.Cadre(rang, "Cran", debut + i * (cran + entre), 0, cran, 6), SocleInterface.Couleur("metal"))).ToArray();
            temps = new[] { DuTemps("Ralentir", 1698, 52, "ralentir", horloge.Ralentir, "Ralentit le temps du monde."),
                DuTemps(TEMPS, 1756, 88, null, horloge.Basculer, "Arrête le temps du monde, ou le relance."),
                DuTemps("Accélérer", 1850, 52, "accelerer", horloge.Accelerer, "Accélère le temps du monde.") };
            reprise = SocleInterface.Icone(temps[1].transform, "AlertesEtOrdres/vitesse", 28, 6, 32); pause = SocleInterface.Icone(temps[1].transform, "AlertesEtOrdres/pause", 28, 6, 32);
            // La teinte d'engagement du socle : `Afficher` la montre sur « Pause / Reprendre » tant que le pays attend le temps.
            tempsOrdinaire = tempsEngage = temps[1].colors; tempsEngage.normalColor = tempsEngage.selectedColor = SocleInterface.Couleur("alerte"); tempsEngage.highlightedColor = SocleInterface.Couleur("cuivre");
        }
        Button DuTemps(string nom, float x, float largeur, string signe, System.Action action, string phrase)
        {
            var bouton = SocleInterface.Commande(bandeau, nom, x, 18, action, phrase: phrase);
            ((RectTransform)bouton.transform).sizeDelta = new Vector2(largeur, SocleInterface.HauteurCommande); bouton.GetComponentInChildren<Text>().gameObject.SetActive(false);
            if (signe != null) EmblemeCommande.Signe(bouton.transform, signe, (largeur - 20) / 2, (SocleInterface.HauteurCommande - 20) / 2, 20, SocleInterface.Couleur("papier"));
            return bouton;
        }

        void OnDestroy() => ViderTerres();

        // Les terres de `/terres` que la carte de la guerre lit déjà ; nulles avant elle, ou tant qu'elles ne sont pas lues.
        TerresDeLaCarte TerresLues() => laGuerre != null ? laGuerre.Terres : null;

        // Le rang du lieu de `terre` sous ce point de l'écran, par le relief ; 0 (le bourg) hors de la terre, ou sur une carte sans lieux.
        long RangSous(Vector2 ecran, CelluleDeCarte terre)
        {
            if (terre == null || !(carte.SolSous(ecran) is Vector3 sol)) return 0;
            var lieu = carte.LieuSous(sol);
            return lieu.HasValue && lieu.Value.cellule.CellId == terre.CellId ? lieu.Value.rang : 0;
        }

        static Button Bouton(Transform parent, string nom, float x, float y, float largeur, UnityEngine.Events.UnityAction action, string phrase)
        {
            var bouton = SocleInterface.Commande(parent, nom, x, y, () => action(), phrase: phrase);
            bouton.GetComponent<RectTransform>().sizeDelta = new Vector2(largeur, SocleInterface.HauteurCommande);
            bouton.GetComponentInChildren<Text>().rectTransform.sizeDelta = new Vector2(largeur, SocleInterface.HauteurCommande);
            bouton.GetComponentInChildren<Text>().supportRichText = false;
            return bouton;
        }

        // Les commandes de la toile, cachées comprises, qui ne disent pas ce qu'elles font ; une phrase qui répète le nom ne dit rien.
        public static string[] CommandesSansPhrase(Transform toile)
        {
            var boutons = toile.GetComponentsInChildren<Button>(true);
            if (boutons.Length == 0) throw new System.ArgumentException("aucune commande dans le cabinet");
            return boutons.Where(b => { var i = b.GetComponent<Infobulle>(); return i == null || string.IsNullOrWhiteSpace(i.Phrase) || i.Phrase == b.name; }) // == d'Unity : pas de « is », qui voit le faux null de l'éditeur
                .Select(b => b.name).ToArray();
        }

        // Un clic gauche court garde la terre ; s'écarter de plus de SEUIL_CLIC_PX (celui du survol, pour que ce clic compte aussi au double-clic) en fait un glisser.
        // `rang` : celui du lieu de `sous` sous le relâché.
        public bool Noter(Vector2 ici, bool appui, bool relache, bool horsCarte, CelluleDeCarte sous, long rang = 0)
        {
            if (appui) { depart = horsCarte ? (Vector2?)null : ici; eloigne = false; }
            if (depart is Vector2 d && (ici - d).magnitude > SEUIL_CLIC_PX) eloigne = true;
            bool clic = relache && depart != null && !eloigne && !horsCarte && sous != null;
            if (relache) depart = null;
            if (clic) Garder(sous, rang);
            return clic;
        }
        public bool HorsCarte(Vector2 ecran) // hors de la vue de la carte, ou sur un graphique de l'interface, au point donné
        {
            if (carte.camera == null || !carte.camera.pixelRect.Contains(ecran)) return true;
            var touches = new List<RaycastResult>();
            if (EventSystem.current != null) EventSystem.current.RaycastAll(new PointerEventData(EventSystem.current) { position = ecran }, touches);
            return touches.Count > 0;
        }
        public bool Relacher()
        {
            if (retenue == null) return false;
            carte.Demarquer(); retenue = null; return true;
        }

        // Garde la terre et le lieu de ce rang : la fiche dit son pays et ses gens (0 : le bourg).
        public void Garder(CelluleDeCarte cellule, long rang = 0)
        {
            if (cellule == null) return;
            retenue = cellule; rangRetenu = rang;
            // Une terre que la carte ne dessine pas se garde sans marque, et l'ancienne marque tombe.
            if (!carte.Marquer(cellule.CellId, SocleInterface.Couleur("alerte"))) carte.Demarquer();
            // Pendant l'accueil, la terre cliquée montre la fiche de son pays ; seul « Commencer » envoie le choix.
            accueil?.Designer(cellule.CellId);
        }

        // Les sièges des départs conseillés, tant que l'accueil est ouvert sur un monde présent sans maison du joueur ; sinon null.
        IReadOnlyList<long> TerresConseillees()
        {
            var monde = Partie?.Monde;
            if (accueil == null || !accueil.Ouvert || monde == null || !monde.Presente || monde.Donnees.MaisonDuJoueur != null) return null;
            var conseilles = accueil.Conseilles();
            return conseilles.Count == 0 ? null : conseilles.Where(f => f.Siege.CellId != null).Select(f => f.Siege.CellId.Value).ToArray();
        }

        // « Pause / Reprendre » porte l'engagement : le pays est choisi (reçu) ou servi, et le monde est en pause.
        public bool TempsMisEnAvant { get; private set; }
        public static bool TempsAttendu(Lecture<MondeAvecMaisonLu> monde, RecuIntention recu, HorlogeLue horloge)
            => horloge != null && horloge.JoursParSeconde == 0 && (recu?.Acceptee == true || monde != null && monde.Presente && monde.Donnees.MaisonDuJoueur != null);

        static void Detruire(Object o) { if (Application.isPlaying) Destroy(o); else DestroyImmediate(o); }

        void ViderTerres()
        {
            foreach (long terre in terresEclairees) carte.Eteindre(terre);
            terresEclairees.Clear(); ensembleDesTerres = null;
        }

        // Une surbrillance par siège de départ conseillé ; recréées seulement si l'ensemble servi (ou la carte posée) change.
        void AfficherTerres()
        {
            var sieges = TerresConseillees();
            string cle = sieges == null ? null : string.Join(",", sieges.OrderBy(c => c)) + "|" + carte.CellulesServies;
            if (cle != ensembleDesTerres)
            {
                ViderTerres(); ensembleDesTerres = cle;
                if (sieges != null) PoserTerres(sieges);
            }
            // La terre gardée garde son rouge : la marque passe devant l'éclat, qui revient quand elle est relâchée.
            foreach (long terre in terresEclairees) carte.Eclairer(terre, SocleInterface.Couleur("or"));
        }

        // La surbrillance d'une terre de départ est une teinte du terrain lui-même, à l'or du socle : le relief, les bords
        // et les frontières s'y lisent toujours. Un siège dont la carte ne dessine pas la cellule n'en a pas.
        void PoserTerres(IReadOnlyList<long> sieges)
        {
            foreach (long siege in sieges) if (carte.Eclairer(siege, SocleInterface.Couleur("or"))) terresEclairees.Add(siege);
        }

        public void Afficher()
        {
            foreach (Transform enfant in transform) if (enfant.name != "Cabinet" && enfant.gameObject.activeSelf && enfant.GetComponent<Canvas>() != null) enfant.gameObject.SetActive(false);
            // La carte couvre tout l'écran, même sous une caméra donnée par la scène qui n'en montrait qu'une part.
            if (carte.camera != null && carte.camera.rect != TOUT_L_ECRAN) carte.camera.rect = TOUT_L_ECRAN;
            AfficherLeTemps();
            string duJoueur = Partie.Jouable?.Pays.Id;
            jauges.Afficher(Partie, accueil.Choisi, Partie.Jouable?.Pays.Nom, duJoueur != null && laGuerre.Terres != null ? laGuerre.CouleurDuPays(duJoueur) : (Color?)null);
            etat.gameObject.SetActive(carte.CellulesServies < 0);
            if (carte.CellulesServies < 0) etat.text = carte.TexteAffiche ?? "La carte se prépare…";
            if (retenue == null) territoire.text = INVITATION; // une terre gardée, `DossierTerritoire` écrit sa fiche
            accueil.Afficher();
            Liberer();
            // Rien ne s'ouvre sans un clic : « Votre maison » par son icône, la fiche par une terre gardée ; l'accueil passe devant.
            dossier.gameObject.SetActive(maisonOuverte && !accueil.Ouvert); lieu.gameObject.SetActive(retenue != null && !accueil.Ouvert);
            capitale.gameObject.SetActive(carte.Vue != null && carte.camera != null && SiegePlace() != null);
            ville.Afficher();
            premiersGestes.Afficher();
            CentrerSurLeSiege(false);
            AfficherTerres();
            AfficherMaison();
        }

        // La date servie, sans calcul ; en pause, le mot ; en marche, un cran allumé par palier jusqu'à la vitesse servie.
        void AfficherLeTemps()
        {
            var lue = horloge.Absence == null ? horloge.Lue : null; bool arrete = lue != null && lue.JoursParSeconde == 0;
            date.text = lue != null ? TexteDuMonde.Date(lue.Date) : horloge.Absence != null ? DATE_ABSENTE : "Lecture de la date…";
            allure.text = arrete ? EN_PAUSE : "";
            int allumes = lue == null ? 0 : HorlogeDeCarte.PALIERS.Count(p => p <= lue.JoursParSeconde);
            for (int i = 0; i < crans.Length; i++) { crans[i].enabled = lue != null && !arrete; crans[i].color = SocleInterface.Couleur(i < allumes ? "or" : "metal"); }
            foreach (var bouton in temps) bouton.interactable = lue != null;
            pause.gameObject.SetActive(!arrete); reprise.gameObject.SetActive(arrete);
            bool enAvant = TempsAttendu(Partie.Monde, Partie.Recu, lue);
            if (enAvant != TempsMisEnAvant) { TempsMisEnAvant = enAvant; temps[1].colors = enAvant ? tempsEngage : tempsOrdinaire; }
        }

        // La partie de l'écran que l'interface laisse à la carte, en parts de la fenêtre depuis le bas à gauche : sous le
        // bandeau, et à gauche de l'accueil tant qu'il est ouvert. Les positions sont celles de la toile, en points de
        // `REFERENCE`, qui s'échelonne sur la largeur de l'écran ; un écran trop bas garde un dixième de sa hauteur à la carte.
        public static readonly Vector2 REFERENCE = new Vector2(1920, 1080);
        public static Rect PartieLibre(Vector2 ecranPx, float hauteurDuBandeau, float? gaucheDeLAccueil)
        {
            float points = ecranPx.x / REFERENCE.x;
            float haut = Mathf.Clamp(1f - hauteurDuBandeau * points / ecranPx.y, 0.1f, 1f), droite = gaucheDeLAccueil is float g ? Mathf.Clamp(g / REFERENCE.x, 0.1f, 1f) : 1f;
            return new Rect(0f, 0f, droite, haut);
        }

        // La vue de la carte connaît sa partie libre ; posée de nouveau quand elle change, pour que la caméra la suive à cette image.
        void Liberer()
        {
            if (carte.Vue == null || carte.camera == null || carte.camera.pixelWidth <= 0 || carte.camera.pixelHeight <= 0) return;
            var libre = PartieLibre(new Vector2(carte.camera.pixelWidth, carte.camera.pixelHeight), bandeau.sizeDelta.y, accueil.Ouvert ? accueil.Panneau.anchoredPosition.x : (float?)null);
            if (carte.Vue.Liberer(libre)) carte.Vue.Poser(carte.camera, carte.transform);
        }

        // Le siège servi de la maison du joueur, posé sur la carte ; null sans maison servie, sans position servie, ou hors de la carte.
        Vector3? SiegePlace()
        {
            var lue = Partie.Maison;
            if (lue == null || !lue.Presente || !(lue.Donnees.Siege.Position is PointCarte siege)) return null;
            return carte.PositionSurLaCarte(siege, 0f);
        }

        // Quand la maison du joueur est servie, la vue se pose une fois sur son siège servi ; ensuite le joueur la mène, et
        // « Ma capitale » (`forcer`) l'y ramène par le même chemin.
        void CentrerSurLeSiege(bool forcer)
        {
            var lue = Partie.Maison;
            if (lue == null || !lue.Presente || !forcer && lue.Donnees.Id == centreSur || carte.Vue == null || carte.camera == null) return;
            if (!(SiegePlace() is Vector3 ici)) return;
            centreSur = lue.Donnees.Id;
            carte.Vue.Changer(carte.camera.aspect); carte.Vue.Centrer(new Vector2(ici.x, ici.z), DEMI_SUR_LE_SIEGE_KM); carte.Vue.Poser(carte.camera, carte.transform);
        }

        void OuvrirLaMaison(bool ouvrir) { maisonOuverte = ouvrir; dossier.gameObject.SetActive(ouvrir && accueil != null && !accueil.Ouvert); }

        // « Votre maison » dit la maison servie : son nom, son siège, ses lieux et la date du relevé ; sans maison, elle se tait derrière l'accueil.
        void AfficherMaison()
        {
            var monde = Partie.Monde;
            if (monde == null) return;
            if (!monde.Presente) { EtatsLecture.Afficher(maison, EtatLecture.Panne, monde.Absence); return; }
            maison.color = SocleInterface.Couleur("encre");
            maison.rectTransform.sizeDelta = new Vector2(536, 80);
            if (monde.Donnees.MaisonDuJoueur == null) { maison.text = AccueilDuPays.AUCUN; return; }
            var lue = Partie.Maison;
            if (lue == null || !lue.Presente) { EtatsLecture.Afficher(maison, EtatLecture.Absence, lue?.Absence ?? "Maison en attente"); return; }
            int tenus = lue.Donnees.Lieux.Count; maison.text = (lue.Donnees.Nom ?? TexteDuMonde.Absence(lue.Donnees.Absents["nom"])) + "\nSiège : " + lue.Donnees.Siege.Nom
                + "\n" + TexteDuMonde.Nombre(tenus) + (tenus == 1 ? " lieu tenu" : " lieux tenus") + " · relevé au " + TexteDuMonde.Date(monde.Donnees.Monde.Date);
            maison.rectTransform.sizeDelta = new Vector2(536, 180);
            maison.color = SocleInterface.Couleur("encre");
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Installer()
        {
            SceneManager.sceneLoaded -= Ouvrir;
            SceneManager.sceneLoaded += Ouvrir;
            Ouvrir(SceneManager.GetActiveScene(), LoadSceneMode.Single);
        }
        static void Ouvrir(Scene scene, LoadSceneMode mode)
        {
            if (scene.name != OuvertureDeLaCarte.SCENE) return;
            foreach (var carte in FindObjectsByType<CarteDessinee>(FindObjectsSortMode.None))
                if (carte.gameObject.scene == scene && carte.GetComponent<CabinetDeCarte>() == null) carte.gameObject.AddComponent<CabinetDeCarte>();
        }
#if UNITY_EDITOR
        [UnityEditor.MenuItem("Forge/Interface/Jouer sur la carte")]
        public static void Jouer()
        {
            if (!UnityEditor.SceneManagement.EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            UnityEditor.SceneManagement.EditorSceneManager.OpenScene("Assets/ForgeLocal3D/Carte/Forge_Carte.unity");
            UnityEditor.EditorApplication.isPlaying = true;
        }
#endif
    }
}
