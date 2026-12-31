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
        public const string NOMS = "Noms des pays", ROYAUMES = "Noms des royaumes", ARMEES = "Armées de la carte", VISEE = "Marche visée";
        public const float PERIODE_S = 2f;
        // Au-dessus du sol, là où chaque chose se pose : les routes au-dessus des flèches (0,56), la marche visée au-dessus d'elles ; les armées sur le sol. Le nombre d'une armée se range
        // à `MARGE_DU_NOMBRE_PX` pixels au-dessus de sa bannière : dessous, le nom du bourg où elle se tient reste lisible. Une route garde sa largeur à l'écran ; elle part du bord de
        // l'armée, à `DEPART_PX` pixels au moins d'elle, et s'arrête à `RETRAIT_PX` pixels de son but.
        public const float HAUTEUR_ROUTE = 0.58f, HAUTEUR_VISEE = 0.62f, HAUTEUR_ARMEE = 0f;
        public const float LARGEUR_ROUTE_PX = 5f, LARGEUR_VISEE_PX = 8f, MARGE_DU_NOMBRE_PX = 18f, DEPART_PX = 12f, RETRAIT_PX = 12f;
        // De près, quand les bourgs sont dessinés, une armée est faite de figurines (`TroupesDeCarte`), et ne se plante pas sur leurs maisons : elle se tient au bord du bourg où le monde la
        // met. Une deuxième campe en face, les suivantes plus au nord, de `ENTRE_LES_CAMPS` degrés chacune. De loin, c'est un dessin à la plume de `COTE_PX` pixels de côté, sur un écran de
        // `CalquesCarte.ECRAN_DE_REFERENCE_PX` pixels de haut, qui se range à l'est de la ville qu'il couvrirait ; un deuxième à l'ouest. `DANS_LA_VILLE` : ce qu'il en recouvre, en part du sien.
        const float ENTRE_LES_CAMPS = 50f, DANS_LA_VILLE = 0.10f; public const float COTE_PX = 70f;
        // De très loin, on ne lit que les pays sans suzerain : entre ces km par pixel d'un écran de `CalquesCarte.ECRAN_DE_REFERENCE_PX` pixels de haut, les noms des vassaux
        // s'effacent, et les petites lignes sous tous les noms ; puis celui d'un suzerain se couche sur toutes les terres qui relèvent de lui. Au bout, seules les capitales des souverains restent.
        public const float ROYAUMES_DE = 1.38f, ROYAUMES_A = VillesDeCarte.KM_PAR_PIXEL_DES_VASSAUX;
        static readonly NomCourbe[] AUCUN_NOM = new NomCourbe[0];
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);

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
        // Les noms des royaumes, que la vue de très loin montre à la place de ceux de leurs pays : un suzerain sur ses terres et celles de ses vassaux, ou un souverain seul qui
        // s'y écrit au moins `GAIN_D_UN_ROYAUME` fois plus grand.
        public const float GAIN_D_UN_ROYAUME = 1.25f;
        public IReadOnlyList<NomCourbe> NomsDesRoyaumes => royaumes != null ? royaumes.Noms : AUCUN_NOM;
        // Le nom où un pays se lit à cette hauteur : le sien ou, de très loin, celui du royaume dont il est. Nul quand rien ne le nomme.
        public NomCourbe NomLu(string pays)
        {
            string tete = Terres != null && Terres.Pays.Any(p => p.Id == pays) ? Tete(Terres, pays) : pays; NomCourbe royaume = DeTresLoin >= 0.5f && (pays != PaysDuJoueur || pays == tete) ? NomsDesRoyaumes.FirstOrDefault(n => n.Pays == tete) : null;
            return royaume ?? NomsDesPays.FirstOrDefault(n => n.Pays == pays);
        }
        // Ce que cette vue montre des royaumes, de 0 (les pays, chacun à son nom) à 1.
        public float DeTresLoin { get; private set; }
        // De très loin, un royaume se lit à son nom avant l'écu de sa capitale : la place, en pixels, des lettres des noms qui n'en ont trouvé aucune entre les capitales. Elles s'y effacent.
        public IReadOnlyList<Rect> LettresImposees => imposees;
        readonly List<Rect> imposees = new List<Rect>();
        public IReadOnlyList<TextMesh> NombresDesArmees => nombres;
        public IReadOnlyList<ArmeePosee> ArmeesPosees => posees;
        // Les armes servies des pays ; sans elles, chaque écu et chaque bannière est uni.
        public Func<ArmesLues> LecteurDesArmes; ArmesLues armes;
        // L'armée que le joueur tient, dont la plaque est cerclée ; et la place de chaque plaque montrée, en pixels de l'écran : un clic dessus prend l'armée.
        public long? Tenue; public IDictionary<long, Rect> Plaques => plaques;
        // L'armée sous la souris : sa plaque se cercle aussi.
        public long? SousLaSouris;
        // Les dernières couleurs données aux pays, qui restent quand les terres manquent. Une carte rouverte reçoit celles d'avant : un pays ne change pas de teinte
        // parce que la carte s'est fermée. Avant que le voisinage soit connu, les couleurs ne valent que pour l'instant et ne se gardent pas.
        public CouleursDesPays Dernieres { get; set; }

        CarteDessinee carte; VillesDeCarte villes; CabinetDeCarte cabinet; VoisinageDeCarte voisinage; List<(long, long, long, long)> lieuxQuiSeTouchent; string echecDuVoisinage;
        Task<(VoisinageDeCarte voisinage, List<(long, long, long, long)> lieux)> calcul;
        Task<(Lecture<TerresDeLaCarte> terres, Lecture<GuerresLues> guerres, string cle, PaysTraces traces)> vol; double prochaine;
        string cleDesTerres; NomsCourbes ecriture, royaumes; readonly HashSet<string> cedent = new HashSet<string>(); readonly List<Rect> aEviter = new List<Rect>(); Transform racineDesArmees; TroupesDeCarte troupes; readonly Dictionary<PlanDeBourg, int> campees = new Dictionary<PlanDeBourg, int>(); readonly Dictionary<Vector3, int> rangees = new Dictionary<Vector3, int>();
        readonly Dictionary<Color, Material> mats = new Dictionary<Color, Material>();
        readonly List<TextMesh> nombres = new List<TextMesh>(); readonly List<ArmeePosee> posees = new List<ArmeePosee>(); readonly Dictionary<long, ArmeePosee> parId = new Dictionary<long, ArmeePosee>(); readonly Dictionary<long, Rect> plaques = new Dictionary<long, Rect>();
        RouteDeCarte visee; long? armeeVisee; MarcheLue marcheVisee; Vector3? departVise; int carteVisee = -1;
        readonly List<UnityEngine.Object> crees = new List<UnityEngine.Object>();

        public void Installer() { carte = GetComponent<CarteDessinee>(); }
        void Update() => Pas(Time.realtimeSinceStartupAsDouble);
        void LateUpdate() => SuivreLaVue();
        void OnDestroy()
        {
            ecriture?.Dispose(); royaumes?.Dispose(); ecriture = royaumes = null; if (carte != null && carte.Sol != null) carte.Sol.Dressees = null; foreach (var armee in parId.Values) Detruire(armee.Route.Maillage); parId.Clear(); posees.Clear();
            troupes?.Dispose(); troupes = null; foreach (var o in crees) Detruire(o); crees.Clear(); mats.Clear();
        }
        // Où une armée se dessine à l'écran, à la dernière vue réglée : x et y en pixels, z son rayon en pixels ; nul derrière la caméra.
        Vector3? Place(ArmeePosee armee, Camera camera)
        {
            Vector3 monde = carte.transform.TransformPoint(armee.Milieu); float km = FormesDeCarte.KmParPixel(camera, monde); if (km <= 0f || armee.RayonKm <= 0f) return null;
            Vector3 ecran = camera.WorldToScreenPoint(monde); return new Vector3(ecran.x, ecran.y, armee.RayonKm / km);
        }
        // Ce qui se cache sous une armée lit ici la place de chacune.
        public void PlacesDesArmees(Camera camera, List<Vector3> places) { if (camera != null) foreach (ArmeePosee armee in posees) if (Place(armee, camera) is Vector3 ici) places.Add(ici); }
        // L'armée dessinée sous ce point de l'écran, la plus proche s'il y en a deux ; nulle si aucune ne l'atteint.
        public long? ArmeeSous(Camera camera, Vector2 ecran)
        {
            if (camera == null) return null; foreach (var plaque in plaques) if (plaque.Value.Contains(ecran)) return plaque.Key;
            long? sous = null; float pres = float.PositiveInfinity;
            foreach (ArmeePosee armee in posees) { if (!(Place(armee, camera) is Vector3 ici)) continue; float loin = Vector2.Distance(ici, ecran); if (loin <= ici.z && loin < pres) { sous = armee.Id; pres = loin; } }
            return sous;
        }
        // Les noms des pays se règlent sur la vue du moment : une fois la caméra posée pour l'image. Ils évitent d'abord les capitales
        // montrées à l'image d'avant (`VillesDeCarte.PlacesDesCapitales`) : une capitale passe devant le nom d'un pays. De près, ils s'effacent : ce sont ceux des lieux qui se lisent.
        public void SuivreLaVue()
        {
            if (carte == null) return; if (carte.camera != null) carte.Sol?.Regler(carte.camera);
            if (villes == null) villes = GetComponent<VillesDeCarte>();
            if (carte.camera != null && ecriture != null)
            {
                string duJoueur = PaysDuJoueur; IReadOnlyList<Rect> capitales = villes != null ? villes.PlacesDesCapitales : null; imposees.Clear(); float reste = carte.Sol == null ? 1f : 1f - carte.Sol.DePres;
                DeTresLoin = Mathf.InverseLerp(ROYAUMES_DE, ROYAUMES_A, VillesDeCarte.KmParPixelVise(carte, carte.camera) * carte.camera.pixelHeight / CalquesCarte.ECRAN_DE_REFERENCE_PX);
                // Les uns s'effacent avant que les autres ne paraissent : jamais deux noms l'un sur l'autre.
                float desPays = 1f - Mathf.SmoothStep(0f, 1f, 2f * DeTresLoin), desRoyaumes = Mathf.SmoothStep(0f, 1f, 2f * DeTresLoin - 1f);
                ecriture.PaysDuJoueur = royaumes.PaysDuJoueur = duJoueur; ecriture.ResteDesPetites = desPays; if (NomsMontres) ecriture.Eviter(carte.camera, capitales);
                // Un souverain que rien n'agrandit garde son nom à toute hauteur ; le joueur aussi, dont un royaume qui l'enjambe s'écarte.
                aEviter.Clear(); if (capitales != null) aEviter.AddRange(capitales);
                IReadOnlyList<NomCourbe> pays = ecriture.Noms, grands = royaumes.Noms;
                for (int i = 0; i < pays.Count; i++)
                {
                    NomCourbe nom = pays[i]; bool vassal = Terres?.SuzerainDe(nom.Pays) != null, cede = nom.Pays != duJoueur && vassal || cedent.Contains(nom.Pays); nom.Reste = cede ? reste * desPays : reste;
                    if (DeTresLoin > 0f && vassal && !cede) ecriture.Places(carte.camera, nom, aEviter);
                }
                for (int i = 0; i < grands.Count; i++) grands[i].Reste = reste * desRoyaumes; if (NomsMontres && DeTresLoin > 0f) royaumes.Eviter(carte.camera, aEviter);
                ecriture.Suivre(carte.camera); royaumes.Suivre(carte.camera);
                if (NomsMontres) { Imposer(ecriture); Imposer(royaumes); }
            }
            if (carte.camera == null) return;
            if (posees.Count > 0)
            {
                float demi = carte.Sol != null ? carte.Sol.Demi : 0f, biais = Vector3.Angle(carte.camera.transform.forward, -carte.transform.up); campees.Clear(); rangees.Clear();
                troupes.Regler(carte.Sol == null ? 0f : carte.Sol.DePres, biais); foreach (ArmeePosee armee in posees) Camper(armee, carte.camera, demi, TroupesDeCarte.Penche(biais) * Mathf.Deg2Rad);
            }
            if (visee != null && armeeVisee == null) visee.Suivre(carte.camera);
        }
        void Imposer(NomsCourbes plume) { IReadOnlyList<NomCourbe> noms = plume.Noms; for (int i = 0; i < noms.Count; i++) if (noms[i].Impose && noms[i].Opacite > 0f) plume.Places(carte.camera, noms[i], imposees); }
        // Une armée à l'échelle de la vue, là où elle se lit : ses figurines paraissent avec les bourgs, son dessin avec les villes en miniature. Son nombre se range au-dessus de sa
        // bannière, et sa route en part. `penche` : de combien ses figurines se renversent.
        void Camper(ArmeePosee armee, Camera camera, float demi, float penche)
        {
            Vector3 ici = armee.Objet.localPosition; float km = FormesDeCarte.KmParPixel(camera, armee.Objet.position), pres = carte.Sol == null ? 0f : carte.Sol.DePres, ecran = camera.pixelHeight / CalquesCarte.ECRAN_DE_REFERENCE_PX;
            if (km <= 0f) { armee.Dresser(null, ici, 0f, false); armee.Dessiner(null, ici, 0f, false); armee.Couvrir(ici, 0f, ici); return; }
            Vector2 place = new Vector2(ici.x, ici.z), camp = place, dessinee = place; Vector3 haut = carte.transform.InverseTransformDirection(camera.transform.up), milieu = ici, tete = ici; float rayon = 0f, couvre = 0f;
            // De près : un groupe d'hommes au bord du bourg.
            float metre = TroupesDeCarte.PxParMetre(demi) * ecran * km; TroupesDeCarte.Groupe groupe = armee.Groupe(troupes);
            if (pres > 0f)
            {
                camp = AuBord(place, groupe.Demi * metre); groupe = armee.Tourner(troupes, camp, armee.Vers ?? place); couvre = rayon = groupe.Demi * metre; Vector3 debout = new Vector3(0f, Mathf.Cos(penche), Mathf.Sin(penche));
                milieu = carte.SurLeSol(camp.x, camp.y, HAUTEUR_ARMEE) + 0.9f * metre * debout; tete = carte.SurLeSol(camp.x + metre * groupe.Haut.x, camp.y + metre * groupe.Haut.z, HAUTEUR_ARMEE) + metre * groupe.Haut.y * debout;
            }
            armee.Dresser(groupe, carte.SurLeSol(camp.x, camp.y, HAUTEUR_ARMEE), metre, pres > 0f);
            // De loin : son dessin à côté de la ville.
            float cote = COTE_PX * ecran * VillesDeCarte.Recul(km * ecran) * km; TroupesDeCarte.Dessin dessin = armee.ALaPlume(troupes);
            if (pres < 1f)
            {
                if (villes != null && villes.MiniatureEn(place) is (Vector3 pied, float ouest, float est))
                {
                    rangees.TryGetValue(pied, out int deja); rangees[pied] = deja + 1; float plusLoin = (deja / 2 * (dessin.Gauche + dessin.Droite) - DANS_LA_VILLE) * cote;
                    dessinee = new Vector2(deja % 2 == 0 ? pied.x + est + plusLoin + dessin.Gauche * cote : pied.x - ouest - plusLoin - dessin.Droite * cote, pied.z);
                }
                Vector3 sol = carte.SurLeSol(dessinee.x, dessinee.y, HAUTEUR_ARMEE); float large = Mathf.Max(dessin.Gauche, dessin.Droite) * cote;
                milieu = Vector3.Lerp(sol + dessin.Haut * cote / 2f * haut, milieu, pres); tete = Vector3.Lerp(sol + dessin.Haut * cote * haut, tete, pres); rayon = Mathf.Lerp(Mathf.Max(large, dessin.Haut * cote / 2f), rayon, pres); couvre = Mathf.Lerp(large, couvre, pres);
            }
            armee.Dessiner(dessin, carte.SurLeSol(dessinee.x, dessinee.y, HAUTEUR_ARMEE), cote, pres < 1f); armee.Couvrir(milieu, rayon, tete + MARGE_DU_NOMBRE_PX * ecran * km * haut);
            Vector2 depart = Vector2.Lerp(dessinee, camp, pres); Mener(armee.Route); if (visee != null && armeeVisee == armee.Id) Mener(visee);
            void Mener(RouteDeCarte trait) { if (!trait.Montree) return; trait.Partir(depart, km); trait.Suivre(camera, couvre, CouvertPar(trait.Point(trait.Longueur))); }
        }
        // Les ombres que ses figurines portent sur la terre.
        void Ombrer(CommandBuffer ordres) { foreach (ArmeePosee armee in posees) armee.Porter(troupes, ordres); }
        // Ce que couvre du sol le bourg dessiné là, en km ; zéro là où la vue n'en montre aucun.
        float CouvertPar(Vector2 place) => carte.BourgDessineEn(place.x, place.y) is (PlanDeBourg _, float rayon) ? rayon : 0f;
        // Où se tient une armée qui couvre `demi` km de chaque côté : à sa place, ou au bord du bourg dessiné là, du côté où il n'a pas son château.
        Vector2 AuBord(Vector2 place, float demi)
        {
            if (!(carte.BourgDessineEn(place.x, place.y) is (PlanDeBourg bourg, float couvert))) return place;
            var centre = new Vector2(bourg.X, bourg.Z); Vector2 du = place - centre; float loin = couvert + demi, ecart = du.magnitude; if (ecart >= loin) return place;
            if (ecart > couvert) return centre + du * (loin / ecart);
            campees.TryGetValue(bourg, out int deja); campees[bourg] = deja + 1; float cote = bourg.Motif.est > 0f == (deja % 2 == 0) ? -1f : 1f, monte = deja / 2 * ENTRE_LES_CAMPS * Mathf.Deg2Rad;
            return centre + loin * new Vector2(cote * Mathf.Cos(monte), Mathf.Sin(monte));
        }

        // La marche que le joueur vise, dessinée avant qu'il la confirme : de l'armée aux étapes que le monde en dit. Sans armée, ou refusée, rien ne se dessine. Refaite seulement
        // quand la marche, la place de l'armée ou la carte change.
        public void Viser(long? armee, MarcheLue marche)
        {
            Vector3? depart = armee is long id && marche != null && marche.Refus == null && Guerres?.Armees.FirstOrDefault(a => a.Identifiant == id) is ArmeeLue la ? carte.PositionSurLaCarte(la.Point, HAUTEUR_VISEE) : null;
            if (depart == null) { armeeVisee = null; marcheVisee = null; departVise = null; visee?.Retirer(); return; }
            if (armeeVisee == armee && ReferenceEquals(marcheVisee, marche) && departVise == depart && carteVisee == carte.CellulesServies) return; armeeVisee = armee; marcheVisee = marche; departVise = depart; carteVisee = carte.CellulesServies;
            if (visee == null) { visee = new RouteDeCarte(carte, transform, VISEE, HAUTEUR_VISEE, LARGEUR_VISEE_PX, DEPART_PX, RETRAIT_PX, SocleInterface.Couleur("encre")); crees.Add(visee.Objet.gameObject); crees.Add(visee.Maillage); }
            visee.Poser(Vector3.zero, Chemin(depart.Value, marche.Etapes), Mat(SocleInterface.Couleur("or"))); SuivreLaVue();
        }
        public bool EnVisee => visee != null && visee.Montree;
        public RouteDeCarte RouteVisee => visee;
        // La route dessinée de cette armée ; nulle si elle n'est pas dessinée, vide si elle ne marche pas.
        public RouteDeCarte RouteDe(long armee) => parId.TryGetValue(armee, out var posee) ? posee.Route : null;

        // Les couleurs des pays lus (`CouleursDesPays`), refaites quand les pays des terres ou leur voisinage changent ; nulles tant que les terres ne sont pas lues.
        public CouleursDesPays Couleurs { get; private set; }
        // Les pays ont-ils les couleurs qu'ils garderont : leurs terres et leur voisinage sont lus, ou l'on sait qu'ils ne viendront pas.
        public bool Coloriee => (Terres != null || AbsenceDesTerres != null) && (voisinage != null || echecDuVoisinage != null);
        // Change quand une couleur ou un liseré de pays change : les calques repeignent alors.
        public int Coloriage { get; private set; }
        // Le pigment d'un pays et son liseré ; ceux tirés de son identifiant tant que les pays ne sont pas coloriés, le gris d'une terre sans pays pour null.
        public Color CouleurDuPays(string id) => Couleurs != null ? Couleurs.Couleur(id) : id == null ? CouleursDesPays.SansPays : CouleursDesPays.Repli(id);
        public Color LisereDuPays(string id) => Couleurs != null ? Couleurs.Lisere(id) : CalquesCarte.LisereDuPigment(CouleurDuPays(id));
        // Le pigment d'une terre : celui de son pays, le gris d'une terre sans pays ; null tant que les terres ne sont pas lues.
        public Color? CouleurDe(long cellId) => Terres == null ? (Color?)null : CouleurDuPays(Terres.PaysDe(cellId));
        // Le pays d'une maison (`PaysConnu`) ; une maison que la carte ne connaît pas est son propre pays.
        public string PaysDeLaMaison(string maison) => PaysDeLaMaison(Terres, maison);
        public static string PaysDeLaMaison(TerresDeLaCarte terres, string maison) => PaysConnu(terres, maison) ?? maison;
        // Celui d'une terre qu'elle tient ; quand elle n'en tient plus aucune, celui dont elle est la maison. Nul si la carte n'en dit rien.
        public static string PaysConnu(TerresDeLaCarte terres, string maison) => terres == null || maison == null ? null : terres.Terres.FirstOrDefault(t => t.Maitre == maison)?.Pays ?? terres.Pays.FirstOrDefault(p => p.Maison?.Id == maison)?.Id;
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
        public string PaysDuJoueur
        {
            get
            {
                string maison = MaisonDuJoueur(); if (maison == null || Terres == null) return null;
                if (cherche.terres != Terres || cherche.maison != maison) cherche = (Terres, maison, PaysDeLaMaison(Terres, maison)); return cherche.pays;
            }
        }
        // Le dernier cherché : il se demande à chaque image, et ne change qu'avec les terres lues ou la maison.
        (TerresDeLaCarte terres, string maison, string pays) cherche;
        // Les noms des pays se montrent-ils : cachés, ils ne se dessinent plus et ne réservent plus la place de leurs lettres.
        public bool NomsMontres { get; private set; } = true;
        public void MontrerLesNoms(bool montres) { NomsMontres = montres; ecriture?.Racine.gameObject.SetActive(montres); royaumes?.Racine.gameObject.SetActive(montres); }
        // La place des lettres des noms de pays lisibles, quand ils se montrent : un nom de ville ou de l'atlas ne s'écrit pas dessus.
        public void ReserverLesNoms(Camera camera, List<Rect> places) { if (!NomsMontres) return; ecriture?.Reserver(camera, places); royaumes?.Reserver(camera, places); }
        public bool Possede(Transform t) => (ecriture != null && (t.IsChildOf(ecriture.Racine) || t.IsChildOf(royaumes.Racine))) || (racineDesArmees != null && t.IsChildOf(racineDesArmees)) || (visee != null && t == visee.Objet);
        public static string Nombre(ArmeeLue armee) => TexteDuMonde.Nombre(armee.Hommes) + (armee.Hommes > 1 ? " hommes" : " homme") + (armee.Siege != null ? " · siège" : "");
        // Ce que sa plaque écrit : le nombre seul, à côté du signe de ce qu'elle fait.
        public static string Compte(ArmeeLue armee) => TexteDuMonde.Nombre(armee.Hommes);
        public static EtatDArmee Etat(ArmeeLue armee) => armee.Siege != null ? EtatDArmee.Siege : armee.Destination != null ? EtatDArmee.Marche : EtatDArmee.Camp;
        public static string Signe(ArmeeLue armee) => Etat(armee) == EtatDArmee.Siege ? "AlertesEtOrdres/siege" : Etat(armee) == EtatDArmee.Marche ? "AlertesEtOrdres/marche" : "AlertesEtOrdres/camp";

        public void Pas(double t)
        {
            if (carte == null) return;
            if (calcul != null && calcul.IsCompleted)
            {
                if (calcul.IsFaulted) echecDuVoisinage = calcul.Exception.GetBaseException().Message; else (voisinage, lieuxQuiSeTouchent) = calcul.Result;
                calcul = null; Ecrire();
            }
            if (voisinage == null && calcul == null && echecDuVoisinage == null && carte.Lue != null && carte.Origine is PointCarte origine)
            {
                // Le voisinage des terres, et les lieux qui se touchent sur le terrain quand il est posé.
                var lue = carte.Lue; var terrain = carte.Terrain; calcul = Task.Run(() => (new VoisinageDeCarte(lue, origine), terrain != null ? CouleursDesPays.LieuxQuiSeTouchent(terrain, lue) : null));
            }
            if (vol != null && vol.IsCompleted) { var fini = vol; vol = null; Appliquer(fini); }
            if (LecteurDesArmes?.Invoke() is ArmesLues servies && servies != armes) { armes = servies; DessinerLesArmees(); }
            if (vol != null || t < prochaine || carte.PositionSurLaCarte(default, 0f) == null) return;
            prochaine = t + PERIODE_S;
            var lireTerres = LecteurTerres ?? LireTerres; var lireGuerres = LecteurGuerres ?? LireGuerres; string connue = cleDesTerres; var lues = carte.Lue; var sol = carte.Terrain; var avant = Dernieres; var (cotes, lieux) = (voisinage, lieuxQuiSeTouchent); var enCours = calcul;
            // Colorier les pays et tracer leurs noms prend bien plus d'une image : quand une terre a changé, cela se fait ici, à côté, une fois le voisinage connu (ou manqué).
            vol = Task.Run(async () =>
            {
                var terres = SansFaute(lireTerres, "terres"); var guerres = SansFaute(lireGuerres, "guerres"); string cle = terres.Presente ? Cle(terres.Donnees) : null; if (cle == null || cle == connue) return (terres, guerres, cle, (PaysTraces)null);
                if (enCours != null) try { (cotes, lieux) = await enCours; } catch (Exception) { } return (terres, guerres, cle, Tracer(terres.Donnees, lues, sol, cotes, lieux, avant));
            });
        }

        Lecture<TerresDeLaCarte> LireTerres() { using (var c = new ClientGuerre(carte.port, DELAI)) return c.LireTerres(); }
        Lecture<GuerresLues> LireGuerres() { using (var c = new ClientGuerre(carte.port, DELAI)) return c.LireGuerres(); }
        static Lecture<T> SansFaute<T>(Func<Lecture<T>> lire, string quoi) where T : class
        {
            try { return lire() ?? Lecture<T>.Absent(quoi + " : aucune lecture rendue"); }
            catch (Exception e) { return Lecture<T>.Absent(quoi + " : " + e.GetBaseException().Message); }
        }

        // `cle` : ce qui, dans ces terres, colorie et nomme les pays ; `traces` : ce qui s'en tire, quand elle a changé. Les terres et leurs couleurs changent à la même image.
        void Appliquer(Task<(Lecture<TerresDeLaCarte> terres, Lecture<GuerresLues> guerres, string cle, PaysTraces traces)> fini)
        {
            var (terres, guerres, cle, traces) = fini.IsFaulted ? (Lecture<TerresDeLaCarte>.Absent("terres : " + fini.Exception.GetBaseException().Message),
                Lecture<GuerresLues>.Absent("guerres : " + fini.Exception.GetBaseException().Message), null, null) : fini.Result;
            // Le service n'a rien dit de neuf : rien ne se redessine.
            if (terres.Presente && guerres.Presente && ReferenceEquals(terres.Donnees, Terres) && ReferenceEquals(guerres.Donnees, Guerres)) return;
            if (terres.Presente)
            {
                Terres = terres.Donnees; AbsenceDesTerres = null;
                if (traces != null) { cleDesTerres = cle; Version++; Montrer(traces); }
            }
            else
            {
                AbsenceDesTerres = terres.Absence;
                if (Terres != null) { Terres = null; cleDesTerres = null; Version++; Montrer(null); }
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

        // Ce qui se tire des terres lues : les couleurs de leurs pays et combien de côtés servis en séparent deux ; puis, sur le terrain posé (nul sans lui), le rang du pays de chaque lieu et
        // celui dont ce pays relève en dernier (-1 : aucun), les suzerains, et les tracés des noms des pays et des royaumes, par rang.
        sealed class PaysTraces
        {
            public CouleursDesPays Couleurs; public int Frontieres; public string[] Ids; public int[] DesLieux, DesTetes; public readonly HashSet<int> Suzerains = new HashSet<int>(); public Dictionary<int, TraceDeNom> Noms, Royaumes;
        }
        // Un calcul pur, joué hors du fil de l'écran. `avant` : les couleurs de la lecture d'avant, gardées tant que les voisinages servis les permettent.
        // Le tracé d'un nom vient du pays servi de chaque lieu (celui de `autres_pays`, sinon celui de sa terre), comme les couleurs, et se refait donc quand un lieu change de pays.
        static PaysTraces Tracer(TerresDeLaCarte terres, CarteLue lue, TerrainDeCarte terrain, VoisinageDeCarte voisinage, List<(long, long, long, long)> lieux, CouleursDesPays avant)
        {
            var t = new PaysTraces { Couleurs = CouleursDesPays.Colorier(terres, CouleursDesPays.VoisinsDesPays(terres, voisinage?.Cotes, lieux), avant), Ids = terres.Pays.Select(p => p.Id).ToArray() };
            // Le terrain trace la frontière ; il ne s'en tient ici que le compte.
            if (voisinage != null) t.Frontieres = voisinage.Cotes.Count(c => terres.PaysDe(c.Dedans) != terres.PaysDe(c.Dehors)); if (terrain == null) return t;
            var rangs = new Dictionary<string, int>(); for (int k = 0; k < t.Ids.Length; k++) rangs[t.Ids[k]] = k; t.DesLieux = new int[terrain.NombreDeLieux];
            for (int l = 0; l < t.DesLieux.Length; l++)
            {
                string id = terres.PaysDuLieu(lue.Cellules[terrain.CelluleDuLieu(l)].CellId, terrain.RangDuLieu(l));
                t.DesLieux[l] = id != null && rangs.TryGetValue(id, out int k) ? k : -1;
            }
            int[] tetes = t.Ids.Select(id => rangs[Tete(terres, id)]).ToArray(); for (int k = 0; k < tetes.Length; k++) if (tetes[k] != k) t.Suzerains.Add(tetes[k]); t.DesTetes = t.DesLieux.Select(k => k >= 0 ? tetes[k] : -1).ToArray();
            Parallel.Invoke(() => t.Noms = TraceDesNoms.Tracer(terrain, t.DesLieux), () => t.Royaumes = TraceDesNoms.Tracer(terrain, t.DesTetes, TraceDesNoms.ALLONGEMENT_D_UN_ROYAUME, parLaMer: true)); return t;
        }

        // Les couleurs, le compte des frontières et les noms, refaits seulement quand les pays des terres changent ; plus rien quand les terres manquent.
        void Montrer(PaysTraces traces)
        {
            CotesDeFrontiere = traces?.Frontieres ?? 0; CouleursDesPays neuves = traces?.Couleurs; if (neuves != null) Dernieres = neuves;
            if (neuves == null ? Couleurs != null : !neuves.MemesCouleurs(Couleurs)) Coloriage++; Couleurs = neuves; NommerLesPays(traces);
        }

        // Un nom par pays, et sa maison puis son suzerain en petit dessous, sur le plus grand morceau d'un seul tenant de ses lieux.
        void NommerLesPays(PaysTraces t)
        {
            cedent.Clear(); if (t?.Noms == null) { ecriture?.Ecrire(new (string, string, TraceDeNom)[0]); royaumes?.Ecrire(new (string, string, TraceDeNom)[0]); return; }
            if (ecriture == null) { ecriture = Plume(NOMS); royaumes = Plume(ROYAUMES); royaumes.SurDeuxLignes = true; ecriture.SImpose = royaumes.SImpose = nom => DeTresLoin >= 1f && nom.Reste > 0f; }
            // Un nom qui s'écarte d'une capitale reste sur la terre de son pays, lue comme son tracé : le pays du lieu sous le point.
            TerrainDeCarte terrain = carte.Terrain; Func<string, Vector2, bool> Sur(int[] desLieux) => (id, p) => { ushort n = terrain.LieuEn(p.x, p.y); if (n == 0) return false; int k = desLieux[n - 1]; return k >= 0 && t.Ids[k] == id; };
            ecriture.SurSaTerre = Sur(t.DesLieux); royaumes.SurSaTerre = Sur(t.DesTetes);
            // Le nom servi du pays, jamais un nom de remplacement : un pays que le monde ne nomme pas n'a pas de nom sur la carte.
            // En petit dessous, celui de sa maison quand il diffère.
            // Un vassal porte aussi, plus petit, « vassal de » son suzerain, tel que le monde le nomme.
            ecriture.Ecrire(Terres.Pays.Select((p, k) => (p.Id, p.Nom, p.Maison?.Nom, Terres.NomDuPays(p.Suzerain), t.Noms.TryGetValue(k, out TraceDeNom trace) ? trace : null)));
            // De très loin, le nom de chaque souverain, seul, sur toutes les terres dont la chaîne des suzerains remonte à lui, et sur l'eau qui les sépare.
            var corps = ecriture.Noms.ToDictionary(n => n.Pays, ecriture.CorpsDOrigine); bool EnRoyaume(int k) => t.Suzerains.Contains(k) || !corps.TryGetValue(t.Ids[k], out float sien) || royaumes.CorpsSur(Terres.Pays[k].Nom ?? "", t.Royaumes[k]) >= GAIN_D_UN_ROYAUME * sien;
            royaumes.Ecrire(Terres.Pays.Select((p, k) => (p.Id, p.Nom, t.Royaumes.TryGetValue(k, out TraceDeNom trace) && EnRoyaume(k) ? trace : null)));
            // Un souverain dont le royaume ne se nomme pas garde le nom de son pays.
            cedent.UnionWith(royaumes.Noms.Select(n => n.Pays));
            SuivreLaVue();
        }
        NomsCourbes Plume(string racine)
        {
            var plume = new NomsCourbes(transform, SocleInterface.Police(titre: true), SocleInterface.Couleur("encre"), SocleInterface.Couleur("papier"), p => carte.SurLeSol(p.x, p.y, NomsCourbes.HAUTEUR));
            plume.Racine.name = racine; plume.Racine.gameObject.SetActive(NomsMontres); return plume;
        }
        // Le haut de la chaîne des suzerains d'un pays ; une chaîne qui boucle s'arrête où elle recommence.
        static string Tete(TerresDeLaCarte terres, string id) { var vus = new HashSet<string> { id }; for (string s = terres.SuzerainDe(id); s != null && vus.Add(s); s = terres.SuzerainDe(s)) id = s; return id; }

        // Chaque armée du monde, posée à sa place : ce qu'elle fait, ses hommes et ses armes, son nombre, et sa route servie, d'étape en étape, à la couleur de son pays.
        void DessinerLesArmees()
        {
            posees.Clear();
            if (Guerres != null)
                foreach (var lue in Guerres.Armees)
                {
                    if (!(carte.PositionSurLaCarte(lue.Point, HAUTEUR_ARMEE) is Vector3 ici)) continue;
                    if (racineDesArmees == null) { racineDesArmees = new GameObject(ARMEES).transform; racineDesArmees.SetParent(transform, false); crees.Add(racineDesArmees.gameObject); }
                    if (troupes == null) { troupes = TroupesDeCarte.Lever(); if (carte.Sol != null) carte.Sol.Dressees = Ombrer; }
                    if (!parId.TryGetValue(lue.Identifiant, out ArmeePosee armee))
                    {
                        var objet = new GameObject(ArmeePosee.PREFIXE + lue.Identifiant.ToString(CultureInfo.InvariantCulture)).transform;
                        parId.Add(lue.Identifiant, armee = new ArmeePosee(lue.Identifiant, racineDesArmees, troupes, new RouteDeCarte(carte, objet, ArmeePosee.ROUTE, HAUTEUR_ROUTE, LARGEUR_ROUTE_PX, DEPART_PX, RETRAIT_PX, SocleInterface.Couleur("encre")), objet));
                    }
                    string pays = PaysDeLaMaison(lue.Maison); Color couleur = CouleurDuPays(pays); var chemin = Chemin(ici, lue.Etapes).ToList(); armee.Objet.localPosition = ici;
                    armee.Lire(lue, couleur, armes, pays, chemin.Count > 1 ? new Vector2(chemin[1].x, chemin[1].z) : (Vector2?)null); posees.Add(armee); armee.Route.Poser(ici, chemin, Mat(couleur));
                }
            foreach (long partie in plaques.Keys.Where(id => posees.All(p => p.Id != id)).ToList()) plaques.Remove(partie);
            foreach (ArmeePosee partie in parId.Values.Except(posees).ToList()) { parId.Remove(partie.Id); Detruire(partie.Route.Maillage); Detruire(partie.Objet.gameObject); }
            nombres.Clear(); nombres.AddRange(posees.Select(p => p.Nombre)); if (racineDesArmees != null) SuivreLaVue();
        }

        // Les points d'une route, de l'armée à sa dernière étape ; une étape hors de la carte se saute.
        IEnumerable<Vector3> Chemin(Vector3 depuis, IEnumerable<PointCarte> etapes) { yield return depuis; foreach (var etape in etapes) if (carte.PositionSurLaCarte(etape, 0f) is Vector3 p) yield return p; }

        Material Mat(Color couleur) { if (!mats.TryGetValue(couleur, out var mat)) { mat = FormesDeCarte.Ruban(couleur); mats.Add(couleur, mat); crees.Add(mat); } return mat; }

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
