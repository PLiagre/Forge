using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.UI;

namespace Forge.Pont {
    // La carte de 1400 servie par `sim/` : un terrain en relief d'un seul tenant, levé de la carte (`GET /carte`) et de
    // la forme des lieux (`GET /formes`), où chaque lieu a sa teinte, au départ celle de la puissance de sa cellule,
    // sans aucun nombre du monde calculé ici. Lecture et levé du terrain partent hors du fil principal ; la pose se fait
    // dans Update, une seule fois. Sans carte ou sans formes, le texte dit pourquoi et rien n'est posé ; la lecture
    // repart plus tard. Une vue change la teinte d'une cellule par `Teinter`, celle d'un seul de ses lieux par
    // `TeinterLieu`, jamais par un objet. Les traits sont dessinés par le terrain lui-même, aux côtés servis : le bord de
    // chaque lieu, léger, qui s'efface quand la carte s'éloigne, la côte et ses lignes d'eau, et la frontière entre deux
    // lieux que `Rattacher` (toute une cellule) ou `RattacherLieu` (un lieu) donnent à des pays différents, doublée d'un
    // liseré à la couleur de chaque pays : elle passe dans une cellule quand deux pays se la partagent. Au départ,
    // chaque lieu est rattaché à la puissance servie de sa cellule.
    // Le terrain se dessine sur le vrai relief (`ReliefDeCarte`), la mer au niveau 0 de la carte, et ce qui le couvre vient du
    // paysage servi (`GET /paysage`), ses eaux de l'atlas (`GET /atlas`) : `SolDeCarte` le porte. De près, on voit la terre ; à mesure
    // que la vue monte, les teintes des lieux la couvrent, sauf si `CouvrirLaTerre` les garde à toute hauteur.
    // Tout ce qui se pose sur la carte se pose sur ce sol : `PositionSurLaCarte` rend un point à sa
    // hauteur au-dessus de lui, `Draper` une ligne qui le suit, `SolSous` le point du sol sous un point de l'écran.
    // Le terrain est bordé de mer bien au-delà de ce que la vue peut montrer : au bord, la mer continue. Là où la carte
    // servie coupe la terre (`TerrainDeCarte.Coupes`), la mer d'au-delà est un papier d'atlas (`PeindreHorsCarte`) qui
    // s'estompe vers le large, sans trait de côte le long de la coupe.
    // Un mode de carte peut éteindre le liseré des pays (`MontrerLesLiseres`) sans éteindre leurs frontières. La cellule marquée
    // est cernée d'un trait (`Marquer`), mesuré à ses côtés, côte comprise ; la cellule sous la souris (`Survoler`) et le pays
    // désigné (`Designer`) s'éclaircissent. Leur teinte ne change pas.
    // Le nom de chaque ville, et sans caméra donnée, une à soi qui tient toute la carte.
    // Cette caméra montre la `Vue`, en perspective, que le joueur glisse et zoome (`ParcoursDeVue`) : le point visé ne sort
    // pas de `Cadre`.
    public sealed class CarteDessinee : MonoBehaviour {
        public const string MESSAGE_ABSENCE = "le monde ne répond pas";
        public const float PERIODE_RELECTURE_S = 2f;
        public const float HAUTEUR_NOM = 1f;
        // Le pas, en km, d'une ligne drapée ou d'un rayon qui cherche le sol.
        public const float PAS_DU_DRAPE_KM = 6f, PAS_DU_RAYON_KM = 0.5f;
        // De combien les bornes de la vue s'écartent des cellules : assez pour laisser de la mer autour d'elles, moins que la
        // marge de mer du terrain.
        public const float MARGE_DU_CADRE_KM = 70f;
        // Le mot posé le long de chaque coupure, sur le papier, à cette distance de la terre, et son encre.
        public const string HORS_CARTE = "Hors de la carte", TEXTE_HORS_CARTE = "hors de la carte";
        // Une ligne d'environ 80 km : une vingtaine de pixels de haut quand toute la carte est à l'écran.
        public const float ECART_HORS_CARTE_KM = 70f, TAILLE_HORS_CARTE = 2f * TAILLE_CARACTERE;
        private static readonly Color ENCRE_HORS_CARTE = new Color(0.3f, 0.24f, 0.18f, 0.85f);
        // La part d'opacité qui dit, dans la palette, qu'un éclat couvre la teinte du lieu : il se voit même là où la terre est nue.
        public const float OPACITE_D_ECLAT = 0.8f;
        private const int PAS_MAX_DU_RAYON = 256, AFFINAGES = 12; private const float BAS_DU_RAYON_KM = 0.01f;
        public const string TERRAIN = "Terrain de la carte", SHADER_DU_TERRAIN = "Forge/CarteRelief";
        public const string NON_DESSINEE = "carte non dessinée : ";
        private const string SANS_SHADER = NON_DESSINEE + "shader " + SHADER_DU_TERRAIN + " absent";
        private const int LARGEUR_PALETTE = 256; // une teinte par lieu, rangée par lignes ; la case 0 est la mer, celle du lieu l est l + 1
        private const string PUISSANCE = "puissance "; // la clé du pays de départ d'une cellule : sa puissance servie
        private const float ECART_PLAN = 0.2f; private const int TAILLE_POLICE = 24;
        private const int TAILLE_NOM = 16; private const float TAILLE_CARACTERE = 25f; // une ligne de nom : environ 40 km, dessinée près de sa taille à l'écran
        private static readonly Color MER = new Color(0.08f, 0.16f, 0.3f), RIVAGE = new Color(0.2f, 0.3f, 0.42f), PAPIER = new Color(0.85f, 0.83f, 0.78f), BORD = new Color(0.1f, 0.08f, 0.06f), EAUX = new Color(0.5f, 0.6f, 0.7f);
        private static readonly Quaternion VERS_LE_BAS = Quaternion.Euler(90, 0, 0);
        public int port = PanneauLieu.DEFAULT_SERVICE_PORT;
        public new Camera camera;
        private Text texte; private Canvas toile; private ClientCarte client; private ClientFormes lecteurDesFormes; private ClientAtlas lecteurDeLAtlas; private ClientPaysage lecteurDuPaysage;
        private byte[] fichierDuRelief, fichierDesBatis; // les octets du relief et des bâtiments livrés, lus sur le fil principal, décodés hors de lui
        private Task<(CarteLue lue, FormesLues formes, MatiereDuSol sol, string absence)> enCours;
        private double prochaineLecture; private bool close; // carte posée, ou refusée faute de matériau : plus aucune lecture ne part
        private bool cameraCreee; private Bounds boite; // la boîte du cadre de la carte, en local : ce que la caméra créée cadre
        private readonly List<Object> crees = new List<Object>();
        private Material matiere; private Texture2D palette; private Color[] teintes; private bool aVerser; // la palette, une case par lieu, et si elle attend d'être versée au shader
        private Dictionary<long, int> rangs; private bool[] posees; private int nombrePosees; // le rang servi de chaque cellule, et celles que le terrain dessine
        private Color mer = MER, rivage = RIVAGE, encreDesCotes = BORD, encreDesBords = BORD, encreDesFrontieres = BORD, encreDesEaux = EAUX, papier = PAPIER, encreDesCercles = PAPIER;
        // La distance au bord de la cellule marquée, un octet par texel, et si elle attend d'être versée.
        private Texture2D marques; private byte[] champDeLaMarque; private bool marqueAVerser;
        // Les pays : la clé de chacun par indice (0 : aucun pays), l'indice du pays de chaque case de la palette (celle
        // d'un lieu), et la couleur du liseré de chaque pays. Les deux tables attendent d'être versées quand un
        // rattachement les change.
        private List<string> cles; private Dictionary<string, int> indicesDesPays; private ushort[] indices; private Color[] couleursDesPays;
        private Texture2D paysDesLieux, teintesDesPays; private bool paysAVerser;
        // Les distances aux frontières, un octet par texel ; le pays de chaque lieu à la dernière mesure (-1 : hors du
        // dessin), si un pays a pu changer depuis, la zone à mesurer de nouveau, et si la grille attend d'être versée.
        private Texture2D frontieres; private byte[] champ; private int[] mesures; private bool paysChanges; private RectInt? sale; private bool frontieresAVerser;
        private long? marquee; private Color marque; // la cellule marquée et la couleur de son trait
        private long? survolee, temoin; private Color bande = Color.white; // la cellule sous la souris, celle dont le pays est désigné, et la couleur qui le cerne
        // Les cellules éclairées, la couleur qui couvre leur teinte, et le pays dont les seuls lieux s'éclairent (nul : tous).
        private readonly Dictionary<long, (Color couleur, string pays)> eclats = new Dictionary<long, (Color couleur, string pays)>();

        public string TexteAffiche => texte != null ? texte.text : null;
        public int CellulesServies { get; private set; } = -1;
        // Les cellules servies que le terrain dessine : celles qui ont au moins un texel et une teinte, et qu'on n'a pas retirées.
        public int CellulesPosees => nombrePosees;
        // Le terrain levé de la carte posée ; null avant la pose.
        public TerrainDeCarte Terrain { get; private set; }
        // Ce sol, tel que la carte graphique le tient, et ce qui le couvre ; nuls avant la pose, et le couvert sans paysage servi.
        public SolDeCarte Sol { get; private set; }
        public CouvertDeCarte Couvert { get; private set; }
        public PaysageLu Paysage { get; private set; }
        public EauxDeCarte Eaux { get; private set; }
        public bool LectureEnVol => enCours != null && !enCours.IsCompleted;
        // Combien de fois les frontières ont été mesurées de nouveau : seulement quand le pays d'un lieu a changé.
        public int MesuresDesFrontieres { get; private set; }
        public VueDeCarte Vue { get; private set; } // ce que la caméra créée montre ; null sans carte posée ou avec une caméra donnée
        private ReperageDeCarte reperage; // le lieu sous un point
        private PointCarte? origine; // l'origine de Mailler, gardée à la pose
        // La carte servie posée, la forme de ses lieux, et l'origine de ses km locaux : ce que les vues tirent des contours.
        // Nulles avant la pose.
        public CarteLue Lue { get; private set; }
        public FormesLues Formes { get; private set; }
        public PointCarte? Origine => origine;
        // Un point servi (EPSG:3035, en m), en local dans la carte, à cette hauteur au-dessus du sol (en mer, au-dessus
        // de l'eau) ; null tant que la carte n'est pas posée.
        public Vector3? PositionSurLaCarte(PointCarte point, float hauteur) {
            if (!origine.HasValue) return null;
            Vector3 p = Place(point, origine.Value, 0f); p.y = Mathf.Max(HauteurDuSol(p.x, p.z), 0f) + hauteur; return p;
        }
        // La hauteur du sol dessiné sous un point en km locaux, vu de près : 0 sur la mer, et sans carte posée. De loin, le sol dessiné
        // s'aplatit sous ce qui y est posé (`SolDeCarte.Plein`).
        public float HauteurDuSol(float x, float z) => Terrain != null ? Terrain.Altitude(x, z) / 1000f * SolDeCarte.RELEVEMENT : 0f;
        // Le même point en local, posé à cette hauteur au-dessus du sol (en mer, au-dessus de l'eau).
        public Vector3 SurLeSol(float x, float z, float hauteur) => new Vector3(x, Mathf.Max(HauteurDuSol(x, z), 0f) + hauteur, z);
        // La ligne de `a` à `b` (en local), drapée sur le sol à cette hauteur : un point tous les `PAS_DU_DRAPE_KM` au plus, bouts compris.
        public List<Vector3> Draper(Vector3 a, Vector3 b, float hauteur) {
            float longueur = new Vector2(b.x - a.x, b.z - a.z).magnitude; int pas = Mathf.Max(1, Mathf.CeilToInt(longueur / PAS_DU_DRAPE_KM));
            var points = new List<Vector3>(pas + 1);
            for (int k = 0; k <= pas; k++) points.Add(SurLeSol(Mathf.Lerp(a.x, b.x, k / (float)pas), Mathf.Lerp(a.z, b.z, k / (float)pas), hauteur));
            return points;
        }
        // Le point du sol que touche un rayon du monde, en coordonnées du monde : le rayon descend du plus haut du
        // relief par pas de `PAS_DU_RAYON_KM`, et le point où il passe sous le sol s'affine par moitiés. Null sans carte
        // posée, ou si le rayon ne descend pas vers la carte.
        public Vector3? SolSur(Ray rayon) {
            if (Terrain == null) return null;
            Vector3 o = transform.InverseTransformPoint(rayon.origin), d = transform.InverseTransformDirection(rayon.direction);
            // Le sol tel que la vue de la carte le dessine : aplati quand elle est loin.
            float plein = Vue != null ? SolDeCarte.Plein(Vue.Demi) : 1f, haut = ReliefDeCarte.METRES_PLEINS / 1000f * SolDeCarte.RELEVEMENT * plein, bas = -BAS_DU_RAYON_KM;
            if (d.y >= -1e-6f || o.y <= bas) return null;
            float t0 = Mathf.Max(0f, (haut - o.y) / d.y), t1 = (bas - o.y) / d.y;
            float Ecart(float t) { Vector3 p = o + d * t; return p.y - HauteurDuSol(p.x, p.z) * plein; }
            float horizontal = new Vector2(d.x, d.z).magnitude * (t1 - t0); int pas = Mathf.Clamp(Mathf.CeilToInt(horizontal / PAS_DU_RAYON_KM), 1, PAS_MAX_DU_RAYON);
            float dessus = t0, dessous = t1;
            for (int k = 1; k <= pas; k++) { float t = Mathf.Lerp(t0, t1, k / (float)pas); if (Ecart(t) <= 0f) { dessous = t; break; } dessus = t; }
            for (int k = 0; k < AFFINAGES; k++) { float milieu = (dessus + dessous) / 2f; if (Ecart(milieu) <= 0f) dessous = milieu; else dessus = milieu; }
            return transform.TransformPoint(o + d * ((dessus + dessous) / 2f));
        }
        // Le point du sol sous un point de l'écran, par la caméra de la carte ; null sans caméra, sans carte posée, ou hors du sol.
        public Vector3? SolSous(Vector2 ecran) => camera != null ? SolSur(camera.ScreenPointToRay(ecran)) : null;
        // La cellule servie sous un point du monde (à la verticale de la carte), celle du lieu qui le contient ; null dans
        // la mer ou sans carte posée.
        public CelluleDeCarte CelluleSous(Vector3 monde) {
            if (reperage == null) return null;
            Vector3 local = transform.InverseTransformPoint(monde); return reperage.Sous(local.x, local.z);
        }
        // La cellule et le rang du lieu sous un point du monde ; null dans la mer ou sans carte posée.
        public (CelluleDeCarte cellule, long rang)? LieuSous(Vector3 monde) {
            if (reperage == null) return null;
            Vector3 local = transform.InverseTransformPoint(monde); return reperage.LieuSous(local.x, local.z);
        }
        // Ce qui est posé sur la carte répond sur tout ce qu'il couvre : l'ancre de cette clé, son pied en local, la cellule
        // servie dont elle tient le lieu le plus proche (null : le lieu sous son pied, ou le plus proche), et son rayon en km.
        // Sous elle, un point de la mer rend ce lieu (`ReperageDeCarte.Ancrer`). Faux sans carte posée ou sans lieu qui convienne.
        public bool Ancrer(object cle, Vector3 pied, long? cellId, float rayonKm) => reperage != null && reperage.Ancrer(cle, pied.x, pied.z, cellId, rayonKm);
        public void Desancrer(object cle) => reperage?.Desancrer(cle);
        // Le rang servi d'une cellule que le terrain dessine.
        private bool Posee(long cellId, out int rang) {
            if (rangs != null && rangs.TryGetValue(cellId, out rang) && posees[rang]) return true;
            rang = -1; return false;
        }
        // Le lieu de ce rang d'une cellule que le terrain dessine ; -1 sinon.
        public int LieuPose(long cellId, long rangDuLieu) => Posee(cellId, out int rang) ? Terrain.LieuDe(rang, rangDuLieu) : -1;
        private IEnumerable<int> LieuxDe(int rang) { for (int l = Terrain.PremierLieuDe(rang); l < Terrain.PremierLieuDe(rang) + Terrain.LieuxDe(rang); l++) yield return l; }
        // La teinte dont une cellule posée est dessinée, celle de son lieu de rang 0 ; null si le terrain ne la dessine pas.
        public Color? TeinteDe(long cellId) => TeinteDuLieu(cellId, 0);
        // La teinte dont un lieu est dessiné ; null si le terrain ne le dessine pas.
        public Color? TeinteDuLieu(long cellId, long rang) { int l = LieuPose(cellId, rang); return l < 0 ? (Color?)null : teintes[l + 1]; }
        // Dessine tous les lieux d'une cellule posée d'une autre teinte ; faux si le terrain ne la dessine pas.
        public bool Teinter(long cellId, Color teinte) {
            if (!Posee(cellId, out int rang)) return false;
            foreach (int l in LieuxDe(rang)) Peindre(l, teinte);
            return true;
        }
        // Dessine un seul lieu d'une autre teinte ; les autres lieux de sa cellule gardent la leur. Faux si le terrain ne le dessine pas.
        public bool TeinterLieu(long cellId, long rang, Color teinte) {
            int l = LieuPose(cellId, rang); if (l < 0) return false;
            Peindre(l, teinte); return true;
        }
        private void Peindre(int lieu, Color teinte) { teinte.a = 1f; if (teintes[lieu + 1] != teinte) { teintes[lieu + 1] = teinte; aVerser = true; } }
        // Retire une cellule du dessin : le sol de ses lieux rend la mer, elle perd sa marque et ne compte plus parmi les posées.
        public bool Retirer(long cellId) {
            if (!Posee(cellId, out int rang)) return false;
            if (marquee == cellId) Demarquer(); if (survolee == cellId) Survoler(null);
            posees[rang] = false; nombrePosees--; foreach (int l in LieuxDe(rang)) teintes[l + 1] = Color.clear;
            eclats.Remove(cellId); aVerser = true;
            paysChanges = true; return true; // ses voisins n'ont plus de frontière avec elle
        }
        // Rattache tous les lieux d'une cellule posée à un pays, nommé par sa clé, et donne au pays la couleur de son
        // liseré ; sans clé, ils ne sont à aucun pays. Une frontière sépare deux lieux voisins qui ne sont pas au même
        // pays. Faux si le terrain ne la dessine pas.
        public bool Rattacher(long cellId, string pays, Color couleur) {
            if (!Posee(cellId, out int rang)) return false;
            Rattacher(LieuxDe(rang).ToArray(), pays, couleur); return true;
        }
        // Rattache un seul lieu d'une cellule posée ; les autres lieux de sa cellule gardent leur pays. Faux si le terrain
        // ne le dessine pas.
        public bool RattacherLieu(long cellId, long rang, string pays, Color couleur) {
            int l = LieuPose(cellId, rang); if (l < 0) return false;
            Rattacher(new[] { l }, pays, couleur); return true;
        }
        private void Rattacher(int[] lieux, string pays, Color couleur) {
            int indice = 0;
            if (!string.IsNullOrEmpty(pays) && !indicesDesPays.TryGetValue(pays, out indice)) {
                if (cles.Count == couleursDesPays.Length) { foreach (int l in lieux) indices[l + 1] = 0; Tasser(); }
                indice = cles.Count; cles.Add(pays); indicesDesPays[pays] = indice;
            }
            couleur.a = 1f;
            if (indice > 0 && couleursDesPays[indice] != couleur) { couleursDesPays[indice] = couleur; paysAVerser = true; }
            foreach (int l in lieux) if (indices[l + 1] != indice) { indices[l + 1] = (ushort)indice; paysAVerser = true; paysChanges = true; aVerser |= eclats.Count > 0; }
        }
        // La clé du pays d'une cellule posée, celui de son lieu de rang 0 ; null si elle n'est à aucun pays ou que le terrain ne la dessine pas.
        public string PaysDe(long cellId) => PaysDuLieu(cellId, 0);
        // La clé du pays d'un lieu ; null s'il n'est à aucun pays ou que le terrain ne le dessine pas.
        public string PaysDuLieu(long cellId, long rang) { int l = LieuPose(cellId, rang); return l < 0 ? null : cles[indices[l + 1]]; }
        // Sous un point en km locaux, la distance en km à la plus proche frontière du pays qui tient ce point, telle
        // que le terrain la dessine ; la portée des frontières quand elle est plus loin, en mer ou sans frontière ;
        // -1 sans carte posée.
        public float DistanceALaFrontiere(float x, float z) {
            if (champ == null) return -1f;
            Mesurer(); return Terrain.FrontiereEn(champ, x, z);
        }
        // Les encres des traits du terrain : la côte, le bord des lieux, les frontières, les lignes d'eau.
        public void Encrer(Color cotes, Color bords, Color desFrontieres, Color eaux) {
            encreDesCotes = cotes; encreDesBords = bords; encreDesFrontieres = desFrontieres; encreDesEaux = eaux; Sol?.Encrer(papier, encreDesCotes);
            if (matiere == null) return;
            matiere.SetColor("_EncreDesCotes", cotes); matiere.SetColor("_EncreDesBords", bords); matiere.SetColor("_EncreDesFrontieres", desFrontieres); matiere.SetColor("_EncreDesEaux", eaux);
        }
        // Les pays se voient-ils sur le terrain : leur liseré et leurs frontières. Éteints, le terrain se montre nu, et les
        // rattachements restent : rien ne se remesure, et les frontières reviennent telles quelles.
        public bool PaysMontres { get; private set; } = true;
        public void MontrerLesPays(bool montres) {
            PaysMontres = montres;
            if (matiere != null) matiere.SetFloat("_ForceDesPays", montres ? 1f : 0f); Tracer();
        }
        // Le liseré qui teinte chaque pays le long de sa frontière se voit-il ? Éteint, les frontières restent, et aucune
        // terre ne garde la couleur de son pays sous la teinte d'un mode. Il ne se voit que si les pays se voient.
        public bool LiseresMontres { get; private set; } = true;
        public void MontrerLesLiseres(bool montres) {
            LiseresMontres = montres;
            if (matiere != null) matiere.SetFloat("_ForceDesLiseres", montres ? 1f : 0f); Tracer();
        }
        // Les teintes des lieux couvrent-elles la terre à toute hauteur ? Sinon, de près, on voit la terre elle-même, et le pays ne se lit
        // qu'à la bande de sa frontière. Un éclat se voit toujours. Couverte, elle n'a plus d'arbres ; ses lieux gardent leurs maisons, sauf quand
        // autre chose les dit (`batie` à faux).
        public bool TerreCouverte { get; private set; }
        public bool TerreBatie { get; private set; } = true;
        public void CouvrirLaTerre(bool toujours, bool batie = true) {
            TerreCouverte = toujours; TerreBatie = batie; if (Sol != null) { Sol.Boisee = !toujours; Sol.Batie = batie; }
            if (matiere != null) matiere.SetFloat("_TeinteToujours", toujours ? 1f : 0f);
        }
        // Le jour de l'année que la terre montre : ses blés, ses bois, sa neige.
        public int Jour { get => jour; set { jour = value; if (Sol != null) Sol.Jour = value; } }
        private int jour = 1;
        // Le jour du monde : la terre en prend la saison, et le paysage se relit quand `JOURS_D_UN_PAYSAGE` ont passé depuis celui qu'elle
        // montre : des maisons, des champs, un siège, un chantier. Il se relit aussi dès que le jour ne change plus pendant `ARRET_DU_TEMPS_S` : à
        // l'arrêt, la terre montrée est celle du jour.
        public void Dater(DateDuMonde date, long tick) { Jour = (int)date.JourDeLAnnee; if (tick == tickDuMonde) return; tickDuMonde = tick; jourNeuf = true; }
        public const long JOURS_D_UN_PAYSAGE = 10; public const double PERIODE_DU_PAYSAGE_S = 3, ARRET_DU_TEMPS_S = 1.5;
        private long tickDuMonde = -1; private bool jourNeuf; private double prochainPaysage, depuisCeJour; private Task<(PaysageLu paysage, bool repartage, PlanDeBourg[] plans)> paysageEnVol;
        private void RelireLePaysage(double maintenant) {
            if (paysageEnVol != null && paysageEnVol.IsCompleted) {
                var fini = paysageEnVol; paysageEnVol = null; if (fini.IsFaulted) Debug.LogWarning("CARTE : paysage non relu : " + fini.Exception.GetBaseException().Message);
                else if (fini.Result.paysage != null) { Paysage = fini.Result.paysage; Sol.Repeupler(fini.Result.repartage ? Couvert : null, fini.Result.plans); Cercler(0, LieuChoisi); Cercler(1, LieuDesigne); }
            }
            if (jourNeuf) { jourNeuf = false; depuisCeJour = maintenant; }
            if (paysageEnVol != null || Paysage == null || Eaux == null || lecteurDuPaysage == null || maintenant < prochainPaysage) return;
            long passes = tickDuMonde - Paysage.Tick; if (passes <= 0 || passes < JOURS_D_UN_PAYSAGE && maintenant - depuisCeJour < ARRET_DU_TEMPS_S) return;
            prochainPaysage = maintenant + PERIODE_DU_PAYSAGE_S; ClientPaysage lecteur = lecteurDuPaysage; CouvertDeCarte couvert = Couvert; var plans = Sol.Bourgs?.Plans as PlanDeBourg[]; BatisDeCarte batis = Sol.Bourgs?.Batis; TerrainDeCarte terrain = Terrain; CarteLue lue = Lue; EauxDeCarte eaux = Eaux;
            paysageEnVol = Task.Run(() => { Lecture<PaysageLu> lu = lecteur.Lire(); if (!lu.Presente) return (null, false, null); return (lu.Donnees, couvert.Partager(lu.Donnees, lue), batis != null ? PlanDeBourg.Dresser(terrain, lue, eaux, lu.Donnees, batis, plans) : null); });
        }
        // Le lieu choisi et celui que la souris désigne, chacun cerné au sol ; nuls sans eux, ou si le terrain ne les dessine pas.
        public (long cellId, long rang)? LieuChoisi { get; private set; }
        public (long cellId, long rang)? LieuDesigne { get; private set; }
        public void CernerLeLieu((long cellId, long rang)? lieu) { if (LieuChoisi.Equals(lieu)) return; LieuChoisi = lieu; Cercler(0, lieu); }
        public void DesignerLeLieu((long cellId, long rang)? lieu) { if (LieuDesigne.Equals(lieu)) return; LieuDesigne = lieu; Cercler(1, lieu); }
        // La couleur de ces cercles.
        public void EncrerLesCercles(Color couleur) { couleur.a = 1f; encreDesCercles = couleur; if (matiere != null) matiere.SetColor("_CouleurDesCercles", couleur); }
        // Le cercle passe à tant de km des dernières maisons d'un bourg, à l'échelle où il se dessine.
        public const float MARGE_DU_CERCLE_KM = 0.3f; private const float RAYON_SANS_BOURG_KM = 2.5f;
        // Où est bâti un lieu, en km locaux, et le rayon de son bourg ; un lieu sans bourg dessiné est au milieu de sa terre. Nul si le terrain ne le dessine pas.
        public (Vector2 place, float rayon)? BourgDuLieu(long cellId, long rang) {
            int l = LieuPose(cellId, rang); if (l < 0) return null; PlanDeBourg plan = Sol?.Bourgs?.Plans[l]; if (plan != null) return (new Vector2(plan.X, plan.Z), plan.Rayon);
            return (Terrain.Coin + Terrain.ZoneDuLieu(l).center * Terrain.Pas, RAYON_SANS_BOURG_KM);
        }
        // Le cercle qu'une image de ce lieu doit montrer entier : son milieu, en km locaux, et son rayon.
        public (Vector2 milieu, float rayon)? MotifDuLieu(long cellId, long rang) {
            int l = LieuPose(cellId, rang); PlanDeBourg plan = l < 0 ? null : Sol?.Bourgs?.Plans[l];
            return plan != null ? (new Vector2(plan.X + plan.Motif.est, plan.Z + plan.Motif.nord), plan.Motif.rayon) : BourgDuLieu(cellId, rang);
        }
        // Le bourg dessiné à cette place, en km locaux, et ce qu'il couvre du sol à la vue du moment, en km ; nul là où la vue n'en montre aucun.
        public (PlanDeBourg plan, float rayon)? BourgDessineEn(float x, float z) {
            if (Sol == null || Sol.DePres <= 0f) return null; int l = Terrain.LieuEn(x, z) - 1; PlanDeBourg plan = l < 0 ? null : Sol.Bourgs.Plans[l];
            return plan == null ? ((PlanDeBourg, float)?)null : (plan, plan.Rayon * BourgsDeCarte.Echelle(Sol.Demi) * Sol.DePres);
        }
        private void Cercler(int lequel, (long cellId, long rang)? lieu) {
            if (Sol == null) return; var ici = lieu.HasValue ? BourgDuLieu(lieu.Value.cellId, lieu.Value.rang) : null; Sol.Cercler(lequel, ici?.place, ici == null ? 0f : ici.Value.rayon + MARGE_DU_CERCLE_KM);
        }
        // Le papier de la carte : la mer au-delà d'une coupe, et de loin toute la feuille.
        public void PeindreHorsCarte(Color lePapier) { lePapier.a = 1f; papier = lePapier; if (matiere != null) matiere.SetColor("_Papier", papier); Sol?.Encrer(papier, encreDesCotes); }
        // La cellule marquée, ou null : une seule à la fois.
        public long? Marquee => marquee;
        // Cerne les lieux d'une cellule posée d'un trait de cette couleur, le long de ses côtés avec tout ce qui n'est pas
        // elle, la mer comprise ; sa teinte ne change pas. Faux si le terrain ne la dessine pas, et la marque d'avant reste.
        public bool Marquer(long cellId, Color couleur) {
            if (!Posee(cellId, out int rang)) return false;
            int avant = marquee.HasValue && rangs.TryGetValue(marquee.Value, out int r) ? r : -1;
            couleur.a = 1f; marque = couleur;
            if (marquee != cellId) { Terrain.Marque(rang, avant, champDeLaMarque); marqueAVerser = true; }
            marquee = cellId; Marquage(); return true;
        }
        public void Demarquer() {
            if (!marquee.HasValue) return;
            if (rangs.TryGetValue(marquee.Value, out int avant)) { Terrain.Marque(-1, avant, champDeLaMarque); marqueAVerser = true; }
            marquee = null; Marquage();
        }
        // Les numéros de texel des lieux de la cellule marquée, du premier au dernier, et la couleur du trait ; (-1, -1) sans marque.
        private void Marquage() {
            if (matiere == null) return;
            matiere.SetVector("_LieuxMarques", Numeros(marquee)); matiere.SetColor("_CouleurDeLaMarque", marque); Tracer();
        }
        // Ce que les arbres laissent lire : le bord de la cellule marquée, la clarté de celle-ci et de la survolée, la bande des pays.
        private void Tracer() => Sol?.Tracer(Numeros(marquee), Numeros(survolee), PaysMontres && LiseresMontres);
        private Vector4 Numeros(long? cellId) => cellId.HasValue && rangs.TryGetValue(cellId.Value, out int rang)
            ? new Vector4(Terrain.PremierLieuDe(rang) + 1, Terrain.PremierLieuDe(rang) + Terrain.LieuxDe(rang), 0f, 0f) : new Vector4(-1f, -1f, 0f, 0f);
        // La cellule sous la souris, une seule à la fois ; nulle hors de toute cellule que le terrain dessine.
        public long? SousLaSouris => survolee;
        // Éclaircit une cellule posée. Seuls ses numéros de texel partent au shader : suivre la souris ne reverse rien.
        public void Survoler(long? cellId) {
            if (cellId.HasValue && !Posee(cellId.Value, out _)) cellId = null;
            if (survolee == cellId) return;
            survolee = cellId; if (matiere != null) matiere.SetVector("_LieuxSurvoles", Numeros(survolee)); Tracer();
        }
        // Le pays désigné, par sa clé : celui qui tient le bourg de la cellule donnée ; nul sans elle.
        public string PaysDesigne => temoin.HasValue ? PaysDe(temoin.Value) : null;
        // Cerne et éclaircit tout le pays qui tient cette cellule, de cette couleur ; nulle, aucun pays n'est désigné. Il suit la cellule si elle change de pays.
        public void Designer(long? cellId, Color couleur) {
            couleur.a = 1f; if (temoin == cellId && bande == couleur) return;
            temoin = cellId; bande = couleur; Designation();
        }
        private void Designation() {
            if (matiere == null) return;
            string pays = PaysDesigne; matiere.SetFloat("_PaysDesigne", pays != null && indicesDesPays.TryGetValue(pays, out int indice) ? indice : 0); matiere.SetColor("_CouleurDuPaysDesigne", bande);
        }
        // Sous un point en km locaux, la distance en km au bord de la cellule marquée, telle que le trait la dessine ; la
        // portée quand elle est plus loin ou sans marque ; -1 sans carte posée.
        public float DistanceALaMarque(float x, float z) => champDeLaMarque == null ? -1f : Terrain.MarqueEn(champDeLaMarque, x, z);
        // Éclaire une cellule posée : comme la marque, la couleur couvre la teinte de ses lieux sans y toucher, et le
        // relief, les bords et les frontières s'y dessinent toujours. Autant de cellules qu'on veut ; la marque passe
        // devant. Avec un pays, seuls les lieux qu'il tient dans la cellule s'éclairent : une province partagée garde aux
        // autres leur couleur. Faux si le terrain ne la dessine pas.
        public bool Eclairer(long cellId, Color couleur, string pays = null) {
            if (!Posee(cellId, out _)) return false;
            couleur.a = 1f; if (!eclats.TryGetValue(cellId, out var deja) || deja != (couleur, pays)) { eclats[cellId] = (couleur, pays); aVerser = true; }
            return true;
        }
        public void Eteindre(long cellId) { if (eclats.Remove(cellId)) aVerser = true; }
        // La couleur dont une cellule est éclairée ; null si elle ne l'est pas.
        public Color? EclatDe(long cellId) => eclats.TryGetValue(cellId, out var eclat) ? eclat.couleur : (Color?)null;
        // Les couleurs de l'eau : la mer au large (celle du fond de la caméra), et au rivage.
        public void Habiller(Color large, Color auRivage) {
            mer = large; rivage = auRivage;
            if (matiere == null) return;
            matiere.SetColor("_Mer", mer); matiere.SetColor("_Rivage", rivage);
        }
        // Les bornes du point visé, en km locaux : la boîte des cellules, élargie de `MARGE_DU_CADRE_KM`, toute dans le
        // terrain dessiné ; vide avant la pose. Rien ne s'y dessine : au bord, la mer continue.
        public Rect Cadre { get; private set; }
        // Pose une carte et ses formes déjà lues, sans service : le terrain se lève sur place, plat sans relief, sans eaux ni couvert si
        // l'atlas et le paysage ne sont pas donnés. Sans effet sur une carte déjà posée.
        public void Montrer(CarteLue lue, FormesLues formes, ReliefDeCarte relief = null, AtlasLu atlas = null, PaysageLu paysage = null) {
            if (close) return; byte[] batis = BatisDeCarte.Octets(); Poser(lue, formes, MatiereDuSol.Preparer(TerrainDeCarte.Lever(lue, formes, relief), lue, atlas, paysage, batis != null ? BatisDeCarte.Lire(batis) : null));
        }
        private void Start() => Demarrer();
        private void LateUpdate() => Verser();
        private void Update() => Pas(Time.realtimeSinceStartupAsDouble);
        private void OnDestroy() => Arreter();
        // Sur la caméra posée, comme PanneauLieu, juste derrière son plan proche : la capture voit le texte.
        public void Demarrer() {
            if (camera == null) { // la sienne, vue de la mer, cadrée une fois la carte posée
                camera = new GameObject("Caméra de la carte").AddComponent<Camera>(); camera.transform.SetParent(transform, false); cameraCreee = true;
                camera.orthographic = false; camera.fieldOfView = VueDeCarte.CHAMP; camera.clearFlags = CameraClearFlags.SolidColor; camera.backgroundColor = MER;
            }
            toile = new GameObject("Toile de la carte", typeof(RectTransform)).AddComponent<Canvas>();
            toile.transform.SetParent(transform, false);
            toile.renderMode = camera != null ? RenderMode.ScreenSpaceCamera : RenderMode.ScreenSpaceOverlay; toile.worldCamera = camera;
            if (camera != null) toile.planeDistance = camera.nearClipPlane + ECART_PLAN;
            texte = new GameObject("Texte", typeof(RectTransform)).AddComponent<Text>();
            texte.transform.SetParent(toile.transform, false);
            var cadre = (RectTransform)texte.transform; cadre.anchorMin = Vector2.zero; cadre.anchorMax = Vector2.one;
            texte.font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf"); texte.fontSize = TAILLE_POLICE; texte.color = Color.white;
            Dire("carte : en attente de 127.0.0.1:" + port);
            client = new ClientCarte(port, ClientCarte.DelaiMinimal); lecteurDesFormes = new ClientFormes(port, ClientFormes.DelaiMinimal);
            lecteurDeLAtlas = new ClientAtlas(port, ClientCarte.DelaiMinimal); lecteurDuPaysage = new ClientPaysage(port, ClientPaysage.DelaiMinimal);
        }
        public void Arreter() {
            client?.Dispose(); client = null; lecteurDesFormes?.Dispose(); lecteurDesFormes = null; lecteurDeLAtlas?.Dispose(); lecteurDeLAtlas = null; lecteurDuPaysage?.Dispose(); lecteurDuPaysage = null; enCours = null;
            Sol?.Dispose(); Sol = null;
            foreach (Object o in crees) if (Application.isPlaying) Destroy(o); else DestroyImmediate(o);
            crees.Clear();
        }
        public void Pas(double maintenant) {
            if (client == null) return;
            if (enCours != null && enCours.IsCompleted) {
                var lu = enCours.Result; enCours = null;
                if (lu.absence == null) Poser(lu.lue, lu.formes, lu.sol);
                else { Dire(lu.absence); prochaineLecture = maintenant + PERIODE_RELECTURE_S; }
            }
            Cadrer(); // la fenêtre peut avoir changé de forme
            Verser();
            if (close) { if (Sol != null) RelireLePaysage(maintenant); return; }
            if (enCours != null || maintenant < prochaineLecture) return;
            fichierDuRelief ??= ReliefDeCarte.Octets() ?? new byte[0]; fichierDesBatis ??= BatisDeCarte.Octets() ?? new byte[0];
            ClientCarte lecteur = client; ClientFormes desLieux = lecteurDesFormes; ClientAtlas desEaux = lecteurDeLAtlas; ClientPaysage duPaysage = lecteurDuPaysage; byte[] octets = fichierDuRelief, desBatis = fichierDesBatis;
            enCours = Task.Run(() => Lire(lecteur, desLieux, desEaux, duPaysage, octets, desBatis));
        }
        // Hors du fil principal : la carte servie, la forme de ses lieux, puis son terrain. Sans carte, le monde ne répond
        // pas ; sans formes, ou des formes que le levé refuse, la carte dit pourquoi elle ne se dessine pas, et ne se
        // dessine jamais sans elles. Le relief, les eaux et le paysage se préparent pendant que les formes se lisent ; ce qui manque
        // d'eux manque au dessin, et le journal le dit. Il dit aussi ce qu'a pris chaque temps.
        private static (CarteLue, FormesLues, MatiereDuSol, string) Lire(ClientCarte lecteur, ClientFormes desLieux, ClientAtlas desEaux, ClientPaysage duPaysage, byte[] octets, byte[] desBatis) {
            var montre = System.Diagnostics.Stopwatch.StartNew();
            Task<ReliefDeCarte> relief = Task.Run(() => octets.Length > 0 ? ReliefDeCarte.Lire(octets) : null); Task<byte[]> hasard = Task.Run(() => BruitDeCarte.Octets); Task<BatisDeCarte> batis = Task.Run(() => desBatis.Length > 0 ? BatisDeCarte.Lire(desBatis) : null);
            LectureCarte lecture = lecteur.Lire();
            if (!lecture.Presente) return (null, null, null, MESSAGE_ABSENCE + "\n" + lecture.Absence);
            long carte = montre.ElapsedMilliseconds; Task<Lecture<AtlasLu>> eaux = Task.Run(desEaux.Lire); Task<Lecture<PaysageLu>> paysage = Task.Run(duPaysage.Lire);
            LectureFormes formes = desLieux.Lire();
            if (!formes.Presente) return (null, null, null, NON_DESSINEE + formes.Absence);
            long lues = montre.ElapsedMilliseconds;
            try {
                TerrainDeCarte terrain = TerrainDeCarte.Lever(lecture.Carte, formes.Formes, relief.Result); long leve = montre.ElapsedMilliseconds;
                if (relief.Result == null) Debug.LogWarning("CARTE : relief absent (" + ReliefDeCarte.RESSOURCE + ") : la terre est plate");
                if (batis.Result == null) Debug.LogWarning("CARTE : bâtis absents (" + BatisDeCarte.RESSOURCE + ") : aucun bourg ne se dessine");
                if (eaux.Result.Absence != null) Debug.LogWarning("CARTE : sans cours d'eau : " + eaux.Result.Absence);
                if (paysage.Result.Absence != null) Debug.LogWarning("CARTE : terre nue : " + paysage.Result.Absence);
                MatiereDuSol sol = MatiereDuSol.Preparer(terrain, lecture.Carte, eaux.Result.Donnees, paysage.Result.Donnees, batis.Result);
                Debug.Log("CARTE : /carte lue en " + carte + " ms, /formes en " + (lues - carte) + " ms, terrain de " + terrain.NombreDeLieux + " lieux levé en "
                    + (leve - lues) + " ms (" + terrain.Largeur + " × " + terrain.Hauteur + " texels au pas de " + terrain.Pas.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture) + " km), son sol en " + (montre.ElapsedMilliseconds - leve) + " ms");
                return (lecture.Carte, formes.Formes, sol, null);
            }
            catch (System.ArgumentException erreur) { return (null, null, null, NON_DESSINEE + "formes : " + erreur.Message); }
        }
        private void Poser(CarteLue lue, FormesLues formes, MatiereDuSol m) {
            close = true; TerrainDeCarte terrain = m.Terrain;
            Shader dessin = Resources.Load<Shader>(SHADER_DU_TERRAIN);
            if (dessin == null) { Dire(SANS_SHADER); return; }
            Sol = new SolDeCarte(transform, m) { Jour = m.Paysage != null ? (int)m.Paysage.Date.JourDeLAnnee : jour }; jour = Sol.Jour; Couvert = m.Couvert; Paysage = m.Paysage; Eaux = m.Eaux;
            // Les numéros des lieux et les distances se lisent au texel près.
            Texture2D lieux = Creer("Lieux de la carte", terrain.Largeur, terrain.Hauteur, TextureFormat.R16, FilterMode.Point, true);
            lieux.SetPixelData(terrain.TexelsDesLieux, 0); lieux.Apply(false, true);
            Texture2D bords = Creer("Bords de la carte", terrain.Largeur, terrain.Hauteur, TextureFormat.RG16, FilterMode.Point, true);
            bords.SetPixelData(terrain.TexelsDesBords, 0); bords.Apply(false, true);
            frontieres = Creer("Frontières de la carte", terrain.Largeur, terrain.Hauteur, TextureFormat.R8, FilterMode.Point, true);
            champ = new byte[terrain.Largeur * terrain.Hauteur]; Terrain = terrain; mesures = null; paysChanges = true;
            // La mer hors de la carte se lit entre ses texels, comme le relief ; la marque, au texel près, partout au loin.
            Texture2D horsCarte = Creer("Mer hors de la carte", terrain.LargeurDuLarge, terrain.HauteurDuLarge, TextureFormat.RG16, FilterMode.Bilinear, true);
            horsCarte.SetPixelData(terrain.TexelsHorsCarte, 0); horsCarte.Apply(false, true);
            Texture2D estompe = Creer("Estompe de la carte", terrain.LargeurDuLarge, terrain.HauteurDuLarge, TextureFormat.R8, FilterMode.Bilinear, true);
            estompe.SetPixelData(terrain.TexelsDeLEstompe, 0); estompe.Apply(false, true);
            marques = Creer("Marque de la carte", terrain.Largeur, terrain.Hauteur, TextureFormat.R8, FilterMode.Point, true);
            champDeLaMarque = new byte[terrain.Largeur * terrain.Hauteur]; for (int k = 0; k < champDeLaMarque.Length; k++) champDeLaMarque[k] = TerrainDeCarte.AU_LOIN;
            marqueAVerser = true;
            int servies = lue.Cellules.Count;
            palette = Creer("Teintes de la carte", LARGEUR_PALETTE, (terrain.NombreDeLieux + LARGEUR_PALETTE) / LARGEUR_PALETTE, TextureFormat.RGBA32, FilterMode.Point, false);
            Sol.Connaitre(lieux, frontieres, marques, palette);
            teintes = new Color[palette.width * palette.height]; rangs = new Dictionary<long, int>(servies); posees = new bool[servies]; nombrePosees = 0;
            // Les deux tables des pays se rangent comme la palette : la case d'un lieu dit son pays, celle d'un pays sa couleur.
            paysDesLieux = Creer("Pays des lieux", palette.width, palette.height, TextureFormat.R16, FilterMode.Point, true);
            teintesDesPays = Creer("Teintes des pays", palette.width, palette.height, TextureFormat.RGBA32, FilterMode.Point, false);
            indices = new ushort[teintes.Length]; couleursDesPays = new Color[teintes.Length]; cles = new List<string> { null }; indicesDesPays = new Dictionary<string, int>();
            for (int rang = 0; rang < servies; rang++) {
                CelluleDeCarte cellule = lue.Cellules[rang]; rangs[cellule.CellId] = rang;
                if (terrain.TexelsDe(rang) == 0) continue; // sans texel, rien ne la dessine
                Color teinte = MaillageDeCarte.CouleurDe(cellule); teinte.a = 1f; foreach (int l in LieuxDe(rang)) teintes[l + 1] = teinte; posees[rang] = true; nombrePosees++;
                if (cellule.Puissance != null) Rattacher(cellule.CellId, PUISSANCE + cellule.Puissance.Id, teinte);
            }
            matiere = new Material(dessin) { name = TERRAIN }; crees.Add(matiere);
            matiere.SetTexture("_Lieux", lieux); matiere.SetTexture("_Palette", palette);
            matiere.SetTexture("_Bords", bords); matiere.SetTexture("_Frontieres", frontieres); matiere.SetTexture("_Pays", paysDesLieux); matiere.SetTexture("_TeintesDesPays", teintesDesPays);
            matiere.SetTexture("_HorsCarte", horsCarte); matiere.SetTexture("_Estompe", estompe); matiere.SetTexture("_Marque", marques);
            matiere.SetFloat("_Pas", terrain.Pas); matiere.SetFloat("_PorteeDesBords", TerrainDeCarte.PORTEE_DES_BORDS_KM); matiere.SetFloat("_PorteeDesFrontieres", TerrainDeCarte.PORTEE_DES_FRONTIERES_KM);
            matiere.SetFloat("_PorteeDeLaMarque", TerrainDeCarte.PORTEE_DE_LA_MARQUE_KM);
            Bounds terres = terrain.Boite;
            Cadre = Rect.MinMaxRect(terres.min.x - MARGE_DU_CADRE_KM, terres.min.z - MARGE_DU_CADRE_KM, terres.max.x + MARGE_DU_CADRE_KM, terres.max.z + MARGE_DU_CADRE_KM);
            Habiller(mer, rivage); CouvrirLaTerre(TerreCouverte, TerreBatie); Encrer(encreDesCotes, encreDesBords, encreDesFrontieres, encreDesEaux); MontrerLesPays(PaysMontres); MontrerLesLiseres(LiseresMontres);
            PeindreHorsCarte(papier); EncrerLesCercles(encreDesCercles); Marquage(); matiere.SetVector("_LieuxSurvoles", Numeros(survolee)); aVerser = true; paysAVerser = true; Verser();
            // La mer est au niveau 0 de la carte ; la grille du sol se pose elle-même sous ce que chaque caméra regarde.
            var sol = new GameObject(TERRAIN, typeof(MeshFilter), typeof(MeshRenderer)) { layer = SolDeCarte.COUCHE }; sol.transform.SetParent(transform, false);
            sol.GetComponent<MeshFilter>().sharedMesh = Sol.Grille;
            var rendu = sol.GetComponent<MeshRenderer>(); rendu.sharedMaterial = matiere; rendu.shadowCastingMode = ShadowCastingMode.Off; rendu.receiveShadows = false;
            // La vue tient toute la planche : les cellules et le cadre autour d'elles.
            boite = new Bounds(); boite.SetMinMax(new Vector3(Cadre.xMin, 0f, Cadre.yMin), new Vector3(Cadre.xMax, 0f, Cadre.yMax));
            origine = terrain.Origine; Nommer(lue, terrain.Origine); NommerLesCoupures(terrain); reperage = new ReperageDeCarte(lue, formes, terrain.Origine); Lue = lue; Formes = formes;
            if (cameraCreee && camera != null && nombrePosees > 0) Vue = new VueDeCarte(boite, camera.aspect); // la carte qui remplit l'écran
            CellulesServies = servies; Dire(""); Cadrer();
        }
        private Texture2D Creer(string nom, int largeur, int hauteur, TextureFormat format, FilterMode filtre, bool lineaire) {
            var texture = new Texture2D(largeur, hauteur, format, false, lineaire) { name = nom, filterMode = filtre, wrapMode = TextureWrapMode.Clamp };
            crees.Add(texture); return texture;
        }
        // Rien ne part au shader qui n'ait changé depuis le dernier versement : la palette pour une teinte ou un éclat,
        // la grille de la marque quand elle change de cellule, la grille des frontières et les tables des pays pour un
        // rattachement ou un retrait.
        private void Verser() {
            if (palette == null) return;
            if (aVerser) {
                aVerser = false; palette.SetPixels(teintes);
                foreach (var eclat in eclats) Couvrir(rangs[eclat.Key], eclat.Value.couleur, eclat.Value.pays);
                palette.Apply(false);
            }
            if (marqueAVerser) { marqueAVerser = false; marques.SetPixelData(champDeLaMarque, 0); marques.Apply(false); }
            Mesurer();
            if (frontieresAVerser) { frontieresAVerser = false; frontieres.SetPixelData(champ, 0); frontieres.Apply(false); }
            if (!paysAVerser) return;
            paysAVerser = false; paysDesLieux.SetPixelData(indices, 0); paysDesLieux.Apply(false); teintesDesPays.SetPixels(couleursDesPays); teintesDesPays.Apply(false); Designation();
        }
        // Couvre dans la palette les cases des lieux d'une cellule, tous ou ceux d'un pays, à l'opacité qui dit l'éclat au shader.
        private void Couvrir(int rang, Color couleur, string pays) { couleur.a = OPACITE_D_ECLAT; foreach (int l in LieuxDe(rang)) if (pays == null || cles[indices[l + 1]] == pays) palette.SetPixel((l + 1) % LARGEUR_PALETTE, (l + 1) / LARGEUR_PALETTE, couleur); }
        // Mesure de nouveau les frontières autour des seuls lieux dont le pays a changé depuis la dernière mesure, ou qui
        // ont quitté le dessin : un rattachement qui rend à un lieu le pays qu'il avait ne remesure rien. Un lieu que le
        // terrain ne dessine pas n'a pas de frontière et n'en fait pas.
        private void Mesurer() {
            if (!paysChanges) return;
            paysChanges = false;
            var pays = new int[Terrain.NombreDeLieux];
            for (int l = 0; l < pays.Length; l++) pays[l] = posees[Terrain.CelluleDuLieu(l)] ? indices[l + 1] : -1;
            if (mesures == null) sale = Terrain.Tout;
            else for (int l = 0; l < pays.Length; l++) if (pays[l] != mesures[l]) Salir(Terrain.ZoneDuLieu(l));
            mesures = pays;
            if (!sale.HasValue) return;
            Terrain.Frontieres(pays, champ, sale.Value); sale = null; frontieresAVerser = true; MesuresDesFrontieres++;
        }
        private void Salir(RectInt zone) {
            if (!sale.HasValue) { sale = zone; return; }
            RectInt s = sale.Value; int x0 = Mathf.Min(s.xMin, zone.xMin), y0 = Mathf.Min(s.yMin, zone.yMin);
            sale = new RectInt(x0, y0, Mathf.Max(s.xMax, zone.xMax) - x0, Mathf.Max(s.yMax, zone.yMax) - y0);
        }
        // Quand la table des pays est pleine, n'y garde que ceux qui tiennent encore un lieu : leurs indices se
        // resserrent, et deux lieux du même pays le restent. La dernière mesure suit le resserrement ; un pays qui n'est
        // plus tenu y prend une valeur qu'aucun lieu n'a, pour que ses anciens lieux se remesurent.
        private void Tasser() {
            var neufs = new int[cles.Count]; var gardees = new List<string> { null }; var couleurs = new Color[couleursDesPays.Length];
            for (int c = 1; c < indices.Length; c++) {
                int ancien = indices[c]; if (ancien == 0) continue;
                if (neufs[ancien] == 0) { neufs[ancien] = gardees.Count; couleurs[gardees.Count] = couleursDesPays[ancien]; gardees.Add(cles[ancien]); }
                indices[c] = (ushort)neufs[ancien];
            }
            if (mesures != null) for (int l = 0; l < mesures.Length; l++) if (mesures[l] > 0) mesures[l] = neufs[mesures[l]] > 0 ? neufs[mesures[l]] : -2;
            cles = gardees; couleursDesPays = couleurs; indicesDesPays.Clear(); paysAVerser = true;
            for (int k = 1; k < cles.Count; k++) indicesDesPays[cles[k]] = k;
        }
        // Un nom par ville servie, au-dessus du sol de sa place, lisible d'en haut, nord en haut.
        private void Nommer(CarteLue lue, PointCarte origine) {
            Transform villes = new GameObject("Villes de la carte").transform; villes.SetParent(transform, false);
            Font police = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            foreach (CelluleDeCarte cellule in lue.Cellules)
                foreach (VilleDeCarte ville in cellule.Villes) {
                    var nom = new GameObject("Ville " + ville.Nom).AddComponent<TextMesh>();
                    nom.transform.SetParent(villes, false); nom.transform.SetLocalPositionAndRotation(PositionSurLaCarte(ville.Position, HAUTEUR_NOM).Value, VERS_LE_BAS);
                    nom.font = police; nom.GetComponent<MeshRenderer>().sharedMaterial = police.material;
                    nom.fontSize = TAILLE_NOM; nom.characterSize = TAILLE_CARACTERE; nom.anchor = TextAnchor.MiddleCenter; nom.color = Color.black; nom.text = ville.Nom;
                }
        }
        // Le long de chaque coupure de la carte, sur le papier, à `ECART_HORS_CARTE_KM` de la terre : « hors de la carte »,
        // couché dans le sens de la coupure et lisible d'en haut, jamais la tête en bas.
        private void NommerLesCoupures(TerrainDeCarte terrain) {
            Transform racine = new GameObject(HORS_CARTE).transform; racine.SetParent(transform, false);
            Font police = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            foreach (var (milieu, direction) in terrain.Coupures) {
                Vector2 dehors = new Vector2(direction.y, -direction.x), ici = milieu + dehors * ECART_HORS_CARTE_KM;
                float angle = Mathf.Atan2(direction.y, direction.x) * Mathf.Rad2Deg;
                if (angle > 90f) angle -= 180f; else if (angle <= -90f) angle += 180f;
                var nom = new GameObject(HORS_CARTE).AddComponent<TextMesh>();
                nom.transform.SetParent(racine, false); nom.transform.SetLocalPositionAndRotation(SurLeSol(ici.x, ici.y, HAUTEUR_NOM), Quaternion.Euler(90f, -angle, 0f));
                nom.font = police; nom.GetComponent<MeshRenderer>().sharedMaterial = police.material;
                nom.fontSize = TAILLE_NOM; nom.characterSize = TAILLE_HORS_CARTE; nom.anchor = TextAnchor.MiddleCenter; nom.color = ENCRE_HORS_CARTE; nom.text = TEXTE_HORS_CARTE;
            }
        }
        private static Vector3 Place(PointCarte point, PointCarte origine, float hauteur) { Vector3 p = TriangulationDeCarte.Point(point.X, point.Y, origine); p.y = hauteur; return p; }
        // Seule la caméra créée est cadrée, sur la vue : une caméra donnée n'est jamais touchée. La toile du texte suit son plan proche.
        private void Cadrer() {
            if (Vue == null || camera == null) return;
            Vue.Changer(camera.aspect); Vue.Poser(camera, transform);
            if (toile != null) toile.planeDistance = camera.nearClipPlane + ECART_PLAN * camera.nearClipPlane;
        }
        private void Dire(string message) { if (texte == null) return; texte.text = message; texte.gameObject.SetActive(message != ""); }
    }
}
