using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Text;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Pont {
    // Ce qu'une armée fait, tel que le monde le dit.
    public enum EtatDArmee { Marche, Camp, Siege }

    // Les soldats, les tentes et les engins que la carte pose là où le monde a une armée (`3d/local3d/carte/armees.py`). De près, un groupe de figurines dressé sur le
    // sol, d'autant plus nombreux que l'armée est forte ; de loin, le même à la plume, une image debout face à la caméra comme celles des villes (`VignettesDeCarte`). Les
    // gens portent la livrée de leur pays, et leur bannière ses armes : l'appelant les donne à chaque armée (`LIVREE`, `ECU`, `BANNIERE`).
    // Un groupe se compte en mètres de ses hommes, son milieu à l'origine : le transform qui le porte dit combien de km vaut un mètre. Un dessin se compte en côtés de sa
    // case, son pied à 0. Du décor : aucune forme ne dit un nombre du monde.
    public sealed class TroupesDeCarte : IDisposable {
        public const string RESSOURCE = "Forge/armees-de-carte", SHADER = "Forge/ArmeeDeCarte"; private const string SIGNE = "FAC1";
        // Une petite troupe, une armée, un ost : en deçà de `HOMMES_D_UNE_ARMEE`, de `HOMMES_D_UN_OST`, au-delà.
        public const int FORCES = 3, CAPS = 16; public const long HOMMES_D_UNE_ARMEE = 1000, HOMMES_D_UN_OST = 4000;
        public static int Force(long hommes) => hommes < HOMMES_D_UNE_ARMEE ? 0 : hommes < HOMMES_D_UN_OST ? 1 : 2;
        // Vers où regarde qui marche ainsi, en seizièmes de tour depuis le nord, dans le sens des aiguilles.
        public static int Cap(Vector2 vers) => vers.sqrMagnitude < 1e-8f ? CAPS / 2 : (Mathf.RoundToInt(Mathf.Atan2(vers.x, vers.y) / (2f * Mathf.PI) * CAPS) + CAPS) % CAPS;
        // Le cap qu'une marche montre, en degrés : le sien, ramené vers l'est ou l'ouest ; de face ou de dos, un cavalier ne se lirait pas.
        private const float RAMENE = 0.70f;
        private static float CapMontre(int cap) { float est = Mathf.DeltaAngle(90f, cap * 360f / CAPS); return est > -90.1f && est < 90.1f ? 90f + RAMENE * est : 270f + RAMENE * Mathf.DeltaAngle(180f, est); }
        // Ce qu'un homme d'un mètre couvre de l'écran, en pixels d'un écran de 1080 : plein tout près, un peu moins quand la vue monte.
        public const float PX_PAR_METRE = 31f, PX_PAR_METRE_DE_LOIN = 20f; private const float DEMI_PLEINE_KM = 34f, DEMI_MOINDRE_KM = 104f;
        public static float PxParMetre(float demi) => Mathf.Lerp(PX_PAR_METRE, PX_PAR_METRE_DE_LOIN, Mathf.SmoothStep(0f, 1f, Mathf.Log(Mathf.Max(demi, 1e-3f) / DEMI_PLEINE_KM) / Mathf.Log(DEMI_MOINDRE_KM / DEMI_PLEINE_KM)));
        // Vue de haut, une figurine se renverse : son corps ne fait jamais moins que cet angle avec le regard, en degrés.
        private const float REGARD = 54f;

        public static readonly int LIVREE = Shader.PropertyToID("_Livree"), ECU = Shader.PropertyToID("_Ecu"), BANNIERE = Shader.PropertyToID("_Banniere");
        private static readonly int PENCHE = Shader.PropertyToID("_Penche"), RESTE = Shader.PropertyToID("_Reste"), MASQUEE = Shader.PropertyToID("_Masquee");

        [StructLayout(LayoutKind.Sequential)]
        private struct Sommet { public ushort X, Y, Z, Souple; public uint Normale; public Color32 Teinte; public ushort U, V, PiedX, PiedZ; public Color32 Etat; } // `Etat` : son genre, puis un hasard propre à chaque homme
        private static readonly VertexAttributeDescriptor[] DISPOSITION = {
            new VertexAttributeDescriptor(VertexAttribute.Position, VertexAttributeFormat.Float16, 4), new VertexAttributeDescriptor(VertexAttribute.Normal, VertexAttributeFormat.SNorm8, 4), new VertexAttributeDescriptor(VertexAttribute.Color, VertexAttributeFormat.UNorm8, 4),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord0, VertexAttributeFormat.Float16, 2), new VertexAttributeDescriptor(VertexAttribute.TexCoord1, VertexAttributeFormat.Float16, 2), new VertexAttributeDescriptor(VertexAttribute.TexCoord2, VertexAttributeFormat.UNorm8, 4),
        };
        private sealed class Modele { public int Sommets; public byte[] Plans; public ushort[] Indices; public float En(int colonne, int s) => Mathf.HalfToFloat((ushort)(Plans[colonne * Sommets + s] | Plans[(colonne + 1) * Sommets + s] << 8)); public byte Octet(int colonne, int s) => Plans[colonne * Sommets + s]; }
        private const int OCTETS_D_UN_SOMMET = 21;
        private readonly Dictionary<string, Modele> modeles = new Dictionary<string, Modele>();

        // Un groupe dressé : son maillage, ce qu'il couvre du sol autour de son milieu, et le haut de sa bannière, en mètres.
        public sealed class Groupe { public Mesh Maillage; public float Demi; public Vector3 Haut; }
        // Un dessin à la plume : son image, celle où sa bannière montre les armes, ce qu'il couvre à gauche et à droite de son pied, et sa hauteur.
        public sealed class Dessin { public Mesh Image, Banniere; public float Gauche, Droite, Haut; }
        private readonly Dictionary<(EtatDArmee, int, int), Groupe> groupes = new Dictionary<(EtatDArmee, int, int), Groupe>(); private Dessin[] dessins;
        // La matière des figurines ; celle des dessins, et celle de leurs bannières, dessinées juste après eux.
        public Material Figurines { get; private set; } public Material Dessins { get; private set; } public Material Bannieres { get; private set; }
        // L'ombre d'un groupe dressé là : la même forme, vue de la lumière.
        public void Porter(CommandBuffer ordres, Mesh groupe, Matrix4x4 place) => ordres.DrawMesh(groupe, place, Figurines, 0, Figurines.FindPass("Porter"));
        // La part du côté d'un dessin qui est sous son pied.
        public float Pied { get; private set; }

        private TroupesDeCarte() { }
        // Les troupes, prêtes à dessiner ; à appeler du fil principal.
        public static TroupesDeCarte Lever() {
            var fichier = Resources.Load<TextAsset>(RESSOURCE); var planche = Resources.Load<Texture2D>(RESSOURCE); Shader dressees = Resources.Load<Shader>(SHADER), images = Resources.Load<Shader>(VignettesDeCarte.SHADER);
            if (fichier == null || planche == null || dressees == null || images == null) throw new InvalidOperationException("les armées de la carte manquent : jouer `3d/local3d/carte/armees.py`");
            var t = new TroupesDeCarte(); t.Lire(fichier.bytes, planche); Resources.UnloadAsset(fichier);
            t.Figurines = new Material(dressees) { name = "Armées de la carte" }; t.Dessins = new Material(images) { name = "Armées à la plume", renderQueue = dressees.renderQueue }; t.Dessins.SetTexture(VignettesDeCarte.IMAGE, planche); t.Dessins.SetFloat(MASQUEE, 1f);
            t.Bannieres = new Material(images) { name = "Bannières à la plume", renderQueue = dressees.renderQueue + 1 }; return t;
        }
        public void Dispose() {
            foreach (Groupe g in groupes.Values) Oter(g.Maillage); groupes.Clear(); if (dessins != null) foreach (Dessin d in dessins) { Oter(d.Image); Oter(d.Banniere); } dessins = null; Oter(Figurines); Oter(Dessins); Oter(Bannieres);
        }
        private static void Oter(UnityEngine.Object o) { if (o == null) return; if (Application.isPlaying) UnityEngine.Object.Destroy(o); else UnityEngine.Object.DestroyImmediate(o); }

        // Ce que cette vue montre des figurines, de 0 à 1 ; leurs dessins en montrent le reste. `biais` : l'écart de la caméra à la verticale, en degrés.
        public void Regler(float pres, float biais) {
            Figurines.SetFloat(RESTE, pres); Figurines.SetFloat(PENCHE, Penche(biais) * Mathf.Deg2Rad); Dessins.SetFloat(RESTE, 1f - pres); Bannieres.SetFloat(RESTE, 1f - pres);
        }
        public static float Penche(float biais) => Mathf.Max(0f, REGARD - biais);

        private void Lire(byte[] fichier, Texture2D planche) {
            using var flux = new MemoryStream(fichier); using var lecteur = new BinaryReader(flux, Encoding.UTF8); if (Encoding.ASCII.GetString(lecteur.ReadBytes(4)) != SIGNE) throw new InvalidDataException("armées de la carte : signe inconnu");
            var lus = new (string nom, int sommets, int indices)[lecteur.ReadInt32()]; for (int k = 0; k < lus.Length; k++) lus[k] = (Encoding.UTF8.GetString(lecteur.ReadBytes(lecteur.ReadByte())), lecteur.ReadInt32(), lecteur.ReadInt32());
            dessins = new Dessin[lecteur.ReadInt32()]; int colonnes = lecteur.ReadInt32(), rangs = lecteur.ReadInt32(); Pied = lecteur.ReadSingle(); const float RETRAIT_TX = 1.5f; float bu = RETRAIT_TX / planche.width, bv = RETRAIT_TX / planche.height;
            for (int k = 0; k < dessins.Length; k++) {
                var coins = new Vector2[4]; for (int c = 0; c < 4; c++) coins[c] = new Vector2(lecteur.ReadSingle(), lecteur.ReadSingle()); int i = k % colonnes, j = k / colonnes; var d = dessins[k] = new Dessin { Gauche = lecteur.ReadSingle(), Droite = lecteur.ReadSingle(), Haut = lecteur.ReadSingle() };
                // La moitié haute de la planche porte les dessins ; la moitié basse, à la même place, ce qui y prend la livrée.
                d.Image = Carre("Dessin d'une armée " + k, new[] { new Vector2(-0.5f, -Pied), new Vector2(0.5f, -Pied), new Vector2(-0.5f, 1f - Pied), new Vector2(0.5f, 1f - Pied) }, Rect.MinMaxRect(i / (float)colonnes + bu, 1f - (j + 1) / (2f * rangs) + bv, (i + 1) / (float)colonnes - bu, 1f - j / (2f * rangs) - bv));
                d.Banniere = Carre("Bannière d'une armée " + k, coins, new Rect(0f, 0f, 1f, 1f));
            }
            using var clair = new DeflateStream(flux, CompressionMode.Decompress);
            byte[] Prendre(int n) { var sortie = new byte[n]; for (int lu = 0; lu < n;) { int ici = clair.Read(sortie, lu, n - lu); if (ici <= 0) throw new InvalidDataException("armées de la carte : fichier tronqué"); lu += ici; } return sortie; }
            foreach (var (nom, sommets, indices) in lus) { var m = new Modele { Sommets = sommets, Plans = Prendre(sommets * OCTETS_D_UN_SOMMET), Indices = new ushort[indices] }; Buffer.BlockCopy(Prendre(2 * indices), 0, m.Indices, 0, 2 * indices); modeles[nom] = m; }
        }
        private static Mesh Carre(string nom, Vector2[] coins, Rect image) {
            var m = new Mesh { name = nom, vertices = Array.ConvertAll(coins, c => (Vector3)c), uv = new[] { image.min, new Vector2(image.xMax, image.yMin), new Vector2(image.xMin, image.yMax), image.max }, triangles = new[] { 0, 2, 1, 1, 2, 3 } }; m.bounds = new Bounds(Vector3.zero, Vector3.one * 4f); return m;
        }

        // Le dessin d'une armée ; en marche, il va vers l'est ou vers l'ouest.
        public Dessin ALaPlume(EtatDArmee etat, int force, bool versLEst) => dessins[(etat == EtatDArmee.Marche ? versLEst ? 0 : FORCES : etat == EtatDArmee.Camp ? 2 * FORCES : 3 * FORCES) + Mathf.Clamp(force, 0, FORCES - 1)];

        // --- Qui se tient où ------------------------------------------------------------------------------------------------------------------------

        // Un modèle dans son groupe : à droite et devant son milieu, en mètres, son cap en degrés et sa taille. Une marche va droit devant elle ; un camp se regarde du sud ; un
        // siège fait face à l'est. Le porteur tient sa bannière, qui se dresse devant lui.
        private readonly struct Place { public readonly string Modele; public readonly float X, Z, Cap, Taille; public Place(string modele, float x, float z, float cap = 0f, float taille = 1f) { Modele = modele; X = x; Z = z; Cap = cap; Taille = taille; } }
        private const string DRAPEAU = "bannière", PORTEUR = "porte-bannière en marche"; private static readonly Vector2 MAIN = new Vector2(0.01f, 0.32f);
        private static readonly Place[][] MARCHES = {
            new[] { new Place("homme à l'écu en marche", -0.35f, 0.80f), new Place(PORTEUR, 0.45f, -0.05f), new Place("arbalétrier en marche", -0.62f, -0.42f) },
            new[] { new Place("chevalier en marche", -0.20f, 1.30f), new Place(PORTEUR, 0.80f, -0.10f), new Place("piquier en marche", -0.95f, -0.25f), new Place("hallebardier en marche", -0.08f, -0.55f), new Place("arbalétrier en marche", -0.80f, -1.25f), new Place("homme à l'écu en marche", 0.62f, -1.15f) },
            new[] { new Place("chevalier en marche", -0.95f, 1.55f), new Place("chevalier en marche", 0.50f, 1.85f), new Place(PORTEUR, 1.10f, 0.15f), new Place("hallebardier en marche", 0.18f, -0.15f), new Place("piquier en marche", -0.72f, -0.30f), new Place("piquier en marche", -1.55f, -0.45f), new Place("homme à l'écu en marche", 0.95f, -1.05f), new Place("arbalétrier en marche", 0.02f, -1.25f), new Place("hallebardier en marche", -0.95f, -1.40f) },
        };
        private static readonly Place[][] CAMPS = {
            new[] { new Place("tente", -0.60f, 0.45f, 158f, 0.92f), new Place(DRAPEAU, 0.60f, 0.50f), new Place("feu", 0.72f, -0.62f, 0f, 0.92f), new Place("piquier", 1.55f, -0.10f, 214f) },
            new[] { new Place("pavillon", -0.30f, 0.95f, 180f, 0.80f), new Place("tente", -1.95f, -0.05f, 142f, 0.84f), new Place(DRAPEAU, 1.20f, 0.55f), new Place("feu", 0.42f, -1.05f, 0f, 0.95f), new Place("hallebardier", 1.62f, -0.55f, 208f), new Place("arbalétrier", -0.55f, -1.30f, 150f) },
            new[] { new Place("pavillon", -0.35f, 1.15f, 180f, 0.90f), new Place("tente", -2.25f, 0.25f, 142f, 0.90f), new Place("tente", 2.35f, 0.95f, 214f, 0.90f), new Place(DRAPEAU, 1.18f, 0.25f), new Place("faisceau", -1.40f, -1.25f, 180f, 0.92f), new Place("feu", 0.30f, -1.15f, 0f, 1f), new Place("hallebardier", 1.75f, -0.70f, 208f), new Place("homme à l'écu", -0.40f, -1.62f, 165f), new Place("arbalétrier", 1.05f, -1.60f, 230f) },
        };
        private static readonly Place[][] SIEGES = {
            new[] { new Place("trébuchet", -0.55f, 0.55f, 70f, 0.66f), new Place("mantelet", 1.35f, -0.35f, 98f, 0.90f), new Place("arbalétrier", 0.72f, -0.45f, 92f), new Place(DRAPEAU, -1.35f, -0.35f) },
            new[] { new Place("trébuchet", -0.55f, 0.70f, 70f, 0.74f), new Place("mantelet", 1.55f, -0.45f, 98f, 0.92f), new Place("mantelet", 1.45f, 1.15f, 82f, 0.92f), new Place("arbalétrier", 0.92f, -0.55f, 92f), new Place("hallebardier", -0.10f, -1.15f, 110f), new Place(DRAPEAU, -1.55f, -0.40f) },
            new[] { new Place("trébuchet", -0.35f, 0.70f, 70f, 0.80f), new Place("pavillon", -2.45f, 1.35f, 180f, 0.74f), new Place("mantelet", 1.75f, -0.55f, 98f, 0.92f), new Place("mantelet", 1.65f, 1.15f, 82f, 0.92f), new Place("arbalétrier", 1.12f, -0.65f, 92f), new Place("arbalétrier", 1.02f, 0.95f, 88f), new Place("hallebardier", 0.05f, -1.30f, 104f), new Place("homme à l'écu", -1.15f, -1.25f, 100f), new Place(DRAPEAU, -1.95f, -0.45f) },
        };

        // Le groupe d'une armée de cette force. `cap` : vers où va une marche (`Cap`) ; pour un siège, l'est ou l'ouest, du côté de ce qu'il assiège. Le même, demandé deux fois, est le même.
        public Groupe Dresser(EtatDArmee etat, int force, int cap) {
            force = Mathf.Clamp(force, 0, FORCES - 1); bool versLOuest = cap > CAPS / 2; cap = etat == EtatDArmee.Marche ? ((cap % CAPS) + CAPS) % CAPS : etat == EtatDArmee.Siege && versLOuest ? 1 : 0;
            if (groupes.TryGetValue((etat, force, cap), out Groupe deja) && deja.Maillage != null) return deja;
            var sommets = new List<Sommet>(); var indices = new List<int>(); var g = new Groupe { Maillage = new Mesh { name = Nom(etat) } }; float tour = etat == EtatDArmee.Marche ? CapMontre(cap) : 0f, miroir = etat == EtatDArmee.Siege && cap == 1 ? -1f : 1f;
            foreach (Place p in (etat == EtatDArmee.Marche ? MARCHES : etat == EtatDArmee.Camp ? CAMPS : SIEGES)[force]) {
                Vector2 pied = Tourner(new Vector2(miroir * p.X, p.Z), tour); int rang = sommets.Count; float hasard = Mathf.Repeat(0.37f * p.X + 0.71f * p.Z + 0.13f * p.Modele.Length, 1f), versOu = miroir * p.Cap + tour + (p.Modele == DRAPEAU ? 0f : 14f * (hasard - 0.5f));
                Poser(p.Modele, pied, versOu, p.Taille, hasard); if (p.Modele == PORTEUR) Poser(DRAPEAU, pied + Tourner(MAIN, versOu), 0f, 1f, hasard);
                void Poser(string modele, Vector2 ou, float versLa, float taille, float sort) => Ajouter(modeles[modele], modele == DRAPEAU, ou, versLa, taille, sort, sommets, indices, g);
            }
            g.Maillage.SetVertexBufferParams(sommets.Count, DISPOSITION); g.Maillage.SetVertexBufferData(sommets, 0, 0, sommets.Count); g.Maillage.indexFormat = IndexFormat.UInt32; g.Maillage.SetTriangles(indices, 0, false);
            // Le shader le pose sur le sol, le penche et l'agite : ses bornes laissent de la place.
            g.Maillage.bounds = new Bounds(Vector3.zero, Vector3.one * 24f); g.Maillage.UploadMeshData(true); return groupes[(etat, force, cap)] = g;
        }
        public static string Nom(EtatDArmee etat) => etat == EtatDArmee.Marche ? "Armée en marche" : etat == EtatDArmee.Camp ? "Armée au camp" : "Armée au siège";
        private static Vector2 Tourner(Vector2 p, float cap) { float a = cap * Mathf.Deg2Rad, c = Mathf.Cos(a), s = Mathf.Sin(a); return new Vector2(p.x * c + p.y * s, p.y * c - p.x * s); }
        private static void Ajouter(Modele m, bool drapeau, Vector2 pied, float cap, float taille, float hasard, List<Sommet> sommets, List<int> indices, Groupe g) {
            int premier = sommets.Count; ushort px = Mathf.FloatToHalf(pied.x), pz = Mathf.FloatToHalf(pied.y); byte sort = (byte)Mathf.RoundToInt(255f * hasard);
            for (int s = 0; s < m.Sommets; s++) {
                Vector2 ici = Tourner(new Vector2(m.En(0, s), m.En(4, s)), cap) * taille, vers = Tourner(new Vector2((sbyte)m.Octet(8, s), (sbyte)m.Octet(10, s)), cap); float haut = m.En(2, s) * taille;
                uint normale = (byte)(sbyte)Mathf.RoundToInt(vers.x) | (uint)m.Octet(9, s) << 8 | (uint)(byte)(sbyte)Mathf.RoundToInt(vers.y) << 16;
                sommets.Add(new Sommet { X = Mathf.FloatToHalf(ici.x), Y = Mathf.FloatToHalf(haut), Z = Mathf.FloatToHalf(ici.y), Souple = (ushort)(m.Octet(6, s) | m.Octet(7, s) << 8), Normale = normale, Teinte = new Color32(m.Octet(12, s), m.Octet(13, s), m.Octet(14, s), m.Octet(15, s)),
                    U = (ushort)(m.Octet(16, s) | m.Octet(17, s) << 8), V = (ushort)(m.Octet(18, s) | m.Octet(19, s) << 8), PiedX = px, PiedZ = pz, Etat = new Color32(m.Octet(20, s), sort, 0, 0) });
                if (drapeau) { if (haut > g.Haut.y) g.Haut = new Vector3(pied.x, haut, pied.y); } else g.Demi = Mathf.Max(g.Demi, (pied + ici).magnitude);
            }
            foreach (ushort i in m.Indices) indices.Add(premier + i);
        }
    }
}
