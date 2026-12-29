using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Forge.Pont;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Interface
{
    // Comment un nom s'écrit : en capitales droites (un pays, sa maison), ou en italique, tel que servi et espacé (une mer, une région, un fleuve).
    public enum StyleDeNom { Capitales, Italique }

    // Un nom écrit le long de son tracé : le nom servi, ce qui en est écrit, et comment.
    public sealed class NomCourbe
    {
        public string Pays { get; } public string Texte { get; } public string Ecrit { get; } public StyleDeNom Style { get; }
        // Masqué par celui qui l'écrit (un nom plus important est déjà là) : il se cache comme un nom illisible.
        public bool Masque { get; internal set; }
        // Sans place entre les capitales, il garde pourtant la sienne : à elles de s'effacer (`NomsCourbes.SImpose`).
        public bool Impose { get; internal set; }
        // Ce que la vue laisse d'un nom qui se lirait, de 0 à 1 : de près, la terre et ses lieux prennent la place des noms des pays.
        public float Reste { get; internal set; } = 1f;
        // Le tracé et la composition montrés : ceux d'origine, ou la variante qui laisse lire une capitale (`NomsCourbes.Eviter`).
        public TraceDeNom Trace { get; internal set; } public NomCompose Compose { get; internal set; }
        // Le corps des lettres en km de la carte : il suit l'étendue du territoire.
        public float Corps => Compose != null ? Compose.Corps : 0f;
        // De 0 (caché) à 1, selon la taille du nom à l'écran ; la force de son halo ; son corps à l'écran, en
        // pixels ; et la taille, en pixels, des lettres tirées de la police.
        public float Opacite { get; internal set; } public float Halo { get; internal set; } public float CorpsPx { get; internal set; } public int Taille { get; internal set; }
        public MeshRenderer Rendu { get; } public Mesh Maillage { get; }
        // La maison du pays, écrite en petit sous son nom ; nulle quand le pays n'en a pas d'autre nom que le sien.
        public NomCourbe Maison { get; internal set; }
        // Pour la ligne d'une maison ou d'une vassalité, le nom du pays qu'elle accompagne ; nul pour un nom de pays.
        public NomCourbe NomDuPays { get; internal set; }
        // La ligne de vassalité du pays, écrite en petit sous sa maison (ou sous son nom) ; nulle pour un pays sans suzerain.
        public NomCourbe Vassalite { get; internal set; }
        // La composition sur le tracé montré, avant tout agrandissement ; et de combien elle est agrandie (1 : telle quelle). Seul le nom du
        // pays du joueur, et ses lignes, s'agrandissent (`NomsCourbes.PaysDuJoueur`).
        public NomCompose Base { get; internal set; } public float Agrandissement { get; internal set; } = 1f;
        internal bool AMailler;
        // La place de ses lettres sur le sol, en local, relevée une fois par composition ; et, de son tracé, celle de son milieu, d'un km plus loin le long de l'écriture, et d'un km en travers.
        internal Vector3[] AuSol; internal NomCompose DuSol; internal TraceDeNom DuRepere; internal Vector3 Milieu, EnLong, EnTravers;
        internal NomCourbe(string pays, string texte, string ecrit, StyleDeNom style, TraceDeNom trace, NomCompose compose, MeshRenderer rendu, Mesh maillage)
        { Pays = pays; Texte = texte; Ecrit = ecrit; Style = style; Trace = Origine = trace; Compose = Base = compose; Rendu = rendu; Maillage = maillage; }
        // Le tracé d'un nom écrit à plat à sa place, et de combien il s'en écarte, en km vers le haut de ses lettres (`NomsCourbes.Decaler`).
        internal TraceDeNom Origine { get; } public float Decalage { get; internal set; }
    }

    // Les noms des pays sur la carte, chacun couché sur le grand axe de son territoire, avec sa maison et, pour un vassal, « vassal de … » en petit dessous. Une lettre est un carré de
    // l'atlas de la police, posé à sa place sur le tracé et tourné dans le sens de l'écriture, puis drapé sur le
    // sol : une grande lettre se découpe en carreaux qui suivent le relief. Un nom est un seul maillage, dessiné
    // deux fois : le halo clair qui le détache du relief, puis l'encre. À chaque image, un nom se
    // règle sur sa taille à l'écran : trop petit pour se lire, il se cache ; quand la vue s'approche au point qu'il
    // la remplirait, il s'efface et laisse lire ce qu'il couvrait. Ses lettres sont tirées de la police à la taille la
    // plus proche de celle de l'écran, pour rester nettes de loin comme de près.
    // La police est dynamique : son atlas peut être refait à tout moment, et les lettres y changent alors de place.
    // Les noms redemandent donc leurs lettres à chaque image et se remaillent dès que l'atlas est refait.
    // Une capitale passe devant le nom d'un pays : un nom dont une lettre tomberait sur une capitale montrée se pose à côté
    // d'elle, décalé au-dessus ou au-dessous de son tracé, ou se réduit (`Eviter`), avec sa maison et sa vassalité ; sans place, il les laisse, puis se tait.
    public sealed class NomsCourbes : IDisposable
    {
        public const string RACINE = "Noms des pays", SHADER = "Forge/NomDeCarte";
        // Au ras du sol : le nom est imprimé sur le terrain. Une lettre se découpe en carreaux de `CARREAU_KM` au plus,
        // jamais plus de `CARREAUX_MAX` par côté.
        public const float HAUTEUR = 0.1f, CARREAU_KM = 8f; public const int CARREAUX_MAX = 6;
        // Ce que l'encre d'un nom couvre du terrain, au plus. Une encre sombre posée à demi sur du papier s'y lit grise : elle couvre presque tout.
        public const float FORCE = 0.96f;
        // Un nom se cache quand son corps passe sous LISIBLE_PX pixels, sur FONDU_PX pixels ; il s'efface quand son
        // corps dépasse PROCHE de la hauteur de l'écran, et a disparu à DISPARU.
        public const float LISIBLE_PX = 13f, FONDU_PX = 1.5f, PROCHE = 0.10f, DISPARU = 0.15f;
        // Le halo : son rayon en corps ; sa force sous un petit nom, qui en a le plus besoin, et sous un grand.
        public const float RAYON_DU_HALO = 0.16f, HALO_PETIT = 0.85f, HALO_GRAND = 0.55f, PETIT_PX = 16f, GRAND_PX = 64f;
        // Un nom à demi effacé ne réserve plus sa place : les noms des villes reviennent.
        public const float OPACITE_QUI_RESERVE = 0.5f;
        // La maison sous le nom : son corps au plus, en part de celui du nom, et l'écart des deux lignes, en corps du nom.
        public const float PART_DE_LA_MAISON = 0.36f, ECART_DE_LA_MAISON = 0.76f;
        // La vassalité sous la maison (ou sous le nom) : son corps au plus, en part de celui du nom, et le blanc laissé entre les deux lignes, en corps de la vassalité.
        public const float PART_DE_LA_VASSALITE = 0.26f, ECART_DE_LA_VASSALITE = 0.55f;
        // L'italique : la pente des lettres (le décalage vers l'est par corps de hauteur), et l'espace ajouté après chaque lettre, en corps.
        public const float PENTE_DE_L_ITALIQUE = 0.22f, ESPACEMENT_DE_L_ITALIQUE = 0.12f;
        // Un nom de plusieurs mots se coupe en deux lignes quand il s'y écrit au moins `GAIN_DE_LA_COUPE` fois plus grand, si cette plume le veut.
        public const float GAIN_DE_LA_COUPE = 1.25f; public bool SurDeuxLignes { get; set; }
        // Les variantes d'un nom qui couvre une capitale : décalé en travers de son tracé par pas de `PAS_DU_DECALAGE` corps, au-dessus
        // puis au-dessous, jusqu'à `DECALAGES` pas ; puis réduit de `REDUCTION`, puis de son carré, sur un tracé raccourci d'autant posé au
        // milieu, au début ou à la fin du tracé d'origine, en place et décalé de même. `ECHELLES` : la part gardée du tracé et sa place
        // (-1 au début, 0 au milieu, 1 à la fin), la première étant le tracé d'origine.
        public const float PAS_DU_DECALAGE = 0.5f, REDUCTION = 0.6f; public const int DECALAGES = 8;
        static readonly (float part, float place)[] ECHELLES = { (1f, 0f), (REDUCTION, 0f), (REDUCTION, -1f), (REDUCTION, 1f), (REDUCTION * REDUCTION, 0f), (REDUCTION * REDUCTION, -1f), (REDUCTION * REDUCTION, 1f) };
        // Une variante garde le nom sur la terre de son pays : pas plus de ses lettres hors d'elle que sur le tracé d'origine, qui enjambe parfois
        // un détroit, ou `LETTRES_HORS_DE_SA_TERRE`, comme ce tracé tolère un trou. `SurSaTerre` dit si un point (km de la carte) est sur la terre d'un pays ; sans lui, toute variante l'est.
        public const int LETTRES_HORS_DE_SA_TERRE = 1;
        public Func<string, Vector2, bool> SurSaTerre { get; set; }
        // Le pays du joueur : son nom ne se cache jamais faute de taille. Quand son corps passerait sous `CORPS_DU_JOUEUR_PX` pixels, ses
        // lignes s'agrandissent autour du milieu de son tracé jusqu'à ce corps, et reviennent à leur taille dès qu'elles le dépassent ;
        // de trop près, il s'efface comme les autres. Nul : aucun nom ne s'agrandit.
        public const float CORPS_DU_JOUEUR_PX = 16f;
        public string PaysDuJoueur { get => paysDuJoueur; set { if (paysDuJoueur == value) return; paysDuJoueur = value; foreach (Groupe g in groupes) g.ParKm = 0f; } }
        string paysDuJoueur;
        // Quels noms gardent leur tracé, seuls, sans leurs petites lignes, quand rien ne les écarte des places à éviter ; nul : aucun, ils se taisent.
        public Func<NomCourbe, bool> SImpose { get; set; }
        // Ce que la vue laisse des petites lignes sous les noms, la maison et la vassalité, de 0 à 1 ; un nom ne leur cherche pas de place quand elles n'y sont pas.
        public float ResteDesPetites { get; set; } = 1f;
        // La variante montrée du nom d'un pays : son échelle (son rang dans `ECHELLES`, 0 d'origine) et son décalage en travers, en km ; (0, 0) pour un nom posé à son tracé d'origine.
        public (int echelle, float decalage) VarianteDe(NomCourbe nom) { foreach (Groupe g in groupes) if (g.Lignes[0] == nom) return (g.Echelle, g.Decalage); return (0, 0f); }
        // Le corps du nom d'un pays sur son tracé d'origine, en km, quelle que soit la variante montrée.
        public float CorpsDOrigine(NomCourbe nom) { foreach (Groupe g in groupes) if (g.Lignes[0] == nom) return g.Dispositions[0][0].compose.Corps; return nom?.Corps ?? 0f; }
        // Les tailles tirées de la police, en pixels ; la mise en page se fait à la taille de référence.
        static readonly int[] TAILLES = { 12, 16, 24, 32, 48, 64, 96, 128 }; const int REFERENCE = 64;
        const string CAPITALE = "H"; const float HAUTEUR_DE_CAPITALE = 0.7f, AVANCE_INCONNUE = 0.5f; const int ESSAIS = 4;

        readonly Transform racine; readonly Font police; readonly Material encre, halo; readonly Material[] matieres; readonly bool matieresCreees;
        // `noms` : les noms des pays ; `lignes` : tout ce qui s'écrit, chaque nom suivi de sa maison.
        readonly List<NomCourbe> noms = new List<NomCourbe>(), lignes = new List<NomCourbe>(); bool refait; readonly Color32 deSecours; readonly Func<Vector2, Vector3> sol;
        readonly List<Groupe> groupes = new List<Groupe>();
        // Les lignes d'un pays (son nom, sa maison, sa vassalité) et ce que leurs lettres avancent ; leur disposition sur le tracé
        // d'origine et sur chaque tracé réduit de `ECHELLES` (nulle s'il ne s'y compose pas), avec le milieu et le rayon de leurs lettres,
        // en km ; puis la variante montrée : son échelle (son rang dans `ECHELLES`, 0 d'origine) et son décalage en travers, en km vers le
        // haut des lettres.
        sealed class Groupe
        {
            public float[][] Avances; public int[] Coupes; public bool AMaison, AVassal; public NomCourbe[] Lignes; public TraceDeNom Trace;
            public readonly (TraceDeNom trace, NomCompose compose)[][] Dispositions = new (TraceDeNom, NomCompose)[ECHELLES.Length][];
            public readonly Vector2[] Milieux = new Vector2[ECHELLES.Length]; public readonly float[] Rayons = new float[ECHELLES.Length];
            public int Echelle; public float Decalage;
            // La hauteur du sol sous son milieu ; pas encore lue tant que ce n'est pas un nombre.
            public float Hauteur = float.NaN;
            // Combien de ses lignes ont une place.
            public int Placees = int.MaxValue;
            // La dernière recherche de sa variante : ce que valait un km à l'écran, les places voisines et où elles étaient en moyenne depuis son milieu, si les petites lignes comptaient ;
            // et ce qu'elle a rendu. `ParKm` nul : aucune ne vaut plus.
            public float ParKm; public int Voisines; public Vector4 Autour; public bool Petites; public (int echelle, float decalage, int placees) Trouve;
            // Le pays s'écrit-il déjà ainsi : le même nom, les mêmes petites lignes (nulles : il n'en a pas), sur le même tracé ?
            public bool Dit(string nom, string maison, string vassalite, TraceDeNom trace) => Lignes[0].Texte == nom && Lignes[0].Maison?.Texte == maison && Lignes[0].Vassalite?.Texte == vassalite && Trace.Vaut(trace);
        }
        // Les lettres à demander à la police pour chaque taille, et ce dont elles ont été tirées : refaites seulement quand les noms montrés à cette taille changent.
        readonly HashSet<char> demandees = new HashSet<char>(); readonly StringBuilder lettres = new StringBuilder(); readonly string[] demandes = new string[TAILLES.Length]; readonly long[] signatures = new long[TAILLES.Length];

        public IReadOnlyList<NomCourbe> Noms => noms;
        public Font Police => police;
        public Transform Racine => racine;
        // Les deux matériaux d'un nom : celui de son encre, et celui de son halo (nul faute du shader des noms).
        public Material Encre => encre;
        public Material MatiereDuHalo => halo;

        // `sol` rend, pour un point (x, z) de la carte, sa place sur le sol, en local ; sans lui, les noms sont à plat.
        public NomsCourbes(Transform parent, Font police, Color teinteDeLEncre, Color teinteDuHalo, Func<Vector2, Vector3> sol = null)
        {
            this.police = police != null ? police : throw new ArgumentNullException(nameof(police)); this.sol = sol;
            racine = new GameObject(RACINE).transform; racine.SetParent(parent, false);
            Shader shader = Resources.Load<Shader>(SHADER); deSecours = teinteDeLEncre;
            if (shader != null)
            {
                teinteDeLEncre.a = FORCE; teinteDuHalo.a = 1f;
                halo = new Material(shader) { name = RACINE + " (halo)", mainTexture = police.material.mainTexture }; halo.SetColor("_Teinte", teinteDuHalo); halo.SetFloat("_Halo", 1f);
                encre = new Material(shader) { name = RACINE + " (encre)", mainTexture = police.material.mainTexture }; encre.SetColor("_Teinte", teinteDeLEncre); encre.SetFloat("_Halo", 0f);
                encre.renderQueue = shader.renderQueue; halo.renderQueue = encre.renderQueue - 1; matieres = new[] { halo, encre }; matieresCreees = true;
            }
            else { encre = police.material; matieres = new[] { encre }; } // faute du shader des noms, celui de la police : sans halo, et devant tout
            Font.textureRebuilt += AtlasRefait;
        }

        public void Dispose()
        {
            Font.textureRebuilt -= AtlasRefait; Vider();
            if (matieresCreees) { Detruire(encre); Detruire(halo); }
            if (racine != null) Detruire(racine.gameObject);
        }

        // De 0 à 1 : ce qu'un nom montre de son encre quand son corps fait `corpsPx` pixels sur un écran de `ecranPx` de haut.
        public static float Opacite(float corpsPx, float ecranPx)
        {
            if (ecranPx <= 0f) return 0f;
            return Lisse(LISIBLE_PX - FONDU_PX, LISIBLE_PX, corpsPx) * (1f - Lisse(PROCHE * ecranPx, DISPARU * ecranPx, corpsPx));
        }
        // La force du halo d'un nom de ce corps à l'écran : forte sous un petit nom, légère sous un grand.
        public static float ForceDuHalo(float corpsPx) => Mathf.Lerp(HALO_PETIT, HALO_GRAND, Mathf.InverseLerp(PETIT_PX, GRAND_PX, corpsPx));
        static float Lisse(float de, float a, float x) { float t = Mathf.Clamp01((x - de) / (a - de)); return t * t * (3f - 2f * t); }
        // La plus petite taille tirée de la police qui ne s'agrandit pas à l'écran ; la plus grande au-delà.
        public static int TaillePour(float corpsPx) { foreach (int taille in TAILLES) if (taille >= corpsPx) return taille; return TAILLES[TAILLES.Length - 1]; }

        // Le corps d'un nom à l'écran, en pixels, là où il est écrit : le km de la carte y est mesuré dans le sens
        // de l'écriture et en travers, et le plus grand des deux est gardé.
        public float CorpsALEcran(Camera camera, NomCourbe nom)
        {
            return camera == null ? 0f : CorpsALEcran(Regarder(camera), nom);
        }
        public float CorpsALEcran(in Regard regard, NomCourbe nom) => nom.Compose == null ? 0f : nom.Corps * PxParKm(regard, nom);
        // Le regard de cette caméra sur les noms, à lire une fois par image.
        public Regard Regarder(Camera camera) => new Regard(camera, racine);

        // La place que chaque lettre d'un nom lisible tient à l'écran, ajoutée à `places` : un nom de ville ne s'écrit pas dessus.
        public void Reserver(Camera camera, List<Rect> places)
        {
            if (camera == null || lignes.Count == 0) return; Regard regard = Regarder(camera);
            foreach (NomCourbe nom in lignes) if (nom.Opacite >= OPACITE_QUI_RESERVE) Places(regard, nom, places);
        }
        // La place de chaque lettre d'un nom à l'écran, à son corps de la dernière image, qu'il soit montré ou non ; seules celles qui sont dans l'écran.
        // `ecart` : comme si son tracé était d'autant plus haut, en km, vers le haut de ses lettres.
        public void Places(Camera camera, NomCourbe nom, List<Rect> places, float ecart = 0f) { if (camera != null) Places(Regarder(camera), nom, places, ecart); }
        // `prises` : faux dès qu'une lettre tomberait sur l'une d'elles, les suivantes ne se cherchent plus.
        public bool Places(in Regard regard, NomCourbe nom, List<Rect> places, float ecart = 0f, List<Rect> prises = null)
        {
            if (nom?.Compose == null) return true;
            float demi = nom.CorpsPx * 0.45f; Vector2 enTravers = nom.Trace.Travers * ecart; Vector3[] auSol = AuSol(nom);
            for (int i = 0; i < nom.Ecrit.Length; i++)
            {
                if (char.IsWhiteSpace(nom.Ecrit[i])) continue;
                Vector3 p = regard.Place(ecart == 0f ? auSol[i] : Poser(nom.Compose.Lettres[i].Point + enTravers));
                var place = new Rect(p.x - demi, p.y - demi, 2f * demi, 2f * demi);
                if (p.z <= 0f || !place.Overlaps(regard.Ecran)) continue; if (prises != null) for (int k = 0; k < prises.Count; k++) if (place.Overlaps(prises[k])) return false;
                places.Add(place);
            }
            return true;
        }
        // Ce que ses lettres couvrent toutes ensemble de l'écran et de ses alentours, à leur corps de la dernière image.
        public Rect Boite(in Regard regard, NomCourbe nom)
        {
            Vector2 bas = Vector2.positiveInfinity, haut = Vector2.negativeInfinity; foreach (Vector3 lettre in AuSol(nom)) { Vector3 p = regard.Place(lettre); if (p.z > 0f) { bas = Vector2.Min(bas, p); haut = Vector2.Max(haut, p); } }
            float demi = nom.CorpsPx * 0.45f; return bas.x > haut.x ? default : Rect.MinMaxRect(bas.x - demi, bas.y - demi, haut.x + demi, haut.y + demi);
        }
        // Les lettres d'un nom sur le sol : lire une hauteur coûte, et elles ne bougent que si le nom se recompose.
        Vector3[] AuSol(NomCourbe nom)
        {
            if (ReferenceEquals(nom.DuSol, nom.Compose)) return nom.AuSol; var lettres = nom.Compose.Lettres; nom.DuSol = nom.Compose;
            if (nom.AuSol == null || nom.AuSol.Length != lettres.Count) nom.AuSol = new Vector3[lettres.Count]; for (int i = 0; i < nom.AuSol.Length; i++) nom.AuSol[i] = Poser(lettres[i].Point); return nom.AuSol;
        }
        // Écrit un nom à plat à `km` de sa place, vers le haut de ses lettres (au-dessous s'il est négatif) ; 0 l'y remet.
        public void Decaler(NomCourbe nom, float km)
        {
            if (nom?.Compose == null || nom.Decalage == km) return;
            TraceDeNom trace = km == 0f ? nom.Origine : nom.Origine.Dessous(-km, nom.Origine.Largeur); NomCompose compose = trace.Composer(Avances(nom.Ecrit, nom.Style)); if (compose == null) return;
            nom.Decalage = km; nom.Trace = trace; nom.Compose = nom.Base = compose; nom.Agrandissement = 1f; nom.AMailler = true;
        }
        public IReadOnlyList<NomCourbe> Lignes => lignes;

        // Écrit un nom par pays tracé, à la place de ceux d'avant. Un pays dont le tracé ne laisse rien écrire n'a pas de nom. Celui qui s'écrirait comme avant garde ses lettres :
        // une terre prise ne récrit que les noms de ceux qui la perdent et la gagnent.
        public void Ecrire(IEnumerable<(string pays, string nom, TraceDeNom trace)> pays) => Ecrire(pays.Select(p => (p.pays, p.nom, (string)null, p.trace)));

        // Avec sa maison : quand elle porte un autre nom que le pays, elle s'écrit en petit sous lui, sur le même arc descendu
        // d'environ un corps. Un pays qui est sa propre maison (un seigneur libre) n'a qu'une ligne.
        public void Ecrire(IEnumerable<(string pays, string nom, string maison, TraceDeNom trace)> pays) => Ecrire(pays.Select(p => (p.pays, p.nom, p.maison, (string)null, p.trace)));

        // Avec son suzerain, nom servi ou nul : un vassal écrit une ligne de plus, en petit italique, sous sa maison ou, sans maison, sous son nom.
        public void Ecrire(IEnumerable<(string pays, string nom, string maison, string suzerain, TraceDeNom trace)> pays)
        {
            var ecrits = new Dictionary<string, Groupe>(); foreach (Groupe g in groupes) ecrits[g.Lignes[0].Pays] = g; var suivants = new List<Groupe>();
            foreach (var (id, texte, maison, suzerain, trace) in pays)
            {
                if (trace == null || string.IsNullOrEmpty(texte)) continue;
                bool aMaison = !string.IsNullOrWhiteSpace(maison) && !string.Equals(maison.Trim(), texte.Trim(), StringComparison.OrdinalIgnoreCase); string vassal = Vassalite(suzerain);
                // Sa terre a pu changer là où son nom ne passe pas : la variante qui évite les capitales se cherche de nouveau.
                if (ecrits.TryGetValue(id, out Groupe ecrit) && ecrit.Dit(texte, aMaison ? maison : null, vassal, trace)) { ecrits.Remove(id); ecrit.ParKm = 0f; suivants.Add(ecrit); continue; }
                var textes = new List<(string objet, string texte, StyleDeNom style)> { ("Pays " + id, texte, StyleDeNom.Capitales) };
                if (aMaison) textes.Add(("Maison du pays " + id, maison, StyleDeNom.Capitales));
                if (vassal != null) textes.Add(("Vassalité du pays " + id, vassal, StyleDeNom.Italique));
                var g = new Groupe { Avances = textes.Select(t => Avances(Ecrit(t.texte, t.style), t.style)).ToArray(), Coupes = Coupes(Ecrit(texte, StyleDeNom.Capitales)), AMaison = aMaison, AVassal = vassal != null, Trace = trace };
                var disposition = Disposer(trace, g); if (disposition == null) continue;
                g.Lignes = textes.Select((t, k) => Poser(t.objet, id, t.texte, t.style, disposition[k].trace, disposition[k].compose)).ToArray();
                NomCourbe nom = g.Lignes[0];
                for (int k = 1; k < g.Lignes.Length; k++) g.Lignes[k].NomDuPays = nom;
                if (aMaison) nom.Maison = g.Lignes[1]; if (vassal != null) nom.Vassalite = g.Lignes[g.Lignes.Length - 1];
                g.Dispositions[0] = disposition; for (int e = 1; e < ECHELLES.Length; e++) g.Dispositions[e] = Disposer(Reduire(trace, ECHELLES[e].part, ECHELLES[e].place), g);
                for (int e = 0; e < ECHELLES.Length; e++) if (g.Dispositions[e] != null) (g.Milieux[e], g.Rayons[e]) = Etendue(g.Dispositions[e]);
                suivants.Add(g);
            }
            Garder(suivants);
        }

        // Les espaces où un nom peut se couper ; aucun pour une plume qui n'écrit que d'une ligne.
        int[] Coupes(string ecrit) => SurDeuxLignes ? Enumerable.Range(0, ecrit.Length).Where(k => ecrit[k] == ' ').ToArray() : new int[0];
        static NomCompose Composer(TraceDeNom trace, float[] avances, int[] coupes)
        {
            NomCompose nom = trace.Composer(avances), coupe = null; foreach (int k in coupes) { NomCompose deux = trace.Composer(avances, k); if (deux != null && (coupe == null || deux.Corps > coupe.Corps)) coupe = deux; }
            return coupe != null && nom != null && coupe.Corps >= GAIN_DE_LA_COUPE * nom.Corps ? coupe : nom;
        }
        // Le corps qu'aurait ce nom de pays sur ce tracé, en km ; 0 s'il ne s'y écrit pas.
        public float CorpsSur(string nom, TraceDeNom trace) { string ecrit = Ecrit(nom, StyleDeNom.Capitales); return Composer(trace, Avances(ecrit, StyleDeNom.Capitales), Coupes(ecrit))?.Corps ?? 0f; }

        // Les lignes d'un pays sur un tracé : son nom ; sa maison en petit sous lui, sur le même arc descendu d'environ un corps ; sa
        // vassalité sous la ligne du dessus, d'une demi-ligne de chacune et d'un blanc. Null si une ligne ne s'y compose pas.
        static (TraceDeNom trace, NomCompose compose)[] Disposer(TraceDeNom trace, Groupe g)
        {
            var lignes = new (TraceDeNom, NomCompose)[g.Avances.Length]; NomCompose nom = Composer(trace, g.Avances[0], g.Coupes); if (nom == null) return null;
            lignes[0] = (trace, nom); NomCompose dessus = nom; float ecart = nom.Corps * ECART_DE_LA_MAISON; int k = 1;
            if (g.AMaison)
            {
                TraceDeNom sous = trace.Dessous(ecart, nom.Corps * PART_DE_LA_MAISON / TraceDeNom.PART_DE_LA_LARGEUR); NomCompose maison = sous.Composer(g.Avances[k]); if (maison == null) return null;
                lignes[k++] = (sous, maison); dessus = maison;
            }
            if (g.AVassal)
            {
                float petit = nom.Corps * PART_DE_LA_VASSALITE, descente = (dessus == nom ? 0f : ecart) + dessus.Corps / 2f + petit * (0.5f + ECART_DE_LA_VASSALITE);
                TraceDeNom sous = trace.Dessous(descente, petit / TraceDeNom.PART_DE_LA_LARGEUR); NomCompose vassalite = sous.Composer(g.Avances[k]); if (vassalite == null) return null;
                lignes[k] = (sous, vassalite);
            }
            return lignes;
        }
        // Le même arc, raccourci et rétréci à `part` de lui-même, posé à son milieu, à son début (`place` -1) ou à sa fin (1) : un nom plus petit.
        static TraceDeNom Reduire(TraceDeNom t, float part, float place)
        {
            const float S = 100f; float a = Vector2.Dot(t.Point(0f) - t.Centre, t.Travers), b = (Vector2.Dot(t.Point(S) - t.Centre - t.Axe * S, t.Travers) - a - t.Courbure * S * S) / S;
            float demiOrigine = (t.Fin - t.Debut) / 2f, demi = demiOrigine * part, milieu = (t.Debut + t.Fin) / 2f + place * (demiOrigine - demi);
            return new TraceDeNom(t.Centre, t.Axe, milieu - demi, milieu + demi, a, b, t.Courbure, t.Largeur * part, t.Echantillons);
        }
        // Le milieu des lettres d'une disposition et le rayon qui les contient toutes, lettres comprises, en km.
        static (Vector2, float) Etendue((TraceDeNom trace, NomCompose compose)[] disposition)
        {
            var points = disposition.SelectMany(l => l.compose.Lettres.Select(p => p.Point)).ToList(); Vector2 milieu = Vector2.zero; foreach (Vector2 p in points) milieu += p; milieu /= points.Count;
            return (milieu, points.Max(p => (p - milieu).magnitude) + disposition[0].compose.Corps);
        }

        // Pose chaque nom de pays sur la première de ses variantes dont aucune lettre qui se montrerait ne tombe sur une des `places`
        // (en pixels de l'écran : les capitales montrées) : le tracé d'origine d'abord, puis décalé au plus près, au-dessus puis au-dessous,
        // puis réduit, s'il se lit encore. Quand aucune ne les évite, de même pour le nom seul, sans sa maison ni sa vassalité ; et quand lui non plus n'a pas de place, il
        // se tait : une capitale qui en mangerait les lettres n'en laisserait rien à lire. Celui du joueur reste, et celui qui s'impose (`SImpose`). Les variantes se jugent au corps des lettres de la
        // dernière image ; seul un nom qui change de variante se recompose et se remaille.
        public void Eviter(Camera camera, IReadOnlyList<Rect> places)
        {
            if (camera == null || groupes.Count == 0) return; Regard regard = Regarder(camera);
            foreach (Groupe g in groupes)
            {
                var (echelle, decalage, placees) = Choisir(regard, g, places); NomCourbe nom = g.Lignes[0]; nom.Impose = placees == 0 && SImpose != null && SImpose(nom); if (nom.Impose) placees = 1;
                if (placees != g.Placees) { g.Placees = placees; for (int k = 0; k < g.Lignes.Length; k++) g.Lignes[k].Masque = k >= placees; }
                if (echelle == g.Echelle && decalage == g.Decalage) continue;
                g.Echelle = echelle; g.Decalage = decalage;
                for (int k = 0; k < g.Lignes.Length; k++)
                {
                    var (trace, compose) = g.Dispositions[echelle][k];
                    if (decalage != 0f) { TraceDeNom decale = trace.Dessous(-decalage, trace.Largeur); NomCompose recompose = k == 0 ? Composer(decale, g.Avances[k], g.Coupes) : decale.Composer(g.Avances[k]); if (recompose != null) (trace, compose) = (decale, recompose); }
                    NomCourbe ligne = g.Lignes[k]; ligne.Trace = trace; ligne.Compose = ligne.Base = compose; ligne.Agrandissement = 1f; ligne.AMailler = true;
                }
            }
        }
        // Où un point de la carte est à l'écran, à cette hauteur : les variantes se jugent à plat, à la hauteur du milieu de leur nom. Derrière la caméra, nulle part.
        static Vector2 ALEcran(in Regard regard, Vector2 p, float hauteur) { Vector3 ici = regard.Place(new Vector3(p.x, hauteur, p.y)); return ici.z > 0f ? (Vector2)ici : new Vector2(float.MaxValue, float.MaxValue); }
        readonly List<Rect> proches = new List<Rect>();
        // Une recherche vaut encore tant qu'un km n'a pas changé à l'écran de plus de `MEME_ECHELLE`, et que les places voisines n'ont pas bougé autour du nom de plus de `MEME_PLACE_PX` pixels.
        const float MEME_ECHELLE = 0.03f, MEME_PLACE_PX = 1.5f;
        // Son échelle, son décalage, et combien de ses lignes y ont leur place.
        (int, float, int) Choisir(in Regard regard, Groupe g, IReadOnlyList<Rect> places)
        {
            int toutes = g.Lignes.Length, permises = -1; NomCourbe nom = g.Lignes[0]; float ecran = regard.Hauteur, parKm = nom.Corps > 0f ? nom.CorpsPx / nom.Corps : 0f, corps = g.Dispositions[0][0].compose.Corps;
            if (places == null || Opacite(corps * parKm, ecran) * nom.Reste <= 0f) return (0, 0f, toutes);
            // Loin de toutes les places, rien ne se lit lettre à lettre ; près de quelques-unes, elles seules comptent. Hors de l'écran, il garde ce qu'il avait.
            if (float.IsNaN(g.Hauteur)) g.Hauteur = Poser(g.Milieux[0]).y; float hauteur = g.Hauteur; Vector2 milieu = ALEcran(regard, g.Milieux[0], hauteur); float rayon = (g.Rayons[0] + (DECALAGES * PAS_DU_DECALAGE + 1f) * corps) * parKm; var boite = new Rect(milieu.x - rayon, milieu.y - rayon, 2f * rayon, 2f * rayon);
            if (!boite.Overlaps(regard.Ecran) && g.Placees <= toutes) return (g.Echelle, g.Decalage, g.Placees);
            proches.Clear(); Vector4 autour = Vector4.zero;
            for (int k = 0; k < places.Count; k++) { Rect place = places[k]; if (!place.Overlaps(boite)) continue; proches.Add(place); autour += new Vector4(place.x - milieu.x, place.y - milieu.y, place.width, place.height); }
            if (proches.Count == 0 || Libre(regard, g, 0, 0f, parKm, hauteur, ecran, toutes)) return (0, 0f, toutes);
            // La question d'une image à l'autre est presque toujours la même : la réponse aussi, tant que sa place est encore libre.
            autour /= proches.Count; bool petites = ResteDesPetites > 0f; Vector4 ecart = autour - g.Autour;
            if (g.ParKm > 0f && g.Voisines == proches.Count && g.Petites == petites && Mathf.Abs(parKm / g.ParKm - 1f) < MEME_ECHELLE && Mathf.Max(Mathf.Max(Mathf.Abs(ecart.x), Mathf.Abs(ecart.y)), Mathf.Max(Mathf.Abs(ecart.z), Mathf.Abs(ecart.w))) < MEME_PLACE_PX
                && (g.Trouve.placees == 0 || Libre(regard, g, g.Trouve.echelle, g.Trouve.decalage, parKm, hauteur, ecran, g.Trouve.placees))) return g.Trouve;
            g.ParKm = parKm; g.Voisines = proches.Count; g.Autour = autour; g.Petites = petites; return g.Trouve = Chercher(regard, g, parKm, hauteur, ecran, toutes, permises);
        }
        // La première de ses variantes qui évite les places proches sans sortir de sa terre, dans l'ordre de `Eviter`.
        (int, float, int) Chercher(in Regard regard, Groupe g, float parKm, float hauteur, float ecran, int toutes, int permises)
        {
            for (int lignes = toutes; lignes > 0; lignes = lignes > 1 ? 1 : 0)
                for (int e = 0; e < ECHELLES.Length; e++)
                {
                    if (g.Dispositions[e] == null || (e > 0 && g.Dispositions[e][0].compose.Corps * parKm < LISIBLE_PX)) continue;
                    float pas = PAS_DU_DECALAGE * g.Dispositions[e][0].compose.Corps;
                    for (int k = 0; k <= DECALAGES; k++)
                    {
                        if (Libre(regard, g, e, k * pas, parKm, hauteur, ecran, lignes) && SurLaTerre(g, e, k * pas, ref permises)) return (e, k * pas, lignes);
                        if (k > 0 && Libre(regard, g, e, -k * pas, parKm, hauteur, ecran, lignes) && SurLaTerre(g, e, -k * pas, ref permises)) return (e, -k * pas, lignes);
                    }
                }
            return (0, 0f, PaysDuJoueur != null && g.Lignes[0].Pays == PaysDuJoueur ? toutes : 0);
        }
        // Les lettres du nom de cette variante sont sur la terre de son pays, à `permises` près : comptées sur le tracé d'origine la première fois, quand elles sont à -1.
        bool SurLaTerre(Groupe g, int echelle, float decalage, ref int permises)
        {
            if (SurSaTerre == null) return true;
            if (permises < 0) permises = Mathf.Max(LETTRES_HORS_DE_SA_TERRE, Dehors(g, 0, 0f, int.MaxValue)); return Dehors(g, echelle, decalage, permises) <= permises;
        }
        // Combien de lettres du nom de cette variante sont hors de la terre de son pays ; le compte s'arrête passé `assez`.
        int Dehors(Groupe g, int echelle, float decalage, int assez)
        {
            NomCourbe nom = g.Lignes[0]; var lettres = g.Dispositions[echelle][0].compose.Lettres; Vector2 enTravers = g.Trace.Travers * decalage; int dehors = 0;
            for (int i = 0; i < nom.Ecrit.Length && dehors <= assez; i++) if (!char.IsWhiteSpace(nom.Ecrit[i]) && !SurSaTerre(nom.Pays, lettres[i].Point + enTravers)) dehors++;
            return dehors;
        }
        // Aucune lettre des `lignes` premières lignes de cette variante, si elle se montrait, ne tombe sur une des places proches ; `parKm` : ce que vaut un km de la carte, en pixels.
        bool Libre(in Regard regard, Groupe g, int echelle, float decalage, float parKm, float hauteur, float ecran, int lignes)
        {
            var disposition = g.Dispositions[echelle]; Vector2 enTravers = g.Trace.Travers * decalage; if (ResteDesPetites <= 0f) lignes = 1;
            for (int k = 0; k < Mathf.Min(lignes, disposition.Length); k++)
            {
                NomCompose compose = disposition[k].compose; float px = compose.Corps * parKm; if (Opacite(px, ecran) <= 0f) continue;
                float demi = px * 0.45f; string ecrit = g.Lignes[k].Ecrit;
                for (int i = 0; i < ecrit.Length; i++)
                {
                    if (char.IsWhiteSpace(ecrit[i])) continue; Vector2 p = ALEcran(regard, compose.Lettres[i].Point + enTravers, hauteur);
                    foreach (Rect place in proches) if (p.x + demi > place.xMin && p.x - demi < place.xMax && p.y + demi > place.yMin && p.y - demi < place.yMax) return false;
                }
            }
            return true;
        }

        // « vassal de France », « vassal d'Angleterre » : le texte de la ligne d'un vassal, élidé devant une voyelle (accentuée ou non) et jamais
        // devant un h, aspiré dans Hongrie, Hainaut ou Hesse ; nul sans nom de suzerain.
        public static string Vassalite(string suzerain)
        {
            if (string.IsNullOrWhiteSpace(suzerain)) return null;
            string nom = suzerain.Trim(); char initiale = char.ToLowerInvariant(nom.Normalize(NormalizationForm.FormD)[0]);
            return (VOYELLES.IndexOf(initiale) >= 0 ? "vassal d'" : "vassal de ") + nom;
        }
        const string VOYELLES = "aeiouy";

        // Écrit des noms à plat, chacun droit sur son axe, centré sur son point, à un corps donné en km, dans son style : les
        // noms d'un atlas. Un nom de corps nul ou sans texte n'est pas écrit.
        public void Ecrire(IEnumerable<(string id, string texte, Vector2 centre, Vector2 axe, float corps, StyleDeNom style)> aPlat)
        {
            Vider();
            foreach (var (id, texte, centre, axe, corps, style) in aPlat)
            {
                if (string.IsNullOrEmpty(texte) || !(corps > 0f)) continue;
                float[] avances = Avances(Ecrit(texte, style), style); float naturel = avances.Sum();
                // Un tracé droit juste assez long et assez large pour que le nom y tienne à ce corps, et pas plus grand.
                float longueur = corps * naturel / TraceDeNom.PART_DE_LA_LONGUEUR * 1.0001f, largeur = corps / TraceDeNom.PART_DE_LA_LARGEUR * 1.0001f;
                Vector2 sens = axe.sqrMagnitude > 0f ? axe.normalized : Vector2.right; if (sens.x < 0f) sens = -sens;
                NomCourbe nom = Poser("Nom " + id, id, texte, style, new TraceDeNom(centre, sens, -longueur / 2f, longueur / 2f, 0f, 0f, 0f, largeur, 1));
                if (nom != null) { noms.Add(nom); lignes.Add(nom); }
            }
        }

        static string Ecrit(string texte, StyleDeNom style) => style == StyleDeNom.Capitales ? texte.ToUpperInvariant() : texte;
        // Ce que chaque lettre avance, en corps ; l'italique s'espace. Un texte ne se demande qu'une fois à la police, dès qu'elle en connaît toutes les lettres.
        float[] Avances(string ecrit, StyleDeNom style)
        {
            if (mesures.TryGetValue((ecrit, style), out float[] avances)) return avances; Demander(ecrit, REFERENCE); avances = new float[ecrit.Length]; bool toutes = true;
            for (int i = 0; i < ecrit.Length; i++)
            {
                bool connue = police.GetCharacterInfo(ecrit[i], out CharacterInfo lettre, REFERENCE); toutes &= connue;
                avances[i] = (connue ? lettre.advance / (float)REFERENCE : AVANCE_INCONNUE) + (style == StyleDeNom.Italique ? ESPACEMENT_DE_L_ITALIQUE : 0f);
            }
            if (toutes) mesures[(ecrit, style)] = avances; return avances;
        }
        readonly Dictionary<(string ecrit, StyleDeNom style), float[]> mesures = new Dictionary<(string, StyleDeNom), float[]>();

        // Compose un texte sur son tracé et pose son maillage, encore vide ; null s'il n'y a rien à écrire.
        NomCourbe Poser(string objetNomme, string id, string texte, StyleDeNom style, TraceDeNom trace)
        {
            if (trace == null || string.IsNullOrEmpty(texte)) return null;
            NomCompose compose = trace.Composer(Avances(Ecrit(texte, style), style));
            return compose == null ? null : Poser(objetNomme, id, texte, style, trace, compose);
        }
        NomCourbe Poser(string objetNomme, string id, string texte, StyleDeNom style, TraceDeNom trace, NomCompose compose)
        {
            string ecrit = Ecrit(texte, style);
            var objet = new GameObject(objetNomme, typeof(MeshFilter), typeof(MeshRenderer)); objet.transform.SetParent(racine, false);
            var maillage = new Mesh { name = "Nom de " + id }; maillage.MarkDynamic(); objet.GetComponent<MeshFilter>().sharedMesh = maillage;
            var rendu = objet.GetComponent<MeshRenderer>(); rendu.sharedMaterials = matieres; rendu.shadowCastingMode = ShadowCastingMode.Off; rendu.receiveShadows = false; rendu.enabled = false;
            return new NomCourbe(id, texte, ecrit, style, trace, compose, rendu, maillage);
        }

        // Règle chaque nom sur la vue : son opacité, son halo, la taille de ses lettres, et son maillage quand il le
        // faut ou que l'atlas a été refait. La maison suit la règle du nom à son propre corps, et jamais plus que lui :
        // elle se cache plus tôt de loin, et s'efface avec lui de près. La vassalité fait de même, et jamais plus que la maison.
        public void Suivre(Camera camera)
        {
            if (camera == null || noms.Count == 0) return;
            Regard regard = Regarder(camera); Agrandir(regard);
            float ecran = regard.Hauteur;
            foreach (NomCourbe nom in lignes)
            {
                float px = CorpsALEcran(regard, nom), opacite = Opacite(px, ecran), force = ForceDuHalo(px); nom.CorpsPx = px;
                if (nom.NomDuPays != null)
                {
                    opacite = Mathf.Min(opacite, nom.NomDuPays.Opacite);
                    if (nom.NomDuPays.Vassalite == nom && nom.NomDuPays.Maison != null) opacite = Mathf.Min(opacite, nom.NomDuPays.Maison.Opacite);
                }
                opacite = nom.Masque ? 0f : opacite * nom.Reste * (nom.NomDuPays != null ? ResteDesPetites : 1f);
                if (opacite > 0f) { int taille = TaillePour(px); if (taille != nom.Taille) { nom.Taille = taille; nom.AMailler = true; } }
                if (Mathf.Abs(opacite - nom.Opacite) > 1f / 512f || (opacite == 0f) != (nom.Opacite == 0f) || Mathf.Abs(force - nom.Halo) > 1f / 128f)
                { nom.Opacite = opacite; nom.Halo = force; if (!nom.AMailler) Teinter(nom); }
                bool montre = opacite > 0f; if (nom.Rendu.enabled != montre) nom.Rendu.enabled = montre;
            }
            // Les lettres montrées restent dans l'atlas tant qu'elles sont demandées ; une demande peut le refaire, et
            // tout se redemande alors.
            for (int essai = 0; essai < ESSAIS; essai++)
            {
                bool avant = refait; refait = false;
                for (int t = 0; t < TAILLES.Length; t++)
                {
                    // Quels noms sont montrés à cette taille : leur rang, pesé, fait une signature.
                    long signature = 0; for (int k = 0; k < lignes.Count; k++) if (lignes[k].Opacite > 0f && lignes[k].Taille == TAILLES[t]) signature = signature * 31 + k + 1;
                    if (signature != signatures[t] || (signature != 0 && demandes[t] == null))
                    {
                        // Chaque lettre n'y est qu'une fois : la police les cherche toutes, à chaque image.
                        signatures[t] = signature; demandees.Clear(); lettres.Clear();
                        foreach (NomCourbe nom in lignes) if (nom.Opacite > 0f && nom.Taille == TAILLES[t]) foreach (char c in nom.Ecrit) if (demandees.Add(c)) lettres.Append(c);
                        if (lettres.Length > 0 && demandees.Add(CAPITALE[0])) lettres.Append(CAPITALE); demandes[t] = lettres.Length > 0 ? lettres.ToString() : null;
                    }
                    if (demandes[t] != null) police.RequestCharactersInTexture(demandes[t], TAILLES[t]);
                }
                if (!refait) { refait = avant; break; }
            }
            if (refait) { refait = false; Atlas(); foreach (NomCourbe nom in lignes) nom.AMailler = true; }
            foreach (NomCourbe nom in lignes) if (nom.AMailler && nom.Opacite > 0f) Mailler(nom);
        }

        // Le nom du pays du joueur, s'il est trop petit pour se lire, et ses lignes : chacune agrandie du même facteur autour du milieu du
        // tracé de son nom, pour que le nom tienne `CORPS_DU_JOUEUR_PX` pixels ; telles quelles au-delà, et quand rien n'en reste à cette hauteur. Un nom qui change de facteur se remaille.
        void Agrandir(in Regard regard)
        {
            foreach (Groupe g in groupes)
            {
                NomCourbe nom = g.Lignes[0]; float facteur = 1f;
                if (PaysDuJoueur != null && nom.Pays == PaysDuJoueur && nom.Base != null && nom.Reste > 0f)
                {
                    float px = nom.Base.Corps * PxParKm(regard, nom);
                    if (px > 0f && px < CORPS_DU_JOUEUR_PX) facteur = CORPS_DU_JOUEUR_PX / px;
                }
                if (Mathf.Abs(facteur - nom.Agrandissement) <= 1e-3f * facteur) continue;
                Vector2 milieu = nom.Trace.Point((nom.Trace.Debut + nom.Trace.Fin) / 2f);
                foreach (NomCourbe ligne in g.Lignes) { ligne.Compose = facteur == 1f ? ligne.Base : Agrandie(ligne.Base, facteur, milieu); ligne.Agrandissement = facteur; ligne.AMailler = true; }
            }
        }
        // Une composition agrandie de `facteur` autour de `milieu` : ses lettres écartées d'autant, leur corps grandi d'autant, leur sens gardé.
        static NomCompose Agrandie(NomCompose compose, float facteur, Vector2 milieu)
        {
            var lettres = new PlaceDeLettre[compose.Lettres.Count];
            for (int i = 0; i < lettres.Length; i++) { PlaceDeLettre l = compose.Lettres[i]; lettres[i] = new PlaceDeLettre(milieu + (l.Point - milieu) * facteur, l.Sens); }
            return new NomCompose(compose.Corps * facteur, compose.Interlettre * facteur, compose.Etendue * facteur, lettres);
        }
        // Ce que vaut un km de la carte à l'écran, en pixels, au milieu d'un tracé : mesuré dans le sens de l'écriture et en travers, le plus grand des deux.
        float PxParKm(in Regard regard, NomCourbe nom)
        {
            if (!ReferenceEquals(nom.DuRepere, nom.Trace))
            {
                TraceDeNom trace = nom.DuRepere = nom.Trace; float milieu = (trace.Debut + trace.Fin) / 2f; Vector2 p = trace.Point(milieu), sens = trace.Sens(milieu), haut = new Vector2(-sens.y, sens.x);
                nom.Milieu = Poser(p); nom.EnLong = Poser(p + sens); nom.EnTravers = Poser(p + haut);
            }
            Vector3 ici = regard.Place(nom.Milieu); if (ici.z <= 0f) return 0f;
            Vector2 enLong = regard.Place(nom.EnLong), enTravers = regard.Place(nom.EnTravers);
            return Mathf.Max((enLong - (Vector2)ici).magnitude, (enTravers - (Vector2)ici).magnitude);
        }

        void Demander(string lettres, int taille) => police.RequestCharactersInTexture(lettres + CAPITALE, taille);
        void Atlas() { if (!matieresCreees) return; encre.mainTexture = police.material.mainTexture; halo.mainTexture = police.material.mainTexture; }

        // L'atlas vient d'être refait : les noms montrés se remaillent tout de suite, sans rien demander à la police,
        // et tout sera redemandé à la prochaine image.
        void AtlasRefait(Font changee)
        {
            if (changee != police) return;
            refait = true; Atlas();
            foreach (NomCourbe nom in lignes) if (nom.Opacite > 0f && nom.Taille > 0) Mailler(nom);
        }

        // Le maillage d'un nom en chantier : un seul à la fois, toujours les mêmes listes.
        readonly List<Vector3> sommets = new List<Vector3>(); readonly List<Vector2> uv = new List<Vector2>(), rayons = new List<Vector2>(); readonly List<Vector4> cadres = new List<Vector4>(); readonly List<int> triangles = new List<int>(); readonly List<Color32> teintes = new List<Color32>();
        // Un carré par lettre, à sa place sur le tracé ; les capitales sont centrées en hauteur sur la ligne du tracé.
        // Le carré déborde du dessin de la lettre de la marge du halo, et son cadre dit où la lettre finit dans l'atlas.
        void Mailler(NomCourbe nom)
        {
            int taille = nom.Taille; float echelle = nom.Corps / taille, rayon = RAYON_DU_HALO * taille, marge = Mathf.Ceil(rayon) + 1f;
            float capitale = police.GetCharacterInfo(CAPITALE[0], out CharacterInfo h, taille) && h.maxY > 0 ? h.maxY : HAUTEUR_DE_CAPITALE * taille;
            float pente = nom.Style == StyleDeNom.Italique ? PENTE_DE_L_ITALIQUE : 0f, espace = nom.Style == StyleDeNom.Italique ? ESPACEMENT_DE_L_ITALIQUE * taille : 0f;
            int n = nom.Ecrit.Length; sommets.Clear(); uv.Clear(); cadres.Clear(); rayons.Clear(); triangles.Clear();
            bool complet = true;
            for (int i = 0; i < n; i++)
            {
                if (char.IsWhiteSpace(nom.Ecrit[i])) continue;
                if (!police.GetCharacterInfo(nom.Ecrit[i], out CharacterInfo lettre, taille)) { complet = false; continue; }
                if (lettre.glyphWidth == 0 || lettre.glyphHeight == 0) continue;
                PlaceDeLettre place = nom.Compose.Lettres[i]; Vector2 sens = place.Sens, haut = place.Haut; int premier = sommets.Count;
                // Dans l'atlas, ce que vaut un pixel de la lettre vers sa droite et vers son haut : une lettre peut y être couchée.
                Vector2 bas = lettre.uvBottomLeft, versLaDroite = (lettre.uvBottomRight - bas) / (lettre.maxX - lettre.minX), versLeHaut = (lettre.uvTopLeft - bas) / (lettre.maxY - lettre.minY);
                Vector2 coin = lettre.uvTopRight; var cadre = new Vector4(Mathf.Min(bas.x, coin.x), Mathf.Min(bas.y, coin.y), Mathf.Max(bas.x, coin.x), Mathf.Max(bas.y, coin.y));
                float x0 = lettre.minX - marge, x1 = lettre.maxX + marge, y0 = lettre.minY - marge, y1 = lettre.maxY + marge;
                int carreaux = Mathf.Clamp(Mathf.CeilToInt(Mathf.Max(x1 - x0, y1 - y0) * echelle / CARREAU_KM), 1, CARREAUX_MAX), cote = carreaux + 1;
                for (int ligne = 0; ligne < cote; ligne++)
                    for (int colonne = 0; colonne < cote; colonne++)
                    {
                        float x = Mathf.Lerp(x0, x1, colonne / (float)carreaux), y = Mathf.Lerp(y0, y1, ligne / (float)carreaux);
                        sommets.Add(Poser(place.Point + sens * ((x - (lettre.advance + espace) / 2f + pente * (y - capitale / 2f)) * echelle) + haut * ((y - capitale / 2f) * echelle)));
                        uv.Add(bas + versLaDroite * (x - lettre.minX) + versLeHaut * (y - lettre.minY)); cadres.Add(cadre); rayons.Add(new Vector2(rayon, 0f));
                    }
                for (int ligne = 0; ligne < carreaux; ligne++)
                    for (int colonne = 0; colonne < carreaux; colonne++)
                    {
                        int a = premier + ligne * cote + colonne, b = a + 1, c = a + cote, d = c + 1;
                        triangles.Add(a); triangles.Add(d); triangles.Add(b); triangles.Add(a); triangles.Add(c); triangles.Add(d);
                    }
            }
            Mesh m = nom.Maillage; m.Clear(); m.SetVertices(sommets); m.SetUVs(0, uv); m.SetUVs(1, cadres); m.SetUVs(2, rayons);
            m.subMeshCount = matieres.Length; for (int s = 0; s < matieres.Length; s++) m.SetTriangles(triangles, s);
            m.RecalculateBounds(); nom.AMailler = !complet; Teinter(nom);
        }
        Vector3 Poser(Vector2 p) => sol != null ? sol(p) : new Vector3(p.x, HAUTEUR, p.y);

        // Par sommet : l'opacité du nom (alpha) et la force de son halo (rouge) ; sous le shader de la police, la teinte de l'encre.
        void Teinter(NomCourbe nom)
        {
            var teinte = new Color32((byte)Mathf.RoundToInt(255f * nom.Halo), 0, 0, (byte)Mathf.RoundToInt(255f * nom.Opacite));
            if (!matieresCreees) { teinte = deSecours; teinte.a = (byte)Mathf.RoundToInt(255f * FORCE * nom.Opacite); }
            teintes.Clear(); for (int k = nom.Maillage.vertexCount; k > 0; k--) teintes.Add(teinte); nom.Maillage.SetColors(teintes);
        }

        // Range ces groupes dans cet ordre, et retire tout ce qui n'en est pas ; les lettres se redemandent à la police.
        void Garder(List<Groupe> suivants)
        {
            var gardees = new HashSet<NomCourbe>(suivants.SelectMany(g => g.Lignes)); foreach (NomCourbe nom in lignes) if (!gardees.Contains(nom)) { Detruire(nom.Maillage); if (nom.Rendu != null) Detruire(nom.Rendu.gameObject); }
            noms.Clear(); lignes.Clear(); groupes.Clear(); foreach (Groupe g in suivants) { groupes.Add(g); noms.Add(g.Lignes[0]); lignes.AddRange(g.Lignes); }
            for (int t = 0; t < TAILLES.Length; t++) { demandes[t] = null; signatures[t] = 0; }
        }
        void Vider() => Garder(new List<Groupe>());
        static void Detruire(UnityEngine.Object o) { if (o == null) return; if (Application.isPlaying) UnityEngine.Object.Destroy(o); else UnityEngine.Object.DestroyImmediate(o); }
    }
}
