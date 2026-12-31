using System;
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
    // La carte et son écran. En haut, l'écran du pays (`EcranDuPays`) ; à gauche, le rail et son volet, où s'ouvrent aussi la province choisie et la paix ; à droite, les
    // affaires en cours ; en bas, l'armée tenue, la ville et les modes de la carte ; et sous tout cela, tant que la carte n'est pas dessinée, une feuille l'attend. Cette classe pose ces pièces, leur dit où mènent une terre, une armée et une
    // page, et reçoit la souris et le clavier : un clic choisit, un clic droit fait marcher l'armée tenue, Échap ferme ce qui est devant.
    [DefaultExecutionOrder(100)]
    public sealed class CabinetDeCarte : MonoBehaviour
    {
        public const float SEUIL_CLIC_PX = 6f;
        // La demi-hauteur, en km, de la vue posée sur le siège du joueur quand sa maison apparaît : son pays et ses voisins.
        public const float DEMI_SUR_LE_SIEGE_KM = 450f;
        // La même, sur un lieu choisi dans la page de sa province : ses voisins et leurs bourgs.
        public const float DEMI_SUR_UN_LIEU_KM = 62f;
        public const string ETAT = "État de la carte", CAPITALE = "Ma capitale", SANS_MONDE = "Le monde ne répond pas.";
        static readonly Rect TOUT_L_ECRAN = new Rect(0, 0, 1, 1); static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);

        LecturePartie partie;
        public LecturePartie Partie { get => partie; set { partie = value; if (Ecran != null) Ecran.Partie = value; } }
        public EcranDuPays Ecran { get; private set; } public Volet Volet { get; private set; } public PageDeProvince Province { get; private set; } public PageDePaix Paix { get; private set; }
        public ListeDesAffaires Affaires { get; private set; } public FicheDArmee Armee { get; private set; } public DossierBourg Bourg { get; private set; } public BoutonDeLaVille Ville { get; private set; } public AccueilDuPays Accueil { get; private set; } public FeuilleDAttente Feuille { get; private set; }
        // La terre choisie, dont le volet montre la province ; nulle à l'accueil, où un clic choisit un pays.
        public CelluleDeCarte Retenue { get; private set; }
        public LectureDeProvince LectureDeLaProvince { get; private set; }

        CarteDessinee carte; HorlogeDeCarte horloge; FicheDeCellule fiche; CalquesCarte calques; CarteDeLaGuerre laGuerre; IReadOnlyList<Page> pages;
        readonly Dictionary<long, CelluleDeCarte> cellules = new Dictionary<long, CelluleDeCarte>(); CarteLue indexee; readonly HashSet<long> eclairees = new HashSet<long>(); string ensembleEclaire;
        string centreSur; // la maison sur le siège de laquelle la vue s'est posée, une fois
        // La terre où la ville renvoie : la carte s'ouvre sur elle et montre sa province, au lieu de se poser sur le siège. Nulle, elle se pose sur le siège.
        public static long? Destination { get; set; }
        // La vue d'où le joueur est descendu dans sa ville : la carte se rouvre sur elle, une fois, pour la même maison.
        static (string maison, Vector2 centre, float demi)? quittee; Func<bool> descente;
        // Les dernières couleurs données aux pays : la ville, qui ne dessine pas la carte, montre les mêmes.
        public static CouleursDesPays Couleurs { get; private set; }
        int version = -1; bool eloigne; Vector2? depart; long? champ; // la terre du champ de bataille d'où l'on revient, jusqu'à ce que la vue s'y pose

        void Start() => Construire();

        public void Construire()
        {
            if (Ecran != null) return;
            carte = GetComponent<CarteDessinee>(); horloge = GetComponent<HorlogeDeCarte>(); fiche = GetComponent<FicheDeCellule>(); int port = carte.port; var prototype = GetComponent<ReperesDeDepart>(); if (prototype != null) { prototype.enabled = false; prototype.Arreter(); }
            partie = partie ?? LecturePartie.Locale(port); foreach (var ancien in GetComponentsInChildren<Canvas>()) ancien.gameObject.SetActive(false);
            var temps = new ReglageDuTemps { Date = () => horloge.Absence == null ? horloge.Lue?.Date : null, JoursParSeconde = () => horloge.Absence == null ? horloge.Lue?.JoursParSeconde : null, Bataille = () => horloge.Absence == null ? horloge.Lue?.Bataille : null, Refus = RefusDuTemps, Basculer = horloge.Basculer, Regler = horloge.Regler }; horloge.Refus = RefusDuTemps;
            Ecran = new EcranDuPays(transform, partie, temps, Depot.Local(port, () => Ecran?.Etat.Maison), NomsDesTerres.Local(port)); var toile = Ecran.Cadre; var pays = Ecran.Etat; var main = Ecran.Main;
            // Au retour du champ, la bataille se montre : son bilan, ou de quoi la reprendre.
            if (PassageALaBataille.PrendreLeRetour() is (long livree, long ou)) { champ = ou; Ecran.Bataille.Ouvrir(livree); }
            Feuille = new FeuilleDAttente(toile);

            calques = gameObject.AddComponent<CalquesCarte>(); calques.Initialiser(carte, toile); var villes = gameObject.AddComponent<VillesDeCarte>(); villes.Installer(); var lieux = gameObject.AddComponent<LieuxDeCarte>(); lieux.Installer(); var fleches = gameObject.AddComponent<FlechesDeCarte>(); fleches.Installer(lieux);
            laGuerre = gameObject.AddComponent<CarteDeLaGuerre>(); laGuerre.Installer(); laGuerre.Dernieres = Couleurs; laGuerre.LecteurDesArmes = () => Partie?.Armes?.Donnees; var atlas = gameObject.AddComponent<AtlasDeCarte>(); atlas.Installer(laGuerre); calques.Brancher(lieux, fleches, laGuerre, atlas, villes); calques.Joueur = () => pays.Maison; atlas.Eviter(calques);
            // Les capitales se lisent dans les pays jouables que la partie lit déjà.
            villes.Brancher(() => Partie?.Jouables != null && Partie.Jouables.Presente ? Partie.Jouables.Donnees : null, laGuerre, atlas, laGuerre.LecteurDesArmes); lieux.Eviter(laGuerre, calques);

            var duPays = new PagesDuPays(pays, main); pages = duPays.Pages; Volet = new Volet(toile, pages) { Change = Tourner }; LectureDeLaProvince = LectureDeProvince.Locale(port);
            var photos = gameObject.AddComponent<PhotosDeProvince>(); photos.Installer(carte); Province = new PageDeProvince(pays, main, LectureDeLaProvince, id => CelluleDe(id)?.Relief, id => laGuerre.CouleurDuPays(id), id => carte.Paysage?.De(id), photos); Paix = new PageDePaix(pays, main, PageDePaix.Locale(port)); Affaires = new ListeDesAffaires(toile, pays, main);
            Armee = new FicheDArmee(toile, pays, main, (maison, cellule) => { using (var c = new ClientGuerre(port, DELAI)) return c.LireOrdres(maison, cellule); }); Bourg = new DossierBourg(toile, pays, main, LectureDossier.Locale(port)); Ville = new BoutonDeLaVille(toile, () => Partie, BoutonDeLaVille.Par(gameObject), c => pays.Carte?.MaitreDe(c) is string maitre && maitre != pays.Maison ? pays.NomDe(maitre) : null);
            // L'accueil lit le pays de chaque terre sur la carte de la guerre ; le jour qui applique le choix se joue sans lancer le temps.
            Accueil = new AccueilDuPays(toile, () => Partie, () => laGuerre.Terres, id => { using (var c = new ClientPays(port, DELAI)) return c.LireTerres(id); }, () => { using (var c = new ClientHorloge(port, DELAI)) return c.Jouer(1); }, id => laGuerre.Terres == null ? (Color?)null : laGuerre.CouleurDuPays(id), c => Mener(c));

            main.Voir = c => Mener(c); main.Garder = c => { Mener(c); Garder(CelluleDe(c)); }; main.Lieu = Entourer; main.Ouvrir = Volet.Ouvrir; main.Regarder = (page, maison) => Volet.Montrer(duPays.Regarder(page, maison), true); main.Onglet = Volet.Choisir; main.Recrire = Volet.Recrire; main.Bourg = Bourg.Ouvrir; main.Ville = Ville.Entrer; main.RefusDeLaVille = () => Ville.Refus;
            main.Armee = Tenir; main.Paix = adverse => { Paix.Ouvrir(adverse); Volet.Montrer(Paix.Page); }; Ecran.Vue.Regler(new Geste(CAPITALE, "Cabinet/centrer", () => CentrerSurLeSiege(true), new Bulle(CAPITALE, "Y ramène la carte.", "C")));
            var bulle = gameObject.AddComponent<InfobulleDeTerre>(); bulle.Initialiser(Ecran.Toile, LectureDossier.Locale(port), () => fiche.Survolee, () => Mouse.current == null ? 0 : RangSous(Mouse.current.position.ReadValue(), fiche.Survolee), () => laGuerre.Terres, Completer, () => pays.Version + calques.Version + Armee.VersionDeLApercu);
            bulle.Armee = () => laGuerre.SousLaSouris is long id ? laGuerre.Guerres?.Armees.FirstOrDefault(a => a.Identifiant == id) : null; bulle.DeLArmee = a => PagesDuPays.DeLArmee(pays, a);
            bulle.Bataille = () => calques.Batailles.SousLaSouris is long id ? pays.Bataille(id) : null; bulle.DeLaBataille = b => MotsDeLaGuerre.DeLaBataille(pays, b);
            Afficher();
        }

        // Pourquoi le temps ne se règle pas : le monde manque, ou aucun pays n'est encore pris.
        string RefusDuTemps() => horloge.Lue == null || horloge.Absence != null ? SANS_MONDE : Accueil != null && Accueil.Ouvert ? AccueilDuPays.SANS_PAYS : null;

        // --- À chaque image ------------------------------------------------------------------------------------------------------------------------

        void Update()
        {
            if (Ecran == null) return; double maintenant = Time.realtimeSinceStartupAsDouble; Ecran.Lire(maintenant); if (LectureDeLaProvince.Pas(Ecran.Etat.Maison, maintenant)) Volet.Recrire(); if (Volet.Montree == Paix.Page && Paix.Pas(maintenant)) Volet.Recrire();
            var souris = Mouse.current; Vector2 ici = souris?.position.ReadValue() ?? Vector2.zero; if (souris != null) Survoler(ici); bool appui = souris?.leftButton.wasPressedThisFrame == true, relache = souris?.leftButton.wasReleasedThisFrame == true, droit = souris?.rightButton.wasPressedThisFrame == true;
            bool hors = (appui || relache || droit) && HorsCarte(ici); if ((relache || droit) && !hors) fiche.Survoler(ici); Noter(ici, appui, relache, hors, relache && !hors ? fiche.Survolee : null); if (droit && !hors) Diriger(fiche.Survolee);
            Ecouter(Keyboard.current); Afficher();
        }
        // Le signe d'une bataille passe devant une armée. Il peut flotter au-dessus de la mer, où aucune terre ne dit que la souris est bien sur la carte.
        void Survoler(Vector2 ici)
        {
            long? bataille = Accueil.Ouvert ? null : calques.Batailles.Sous(ici); if (bataille != null && fiche.Survolee == null && HorsCarte(ici)) bataille = null; calques.Batailles.SousLaSouris = bataille;
            laGuerre.SousLaSouris = bataille != null || fiche.Survolee == null || Accueil.Ouvert ? null : laGuerre.ArmeeSous(carte.camera, ici);
        }
        void OnDestroy() { Eteindre(); if (horloge != null) horloge.Refus = null; Ecran?.Detruire(); }

        public void Afficher()
        {
            foreach (Transform enfant in transform) if (enfant.name != EcranDuPays.NOM && enfant.gameObject.activeSelf && enfant.GetComponent<Canvas>() != null) enfant.gameObject.SetActive(false);
            // La carte couvre tout l'écran, même sous une caméra donnée par la scène qui n'en montrait qu'une part.
            if (carte.camera != null && carte.camera.rect != TOUT_L_ECRAN) carte.camera.rect = TOUT_L_ECRAN;
            Accueil.Afficher(); bool accueil = Accueil.Ouvert;
            if (laGuerre.Couleurs != null) Couleurs = laGuerre.Couleurs; string pays = Ecran.Etat.Couronne; Ecran.Afficher(laGuerre.Terres, laGuerre.Guerres, pays != null && laGuerre.Terres != null ? laGuerre.CouleurDuPays(pays) : (Color?)null, Accueil.Choisi);
            Feuille.Afficher(carte.CellulesServies >= 0, laGuerre.Coloriee, carte.Absence, Time.realtimeSinceStartupAsDouble); if (Volet.Rail.gameObject.activeSelf == accueil) Volet.Rail.gameObject.SetActive(!accueil);
            if (version != Ecran.Etat.Version) { version = Ecran.Etat.Version; Volet.Recrire(); calques.Batailles.Lire(Ecran.Etat); } Volet.Afficher(); Affaires.Afficher(Armee.Choisie); Armee.Afficher(); laGuerre.Tenue = Armee.Choisie; laGuerre.Viser(Armee.Choisie, Armee.Marche); Bourg.Afficher(Time.realtimeSinceStartupAsDouble); Ville.Afficher();
            if (horloge.Lue != null) carte.Dater(horloge.Lue.Date, horloge.Lue.Tick);
            Ecran.Vue.Montrer(!accueil && carte.Vue != null && carte.camera != null && SiegePlace() != null); Liberer(); CentrerSurLeSiege(false); Eclairer();
            descente ??= BoutonDeLaVille.Descente(gameObject); if (descente() && centreSur != null && carte.Vue != null) quittee = (centreSur, carte.Vue.Centre, carte.Vue.Demi);
        }

        // --- La souris -----------------------------------------------------------------------------------------------------------------------------

        // Un clic gauche court choisit ce qui est sous lui ; s'écarter de plus de SEUIL_CLIC_PX (celui du survol, pour que ce clic compte aussi au double-clic) en fait un glisser.
        public bool Noter(Vector2 ici, bool appui, bool relache, bool horsCarte, CelluleDeCarte sous)
        {
            if (appui) { depart = horsCarte ? (Vector2?)null : ici; eloigne = false; } if (depart is Vector2 d && (ici - d).magnitude > SEUIL_CLIC_PX) eloigne = true;
            bool clic = relache && depart != null && !eloigne && !horsCarte; if (relache) depart = null; if (!clic) return false; if (!Accueil.Ouvert && !Armee.EnVisee && calques.Batailles.Sous(ici) is long bataille) { Ecran.Bataille.Ouvrir(bataille); return true; }
            if (sous == null) return false; Choisir(sous, ici); return true;
        }
        // La terre où l'armée doit marcher passe d'abord ; puis le signe d'une bataille (`Noter`), une armée du joueur sous la souris, une terre à mettre dans la paix, et la province.
        void Choisir(CelluleDeCarte sous, Vector2 ici)
        {
            if (Accueil.Ouvert) { Garder(sous); return; } if (Armee.EnVisee) { Armee.Viser(sous.CellId); return; }
            if (laGuerre.ArmeeSous(carte.camera, ici) is long armee && Ecran.Etat.Ordres != null && Ecran.Etat.Ordres.Armees.Any(a => a.Identifiant == armee)) { Armee.Choisir(armee); return; }
            if (Volet.Montree == Paix.Page && Paix.Basculer(sous.CellId)) return; Garder(sous); if (Retenue == sous) carte.CernerLeLieu(LieuDessine(ici));
        }
        // Le clic droit : l'armée tenue marche vers cette terre. Sans armée, il ne fait rien.
        public void Diriger(CelluleDeCarte sous) { if (sous != null && Armee.Choisie != null) Armee.Viser(sous.CellId); }

        public bool HorsCarte(Vector2 ecran) // hors de la vue de la carte, ou sur un graphique de l'interface, au point donné
        {
            if (carte.camera == null || !carte.camera.pixelRect.Contains(ecran)) return true; var touches = new List<RaycastResult>();
            if (EventSystem.current != null) EventSystem.current.RaycastAll(new PointerEventData(EventSystem.current) { position = ecran }, touches); return touches.Count > 0;
        }

        // Garde la terre : la carte la marque, et sa province s'ouvre au volet. À l'accueil, elle dit le pays à prendre.
        public void Garder(CelluleDeCarte cellule)
        {
            if (cellule == null) return;
            if (Accueil.Ouvert) { Accueil.Designer(cellule.CellId); return; }
            // Une terre que la carte ne dessine pas se garde sans marque, et l'ancienne marque tombe.
            if (!carte.Marquer(cellule.CellId, SocleInterface.Couleur(CalquesCarte.MARQUE))) carte.Demarquer();
            if (Retenue != cellule) carte.CernerLeLieu(null); Retenue = cellule; LectureDeLaProvince.Choisir(cellule.CellId); Volet.Montrer(Province.Page);
        }
        public bool Relacher() { if (Retenue == null) return false; carte.Demarquer(); carte.CernerLeLieu(null); Retenue = null; LectureDeLaProvince.Choisir(null); if (Volet.Montree == Province.Page) Volet.Fermer(); return true; }
        // Le volet a quitté la province : sa terre se relâche.
        void Tourner(Page avant) { if (avant == Province.Page && Volet.Montree != Province.Page) Relacher(); }
        void Tenir(long armee) { Armee.Choisir(armee); var tenue = Ecran.Etat.Ordres?.Armees.FirstOrDefault(a => a.Identifiant == armee); if (tenue != null) Mener(tenue.CellId); }

        // --- Le clavier ----------------------------------------------------------------------------------------------------------------------------

        void Ecouter(Keyboard k)
        {
            if (k == null || EcranDuPays.Saisie || k.altKey.isPressed) return; if (k.escapeKey.wasPressedThisFrame) { Reculer(); return; } if (k.tabKey.wasPressedThisFrame) Ecran.Parcourir(k.shiftKey.isPressed);
            if ((k.enterKey.wasPressedThisFrame || k.numpadEnterKey.wasPressedThisFrame) && !EcranDuPays.CommandeChoisie) Valider(); if (Accueil.Ouvert) return;
            for (int i = 0; i < pages.Count; i++) if (k[Key.F1 + i].wasPressedThisFrame) Volet.Basculer(pages[i].Nom); if (k.cKey.wasPressedThisFrame) CentrerSurLeSiege(true); if (k.vKey.wasPressedThisFrame) Ville.Entrer();
        }
        // Échap ferme ce qui est devant, une chose à la fois ; quand il ne reste rien, le menu s'ouvre.
        public void Reculer()
        {
            if (Ecran.Reculer()) return; if (Bourg.EnTrace) { Bourg.Renoncer(); return; } if (Bourg.Ouvert) { Bourg.Fermer(); return; } if (Armee.EnVisee || Armee.Visee != null) { Armee.Renoncer(); return; }
            if (Armee.Choisie != null) { Armee.Choisir(null); return; } if (Volet.Montree != null) { Volet.Fermer(); return; } Ecran.Menu.Ouvrir();
        }
        // Entrée confirme ce qui attend une réponse : la petite fenêtre, le pays à prendre, la marche visée.
        public void Valider() { if (Ecran.Fenetre.Valider()) return; if (Accueil.Ouvert) { if (Accueil.Commencer.interactable) Accueil.Commencer.onClick.Invoke(); return; } Armee.Confirmer(); }

        // --- La vue --------------------------------------------------------------------------------------------------------------------------------

        // La terre de cet identifiant, telle que la carte la sert ; nulle si elle ne la dessine pas.
        CelluleDeCarte CelluleDe(long id) { if (!ReferenceEquals(indexee, carte.Lue)) { indexee = carte.Lue; cellules.Clear(); if (indexee != null) foreach (var c in indexee.Cellules) cellules[c.CellId] = c; } return cellules.TryGetValue(id, out var terre) ? terre : null; }

        // Mène la vue sur une terre, au milieu de ce que l'interface laisse libre, sans jamais reculer plus loin qu'autour d'une capitale. Faux si la carte ne la dessine pas.
        public bool Mener(long cellule)
        {
            if (carte.Vue == null || carte.camera == null || !(CelluleDe(cellule) is CelluleDeCarte terre) || !(carte.PositionSurLaCarte(Milieu(terre), 0f) is Vector3 ici)) return false; Viser(ici, Mathf.Min(carte.Vue.Demi, DEMI_SUR_LE_SIEGE_KM)); return true;
        }
        // Entoure ce lieu, et mène la vue sur lui s'il est hors de ce que l'interface laisse libre, ou si la carte est trop haute pour montrer les bourgs.
        void Entourer(long cellule, long rang)
        {
            carte.CernerLeLieu((cellule, rang)); if (carte.Vue == null || carte.camera == null || !(carte.BourgDuLieu(cellule, rang) is (Vector2 place, float _))) return; Vector3 ici = carte.SurLeSol(place.x, place.y, 0f), vu = carte.camera.WorldToViewportPoint(carte.transform.TransformPoint(ici));
            if (carte.Vue.Demi > BourgsDeCarte.EFFACES_DE_KM || !carte.Vue.Libre.Contains(new Vector2(vu.x, vu.y))) Viser(ici, Mathf.Min(carte.Vue.Demi, DEMI_SUR_UN_LIEU_KM));
        }
        void Viser(Vector3 ici, float demi) { var point = new Vector2(ici.x, ici.z); carte.Vue.Changer(carte.camera.aspect); carte.Vue.Centrer(point, demi); carte.Vue.Amener(point, carte.Vue.Libre.center); carte.Vue.Poser(carte.camera, carte.transform); }
        // Sa ville ; sans ville, le milieu de son plus grand contour.
        static PointCarte Milieu(CelluleDeCarte terre)
        {
            if (terre.Villes.Count > 0) return terre.Villes[0].Position; double large = -1; var milieu = new PointCarte(0, 0);
            foreach (var p in terre.Contour) { double gauche = p.Exterieur.Min(q => q.X), droite = p.Exterieur.Max(q => q.X), bas = p.Exterieur.Min(q => q.Y), haut = p.Exterieur.Max(q => q.Y), aire = (droite - gauche) * (haut - bas); if (aire > large) { large = aire; milieu = new PointCarte((gauche + droite) / 2, (bas + haut) / 2); } } return milieu;
        }

        // Le siège servi de la maison du joueur, posé sur la carte ; nul sans maison servie, sans position servie, ou hors de la carte.
        Vector3? SiegePlace() { var lue = Partie?.Maison; return lue == null || !lue.Presente || !(lue.Donnees.Siege.Position is PointCarte siege) ? null : carte.PositionSurLaCarte(siege, 0f); }
        // Quand la maison du joueur est servie, la vue se pose une fois sur son siège, ou là où il l'a quittée pour sa ville ; ensuite le joueur la mène, et « Ma capitale »
        // (`forcer`) la ramène au siège.
        void CentrerSurLeSiege(bool forcer)
        {
            var lue = Partie?.Maison; if (lue == null || !lue.Presente || !forcer && lue.Donnees.Id == centreSur || carte.Vue == null || carte.camera == null || !(SiegePlace() is Vector3 ici)) return; centreSur = lue.Donnees.Id; var vue = quittee; quittee = null;
            // Du champ de bataille, on revient à sa terre.
            long? revenu = champ; champ = null; if (!forcer && revenu is long terre && CelluleDe(terre) is CelluleDeCarte livree && carte.PositionSurLaCarte(Milieu(livree), 0f) is Vector3 la) { Destination = null; Viser(la, DEMI_SUR_UN_LIEU_KM); return; }
            if (Destination is long ailleurs && CelluleDe(ailleurs) != null) { Destination = null; Viser(ici, DEMI_SUR_LE_SIEGE_KM); Ecran.Main.Garder(ailleurs); return; } Destination = null;
            if (!forcer && vue is (string maison, Vector2 centre, float demi) && maison == centreSur) { carte.Vue.Changer(carte.camera.aspect); carte.Vue.Centrer(centre, demi); carte.Vue.Poser(carte.camera, carte.transform); return; } Viser(ici, DEMI_SUR_LE_SIEGE_KM);
        }

        // La partie de l'écran que l'interface laisse à la carte, en parts de la fenêtre depuis le bas à gauche : sous le bandeau, et à droite du volet ouvert. `toile`,
        // `gauche` et `haut` sont en points de la toile ; la carte garde toujours un dixième de la largeur et un cinquième de la hauteur.
        public static Rect PartieLibre(Vector2 toile, float gauche, float haut) => Rect.MinMaxRect(Mathf.Clamp(gauche / toile.x, 0, .9f), 0, 1, Mathf.Clamp(1 - haut / toile.y, .2f, 1));
        void Liberer()
        {
            if (carte.Vue == null || carte.camera == null || carte.camera.pixelWidth <= 0 || carte.camera.pixelHeight <= 0) return; float gauche = Accueil.Ouvert ? AccueilDuPays.X + AccueilDuPays.LARGEUR : Volet.Montree != null ? Volet.X + Volet.LARGEUR : 0;
            if (carte.Vue.Liberer(PartieLibre(Ecran.EnPoints(new Vector2(carte.camera.pixelWidth, carte.camera.pixelHeight)), gauche, BandeauDuMonde.HAUTEUR))) carte.Vue.Poser(carte.camera, carte.transform);
        }

        // --- Les terres ----------------------------------------------------------------------------------------------------------------------------

        // Le rang du lieu de `terre` sous ce point de l'écran, par le relief ; 0 (le bourg) hors de la terre, ou sur une carte sans lieux.
        long RangSous(Vector2 ecran, CelluleDeCarte terre) { if (terre == null || !(carte.SolSous(ecran) is Vector3 sol)) return 0; var lieu = carte.LieuSous(sol); return lieu.HasValue && lieu.Value.cellule.CellId == terre.CellId ? lieu.Value.rang : 0; }

        // Le lieu sous ce point de l'écran, terre et rang, quand la carte est assez basse pour dessiner les bourgs ; nul sinon.
        (long cellule, long rang)? LieuDessine(Vector2 ecran) => carte.Sol != null && carte.Sol.Demi < BourgsDeCarte.EFFACES_A_KM && carte.SolSous(ecran) is Vector3 sol && carte.LieuSous(sol) is (CelluleDeCarte terre, long rang) ? (terre.CellId, rang) : ((long, long)?)null;

        // Ce que l'infobulle d'un lieu dit de plus que lui : ce que montre le mode de la carte, les armées qui s'y tiennent, et ce que le monde y signale.
        void Completer(Bulle b, long cellule, long rang)
        {
            calques.Completer(b, cellule, rang); Armee.Completer(b, cellule); if (laGuerre.Guerres != null) foreach (var a in laGuerre.Guerres.Armees.Where(a => a.CellId == cellule && a.Rang == rang)) b.Ligne("Armée " + DossierTerritoire.De(Ecran.Etat.NomDe(a.Maison)), MotsDuPays.Hommes(a.Hommes));
            if (Ecran.Etat.Alertes != null) foreach (var a in Ecran.Etat.Alertes.Alertes) foreach (var c in a.Cas.Where(c => c.CellId == cellule && (c.Rang ?? rang) == rang)) b.Ligne(a.Nom, c.Mesure, MotsDuPays.TonDe(a.Gravite));
        }

        // Les terres éclairées à l'or : à l'accueil, au siège des départs conseillés, ce que leur pays y tient, sauf celui du pays montré, que la carte cerne déjà tout entier ;
        // la terre où l'armée tenue irait ; pendant une paix, celles qui changeraient de main.
        IEnumerable<(long terre, string pays)> AEclairer()
        {
            if (!Accueil.Ouvert) return (Armee.Vers is long but ? new[] { but } : Volet.Montree == Paix.Page ? Paix.Terres : Enumerable.Empty<long>()).Select(t => (t, (string)null));
            return Partie?.Monde != null && Partie.Monde.Presente ? Accueil.Conseilles().Where(f => f.Siege.CellId != null && f.Pays.Id != carte.PaysDesigne).Select(f => (f.Siege.CellId.Value, f.Pays.Id)) : Enumerable.Empty<(long, string)>();
        }
        // La surbrillance est une teinte du terrain lui-même : le relief et les frontières s'y lisent toujours. Reposée seulement si l'ensemble, ou la carte, change ; une terre
        // que la carte ne dessine pas n'en a pas.
        // La terre sous la souris s'éclaircit, sauf sous une armée ou le signe d'une bataille, qui passent devant elle ; à l'accueil, tout le pays montré se cerne.
        void Eclairer()
        {
            long? souris = laGuerre.SousLaSouris != null || calques.Batailles.SousLaSouris != null ? null : fiche.Survolee?.CellId; carte.Survoler(souris); Armee.Apercevoir(souris, Time.realtimeSinceStartupAsDouble); carte.Designer(Accueil.Ouvert ? Accueil.Terre : null, SocleInterface.Couleur(CalquesCarte.MARQUE));
            // Le lieu que la souris désigne, sur la carte ou dans la page de sa province, s'entoure et s'allume des deux côtés.
            var designe = Province.Survole ?? (souris != null && !Accueil.Ouvert && Mouse.current != null ? LieuDessine(Mouse.current.position.ReadValue()) : null); carte.DesignerLeLieu(designe); Province.Eclairer(designe, carte.LieuChoisi);
            var terres = AEclairer().OrderBy(t => t.terre).ToArray(); string cle = string.Join(",", terres) + "|" + carte.CellulesServies; if (cle == ensembleEclaire) return; Eteindre(); ensembleEclaire = cle; foreach (var (terre, pays) in terres) if (carte.Eclairer(terre, SocleInterface.Couleur("or"), pays)) eclairees.Add(terre);
        }
        void Eteindre() { if (carte != null) foreach (long terre in eclairees) carte.Eteindre(terre); eclairees.Clear(); ensembleEclaire = null; }

        // --- L'ouverture ---------------------------------------------------------------------------------------------------------------------------

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Installer() { SceneManager.sceneLoaded -= Ouvrir; SceneManager.sceneLoaded += Ouvrir; Ouvrir(SceneManager.GetActiveScene(), LoadSceneMode.Single); }
        static void Ouvrir(Scene scene, LoadSceneMode mode)
        {
            if (scene.name != OuvertureDeLaCarte.SCENE) return;
            foreach (var carte in FindObjectsByType<CarteDessinee>(FindObjectsSortMode.None)) if (carte.gameObject.scene == scene && carte.GetComponent<CabinetDeCarte>() == null) carte.gameObject.AddComponent<CabinetDeCarte>();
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
