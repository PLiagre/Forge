using System;
using System.Collections.Generic;
using UnityEngine;

namespace Forge.Pont {
    // Le regard d'une caméra sur ce qui est posé sous une racine (sur le monde, sans racine), lu une fois par image : où un point est à l'écran, à quelle profondeur, et ce qu'un pixel y couvre de km. Les
    // mêmes calculs que `Camera.WorldToScreenPoint` et `FormesDeCarte.KmParPixel`, sans interroger la caméra pour chacun des noms et des villes que la carte règle à chaque image.
    public readonly struct Regard {
        private readonly Matrix4x4 versLEcran; private readonly Vector4 profond; private readonly float parKm, pres;
        // Ce que la caméra peint de l'écran, en pixels.
        public readonly Rect Ecran; public readonly int Hauteur;
        public Regard(Camera camera, Transform racine) {
            Ecran = camera.pixelRect; Hauteur = camera.pixelHeight; Matrix4x4 devant = racine != null ? camera.worldToCameraMatrix * racine.localToWorldMatrix : camera.worldToCameraMatrix; profond = -devant.GetRow(2);
            versLEcran = Matrix4x4.TRS(Ecran.center, Quaternion.identity, new Vector3(Ecran.width / 2f, Ecran.height / 2f, 1f)) * camera.projectionMatrix * devant;
            bool plate = camera.orthographic; pres = plate ? float.NegativeInfinity : camera.nearClipPlane;
            parKm = 2f * (plate ? camera.orthographicSize : Mathf.Tan(camera.fieldOfView * Mathf.Deg2Rad / 2f)) / Hauteur; perspective = !plate;
        }
        private readonly bool perspective;
        // À quelle distance devant la caméra, le long de son regard ; négative derrière elle.
        public float Profondeur(Vector3 p) => profond.x * p.x + profond.y * p.y + profond.z * p.z + profond.w;
        // Sa place à l'écran, en pixels, et sa profondeur en z.
        public Vector3 Place(Vector3 p) {
            float w = versLEcran.m30 * p.x + versLEcran.m31 * p.y + versLEcran.m32 * p.z + versLEcran.m33;
            return new Vector3((versLEcran.m00 * p.x + versLEcran.m01 * p.y + versLEcran.m02 * p.z + versLEcran.m03) / w, (versLEcran.m10 * p.x + versLEcran.m11 * p.y + versLEcran.m12 * p.z + versLEcran.m13) / w, Profondeur(p));
        }
        // Ce qu'un pixel couvre de km là où est ce point ; 0 derrière la caméra.
        public float KmParPixel(Vector3 p) { if (!perspective) return parKm; float loin = Profondeur(p); return loin <= pres ? 0f : loin * parKm; }
    }

    // Les petites formes posées sur la carte, faites par le code : le disque d'une ville sur la carte de la population, et la marque d'un lieu d'où l'on part. Un seul maillage par
    // forme, à facettes, en km de la carte, son centre au pied ; son bord sombre le détache du terrain et descend sous lui pour cacher la pente.
    // La couleur est par sommet, donnée telle quelle ; une couleur absente dit une part teintée, dont les sommets, d'alpha 1, prennent la teinte du matériau. Du décor : aucune
    // forme ne dit un nombre du monde, et la même demandée deux fois est la même.
    public static class FormesDeCarte {
        public const string SHADER = "Forge/FormeDeCarte";
        // L'épaisseur d'une forme, en km.
        public const float HAUTEUR_DU_SOCLE_KM = 0.3f;

        // Un matériau de figurine à cette teinte ; faute du shader des figurines, celui de base, d'une seule couleur.
        public static Material Matiere(Color teinte) {
            Shader shader = Resources.Load<Shader>(SHADER); teinte.a = 1f;
            return shader != null ? new Material(shader) { color = teinte } : new Material(MateriauDeBase.Prendre()) { color = teinte };
        }

        // Celui d'un ruban couché sur la terre (`RouteDeCarte`) : chacun de ses points suit le sol dessiné.
        public static Material Ruban(Color teinte) { Material m = Matiere(teinte); m.name = "Ruban"; m.SetFloat("_Couche", 1f); return m; }

        // L'échelle qui garde une figurine d'au moins `minPx` pixels de large à l'écran, là où elle est ; 1 quand elle
        // les fait déjà, ou derrière la caméra.
        public static float EchellePourLEcran(Camera camera, Vector3 monde, float rayonKm, float minPx) {
            if (camera == null || rayonKm <= 0f) return 1f;
            Transform c = camera.transform; float profondeur = Vector3.Dot(monde - c.position, c.forward);
            if (!camera.orthographic && profondeur <= camera.nearClipPlane) return 1f;
            float pixelsParKm = camera.pixelHeight / (camera.orthographic ? 2f * camera.orthographicSize : 2f * profondeur * Mathf.Tan(camera.fieldOfView * Mathf.Deg2Rad / 2f));
            return Mathf.Max(1f, minPx / (2f * rayonKm * pixelsParKm));
        }
        // Ce qu'un pixel de l'écran couvre de km là où est ce point ; 0 derrière la caméra.
        public static float KmParPixel(Camera camera, Vector3 monde) {
            if (camera == null) return 0f;
            Transform c = camera.transform; float profondeur = Vector3.Dot(monde - c.position, c.forward);
            if (!camera.orthographic && profondeur <= camera.nearClipPlane) return 0f;
            return (camera.orthographic ? 2f * camera.orthographicSize : 2f * profondeur * Mathf.Tan(camera.fieldOfView * Mathf.Deg2Rad / 2f)) / camera.pixelHeight;
        }

        // Un disque plat d'un km de rayon, son dessus de la couleur `dessus` et son bord de la couleur `bord` : la ville de la carte de la
        // population, que la vue met à l'échelle de ses habitants.
        public static Mesh Disque(Color dessus, Color bord) {
            var c = new Chantier(); c.Socle(1f, dessus, bord); return c.Finir("Disque d'une ville");
        }
        // Une flèche plate qui sort vers le nord-est, longue d'un km, d'encre sur un liseré de papier un peu plus grand : la marque d'un
        // lieu d'où partent plus de gens qu'il n'en arrive.
        public static Mesh Depart(Color encre, Color papier) {
            var c = new Chantier();
            c.Fleche(1.35f, 0.62f, 0f, papier); c.Fleche(1f, 0.42f, HAUTEUR_DU_SOCLE_KM, encre);
            return c.Finir("Marque des départs");
        }

        // Le chantier d'un maillage à facettes : chaque face a ses sommets et sa normale, tournée vers le dehors du solide.
        // Une couleur absente dit une part teintée : son sommet est blanc, d'alpha 1 ; toute autre couleur a l'alpha 0.
        private sealed class Chantier {
            private readonly List<Vector3> sommets = new List<Vector3>(), normales = new List<Vector3>();
            private readonly List<Color32> couleurs = new List<Color32>(); private readonly List<int> triangles = new List<int>();

            // Une face plane de trois sommets ou plus, donnés dans l'ordre de son tour ; `coeur` est un point du dedans du solide.
            private void Face(Color? couleur, Vector3 coeur, params Vector3[] tour) {
                Vector3 normale = Vector3.Cross(tour[1] - tour[0], tour[2] - tour[0]).normalized, centre = Vector3.zero; foreach (Vector3 p in tour) centre += p; centre /= tour.Length;
                // Le tour se lit dans le sens où sa normale sort du solide : Unity voit alors la face de dehors.
                if (Vector3.Dot(normale, centre - coeur) < 0f) { Array.Reverse(tour); normale = -normale; }
                int premier = sommets.Count; Color32 c = couleur.HasValue ? (Color32)couleur.Value : new Color32(255, 255, 255, 255); c.a = couleur.HasValue ? (byte)0 : (byte)255;
                foreach (Vector3 p in tour) { sommets.Add(p); normales.Add(normale); couleurs.Add(c); }
                for (int k = 1; k + 1 < tour.Length; k++) { triangles.Add(premier); triangles.Add(premier + k); triangles.Add(premier + k + 1); }
            }

            private static Vector3 Tourner(Vector3 p, float cap) { float a = cap * Mathf.Deg2Rad, c = Mathf.Cos(a), s = Mathf.Sin(a); return new Vector3(p.x * c + p.z * s, p.y, -p.x * s + p.z * c); }

            // Une boîte posée sur `base`, longue de `lx`, haute de `h`, profonde de `lz`, tournée de `cap` degrés autour de la verticale.
            public void Boite(Vector3 @base, float lx, float h, float lz, float cap, Color? couleur) {
                Vector3 P(float x, float y, float z) => @base + Tourner(new Vector3(x * lx / 2f, y * h, z * lz / 2f), cap);
                Vector3 coeur = @base + Vector3.up * (h / 2f);
                Face(couleur, coeur, P(-1, 1, -1), P(1, 1, -1), P(1, 1, 1), P(-1, 1, 1));
                Face(couleur, coeur, P(-1, 0, -1), P(1, 0, -1), P(1, 1, -1), P(-1, 1, -1)); Face(couleur, coeur, P(-1, 0, 1), P(1, 0, 1), P(1, 1, 1), P(-1, 1, 1));
                Face(couleur, coeur, P(-1, 0, -1), P(-1, 0, 1), P(-1, 1, 1), P(-1, 1, -1)); Face(couleur, coeur, P(1, 0, -1), P(1, 0, 1), P(1, 1, 1), P(1, 1, -1));
            }

            // Une flèche plate, centrée sur son pied, longue de `longue` km et large de `large` en sa pointe, tournée vers le nord-est :
            // sa hampe et sa pointe, deux dalles de `HAUTEUR_DU_SOCLE_KM` posées à la hauteur `y`.
            public void Fleche(float longue, float large, float y, Color couleur) {
                const float CAP = -45f; float h = HAUTEUR_DU_SOCLE_KM, hampe = large * 0.4f, depart = -longue / 2f, cou = longue * 0.1f, pointe = longue / 2f;
                Dalle(couleur, couleur, y, h, CAP, new Vector2(depart, -hampe / 2f), new Vector2(cou, -hampe / 2f), new Vector2(cou, hampe / 2f), new Vector2(depart, hampe / 2f));
                Dalle(couleur, couleur, y, h, CAP, new Vector2(cou, -large / 2f), new Vector2(pointe, 0f), new Vector2(cou, large / 2f));
            }
            // Une dalle convexe : son contour (x vers l'est, y vers le nord avant d'être tourné de `cap`), haute de `h`, posée à `y`, son
            // dessus d'une couleur et ses flancs d'une autre.
            public void Dalle(Color? dessus, Color flancs, float y, float h, float cap, params Vector2[] contour) {
                var haut = new Vector3[contour.Length]; var bas = new Vector3[contour.Length]; Vector3 coeur = Vector3.zero;
                for (int k = 0; k < contour.Length; k++) { haut[k] = Tourner(new Vector3(contour[k].x, y + h, contour[k].y), cap); bas[k] = haut[k] + Vector3.down * h; coeur += haut[k]; }
                coeur = coeur / contour.Length + Vector3.down * (h / 2f);
                Face(dessus, coeur, (Vector3[])haut.Clone());
                for (int k = 0; k < contour.Length; k++) { int s = (k + 1) % contour.Length; Face(flancs, coeur, haut[k], haut[s], bas[s], bas[k]); }
            }

            // Le socle : un disque bas à vingt pans, son dessus d'une couleur et son bord d'une autre.
            public void Socle(float rayon, Color? dessus, Color bord) {
                const int PANS = 20; var tour = new Vector3[PANS]; Vector3 coeur = Vector3.up * (HAUTEUR_DU_SOCLE_KM / 2f);
                for (int k = 0; k < PANS; k++) { float a = 2f * Mathf.PI * k / PANS; tour[k] = new Vector3(rayon * Mathf.Cos(a), HAUTEUR_DU_SOCLE_KM, rayon * Mathf.Sin(a)); }
                Face(dessus, coeur, (Vector3[])tour.Clone());
                // Le bord descend sous le pied du socle : sur une pente, il ne laisse pas de jour.
                for (int k = 0; k < PANS; k++) { Vector3 p = tour[k], q = tour[(k + 1) % PANS], bas = Vector3.down * (HAUTEUR_DU_SOCLE_KM + rayon * 0.35f); Face(bord, coeur, p, q, q + bas, p + bas); }
            }

            public Mesh Finir(string nom) {
                var maillage = new Mesh { name = nom };
                maillage.SetVertices(sommets); maillage.SetNormals(normales); maillage.SetColors(couleurs); maillage.SetTriangles(triangles, 0); maillage.RecalculateBounds();
                return maillage;
            }
        }
    }
}
