using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Interface
{
    // La guerre sur la carte : le pays de chaque terre (que les calques peignent, et dont le terrain trace la frontière),
    // le nom de chaque pays, couché sur le grand axe de sa terre (`NomsCourbes`), et les armées avec leur nombre et leur route, comme celle que le joueur vise. Tout vient de `/terres` et `/guerres`, lus hors du
    // fil principal toutes les PERIODE_S ; ici ne se fait que le dessin : aucun nombre du monde n'est calculé. Une absence se
    // dit dans la légende.
    public sealed class CarteDeLaGuerre : MonoBehaviour
    {
        public const string NOMS = "Noms des pays", ROYAUMES = "Noms des royaumes", ARMEES = "Armées de la carte", FIGURINE = "Figurine", SOCLE = "Socle", VISEE = "Marche visée";
        const string PREFIXE_D_ARMEE = "Armée ";
        public const float PERIODE_S = 2f;
        // Au-dessus du sol, là où chaque chose se pose : les routes au-dessus des flèches (0,56), la marche visée au-dessus d'elles ; les armées sur le sol ;
        // leurs nombres au-dessus des villes (1). Une armée ne descend jamais sous `MIN_PX` pixels de large à l'écran, et son nombre se range au nord d'elle, à
        // `MARGE_DU_NOMBRE_PX` pixels de son socle : au sud, le nom du bourg où elle se tient reste lisible. Une route garde sa largeur à l'écran, et s'arrête à `RETRAIT_PX` pixels de son but.
        public const float HAUTEUR_ROUTE = 0.58f, HAUTEUR_VISEE = 0.62f, HAUTEUR_ARMEE = 0f, HAUTEUR_NOM = 1.1f;
        public const float LARGEUR_ROUTE_PX = 5f, LARGEUR_VISEE_PX = 8f, MIN_PX = 34f, MARGE_DU_NOMBRE_PX = 20f, RETRAIT_PX = 12f;
        // De près, quand les bourgs sont dessinés, une armée ne se plante pas sur leurs maisons : elle se tient au bord de celui où le monde la met, sur le sol même, et ne passe
        // pas `MAX_PX_DE_PRES` pixels de large. Une deuxième campe en face, les suivantes plus au nord, de `ENTRE_LES_CAMPS` degrés chacune.
        public const float MAX_PX_DE_PRES = 104f; const float ENTRE_LES_CAMPS = 50f;
        // Le corps du texte posé d'un nombre ; l'écran en montre la plaque (`PlaqueDArmee`).
        const float TAILLE_NOMBRE = 3.5f; const int POLICE = 64;
        // De très loin, on ne lit que les pays sans suzerain : entre ces km par pixel d'un écran de `CalquesCarte.ECRAN_DE_REFERENCE_PX` pixels de haut, les noms des vassaux
        // s'effacent, et les petites lignes sous tous les noms ; puis celui d'un suzerain se couche sur toutes les terres qui relèvent de lui. Au bout, seules les capitales des souverains restent.
        public const float ROYAUMES_DE = 1.38f, ROYAUMES_A = VillesDeCarte.KM_PAR_PIXEL_DES_VASSAUX;
        static readonly NomCourbe[] AUCUN_NOM = new NomCourbe[0];
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10); static readonly Quaternion VERS_LE_BAS = Quaternion.Euler(90, 0, 0);

        public Func<Lecture<TerresDeLaCarte>> LecteurTerres;
        public Func<Lecture<GuerresLues>> LecteurGuerres;
        public TerresDeLaCarte Terres { get; private set; }
        public string AbsenceDesTerres { get; private set; }
        public GuerresLues Guerres { get; private set; }
        public string AbsenceDesGuerres { get; private set; }
        // Change quand le pays ou le nom d'une terre change, ou quand les terres deviennent absentes : les calques recolorent alors.
        public int Version { get; private set; }
        public int CotesDeFrontiere { get; private set; }
        // Le relevé des armées et de ce qui n'a pas été lu, une ligne chacun ; vide tant que rien ne l'est.
        public string TexteLegende { get; private set; } = "";
        public bool LectureEnVol => (vol != null && !vol.IsCompleted) || (calcul != null && !calcul.IsCompleted);
        public IReadOnlyList<NomCourbe> NomsDesPays => ecriture != null ? ecriture.Noms : AUCUN_NOM;
        public NomsCourbes Ecriture => ecriture;
        // Les noms des suzerains sur leurs terres et celles de leurs vassaux, que la vue de très loin montre à la place des leurs.
        public IReadOnlyList<NomCourbe> NomsDesRoyaumes => royaumes != null ? royaumes.Noms : AUCUN_NOM;
        // Ce que cette vue montre des royaumes, de 0 (les pays, chacun à son nom) à 1.
        public float DeTresLoin { get; private set; }
        public IReadOnlyList<TextMesh> NombresDesArmees => nombres;
        // Une armée dessinée : le texte posé de son nombre, la couleur de son pays et le signe de ce qu'elle fait.
        public readonly struct ArmeePosee
        {
            public readonly long Id; public readonly TextMesh Nombre; public readonly Color Pays; public readonly string Signe; public readonly bool AuSiege;
            public ArmeePosee(long id, TextMesh nombre, Color pays, string signe, bool auSiege) { Id = id; Nombre = nombre; Pays = pays; Signe = signe; AuSiege = auSiege; }
        }
        public IReadOnlyList<ArmeePosee> ArmeesPosees => posees;
        // L'armée que le joueur tient, dont la plaque est cerclée ; et la place de chaque plaque montrée, en pixels de l'écran : un clic dessus prend l'armée.
        public long? Tenue; public IDictionary<long, Rect> Plaques => plaques;
        // L'armée sous la souris : sa plaque se cercle aussi.
        public long? SousLaSouris;
        // Les dernières couleurs données aux pays, qui restent quand les terres manquent. Une carte rouverte reçoit celles d'avant : un pays ne change pas de teinte
        // parce que la carte s'est fermée. Avant que le voisinage soit connu, les couleurs ne valent que pour l'instant et ne se gardent pas.
        public CouleursDesPays Dernieres { get; set; }

        CarteDessinee carte; VillesDeCarte villes; CabinetDeCarte cabinet; VoisinageDeCarte voisinage; List<(long, long, long, long)> lieuxQuiSeTouchent; string echecDuVoisinage;
        Task<(VoisinageDeCarte voisinage, List<(long, long, long, long)> lieux)> calcul;
        Task<(Lecture<TerresDeLaCarte> terres, Lecture<GuerresLues> guerres)> vol; double prochaine;
        string cleDesTerres; bool aRetracer; NomsCourbes ecriture, royaumes; readonly HashSet<string> suzerains = new HashSet<string>(); readonly List<Rect> aEviter = new List<Rect>(); Transform racineDesArmees; readonly Dictionary<long, RouteDeCarte> routes = new Dictionary<long, RouteDeCarte>(); readonly Mesh[] formes = new Mesh[4]; Mesh socle; readonly Dictionary<PlanDeBourg, int> campees = new Dictionary<PlanDeBourg, int>();
        readonly Dictionary<Color, Material> mats = new Dictionary<Color, Material>();
        readonly List<TextMesh> nombres = new List<TextMesh>(); readonly List<ArmeePosee> posees = new List<ArmeePosee>(); readonly Dictionary<long, Rect> plaques = new Dictionary<long, Rect>();
        RouteDeCarte visee; long? armeeVisee; MarcheLue marcheVisee; Vector3? departVise; int carteVisee = -1;
        readonly List<UnityEngine.Object> crees = new List<UnityEngine.Object>();

        public void Installer() { carte = GetComponent<CarteDessinee>(); }
        void Update() => Pas(Time.realtimeSinceStartupAsDouble);
        void LateUpdate() => SuivreLaVue();
        void OnDestroy() { ecriture?.Dispose(); royaumes?.Dispose(); ecriture = royaumes = null; foreach (var route in routes.Values) Detruire(route.Maillage); routes.Clear(); foreach (var o in crees) Detruire(o); crees.Clear(); mats.Clear(); }
        // Où une armée se dessine à l'écran, à la dernière vue réglée : x et y en pixels, z le rayon de sa figurine en pixels ; nul derrière la caméra.
        static Vector3? Place(Transform armee, Camera camera)
        {
            Transform figurine = armee.Find(FIGURINE); float kmParPixel = FormesDeCarte.KmParPixel(camera, figurine.position); if (kmParPixel <= 0f) return null;
            Vector3 ecran = camera.WorldToScreenPoint(figurine.position); return new Vector3(ecran.x, ecran.y, FormesDeCarte.RAYON_DE_L_ARMEE_KM * figurine.localScale.x / kmParPixel);
        }
        // Ce qui se cache sous une armée lit ici la place de chacune.
        public void PlacesDesArmees(Camera camera, List<Vector3> places)
        {
            if (racineDesArmees == null || camera == null) return; foreach (Transform armee in racineDesArmees) if (Place(armee, camera) is Vector3 ici) places.Add(ici);
        }
        // L'armée dessinée sous ce point de l'écran, la plus proche s'il y en a deux ; nulle si aucune figurine ne l'atteint.
        public long? ArmeeSous(Camera camera, Vector2 ecran)
        {
            if (racineDesArmees == null || camera == null) return null; foreach (var plaque in plaques) if (plaque.Value.Contains(ecran)) return plaque.Key;
            long? sous = null; float pres = float.PositiveInfinity;
            foreach (Transform armee in racineDesArmees)
            {
                if (!(Place(armee, camera) is Vector3 ici)) continue; float loin = Vector2.Distance(ici, ecran); if (loin > ici.z || loin >= pres) continue;
                if (long.TryParse(armee.name.Substring(PREFIXE_D_ARMEE.Length), NumberStyles.None, CultureInfo.InvariantCulture, out long id)) { sous = id; pres = loin; }
            }
            return sous;
        }
        // Les noms des pays se règlent sur la vue du moment : une fois la caméra posée pour l'image. Ils évitent d'abord les capitales
        // montrées à l'image d'avant (`VillesDeCarte.EmprisesDesCapitales`) : une capitale passe devant le nom d'un pays. De près, ils s'effacent : ce sont ceux des lieux qui se lisent.
        public void SuivreLaVue()
        {
            if (carte == null) return; if (carte.camera != null) carte.Sol?.Regler(carte.camera);
            if (villes == null) villes = GetComponent<VillesDeCarte>();
            if (carte.camera != null && ecriture != null)
            {
                string duJoueur = PaysDuJoueur; IReadOnlyList<Rect> capitales = villes != null ? villes.EmprisesDesCapitales : null; float reste = carte.Sol == null ? 1f : 1f - carte.Sol.DePres;
                DeTresLoin = Mathf.InverseLerp(ROYAUMES_DE, ROYAUMES_A, VillesDeCarte.KmParPixelVise(carte, carte.camera) * carte.camera.pixelHeight / CalquesCarte.ECRAN_DE_REFERENCE_PX);
                // Les uns s'effacent avant que les autres ne paraissent : jamais deux noms l'un sur l'autre.
                float desPays = 1f - Mathf.SmoothStep(0f, 1f, 2f * DeTresLoin), desRoyaumes = Mathf.SmoothStep(0f, 1f, 2f * DeTresLoin - 1f);
                ecriture.PaysDuJoueur = royaumes.PaysDuJoueur = duJoueur; ecriture.ResteDesPetites = desPays; if (NomsMontres) ecriture.Eviter(carte.camera, capitales);
                // Un souverain sans vassal garde son nom à toute hauteur ; le joueur aussi, dont un royaume qui l'enjambe s'écarte.
                aEviter.Clear(); if (capitales != null) aEviter.AddRange(capitales);
                foreach (NomCourbe nom in ecriture.Noms)
                {
                    bool vassal = Terres?.SuzerainDe(nom.Pays) != null, cede = nom.Pays != duJoueur && vassal || suzerains.Contains(nom.Pays); nom.Reste = cede ? reste * desPays : reste;
                    if (DeTresLoin > 0f && vassal && !cede) ecriture.Places(carte.camera, nom, aEviter);
                }
                foreach (NomCourbe nom in royaumes.Noms) nom.Reste = reste * desRoyaumes; if (NomsMontres && DeTresLoin > 0f) royaumes.Eviter(carte.camera, aEviter);
                ecriture.Suivre(carte.camera); royaumes.Suivre(carte.camera);
            }
            if (carte.camera == null) return;
            campees.Clear(); foreach (ArmeePosee armee in posees) Camper(armee, carte.camera); if (visee != null && armeeVisee == null) visee.Suivre(carte.camera);
        }
        // Une armée à l'échelle de la vue, là où elle se lit : son socle s'efface à mesure que les bourgs paraissent, son nombre se range au-dessus d'elle, et sa route en part.
        void Camper(ArmeePosee posee, Camera camera)
        {
            const float RAYON = FormesDeCarte.RAYON_DE_L_ARMEE_KM; Transform armee = posee.Nombre.transform.parent, figurine = armee.Find(FIGURINE), pied = armee.Find(SOCLE); Vector3 ici = armee.localPosition;
            float pres = carte.Sol == null ? 0f : carte.Sol.DePres, km = FormesDeCarte.KmParPixel(camera, armee.position), echelle = FormesDeCarte.EchellePourLEcran(camera, armee.position, RAYON, MIN_PX);
            if (km > 0f) echelle = Mathf.Lerp(echelle, Mathf.Min(echelle, MAX_PX_DE_PRES * km / (2f * RAYON)), pres);
            Vector2 place = pres > 0f ? AuBord(new Vector2(ici.x, ici.z), FormesDeCarte.DEMI_TROUPE_KM * echelle, pres) : new Vector2(ici.x, ici.z); Vector3 camp = carte.SurLeSol(place.x, place.y, HAUTEUR_ARMEE) - ici;
            var forme = figurine.GetComponent<MeshFilter>(); Mesh voulue = Forme(posee.AuSiege, pres > 0f); if (forme.sharedMesh != voulue) forme.sharedMesh = voulue; figurine.localPosition = camp; figurine.localScale = Vector3.one * echelle;
            bool montre = pres > 0f && pres < 1f; if (pied.gameObject.activeSelf != montre) pied.gameObject.SetActive(montre); pied.localPosition = camp; pied.localScale = Vector3.one * echelle * Mathf.Max(1f - pres, 1e-3f);
            // Au nord de son socle ; de près, vue de biais, au-dessus de sa bannière.
            Vector3 nombre = camp + new Vector3(0f, HAUTEUR_NOM, Mathf.Lerp(RAYON, FormesDeCarte.DEMI_TROUPE_KM, pres) * echelle);
            if (pres > 0f) { Vector3 banniere = camp + FormesDeCarte.TETE_DE_LA_BANNIERE * echelle, haut = carte.transform.InverseTransformDirection(camera.transform.up); if (Vector3.Dot(banniere - nombre, haut) > 0f) nombre = banniere; }
            nombre.z += MARGE_DU_NOMBRE_PX * km; posee.Nombre.transform.localPosition = nombre;
            float troupe = pres * FormesDeCarte.DEMI_TROUPE_KM * echelle; if (routes.TryGetValue(posee.Id, out var route)) Mener(route); if (visee != null && armeeVisee == posee.Id) Mener(visee);
            void Mener(RouteDeCarte trait) { if (!trait.Montree) return; trait.Partir(place); trait.Suivre(camera, troupe, CouvertPar(trait.Point(trait.Longueur))); }
        }
        // Ce que couvre du sol le bourg dessiné là, en km ; zéro là où la vue n'en montre aucun.
        float CouvertPar(Vector2 place) => carte.BourgDessineEn(place.x, place.y) is (PlanDeBourg _, float rayon) ? rayon : 0f;
        // Où se tient une armée qui couvre `demi` km de chaque côté : à sa place, ou au bord du bourg dessiné là, du côté où il n'a pas son château.
        Vector2 AuBord(Vector2 place, float demi, float pres)
        {
            if (!(carte.BourgDessineEn(place.x, place.y) is (PlanDeBourg bourg, float couvert))) return place;
            var centre = new Vector2(bourg.X, bourg.Z); Vector2 du = place - centre; float loin = couvert + demi, ecart = du.magnitude; if (ecart >= loin) return place;
            if (ecart > couvert) return Vector2.Lerp(place, centre + du * (loin / ecart), pres);
            campees.TryGetValue(bourg, out int deja); campees[bourg] = deja + 1; float cote = bourg.Motif.est > 0f == (deja % 2 == 0) ? -1f : 1f, monte = deja / 2 * ENTRE_LES_CAMPS * Mathf.Deg2Rad;
            return Vector2.Lerp(place, centre + loin * new Vector2(cote * Mathf.Cos(monte), Mathf.Sin(monte)), pres);
        }

        // La marche que le joueur vise, dessinée avant qu'il la confirme : de l'armée aux étapes que le monde en dit. Sans armée, ou refusée, rien ne se dessine. Refaite seulement
        // quand la marche, la place de l'armée ou la carte change.
        public void Viser(long? armee, MarcheLue marche)
        {
            Vector3? depart = armee is long id && marche != null && marche.Refus == null && Guerres?.Armees.FirstOrDefault(a => a.Identifiant == id) is ArmeeLue la ? carte.PositionSurLaCarte(la.Point, HAUTEUR_VISEE) : null;
            if (depart == null) { armeeVisee = null; marcheVisee = null; departVise = null; visee?.Retirer(); return; }
            if (armeeVisee == armee && ReferenceEquals(marcheVisee, marche) && departVise == depart && carteVisee == carte.CellulesServies) return; armeeVisee = armee; marcheVisee = marche; departVise = depart; carteVisee = carte.CellulesServies;
            if (visee == null) { visee = new RouteDeCarte(carte, transform, VISEE, HAUTEUR_VISEE, LARGEUR_VISEE_PX, MIN_PX / 2f, RETRAIT_PX, SocleInterface.Couleur("encre")); crees.Add(visee.Objet.gameObject); crees.Add(visee.Maillage); }
            visee.Poser(Vector3.zero, Chemin(depart.Value, marche.Etapes), Mat(SocleInterface.Couleur("or"))); SuivreLaVue();
        }
        public bool EnVisee => visee != null && visee.Montree;
        public RouteDeCarte RouteVisee => visee;
        // La route dessinée de cette armée ; nulle si elle n'est pas dessinée, vide si elle ne marche pas.
        public RouteDeCarte RouteDe(long armee) => routes.TryGetValue(armee, out var route) ? route : null;

        // Les couleurs des pays lus (`CouleursDesPays`), refaites quand les pays des terres ou leur voisinage changent ; nulles tant que les terres ne sont pas lues.
        public CouleursDesPays Couleurs { get; private set; }
        // Change quand une couleur ou un liseré de pays change : les calques repeignent alors.
        public int Coloriage { get; private set; }
        // Le pigment d'un pays et son liseré ; ceux tirés de son identifiant tant que les pays ne sont pas coloriés, le gris d'une terre sans pays pour null.
        public Color CouleurDuPays(string id) => Couleurs != null ? Couleurs.Couleur(id) : id == null ? CouleursDesPays.SansPays : CouleursDesPays.Repli(id);
        public Color LisereDuPays(string id) => Couleurs != null ? Couleurs.Lisere(id) : CalquesCarte.LisereDuPigment(CouleurDuPays(id));
        // Le pigment d'une terre : celui de son pays, le gris d'une terre sans pays ; null tant que les terres ne sont pas lues.
        public Color? CouleurDe(long cellId) => Terres == null ? (Color?)null : CouleurDuPays(Terres.PaysDe(cellId));
        // Le pays d'une maison : celui des terres dont elle tient le bourg ; une maison sans bourg est son propre pays.
        public string PaysDeLaMaison(string maison) => PaysDeLaMaison(Terres, maison);
        public static string PaysDeLaMaison(TerresDeLaCarte terres, string maison) => terres?.Terres.FirstOrDefault(t => t.Maitre == maison)?.Pays ?? maison;
        // La maison du joueur, telle que la partie servie au cabinet la dit (`/monde`) ; nulle avant le choix d'un pays. Lue, jamais touchée.
        public Func<string> LecteurDuJoueur;
        string MaisonDuJoueur()
        {
            if (LecteurDuJoueur != null) return LecteurDuJoueur();
            if (cabinet == null) cabinet = GetComponent<CabinetDeCarte>();
            var partie = cabinet != null ? cabinet.Partie : null; var monde = partie?.Monde;
            return monde != null && monde.Presente ? monde.Donnees.MaisonDuJoueur : null;
        }
        // Le pays du joueur : celui des terres dont sa maison tient le bourg ; nul avant le choix d'un pays ou tant que les terres ne sont pas lues.
        // Son nom ne descend jamais sous une taille lisible (`NomsCourbes.PaysDuJoueur`).
        public string PaysDuJoueur { get { string maison = MaisonDuJoueur(); return maison == null || Terres == null ? null : PaysDeLaMaison(Terres, maison); } }
        // Les noms des pays se montrent-ils : cachés, ils ne se dessinent plus et ne réservent plus la place de leurs lettres.
        public bool NomsMontres { get; private set; } = true;
        public void MontrerLesNoms(bool montres) { NomsMontres = montres; ecriture?.Racine.gameObject.SetActive(montres); royaumes?.Racine.gameObject.SetActive(montres); }
        // La place des lettres des noms de pays lisibles, quand ils se montrent : un nom de ville ou de l'atlas ne s'écrit pas dessus.
        public void ReserverLesNoms(Camera camera, List<Rect> places) { if (!NomsMontres) return; ecriture?.Reserver(camera, places); royaumes?.Reserver(camera, places); }
        public bool Possede(Transform t) => (ecriture != null && (t.IsChildOf(ecriture.Racine) || t.IsChildOf(royaumes.Racine))) || (racineDesArmees != null && t.IsChildOf(racineDesArmees)) || (visee != null && t == visee.Objet);
        public static string Nombre(ArmeeLue armee) => TexteDuMonde.Nombre(armee.Hommes) + (armee.Hommes > 1 ? " hommes" : " homme") + (armee.Siege != null ? " · siège" : "");
        // Ce que sa plaque écrit : le nombre seul, à côté du signe de ce qu'elle fait.
        public static string Compte(ArmeeLue armee) => TexteDuMonde.Nombre(armee.Hommes);
        public static string Signe(ArmeeLue armee) => armee.Siege != null ? "AlertesEtOrdres/siege" : armee.Destination != null ? "AlertesEtOrdres/marche" : "AlertesEtOrdres/camp";

        public void Pas(double t)
        {
            if (carte == null) return;
            if (calcul != null && calcul.IsCompleted)
            {
                if (calcul.IsFaulted) echecDuVoisinage = calcul.Exception.GetBaseException().Message; else { (voisinage, lieuxQuiSeTouchent) = calcul.Result; aRetracer = true; }
                calcul = null; Ecrire();
            }
            if (voisinage == null && calcul == null && echecDuVoisinage == null && carte.Lue != null && carte.Origine is PointCarte origine)
            {
                // Le voisinage des terres, et les lieux qui se touchent sur le terrain quand il est posé.
                var lue = carte.Lue; var terrain = carte.Terrain; calcul = Task.Run(() => (new VoisinageDeCarte(lue, origine), terrain != null ? CouleursDesPays.LieuxQuiSeTouchent(terrain, lue) : null));
            }
            if (vol != null && vol.IsCompleted) { var fini = vol; vol = null; Appliquer(fini); }
            if (aRetracer) Retracer();
            if (vol != null || t < prochaine || carte.PositionSurLaCarte(default, 0f) == null) return;
            prochaine = t + PERIODE_S;
            var lireTerres = LecteurTerres ?? LireTerres; var lireGuerres = LecteurGuerres ?? LireGuerres;
            vol = Task.Run(() => (SansFaute(lireTerres, "terres"), SansFaute(lireGuerres, "guerres")));
        }

        Lecture<TerresDeLaCarte> LireTerres() { using (var c = new ClientGuerre(carte.port, DELAI)) return c.LireTerres(); }
        Lecture<GuerresLues> LireGuerres() { using (var c = new ClientGuerre(carte.port, DELAI)) return c.LireGuerres(); }
        static Lecture<T> SansFaute<T>(Func<Lecture<T>> lire, string quoi) where T : class
        {
            try { return lire() ?? Lecture<T>.Absent(quoi + " : aucune lecture rendue"); }
            catch (Exception e) { return Lecture<T>.Absent(quoi + " : " + e.GetBaseException().Message); }
        }

        void Appliquer(Task<(Lecture<TerresDeLaCarte> terres, Lecture<GuerresLues> guerres)> fini)
        {
            var (terres, guerres) = fini.IsFaulted ? (Lecture<TerresDeLaCarte>.Absent("terres : " + fini.Exception.GetBaseException().Message),
                Lecture<GuerresLues>.Absent("guerres : " + fini.Exception.GetBaseException().Message)) : fini.Result;
            if (terres.Presente)
            {
                Terres = terres.Donnees; AbsenceDesTerres = null; string cle = Cle(Terres);
                if (cle != cleDesTerres) { cleDesTerres = cle; Version++; aRetracer = true; }
            }
            else
            {
                AbsenceDesTerres = terres.Absence;
                if (Terres != null) { Terres = null; cleDesTerres = null; Version++; aRetracer = true; }
            }
            if (guerres.Presente) { Guerres = guerres.Donnees; AbsenceDesGuerres = null; } else { Guerres = null; AbsenceDesGuerres = guerres.Absence; }
            DessinerLesArmees(); Ecrire();
        }

        static string Cle(TerresDeLaCarte terres)
        {
            var sb = new StringBuilder();
            foreach (var t in terres.Terres)
            {
                sb.Append(t.CellId.ToString(CultureInfo.InvariantCulture)).Append(':').Append(t.Pays);
                foreach (var lieu in t.AutresPays) sb.Append(',').Append(lieu.Rang.ToString(CultureInfo.InvariantCulture)).Append(':').Append(lieu.Pays); // un lieu qui change seul de pays change la clé
                sb.Append(';');
            }
            foreach (var p in terres.Pays) sb.Append('|').Append(p.Id).Append('=').Append(p.Nom).Append('/').Append(p.Maison?.Nom).Append('<').Append(p.Suzerain).Append('&').Append(p.Ensemble); // un lien qui change recolore
            return sb.ToString();
        }

        // Le compte des frontières et les noms, refaits seulement quand les pays des terres changent (ou quand le voisinage arrive).
        void Retracer()
        {
            aRetracer = false;
            CompterLesFrontieres(); Colorier(); NommerLesPays();
        }

        // Les couleurs des pays, d'après leurs voisinages servis ; celles d'avant restent tant qu'elles sont permises. Les armées se repeignent quand une couleur change.
        void Colorier()
        {
            CouleursDesPays neuves = Terres == null ? null : CouleursDesPays.Colorier(Terres, CouleursDesPays.VoisinsDesPays(Terres, voisinage?.Cotes, lieuxQuiSeTouchent), Dernieres);
            if (neuves != null && (voisinage != null || echecDuVoisinage != null)) Dernieres = neuves;
            if (neuves == null ? Couleurs == null : neuves.MemesCouleurs(Couleurs)) { Couleurs = neuves ?? Couleurs; return; }
            Couleurs = neuves; Coloriage++; DessinerLesArmees();
        }

        // Les côtés servis qui séparent deux pays. Le terrain trace leur frontière ; il ne s'en tient ici que le compte.
        void CompterLesFrontieres()
        {
            int n = 0;
            if (voisinage != null && Terres != null)
                foreach (var cote in voisinage.Cotes) if (Terres.PaysDe(cote.Dedans) != Terres.PaysDe(cote.Dehors)) n++;
            CotesDeFrontiere = n;
        }

        // Un nom par pays, et sa maison puis son suzerain en petit dessous, sur le plus grand morceau d'un seul tenant de ses lieux : le tracé vient du terrain posé et du
        // pays servi de chaque lieu (celui de `autres_pays`, sinon celui de sa terre), comme les couleurs, et se refait donc quand un lieu change de pays.
        void NommerLesPays()
        {
            suzerains.Clear();
            if (carte.Terrain == null || carte.Lue == null || Terres == null) { ecriture?.Ecrire(new (string, string, TraceDeNom)[0]); royaumes?.Ecrire(new (string, string, TraceDeNom)[0]); return; }
            if (ecriture == null) { ecriture = Plume(NOMS); royaumes = Plume(ROYAUMES); }
            var rangs = new Dictionary<string, int>(); for (int k = 0; k < Terres.Pays.Count; k++) rangs[Terres.Pays[k].Id] = k;
            TerrainDeCarte terrain = carte.Terrain; var pays = new int[terrain.NombreDeLieux];
            for (int l = 0; l < pays.Length; l++)
            {
                string id = Terres.PaysDuLieu(carte.Lue.Cellules[terrain.CelluleDuLieu(l)].CellId, terrain.RangDuLieu(l));
                pays[l] = id != null && rangs.TryGetValue(id, out int k) ? k : -1;
            }
            Dictionary<int, TraceDeNom> traces = TraceDesNoms.Tracer(terrain, pays);
            // Un nom qui s'écarte d'une capitale reste sur la terre de son pays, lue comme son tracé : le pays du lieu sous le point.
            var paysDesLieux = pays; var parRang = Terres.Pays.Select(p => p.Id).ToList();
            ecriture.SurSaTerre = (id, p) => { ushort n = terrain.LieuEn(p.x, p.y); if (n == 0) return false; int k = paysDesLieux[n - 1]; return k >= 0 && parRang[k] == id; };
            // Le nom servi du pays, jamais un nom de remplacement : un pays que le monde ne nomme pas n'a pas de nom sur la carte.
            // En petit dessous, celui de sa maison quand il diffère.
            // Un vassal porte aussi, plus petit, « vassal de » son suzerain, tel que le monde le nomme.
            ecriture.Ecrire(Terres.Pays.Select((p, k) => (p.Id, p.Nom, p.Maison?.Nom, Terres.NomDuPays(p.Suzerain), traces.TryGetValue(k, out TraceDeNom trace) ? trace : null)));
            // De très loin, le nom de chaque suzerain, seul, sur toutes les terres dont la chaîne des suzerains remonte à lui.
            var tetes = new int[Terres.Pays.Count]; for (int k = 0; k < tetes.Length; k++) { tetes[k] = rangs[Tete(Terres.Pays[k].Id)]; if (tetes[k] != k) suzerains.Add(Terres.Pays[tetes[k]].Id); }
            var desTetes = new int[pays.Length]; for (int l = 0; l < pays.Length; l++) desTetes[l] = pays[l] >= 0 && suzerains.Contains(Terres.Pays[tetes[pays[l]]].Id) ? tetes[pays[l]] : -1;
            Dictionary<int, TraceDeNom> grands = suzerains.Count > 0 ? TraceDesNoms.Tracer(terrain, desTetes, TraceDesNoms.ALLONGEMENT_D_UN_ROYAUME) : new Dictionary<int, TraceDeNom>();
            royaumes.SurSaTerre = (id, p) => { ushort n = terrain.LieuEn(p.x, p.y); if (n == 0) return false; int k = desTetes[n - 1]; return k >= 0 && parRang[k] == id; };
            royaumes.Ecrire(Terres.Pays.Select((p, k) => (p.Id, p.Nom, grands.TryGetValue(k, out TraceDeNom trace) ? trace : null)));
            // Un suzerain dont le royaume ne se nomme pas garde le nom de son pays.
            suzerains.IntersectWith(royaumes.Noms.Select(n => n.Pays));
            SuivreLaVue();
        }
        NomsCourbes Plume(string racine)
        {
            var plume = new NomsCourbes(transform, SocleInterface.Police(titre: true), SocleInterface.Couleur("encre"), SocleInterface.Couleur("papier"), p => carte.SurLeSol(p.x, p.y, NomsCourbes.HAUTEUR));
            plume.Racine.name = racine; plume.Racine.gameObject.SetActive(NomsMontres); return plume;
        }
        // Le haut de la chaîne des suzerains d'un pays ; une chaîne qui boucle s'arrête où elle recommence.
        string Tete(string id) { var vus = new HashSet<string> { id }; for (string s = Terres.SuzerainDe(id); s != null && vus.Add(s); s = Terres.SuzerainDe(s)) id = s; return id; }

        // Une armée par figurine, posée sur le sol à sa place : sa bannière à la couleur de son pays, un carré de piquiers quand
        // elle marche ou des tentes quand elle assiège, son nombre au nord et sa route servie, d'étape en étape, à la même couleur.
        void DessinerLesArmees()
        {
            var garder = new HashSet<string>(); posees.Clear();
            if (Guerres != null)
                foreach (var armee in Guerres.Armees)
                {
                    if (!(carte.PositionSurLaCarte(armee.Point, HAUTEUR_ARMEE) is Vector3 ici)) continue;
                    if (racineDesArmees == null) { racineDesArmees = new GameObject(ARMEES).transform; racineDesArmees.SetParent(transform, false); crees.Add(racineDesArmees.gameObject); }
                    string nom = PREFIXE_D_ARMEE + armee.Identifiant.ToString(CultureInfo.InvariantCulture); garder.Add(nom);
                    var objet = racineDesArmees.Find(nom) ?? Poser(nom); if (!routes.TryGetValue(armee.Identifiant, out var route)) routes.Add(armee.Identifiant, route = new RouteDeCarte(carte, objet, "Route", HAUTEUR_ROUTE, LARGEUR_ROUTE_PX, MIN_PX / 2f, RETRAIT_PX, SocleInterface.Couleur("encre")));
                    objet.localPosition = ici;
                    Color pays = CouleurDuPays(PaysDeLaMaison(armee.Maison)); foreach (string partie in new[] { FIGURINE, SOCLE }) objet.Find(partie).GetComponent<MeshRenderer>().sharedMaterial = Mat(pays);
                    var nombre = objet.Find("Nombre").GetComponent<TextMesh>(); nombre.text = Compte(armee); posees.Add(new ArmeePosee(armee.Identifiant, nombre, pays, Signe(armee), armee.Siege != null));
                    route.Poser(ici, Chemin(ici, armee.Etapes), Mat(pays));
                }
            nombres.Clear(); foreach (long partie in plaques.Keys.Where(id => posees.All(p => p.Id != id)).ToList()) plaques.Remove(partie);
            foreach (long partie in routes.Keys.Where(id => posees.All(p => p.Id != id)).ToList()) { Detruire(routes[partie].Maillage); routes.Remove(partie); }
            if (racineDesArmees == null) return;
            for (int i = racineDesArmees.childCount - 1; i >= 0; i--) { var e = racineDesArmees.GetChild(i); if (!garder.Contains(e.name)) Detruire(e.gameObject); }
            foreach (Transform e in racineDesArmees) if (garder.Contains(e.name)) nombres.Add(e.Find("Nombre").GetComponent<TextMesh>());
            SuivreLaVue();
        }

        // Les points d'une route, de l'armée à sa dernière étape ; une étape hors de la carte se saute.
        IEnumerable<Vector3> Chemin(Vector3 depuis, IEnumerable<PointCarte> etapes) { yield return depuis; foreach (var etape in etapes) if (carte.PositionSurLaCarte(etape, 0f) is Vector3 p) yield return p; }

        Transform Poser(string nom)
        {
            var objet = new GameObject(nom).transform; objet.SetParent(racineDesArmees, false);
            foreach (string partie in new[] { FIGURINE, SOCLE })
            {
                var piece = new GameObject(partie, typeof(MeshFilter), typeof(MeshRenderer)); piece.transform.SetParent(objet, false); var rendu = piece.GetComponent<MeshRenderer>(); rendu.shadowCastingMode = ShadowCastingMode.Off; rendu.receiveShadows = false;
                if (partie == SOCLE) { if (socle == null) crees.Add(socle = FormesDeCarte.SocleDArmee(SocleInterface.Couleur("encre"))); piece.GetComponent<MeshFilter>().sharedMesh = socle; piece.SetActive(false); }
            }
            var police = SocleInterface.Police(titre: true); var texte = new GameObject("Nombre").AddComponent<TextMesh>(); texte.transform.SetParent(objet, false);
            texte.transform.SetLocalPositionAndRotation(new Vector3(0f, HAUTEUR_NOM, FormesDeCarte.RAYON_DE_L_ARMEE_KM), VERS_LE_BAS);
            texte.font = police; texte.GetComponent<MeshRenderer>().sharedMaterial = police.material; texte.fontSize = POLICE; texte.characterSize = TAILLE_NOMBRE;
            texte.anchor = TextAnchor.MiddleCenter; texte.color = SocleInterface.Couleur("encre"); return objet;
        }
        Mesh Forme(bool siege, bool sansSocle)
        {
            int k = (siege ? 1 : 0) + (sansSocle ? 2 : 0); if (formes[k] == null) crees.Add(formes[k] = FormesDeCarte.Armee(siege, SocleInterface.Couleur("encre"), SocleInterface.Couleur("metal"), SocleInterface.Couleur("papier"), !sansSocle));
            return formes[k];
        }
        Material Mat(Color couleur) { if (!mats.TryGetValue(couleur, out var mat)) { mat = FormesDeCarte.Matiere(couleur); mats.Add(couleur, mat); crees.Add(mat); } return mat; }

        // Chaque armée nommée par son pays, et ce qui n'a pas été lu.
        void Ecrire()
        {
            var sb = new StringBuilder();
            if (AbsenceDesTerres != null) sb.Append("\nPays non lus : ").Append(TexteDuMonde.Absence(AbsenceDesTerres)).Append(". Couleurs des puissances du départ conservées.");
            if (echecDuVoisinage != null) sb.Append("\nFrontières non comptées : ").Append(TexteDuMonde.Absence(echecDuVoisinage));
            if (AbsenceDesGuerres != null) sb.Append("\nArmées non lues : ").Append(TexteDuMonde.Absence(AbsenceDesGuerres));
            else if (Guerres != null)
                foreach (var armee in Guerres.Armees)
                    sb.Append('\n').Append(Terres?.NomDuPays(PaysDeLaMaison(armee.Maison)) ?? "Armée d'un pays sans nom").Append(" : ").Append(Nombre(armee))
                        .Append(armee.Siege != null ? "" : armee.Destination != null ? ", en marche" : ", à l'arrêt");
            TexteLegende = sb.ToString();
        }

        static void Detruire(UnityEngine.Object o) { if (o == null) return; if (Application.isPlaying) Destroy(o); else DestroyImmediate(o); }
    }
}
