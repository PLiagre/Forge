using System;
using System.Collections.Generic;
using UnityEngine;

namespace Forge.Pont {
    // Les figurines posées sur la carte, faites par le code : un bourg (sa silhouette en relief, d'autant plus haute
    // qu'il est grand) et une armée (une bannière, puis un carré de piquiers en marche ou des tentes au siège). Chacune tient sur un socle, comme un pion : son dessus se lit de loin comme un disque de couleur, son
    // bord sombre la détache du terrain et descend sous son pied pour cacher la pente. Un seul maillage par figurine,
    // à facettes, en km de la carte, son centre au pied du socle.
    // La couleur est par sommet : celle de la pierre, du bois ou du métal, donnée telle quelle ; une couleur absente
    // dit une part teintée, dont les sommets, d'alpha 1, prennent la teinte du matériau — celle du maître d'un lieu
    // sur le dessus de son socle, celle du pays d'une armée sur son socle et son étoffe. Du décor : aucune forme ne
    // dit un nombre du monde, et la même figurine demandée deux fois est la même.
    public static class FormesDeCarte {
        public const string SHADER = "Forge/FormeDeCarte";
        // La plus grande taille d'un bourg ; le rayon du socle de chaque taille, et de celui d'une armée, en km.
        public const int TAILLE_MAX = 3; public const float RAYON_DE_L_ARMEE_KM = 5.5f, HAUTEUR_DU_SOCLE_KM = 0.3f, HAUTEUR_DE_LA_SILHOUETTE_KM = 1.3f;
        private static readonly float[] RAYONS = { 3.2f, 5f, 7f, 9f };
        public static float RayonDuBourg(int taille) => RAYONS[Mathf.Clamp(taille, 0, TAILLE_MAX)];

        // Un matériau de figurine à cette teinte ; faute du shader des figurines, celui de base, d'une seule couleur.
        public static Material Matiere(Color teinte) {
            Shader shader = Resources.Load<Shader>(SHADER); teinte.a = 1f;
            return shader != null ? new Material(shader) { color = teinte } : new Material(MateriauDeBase.Prendre()) { color = teinte };
        }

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

        // Un bourg de la taille donnée, de 0 (un hameau) à `TAILLE_MAX` (une cité) : sa silhouette couchée sur son socle, le nord en
        // haut, comme le signe d'une ville sur une carte ancienne, car la carte se regarde d'en haut et de loin. Une maison, une
        // église et sa flèche, une porte entre deux tours, un château à trois tours. Les flancs de la silhouette sont de `pierre`, le
        // bord de son socle de la couleur `bord` ; la silhouette et le dessus du socle sont de la couleur donnée, ou teintés quand
        // elle est absente.
        public static Mesh Bourg(int taille, Color pierre, Color bord, Color? toits, Color? dessus) {
            taille = Mathf.Clamp(taille, 0, TAILLE_MAX); var c = new Chantier(); float rayon = RAYONS[taille]; c.Socle(rayon, dessus, bord);
            // Une pièce de la silhouette : un pan droit de l'ouest à l'est et du sud au nord, ou un toit pointu sur sa base ; en rayons du socle.
            void Pan(float ouest, float est, float sud, float nord) => c.Dalle(toits, pierre, HAUTEUR_DU_SOCLE_KM, HAUTEUR_DE_LA_SILHOUETTE_KM, 0f, new Vector2(ouest, sud) * rayon, new Vector2(est, sud) * rayon, new Vector2(est, nord) * rayon, new Vector2(ouest, nord) * rayon);
            void Toit(float ouest, float est, float bas, float pointe) => c.Dalle(toits, pierre, HAUTEUR_DU_SOCLE_KM, HAUTEUR_DE_LA_SILHOUETTE_KM, 0f, new Vector2(ouest, bas) * rayon, new Vector2(est, bas) * rayon, new Vector2((ouest + est) / 2f, pointe) * rayon);
            if (taille == 0) { Pan(-.4f, .4f, -.48f, 0f); Toit(-.56f, .56f, 0f, .54f); }
            else if (taille == 1) {
                Pan(-.52f, -.16f, -.48f, .18f); Toit(-.6f, -.08f, .18f, .74f); Pan(-.16f, .6f, -.48f, -.1f);
                c.Dalle(toits, pierre, HAUTEUR_DU_SOCLE_KM, HAUTEUR_DE_LA_SILHOUETTE_KM, 0f, new Vector2(-.16f, -.1f) * rayon, new Vector2(.7f, -.1f) * rayon, new Vector2(.5f, .18f) * rayon, new Vector2(-.16f, .18f) * rayon);
            } else if (taille == 2) {
                foreach (int cote in new[] { -1, 1 }) {
                    void Aile(float dedans, float dehors, float sud, float nord) => Pan(cote < 0 ? -dehors : dedans, cote < 0 ? -dedans : dehors, sud, nord);
                    Aile(.32f, .72f, -.48f, .3f); Aile(.32f, .45f, .3f, .48f); Aile(.59f, .72f, .3f, .48f); Aile(.14f, .32f, -.48f, -.08f);
                }
                Pan(-.32f, .32f, -.08f, .12f);
            } else {
                Pan(-.2f, .2f, -.48f, .3f); Toit(-.29f, .29f, .3f, .84f);
                foreach (int cote in new[] { -1, 1 }) { float o = cote < 0 ? -.76f : .44f, m = cote < 0 ? -.44f : .2f; Pan(o, o + .32f, -.48f, .02f); Toit(o - .07f, o + .39f, .02f, .46f); Pan(m, m + .24f, -.48f, -.14f); }
            }
            return c.Finir("Bourg de taille " + taille);
        }

        // Une armée, sur un socle au dessus teinté : sa bannière à l'étoffe teintée, qui la domine, et un carré de piquiers
        // quand elle marche, ou trois tentes quand elle assiège. Sans socle, elle se tient sur le sol même (`SocleDArmee` le donne à part).
        public static Mesh SocleDArmee(Color bord) { var c = new Chantier(); c.Socle(RAYON_DE_L_ARMEE_KM, null, bord); return c.Finir("Socle d'une armée"); }
        // Le haut de sa bannière, au milieu de l'étoffe, et ce que sa troupe couvre de chaque côté d'elle, en km à sa taille.
        public static readonly Vector3 TETE_DE_LA_BANNIERE = new Vector3(0f, 7.5f, 2.2f); public const float DEMI_TROUPE_KM = 2.6f;
        public static Mesh Armee(bool auSiege, Color bord, Color acier, Color toile, bool socle = true) {
            var c = new Chantier(); if (socle) c.Socle(RAYON_DE_L_ARMEE_KM, null, bord);
            // La hampe, au nord du socle, et l'étoffe qui flotte vers l'est, face au sud d'où la caméra regarde.
            var pied = new Vector3(-2.2f, HAUTEUR_DU_SOCLE_KM, 2.2f);
            c.Boite(pied, 0.3f, 7.2f, 0.3f, 0f, bord); c.Boite(pied + new Vector3(2.25f, 4.4f, 0f), 4.2f, 2.6f, 0.16f, 0f, null);
            if (auSiege) {
                foreach (var (x, z, cote) in new[] { (1f, -0.4f, 3f), (-1.9f, -1.6f, 2.4f), (2.2f, -2.4f, 2.1f) }) {
                    c.Pyramide(new Vector3(x, HAUTEUR_DU_SOCLE_KM, z), cote, cote * 0.8f, 30f * x, 6, toile);
                    c.Boite(new Vector3(x, HAUTEUR_DU_SOCLE_KM + cote * 0.8f, z), 0.14f, 0.6f, 0.14f, 0f, bord);
                }
            } else {
                // Trois rangs de quatre piquiers, la pique sur l'épaule droite.
                for (int rang = 0; rang < 3; rang++)
                    for (int file = 0; file < 4; file++) {
                        var homme = new Vector3(-1.65f + file * 1.1f, HAUTEUR_DU_SOCLE_KM, 0.6f - rang * 1.1f);
                        c.Boite(homme, 0.7f, 1.5f, 0.55f, 0f, acier); c.Boite(homme + new Vector3(0f, 1.5f, 0f), 0.45f, 0.45f, 0.45f, 0f, toile);
                        c.Boite(homme + new Vector3(0.42f, 0.25f, 0f), 0.1f, 3.6f, 0.1f, 0f, bord);
                    }
            }
            return c.Finir((auSiege ? "Armée au siège" : "Armée en marche") + (socle ? "" : ", sans socle"));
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

            // Une pyramide à `pans` côtés posée sur `base` : une flèche, un toit de tour, une tente.
            public void Pyramide(Vector3 @base, float cote, float h, float cap, int pans, Color? couleur) {
                Vector3 sommet = @base + Vector3.up * h, coeur = @base + Vector3.up * (h / 4f); float rayon = cote / (2f * Mathf.Cos(Mathf.PI / pans));
                for (int k = 0; k < pans; k++) {
                    float a = 2f * Mathf.PI * (k + 0.5f) / pans, b = 2f * Mathf.PI * (k + 1.5f) / pans;
                    Face(couleur, coeur, @base + Tourner(new Vector3(rayon * Mathf.Cos(a), 0f, rayon * Mathf.Sin(a)), cap), @base + Tourner(new Vector3(rayon * Mathf.Cos(b), 0f, rayon * Mathf.Sin(b)), cap), sommet);
                }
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
