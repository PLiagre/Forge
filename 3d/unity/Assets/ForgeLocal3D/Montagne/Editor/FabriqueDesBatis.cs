using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using UnityEditor;
using UnityEngine;
using Random = Unity.Mathematics.Random;
using Rang = Forge.Pont.BatisDeCarte.Rang;

namespace Forge.Montagne
{
    // Fabrique les bâtiments de la carte. Les maisons, les églises, les tours et les châteaux du pays de Chambéry se composent comme ceux de la
    // ville, de son kit et de ses teintes, puis se fondent au plus léger de ses niveaux de détail ; ceux du Midi en prennent les murs sous
    // des toits bas et des enduits d'ocre, ceux du Nord les planches ; les pays aux toits plats, les coupoles, les moulins et les camps se
    // taillent ici, dans les mêmes matières. De chaque maison, une seconde forme, bien plus simple et de la même couleur, sert de loin.
    //   Unity -batchmode -quit -projectPath 3d/unity -executeMethod Forge.Montagne.FabriqueDesBatis.Tout
    // À relancer quand le kit ou ses teintes changent.
    public static class FabriqueDesBatis
    {
        const string FICHIER = "Assets/ForgeLocal3D/Pont/Resources/Forge/batis-de-carte.bytes", DECOR = "Assets/ForgeLocal3D/Pont/Resources/Forge/DecorDeCarte.asset";
        const int TEMPERE = PlanDeBourg.TEMPERE, MIDI = PlanDeBourg.MIDI, NORD = PlanDeBourg.NORD, ARIDE = PlanDeBourg.ARIDE, PARTOUT = BatisDeCarte.PARTOUT;
        const int LEGER = 2;            // le niveau de détail du kit que la carte reprend
        const float TOIT_DU_MIDI = 0.52f; // la hauteur d'un toit du Midi, en parts de celle d'un toit de Savoie

        [MenuItem("Forge/Carte/Refaire les bâtis")]
        public static void Tout()
        {
            var fiche = AssetDatabase.LoadAssetAtPath<KitDeMontagne>(FabriqueDeMontagne.KIT) ?? throw new FileNotFoundException("kit de Chambéry");
            using var kit = new KitCharge(fiche); var a = new Atelier(kit); a.Maisons(); a.Ouvrages(); a.Ailleurs();
            File.WriteAllBytes(FICHIER, BatisDeCarte.Ecrire(a.batis)); AssetDatabase.ImportAsset(FICHIER);
            var decor = AssetDatabase.LoadAssetAtPath<DecorDeCarte>(DECOR) ?? throw new FileNotFoundException("décor de la carte : jouer d'abord FabriqueDuDecor"); var m = kit.Matieres;
            decor.bati = m.couleur; decor.couchesDuBati = m.couches.Select(c => new Vector4(1 / c.metres, Gain(c), c.neige, c.brouiller)).ToArray(); EditorUtility.SetDirty(decor); AssetDatabase.SaveAssets();
            Debug.Log("BÂTIS DE LA CARTE : " + a.batis.Count + " modèles, " + new FileInfo(FICHIER).Length / 1024 + " ko\n" + string.Join("\n", a.batis.Select(b => b.modele.Nom + " : " + b.indices[0].Length / 3 + " puis " + b.indices[1].Length / 3 + " triangles, " + b.modele.Largeur.ToString("0.0") + " × " + b.modele.Profondeur.ToString("0.0") + " × " + b.modele.Hauteur.ToString("0.0") + " m")));
        }
        static float Gain(MatieresDeMontagne.Couche c) => c.neutre ? 1 / Mathf.Max(0.02f, c.moyenne.linear.grayscale) : 2;

        // Une matière posée sur une face taillée ici : son rang, et sa teinte.
        readonly struct Etoffe { public readonly int couche; public readonly Color32 teinte; public readonly byte variation; public Etoffe(int couche, Color32 teinte, byte variation = 128) { this.couche = couche; this.teinte = teinte; this.variation = variation; } }

        // Un bâtiment qui se monte : ses sommets, dans le repère d'un modèle de carte. Les faces taillées ici suivent la pose courante.
        sealed class Corps
        {
            public readonly List<Vector3> places = new List<Vector3>(), normales = new List<Vector3>(); public readonly List<Color32> teintes = new List<Color32>(), etats = new List<Color32>(); public readonly List<Vector2> uvs = new List<Vector2>(); public readonly List<float> axes = new List<float>(); public readonly List<int> triangles = new List<int>();
            public Matrix4x4 pose = Matrix4x4.identity; public float axe; public byte souple;

            // Ajoute un bâtiment fondu par `Assemblage`, posé là ; `tordre` déplace chacun de ses sommets avant.
            public void Ajouter(Mesh fondu, Matrix4x4 ou, Func<Vector3, Vector3, (Vector3, Vector3)> tordre = null)
            {
                using (var lecture = Mesh.AcquireReadOnlyMeshData(fondu))
                {
                    var sommets = lecture[0].GetVertexData<SommetDuBati>(); var indices = lecture[0].GetIndexData<uint>(); int debut = places.Count;
                    foreach (var s in sommets)
                    {
                        var n = new Vector3((sbyte)(s.normale & 255), (sbyte)(s.normale >> 8 & 255), (sbyte)(s.normale >> 16 & 255)) / 127f; Vector3 p = s.position; if (tordre != null) (p, n) = tordre(p, n);
                        places.Add(ou.MultiplyPoint3x4(p)); normales.Add(ou.MultiplyVector(n).normalized); teintes.Add(s.teinte); uvs.Add(s.uv); etats.Add(new Color32(s.etat.r, s.etat.g, s.etat.b, 0)); axes.Add(0);
                    }
                    foreach (uint i in indices) triangles.Add(debut + (int)i);
                }
                UnityEngine.Object.DestroyImmediate(fondu);
            }

            public void Tourner(float degres, Vector3 autour) => pose = Matrix4x4.TRS(autour, Quaternion.Euler(0, degres, 0), Vector3.one);
            public void Pencher(float degres, Vector3 autour) => pose = Matrix4x4.TRS(autour, Quaternion.Euler(0, 0, degres), Vector3.one);
            public void Poser(Vector3 ou, Quaternion tour) => pose = Matrix4x4.TRS(ou, tour, Vector3.one);
            public void Redresser() => pose = Matrix4x4.identity;
            // Un quatre-côtés, ou un triangle si `d` répète `a`, dans le sens des aiguilles d'une montre vu de dehors. Sa matière s'y pose à plat.
            public void Face(Vector3 a, Vector3 b, Vector3 c, Vector3 d, Etoffe m, float jour = 1)
            {
                bool trois = d == a; Vector3 n = Vector3.Cross(b - a, c - a).normalized, u = Mathf.Abs(n.y) > 0.98f ? Vector3.right : Vector3.Cross(Vector3.up, n).normalized, v = Vector3.Cross(n, u); int debut = places.Count; var t = m.teinte; t.a = (byte)Mathf.RoundToInt(255 * jour);
                foreach (Vector3 s in trois ? new[] { a, b, c } : new[] { a, b, c, d }) { places.Add(pose.MultiplyPoint3x4(s)); normales.Add(pose.MultiplyVector(n).normalized); teintes.Add(t); uvs.Add(new Vector2(Vector3.Dot(s, u), Vector3.Dot(s, v))); etats.Add(new Color32((byte)m.couche, m.variation, 0, souple)); axes.Add(axe); }
                triangles.Add(debut); triangles.Add(debut + 1); triangles.Add(debut + 2); if (trois) return; triangles.Add(debut); triangles.Add(debut + 2); triangles.Add(debut + 3);
            }
            public void Pointe(Vector3 a, Vector3 b, Vector3 c, Etoffe m, float jour = 1) => Face(a, b, c, a, m, jour);
            public void Boite(float x0, float x1, float y0, float y1, float z0, float z1, Etoffe m, Etoffe? dessus = null)
            {
                Face(new Vector3(x0, y1, z0), new Vector3(x0, y1, z1), new Vector3(x1, y1, z1), new Vector3(x1, y1, z0), dessus ?? m); Face(new Vector3(x0, y0, z0), new Vector3(x0, y1, z0), new Vector3(x1, y1, z0), new Vector3(x1, y0, z0), m);
                Face(new Vector3(x1, y0, z1), new Vector3(x1, y1, z1), new Vector3(x0, y1, z1), new Vector3(x0, y0, z1), m); Face(new Vector3(x0, y0, z1), new Vector3(x0, y1, z1), new Vector3(x0, y1, z0), new Vector3(x0, y0, z0), m); Face(new Vector3(x1, y0, z0), new Vector3(x1, y1, z0), new Vector3(x1, y1, z1), new Vector3(x1, y0, z1), m);
            }
            // Un toit à deux pans, son faîte le long de x, qui déborde de ses murs ; ses pignons sont des murs. `croupes` : de combien le faîte s'y retire à chaque bout.
            public void Pans(float x0, float x1, float y0, float y1, float z0, float z1, float debord, Etoffe toit, Etoffe pignon, float croupe0 = 0, float croupe1 = 0)
            {
                float zm = (z0 + z1) / 2, baisse = debord * (y1 - y0) / (zm - z0), xa = x0 - debord, xb = x1 + debord, za = z0 - debord, zb = z1 + debord, y = y0 - baisse, fa = croupe0 > 0 ? x0 + croupe0 : xa, fb = croupe1 > 0 ? x1 - croupe1 : xb;
                Face(new Vector3(xa, y, za), new Vector3(fa, y1, zm), new Vector3(fb, y1, zm), new Vector3(xb, y, za), toit); Face(new Vector3(xb, y, zb), new Vector3(fb, y1, zm), new Vector3(fa, y1, zm), new Vector3(xa, y, zb), toit);
                if (croupe0 > 0) Pointe(new Vector3(xa, y, zb), new Vector3(fa, y1, zm), new Vector3(xa, y, za), toit); else Pointe(new Vector3(x0, y0, z1), new Vector3(x0, y1, zm), new Vector3(x0, y0, z0), pignon);
                if (croupe1 > 0) Pointe(new Vector3(xb, y, za), new Vector3(fb, y1, zm), new Vector3(xb, y, zb), toit); else Pointe(new Vector3(x1, y0, z0), new Vector3(x1, y1, zm), new Vector3(x1, y0, z1), pignon);
            }
            public void Pyramide(float x0, float x1, float y0, float y1, float z0, float z1, Etoffe m)
            {
                var pointe = new Vector3((x0 + x1) / 2, y1, (z0 + z1) / 2); Vector3 so = new Vector3(x0, y0, z0), se = new Vector3(x1, y0, z0), ne = new Vector3(x1, y0, z1), no = new Vector3(x0, y0, z1);
                Pointe(so, pointe, se, m); Pointe(se, pointe, ne, m); Pointe(ne, pointe, no, m); Pointe(no, pointe, so, m);
            }
            // Un toit plat dans ses murets : le fond, à l'abri, reçoit moins de jour.
            public void Terrasse(float x0, float x1, float y, float z0, float z1, float muret, float epais, Etoffe mur, Etoffe fond)
            {
                Face(new Vector3(x0, y, z0), new Vector3(x0, y, z1), new Vector3(x1, y, z1), new Vector3(x1, y, z0), fond, 0.72f);
                Boite(x0, x1, y - 0.1f, y + muret, z0, z0 + epais, mur); Boite(x0, x1, y - 0.1f, y + muret, z1 - epais, z1, mur); Boite(x0, x0 + epais, y - 0.1f, y + muret, z0, z1, mur); Boite(x1 - epais, x1, y - 0.1f, y + muret, z0, z1, mur);
            }
            // Des merlons le long des quatre côtés d'un carré.
            public void Merlons(float x0, float x1, float y, float z0, float z1, float pas, float haut, float epais, Etoffe m)
            {
                int nx = Mathf.Max(2, Mathf.RoundToInt((x1 - x0) / pas)), nz = Mathf.Max(2, Mathf.RoundToInt((z1 - z0) / pas)); float px = (x1 - x0) / nx, pz = (z1 - z0) / nz;
                for (int k = 0; k < nx; k++) foreach (float z in new[] { z0, z1 - epais }) Boite(x0 + px * (k + 0.2f), x0 + px * (k + 0.8f), y, y + haut, z, z + epais, m);
                for (int k = 0; k < nz; k++) foreach (float x in new[] { x0, x1 - epais }) Boite(x, x + epais, y, y + haut, z0 + pz * (k + 0.2f), z0 + pz * (k + 0.8f), m);
            }
            static Vector3 Tour(float k, int n, float x, float z, float r, float y) { float a = 2 * Mathf.PI * k / n; return new Vector3(x + r * Mathf.Cos(a), y, z + r * Mathf.Sin(a)); }
            public void Cylindre(int n, float x, float z, float r, float y0, float y1, Etoffe m, float r1 = -1, Func<int, Etoffe> parFace = null)
            {
                if (r1 < 0) r1 = r; var centre = new Vector3(x, y1, z);
                for (int k = 0; k < n; k++) { Etoffe f = parFace != null ? parFace(k) : m; Face(Tour(k, n, x, z, r, y0), Tour(k, n, x, z, r1, y1), Tour(k + 1, n, x, z, r1, y1), Tour(k + 1, n, x, z, r, y0), f); if (r1 > 0.05f) Pointe(centre, Tour(k + 1, n, x, z, r1, y1), Tour(k, n, x, z, r1, y1), m); }
            }
            public void Cone(int n, float x, float z, float r, float y0, float y1, Etoffe m, Func<int, Etoffe> parFace = null) { var pointe = new Vector3(x, y1, z); for (int k = 0; k < n; k++) Pointe(Tour(k, n, x, z, r, y0), pointe, Tour(k + 1, n, x, z, r, y0), parFace != null ? parFace(k) : m); }
            // Une coupole, ou un bulbe : renflé, puis en pointe.
            public void Bulbe(int n, float x, float z, float r, float y0, float y1, Etoffe m, bool pointu)
            {
                float[] rayons = pointu ? new[] { 0.72f, 1.0f, 0.92f, 0.55f, 0.16f, 0f } : new[] { 1f, 0.95f, 0.8f, 0.58f, 0.3f, 0f }, hauts = pointu ? new[] { 0f, 0.2f, 0.4f, 0.62f, 0.82f, 1f } : new[] { 0f, 0.32f, 0.6f, 0.81f, 0.95f, 1f };
                for (int e = 0; e + 1 < rayons.Length; e++) for (int k = 0; k < n; k++)
                {
                    float ya = Mathf.Lerp(y0, y1, hauts[e]), yb = Mathf.Lerp(y0, y1, hauts[e + 1]); Vector3 a = Tour(k, n, x, z, r * rayons[e], ya), b = Tour(k, n, x, z, r * rayons[e + 1], yb), c = Tour(k + 1, n, x, z, r * rayons[e + 1], yb), d = Tour(k + 1, n, x, z, r * rayons[e], ya);
                    if (rayons[e + 1] > 0) Face(a, b, c, d, m); else Pointe(a, b, d, m);
                }
                // Une coupole est ronde : sa lumière glisse d'une face à l'autre.
                int faces = n * (rayons.Length - 1); var milieu = pose.MultiplyPoint3x4(new Vector3(x, pointu ? Mathf.Lerp(y0, y1, 0.25f) : y0, z)); for (int s = places.Count - 1, vus = 0; vus < faces * 4 - n && s >= 0; s--, vus++) normales[s] = Vector3.Slerp(normales[s], (places[s] - milieu).normalized, 0.75f);
            }
            // Une ouverture sombre, à peine devant son mur : sur la face de devant (0), de droite (1), du fond (2) ou de gauche (3) d'une boîte.
            public void Baie(int face, float x0, float x1, float z0, float z1, float ou, float large, float y0, float y1, Etoffe m, bool cintree = false)
            {
                const float D = 0.04f; Vector3 o, le; if (face == 0) { o = new Vector3(ou, 0, z0 - D); le = Vector3.right; } else if (face == 1) { o = new Vector3(x1 + D, 0, ou); le = Vector3.forward; } else if (face == 2) { o = new Vector3(ou, 0, z1 + D); le = Vector3.left; } else { o = new Vector3(x0 - D, 0, ou); le = Vector3.back; }
                Vector3 g = o - le * large / 2, d = o + le * large / 2, h = Vector3.up; float naissance = cintree ? y1 - large * 0.45f : y1; Face(g + h * y0, g + h * naissance, d + h * naissance, d + h * y0, m, 0.6f); if (cintree) Pointe(g + h * naissance, o + h * y1, d + h * naissance, m, 0.6f);
            }

            public (BatisDeCarte.Sommet[], ushort[]) Rendre(string nom)
            {
                if (places.Count > 65535) throw new InvalidOperationException(nom + " : " + places.Count + " sommets"); var s = new BatisDeCarte.Sommet[places.Count];
                for (int k = 0; k < s.Length; k++)
                {
                    Vector3 p = places[k], n = normales[k]; uint Octet(float v) => (uint)(sbyte)Mathf.RoundToInt(Mathf.Clamp(v, -1, 1) * 127) & 255;
                    s[k] = new BatisDeCarte.Sommet { X = Mathf.FloatToHalf(p.x), Y = Mathf.FloatToHalf(p.y), Z = Mathf.FloatToHalf(p.z), W = Mathf.FloatToHalf(axes[k]), Normale = Octet(n.x) | Octet(n.y) << 8 | Octet(n.z) << 16, Teinte = teintes[k], U = Mathf.FloatToHalf(uvs[k].x), V = Mathf.FloatToHalf(uvs[k].y), Etat = etats[k] };
                }
                return (s, triangles.Select(i => (ushort)i).ToArray());
            }
        }

        sealed class Atelier
        {
            public readonly List<(BatisDeCarte.Modele modele, BatisDeCarte.Sommet[][] sommets, ushort[][] indices)> batis = new List<(BatisDeCarte.Modele, BatisDeCarte.Sommet[][], ushort[][])>();
            readonly KitCharge kit; readonly MatieresDeMontagne matieres; readonly float4 SOUS_LE_SEUIL = new float4(-0.3f);
            public Atelier(KitCharge kit) { this.kit = kit; matieres = kit.Matieres; }

            static Color32 Rvb(int r, int g, int b) => new Color32((byte)r, (byte)g, (byte)b, 255);
            Etoffe E(string matiere, int r, int g, int b) => new Etoffe(matieres.Indice(matiere), Rvb(r, g, b));

            void Ranger(string nom, PieceDeBourg sorte, int facon, Rang rang, float largeur, float profondeur, float hauteur, Corps pres, Corps loin = null)
            {
                var (s0, i0) = pres.Rendre(nom); var (s1, i1) = loin != null ? loin.Rendre(nom) : (s0, i0);
                batis.Add((new BatisDeCarte.Modele { Nom = nom, Sorte = sorte, Facon = facon, Rang = rang, Largeur = largeur, Profondeur = profondeur, Hauteur = hauteur }, new[] { s0, s1 }, new[] { i0, i1 }));
            }

            // ---------- Les maisons du kit ----------

            // Remplace, dans une maison composée, les pièces d'un nom par celles d'un autre : une couverture, un mur.
            void Changer(MaisonComposee m, Func<string, string> autre)
            {
                for (int k = 0; k < m.poses.Count; k++) { var p = m.poses[k]; string nom = kit.Piece(p.piece).nom, neuf = autre(nom); if (neuf == nom) continue; if (!kit.Connait(neuf)) throw new InvalidOperationException(nom + " : pas de " + neuf + " au kit"); p.piece = kit.Rang(neuf); m.poses[k] = p; }
            }
            // La première graine dont le rez-de-chaussée est de ce mur.
            MaisonComposee Composer(FicheDeMaison f, string mur, string toit)
            {
                for (uint g = f.graine; g < f.graine + 500; g++)
                {
                    f.graine = g; var m = CompositionDeMaison.Composer(kit, f); if (mur != null && !m.poses.Any(p => kit.Piece(p.piece).nom.StartsWith("rdc_" + mur, StringComparison.Ordinal))) continue;
                    if (toit != null) foreach (string t in new[] { "chaume", "bardeaux", "tuiles", "ardoise" }) if (t != toit) Changer(m, n => (n.StartsWith("toit_" + t, StringComparison.Ordinal) || n == "lucarne_" + t || n == "appentis_" + t) && kit.Connait(n.Replace(t, toit)) ? n.Replace(t, toit) : n);
                    return m;
                }
                throw new InvalidOperationException("aucune maison de " + mur);
            }
            void Teindre(MaisonComposee m, string matiere, Color32 teinte) => m.teintes[matieres.Indice(matiere)] = teinte;
            Mesh Fondre(MaisonComposee m, float4 sol, int niveau) => Assemblage.Fondre(kit, m.poses, niveau, m.teintes, m.gauchissement, sol, m.emprise, m.hasard, "bâti");

            static readonly Color32[] OCRES = { Rvb(226, 204, 164), Rvb(214, 180, 138), Rvb(224, 194, 152), Rvb(206, 166, 126), Rvb(232, 216, 188), Rvb(216, 170, 142) }, TERRES_CUITES = { Rvb(186, 116, 82), Rvb(174, 100, 70), Rvb(198, 130, 92), Rvb(182, 122, 92) };

            void Maison(string nom, int facon, Rang rang, int niveau, float largeur, float profondeur, int etages, UsageDeMaison usage, bool pignon, string classe, string mur, string toit, uint graine, Action<MaisonComposee> retoucher = null)
            {
                var f = new FicheDeMaison { graine = graine, niveau = niveau, largeur = largeur, profondeur = profondeur, etages = etages, usage = usage, pignonSurRue = pignon, classe = classe, sol = SOUS_LE_SEUIL }; var m = Composer(f, mur, toit);
                float bas = m.hauteurDuMur, faite = m.hauteurDuFaite, part = facon == MIDI ? TOIT_DU_MIDI : 1, sommet = bas + (faite - bas) * part;
                if (facon == MIDI)
                {
                    var r = new Random(graine * 7919 + 1); Teindre(m, "enduit", OCRES[r.NextInt(0, OCRES.Length)]); Teindre(m, "tuiles", TERRES_CUITES[r.NextInt(0, TERRES_CUITES.Length)]); Teindre(m, "pierre_enduite", Rvb(222, 196, 158)); Teindre(m, "moellons", Rvb(220, 200, 164)); Teindre(m, "pierre_taille", Rvb(212, 192, 156));
                }
                retoucher?.Invoke(m);
                (Vector3, Vector3) Aplatir(Vector3 p, Vector3 n)
                {
                    if (part == 1 || p.y <= bas) return (p, n); bool pan = p.y <= faite + 0.05f; p.y = pan ? bas + (p.y - bas) * part : p.y - (faite - bas) * (1 - part); if (pan) n = new Vector3(n.x, n.y / part, n.z).normalized; return (p, n);
                }
                var milieu = Matrix4x4.Translate(new Vector3(-largeur / 2, 0, -profondeur / 2)); var pres = new Corps(); pres.Ajouter(Fondre(m, f.sol, LEGER), milieu, Aplatir);
                Ranger(nom, PieceDeBourg.Maison, facon, rang, largeur, profondeur, sommet, pres, Simplifier(pres, m, f, bas, sommet));
            }
            // La couleur moyenne des faces d'un bâtiment que `lesquelles` retient, à l'écran.
            Color32 Moyenne(Corps c, Func<Vector3, Vector3, bool> lesquelles, float jour)
            {
                Vector3 somme = Vector3.zero; float aire = 0;
                for (int t = 0; t < c.triangles.Count; t += 3)
                {
                    int a = c.triangles[t], b = c.triangles[t + 1], d = c.triangles[t + 2]; Vector3 croix = Vector3.Cross(c.places[b] - c.places[a], c.places[d] - c.places[a]), milieu = (c.places[a] + c.places[b] + c.places[d]) / 3; float s = croix.magnitude; if (s < 1e-6f || milieu.y < 0.2f || !lesquelles(milieu, croix / s)) continue;
                    var couche = matieres.couches[c.etats[a].r]; Color l = couche.moyenne.linear * Gain(couche) * ((Color)c.teintes[a]).linear * Mathf.Lerp(0.55f, 1, c.teintes[a].a / 255f); somme += new Vector3(l.r, l.g, l.b) * s; aire += s;
                }
                if (aire == 0) return Rvb(150, 140, 120); somme /= aire; Color32 fin = new Color(somme.x, somme.y, somme.z).gamma; fin.a = (byte)(255 * jour); return fin;
            }
            // La même maison en quelques faces : ses murs, son toit avec ses croupes, sa souche, et l'ombre de ses fenêtres.
            Corps Simplifier(Corps pres, MaisonComposee m, FicheDeMaison f, float bas, float sommet)
            {
                var c = new Corps(); float w = f.largeur / 2, d = f.profondeur / 2; Etoffe mur = new Etoffe(255, Moyenne(pres, (p, n) => n.y < 0.3f && p.y < bas, 1)), toit = new Etoffe(255, Moyenne(pres, (p, n) => n.y > 0.35f && p.y > bas - 0.8f, 1)), pignon = new Etoffe(255, Moyenne(pres, (p, n) => n.y < 0.25f && p.y > bas + 0.2f, 1)), sombre = new Etoffe(255, Rvb(66, 56, 48));
                c.Boite(-w, w, -2.4f, bas, -d, d, mur); float portee = f.pignonSurRue ? f.largeur : f.profondeur; if (f.pignonSurRue) { c.Tourner(-90, Vector3.zero); (w, d) = (d, w); }
                // Le faîte le long de x ; tournée d'un quart, la façade est à x négatif.
                bool a = f.pignonSurRue ? m.rabats.x >= 2 : m.rabats.y >= 2, b = f.pignonSurRue ? m.rabats.y >= 2 : m.rabats.x >= 2; c.Pans(-w, w, bas, sommet, -d, d, 0.4f, toit, pignon, a ? portee * 0.42f : 0, b ? portee * 0.42f : 0);
                if (m.conduits.Count > 0) { c.Redresser(); var q = m.conduits[0]; float x = q.x - f.largeur / 2, z = q.z - f.profondeur / 2; c.Boite(x - 0.42f, x + 0.42f, sommet - 1.2f, sommet + 0.9f, z - 0.38f, z + 0.38f, new Etoffe(255, Rvb(150, 134, 116))); }
                c.Redresser(); w = f.largeur / 2; d = f.profondeur / 2;
                for (int e = 0; e <= f.etages; e++) { float y = e == 0 ? 0.2f : 3.2f + (e - 1) * 2.87f + 0.8f; int n = Mathf.Max(2, Mathf.RoundToInt(f.largeur / 3)); for (int k = 0; k < n; k++) c.Baie(0, -w, w, -d, d, -w + (k + 0.5f) * f.largeur / n, e == 0 && k == 0 ? 1.1f : 0.8f, y + (e == 0 && k > 0 ? 0.9f : 0), y + (e == 0 ? 2.1f : 1.3f), sombre); }
                return c;
            }

            public void Maisons()
            {
                const UsageDeMaison L = UsageDeMaison.Logis, B = UsageDeMaison.Echoppe, E = UsageDeMaison.Etable; const Rang V = Rang.Village, C = Rang.Ville;
                // Le pays de Chambéry et tout ce qui lui ressemble : le chaume et le torchis au village, les pans de bois et la tuile en ville.
                Maison("chaumière", TEMPERE, V, 1, 8.4f, 7.2f, 0, L, false, "paysans", "torchis", "chaume", 11); Maison("chaumière à étable", TEMPERE, V, 1, 10.5f, 7.4f, 0, E, false, "paysans", "torchis", "chaume", 31); Maison("chaumière à pignon", TEMPERE, V, 1, 7.5f, 8.8f, 1, L, true, "paysans", "torchis", "chaume", 57);
                Maison("maison de moellons", TEMPERE, V, 2, 9f, 8.4f, 0, L, false, "paysans", "moellons", "bardeaux", 71); Maison("maison à colombage", TEMPERE, V, 2, 7.5f, 9f, 1, L, true, "artisans", "colombage", "tuiles", 97); Maison("maison de laboureur", TEMPERE, V, 2, 9.6f, 8f, 1, L, false, "paysans", "moellons", "tuiles", 113);
                Maison("cabane de planches", TEMPERE, V, 1, 7.5f, 7.2f, 0, L, false, "petites gens", "planches", "chaume", 131); Maison("maison basse", TEMPERE, V, 2, 9f, 7.6f, 0, L, false, "paysans", "colombage", "tuiles", 151);
                Maison("maison de marchand", TEMPERE, C, 2, 6f, 9.6f, 2, B, true, "marchands", "colombage", "tuiles", 211); Maison("maison d'artisan", TEMPERE, C, 2, 7.5f, 9f, 2, L, false, "artisans", "moellons", "tuiles", 223); Maison("hôtel de pierre", TEMPERE, C, 3, 7.5f, 10f, 2, L, true, "marchands", "moellons", "ardoise", 239); Maison("hôtel noble", TEMPERE, C, 3, 9f, 9f, 2, L, false, "nobles", "pierre_enduite", "ardoise", 251);
                Maison("échoppe", TEMPERE, C, 2, 6f, 9f, 1, B, true, "artisans", "colombage", "bardeaux", 263); Maison("maison de petites gens", TEMPERE, C, 2, 9f, 8.6f, 1, L, false, "petites gens", "colombage", "tuiles", 277); Maison("maison enduite", TEMPERE, C, 3, 8f, 9.4f, 2, B, true, "marchands", "pierre_enduite", "tuiles", 293); Maison("haute maison", TEMPERE, C, 2, 7.5f, 9.6f, 3, L, true, "marchands", "colombage", "tuiles", 307);
                // Au nord et en altitude : la pierre au pied, des planches au-dessus, des bardeaux ; plus haut encore, un toit d'herbe.
                string Planches(string n) => n.StartsWith("etage_colombage_fenetre", StringComparison.Ordinal) ? "etage_planches_fenetre_" + (n.Length & 1) : n.StartsWith("etage_colombage", StringComparison.Ordinal) ? "etage_planches_plein_" + (n.Length & 1) : n.StartsWith("pignon_colombage", StringComparison.Ordinal) ? n.Replace("colombage", "planches") : n;
                void Chalet(MaisonComposee m) { Changer(m, Planches); Teindre(m, "planches", Rvb(124, 92, 64)); Teindre(m, "poutre", Rvb(98, 74, 54)); } void Herbe(MaisonComposee m) { Teindre(m, "chaume", Rvb(150, 172, 112)); Teindre(m, "planches", Rvb(112, 84, 62)); }
                Maison("chalet", NORD, V, 2, 9f, 9f, 1, L, true, "paysans", "moellons", "bardeaux", 401, Chalet); Maison("grand chalet", NORD, V, 2, 10.5f, 9f, 1, E, false, "paysans", "moellons", "bardeaux", 419, Chalet); Maison("chalet bas", NORD, V, 2, 9f, 8f, 0, L, false, "paysans", "moellons", "bardeaux", 431, Chalet);
                Maison("maison au toit d'herbe", NORD, V, 1, 9f, 7.4f, 0, L, false, "paysans", "planches", "chaume", 443, Herbe); Maison("étable au toit d'herbe", NORD, V, 1, 10.5f, 7.4f, 0, E, false, "paysans", "planches", "chaume", 457, Herbe); Maison("maison de bois", NORD, V, 1, 7.5f, 8.6f, 1, L, true, "paysans", "planches", "bardeaux", 463, m => Teindre(m, "planches", Rvb(134, 74, 54)));
                Maison("maison de ville en bois", NORD, C, 2, 7.5f, 9f, 2, B, true, "artisans", "moellons", "bardeaux", 479, Chalet); Maison("comptoir", NORD, C, 2, 6f, 10.5f, 2, B, true, "marchands", "colombage", "tuiles", 491); Maison("hôtel du nord", NORD, C, 3, 9f, 9f, 2, L, false, "nobles", "pierre_enduite", "ardoise", 499);
                // Le Midi : l'ocre et la tuile, sous des toits bas.
                Maison("mas", MIDI, V, 3, 9f, 8f, 0, L, false, null, "moellons", "tuiles", 601); Maison("mas à étage", MIDI, V, 3, 9.6f, 8.4f, 1, L, false, null, "pierre_enduite", "tuiles", 613); Maison("maison de vigneron", MIDI, V, 3, 7.5f, 8.6f, 1, L, true, null, "moellons", "tuiles", 631); Maison("grange du Midi", MIDI, V, 3, 11f, 7.6f, 0, E, false, null, "moellons", "tuiles", 643); Maison("maison ocre", MIDI, V, 3, 8f, 8f, 1, L, false, null, "pierre_enduite", "tuiles", 659);
                Maison("maison de bourg du Midi", MIDI, C, 3, 7.5f, 9f, 2, B, false, null, "pierre_enduite", "tuiles", 673); Maison("palais", MIDI, C, 3, 10.5f, 9f, 2, L, false, null, "pierre_enduite", "tuiles", 691); Maison("maison étroite du Midi", MIDI, C, 3, 6f, 9f, 3, B, true, null, "pierre_enduite", "tuiles", 709); Maison("maison à échoppe du Midi", MIDI, C, 3, 9f, 9f, 2, B, false, null, "moellons", "tuiles", 727); Maison("maison d'artisan du Midi", MIDI, C, 3, 8f, 8.6f, 1, L, true, null, "pierre_enduite", "tuiles", 743);
            }

            // ---------- Les ouvrages du kit ----------

            // Pose un ouvrage fondu, son repère tourné de `lacet` degrés autour de `ou`.
            void Elever(Corps c, MaisonComposee m, float x, float z, float lacet = 0, float y = 0, float sol = -0.6f, Vector3? echelle = null) => c.Ajouter(Fondre(m, new float4(sol), LEGER), Matrix4x4.TRS(new Vector3(x, y, z), Quaternion.Euler(0, lacet, 0), echelle ?? Vector3.one));
            // La pierre d'un pays : grise en Savoie, blonde au Midi, rousse au désert.
            void Pierre(MaisonComposee m, int facon)
            {
                if (facon == TEMPERE || facon == NORD) return; Color32 c = facon == MIDI ? Rvb(226, 202, 164) : Rvb(232, 188, 138); foreach (string id in new[] { "rempart", "moellons", "pierre_enduite" }) Teindre(m, id, c); Teindre(m, "pierre_taille", facon == MIDI ? Rvb(214, 192, 154) : Rvb(212, 170, 124)); Teindre(m, "tuiles", TERRES_CUITES[0]);
            }
            MaisonComposee De(MaisonComposee m, int facon) { Pierre(m, facon); return m; }
            Corps Centrer(MaisonComposee m, float x, float z, Vector3? echelle = null) { var c = new Corps(); Vector3 e = echelle ?? Vector3.one; Elever(c, m, -x * e.x, -z * e.z, 0, 0, -0.6f, e); return c; }

            // Une enceinte : des tours aux sommets d'un polygone parcouru dans le sens inverse des aiguilles d'une montre vu de dessus, des courtines entre elles, une porte au milieu d'un pan.
            void Enceindre(Corps c, Vector2[] pts, int porte, uint graine, int etages, bool toits, bool flanquee, int facon, bool carrees = false)
            {
                for (int i = 0; i < pts.Length; i++)
                {
                    Vector2 a = pts[i], b = pts[(i + 1) % pts.Length], d = (b - a).normalized; float lacet = Mathf.Atan2(-d.y, d.x) * Mathf.Rad2Deg, longueur = (b - a).magnitude, debut = Montagne.Ouvrages.RAYON_DE_TOUR * 0.6f, fin = longueur - debut;
                    if (carrees) { Quaternion q = Quaternion.Euler(0, lacet, 0); Vector3 coin = q * new Vector3(-3, 0, -3); Elever(c, De(Montagne.Ouvrages.TourCarree(kit, graine + (uint)i, 4, etages, false, false), facon), a.x + coin.x, a.y + coin.z, lacet); }
                    else Elever(c, De(Montagne.Ouvrages.TourRonde(kit, graine + (uint)i, etages, false, toits), facon), a.x, a.y, lacet);
                    void Courir(float de, float vers, uint g) { int n = Mathf.Max(1, Mathf.RoundToInt((vers - de) / Montagne.Ouvrages.COURTINE)); if (vers - de < 1) return; float pas = (vers - de) / n; Vector2 o = a + d * de; Elever(c, De(Montagne.Ouvrages.Courtine(kit, n, g, _ => 0), facon), o.x, o.y, lacet, 0, -0.6f, new Vector3(pas / Montagne.Ouvrages.COURTINE, 1, 1)); }
                    if (i != porte) { Courir(debut, fin, graine + 40 + (uint)i); continue; }
                    Vector2 m = a + d * (longueur / 2 - 3.75f); Elever(c, De(Montagne.Ouvrages.Porte(kit, graine + 30, etages, flanquee, toits), facon), m.x, m.y, lacet); float demi = flanquee ? 5.2f : 3.6f; Courir(debut, longueur / 2 - demi, graine + 60); Courir(longueur / 2 + demi, fin, graine + 61);
                }
            }
            // La hampe d'un château et sa bannière, que le vent plie ; sa couleur est celle du pays (le shader la pose).
            void Banniere(Corps c, float x, float y, float z)
            {
                c.Boite(x - 0.12f, x + 0.12f, y, y + 6.5f, z - 0.12f, z + 0.12f, E("poutre", 96, 78, 60)); c.souple = 255; var m = new Etoffe(254, Rvb(255, 255, 255)); const int N = 4; const float L = 6.4f;
                for (int k = 0; k < N; k++) { float a = x + 0.12f + L * k / N, b = x + 0.12f + L * (k + 1) / N, ha = 3.4f * (1 - 0.35f * k / N), hb = 3.4f * (1 - 0.35f * (k + 1) / N), h = y + 4.7f; Vector3 p = new Vector3(a, h - ha / 2, z), q = new Vector3(a, h + ha / 2, z), r = new Vector3(b, h + hb / 2, z), s = new Vector3(b, h - hb / 2, z); c.axe = 0; c.Face(p, q, r, s, m); c.Face(s, r, q, p, m); }
                c.souple = 0;
            }

            public void Ouvrages()
            {
                // Les églises : celle d'un village, celle d'un bourg, et en ville une grande nef flanquée de sa tour.
                Ranger("chapelle", PieceDeBourg.Eglise, TEMPERE, Rang.Village, 7.5f, 9f, 24, Centrer(Montagne.Ouvrages.Chapelle(kit, 8, 2, true), 3.75f, 4.4f)); Ranger("église", PieceDeBourg.Eglise, TEMPERE, Rang.Bourg, 8.6f, 14f, 27, Centrer(Montagne.Ouvrages.Chapelle(kit, 21, 3, true), 3.75f, 6f, Vector3.one * 1.15f));
                Corps Grande(int facon, uint g, float e, bool fleche) { var c = new Corps(); Vector3 k = Vector3.one * e; Elever(c, De(Montagne.Ouvrages.Chapelle(kit, g, 5, true), facon), -3.75f * e, -8.6f * e, 0, 0, -0.6f, k); Elever(c, De(Montagne.Ouvrages.TourCarree(kit, g + 1, 4, 7, fleche, false), facon), -10.4f * e, -8.4f * e, 0, 0, -0.6f, k); if (fleche) Elever(c, De(Montagne.Ouvrages.TourCarree(kit, g + 2, 4, 5, true, false), facon), 4.4f * e, -8.4f * e, 0, 0, -0.6f, k); return c; }
                Ranger("cathédrale", PieceDeBourg.Eglise, TEMPERE, Rang.Ville, 24, 24, 40, Grande(TEMPERE, 33, 1.3f, true));
                // Au Midi, la nef basse et le campanile à côté.
                Corps Campanile(uint g, int travees, int etages, float e)
                {
                    var c = new Corps(); Vector3 k = new Vector3(e, e * 0.82f, e); Elever(c, De(Montagne.Ouvrages.Logis(kit, g, travees, 2, false), MIDI), 3.75f * e, -travees * 0.75f * e, -90, 0, -0.6f, k); var tour = De(Montagne.Ouvrages.TourCarree(kit, g + 1, 4, etages, false, false), MIDI); Elever(c, tour, -10.6f * e, travees * 0.2f * e, 0, 0, -0.6f, Vector3.one * e * 0.9f);
                    float w = 6 * e * 0.9f, y = etages * 3 * e * 0.9f + 0.6f; c.Pyramide(-10.6f * e - 0.3f, -10.6f * e + w + 0.3f, y, y + 3.4f, travees * 0.2f * e - 0.3f, travees * 0.2f * e + w + 0.3f, E("tuiles", 184, 114, 80)); return c;
                }
                Ranger("église du Midi", PieceDeBourg.Eglise, MIDI, Rang.Village, 14, 11, 18, Campanile(71, 7, 5, 0.9f)); Ranger("église de bourg du Midi", PieceDeBourg.Eglise, MIDI, Rang.Bourg, 17, 16, 24, Campanile(83, 9, 7, 1.05f)); var dome = Campanile(95, 13, 9, 1.35f); { var brique = E("pierre_enduite", 226, 188, 152); dome.Cylindre(12, 0, 8, 5.2f, 6, 17, brique); dome.Bulbe(12, 0, 8, 5.7f, 16.6f, 24.5f, E("tuiles", 176, 98, 68), false); dome.Cylindre(8, 0, 8, 1.2f, 24, 27, E("pierre_taille", 224, 212, 190)); dome.Cone(8, 0, 8, 1.4f, 27, 29.4f, E("tuiles", 176, 98, 68)); }
                Ranger("duomo", PieceDeBourg.Eglise, MIDI, Rang.Ville, 24, 26, 34, dome);
                // Au nord, une église de bois à trois toits l'un sur l'autre.
                var bois = new Corps(); { Etoffe mur = E("planches", 96, 70, 52), toit = E("bardeaux", 122, 104, 92); bois.Boite(-6, 6, -2, 2.6f, -4.6f, 4.6f, mur); bois.Pans(-6, 6, 2.6f, 6.2f, -4.6f, 4.6f, 0.5f, toit, mur); bois.Boite(-4.4f, 4.4f, 3, 7.6f, -2.5f, 2.5f, mur); bois.Pans(-4.4f, 4.4f, 7.6f, 12.2f, -2.5f, 2.5f, 0.6f, toit, mur); bois.Boite(-1.5f, 1.5f, 11, 14, -1.5f, 1.5f, mur); bois.Pyramide(-2, 2, 14, 19, -2, 2, toit); bois.Boite(-0.1f, 0.1f, 18.6f, 20.4f, -0.1f, 0.1f, mur); bois.Baie(3, -6, 6, -4.6f, 4.6f, 0, 1.6f, 0, 2.3f, E("poutre", 50, 40, 34), true); foreach (float x in new[] { -5.1f, 5.1f }) bois.Boite(x - 0.12f, x + 0.12f, 12, 13.6f, -0.12f, 0.12f, mur); }
                Ranger("église de bois", PieceDeBourg.Eglise, NORD, Rang.Village, 12, 10, 20, bois);
                // Les tours et les murs d'une ville.
                foreach (var (nom, facon) in new[] { ("", TEMPERE), (" du Midi", MIDI), (" du désert", ARIDE) })
                {
                    bool toits = facon == TEMPERE; uint g = (uint)(500 + 40 * facon);
                    if (facon != ARIDE) { Ranger("tour ronde" + nom, PieceDeBourg.Tour, facon, Rang.Ville, 6.8f, 6.8f, toits ? 22 : 14, Centrer(De(Montagne.Ouvrages.TourRonde(kit, g, 4, false, toits), facon), 0, 0)); Ranger("tour carrée" + nom, PieceDeBourg.Tour, facon, Rang.Ville, 6, 6, toits ? 23 : 16, Centrer(De(Montagne.Ouvrages.TourCarree(kit, g + 1, 4, toits ? 4 : 5, toits, false), facon), 3, 3)); }
                    else { var c = new Corps(); var pise = E("torchis", 206, 164, 116); c.Boite(-3.3f, 3.3f, -2, 11, -3.3f, 3.3f, pise); c.Terrasse(-3.3f, 3.3f, 11, -3.3f, 3.3f, 0.6f, 0.5f, pise, E("torchis", 176, 138, 98)); c.Merlons(-3.3f, 3.3f, 11.6f, -3.3f, 3.3f, 1.5f, 0.9f, 0.5f, pise); Ranger("tour" + nom, PieceDeBourg.Tour, facon, Rang.Ville, 6.6f, 6.6f, 12.5f, c); }
                    Ranger("courtine" + nom, PieceDeBourg.Mur, facon, Rang.Ville, 15, 1.8f, 9, Centrer(De(Montagne.Ouvrages.Courtine(kit, 5, g + 2, _ => 0), facon), 7.5f, 0.9f)); Ranger("porte" + nom, PieceDeBourg.Porte, facon, Rang.Ville, 17.4f, 7, toits ? 22 : 14, Centrer(De(Montagne.Ouvrages.Porte(kit, g + 3, 4, true, toits), facon), 3.75f, 3));
                }
                // Les châteaux : la tour et son enclos d'un petit seigneur, puis de vraies forteresses.
                Vector2[] Tour(int n, float r, float phase, float allonge = 1) { var p = new Vector2[n]; for (int k = 0; k < n; k++) { float a = phase + 2 * Mathf.PI * (k + 0.5f) / n; p[k] = new Vector2(-Mathf.Sin(a) * allonge, -Mathf.Cos(a)) * r * (1 + 0.07f * Mathf.Sin(k * 2.1f + phase)); } return p.Reverse().ToArray(); }
                Vector2[] Rect(float w, float d) => new[] { new Vector2(-w, -d), new Vector2(w, -d), new Vector2(w, d), new Vector2(-w, d) };
                var maison_forte = new Corps(); Enceindre(maison_forte, Rect(12, 11), 0, 701, 2, true, false, TEMPERE); Elever(maison_forte, Montagne.Ouvrages.TourCarree(kit, 711, 5, 6, true, true), -8, 0.5f); Elever(maison_forte, Montagne.Ouvrages.Logis(kit, 712, 7, 2, false), 0.4f, 1.2f); Banniere(maison_forte, -4.2f, 26, 4);
                Ranger("maison forte", PieceDeBourg.Chateau, TEMPERE, Rang.Village, 30, 28, 33, maison_forte);
                var chateau = new Corps(); Enceindre(chateau, Rect(17, 15), 0, 721, 4, true, true, TEMPERE); Elever(chateau, Montagne.Ouvrages.TourCarree(kit, 731, 6, 8, true, true), -13, 2.5f); Elever(chateau, Montagne.Ouvrages.Logis(kit, 732, 10, 3, true), -1, 5); Elever(chateau, Montagne.Ouvrages.Chapelle(kit, 733, 2, true), 9, -8.5f, 0, 0, -0.6f, Vector3.one * 0.8f); Banniere(chateau, -8.5f, 34, 7);
                Ranger("château", PieceDeBourg.Chateau, TEMPERE, Rang.Bourg, 41, 37, 42, chateau);
                var citadelle = new Corps(); Enceindre(citadelle, Tour(7, 23, 0.2f, 1.12f), 3, 741, 4, true, true, TEMPERE); Elever(citadelle, Montagne.Ouvrages.TourCarree(kit, 751, 7, 9, true, true), -15, 1); Elever(citadelle, Montagne.Ouvrages.Logis(kit, 752, 12, 3, true), -3.5f, 8); Elever(citadelle, Montagne.Ouvrages.Chapelle(kit, 753, 3, true), 13, -7); Elever(citadelle, Montagne.Ouvrages.Logis(kit, 754, 6, 2, false), -14, -13, -8); Banniere(citadelle, -9.7f, 38, 6);
                Ranger("forteresse", PieceDeBourg.Chateau, TEMPERE, Rang.Ville, 54, 48, 46, citadelle);
                // Au Midi, des murs blonds et nus, des créneaux au lieu de toits.
                var rocca = new Corps(); Enceindre(rocca, Rect(13, 12), 0, 761, 4, false, false, MIDI, true); Elever(rocca, De(Montagne.Ouvrages.TourCarree(kit, 771, 5, 8, false, false), MIDI), -9, 1); Elever(rocca, De(Montagne.Ouvrages.Logis(kit, 772, 7, 2, false), MIDI), 0, 2, 0, 0, -0.6f, new Vector3(1, 0.85f, 1)); Banniere(rocca, -5.2f, 25, 4.7f); Ranger("rocca", PieceDeBourg.Casbah, MIDI, Rang.Village, 33, 31, 30, rocca);
                var castel = new Corps(); Enceindre(castel, Rect(18, 16), 0, 781, 5, false, true, MIDI, true); Elever(castel, De(Montagne.Ouvrages.TourCarree(kit, 791, 6, 10, false, false), MIDI), -14, 3); Elever(castel, De(Montagne.Ouvrages.Logis(kit, 792, 11, 3, false), MIDI), -2, 6, 0, 0, -0.6f, new Vector3(1, 0.85f, 1)); Banniere(castel, -9.5f, 31, 7.5f); Ranger("castel", PieceDeBourg.Casbah, MIDI, Rang.Bourg, 43, 39, 36, castel);
                // Ce qui accompagne les maisons.
                Ranger("halle", PieceDeBourg.Halle, PARTOUT, Rang.Bourg, 9, 12, 9, Centrer(Montagne.Ouvrages.Halle(kit, 7, 4), 4.5f, 6));
                var grange = Composer(new FicheDeMaison { graine = 821, niveau = 1, largeur = 12, profondeur = 8, etages = 0, usage = UsageDeMaison.Etable, pignonSurRue = false, classe = "paysans", sol = SOUS_LE_SEUIL }, "planches", "chaume"); Ranger("grange", PieceDeBourg.Grange, PARTOUT, Rang.Village, 12, 8, 9, Centrer(grange, 6, 4));
                var eau = new Corps(); { var f = new FicheDeMaison { graine = 833, niveau = 2, largeur = 8, profondeur = 8, etages = 1, pignonSurRue = false, classe = "artisans", sol = SOUS_LE_SEUIL }; Elever(eau, Composer(f, "moellons", "bardeaux"), -4, -4); var roue = Montagne.Ouvrages.Seul(kit, "roue_de_moulin", 5, new float4(-1, -1, 1, 1), 4); eau.Ajouter(Fondre(roue, new float4(-0.6f), 1), Matrix4x4.TRS(new Vector3(0, 0.6f, -4.6f), Quaternion.identity, Vector3.one)); } Ranger("moulin à eau", PieceDeBourg.Moulin, PARTOUT, Rang.Bourg, 8, 9, 12, eau);
                Ranger("pont", PieceDeBourg.Pont, PARTOUT, Rang.Village, 30, 4.8f, 1, Centrer(Montagne.Ouvrages.Pont(kit, 9, 3), 15, 0)); Ranger("pont d'une arche", PieceDeBourg.Pont, PARTOUT, Rang.Bourg, 10, 4.8f, 1, Centrer(Montagne.Ouvrages.Pont(kit, 10, 1), 5, 0));
                Ranger("meule", PieceDeBourg.Meule, PARTOUT, Rang.Village, 3.5f, 3.5f, 4, Centrer(Montagne.Ouvrages.Seul(kit, "meule", 3, new float4(-2, -2, 2, 2), 4), 0, 0));
            }

            // ---------- Ce que Chambéry ne connaît pas ----------

            public void Ailleurs()
            {
                Etoffe sombre = E("poutre", 58, 46, 38), poutre = E("poutre", 112, 84, 60), dore = new Etoffe(255, Rvb(222, 178, 88)), chaux = E("enduit", 236, 226, 206), corde = E("toile", 176, 156, 122), toile = E("toile", 226, 212, 184);
                // Les maisons à terrasse : un corps, parfois une chambre haute et une cour, les bouts des solives sous le toit.
                Color32[] murs = { Rvb(222, 190, 144), Rvb(206, 166, 120), Rvb(236, 222, 196), Rvb(214, 178, 134), Rvb(198, 152, 108), Rvb(240, 230, 212), Rvb(226, 200, 160), Rvb(210, 172, 128) };
                for (int v = 0; v < 8; v++)
                {
                    var r = new Random((uint)(9001 + 77 * v)); bool ville = v >= 5; float w = r.NextFloat(3.8f, 5.2f), d = r.NextFloat(3.6f, 4.8f), h = ville || v % 2 == 1 ? 6.2f : 3.5f; var c = new Corps(); var mur = new Etoffe(matieres.Indice(v % 3 == 2 ? "enduit" : "torchis"), murs[v]); Color32 t = murs[v]; var toit = E("torchis", t.r * 7 / 8, t.g * 7 / 8, t.b * 7 / 8);
                    c.Boite(-w, w, -2, h, -d, d, mur, toit); c.Terrasse(-w, w, h, -d, d, 0.75f, 0.35f, mur, toit);
                    float hx = r.NextBool() ? -w : w - w * 0.95f; float hw = w * 0.95f, hd = d * 1.05f; if (v != 0) { c.Boite(hx, hx + hw, h, h + 2.9f, d - hd, d, mur, toit); c.Terrasse(hx, hx + hw, h + 2.9f, d - hd, d, 0.5f, 0.3f, mur, toit); c.Baie(0, hx, hx + hw, d - hd, d, hx + hw / 2, 0.9f, h, h + 1.9f, sombre, true); }
                    c.Baie(0, -w, w, -d, d, w * 0.25f, 1.3f, 0, 2.3f, sombre, true); foreach (float x in new[] { -0.62f, -0.2f, 0.68f }) c.Baie(0, -w, w, -d, d, w * x, 0.6f, 1.5f, 2.3f, sombre); if (h > 5) foreach (float x in new[] { -0.6f, 0f, 0.6f }) c.Baie(0, -w, w, -d, d, w * x, 0.7f, 4.1f, 5.2f, sombre, true); foreach (int cote in new[] { 1, 3 }) c.Baie(cote, -w, w, -d, d, 0, 0.6f, h - 1.8f, h - 0.9f, sombre);
                    for (int k = 0; k < 6; k++) { float x = Mathf.Lerp(-w + 0.6f, w - 0.6f, k / 5f); c.Boite(x - 0.11f, x + 0.11f, h - 0.55f, h - 0.33f, -d - 0.45f, -d, poutre); }
                    if (v % 3 == 1) for (int k = 0; k < 6; k++) c.Boite(w, w + 1.1f, -1, h * (k + 1) / 6f, -d + 1.1f * k, -d + 1.1f * (k + 1), mur); if (ville) { c.Face(new Vector3(-w * 0.9f, 2.5f, -d - 1.7f), new Vector3(-w * 0.9f, 3.1f, -d), new Vector3(-0.2f, 3.1f, -d), new Vector3(-0.2f, 2.5f, -d - 1.7f), v % 2 == 0 ? toile : E("toile", 172, 84, 60)); }
                    float fond = d; if (v == 0 || v == 3) { fond = d + 5; c.Boite(-w, w, -1.5f, 2.1f, fond - 0.35f, fond, mur); c.Boite(-w, -w + 0.35f, -1.5f, 2.1f, d, fond, mur); c.Boite(w - 0.35f, w, -1.5f, 2.1f, d, fond, mur); }
                    var loin = new Corps(); Etoffe nu = new Etoffe(255, murs[v]), plat = new Etoffe(255, new Color32((byte)(t.r * 6 / 7), (byte)(t.g * 6 / 7), (byte)(t.b * 6 / 7), 255)), noir = new Etoffe(255, Rvb(70, 58, 48)); loin.Boite(-w, w, -2, h + 0.4f, -d, d, nu, plat); if (v != 0) loin.Boite(hx, hx + hw, h, h + 3.2f, d - hd, d, nu, plat); loin.Baie(0, -w, w, -d, d, w * 0.25f, 1.3f, 0, 2.3f, noir); loin.Baie(0, -w, w, -d, d, -w * 0.45f, 1.0f, 1.3f, 2.3f, noir);
                    Ranger("maison à terrasse " + (v + 1), PieceDeBourg.Maison, ARIDE, ville ? Rang.Ville : Rang.Village, 2 * w, 2 * d, h + (v == 0 ? 0.8f : 3.4f), c, loin);
                }
                // La mosquée du couchant : des nefs de tuiles, une cour, un minaret carré.
                Corps Mosquee(float e, int nefs)
                {
                    var c = new Corps(); var tuile = E("tuiles", 118, 142, 98); var rose = E("pierre_enduite", 228, 186, 146); float w = nefs * 2.6f * e, d = 8 * e, h = 5.4f * e; c.Boite(-w, w, -2, h, -d * 0.2f, d, chaux); for (int k = 0; k < nefs; k++) { float x = -w + 5.2f * e * (k + 0.5f); c.Tourner(90, new Vector3(x, 0, d * 0.4f)); c.Pans(-d * 0.6f, d * 0.6f, h, h + 1.9f * e, -2.6f * e, 2.6f * e, 0.1f, tuile, chaux); c.Redresser(); }
                    c.Boite(-w, w, -2, 3.6f * e, -d * 1.1f, -d * 1.1f + 0.7f, chaux); foreach (int s in new[] { -1, 1 }) c.Boite(s < 0 ? -w : w - 0.7f, s < 0 ? -w + 0.7f : w, -2, 3.6f * e, -d * 1.1f, 0, chaux); c.Face(new Vector3(-w, 0.15f, -d * 1.1f), new Vector3(-w, 0.15f, -d * 0.2f), new Vector3(w, 0.15f, -d * 0.2f), new Vector3(w, 0.15f, -d * 1.1f), E("pierre_taille", 214, 202, 180), 0.85f);
                    for (int k = 0; k < nefs * 2; k++) c.Baie(0, -w, w, -d * 0.2f, d, -w + (k + 0.5f) * w / nefs, 1.7f * e, 0, 3.6f * e, sombre, true); c.Baie(0, -w, w, -d * 1.1f, d, 0, 2.2f * e, 0, 3.1f * e, sombre, true);
                    float t = 2.6f * e, x0 = -w - 0.5f, z0 = -d * 1.1f; c.Boite(x0, x0 + 2 * t, -2, 20 * e, z0, z0 + 2 * t, rose); c.Merlons(x0, x0 + 2 * t, 20 * e, z0, z0 + 2 * t, 1.5f, 1, 0.5f, rose); c.Boite(x0 + t * 0.55f, x0 + t * 1.45f, 20 * e, 25 * e, z0 + t * 0.55f, z0 + t * 1.45f, chaux); c.Bulbe(8, x0 + t, z0 + t, t * 0.5f, 25 * e, 27.2f * e, chaux, false); c.Boite(x0 + t - 0.1f, x0 + t + 0.1f, 27 * e, 29 * e, z0 + t - 0.1f, z0 + t + 0.1f, dore); for (int f = 0; f < 2; f++) foreach (float y in new[] { 7f, 12.5f, 16.5f }) c.Baie(f == 0 ? 0 : 3, x0, x0 + 2 * t, z0, z0 + 2 * t, (f == 0 ? x0 : z0) + t, 1.3f, y * e, (y + 2.2f) * e, sombre, true); return c;
                }
                Ranger("mosquée", PieceDeBourg.Mosquee, PARTOUT, Rang.Village, 17, 14, 22, Mosquee(0.78f, 3)); Ranger("grande mosquée", PieceDeBourg.Mosquee, PARTOUT, Rang.Ville, 29, 20, 32, Mosquee(1.12f, 5));
                // Celle du levant : une coupole sur son cube, un portique, un minaret rond.
                var levant = new Corps(); { var plomb = E("ardoise", 176, 184, 192); var pierre = E("pierre_enduite", 214, 200, 176); levant.Boite(-7.5f, 7.5f, -2, 8.5f, -6, 9, pierre); levant.Cylindre(12, 0, 1.5f, 7, 8.4f, 10.6f, pierre); levant.Bulbe(14, 0, 1.5f, 7.1f, 10.4f, 16.4f, plomb, false); levant.Boite(-0.1f, 0.1f, 16, 18.4f, 1.4f, 1.6f, dore); levant.Boite(-7.5f, 7.5f, -2, 5, -10, -6, pierre); foreach (float x in new[] { -5f, 0f, 5f }) { levant.Bulbe(10, x, -8, 2.2f, 5, 7.2f, plomb, false); levant.Baie(0, -7.5f, 7.5f, -10, -6, x, 3, 0, 4.2f, sombre, true); } levant.Cylindre(10, 9, -5, 1.4f, -2, 21, pierre); levant.Cylindre(10, 9, -5, 2.1f, 15.4f, 16.6f, pierre); levant.Cone(10, 9, -5, 1.6f, 21, 27.5f, plomb); levant.Boite(8.9f, 9.1f, 27.3f, 29, -5.1f, -4.9f, dore); }
                Ranger("mosquée à coupole", PieceDeBourg.Mosquee, TEMPERE, Rang.Village, 18, 19, 29, levant);
                // L'église à coupole des pays orthodoxes : quatre bras en croix, un tambour, trois absides.
                Corps Byzance(float e, bool bulbe)
                {
                    var c = new Corps(); var brique = E("pierre_enduite", 226, 176, 144); var tuile = E("tuiles", 178, 104, 76); var plomb = bulbe ? dore : tuile; float w = 7 * e, d = 6 * e, h = 5.4f * e; c.Boite(-w, w, -2, h, -d, d, brique); c.Pyramide(-w - 0.4f, w + 0.4f, h, h + 1.6f * e, -d - 0.4f, d + 0.4f, tuile);
                    c.Boite(-w, w, h - 1, h + 2.4f * e, -2.3f * e, 2.3f * e, brique); c.Pans(-w, w, h + 2.4f * e, h + 4 * e, -2.3f * e, 2.3f * e, 0.3f, tuile, brique); c.Tourner(90, Vector3.zero); c.Boite(-d, d, h - 1, h + 2.4f * e, -2.3f * e, 2.3f * e, brique); c.Pans(-d, d, h + 2.4f * e, h + 4 * e, -2.3f * e, 2.3f * e, 0.3f, tuile, brique); c.Redresser();
                    c.Cylindre(12, 0, 0, 2.5f * e, h + 2 * e, h + 7.4f * e, brique); for (int k = 0; k < 12; k += 2) { c.Tourner(30 * k, Vector3.zero); c.Baie(0, -1, 1, -2.46f * e, 0, 0, 0.7f * e, h + 4.6f * e, h + 6.8f * e, sombre, true); } c.Redresser(); if (bulbe) c.Bulbe(12, 0, 0, 3 * e, h + 7.2f * e, h + 13 * e, plomb, true); else c.Bulbe(12, 0, 0, 2.9f * e, h + 7.2f * e, h + 10.2f * e, plomb, false); float s = bulbe ? 13 : 10; c.Boite(-0.1f, 0.1f, h + s * e, h + (s + 2) * e, -0.1f, 0.1f, dore); c.Boite(-0.6f, 0.6f, h + (s + 1.1f) * e, h + (s + 1.35f) * e, -0.1f, 0.1f, dore);
                    foreach (int x in new[] { -1, 1 }) foreach (int z in new[] { -1, 1 }) { c.Cylindre(8, x * 4.7f * e, z * 4 * e, 1.25f * e, h, h + 3.6f * e, brique); if (bulbe) c.Bulbe(8, x * 4.7f * e, z * 4 * e, 1.55f * e, h + 3.4f * e, h + 6.4f * e, plomb, true); else c.Bulbe(8, x * 4.7f * e, z * 4 * e, 1.5f * e, h + 3.4f * e, h + 5 * e, plomb, false); }
                    foreach (float z in new[] { -3.6f, 0f, 3.6f }) { float r = (z == 0 ? 2.1f : 1.4f) * e; c.Cylindre(10, w, z * e, r, -2, h - 0.8f * e, brique); c.Cone(10, w, z * e, r + 0.3f, h - 0.8f * e, h + 0.7f * e, tuile); } c.Baie(3, -w, w, -d, d, 0, 1.6f * e, 0, 3 * e, sombre, true); foreach (float x in new[] { -0.6f, 0f, 0.6f }) c.Baie(0, -w, w, -d, d, w * x, 0.9f * e, 1.6f * e, 3.6f * e, sombre, true); return c;
                }
                Ranger("église à coupole", PieceDeBourg.Coupole, PARTOUT, Rang.Village, 15, 12, 17, Byzance(0.95f, false)); Ranger("église à bulbes", PieceDeBourg.Coupole, NORD, Rang.Village, 15, 12, 20, Byzance(0.95f, true)); Ranger("grande église à coupole", PieceDeBourg.Coupole, PARTOUT, Rang.Ville, 23, 18, 26, Byzance(1.45f, false)); Ranger("grande église à bulbes", PieceDeBourg.Coupole, NORD, Rang.Ville, 23, 18, 30, Byzance(1.45f, true));
                // La casbah : des murs de pisé, des tours carrées à merlons, un donjon.
                foreach (bool grande in new[] { false, true })
                {
                    float e = grande ? 1.35f : 1, w = 15 * e, d = 13 * e; var c = new Corps(); Etoffe pise = E("torchis", 208, 164, 116), clair = E("torchis", 222, 184, 138), sol = E("torchis", 176, 140, 100); const float H = 7.5f; foreach (int s in new[] { -1, 1 }) { c.Boite(-w, w, -2.5f, H, s * d - 0.8f, s * d + 0.8f, pise); c.Boite(s * w - 0.8f, s * w + 0.8f, -2.5f, H, -d, d, pise); }
                    c.Merlons(-w - 0.8f, w + 0.8f, H, -d - 0.8f, d + 0.8f, 1.7f, 0.9f, 0.5f, pise); foreach (int x in new[] { -1, 1 }) foreach (int z in new[] { -1, 1 }) { float cx = x * w, cz = z * d; c.Boite(cx - 3, cx + 3, -2.5f, 11.5f, cz - 3, cz + 3, clair); c.Terrasse(cx - 3, cx + 3, 11.5f, cz - 3, cz + 3, 0.5f, 0.5f, clair, sol); c.Merlons(cx - 3, cx + 3, 12, cz - 3, cz + 3, 1.5f, 0.9f, 0.5f, clair); }
                    float k = 4.6f * e; c.Boite(-w * 0.55f - k, -w * 0.55f + k, -2, 16 * e, d * 0.2f - k, d * 0.2f + k, clair); c.Terrasse(-w * 0.55f - k, -w * 0.55f + k, 16 * e, d * 0.2f - k, d * 0.2f + k, 0.6f, 0.6f, clair, sol); c.Merlons(-w * 0.55f - k, -w * 0.55f + k, 16 * e + 0.6f, d * 0.2f - k, d * 0.2f + k, 1.7f, 1, 0.6f, clair); foreach (float y in new[] { 5f, 9f, 12.5f }) c.Baie(0, -w * 0.55f - k, -w * 0.55f + k, d * 0.2f - k, d * 0.2f + k, -w * 0.55f, 0.9f, y * e, (y + 1.6f) * e, sombre, true);
                    c.Boite(w * 0.02f, w * 0.85f, -2, 5.6f, d * 0.25f, d * 0.8f, clair, sol); c.Terrasse(w * 0.02f, w * 0.85f, 5.6f, d * 0.25f, d * 0.8f, 0.6f, 0.4f, clair, sol); c.Boite(w * 0.4f, w * 0.85f, 5.6f, 8.8f, d * 0.4f, d * 0.8f, chaux, sol); c.Boite(-3.4f, 3.4f, -2.5f, 10, -d - 2, -d + 2, clair); c.Merlons(-3.4f, 3.4f, 10, -d - 2, -d + 2, 1.5f, 0.9f, 0.5f, clair); c.Baie(0, -3.4f, 3.4f, -d - 2, 0, 0, 3.2f, 0, 5.4f, sombre, true); Banniere(c, -w * 0.55f, 16 * e, d * 0.2f);
                    Ranger(grande ? "grande casbah" : "casbah", PieceDeBourg.Casbah, ARIDE, grande ? Rang.Ville : Rang.Village, 2 * w + 6, 2 * d + 6, 22 * e, c);
                }
                // Un camp : des pavillons rayés, un trébuchet.
                foreach (var (nom, a, b) in new[] { ("pavillon rouge", Rvb(172, 58, 46), Rvb(232, 220, 194)), ("pavillon bleu", Rvb(70, 92, 126), Rvb(228, 218, 196)), ("pavillon écru", Rvb(222, 206, 174), Rvb(204, 184, 150)) })
                {
                    var c = new Corps(); int t = matieres.Indice("toile"); Etoffe Raie(int k) => new Etoffe(t, k % 2 == 0 ? a : b); c.Cylindre(10, 0, 0, 3.1f, -0.6f, 2.2f, toile, 2.7f, Raie); c.Cone(10, 0, 0, 3.4f, 2.1f, 6.4f, toile, Raie); c.Boite(-0.07f, 0.07f, 6, 8.2f, -0.07f, 0.07f, poutre); c.souple = 255; c.Pointe(new Vector3(0.07f, 7.4f, 0), new Vector3(0.07f, 8.2f, 0), new Vector3(2.4f, 7.8f, 0), new Etoffe(255, a)); c.Pointe(new Vector3(2.4f, 7.8f, 0), new Vector3(0.07f, 8.2f, 0), new Vector3(0.07f, 7.4f, 0), new Etoffe(255, a)); c.souple = 0; c.Baie(0, -1, 1, -2.95f, 1, 0, 1.3f, 0, 2, sombre, true); Ranger(nom, PieceDeBourg.Tente, PARTOUT, Rang.Village, 6.8f, 6.8f, 8, c);
                }
                var engin = new Corps(); { const float S = 15; Etoffe bois = E("poutre", 132, 100, 70), poids = E("fer", 120, 112, 104); foreach (float z in new[] { -0.16f, 0.16f }) { engin.Boite(-0.36f * S, 0.36f * S, -0.6f, 0.08f * S, (z - 0.035f) * S, (z + 0.035f) * S, bois); foreach (int cote in new[] { -1, 1 }) { engin.Pencher(cote * 28, new Vector3(0, 0.55f * S, z * S)); engin.Boite(-0.03f * S, 0.03f * S, -0.6f * S, 0.04f * S, -0.03f * S, 0.03f * S, bois); engin.Redresser(); } } engin.Boite(-0.03f * S, 0.03f * S, 0.52f * S, 0.58f * S, -0.2f * S, 0.2f * S, bois); engin.Pencher(38, new Vector3(0, 0.55f * S, 0)); engin.Boite(-0.03f * S, 0.03f * S, -0.28f * S, 0.8f * S, -0.03f * S, 0.03f * S, bois); engin.Boite(-0.11f * S, 0.11f * S, -0.44f * S, -0.2f * S, -0.1f * S, 0.1f * S, poids); engin.Redresser(); }
                Ranger("trébuchet", PieceDeBourg.Engin, PARTOUT, Rang.Village, 11, 7, 18, engin);
                // Un chantier : une tour qui monte dans son échafaudage, et la grue au-dessus.
                var chantier = new Corps(); { var p = new Ouvrages.Composeur(kit, 77, 2); var tour = Montagne.Ouvrages.TourCarree(kit, 78, 5, 3, false, false); Elever(chantier, tour, -3.75f, -3.75f); Montagne.Ouvrages.EchafauderAutour(p, tour, false, 11, _ => 0, null); Elever(chantier, p.Finir(tour.emprise, 11, 12), -3.75f, -3.75f); chantier.Boite(4.9f, 5.5f, 0, 17, -0.3f, 0.3f, poutre); chantier.Pencher(62, new Vector3(5.2f, 17, 0)); chantier.Boite(-0.25f, 0.25f, -3, 9.5f, -0.25f, 0.25f, poutre); chantier.Redresser(); chantier.Boite(-3.2f, -3.05f, 13.5f, 21, -0.07f, 0.07f, corde); chantier.Boite(-3.8f, -2.5f, 12.4f, 13.5f, -0.6f, 0.6f, E("pierre_taille", 190, 182, 166)); chantier.Boite(6.5f, 9.5f, -0.6f, 1.2f, -4, -1.4f, E("pierre_taille", 196, 186, 168)); chantier.Boite(6.8f, 9f, -0.6f, 0.9f, 1.5f, 4.4f, poutre); }
                Ranger("chantier", PieceDeBourg.Grue, PARTOUT, Rang.Village, 14, 11, 24, chantier);
                // Le moulin à vent des plaines, sur son pivot : ses ailes tournent (`Sommet.W`, la hauteur de leur axe).
                var vent = new Corps(); { Etoffe planche = E("planches", 138, 112, 84), bardeau = E("bardeaux", 176, 164, 150); vent.Cylindre(8, 0, 0, 4.4f, -1.5f, 1.2f, E("moellons", 188, 184, 176), 3.2f); vent.Boite(-0.4f, 0.4f, 1, 4, -0.4f, 0.4f, poutre); foreach (int s in new[] { -1, 1 }) { vent.Pencher(s * 34, new Vector3(0, 4.2f, 0)); vent.Boite(-0.2f, 0.2f, -4, 0, -0.2f, 0.2f, poutre); vent.Redresser(); } vent.Boite(-2.3f, 2.3f, 3.6f, 9.6f, -2.8f, 2.8f, planche); vent.Tourner(90, Vector3.zero); vent.Pans(-2.8f, 2.8f, 9.6f, 12, -2.3f, 2.3f, 0.35f, bardeau, planche); vent.Redresser(); vent.Baie(2, -2.3f, 2.3f, -2.8f, 2.8f, 0, 1.2f, 4, 6.2f, sombre); vent.Poser(new Vector3(0, 0, 4.2f), Quaternion.Euler(-52, 0, 0)); vent.Boite(-0.8f, 0.8f, 0, 5.4f, -0.1f, 0.1f, poutre); vent.Redresser();
                    const float AXE = 9.2f, Z = -3.5f; vent.Boite(-0.35f, 0.35f, AXE - 0.35f, AXE + 0.35f, Z, -2.7f, poutre); vent.axe = AXE; for (int k = 0; k < 4; k++) { vent.pose = Matrix4x4.Translate(new Vector3(0, AXE, Z)) * Matrix4x4.Rotate(Quaternion.Euler(0, 0, 90 * k)); vent.Boite(-0.13f, 0.13f, 0, 8.2f, -0.12f, 0.12f, poutre); Vector3 p = new Vector3(0.13f, 1.4f, 0.1f), q = new Vector3(0.13f, 8, 0.1f), s = new Vector3(1.75f, 8, -0.35f), u = new Vector3(1.75f, 1.4f, -0.35f); vent.Face(p, q, s, u, toile); vent.Face(u, s, q, p, toile); } vent.axe = 0; vent.Redresser(); }
                Ranger("moulin à vent", PieceDeBourg.Moulin, PARTOUT, Rang.Village, 6, 7, 17, vent);
            }
        }
    }
}
