using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Forge.Pont {
    // Ce que la plume dessine quand la carte est une feuille de papier : les montagnes, les collines, les bois, les champs, les vignes, les troupeaux, les villages, et sur la
    // mer sa rose des vents, ses nefs et ses bêtes. Rien n'est rangé ici de ce qui couvre la terre : chaque place d'une grille qui couvre la vue lit sur
    // la carte graphique le vrai relief et le couvert servi (`Terre.hlsl`), et porte la montagne, le bois ou rien qu'ils y disent. Un dessin garde sa
    // taille à l'écran. Quand la vue monte, une place sur quatre reste et les autres s'effacent avant que l'écart ne double ; une montagne
    // tient au plus haut de sa case, et celle qui reste la dernière est la plus haute de toutes. Chaque lieu servi a son village, à sa place, et le garde tant qu'aucun de plus gros
    // n'est trop près à l'écran.
    public sealed class DessinsDeCarte : IDisposable {
        public const string SHADER = "Forge/DessinDeCarte";
        // Les sortes, dans l'ordre où le shader les nomme.
        public static readonly string[] SORTES = { "alpe", "mont", "colline", "futaie", "bosquet", "sapins", "meles", "midi", "palmes", "dunes", "marais", "champs", "vignes", "verger", "troupeau", "lande", "moulin", "village" };
        // Un bois qui perd ses feuilles a ses jumelles d'hiver, du même rang, sous ce nom.
        public const string EN_HIVER = " en hiver";
        // Le côté d'une case de la planche et l'écart entre deux places, en parts de la hauteur de l'écran ; l'écart au plus près, en km ; et ce que
        // l'écart garde du nord au sud, où les dessins se recouvrent.
        public const float COTE = 0.068f, ECART = 0.042f, ECART_KM = 12f, APLATI = 0.52f;
        // Une place s'écarte au plus de tant de fois son écart, et un dessin déborde de son pied : la grille déborde de la vue d'autant.
        private const int DEBORD = 5, NIVEAUX = 5, DESSINS_MAX = 60000, RESERVES_MAX = 128;
        // Un ornement de la mer : son milieu, la moitié de son côté en km, sa case, et de quel côté il regarde.
        private static readonly int GRILLE = Shader.PropertyToID("_Dessins"), CADRE = Shader.PropertyToID("_DessinsCadre"), CASES = Shader.PropertyToID("_DessinsCases"), RESERVES = Shader.PropertyToID("_Reserves"), ORNEMENTS = Shader.PropertyToID("_OrnementsDeMer");
        // Les ornements : la place de chacun en km de la projection (EPSG:3035), la moitié de son côté, sa case (0 la rose, puis les nefs et les bêtes), et -1 s'il se
        // tourne vers l'ouest. Tous tiennent dans un vide de la mer, loin des côtes et des noms des mers.
        private static readonly (float est, float nord, float demi, int lequel, int sens)[] PLACES = {
            (2790f, 3010f, 285f, 0, 1), (2700f, 3590f, 120f, 1, 1), (2900f, 4080f, 165f, 4, 1), (3300f, 4250f, 110f, 1, -1), (3850f, 3960f, 100f, 1, 1), (3965f, 2020f, 88f, 2, 1),
            (6090f, 1350f, 120f, 2, -1), (2590f, 1560f, 120f, 1, 1), (2560f, 2210f, 118f, 3, 1), (6010f, 2470f, 88f, 2, 1), (4640f, 1290f, 92f, 3, -1), (3080f, 2790f, 74f, 1, 1), (4790f, 3790f, 52f, 1, -1), (5650f, 1290f, 78f, 2, 1),
        };
        // La case d'un ornement dans leur planche, en parts d'elle depuis le bas : la rose en tient la moitié gauche, une nef ou une bête un huitième. Le shader compte de même.
        public static Rect CaseDOrnement(int lequel) => lequel == 0 ? new Rect(0f, 0f, 0.5f, 1f) : new Rect(lequel % 2 == 1 ? 0.5f : 0.75f, lequel <= 2 ? 0.5f : 0f, 0.25f, 0.5f);
        // D'où partent les rhumbs qui courent sur la mer : la rose, et cinq nœuds sans dessin ; jusqu'où ils se taisent, en km, et s'ils ont leurs quarts.
        private static readonly (float est, float nord, float vide, bool quarts)[] ROSES = { (2790f, 3010f, 236f, true), (3965f, 2060f, 0f, false), (6090f, 1350f, 0f, false), (3700f, 3850f, 0f, false), (5050f, 1450f, 0f, false), (6010f, 2470f, 0f, false) };
        private readonly Material materiau; private readonly GraphicsBuffer indices; private readonly MaterialPropertyBlock terre = new MaterialPropertyBlock(), mer = new MaterialPropertyBlock(), hameaux = new MaterialPropertyBlock();
        private readonly Vector4[] reserves = new Vector4[RESERVES_MAX]; private int reservees;
        public int Places { get; private set; } // au dernier dessin
        private GraphicsBuffer villages;

        private DessinsDeCarte(Material materiau, TerrainDeCarte terrain) {
            this.materiau = materiau; indices = new GraphicsBuffer(GraphicsBuffer.Target.Index, 6, sizeof(ushort)); indices.SetData(new ushort[] { 0, 2, 1, 1, 2, 3 });
            var places = new Vector4[2 * PLACES.Length];
            for (int k = 0; k < PLACES.Length; k++) { var p = PLACES[k]; places[2 * k] = new Vector4(p.est - (float)(terrain.Origine.X / 1000.0), p.nord - (float)(terrain.Origine.Y / 1000.0), p.demi, p.lequel); places[2 * k + 1] = new Vector4(p.sens, 0f, 0f, 0f); }
            materiau.SetVectorArray(ORNEMENTS, places);
            var roses = new Vector4[ROSES.Length]; for (int k = 0; k < roses.Length; k++) { var r = ROSES[k]; roses[k] = new Vector4(r.est - (float)(terrain.Origine.X / 1000.0), r.nord - (float)(terrain.Origine.Y / 1000.0), r.vide, r.quarts ? 1f : 0f); }
            Shader.SetGlobalVectorArray("_TerreRoses", roses);
        }
        // Nul sans son shader ou sans ses planches : de loin, la carte n'a que ses lavis.
        public static DessinsDeCarte Tracer(DecorDeCarte decor, TerrainDeCarte terrain, Vector4[] villages) {
            Shader dessin = Resources.Load<Shader>("Forge/DessinDeCarte"); if (dessin == null || decor.encres == null || decor.ornements == null) return null;
            var sortes = new Vector4[SORTES.Length];
            for (int k = 0; k < sortes.Length; k++) {
                bool la = false; foreach (var s in decor.sortes) if (s.nom == SORTES[k] && s.nombre > 0) { sortes[k] = new Vector4(s.premiere, s.nombre, 0f, 0f); la = true; } if (!la) return null;
                foreach (var s in decor.sortes) if (s.nom == SORTES[k] + EN_HIVER && s.nombre == (int)sortes[k].y) sortes[k].z = s.premiere;
            }
            var materiau = new Material(dessin) { name = "Dessins de la carte" }; materiau.SetTexture("_Encres", decor.encres); materiau.SetTexture("_Ornements", decor.ornements); materiau.SetVectorArray("_Sortes", sortes);
            materiau.SetVector(CASES, new Vector4(decor.colonnesDesEncres, decor.rangeesDesEncres, decor.pied, decor.encres.width / (float)decor.colonnesDesEncres)); var d = new DessinsDeCarte(materiau, terrain); d.Loger(villages ?? new Vector4[terrain.NombreDeLieux + 1]); return d;
        }
        // Le village de chaque lieu, par numéro : sa place en km locaux ; à combien de km est le plus proche de plus gros que lui, moins dans les montagnes, 0 sans maison ; sa façon de
        // bâtir (`VignettesDeCarte.FaconDe`) et, en fraction, sa taille, d'après ses maisons sur une échelle logarithmique de `HAMEAU` à `VILLE` maisons. `fils` : tous, ou tant au plus.
        public const double HAMEAU = 3, VILLE = 65, MONTAGNE_DE_M = 300, MONTAGNE_A_M = 1200, SERRES_EN_MONTAGNE = 0.55; private const double AUTOUR_KM = 9, TRES_LOIN_KM = 1e5;
        public static Vector4[] Villages(TerrainDeCarte terrain, CarteLue carte, PaysageLu paysage, int fils = -1) {
            var v = new Vector4[terrain.NombreDeLieux + 1]; var gros = new List<(int maisons, int numero)>();
            for (int l = 0; l < terrain.NombreDeLieux; l++) {
                CelluleDuPaysage terre = paysage.De(carte.Cellules[terrain.CelluleDuLieu(l)].CellId); int rang = terrain.RangDuLieu(l); if (terre == null || rang >= terre.Lieux.Count || terre.Lieux[rang].Maisons <= 0) continue; LieuDuPaysage lieu = terre.Lieux[rang];
                double taille = Math.Log(lieu.Maisons / HAMEAU) / Math.Log(VILLE / HAMEAU); gros.Add((lieu.Maisons, l + 1));
                v[l + 1] = new Vector4((float)((lieu.Place.X - terrain.Origine.X) / 1000), (float)((lieu.Place.Y - terrain.Origine.Y) / 1000), 0f, VignettesDeCarte.FaconDe(terre) + (float)Math.Max(0, Math.Min(0.99, taille)));
            }
            gros.Sort((a, b) => a.maisons != b.maisons ? b.maisons.CompareTo(a.maisons) : a.numero.CompareTo(b.numero));
            System.Threading.Tasks.Parallel.For(0, gros.Count, new System.Threading.Tasks.ParallelOptions { MaxDegreeOfParallelism = fils }, k => {
                Vector4 p = v[gros[k].numero]; double proche = TRES_LOIN_KM * TRES_LOIN_KM; for (int j = 0; j < k; j++) { Vector4 q = v[gros[j].numero]; double dx = q.x - p.x, dz = q.y - p.y; proche = Math.Min(proche, dx * dx + dz * dz); }
                double bas = double.MaxValue, haut = double.MinValue; for (int c = 0; c < 9; c++) { double a = c * Math.PI / 4, r = c < 8 ? AUTOUR_KM * 1000 : 0, h = terrain.Relief.Altitude(terrain.Origine.X + p.x * 1000 + r * Math.Cos(a), terrain.Origine.Y + p.y * 1000 + r * Math.Sin(a)); bas = Math.Min(bas, h); haut = Math.Max(haut, h); }
                v[gros[k].numero].z = (float)(Math.Sqrt(proche) * (1 + (SERRES_EN_MONTAGNE - 1) * Math.Max(0, Math.Min(1, (haut - bas - MONTAGNE_DE_M) / (MONTAGNE_A_M - MONTAGNE_DE_M)))));
            });
            return v;
        }
        internal void Loger(Vector4[] desLieux) {
            if (villages == null || villages.count != desLieux.Length) { villages?.Dispose(); villages = new GraphicsBuffer(GraphicsBuffer.Target.Structured, desLieux.Length, 4 * sizeof(float)); materiau.SetBuffer("_Villages", villages); } villages.SetData(desLieux);
        }
        public void Dispose() { indices.Dispose(); villages?.Dispose(); if (Application.isPlaying) UnityEngine.Object.Destroy(materiau); else UnityEngine.Object.DestroyImmediate(materiau); }

        // Les places où autre chose se pose sur la carte, une ville par exemple : en km locaux, et leur rayon en pixels. La plume n'y dessine rien.
        public void Reserver(IReadOnlyList<Vector3> places) { reservees = Mathf.Min(places.Count, RESERVES_MAX); for (int k = 0; k < reservees; k++) reserves[k] = new Vector4(places[k].x, places[k].y, places[k].z, 0f); }

        // Dessine ce que cette vue montre ; `feuille` : ce que le papier a pris de la carte ; `couverte` : la terre porte-t-elle ses montagnes, ses bois et ses villages.
        internal void Dessiner(Camera camera, Rect vue, float demi, float feuille, bool couverte, Transform carte) {
            Places = 0; if (feuille <= 0f) return; float hauteur = Mathf.Max(1, camera.pixelHeight);
            mer.SetVector(CADRE, new Vector4(0f, 0f, 0f, 1f)); mer.SetVector(GRILLE, new Vector4(0f, 0f, 0f, feuille)); Lancer(camera, carte, mer, PLACES.Length); if (!couverte) return;
            float rang = Mathf.Max(0f, Mathf.Log(2f * demi * ECART / ECART_KM, 2f)); int niveau = Mathf.Min((int)rang, NIVEAUX); float ecart = ECART_KM * (1 << niveau), profond = ecart * APLATI;
            int i0 = Mathf.FloorToInt(vue.xMin / ecart) - DEBORD, j0 = Mathf.FloorToInt(vue.yMin / profond) - 2 * DEBORD, i1 = Mathf.CeilToInt(vue.xMax / ecart) + DEBORD, j1 = Mathf.CeilToInt(vue.yMax / profond) + DEBORD, colonnes = i1 - i0 + 1, rangees = j1 - j0 + 1;
            if (colonnes <= 0 || rangees <= 0 || (long)colonnes * rangees > DESSINS_MAX) return; Places = colonnes * rangees;
            // Du nord au sud : ce qui est devant recouvre ce qui est derrière.
            terre.SetVector(GRILLE, new Vector4(ECART_KM, niveau, Mathf.Clamp01(rang - niveau), feuille)); terre.SetVector(CADRE, new Vector4(i0, j1, colonnes, 0f)); terre.SetVector("_DessinsTaille", new Vector4(COTE * hauteur, APLATI, reservees, 0f)); terre.SetVectorArray(RESERVES, reserves);
            Lancer(camera, carte, terre, Places);
            hameaux.SetVector(CADRE, new Vector4(0f, 0f, 0f, 2f)); hameaux.SetVector(GRILLE, new Vector4(0f, 0f, 0f, feuille)); hameaux.SetVector("_DessinsTaille", new Vector4(COTE * hauteur, APLATI, reservees, 0f)); hameaux.SetVectorArray(RESERVES, reserves); Lancer(camera, carte, hameaux, villages.count - 1);
        }
        private void Lancer(Camera camera, Transform carte, MaterialPropertyBlock avec, int nombre) => Graphics.RenderPrimitivesIndexed(new RenderParams(materiau) { worldBounds = new Bounds(carte.position, Vector3.one * 1e5f), matProps = avec, camera = camera, layer = SolDeCarte.COUCHE, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false }, MeshTopology.Triangles, indices, 6, 0, nombre);
    }
}
