using System.Collections.Generic;
using UnityEngine;

namespace Forge.Pont {
    // Les maillages des pièces d'un bourg (`PlanDeBourg`), taillés par le code : une maison, une église, une tour, un château. Chacun tient
    // dans un cube d'un km, posé sur le niveau 0 et enfoncé dessous pour cacher la pente ; l'instance lui donne ses dimensions. Chaque sommet
    // porte sa matière (`uv.x`), que le shader colore à la façon du pays, et s'il suit le sol sous lui plutôt que sous le milieu
    // de sa pièce (`uv.y`) : un mur descend la pente avec elle.
    internal static class FormesDeBourg {
        // Les matières, dans l'ordre où `BourgDeCarte.shader` les nomme.
        public const int MUR = 0, TOIT = 1, PIERRE = 2, BOIS = 3, ETOFFE = 4, OUVERTURE = 5, OR = 6, CHAUX = 7, ARDOISE = 8;
        private const float SOUS_TERRE = -0.45f;

        public static Mesh Tailler(PieceDeBourg sorte) {
            var t = new Tailleur();
            switch (sorte) {
                case PieceDeBourg.Maison: Maison(t); break;
                case PieceDeBourg.Terrasse: Terrasse(t); break;
                case PieceDeBourg.Eglise: Eglise(t); break;
                case PieceDeBourg.Coupole: Coupole(t); break;
                case PieceDeBourg.Mosquee: Mosquee(t); break;
                case PieceDeBourg.Tour: t.Cylindre(8, 0, 0, 0.5f, SOUS_TERRE, 1.05f, PIERRE); t.Cone(8, 0, 0, 0.64f, 1.0f, 1.85f, ARDOISE); break;
                case PieceDeBourg.TourPlate: TourPlate(t, 0, 0, 0.5f, 1.2f); break;
                case PieceDeBourg.Mur: Mur(t); break;
                case PieceDeBourg.Porte: foreach (float x in new[] { -0.23f, 0.23f }) { t.Cylindre(8, x, 0, 0.14f, SOUS_TERRE, 0.62f, PIERRE); t.Cone(8, x, 0, 0.18f, 0.6f, 0.92f, ARDOISE); } t.Boite(-0.12f, 0.12f, SOUS_TERRE, 0.5f, -0.1f, 0.1f, PIERRE); t.Boite(-0.07f, 0.07f, SOUS_TERRE, 0.3f, -0.115f, 0.115f, OUVERTURE); break;
                case PieceDeBourg.Chateau: Chateau(t, false); break;
                case PieceDeBourg.Casbah: Chateau(t, true); break;
                case PieceDeBourg.Tente: t.Cylindre(8, 0, 0, 0.5f, SOUS_TERRE, 0.28f, ETOFFE); t.Cone(8, 0, 0, 0.56f, 0.26f, 0.95f, ETOFFE); t.Boite(-0.02f, 0.02f, 0.9f, 1.15f, -0.02f, 0.02f, BOIS); break;
                case PieceDeBourg.Engin: Engin(t); break;
                case PieceDeBourg.Grue: Grue(t); break;
            }
            return t.Rendre(sorte.ToString());
        }

        private static void Maison(Tailleur t) {
            t.Boite(-0.5f, 0.5f, SOUS_TERRE, 0.36f, -0.5f, 0.5f, MUR); t.Pans(-0.5f, 0.5f, 0.36f, 0.82f, -0.5f, 0.5f, 0.07f, TOIT, MUR);
            t.Boite(0.22f, 0.34f, 0.5f, 0.92f, 0.08f, 0.26f, PIERRE); t.Boite(-0.09f, 0.09f, 0f, 0.24f, -0.515f, 0.515f, OUVERTURE);
        }
        private static void Terrasse(Tailleur t) {
            t.Boite(-0.5f, 0.5f, SOUS_TERRE, 0.52f, -0.5f, 0.5f, MUR); t.Boite(-0.44f, 0.44f, 0.4f, 0.46f, -0.44f, 0.44f, TOIT);
            // Le parapet : le toit plat se lit en creux entre ses quatre bords.
            t.Creuser(-0.5f, 0.5f, 0.52f, 0.44f, -0.5f, 0.5f, 0.09f, MUR, TOIT); t.Boite(0.08f, 0.42f, 0.44f, 0.78f, -0.4f, 0.06f, MUR); t.Boite(-0.08f, 0.08f, 0f, 0.26f, -0.515f, 0.515f, OUVERTURE);
        }
        private static void Eglise(Tailleur t) {
            t.Boite(-0.28f, 0.42f, SOUS_TERRE, 0.27f, -0.13f, 0.13f, PIERRE); t.Pans(-0.28f, 0.42f, 0.27f, 0.46f, -0.13f, 0.13f, 0.02f, TOIT, PIERRE);
            t.Boite(0.10f, 0.28f, SOUS_TERRE, 0.25f, -0.26f, 0.26f, PIERRE); t.Tourner(90f, new Vector3(0.19f, 0, 0)); t.Pans(-0.26f, 0.26f, 0.25f, 0.42f, -0.09f, 0.09f, 0.02f, TOIT, PIERRE); t.Redresser();
            t.Cylindre(8, 0.42f, 0, 0.13f, SOUS_TERRE, 0.22f, PIERRE); t.Cone(8, 0.42f, 0, 0.15f, 0.22f, 0.36f, TOIT);
            t.Boite(-0.5f, -0.26f, SOUS_TERRE, 0.60f, -0.12f, 0.12f, PIERRE); t.Pyramide(-0.52f, -0.24f, 0.60f, 1.08f, -0.14f, 0.14f, ARDOISE); t.Boite(-0.42f, -0.34f, 0.42f, 0.54f, -0.125f, 0.125f, OUVERTURE); t.Boite(-0.39f, -0.37f, 1.05f, 1.16f, -0.01f, 0.01f, OR);
        }
        private static void Coupole(Tailleur t) {
            t.Boite(-0.28f, 0.28f, SOUS_TERRE, 0.36f, -0.24f, 0.24f, CHAUX); t.Pyramide(-0.30f, 0.30f, 0.36f, 0.46f, -0.26f, 0.26f, TOIT); t.Cylindre(8, 0.28f, 0, 0.12f, SOUS_TERRE, 0.26f, CHAUX); t.Cone(8, 0.28f, 0, 0.14f, 0.26f, 0.36f, TOIT);
            t.Cylindre(10, 0, 0, 0.11f, 0.4f, 0.62f, CHAUX); t.Bulbe(10, 0, 0, 0.15f, 0.60f, 0.92f, OR); foreach (float x in new[] { -0.19f, 0.19f }) foreach (float z in new[] { -0.15f, 0.15f }) { t.Cylindre(8, x, z, 0.05f, 0.36f, 0.52f, CHAUX); t.Bulbe(8, x, z, 0.075f, 0.51f, 0.68f, ARDOISE); }
        }
        private static void Mosquee(Tailleur t) {
            t.Boite(-0.36f, 0.36f, SOUS_TERRE, 0.28f, -0.3f, 0.3f, CHAUX); t.Creuser(-0.36f, 0.36f, 0.28f, 0.25f, -0.3f, 0.3f, 0.03f, CHAUX, TOIT); t.Cylindre(10, 0.06f, 0, 0.19f, 0.24f, 0.34f, CHAUX); t.Bulbe(10, 0.06f, 0, 0.19f, 0.34f, 0.60f, CHAUX, false);
            t.Boite(-0.46f, -0.32f, SOUS_TERRE, 0.74f, -0.40f, -0.26f, PIERRE); t.Boite(-0.48f, -0.30f, 0.74f, 0.78f, -0.42f, -0.24f, PIERRE); t.Boite(-0.43f, -0.35f, 0.78f, 0.92f, -0.37f, -0.29f, CHAUX); t.Bulbe(8, -0.39f, -0.33f, 0.05f, 0.92f, 1.04f, OR, false); t.Boite(-0.06f, 0.06f, 0, 0.2f, -0.31f, -0.29f, OUVERTURE);
        }
        private static void TourPlate(Tailleur t, float x, float z, float r, float haut) {
            t.Cylindre(8, x, z, r, SOUS_TERRE, haut * 0.86f, PIERRE); t.Cylindre(8, x, z, r * 1.14f, haut * 0.84f, haut, PIERRE); t.Cylindre(8, x, z, r * 0.84f, haut * 0.9f, haut * 1.005f, OUVERTURE);
        }
        private static void Mur(Tailleur t) {
            // En morceaux : chacun suit le sol sous lui.
            const int MORCEAUX = 4; t.Drape = 1f;
            for (int k = 0; k < MORCEAUX; k++) { float a = -0.5f + k / (float)MORCEAUX, b = a + 1f / MORCEAUX; t.Boite(a, b, SOUS_TERRE, 0.62f, -0.5f, 0.5f, PIERRE); t.Boite(a + 0.03f, b - 0.12f, 0.6f, 0.78f, -0.5f, -0.1f, PIERRE); }
            t.Drape = 0f;
        }
        private static void Chateau(Tailleur t, bool plat) {
            const float C = 0.36f, R = 0.125f;
            foreach (float x in new[] { -C, C }) foreach (float z in new[] { -C, C }) { if (plat) TourPlate(t, x, z, R, 0.56f); else { t.Cylindre(8, x, z, R, SOUS_TERRE, 0.52f, PIERRE); t.Cone(8, x, z, R * 1.28f, 0.50f, 0.80f, ARDOISE); } }
            foreach (int cote in new[] { -1, 1 }) { t.Boite(-C, C, SOUS_TERRE, 0.32f, cote * C - 0.045f, cote * C + 0.045f, PIERRE); t.Boite(cote * C - 0.045f, cote * C + 0.045f, SOUS_TERRE, 0.32f, -C, C, PIERRE); }
            // Le donjon, le logis contre le mur du fond, et la porte.
            if (plat) { t.Boite(-0.17f, 0.13f, SOUS_TERRE, 0.72f, -0.13f, 0.17f, PIERRE); t.Creuser(-0.17f, 0.13f, 0.78f, 0.70f, -0.13f, 0.17f, 0.03f, PIERRE, OUVERTURE); }
            else { t.Boite(-0.17f, 0.13f, SOUS_TERRE, 0.80f, -0.13f, 0.17f, PIERRE); t.Pyramide(-0.20f, 0.16f, 0.80f, 1.14f, -0.16f, 0.20f, ARDOISE); }
            t.Boite(0.14f, 0.30f, SOUS_TERRE, 0.30f, -0.22f, 0.24f, PIERRE); t.Tourner(90f, new Vector3(0.22f, 0, 0.01f)); t.Pans(-0.23f, 0.23f, 0.30f, 0.44f, -0.08f, 0.08f, 0.01f, TOIT, PIERRE); t.Redresser();
            t.Boite(-0.10f, 0.10f, SOUS_TERRE, 0.44f, -C - 0.09f, -C + 0.07f, PIERRE); t.Boite(-0.045f, 0.045f, SOUS_TERRE, 0.22f, -C - 0.10f, -C, OUVERTURE);
            t.Boite(-0.025f, -0.015f, plat ? 0.7f : 1.1f, plat ? 1.06f : 1.36f, 0.015f, 0.025f, BOIS); t.Boite(-0.015f, 0.13f, plat ? 0.94f : 1.25f, plat ? 1.05f : 1.35f, 0.017f, 0.023f, ETOFFE);
        }
        private static void Engin(Tailleur t) {
            // Un trébuchet : deux chevalets, et sa longue verge levée.
            foreach (float z in new[] { -0.16f, 0.16f }) { t.Boite(-0.34f, 0.34f, SOUS_TERRE, 0.08f, z - 0.035f, z + 0.035f, BOIS); foreach (int cote in new[] { -1, 1 }) { t.Pencher(cote * 28f, new Vector3(0, 0.55f, z)); t.Boite(-0.03f, 0.03f, -0.56f, 0.04f, -0.03f, 0.03f, BOIS); t.Redresser(); } }
            t.Pencher(38f, new Vector3(0, 0.55f, 0)); t.Boite(-0.03f, 0.03f, -0.28f, 0.78f, -0.03f, 0.03f, BOIS); t.Boite(-0.12f, 0.12f, -0.42f, -0.18f, -0.1f, 0.1f, OUVERTURE); t.Redresser();
        }
        private static void Grue(Tailleur t) {
            // Une tour qui monte, son échafaudage, et la grue de bois au-dessus.
            t.Boite(-0.2f, 0.2f, SOUS_TERRE, 0.34f, -0.2f, 0.2f, PIERRE); t.Boite(-0.2f, 0.02f, 0.34f, 0.48f, -0.2f, 0.2f, PIERRE); t.Boite(-0.13f, 0.13f, 0.3f, 0.36f, -0.13f, 0.13f, OUVERTURE);
            foreach (float x in new[] { -0.27f, 0.27f }) foreach (float z in new[] { -0.27f, 0.27f }) t.Boite(x - 0.015f, x + 0.015f, SOUS_TERRE, 0.62f, z - 0.015f, z + 0.015f, BOIS);
            foreach (float y in new[] { 0.22f, 0.46f }) foreach (int cote in new[] { -1, 1 }) { t.Boite(-0.29f, 0.29f, y, y + 0.02f, cote * 0.27f - 0.05f, cote * 0.27f + 0.05f, BOIS); t.Boite(cote * 0.27f - 0.05f, cote * 0.27f + 0.05f, y, y + 0.02f, -0.29f, 0.29f, BOIS); }
            t.Boite(0.40f, 0.44f, SOUS_TERRE, 0.80f, -0.02f, 0.02f, BOIS); t.Pencher(58f, new Vector3(0.42f, 0.8f, 0)); t.Boite(-0.018f, 0.018f, -0.22f, 0.5f, -0.018f, 0.018f, BOIS); t.Redresser(); t.Boite(0.44f, 0.62f, SOUS_TERRE, 0.08f, -0.26f, -0.1f, PIERRE);
        }

        // Assemble des faces à plat ; un tour ou une inclinaison vaut pour tout ce qui suit, jusqu'à `Redresser`.
        private sealed class Tailleur {
            private readonly List<Vector3> sommets = new List<Vector3>(), normales = new List<Vector3>(); private readonly List<Vector2> matieres = new List<Vector2>(); private readonly List<int> triangles = new List<int>(); private Matrix4x4 pose = Matrix4x4.identity;
            public float Drape;
            public void Tourner(float degres, Vector3 autour) => pose = Matrix4x4.TRS(autour, Quaternion.Euler(0, degres, 0), Vector3.one);
            public void Pencher(float degres, Vector3 autour) => pose = Matrix4x4.TRS(autour, Quaternion.Euler(0, 0, degres), Vector3.one);
            public void Redresser() => pose = Matrix4x4.identity;
            // Un quatre-côtés, ou un triangle si `d` répète `a`, dans le sens des aiguilles d'une montre vu de dehors.
            private void Face(Vector3 a, Vector3 b, Vector3 c, Vector3 d, int matiere) {
                a = pose.MultiplyPoint3x4(a); b = pose.MultiplyPoint3x4(b); c = pose.MultiplyPoint3x4(c); d = pose.MultiplyPoint3x4(d); bool trois = d == a; Vector3 n = Vector3.Cross(b - a, c - a).normalized; int debut = sommets.Count;
                foreach (Vector3 s in trois ? new[] { a, b, c } : new[] { a, b, c, d }) { sommets.Add(s); normales.Add(n); matieres.Add(new Vector2(matiere, Drape)); }
                triangles.Add(debut); triangles.Add(debut + 1); triangles.Add(debut + 2); if (trois) return; triangles.Add(debut); triangles.Add(debut + 2); triangles.Add(debut + 3);
            }
            private void Pointe(Vector3 a, Vector3 b, Vector3 c, int matiere) => Face(a, b, c, a, matiere);
            public void Boite(float x0, float x1, float y0, float y1, float z0, float z1, int m) {
                Face(new Vector3(x0, y1, z0), new Vector3(x0, y1, z1), new Vector3(x1, y1, z1), new Vector3(x1, y1, z0), m); Face(new Vector3(x0, y0, z0), new Vector3(x0, y1, z0), new Vector3(x1, y1, z0), new Vector3(x1, y0, z0), m);
                Face(new Vector3(x1, y0, z1), new Vector3(x1, y1, z1), new Vector3(x0, y1, z1), new Vector3(x0, y0, z1), m); Face(new Vector3(x0, y0, z1), new Vector3(x0, y1, z1), new Vector3(x0, y1, z0), new Vector3(x0, y0, z0), m); Face(new Vector3(x1, y0, z0), new Vector3(x1, y1, z0), new Vector3(x1, y1, z1), new Vector3(x1, y0, z1), m);
            }
            // Un toit à deux pans, son faîte le long de x, qui déborde de ses murs ; ses pignons sont des murs.
            public void Pans(float x0, float x1, float y0, float y1, float z0, float z1, float debord, int toit, int pignon) {
                float zm = (z0 + z1) / 2, baisse = debord * (y1 - y0) / (zm - z0), xa = x0 - debord, xb = x1 + debord, za = z0 - debord, zb = z1 + debord, y = y0 - baisse;
                Face(new Vector3(xa, y, za), new Vector3(xa, y1, zm), new Vector3(xb, y1, zm), new Vector3(xb, y, za), toit); Face(new Vector3(xb, y, zb), new Vector3(xb, y1, zm), new Vector3(xa, y1, zm), new Vector3(xa, y, zb), toit);
                Pointe(new Vector3(x0, y0, z1), new Vector3(x0, y1, zm), new Vector3(x0, y0, z0), pignon); Pointe(new Vector3(x1, y0, z0), new Vector3(x1, y1, zm), new Vector3(x1, y0, z1), pignon);
            }
            public void Pyramide(float x0, float x1, float y0, float y1, float z0, float z1, int m) {
                var pointe = new Vector3((x0 + x1) / 2, y1, (z0 + z1) / 2); Vector3 so = new Vector3(x0, y0, z0), se = new Vector3(x1, y0, z0), ne = new Vector3(x1, y0, z1), no = new Vector3(x0, y0, z1);
                Pointe(so, pointe, se, m); Pointe(se, pointe, ne, m); Pointe(ne, pointe, no, m); Pointe(no, pointe, so, m);
            }
            // Le dessus d'une boîte, creusé : un bord large de `bord`, et un fond plus bas.
            public void Creuser(float x0, float x1, float haut, float fond, float z0, float z1, float bord, int m, int dedans) {
                Boite(x0, x1, fond, haut + 0.03f, z0, z0 + bord, m); Boite(x0, x1, fond, haut + 0.03f, z1 - bord, z1, m); Boite(x0, x0 + bord, fond, haut + 0.03f, z0, z1, m); Boite(x1 - bord, x1, fond, haut + 0.03f, z0, z1, m);
                Face(new Vector3(x0, haut + 0.005f, z0), new Vector3(x0, haut + 0.005f, z1), new Vector3(x1, haut + 0.005f, z1), new Vector3(x1, haut + 0.005f, z0), dedans);
            }
            private static Vector3 Tour(int k, int n, float x, float z, float r, float y) { float a = 2f * Mathf.PI * k / n; return new Vector3(x + r * Mathf.Cos(a), y, z + r * Mathf.Sin(a)); }
            public void Cylindre(int n, float x, float z, float r, float y0, float y1, int m) {
                var centre = new Vector3(x, y1, z);
                for (int k = 0; k < n; k++) { Face(Tour(k, n, x, z, r, y0), Tour(k, n, x, z, r, y1), Tour(k + 1, n, x, z, r, y1), Tour(k + 1, n, x, z, r, y0), m); Pointe(centre, Tour(k + 1, n, x, z, r, y1), Tour(k, n, x, z, r, y1), m); }
            }
            public void Cone(int n, float x, float z, float r, float y0, float y1, int m) { var pointe = new Vector3(x, y1, z); for (int k = 0; k < n; k++) Pointe(Tour(k, n, x, z, r, y0), pointe, Tour(k + 1, n, x, z, r, y0), m); }
            // Une coupole, ou un bulbe : renflé, puis en pointe.
            public void Bulbe(int n, float x, float z, float r, float y0, float y1, int m, bool pointu = true) {
                float[] rayons = pointu ? new[] { 0.72f, 1.0f, 0.92f, 0.55f, 0.16f, 0f } : new[] { 1f, 0.95f, 0.8f, 0.58f, 0.3f, 0f }, hauts = pointu ? new[] { 0f, 0.2f, 0.4f, 0.62f, 0.82f, 1f } : new[] { 0f, 0.32f, 0.6f, 0.81f, 0.95f, 1f };
                for (int e = 0; e + 1 < rayons.Length; e++) for (int k = 0; k < n; k++) {
                    float ya = Mathf.Lerp(y0, y1, hauts[e]), yb = Mathf.Lerp(y0, y1, hauts[e + 1]); Vector3 a = Tour(k, n, x, z, r * rayons[e], ya), b = Tour(k, n, x, z, r * rayons[e + 1], yb), c = Tour(k + 1, n, x, z, r * rayons[e + 1], yb), d = Tour(k + 1, n, x, z, r * rayons[e], ya);
                    if (rayons[e + 1] > 0f) Face(a, b, c, d, m); else Pointe(a, b, d, m);
                }
            }
            public Mesh Rendre(string nom) {
                var maillage = new Mesh { name = nom }; maillage.SetVertices(sommets); maillage.SetNormals(normales); maillage.SetUVs(0, matieres); maillage.SetTriangles(triangles, 0); maillage.UploadMeshData(true); return maillage;
            }
        }
    }
}
