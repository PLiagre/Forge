using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Pont {
    // Tout ce que le sol de la carte demande et qui se calcule hors du fil principal : le relief et ses niveaux, son ombre, les eaux, le
    // climat et le couvert. Une carte sans relief est plate ; sans eaux ou sans paysage servis, elle se dessine sans eux.
    public sealed class MatiereDuSol {
        public TerrainDeCarte Terrain; public EauxDeCarte Eaux; public ClimatDeCarte Climat; public CouvertDeCarte Couvert; public PaysageLu Paysage; public PlanDeBourg[] Bourgs; public BatisDeCarte Batis; public Vector4[] Villages;
        internal List<(int largeur, int hauteur, ushort[] cotes)> Niveaux; internal byte[] Ombres; internal int LargeurDesOmbres, HauteurDesOmbres;
        // Les réponses dont tout cela est fait.
        internal CarteLue Carte; internal FormesLues Formes; internal AtlasLu Atlas;
        // La montée de la lumière qui porte les ombres, en mètres par mètre de vrai relief : assez basse pour qu'une vallée des Alpes ait un versant à l'ombre.
        private const double MONTEE_DE_LA_LUMIERE = 0.2;

        // Est-ce la terre que ces réponses disent ? Les mêmes octets servis rendent les mêmes objets (`DejaLu`). Une terre nue ne se garde pas : son paysage peut être revenu.
        internal bool Vient(CarteLue carte, FormesLues formes, AtlasLu atlas) => ReferenceEquals(Carte, carte) && ReferenceEquals(Formes, formes) && ReferenceEquals(Atlas, atlas) && carte != null && formes != null && atlas != null && Couvert != null;
        // La même terre à un autre jour : le relief, les eaux et le climat restent, et seuls se refont le couvert et les bourgs des lieux que ce paysage change.
        internal MatiereDuSol Au(PaysageLu paysage) {
            var m = (MatiereDuSol)MemberwiseClone(); m.Paysage = paysage; Couvert.Partager(paysage, Carte); m.Villages = DessinsDeCarte.Villages(Terrain, Carte, paysage);
            if (Batis != null) m.Bourgs = PlanDeBourg.Dresser(Terrain, Carte, Eaux, paysage, Batis, Bourgs); return m;
        }

        public static MatiereDuSol Preparer(TerrainDeCarte terrain, CarteLue carte, AtlasLu atlas, PaysageLu paysage, BatisDeCarte batis = null) {
            var m = new MatiereDuSol { Terrain = terrain, Paysage = paysage, Batis = batis, Carte = carte, Atlas = atlas }; var relief = Task.Run(() => { m.Niveaux = terrain.Relief.Niveaux(); m.Ombres = terrain.Relief.Ombres(m.Niveaux, MONTEE_DE_LA_LUMIERE, out m.LargeurDesOmbres, out m.HauteurDesOmbres); });
            var hasard = Task.Run(() => BruitDeCarte.Octets); if (atlas != null) m.Eaux = EauxDeCarte.Ranger(terrain, atlas.Cours, atlas.Lacs);
            if (paysage != null) { m.Climat = ClimatDeCarte.Etendre(terrain, carte, paysage); m.Eaux ??= EauxDeCarte.Ranger(terrain, Array.Empty<CoursDeLAtlas>(), Array.Empty<LacDeLAtlas>()); m.Couvert = CouvertDeCarte.Couvrir(terrain, carte, m.Eaux, m.Climat, paysage); m.Villages = DessinsDeCarte.Villages(terrain, carte, paysage); if (batis != null) m.Bourgs = PlanDeBourg.Dresser(terrain, carte, m.Eaux, paysage, batis); }
            relief.Wait(); hasard.Wait(); return m;
        }
    }

    // Le sol de la carte sur la carte graphique : ses grilles, partagées par tout ce qui se dessine sur lui (`Terre.hlsl`), et son maillage.
    // Ce maillage est une seule grille de nœuds, posée à chaque image sous ce que la caméra regarde, au pas qu'il faut : fine de
    // près, large de loin, autant de triangles à toute hauteur. Ses nœuds tombent toujours aux mêmes places du sol quand la vue
    // glisse, et quand elle monte les nœuds impairs glissent vers leurs voisins avant que le pas ne double : rien ne saute.
    public sealed class SolDeCarte : IDisposable {
        // Le relief se dessine tant de fois plus haut qu'il n'est large : à l'échelle vraie, les Alpes vues d'en haut seraient un pli. Il
        // s'aplatit de `DEMI_PLEINE_KM` à `DEMI_PLATE_KM` de demi-hauteur de vue : de loin, rien de posé sur la carte ne se cache dans une vallée.
        public const float RELEVEMENT = 2.5f, DEMI_PLEINE_KM = 160f, DEMI_PLATE_KM = 480f;
        // Le passage de la terre au papier : jusqu'à la première de ces demi-hauteurs de vue, la carte est la terre ; dès la seconde, une feuille
        // dessinée à la plume (`DessinsDeCarte`). Entre les deux, tout s'efface et paraît, et la molette n'y laisse jamais la vue (`MoletteDeCarte`).
        public const float DEMI_DE_LA_TERRE_KM = 88f, DEMI_DE_LA_FEUILLE_KM = 112f;
        // Dans ce passage, la teinte des pays revient sur la terre jusqu'à la première de ces demi-hauteurs ; le papier vient depuis la seconde.
        public const float DEMI_DES_PAYS_KM = 106f; private const float LE_PAPIER_DES_KM = 90f;
        // La couche de tout ce qui est la terre : son sol, ses arbres, ses bourgs. Une caméra qui ne voit qu'elle montre la terre seule, sans ce que
        // l'écran y trace : ni marque, ni cercle, ni terre éclaircie, ni frontière (`ChambreDeCarte`).
        public const int COUCHE = 30;
        public const int MAILLES_EN_LARGEUR = 640, MAILLES_EN_HAUTEUR = 400; private const float PAS_DE_BASE_KM = 0.125f, GLISSE_DEPUIS = 0.75f, LOIN_KM = 60000f;
        private static readonly float CIME_KM = ReliefDeCarte.METRES_PLEINS / 1000f * RELEVEMENT;
        private static readonly Vector2[] COINS = { Vector2.zero, Vector2.right, Vector2.up, Vector2.one }; private static readonly float[] NIVEAUX = { 0f, CIME_KM };
        private static readonly int GRILLE = Shader.PropertyToID("_TerreGrille"), VUE = Shader.PropertyToID("_TerreVue"), DATE = Shader.PropertyToID("_TerreDate"), ETAT = Shader.PropertyToID("_TerreEtat"), SEULE = Shader.PropertyToID("_TerreSeule"), BOURG = Shader.PropertyToID("_TerreBourg"), CERCLES = Shader.PropertyToID("_TerreCercles"), CHOISIS = Shader.PropertyToID("_TerreChoisis"), TRAITS = Shader.PropertyToID("_TerreTraits"), FEUILLE = Shader.PropertyToID("_TerreFeuille"), PAPIER = Shader.PropertyToID("_TerrePapier"), ENCRE = Shader.PropertyToID("_TerreEncre");
        private static SolDeCarte lie; // le sol dont les grilles sont celles des shaders
        private static readonly Vector4[] SANS_MATIERE = new Vector4[DecorDeCarte.MATIERES.Length];

        private readonly Transform carte; private readonly TerrainDeCarte terrain; private readonly List<UnityEngine.Object> crees = new List<UnityEngine.Object>();
        private readonly Texture2D relief, ombres, bruit, loin; private Texture2D seuils, seuilDeRoche, proches, rives, fermees; private Texture2DArray climat; private GraphicsBuffer points;
        private IReadOnlyList<int> jours; private int jour = 1; private bool eauxPosees; private readonly DecorDeCarte decor; private Texture lieux, frontieres, marque, teintes, estompe; private ArbresDeCarte arbres; private GraphicsBuffer sansBourg; private readonly OmbresDeCarte ombrage = new OmbresDeCarte();
        public Mesh Grille { get; }
        // Ce que montre la dernière caméra réglée qui voit toute la carte : sa demi-hauteur en km, les km d'un de ses pixels, et les bornes de ce
        // qu'elle voit du sol, en km locaux. Une caméra qui ne montre que la terre n'y change rien.
        public float Demi { get; private set; }
        public float KmParPixel { get; private set; }
        public Rect Empreinte { get; private set; }
        // Des nuages passent sur la terre et y portent leur ombre ; sur une teinte qui dit un nombre, cette ombre en dirait un autre.
        internal bool Nuageuse { get => nuageuse; set { nuageuse = value; if (lie == this) Shader.SetGlobalFloat(NUAGES, nuageuse ? 1f : 0f); } }
        private bool nuageuse = true; private static readonly int NUAGES = Shader.PropertyToID("_TerreNuages");
        // Ce que la plume dessine de loin ; nul sans ses planches.
        public DessinsDeCarte Dessins { get; private set; }
        // Les couleurs de la feuille : son papier et l'encre de ses dessins.
        private Color papier = Color.white, encre = Color.black;
        internal void Encrer(Color lePapier, Color lEncre) { papier = lePapier; encre = lEncre; if (lie == this) { Shader.SetGlobalColor(PAPIER, papier); Shader.SetGlobalColor(ENCRE, encre); } }
        // Les bourgs dessinés ; nuls sans paysage servi.
        public BourgsDeCarte Bourgs { get; private set; }
        // Les bois portent-ils leurs arbres, et les lieux leurs maisons ? Une carte qui se lit par ses teintes retire les arbres.
        public bool Boisee { get; set; } = true;
        public bool Batie { get; set; } = true;
        // Ce qui se dresse sur la terre sans être d'elle, les armées, y porte aussi son ombre : appelé avec de quoi la dessiner, sur une vue qui montre toute la carte.
        public Action<CommandBuffer> Dressees { get; set; }
        // Combien la terre de près, avec ses bourgs, a pris la place de ce que la carte en dit de loin : ses figurines, les noms de ses pays. De 1 à 0.
        public float DePres => Bourgs == null || !Batie ? 0f : BourgsDeCarte.Reste(Demi);

        internal SolDeCarte(Transform carte, MatiereDuSol m) {
            this.carte = carte; terrain = m.Terrain; decor = Resources.Load<DecorDeCarte>(DecorDeCarte.RESSOURCE);
            relief = Texture("Relief de la carte", m.Niveaux[0].largeur, m.Niveaux[0].hauteur, TextureFormat.R16, FilterMode.Trilinear, true, m.Niveaux.Count);
            for (int n = 0; n < m.Niveaux.Count; n++) relief.SetPixelData(m.Niveaux[n].cotes, n);
            relief.Apply(false, true);
            ombres = Texture("Ombres du relief", m.LargeurDesOmbres, m.HauteurDesOmbres, TextureFormat.R8, FilterMode.Trilinear, true, -1); ombres.SetPixelData(m.Ombres, 0); ombres.Apply(true, true);
            bruit = Texture("Hasard du sol", BruitDeCarte.COTE, BruitDeCarte.COTE, TextureFormat.RGBA32, FilterMode.Trilinear, true, -1); bruit.wrapMode = TextureWrapMode.Repeat; bruit.SetPixelData(BruitDeCarte.Octets, 0); bruit.Apply(true, true);
            loin = Texture("Mer au loin et bourgs", terrain.LargeurDuLarge, terrain.HauteurDuLarge, TextureFormat.RG16, FilterMode.Bilinear, true, 1); Eloigner(null);
            Grille = Tisser(); crees.Add(Grille); if (m.Eaux != null) Arroser(m.Eaux); if (m.Couvert != null) Couvrir(m.Climat, m.Couvert);
            if (decor != null && m.Couvert != null) arbres = ArbresDeCarte.Planter(decor);
            Bourgs = BourgsDeCarte.Elever(m.Bourgs, m.Batis, decor); if (decor != null && m.Couvert != null) Dessins = DessinsDeCarte.Tracer(decor, terrain, m.Villages);
            RenderPipelineManager.beginCameraRendering += Avant;
        }
        // Les grilles que la carte pose : les numéros des lieux, 0 en mer, les distances aux frontières et au bord de la cellule choisie, la table des teintes, et la proximité à une coupe.
        internal void Connaitre(Texture numeros, Texture desFrontieres, Texture deLaMarque, Texture desTeintes, Texture deLEstompe) { lieux = numeros; frontieres = desFrontieres; marque = deLaMarque; teintes = desTeintes; estompe = deLEstompe; if (lie == this) lie = null; }
        // Ce que l'écran trace sur la terre et que ses arbres laissent lire : les numéros des lieux de la cellule choisie, ceux de la cellule survolée, du premier
        // au dernier, et si la bande des pays se montre.
        private Vector4 choisis = new Vector4(-1f, -1f, -1f, -1f); private bool bandes = true;
        internal void Tracer(Vector4 choisie, Vector4 survolee, bool bandesMontrees) { choisis = new Vector4(choisie.x, choisie.y, survolee.x, survolee.y); bandes = bandesMontrees; if (lie == this) Tracer(); }
        private void Tracer() { Shader.SetGlobalVector(CHOISIS, choisis); Shader.SetGlobalVector(TRAITS, new Vector4(TerrainDeCarte.PORTEE_DE_LA_MARQUE_KM, teintes != null ? teintes.width : 0f, bandes ? 1f : 0f, 0f)); }
        // Les cercles tracés au sol autour du lieu choisi (0) et de celui que la souris désigne (1) : leur centre en km locaux, leur
        // rayon, tenu à une taille lisible, et 1 pour les montrer.
        private readonly Vector4[] cercles = new Vector4[2];
        internal void Cercler(int lequel, Vector2? centre, float rayon) { cercles[lequel] = centre is Vector2 c ? new Vector4(c.x, c.y, rayon, 1f) : Vector4.zero; if (lie == this) Shader.SetGlobalVectorArray(CERCLES, cercles); }
        // Sur la feuille de papier, les dessins couvrent le sol et ce que l'écran y trace : le même maillage se dessine alors une fois de plus, après eux, et ne porte que ces
        // traits et les frontières. Sa matière prend à chaque image les réglages de celle du sol.
        public const string SHADER_DES_TRAITS = "Forge/TraitDeCarte"; private Material duSol, traits;
        internal void Peindre(Material matiereDuSol) {
            duSol = matiereDuSol; Shader dessus = Resources.Load<Shader>(SHADER_DES_TRAITS); if (dessus == null) { Debug.LogWarning("CARTE : shader " + SHADER_DES_TRAITS + " absent : de loin, ce que l'écran trace ne se voit pas"); return; }
            traits = new Material(dessus) { name = "Traits de la carte" }; crees.Add(traits);
        }
        private void TracerParDessus(Camera camera) {
            if (traits == null) return; traits.CopyPropertiesFromMaterial(duSol);
            Graphics.RenderMesh(new RenderParams(traits) { worldBounds = new Bounds(carte.position, Vector3.one * 1e5f), camera = camera, layer = COUCHE, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false }, Grille, 0, carte.localToWorldMatrix);
        }
        // Un paysage relu : le couvert et les bourgs qu'il change, sans rien refaire du relief ni des eaux.
        internal void Repeupler(CouvertDeCarte couvert, PlanDeBourg[] plans, Vector4[] villages) { if (couvert != null) Couvrir(null, couvert); Bourgs?.Poser(plans); if (villages != null) Dessins?.Loger(villages); if (lie == this) lie = null; }
        public void Dispose() {
            RenderPipelineManager.beginCameraRendering -= Avant; points?.Dispose(); points = null; arbres?.Dispose(); arbres = null; Bourgs?.Dispose(); Bourgs = null; Dessins?.Dispose(); Dessins = null; sansBourg?.Dispose(); sansBourg = null; ombrage.Dispose(); if (lie == this) lie = null;
            foreach (UnityEngine.Object o in crees) if (Application.isPlaying) UnityEngine.Object.Destroy(o); else UnityEngine.Object.DestroyImmediate(o);
            crees.Clear();
        }
        private Texture2D Texture(string nom, int largeur, int hauteur, TextureFormat format, FilterMode filtre, bool lineaire, int niveaux) {
            var t = new Texture2D(largeur, hauteur, format, niveaux, lineaire) { name = nom, filterMode = filtre, wrapMode = TextureWrapMode.Clamp }; crees.Add(t); return t;
        }
        private void Eloigner(byte[] versLeBourg) {
            byte[] mer = terrain.TexelsDuLarge; var deux = new byte[2 * mer.Length]; for (int k = 0; k < mer.Length; k++) { deux[2 * k] = mer[k]; deux[2 * k + 1] = versLeBourg != null ? versLeBourg[k] : (byte)255; }
            loin.SetPixelData(deux, 0); loin.Apply(false);
        }
        // Les eaux, les seuils du couvert et le climat, posés ou refaits.
        internal void Arroser(EauxDeCarte eaux) {
            if (proches == null) { proches = Texture("Cours d'eau proches", terrain.Largeur, terrain.Hauteur, TextureFormat.R16, FilterMode.Point, true, 1); rives = Texture("Rives", terrain.Largeur, terrain.Hauteur, TextureFormat.RG16, FilterMode.Bilinear, true, 1); fermees = Texture("Eaux fermées", terrain.LargeurDuLarge, terrain.HauteurDuLarge, TextureFormat.R8, FilterMode.Trilinear, true, -1); }
            fermees.SetPixelData(eaux.Fermees, 0); fermees.Apply(true); proches.SetPixelData(eaux.Proches, 0); proches.Apply(false); rives.SetPixelData(eaux.Rives, 0); rives.Apply(false);
            points?.Dispose(); points = new GraphicsBuffer(GraphicsBuffer.Target.Structured, Math.Max(1, eaux.Points.Length) + 1, Marshal.SizeOf<EauxDeCarte.Point>()); points.SetData(eaux.Points); eauxPosees = eaux.Points.Length > 0; if (lie == this) lie = null;
        }
        internal void Couvrir(ClimatDeCarte temps, CouvertDeCarte couvert) {
            if (temps != null) {
                if (climat == null) { climat = new Texture2DArray(temps.Largeur, temps.Hauteur, temps.Couches.Length, TextureFormat.RFloat, false, true) { name = "Climat de la carte", filterMode = FilterMode.Bilinear, wrapMode = TextureWrapMode.Clamp }; crees.Add(climat); }
                for (int c = 0; c < temps.Couches.Length; c++) climat.SetPixelData(temps.Couches[c], 0, c);
                climat.Apply(false); jours = temps.Jours; Eloigner(couvert.VersLeBourg);
            }
            if (seuils == null) { seuils = Texture("Seuils du couvert", couvert.Largeur, couvert.Hauteur, TextureFormat.RGBA64, FilterMode.Bilinear, true, 1); seuilDeRoche = Texture("Seuil de la roche", couvert.Largeur, couvert.Hauteur, TextureFormat.R16, FilterMode.Bilinear, true, 1); }
            seuils.SetPixelData(couvert.Quatre, 0); seuils.Apply(false); seuilDeRoche.SetPixelData(couvert.Cinquieme, 0); seuilDeRoche.Apply(false); if (lie == this) lie = null;
        }
        // Le jour de l'année que la terre montre.
        public int Jour { get => jour; set { if (jour == value) return; jour = value; if (lie == this) Dater(); } }
        private void Dater() {
            if (jours == null) return;
            var (avant, apres, part) = ClimatDeCarte.Entre(jours, jour); Shader.SetGlobalVector(DATE, new Vector4(avant, apres, part, jour));
        }

        // La grille : `MAILLES_EN_LARGEUR` × `MAILLES_EN_HAUTEUR` mailles, ses sommets numérotés d'ouest en est puis du sud au nord. Ses bornes couvrent tout : c'est le shader qui la pose.
        private static Mesh Tisser() {
            int l = MAILLES_EN_LARGEUR + 1, h = MAILLES_EN_HAUTEUR + 1; var sommets = new Vector3[l * h]; var triangles = new int[6 * MAILLES_EN_LARGEUR * MAILLES_EN_HAUTEUR];
            for (int j = 0, k = 0; j < h; j++) for (int i = 0; i < l; i++, k++) sommets[k] = new Vector3(i, 0f, j);
            for (int j = 0, t = 0; j < h - 1; j++) for (int i = 0; i < l - 1; i++, t += 6) { int k = j * l + i; triangles[t] = k; triangles[t + 1] = k + l; triangles[t + 2] = k + 1; triangles[t + 3] = k + 1; triangles[t + 4] = k + l; triangles[t + 5] = k + l + 1; }
            var maillage = new Mesh { name = "Grille du sol", indexFormat = IndexFormat.UInt32 }; maillage.SetVertices(sommets); maillage.SetTriangles(triangles, 0, false); maillage.bounds = new Bounds(Vector3.zero, Vector3.one * 2f * LOIN_KM); return maillage;
        }

        private void Lier() {
            lie = this; double x0 = (terrain.Relief.X0 - terrain.Origine.X) / 1000.0, z0 = (terrain.Relief.Y0 - terrain.Origine.Y) / 1000.0;
            Shader.SetGlobalTexture("_TerreRelief", relief); Shader.SetGlobalTexture("_TerreOmbres", ombres); Shader.SetGlobalTexture("_TerreBruit", bruit); Shader.SetGlobalTexture("_TerreLoin", loin);
            Shader.SetGlobalVector("_TerreRecoin", new Vector4((float)x0, (float)z0, (float)(1000.0 / terrain.Relief.Pas), ReliefDeCarte.METRES_PLEINS)); Shader.SetGlobalVector("_TerreTaille", new Vector4(relief.width, relief.height, 1f / relief.width, 1f / relief.height));
            Shader.SetGlobalVector("_TerreCadre", new Vector4(terrain.Coin.x, terrain.Coin.y, 1f / (terrain.Largeur * terrain.Pas), 1f / (terrain.Hauteur * terrain.Pas))); Shader.SetGlobalVector("_TerreGrilles", new Vector4(terrain.Largeur, terrain.Hauteur, terrain.Pas, 0f));
            if (proches != null) { Shader.SetGlobalTexture("_TerreProches", proches); Shader.SetGlobalTexture("_TerreRives", rives); Shader.SetGlobalTexture("_TerreFermees", fermees); Shader.SetGlobalBuffer("_TerrePoints", points); }
            else { Shader.SetGlobalTexture("_TerreProches", Texture2D.blackTexture); Shader.SetGlobalTexture("_TerreRives", Texture2D.blackTexture); Shader.SetGlobalTexture("_TerreFermees", Texture2D.blackTexture); points ??= new GraphicsBuffer(GraphicsBuffer.Target.Structured, 2, Marshal.SizeOf<EauxDeCarte.Point>()); Shader.SetGlobalBuffer("_TerrePoints", points); }
            if (seuils != null) { Shader.SetGlobalTexture("_TerreSeuils", seuils); Shader.SetGlobalTexture("_TerreSeuilDeRoche", seuilDeRoche); Shader.SetGlobalTexture("_TerreClimat", climat); }
            if (lieux != null) Shader.SetGlobalTexture("_TerreLieux", lieux); Shader.SetGlobalTexture("_TerreEstompe", estompe != null ? estompe : Texture2D.blackTexture);
            Shader.SetGlobalColor(PAPIER, papier); Shader.SetGlobalColor(ENCRE, encre); Shader.SetGlobalFloat(NUAGES, nuageuse ? 1f : 0f);
            Shader.SetGlobalTexture("_TerreMarque", marque != null ? marque : Texture2D.whiteTexture); Shader.SetGlobalTexture("_TerreTeintes", teintes != null ? teintes : Texture2D.whiteTexture); Tracer();
            Shader.SetGlobalTexture("_TerreFrontieres", frontieres != null ? frontieres : Texture2D.whiteTexture); Shader.SetGlobalVectorArray(CERCLES, cercles);
            if (Bourgs == null && sansBourg == null) { sansBourg = new GraphicsBuffer(GraphicsBuffer.Target.Structured, terrain.NombreDeLieux + 1, Marshal.SizeOf<Vector4>()); sansBourg.SetData(new Vector4[terrain.NombreDeLieux + 1]); }
            Shader.SetGlobalBuffer("_TerreBourgs", Bourgs != null ? Bourgs.Centres : sansBourg); Shader.SetGlobalBuffer("_TerreButtes", Bourgs != null ? Bourgs.Buttes : sansBourg);
            bool orne = decor != null && decor.matieres != null && decor.couches.Length == DecorDeCarte.MATIERES.Length; Shader.SetGlobalFloat("_TerreDecor", orne ? 1f : 0f); Shader.SetGlobalVectorArray("_TerreCouches", orne ? decor.couches : SANS_MATIERE);
            if (orne) { Shader.SetGlobalTexture("_TerreMatieres", decor.matieres); Shader.SetGlobalTexture("_TerreMatieresRelief", decor.reliefs); }
            Shader.SetGlobalVector(ETAT, new Vector4(seuils != null ? 1f : 0f, eauxPosees ? 1f : 0f, jours != null ? jours.Count : 0f, jours != null ? jours.Count + 1 : 0f)); Dater();
        }

        private void Avant(ScriptableRenderContext contexte, Camera camera) {
            if (carte == null || (camera.cullingMask & (1 << COUCHE)) == 0) return;
            var (vue, demi) = Regler(camera); CommandBuffer ordres = ombrage.Cadrer(camera, carte.worldToLocalMatrix, demi, HauteurDessinee); bool seule = Seule(camera), boisee = lieux != null && (Boisee || seule), batie = lieux != null && (Batie || seule);
            BourgsDeCarte.Lot bourgs = batie ? Bourgs?.Voir(camera, vue, demi) : null;
            if (ordres != null) { if (boisee) arbres?.Porter(ordres, vue, demi); arbres?.PorterLesPlants(ordres, bourgs, demi); if (batie) Bourgs?.Porter(ordres, camera, vue, demi); if (!seule) Dressees?.Invoke(ordres); ombrage.Prendre(contexte); }
            if (!seule && lieux != null) { float feuille = Feuille(demi); Dessins?.Dessiner(camera, vue, demi, feuille, Boisee, carte); if (feuille > 0f) TracerParDessus(camera); }
            if (boisee) arbres?.Dessiner(camera, vue, demi, carte); arbres?.DessinerLesPlants(camera, bourgs, demi, carte); if (batie) Bourgs?.Dessiner(camera, vue, demi, 2f * demi / Mathf.Max(1, camera.pixelHeight), carte);
        }
        private float HauteurDessinee(float x, float z) => terrain.Altitude(x, z) * RELEVEMENT / 1000f;
        private static bool Seule(Camera camera) => camera.cullingMask == 1 << COUCHE;
        // Pose la grille sous ce que cette caméra voit du sol, et dit aux shaders ce qu'elle en montre. Rend les bornes de ce qu'elle voit et sa demi-hauteur.
        // Chaque caméra passe ici avant de dessiner ; ce qui s'écrit par-dessus la carte y passe aussi, pour suivre la vue du moment et non celle de l'image d'avant.
        public (Rect vue, float demi) Regler(Camera camera) {
            if (lie != this) Lier(); bool seule = Seule(camera);
            Matrix4x4 versLaCarte = carte.worldToLocalMatrix; Vector2 bas = Vector2.positiveInfinity, haut = Vector2.negativeInfinity;
            foreach (Vector2 coin in COINS) {
                Ray rayon = camera.ViewportPointToRay(coin); Vector3 o = versLaCarte.MultiplyPoint3x4(rayon.origin), d = versLaCarte.MultiplyVector(rayon.direction).normalized;
                foreach (float niveau in NIVEAUX) {
                    float t = d.y < -1e-3f ? Mathf.Clamp((niveau - o.y) / d.y, 0f, LOIN_KM) : LOIN_KM; var p = new Vector2(o.x + d.x * t, o.z + d.z * t); bas = Vector2.Min(bas, p); haut = Vector2.Max(haut, p);
                }
            }
            Rect vue = Rect.MinMaxRect(bas.x, bas.y, haut.x, haut.y);
            // Au milieu de l'écran : la distance au niveau de la mer, et ce qu'elle montre.
            Ray milieu = camera.ViewportPointToRay(new Vector2(0.5f, 0.5f)); Vector3 om = versLaCarte.MultiplyPoint3x4(milieu.origin), dm = versLaCarte.MultiplyVector(milieu.direction).normalized;
            float distance = dm.y < -1e-3f ? Mathf.Clamp(-om.y / dm.y, 0f, LOIN_KM) : LOIN_KM, demi = camera.orthographic ? camera.orthographicSize : distance * Mathf.Tan(camera.fieldOfView * Mathf.Deg2Rad / 2f), kmParPixel = 2f * demi / Mathf.Max(1, camera.pixelHeight);
            if (!seule) { Demi = demi; KmParPixel = kmParPixel; Empreinte = vue; }
            float exact = Mathf.Max((haut.x - bas.x) / (MAILLES_EN_LARGEUR - 4), (haut.y - bas.y) / (MAILLES_EN_HAUTEUR - 4)), pas = PAS_DE_BASE_KM; while (pas < exact) pas *= 2f;
            float glisse = Mathf.SmoothStep(0f, 1f, (exact / pas - GLISSE_DEPUIS) / (1f - GLISSE_DEPUIS)), double_ = 2f * pas; Vector2 centre = (bas + haut) / 2f;
            Shader.SetGlobalVector(GRILLE, new Vector4(Mathf.Floor((centre.x - MAILLES_EN_LARGEUR * pas / 2f) / double_) * double_ + double_, Mathf.Floor((centre.y - MAILLES_EN_HAUTEUR * pas / 2f) / double_) * double_ + double_, pas, glisse));
            Shader.SetGlobalVector(BOURG, new Vector4(BourgsDeCarte.Echelle(demi), Batie || seule ? BourgsDeCarte.Reste(demi) : 0f, BourgsDeCarte.Gros(demi), 0f)); Shader.SetGlobalVector(VUE, new Vector4(kmParPixel, demi, RELEVEMENT / 1000f * Plein(demi), seule ? 0f : PartDesPays(demi)));
            Shader.SetGlobalVector(FEUILLE, new Vector4(seule ? 0f : Feuille(demi), 0f, 0f, 0f)); Shader.SetGlobalFloat(SEULE, seule ? 1f : 0f); return (vue, demi);
        }
        // La part du relief dessinée, celle des teintes et celle du papier, pour une vue de cette demi-hauteur.
        public static float Feuille(float demi) => Mathf.SmoothStep(0f, 1f, Mathf.Log(Mathf.Max(demi, 1e-3f) / LE_PAPIER_DES_KM) / Mathf.Log(DEMI_DE_LA_FEUILLE_KM / LE_PAPIER_DES_KM));
        public static float Plein(float demi) => 1f - Mathf.SmoothStep(0f, 1f, (demi - DEMI_PLEINE_KM) / (DEMI_PLATE_KM - DEMI_PLEINE_KM));
        public static float PartDesPays(float demi) => Mathf.SmoothStep(0f, 1f, Mathf.Log(Mathf.Max(demi, 1e-3f) / DEMI_DE_LA_TERRE_KM) / Mathf.Log(DEMI_DES_PAYS_KM / DEMI_DE_LA_TERRE_KM));
    }
}
